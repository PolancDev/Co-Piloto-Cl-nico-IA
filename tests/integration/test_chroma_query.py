from pathlib import Path

import chromadb

from copiloto_clinico_ia.domain.value_objects.retrieval_filter import RetrievalFilter
from copiloto_clinico_ia.infrastructure.persistence.vector.chroma import ChromaVectorStore
from copiloto_clinico_ia.settings import Settings


def test_chroma_real_filters_tenant_and_patient_before_nearest_neighbours(tmp_path: Path) -> None:
    client = chromadb.PersistentClient(path=str(tmp_path / "chroma"))
    collection = client.create_collection("test_memory", embedding_function=None)
    collection.upsert(
        ids=["autorizado", "otro-tenant", "otro-paciente"],
        documents=["texto autorizado", "texto otro tenant", "texto otro paciente"],
        embeddings=[[1.0, 0.0], [0.0, 0.0], [0.1, 0.0]],
        metadatas=[
            {"tenant_id": "t1", "patient_id": "p1"},
            {"tenant_id": "t2", "patient_id": "p1"},
            {"tenant_id": "t1", "patient_id": "p2"},
        ],
    )
    adapter = ChromaVectorStore(
        Settings(_env_file=None, patient_memory_collection_name="test_memory"),
        client=client,  # type: ignore[arg-type]
    )

    matches = adapter.query(
        embedding=[0.0, 0.0],
        filters=RetrievalFilter(collection="patient_memory", tenant_id="t1", patient_id="p1"),
        top_k=3,
    )

    assert [match.record_id for match in matches] == ["autorizado"]
    assert matches[0].text == "texto autorizado"
    assert matches[0].distance == 1.0


def test_chroma_real_knowledge_filter_shapes(tmp_path: Path) -> None:
    client = chromadb.PersistentClient(path=str(tmp_path / "knowledge"))
    collection = client.create_collection("test_knowledge", embedding_function=None)
    collection.upsert(
        ids=["v1", "v2", "otra"],
        documents=["versión 1", "versión 2", "otra fuente"],
        embeddings=[[1.0, 0.0], [0.1, 0.0], [0.0, 0.0]],
        metadatas=[
            {"source_id": "s", "source_version": "v1"},
            {"source_id": "s", "source_version": "v2"},
            {"source_id": "otra", "source_version": "v1"},
        ],
    )
    adapter = ChromaVectorStore(
        Settings(_env_file=None, knowledge_collection_name="test_knowledge"),
        client=client,  # type: ignore[arg-type]
    )

    def ids(filters: RetrievalFilter) -> list[str]:
        return [
            match.record_id for match in adapter.query(embedding=[0.0, 0.0], filters=filters, top_k=3)
        ]

    assert ids(RetrievalFilter(collection="knowledge_base")) == ["otra", "v2", "v1"]
    assert ids(RetrievalFilter(collection="knowledge_base", source_id="s")) == ["v2", "v1"]
    assert ids(
        RetrievalFilter(collection="knowledge_base", source_id="s", source_version="v1")
    ) == ["v1"]
    assert ids(RetrievalFilter(collection="knowledge_base", source_id="inexistente")) == []
