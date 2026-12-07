from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from copiloto_clinico_ia.ai.rag.chunking import Chunk, Document, TextChunker
from copiloto_clinico_ia.application.ports.embeddings import EmbeddingProvider
from copiloto_clinico_ia.application.ports.vector_store import (
    MetadataValue,
    VectorCollection,
    VectorRecord,
    VectorStoreWriter,
)


class UnauthorizedSourceError(PermissionError):
    """Se lanza cuando una fuente no está autorizada para indexación."""


class ManifestValidationError(ValueError):
    """Se lanza cuando el manifiesto es inválido o no coincide con el archivo."""


@dataclass
class Manifest:
    """Metadatos de gobernanza y trazabilidad de una fuente documental."""

    source_id: str
    title: str
    version: str
    license: str
    sha256: str
    allowed_for_indexing: bool

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Manifest:
        required_fields = [
            "source_id",
            "title",
            "version",
            "license",
            "sha256",
            "allowed_for_indexing",
        ]
        missing = [field for field in required_fields if field not in data]
        if missing:
            raise ManifestValidationError(
                f"Faltan campos obligatorios en el manifiesto: {', '.join(missing)}"
            )

        sha256 = str(data["sha256"]).strip().lower()
        if not re.fullmatch(r"[0-9a-f]{64}", sha256):
            raise ManifestValidationError(
                "'sha256' debe contener exactamente 64 caracteres hexadecimales."
            )

        allowed = data["allowed_for_indexing"]
        if not isinstance(allowed, bool):
            raise ManifestValidationError(
                "'allowed_for_indexing' debe ser un valor booleano (true/false)."
            )

        return cls(
            source_id=str(data["source_id"]).strip(),
            title=str(data["title"]).strip(),
            version=str(data["version"]).strip(),
            license=str(data["license"]).strip(),
            sha256=sha256,
            allowed_for_indexing=allowed,
        )

    @classmethod
    def from_yaml(cls, yaml_path: str | Path, source_id: str | None = None) -> Manifest:
        path = Path(yaml_path)
        if not path.exists():
            raise FileNotFoundError(f"No se encontró el manifiesto: {path}")

        with path.open("r", encoding="utf-8") as file:
            raw = yaml.safe_load(file)

        if not isinstance(raw, dict):
            raise ManifestValidationError("El manifiesto YAML debe contener un objeto/diccionario.")

        documents = raw.get("documents")
        if isinstance(documents, list):
            if source_id is None:
                if len(documents) != 1:
                    raise ManifestValidationError(
                        "El manifiesto contiene varios documentos: indica 'source_id'."
                    )
                document = documents[0]
            else:
                document = next(
                    (
                        item
                        for item in documents
                        if isinstance(item, dict) and item.get("source_id") == source_id
                    ),
                    None,
                )
                if document is None:
                    raise ManifestValidationError(
                        f"No se encontró el source_id '{source_id}' en el manifiesto."
                    )

            if not isinstance(document, dict):
                raise ManifestValidationError("Cada documento del manifiesto debe ser un objeto.")
            return cls.from_dict(document)

        return cls.from_dict(raw)


def compute_sha256(file_path: str | Path) -> str:
    """Calcula el hash SHA-256 de un archivo en bloques."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"No se encontró el archivo fuente: {path}")

    hasher = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(8192), b""):
            hasher.update(block)
    return hasher.hexdigest().lower()


def validate_manifest(
    manifest: Manifest,
    source_file_path: str | Path | None = None,
    verify_hash: bool = True,
) -> None:
    """Valida coherencia del manifiesto, autorización y hash SHA-256 del documento."""
    if not manifest.source_id:
        raise ManifestValidationError("'source_id' no puede estar vacío.")
    if not manifest.title:
        raise ManifestValidationError("'title' no puede estar vacío.")
    if not manifest.version:
        raise ManifestValidationError("'version' no puede estar vacío.")
    if not manifest.license:
        raise ManifestValidationError("'license' no puede estar vacío.")
    if not manifest.sha256:
        raise ManifestValidationError("'sha256' no puede estar vacío.")
    if not re.fullmatch(r"[0-9a-f]{64}", manifest.sha256):
        raise ManifestValidationError(
            "'sha256' debe contener exactamente 64 caracteres hexadecimales."
        )

    if not manifest.allowed_for_indexing:
        raise UnauthorizedSourceError(
            f"Ingesta rechazada: la fuente '{manifest.source_id}' tiene allowed_for_indexing=false."
        )

    if verify_hash:
        if source_file_path is None:
            raise ManifestValidationError(
                "Debe proporcionarse 'source_file_path' para verificar el SHA-256."
            )
        actual_hash = compute_sha256(source_file_path)
        if actual_hash != manifest.sha256:
            raise ManifestValidationError(
                f"El SHA-256 del archivo ({actual_hash}) no coincide con el manifiesto "
                f"({manifest.sha256})."
            )


@dataclass
class IngestionResult:
    """Resumen de ingesta, con versión de fuente preservada para trazabilidad."""

    source_id: str
    source_version: str
    collection_name: str
    chunks_indexed: int
    chunk_size: int
    chunk_overlap: int


class VectorIngestionPipeline:
    """Coordina manifiesto, validación, fragmentación, vectorización y puerto de escritura."""

    def __init__(
        self,
        embedding_provider: EmbeddingProvider,
        vector_writer: VectorStoreWriter,
        chunker: TextChunker | None = None,
        collection: VectorCollection = "knowledge_base",
    ) -> None:
        if collection != "knowledge_base":
            raise ValueError("La ingesta disponible en este flujo solo admite knowledge_base.")
        self.embedding_provider = embedding_provider
        self.vector_writer = vector_writer
        self.collection = collection
        self.chunker = chunker or TextChunker(chunk_size=600, chunk_overlap=100)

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
        self.vector_writer.upsert(self.collection, records) # type: ignore

        return IngestionResult(
            source_id=manifest.source_id,
            source_version=manifest.version,
            collection_name=self.collection,
            chunks_indexed=len(chunks),
            chunk_size=self.chunker.chunk_size,
            chunk_overlap=self.chunker.chunk_overlap,
        )
