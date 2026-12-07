import json
import shutil
from collections.abc import Sequence
from pathlib import Path
from typing import ClassVar

import pytest

from copiloto_clinico_ia import rag_bench
from copiloto_clinico_ia.ai.rag.ingestion import ManifestValidationError, UnauthorizedSourceError
from copiloto_clinico_ia.application.ports.vector_store import (
    VectorCollection,
    VectorMatch,
    VectorRecord,
)
from copiloto_clinico_ia.cli.rag import _index_dir
from copiloto_clinico_ia.domain.value_objects.retrieval_filter import RetrievalFilter
from copiloto_clinico_ia.settings import Settings


class FakeEmbeddings:
    def __init__(self, settings: Settings) -> None:
        self.embedding_model_name = settings.embedding_model_name

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [[1.0, 0.0] for _ in texts]

    def embed_query(self, query: str) -> list[float]:
        return [1.0, 0.0]


class FakeStore:
    records: ClassVar[list[VectorRecord]] = []
    calls: ClassVar[list[tuple[RetrievalFilter, int]]] = []
    writes = 0
    fail_at = 0
    settings: Settings

    def __init__(self, settings: Settings) -> None:
        type(self).settings = settings

    def upsert(self, collection: VectorCollection, records: Sequence[VectorRecord]) -> None:
        assert collection == "knowledge_base"
        type(self).writes += 1
        if self.writes == self.fail_at:
            raise RuntimeError("fallo sintético")
        self.records.extend(records)

    def query(
        self, *, embedding: Sequence[float], filters: RetrievalFilter, top_k: int
    ) -> Sequence[VectorMatch]:
        self.calls.append((filters, top_k))
        return [
            VectorMatch(record.record_id, record.text, record.metadata, 0.25)
            for record in self.records[:top_k]
        ]


@pytest.fixture
def fakes(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeStore.records = []
    FakeStore.calls = []
    FakeStore.writes = 0
    FakeStore.fail_at = 0
    monkeypatch.setattr(rag_bench, "SentenceTransformerProvider", FakeEmbeddings)
    monkeypatch.setattr(rag_bench, "ChromaVectorStore", FakeStore)


@pytest.fixture
def corpus(tmp_path: Path) -> Path:
    manifest = tmp_path / "manifest.evaluation.json"
    shutil.copyfile(rag_bench.MANIFEST_PATH, manifest)
    source_dir = manifest.parent / "synthetic_studies"
    source_dir.mkdir()
    for name in rag_bench.EXPECTED_SOURCES:
        shutil.copyfile(rag_bench.MANIFEST_PATH.parent / "synthetic_studies" / name, source_dir / name)
    return manifest


def edit_manifest(path: Path, change: str) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    if change == "unauthorized":
        data["documents"][1]["allowed_for_indexing"] = False
    elif change == "duplicate":
        data["documents"][1] = data["documents"][0]
    elif change == "escape":
        data["documents"][1]["path"] = "../otro.md"
    path.write_text(json.dumps(data), encoding="utf-8")


def test_real_manifest_preflight_verifies_exact_three_sources() -> None:
    digest, sources = rag_bench.preflight()
    assert digest == rag_bench.compute_sha256(rag_bench.MANIFEST_PATH)
    assert {source.manifest.source_id for source in sources} == set(
        rag_bench.EXPECTED_SOURCES.values()
    )
    assert all(source.document.content.strip() for source in sources)


@pytest.mark.parametrize("change", ["tampered", "unauthorized", "duplicate", "escape", "empty"])
def test_preflight_failure_creates_nothing(
    corpus: Path, tmp_path: Path, fakes: None, change: str
) -> None:
    if change in {"tampered", "empty"}:
        path = corpus.parent / "synthetic_studies" / "ansiedad_evaluacion_test.md"
        path.write_text("alterado" if change == "tampered" else "", encoding="utf-8")
        if change == "empty":
            data = json.loads(corpus.read_text(encoding="utf-8"))
            data["documents"][0]["sha256"] = rag_bench.compute_sha256(path)
            corpus.write_text(json.dumps(data), encoding="utf-8")
    else:
        edit_manifest(corpus, change)
    destination = tmp_path / "index"
    with pytest.raises((ManifestValidationError, UnauthorizedSourceError)):
        rag_bench.index(index_dir=destination, manifest_path=corpus)
    assert not destination.exists()
    assert FakeStore.writes == 0


def test_index_and_search_use_shared_settings_and_broad_filter(
    corpus: Path, tmp_path: Path, fakes: None
) -> None:
    destination = tmp_path / "index"
    marker = rag_bench.index(index_dir=destination, manifest_path=corpus)
    assert len(marker["chunks"]) == 3
    assert all(count > 0 for count in marker["chunks"].values())
    assert FakeStore.writes == 3
    assert FakeStore.settings.vector_store_path == destination
    assert FakeStore.settings.knowledge_collection_name == rag_bench.COLLECTION_NAME
    assert (destination / rag_bench.MARKER_NAME).is_file()
    results = rag_bench.search(index_dir=destination, query=" consulta ", manifest_path=corpus)
    assert results["top_k"] == FakeStore.settings.retrieval_top_k
    assert results["query"] == "consulta"
    assert results["chunks"][0]["chunk_id"] == FakeStore.records[0].record_id
    assert results["chunks"][0]["distance"] == 0.25
    assert results["citations"][0]["pagina_indexada_no_fisica"] == 1
    filters, top_k = FakeStore.calls[-1]
    assert filters.collection == "knowledge_base"
    assert filters.source_id is None and filters.source_version is None
    assert top_k == FakeStore.settings.retrieval_top_k
    rag_bench.search(index_dir=destination, query="consulta", top_k=2, manifest_path=corpus)
    assert FakeStore.calls[-1][1] == 2
    assert FakeStore.writes == 3


def test_existing_or_partial_index_cannot_be_reused(
    corpus: Path, tmp_path: Path, fakes: None
) -> None:
    destination = tmp_path / "index"
    FakeStore.fail_at = 2
    with pytest.raises(RuntimeError):
        rag_bench.index(index_dir=destination, manifest_path=corpus)
    assert destination.is_dir()
    assert not (destination / rag_bench.MARKER_NAME).exists()
    with pytest.raises(ValueError, match="incompleto"):
        rag_bench.search(index_dir=destination, query="consulta", manifest_path=corpus)
    with pytest.raises(FileExistsError):
        rag_bench.index(index_dir=destination, manifest_path=corpus)


def test_ingestion_revalidates_source_after_preflight(
    corpus: Path, tmp_path: Path, fakes: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = corpus.parent / "synthetic_studies" / "ansiedad_evaluacion_test.md"

    class ChangingEmbeddings(FakeEmbeddings):
        def __init__(self, settings: Settings) -> None:
            super().__init__(settings)
            source.write_text("alterado después de validar", encoding="utf-8")

    monkeypatch.setattr(rag_bench, "SentenceTransformerProvider", ChangingEmbeddings)
    destination = tmp_path / "index"
    with pytest.raises(ManifestValidationError):
        rag_bench.index(index_dir=destination, manifest_path=corpus)
    assert FakeStore.writes == 0
    assert not (destination / rag_bench.MARKER_NAME).exists()


def test_failed_marker_write_does_not_publish_completion(
    corpus: Path, tmp_path: Path, fakes: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail_dump(*args: object, **kwargs: object) -> None:
        raise OSError("error sintético")

    monkeypatch.setattr(rag_bench.json, "dump", fail_dump)
    destination = tmp_path / "index"
    with pytest.raises(OSError):
        rag_bench.index(index_dir=destination, manifest_path=corpus)
    assert FakeStore.writes == 3
    assert not (destination / rag_bench.MARKER_NAME).exists()
    with pytest.raises(ValueError, match="incompleto"):
        rag_bench.search(index_dir=destination, query="consulta", manifest_path=corpus)


@pytest.mark.parametrize("field", ["embedding_model_name", "retrieval_version", "manifest_sha256"])
def test_incompatible_marker_rejected_before_adapters(
    corpus: Path, tmp_path: Path, fakes: None, monkeypatch: pytest.MonkeyPatch, field: str
) -> None:
    destination = tmp_path / "index"
    rag_bench.index(index_dir=destination, manifest_path=corpus)
    marker_path = destination / rag_bench.MARKER_NAME
    marker = json.loads(marker_path.read_text(encoding="utf-8"))
    marker[field] = "incompatible"
    marker_path.write_text(json.dumps(marker), encoding="utf-8")

    def fail(settings: Settings) -> None:
        raise AssertionError("No se deben componer adaptadores")

    monkeypatch.setattr(rag_bench, "SentenceTransformerProvider", fail)
    with pytest.raises(ValueError, match="incompatible"):
        rag_bench.search(index_dir=destination, query="consulta", manifest_path=corpus)


def test_invalid_queries_and_override_rejected(corpus: Path, tmp_path: Path, fakes: None) -> None:
    destination = tmp_path / "index"
    rag_bench.index(index_dir=destination, manifest_path=corpus)
    with pytest.raises(ValueError):
        rag_bench.search(index_dir=destination, query=" ", manifest_path=corpus)
    with pytest.raises(ValueError):
        rag_bench.search(index_dir=destination, query="consulta", top_k=0, manifest_path=corpus)
    assert not FakeStore.calls


def test_cli_path_confined_to_runtime(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import argparse

    monkeypatch.setattr(rag_bench, "REPO_ROOT", tmp_path)
    assert _index_dir(str(tmp_path / "data/runtime/indice")) == tmp_path / "data/runtime/indice"
    for path in [tmp_path, tmp_path / "data/runtime", tmp_path / "data/runtime/../otro"]:
        with pytest.raises(argparse.ArgumentTypeError):
            _index_dir(str(path))
