from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from numbers import Real
from pathlib import Path
from typing import Protocol, cast

from pydantic import ValidationError

from copiloto_clinico_ia.application.ports.vector_store import (
    MetadataValue,
    VectorCollection,
    VectorMatch,
    VectorRecord,
    VectorStoreReader,
    VectorStoreWriter,
)
from copiloto_clinico_ia.domain.value_objects.retrieval_filter import RetrievalFilter
from copiloto_clinico_ia.settings import Settings


class _ChromaCollection(Protocol):
    def upsert(
        self,
        *,
        ids: list[str],
        documents: list[str],
        embeddings: list[list[float]],
        metadatas: list[dict[str, MetadataValue]],
    ) -> object: ...

    def query(
        self,
        *,
        query_embeddings: list[list[float]],
        n_results: int,
        include: list[str],
        where: dict[str, object] | None = None,
    ) -> object: ...


class _ChromaClient(Protocol):
    def get_or_create_collection(self, name: str) -> _ChromaCollection: ...

    def get_collection(self, name: str) -> _ChromaCollection: ...


class ChromaVectorStore(VectorStoreWriter, VectorStoreReader):
    """Adaptador ChromaDB de lectura y escritura vectorial."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        client: _ChromaClient | None = None,
    ) -> None:
        configured = settings or Settings()
        self._collection_names = {
            "knowledge_base": configured.knowledge_collection_name,
            "patient_memory": configured.patient_memory_collection_name,
        }
        if client is None:
            import chromadb

            client = cast(
                _ChromaClient,
                chromadb.PersistentClient(path=str(Path(configured.vector_store_path))),
            )
        self._client = client

    def upsert(
        self,
        collection: VectorCollection,
        records: Sequence[VectorRecord],
    ) -> None:
        if not records:
            return
        physical_name = self._collection_names[collection]
        chroma_collection = self._client.get_or_create_collection(physical_name)
        chroma_collection.upsert(
            ids=[record.record_id for record in records],
            documents=[record.text for record in records],
            embeddings=[record.embedding for record in records],
            metadatas=[dict(record.metadata) for record in records],
        )

    def query(
        self,
        *,
        embedding: Sequence[float],
        filters: RetrievalFilter,
        top_k: int,
    ) -> Sequence[VectorMatch]:
        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k <= 0:
            raise ValueError("top_k debe ser un entero positivo")
        embedding = list(embedding)
        if not embedding:
            raise ValueError("El vector de consulta no puede estar vacío")
        for value in embedding:
            if isinstance(value, bool) or not isinstance(value, Real):
                raise TypeError("El vector de consulta debe contener números finitos")
            try:
                finite = math.isfinite(value)
            except OverflowError:
                finite = False
            if not finite:
                raise ValueError("El vector de consulta debe contener números finitos")

        # El modelo original es mutable: reconstruirlo valida también los tipos actuales.
        try:
            scope = RetrievalFilter(
                collection=filters.collection,
                source_id=filters.source_id,
                source_version=filters.source_version,
                tenant_id=filters.tenant_id,
                patient_id=filters.patient_id,
            )
        except ValidationError:
            raise ValueError("Filtro de búsqueda inválido") from None

        criteria: dict[str, str] = {}
        if scope.collection == "patient_memory":
            assert scope.tenant_id is not None and scope.patient_id is not None
            criteria = {"tenant_id": scope.tenant_id, "patient_id": scope.patient_id}
        else:
            if scope.source_id is not None:
                criteria["source_id"] = scope.source_id
            if scope.source_version is not None:
                criteria["source_version"] = scope.source_version

        where: dict[str, object] | None = None
        if len(criteria) == 1:
            where = dict(criteria)
        elif criteria:
            where = {"$and": [{key: value} for key, value in criteria.items()]}

        collection = self._client.get_collection(self._collection_names[scope.collection])
        if where is None:
            response = collection.query(
                query_embeddings=[list(embedding)],
                n_results=top_k,
                include=["documents", "metadatas", "distances"],
            )
        else:
            response = collection.query(
                query_embeddings=[list(embedding)],
                n_results=top_k,
                include=["documents", "metadatas", "distances"],
                where=where,
            )
        return _parse_matches(response, criteria=criteria, top_k=top_k)


def _parse_matches(
    response: object, *, criteria: Mapping[str, str], top_k: int
) -> list[VectorMatch]:
    """Valida la respuesta completa antes de devolver coincidencias."""
    if not isinstance(response, Mapping):
        raise TypeError("Respuesta vectorial inválida")
    groups: list[list[object]] = []
    for key in ("ids", "documents", "metadatas", "distances"):
        outer = response.get(key)
        if not isinstance(outer, list) or len(outer) != 1 or not isinstance(outer[0], list):
            raise ValueError(f"Respuesta vectorial inválida: grupo {key}")
        groups.append(outer[0])
    ids, documents, metadatas, distances = groups
    if len(ids) > top_k or any(len(group) != len(ids) for group in groups):
        raise ValueError("Respuesta vectorial inválida: filas desalineadas o excesivas")

    matches: list[VectorMatch] = []
    for record_id, text, metadata, distance in zip(ids, documents, metadatas, distances):
        if not isinstance(record_id, str) or not isinstance(text, str):
            raise TypeError("Respuesta vectorial inválida: id o documento")
        if not isinstance(metadata, Mapping) or not all(
            isinstance(key, str) and isinstance(value, (str, int, float, bool))
            for key, value in metadata.items()
        ):
            raise ValueError("Respuesta vectorial inválida: metadatos")
        if any(metadata.get(key) != value for key, value in criteria.items()):
            raise ValueError("Respuesta vectorial fuera del ámbito solicitado")
        if isinstance(distance, bool) or not isinstance(distance, Real):
            raise TypeError("Respuesta vectorial inválida: distancia")
        try:
            numeric_distance = float(distance)
        except OverflowError:
            raise ValueError("Respuesta vectorial inválida: distancia") from None
        if not math.isfinite(numeric_distance):
            raise ValueError("Respuesta vectorial inválida: distancia")
        matches.append(
            VectorMatch(
                record_id=record_id,
                text=text,
                metadata=dict(metadata),
                distance=numeric_distance,
            )
        )
    return matches
