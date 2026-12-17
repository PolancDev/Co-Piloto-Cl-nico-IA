"""Pruebas del repositorio de informes SOAP con SQLite temporal y datos sintéticos."""

import sqlite3
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import pytest
from alembic.config import CommandLine
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError, ResourceClosedError

from copiloto_clinico_ia.application.ports.repositories import (
    ApprovedSoapReportExistsError,
    DuplicateIdentifierError,
    DuplicateSoapReportVersionError,
    SoapApproval,
    SoapReportRecord,
)
from copiloto_clinico_ia.infrastructure.persistence.sqlalchemy.connection import (
    create_sqlite_engine,
)
from copiloto_clinico_ia.infrastructure.persistence.sqlalchemy.repositories import (
    SqlAlchemySoapReportRepository,
)

CREADO = datetime(2040, 1, 1, 0, 0, 0)
FECHA_CITA = datetime(2040, 1, 2, 10, 0, 0)
FECHA_INFORME = datetime(2040, 1, 2, 12, 0, 0, 123456)
OTRA_FECHA = datetime(2040, 1, 3, 9, 8, 7, 654321)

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
    ruta = tmp_path / "informes.sqlite"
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


def agregar(
    repositorio: SqlAlchemySoapReportRepository,
    *,
    tenant: str = "tenant-a",
    profesional: str = "profesional-a",
    sesion: str = SESION_A_1,
    informe: str = "informe-1",
    version: int = 1,
    contenido: str = "Contenido sintético del informe.",
    approval: SoapApproval = "draft",
    fecha: datetime = FECHA_INFORME,
) -> bool:
    return repositorio.add(
        tenant_id=tenant,
        professional_id=profesional,
        session_id=sesion,
        report_id=informe,
        version=version,
        content=contenido,
        approval=approval,
        created_at=fecha,
    )


def test_add_persiste_campos_y_fecha_exacta(motor: Engine) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemySoapReportRepository(connection=conexion)
        assert agregar(repositorio, contenido="Contenido sintético del informe.")
        assert not conexion.closed

    with motor.connect() as conexion:
        fila = conexion.exec_driver_sql(
            "SELECT id, tenant_id, session_id, version, content, approval, created_at "
            "FROM soap_report"
        ).one()
        assert fila[:6] == (
            "informe-1",
            "tenant-a",
            SESION_A_1,
            1,
            "Contenido sintético del informe.",
            "draft",
        )
        assert datetime.fromisoformat(fila[6]) == FECHA_INFORME


@pytest.mark.parametrize(("tenant", "profesional", "sesion"), AMBITOS_INVALIDOS)
def test_add_ambito_invalido_no_inserta(
    motor: Engine, tenant: str, profesional: str, sesion: str
) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemySoapReportRepository(connection=conexion)
        assert not agregar(repositorio, tenant=tenant, profesional=profesional, sesion=sesion)
        assert conexion.exec_driver_sql("SELECT count(*) FROM soap_report").scalar_one() == 0


@pytest.mark.parametrize(("tenant", "profesional", "sesion"), AMBITOS_INVALIDOS)
def test_add_ambito_invalido_no_revela_duplicado(
    motor: Engine, tenant: str, profesional: str, sesion: str
) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemySoapReportRepository(connection=conexion)
        assert agregar(repositorio, informe="informe-1", version=1)
        assert not agregar(
            repositorio,
            tenant=tenant,
            profesional=profesional,
            sesion=sesion,
            informe="informe-1",
            version=1,
            fecha=OTRA_FECHA,
        )
        assert conexion.exec_driver_sql("SELECT count(*) FROM soap_report").scalar_one() == 1


def test_report_id_duplicado_es_generico_y_no_sobrescribe(motor: Engine) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemySoapReportRepository(connection=conexion)
        assert agregar(repositorio, informe="informe-1", version=1, contenido="Original.")
        with pytest.raises(DuplicateIdentifierError) as error:
            agregar(repositorio, informe="informe-1", version=2, contenido="Sobrescrito.")
        assert str(error.value) == "Identificador duplicado."
        assert error.value.__suppress_context__
        assert error.value.__cause__ is None
        filas = conexion.exec_driver_sql(
            "SELECT id, version, content, created_at FROM soap_report"
        ).all()
        assert len(filas) == 1
        assert filas[0][:3] == ("informe-1", 1, "Original.")
        assert datetime.fromisoformat(filas[0][3]) == FECHA_INFORME


def test_version_duplicada_lanza_error_especifico_y_permite_otras_versiones(
    motor: Engine,
) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemySoapReportRepository(connection=conexion)
        assert agregar(repositorio, informe="informe-1", version=1)
        with pytest.raises(DuplicateSoapReportVersionError) as error:
            agregar(repositorio, informe="informe-2", version=1, contenido="Versión repetida.")
        assert str(error.value) == "Versión de informe duplicada."
        assert error.value.__suppress_context__
        assert error.value.__cause__ is None
        assert conexion.exec_driver_sql("SELECT count(*) FROM soap_report").scalar_one() == 1

        assert agregar(repositorio, informe="informe-2", version=2, contenido="Versión dos.")
        assert conexion.exec_driver_sql(
            "SELECT version FROM soap_report ORDER BY version"
        ).all() == [(1,), (2,)]


def test_segundo_aprobado_lanza_error_especifico_y_permite_otras_sesiones(
    motor: Engine,
) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemySoapReportRepository(connection=conexion)
        assert agregar(repositorio, informe="informe-1", version=1, approval="approved")
        with pytest.raises(ApprovedSoapReportExistsError) as error:
            agregar(
                repositorio,
                informe="informe-2",
                version=2,
                approval="approved",
                contenido="Otro aprobado.",
            )
        assert str(error.value) == "Ya existe un informe aprobado para la sesión."
        assert error.value.__suppress_context__
        assert error.value.__cause__ is None

        assert agregar(repositorio, informe="informe-2", version=2, approval="draft")
        assert agregar(
            repositorio,
            profesional="profesional-a2",
            sesion=SESION_A_2,
            informe="informe-3",
            version=1,
            approval="approved",
            contenido="Aprobado en otra sesión.",
        )
        assert conexion.exec_driver_sql(
            "SELECT count(*) FROM soap_report WHERE approval = 'approved'"
        ).scalar_one() == 2


def test_get_official_devuelve_solo_el_aprobado_del_ambito(motor: Engine) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemySoapReportRepository(connection=conexion)
        assert agregar(repositorio, informe="informe-1", version=1, contenido="Borrador.")
        assert agregar(
            repositorio,
            informe="informe-2",
            version=2,
            contenido="Aprobado.",
            approval="approved",
            fecha=OTRA_FECHA,
        )
        assert agregar(
            repositorio,
            profesional="profesional-a2",
            sesion=SESION_A_2,
            informe="informe-3",
            version=1,
            contenido="Solo borrador.",
        )
        assert agregar(
            repositorio,
            tenant="tenant-b",
            profesional="profesional-b",
            sesion=SESION_B,
            informe="informe-4",
            version=1,
            contenido="Aprobado en B.",
            approval="approved",
        )

        oficial = repositorio.get_official(
            tenant_id="tenant-a", professional_id="profesional-a", session_id=SESION_A_1
        )
        assert oficial == SoapReportRecord(
            id="informe-2",
            tenant_id="tenant-a",
            session_id=SESION_A_1,
            version=2,
            content="Aprobado.",
            approval="approved",
            created_at=OTRA_FECHA,
        )
        assert (
            repositorio.get_official(
                tenant_id="tenant-a", professional_id="profesional-a2", session_id=SESION_A_2
            )
            is None
        )
        assert (
            repositorio.get_official(
                tenant_id="tenant-b", professional_id="profesional-b", session_id=SESION_B
            )
            is not None
        )


@pytest.mark.parametrize(("tenant", "profesional", "sesion"), AMBITOS_INVALIDOS)
def test_get_official_filtra_ambito_y_devuelve_none(
    motor: Engine, tenant: str, profesional: str, sesion: str
) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemySoapReportRepository(connection=conexion)
        assert agregar(repositorio, informe="informe-1", approval="approved")
        assert (
            repositorio.get_official(
                tenant_id=tenant, professional_id=profesional, session_id=sesion
            )
            is None
        )


def test_list_versions_ordena_ascendente_y_filtra_ambito(motor: Engine) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemySoapReportRepository(connection=conexion)
        assert agregar(
            repositorio,
            informe="informe-2",
            version=2,
            contenido="Versión dos.",
            approval="approved",
            fecha=OTRA_FECHA,
        )
        assert agregar(
            repositorio,
            informe="informe-1",
            version=1,
            contenido="Versión uno.",
            fecha=FECHA_INFORME,
        )
        assert agregar(
            repositorio,
            profesional="profesional-a2",
            sesion=SESION_A_2,
            informe="informe-3",
            version=1,
            contenido="Otra sesión.",
        )

        versiones = repositorio.list_versions(
            tenant_id="tenant-a", professional_id="profesional-a", session_id=SESION_A_1
        )
        assert list(versiones) == [
            SoapReportRecord(
                id="informe-1",
                tenant_id="tenant-a",
                session_id=SESION_A_1,
                version=1,
                content="Versión uno.",
                approval="draft",
                created_at=FECHA_INFORME,
            ),
            SoapReportRecord(
                id="informe-2",
                tenant_id="tenant-a",
                session_id=SESION_A_1,
                version=2,
                content="Versión dos.",
                approval="approved",
                created_at=OTRA_FECHA,
            ),
        ]
        assert (
            list(
                repositorio.list_versions(
                    tenant_id="tenant-a",
                    professional_id="profesional-a",
                    session_id="tenant-a:sin-informes",
                )
            )
            == []
        )


@pytest.mark.parametrize(("tenant", "profesional", "sesion"), AMBITOS_INVALIDOS)
def test_list_versions_filtra_ambito_y_devuelve_vacio(
    motor: Engine, tenant: str, profesional: str, sesion: str
) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemySoapReportRepository(connection=conexion)
        assert agregar(repositorio, informe="informe-1", version=1)
        assert (
            list(
                repositorio.list_versions(
                    tenant_id=tenant, professional_id=profesional, session_id=sesion
                )
            )
            == []
        )


def test_transaccion_y_conexion_pertenecen_al_llamador(motor: Engine) -> None:
    with motor.connect() as conexion:
        transaccion = conexion.begin()
        repositorio = SqlAlchemySoapReportRepository(connection=conexion)
        assert agregar(repositorio)
        assert len(
            repositorio.list_versions(
                tenant_id="tenant-a", professional_id="profesional-a", session_id=SESION_A_1
            )
        ) == 1
        assert transaccion.is_active
        assert not conexion.closed
        transaccion.rollback()
        assert not conexion.closed

    with motor.connect() as conexion:
        assert conexion.exec_driver_sql("SELECT count(*) FROM soap_report").scalar_one() == 0


@pytest.mark.parametrize("operacion", ["add", "get_official", "list_versions"])
def test_conexion_cerrada_propaga_error(motor: Engine, operacion: str) -> None:
    with motor.connect() as conexion:
        repositorio = SqlAlchemySoapReportRepository(connection=conexion)
    with pytest.raises(ResourceClosedError):
        if operacion == "add":
            agregar(repositorio)
        elif operacion == "get_official":
            repositorio.get_official(
                tenant_id="tenant-a", professional_id="profesional-a", session_id=SESION_A_1
            )
        else:
            repositorio.list_versions(
                tenant_id="tenant-a", professional_id="profesional-a", session_id=SESION_A_1
            )


@pytest.mark.parametrize(
    ("version", "contenido", "approval", "restriccion"),
    [
        pytest.param(0, "Contenido.", "draft", "ck_soap_report_version", id="version-cero"),
        pytest.param(1, "   ", "draft", "ck_soap_report_content_no_vacio", id="content-vacio"),
        pytest.param(1, "Contenido.", "published", "ck_soap_report_approval", id="approval"),
    ],
)
def test_check_no_se_traduce_como_duplicado(
    motor: Engine,
    version: int,
    contenido: str,
    approval: SoapApproval,
    restriccion: str,
) -> None:
    with motor.begin() as conexion:
        repositorio = SqlAlchemySoapReportRepository(connection=conexion)
        with pytest.raises(IntegrityError, match=restriccion) as error:
            agregar(
                repositorio,
                version=version,
                contenido=contenido,
                approval=approval,
            )
        assert getattr(error.value.orig, "sqlite_errorcode", None) == sqlite3.SQLITE_CONSTRAINT_CHECK
        assert conexion.exec_driver_sql("SELECT count(*) FROM soap_report").scalar_one() == 0


def test_otra_restriccion_unique_no_se_traduce_como_duplicado(motor: Engine) -> None:
    with motor.begin() as conexion:
        conexion.exec_driver_sql(
            "CREATE UNIQUE INDEX test_unique_contenido ON soap_report(content)"
        )
        repositorio = SqlAlchemySoapReportRepository(connection=conexion)
        assert agregar(repositorio, informe="informe-1", version=1, contenido="Mismo contenido.")
        with pytest.raises(IntegrityError) as error:
            agregar(repositorio, informe="informe-2", version=2, contenido="Mismo contenido.")
        assert (
            getattr(error.value.orig, "sqlite_errorcode", None)
            == sqlite3.SQLITE_CONSTRAINT_UNIQUE
        )
        assert conexion.exec_driver_sql("SELECT count(*) FROM soap_report").scalar_one() == 1
