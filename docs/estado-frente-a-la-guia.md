# Estado del proyecto frente a la Guía de Desarrollo paso a paso (v1.1)

Este documento responde a tres preguntas: **¿en qué fase estoy?**, **¿qué falta para cerrarla?**
y **¿cuál es el siguiente paso?**. Se apoya en
`documentos/Guia_Desarrollo_Paso_a_Paso_Copiloto_Clinico_IA_v1.1.docx` (documento local, no
versionado en Git) y en la evidencia real del repositorio.

Regla principal de la guía: **no se avanza por calendario, se avanza cuando el gate de salida
es demostrable** con un comando, una prueba o una ejecución reproducible.

## Resumen: dónde estás

| Fase | Entregable de la guía | Estado |
| --- | --- | --- |
| 0 · Proyecto | Repositorio instalable, test verde y primer commit | **Completada** |
| 1 · Datos sintéticos | Dataset ficticio validado y sin PII real | **Completada** |
| 2 · Primer RAG | Ingesta + búsqueda + baseline de retrieval | **Completada**; quedan experimentos comparativos opcionales |
| 3 · Memoria | Persistencia dual aislada por tenant y paciente | **Completada** |
| 4 · LangGraph | Workflow ejecutable con rutas y pausas | **No iniciada** (puente de retrieval y composición listo; falta índice de runtime) |
| 5 · Agente único | Baseline de análisis con evidencias | No iniciada |
| 6 · CrewAI + Critic | Comparación medible y verificador independiente | No iniciada |
| 7 · Calidad | Evaluación, trazas, auditoría y CI | No iniciada (existen piezas de auditoría SQL de la fase 3) |
| 8 · Producto | Streamlit/FastAPI con revisión y persistencia | No iniciada |
| 9 · Publicación | Repositorio limpio, documentación y tag v0.1.0 | No iniciada |

**En una frase:** las fases 0 a 3 están cerradas y demostradas con pruebas automáticas. La
Unidad 1 ya está completada: existen el puerto `ChunkRetriever`, el caso de uso
`RetrieveKnowledge`, `composition.py` y el ADR 0007. El siguiente paso es iniciar la
fase 4 con stubs usando ese puente de runtime y resolver la ingestión administrativa
mínima/índice de runtime antes de cerrarla con el retriever real.

## Detalle de gates

### Fase 0 · Crear el proyecto — Completada

- [x] El repositorio se instala con `uv sync` (`pyproject.toml`, `uv.lock`).
- [x] `uv run pytest`, `uv run ruff check .` y `uv run mypy src` terminan sin errores
  (última ejecución registrada en verde).
- [x] `.env`, `data/runtime/`, `*.db`, índices vectoriales, logs y exports están ignorados
  en `.gitignore`.
- [x] `README.md` declara el uso exclusivo de datos sintéticos.
- [x] Existe ADR de la base del repositorio: `docs/adrs/0001-python-uv.md` (la guía
  sugería el nombre `0001-monorepo-modular.md`; la decisión de runtime y herramientas
  está registrada).

### Fase 1 · Construir datos sintéticos — Completada

Evidencias del gate:

- [x] Hay 6 sesiones ficticias coherentes: `PAC-001` y `PAC-002`, 3 sesiones cada uno.
  La guía sugiere ampliar a 3 pacientes × 3 sesiones cuando el pipeline sea estable;
  el gate solo exige 6.
- [x] Cada sesión contiene exactamente los 10 campos del contrato canónico.
- [x] `dataset.example.jsonl` y `golden_dataset.example.jsonl` usan los mismos
  `patient_id` y `session_id` canónicos (`TEN-DEMO-01:SES-PAC001-001..003` y
  `TEN-DEMO-01:SES-PAC002-001..003`, según el ADR 0006); los `expected_session_ids` de
  los casos existen en el dataset y pertenecen al mismo paciente.
- [x] `tests/fixtures/synthetic_sessions.py` usa los mismos identificadores, textos y
  topics que el dataset.
- [x] No aparecen los nombres obsoletos `notes` ni `expected_risk_flag`.
- [x] Fechas en `YYYY-MM-DD`, `session_id` únicos, con formato
  `<tenant_id>:<identificador_opaco>` y numeración continua por paciente.
- [x] `data/README.md` explica origen, límites, versionado, formato de `session_id` y
  la checklist de revisión humana antes de release.
- [x] Existe manifiesto del dataset en `data/synthetic/manifest.json` con
  `dataset_version`, `change_note`, `synthetic: true` y lista de archivos.
- [x] La prueba `tests/unit/test_synthetic_dataset_contract.py` valida el contrato de
  10 campos, IDs únicos y fechas ISO, la coherencia con golden y fixtures, el manifiesto
  y la ausencia de PII (correos, teléfonos, DNI y NIE).

### Fase 2 · Construir el primer RAG — Completada

- [x] La ingesta rechaza fuentes sin permiso (`allowed_for_indexing: false`), manifiestos
  inválidos y archivos cuyo SHA-256 no coincide (`validate_manifest`, pruebas en
  `tests/unit/test_ingestion.py`).
- [x] Cada chunk conserva `source_id`, `chunk_id`, `source_version`, `section`, `page` y
  `chunk_index` en los metadatos vectoriales. No existe todavía `chunking_version`
  (el baseline lo declara como "sin versión explícita").
- [x] La búsqueda devuelve resultados tipados y reproducibles (`VectorRetriever`,
  `RetrievalResult`, `retrieval-v1`).
- [x] Existe golden documental con preguntas y chunks esperados:
  `data/evaluation/document_retrieval.v1.json` (18 casos).
- [x] Baseline registrado en `docs/evaluation/rag-baseline-v1.{md,json}`:
  `precision@5 = 0.222`, `recall@5 = 0.889`, `MRR@5 = 0.533`, latencia mediana y p95.
- [x] La CLI muestra texto, score y cita sin invocar agentes:
  `uv run python -m copiloto_clinico_ia.cli.rag search --index-dir ... --query ...`.

Notas que conviene conocer:

- La guía proponía dos módulos (`cli.ingest_knowledge`, `cli.search_knowledge`); el
  repositorio usa `copiloto_clinico_ia.cli.rag` con subcomandos `index`, `search` y
  `evaluate`. La función es equivalente.
- `ai/schemas/evidence.py` aparece en el anexo A de la guía como parte de la fase 2, pero
  no existe todavía; se necesita de verdad en la fase 5.
- El paso 2.4 propone experimentos comparativos de `chunk_size` (300/600/1000),
  `overlap` (0/50/100), `top_k` (3/5/10) y modelo de embeddings. Solo está medido el
  baseline con `top_k=5`. La precisión@5 baja (0.222) sugiere que `top_k=5` trae ruido,
  pero el recall@5 es alto. Conviene hacer estos experimentos controlados antes de
  confiar en el retrieval para el agente (no bloquean el inicio de la fase 4).
- `rag_bench.py` y `rag_evaluation.py` son el **banco de pruebas** de esta fase (índice y
  manifiesto de evaluación aislados). No son la vía de acceso del sistema real; ver más abajo.

### Fase 3 · Añadir memoria longitudinal — Completada

Lo que ya cumple el gate:

- [x] Las migraciones Alembic crean una base SQLite vacía sin intervención manual
  (`migrations/versions/0001_...`, `0002_...`; pruebas de integración).
- [x] `domain` y `application` no importan SQLAlchemy ni ChromaDB (comprobado por
  búsqueda de imports).
- [x] Las consultas SQL filtran por `tenant_id` cuando corresponde
  (`infrastructure/persistence/sqlalchemy/repositories.py`).
- [x] `patient_memory` exige `tenant_id` y `patient_id`; la escritura usa un puerto
  dedicado con ámbito, procedencia, metadatos cerrados y colección preexistente (ADR 0005).
- [x] Las pruebas demuestran cero cruces entre tenants y pacientes
  (`tests/integration/test_chroma_query.py`,
  `tests/integration/test_chroma_patient_memory_write.py` y pruebas de repositorios).
- [x] `session_id` enlaza registro SQL, metadatos vectoriales y auditoría con el mismo
  identificador canónico, demostrado por
  `tests/integration/test_session_id_traceability.py`: fila de `session`, informe SOAP
  aprobado, evento de auditoría y chunk de `patient_memory` comparten
  `tenant-a:sesion-1`, y una consulta con otro tenant o paciente devuelve `[]`.

Aclaración sobre los casos de uso en esta fase:

- El formato de `session_id` ya está alineado mediante el ADR 0006: dataset, golden,
  fixtures y esquema SQL usan `<tenant_id>:<identificador_opaco>` sin mapeos en
  adaptadores ni relajación de la migración.
- El paso 3.4 de la guía pide que los **futuros** casos de uso reciban interfaces y no
  importen SQLAlchemy; no exige que existan casos de uso concretos para cerrar el gate.
  Por eso `application/ports/` y los adaptadores SQL/vector son suficientes aquí.
- El composition root y el primer caso de uso real (`RetrieveKnowledge`) pertenecen al
  puente hacia la fase 4, no al cierre de la fase 3.
- El flujo de autorización, aprobación humana y persistencia coordinada pertenece a la
  fase 8. Su ausencia no invalida la estructura de la fase 3, pero impide considerar
  operativo ningún guardado en memoria de paciente.

### Fase 4 · Coordinar con LangGraph — No iniciada

No existe el directorio `workflows/`. La guía permite nodos con stubs, pero pide que el
nodo `retrieve` use el **retriever real de la fase 2**. El banco de evaluación
(`rag_bench.create_retriever()`, con su manifiesto, índice aislado y marcador
`rag-bench-complete.json`) no debe ser la entrada del sistema real.

El puente de runtime de la Unidad 1 ya existe y está documentado en el ADR 0007:

- [x] Puerto `ChunkRetriever` en `application/ports/retrieval.py`.
- [x] Caso de uso `RetrieveKnowledge` en `application/use_cases/retrieve_knowledge.py`,
  que construye internamente el filtro `knowledge_base` y devuelve
  `RetrieveKnowledgeResult` con resultado y citas.
- [x] Composition root `composition.py` con `RuntimeContainer` y `build_runtime`,
  que cablea `SentenceTransformerProvider`, `ChromaVectorStore`, `VectorRetriever` y
  `RetrieveKnowledge` a partir de `Settings` sin depender del banco de evaluación.

Para cerrar la fase 4 con el **retriever real** (gate: ejecución completa con stubs sin
red) hace falta además un índice en el almacén de runtime. Hoy solo existe el índice del
banco de evaluación. Por tanto, la ingestión administrativa de runtime (al menos una
versión mínima) debe estar disponible antes de dar por cerrada la fase 4; los nodos
pueden empezar con dobles mientras tanto.

Después ya se puede montar el flujo con stubs:
`sanitize -> flag_risk -> retrieve -> analyze -> verify -> draft_soap -> human_review -> persist`.

### Fases 5 a 9 — No iniciadas

- **Fase 5:** `ai/agents/single_agent.py`, `ai/prompts/single_analysis/v1.yaml`,
  `ai/schemas/agent_output.py`, `ai/schemas/evidence.py`, `LLMGateway` y baseline.
- **Fase 6:** CrewAI y Critic como experimento comparable (solo si mejora métricas).
- **Fase 7:** evaluación de generación, VersionStamp, trazas, PII, audit log y CI.
- **Fase 8:** Streamlit, FastAPI, revisión humana y persistencia con compensación.
- **Fase 9:** CONTRIBUTING, SECURITY, LICENSE, release `v0.1.0`.

## Dónde encaja la integración de embeddings y retrieval que se propuso

La propuesta de **composition root + casos de uso** no es una fase nueva de la guía: es el
puente que la propia guía asume entre la fase 2/3 y la fase 4. Se puede ordenar así:

| Unidad | Contenido | Relación con la guía | ¿Cuándo? |
| --- | --- | --- | --- |
| Unidad 1 | Puerto `ChunkRetriever`, `RetrieveKnowledge`, `RetrieveKnowledgeResult`, `composition.py` y ADR 0007 | Prerequisito de Fase 4; primer caso de uso real, no requisito del gate de Fase 3 | **Completada**; la Fase 4 puede empezar con stubs sobre este puente |
| Unidad 2 | `Document`/`Chunk`/`Manifest` y caso de uso de ingesta ya movidos a dominio/aplicación; quedan parámetros de chunking en `Settings`, identidad de índice y CLI administrativo | Necesita al menos una versión mínima para tener índice de runtime en Fase 4; el resto es deuda de Fase 2/3 | En curso: el mínimo de índice de runtime es necesario antes de cerrar Fase 4 |
| Unidad 3 | `RetrievePatientMemory` con autorización SQL y comando `init-store` | Fase 4 (el nodo `retrieve` también consulta memoria) y Fase 8 (escritura aprobada) | Puede empezar con stub en Fase 4; activar cuando exista escritura aprobada |

### Cuándo aparecen los casos de uso

Los casos de uso no son una fase: aparecen cuando hay un llamador que no debe conocer
adaptadores (workflow, CLI, API o frontend). Según la guía se reparten así:

| Momento | Casos de uso que aparecen | Motivo |
| --- | --- | --- |
| Fase 3 | Ninguno obligatorio | El gate solo exige puertos, adaptadores, migraciones y aislamiento; la guía deja la regla "los casos de uso reciben interfaces" para los que vengan. |
| Puente a Fase 4 (Unidad 1) | `RetrieveKnowledge` (implementado); `RetrievePatientMemory` queda para la Unidad 3 | El nodo `retrieve` necesita llamar al retriever real sin depender de `rag_bench`. |
| Fase 4 | Los que necesiten los nodos; el workflow en sí no es un caso de uso | LangGraph orquesta; cada nodo recibe sus dependencias. Un `RunWorkflow` fino solo si hace falta una entrada CLI para la demostración. |
| Fase 5 | Ninguno nuevo obligatorio | El agente único es una estrategia dentro del nodo `analyze`; su puerto es `LLMGateway`. |
| Fase 8 | La mayoría: listar pacientes autorizados, crear sesión, ejecutar análisis, revisar/aprobar, persistir informe aprobado con SQL + vector + auditoría y compensación, historial y exportación | La API y la interfaz no pueden acceder a infraestructura; cada endpoint se apoya en un caso de uso. |
| Administración (Unidad 2) | Ingesta de fuentes en runtime e inicialización de colecciones | Dejar de depender del banco de evaluación para construir el índice real. |

## Qué NO hacer todavía (según la guía)

- CrewAI y Critic antes de tener el agente único medido (fase 6).
- FastAPI o Streamlit antes de que el workflow funcione sin interfaz (fase 8).
- OpenTelemetry/LangSmith antes de tener nodos que observar (fase 7).
- PostgreSQL, Docker, Kubernetes, Kafka, Redis, microservicios o base de grafos: fuera del
  MVP o posteriores al MVP.
- Más agentes para compensar un retrieval con poca precisión: primero se corrigen fuentes,
  chunking, consultas, metadatos y `top_k`.

## Próximos tres pasos concretos

1. **Iniciar la fase 4** con stubs: `workflows/state.py`, `routing.py`, `graph.py` y nodos,
   con el nodo `retrieve` llamando al caso de uso real `RetrieveKnowledge` a través de
   `composition.build_runtime()` y pruebas para todas las rutas. Ningún `persist` sin
   `human_review.approved = true`.
2. **Completar la fase 4** añadiendo la ingestión administrativa mínima para tener índice
   en runtime y ejecutar el flujo completo con el retriever real sin red. Después,
   continuar con la fase 5 (agente único).
3. **Preparar la Unidad 3** (`RetrievePatientMemory` con autorización SQL y comando
   `init-store`) cuando el workflow necesite consultar memoria de paciente; la escritura
   aprobada seguirá reservada a la fase 8.

Opcional recomendable en paralelo: completar los experimentos de la fase 2 (chunking,
`top_k`, embeddings) porque el baseline actual tiene `precision@5 = 0.222`; es una
oportunidad de aprendizaje directamente alineada con la guía antes de llegar al agente.

## Cómo usar esta referencia

1. Antes de empezar una tarea, mira la fase actual y su gate.
2. No pases a la siguiente hasta que todos los `[x]` sean demostrables.
3. Registra las decisiones que cambian límites o tecnologías en un ADR.
4. Si un término no suena, consulta el glosario de la guía; si algo pertenece a una fase
   posterior, anótalo y sigue.
