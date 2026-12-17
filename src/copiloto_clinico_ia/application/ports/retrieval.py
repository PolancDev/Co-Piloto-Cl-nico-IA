from typing import Protocol

from copiloto_clinico_ia.application.dto.retrieval import RetrievalResult
from copiloto_clinico_ia.domain.value_objects.retrieval_filter import RetrievalFilter


class ChunkRetriever(Protocol):
    """Puerto de recuperación de fragmentos documentales sobre un almacén vectorial."""

    def retrieve(
        self,
        *,
        query: str,
        filters: RetrievalFilter,
        top_k: int | None = None,
    ) -> RetrievalResult: ...
