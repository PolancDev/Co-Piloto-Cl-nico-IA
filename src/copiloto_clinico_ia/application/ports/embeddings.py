from collections.abc import Sequence
from typing import Protocol


class EmbeddingProvider(Protocol):
    """Puerto para generar vectores de documentos y consultas con un mismo modelo configurado."""

    @property
    def embedding_model_name(self) -> str:
        """Identificador del modelo configurado para generar vectores de documentos y consultas."""
        ...

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Codifica los textos indexados como vectores de documentos."""
        ...

    def embed_query(self, query: str) -> list[float]:
        """Codifica una consulta de búsqueda con la estrategia de consultas del modelo."""
        ...
