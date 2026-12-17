from collections.abc import Sequence
from pathlib import Path

import pytest

from copiloto_clinico_ia import composition
from copiloto_clinico_ia.application.ports.vector_store import VectorMatch
from copiloto_clinico_ia.application.use_cases.retrieve_knowledge import RetrieveKnowledge
from copiloto_clinico_ia.domain.value_objects.retrieval_filter import RetrievalFilter
from copiloto_clinico_ia.settings import Settings


def make_settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        embedding_model_name="synthetic-embedding-model",
        retrieval_top_k=7,
        vector_store_path=tmp_path / "chroma",
        knowledge_collection_name="knowledge_test",
        patient_memory_collection_name="memory_test",
    )


class FakeEmbeddingProvider:
    def __init__(self) -> None:
        self.embedding_model_name = "fake-embedding-model"
        self.queries: list[str] = []

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [[1.0, 0.0] for _ in texts]

    def embed_query(self, query: str) -> list[float]:
        self.queries.append(query)
        return [0.1, 0.2]


class FakeVectorReader:
    def __init__(self) -> None:
        self.calls: list[tuple[list[float], RetrievalFilter, int]] = []

    def query(
        self,
        *,
        embedding: Sequence[float],
        filters: RetrievalFilter,
        top_k: int,
    ) -> Sequence[VectorMatch]:
        self.calls.append((list(embedding), filters, top_k))
        return []


def test_build_runtime_with_injected_doubles_wires_use_case_without_store_dir(
    tmp_path: Path,
) -> None:
    settings = make_settings(tmp_path)
    embeddings = FakeEmbeddingProvider()
    reader = FakeVectorReader()

    runtime = composition.build_runtime(
        settings,
        embedding_provider=embeddings,
        vector_reader=reader,
    )

    assert not (tmp_path / "chroma").exists()
    assert runtime.settings is settings
    assert runtime.embedding_provider is embeddings
    assert runtime.vector_reader is reader

    output = runtime.retrieve_knowledge.execute(query="  ansiedad  ")

    assert embeddings.queries == ["ansiedad"]
    assert len(reader.calls) == 1
    embedding, filters, top_k = reader.calls[0]
    assert embedding == [0.1, 0.2]
    assert filters.collection == "knowledge_base"
    assert filters.source_id is None
    assert filters.source_version is None
    assert filters.tenant_id is None
    assert filters.patient_id is None
    assert top_k == 7
    assert output.result.query == "ansiedad"
    assert output.result.collection == "knowledge_base"
    assert output.result.top_k == 7
    assert output.result.chunks == []
    assert output.citations == ()

    override = runtime.retrieve_knowledge.execute(query="ansiedad", top_k=3)

    assert reader.calls[-1][2] == 3
    assert override.result.top_k == 3


def test_build_runtime_creates_default_adapters_once_with_shared_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = make_settings(tmp_path)
    provider_settings: list[Settings] = []
    store_settings: list[Settings] = []

    class FakeSentenceTransformerProvider:
        def __init__(self, configured: Settings) -> None:
            provider_settings.append(configured)
            self.embedding_model_name = configured.embedding_model_name

        def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
            return [[1.0, 0.0] for _ in texts]

        def embed_query(self, query: str) -> list[float]:
            return [0.25, 0.75]

    class FakeChromaVectorStore:
        def __init__(self, configured: Settings) -> None:
            store_settings.append(configured)
            self.calls: list[tuple[RetrievalFilter, int]] = []
            stores.append(self)

        def query(
            self,
            *,
            embedding: Sequence[float],
            filters: RetrievalFilter,
            top_k: int,
        ) -> Sequence[VectorMatch]:
            self.calls.append((filters, top_k))
            return []

    stores: list[FakeChromaVectorStore] = []

    monkeypatch.setattr(
        composition,
        "SentenceTransformerProvider",
        FakeSentenceTransformerProvider,
    )
    monkeypatch.setattr(composition, "ChromaVectorStore", FakeChromaVectorStore)

    runtime = composition.build_runtime(settings)

    assert provider_settings == [settings]
    assert store_settings == [settings]
    assert len(stores) == 1
    assert isinstance(runtime.embedding_provider, FakeSentenceTransformerProvider)
    assert runtime.vector_reader is stores[0]
    assert isinstance(runtime.retrieve_knowledge, RetrieveKnowledge)
    assert not (tmp_path / "chroma").exists()

    output = runtime.retrieve_knowledge.execute(query="consulta")

    assert len(stores[0].calls) == 1
    filters, top_k = stores[0].calls[0]
    assert top_k == 7
    assert filters.collection == "knowledge_base"
    assert output.result.top_k == 7
    assert output.citations == ()
