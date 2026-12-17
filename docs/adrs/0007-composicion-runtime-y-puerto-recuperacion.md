# ADR 0007: Composición del runtime y puerto de recuperación documental

- **Estado:** Aceptado.
- **Alcance:** puerto de recuperación documental, caso de uso `RetrieveKnowledge`, composition root `composition.py` y separación frente al banco de evaluación.
- **Relacionado:** ADR 0002, ADR 0005 y ADR 0006.

## Contexto

La reestructuración hexagonal ya eliminó la capa `ai/`: `Document`, `Chunk` y
`Manifest` viven en `domain`; el chunking, los filtros, las citas, la ingesta y
la recuperación viven en `application`; y los adaptadores de embeddings, carga
de manifiestos y hashing viven en `infrastructure`. Sin embargo, los únicos
componentes que sabían construir un retriever completo eran `rag_bench.py` y
`rag_evaluation.py`, que son el banco de evaluación con su propio manifiesto,
índice aislado y marcador de finalización.

Para el nodo `retrieve` del futuro workflow de la fase 4 hace falta un camino de
runtime que no dependa del banco de evaluación, que no obligue al workflow a
importar infraestructura y que devuelva resultados tipados junto con sus citas
documentales. También hace falta un punto único de composición que reutilice
los adaptadores existentes y permita sustituirlos por dobles en pruebas sin
descargar modelos ni abrir ChromaDB.

## Decisión

1. **Puerto `ChunkRetriever`.** `application/ports/retrieval.py` define un
   protocolo con `retrieve(*, query, filters, top_k=None) -> RetrievalResult`.
   `application` solo depende del contrato y de `RetrievalFilter` de dominio.
2. **Caso de uso `RetrieveKnowledge`.** `application/use_cases/retrieve_knowledge.py`
   recibe el puerto por constructor keyword-only y expone
   `execute(*, query, source_id=None, source_version=None, top_k=None)`.
   Construye internamente un filtro `knowledge_base` mediante
   `build_knowledge_filter`, delega la consulta en el retriever sin resolver
   `top_k` por defecto ni reintentar, y devuelve `RetrieveKnowledgeResult`
   (`RetrievalResult` + `tuple[Citation, ...]`) construido con
   `build_citations`. No acepta `tenant_id`, `patient_id` ni filtros arbitrarios
   y no transforma ni captura excepciones del retriever.
3. **Composition root.** `composition.py` define `RuntimeContainer` y
   `build_runtime(settings=None, *, embedding_provider=None, vector_reader=None)`.
   Crea un único `SentenceTransformerProvider` por contenedor, un
   `ChromaVectorStore`, un `VectorRetriever` con `default_top_k` tomado de
   `Settings` y el caso de uso `RetrieveKnowledge`. Los dobles de prueba pueden
   inyectarse de forma opcional sin instanciar adaptadores concretos. La
   composición no crea colecciones, no valida índices ni crea directorios.
4. **Frontera con el banco de evaluación.** `composition.py` no importa
   `rag_bench` ni `rag_evaluation`; ambos siguen siendo herramientas de
   evaluación y no la vía de acceso del runtime.
5. **Alcance diferido.** `RetrievePatientMemory` queda fuera de esta unidad y se
   abordará cuando exista el flujo de autorización y escritura aprobada. La
   ingesta administrativa de runtime también queda fuera; antes de cerrar la fase
   4 con el retriever real habrá que disponer de un índice de runtime.

## Alternativas descartadas

- **Que el workflow instancie adaptadores.** Acoplaría los nodos a
  infraestructura y rompería la dirección de dependencias.
- **Que `application` importe `infrastructure` o el banco de evaluación.**
  Mezclaría casos de uso con detalles de implementación y con el manifiesto y
  marcador del banco.
- **Construir los filtros en el workflow.** Permitiría filtros de paciente o
  arbitrarios en un caso de uso documental; el caso de uso debe garantizar el
  ámbito `knowledge_base`.
- **Devolver solo `RetrievalResult` y construir las citas fuera.** Duplicaría la
  validación de citación en cada llamador y facilitaría respuestas parciales
  ante metadatos no citables.
- **Incluir memoria de paciente en esta unidad.** La consulta a `patient_memory`
  exige ámbito `tenant_id`/`patient_id`, autorización y sesión, y pertenece a
  una unidad posterior con su propio caso de uso.

## Consecuencias y pendientes

- Existe un camino de runtime desde `composition.build_runtime` hasta
  `RetrieveKnowledge` que reutiliza `SentenceTransformerProvider`,
  `ChromaVectorStore` y `VectorRetriever` sin depender del banco de evaluación.
- Las pruebas unitarias pueden inyectar dobles de embeddings y lectura vectorial
  sin red, modelos reales ni directorios de Chroma.
- La prueba de fronteras verifica que `composition.py` no importa `rag_bench` ni
  `rag_evaluation`, y que `application` sigue sin importar infraestructura.
- Pendiente antes de cerrar la fase 4 con el retriever real: ingesta
  administrativa mínima, parámetros de chunking e identidad de índice en runtime.
- Pendiente en unidad posterior: `RetrievePatientMemory` y el cableado de
  autorización y aprobación humana para la escritura de memoria del paciente.
