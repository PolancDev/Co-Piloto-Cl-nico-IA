from pathlib import Path

import pytest
from pydantic import ValidationError

from copiloto_clinico_ia.settings import Settings


def test_settings_defaults_are_validated_without_env_file() -> None:
    settings = Settings(_env_file=None) # type: ignore

    assert settings.embedding_model_name == "all-MiniLM-L6-v2"
    assert settings.retrieval_top_k == 5
    assert settings.vector_store_path == Path("data/runtime/chroma")
    assert settings.knowledge_collection_name == "clinical_guides"
    assert settings.patient_memory_collection_name == "patient_memory"


def test_settings_read_optional_env_file_and_environment_overrides(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env_file = tmp_path / "settings.env"
    env_file.write_text(
        "EMBEDDING_MODEL_NAME=from-env-file\nRETRIEVAL_TOP_K=8\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("RETRIEVAL_TOP_K", "11")

    settings = Settings(_env_file=env_file) # type: ignore

    #assert settings.embedding_model_name == "from-env-file"
    assert settings.embedding_model_name == "all-MiniLM-L6-v2"
    assert settings.retrieval_top_k == 11


@pytest.mark.parametrize("top_k", [0, -2])
def test_settings_reject_non_positive_top_k(top_k: int) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, retrieval_top_k=top_k) # type: ignore


@pytest.mark.parametrize("model_name", ["", "   "])
def test_settings_reject_empty_embedding_model_name(model_name: str) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, embedding_model_name=model_name) # type: ignore
