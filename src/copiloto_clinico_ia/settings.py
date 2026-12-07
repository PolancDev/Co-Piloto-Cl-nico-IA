from pathlib import Path
from typing import Self

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuración validada desde valores por defecto, el entorno o un ``.env`` opcional."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    embedding_model_name: str = "all-MiniLM-L6-v2"
    retrieval_top_k: int = Field(default=5, gt=0)
    vector_store_path: Path = Path("data/runtime/chroma")
    knowledge_collection_name: str = "clinical_guides"
    patient_memory_collection_name: str = "patient_memory"

    @field_validator(
        "embedding_model_name",
        "knowledge_collection_name",
        "patient_memory_collection_name",
    )
    @classmethod
    def validate_non_empty_names(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("El nombre no puede estar vacío.")
        return normalized

    @model_validator(mode="after")
    def validate_collection_names_are_distinct(self) -> Self:
        if self.knowledge_collection_name == self.patient_memory_collection_name:
            raise ValueError("Las colecciones físicas deben tener nombres distintos.")
        return self
