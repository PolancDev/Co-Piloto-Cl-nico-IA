"""Pruebas de pacientes con SQLite temporal y datos sintéticos."""

import sqlite3
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import cast

import pytest
from alembic.config import CommandLine
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError, ResourceClosedError

from copiloto_clinico_ia.application.ports.repositories import DuplicateIdentifierError
from copiloto_clinico_ia.infrastructure.persistence.sqlalchemy.connection import (
    create_sqlite_engine,
)
from copiloto_clinico_ia.infrastructure.persistence.sqlalchemy.repositories import (
    SqlAlchemyPatientRepository,
)

CREADO = datetime(2040, 1, 2, 3, 4, 5, 123456)


@pytest.fixture
def motor(tmp_path: Path) -> Iterator[Engine]:
    """Migra una base temporal con dos tenants y tres profesionales."""
    ruta = tmp_path / "pacientes.sqlite"
    repo_root = Path(__file__).resolve().parents[2]
    CommandLine().main(
        [
            "-c",
            str(repo_root / "alembic.ini"),
            "-x",
            f"db_path={ruta}",
            "upgrade",
            "0001_longitudinal",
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
        yield motor
    finally:
        motor.dispose()


def test_alta_persiste_campos_sin_crear_cita(motor: Engine) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemyPatientRepository(connection=conexion)
        assert repositorio.add(
            tenant_id="tenant-a",
            professional_id="profesional-a",
            patient_id=" Paciente 'A' ",
            created_at=CREADO,
        )
        assert not conexion.closed

    with motor.connect() as conexion:
        fila = conexion.exec_driver_sql(
            "SELECT id, tenant_id, professional_id, created_at FROM patient"
        ).one()
        assert fila[:3] == (" Paciente 'A' ", "tenant-a", "profesional-a")
        assert datetime.fromisoformat(fila[3]) == CREADO
        assert conexion.exec_driver_sql("SELECT count(*) FROM session").scalar_one() == 0


@pytest.mark.parametrize(
    ("tenant", "profesional", "paciente", "esperado"),
    [
        ("tenant-a", "profesional-a", "paciente-a", True),
        ("tenant-a", "profesional-a2", "paciente-a", False),
        ("tenant-b", "profesional-b", "paciente-a", False),
        ("tenant-b", "profesional-a", "paciente-a", False),
        ("tenant-a", "profesional-a", "inexistente", False),
        ("inexistente", "profesional-a", "paciente-a", False),
        ("tenant-a", "inexistente", "paciente-a", False),
        ("tenant-a", "profesional-a", "' OR 1=1 --", False),
        ("' OR 1=1 --", "profesional-a", "paciente-a", False),
        ("tenant-a", "' OR 1=1 --", "paciente-a", False),
    ],
)
def test_asignacion_filtra_las_tres_dimensiones(
    motor: Engine, tenant: str, profesional: str, paciente: str, esperado: bool
) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemyPatientRepository(connection=conexion)
        assert repositorio.add(
            tenant_id="tenant-a",
            professional_id="profesional-a",
            patient_id="paciente-a",
            created_at=CREADO,
        )
        assert repositorio.is_assigned(
            tenant_id=tenant, professional_id=profesional, patient_id=paciente
        ) is esperado


@pytest.mark.parametrize(
    ("tenant", "profesional", "paciente"),
    [
        ("tenant-a", "inexistente", "paciente-nuevo"),
        ("inexistente", "profesional-a", "paciente-nuevo"),
        ("tenant-a", "profesional-b", "paciente-nuevo"),
        ("tenant-a", "inexistente", "paciente-a"),
        ("tenant-a", "profesional-b", "paciente-a"),
        ("' OR 1=1 --", "profesional-a", "paciente-a"),
        ("tenant-a", "' OR 1=1 --", "paciente-a"),
    ],
)
def test_alta_sin_profesional_valido_no_revela_duplicado(
    motor: Engine, tenant: str, profesional: str, paciente: str
) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemyPatientRepository(connection=conexion)
        assert repositorio.add(
            tenant_id="tenant-a",
            professional_id="profesional-a",
            patient_id="paciente-a",
            created_at=CREADO,
        )
        assert not repositorio.add(
            tenant_id=tenant, professional_id=profesional, patient_id=paciente, created_at=CREADO
        )
        assert conexion.exec_driver_sql("SELECT count(*) FROM patient").scalar_one() == 1


@pytest.mark.parametrize(
    ("tenant", "profesional"),
    [("tenant-a", "profesional-a2"), ("tenant-b", "profesional-b")],
)
def test_duplicado_es_generico_y_no_sobrescribe(
    motor: Engine, tenant: str, profesional: str
) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemyPatientRepository(connection=conexion)
        assert repositorio.add(
            tenant_id="tenant-a",
            professional_id="profesional-a",
            patient_id="paciente-a",
            created_at=CREADO,
        )
        with pytest.raises(DuplicateIdentifierError) as error:
            repositorio.add(
                tenant_id=tenant,
                professional_id=profesional,
                patient_id="paciente-a",
                created_at=datetime(2041, 1, 1),
            )
        assert str(error.value) == "Identificador duplicado."
        assert error.value.__suppress_context__
        assert error.value.__cause__ is None
        filas = conexion.exec_driver_sql(
            "SELECT id, tenant_id, professional_id, created_at FROM patient"
        ).all()
        assert len(filas) == 1
        assert filas[0][:3] == ("paciente-a", "tenant-a", "profesional-a")
        assert datetime.fromisoformat(filas[0][3]) == CREADO


def test_transaccion_y_conexion_pertenecen_al_llamador(motor: Engine) -> None:
    with motor.connect() as conexion:
        transaccion = conexion.begin()
        repositorio = SqlAlchemyPatientRepository(connection=conexion)
        assert repositorio.add(
            tenant_id="tenant-a",
            professional_id="profesional-a",
            patient_id="paciente-a",
            created_at=CREADO,
        )
        assert repositorio.is_assigned(
            tenant_id="tenant-a", professional_id="profesional-a", patient_id="paciente-a"
        )
        assert transaccion.is_active
        assert not conexion.closed
        transaccion.rollback()
        assert not conexion.closed

    with motor.connect() as conexion:
        assert conexion.exec_driver_sql("SELECT count(*) FROM patient").scalar_one() == 0


@pytest.mark.parametrize("operacion", ["add", "is_assigned"])
def test_conexion_cerrada_propaga_error(motor: Engine, operacion: str) -> None:
    with motor.connect() as conexion:
        repositorio = SqlAlchemyPatientRepository(connection=conexion)
    with pytest.raises(ResourceClosedError):
        if operacion == "add":
            repositorio.add(
                tenant_id="tenant-a",
                professional_id="profesional-a",
                patient_id="paciente-a",
                created_at=CREADO,
            )
        else:
            repositorio.is_assigned(
                tenant_id="tenant-a", professional_id="profesional-a", patient_id="paciente-a"
            )


def test_error_not_null_no_se_traduce_como_duplicado(motor: Engine) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemyPatientRepository(connection=conexion)
        with pytest.raises(IntegrityError) as error:
            repositorio.add(
                tenant_id="tenant-a",
                professional_id="profesional-a",
                patient_id="paciente-a",
                created_at=cast(datetime, None),
            )
        assert getattr(error.value.orig, "sqlite_errorcode", None) == sqlite3.SQLITE_CONSTRAINT_NOTNULL


def test_otra_restriccion_unique_no_se_traduce_como_duplicado(motor: Engine) -> None:
    with motor.begin() as conexion:
        conexion.exec_driver_sql("CREATE UNIQUE INDEX test_unique_profesional ON patient(professional_id)")
        repositorio = SqlAlchemyPatientRepository(connection=conexion)
        assert repositorio.add(
            tenant_id="tenant-a",
            professional_id="profesional-a",
            patient_id="paciente-a",
            created_at=CREADO,
        )
        with pytest.raises(IntegrityError) as error:
            repositorio.add(
                tenant_id="tenant-a",
                professional_id="profesional-a",
                patient_id="paciente-distinto",
                created_at=CREADO,
            )
        assert getattr(error.value.orig, "sqlite_errorcode", None) == sqlite3.SQLITE_CONSTRAINT_UNIQUE
