import pytest
from pydantic import ValidationError

from copiloto_clinico_ia.application.policies.retrieval_filters import (
    build_knowledge_filter,
    build_patient_memory_filter,
)
from copiloto_clinico_ia.domain.value_objects.retrieval_filter import RetrievalFilter


def test_build_knowledge_filter_allows_broad_search() -> None:
    retrieval_filter = build_knowledge_filter()

    assert retrieval_filter.collection == "knowledge_base"
    assert retrieval_filter.source_id is None
    assert retrieval_filter.source_version is None
    assert retrieval_filter.tenant_id is None
    assert retrieval_filter.patient_id is None


def test_build_knowledge_filter_allows_source_and_version_restriction() -> None:
    retrieval_filter = build_knowledge_filter(
        source_id="GUIDE-001",
        source_version="v2",
    )

    assert retrieval_filter.collection == "knowledge_base"
    assert retrieval_filter.source_id == "GUIDE-001"
    assert retrieval_filter.source_version == "v2"


def test_build_knowledge_filter_allows_source_without_version() -> None:
    retrieval_filter = build_knowledge_filter(source_id="GUIDE-001")

    assert retrieval_filter.source_id == "GUIDE-001"
    assert retrieval_filter.source_version is None


@pytest.mark.parametrize("source_id", ["", "   ", "\t\n"])
def test_build_knowledge_filter_rejects_empty_or_whitespace_source_id(
    source_id: str,
) -> None:
    with pytest.raises(ValidationError, match="source_id no puede estar vacío"):
        build_knowledge_filter(source_id=source_id)


@pytest.mark.parametrize("source_version", ["", "   ", "\t\n"])
def test_build_knowledge_filter_rejects_empty_or_whitespace_source_version(
    source_version: str,
) -> None:
    with pytest.raises(
        ValidationError,
        match="source_version no puede estar vacío",
    ):
        build_knowledge_filter(source_id="GUIDE-001", source_version=source_version)


def test_build_knowledge_filter_requires_source_id_for_source_version() -> None:
    with pytest.raises(ValidationError, match="source_version requiere source_id"):
        build_knowledge_filter(source_version="v2")


@pytest.mark.parametrize(
    ("field", "value"),
    [("tenant_id", "tenant-001"), ("patient_id", "patient-001")],
)
def test_knowledge_base_filter_rejects_patient_memory_identifiers(
    field: str,
    value: str,
) -> None:
    with pytest.raises(
        ValidationError,
        match="knowledge_base no acepta tenant_id ni patient_id",
    ):
        RetrievalFilter(collection="knowledge_base", **{field: value})


def test_build_patient_memory_filter_requires_and_keeps_both_identifiers() -> None:
    retrieval_filter = build_patient_memory_filter(
        tenant_id="tenant-001",
        patient_id="patient-001",
    )

    assert retrieval_filter.collection == "patient_memory"
    assert retrieval_filter.tenant_id == "tenant-001"
    assert retrieval_filter.patient_id == "patient-001"
    assert retrieval_filter.source_id is None
    assert retrieval_filter.source_version is None


def test_build_patient_memory_filter_requires_both_keyword_arguments() -> None:
    with pytest.raises(TypeError):
        build_patient_memory_filter(patient_id="patient-001")  # type: ignore[call-arg]

    with pytest.raises(TypeError):
        build_patient_memory_filter(tenant_id="tenant-001")  # type: ignore[call-arg]


@pytest.mark.parametrize("tenant_id", ["", "   ", "\t\n"])
def test_patient_memory_filter_rejects_empty_or_whitespace_tenant_id(
    tenant_id: str,
) -> None:
    with pytest.raises(
        ValidationError,
        match="patient_memory requiere un tenant_id no vacío",
    ):
        build_patient_memory_filter(tenant_id=tenant_id, patient_id="patient-001")


@pytest.mark.parametrize("patient_id", ["", "   ", "\t\n"])
def test_patient_memory_filter_rejects_empty_or_whitespace_patient_id(
    patient_id: str,
) -> None:
    with pytest.raises(
        ValidationError,
        match="patient_memory requiere un patient_id no vacío",
    ):
        build_patient_memory_filter(tenant_id="tenant-001", patient_id=patient_id)


@pytest.mark.parametrize(
    ("field", "value"),
    [("source_id", "GUIDE-001"), ("source_version", "v2")],
)
def test_patient_memory_filter_rejects_knowledge_base_source_fields(
    field: str,
    value: str,
) -> None:
    with pytest.raises(
        ValidationError,
        match="patient_memory no acepta source_id ni source_version",
    ):
        RetrievalFilter(
            collection="patient_memory",
            tenant_id="tenant-001",
            patient_id="patient-001",
            **{field: value},
        )


@pytest.mark.parametrize("collection", ["other", ""])
def test_retrieval_filter_rejects_unsupported_collections(collection: str) -> None:
    with pytest.raises(ValidationError):
        RetrievalFilter(collection=collection)
