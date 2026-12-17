"""Evaluación documental sintética, sin consultas a memoria de pacientes."""

import hashlib
import json
import math
import shutil
import statistics
import time
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol, cast

from copiloto_clinico_ia import rag_bench
from copiloto_clinico_ia.application.dto.retrieval import RetrievalResult
from copiloto_clinico_ia.application.policies.chunking import TextChunker
from copiloto_clinico_ia.application.policies.retrieval_filters import build_knowledge_filter
from copiloto_clinico_ia.domain.value_objects.retrieval_filter import RetrievalFilter

DATASET_PATH = rag_bench.REPO_ROOT / "data/evaluation/document_retrieval.v1.json"
TOP_K = 5
Key = tuple[str, str, str]


@dataclass(frozen=True)
class Reference:
    """Cita basada en el catálogo determinista."""

    source_id: str
    source_version: str
    chunk_id: str
    title: str
    section: str
    pagina_indexada_no_fisica: int

    @property
    def key(self) -> Key:
        return (self.source_id, self.source_version, self.chunk_id)


@dataclass(frozen=True)
class Case:
    """Pregunta sintética y fragmentos relevantes etiquetados manualmente."""

    id: str
    question: str
    expected: tuple[Key, ...]
    anchor: str


class Retriever(Protocol):
    def retrieve(
        self, *, query: str, filters: RetrievalFilter, top_k: int | None = None
    ) -> RetrievalResult: ...


def catalog(sources: list[rag_bench.Source]) -> dict[Key, Reference]:
    """Reconstruye citas sin consultar el ranking."""
    result: dict[Key, Reference] = {}
    chunker = TextChunker(chunk_size=600, chunk_overlap=100)
    for source in sources:
        for chunk in chunker.chunk_document(source.document):
            ref = Reference(
                source_id=chunk.source_id,
                source_version=source.manifest.version,
                chunk_id=chunk.chunk_id,
                title=source.manifest.title,
                section=chunk.section,
                pagina_indexada_no_fisica=chunk.page,
            )
            if ref.key in result:
                raise ValueError("Fragmento duplicado en el catálogo.")
            result[ref.key] = ref
    return result


def _nonempty(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("El dataset contiene texto vacío o inválido.")
    return value


def load_dataset(
    *, path: Path, manifest_hash: str, references: dict[Key, Reference]
) -> tuple[str, list[Case]]:
    """Valida identidad, etiquetas, duplicados y cobertura de las tres fuentes."""
    raw_bytes = path.read_bytes()
    data = json.loads(raw_bytes)
    if not isinstance(data, dict) or data.get("version") != "document-retrieval-v1":
        raise ValueError("Versión de dataset inválida.")
    if data.get("manifest_sha256") != manifest_hash:
        raise ValueError("El dataset no corresponde al manifiesto.")
    rows = data.get("cases")
    if not isinstance(rows, list) or len(rows) != 18:
        raise ValueError("Se requieren exactamente 18 casos positivos.")
    cases: list[Case] = []
    ids: set[str] = set()
    questions: set[str] = set()
    counts: Counter[str] = Counter()
    for row in rows:
        if not isinstance(row, dict):
            raise TypeError("Caso inválido.")
        case_id, question = _nonempty(row.get("id")), _nonempty(row.get("question"))
        anchor = _nonempty(row.get("anchor"))
        if case_id in ids or question in questions:
            raise ValueError("Caso o pregunta duplicados.")
        ids.add(case_id)
        questions.add(question)
        expected = row.get("expected")
        if not isinstance(expected, list) or not expected:
            raise ValueError("Cada caso requiere evidencia.")
        keys: list[Key] = []
        for item in expected:
            if not isinstance(item, dict) or set(item) != {"source_id", "source_version", "chunk_id"}:
                raise ValueError("Referencia inválida.")
            key = (_nonempty(item["source_id"]), _nonempty(item["source_version"]),
                   _nonempty(item["chunk_id"]))
            if key not in references or key in keys:
                raise ValueError("Referencia desconocida o duplicada.")
            keys.append(key)
        source_ids = {key[0] for key in keys}
        if len(source_ids) != 1:
            raise ValueError("Cada caso debe referirse a una sola fuente.")
        counts[next(iter(source_ids))] += 1
        cases.append(Case(case_id, question, tuple(keys), anchor))
    if counts != Counter({source_id: 6 for source_id in rag_bench.EXPECTED_SOURCES.values()}):
        raise ValueError("Se requieren seis preguntas por fuente.")
    return hashlib.sha256(raw_bytes).hexdigest(), cases


def score(expected: tuple[Key, ...], ranking: list[Key], *, k: int = TOP_K) -> tuple[float, float, float]:
    """Calcula precisión, recall y rango recíproco sin comprimir posiciones."""
    if not expected or k <= 0:
        raise ValueError("Se requieren evidencia y K positivo.")
    relevant = set(expected)
    hits = relevant.intersection(ranking[:k])
    first = next((i for i, key in enumerate(ranking[:k], 1) if key in relevant), None)
    return len(hits) / k, len(hits) / len(relevant), 1 / first if first else 0.0


def evaluate_cases(
    *, cases: list[Case], references: dict[Key, Reference], retriever: Retriever
) -> tuple[list[dict[str, object]], dict[str, object]]:
    """Evalúa cada consulta; un fallo técnico nunca se convierte en miss."""
    rows: list[dict[str, object]] = []
    values: list[tuple[float, float, float, float]] = []
    for case in cases:
        base: dict[str, object] = {
            "id": case.id, "question": case.question, "anchor": case.anchor,
            "expected": [asdict(references[key]) for key in case.expected],
        }
        start = time.perf_counter()
        try:
            result = retriever.retrieve(query=case.question, filters=build_knowledge_filter(), top_k=TOP_K)
            latency = (time.perf_counter() - start) * 1000
            if (result.collection != "knowledge_base" or result.top_k != TOP_K
                    or result.retrieval_version != rag_bench.RETRIEVAL_VERSION):
                raise ValueError("Resultado incompatible.")
            ranking: list[Key] = []
            for chunk in result.chunks:
                key = (_nonempty(chunk.source_id), _nonempty(chunk.source_version), chunk.chunk_id)
                ref = references.get(key)
                if (ref is None or chunk.title != ref.title or chunk.section != ref.section
                        or chunk.page != ref.pagina_indexada_no_fisica):
                    raise ValueError("Resultado fuera del catálogo.")
                ranking.append(key)
            precision, recall, reciprocal = score(case.expected, ranking)
            expected_set = set(case.expected)
            first = next((i for i, key in enumerate(ranking, 1) if key in expected_set), None)
            base.update({
                "status": "ok", "precision": precision, "recall": recall,
                "reciprocal_rank": reciprocal, "first_hit_rank": first, "latency_ms": latency,
                "ranking": [
                    {"rank": i, "hit": key in expected_set, **asdict(references[key])}
                    for i, key in enumerate(ranking, 1)
                ],
                "missing": [asdict(references[key]) for key in case.expected if key not in ranking],
            })
            values.append((precision, recall, reciprocal, latency))
        except Exception as exc:  # noqa: BLE001
            # Frontera por caso: preservar los demás resultados sin filtrar datos del proveedor.
            base.update({"status": "error", "error_type": type(exc).__name__})
        rows.append(base)
    rows.sort(key=lambda row: (row["status"] == "error", cast(float, row.get("recall", 0)), str(row["id"])))
    latencies = sorted(value[3] for value in values)
    metrics: dict[str, object] = {
        "valid_cases": len(values), "error_cases": len(cases) - len(values),
        "official": len(values) == len(cases) and bool(cases),
        "precision_at_k": statistics.mean(v[0] for v in values) if values else None,
        "recall_at_k": statistics.mean(v[1] for v in values) if values else None,
        "mrr_at_k": statistics.mean(v[2] for v in values) if values else None,
        "latency_median_ms": statistics.median(latencies) if values else None,
        "latency_p95_ms": latencies[math.ceil(0.95 * len(latencies)) - 1] if values else None,
    }
    return rows, metrics


def markdown(report: dict[str, object]) -> str:
    """Representa el informe legible sin rutas locales."""
    metadata = cast(dict[str, object], report["metadata"])
    metrics = cast(dict[str, object], report["metrics"])
    rows = cast(list[dict[str, object]], report["cases"])
    lines = [
        "# Baseline documental RAG v1", "",
        "Solo material sintético; no es evidencia clínica ni apto para uso clínico.", "",
        "## Configuración y métricas", "",
        "```json", json.dumps({"metadata": metadata, "metrics": metrics}, ensure_ascii=False, indent=2),
        "```", "",
        ("Precisión = aciertos únicos/K; recall = aciertos únicos/esperados; "
         "MRR = inversa del primer rango original, o cero. Agregación macro."),
        ("Latencia por consulta: `perf_counter`, incluye embedding y retrieval; excluye "
         "inicialización y reportes. P95: nearest rank (ceil(0,95 × n)); mediana habitual."),
        "Se excluyen errores técnicos de métricas exploratorias; solo es oficial sin errores.",
        ("El catálogo se etiquetó antes de consultar rankings. Página y sección son las "
         "indexadas, no necesariamente páginas físicas o encabezados reales."),
        "Cobertura pequeña (18 consultas); latencias específicas de esta máquina.", "",
        "## Casos ordenados por peor recall", "",
    ]
    for row in rows:
        lines.extend([f"### {row['id']}: {row['question']}", "", "```json",
                      json.dumps(row, ensure_ascii=False, indent=2), "```", ""])
    return "\n".join(lines)


def _file_hashes(directory: Path) -> dict[str, str]:
    """Detecta enlaces y cambios durante la copia, sin abrir el índice como base."""
    hashes: dict[str, str] = {}
    for path in directory.rglob("*"):
        if path.is_symlink():
            raise ValueError("El índice no puede contener enlaces simbólicos.")
        if path.is_file():
            hashes[path.relative_to(directory).as_posix()] = rag_bench.compute_sha256(path)
    return hashes


def run(*, index_dir: Path, output_dir: Path) -> dict[str, object]:
    """Evalúa una copia aislada del índice sin abrir el original con Chroma."""
    runtime_expected = rag_bench.REPO_ROOT / "data/runtime"
    runtime = runtime_expected.resolve()
    index_dir, output_dir = index_dir.resolve(), output_dir.resolve()
    if (runtime != runtime_expected or index_dir == runtime or output_dir == runtime
            or not index_dir.is_relative_to(runtime) or not output_dir.is_relative_to(runtime)
            or index_dir.is_relative_to(output_dir) or output_dir.is_relative_to(index_dir)):
        raise ValueError("Índice y salida deben ser directorios separados dentro de data/runtime.")
    if output_dir.exists():
        raise FileExistsError("La salida ya existe.")
    manifest_hash, sources = rag_bench.preflight()
    references = catalog(sources)
    dataset_hash, cases = load_dataset(path=DATASET_PATH, manifest_hash=manifest_hash,
                                       references=references)
    marker = rag_bench.validate_index(index_dir=index_dir)
    counts = Counter(key[0] for key in references)
    if marker.get("chunks") != dict(counts):
        raise ValueError("El marcador no coincide con el catálogo.")
    original_hashes = _file_hashes(index_dir)
    output_dir.mkdir(parents=True, exist_ok=False)
    snapshot = output_dir / "index-snapshot"
    shutil.copytree(index_dir, snapshot)
    if _file_hashes(index_dir) != original_hashes or _file_hashes(snapshot) != original_hashes:
        raise ValueError("El índice cambió durante la copia; usa una salida nueva.")
    retriever = rag_bench.create_retriever(index_dir=snapshot)
    rows, metrics = evaluate_cases(cases=cases, references=references, retriever=retriever)
    report: dict[str, object] = {
        "metadata": {
            "baseline": "document-retrieval-v1", "top_k": TOP_K,
            "manifest_sha256": manifest_hash, "dataset_sha256": dataset_hash,
            "sources": {source.manifest.source_id: {
                "version": source.manifest.version, "sha256": source.manifest.sha256
            } for source in sources},
            "embedding_model": marker["embedding_model_name"],
            "retrieval_version": marker["retrieval_version"],
            "chunking_version": "sin versión explícita (TextChunker actual)",
            "chunk_size": 600, "chunk_overlap": 100, "chunks": dict(counts),
        },
        "metrics": metrics, "cases": rows,
    }
    with (output_dir / "rag-baseline-v1.json").open("x", encoding="utf-8", newline="\n") as file:
        json.dump(report, file, ensure_ascii=False, indent=2)
        file.write("\n")
    with (output_dir / "rag-baseline-v1.md").open("x", encoding="utf-8", newline="\n") as file:
        file.write(markdown(report))
    return report
