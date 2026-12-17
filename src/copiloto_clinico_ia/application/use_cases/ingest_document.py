from __future__ import annotations

import math
from pathlib import Path

from copiloto_clinico_ia.application.dto.ingestion import IngestionResult
from copiloto_clinico_ia.application.policies.chunking import TextChunker
from copiloto_clinico_ia.application.policies.source_manifests import validate_manifest
from copiloto_clinico_ia.application.ports.embeddings import EmbeddingProvider
from copiloto_clinico_ia.application.ports.knowledge_sources import SourceHasher
from copiloto_clinico_ia.application.ports.vector_store import (
    MetadataValue,
    VectorCollection,
    VectorRecord,
    VectorStoreWriter,
)
from copiloto_clinico_ia.domain.entities.knowledge import Chunk, Document
from copiloto_clinico_ia.domain.value_objects.source_manifest import (
    Manifest,
    ManifestValidationError,
)


class VectorIngestionPipeline:
    """Coordina manifiesto, validación, fragmentación, vectorización y puerto de escritura."""

    def __init__(
        self,
        embedding_provider: EmbeddingProvider,
        vector_writer: VectorStoreWriter,
        chunker: TextChunker | None = None,
        collection: VectorCollection = "knowledge_base",
        hasher: SourceHasher | None = None,
    ) -> None:
        if collection != "knowledge_base":
            raise ValueError("La ingesta disponible en este flujo solo admite knowledge_base.")
        self.embedding_provider = embedding_provider
        self.vector_writer = vector_writer
        self.collection: VectorCollection = "knowledge_base"
        self.chunker = chunker or TextChunker(chunk_size=600, chunk_overlap=100)
        self._hasher = hasher

    @staticmethod
    def _build_metadata(chunk: Chunk, manifest: Manifest) -> dict[str, MetadataValue]:
        return {
            "source_id": manifest.source_id,
            "title": manifest.title,
            "source_version": manifest.version,
            "license": manifest.license,
            "sha256": manifest.sha256,
            "section": chunk.section,
            "page": chunk.page,
            "chunk_index": chunk.chunk_index,
        }

    @staticmethod
    def _validate_embeddings(embeddings: list[list[float]], expected_count: int) -> None:
        if len(embeddings) != expected_count:
            raise RuntimeError(
                f"Número de embeddings ({len(embeddings)}) distinto al de chunks "
                f"({expected_count})."
            )
        if not embeddings or not embeddings[0]:
            raise RuntimeError("Cada embedding debe contener al menos una dimensión.")
        dimensions = len(embeddings[0])
        for vector in embeddings:
            if len(vector) != dimensions:
                raise RuntimeError("Todos los embeddings deben tener la misma dimensión.")
            if any(
                not isinstance(value, (int, float))
                or isinstance(value, bool)
                or not math.isfinite(float(value))
                for value in vector
            ):
                raise RuntimeError("Los embeddings solo pueden contener valores finitos.")

    def ingest_document(
        self,
        manifest: Manifest,
        document: Document,
        source_file_path: str | Path | None = None,
        verify_hash: bool = True,
    ) -> IngestionResult:
        validate_manifest(
            manifest=manifest,
            hasher=self._hasher,
            source_file_path=source_file_path,
            verify_hash=verify_hash,
        )

        if document.source_id != manifest.source_id:
            raise ManifestValidationError(
                f"El 'source_id' del documento ({document.source_id}) no coincide con el del "
                f"manifiesto ({manifest.source_id})."
            )

        chunks = self.chunker.chunk_document(document)
        if not chunks:
            return IngestionResult(
                source_id=manifest.source_id,
                source_version=manifest.version,
                collection_name=self.collection,
                chunks_indexed=0,
                chunk_size=self.chunker.chunk_size,
                chunk_overlap=self.chunker.chunk_overlap,
            )

        texts = [chunk.text for chunk in chunks]
        embeddings = self.embedding_provider.embed_documents(texts)
        self._validate_embeddings(embeddings, len(chunks))

        records = [
            VectorRecord(
                record_id=chunk.chunk_id,
                text=chunk.text,
                embedding=[float(value) for value in embedding],
                metadata=self._build_metadata(chunk, manifest),
            )
            for chunk, embedding in zip(chunks, embeddings, strict=True)
        ]
        self.vector_writer.upsert(records)

        return IngestionResult(
            source_id=manifest.source_id,
            source_version=manifest.version,
            collection_name=self.collection,
            chunks_indexed=len(chunks),
            chunk_size=self.chunker.chunk_size,
            chunk_overlap=self.chunker.chunk_overlap,
        )
