from dataclasses import dataclass
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from copiloto_clinico_ia.application.dto.citations import Citation
from copiloto_clinico_ia.application.ports.vector_store import VectorCollection


class RetrievedChunk(BaseModel):
    """Fragmento recuperado con distancia, colección y datos de citación o aislamiento.

    La base de conocimiento exige los campos de citación de la fuente. La memoria del paciente
    exige los identificadores `tenant_id`, `patient_id` y `session_id`. No son intercambiables.
    """

    model_config = ConfigDict(extra="forbid")

    chunk_id: str = Field(min_length=1)
    text: str = Field(min_length=1)
    distance: float = Field(allow_inf_nan=False)
    collection: VectorCollection
    source_id: str | None = None
    title: str | None = None
    section: str | None = None
    page: int | None = Field(default=None, ge=1)
    source_version: str | None = None
    tenant_id: str | None = None
    patient_id: str | None = None
    session_id: str | None = None

    @field_validator(
        "chunk_id",
        "text",
        "source_id",
        "title",
        "section",
        "source_version",
        "tenant_id",
        "patient_id",
        "session_id",
    )
    @classmethod
    def reject_blank_strings(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Los campos de texto informados no pueden estar vacíos.")
        return value

    @model_validator(mode="after")
    def validate_collection_provenance(self) -> Self:
        if self.collection == "knowledge_base":
            required = {
                "source_id": self.source_id,
                "title": self.title,
                "section": self.section,
                "page": self.page,
                "source_version": self.source_version,
            }
            missing = [name for name, value in required.items() if value is None]
            if missing:
                raise ValueError(
                    f"knowledge_base requiere procedencia de cita: {', '.join(missing)}."
                )
            if any(value is not None for value in (self.tenant_id, self.patient_id, self.session_id)):
                raise ValueError(
                    "knowledge_base no acepta tenant_id, patient_id ni session_id."
                )
        else:
            required_memory_fields = {
                "tenant_id": self.tenant_id,
                "patient_id": self.patient_id,
                "session_id": self.session_id,
            }
            missing = [name for name, value in required_memory_fields.items() if value is None]
            if missing:
                raise ValueError(
                    f"patient_memory requiere aislamiento y sesión: {', '.join(missing)}."
                )
            if any(
                value is not None
                for value in (
                    self.source_id,
                    self.title,
                    self.section,
                    self.page,
                    self.source_version,
                )
            ):
                raise ValueError(
                    "patient_memory no acepta procedencia de knowledge_base."
                )
        return self


class RetrievalResult(BaseModel):
    """Contrato de salida versionado para garantizar la reproducibilidad.

    Este DTO define la estructura del resultado; no implementa el flujo de recuperación.
    """

    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1)
    collection: VectorCollection
    top_k: int = Field(gt=0)
    retrieval_version: str = Field(min_length=1)
    chunks: list[RetrievedChunk]

    @field_validator("query", "retrieval_version")
    @classmethod
    def reject_blank_required_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("query y retrieval_version no pueden estar vacíos.")
        return value

    @model_validator(mode="after")
    def validate_chunk_scope(self) -> Self:
        if len(self.chunks) > self.top_k:
            raise ValueError("chunks no puede contener más elementos que top_k.")
        if any(chunk.collection != self.collection for chunk in self.chunks):
            raise ValueError("Todos los chunks deben pertenecer a collection.")
        return self


@dataclass(frozen=True)
class RetrieveKnowledgeResult:
    """Resultado de una consulta de conocimiento con sus citas documentales."""

    result: RetrievalResult
    citations: tuple[Citation, ...]
