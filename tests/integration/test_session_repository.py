"""Pruebas de citas con SQLite migrado y datos sintéticos."""

import sqlite3
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import cast

import pytest
from alembic.config import CommandLine
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import IntegrityError, ResourceClosedError

from copiloto_clinico_ia.application.ports.repositories import DuplicateIdentifierError
from copiloto_clinico_ia.infrastructure.persistence.sqlalchemy.connection import (
    create_sqlite_engine,
)
from copiloto_clinico_ia.infrastructure.persistence.sqlalchemy.repositories import (
    SqlAlchemySessionRepository,
)

CREADO = datetime(2040, 1, 2, 3, 4, 5, 123456)
FECHA = datetime(2040, 2, 3, 4, 5, 6, 123456)
NUEVA_FECHA = datetime(2040, 3, 4, 5, 6, 7, 654321)
ID = "tenant-a:sesion-1"


@pytest.fixture
def motor(tmp_path: Path) -> Iterator[Engine]:
    """Prepara dos tenants, tres profesionales y pacientes sintéticos."""
    ruta = tmp_path / "sesiones.sqlite"
    raiz = Path(__file__).resolve().parents[2]
    CommandLine().main(
        ["-c", str(raiz / "alembic.ini"), "-x", f"db_path={ruta}", "upgrade", "0001_longitudinal"]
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
        yield motor
    finally:
        motor.dispose()


def agendar(
    repositorio: SqlAlchemySessionRepository,
    *,
    tenant: str = "tenant-a",
    profesional: str = "profesional-a",
    paciente: str = "paciente-a",
    sesion: str = ID,
) -> bool:
    return repositorio.schedule(
        tenant_id=tenant,
        professional_id=profesional,
        patient_id=paciente,
        session_id=sesion,
        scheduled_at=FECHA,
        created_at=CREADO,
    )


def reprogramar(
    repositorio: SqlAlchemySessionRepository,
    *,
    tenant: str = "tenant-a",
    profesional: str = "profesional-a",
    sesion: str = ID,
    fecha: datetime = NUEVA_FECHA,
) -> bool:
    return repositorio.reschedule(
        tenant_id=tenant, professional_id=profesional, session_id=sesion, scheduled_at=fecha
    )


def comprobar_unica_sesion(conexion: Connection, fecha: datetime) -> None:
    filas = conexion.exec_driver_sql(
        "SELECT id, tenant_id, patient_id, professional_id, scheduled_at, occurred_at, "
        "status, sanitized_text, created_at FROM session"
    ).all()
    assert len(filas) == 1
    fila = filas[0]
    assert fila[:4] == (ID, "tenant-a", "paciente-a", "profesional-a")
    assert datetime.fromisoformat(fila[4]) == fecha
    assert fila[5:8] == (None, "scheduled", None)
    assert datetime.fromisoformat(fila[8]) == CREADO


def test_agendar_y_reprogramar_conserva_campos_y_una_sola_fila(motor: Engine) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemySessionRepository(connection=conexion)
        assert agendar(repositorio)
        comprobar_unica_sesion(conexion, FECHA)
        assert reprogramar(repositorio)
        comprobar_unica_sesion(conexion, NUEVA_FECHA)
        assert reprogramar(repositorio, fecha=NUEVA_FECHA)
        comprobar_unica_sesion(conexion, NUEVA_FECHA)
        assert not conexion.closed
    with motor.connect() as conexion:
        comprobar_unica_sesion(conexion, NUEVA_FECHA)


@pytest.mark.parametrize(
    ("tenant", "profesional", "paciente"),
    [
        ("tenant-a", "profesional-a2", "paciente-a"),
        ("tenant-b", "profesional-b", "paciente-a"),
        ("tenant-b", "profesional-a", "paciente-a"),
        ("tenant-a", "profesional-b", "paciente-a"),
        ("tenant-a", "profesional-a", "paciente-b"),
        ("tenant-a", "profesional-a", "inexistente"),
        ("inexistente", "profesional-a", "paciente-a"),
        ("tenant-a", "inexistente", "paciente-a"),
        ("' OR 1=1 --", "profesional-a", "paciente-a"),
        ("tenant-a", "' OR 1=1 --", "paciente-a"),
        ("tenant-a", "profesional-a", "' OR 1=1 --"),
    ],
)
@pytest.mark.parametrize("sesion", [ID, "tenant-a:nueva"])
def test_agendar_ambito_invalido_no_crea_ni_revela_duplicado(
    motor: Engine, tenant: str, profesional: str, paciente: str, sesion: str
) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemySessionRepository(connection=conexion)
        assert agendar(repositorio)
        assert not agendar(
            repositorio, tenant=tenant, profesional=profesional, paciente=paciente, sesion=sesion
        )
        comprobar_unica_sesion(conexion, FECHA)


@pytest.mark.parametrize(
    ("tenant", "profesional", "sesion"),
    [
        ("tenant-a", "profesional-a2", ID),
        ("tenant-b", "profesional-b", ID),
        ("tenant-b", "profesional-a", ID),
        ("tenant-a", "profesional-b", ID),
        ("inexistente", "profesional-a", ID),
        ("tenant-a", "inexistente", ID),
        ("tenant-a", "profesional-a", "tenant-a:inexistente"),
        ("' OR 1=1 --", "profesional-a", ID),
        ("tenant-a", "' OR 1=1 --", ID),
        ("tenant-a", "profesional-a", "' OR 1=1 --"),
    ],
)
def test_reprogramar_ambito_invalido_no_modifica(
    motor: Engine, tenant: str, profesional: str, sesion: str
) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemySessionRepository(connection=conexion)
        assert agendar(repositorio)
        assert not reprogramar(repositorio, tenant=tenant, profesional=profesional, sesion=sesion)
        comprobar_unica_sesion(conexion, FECHA)


def test_duplicado_permitido_es_generico_y_no_sobrescribe(motor: Engine) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemySessionRepository(connection=conexion)
        assert agendar(repositorio)
        with pytest.raises(DuplicateIdentifierError) as error:
            agendar(repositorio, profesional="profesional-a2", paciente="paciente-a2")
        assert str(error.value) == "Identificador duplicado."
        assert error.value.__suppress_context__
        assert error.value.__cause__ is None
        comprobar_unica_sesion(conexion, FECHA)


def test_prefijo_incoherente_propaga_check(motor: Engine) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemySessionRepository(connection=conexion)
        with pytest.raises(IntegrityError) as error:
            agendar(repositorio, sesion="tenant-b:sesion")
        assert getattr(error.value.orig, "sqlite_errorcode", None) == sqlite3.SQLITE_CONSTRAINT_CHECK
        assert conexion.exec_driver_sql("SELECT count(*) FROM session").scalar_one() == 0


def test_restriccion_unique_distinta_no_se_traduce(motor: Engine) -> None:
    with motor.begin() as conexion:
        conexion.exec_driver_sql("CREATE UNIQUE INDEX test_unique_paciente ON session(patient_id)")
        repositorio = SqlAlchemySessionRepository(connection=conexion)
        assert agendar(repositorio)
        with pytest.raises(IntegrityError) as error:
            agendar(repositorio, sesion="tenant-a:otra")
        assert getattr(error.value.orig, "sqlite_errorcode", None) == sqlite3.SQLITE_CONSTRAINT_UNIQUE
        comprobar_unica_sesion(conexion, FECHA)


@pytest.mark.parametrize("estado", ["completed", "cancelled"])
def test_cita_no_pendiente_no_se_reprograma(motor: Engine, estado: str) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemySessionRepository(connection=conexion)
        assert agendar(repositorio)
        ocurrida = CREADO.isoformat(" ") if estado == "completed" else None
        conexion.exec_driver_sql(
            "UPDATE session SET status = ?, occurred_at = ? WHERE id = ?", (estado, ocurrida, ID)
        )
        antes = conexion.exec_driver_sql("SELECT * FROM session").all()
        assert not reprogramar(repositorio)
        assert conexion.exec_driver_sql("SELECT * FROM session").all() == antes


def test_reasignacion_respeta_profesional_historico(motor: Engine) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemySessionRepository(connection=conexion)
        assert agendar(repositorio)
        conexion.exec_driver_sql(
            "UPDATE patient SET professional_id = ? WHERE tenant_id = ? AND id = ?",
            ("profesional-a2", "tenant-a", "paciente-a"),
        )
        assert not reprogramar(repositorio, profesional="profesional-a2")
        comprobar_unica_sesion(conexion, FECHA)
        assert reprogramar(repositorio)
        comprobar_unica_sesion(conexion, NUEVA_FECHA)
        assert not agendar(repositorio, sesion="tenant-a:nueva")
        assert agendar(repositorio, profesional="profesional-a2", sesion="tenant-a:nueva")
        filas = conexion.exec_driver_sql(
            "SELECT id, professional_id FROM session ORDER BY id"
        ).all()
        assert filas == [("tenant-a:nueva", "profesional-a2"), (ID, "profesional-a")]


def test_rollback_del_llamador_revierte_agendado_y_reprogramacion(motor: Engine) -> None:
    with motor.begin() as conexion:
        assert agendar(SqlAlchemySessionRepository(connection=conexion))
    with motor.connect() as conexion:
        transaccion = conexion.begin()
        repositorio = SqlAlchemySessionRepository(connection=conexion)
        assert reprogramar(repositorio)
        assert agendar(repositorio, sesion="tenant-a:nueva")
        assert transaccion.is_active
        assert not conexion.closed
        transaccion.rollback()
        assert not conexion.closed
    with motor.connect() as conexion:
        comprobar_unica_sesion(conexion, FECHA)


@pytest.mark.parametrize("operacion", ["schedule", "reschedule"])
def test_conexion_cerrada_propaga_error(motor: Engine, operacion: str) -> None:
    with motor.connect() as conexion:
        repositorio = SqlAlchemySessionRepository(connection=conexion)
    with pytest.raises(ResourceClosedError):
        if operacion == "schedule":
            agendar(repositorio)
        else:
            reprogramar(repositorio)


def test_not_null_no_se_traduce_como_duplicado(motor: Engine) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemySessionRepository(connection=conexion)
        with pytest.raises(IntegrityError) as error:
            repositorio.schedule(
                tenant_id="tenant-a",
                professional_id="profesional-a",
                patient_id="paciente-a",
                session_id=ID,
                scheduled_at=cast(datetime, None),
                created_at=CREADO,
            )
        assert getattr(error.value.orig, "sqlite_errorcode", None) == sqlite3.SQLITE_CONSTRAINT_NOTNULL
