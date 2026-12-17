from collections.abc import Sequence

import numpy as np
from pytest import approx

from copiloto_clinico_ia.infrastructure.embeddings.sentence_transformer import (
    SentenceTransformerProvider,
)
from copiloto_clinico_ia.settings import Settings


class FakeSentenceTransformer:
    def __init__(self) -> None:
        self.document_calls: list[tuple[list[str], dict[str, object]]] = []
        self.query_calls: list[tuple[list[str], dict[str, object]]] = []

    def encode_document(
        self,
        sentences: Sequence[str],
        *,
        convert_to_numpy: bool,
        show_progress_bar: bool,
    ) -> np.ndarray:
        self.document_calls.append(
            (
                list(sentences),
                {
                    "convert_to_numpy": convert_to_numpy,
                    "show_progress_bar": show_progress_bar,
                },
            )
        )
        return np.asarray([[0.1, 0.2] for _ in sentences])

    def encode_query(
        self,
        sentences: Sequence[str],
        *,
        convert_to_numpy: bool,
        show_progress_bar: bool,
    ) -> np.ndarray:
        self.query_calls.append(
            (
                list(sentences),
                {
                    "convert_to_numpy": convert_to_numpy,
                    "show_progress_bar": show_progress_bar,
                },
            )
        )
        return np.asarray([[0.3, 0.4] for _ in sentences])


def test_provider_uses_configured_model_and_separate_query_document_methods() -> None:
    model = FakeSentenceTransformer()
    provider = SentenceTransformerProvider(
        Settings(_env_file=None, embedding_model_name="synthetic-embedding-model"),
        model=model,  # type: ignore[arg-type]
    )

    document_vectors = provider.embed_documents(["texto indexado"])
    query_vector = provider.embed_query("consulta sintética")

    assert provider.embedding_model_name == "synthetic-embedding-model"
    assert len(document_vectors) == 1
    assert document_vectors[0] == approx([0.1, 0.2])
    assert query_vector == approx([0.3, 0.4])
    assert model.document_calls == [
        (
            ["texto indexado"],
            {"convert_to_numpy": True, "show_progress_bar": False},
        )
    ]
    assert model.query_calls == [
        (
            ["consulta sintética"],
            {"convert_to_numpy": True, "show_progress_bar": False},
        )
    ]


def test_provider_skips_model_call_for_empty_document_batch() -> None:
    model = FakeSentenceTransformer()
    provider = SentenceTransformerProvider(model=model)  # type: ignore[arg-type]

    assert provider.embed_documents([]) == []
    assert model.document_calls == []
