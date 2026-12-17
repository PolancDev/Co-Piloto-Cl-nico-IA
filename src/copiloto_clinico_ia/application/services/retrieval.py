"""Orquestación de recuperación mediante puertos."""

import math
from numbers import Real

from pydantic import ValidationError

from copiloto_clinico_ia.application.dto.retrieval import RetrievalResult, RetrievedChunk
from copiloto_clinico_ia.application.ports.embeddings import EmbeddingProvider
from copiloto_clinico_ia.application.ports.vector_store import VectorStoreReader
from copiloto_clinico_ia.domain.value_objects.retrieval_filter import RetrievalFilter

RETRIEVAL_VERSION = "retrieval-v1"
_METADATA_FIELDS = (
    "source_id",
    "title",
    "section",
    "page",
    "source_version",
    "tenant_id",
    "patient_id",
    "session_id",
)


def _validate_top_k(value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError("top_k debe ser un entero positivo")


class VectorRetriever:
    """Recupera fragmentos y verifica su procedencia y ámbito."""

    def __init__(
        self,
        *,
        embedding_provider: EmbeddingProvider,
        vector_reader: VectorStoreReader,
        default_top_k: int,
    ) -> None:
        _validate_top_k(default_top_k)
        self._embedding_provider = embedding_provider
        self._vector_reader = vector_reader
        self._default_top_k = default_top_k

    def retrieve(
        self, *, query: str, filters: RetrievalFilter, top_k: int | None = None
    ) -> RetrievalResult:
        effective_top_k = self._default_top_k if top_k is None else top_k
        _validate_top_k(effective_top_k)
        if not isinstance(query, str) or not query.strip():
            raise ValueError("La consulta debe ser texto no vacío")
        if not isinstance(filters, RetrievalFilter):
            raise TypeError("Filtro de búsqueda inválido")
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

        # Los valores esperados no deben depender del filtro mutable entregado al puerto.
        collection = scope.collection
        source_id, source_version = scope.source_id, scope.source_version
        tenant_id, patient_id = scope.tenant_id, scope.patient_id
        normalized_query = query.strip()
        embedding = self._embedding_provider.embed_query(normalized_query)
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

        matches = self._vector_reader.query(
            embedding=embedding, filters=scope, top_k=effective_top_k
        )
        if len(matches) > effective_top_k:
            raise ValueError("Respuesta vectorial inválida")

        chunks: list[RetrievedChunk] = []
        for match in matches:
            metadata = match.metadata
            if collection == "patient_memory":
                if metadata.get("tenant_id") != tenant_id or metadata.get("patient_id") != patient_id:
                    raise ValueError("Respuesta vectorial fuera del ámbito solicitado")
            elif (
                source_id is not None and metadata.get("source_id") != source_id
            ) or (
                source_version is not None and metadata.get("source_version") != source_version
            ):
                raise ValueError("Respuesta vectorial fuera del ámbito solicitado")

            distance = match.distance
            if isinstance(distance, bool) or not isinstance(distance, Real):
                raise TypeError("Respuesta vectorial inválida")
            try:
                numeric_distance = float(distance)
            except OverflowError:
                raise ValueError("Respuesta vectorial inválida") from None
            if not math.isfinite(numeric_distance):
                raise ValueError("Respuesta vectorial inválida")
            values = {key: metadata[key] for key in _METADATA_FIELDS if key in metadata}
            try:
                chunks.append(
                    RetrievedChunk.model_validate(
                        {
                            **values,
                            "chunk_id": match.record_id,
                            "text": match.text,
                            "distance": numeric_distance,
                            "collection": collection,
                        }
                    )
                )
            except ValidationError:
                raise ValueError("Respuesta vectorial inválida") from None
        try:
            return RetrievalResult(
                query=normalized_query,
                collection=collection,
                top_k=effective_top_k,
                retrieval_version=RETRIEVAL_VERSION,
                chunks=chunks,
            )
        except ValidationError:
            raise ValueError("Respuesta vectorial inválida") from None
