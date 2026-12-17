from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from numbers import Real
from pathlib import Path
from typing import Protocol, cast

from pydantic import ValidationError

from copiloto_clinico_ia.application.dto.patient_memory import PatientMemoryWriteRecord
from copiloto_clinico_ia.application.ports.patient_memory import (
    PatientMemoryScopeConflictError,
    PatientMemoryWriter,
)
from copiloto_clinico_ia.application.ports.vector_store import (
    MetadataValue,
    VectorMatch,
    VectorRecord,
    VectorStoreReader,
    VectorStoreWriter,
)
from copiloto_clinico_ia.domain.value_objects.patient_memory import PatientMemoryScope
from copiloto_clinico_ia.domain.value_objects.retrieval_filter import RetrievalFilter
from copiloto_clinico_ia.settings import Settings

_PATIENT_MEMORY_METADATA_KEYS = frozenset(
    {
        "tenant_id",
        "patient_id",
        "session_id",
        "soap_report_id",
        "soap_report_version",
        "chunk_index",
    }
)
_PATIENT_MEMORY_CONFLICT_MESSAGE = (
    "Conflicto de ámbito o procedencia en la memoria del paciente"
)


class _ChromaCollection(Protocol):
    def upsert(
        self,
        *,
        ids: list[str],
        documents: list[str],
        embeddings: list[list[float]],
        metadatas: list[dict[str, MetadataValue]],
    ) -> object: ...

    def get(
        self,
        *,
        ids: list[str],
        include: list[str],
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


class ChromaVectorStore(VectorStoreWriter, VectorStoreReader, PatientMemoryWriter):
    """Adaptador ChromaDB de lectura y escritura vectorial.

    El escritor documental escribe siempre en `knowledge_base`. La memoria del
    paciente se escribe exclusivamente mediante `upsert_patient_memory` y una
    colección física preexistente.
    """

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
        records: Sequence[VectorRecord],
    ) -> None:
        if not records:
            return
        physical_name = self._collection_names["knowledge_base"]
        chroma_collection = self._client.get_or_create_collection(physical_name)
        chroma_collection.upsert(
            ids=[record.record_id for record in records],
            documents=[record.text for record in records],
            embeddings=[record.embedding for record in records],
            metadatas=[dict(record.metadata) for record in records],
        )

    def upsert_patient_memory(
        self,
        *,
        scope: PatientMemoryScope,
        records: Sequence[PatientMemoryWriteRecord],
    ) -> None:
        validated_scope = _revalidate_scope(scope)
        validated_records = [_revalidate_record(record) for record in records]
        if not validated_records:
            return
        _validate_patient_memory_batch(validated_records)

        collection = self._client.get_collection(
            self._collection_names["patient_memory"]
        )
        ids = [record.record_id for record in validated_records]
        existing = _parse_existing_patient_memory(
            collection.get(ids=ids, include=["metadatas"]),
            requested_ids=ids,
        )
        _check_patient_memory_scope(
            existing,
            scope=validated_scope,
            requested_chunk_indices={
                record.record_id: record.chunk_index
                for record in validated_records
            },
        )
        collection.upsert(
            ids=ids,
            documents=[record.text for record in validated_records],
            embeddings=[list(record.embedding) for record in validated_records],
            metadatas=[
                _build_patient_memory_metadata(
                    validated_scope, chunk_index=record.chunk_index
                )
                for record in validated_records
            ],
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


def _revalidate_scope(scope: PatientMemoryScope) -> PatientMemoryScope:
    try:
        return PatientMemoryScope(
            tenant_id=scope.tenant_id,
            patient_id=scope.patient_id,
            session_id=scope.session_id,
            soap_report_id=scope.soap_report_id,
            soap_report_version=scope.soap_report_version,
        )
    except ValidationError:
        raise ValueError("Ámbito de memoria de paciente inválido") from None


def _revalidate_record(record: PatientMemoryWriteRecord) -> PatientMemoryWriteRecord:
    try:
        return PatientMemoryWriteRecord(
            record_id=record.record_id,
            text=record.text,
            embedding=record.embedding,
            chunk_index=record.chunk_index,
        )
    except ValidationError:
        raise ValueError("Registro de memoria de paciente inválido") from None


def _validate_patient_memory_batch(records: Sequence[PatientMemoryWriteRecord]) -> None:
    if len({record.record_id for record in records}) != len(records):
        raise ValueError("El lote de memoria contiene identificadores duplicados")
    if len({record.chunk_index for record in records}) != len(records):
        raise ValueError("El lote de memoria contiene chunk_index duplicados")
    dimension = len(records[0].embedding)
    if any(len(record.embedding) != dimension for record in records):
        raise ValueError(
            "Los embeddings del lote de memoria deben tener la misma dimensión"
        )


def _parse_existing_patient_memory(
    response: object, *, requested_ids: Sequence[str]
) -> dict[str, object]:
    if not isinstance(response, Mapping):
        raise TypeError("Respuesta vectorial inválida: metadatos existentes")
    ids = response.get("ids")
    metadatas = response.get("metadatas")
    if not isinstance(ids, list) or not isinstance(metadatas, list):
        raise TypeError("Respuesta vectorial inválida: metadatos existentes")
    if len(ids) != len(metadatas):
        raise ValueError("Respuesta vectorial inválida: filas desalineadas")
    requested = set(requested_ids)
    existing: dict[str, object] = {}
    for record_id, metadata in zip(ids, metadatas, strict=True):
        if not isinstance(record_id, str) or record_id not in requested:
            raise ValueError("Respuesta vectorial inválida: identificador existente")
        if record_id in existing:
            raise ValueError("Respuesta vectorial inválida: identificador duplicado")
        existing[record_id] = metadata
    return existing


def _check_patient_memory_scope(
    existing: Mapping[str, object],
    *,
    scope: PatientMemoryScope,
    requested_chunk_indices: Mapping[str, int],
) -> None:
    expected_text_values = {
        "tenant_id": scope.tenant_id,
        "patient_id": scope.patient_id,
        "session_id": scope.session_id,
        "soap_report_id": scope.soap_report_id,
    }
    for record_id, metadata in existing.items():
        if not isinstance(metadata, Mapping):
            raise PatientMemoryScopeConflictError(_PATIENT_MEMORY_CONFLICT_MESSAGE)
        if set(metadata.keys()) != _PATIENT_MEMORY_METADATA_KEYS:
            raise PatientMemoryScopeConflictError(_PATIENT_MEMORY_CONFLICT_MESSAGE)
        for key, expected in expected_text_values.items():
            value = metadata.get(key)
            if not isinstance(value, str) or value != expected:
                raise PatientMemoryScopeConflictError(_PATIENT_MEMORY_CONFLICT_MESSAGE)
        version = metadata.get("soap_report_version")
        if (
            isinstance(version, bool)
            or not isinstance(version, int)
            or version != scope.soap_report_version
        ):
            raise PatientMemoryScopeConflictError(_PATIENT_MEMORY_CONFLICT_MESSAGE)
        chunk_index = metadata.get("chunk_index")
        if (
            isinstance(chunk_index, bool)
            or not isinstance(chunk_index, int)
            or chunk_index < 0
            or chunk_index != requested_chunk_indices[record_id]
        ):
            raise PatientMemoryScopeConflictError(_PATIENT_MEMORY_CONFLICT_MESSAGE)


def _build_patient_memory_metadata(
    scope: PatientMemoryScope, *, chunk_index: int
) -> dict[str, MetadataValue]:
    return {
        "tenant_id": scope.tenant_id,
        "patient_id": scope.patient_id,
        "session_id": scope.session_id,
        "soap_report_id": scope.soap_report_id,
        "soap_report_version": scope.soap_report_version,
        "chunk_index": chunk_index,
    }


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
