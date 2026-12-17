from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, cast

import numpy as np

from copiloto_clinico_ia.settings import Settings


class _SentenceTransformerModel(Protocol):
    def encode_document(
        self,
        sentences: Sequence[str],
        *,
        convert_to_numpy: bool,
        show_progress_bar: bool,
    ) -> np.ndarray: ...

    def encode_query(
        self,
        sentences: Sequence[str],
        *,
        convert_to_numpy: bool,
        show_progress_bar: bool,
    ) -> np.ndarray: ...


class SentenceTransformerProvider:
    """Adaptador de Sentence Transformers que codifica documentos y consultas por separado.

    Cambiar las instrucciones del modelo o la estrategia de codificación altera la semántica
    del espacio vectorial y requiere reindexar los vectores existentes antes de
    combinarlos con los de los datos recién codificados.
    """

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        model: _SentenceTransformerModel | None = None,
    ) -> None:
        configured = settings or Settings()
        self.embedding_model_name = configured.embedding_model_name
        if model is None:
            from sentence_transformers import SentenceTransformer

            model = cast(
                _SentenceTransformerModel,
                SentenceTransformer(self.embedding_model_name),
            )
        self._model = model

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors = self._model.encode_document(
            list(texts),
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return np.asarray(vectors, dtype=np.float32).tolist()

    def embed_query(self, query: str) -> list[float]:
        if not query.strip():
            raise ValueError("La consulta no puede estar vacía.")
        vectors = self._model.encode_query(
            [query],
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        matrix = np.asarray(vectors, dtype=np.float32)
        if matrix.ndim != 2 or matrix.shape[0] != 1 or matrix.shape[1] == 0:
            raise ValueError("El modelo debe devolver exactamente un vector de consulta.")
        return matrix[0].tolist()
