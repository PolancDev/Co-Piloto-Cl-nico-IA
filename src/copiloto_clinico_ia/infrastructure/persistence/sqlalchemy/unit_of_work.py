"""Unidad de trabajo SQL con confirmación explícita."""

from types import TracebackType
from typing import Self

from sqlalchemy.engine import Connection, Engine, Transaction

from copiloto_clinico_ia.application.ports.repositories import (
    AuditEventRepository,
    PatientRepository,
    ProfessionalRepository,
    SessionRepository,
    SoapReportRepository,
)
from copiloto_clinico_ia.application.ports.unit_of_work import UnitOfWork
from copiloto_clinico_ia.infrastructure.persistence.sqlalchemy.repositories import (
    SqlAlchemyAuditEventRepository,
    SqlAlchemyPatientRepository,
    SqlAlchemyProfessionalRepository,
    SqlAlchemySessionRepository,
    SqlAlchemySoapReportRepository,
)


class SqlAlchemyUnitOfWork(UnitOfWork):
    """Gestiona una única transacción usando un motor prestado."""

    def __init__(self, *, engine: Engine) -> None:
        self._engine = engine
        self._state = "nueva"
        self._connection: Connection | None = None
        self._transaction: Transaction | None = None
        self._professionals: ProfessionalRepository
        self._patients: PatientRepository
        self._sessions: SessionRepository
        self._soap_reports: SoapReportRepository
        self._audit_events: AuditEventRepository

    def _require_active(self) -> None:
        if self._state != "activa":
            raise RuntimeError("La unidad de trabajo no está activa.")

    @property
    def professionals(self) -> ProfessionalRepository:
        """Devuelve el repositorio de profesionales de la transacción activa."""
        self._require_active()
        return self._professionals

    @property
    def patients(self) -> PatientRepository:
        """Devuelve el repositorio de pacientes de la transacción activa."""
        self._require_active()
        return self._patients

    @property
    def sessions(self) -> SessionRepository:
        """Devuelve el repositorio de sesiones de la transacción activa."""
        self._require_active()
        return self._sessions

    @property
    def soap_reports(self) -> SoapReportRepository:
        """Devuelve el repositorio de informes SOAP de la transacción activa."""
        self._require_active()
        return self._soap_reports

    @property
    def audit_events(self) -> AuditEventRepository:
        """Devuelve el repositorio de auditoría de la transacción activa."""
        self._require_active()
        return self._audit_events

    def _cleanup(self, *, rollback: bool) -> list[BaseException]:
        errores: list[BaseException] = []
        try:
            if rollback and self._transaction is not None:
                self._transaction.rollback()
        except BaseException as error:  # noqa: BLE001 - conservar también interrupciones al limpiar
            errores.append(error)
        finally:
            if self._connection is not None:
                try:
                    self._connection.close()
                except BaseException as error:  # noqa: BLE001 - agrupar sin perder errores previos
                    errores.append(error)
                else:
                    self._connection = None
        return errores

    def __enter__(self) -> Self:
        """Abre la transacción y prepara sus repositorios."""
        if self._state != "nueva":
            raise RuntimeError("La unidad de trabajo es de un solo uso y no es reentrante.")
        self._state = "inicializando"
        try:
            self._connection = self._engine.connect()
            self._transaction = self._connection.begin()
            self._professionals = SqlAlchemyProfessionalRepository(connection=self._connection)
            self._patients = SqlAlchemyPatientRepository(connection=self._connection)
            self._sessions = SqlAlchemySessionRepository(connection=self._connection)
            self._soap_reports = SqlAlchemySoapReportRepository(connection=self._connection)
            self._audit_events = SqlAlchemyAuditEventRepository(connection=self._connection)
        except BaseException as error:
            self._state = "fallida"
            errores = self._cleanup(rollback=True)
            if errores:
                raise BaseExceptionGroup("Fallaron el inicio y la limpieza.", [error, *errores])
            raise
        self._state = "activa"
        return self

    def commit(self) -> None:
        """Confirma una vez y cierra la conexión para impedir escrituras posteriores."""
        self._require_active()
        assert self._transaction is not None
        try:
            self._transaction.commit()
        except BaseException:
            self._state = "fallida"
            raise
        self._state = "confirmada"
        assert self._connection is not None
        self._connection.close()
        self._connection = None

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Revierte lo no confirmado y libera la conexión sin ocultar errores."""
        if self._state not in {"activa", "fallida", "confirmada"}:
            raise RuntimeError("La unidad de trabajo no tiene un contexto activo.")
        rollback = self._state != "confirmada"
        self._state = "cerrada"
        errores = self._cleanup(rollback=rollback)
        if errores:
            if exc_value is not None:
                raise BaseExceptionGroup("Fallaron la operación y la limpieza.", [exc_value, *errores])
            if len(errores) == 1:
                raise errores[0]
            raise BaseExceptionGroup("Falló la limpieza de la unidad de trabajo.", errores)
