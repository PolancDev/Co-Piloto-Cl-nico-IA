"""Construcción de citas documentales a partir de resultados recuperados."""

from dataclasses import dataclass

from copiloto_clinico_ia.application.dto.retrieval import RetrievalResult


@dataclass(frozen=True)
class Citation:
    """Referencia estructurada a un fragmento documental.

    La página conserva el valor indexado, que puede ser una página 1 asignada por
    defecto. No debe usarse como página física verificada sin confirmar su
    procedencia en una fase posterior.
    """

    source_id: str
    source_version: str
    chunk_id: str
    title: str
    section: str
    page: int


def _text(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Citación inválida")
    return value


def _page(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError("Citación inválida")
    return value


def build_citations(result: RetrievalResult) -> tuple[Citation, ...]:
    """Construye citas únicas en orden de aparición, o rechaza todo el resultado."""
    if result.collection != "knowledge_base":
        raise ValueError("Citación inválida")

    citations: dict[tuple[str, str, str], Citation] = {}
    for chunk in result.chunks:
        if chunk.collection != "knowledge_base" or any(
            value is not None for value in (chunk.tenant_id, chunk.patient_id, chunk.session_id)
        ):
            raise ValueError("Citación inválida")

        citation = Citation(
            source_id=_text(chunk.source_id),
            source_version=_text(chunk.source_version),
            chunk_id=_text(chunk.chunk_id),
            title=_text(chunk.title),
            section=_text(chunk.section),
            page=_page(chunk.page),
        )
        key = (citation.source_id, citation.source_version, citation.chunk_id)
        previous = citations.get(key)
        if previous is not None and previous != citation:
            raise ValueError("Citación inválida")
        citations[key] = citation

    return tuple(citations.values())
