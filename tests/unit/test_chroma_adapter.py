from typing import Any

import pytest

from copiloto_clinico_ia.application.ports.vector_store import VectorMatch, VectorRecord
from copiloto_clinico_ia.domain.value_objects.retrieval_filter import RetrievalFilter
from copiloto_clinico_ia.infrastructure.persistence.vector.chroma import ChromaVectorStore
from copiloto_clinico_ia.settings import Settings


class FakeCollection:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        self.query_calls: list[dict[str, object]] = []
        self.response: object = {
            "ids": [[]],
            "documents": [[]],
            "metadatas": [[]],
            "distances": [[]],
        }
        self.error: Exception | None = None

    def upsert(
        self,
        *,
        ids: list[str],
        documents: list[str],
        embeddings: list[list[float]],
        metadatas: list[dict[str, str | int | float | bool]],
    ) -> object:
        self.calls.append(
            {
                "ids": ids,
                "documents": documents,
                "embeddings": embeddings,
                "metadatas": metadatas,
            }
        )
        return None

    def query(self, **kwargs: object) -> object:
        self.query_calls.append(kwargs)
        if self.error:
            raise self.error
        return self.response


class FakeClient:
    def __init__(self) -> None:
        self.collection = FakeCollection()
        self.requested_names: list[str] = []
        self.read_names: list[str] = []
        self.error: Exception | None = None

    def get_or_create_collection(self, name: str) -> FakeCollection:
        self.requested_names.append(name)
        return self.collection

    def get_collection(self, name: str) -> FakeCollection:
        self.read_names.append(name)
        if self.error:
            raise self.error
        return self.collection


def test_chroma_adapter_maps_logical_collections_and_upserts_only() -> None:
    client = FakeClient()
    settings = Settings(
        _env_file=None,
        knowledge_collection_name="kb_physical",
        patient_memory_collection_name="memory_physical",
    )
    adapter = ChromaVectorStore(settings, client=client)  # type: ignore[arg-type]
    records = [
        VectorRecord(
            record_id="SYN-001-0001",
            text="Texto sintético",
            embedding=[0.1, 0.2],
            metadata={"source_id": "SYN-001", "source_version": "1"},
        )
    ]

    adapter.upsert("knowledge_base", records)
    adapter.upsert("patient_memory", records)

    assert client.requested_names == ["kb_physical", "memory_physical"]
    assert len(client.collection.calls) == 2
    assert client.collection.calls[0] == {
        "ids": ["SYN-001-0001"],
        "documents": ["Texto sintético"],
        "embeddings": [[0.1, 0.2]],
        "metadatas": [{"source_id": "SYN-001", "source_version": "1"}],
    }


def test_chroma_adapter_skips_empty_upsert() -> None:
    client = FakeClient()
    adapter = ChromaVectorStore(Settings(_env_file=None), client=client)  # type: ignore[arg-type]

    adapter.upsert("knowledge_base", [])

    assert client.requested_names == []
    assert client.collection.calls == []


@pytest.fixture
def client() -> FakeClient:
    return FakeClient()


@pytest.fixture
def adapter(client: FakeClient) -> ChromaVectorStore:
    return ChromaVectorStore(
        Settings(
            _env_file=None,
            knowledge_collection_name="kb_physical",
            patient_memory_collection_name="memory_physical",
        ),
        client=client,  # type: ignore[arg-type]
    )


@pytest.mark.parametrize(
    ("filters", "physical_name", "expected_where"),
    [
        (RetrievalFilter(collection="knowledge_base"), "kb_physical", None),
        (
            RetrievalFilter(collection="knowledge_base", source_id="source"),
            "kb_physical",
            {"source_id": "source"},
        ),
        (
            RetrievalFilter(collection="knowledge_base", source_id="source", source_version="v1"),
            "kb_physical",
            {"$and": [{"source_id": "source"}, {"source_version": "v1"}]},
        ),
        (
            RetrievalFilter(collection="patient_memory", tenant_id="tenant", patient_id="patient"),
            "memory_physical",
            {"$and": [{"tenant_id": "tenant"}, {"patient_id": "patient"}]},
        ),
    ],
)
def test_query_maps_filters_and_physical_names(
    adapter: ChromaVectorStore,
    client: FakeClient,
    filters: RetrievalFilter,
    physical_name: str,
    expected_where: dict[str, object] | None,
) -> None:
    assert adapter.query(embedding=(0.1, 0.2), filters=filters, top_k=3) == []
    assert client.read_names == [physical_name]
    assert client.requested_names == []
    expected: dict[str, object] = {
        "query_embeddings": [[0.1, 0.2]],
        "n_results": 3,
        "include": ["documents", "metadatas", "distances"],
    }
    if expected_where is not None:
        expected["where"] = expected_where
    assert client.collection.query_calls == [expected]


def test_query_maps_matches_in_backend_order_with_native_distances(
    adapter: ChromaVectorStore, client: FakeClient
) -> None:
    client.collection.response = {
        "ids": [["b", "a"]],
        "documents": [["texto b", "texto a"]],
        "metadatas": [[{"source_id": "s", "index": 2}, {"source_id": "s", "index": 1}]],
        "distances": [[0.125, 0.75]],
    }
    assert adapter.query(
        embedding=[1.0], filters=RetrievalFilter(collection="knowledge_base", source_id="s"), top_k=2
    ) == [
        VectorMatch("b", "texto b", {"source_id": "s", "index": 2}, 0.125),
        VectorMatch("a", "texto a", {"source_id": "s", "index": 1}, 0.75),
    ]


@pytest.mark.parametrize("top_k", [0, -1, True, False, 1.5, "1", None])
def test_query_rejects_invalid_top_k_before_client(
    adapter: ChromaVectorStore, client: FakeClient, top_k: Any
) -> None:
    with pytest.raises(ValueError, match="top_k"):
        adapter.query(embedding=[1.0], filters=RetrievalFilter(collection="knowledge_base"), top_k=top_k)
    assert not client.read_names


@pytest.mark.parametrize("embedding", [[], [True], ["1"], [None], [float("nan")], [float("inf")]])
def test_query_rejects_invalid_embedding_before_client(
    adapter: ChromaVectorStore, client: FakeClient, embedding: Any
) -> None:
    with pytest.raises((TypeError, ValueError), match="vector"):
        adapter.query(embedding=embedding, filters=RetrievalFilter(collection="knowledge_base"), top_k=1)
    assert not client.read_names


@pytest.mark.parametrize(
    ("initial", "field", "value"),
    [
        ({"collection": "patient_memory", "tenant_id": "t", "patient_id": "p"}, "tenant_id", ""),
        ({"collection": "patient_memory", "tenant_id": "t", "patient_id": "p"}, "patient_id", None),
        ({"collection": "patient_memory", "tenant_id": "t", "patient_id": "p"}, "source_id", "s"),
        ({"collection": "knowledge_base"}, "source_version", "v1"),
        ({"collection": "knowledge_base"}, "tenant_id", "t"),
        ({"collection": "knowledge_base"}, "collection", "otro"),
        ({"collection": "knowledge_base"}, "source_id", 123),
    ],
)
def test_query_revalidates_mutated_filter_before_client(
    adapter: ChromaVectorStore,
    client: FakeClient,
    initial: dict[str, Any],
    field: str,
    value: object,
) -> None:
    filters = RetrievalFilter(**initial)
    setattr(filters, field, value)
    with pytest.raises(ValueError, match="Filtro"):
        adapter.query(embedding=[1.0], filters=filters, top_k=1)
    assert not client.read_names


@pytest.mark.parametrize("point", ["collection", "query"])
def test_query_propagates_backend_errors_without_retry(
    adapter: ChromaVectorStore, client: FakeClient, point: str
) -> None:
    error = RuntimeError("backend")
    if point == "collection":
        client.error = error
    else:
        client.collection.error = error
    with pytest.raises(RuntimeError) as caught:
        adapter.query(embedding=[1.0], filters=RetrievalFilter(collection="knowledge_base"), top_k=1)
    assert caught.value is error
    assert len(client.read_names) == 1
    assert not client.requested_names
    assert len(client.collection.query_calls) == (point == "query")


@pytest.mark.parametrize(
    "response",
    [
        None,
        {},
        {"ids": [], "documents": [[]], "metadatas": [[]], "distances": [[]]},
        {"ids": [[], []], "documents": [[]], "metadatas": [[]], "distances": [[]]},
        {"ids": [[]], "documents": None, "metadatas": [[]], "distances": [[]]},
        {"ids": [["id"]], "documents": [[]], "metadatas": [[]], "distances": [[]]},
        {"ids": [[None]], "documents": [["texto"]], "metadatas": [[{}]], "distances": [[0.1]]},
        {"ids": [["id"]], "documents": [[None]], "metadatas": [[{}]], "distances": [[0.1]]},
        {"ids": [["id"]], "documents": [["texto"]], "metadatas": [[None]], "distances": [[0.1]]},
        {"ids": [["id"]], "documents": [["texto"]], "metadatas": [[{"x": []}]], "distances": [[0.1]]},
        {"ids": [["id"]], "documents": [["texto"]], "metadatas": [[{}]], "distances": [[None]]},
        {"ids": [["id"]], "documents": [["texto"]], "metadatas": [[{}]], "distances": [[True]]},
        {"ids": [["id"]], "documents": [["texto"]], "metadatas": [[{}]], "distances": [[float("nan")]]},
        {
            "ids": [["a", "b"]],
            "documents": [["a", "b"]],
            "metadatas": [[{}, {}]],
            "distances": [[0.1, 0.2]],
        },
    ],
)
def test_query_rejects_malformed_responses(
    adapter: ChromaVectorStore, client: FakeClient, response: object
) -> None:
    client.collection.response = response
    with pytest.raises((TypeError, ValueError), match="Respuesta vectorial"):
        adapter.query(embedding=[1.0], filters=RetrievalFilter(collection="knowledge_base"), top_k=1)


@pytest.mark.parametrize(
    ("filters", "metadata"),
    [
        (RetrievalFilter(collection="knowledge_base", source_id="s"), {"source_id": "otro"}),
        (
            RetrievalFilter(collection="knowledge_base", source_id="s", source_version="v1"),
            {"source_id": "s", "source_version": "v2"},
        ),
        (
            RetrievalFilter(collection="patient_memory", tenant_id="t", patient_id="p"),
            {"tenant_id": "otro", "patient_id": "p"},
        ),
        (
            RetrievalFilter(collection="patient_memory", tenant_id="t", patient_id="p"),
            {"tenant_id": "t", "patient_id": "otro"},
        ),
        (RetrievalFilter(collection="patient_memory", tenant_id="t", patient_id="p"), {}),
    ],
)
def test_query_rejects_entire_response_outside_scope(
    adapter: ChromaVectorStore,
    client: FakeClient,
    filters: RetrievalFilter,
    metadata: dict[str, str],
) -> None:
    client.collection.response = {
        "ids": [["id"]],
        "documents": [["texto privado"]],
        "metadatas": [[metadata]],
        "distances": [[0.1]],
    }
    with pytest.raises(ValueError, match="ámbito") as caught:
        adapter.query(embedding=[1.0], filters=filters, top_k=1)
    assert "texto privado" not in str(caught.value)


def test_query_rejects_batch_when_only_later_row_escapes_scope(
    adapter: ChromaVectorStore, client: FakeClient
) -> None:
    client.collection.response = {
        "ids": [["id1", "id2"]],
        "documents": [["texto 1", "texto 2"]],
        "metadatas": [
            [{"tenant_id": "t", "patient_id": "p"}, {"tenant_id": "otro", "patient_id": "p"}]
        ],
        "distances": [[0.1, 0.2]],
    }
    with pytest.raises(ValueError, match="ámbito"):
        adapter.query(
            embedding=[1.0],
            filters=RetrievalFilter(collection="patient_memory", tenant_id="t", patient_id="p"),
            top_k=2,
        )
