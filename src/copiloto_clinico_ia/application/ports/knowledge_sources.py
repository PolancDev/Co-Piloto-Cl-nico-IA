from pathlib import Path
from typing import Protocol


class SourceHasher(Protocol):
    """Puerto para calcular el hash SHA-256 de una fuente documental."""

    def compute_sha256(self, file_path: str | Path) -> str:
        """Devuelve el SHA-256 en hexadecimal minúscula del archivo indicado."""
        ...
