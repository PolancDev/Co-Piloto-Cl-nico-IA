"""Pruebas de fronteras entre capas del paquete."""

import ast
from pathlib import Path

PACKAGE = "copiloto_clinico_ia"
PACKAGE_ROOT = Path(__file__).resolve().parents[2] / "src" / PACKAGE


def _module(*parts: str) -> str:
    return ".".join((PACKAGE, *parts))


DOMAIN_FORBIDDEN = {
    _module("application"),
    _module("infrastructure"),
    _module("ai"),
    _module("workflows"),
    _module("api"),
    _module("cli"),
    _module("frontend"),
    _module("composition"),
    _module("settings"),
    _module("rag_bench"),
    _module("rag_evaluation"),
}
APPLICATION_FORBIDDEN = {
    _module("infrastructure"),
    _module("ai"),
    _module("workflows"),
    _module("api"),
    _module("cli"),
    _module("frontend"),
    _module("composition"),
    _module("settings"),
    _module("rag_bench"),
    _module("rag_evaluation"),
}


def _module_name(path: Path) -> str:
    relative = path.relative_to(PACKAGE_ROOT.parent).with_suffix("")
    parts = list(relative.parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _imported_modules(path: Path) -> set[str]:
    module_name = _module_name(path)
    is_package = path.name == "__init__.py"
    package = module_name if is_package else module_name.rpartition(".")[0]
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package
                for _ in range(node.level - 1):
                    base = base.rpartition(".")[0]
                target = f"{base}.{node.module}" if node.module else base
            else:
                target = node.module or ""
            if target:
                imported.add(target)
                for alias in node.names:
                    imported.add(f"{target}.{alias.name}")
    return imported


def _is_forbidden(module: str, forbidden: set[str]) -> bool:
    return any(module == item or module.startswith(f"{item}.") for item in forbidden)


def _violations(directory: Path, forbidden: set[str]) -> list[str]:
    violations: list[str] = []
    for path in sorted(directory.rglob("*.py")):
        for module in sorted(_imported_modules(path)):
            if _is_forbidden(module, forbidden):
                violations.append(f"{path.relative_to(PACKAGE_ROOT.parent)} importa {module}")
    return violations


def test_domain_does_not_import_outer_layers() -> None:
    assert _violations(PACKAGE_ROOT / "domain", DOMAIN_FORBIDDEN) == []


def test_application_does_not_import_outer_layers() -> None:
    assert _violations(PACKAGE_ROOT / "application", APPLICATION_FORBIDDEN) == []


def test_no_module_imports_legacy_ai_layer() -> None:
    assert _violations(PACKAGE_ROOT, {_module("ai")}) == []
    assert not (PACKAGE_ROOT / "ai").exists()


def test_composition_does_not_import_evaluation_bench() -> None:
    forbidden = {_module("rag_bench"), _module("rag_evaluation")}
    imported = _imported_modules(PACKAGE_ROOT / "composition.py")

    assert not any(_is_forbidden(module, forbidden) for module in imported)
