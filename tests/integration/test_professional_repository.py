"""Pruebas de pertenencia con bases temporales y datos sintéticos."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.config import CommandLine
from sqlalchemy.engine import Engine
from sqlalchemy.exc import ResourceClosedError

from copiloto_clinico_ia.infrastructure.persistence.sqlalchemy.connection import (
    create_sqlite_engine,
)
from copiloto_clinico_ia.infrastructure.persistence.sqlalchemy.repositories import (
    SqlAlchemyProfessionalRepository,
)

CREADO = "2040-01-01 00:00:00"


@pytest.fixture
def motor(tmp_path: Path) -> Iterator[Engine]:
    """Migra una base temporal y crea dos profesionales sintéticos."""
    ruta = tmp_path / "profesionales.sqlite"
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
                [("tenant-a", "A sintético", CREADO), ("tenant-b", "B sintético", CREADO)],
            )
            conexion.exec_driver_sql(
                "INSERT INTO professional (id, tenant_id, role, created_at) VALUES (?, ?, ?, ?)",
                [
                    ("profesional-a", "tenant-a", "sintético", CREADO),
                    ("profesional-b", "tenant-b", "sintético", CREADO),
                ],
            )
        yield motor
    finally:
        motor.dispose()


@pytest.mark.parametrize(
    ("tenant_id", "professional_id", "esperado"),
    [
        ("tenant-a", "profesional-a", True),
        ("tenant-b", "profesional-b", True),
        ("tenant-a", "profesional-b", False),
        ("tenant-b", "profesional-a", False),
        ("tenant-a", "inexistente", False),
        ("inexistente", "profesional-a", False),
        ("tenant-a", "' OR 1=1 --", False),
        ("' OR 1=1 --", "profesional-a", False),
    ],
)
def test_pertenencia_filtra_ambos_identificadores(
    motor: Engine, tenant_id: str, professional_id: str, esperado: bool
) -> None:
    with motor.connect() as conexion:
        repositorio = SqlAlchemyProfessionalRepository(connection=conexion)
        assert repositorio.exists(tenant_id=tenant_id, professional_id=professional_id) is esperado
        assert not conexion.closed


def test_conexion_cerrada_propaga_error(motor: Engine) -> None:
    with motor.connect() as conexion:
        repositorio = SqlAlchemyProfessionalRepository(connection=conexion)
    with pytest.raises(ResourceClosedError):
        repositorio.exists(tenant_id="tenant-a", professional_id="profesional-a")


def test_transaccion_pertenece_al_llamador(motor: Engine) -> None:
    with motor.connect() as conexion:
        transaccion = conexion.begin()
        conexion.exec_driver_sql(
            "INSERT INTO professional (id, tenant_id, role, created_at) VALUES (?, ?, ?, ?)",
            ("profesional-pendiente", "tenant-a", "sintético", CREADO),
        )
        repositorio = SqlAlchemyProfessionalRepository(connection=conexion)
        assert repositorio.exists(tenant_id="tenant-a", professional_id="profesional-pendiente")
        assert transaccion.is_active
        assert not conexion.closed
        transaccion.rollback()

    with motor.connect() as otra_conexion:
        repositorio = SqlAlchemyProfessionalRepository(connection=otra_conexion)
        assert not repositorio.exists(
            tenant_id="tenant-a", professional_id="profesional-pendiente"
        )
