"""Pruebas de conexión SQLite con bases temporales y datos sintéticos."""

import sqlite3
from pathlib import Path

import pytest
from alembic.config import CommandLine
from sqlalchemy.exc import IntegrityError, OperationalError

from copiloto_clinico_ia.infrastructure.persistence.sqlalchemy.connection import (
    create_sqlite_engine,
)

CREADO = "2040-01-01 00:00:00"


@pytest.fixture
def base_migrada(tmp_path: Path) -> Path:
    """Crea una base temporal mediante la revisión longitudinal."""
    ruta = tmp_path / "base clínica #1.sqlite"
    assert not ruta.exists()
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
    assert ruta.is_file()
    return ruta


def test_abre_base_migrada_y_activa_claves_en_cada_conexion(base_migrada: Path) -> None:
    motor = create_sqlite_engine(db_path=base_migrada)
    try:
        with motor.connect() as primera, motor.connect() as segunda:
            assert primera.connection.driver_connection is not segunda.connection.driver_connection
            assert primera.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
            assert segunda.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
            assert primera.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one() == (
                "0001_longitudinal"
            )
    finally:
        motor.dispose()


def test_conexion_rechaza_responsable_de_otro_tenant(base_migrada: Path) -> None:
    motor = create_sqlite_engine(db_path=base_migrada)
    try:
        with motor.connect() as conexion:
            conexion.exec_driver_sql(
                "INSERT INTO tenant (id, name, created_at) VALUES (?, ?, ?)",
                [("tenant-a", "A sintético", CREADO), ("tenant-b", "B sintético", CREADO)],
            )
            conexion.exec_driver_sql(
                "INSERT INTO professional (id, tenant_id, role, created_at) VALUES (?, ?, ?, ?)",
                ("profesional-b", "tenant-b", "sintético", CREADO),
            )
            conexion.commit()
            with pytest.raises(IntegrityError) as error:
                conexion.exec_driver_sql(
                    "INSERT INTO patient (id, tenant_id, professional_id, created_at) "
                    "VALUES (?, ?, ?, ?)",
                    ("paciente-a", "tenant-a", "profesional-b", CREADO),
                )
            assert isinstance(error.value.orig, sqlite3.IntegrityError)
            assert error.value.orig.sqlite_errorname == "SQLITE_CONSTRAINT_FOREIGNKEY"
            conexion.rollback()
            assert conexion.exec_driver_sql("SELECT count(*) FROM patient").scalar_one() == 0
    finally:
        motor.dispose()


def test_aplicacion_rechaza_base_inexistente_sin_crearla(tmp_path: Path) -> None:
    ruta = tmp_path / "inexistente.sqlite"
    with pytest.raises(FileNotFoundError, match="No existe la base de datos SQLite"):
        create_sqlite_engine(db_path=ruta)
    assert not ruta.exists()


def test_motor_para_migraciones_no_crea_base_hasta_conectar(tmp_path: Path) -> None:
    ruta = tmp_path / "pendiente.sqlite"
    motor = create_sqlite_engine(db_path=ruta, allow_create=True)
    try:
        assert not ruta.exists()
    finally:
        motor.dispose()
    assert not ruta.exists()


def test_aplicacion_no_recrea_base_desaparecida_antes_de_conectar(base_migrada: Path) -> None:
    motor = create_sqlite_engine(db_path=base_migrada)
    try:
        movida = base_migrada.with_name("movida.sqlite")
        base_migrada.rename(movida)
        with pytest.raises(OperationalError), motor.connect():
            pass
        assert not base_migrada.exists()
        assert movida.is_file()
    finally:
        motor.dispose()


@pytest.mark.parametrize("allow_create", [False, True])
def test_rechaza_extension_y_directorio_padre_invalidos(
    tmp_path: Path, allow_create: bool
) -> None:
    with pytest.raises(ValueError, match="terminar"):
        create_sqlite_engine(db_path=tmp_path / "base.txt", allow_create=allow_create)
    with pytest.raises(ValueError, match="directorio padre"):
        create_sqlite_engine(db_path=tmp_path / "ausente" / "base.db", allow_create=allow_create)
    assert not (tmp_path / "ausente").exists()


@pytest.mark.parametrize("allow_create", [False, True])
def test_rechaza_directorio_como_destino(tmp_path: Path, allow_create: bool) -> None:
    ruta = tmp_path / "directorio.sqlite"
    ruta.mkdir()
    with pytest.raises(ValueError, match="archivo regular"):
        create_sqlite_engine(db_path=ruta, allow_create=allow_create)


@pytest.mark.parametrize("allow_create", [False, True])
def test_rechaza_enlace_simulado_sin_destino(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, allow_create: bool
) -> None:
    ruta = tmp_path / "enlace.sqlite"
    monkeypatch.setattr(Path, "is_symlink", lambda self: self == ruta)
    monkeypatch.setattr(Path, "exists", lambda self: False)
    with pytest.raises(ValueError, match="enlace sin destino"):
        create_sqlite_engine(db_path=ruta, allow_create=allow_create)


@pytest.mark.parametrize("allow_create", [False, True])
def test_rechaza_enlace_sin_destino(tmp_path: Path, allow_create: bool) -> None:
    ruta = tmp_path / "enlace.sqlite"
    try:
        ruta.symlink_to(tmp_path / "ausente.sqlite")
    except OSError:
        pytest.skip("La plataforma no permite crear enlaces simbólicos en el directorio temporal.")
    with pytest.raises(ValueError, match="enlace sin destino"):
        create_sqlite_engine(db_path=ruta, allow_create=allow_create)
