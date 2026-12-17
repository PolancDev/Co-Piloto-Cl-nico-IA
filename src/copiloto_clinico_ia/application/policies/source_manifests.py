from pathlib import Path

from copiloto_clinico_ia.application.ports.knowledge_sources import SourceHasher
from copiloto_clinico_ia.domain.value_objects.source_manifest import (
    Manifest,
    ManifestValidationError,
)


def validate_manifest(
    manifest: Manifest,
    *,
    hasher: SourceHasher | None = None,
    source_file_path: str | Path | None = None,
    verify_hash: bool = True,
) -> None:
    """Valida coherencia del manifiesto, autorización y hash SHA-256 del documento."""
    manifest.validate()

    if not verify_hash:
        return

    if source_file_path is None:
        raise ManifestValidationError(
            "Debe proporcionarse 'source_file_path' para verificar el SHA-256."
        )
    if hasher is None:
        raise ManifestValidationError(
            "Debe proporcionarse un 'hasher' para verificar el SHA-256."
        )

    actual_hash = hasher.compute_sha256(source_file_path)
    if actual_hash != manifest.sha256:
        raise ManifestValidationError(
            f"El SHA-256 del archivo ({actual_hash}) no coincide con el manifiesto "
            f"({manifest.sha256})."
        )
