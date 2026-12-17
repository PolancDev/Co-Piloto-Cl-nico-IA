"""Composición del banco documental sintético de fase 2."""

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from copiloto_clinico_ia.application.policies.chunking import TextChunker
from copiloto_clinico_ia.application.policies.citations import build_citations
from copiloto_clinico_ia.application.policies.retrieval_filters import build_knowledge_filter
from copiloto_clinico_ia.application.policies.source_manifests import validate_manifest
from copiloto_clinico_ia.application.services.retrieval import RETRIEVAL_VERSION, VectorRetriever
from copiloto_clinico_ia.application.use_cases.ingest_document import VectorIngestionPipeline
from copiloto_clinico_ia.domain.entities.knowledge import Document
from copiloto_clinico_ia.domain.value_objects.source_manifest import (
    Manifest,
    ManifestValidationError,
)
from copiloto_clinico_ia.infrastructure.embeddings.sentence_transformer import (
    SentenceTransformerProvider,
)
from copiloto_clinico_ia.infrastructure.knowledge.source_loader import (
    Sha256FileHasher,
    compute_sha256,
)
from copiloto_clinico_ia.infrastructure.persistence.vector.chroma import ChromaVectorStore
from copiloto_clinico_ia.settings import Settings

REPO_ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = REPO_ROOT / "data/knowledge/manifest.evaluation.json"
MARKER_NAME = "rag-bench-complete.json"
COLLECTION_NAME = "rag_evaluation_v1"
EXPECTED_SOURCES = {
    "ansiedad_evaluacion_test.md": "SYN-PSY-ANX-001",
    "depresion_actividades_test.md": "SYN-PSY-DEP-001",
    "estres_laboral_test.md": "SYN-PSY-WRK-001",
}


@dataclass(frozen=True)
class Source:
    """Documento validado antes de iniciar la indexación."""

    path: Path
    manifest: Manifest
    document: Document


def preflight(manifest_path: Path = MANIFEST_PATH) -> tuple[str, list[Source]]:
    """Verifica el corpus completo sin crear adaptadores ni escribir archivos."""
    raw_bytes = manifest_path.read_bytes()
    raw = json.loads(raw_bytes)
    if not isinstance(raw, dict) or raw.get("version") != "1":
        raise ManifestValidationError("Versión de manifiesto inválida.")
    documents = raw.get("documents")
    if not isinstance(documents, list) or len(documents) != len(EXPECTED_SOURCES):
        raise ManifestValidationError("El manifiesto debe contener las tres fuentes sintéticas.")
    expected_dir = manifest_path.parent.resolve() / "synthetic_studies"
    source_dir = expected_dir.resolve()
    if source_dir != expected_dir:
        raise ManifestValidationError("El directorio sintético no puede redirigirse.")
    seen_paths: set[Path] = set()
    seen_ids: set[str] = set()
    sources: list[Source] = []
    for item in documents:
        if not isinstance(item, dict):
            raise ManifestValidationError("Documento de manifiesto inválido.")
        relative = item.get("path")
        if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
            raise ManifestValidationError("Ruta de fuente inválida.")
        path = (manifest_path.parent / relative).resolve()
        if path.parent != source_dir or path.suffix.lower() != ".md":
            raise ManifestValidationError("Solo se admiten Markdown del corpus sintético.")
        manifest = Manifest.from_dict(item)
        if (
            path.name not in EXPECTED_SOURCES
            or EXPECTED_SOURCES[path.name] != manifest.source_id
            or manifest.version != "0.1.0"
            or not isinstance(item.get("owner"), str)
            or not item["owner"].strip()
        ):
            raise ManifestValidationError("Identidad o autoría de fuente inválida.")
        if path in seen_paths or manifest.source_id in seen_ids:
            raise ManifestValidationError("Fuente duplicada.")
        validate_manifest(manifest, hasher=Sha256FileHasher(), source_file_path=path)
        content_bytes = path.read_bytes()
        if hashlib.sha256(content_bytes).hexdigest() != manifest.sha256:
            raise ManifestValidationError("La fuente cambió durante la validación.")
        content = content_bytes.decode("utf-8")
        if not content.strip():
            raise ManifestValidationError("La fuente no puede estar vacía.")
        seen_paths.add(path)
        seen_ids.add(manifest.source_id)
        sources.append(Source(path, manifest, Document(manifest.source_id, manifest.title, content)))
    return hashlib.sha256(raw_bytes).hexdigest(), sources


def _settings(index_dir: Path) -> Settings:
    configured = Settings()
    return Settings(
        embedding_model_name=configured.embedding_model_name,
        retrieval_top_k=configured.retrieval_top_k,
        vector_store_path=index_dir,
        knowledge_collection_name=COLLECTION_NAME,
        patient_memory_collection_name="rag_evaluation_unused_memory",
    )


def index(*, index_dir: Path, manifest_path: Path = MANIFEST_PATH) -> dict[str, object]:
    """Indexa el corpus en un directorio nuevo y marca únicamente el éxito completo."""
    manifest_hash, sources = preflight(manifest_path)
    if index_dir.exists():
        raise FileExistsError("El índice ya existe; usa un directorio nuevo.")
    settings = _settings(index_dir)
    index_dir.mkdir(parents=True, exist_ok=False)
    embeddings = SentenceTransformerProvider(settings)
    store = ChromaVectorStore(settings)
    pipeline = VectorIngestionPipeline(
        embedding_provider=embeddings,
        vector_writer=store,
        chunker=TextChunker(chunk_size=600, chunk_overlap=100),
        hasher=Sha256FileHasher(),
    )
    counts: dict[str, int] = {}
    for source in sources:
        result = pipeline.ingest_document(
            source.manifest, source.document, source_file_path=source.path
        )
        if result.chunks_indexed <= 0:
            raise ValueError("Una fuente no produjo fragmentos; usa un índice nuevo.")
        counts[source.manifest.source_id] = result.chunks_indexed
    marker: dict[str, object] = {
        "manifest_version": "1",
        "manifest_sha256": manifest_hash,
        "embedding_model_name": settings.embedding_model_name,
        "retrieval_version": RETRIEVAL_VERSION,
        "chunk_size": 600,
        "chunk_overlap": 100,
        "collection": COLLECTION_NAME,
        "chunks": counts,
    }
    temporary_marker = index_dir / (MARKER_NAME + ".tmp")
    with temporary_marker.open("x", encoding="utf-8", newline="\n") as file:
        json.dump(marker, file, ensure_ascii=False, indent=2)
        file.write("\n")
    temporary_marker.replace(index_dir / MARKER_NAME)
    return marker


def validate_index(*, index_dir: Path, manifest_path: Path = MANIFEST_PATH) -> dict[str, object]:
    """Comprueba el marcador antes de crear adaptadores."""
    marker_path = index_dir / MARKER_NAME
    if not marker_path.is_file():
        raise ValueError("Índice incompleto o inexistente; usa un índice nuevo.")
    marker = json.loads(marker_path.read_text(encoding="utf-8"))
    settings = _settings(index_dir)
    if (
        not isinstance(marker, dict)
        or marker.get("manifest_version") != "1"
        or marker.get("manifest_sha256") != compute_sha256(manifest_path)
        or marker.get("embedding_model_name") != settings.embedding_model_name
        or marker.get("retrieval_version") != RETRIEVAL_VERSION
        or marker.get("chunk_size") != 600
        or marker.get("chunk_overlap") != 100
        or marker.get("collection") != COLLECTION_NAME
    ):
        raise ValueError("Índice incompatible; crea un índice nuevo.")
    return marker


def create_retriever(*, index_dir: Path, manifest_path: Path = MANIFEST_PATH) -> VectorRetriever:
    """Compone un recuperador para un índice completo."""
    validate_index(index_dir=index_dir, manifest_path=manifest_path)
    settings = _settings(index_dir)
    embeddings = SentenceTransformerProvider(settings)
    store = ChromaVectorStore(settings)
    return VectorRetriever(
        embedding_provider=embeddings, vector_reader=store, default_top_k=settings.retrieval_top_k
    )


def search(
    *, index_dir: Path, query: str, top_k: int | None = None, manifest_path: Path = MANIFEST_PATH
) -> dict[str, object]:
    """Consulta un índice completo y devuelve fragmentos y citas documentales."""
    retriever = create_retriever(index_dir=index_dir, manifest_path=manifest_path)
    result = retriever.retrieve(query=query, filters=build_knowledge_filter(), top_k=top_k)
    citations = []
    for citation in build_citations(result):
        values = asdict(citation)
        values["pagina_indexada_no_fisica"] = values.pop("page")
        citations.append(values)
    return {
        "query": result.query,
        "top_k": result.top_k,
        "retrieval_version": result.retrieval_version,
        "chunks": [
            {
                "chunk_id": chunk.chunk_id,
                "text": chunk.text,
                "distance": chunk.distance,
                "source_id": chunk.source_id,
                "source_version": chunk.source_version,
            }
            for chunk in result.chunks
        ],
        "citations": citations,
    }
