# Copiloto clínico IA

Workspace de post-sesión para aprender **AI Engineering** mediante experimentos,
documentación y código reproducible.

## Propósito

Este repositorio es un entorno de aprendizaje para practicar el diseño, desarrollo,
evaluación y operación de soluciones de IA. El trabajo debe quedar organizado como
un workspace reproducible, preparado para post-sesión y basado en datos sintéticos.

## Límites

- El MVP solo utiliza datos sintéticos. La ingesta documental solo admite fuentes
  autorizadas en el manifiesto; una fuente con permisos pendientes no se indexa.
- No está preparado para uso clínico real, asistencia diagnóstica, tratamiento ni
  toma de decisiones sobre pacientes.
- Toda salida de IA debe someterse a revisión humana obligatoria antes de utilizarla
  fuera del entorno de aprendizaje.
- No se deben introducir secretos, credenciales, registros reales, historias clínicas,
  identificadores personales ni contenido protegido en Git.

## Inicio rápido

Requisitos: Windows, Python 3.14 y [uv](https://docs.astral.sh/uv/).

Desde PowerShell, en la raíz del repositorio:

```powershell
# Instalar la versión de Python definida por el proyecto
uv python install

# Crear el entorno e instalar dependencias de ejecución y desarrollo
uv sync --dev

# Activar el entorno virtual
.venv\Scripts\Activate.ps1

# Comprobar el punto de entrada del paquete
uv run copiloto-clinico-ia
```

El comando instalado solo muestra un saludo. El banco RAG documental local se
ejecuta por separado como módulo; todavía no hay interfaz web.

Comandos de validación:

```powershell
# Pruebas
uv run pytest

# Cobertura
uv run pytest --cov=src

# Linter
uv run ruff check .

# Comprobación de tipos
uv run mypy src
```

## Arquitectura

- [Arquitectura del workspace](docs/architecture.md)
- [ADR 0001: uso de Python con uv](docs/adrs/0001-python-uv.md)
- [ADR 0002: puertos RAG y estrategia de embeddings](docs/adrs/0002-rag-ports-and-embedding-strategy.md)

## RAG: componentes disponibles

- **Ingesta documental:** verifica la autorización y el SHA-256 de la fuente,
  fragmenta el texto y escribe sus vectores y metadatos en `knowledge_base`.
- **Recuperación:** `VectorRetriever` genera el embedding de la consulta, busca
  a través del puerto de lectura y devuelve un `RetrievalResult`. El valor
  predeterminado de `top_k` se configura en `Settings` y es 5.
- **Aislamiento:** el adaptador Chroma separa `knowledge_base` de `patient_memory`.
  La lectura de memoria requiere `tenant_id` y `patient_id` juntos y está probada
  con datos sintéticos. La ingesta de memoria y el flujo de autorización de
  usuarios todavía no están conectados.
- **Citas:** `build_citations()` devuelve referencias documentales únicas en
  orden de recuperación, identificadas por fuente, versión y fragmento. La
  página es la registrada en el índice; puede ser un valor por defecto. Todavía
  no hay extracción paginada de PDF ni enlaces al fragmento.

### Banco local sintético

Desde la raíz, con un directorio nuevo bajo `data/runtime/`:

```powershell
uv run python -m copiloto_clinico_ia.cli.rag index --index-dir data/runtime/rag-eval-v1
uv run python -m copiloto_clinico_ia.cli.rag search --index-dir data/runtime/rag-eval-v1 --query "pausas planificadas" --top-k 5
```

Solo se indexan los tres Markdown sintéticos del manifiesto de evaluación. Un
fallo deja el índice incompleto: para reintentar, usa otro directorio. Los hashes
comprueban los bytes exactos: si el checkout cambia los finales de línea,
fallará la validación sin normalizarlos. Las páginas indexadas en Markdown no
son páginas físicas verificadas. Las pruebas del banco usan dobles sin red ni
modelo: `uv run pytest tests/unit/test_rag_bench.py`. La ejecución manual requiere
tener disponible el modelo real localmente o en caché, o poder obtenerlo según
  el entorno.

### Baseline de recuperación documental

La [evaluación v1](docs/evaluation/rag-baseline-v1.md) utiliza 18 consultas
sintéticas etiquetadas manualmente sobre las tres fuentes, con `top_k=5`. El
[informe JSON](docs/evaluation/rag-baseline-v1.json) conserva los rankings y
referencias. No evalúa generación ni validez clínica.

Con el índice completo existente, el modelo en caché y la red bloqueada, se puede
repetir en un directorio de salida **nuevo**:

```powershell
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
$env:ANONYMIZED_TELEMETRY = "False"
uv run --no-sync python -m copiloto_clinico_ia.cli.rag evaluate --index-dir data/runtime/rag-eval-v1 --output-dir data/runtime/rag-eval-report-v1
```

La evaluación comprueba el manifiesto, el marcador y el catálogo; copia el índice
al directorio de salida antes de abrirlo, sin modificar ni reindexar el original.
Requiere un índice sin escrituras concurrentes; no sobrescribe informes existentes.
Los errores técnicos se excluyen de las métricas exploratorias y producen salida
no cero. Para garantizar el aislamiento de red, bloquéala también a nivel de
entorno; las variables anteriores por sí solas no aíslan todos los componentes.
La corrida publicada bloqueó además conexiones mediante sockets Python. Páginas y
secciones son metadatos indexados, no localizaciones físicas verificadas.

## Datos

### Sí puede guardarse en Git

- Fixtures sintéticos pequeños y explícitamente ficticios.
- Datos generados determinísticamente para pruebas.
- Esquemas, contratos y ejemplos no sensibles.
- Documentación y resultados agregados sin identificadores ni datos clínicos reales.

### No debe guardarse en Git

- Datos reales de pacientes o usuarios.
- Datasets clínicos, imágenes médicas, grabaciones o registros identificables.
- Archivos exportados desde sistemas asistenciales.
- Secretos, credenciales, claves API, archivos `.env` o artefactos que puedan contener
  información privada.

Los artefactos locales, la caché y el entorno virtual deben mantenerse fuera del
repositorio. Cuando sea necesario compartir datos sintéticos, deben revisarse antes
de cada commit y documentarse su procedencia y método de generación.

## Roadmap

- **Fase 0 — Inicialización:** completada. Entorno, estructura del repositorio
  y límites de uso documentados.
- **Fase 1 — Base reproducible:** completada. Fixtures sintéticos y comprobaciones
  de pruebas, estilo y tipos.
- **Fase 2 — RAG documental:** componentes implementados y cubiertos por pruebas
  unitarias y de integración; baseline documental sintético v1 medido. Su cobertura
  es pequeña y no permite extrapolar a corpus reales.

Queda ampliar y revisar independientemente el conjunto de evaluación y las fuentes.
El [dataset de ejemplo](data/evaluation/golden_dataset.example.jsonl) está orientado
al historial de pacientes y no sustituye el conjunto documental.
