# Arquitectura del workspace

## Objetivo

El workspace organiza experimentos de AI Engineering como una aplicación Python
pequeña y reproducible. Cada componente debe separar claramente código fuente,
configuración, datos sintéticos, pruebas y documentación.

## Estado actual

```text
src/copiloto_clinico_ia/
  __init__.py                         Punto de entrada del paquete
  settings.py                         Configuración del proyecto
  composition.py                      Composition root del runtime (`build_runtime`, `RuntimeContainer`)
  domain/entities/                    Entidades documentales (`Document`, `Chunk`)
  domain/value_objects/               Filtros, ámbitos de memoria, manifiestos y value objects de dominio
  application/ports/                  Puertos de repositorios, memoria de paciente, vector store, embeddings, fuentes y recuperación documental
  application/dto/                    DTO de recuperación, resultado con citas, citas, ingesta y memoria de paciente
  application/policies/               Chunking, filtros de recuperación, citas y validación de manifiestos
  application/use_cases/              Casos de uso de ingesta documental y recuperación de conocimiento
  application/services/               Servicio de recuperación sobre puertos
  infrastructure/embeddings/          Adaptador de embeddings (Sentence Transformers)
  infrastructure/knowledge/           Carga de manifiestos YAML y cálculo de SHA-256 de fuentes
  infrastructure/persistence/
    sqlalchemy/                       Conexión SQLite, repositorios y UnitOfWork SQL
    vector/                           Adaptador ChromaDB
  cli/rag.py                          Banco RAG local reproducible

migrations/versions/
  0001_esquema_longitudinal.py        tenant, professional, patient y session
  0002_soap_report_audit_event.py     soap_report y audit_event

tests/         Pruebas unitarias e integración
docs/          Arquitectura, ADR y evaluación
data/          Datos sintéticos locales y artefactos didácticos
```

El entorno usa Python 3.14 y uv como gestor de Python, dependencias y entorno
virtual.

Las fases 0 a 3 están cerradas: existen el esquema relacional, los adaptadores SQL y
la UnitOfWork SQL, los puertos de repositorios para pacientes, sesiones,
informes SOAP y auditoría, y el aislamiento de lectura de `patient_memory`. La
escritura de memoria del paciente está endurecida mediante un puerto dedicado y
el adaptador Chroma. La UnitOfWork expone `professionals`, `patients`,
`sessions`, `soap_reports` y `audit_events` sobre la misma transacción. La
reestructuración hexagonal eliminó la capa `ai/` y la Unidad 1 añadió el puente
de runtime: puerto `ChunkRetriever`, caso de uso `RetrieveKnowledge` y
`composition.py` con `RuntimeContainer`/`build_runtime` (ADR 0007). Siguen
pendientes el workflow LangGraph, la ingesta administrativa mínima para un
índice de runtime, la autorización y el flujo con aprobación humana.

## Persistencia relacional

SQLite es el registro oficial. Las migraciones se gestionan con Alembic y se
aplican indicando explícitamente la ruta local:

```powershell
uv run --no-sync alembic -c alembic.ini -x db_path=data/runtime/mvp-local.sqlite3 upgrade head
```

Tablas actuales:

- `tenant`: contexto raíz de aislamiento.
- `professional`: pertenece a un tenant.
- `patient`: pertenece a un tenant y tiene un profesional responsable.
- `session`: pertenece a un tenant, paciente y profesional histórico; usa
  `session_id` con formato `<tenant_id>:<identificador_opaco>`.
- `soap_report`: versiones de informe SOAP por sesión; solo `approved` es
  oficial y existe como máximo una versión aprobada por sesión.
- `audit_event`: eventos funcionales inmutables por sesión; solo inserción y
  lectura.

Las relaciones entre entidades comprueban conjuntamente el identificador y el
tenant mediante claves foráneas compuestas. Los detalles de ambos esquemas
están en los ADR 0003 y 0004.

## Separación SQL / memoria vectorial

- SQL conserva datos exactos, estados, decisiones y auditoría.
- ChromaDB almacena memoria derivada en colecciones separadas:
  `knowledge_base` y `patient_memory`.
- Las consultas a `patient_memory` exigen conjuntamente `tenant_id` y
  `patient_id`; nunca se ejecutan sin filtro.
- El escritor documental `VectorStoreWriter.upsert(records)` no acepta colección
  y escribe siempre en `knowledge_base`; no existe parámetro que permita dirigirlo
  a `patient_memory`. La memoria del paciente se escribe mediante
  `PatientMemoryWriter.upsert_patient_memory` con ámbito y procedencia tipados y
  metadatos cerrados; no acepta metadatos libres. La ingesta valida en su
  constructor que la colección solicitada sea `knowledge_base`.
- La escritura de `patient_memory` exige una colección física preexistente, no
  autocrea colecciones y rechaza colisiones de ID con otro ámbito o procedencia.
  Un reintento idempotente solo se admite con el mismo ámbito, procedencia y
  `chunk_index`.
- Los errores del almacén vectorial se propagan sin reintentos automáticos ni
  éxito supuesto. La idempotencia por ID estable permite que el futuro caso de
  uso audite fallos y reintente.
- Los repositorios no escriben directamente en bases de datos desde agentes ni
  casos de uso no autorizados.
- La escritura de memoria del paciente queda reservada al flujo con aprobación
  humana explícita; la autorización SQL y la comprobación del informe aprobado
  pertenecen al futuro caso de uso, no al adaptador.

## Flujo operativo

1. Preparar o generar únicamente datos sintéticos.
2. Ejecutar el código desde el entorno administrado por uv.
3. Añadir pruebas para el comportamiento nuevo o corregido.
4. Ejecutar pytest, Ruff y mypy.
5. Revisar manualmente resultados, límites y posibles datos sensibles.
6. Registrar decisiones relevantes mediante ADR.

## Límites arquitectónicos

- `domain` no depende de frameworks ni de infraestructura.
- `application` define puertos y DTO; no importa SQLAlchemy ni ChromaDB.
- `infrastructure` implementa los puertos de `application`.
- `composition.py` es el punto único de cableado entre aplicación e
  infraestructura; no importa `rag_bench` ni `rag_evaluation`.
- Las piezas RAG están repartidas entre `domain` (entidades y manifiestos), `application` (chunking, filtros, citas, ingesta y recuperación) e `infrastructure` (embeddings, carga de manifiestos y hashing de fuentes); no existe una capa `ai/` separada.
- `api`, `cli` y `frontend` deben invocar casos de uso y no acceder directamente
  a SQL, ChromaDB ni proveedores LLM.
- El código no debe asumir datos clínicos reales ni acceso a sistemas asistenciales.
- Los datos locales no deben incluir información identificable o confidencial.
- Las decisiones reversibles deben quedar documentadas si afectan al diseño.
- Ningún resultado generado por IA debe considerarse válido sin revisión humana.
