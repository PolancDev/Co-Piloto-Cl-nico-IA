import math
from collections.abc import Sequence
from numbers import Real

from pydantic import BaseModel, ConfigDict, field_validator


class PatientMemoryWriteRecord(BaseModel):
    """Registro de memoria de paciente sin metadatos libres.

    Los metadatos autorizados se construyen en el adaptador desde el ámbito y
    desde `chunk_index`; el llamador no puede aportar claves adicionales.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    record_id: str
    text: str
    embedding: tuple[float, ...]
    chunk_index: int

    @field_validator("record_id", "text")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Los campos de texto del registro no pueden estar vacíos.")
        return value

    @field_validator("chunk_index", mode="before")
    @classmethod
    def validate_chunk_index(cls, value: object) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("chunk_index debe ser un entero mayor o igual que 0.")
        return value

    @field_validator("embedding", mode="before")
    @classmethod
    def validate_embedding(cls, value: object) -> tuple[float, ...]:
        if isinstance(value, (str, bytes, bytearray)) or not isinstance(value, Sequence):
            # Pydantic solo convierte ValueError en ValidationError.
            raise ValueError(  # noqa: TRY004
                "El embedding debe ser una secuencia de números finitos."
            )
        if not value:
            raise ValueError("El embedding no puede estar vacío.")
        converted: list[float] = []
        for item in value:
            if isinstance(item, bool) or not isinstance(item, Real):
                # Pydantic solo convierte ValueError en ValidationError.
                raise ValueError("El embedding debe contener solo números finitos.")  # noqa: TRY004
            try:
                number = float(item)
            except (OverflowError, TypeError, ValueError):
                raise ValueError(
                    "El embedding debe contener solo números finitos."
                ) from None
            if not math.isfinite(number):
                raise ValueError("El embedding debe contener solo números finitos.")
            converted.append(number)
        return tuple(converted)
