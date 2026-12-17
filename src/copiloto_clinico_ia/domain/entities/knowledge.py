from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class Document:
    """Representa el documento de entrada antes de ser fragmentado."""

    source_id: str
    title: str
    content: str
    # Opcional: si ya tienes el texto dividido por páginas (ej. extraído de PyMuPDF/pdfplumber)
    pages: dict[int, str] | None = None


@dataclass
class Chunk:
    """Unidad recuperable con sus metadatos asociados."""

    chunk_id: str
    source_id: str
    text: str
    section: str
    page: int
    chunk_index: int

    def to_dict(self) -> dict[str, Any]:
        """Útil si luego necesitas serializarlo a JSON o pasarlo a ChromaDB."""
        return asdict(self)
