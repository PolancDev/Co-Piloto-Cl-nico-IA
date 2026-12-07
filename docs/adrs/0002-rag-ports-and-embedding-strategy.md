# ADR 0002: Puertos RAG y estrategia común de embeddings

- **Estado:** Aceptado
- **Fecha:** 2026-12-03

## Contexto

La ingesta RAG estaba acoplada a ChromaDB y mezclaba el proveedor de embeddings
con el pipeline. También usaba la misma operación de codificación para documentos
y consultas, aunque los modelos de retrieval pueden definir prompts distintos.

## Decisión

- Los contratos de embeddings y escritura vectorial viven en `application/ports`.
- El adaptador Sentence Transformers vive en `ai/models` e implementa
  `embed_documents` y `embed_query` con el modelo de `Settings`.
- El adaptador ChromaDB vive exclusivamente en
  `infrastructure/persistence/vector/chroma.py` e implementa escritura `upsert`.
- La ingesta depende de los puertos y DTOs, conserva la colección lógica
  `knowledge_base` y mapea su nombre físico mediante `Settings`.
- Los documentos usan `encode_document` y las consultas usarán `encode_query`.
  Cambiar el modelo, sus prompts o la estrategia de codificación cambia el espacio
  vectorial y requiere reindexar los vectores existentes antes de combinarlos.
- La búsqueda y el contrato de consulta vectorial quedan fuera de esta decisión;
  el flujo de `retriever.py` se diseñará por separado.

## Consecuencias

- Las pruebas de ingesta y persistencia pueden ejecutarse con fakes sin modelo ni
  almacén persistente.
- El vector store sigue siendo infraestructura derivada; SQL continúa siendo la
  fuente oficial del proyecto.
- `patient_memory` tiene configuración y contrato de salida, pero no se ingiere ni
  consulta en este cambio.
