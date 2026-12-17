from typing import Any

import pytest
from pydantic import ValidationError

from copiloto_clinico_ia.application.dto.patient_memory import PatientMemoryWriteRecord
from copiloto_clinico_ia.application.ports.patient_memory import (
    PatientMemoryScopeConflictError,
)
from copiloto_clinico_ia.domain.value_objects.patient_memory import PatientMemoryScope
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
        "embedding": (0.1, 0.2),
        "chunk_index": 0,
    }
    values.update(overrides)
    return PatientMemoryWriteRecord(**values)


def metadata_for(scope: PatientMemoryScope, *, chunk_index: int = 0) -> dict[str, object]:
    return {
        "tenant_id": scope.tenant_id,
        "patient_id": scope.patient_id,
        "session_id": scope.session_id,
        "soap_report_id": scope.soap_report_id,
        "soap_report_version": scope.soap_report_version,
        "chunk_index": chunk_index,
    }


class FakeCollection:
    def __init__(self) -> None:
        self.get_calls: list[dict[str, object]] = []
        self.upsert_calls: list[dict[str, object]] = []
        self.get_response: object = {"ids": [], "metadatas": []}
        self.get_error: Exception | None = None
        self.upsert_error: Exception | None = None

    def get(self, *, ids: list[str], include: list[str]) -> object:
        self.get_calls.append({"ids": list(ids), "include": list(include)})
        if self.get_error is not None:
            raise self.get_error
        return self.get_response

    def upsert(
        self,
        *,
        ids: list[str],
        documents: list[str],
        embeddings: list[list[float]],
        metadatas: list[dict[str, str | int | float | bool]],
    ) -> object:
        self.upsert_calls.append(
            {
                "ids": ids,
                "documents": documents,
                "embeddings": embeddings,
                "metadatas": metadatas,
            }
        )
        if self.upsert_error is not None:
            raise self.upsert_error
        return None


class FakeClient:
    def __init__(self) -> None:
        self.collection = FakeCollection()
        self.get_collection_names: list[str] = []
        self.get_or_create_names: list[str] = []
        self.get_collection_error: Exception | None = None

    def get_collection(self, name: str) -> FakeCollection:
        self.get_collection_names.append(name)
        if self.get_collection_error is not None:
            raise self.get_collection_error
        return self.collection

    def get_or_create_collection(self, name: str) -> FakeCollection:
        self.get_or_create_names.append(name)
        return self.collection


@pytest.fixture
def client() -> FakeClient:
    return FakeClient()


@pytest.fixture
def adapter(client: FakeClient) -> ChromaVectorStore:
    return ChromaVectorStore(
        Settings(
            _env_file=None,
            knowledge_collection_name="kb_physical",
            patient_memory_collection_name="memory_physical",
        ),
        client=client,  # type: ignore[arg-type]
    )


def test_writes_batch_with_exact_metadata_from_scope(
    adapter: ChromaVectorStore, client: FakeClient
) -> None:
    scope = make_scope()
    records = [
        make_record(
            record_id="SYN-MEM-0001",
            text="Primer texto sintético",
            embedding=(0.1, 0.2),
            chunk_index=0,
        ),
        make_record(
            record_id="SYN-MEM-0002",
            text="Segundo texto sintético",
            embedding=(0.3, 0.4),
            chunk_index=1,
        ),
    ]

    adapter.upsert_patient_memory(scope=scope, records=records)

    assert client.get_or_create_names == []
    assert client.get_collection_names == ["memory_physical"]
    assert client.collection.get_calls == [
        {"ids": ["SYN-MEM-0001", "SYN-MEM-0002"], "include": ["metadatas"]}
    ]
    assert len(client.collection.upsert_calls) == 1
    assert client.collection.upsert_calls[0] == {
        "ids": ["SYN-MEM-0001", "SYN-MEM-0002"],
        "documents": ["Primer texto sintético", "Segundo texto sintético"],
        "embeddings": [[0.1, 0.2], [0.3, 0.4]],
        "metadatas": [
            metadata_for(scope, chunk_index=0),
            metadata_for(scope, chunk_index=1),
        ],
    }
    for metadata in client.collection.upsert_calls[0]["metadatas"]:  # type: ignore[index]
        assert set(metadata) == {
            "tenant_id",
            "patient_id",
            "session_id",
            "soap_report_id",
            "soap_report_version",
            "chunk_index",
        }


def test_empty_batch_is_noop_without_client_access(
    adapter: ChromaVectorStore, client: FakeClient
) -> None:
    adapter.upsert_patient_memory(scope=make_scope(), records=[])

    assert client.get_collection_names == []
    assert client.get_or_create_names == []
    assert client.collection.get_calls == []
    assert client.collection.upsert_calls == []


@pytest.mark.parametrize(
    "field", ["tenant_id", "patient_id", "session_id", "soap_report_id"]
)
@pytest.mark.parametrize("value", ["", "   "])
def test_scope_rejects_blank_identifiers(field: str, value: str) -> None:
    with pytest.raises(ValidationError):
        make_scope(**{field: value})


@pytest.mark.parametrize("version", [0, -1, True, False, "1", 1.0])
def test_scope_rejects_invalid_version(version: object) -> None:
    with pytest.raises(ValidationError):
        make_scope(soap_report_version=version)


def test_scope_rejects_extra_fields_and_mutation() -> None:
    with pytest.raises(ValidationError):
        PatientMemoryScope(**SCOPE_KWARGS, source_id="SYN-001")
    scope = make_scope()
    with pytest.raises(ValidationError):
        scope.tenant_id = "otro"


@pytest.mark.parametrize("field", ["record_id", "text"])
@pytest.mark.parametrize("value", ["", "   "])
def test_record_rejects_blank_text_fields(field: str, value: str) -> None:
    with pytest.raises(ValidationError):
        make_record(**{field: value})


@pytest.mark.parametrize("chunk_index", [-1, True, False, "0", 1.5])
def test_record_rejects_invalid_chunk_index(chunk_index: object) -> None:
    with pytest.raises(ValidationError):
        make_record(chunk_index=chunk_index)


@pytest.mark.parametrize(
    "embedding",
    [
        (),
        [],
        (float("nan"),),
        (float("inf"),),
        (float("-inf"),),
        (True, 0.1),
        ("0.1",),
        (None,),
        "0.1",
    ],
)
def test_record_rejects_invalid_embedding(embedding: object) -> None:
    with pytest.raises(ValidationError):
        make_record(embedding=embedding)


def test_record_converts_embedding_to_tuple_of_floats() -> None:
    record = make_record(embedding=[0.5, 1])

    assert record.embedding == (0.5, 1.0)
    assert isinstance(record.embedding, tuple)


def test_record_rejects_extra_fields_and_mutation() -> None:
    with pytest.raises(ValidationError):
        make_record(metadata={"source_id": "SYN-001"})
    record = make_record()
    with pytest.raises(ValidationError):
        record.text = "otro"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("tenant_id", ""),
        ("patient_id", "   "),
        ("session_id", ""),
        ("soap_report_id", "   "),
        ("soap_report_version", 0),
        ("soap_report_version", True),
        ("soap_report_version", "1"),
    ],
)
def test_writer_revalidates_mutated_scope_before_client(
    adapter: ChromaVectorStore,
    client: FakeClient,
    field: str,
    value: object,
) -> None:
    scope = make_scope()
    object.__setattr__(scope, field, value)

    with pytest.raises(ValueError, match="Ámbito") as caught:
        adapter.upsert_patient_memory(scope=scope, records=[make_record()])

    assert scope.patient_id not in str(caught.value)
    assert client.get_collection_names == []
    assert client.get_or_create_names == []
    assert client.collection.get_calls == []
    assert client.collection.upsert_calls == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("record_id", ""),
        ("text", "   "),
        ("embedding", ()),
        ("embedding", (float("nan"),)),
        ("embedding", (True,)),
        ("chunk_index", -1),
        ("chunk_index", True),
    ],
)
def test_writer_revalidates_mutated_record_before_client(
    adapter: ChromaVectorStore,
    client: FakeClient,
    field: str,
    value: object,
) -> None:
    record = make_record(text="Texto clínico sintético sensible")
    object.__setattr__(record, field, value)

    with pytest.raises(ValueError, match="Registro") as caught:
        adapter.upsert_patient_memory(scope=make_scope(), records=[record])

    assert "Texto clínico sintético sensible" not in str(caught.value)
    assert client.get_collection_names == []
    assert client.get_or_create_names == []
    assert client.collection.get_calls == []
    assert client.collection.upsert_calls == []


def test_writer_revalidates_mutated_scope_even_for_empty_batch(
    adapter: ChromaVectorStore, client: FakeClient
) -> None:
    scope = make_scope()
    object.__setattr__(scope, "patient_id", "")

    with pytest.raises(ValueError, match="Ámbito"):
        adapter.upsert_patient_memory(scope=scope, records=[])

    assert client.get_collection_names == []
    assert client.collection.get_calls == []
    assert client.collection.upsert_calls == []


def test_writer_rejects_duplicate_record_ids_before_client(
    adapter: ChromaVectorStore, client: FakeClient
) -> None:
    records = [
        make_record(record_id="SYN-MEM-0001", chunk_index=0),
        make_record(record_id="SYN-MEM-0001", chunk_index=1),
    ]

    with pytest.raises(ValueError, match="identificadores duplicados"):
        adapter.upsert_patient_memory(scope=make_scope(), records=records)

    assert client.get_collection_names == []
    assert client.collection.get_calls == []
    assert client.collection.upsert_calls == []


def test_writer_rejects_duplicate_chunk_index_before_client(
    adapter: ChromaVectorStore, client: FakeClient
) -> None:
    records = [
        make_record(record_id="SYN-MEM-0001", chunk_index=0),
        make_record(record_id="SYN-MEM-0002", chunk_index=0),
    ]

    with pytest.raises(ValueError, match="chunk_index duplicados"):
        adapter.upsert_patient_memory(scope=make_scope(), records=records)

    assert client.get_collection_names == []
    assert client.collection.get_calls == []
    assert client.collection.upsert_calls == []


def test_writer_rejects_inconsistent_embedding_dimensions_before_client(
    adapter: ChromaVectorStore, client: FakeClient
) -> None:
    records = [
        make_record(record_id="SYN-MEM-0001", chunk_index=0, embedding=(0.1, 0.2)),
        make_record(record_id="SYN-MEM-0002", chunk_index=1, embedding=(0.3,)),
    ]

    with pytest.raises(ValueError, match="dimensión"):
        adapter.upsert_patient_memory(scope=make_scope(), records=records)

    assert client.get_collection_names == []
    assert client.collection.get_calls == []
    assert client.collection.upsert_calls == []


def test_existing_id_with_same_scope_and_provenance_is_idempotent(
    adapter: ChromaVectorStore, client: FakeClient
) -> None:
    scope = make_scope()
    client.collection.get_response = {
        "ids": ["SYN-MEM-0001"],
        "metadatas": [metadata_for(scope, chunk_index=0)],
    }

    adapter.upsert_patient_memory(scope=scope, records=[make_record()])

    assert len(client.collection.get_calls) == 1
    assert len(client.collection.upsert_calls) == 1
    assert client.collection.upsert_calls[0]["metadatas"] == [
        metadata_for(scope, chunk_index=0)
    ]


def test_existing_id_with_same_scope_but_different_chunk_index_raises_conflict_without_upsert(
    adapter: ChromaVectorStore, client: FakeClient
) -> None:
    scope = make_scope()
    client.collection.get_response = {
        "ids": ["SYN-MEM-0001"],
        "metadatas": [metadata_for(scope, chunk_index=1)],
    }

    with pytest.raises(PatientMemoryScopeConflictError):
        adapter.upsert_patient_memory(
            scope=scope,
            records=[make_record(record_id="SYN-MEM-0001", chunk_index=0)],
        )

    assert len(client.collection.get_calls) == 1
    assert client.collection.upsert_calls == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("tenant_id", "tenant-otro"),
        ("patient_id", "paciente-otro"),
        ("session_id", "sesion-otra"),
    ],
)
def test_existing_id_in_another_scope_raises_conflict_without_upsert(
    adapter: ChromaVectorStore,
    client: FakeClient,
    field: str,
    value: str,
) -> None:
    scope = make_scope()
    existing_metadata = metadata_for(scope)
    existing_metadata[field] = value
    client.collection.get_response = {
        "ids": ["SYN-MEM-0001"],
        "metadatas": [existing_metadata],
    }

    with pytest.raises(PatientMemoryScopeConflictError):
        adapter.upsert_patient_memory(scope=scope, records=[make_record()])

    assert len(client.collection.get_calls) == 1
    assert client.collection.upsert_calls == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("soap_report_id", "soap-otro"),
        ("soap_report_version", 2),
    ],
)
def test_existing_id_with_another_provenance_raises_conflict_without_upsert(
    adapter: ChromaVectorStore,
    client: FakeClient,
    field: str,
    value: object,
) -> None:
    scope = make_scope()
    existing_metadata = metadata_for(scope)
    existing_metadata[field] = value
    client.collection.get_response = {
        "ids": ["SYN-MEM-0001"],
        "metadatas": [existing_metadata],
    }

    with pytest.raises(PatientMemoryScopeConflictError):
        adapter.upsert_patient_memory(scope=scope, records=[make_record()])

    assert len(client.collection.get_calls) == 1
    assert client.collection.upsert_calls == []


@pytest.mark.parametrize(
    "missing_key",
    [
        "tenant_id",
        "patient_id",
        "session_id",
        "soap_report_id",
        "soap_report_version",
        "chunk_index",
    ],
)
def test_existing_id_with_incomplete_metadata_raises_conflict_without_upsert(
    adapter: ChromaVectorStore,
    client: FakeClient,
    missing_key: str,
) -> None:
    scope = make_scope()
    existing_metadata = metadata_for(scope)
    del existing_metadata[missing_key]
    client.collection.get_response = {
        "ids": ["SYN-MEM-0001"],
        "metadatas": [existing_metadata],
    }

    with pytest.raises(PatientMemoryScopeConflictError):
        adapter.upsert_patient_memory(scope=scope, records=[make_record()])

    assert client.collection.upsert_calls == []


@pytest.mark.parametrize("extra_key", ["source_id", "title", "section", "metadata"])
def test_existing_id_with_extra_metadata_raises_conflict_without_upsert(
    adapter: ChromaVectorStore,
    client: FakeClient,
    extra_key: str,
) -> None:
    scope = make_scope()
    existing_metadata = metadata_for(scope)
    existing_metadata[extra_key] = "valor-sintetico"
    client.collection.get_response = {
        "ids": ["SYN-MEM-0001"],
        "metadatas": [existing_metadata],
    }

    with pytest.raises(PatientMemoryScopeConflictError):
        adapter.upsert_patient_memory(scope=scope, records=[make_record()])

    assert client.collection.upsert_calls == []


def test_existing_id_without_valid_metadata_raises_conflict_without_upsert(
    adapter: ChromaVectorStore, client: FakeClient
) -> None:
    client.collection.get_response = {
        "ids": ["SYN-MEM-0001"],
        "metadatas": [None],
    }

    with pytest.raises(PatientMemoryScopeConflictError):
        adapter.upsert_patient_memory(scope=make_scope(), records=[make_record()])

    assert client.collection.upsert_calls == []


@pytest.mark.parametrize("point", ["collection", "get", "upsert"])
def test_writer_propagates_backend_errors_without_retry(
    adapter: ChromaVectorStore, client: FakeClient, point: str
) -> None:
    error = RuntimeError("backend")
    if point == "collection":
        client.get_collection_error = error
    elif point == "get":
        client.collection.get_error = error
    else:
        client.collection.upsert_error = error

    with pytest.raises(RuntimeError) as caught:
        adapter.upsert_patient_memory(scope=make_scope(), records=[make_record()])

    assert caught.value is error
    assert len(client.get_collection_names) == 1
    assert client.get_or_create_names == []
    assert len(client.collection.get_calls) == (point in {"get", "upsert"})
    assert len(client.collection.upsert_calls) == (point == "upsert")


def test_writer_propagates_missing_collection_error_without_autocreate(
    adapter: ChromaVectorStore, client: FakeClient
) -> None:
    class MissingCollectionError(Exception):
        pass

    error = MissingCollectionError("inexistente")
    client.get_collection_error = error

    with pytest.raises(MissingCollectionError) as caught:
        adapter.upsert_patient_memory(scope=make_scope(), records=[make_record()])

    assert caught.value is error
    assert client.get_collection_names == ["memory_physical"]
    assert client.get_or_create_names == []
    assert client.collection.get_calls == []
    assert client.collection.upsert_calls == []


def test_writer_does_not_expose_clinical_text_or_patient_ids_in_errors(
    adapter: ChromaVectorStore, client: FakeClient
) -> None:
    scope = make_scope()
    other_scope = make_scope(tenant_id="tenant-otro")
    client.collection.get_response = {
        "ids": ["SYN-MEM-0001"],
        "metadatas": [metadata_for(other_scope)],
    }
    clinical_text = "Texto clínico sintético confidencial"

    with pytest.raises(PatientMemoryScopeConflictError) as caught:
        adapter.upsert_patient_memory(
            scope=scope,
            records=[make_record(text=clinical_text)],
        )

    message = str(caught.value)
    for forbidden in (
        clinical_text,
        scope.tenant_id,
        scope.patient_id,
        scope.session_id,
        scope.soap_report_id,
        other_scope.tenant_id,
        "SYN-MEM-0001",
    ):
        assert forbidden not in message
    assert client.collection.upsert_calls == []
