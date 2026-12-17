import re
from dataclasses import dataclass
from typing import Any


class UnauthorizedSourceError(PermissionError):
    """Se lanza cuando una fuente no está autorizada para indexación."""


class ManifestValidationError(ValueError):
    """Se lanza cuando el manifiesto es inválido o no coincide con el archivo."""


@dataclass
class Manifest:
    """Metadatos de gobernanza y trazabilidad de una fuente documental."""

    source_id: str
    title: str
    version: str
    license: str
    sha256: str
    allowed_for_indexing: bool

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Manifest:
        required_fields = [
            "source_id",
            "title",
            "version",
            "license",
            "sha256",
            "allowed_for_indexing",
        ]
        missing = [field for field in required_fields if field not in data]
        if missing:
            raise ManifestValidationError(
                f"Faltan campos obligatorios en el manifiesto: {', '.join(missing)}"
            )

        sha256 = str(data["sha256"]).strip().lower()
        if not re.fullmatch(r"[0-9a-f]{64}", sha256):
            raise ManifestValidationError(
                "'sha256' debe contener exactamente 64 caracteres hexadecimales."
            )

        allowed = data["allowed_for_indexing"]
        if not isinstance(allowed, bool):
            raise ManifestValidationError(
                "'allowed_for_indexing' debe ser un valor booleano (true/false)."
            )

        return cls(
            source_id=str(data["source_id"]).strip(),
            title=str(data["title"]).strip(),
            version=str(data["version"]).strip(),
            license=str(data["license"]).strip(),
            sha256=sha256,
            allowed_for_indexing=allowed,
        )

    def validate(self) -> None:
        """Valida campos obligatorios, formato SHA-256 y autorización de indexación."""
        if not self.source_id:
            raise ManifestValidationError("'source_id' no puede estar vacío.")
        if not self.title:
            raise ManifestValidationError("'title' no puede estar vacío.")
        if not self.version:
            raise ManifestValidationError("'version' no puede estar vacío.")
        if not self.license:
            raise ManifestValidationError("'license' no puede estar vacío.")
        if not self.sha256:
            raise ManifestValidationError("'sha256' no puede estar vacío.")
        if not re.fullmatch(r"[0-9a-f]{64}", self.sha256):
            raise ManifestValidationError(
                "'sha256' debe contener exactamente 64 caracteres hexadecimales."
            )

        if not self.allowed_for_indexing:
            raise UnauthorizedSourceError(
                f"Ingesta rechazada: la fuente '{self.source_id}' tiene "
                f"allowed_for_indexing=false."
            )
