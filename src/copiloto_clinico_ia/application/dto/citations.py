from dataclasses import dataclass


@dataclass(frozen=True)
class Citation:
    """Referencia estructurada a un fragmento documental.

    La página conserva el valor indexado, que puede ser una página 1 asignada por
    defecto. No debe usarse como página física verificada sin confirmar su
    procedencia en una fase posterior.
    """

    source_id: str
    source_version: str
    chunk_id: str
    title: str
    section: str
    page: int
