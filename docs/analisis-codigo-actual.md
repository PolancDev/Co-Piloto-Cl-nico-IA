# Análisis del código actual: qué hace cada elemento y qué flujo sigue

- **Fecha:** 2026-12-16
- **Alcance:** estado real del repositorio en el commit `6778404` más los cambios
  locales sin confirmar (28 archivos nuevos y 9 modificados).
- **Naturaleza:** análisis técnico de arquitectura y código. No es documentación
  clínica ni una validación de uso real. Todo el material del repositorio es
  sintético.
- **Cómo se ha elaborado:** lectura completa de `src/`, `tests/`, `migrations/`,
  `docs/`, `data/` y configuración; ejecución de `pytest`, `ruff` y `mypy`; y
  consulta de documentación externa (Context7) para las APIs de ChromaDB y
  pydantic-settings que el código utiliza.

---

## 1. Resumen ejecutivo

El repositorio implementa hoy **dos bloques funcionales completos y un tercero a
medias**, sobre un esqueleto hexagonal que todavía no tiene capa de casos de uso:

| Bloque | Estado real | Qué existe |
| --- | --- | --- |
| Fase 1 — Base reproducible | Completa | `uv`, Python 3.14, pytest, ruff, mypy, datos sintéticos, límites documentados |
| Fase 2 — RAG documental | Completa y medida | chunking, manifiesto con hash, ingesta, adaptador Chroma, retriever, citas, banco local, evaluación con métricas |
| Fase 3 — Memoria longitudinal | Infraestructura completa, orquestación ausente | migraciones SQL, motor SQLite, UnitOfWork, 5 repositorios, escritura endurecida de `patient_memory` |
| Fase 4+ — Workflow, agentes, API, UI | No iniciada | no hay `workflows/`, ni LLM, ni prompts, ni FastAPI, ni frontend |

Lo que **no** existe todavía, y conviene tenerlo presente para no leer el README
como si describiera algo ya construido:

- no hay `application/use_cases/`: ningún caso de uso orquesta la persistencia;
- no hay autorización ni contexto autenticado (tenant/profesional) en ningún punto;
- no hay flujo de aprobación humana (Human-in-the-Loop);
- no hay escritura automática de auditoría: `audit_events` solo se usa si alguien
  lo invoca a mano;
- no hay workflow LangGraph, ni agente, ni gateway LLM, ni generación SOAP;
- el CLI instalado (`copiloto-clinico-ia`) sigue siendo un saludo; el banco RAG se
  ejecuta como módulo (`python -m copiloto_clinico_ia.cli.rag`).

**Estado del gate técnico, verificado en esta sesión:**

```text
uv run pytest          -> 608 casos recolectados, 2 omitidos, 0 fallos
uv run ruff check .    -> All checks passed!
uv run mypy src        -> Success: no issues found in 33 source files
```

Los 2 casos omitidos son los que crean enlaces simbólicos en Windows
(`tests/integration/test_longitudinal_connection.py`).

**Conclusión de una frase:** el proyecto tiene un RAG documental pequeño pero
correctamente aislado y evaluado, y una capa de persistencia SQL defensiva y muy
probada; lo que falta no es infraestructura sino la capa de aplicación que una
esas piezas con reglas de autorización y aprobación humana.

---

## 2. Mapa del repositorio

```text
pyproject.toml                 Paquete, dependencias, entry point, pytest, ruff, pyright
alembic.ini                    Solo script_location; la conexión se exige por -x db_path
uv.lock                        Resolución fijada de dependencias

src/copiloto_clinico_ia/
  __init__.py                  __version__ y main() de saludo (entry point instalado)
  settings.py                  Settings (pydantic-settings): modelo, top_k, rutas, colecciones
  rag_bench.py                 Composición del banco sintético: preflight, index, validate_index, search
  rag_evaluation.py            Evaluación del retrieval: catálogo, dataset, métricas, informe
  domain/value_objects/
    retrieval_filter.py        RetrievalFilter: filtro de búsqueda con invariantes por colección
    patient_memory.py          PatientMemoryScope: ámbito + procedencia de un lote de memoria
  application/ports/
    embeddings.py              EmbeddingProvider (embed_documents / embed_query)
    vector_store.py            VectorRecord, VectorMatch, VectorStoreWriter, VectorStoreReader
    patient_memory.py          PatientMemoryWriter y PatientMemoryScopeConflictError
    repositories.py            Puertos de profesional, paciente, sesión, SOAP y auditoría
    unit_of_work.py            UnitOfWork: una transacción por contexto, commit explícito
  application/dto/
    retrieval.py               RetrievedChunk y RetrievalResult (contrato de salida)
    patient_memory.py          PatientMemoryWriteRecord (registro sin metadatos libres)
  ai/rag/
    chunking.py                Document, Chunk, TextChunker (ventanas + sección + página)
    ingestion.py               Manifest, validación, hash, VectorIngestionPipeline
    retriever.py               VectorRetriever (embedding de consulta + validación de respuesta)
    citations.py               build_citations: citas únicas y validación estricta
    filters.py                 Constructores de filtros para cada colección
  ai/models/
    sentence_transformer.py    Adaptador de Sentence Transformers (documento vs consulta)
  infrastructure/persistence/
    vector/chroma.py           ChromaVectorStore: writer documental, reader, writer de memoria
    sqlalchemy/connection.py   Motor SQLite con foreign_keys ON por conexión
    sqlalchemy/repositories.py 5 repositorios SQL con ámbito en la propia sentencia
    sqlalchemy/unit_of_work.py UnitOfWork SQL con estados y commit explícito
  cli/rag.py                   Subcomandos index / search / evaluate confinados a data/runtime

migrations/
  env.py                       Exige -x db_path y prohíbe modo offline
  versions/0001_esquema_longitudinal.py   tenant, professional, patient, session
  versions/0002_soap_report_audit_event.py soap_report, audit_event, índices y triggers

data/knowledge/                Manifiesto de evaluación + 3 estudios sintéticos (.md y .pdf)
data/evaluation/               18 consultas etiquetadas + dataset de ejemplo de historial
data/synthetic/                Sesiones ficticias en JSONL
data/runtime/                  Índices y artefactos locales (ignorado por Git)

tests/unit/                    13 archivos, dobles sin red ni modelo
tests/integration/             11 archivos, Chroma real en tmp_path y SQLite migrada real
docs/                          Arquitectura, 5 ADR, baseline de evaluación, validación
```

---

## 3. Arquitectura por capas: qué depende realmente de qué

La regla del proyecto es `domain` ← `application` ← (`ai`, `infrastructure`) ←
(`cli`, `api`, `frontend`). El código la cumple, con un matiz:

| Módulo | Importa de | Verificado |
| --- | --- | --- |
| `domain/value_objects/*` | solo `pydantic` | ✅ sin frameworks de persistencia |
| `application/ports/*` | `domain`, stdlib | ✅ sin SQLAlchemy ni Chroma |
| `application/dto/*` | `ports`, `pydantic` | ✅ sin infraestructura |
| `ai/rag/*` | `domain`, `application` | ✅ la ingesta no conoce Chroma |
| `ai/models/*` | `settings` | ⚠️ importa `settings`, no un puerto de configuración |
| `infrastructure/persistence/vector/chroma.py` | `application`, `domain`, `settings` | ✅ implementa puertos |
| `infrastructure/persistence/sqlalchemy/*` | `application/ports` | ✅ |
| `cli/rag.py` | `rag_bench`, `rag_evaluation` | ⚠️ no llama a casos de uso, porque no existen |
| `rag_bench.py`, `rag_evaluation.py` | todo lo anterior | ⚠️ son **composición** en la raíz del paquete, no en `cli/` |

Dos observaciones estructurales:

1. **`rag_bench.py` y `rag_evaluation.py` viven en la raíz del paquete**, no en
   `cli/` ni en `application/`. Funcionalmente son "composition root + caso de uso
   de evaluación". Es aceptable para una fase didáctica, pero cuando exista
   `application/use_cases/`, estos módulos deberían reducirse a cableado.
2. **`ai/models/sentence_transformer.py` y `chroma.py` leen `Settings`
   directamente.** Es una dependencia de configuración global, no de un puerto.
   Hoy no rompe nada porque hay un único entorno; en cuanto haya más de un índice
   con modelos distintos (ya ocurre: el banco fuerza su propia colección), el
   patrón se vuelve frágil.

---

## 4. Configuración: `settings.py`

`Settings` es un `BaseSettings` de pydantic-settings. Campos:

| Campo | Default | Validación |
| --- | --- | --- |
| `embedding_model_name` | `all-MiniLM-L6-v2` | no vacío tras `strip()` |
| `retrieval_top_k` | `5` | `> 0` |
| `vector_store_path` | `data/runtime/chroma` | `Path`, sin validación de ubicación |
| `knowledge_collection_name` | `clinical_guides` | no vacío |
| `patient_memory_collection_name` | `patient_memory` | no vacío |

Reglas:

- `model_config` lee `.env` si existe (`env_file=".env"`) e ignora variables
  extra (`extra="ignore"`). Los nombres de variable son los de los campos en
  mayúsculas y sin distinguir mayúsculas/minúsculas (`EMBEDDING_MODEL_NAME`,
  `RETRIEVAL_TOP_K`, ...), según el comportamiento por defecto de
  pydantic-settings (`case_sensitive=False`).
- Un `model_validator(mode="after")` exige que las dos colecciones físicas
  tengan **nombres distintos**. Es una defensa directa contra mezclar
  conocimiento con memoria de paciente por error de configuración.
- `_env_file=None` se usa en pruebas para aislar del `.env` real.

**Punto importante de nomenclatura.** Hay dos espacios de nombres:

- **Colección lógica** (la que aparece en contratos y filtros):
  `"knowledge_base"` y `"patient_memory"`.
- **Colección física** (el nombre real en Chroma): la decide `Settings`.

El default de conocimiento es `clinical_guides`, no `knowledge_base`. Por eso
`ChromaVectorStore` mantiene un diccionario `{"knowledge_base": ..., "patient_memory": ...}`
y traduce siempre. El banco de evaluación fuerza `rag_evaluation_v1` y una
colección de memoria ficticia `rag_evaluation_unused_memory` para que nunca
pueda escribir memoria real.

---

## 5. Dominio y contratos

### 5.1 `RetrievalFilter` (`domain/value_objects/retrieval_filter.py`)

Es el único objeto de dominio "de verdad" del RAG. Modelo pydantic **mutable**
(no `frozen`), con dos ramas excluyentes:

- `collection="knowledge_base"`: prohíbe `tenant_id` y `patient_id`; permite
  `source_id` y `source_version`; exige que `source_version` venga acompañado de
  `source_id`.
- `collection="patient_memory"`: exige `tenant_id` y `patient_id` no vacíos;
  prohíbe `source_id` y `source_version`.

Como es mutable, tanto `VectorRetriever.retrieve()` como
`ChromaVectorStore.query()` **reconstruyen** el filtro antes de usarlo. Es una
defensa contra mutación entre la validación y el uso (hay pruebas específicas:
`test_mutated_filter_rejected_without_calls_or_values`,
`test_query_revalidates_mutated_filter_before_client`).

Limitación conocida: el filtro **no tiene `session_id`**, así que la memoria de
paciente se consulta siempre a nivel de paciente (todas sus sesiones), no de una
sesión concreta.

### 5.2 `PatientMemoryScope` (`domain/value_objects/patient_memory.py`)

`frozen=True, extra="forbid"`. Campos: `tenant_id`, `patient_id`, `session_id`,
`soap_report_id` (todos no vacíos) y `soap_report_version` (entero `>= 1`, sin
`bool`). No autentica ni autoriza: solo identifica destino y procedencia.

### 5.3 DTOs de recuperación (`application/dto/retrieval.py`)

`RetrievedChunk` (`extra="forbid"`) es el contrato más estricto del proyecto:

- `chunk_id` y `text` no vacíos, `distance` finita (no `NaN`/`inf`).
- Si `collection="knowledge_base"`: exige `source_id`, `title`, `section`,
  `page` (entero `>= 1`) y `source_version`; y **prohíbe** `tenant_id`,
  `patient_id`, `session_id`.
- Si `collection="patient_memory"`: exige `tenant_id`, `patient_id` y
  `session_id`; y **prohíbe** los cinco campos de procedencia documental.

Es decir, el DTO hace imposible "mezclar" un fragmento documental con un
fragmento de memoria: falla en construcción.

`RetrievalResult` añade `query`, `collection`, `top_k`, `retrieval_version`
(`"retrieval-v1"`) y `chunks`, y valida que `len(chunks) <= top_k` y que todos
los chunks pertenecen a la misma colección.

### 5.4 Puertos vectoriales (`application/ports/vector_store.py`)

```text
VectorRecord  = record_id + text + embedding + metadata (Mapping[str, str|int|float|bool])
VectorMatch   = record_id + text + metadata + distance   (distancia nativa, no score)
VectorStoreWriter.upsert(records)                        -> siempre knowledge_base
VectorStoreReader.query(*, embedding, filters, top_k)    -> Sequence[VectorMatch]
```

Detalle clave de diseño (ADR 0005): **`upsert` no acepta colección**. Por tipo,
es imposible dirigir la ingesta documental a `patient_memory`. La memoria tiene
su propio puerto, `PatientMemoryWriter.upsert_patient_memory(*, scope, records)`.

### 5.5 Puertos SQL (`application/ports/repositories.py`, `unit_of_work.py`)

Los docstrings de este archivo son, en la práctica, la especificación funcional:

- **Todo filtro incluye tenant y profesional conjuntamente.** El prefijo de
  `session_id` no acredita autorización.
- **`False` significa "no coincide el ámbito", no "fallo técnico".** Los fallos
  técnicos se propagan.
- **`True` significa "insertado/actualizado".** Los duplicados lanzan excepciones
  específicas y genéricas: `DuplicateIdentifierError`,
  `DuplicateSoapReportVersionError`, `ApprovedSoapReportExistsError`, sin
  revelar tenant ni propietario.
- **Ningún repositorio hace commit ni cierra la conexión.** La transacción es de
  la `UnitOfWork`.
- `SoapApproval = Literal["draft","approved","rejected","superseded"]`.

`UnitOfWork` define un ciclo de vida estricto: una instancia por operación, no
reentrante, repositorios solo dentro del bloque activo, una única confirmación,
rollback al salir si no se confirmó, y liberación de recursos sin ocultar
excepciones.

---

## 6. Flujo A — Ingesta documental (de manifiesto a Chroma)

Entrada real hoy: `rag_bench.index()` desde el CLI. Cadena completa:

```text
cli.rag.main
  └─ rag_bench.index(index_dir)
       ├─ preflight(manifest.evaluation.json)          # validación sin efectos
       ├─ Settings(vector_store_path=index_dir, knowledge_collection_name="rag_evaluation_v1")
       ├─ SentenceTransformerProvider(settings)
       ├─ ChromaVectorStore(settings)
       ├─ VectorIngestionPipeline(embeddings, store, TextChunker(600, 100))
       ├─ por fuente: pipeline.ingest_document(manifest, document, source_file_path)
       └─ marcador rag-bench-complete.json (escritura atómica)
```

### 6.1 `preflight()` — validar antes de crear nada

`rag_bench.preflight()` no instancia adaptadores ni escribe archivos. Comprueba,
en este orden:

1. El manifiesto es un objeto JSON con `version == "1"`.
2. Contiene exactamente tantos documentos como `EXPECTED_SOURCES` (3).
3. El directorio de fuentes es exactamente `<manifiesto>/synthetic_studies`
   (resuelto, sin redirección).
4. Cada `path` es relativo, no absoluto, con padre exactamente ese directorio y
   extensión `.md`.
5. `Manifest.from_dict()` valida campos obligatorios, `sha256` de 64 hex y
   `allowed_for_indexing` booleano.
6. El nombre del archivo y su `source_id` coinciden con la tabla esperada, la
   versión es `0.1.0` y existe `owner` no vacío.
7. No hay rutas ni `source_id` duplicados.
8. `validate_manifest()`: campos no vacíos, autorización y **SHA-256 real**.
9. Tras leer el contenido, **recalcula el hash** y falla si cambió
   (mitigación de TOCTOU entre validación y lectura).
10. El contenido no está vacío y se decodifica como UTF-8.

Devuelve el SHA-256 del propio manifiesto y una lista de `Source(path, manifest,
document)` con el documento ya en memoria.

Los `.pdf` que existen en `synthetic_studies/` **no se usan**: el preflight solo
admite `.md`. No hay extracción de PDF en el proyecto.

### 6.2 `validate_manifest()` — la puerta de autorización

Función independiente y reutilizable:

- campos no vacíos y `sha256` con formato válido;
- `allowed_for_indexing=False` → `UnauthorizedSourceError` **antes** de embeber
  o escribir;
- con `verify_hash=True` exige `source_file_path` y compara el hash.

Se invoca **dos veces** en el flujo real: en `preflight` y otra vez dentro de
`ingest_document`. Es redundante a propósito: la ingesta no confía en que el
llamador haya validado.

### 6.3 `VectorIngestionPipeline.ingest_document()`

1. `validate_manifest(...)` (autorización + hash).
2. Comprueba `document.source_id == manifest.source_id`; si no,
   `ManifestValidationError`.
3. `TextChunker.chunk_document(document)`.
4. Si no hay chunks, devuelve `IngestionResult(chunks_indexed=0)` **sin llamar al
   modelo ni al almacén**.
5. `embed_documents(texts)` en un solo lote.
6. `_validate_embeddings`: número de vectores == número de chunks; al menos una
   dimensión; dimensiones homogéneas; solo números finitos (rechaza `bool`).
7. Construye `VectorRecord` con `record_id=chunk.chunk_id`, texto, embedding
   convertido a `float` y metadatos cerrados:

   ```text
   source_id, title, source_version, license, sha256, section, page, chunk_index
   ```

8. `vector_writer.upsert(records)` — un único `upsert`.

El constructor del pipeline **rechaza cualquier colección distinta de
`knowledge_base`**, así que ni por configuración se puede redirigir a memoria.

### 6.4 `TextChunker` — cómo se fragmenta realmente

- Parámetros por defecto: `chunk_size=600`, `chunk_overlap=100`. Valida
  `chunk_size>0`, `overlap>=0`, `overlap<chunk_size`.
- Si el `Document` trae `pages`, itera páginas ordenadas y conserva el número de
  página; si no, asume página `1`.
- Ventana deslizante con solapamiento. Si el corte cae en la segunda mitad de la
  ventana, retrocede al último espacio o salto de línea para no partir palabras.
  Al avanzar, alinea el inicio con un límite de palabra (`max(word_start, start+1)`
  evita bucles infinitos).
- Sección: regex `^(?:#+\s*)?(\d+(?:\.\d+)*)\s+.*` en modo multilínea. Solo
  detecta **encabezados numerados** (`## 3.2 Título`). Se conserva la última
  sección detectada; si un fragmento no trae encabezado, hereda la anterior.
- `chunk_id = f"{source_id}-{índice:04d}"`, con índice **global** al documento
  (no por página).
- `section` inicial = `"Intro"`, `page` inicial = `1`.

**Consecuencia práctica, visible en el baseline:** los tres estudios sintéticos
usan encabezados sin numerar (`## Identificación`, `## Resultados...`), así que
**todos los chunks quedan con `section="Intro"` y `page=1`**. El propio informe
lo advierte: "página y sección son las indexadas, no necesariamente páginas
físicas o encabezados reales". No es un bug de ejecución, pero sí una debilidad
de la citación: hoy la cita aporta `source_id + versión + chunk_id`, y
`section`/`page` son casi decorativos.

### 6.5 Marcador de índice completo

`rag_bench.index()` escribe `rag-bench-complete.json` con:

```text
manifest_version, manifest_sha256, embedding_model_name, retrieval_version,
chunk_size=600, chunk_overlap=100, collection="rag_evaluation_v1", chunks={source_id: n}
```

Se escribe primero en `.tmp` y luego `replace()`: **un fallo a mitad deja el
índice sin marcador, es decir, "incompleto"**, y `validate_index()` lo rechaza.
Además `index()` se niega a usar un directorio existente (`FileExistsError`).

### 6.6 Errores del flujo A

| Situación | Excepción |
| --- | --- |
| Fuente no autorizada | `UnauthorizedSourceError` (subclase de `PermissionError`) |
| Manifiesto inválido, hash distinto, `source_id` incoherente | `ManifestValidationError` |
| Archivo ausente | `FileNotFoundError` |
| Embeddings con conteo/dimensión/valores inválidos | `RuntimeError` |
| Directorio de índice ya existente | `FileExistsError` |
| Fuente sin fragmentos | `ValueError` en `rag_bench.index` |

Nada se escribe antes de validar autorización y hash. Es el invariante más
importante del bloque.

---

## 7. Flujo B — Recuperación

```text
VectorRetriever.retrieve(query, filters, top_k?)
  ├─ top_k efectivo (default del Settings, o el override)
  ├─ valida query no vacía, filtro es RetrievalFilter
  ├─ reconstruye el filtro (anti-mutación) y copia sus valores
  ├─ embedding_provider.embed_query(query.strip())
  ├─ valida vector: no vacío, números reales finitos
  ├─ vector_reader.query(embedding, filters=scope, top_k)
  ├─ valida len(matches) <= top_k
  ├─ por cada match:
  │    ├─ knowledge_base: si hay source_id/source_version en el filtro,
  │    │   el metadata debe coincidir exactamente
  │    ├─ patient_memory: metadata.tenant_id y metadata.patient_id deben coincidir
  │    ├─ distancia real y finita
  │    ├─ construye RetrievedChunk con los metadatos permitidos
  │    └─ cualquier ValidationError -> ValueError("Respuesta vectorial inválida")
  └─ RetrievalResult(query, collection, top_k, "retrieval-v1", chunks)
```

Principios que aplica:

- **El puerto no se cree a sí mismo.** Aunque el adaptador ya filtró, el
  retriever vuelve a comprobar el ámbito de cada resultado. Una respuesta
  "fuera de ámbito" invalida **todo el lote**, no se filtra en silencio.
- **Una respuesta vacía es éxito** (`chunks=[]`), no error.
- **Los errores del puerto se propagan** sin reintento ni conversión en éxito.
- **Los metadatos se seleccionan por lista blanca** (`_METADATA_FIELDS`).

**Hallazgo relevante:** esa lista blanca incluye `source_id, title, section,
page, source_version, tenant_id, patient_id, session_id`, pero **no**
`soap_report_id`, `soap_report_version` ni `chunk_index`. Para memoria de
paciente, el retriever **descarta la procedencia SOAP** que el adaptador sí
escribió. Si un caso de uso futuro necesita saber de qué informe aprobado salió
un fragmento de memoria, habrá que ampliar `RetrievedChunk` y
`_METADATA_FIELDS` (decisión pendiente, no urgente).

### 7.1 `ChromaVectorStore.query()` — el adaptador

1. Valida `top_k` (entero positivo, sin `bool`) y el embedding (no vacío, reales
   finitos) **antes** de tocar el cliente.
2. Reconstruye el filtro (misma defensa anti-mutación).
3. Traduce el filtro a `where` de Chroma:
   - `patient_memory` → `{tenant_id, patient_id}`, y como son dos criterios se
     envía `{"$and": [{"tenant_id": ...}, {"patient_id": ...}]}`;
   - `knowledge_base` → `source_id` y/o `source_version`;
   - sin criterios → `where=None` (búsqueda amplia).
4. `get_collection(nombre_físico)` — **no crea** la colección.
5. `query(query_embeddings=[...], n_results=top_k, include=["documents","metadatas","distances"], where=...)`.
   Según la documentación de Chroma (Context7), `query` devuelve resultados
   **anidados por consulta**: `ids[q][k]`, `documents[q][k]`, etc. El adaptador
   asume exactamente eso (`outer[0]`).
6. `_parse_matches()` valida la respuesta completa antes de devolver nada:
   - las cuatro claves existen, con exactamente un grupo;
   - ningún grupo tiene más filas que `top_k` y todos están alineados;
   - `id` y `document` son `str`, metadatos son `Mapping` de escalares;
   - **cada fila cumple los criterios del filtro** (si una sola no cumple,
     falla todo);
   - distancia real y finita.

El adaptador **no reintenta** y **no convierte errores en éxito**. Es coherente
con el ADR 0005: la idempotencia por ID estable permite que el futuro caso de uso
reintente y audite.

### 7.2 `SentenceTransformerProvider` — embeddings

- Implementa `EmbeddingProvider` con dos métodos **distintos**:
  `encode_document` para indexar y `encode_query` para consultar. Es una decisión
  del ADR 0002: algunos modelos usan instrucciones distintas para documento y
  consulta, y mezclarlas cambia el espacio vectorial.
- `embed_documents([])` devuelve `[]` sin llamar al modelo.
- `embed_query("")` lanza `ValueError`; exige exactamente un vector de dimensión
  no nula.
- Convierte a `float32` con NumPy y devuelve listas de `float`.
- **Cambiar de modelo o de estrategia exige reindexar**; está documentado en el
  propio docstring y en el ADR.

---

## 8. Flujo C — Citas documentales

`build_citations(result)` convierte un `RetrievalResult` de `knowledge_base` en
`tuple[Citation, ...]`:

- rechaza cualquier resultado que no sea `knowledge_base`, incluso vacío;
- rechaza chunks con metadatos de paciente (defensa contra mutación);
- valida `source_id`, `source_version`, `chunk_id`, `title`, `section` como texto
  no vacío y `page` como entero `>= 1`;
- deduplica por `(source_id, source_version, chunk_id)` **conservando el primer
  orden de aparición**;
- si dos apariciones de la misma clave tienen metadatos distintos, **rechaza
  todo** el resultado (`ValueError`).

`Citation` es `frozen`. La página se documenta explícitamente como "indexada, no
necesariamente física". `rag_bench.search()` la renombra a
`pagina_indexada_no_fisica` en la salida JSON para no inducir a error.

---

## 9. Flujo D — CLI y banco local

```text
uv run python -m copiloto_clinico_ia.cli.rag index    --index-dir <dir>
uv run python -m copiloto_clinico_ia.cli.rag search   --index-dir <dir> --query "..." [--top-k N]
uv run python -m copiloto_clinico_ia.cli.rag evaluate --index-dir <dir> --output-dir <dir>
```

- `_index_dir` es un `argparse` type: resuelve la ruta y exige que esté **dentro
  de `data/runtime/`** y que no sea la propia raíz. Cualquier otra ruta es
  `ArgumentTypeError` (argparse sale con código 2).
- `index` → `rag_bench.index`.
- `search` → `rag_bench.search`: valida el índice, compone retriever, recupera con
  filtro amplio de conocimiento, construye citas y devuelve un dict serializable.
- `evaluate` → `rag_evaluation.run`.
- **Frontera de errores:** `FileExistsError` tiene mensaje específico; cualquier
  otra excepción se reduce a un mensaje genérico y código 1, para no filtrar
  rutas, consultas ni trazas de proveedores.
- `evaluate` devuelve código 1 si el informe **no es oficial** (hubo errores
  técnicos), aunque se haya escrito el informe.

Nota: el entry point instalado `copiloto-clinico-ia` sigue apuntando a
`copiloto_clinico_ia:main`, que solo imprime un saludo. No hay conexión entre el
CLI instalado y el banco RAG.

---

## 10. Flujo E — Evaluación del retrieval

`rag_evaluation.run(index_dir, output_dir)` es el flujo más "de ingeniería" del
repositorio. Pasos:

1. **Confina rutas:** `index_dir` y `output_dir` deben estar dentro de
   `data/runtime/`, ser distintos y no ser ancestros uno del otro.
2. **Rechaza sobrescritura:** si `output_dir` existe → `FileExistsError`.
3. `rag_bench.preflight()` → hash del manifiesto + fuentes.
4. `catalog(sources)`: **re-fragmenta** las fuentes con `TextChunker(600,100)` y
   construye el catálogo determinista `{(source_id, version, chunk_id):
   Reference}`. No consulta el índice: las etiquetas se definieron antes de ver
   rankings. Falla si hay chunks duplicados.
5. `load_dataset()`: exige versión `document-retrieval-v1`, `manifest_sha256`
   coincidente, **exactamente 18 casos**, ids y preguntas únicos, cada `expected`
   con solo las tres claves `source_id/source_version/chunk_id`, referencias
   existentes en el catálogo y **una sola fuente por caso**; y **6 casos por
   fuente**.
6. `rag_bench.validate_index()` y comprobación de que el marcador coincide con el
   catálogo (`marker["chunks"] == counts`).
7. **Copia aislada:** hashea todos los archivos del índice (`_file_hashes`,
   rechazando enlaces simbólicos), crea `output_dir`, `copytree` a
   `index-snapshot`, y vuelve a hashear original y copia. Si algo cambió durante
   la copia, aborta. El índice original **nunca se abre con Chroma**.
8. `evaluate_cases()` sobre un retriever construido contra la copia.
9. Escribe `rag-baseline-v1.json` y `rag-baseline-v1.md` con modo `"x"` (no
   sobrescribe).

### 10.1 Métricas

`score(expected, ranking, k=5)`:

- `precision@k = |expected ∩ ranking[:k]| / k` (aciertos **únicos** / K fijo);
- `recall@k = |expected ∩ ranking[:k]| / |expected|`;
- `MRR@k = 1 / primer rango` (0 si no hay acierto).

Agregación **macro** (media de casos). Latencia por caso con
`perf_counter` (incluye embedding + retrieval, excluye inicialización). P95 por
"nearest rank": `sorted[ceil(0.95·n) - 1]`.

Un fallo técnico en un caso **no se convierte en miss**: se marca `status:
"error"` con `error_type`, se excluye de las métricas y `official` pasa a
`False`. El CLI devuelve 1 en ese caso.

### 10.2 Lectura del baseline publicado

```text
18/18 casos válidos, official=true
precision@5 = 0.222   (~1,1 aciertos por cada 5 recuperados)
recall@5    = 0.889
MRR@5       = 0.533   (primer acierto, de media, en el puesto ~2)
latencia    = 18,2 ms mediana / 62,9 ms p95
10 chunks por fuente (30 en total)
```

Interpretación honesta: **precision@5 bajo no significa mal retrieval**. Con 1–2
fragmentos relevantes por consulta y K=5, el máximo alcanzable es 0,2–0,4. El
dato que importa es `recall 0,89` con `MRR 0,53`: casi siempre se recupera la
evidencia, pero a menudo no en primer lugar. El caso `anx-06` tiene recall 0 y
aparece el primero en el informe.

---

## 11. Flujo F — Persistencia SQL

### 11.1 Motor (`sqlalchemy/connection.py`)

`create_sqlite_engine(db_path, allow_create=False)`:

- rechaza enlaces sin destino, extensiones distintas de `.db/.sqlite/.sqlite3`,
  directorio padre inexistente, destino que no sea archivo regular;
- con `allow_create=False` exige que el archivo exista y abre en **modo URI
  `rw`** (`mode=rw`), de modo que una base desaparecida no se recrea por
  accidente;
- con `allow_create=True` (solo migraciones) crea si hace falta;
- registra un listener `connect` que, **en cada conexión**, ejecuta
  `PRAGMA foreign_keys = ON` y **verifica** que quedó activo (`fetchone() == (1,)`).
  Lo hace con `autocommit` temporal para que el PRAGMA se ejecute fuera de
  transacción, y restaura el valor anterior en `finally`.
- El motor es "prestado": quien lo recibe debe liberarlo.

Este punto es el que hace que las claves foráneas compuestas sean efectivas en
SQLite, que por defecto las ignora.

### 11.2 Migraciones

**`0001_longitudinal`** crea:

| Tabla | Notas |
| --- | --- |
| `tenant` | PK `id`; CHECK: no vacío y **sin `:`** |
| `professional` | PK `id`, FK `tenant_id`, UNIQUE `(tenant_id, id)` |
| `patient` | PK `id`, FK `tenant_id`, FK compuesta `(tenant_id, professional_id)`, UNIQUE `(tenant_id, id)` |
| `session` | PK `id`, FKs compuestas a profesional y paciente, CHECK de formato de `id`, CHECK de `status`, CHECK de coherencia `occurred_at`/`sanitized_text` |

Detalles que importan:

- `id` es único **globalmente** y además `(tenant_id, id)` es único. Eso es lo que
  permite las FK compuestas: una relación nunca puede cruzar tenants.
- Formato de `session.id`: `<tenant_id>:<opaco>`, exactamente un `:` en la
  posición correcta, opaco no vacío y sin `:` adicional. **El prefijo no acredita
  autorización**; el `tenant_id` va en columna propia.
- `status IN ('scheduled','completed','cancelled')`.
- `completed` exige `occurred_at` no nulo; cualquier otro estado lo exige nulo.
- `sanitized_text` solo puede existir si `status='completed'`. Agendar no
  autoriza a guardar contenido.

**`0002_soap_audit`**:

- crea el índice único `uq_session_tenant_id_id` sobre `session(tenant_id, id)`
  (necesario para las FK compuestas nuevas);
- `soap_report`: PK `id`, FK `tenant_id`, FK compuesta `(tenant_id, session_id)`,
  UNIQUE `(session_id, version)`, CHECKs de no vacío, `version>=1` y `approval`
  permitido; índice `(tenant_id, session_id)`; **índice único parcial**
  `uq_soap_report_session_approved` con `WHERE approval='approved'` → como máximo
  **un informe aprobado por sesión**, sin impedir el historial de borradores;
- `audit_event`: PK `id`, FK `tenant_id`, FK compuesta a `session`, CHECKs de no
  vacío, índice `(tenant_id, session_id, timestamp)`, y **dos triggers**
  (`trg_audit_event_no_update`, `trg_audit_event_no_delete`) que abortan
  `UPDATE`/`DELETE`: solo inserción y lectura;
- `downgrade()` reversible: borra triggers, tablas e índice auxiliar.

`migrations/env.py` exige `-x db_path=<ruta>`, prohíbe modo `--sql` y usa
`transactional_ddl=True`.

### 11.3 `SqlAlchemyUnitOfWork`

Máquina de estados: `nueva → inicializando → activa → (confirmada | fallida) →
cerrada`.

- `__enter__`: exige estado `nueva`; abre conexión y transacción; instancia los
  cinco repositorios **con la misma conexión**; si algo falla, limpia y agrupa
  errores en `BaseExceptionGroup`.
- Propiedades `professionals/patients/sessions/soap_reports/audit_events`:
  exigen estado `activa`; fuera del bloque lanzan `RuntimeError`.
- `commit()`: solo una vez, dentro del bloque; **cierra la conexión** tras
  confirmar, de modo que no se pueda escribir después. Si el commit falla, el
  estado pasa a `fallida` y no se permite reintento.
- `__exit__`: si no se confirmó, hace rollback; cierra la conexión; propaga la
  excepción original; si además falla la limpieza, lanza `BaseExceptionGroup` con
  ambos errores. Una excepción posterior a un commit exitoso **no revierte** lo ya
  confirmado.

Esto está cubierto con 15 pruebas de integración que fuerzan fallos de commit,
de rollback, de cierre y de inicialización.

### 11.4 Repositorios (`repositories.py`)

Patrón común: **el ámbito se comprueba en la propia sentencia SQL**, no con una
lectura previa. Todas las escrituras usan:

```sql
INSERT INTO <tabla> (...) SELECT <parámetros> FROM <padre>
WHERE <padre>.tenant_id = :tenant_id AND ... RETURNING 1
```

Si el ámbito no coincide, la sentencia inserta 0 filas → el repositorio devuelve
`False` **sin revelar** si el ID existía. Es una decisión antienumeración
deliberada.

Traducción de errores: se inspecciona `sqlite_errorcode` **y el mensaje exacto**
(`"UNIQUE constraint failed: patient.id"`, etc.). Cualquier otra restricción se
propaga sin traducir. Es preciso pero **frágil ante cambios de mensaje de SQLite**
o ante un cambio de motor.

| Repositorio | Operaciones | Comportamiento clave |
| --- | --- | --- |
| Profesional | `exists(tenant_id, professional_id)` | solo pertenencia, no permisos |
| Paciente | `add`, `is_assigned` | alta solo si el profesional pertenece al tenant; duplicado → `DuplicateIdentifierError` |
| Sesión | `schedule`, `reschedule` | agenda solo si el paciente está asignado; reprograma solo si `status='scheduled'` y el profesional es el histórico; cambia **solo** `scheduled_at` |
| SOAP | `add`, `get_official`, `list_versions` | inserta solo con sesión en ámbito; traduce duplicado de id, duplicado de versión y "ya hay aprobado"; `get_official` solo devuelve `approved` |
| Auditoría | `append`, `list_for_session` | inserción con ámbito atómico; lectura ordenada por `timestamp, id` |

`get_official`, `list_versions` y `list_for_session` hacen `JOIN session` para
derivar el profesional: ni `soap_report` ni `audit_event` duplican
`professional_id`.

---

## 12. Flujo G — Escritura de `patient_memory` (endurecida)

```text
ChromaVectorStore.upsert_patient_memory(scope, records)
  ├─ revalida scope y cada record (anti-mutación)
  ├─ lote vacío -> return sin tocar el cliente
  ├─ _validate_patient_memory_batch:
  │     record_id únicos, chunk_index únicos, dimensión homogénea
  ├─ get_collection(nombre_físico de patient_memory)   # NO crea
  ├─ get(ids=[...], include=["metadatas"])             # estado previo
  ├─ _parse_existing_patient_memory: forma y pertenencia de ids
  ├─ _check_patient_memory_scope:
  │     claves exactamente {tenant_id, patient_id, session_id,
  │     soap_report_id, soap_report_version, chunk_index}
  │     y valores idénticos al scope y al chunk_index solicitado
  │     -> si no, PatientMemoryScopeConflictError y NO escribe
  ├─ metadatos construidos SOLO desde scope + chunk_index
  └─ un único upsert(ids, documents, embeddings, metadatas)
```

Propiedades garantizadas:

- **No hay metadatos libres**: el llamador no puede añadir claves. Se prohíben
  explícitamente los campos documentales (`source_id`, `title`, `section`,
  `page`, `source_version`).
- **No autcreación**: si la colección física no existe, falla de forma visible.
  Crear la colección es una operación explícita y separada.
- **Reintento idempotente** solo si coinciden ámbito, procedencia y
  `chunk_index`; no se comparan texto ni embedding.
- **Sin captura de errores**: el backend propaga; no se convierte en éxito.
- **Sin datos sensibles en mensajes**: los errores no incluyen texto clínico ni
  ids de paciente (hay prueba específica).

Lo que **no** hace, y es intencional (ADR 0005): no comprueba en SQL que el
profesional tenga acceso, que el paciente esté asignado, que la sesión exista ni
que el informe SOAP esté aprobado. Eso corresponde al futuro caso de uso, que hoy
no existe. **Por eso hoy no hay ningún camino de producción que escriba memoria
de paciente**: existe el puerto y el adaptador, pero ningún orquestador.

---

## 13. Modelo de datos resultante

```text
tenant 1─N professional 1─N patient 1─N session 1─N soap_report
   │            │              │            │
   └────────────┴──────────────┴────────────┴────── audit_event (solo inserción)

Todas las relaciones usan (tenant_id, id) compuesto. Ninguna cruza tenants.
```

Reglas de negocio ya codificadas en el esquema (no en Python):

- un paciente tiene un profesional responsable actual en el mismo tenant;
- una sesión conserva su profesional histórico, aunque el paciente se reasigne;
- una sesión `completed` tiene `occurred_at` y puede tener `sanitized_text`;
  `scheduled`/`cancelled` no tienen ninguno de los dos;
- como máximo un informe `approved` por sesión, pero varias versiones en total;
- la auditoría no se puede modificar ni borrar;
- `completed` **no** implica informe aprobado (decisión explícita del ADR 0003).

---

## 14. Pruebas: qué se está protegiendo

24 archivos de prueba (13 unitarios, 11 de integración), 608 casos, 2 omitidos.

**Unitarias (`tests/unit/`)**: sin red y sin modelo.

- `FakeCollection` / `FakeClient` para Chroma (`test_chroma_adapter.py`): verifican
  mapeo de nombres físicos, forma de `where`, orden y distancia nativa, respuesta
  malformada, respuesta fuera de ámbito, propagación de errores.
- `test_chunking.py`: límites de parámetros, fronteras de palabra, solapamiento,
  páginas, secciones, documento vacío.
- `test_ingestion.py`: manifiesto, hash, autorización antes de embeber, conteo y
  dimensión de embeddings, `source_id` incoherente, rechazo de colección.
- `test_retriever.py` / `test_retrieval_dto.py` / `test_citations.py`: contratos,
  mutación de filtros y DTOs, lotes parcialmente fuera de ámbito, distancias
  inválidas.
- `test_patient_memory_writer.py` (26 casos): metadatos exactos, colisiones,
  idempotencia, autocreación prohibida, no filtrar datos en errores.
- `test_rag_bench.py` / `test_rag_evaluation.py`: preflight real del manifiesto,
  marcador, confinamiento de rutas del CLI, métricas, no sobrescritura.

**Integración (`tests/integration/`)**: infraestructura real en `tmp_path`.

- Chroma real: filtrado por tenant/paciente antes de vecinos más cercanos,
  separación de colecciones, conflicto entre ámbitos.
- SQLite real migrada: existencia de tablas/columnas, FK entre tenants, CHECKs,
  duplicados, triggers de inmutabilidad, reversibilidad de `downgrade`.
- UoW real: transacción compartida, rollback sin commit, fallo de commit, fallo
  de inicialización, errores combinados.

**Estilo de las pruebas** (coherente con el proyecto): asertan el **tipo y el
mensaje** de las excepciones, comprueban que **no se escribió nada** cuando debía
fallar, y verifican que los mensajes **no filtran** ids ni texto.

---

## 15. Seguridad y privacidad: controles reales y huecos

**Controles implementados:**

| Control | Dónde |
| --- | --- |
| Autorización de fuente por manifiesto (`allowed_for_indexing`) | `ingestion.validate_manifest` |
| Integridad por SHA-256, con re-verificación tras lectura | `preflight`, `validate_manifest` |
| Separación lógica/física de colecciones, nombres distintos obligatorios | `Settings`, `ChromaVectorStore` |
| Imposibilidad de escribir memoria desde el writer documental | `VectorStoreWriter.upsert(records)` |
| Filtro obligatorio tenant+paciente en lectura de memoria | `RetrievalFilter`, `build_patient_memory_filter`, `query` |
| Revalidación anti-mutación de filtros y DTOs | retriever y adaptador |
| Ámbito en la propia sentencia SQL (no lectura previa) | 5 repositorios |
| FK compuestas por tenant + PRAGMA foreign_keys verificado | migraciones + `connection.py` |
| Auditoría inmutable (puerto + triggers) | `audit_event` |
| Metadatos cerrados en memoria de paciente | `_PATIENT_MEMORY_METADATA_KEYS` |
| Mensajes de error sin datos clínicos ni identificadores | repositorios y adaptadores |
| Rutas confinadas a `data/runtime/` | CLI y evaluación |
| Datos exclusivamente sintéticos | manifiestos, avisos en documentos, `.gitignore` |

**Huecos conocidos (por diseño de fase, no bugs):**

1. **No hay autenticación ni autorización de usuario.** No existe contexto
   autenticado; los repositorios reciben `tenant_id`/`professional_id` como
   parámetros. Los docstrings lo advierten, pero hoy nada impide pasar cualquier
   valor.
2. **No hay Human-in-the-Loop.** No existe transición de estados ni caso de uso
   que exija aprobación antes de escribir `soap_report`, `sanitized_text` o
   `patient_memory`.
3. **No hay auditoría automática.** `audit_events` no se escribe en ningún flujo.
4. **No hay PII/anonimización** (ni Presidio ni equivalente): no hay texto de
   paciente entrando al sistema todavía.
5. **No hay separación explícita logs técnicos / audit log** más allá de la tabla.
6. **Ventana de concurrencia** entre `get(ids)` y `upsert` en `patient_memory`:
   documentada en el ADR 0005; se mitiga con IDs estables, no se elimina.

---

## 16. Hallazgos, deuda técnica y riesgos

Ordenados por impacto real, no por elegancia.

### 16.1 Inconsistencias de documentación (alto impacto de lectura)

1. **`AGENTS.md` está desactualizado en un punto crítico.** Afirma que la suite
   completa falla porque `ingestion.py` importa `chunking` como módulo de nivel
   superior. Ya no es cierto: `ingestion.py` importa
   `copiloto_clinico_ia.ai.rag.chunking` y **los 608 casos pasan**. También
   describe el CLI como stub, lo que sigue siendo cierto, pero mezclado con el
   error anterior confunde el estado real.
2. **`README.md` enlaza ADR 0003, 0004 y 0005 que no están versionados** (están
   como archivos sin seguimiento). Un clon limpio tendría enlaces rotos.
3. **`docs/architecture.md` dice "Fase 3 en progreso"**, coherente, pero no
   menciona que `application/use_cases/` no existe: es el hueco central.
4. **`pyproject.toml` conserva `[tool.pyright] extraPaths` incluyendo
   `src/copiloto_clinico_ia/ai/rag`**, resto de cuando `chunking` se importaba
   plano. Es inofensivo, pero engaña sobre el estilo de importación esperado.

### 16.2 Riesgos de reproducibilidad del RAG

5. **Los parámetros de chunking están duplicados en cuatro sitios**:
   `VectorIngestionPipeline.__init__` (default), `rag_bench.index` (600/100),
   `rag_bench.validate_index` (compara contra 600/100) y
   `rag_evaluation.catalog` (600/100). Hoy coinciden; si alguien cambia uno, el
   catálogo y el índice divergen y las métricas dejan de ser comparables.
6. **No hay `chunking_version`.** El propio informe lo admite
   (`"chunking_version": "sin versión explícita (TextChunker actual)"`). Un cambio
   de algoritmo no es detectable por el marcador, solo por el tamaño/overlap.
7. **La reindexación no borra chunks huérfanos.** `upsert` por `chunk_id` es
   idempotente, pero si un documento se acorta, los chunks sobrantes permanecen en
   la colección. `rag_bench` lo evita creando siempre un directorio nuevo; la
   ingesta genérica no lo resuelve.
8. **`section`/`page` son casi decorativos** con los documentos actuales
   (encabezados sin numerar → todo `Intro`, `page=1`). Si la citación debe ser
   verificable, hace falta extracción paginada real o encabezados numerados.
9. **`precision@5` no es una métrica útil con este dataset** (1–2 relevantes por
   caso y K=5). Conviene reportar `precision@k` con `k = |expected|` o añadir
   `hit@1`/`hit@3` para no inducir a error en la lectura del baseline.
10. **El baseline usa `all-MiniLM-L6-v2` sobre textos en español.** El modelo es
    mayoritariamente inglés; el recall 0,89 es sorprendentemente bueno para un
    corpus de 30 chunks, pero no extrapola. No hay experimento con un modelo
    multilingüe, y el ADR 0002 ya advierte que cambiarlo exige reindexar.

### 16.3 Riesgos de contrato

11. **La procedencia SOAP se pierde al leer memoria** (`_METADATA_FIELDS` no
    incluye `soap_report_id`, `soap_report_version`, `chunk_index`). Habrá que
    decidir si el DTO de recuperación debe exponerla.
12. **`RetrievalFilter` no permite filtrar memoria por sesión**: la búsqueda es
    siempre longitudinal por paciente. Es coherente con el producto, pero debe
    ser una decisión explícita y probada cuando exista el caso de uso.
13. **La traducción de `IntegrityError` depende del texto exacto del mensaje de
    SQLite.** Es determinista en la versión actual y está probado, pero acopla el
    adaptador al dialecto. Si algún día se migra a PostgreSQL, esa capa se
    reescribe.
14. **`ChromaVectorStore` hereda nominalmente de los `Protocol`.** Funciona, pero
    convierte la conformidad estructural en herencia explícita; mezcla el rol de
    "implementación" con el de "declaración".

### 16.4 Higiene del repositorio

15. **28 archivos de la fase 3 están sin confirmar** (`git status`): migraciones,
    ADR 0003–0005, repositorios SQL, UoW, DTO y puerto de memoria, y 11 pruebas de
    integración. El trabajo está hecho y probado, pero no versionado.
16. **Artefacto `.pyc` dentro de `tests/unit/`**
    (`test_package.cpython-314-pytest-9.2.0.pyc`): no debería estar ahí.
17. **`chunking.py` incluye un bloque `if __name__ == "__main__"` de ejemplo** con
    `print`. Es código de experimentación en un módulo de producción.
18. **`data/knowledge/synthetic_studies/*.pdf` no se usan** y no hay extractor de
    PDF. Están versionados como material de prueba, pero el pipeline solo lee
    `.md`.
19. **`data/knowledge/manifest.example.yaml` apunta a `../private_knowledge/*.pdf`
    con `allowed_for_indexing: false`.** Es correcto como ejemplo de gobernanza,
    pero ese manifiesto **no** es el que usa el banco (`manifest.evaluation.json`).

### 16.5 Fortalezas que conviene no romper

- La separación "SQL oficial / vector derivado" está **impuesta por tipos**, no
  solo por convención.
- El ámbito viaja **dentro de la sentencia SQL**, no en una comprobación previa.
- Los adaptadores **validan la respuesta completa** antes de devolver datos.
- Los errores **nunca** se convierten en éxito ni en `False`.
- El baseline es **honesto**: registra errores, declara `official=false` si los
  hay, prohíbe sobrescribir y aísla el índice con una copia hasheada.
- 608 pruebas para ~2.600 líneas de `src` (33 archivos) es una ratio alta y sana.

---

## 17. Dónde encaja el flujo objetivo (y qué falta para llegar)

Flujo de referencia del proyecto:

```text
sanitize -> flag_risk -> retrieve -> analyze -> verify -> draft_soap
         -> human_review -> persist
```

Estado actual, pieza a pieza:

| Nodo | ¿Existe? | Qué hay / qué falta |
| --- | --- | --- |
| `sanitize` | ❌ | No hay PII ni anonimización. No hay texto de paciente entrando. |
| `flag_risk` | ❌ | No hay detección de riesgo. |
| `retrieve` | ✅ (documental) | `VectorRetriever` + `build_knowledge_filter` + citas. Memoria de paciente recuperable pero no orquestada. |
| `analyze` | ❌ | No hay LLM, ni prompts, ni gateway, ni estrategia. |
| `verify` | ❌ | No hay Critic. |
| `draft_soap` | ❌ | Existe la **tabla** `soap_report`, no la generación. |
| `human_review` | ❌ | No hay estado, ni transición, ni UI. |
| `persist` | 🟡 | Existen repositorios, UoW y writer de memoria; **falta el caso de uso** que autorice, escriba SQL + vector, audite y trate fallos parciales. |

**El hueco central es `application/use_cases/`.** Todo lo demás ya está
construido y probado esperando ser orquestado.

---

## 18. Siguiente unidad de trabajo recomendada

No es una decisión cerrada, pero el orden natural que respeta las dependencias es:

1. **`PersistApprovedSession` (caso de uso)**: recibe contexto autenticado
   (tenant, profesional), sesión y un borrador ya aprobado; dentro de una
   `UnitOfWork`:
   - verifica profesional en tenant (`professionals.exists`);
   - verifica paciente asignado (`patients.is_assigned`);
   - verifica sesión en ámbito (vía `soap_reports.get_official` o consulta
     equivalente);
   - verifica informe `approved` (`soap_reports.get_official`);
   - escribe `soap_report` si procede y `audit_events.append(...)`;
   - hace `commit()`;
   - **solo después**, invoca `PatientMemoryWriter.upsert_patient_memory` con el
     `PatientMemoryScope` derivado del informe aprobado;
   - si el vector falla, registra un evento de auditoría de fallo parcial y deja
     el estado reintentable (IDs deterministas).
2. **Contrato de auditoría funcional** (`action`, `actor`) y su política: qué
   acciones se registran obligatoriamente.
3. **`chunking_version` + fuente única de parámetros de chunking**, para que el
   baseline siga siendo comparable.
4. **Actualizar `AGENTS.md`** (bloqueo ya resuelto) y versionar los ADR 0003–0005.

Cada uno de estos pasos merece su propio gate; no conviene mezclarlos en una sola
entrega.

---

## 19. Gate de salida propuesto para esta fase

**Criterios verificables:**

- `uv run pytest` → 0 fallos (hoy: 608 recolectados, 2 omitidos).
- `uv run ruff check .` → limpio.
- `uv run mypy src` → limpio.
- El informe de evaluación publicado sigue siendo reproducible: índice nuevo,
  `HF_HUB_OFFLINE=1`, red bloqueada, `official=true`, 18/18 casos.
- Ningún archivo nuevo contiene datos reales, secretos ni rutas locales.
- Todo cambio de contrato (DTO, puerto, esquema) tiene ADR o actualización de uno
  existente.

**Comandos:**

```powershell
uv run pytest
uv run ruff check .
uv run mypy src
uv run pytest tests/unit/test_retriever.py tests/unit/test_patient_memory_writer.py -v
uv run pytest tests/integration/test_longitudinal_unit_of_work.py -v
```

---

## 20. Anexo: glosario mínimo

- **Colección lógica vs física**: `knowledge_base`/`patient_memory` son lógicos;
  `clinical_guides`/`patient_memory`/`rag_evaluation_v1` son los nombres reales
  en Chroma.
- **Distancia vs score**: el adaptador devuelve la distancia nativa de Chroma;
  menor es más parecido. No hay conversión a similitud.
- **Ámbito**: combinación de `tenant_id` (+ `professional_id`, `patient_id`,
  `session_id` según la operación) que restringe toda lectura y escritura.
- **Procedencia**: origen de un fragmento (`source_id`, `source_version`,
  `soap_report_id`, `soap_report_version`).
- **UoW**: objeto que delimita una transacción y expone repositorios sobre la
  misma conexión.
- **Marcador**: `rag-bench-complete.json`, prueba de que un índice se construyó
  completo con un manifiesto, modelo y chunking concretos.
- **Baseline**: medición reproducible de retrieval (`precision@5`, `recall@5`,
  `MRR@5`, latencias) sobre 18 consultas sintéticas etiquetadas a mano.

---

### Nota sobre fuentes externas

Se ha consultado Context7 para: forma de los resultados de `collection.query`
(anidado por consulta), sintaxis de `where` con `$and`, semántica de
`get_or_create_collection` frente a `get_collection`, y comportamiento de
pydantic-settings (nombres de variables sin distinguir mayúsculas, `_env_file=None`).
No se ha verificado contra documentación externa el comportamiento exacto de
`sqlite3.Connection.autocommit` en Python 3.14 más allá de lo que el propio código
y sus pruebas demuestran; se describe tal como está implementado y probado.
