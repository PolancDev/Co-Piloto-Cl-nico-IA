########################################################################
## Convierte el texto extraído en fragmentos y conserva datos para    ##
## ubicarlos, como página y sección.                                  ##
########################################################################
import re
from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class Document:
    """Representa el documento de entrada antes de ser fragmentado."""
    source_id: str
    title: str
    content: str
    # Opcional: si ya tienes el texto dividido por páginas (ej. extraído de PyMuPDF/pdfplumber)
    pages: dict[int, str] | None = None


@dataclass
class Chunk:
    """Unidad recuperable con sus metadatos asociados."""
    chunk_id: str
    source_id: str
    text: str
    section: str
    page: int
    chunk_index: int

    def to_dict(self) -> dict[str, Any]:
        """Útil si luego necesitas serializarlo a JSON o pasarlo a ChromaDB."""
        return asdict(self)


class TextChunker:
    """
    Componente encargado exclusivamente de dividir documentos en fragmentos
    manteniendo trazabilidad (sección, página, índice).
    """

    def __init__(self, chunk_size: int = 600, chunk_overlap: int = 100):
        if chunk_size <= 0:
            raise ValueError("El 'chunk_size' debe ser mayor que cero.")
        if chunk_overlap < 0:
            raise ValueError("El 'chunk_overlap' no puede ser negativo.")
        if chunk_overlap >= chunk_size:
            raise ValueError("El 'chunk_overlap' debe ser estrictamente menor que el 'chunk_size'.")
        
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        # Expresión regular para detectar encabezados tipo "3.2 Título" o "## 3.2 Título"
        self.section_pattern = re.compile(r'^(?:#+\s*)?(\d+(?:\.\d+)*)\s+.*', re.MULTILINE)

    def chunk_document(self, document: Document) -> list[Chunk]:
        """
        Procesa un `Document` y devuelve una lista ordenada de objetos `Chunk`.
        """
        chunks: list[Chunk] = []
        global_chunk_index = 1
        current_section = "Intro"  # Valor por defecto antes del primer encabezado

        # Si el documento viene paginado, iteramos página por página para conservar el número exacto
        if document.pages:
            pages_to_process = sorted(document.pages.items())
        else:
            # Si es texto plano continuo, asumimos página 1
            pages_to_process = [(1, document.content)]

        for page_num, page_text in pages_to_process:
            # Dividimos el texto en ventanas con solapamiento
            raw_fragments = self._split_text_with_overlap(page_text)

            for fragment in raw_fragments:
                # Buscamos si en este fragmento aparece una nueva sección (ej. "3.2")
                detected_section = self._extract_latest_section(fragment)
                if detected_section:
                    current_section = detected_section

                # Formateo del ID: ej. GUIDE-001-0001
                chunk_id = f"{document.source_id}-{global_chunk_index:04d}"

                chunk = Chunk(
                    chunk_id=chunk_id,
                    source_id=document.source_id,
                    text=fragment.strip(),
                    section=current_section,
                    page=page_num,
                    chunk_index=global_chunk_index
                )
                chunks.append(chunk)
                global_chunk_index += 1

        return chunks

    def _split_text_with_overlap(self, text: str) -> list[str]:
        """
        Divide el texto intentando respetar límites de palabras o saltos de línea
        para no cortar palabras por la mitad.
        """
        text = text.strip()
        if not text:
            return []

        fragments = []
        start = 0
        text_len = len(text)

        while start < text_len:
            end = start + self.chunk_size

            # Si no hemos llegado al final del texto, intentamos retroceder hasta un espacio
            # o salto de línea para evitar cortar palabras a la mitad
            if end < text_len:
                # Buscamos el último salto de línea o espacio dentro de la ventana
                last_newline = text.rfind('\n', start, end)
                last_space = text.rfind(' ', start, end)
                
                cut_point = max(last_newline, last_space)
                # Solo ajustamos si el punto de corte está en la segunda mitad de la ventana
                if cut_point > start + (self.chunk_size // 2):
                    end = cut_point

            fragment = text[start:end].strip()
            if fragment:
                fragments.append(fragment)

            # Si ya llegamos al final, terminamos el bucle
            if end >= text_len:
                break

            # Avanzamos restando el solapamiento y alineamos el inicio con una
            # palabra completa para evitar fragmentos cortados por la mitad.
            overlap_start = end - self.chunk_overlap
            previous_break = max(
                text.rfind("\n", 0, overlap_start + 1),
                text.rfind(" ", 0, overlap_start + 1),
            )
            if previous_break >= 0:
                word_start = previous_break + 1
            else:
                word_start = 0

            start = max(word_start, start + 1)

        return fragments

    def _extract_latest_section(self, text_fragment: str) -> str | None:
        """Busca encabezados numerados (ej. '3.2') dentro del fragmento."""
        matches = self.section_pattern.findall(text_fragment)
        if matches:
            # Devuelve la última sección detectada en ese bloque
            return matches[-1]
        return None


# =====================================================================
# EJEMPLO DE USO Y PRUEBA DE EXPERIMENTACIÓN
# =====================================================================
if __name__ == "__main__":
    # 1. Simulamos un documento de entrada
    doc_ejemplo = Document(
        source_id="GUIDE-001",
        title="Guía didáctica autorizada",
        content="",  # Vacío porque usamos el diccionario 'pages' abajo
        pages={
            4: "3.1 Introducción al sistema\nEl sistema RAG permite consultar documentación técnica de forma precisa.",
            5: "3.2 Arquitectura de recuperación\nEl proceso de chunking divide los textos largos en fragmentos manejables. "
               "Es fundamental evaluar distintos tamaños de ventana (300, 600, 1000) y solapamientos (0, 50, 100) "
               "para optimizar la recuperación semántica sin perder contexto relevante entre párrafos."
        }
    )

    # 2. Probamos fragmentos de 150 caracteres con 30 de solapamiento
    print("--- EXPERIMENTO: size=150, overlap=30 ---")
    chunker = TextChunker(chunk_size=150, chunk_overlap=30)
    resultados = chunker.chunk_document(doc_ejemplo)

    for c in resultados:
        print(c)