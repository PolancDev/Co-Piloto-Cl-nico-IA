"""Pruebas del baseline con fuentes y resultados sintéticos."""

import json
from pathlib import Path

import pytest

from copiloto_clinico_ia import rag_bench
from copiloto_clinico_ia import rag_evaluation as evaluation
from copiloto_clinico_ia.application.dto.retrieval import RetrievalResult, RetrievedChunk
from copiloto_clinico_ia.cli import rag
from copiloto_clinico_ia.domain.value_objects.retrieval_filter import RetrievalFilter


def test_score_uses_unique_hits_fixed_k_and_original_ranks() -> None:
    a = ("s", "v", "a")
    b = ("s", "v", "b")
    other = ("s", "v", "other")
    assert evaluation.score((a, b), [other, a, a, b]) == (0.4, 1.0, 0.5)
    assert evaluation.score((a, b), [a]) == (0.2, 0.5, 1.0)
    assert evaluation.score((a,), [other]) == (0.0, 0.0, 0.0)
    with pytest.raises(ValueError):
        evaluation.score((), [a])


def test_dataset_real_catalog_has_eighteen_positive_cases() -> None:
    digest, sources = rag_bench.preflight()
    refs = evaluation.catalog(sources)
    _, cases = evaluation.load_dataset(path=evaluation.DATASET_PATH, manifest_hash=digest, references=refs)
    assert len(refs) == 30
    assert len(cases) == 18
    assert all(case.expected for case in cases)


@pytest.mark.parametrize("change", ["manifest", "unknown", "duplicate", "empty", "missing", "id", "key"])
def test_dataset_rejects_invalid_cases(tmp_path: Path, change: str) -> None:
    digest, sources = rag_bench.preflight()
    refs = evaluation.catalog(sources)
    data = json.loads(evaluation.DATASET_PATH.read_text(encoding="utf-8"))
    if change == "manifest":
        data["manifest_sha256"] = "otro"
    elif change == "unknown":
        data["cases"][0]["expected"][0]["chunk_id"] = "desconocido"
    elif change == "duplicate":
        data["cases"][0]["expected"].append(data["cases"][0]["expected"][0])
    elif change == "empty":
        data["cases"][0]["expected"] = []
    elif change == "missing":
        data["cases"].pop()
    elif change == "id":
        data["cases"][1]["id"] = data["cases"][0]["id"]
    else:
        del data["cases"][0]["expected"][0]["source_version"]
    path = tmp_path / "dataset.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError):
        evaluation.load_dataset(path=path, manifest_hash=digest, references=refs)


class FakeRetriever:
    def __init__(self, references: dict[evaluation.Key, evaluation.Reference]) -> None:
        self.references = references
        self.calls: list[tuple[str, RetrievalFilter, int | None]] = []

    def retrieve(
        self, *, query: str, filters: RetrievalFilter, top_k: int | None = None
    ) -> RetrievalResult:
        self.calls.append((query, filters, top_k))
        if query == "error":
            raise RuntimeError("error técnico sintético")
        reference = next(iter(self.references.values()))
        chunks = [] if query == "miss" else [
            RetrievedChunk(
                source_id=reference.source_id, source_version=reference.source_version,
                chunk_id=reference.chunk_id, title=reference.title, section=reference.section,
                page=reference.pagina_indexada_no_fisica, text="sintético", distance=0.1,
                collection="knowledge_base",
            )
        ]
        return RetrievalResult(query=query, collection="knowledge_base", top_k=5,
                               retrieval_version="retrieval-v1", chunks=chunks)


def test_errors_excluded_and_same_instance_reused() -> None:
    _, sources = rag_bench.preflight()
    refs = evaluation.catalog(sources)
    key = next(iter(refs))
    fake = FakeRetriever(refs)
    cases = [evaluation.Case("a", "hit", (key,), "ancla"),
             evaluation.Case("b", "miss", (key,), "ancla"),
             evaluation.Case("c", "error", (key,), "ancla")]
    rows, metrics = evaluation.evaluate_cases(cases=cases, references=refs, retriever=fake)
    assert len(fake.calls) == 3
    assert all(f.collection == "knowledge_base" and f.source_id is None
               and f.source_version is None and k == 5 for _, f, k in fake.calls)
    assert metrics["valid_cases"] == 2 and metrics["error_cases"] == 1
    assert metrics["official"] is False
    assert metrics["precision_at_k"] == 0.1
    assert metrics["recall_at_k"] == 0.5 and metrics["mrr_at_k"] == 0.5
    assert [row["id"] for row in rows] == ["b", "a", "c"]
    assert rows[-1]["status"] == "error" and "recall" not in rows[-1]


def test_latency_median_and_nearest_rank_p95(monkeypatch: pytest.MonkeyPatch) -> None:
    _, sources = rag_bench.preflight()
    refs = evaluation.catalog(sources)
    key = next(iter(refs))
    fake = FakeRetriever(refs)
    cases = [evaluation.Case(str(i), f"hit-{i}", (key,), "ancla") for i in range(1, 21)]
    readings = iter(value for i in range(1, 21) for value in (0.0, i / 1000))
    monkeypatch.setattr(evaluation.time, "perf_counter", lambda: next(readings))
    _, metrics = evaluation.evaluate_cases(cases=cases, references=refs, retriever=fake)
    assert metrics["latency_median_ms"] == pytest.approx(10.5)
    assert metrics["latency_p95_ms"] == pytest.approx(19.0)


def test_cli_returns_nonzero_for_technical_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        rag.sys, "argv", ["rag", "evaluate", "--index-dir", "data/runtime/index",
                         "--output-dir", "data/runtime/result"]
    )
    monkeypatch.setattr(evaluation, "run", lambda **kwargs: {"metrics": {"official": False}})
    assert rag.main() == 1


def test_run_copies_index_and_refuses_overwrite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rag_bench, "REPO_ROOT", tmp_path)
    runtime = tmp_path / "data/runtime"
    index = runtime / "index"
    index.mkdir(parents=True)
    digest, sources = rag_bench.preflight()
    refs = evaluation.catalog(sources)
    marker = {
        "manifest_version": "1", "manifest_sha256": digest,
        "embedding_model_name": rag_bench._settings(index).embedding_model_name,
        "retrieval_version": "retrieval-v1", "chunk_size": 600, "chunk_overlap": 100,
        "collection": rag_bench.COLLECTION_NAME,
        "chunks": {source.manifest.source_id: 10 for source in sources},
    }
    (index / rag_bench.MARKER_NAME).write_text(json.dumps(marker), encoding="utf-8")
    (index / "index.bin").write_bytes(b"no modificar")
    created: list[Path] = []
    fake = FakeRetriever(refs)

    def factory(*, index_dir: Path) -> FakeRetriever:
        created.append(index_dir)
        return fake

    monkeypatch.setattr(rag_bench, "create_retriever", factory)
    destination = runtime / "report"
    report = evaluation.run(index_dir=index, output_dir=destination)
    assert created == [destination / "index-snapshot"]
    assert len(fake.calls) == 18
    assert (index / "index.bin").read_bytes() == b"no modificar"
    assert (destination / "rag-baseline-v1.json").is_file()
    assert report["metrics"]["official"] is True
    with pytest.raises(FileExistsError):
        evaluation.run(index_dir=index, output_dir=destination)
    for unsafe in (index, index / "nested", runtime, tmp_path / "outside"):
        with pytest.raises(ValueError):
            evaluation.run(index_dir=index, output_dir=unsafe)
