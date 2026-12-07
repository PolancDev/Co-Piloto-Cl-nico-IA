import pytest
from pydantic import ValidationError

from copiloto_clinico_ia.application.dto.retrieval import RetrievalResult, RetrievedChunk


def knowledge_chunk(**overrides: object) -> dict[str, object]:
    values: dict[str, object] = {
        "chunk_id": "SYN-001-0001",
        "text": "Texto sintético",
        "distance": 0.25,
        "collection": "knowledge_base",
        "source_id": "SYN-001",
        "title": "Documento sintético",
        "section": "3.2",
        "page": 4,
        "source_version": "1.0",
    }
    values.update(overrides)
    return values


def test_retrieved_chunk_keeps_citation_fields_distance_and_source_version() -> None:
    chunk = RetrievedChunk.model_validate(knowledge_chunk())

    assert chunk.distance == 0.25
    assert chunk.source_version == "1.0"
    assert chunk.section == "3.2"
    assert chunk.page == 4
    assert "cita" in (RetrievedChunk.__doc__ or "")
    assert "reproducibilidad" in (RetrievalResult.__doc__ or "")


@pytest.mark.parametrize(
    "missing_field",
    ["source_id", "title", "section", "page", "source_version"],
)
def test_knowledge_chunk_requires_citation_provenance(missing_field: str) -> None:
    fields = knowledge_chunk()
    fields[missing_field] = None

    with pytest.raises(ValidationError, match="requiere procedencia de cita"):
        RetrievedChunk.model_validate(fields)


def test_patient_memory_chunk_requires_tenant_patient_and_session_scope() -> None:
    with pytest.raises(ValidationError, match="requiere aislamiento y sesión"):
        RetrievedChunk(
            chunk_id="memory-001",
            text="Nota sintética",
            distance=0.3,
            collection="patient_memory",
        )

    chunk = RetrievedChunk(
        chunk_id="memory-001",
        text="Nota sintética",
        distance=0.3,
        collection="patient_memory",
        tenant_id="tenant-synthetic",
        patient_id="patient-synthetic",
        session_id="session-synthetic",
    )
    assert chunk.session_id == "session-synthetic"


@pytest.mark.parametrize("distance", [float("nan"), float("inf"), float("-inf")])
def test_retrieved_chunk_rejects_non_finite_distance(distance: float) -> None:
    with pytest.raises(ValidationError):
        RetrievedChunk.model_validate(knowledge_chunk(distance=distance))


def test_retrieval_result_requires_consistent_scope_and_respects_top_k() -> None:
    chunk = RetrievedChunk.model_validate(knowledge_chunk())
    result = RetrievalResult(
        query="consulta sintética",
        collection="knowledge_base",
        top_k=1,
        retrieval_version="retrieval-v1",
        chunks=[chunk],
    )

    assert result.chunks == [chunk]
    assert result.retrieval_version == "retrieval-v1"
    with pytest.raises(ValidationError, match="más elementos que top_k"):
        RetrievalResult(
            query="consulta sintética",
            collection="knowledge_base",
            top_k=1,
            retrieval_version="retrieval-v1",
            chunks=[chunk, chunk],
        )

    with pytest.raises(ValidationError, match="Todos los chunks"):
        RetrievalResult(
            query="consulta sintética",
            collection="patient_memory",
            top_k=2,
            retrieval_version="retrieval-v1",
            chunks=[chunk],
        )


def test_retrieval_result_requires_non_empty_retrieval_version() -> None:
    chunk = RetrievedChunk.model_validate(knowledge_chunk())
    result = {
        "query": "consulta sintética",
        "collection": "knowledge_base",
        "top_k": 1,
        "chunks": [chunk],
    }

    with pytest.raises(ValidationError, match="retrieval_version"):
        RetrievalResult.model_validate(result)

    for version in ("", "   "):
        with pytest.raises(ValidationError, match="retrieval_version"):
            RetrievalResult.model_validate({**result, "retrieval_version": version})
