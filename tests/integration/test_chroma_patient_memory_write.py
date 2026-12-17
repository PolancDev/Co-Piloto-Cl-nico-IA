from pathlib import Path
from typing import Any

import chromadb
import pytest

from copiloto_clinico_ia.application.dto.patient_memory import PatientMemoryWriteRecord
from copiloto_clinico_ia.application.ports.patient_memory import (
    PatientMemoryScopeConflictError,
)
from copiloto_clinico_ia.application.ports.vector_store import VectorRecord
from copiloto_clinico_ia.domain.value_objects.patient_memory import PatientMemoryScope
from copiloto_clinico_ia.domain.value_objects.retrieval_filter import RetrievalFilter
from copiloto_clinico_ia.infrastructure.persistence.vector.chroma import ChromaVectorStore
from copiloto_clinico_ia.settings import Settings

SCOPE_KWARGS: dict[str, Any] = {
    "tenant_id": "tenant-sintetico",
    "patient_id": "paciente-sintetico",
    "session_id": "sesion-sintetica",
    "soap_report_id": "soap-sintetico",
    "soap_report_version": 1,
}


def make_scope(**overrides: Any) -> PatientMemoryScope:
    values = dict(SCOPE_KWARGS)
    values.update(overrides)
    return PatientMemoryScope(**values)


def make_record(**overrides: Any) -> PatientMemoryWriteRecord:
    values: dict[str, Any] = {
        "record_id": "SYN-MEM-0001",
        "text": "Texto clínico sintético",
        "embedding": (1.0, 0.0),
        "chunk_index": 0,
    }
    values.update(overrides)
    return PatientMemoryWriteRecord(**values)


def make_adapter(
    tmp_path: Path,
) -> tuple[ChromaVectorStore, Any, Any]:
    client = chromadb.PersistentClient(path=str(tmp_path / "chroma"))
    memory = client.create_collection("synthetic_memory", embedding_function=None)
    knowledge = client.create_collection("synthetic_knowledge", embedding_function=None)
    adapter = ChromaVectorStore(
        Settings(
            _env_file=None,
            patient_memory_collection_name="synthetic_memory",
            knowledge_collection_name="synthetic_knowledge",
        ),
        client=client,  # type: ignore[arg-type]
    )
    return adapter, memory, knowledge


def test_writes_and_reads_patient_memory_isolated_by_tenant_and_patient(
    tmp_path: Path,
) -> None:
    adapter, memory, _ = make_adapter(tmp_path)
    scope = make_scope()

    adapter.upsert_patient_memory(
        scope=scope,
        records=[
            make_record(
                record_id="SYN-MEM-0001",
                text="Primer fragmento sintético",
                embedding=(1.0, 0.0),
                chunk_index=0,
            ),
            make_record(
                record_id="SYN-MEM-0002",
                text="Segundo fragmento sintético",
                embedding=(0.9, 0.1),
                chunk_index=1,
            ),
        ],
    )

    matches = adapter.query(
        embedding=[1.0, 0.0],
        filters=RetrievalFilter(
            collection="patient_memory",
            tenant_id="tenant-sintetico",
            patient_id="paciente-sintetico",
        ),
        top_k=5,
    )
    assert [match.record_id for match in matches] == ["SYN-MEM-0001", "SYN-MEM-0002"]
    assert all(
        set(match.metadata)
        == {
            "tenant_id",
            "patient_id",
            "session_id",
            "soap_report_id",
            "soap_report_version",
            "chunk_index",
        }
        for match in matches
    )
    assert matches[0].text == "Primer fragmento sintético"
    assert matches[1].metadata["chunk_index"] == 1

    stored = memory.get(
        ids=["SYN-MEM-0001", "SYN-MEM-0002"], include=["documents", "metadatas"]
    )
    assert stored["metadatas"] == [
        {
            "tenant_id": "tenant-sintetico",
            "patient_id": "paciente-sintetico",
            "session_id": "sesion-sintetica",
            "soap_report_id": "soap-sintetico",
            "soap_report_version": 1,
            "chunk_index": 0,
        },
        {
            "tenant_id": "tenant-sintetico",
            "patient_id": "paciente-sintetico",
            "session_id": "sesion-sintetica",
            "soap_report_id": "soap-sintetico",
            "soap_report_version": 1,
            "chunk_index": 1,
        },
    ]

    assert (
        adapter.query(
            embedding=[1.0, 0.0],
            filters=RetrievalFilter(
                collection="patient_memory",
                tenant_id="tenant-otro",
                patient_id="paciente-sintetico",
            ),
            top_k=5,
        )
        == []
    )
    assert (
        adapter.query(
            embedding=[1.0, 0.0],
            filters=RetrievalFilter(
                collection="patient_memory",
                tenant_id="tenant-sintetico",
                patient_id="paciente-otro",
            ),
            top_k=5,
        )
        == []
    )


def test_existing_id_from_another_scope_raises_conflict_and_preserves_original(
    tmp_path: Path,
) -> None:
    adapter, memory, _ = make_adapter(tmp_path)
    original_scope = make_scope()
    adapter.upsert_patient_memory(
        scope=original_scope,
        records=[
            make_record(
                record_id="SYN-MEM-0001",
                text="Texto original sintético",
                chunk_index=0,
            )
        ],
    )

    conflicting_scope = make_scope(tenant_id="tenant-otro")
    with pytest.raises(PatientMemoryScopeConflictError):
        adapter.upsert_patient_memory(
            scope=conflicting_scope,
            records=[
                make_record(
                    record_id="SYN-MEM-0001",
                    text="Texto sustituto sintético",
                    chunk_index=0,
                )
            ],
        )

    stored = memory.get(ids=["SYN-MEM-0001"], include=["documents", "metadatas"])
    assert stored["documents"] == ["Texto original sintético"]
    assert stored["metadatas"][0]["tenant_id"] == "tenant-sintetico"

    other_provenance_scope = make_scope(soap_report_version=2)
    with pytest.raises(PatientMemoryScopeConflictError):
        adapter.upsert_patient_memory(
            scope=other_provenance_scope,
            records=[
                make_record(
                    record_id="SYN-MEM-0001",
                    text="Texto sustituto sintético",
                    chunk_index=0,
                )
            ],
        )

    stored = memory.get(ids=["SYN-MEM-0001"], include=["documents", "metadatas"])
    assert stored["documents"] == ["Texto original sintético"]
    assert stored["metadatas"][0]["soap_report_version"] == 1


def test_knowledge_base_and_patient_memory_are_separate_collections(
    tmp_path: Path,
) -> None:
    adapter, memory, knowledge = make_adapter(tmp_path)
    scope = make_scope()

    adapter.upsert_patient_memory(
        scope=scope,
        records=[
            make_record(
                record_id="SYN-MEM-0001",
                text="Texto de memoria sintético",
                embedding=(1.0, 0.0),
                chunk_index=0,
            )
        ],
    )
    adapter.upsert(
        [
            VectorRecord(
                record_id="SYN-KB-0001",
                text="Texto documental sintético",
                embedding=[1.0, 0.0],
                metadata={"source_id": "SYN-001", "source_version": "1"},
            )
        ]
    )

    memory_matches = adapter.query(
        embedding=[1.0, 0.0],
        filters=RetrievalFilter(
            collection="patient_memory",
            tenant_id="tenant-sintetico",
            patient_id="paciente-sintetico",
        ),
        top_k=5,
    )
    knowledge_matches = adapter.query(
        embedding=[1.0, 0.0],
        filters=RetrievalFilter(collection="knowledge_base"),
        top_k=5,
    )

    assert [match.record_id for match in memory_matches] == ["SYN-MEM-0001"]
    assert [match.record_id for match in knowledge_matches] == ["SYN-KB-0001"]
    assert memory.get(ids=["SYN-MEM-0001"], include=["documents"])["documents"] == [
        "Texto de memoria sintético"
    ]
    assert knowledge.get(ids=["SYN-KB-0001"], include=["documents"])["documents"] == [
        "Texto documental sintético"
    ]


def test_missing_patient_memory_collection_is_not_auto_created(
    tmp_path: Path,
) -> None:
    client = chromadb.PersistentClient(path=str(tmp_path / "chroma"))
    adapter = ChromaVectorStore(
        Settings(_env_file=None, patient_memory_collection_name="missing_memory"),
        client=client,  # type: ignore[arg-type]
    )

    with pytest.raises(chromadb.errors.NotFoundError):
        adapter.upsert_patient_memory(scope=make_scope(), records=[make_record()])

    with pytest.raises(chromadb.errors.NotFoundError):
        client.get_collection("missing_memory")
