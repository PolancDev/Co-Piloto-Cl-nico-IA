# Repository notes

- This is a Python 3.14 workspace managed with `uv`; install/sync with `uv sync --dev` and run project commands via `uv run`.
- Only synthetic or explicitly authorized, anonymized exercise data belongs in Git. Never add real patient data, secrets, or protected documents; `data/private_knowledge/` is intentionally ignored.
- RAG code is split across `src/copiloto_clinico_ia/domain/` (document entities and manifest value objects), `src/copiloto_clinico_ia/application/` (chunking, filters, citations, ingestion use case and retrieval service), and `src/copiloto_clinico_ia/infrastructure/` (embeddings adapter, YAML manifest loader and SHA-256 hasher); there is no separate `ai/` layer. The installed CLI (`copiloto-clinico-ia`) is currently only a greeting stub in `src/copiloto_clinico_ia/__init__.py`; the RAG modules are not wired into it.
- Ingestion must reject manifests with `allowed_for_indexing: false` and verify the source SHA-256 before indexing; do not bypass these checks for real ingestion.
- Run tests with `uv run pytest`; focus a test file with e.g. `uv run pytest tests/unit/test_chunking.py`. RAG unit tests use fake embeddings and a mocked Chroma client, so they do not require a model download or database service.
- The full test suite is currently green with `uv run pytest`; keep it green.
- Other configured checks: `uv run ruff check .` and `uv run mypy src`.

## Documentation & source of truth

- Use Context7 (and official library documentation) as the reference source of truth for external libraries, APIs, and current idiomatic usage rather than guessing from memory.
- For project-specific behavior, security/privacy constraints, and domain invariants, treat repository code, tests, and this `AGENTS.md` as the source of truth.
- Follow modern Python 3.14 idioms and strict typing (`mypy` clean, Pydantic v2 patterns, keyword-only arguments with `*` for security-sensitive or multi-parameter functions such as tenant/patient filters).
- Before finishing any code change, verify compatibility with the workspace setup and run `uv run ruff check .`, `uv run mypy src`, and `uv run pytest`.