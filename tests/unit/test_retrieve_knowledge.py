from collections.abc import Callable

import pytest
from pydantic import ValidationError

from copiloto_clinico_ia.application.dto.citations import Citation
from copiloto_clinico_ia.application.dto.retrieval import RetrievalResult, RetrievedChunk
from copiloto_clinico_ia.application.use_cases.retrieve_knowledge import RetrieveKnowledge
from copiloto_clinico_ia.domain.value_objects.retrieval_filter import RetrievalFilter


def knowledge_chunk() -> RetrievedChunk:
    return RetrievedChunk.model_validate(
        {
            "chunk_id": "GUIDE-001-0001",
            "text": "Texto sintético",
            "distance": 0.25,
            "collection": "knowledge_base",
            "source_id": "GUIDE-001",
            "title": "Guía sintética",
            "section": "3.2",
            "page": 1,
            "source_version": "1.0",
        }
    )


def knowledge_result(
    *,
    chunks: list[RetrievedChunk] | None = None,
    top_k: int = 5,
) -> RetrievalResult:
    return RetrievalResult.model_validate(
        {
            "query": "consulta sintética",
            "collection": "knowledge_base",
            "top_k": top_k,
            "retrieval_version": "retrieval-v1",
            "chunks": [knowledge_chunk()] if chunks is None else chunks,
        }
    )


def memory_result() -> RetrievalResult:
    chunk = RetrievedChunk.model_validate(
        {
            "chunk_id": "memoria-sintética",
            "text": "Nota sintética",
            "distance": 0.5,
            "collection": "patient_memory",
            "tenant_id": "tenant-sintético",
            "patient_id": "paciente-sintético",
            "session_id": "sesión-sintética",
        }
    )
    return RetrievalResult.model_validate(
        {
            "query": "consulta sintética",
            "collection": "patient_memory",
            "top_k": 5,
            "retrieval_version": "retrieval-v1",
            "chunks": [chunk],
        }
    )


def invalid_citation_result() -> RetrievalResult:
    result = knowledge_result()
    result.chunks[0].source_id = None
    return result


class FakeRetriever:
    def __init__(
        self,
        *,
        result: RetrievalResult | None = None,
        error: Exception | None = None,
    ) -> None:
        self.result = knowledge_result() if result is None else result
        self.error = error
        self.calls: list[tuple[str, RetrievalFilter, int | None]] = []

    def retrieve(
        self,
        *,
        query: str,
        filters: RetrievalFilter,
        top_k: int | None = None,
    ) -> RetrievalResult:
        self.calls.append((query, filters, top_k))
        if self.error is not None:
            raise self.error
        return self.result


def test_builds_knowledge_filter_forwards_query_and_returns_citations() -> None:
    retriever = FakeRetriever()
    use_case = RetrieveKnowledge(retriever=retriever)

    output = use_case.execute(query="ansiedad")

    assert len(retriever.calls) == 1
    query, filters, top_k = retriever.calls[0]
    assert query == "ansiedad"
    assert top_k is None
    assert filters.collection == "knowledge_base"
    assert filters.source_id is None
    assert filters.source_version is None
    assert filters.tenant_id is None
    assert filters.patient_id is None
    assert not hasattr(filters, "session_id")
    assert output.result is retriever.result
    assert output.citations == (
        Citation(
            source_id="GUIDE-001",
            source_version="1.0",
            chunk_id="GUIDE-001-0001",
            title="Guía sintética",
            section="3.2",
            page=1,
        ),
    )


def test_forwards_source_id_and_source_version_to_filter() -> None:
    retriever = FakeRetriever()
    use_case = RetrieveKnowledge(retriever=retriever)

    use_case.execute(query="ansiedad", source_id="GUIDE-001", source_version="v2")

    assert len(retriever.calls) == 1
    filters = retriever.calls[0][1]
    assert filters.collection == "knowledge_base"
    assert filters.source_id == "GUIDE-001"
    assert filters.source_version == "v2"
    assert filters.tenant_id is None
    assert filters.patient_id is None


def test_source_version_without_source_id_is_rejected_before_retriever() -> None:
    retriever = FakeRetriever()
    use_case = RetrieveKnowledge(retriever=retriever)

    with pytest.raises(ValidationError, match="source_version requiere source_id"):
        use_case.execute(query="ansiedad", source_version="v2")

    assert retriever.calls == []


def test_forwards_top_k_when_provided_and_none_when_omitted() -> None:
    retriever = FakeRetriever()
    use_case = RetrieveKnowledge(retriever=retriever)

    use_case.execute(query="ansiedad")
    use_case.execute(query="ansiedad", top_k=3)

    assert [call[2] for call in retriever.calls] == [None, 3]


def test_empty_result_is_success_with_empty_citations() -> None:
    retriever = FakeRetriever(result=knowledge_result(chunks=[]))
    use_case = RetrieveKnowledge(retriever=retriever)

    output = use_case.execute(query="ansiedad")

    assert output.result.chunks == []
    assert output.citations == ()


def test_retriever_exception_propagates_without_retry() -> None:
    error = RuntimeError("fallo sintético")
    retriever = FakeRetriever(error=error)
    use_case = RetrieveKnowledge(retriever=retriever)

    with pytest.raises(RuntimeError) as caught:
        use_case.execute(query="ansiedad")

    assert caught.value is error
    assert len(retriever.calls) == 1


@pytest.mark.parametrize(
    "result_factory",
    [memory_result, invalid_citation_result],
)
def test_non_citable_result_fails_with_value_error(
    result_factory: Callable[[], RetrievalResult],
) -> None:
    retriever = FakeRetriever(result=result_factory())
    use_case = RetrieveKnowledge(retriever=retriever)

    with pytest.raises(ValueError, match="Citación inválida"):
        use_case.execute(query="ansiedad")
