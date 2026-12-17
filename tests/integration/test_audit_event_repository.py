"""Pruebas del repositorio de auditoría con SQLite temporal y datos sintéticos."""

import sqlite3
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import pytest
from alembic.config import CommandLine
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError, ResourceClosedError

from copiloto_clinico_ia.application.ports.repositories import (
    AuditEventRecord,
    DuplicateIdentifierError,
)
from copiloto_clinico_ia.infrastructure.persistence.sqlalchemy.connection import (
    create_sqlite_engine,
)
from copiloto_clinico_ia.infrastructure.persistence.sqlalchemy.repositories import (
    SqlAlchemyAuditEventRepository,
)

CREADO = datetime(2040, 1, 1, 0, 0, 0)
FECHA_CITA = datetime(2040, 1, 2, 10, 0, 0)
FECHA_EVENTO_1 = datetime(2040, 2, 3, 4, 5, 6, 123456)
FECHA_EVENTO_2 = datetime(2040, 2, 4, 5, 6, 7, 654321)

SESION_A_1 = "tenant-a:sesion-1"
SESION_A_2 = "tenant-a:sesion-2"
SESION_B = "tenant-b:sesion-1"

AMBITOS_INVALIDOS = [
    pytest.param("tenant-a", "profesional-a2", SESION_A_1, id="otro-profesional"),
    pytest.param("tenant-b", "profesional-b", SESION_A_1, id="otro-tenant"),
    pytest.param("tenant-b", "profesional-a", SESION_A_1, id="tenant-b-profesional-a"),
    pytest.param("tenant-a", "profesional-b", SESION_A_1, id="profesional-b-tenant-a"),
    pytest.param("tenant-a", "profesional-a", SESION_A_2, id="sesion-de-otro-profesional"),
    pytest.param("tenant-a", "profesional-a", "tenant-a:inexistente", id="sesion-inexistente"),
    pytest.param("inexistente", "profesional-a", SESION_A_1, id="tenant-inexistente"),
    pytest.param("tenant-a", "inexistente", SESION_A_1, id="profesional-inexistente"),
    pytest.param("' OR 1=1 --", "profesional-a", SESION_A_1, id="inyeccion-tenant"),
    pytest.param("tenant-a", "' OR 1=1 --", SESION_A_1, id="inyeccion-profesional"),
    pytest.param("tenant-a", "profesional-a", "' OR 1=1 --", id="inyeccion-sesion"),
]


@pytest.fixture
def motor(tmp_path: Path) -> Iterator[Engine]:
    """Migra a 0002 una base temporal con dos tenants, profesionales y sesiones."""
    ruta = tmp_path / "auditoria.sqlite"
    raiz = Path(__file__).resolve().parents[2]
    CommandLine().main(
        [
            "-c",
            str(raiz / "alembic.ini"),
            "-x",
            f"db_path={ruta}",
            "upgrade",
            "0002_soap_audit",
        ]
    )
    motor = create_sqlite_engine(db_path=ruta)
    try:
        with motor.begin() as conexion:
            conexion.exec_driver_sql(
                "INSERT INTO tenant (id, name, created_at) VALUES (?, ?, ?)",
                [
                    ("tenant-a", "A sintético", CREADO.isoformat(" ")),
                    ("tenant-b", "B sintético", CREADO.isoformat(" ")),
                ],
            )
            conexion.exec_driver_sql(
                "INSERT INTO professional (id, tenant_id, role, created_at) VALUES (?, ?, ?, ?)",
                [
                    ("profesional-a", "tenant-a", "sintético", CREADO.isoformat(" ")),
                    ("profesional-a2", "tenant-a", "sintético", CREADO.isoformat(" ")),
                    ("profesional-b", "tenant-b", "sintético", CREADO.isoformat(" ")),
                ],
            )
            conexion.exec_driver_sql(
                "INSERT INTO patient (id, tenant_id, professional_id, created_at) VALUES (?, ?, ?, ?)",
                [
                    ("paciente-a", "tenant-a", "profesional-a", CREADO.isoformat(" ")),
                    ("paciente-a2", "tenant-a", "profesional-a2", CREADO.isoformat(" ")),
                    ("paciente-b", "tenant-b", "profesional-b", CREADO.isoformat(" ")),
                ],
            )
            conexion.exec_driver_sql(
                "INSERT INTO session "
                "(id, tenant_id, patient_id, professional_id, scheduled_at, occurred_at, "
                "status, sanitized_text, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        SESION_A_1,
                        "tenant-a",
                        "paciente-a",
                        "profesional-a",
                        FECHA_CITA.isoformat(" "),
                        None,
                        "scheduled",
                        None,
                        CREADO.isoformat(" "),
                    ),
                    (
                        SESION_A_2,
                        "tenant-a",
                        "paciente-a2",
                        "profesional-a2",
                        FECHA_CITA.isoformat(" "),
                        None,
                        "scheduled",
                        None,
                        CREADO.isoformat(" "),
                    ),
                    (
                        SESION_B,
                        "tenant-b",
                        "paciente-b",
                        "profesional-b",
                        FECHA_CITA.isoformat(" "),
                        None,
                        "scheduled",
                        None,
                        CREADO.isoformat(" "),
                    ),
                ],
            )
        yield motor
    finally:
        motor.dispose()


def registrar(
    repositorio: SqlAlchemyAuditEventRepository,
    *,
    tenant: str = "tenant-a",
    profesional: str = "profesional-a",
    sesion: str = SESION_A_1,
    evento: str = "evento-1",
    actor: str = "profesional-a",
    action: str = "crear_informe",
    fecha: datetime = FECHA_EVENTO_1,
) -> bool:
    return repositorio.append(
        tenant_id=tenant,
        professional_id=profesional,
        session_id=sesion,
        event_id=evento,
        actor=actor,
        action=action,
        timestamp=fecha,
    )


def test_append_persiste_campos_y_fecha_exacta(motor: Engine) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemyAuditEventRepository(connection=conexion)
        assert registrar(repositorio)
        assert not conexion.closed

    with motor.connect() as conexion:
        fila = conexion.exec_driver_sql(
            "SELECT id, tenant_id, session_id, actor, action, timestamp FROM audit_event"
        ).one()
        assert fila[:5] == (
            "evento-1",
            "tenant-a",
            SESION_A_1,
            "profesional-a",
            "crear_informe",
        )
        assert datetime.fromisoformat(fila[5]) == FECHA_EVENTO_1


@pytest.mark.parametrize(("tenant", "profesional", "sesion"), AMBITOS_INVALIDOS)
def test_append_ambito_invalido_no_inserta(
    motor: Engine, tenant: str, profesional: str, sesion: str
) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemyAuditEventRepository(connection=conexion)
        assert not registrar(repositorio, tenant=tenant, profesional=profesional, sesion=sesion)
        assert conexion.exec_driver_sql("SELECT count(*) FROM audit_event").scalar_one() == 0


@pytest.mark.parametrize(("tenant", "profesional", "sesion"), AMBITOS_INVALIDOS)
def test_append_ambito_invalido_no_revela_duplicado(
    motor: Engine, tenant: str, profesional: str, sesion: str
) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemyAuditEventRepository(connection=conexion)
        assert registrar(repositorio, evento="evento-1")
        assert not registrar(
            repositorio,
            tenant=tenant,
            profesional=profesional,
            sesion=sesion,
            evento="evento-1",
            fecha=FECHA_EVENTO_2,
        )
        assert conexion.exec_driver_sql("SELECT count(*) FROM audit_event").scalar_one() == 1


def test_event_id_duplicado_es_generico_y_no_sobrescribe(motor: Engine) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemyAuditEventRepository(connection=conexion)
        assert registrar(
            repositorio, evento="evento-1", actor="actor-original", action="accion-original"
        )
        with pytest.raises(DuplicateIdentifierError) as error:
            registrar(
                repositorio,
                evento="evento-1",
                actor="actor-nuevo",
                action="accion-nueva",
                fecha=FECHA_EVENTO_2,
            )
        assert str(error.value) == "Identificador duplicado."
        assert error.value.__suppress_context__
        assert error.value.__cause__ is None
        filas = conexion.exec_driver_sql(
            "SELECT id, actor, action, timestamp FROM audit_event"
        ).all()
        assert len(filas) == 1
        assert filas[0][:3] == ("evento-1", "actor-original", "accion-original")
        assert datetime.fromisoformat(filas[0][3]) == FECHA_EVENTO_1


def test_list_for_session_ordena_por_timestamp_y_id_y_filtra(motor: Engine) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemyAuditEventRepository(connection=conexion)
        assert registrar(repositorio, evento="evento-b", action="accion-b", fecha=FECHA_EVENTO_1)
        assert registrar(repositorio, evento="evento-a", action="accion-a", fecha=FECHA_EVENTO_1)
        assert registrar(repositorio, evento="evento-c", action="accion-c", fecha=FECHA_EVENTO_2)
        assert registrar(
            repositorio,
            profesional="profesional-a2",
            sesion=SESION_A_2,
            evento="evento-d",
            action="accion-d",
        )
        assert registrar(
            repositorio,
            tenant="tenant-b",
            profesional="profesional-b",
            sesion=SESION_B,
            evento="evento-e",
            action="accion-e",
        )

        eventos = repositorio.list_for_session(
            tenant_id="tenant-a", professional_id="profesional-a", session_id=SESION_A_1
        )
        assert list(eventos) == [
            AuditEventRecord(
                id="evento-a",
                tenant_id="tenant-a",
                session_id=SESION_A_1,
                actor="profesional-a",
                action="accion-a",
                timestamp=FECHA_EVENTO_1,
            ),
            AuditEventRecord(
                id="evento-b",
                tenant_id="tenant-a",
                session_id=SESION_A_1,
                actor="profesional-a",
                action="accion-b",
                timestamp=FECHA_EVENTO_1,
            ),
            AuditEventRecord(
                id="evento-c",
                tenant_id="tenant-a",
                session_id=SESION_A_1,
                actor="profesional-a",
                action="accion-c",
                timestamp=FECHA_EVENTO_2,
            ),
        ]
        assert (
            list(
                repositorio.list_for_session(
                    tenant_id="tenant-a",
                    professional_id="profesional-a",
                    session_id="tenant-a:sin-eventos",
                )
            )
            == []
        )


@pytest.mark.parametrize(("tenant", "profesional", "sesion"), AMBITOS_INVALIDOS)
def test_list_for_session_filtra_ambito_y_devuelve_vacio(
    motor: Engine, tenant: str, profesional: str, sesion: str
) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemyAuditEventRepository(connection=conexion)
        assert registrar(repositorio, evento="evento-1")
        assert (
            list(
                repositorio.list_for_session(
                    tenant_id=tenant, professional_id=profesional, session_id=sesion
                )
            )
            == []
        )


def test_evento_es_inmutable_ante_update_y_delete_directos(motor: Engine) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemyAuditEventRepository(connection=conexion)
        assert registrar(repositorio, evento="evento-1", action="crear_informe")
        with pytest.raises(IntegrityError, match="audit_event es inmutable") as error:
            conexion.exec_driver_sql(
                "UPDATE audit_event SET action = ? WHERE id = ?", ("otra", "evento-1")
            )
        assert (
            getattr(error.value.orig, "sqlite_errorcode", None)
            == sqlite3.SQLITE_CONSTRAINT_TRIGGER
        )
        with pytest.raises(IntegrityError, match="audit_event es inmutable") as error:
            conexion.exec_driver_sql("DELETE FROM audit_event WHERE id = ?", ("evento-1",))
        assert (
            getattr(error.value.orig, "sqlite_errorcode", None)
            == sqlite3.SQLITE_CONSTRAINT_TRIGGER
        )
        assert conexion.exec_driver_sql(
            "SELECT id, action FROM audit_event"
        ).all() == [("evento-1", "crear_informe")]


def test_transaccion_y_conexion_pertenecen_al_llamador(motor: Engine) -> None:
    with motor.connect() as conexion:
        transaccion = conexion.begin()
        repositorio = SqlAlchemyAuditEventRepository(connection=conexion)
        assert registrar(repositorio)
        assert len(
            repositorio.list_for_session(
                tenant_id="tenant-a", professional_id="profesional-a", session_id=SESION_A_1
            )
        ) == 1
        assert transaccion.is_active
        assert not conexion.closed
        transaccion.rollback()
        assert not conexion.closed

    with motor.connect() as conexion:
        assert conexion.exec_driver_sql("SELECT count(*) FROM audit_event").scalar_one() == 0


@pytest.mark.parametrize("operacion", ["append", "list_for_session"])
def test_conexion_cerrada_propaga_error(motor: Engine, operacion: str) -> None:
    with motor.connect() as conexion:
        repositorio = SqlAlchemyAuditEventRepository(connection=conexion)
    with pytest.raises(ResourceClosedError):
        if operacion == "append":
            registrar(repositorio)
        else:
            repositorio.list_for_session(
                tenant_id="tenant-a", professional_id="profesional-a", session_id=SESION_A_1
            )


@pytest.mark.parametrize(
    ("actor", "action", "restriccion"),
    [
        pytest.param("", "crear_informe", "ck_audit_event_actor_no_vacio", id="actor-vacio"),
        pytest.param(
            "profesional-a", "   ", "ck_audit_event_action_no_vacio", id="action-vacia"
        ),
    ],
)
def test_check_no_se_traduce_como_duplicado(
    motor: Engine, actor: str, action: str, restriccion: str
) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemyAuditEventRepository(connection=conexion)
        with pytest.raises(IntegrityError, match=restriccion) as error:
            registrar(repositorio, actor=actor, action=action)
        assert getattr(error.value.orig, "sqlite_errorcode", None) == sqlite3.SQLITE_CONSTRAINT_CHECK
        assert conexion.exec_driver_sql("SELECT count(*) FROM audit_event").scalar_one() == 0


def test_otra_restriccion_unique_no_se_traduce_como_duplicado(motor: Engine) -> None:
    with motor.begin() as conexion:
        conexion.exec_driver_sql(
            "CREATE UNIQUE INDEX test_unique_accion ON audit_event(action)"
        )
        repositorio = SqlAlchemyAuditEventRepository(connection=conexion)
        assert registrar(repositorio, evento="evento-1", action="accion-unica")
        with pytest.raises(IntegrityError) as error:
            registrar(repositorio, evento="evento-2", action="accion-unica")
        assert (
            getattr(error.value.orig, "sqlite_errorcode", None)
            == sqlite3.SQLITE_CONSTRAINT_UNIQUE
        )
        assert conexion.exec_driver_sql("SELECT count(*) FROM audit_event").scalar_one() == 1
