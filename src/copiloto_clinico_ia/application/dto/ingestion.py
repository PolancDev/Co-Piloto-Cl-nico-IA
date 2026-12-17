from dataclasses import dataclass


@dataclass
class IngestionResult:
    """Resumen de ingesta, con versión de fuente preservada para trazabilidad."""

    source_id: str
    source_version: str
    collection_name: str
    chunks_indexed: int
    chunk_size: int
    chunk_overlap: int
