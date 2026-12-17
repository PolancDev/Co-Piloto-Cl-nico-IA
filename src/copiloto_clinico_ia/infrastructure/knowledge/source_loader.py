from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import yaml

from copiloto_clinico_ia.domain.value_objects.source_manifest import (
    Manifest,
    ManifestValidationError,
)


def compute_sha256(file_path: str | Path) -> str:
    """Calcula el hash SHA-256 de un archivo en bloques."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"No se encontró el archivo fuente: {path}")

    hasher = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(8192), b""):
            hasher.update(block)
    return hasher.hexdigest().lower()


class Sha256FileHasher:
    """Adaptador de `SourceHasher` que calcula SHA-256 de archivos locales."""

    def compute_sha256(self, file_path: str | Path) -> str:
        return compute_sha256(file_path)


def load_manifest_from_yaml(
    yaml_path: str | Path, source_id: str | None = None
) -> Manifest:
    """Carga un manifiesto documental desde un archivo YAML."""
    path = Path(yaml_path)
    if not path.exists():
        raise FileNotFoundError(f"No se encontró el manifiesto: {path}")

    with path.open("r", encoding="utf-8") as file:
        raw = yaml.safe_load(file)

    if not isinstance(raw, dict):
        raise ManifestValidationError("El manifiesto YAML debe contener un objeto/diccionario.")

    documents = raw.get("documents")
    if isinstance(documents, list):
        if source_id is None:
            if len(documents) != 1:
                raise ManifestValidationError(
                    "El manifiesto contiene varios documentos: indica 'source_id'."
                )
            document: Any = documents[0]
        else:
            document = next(
                (
                    item
                    for item in documents
                    if isinstance(item, dict) and item.get("source_id") == source_id
                ),
                None,
            )
            if document is None:
                raise ManifestValidationError(
                    f"No se encontró el source_id '{source_id}' en el manifiesto."
                )

        if not isinstance(document, dict):
            raise ManifestValidationError("Cada documento del manifiesto debe ser un objeto.")
        return Manifest.from_dict(document)

    return Manifest.from_dict(raw)
