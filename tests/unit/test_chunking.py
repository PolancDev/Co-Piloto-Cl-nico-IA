import pytest

from copiloto_clinico_ia.application.policies.chunking import TextChunker
from copiloto_clinico_ia.domain.entities.knowledge import Chunk, Document


@pytest.mark.parametrize(
    ("chunk_size", "chunk_overlap"),
    [
        (600, 600),
        (600, 601),
    ],
)
def test_text_chunker_rejects_overlap_not_smaller_than_chunk_size(
    chunk_size: int,
    chunk_overlap: int,
) -> None:
    with pytest.raises(
        ValueError,
        match="El 'chunk_overlap' debe ser estrictamente menor que el 'chunk_size'",
    ):
        TextChunker(chunk_size=chunk_size, chunk_overlap=chunk_overlap)


@pytest.mark.parametrize("chunk_size", [0, -1])
def test_text_chunker_rejects_non_positive_chunk_size(chunk_size: int) -> None:
    with pytest.raises(ValueError, match="El 'chunk_size' debe ser mayor que cero"):
        TextChunker(chunk_size=chunk_size)


def test_text_chunker_rejects_negative_overlap() -> None:
    with pytest.raises(ValueError, match="El 'chunk_overlap' no puede ser negativo"):
        TextChunker(chunk_size=100, chunk_overlap=-1)


def test_split_text_with_overlap_keeps_word_boundaries_and_overlap() -> None:
    chunker = TextChunker(chunk_size=12, chunk_overlap=4)

    fragments = chunker._split_text_with_overlap("uno dos tres cuatro cinco")

    assert fragments
    assert all(fragment == fragment.strip() for fragment in fragments)
    assert all(fragment and " " not in fragment[:1] for fragment in fragments)
    assert fragments == ["uno dos", "dos tres", "tres cuatro", "cuatro cinco"]
    assert all(
        fragment_word in "uno dos tres cuatro cinco"
        for fragment in fragments
        for fragment_word in fragment.split()
    )


def test_split_text_returns_empty_list_for_blank_text() -> None:
    chunker = TextChunker(chunk_size=10, chunk_overlap=2)

    assert chunker._split_text_with_overlap("") == []
    assert chunker._split_text_with_overlap("   \n  ") == []


def test_split_text_keeps_short_text_in_one_fragment() -> None:
    chunker = TextChunker(chunk_size=100, chunk_overlap=20)

    assert chunker._split_text_with_overlap("Texto sintetico breve.") == [
        "Texto sintetico breve."
    ]


def test_plain_document_creates_sequential_chunks_with_intro_and_page_one() -> None:
    chunker = TextChunker(chunk_size=20, chunk_overlap=5)
    document = Document(
        source_id="GUIDE-001",
        title="Guia sintetica",
        content="Primera frase breve.",
    )

    chunks = chunker.chunk_document(document)

    assert len(chunks) == 1
    assert chunks[0].chunk_id == "GUIDE-001-0001"
    assert chunks[0].source_id == "GUIDE-001"
    assert chunks[0].text == "Primera frase breve."
    assert chunks[0].section == "Intro"
    assert chunks[0].page == 1
    assert chunks[0].chunk_index == 1


def test_plain_document_with_blank_content_has_no_chunks() -> None:
    chunker = TextChunker()
    document = Document(
        source_id="EMPTY-001",
        title="Documento vacio",
        content="  \n ",
    )

    assert chunker.chunk_document(document) == []


def test_paged_document_is_processed_in_page_order_and_keeps_page_numbers() -> None:
    chunker = TextChunker(chunk_size=100, chunk_overlap=10)
    document = Document(
        source_id="GUIDE-002",
        title="Guia paginada",
        content="",
        pages={
            5: "Contenido de la pagina cinco.",
            3: "Contenido de la pagina tres.",
        },
    )

    chunks = chunker.chunk_document(document)

    assert [chunk.page for chunk in chunks] == [3, 5]
    assert [chunk.chunk_index for chunk in chunks] == [1, 2]
    assert [chunk.chunk_id for chunk in chunks] == ["GUIDE-002-0001", "GUIDE-002-0002"]


def test_document_updates_section_from_numbered_headings() -> None:
    chunker = TextChunker(chunk_size=100, chunk_overlap=10)
    document = Document(
        source_id="GUIDE-003",
        title="Guia con secciones",
        content="",
        pages={
            1: "3.1 Introduccion\nTexto inicial.",
            2: "## 3.2 Arquitectura\nTexto de recuperacion.",
        },
    )

    chunks = chunker.chunk_document(document)

    assert chunks[0].section == "3.1"
    assert chunks[1].section == "3.2"


def test_extract_latest_section_supports_markdown_and_plain_numbered_heading() -> None:
    chunker = TextChunker()

    assert chunker._extract_latest_section(
        "3.1 Introduccion\nTexto\n## 4.2 Resultados\nDetalle"
    ) == "4.2"
    assert chunker._extract_latest_section("3. Sin encabezado reconocido") is None
    assert chunker._extract_latest_section("Texto sin numeracion") is None


def test_section_updates_without_losing_it_when_fragment_has_no_heading() -> None:
    chunker = TextChunker(chunk_size=30, chunk_overlap=5)
    document = Document(
        source_id="GUIDE-004",
        title="Guia",
        content="",
        pages={
            1: "2.1 Primera seccion\nTexto uno y texto dos y texto tres",
        },
    )

    chunks = chunker.chunk_document(document)

    assert chunks
    assert all(chunk.section == "2.1" for chunk in chunks)


@pytest.mark.parametrize("pages", [{}, None])
def test_document_without_page_text_falls_back_to_plain_content(
    pages: dict[int, str] | None,
) -> None:
    chunker = TextChunker(chunk_size=100, chunk_overlap=10)
    document = Document(
        source_id="FALLBACK-001",
        title="Documento",
        content="Contenido principal.",
        pages=pages,
    )

    chunks = chunker.chunk_document(document)

    assert len(chunks) == 1
    assert chunks[0].page == 1
    assert chunks[0].text == "Contenido principal."


def test_empty_pages_are_skipped() -> None:
    chunker = TextChunker()
    document = Document(
        source_id="GUIDE-005",
        title="Paginas mixtas",
        content="",
        pages={
            1: "",
            2: "   ",
            3: "Contenido disponible.",
        },
    )

    chunks = chunker.chunk_document(document)

    assert len(chunks) == 1
    assert chunks[0].page == 3
    assert chunks[0].chunk_index == 1
    assert chunks[0].chunk_id == "GUIDE-005-0001"


def test_chunk_to_dict_serializes_all_fields() -> None:
    chunk = Chunk(
        chunk_id="SOURCE-0001",
        source_id="SOURCE",
        text="Texto de prueba.",
        section="3.2",
        page=4,
        chunk_index=1,
    )

    assert chunk.to_dict() == {
        "chunk_id": "SOURCE-0001",
        "source_id": "SOURCE",
        "text": "Texto de prueba.",
        "section": "3.2",
        "page": 4,
        "chunk_index": 1,
    }
