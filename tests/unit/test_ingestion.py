from collections.abc import Sequence
from pathlib import Path

import pytest
import yaml

from copiloto_clinico_ia.application.policies.chunking import TextChunker
from copiloto_clinico_ia.application.policies.source_manifests import validate_manifest
from copiloto_clinico_ia.application.ports.vector_store import VectorRecord
from copiloto_clinico_ia.application.use_cases.ingest_document import VectorIngestionPipeline
from copiloto_clinico_ia.domain.entities.knowledge import Chunk, Document
from copiloto_clinico_ia.domain.value_objects.source_manifest import (
    Manifest,
    ManifestValidationError,
    UnauthorizedSourceError,
)
from copiloto_clinico_ia.infrastructure.knowledge.source_loader import (
    compute_sha256,
    load_manifest_from_yaml,
)

VALID_SHA256 = "a" * 64


class FakeHasher:
    """Verificador SHA-256 determinista para pruebas sin leer archivos."""

    def __init__(self, digest: str = "b" * 64) -> None:
        self.digest = digest
        self.paths: list[str | Path] = []

    def compute_sha256(self, file_path: str | Path) -> str:
        self.paths.append(file_path)
        return self.digest


def make_manifest(**overrides: object) -> Manifest:
    values: dict[str, object] = {
        "source_id": "SYN-TEST-001",
        "title": "Documento sintetico",
        "version": "1.0",
        "license": "Uso de pruebas",
        "sha256": VALID_SHA256,
        "allowed_for_indexing": True,
    }
    values.update(overrides)
    return Manifest(**values)  # type: ignore[arg-type]


class FakeEmbeddingProvider:
    embedding_model_name = "fake-model"

    def __init__(self, vectors: list[list[float]] | None = None) -> None:
        self.vectors = vectors
        self.calls: list[list[str]] = []

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        if self.vectors is not None:
            return self.vectors
        return [[float(index + 1), 0.25] for index, _ in enumerate(texts)]

    def embed_query(self, query: str) -> list[float]:
        return [1.0, 0.0]


class FakeVectorWriter:
    def __init__(self) -> None:
        self.upsert_calls: list[list[VectorRecord]] = []

    def upsert(
        self,
        records: Sequence[VectorRecord],
    ) -> None:
        self.upsert_calls.append(list(records))


def make_pipeline(
    embeddings: FakeEmbeddingProvider | None = None,
    writer: FakeVectorWriter | None = None,
) -> tuple[VectorIngestionPipeline, FakeEmbeddingProvider, FakeVectorWriter]:
    embedding_provider = embeddings or FakeEmbeddingProvider()
    vector_writer = writer or FakeVectorWriter()
    pipeline = VectorIngestionPipeline(
        embedding_provider=embedding_provider,
        vector_writer=vector_writer,
        chunker=TextChunker(chunk_size=100, chunk_overlap=10),
        hasher=FakeHasher(),
    )
    return pipeline, embedding_provider, vector_writer


def test_manifest_from_yaml_loads_selected_document(tmp_path: Path) -> None:
    manifest_path = tmp_path / "manifest.yaml"
    manifest_path.write_text(
        yaml.safe_dump(
            {
                "version": "1",
                "documents": [
                    {
                        "source_id": "OTHER",
                        "title": "Otro",
                        "version": "1",
                        "license": "Prueba",
                        "sha256": VALID_SHA256,
                        "allowed_for_indexing": False,
                    },
                    {
                        "source_id": "SYN-TEST-001",
                        "title": "Documento sintetico",
                        "version": "1.0",
                        "license": "Uso de pruebas",
                        "sha256": VALID_SHA256,
                        "allowed_for_indexing": True,
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    manifest = load_manifest_from_yaml(manifest_path, source_id="SYN-TEST-001")

    assert manifest.source_id == "SYN-TEST-001"
    assert manifest.version == "1.0"
    assert manifest.allowed_for_indexing is True


def test_manifest_from_yaml_requires_source_id_for_multiple_documents(tmp_path: Path) -> None:
    manifest_path = tmp_path / "manifest.yaml"
    manifest_path.write_text(
        yaml.safe_dump(
            {
                "documents": [
                    make_manifest(source_id="ONE").__dict__,
                    make_manifest(source_id="TWO").__dict__,
                ]
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ManifestValidationError, match="indica 'source_id'"):
        load_manifest_from_yaml(manifest_path)


@pytest.mark.parametrize("sha256", ["", "abc123", "g" * 64])
def test_manifest_rejects_invalid_sha256(sha256: str) -> None:
    with pytest.raises(ManifestValidationError, match="64 caracteres hexadecimales"):
        Manifest.from_dict(
            {
                "source_id": "SYN-TEST-001",
                "title": "Documento sintetico",
                "version": "1.0",
                "license": "Uso de pruebas",
                "sha256": sha256,
                "allowed_for_indexing": True,
            }
        )


def test_compute_sha256_matches_file(tmp_path: Path) -> None:
    source = tmp_path / "source.txt"
    source.write_bytes(b"contenido sintetico")

    assert compute_sha256(source) == "4afe727650bae04cbb2a9faef9954d8c284862a3680b106b60f6e1c47b286950"


def test_validate_manifest_rejects_missing_file_when_hash_verification_is_enabled() -> None:
    with pytest.raises(ManifestValidationError, match="source_file_path"):
        validate_manifest(make_manifest(), verify_hash=True)


def test_validate_manifest_rejects_missing_hasher_when_hash_verification_is_enabled(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source.txt"
    source.write_text("contenido sintético", encoding="utf-8")

    with pytest.raises(ManifestValidationError, match="hasher"):
        validate_manifest(make_manifest(), source_file_path=source, verify_hash=True)


def test_validate_manifest_rejects_hash_mismatch(tmp_path: Path) -> None:
    source = tmp_path / "source.txt"
    source.write_text("otro contenido", encoding="utf-8")

    with pytest.raises(ManifestValidationError, match="no coincide"):
        validate_manifest(
            make_manifest(),
            hasher=FakeHasher(),
            source_file_path=source,
            verify_hash=True,
        )


def test_unauthorized_manifest_is_rejected_before_embedding_or_upsert() -> None:
    pipeline, embedder, writer = make_pipeline()
    document = Document(source_id="SYN-TEST-001", title="Sintético", content="texto")

    with pytest.raises(UnauthorizedSourceError, match="Ingesta rechazada"):
        pipeline.ingest_document(
            manifest=make_manifest(allowed_for_indexing=False),
            document=document,
            verify_hash=False,
        )

    assert embedder.calls == []
    assert writer.upsert_calls == []


def test_hash_mismatch_is_rejected_before_embedding_or_upsert(tmp_path: Path) -> None:
    source = tmp_path / "source.txt"
    source.write_text("contenido sintético distinto", encoding="utf-8")
    pipeline, embedder, writer = make_pipeline()

    with pytest.raises(ManifestValidationError, match="no coincide"):
        pipeline.ingest_document(
            manifest=make_manifest(),
            document=Document(source_id="SYN-TEST-001", title="Sintético", content="texto"),
            source_file_path=source,
        )

    assert embedder.calls == []
    assert writer.upsert_calls == []


def test_pipeline_chunks_embeds_and_upserts_with_source_version_metadata() -> None:
    pipeline, embedder, writer = make_pipeline()
    document = Document(
        source_id="SYN-TEST-001",
        title="Documento sintetico",
        content="",
        pages={1: "3.2 Ansiedad evaluativa\nTexto sintetico breve."},
    )

    result = pipeline.ingest_document(
        manifest=make_manifest(),
        document=document,
        verify_hash=False,
    )

    assert result.source_id == "SYN-TEST-001"
    assert result.source_version == "1.0"
    assert result.collection_name == "knowledge_base"
    assert result.chunks_indexed == 1
    assert embedder.calls == [["3.2 Ansiedad evaluativa\nTexto sintetico breve."]]
    assert len(writer.upsert_calls) == 1
    records = writer.upsert_calls[0]
    assert len(records) == 1
    record = records[0]
    assert record.record_id == "SYN-TEST-001-0001"
    assert record.embedding == [1.0, 0.25]
    assert record.metadata["source_version"] == "1.0"
    assert "version" not in record.metadata
    assert record.metadata["section"] == "3.2"
    assert record.metadata["page"] == 1


def test_pipeline_rejects_document_source_id_mismatch_before_embedding_or_upsert() -> None:
    pipeline, embedder, writer = make_pipeline()

    with pytest.raises(ManifestValidationError, match="no coincide"):
        pipeline.ingest_document(
            manifest=make_manifest(),
            document=Document(source_id="OTHER", title="Otro", content="Texto"),
            verify_hash=False,
        )

    assert embedder.calls == []
    assert writer.upsert_calls == []


@pytest.mark.parametrize(
    ("vectors", "message"),
    [
        ([], "Número de embeddings"),
        ([[1.0], [2.0]], "Número de embeddings"),
        ([[]], "al menos una dimensión"),
        ([[float("nan")]], "valores finitos"),
        ([[float("inf")]], "valores finitos"),
        ([["invalid"]], "valores finitos"),  # type: ignore[list-item]
    ],
)
def test_pipeline_rejects_invalid_embedding_count_format_and_values(
    vectors: list[list[float]],
    message: str,
) -> None:
    pipeline, _, writer = make_pipeline(embeddings=FakeEmbeddingProvider(vectors=vectors))

    with pytest.raises(RuntimeError, match=message):
        pipeline.ingest_document(
            manifest=make_manifest(),
            document=Document(source_id="SYN-TEST-001", title="Sintético", content="texto"),
            verify_hash=False,
        )

    assert writer.upsert_calls == []


def test_pipeline_rejects_inconsistent_embedding_dimensions() -> None:
    class TwoChunker:
        chunk_size = 10
        chunk_overlap = 2

        def chunk_document(self, document: Document) -> list[Chunk]:
            return [
                Chunk("SYN-TEST-001-0001", document.source_id, "first", "Intro", 1, 1),
                Chunk("SYN-TEST-001-0002", document.source_id, "second", "Intro", 1, 2),
            ]

    embedder = FakeEmbeddingProvider(vectors=[[1.0, 2.0], [3.0]])
    writer = FakeVectorWriter()
    pipeline = VectorIngestionPipeline(
        embedding_provider=embedder,
        vector_writer=writer,
        chunker=TwoChunker(),  # type: ignore[arg-type]
    )

    with pytest.raises(RuntimeError, match="misma dimensión"):
        pipeline.ingest_document(
            manifest=make_manifest(),
            document=Document(source_id="SYN-TEST-001", title="Sintético", content="texto"),
            verify_hash=False,
        )

    assert writer.upsert_calls == []


def test_pipeline_does_not_embed_or_write_for_empty_document() -> None:
    pipeline, embedder, writer = make_pipeline()

    result = pipeline.ingest_document(
        manifest=make_manifest(),
        document=Document(source_id="SYN-TEST-001", title="Vacío", content=""),
        verify_hash=False,
    )

    assert result.chunks_indexed == 0
    assert embedder.calls == []
    assert writer.upsert_calls == []


def test_pipeline_rejects_patient_memory_collection_for_ingestion() -> None:
    with pytest.raises(ValueError, match="solo admite knowledge_base"):
        VectorIngestionPipeline(
            embedding_provider=FakeEmbeddingProvider(),
            vector_writer=FakeVectorWriter(),
            collection="patient_memory",
        )
