"""Prueba de integración del enlace por ``session_id`` entre SQL, vector y auditoría."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from datetime import datetime
from pathlib import Path

import chromadb
import pytest
from alembic.config import CommandLine
from sqlalchemy.engine import Engine

from copiloto_clinico_ia.application.dto.patient_memory import PatientMemoryWriteRecord
from copiloto_clinico_ia.application.ports.vector_store import VectorMatch
from copiloto_clinico_ia.domain.value_objects.patient_memory import PatientMemoryScope
from copiloto_clinico_ia.domain.value_objects.retrieval_filter import RetrievalFilter
from copiloto_clinico_ia.infrastructure.persistence.sqlalchemy.connection import (
    create_sqlite_engine,
)
from copiloto_clinico_ia.infrastructure.persistence.sqlalchemy.unit_of_work import (
    SqlAlchemyUnitOfWork,
)
from copiloto_clinico_ia.infrastructure.persistence.vector.chroma import ChromaVectorStore
from copiloto_clinico_ia.settings import Settings

FECHA = datetime(2040, 1, 2, 3, 4, 5)
TENANT = "tenant-a"
PROFESIONAL = "profesional-a"
PACIENTE = "paciente-a"
SESSION_ID = "tenant-a:sesion-1"
INFORME_ID = "informe-sintetico-1"
INFORME_VERSION = 1
EVENTO_ID = "evento-sintetico-1"
REGISTRO_MEMORIA_ID = "SYN-MEM-0001"
CLAVES_METADATOS_MEMORIA = {
    "tenant_id",
    "patient_id",
    "session_id",
    "soap_report_id",
    "soap_report_version",
    "chunk_index",
}


@pytest.fixture
def escenario(tmp_path: Path) -> Iterator[tuple[Engine, ChromaVectorStore]]:
    """Crea SQL migrado, datos sintéticos enlazados y memoria vectorial."""
    ruta = tmp_path / "trazabilidad.sqlite"
    raiz = Path(__file__).resolve().parents[2]
    CommandLine().main(
        ["-c", str(raiz / "alembic.ini"), "-x", f"db_path={ruta}", "upgrade", "0002_soap_audit"]
    )
    motor = create_sqlite_engine(db_path=ruta)
    try:
        with motor.begin() as conexion:
            conexion.exec_driver_sql(
                "INSERT INTO tenant (id, name, created_at) VALUES (?, ?, ?)",
                (TENANT, "Sintético", FECHA.isoformat(" ")),
            )
            conexion.exec_driver_sql(
                "INSERT INTO professional (id, tenant_id, role, created_at) VALUES (?, ?, ?, ?)",
                (PROFESIONAL, TENANT, "sintético", FECHA.isoformat(" ")),
            )

        unidad = SqlAlchemyUnitOfWork(engine=motor)
        with unidad as activa:
            assert activa.patients.add(
                tenant_id=TENANT,
                professional_id=PROFESIONAL,
                patient_id=PACIENTE,
                created_at=FECHA,
            )
            assert activa.sessions.schedule(
                tenant_id=TENANT,
                professional_id=PROFESIONAL,
                patient_id=PACIENTE,
                session_id=SESSION_ID,
                scheduled_at=FECHA,
                created_at=FECHA,
            )
            assert activa.soap_reports.add(
                tenant_id=TENANT,
                professional_id=PROFESIONAL,
                session_id=SESSION_ID,
                report_id=INFORME_ID,
                version=INFORME_VERSION,
                content="Contenido sintético del informe SOAP aprobado.",
                approval="approved",
                created_at=FECHA,
            )
            assert activa.audit_events.append(
                tenant_id=TENANT,
                professional_id=PROFESIONAL,
                session_id=SESSION_ID,
                event_id=EVENTO_ID,
                actor=PROFESIONAL,
                action="SOAP_APPROVED",
                timestamp=FECHA,
            )
            activa.commit()

        client = chromadb.PersistentClient(path=str(tmp_path / "chroma"))
        client.create_collection("synthetic_memory", embedding_function=None)
        client.create_collection("synthetic_knowledge", embedding_function=None)
        adapter = ChromaVectorStore(
            Settings(
                _env_file=None,
                patient_memory_collection_name="synthetic_memory",
                knowledge_collection_name="synthetic_knowledge",
            ),
            client=client,  # type: ignore[arg-type]
        )
        adapter.upsert_patient_memory(
            scope=PatientMemoryScope(
                tenant_id=TENANT,
                patient_id=PACIENTE,
                session_id=SESSION_ID,
                soap_report_id=INFORME_ID,
                soap_report_version=INFORME_VERSION,
            ),
            records=[
                PatientMemoryWriteRecord(
                    record_id=REGISTRO_MEMORIA_ID,
                    text="Fragmento sintético de memoria del paciente.",
                    embedding=(1.0, 0.0),
                    chunk_index=0,
                )
            ],
        )
        yield motor, adapter
    finally:
        motor.dispose()


def _consulta_memoria(
    adapter: ChromaVectorStore,
    *,
    tenant_id: str = TENANT,
    patient_id: str = PACIENTE,
) -> Sequence[VectorMatch]:
    return adapter.query(
        embedding=[1.0, 0.0],
        filters=RetrievalFilter(
            collection="patient_memory",
            tenant_id=tenant_id,
            patient_id=patient_id,
        ),
        top_k=5,
    )


def test_mismo_session_id_enlaza_sql_vector_y_auditoria(
    escenario: tuple[Engine, ChromaVectorStore],
) -> None:
    motor, adapter = escenario

    with motor.connect() as conexion:
        fila = conexion.exec_driver_sql("SELECT id FROM session").one()
        assert fila[0] == SESSION_ID

    with SqlAlchemyUnitOfWork(engine=motor) as lectura:
        informe = lectura.soap_reports.get_official(
            tenant_id=TENANT, professional_id=PROFESIONAL, session_id=SESSION_ID
        )
        eventos = list(
            lectura.audit_events.list_for_session(
                tenant_id=TENANT, professional_id=PROFESIONAL, session_id=SESSION_ID
            )
        )

    assert informe is not None
    assert informe.id == INFORME_ID
    assert informe.version == INFORME_VERSION
    assert informe.session_id == SESSION_ID
    assert len(eventos) == 1
    assert eventos[0].id == EVENTO_ID
    assert eventos[0].session_id == SESSION_ID
    assert eventos[0].action == "SOAP_APPROVED"

    coincidencias = _consulta_memoria(adapter)
    assert len(coincidencias) == 1
    coincidencia = coincidencias[0]
    assert coincidencia.record_id == REGISTRO_MEMORIA_ID
    assert set(coincidencia.metadata) == CLAVES_METADATOS_MEMORIA
    assert coincidencia.metadata["tenant_id"] == TENANT
    assert coincidencia.metadata["patient_id"] == PACIENTE
    assert coincidencia.metadata["session_id"] == SESSION_ID
    assert coincidencia.metadata["soap_report_id"] == INFORME_ID
    assert coincidencia.metadata["soap_report_version"] == INFORME_VERSION
    assert coincidencia.metadata["chunk_index"] == 0


def test_consulta_vectorial_aislada_por_tenant_y_paciente(
    escenario: tuple[Engine, ChromaVectorStore],
) -> None:
    _, adapter = escenario

    assert _consulta_memoria(adapter, tenant_id="tenant-b") == []
    assert _consulta_memoria(adapter, patient_id="paciente-b") == []
