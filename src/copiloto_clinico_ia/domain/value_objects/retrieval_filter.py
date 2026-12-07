from typing import Literal, Self

from pydantic import BaseModel, model_validator


class RetrievalFilter(BaseModel):
    collection: Literal["knowledge_base", "patient_memory"]
    source_id: str | None = None
    source_version: str | None = None
    tenant_id: str | None = None
    patient_id: str | None = None

    @model_validator(mode="after")
    def validate_filter(self) -> Self:
        if self.collection == "knowledge_base":
            if self.tenant_id is not None or self.patient_id is not None:
                raise ValueError(
                    "knowledge_base no acepta tenant_id ni patient_id"
                )

            if self.source_id is not None and not self.source_id.strip():
                raise ValueError("source_id no puede estar vacío")

            if self.source_version is not None:
                if not self.source_version.strip():
                    raise ValueError("source_version no puede estar vacío")
                if self.source_id is None:
                    raise ValueError("source_version requiere source_id")

        else:  # patient_memory
            if self.source_id is not None or self.source_version is not None:
                raise ValueError(
                    "patient_memory no acepta source_id ni source_version"
                )

            if self.tenant_id is None or not self.tenant_id.strip():
                raise ValueError(
                    "patient_memory requiere un tenant_id no vacío"
                )

            if self.patient_id is None or not self.patient_id.strip():
                raise ValueError(
                    "patient_memory requiere un patient_id no vacío"
                )

        return self
    