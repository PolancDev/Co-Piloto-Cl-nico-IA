from copiloto_clinico_ia.domain.value_objects.retrieval_filter import (
    RetrievalFilter,
)


def build_knowledge_filter(
    source_id: str | None = None,
    source_version: str | None = None,
) -> RetrievalFilter:
    """
    Construye un filtro para búsquedas sobre la base de conocimiento documental.
    """
    return RetrievalFilter(
        collection="knowledge_base",
        source_id=source_id,
        source_version=source_version,
    )


def build_patient_memory_filter(
    *,
    tenant_id: str,
    patient_id: str,
) -> RetrievalFilter:
    """
    Construye un filtro seguro para consultar la memoria longitudinal de un paciente.
    """
    return RetrievalFilter(
        collection="patient_memory",
        tenant_id=tenant_id,
        patient_id=patient_id,
    )
