# Copiloto clínico IA

Workspace de post-sesión para aprender **AI Engineering** mediante experimentos,
documentación y código reproducible.

## Propósito

Este repositorio es un entorno de aprendizaje para practicar el diseño, desarrollo,
evaluación y operación de soluciones de IA. El trabajo debe quedar organizado como
un workspace reproducible, preparado para post-sesión y basado en datos sintéticos.

## Límites

- Únicamente se permiten datos sintéticos o datos expresamente anonimizados y
  autorizados para ejercicios didácticos.
- No está preparado para uso clínico real, asistencia diagnóstica, tratamiento ni
  toma de decisiones sobre pacientes.
- Toda salida de IA debe someterse a revisión humana obligatoria antes de utilizarla
  fuera del entorno de aprendizaje.
- No se deben introducir secretos, credenciales, registros reales, historias clínicas,
  identificadores personales ni contenido protegido en Git.

## Quickstart

Requisitos: Windows, Python 3.14 y [uv](https://docs.astral.sh/uv/).

Desde PowerShell, en la raíz del repositorio:

```powershell
# Instalar la versión de Python definida por el proyecto
uv python install

# Crear el entorno e instalar dependencias de ejecución y desarrollo
uv sync --dev

# Activar el entorno virtual
.venv\Scripts\Activate.ps1

# Ejecutar el paquete
uv run copiloto-clinico-ia
```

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
- [Primer ADR: uso de Python con uv](docs/adrs/0001-python-uv.md)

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

**Fase actual: 0 - Inicialización del workspace.** El repositorio dispone de una
estructura Python mínima, gestión de entorno con uv y límites de uso documentados.

**Siguiente gate: 1 - Baseline reproducible.** Debe completarse antes de ampliar
la funcionalidad:

- pruebas iniciales con `pytest`;
- validaciones de estilo y tipos en verde;
- documento de arquitectura y ADR de decisiones vigentes;
- fixtures sintéticos identificados como tales;
- revisión humana del flujo y de los resultados.