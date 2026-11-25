# ADR 0001: Python 3.14 gestionado con uv

- **Estado:** Aceptado
- **Fecha:** 2026-11-25

## Contexto

El proyecto necesita un runtime, dependencias y comandos reproducibles en Windows
sin mantener scripts de entorno separados.

## Decisión

Usar Python 3.14 y uv para instalar el runtime, crear el entorno virtual y ejecutar
dependencias, pruebas y comandos del paquete.

## Consecuencias

- La versión requerida queda fijada en `pyproject.toml` y `.python-version`.
- Las instalaciones y ejecuciones se realizan mediante `uv sync` y `uv run`.
- El entorno local está aislado en `.venv`.
- Los desarrolladores necesitan uv instalado antes de ejecutar el workspace.
