from dataclasses import FrozenInstanceError, asdict

import pytest

from copiloto_clinico_ia.application.dto.citations import Citation
from copiloto_clinico_ia.application.dto.retrieval import RetrievalResult, RetrievedChunk
from copiloto_clinico_ia.application.policies.citations import build_citations


def knowledge_chunk(**overrides: object) -> RetrievedChunk:
    values: dict[str, object] = {
        "source_id": " fuente sintética ",
        "source_version": " v1 ",
        "chunk_id": " fragmento sintético ",
        "title": " Título sintético ",
        "section": " Sección sintética ",
        "page": 1,
        "text": "Texto sintético privado",
        "distance": 0.25,
        "collection": "knowledge_base",
    }
    values.update(overrides)
    return RetrievedChunk.model_validate(values)


def memory_chunk() -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id="memoria sintética",
        text="Texto sintético privado",
        distance=0.25,
        collection="patient_memory",
        tenant_id="tenant sintético",
        patient_id="paciente sintético",
        session_id="sesión sintética",
    )


def result(*chunks: RetrievedChunk, collection: str = "knowledge_base") -> RetrievalResult:
    return RetrievalResult.model_validate(
        {
            "query": "Consulta sintética privada",
            "collection": collection,
            "top_k": max(1, len(chunks)),
            "retrieval_version": "retrieval-v1",
            "chunks": list(chunks),
        }
    )


def assert_invalid(value: RetrievalResult) -> None:
    with pytest.raises(ValueError) as caught:
        build_citations(value)
    assert str(caught.value) == "Citación inválida"


def test_exact_mapping_preserves_page_one_and_excludes_extra_payload() -> None:
    citations = build_citations(result(knowledge_chunk()))

    assert citations == (
        Citation(
            source_id=" fuente sintética ",
            source_version=" v1 ",
            chunk_id=" fragmento sintético ",
            title=" Título sintético ",
            section=" Sección sintética ",
            page=1,
        ),
    )
    assert asdict(citations[0]) == {
        "source_id": " fuente sintética ",
        "source_version": " v1 ",
        "chunk_id": " fragmento sintético ",
        "title": " Título sintético ",
        "section": " Sección sintética ",
        "page": 1,
    }
    assert "verificada" in (Citation.__doc__ or "")


def test_citation_is_immutable() -> None:
    citation = build_citations(result(knowledge_chunk()))[0]
    with pytest.raises(FrozenInstanceError):
        citation.page = 2


def test_deduplication_keeps_first_appearance_and_ignores_text_and_distance() -> None:
    first = knowledge_chunk(chunk_id="b")
    second = knowledge_chunk(chunk_id="a")
    duplicate = knowledge_chunk(chunk_id="b", text="Otro texto sintético", distance=0.75)
    citations = build_citations(result(first, second, duplicate))
    assert tuple(c.chunk_id for c in citations) == ("b", "a")


def test_same_page_different_chunks_and_versions_are_not_deduplicated() -> None:
    citations = build_citations(
        result(
            knowledge_chunk(chunk_id="a", source_version="v1", page=1),
            knowledge_chunk(chunk_id="b", source_version="v1", page=1),
            knowledge_chunk(chunk_id="a", source_version="v2", page=1),
        )
    )
    assert tuple((c.chunk_id, c.source_version, c.page) for c in citations) == (
        ("a", "v1", 1),
        ("b", "v1", 1),
        ("a", "v2", 1),
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [("title", "Otro título"), ("section", "Otra sección"), ("page", 2)],
)
def test_conflicting_citation_metadata_rejects_entire_result(field: str, value: object) -> None:
    first = knowledge_chunk()
    conflict = knowledge_chunk(**{field: value})
    assert_invalid(result(first, conflict))


def test_empty_knowledge_result_returns_empty_tuple() -> None:
    assert build_citations(result()) == ()


@pytest.mark.parametrize("with_chunk", [False, True])
def test_patient_memory_rejected_including_empty(with_chunk: bool) -> None:
    chunks = (memory_chunk(),) if with_chunk else ()
    assert_invalid(result(*chunks, collection="patient_memory"))


def test_mutated_result_collection_is_rejected() -> None:
    retrieval = result(knowledge_chunk())
    retrieval.collection = "patient_memory"
    assert_invalid(retrieval)


def test_mixed_collections_after_mutation_are_rejected() -> None:
    retrieval = result(knowledge_chunk())
    retrieval.chunks.append(memory_chunk())
    assert_invalid(retrieval)


def test_mutated_chunk_collection_is_rejected() -> None:
    chunk = knowledge_chunk()
    retrieval = result(chunk)
    chunk.collection = "patient_memory"
    assert_invalid(retrieval)


@pytest.mark.parametrize("field", ["tenant_id", "patient_id", "session_id"])
@pytest.mark.parametrize("value", ["identificador sintético", "", 0])
def test_patient_scope_metadata_rejected_even_on_mutated_document(
    field: str, value: object
) -> None:
    chunk = knowledge_chunk()
    retrieval = result(chunk)
    setattr(chunk, field, value)
    assert_invalid(retrieval)


@pytest.mark.parametrize("field", ["source_id", "source_version", "chunk_id", "title", "section"])
@pytest.mark.parametrize("value", [None, "", " \t\n ", 123, True])
def test_mutated_invalid_citation_text_is_rejected(field: str, value: object) -> None:
    chunk = knowledge_chunk()
    retrieval = result(chunk)
    setattr(chunk, field, value)
    assert_invalid(retrieval)


@pytest.mark.parametrize("value", [None, 0, -1, True, False, 1.5, "1"])
def test_mutated_invalid_page_is_rejected(value: object) -> None:
    chunk = knowledge_chunk()
    retrieval = result(chunk)
    chunk.page = value
    assert_invalid(retrieval)
