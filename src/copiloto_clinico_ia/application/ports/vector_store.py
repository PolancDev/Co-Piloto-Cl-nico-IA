from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from copiloto_clinico_ia.domain.value_objects.retrieval_filter import RetrievalFilter

VectorCollection = Literal["knowledge_base", "patient_memory"]
MetadataValue = str | int | float | bool


@dataclass(frozen=True)
class VectorRecord:
    """Documento con su vector ya calculado, listo para un `upsert` idempotente."""

    record_id: str
    text: str
    embedding: list[float]
    metadata: Mapping[str, MetadataValue]


@dataclass(frozen=True)
class VectorMatch:
    """Coincidencia con la distancia nativa del almacén, no una puntuación."""

    record_id: str
    text: str
    metadata: Mapping[str, MetadataValue]
    distance: float


class VectorStoreWriter(Protocol):
    """Puerto de escritura documental del almacén vectorial, siempre en `knowledge_base`.

    No acepta colección: el writer documental no puede escribir en
    `patient_memory`. La búsqueda usa `VectorStoreReader` y la memoria del
    paciente se escribe exclusivamente mediante `PatientMemoryWriter`.
    """

    def upsert(
        self,
        records: Sequence[VectorRecord],
    ) -> None:
        """Inserta o reemplaza registros documentales por su ID estable en `knowledge_base`."""


class VectorStoreReader(Protocol):
    """Puerto de lectura del almacén vectorial."""

    def query(
        self,
        *,
        embedding: Sequence[float],
        filters: RetrievalFilter,
        top_k: int,
    ) -> Sequence[VectorMatch]:
        """Busca por un solo vector ya calculado.

        Aplica en la consulta la colección lógica y los filtros de `filters`. En
        `patient_memory`, aplica conjuntamente `tenant_id` y `patient_id`, nunca
        consulta sin ellos ni recurre a una búsqueda alternativa sin filtro.

        `top_k` es positivo y limita el número de resultados. Conserva el orden de
        relevancia del almacén y su distancia nativa, no un score. Una secuencia vacía
        indica éxito sin coincidencias. No disfraza fallos ni crea colecciones.
        """
        ...
