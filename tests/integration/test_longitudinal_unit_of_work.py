"""Pruebas transaccionales con SQLite migrado y datos sintéticos."""

from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from alembic.config import CommandLine
from sqlalchemy.engine import Engine
from sqlalchemy.exc import ResourceClosedError

from copiloto_clinico_ia.application.ports.repositories import (
    AuditEventRecord,
    AuditEventRepository,
    SoapApproval,
    SoapReportRecord,
    SoapReportRepository,
)
from copiloto_clinico_ia.application.ports.unit_of_work import UnitOfWork
from copiloto_clinico_ia.infrastructure.persistence.sqlalchemy import unit_of_work as modulo
from copiloto_clinico_ia.infrastructure.persistence.sqlalchemy.connection import (
    create_sqlite_engine,
)
from copiloto_clinico_ia.infrastructure.persistence.sqlalchemy.unit_of_work import (
    SqlAlchemyUnitOfWork,
)

FECHA = datetime(2040, 1, 2, 3, 4, 5)
FECHA_EVENTO_POSTERIOR = datetime(2040, 1, 2, 4, 5, 6)
SESION_A = "tenant-a:sesion-a"


@pytest.fixture
def motor(tmp_path: Path) -> Iterator[Engine]:
    """Migra una base temporal y prepara un profesional sintético."""
    ruta = tmp_path / "unidad.sqlite"
    raiz = Path(__file__).resolve().parents[2]
    CommandLine().main(
        ["-c", str(raiz / "alembic.ini"), "-x", f"db_path={ruta}", "upgrade", "0002_soap_audit"]
    )
    motor = create_sqlite_engine(db_path=ruta)
    try:
        with motor.begin() as conexion:
            conexion.exec_driver_sql(
                "INSERT INTO tenant (id, name, created_at) VALUES (?, ?, ?)",
                ("tenant-a", "Sintético", FECHA.isoformat(" ")),
            )
            conexion.exec_driver_sql(
                "INSERT INTO professional (id, tenant_id, role, created_at) VALUES (?, ?, ?, ?)",
                ("profesional-a", "tenant-a", "sintético", FECHA.isoformat(" ")),
            )
        yield motor
    finally:
        motor.dispose()


def alta(unidad: UnitOfWork) -> bool:
    return unidad.patients.add(
        tenant_id="tenant-a",
        professional_id="profesional-a",
        patient_id="paciente-a",
        created_at=FECHA,
    )


def agendar(unidad: UnitOfWork, *, paciente: str = "paciente-a") -> bool:
    return unidad.sessions.schedule(
        tenant_id="tenant-a",
        professional_id="profesional-a",
        patient_id=paciente,
        session_id=SESION_A,
        scheduled_at=FECHA,
        created_at=FECHA,
    )


def agregar_informe(
    repositorio: SoapReportRepository,
    *,
    informe: str = "informe-a",
    version: int = 1,
    contenido: str = "Contenido sintético del informe SOAP.",
    approval: SoapApproval = "draft",
    fecha: datetime = FECHA,
) -> bool:
    return repositorio.add(
        tenant_id="tenant-a",
        professional_id="profesional-a",
        session_id=SESION_A,
        report_id=informe,
        version=version,
        content=contenido,
        approval=approval,
        created_at=fecha,
    )


def agregar_evento(
    repositorio: AuditEventRepository,
    *,
    evento: str = "evento-a",
    accion: str = "redactar_informe",
    fecha: datetime = FECHA,
) -> bool:
    return repositorio.append(
        tenant_id="tenant-a",
        professional_id="profesional-a",
        session_id=SESION_A,
        event_id=evento,
        actor="profesional-a",
        action=accion,
        timestamp=fecha,
    )


def comprobar_filas(
    motor: Engine,
    *,
    pacientes: int,
    sesiones: int,
    informes: int = 0,
    eventos: int = 0,
) -> None:
    with motor.connect() as conexion:
        assert conexion.exec_driver_sql("SELECT count(*) FROM patient").scalar_one() == pacientes
        assert conexion.exec_driver_sql("SELECT count(*) FROM session").scalar_one() == sesiones
        assert (
            conexion.exec_driver_sql("SELECT count(*) FROM soap_report").scalar_one() == informes
        )
        assert conexion.exec_driver_sql("SELECT count(*) FROM audit_event").scalar_one() == eventos


def test_repositorios_comparten_transaccion_y_commit_cierra_conexion(motor: Engine) -> None:
    unidad = SqlAlchemyUnitOfWork(engine=motor)
    with unidad as activa:
        assert activa is unidad
        assert activa.professionals.exists(tenant_id="tenant-a", professional_id="profesional-a")
        assert alta(activa)
        assert agendar(activa)
        repositorio_guardado = activa.patients
        activa.commit()
        with pytest.raises(ResourceClosedError):
            repositorio_guardado.add(
                tenant_id="tenant-a",
                professional_id="profesional-a",
                patient_id="paciente-b",
                created_at=FECHA,
            )
        comprobar_filas(motor, pacientes=1, sesiones=1)
    comprobar_filas(motor, pacientes=1, sesiones=1)


def test_repositorios_soap_y_auditoria_comparten_transaccion_y_commit(motor: Engine) -> None:
    unidad = SqlAlchemyUnitOfWork(engine=motor)
    with unidad as activa:
        assert alta(activa)
        assert agendar(activa)
        assert agregar_informe(activa.soap_reports)
        assert agregar_evento(activa.audit_events)
        informe_guardado = activa.soap_reports
        evento_guardado = activa.audit_events
        activa.commit()
        with pytest.raises(ResourceClosedError):
            agregar_informe(informe_guardado, informe="informe-b", version=2)
        with pytest.raises(ResourceClosedError):
            agregar_evento(evento_guardado, evento="evento-b")
    comprobar_filas(motor, pacientes=1, sesiones=1, informes=1, eventos=1)


def test_lectura_a_traves_de_la_uow_dentro_de_la_transaccion(motor: Engine) -> None:
    unidad = SqlAlchemyUnitOfWork(engine=motor)
    with unidad as activa:
        assert alta(activa)
        assert agendar(activa)
        assert agregar_informe(
            activa.soap_reports,
            informe="informe-1",
            version=1,
            contenido="Borrador sintético.",
        )
        assert (
            activa.soap_reports.get_official(
                tenant_id="tenant-a", professional_id="profesional-a", session_id=SESION_A
            )
            is None
        )
        assert agregar_informe(
            activa.soap_reports,
            informe="informe-2",
            version=2,
            contenido="Aprobado sintético.",
            approval="approved",
        )
        assert agregar_evento(activa.audit_events, evento="evento-1", accion="primera")
        assert agregar_evento(
            activa.audit_events,
            evento="evento-2",
            accion="segunda",
            fecha=FECHA_EVENTO_POSTERIOR,
        )

        assert activa.soap_reports.get_official(
            tenant_id="tenant-a", professional_id="profesional-a", session_id=SESION_A
        ) == SoapReportRecord(
            id="informe-2",
            tenant_id="tenant-a",
            session_id=SESION_A,
            version=2,
            content="Aprobado sintético.",
            approval="approved",
            created_at=FECHA,
        )
        assert list(
            activa.soap_reports.list_versions(
                tenant_id="tenant-a", professional_id="profesional-a", session_id=SESION_A
            )
        ) == [
            SoapReportRecord(
                id="informe-1",
                tenant_id="tenant-a",
                session_id=SESION_A,
                version=1,
                content="Borrador sintético.",
                approval="draft",
                created_at=FECHA,
            ),
            SoapReportRecord(
                id="informe-2",
                tenant_id="tenant-a",
                session_id=SESION_A,
                version=2,
                content="Aprobado sintético.",
                approval="approved",
                created_at=FECHA,
            ),
        ]
        assert list(
            activa.audit_events.list_for_session(
                tenant_id="tenant-a", professional_id="profesional-a", session_id=SESION_A
            )
        ) == [
            AuditEventRecord(
                id="evento-1",
                tenant_id="tenant-a",
                session_id=SESION_A,
                actor="profesional-a",
                action="primera",
                timestamp=FECHA,
            ),
            AuditEventRecord(
                id="evento-2",
                tenant_id="tenant-a",
                session_id=SESION_A,
                actor="profesional-a",
                action="segunda",
                timestamp=FECHA_EVENTO_POSTERIOR,
            ),
        ]
        activa.commit()
    comprobar_filas(motor, pacientes=1, sesiones=1, informes=2, eventos=2)


@pytest.mark.parametrize("modo", ["normal", "excepcion"])
def test_salida_sin_commit_revierte_informe_y_auditoria(motor: Engine, modo: str) -> None:
    unidad = SqlAlchemyUnitOfWork(engine=motor)

    def operacion() -> None:
        with unidad:
            assert alta(unidad)
            assert agendar(unidad)
            assert agregar_informe(unidad.soap_reports)
            assert agregar_evento(unidad.audit_events)
            if modo == "excepcion":
                raise ValueError("fallo sintético")

    if modo == "excepcion":
        with pytest.raises(ValueError, match="fallo sintético"):
            operacion()
    else:
        operacion()
    comprobar_filas(motor, pacientes=0, sesiones=0, informes=0, eventos=0)


@pytest.mark.parametrize("modo", ["normal", "excepcion", "no_agendada"])
def test_salida_sin_commit_revierte_todo(motor: Engine, modo: str) -> None:
    unidad = SqlAlchemyUnitOfWork(engine=motor)

    def operacion() -> None:
        with unidad:
            assert alta(unidad)
            if modo == "no_agendada":
                assert not agendar(unidad, paciente="inexistente")
            else:
                assert agendar(unidad)
            if modo == "excepcion":
                raise ValueError("fallo sintético")

    if modo == "excepcion":
        with pytest.raises(ValueError, match="fallo sintético"):
            operacion()
    else:
        operacion()
    comprobar_filas(motor, pacientes=0, sesiones=0)


def test_error_despues_de_commit_no_revierte_ni_se_suprime(motor: Engine) -> None:
    with (
        pytest.raises(ValueError, match="después"),
        SqlAlchemyUnitOfWork(engine=motor) as unidad,
    ):
        assert alta(unidad)
        unidad.commit()
        raise ValueError("después")
    comprobar_filas(motor, pacientes=1, sesiones=0)


def comprobar_inactiva(unidad: SqlAlchemyUnitOfWork) -> None:
    propiedades = (
        "professionals",
        "patients",
        "sessions",
        "soap_reports",
        "audit_events",
    )
    for propiedad in propiedades:
        with pytest.raises(RuntimeError, match="no está activa"):
            getattr(unidad, propiedad)
    with pytest.raises(RuntimeError, match="no está activa"):
        unidad.commit()


@pytest.mark.parametrize("confirmar", [False, True])
def test_estado_y_uso_unico(motor: Engine, confirmar: bool) -> None:
    unidad = SqlAlchemyUnitOfWork(engine=motor)
    comprobar_inactiva(unidad)
    with unidad:
        with pytest.raises(RuntimeError, match="un solo uso"):
            unidad.__enter__()
        if confirmar:
            unidad.commit()
            comprobar_inactiva(unidad)
    comprobar_inactiva(unidad)
    with pytest.raises(RuntimeError, match="un solo uso"):
        unidad.__enter__()
    comprobar_filas(motor, pacientes=0, sesiones=0)


def test_fallo_commit_no_permite_reintento_y_revierte(motor: Engine) -> None:
    conexion = motor.connect()
    transaccion = conexion.begin()
    doble_transaccion = MagicMock(wraps=transaccion)
    doble_transaccion.commit.side_effect = OSError("fallo commit")
    doble_conexion = MagicMock(wraps=conexion)
    doble_conexion.begin.return_value = doble_transaccion
    doble_motor = MagicMock(spec=Engine)
    doble_motor.connect.return_value = doble_conexion
    unidad = SqlAlchemyUnitOfWork(engine=doble_motor)
    with unidad:
        assert alta(unidad)
        with pytest.raises(OSError, match="fallo commit"):
            unidad.commit()
        comprobar_inactiva(unidad)
    doble_transaccion.commit.assert_called_once()
    doble_transaccion.rollback.assert_called_once()
    doble_conexion.close.assert_called_once()
    assert conexion.closed
    comprobar_filas(motor, pacientes=0, sesiones=0)


def test_fallo_commit_se_propaga_y_limpia_al_salir(motor: Engine) -> None:
    conexion = motor.connect()
    transaccion = conexion.begin()
    doble_transaccion = MagicMock(wraps=transaccion)
    doble_transaccion.commit.side_effect = OSError("fallo commit")
    doble_conexion = MagicMock(wraps=conexion)
    doble_conexion.begin.return_value = doble_transaccion
    doble_motor = MagicMock(spec=Engine)
    doble_motor.connect.return_value = doble_conexion
    with pytest.raises(OSError, match="fallo commit"), SqlAlchemyUnitOfWork(
        engine=doble_motor
    ) as unidad:
        assert alta(unidad)
        unidad.commit()
    doble_transaccion.rollback.assert_called_once()
    assert conexion.closed
    comprobar_filas(motor, pacientes=0, sesiones=0)


@pytest.mark.parametrize("fase", ["begin", "repositorio", "soap_reports", "audit_events"])
def test_fallo_inicializacion_cierra_conexion(
    motor: Engine, monkeypatch: pytest.MonkeyPatch, fase: str
) -> None:
    conexion = motor.connect()
    doble_conexion = MagicMock(wraps=conexion)
    doble_motor = MagicMock(spec=Engine)
    doble_motor.connect.return_value = doble_conexion
    doble_transaccion: MagicMock | None = None
    if fase == "begin":
        doble_conexion.begin.side_effect = OSError("fallo inicial")
    else:
        transaccion = conexion.begin()
        doble_transaccion = MagicMock(wraps=transaccion)
        doble_conexion.begin.return_value = doble_transaccion

        def fallar(**kwargs: object) -> None:
            raise OSError("fallo inicial")

        atributo = {
            "repositorio": "SqlAlchemyPatientRepository",
            "soap_reports": "SqlAlchemySoapReportRepository",
            "audit_events": "SqlAlchemyAuditEventRepository",
        }[fase]
        monkeypatch.setattr(modulo, atributo, fallar)
    unidad = SqlAlchemyUnitOfWork(engine=doble_motor)
    with pytest.raises(OSError, match="fallo inicial"):
        unidad.__enter__()
    assert conexion.closed
    doble_conexion.close.assert_called_once()
    if doble_transaccion is not None:
        doble_transaccion.rollback.assert_called_once()
    comprobar_inactiva(unidad)
    with pytest.raises(RuntimeError, match="un solo uso"):
        unidad.__enter__()
    comprobar_filas(motor, pacientes=0, sesiones=0, informes=0, eventos=0)


def test_fallo_inicio_y_cierre_conservan_ambos_errores(motor: Engine) -> None:
    conexion = motor.connect()
    doble_conexion = MagicMock(wraps=conexion)
    doble_conexion.begin.side_effect = OSError("fallo inicio")
    doble_conexion.close.side_effect = OSError("fallo cierre")
    doble_motor = MagicMock(spec=Engine)
    doble_motor.connect.return_value = doble_conexion
    try:
        with pytest.raises(ExceptionGroup) as grupo:
            SqlAlchemyUnitOfWork(engine=doble_motor).__enter__()
        assert [str(error) for error in grupo.value.exceptions] == ["fallo inicio", "fallo cierre"]
        doble_conexion.close.assert_called_once()
    finally:
        conexion.close()


@pytest.mark.parametrize(
    "repositorio",
    ["SqlAlchemySoapReportRepository", "SqlAlchemyAuditEventRepository"],
)
def test_fallo_nuevo_repositorio_y_cierre_conservan_ambos_errores(
    motor: Engine, monkeypatch: pytest.MonkeyPatch, repositorio: str
) -> None:
    conexion = motor.connect()
    transaccion = conexion.begin()
    doble_transaccion = MagicMock(wraps=transaccion)
    doble_conexion = MagicMock(wraps=conexion)
    doble_conexion.begin.return_value = doble_transaccion
    doble_conexion.close.side_effect = OSError("fallo cierre")
    doble_motor = MagicMock(spec=Engine)
    doble_motor.connect.return_value = doble_conexion

    def fallar(**kwargs: object) -> None:
        raise OSError("fallo inicial")

    monkeypatch.setattr(modulo, repositorio, fallar)
    unidad = SqlAlchemyUnitOfWork(engine=doble_motor)
    try:
        with pytest.raises(ExceptionGroup) as grupo:
            unidad.__enter__()
        assert [str(error) for error in grupo.value.exceptions] == ["fallo inicial", "fallo cierre"]
        doble_transaccion.rollback.assert_called_once()
        doble_conexion.close.assert_called_once()
        comprobar_inactiva(unidad)
    finally:
        conexion.close()


def test_fallo_rollback_en_salida_normal_cierra_y_se_propaga(motor: Engine) -> None:
    conexion = motor.connect()
    transaccion = conexion.begin()
    doble_transaccion = MagicMock(wraps=transaccion)
    doble_transaccion.rollback.side_effect = OSError("fallo rollback")
    doble_conexion = MagicMock(wraps=conexion)
    doble_conexion.begin.return_value = doble_transaccion
    doble_motor = MagicMock(spec=Engine)
    doble_motor.connect.return_value = doble_conexion
    with pytest.raises(OSError, match="fallo rollback"), SqlAlchemyUnitOfWork(engine=doble_motor):
        pass
    doble_conexion.close.assert_called_once()
    assert conexion.closed


def test_errores_de_operacion_y_limpieza_se_conservan(motor: Engine) -> None:
    conexion = motor.connect()
    transaccion = conexion.begin()
    doble_transaccion = MagicMock(wraps=transaccion)
    doble_transaccion.rollback.side_effect = OSError("fallo rollback")
    doble_conexion = MagicMock(wraps=conexion)
    doble_conexion.begin.return_value = doble_transaccion
    doble_conexion.close.side_effect = OSError("fallo cierre")
    doble_motor = MagicMock(spec=Engine)
    doble_motor.connect.return_value = doble_conexion
    try:
        with (
            pytest.raises(ExceptionGroup) as grupo,
            SqlAlchemyUnitOfWork(engine=doble_motor),
        ):
            raise ValueError("fallo operación")
        assert [str(error) for error in grupo.value.exceptions] == [
            "fallo operación", "fallo rollback", "fallo cierre"
        ]
        doble_transaccion.rollback.assert_called_once()
        doble_conexion.close.assert_called_once()
    finally:
        transaccion.rollback()
        conexion.close()


def test_fallo_cierre_tras_commit_no_revierte(motor: Engine) -> None:
    conexion = motor.connect()
    transaccion = conexion.begin()
    doble_transaccion = MagicMock(wraps=transaccion)
    doble_conexion = MagicMock(wraps=conexion)
    doble_conexion.begin.return_value = doble_transaccion
    doble_conexion.close.side_effect = [OSError("fallo cierre"), None]
    doble_motor = MagicMock(spec=Engine)
    doble_motor.connect.return_value = doble_conexion
    try:
        with (
            pytest.raises(OSError, match="fallo cierre"),
            SqlAlchemyUnitOfWork(engine=doble_motor) as unidad,
        ):
            assert alta(unidad)
            unidad.commit()
        doble_transaccion.rollback.assert_not_called()
        assert doble_conexion.close.call_count == 2
        comprobar_filas(motor, pacientes=1, sesiones=0)
    finally:
        conexion.close()
