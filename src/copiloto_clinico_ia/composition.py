"""Composición del runtime de aplicación con adaptadores de infraestructura."""

from dataclasses import dataclass

from copiloto_clinico_ia.application.ports.embeddings import EmbeddingProvider
from copiloto_clinico_ia.application.ports.vector_store import VectorStoreReader
from copiloto_clinico_ia.application.services.retrieval import VectorRetriever
from copiloto_clinico_ia.application.use_cases.retrieve_knowledge import RetrieveKnowledge
from copiloto_clinico_ia.infrastructure.embeddings.sentence_transformer import (
    SentenceTransformerProvider,
)
from copiloto_clinico_ia.infrastructure.persistence.vector.chroma import ChromaVectorStore
from copiloto_clinico_ia.settings import Settings


@dataclass(frozen=True)
class RuntimeContainer:
    """Dependencias cableadas del runtime para la recuperación documental."""

    settings: Settings
    embedding_provider: EmbeddingProvider
    vector_reader: VectorStoreReader
    retrieve_knowledge: RetrieveKnowledge


def build_runtime(
    settings: Settings | None = None,
    *,
    embedding_provider: EmbeddingProvider | None = None,
    vector_reader: VectorStoreReader | None = None,
) -> RuntimeContainer:
    """Cablea un único proveedor de embeddings, el lector vectorial y el caso de uso."""
    configured = settings if settings is not None else Settings()
    if embedding_provider is None:
        embedding_provider = SentenceTransformerProvider(configured)
    if vector_reader is None:
        vector_reader = ChromaVectorStore(configured)
    retriever = VectorRetriever(
        embedding_provider=embedding_provider,
        vector_reader=vector_reader,
        default_top_k=configured.retrieval_top_k,
    )
    retrieve_knowledge = RetrieveKnowledge(retriever=retriever)
    return RuntimeContainer(
        settings=configured,
        embedding_provider=embedding_provider,
        vector_reader=vector_reader,
        retrieve_knowledge=retrieve_knowledge,
    )
