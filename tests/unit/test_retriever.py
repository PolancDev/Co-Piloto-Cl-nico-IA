from collections.abc import Sequence
from typing import Any

import pytest

from copiloto_clinico_ia.application.ports.vector_store import MetadataValue, VectorMatch
from copiloto_clinico_ia.application.services.retrieval import RETRIEVAL_VERSION, VectorRetriever
from copiloto_clinico_ia.domain.value_objects.retrieval_filter import RetrievalFilter


class FakeEmbeddings:
    embedding_model_name = "synthetic"

    def __init__(self) -> None:
        self.queries: list[str] = []
        self.document_calls = 0
        self.vector: Any = [0.25, 0.75]
        self.error: Exception | None = None

    def embed_query(self, query: str) -> list[float]:
        self.queries.append(query)
        if self.error:
            raise self.error
        return self.vector

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        self.document_calls += 1
        raise AssertionError("No se deben generar embeddings de documentos")


class FakeReader:
    def __init__(self) -> None:
        self.calls: list[tuple[Sequence[float], RetrievalFilter, int]] = []
        self.matches: list[VectorMatch] = []
        self.error: Exception | None = None
        self.mutate_scope = False

    def query(
        self, *, embedding: Sequence[float], filters: RetrievalFilter, top_k: int
    ) -> Sequence[VectorMatch]:
        self.calls.append((embedding, filters, top_k))
        if self.error:
            raise self.error
        if self.mutate_scope:
            filters.tenant_id = "otro-tenant"
            filters.patient_id = "otro-paciente"
        return self.matches


def knowledge_match(
    *, record_id: str = "chunk-sintetico", **overrides: MetadataValue
) -> VectorMatch:
    metadata: dict[str, MetadataValue] = {
        "source_id": "fuente-sintetica",
        "title": "Título sintético",
        "section": "1.2",
        "page": 3,
        "source_version": "v1",
        "license": "sintetica",
        "sha256": "hash-sintetico",
        "chunk_index": 1,
    }
    metadata.update(overrides)
    return VectorMatch(record_id, "Texto sintético", metadata, 0.125)


def memory_match(**overrides: MetadataValue) -> VectorMatch:
    metadata: dict[str, MetadataValue] = {
        "tenant_id": "tenant-sintetico",
        "patient_id": "paciente-sintetico",
        "session_id": "sesion-sintetica",
    }
    metadata.update(overrides)
    return VectorMatch("memoria-sintetica", "Nota sintética", metadata, 0.5)


def knowledge_filter() -> RetrievalFilter:
    return RetrievalFilter(
        collection="knowledge_base", source_id="fuente-sintetica", source_version="v1"
    )


def memory_filter() -> RetrievalFilter:
    return RetrievalFilter(
        collection="patient_memory",
        tenant_id="tenant-sintetico",
        patient_id="paciente-sintetico",
    )


@pytest.fixture
def ports() -> tuple[FakeEmbeddings, FakeReader]:
    return FakeEmbeddings(), FakeReader()


def make_retriever(ports: tuple[FakeEmbeddings, FakeReader], top_k: int = 5) -> VectorRetriever:
    return VectorRetriever(embedding_provider=ports[0], vector_reader=ports[1], default_top_k=top_k)


@pytest.mark.parametrize("default_top_k", [5, 11])
def test_knowledge_results_keep_order_citations_and_injected_default(
    ports: tuple[FakeEmbeddings, FakeReader], default_top_k: int
) -> None:
    embeddings, reader = ports
    first = knowledge_match(record_id="b")
    second = VectorMatch("a", "Otro texto sintético", first.metadata, 0.75)
    reader.matches = [first, second]
    filters = knowledge_filter()
    result = make_retriever(ports, default_top_k).retrieve(query="  Consulta  sintética \n", filters=filters)

    assert embeddings.queries == ["Consulta  sintética"]
    assert embeddings.document_calls == 0
    assert len(reader.calls) == 1
    assert reader.calls[0] == ([0.25, 0.75], filters, default_top_k)
    assert reader.calls[0][1] is not filters
    assert result.query == "Consulta  sintética"
    assert result.collection == "knowledge_base"
    assert result.top_k == default_top_k
    assert result.retrieval_version == RETRIEVAL_VERSION == "retrieval-v1"
    assert [(c.chunk_id, c.text, c.distance) for c in result.chunks] == [
        ("b", "Texto sintético", 0.125),
        ("a", "Otro texto sintético", 0.75),
    ]
    chunk = result.chunks[0]
    assert (chunk.source_id, chunk.title, chunk.section, chunk.page, chunk.source_version) == (
        "fuente-sintetica", "Título sintético", "1.2", 3, "v1"
    )


def test_memory_override_keeps_scope_and_session(ports: tuple[FakeEmbeddings, FakeReader]) -> None:
    ports[1].matches = [memory_match()]
    result = make_retriever(ports).retrieve(query="consulta", filters=memory_filter(), top_k=1)
    assert result.top_k == ports[1].calls[0][2] == 1
    assert result.collection == "patient_memory"
    assert (result.chunks[0].tenant_id, result.chunks[0].patient_id, result.chunks[0].session_id) == (
        "tenant-sintetico", "paciente-sintetico", "sesion-sintetica"
    )


def test_empty_matches_are_success(ports: tuple[FakeEmbeddings, FakeReader]) -> None:
    result = make_retriever(ports).retrieve(query="consulta", filters=knowledge_filter())
    assert result.chunks == []
    assert len(ports[0].queries) == len(ports[1].calls) == 1


@pytest.mark.parametrize("value", [0, -1, True, False, 1.5, "1", None])
def test_invalid_default_top_k_rejected_without_calls(
    ports: tuple[FakeEmbeddings, FakeReader], value: Any
) -> None:
    with pytest.raises(ValueError, match="top_k"):
        make_retriever(ports, value)
    assert not ports[0].queries and not ports[1].calls


@pytest.mark.parametrize("value", [0, -1, True, False, 1.5, "1"])
def test_invalid_override_rejected_without_calls(
    ports: tuple[FakeEmbeddings, FakeReader], value: Any
) -> None:
    with pytest.raises(ValueError, match="top_k"):
        make_retriever(ports).retrieve(query="consulta", filters=knowledge_filter(), top_k=value)
    assert not ports[0].queries and not ports[1].calls


@pytest.mark.parametrize("query", ["", " \n\t", None, 1, True])
def test_invalid_query_rejected_without_calls(
    ports: tuple[FakeEmbeddings, FakeReader], query: Any
) -> None:
    with pytest.raises(ValueError, match="consulta"):
        make_retriever(ports).retrieve(query=query, filters=knowledge_filter())
    assert not ports[0].queries and not ports[1].calls


@pytest.mark.parametrize(
    ("field", "value"),
    [("tenant_id", ""), ("patient_id", None), ("source_id", "secreto"),
     ("collection", "invalida"), ("tenant_id", 123)],
)
def test_mutated_filter_rejected_without_calls_or_values(
    ports: tuple[FakeEmbeddings, FakeReader], field: str, value: object
) -> None:
    filters = memory_filter()
    setattr(filters, field, value)
    with pytest.raises(ValueError, match="Filtro") as caught:
        make_retriever(ports).retrieve(query="consulta", filters=filters)
    assert "secreto" not in str(caught.value)
    assert not ports[0].queries and not ports[1].calls


@pytest.mark.parametrize("filters", [None, {}, "filtro"])
def test_filter_type_rejected_before_calls(
    ports: tuple[FakeEmbeddings, FakeReader], filters: Any
) -> None:
    with pytest.raises(TypeError, match="Filtro"):
        make_retriever(ports).retrieve(query="consulta", filters=filters)
    assert not ports[0].queries and not ports[1].calls


@pytest.mark.parametrize(
    "vector", [[], [True], ["1"], [None], [float("nan")], [float("inf")], [10**400]]
)
def test_invalid_embedding_stops_before_reader(
    ports: tuple[FakeEmbeddings, FakeReader], vector: Any
) -> None:
    ports[0].vector = vector
    with pytest.raises((ValueError, TypeError), match="vector"):
        make_retriever(ports).retrieve(query="consulta", filters=knowledge_filter())
    assert ports[0].queries == ["consulta"]
    assert ports[0].document_calls == 0
    assert not ports[1].calls


@pytest.mark.parametrize(
    "bad_match",
    [
        memory_match(tenant_id="otro-tenant"),
        memory_match(patient_id="otro-paciente"),
        memory_match(source_id="fuente"),
        VectorMatch("id", "texto", {"tenant_id": "tenant-sintetico", "patient_id": "paciente-sintetico"}, 0.1),
    ],
)
def test_memory_rejects_entire_batch_after_valid_row(
    ports: tuple[FakeEmbeddings, FakeReader], bad_match: VectorMatch
) -> None:
    ports[1].matches = [memory_match(), bad_match]
    with pytest.raises(ValueError) as caught:
        make_retriever(ports).retrieve(query="consulta", filters=memory_filter())
    assert "Nota sintética" not in str(caught.value)
    assert "paciente-sintetico" not in str(caught.value)


def test_reader_mutation_cannot_change_expected_scope(
    ports: tuple[FakeEmbeddings, FakeReader]
) -> None:
    ports[1].mutate_scope = True
    ports[1].matches = [memory_match(tenant_id="otro-tenant", patient_id="otro-paciente")]
    filters = memory_filter()
    with pytest.raises(ValueError, match="ámbito"):
        make_retriever(ports).retrieve(query="consulta", filters=filters)
    assert filters == memory_filter()


@pytest.mark.parametrize(
    "bad_match",
    [
        knowledge_match(source_id="otra-fuente"),
        knowledge_match(source_version="v2"),
        knowledge_match(tenant_id="tenant"),
        VectorMatch("id", "texto", {"source_id": "fuente-sintetica", "source_version": "v1"}, 0.1),
    ],
)
def test_knowledge_rejects_wrong_scope_or_incomplete_citation(
    ports: tuple[FakeEmbeddings, FakeReader], bad_match: VectorMatch
) -> None:
    ports[1].matches = [knowledge_match(), bad_match]
    with pytest.raises(ValueError) as caught:
        make_retriever(ports).retrieve(query="consulta", filters=knowledge_filter())
    assert "fuente-sintetica" not in str(caught.value)
    assert "Texto sintético" not in str(caught.value)


@pytest.mark.parametrize("distance", [True, "1", float("nan"), float("inf"), 10**400])
def test_invalid_distance_rejected_without_values(
    ports: tuple[FakeEmbeddings, FakeReader], distance: Any
) -> None:
    match = knowledge_match()
    ports[1].matches = [VectorMatch(match.record_id, match.text, match.metadata, distance)]
    with pytest.raises((ValueError, TypeError)) as caught:
        make_retriever(ports).retrieve(query="consulta", filters=knowledge_filter())
    assert match.text not in str(caught.value)
    assert match.record_id not in str(caught.value)


def test_more_than_top_k_rejected(ports: tuple[FakeEmbeddings, FakeReader]) -> None:
    ports[1].matches = [knowledge_match(), knowledge_match()]
    with pytest.raises(ValueError, match="Respuesta vectorial"):
        make_retriever(ports).retrieve(query="consulta", filters=knowledge_filter(), top_k=1)


@pytest.mark.parametrize("failing_port", ["embedding", "reader"])
def test_port_error_propagates_without_retry(
    ports: tuple[FakeEmbeddings, FakeReader], failing_port: str
) -> None:
    error = RuntimeError("fallo sintético")
    if failing_port == "embedding":
        ports[0].error = error
    else:
        ports[1].error = error
    with pytest.raises(RuntimeError) as caught:
        make_retriever(ports).retrieve(query="consulta", filters=knowledge_filter())
    assert caught.value is error
    assert len(ports[0].queries) == 1
    assert len(ports[1].calls) == (failing_port == "reader")
    assert ports[0].document_calls == 0
