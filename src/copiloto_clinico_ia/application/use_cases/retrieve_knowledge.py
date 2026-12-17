from copiloto_clinico_ia.application.dto.retrieval import RetrieveKnowledgeResult
from copiloto_clinico_ia.application.policies.citations import build_citations
from copiloto_clinico_ia.application.policies.retrieval_filters import build_knowledge_filter
from copiloto_clinico_ia.application.ports.retrieval import ChunkRetriever


class RetrieveKnowledge:
    """Caso de uso de recuperación documental restringido a `knowledge_base`."""

    def __init__(self, *, retriever: ChunkRetriever) -> None:
        self._retriever = retriever

    def execute(
        self,
        *,
        query: str,
        source_id: str | None = None,
        source_version: str | None = None,
        top_k: int | None = None,
    ) -> RetrieveKnowledgeResult:
        filters = build_knowledge_filter(
            source_id=source_id,
            source_version=source_version,
        )
        result = self._retriever.retrieve(query=query, filters=filters, top_k=top_k)
        citations = build_citations(result)
        return RetrieveKnowledgeResult(result=result, citations=citations)
