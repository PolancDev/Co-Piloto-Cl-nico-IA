"""Adaptadores SQL para los puertos de repositorios."""

import sqlite3
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import DateTime, bindparam, text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError

from copiloto_clinico_ia.application.ports.repositories import (
    ApprovedSoapReportExistsError,
    AuditEventRecord,
    AuditEventRepository,
    DuplicateIdentifierError,
    DuplicateSoapReportVersionError,
    PatientRepository,
    ProfessionalRepository,
    SessionRepository,
    SoapApproval,
    SoapReportRecord,
    SoapReportRepository,
)


def _como_datetime(valor: object) -> datetime:
    """Convierte una fecha leída de SQLite sin perder microsegundos."""
    if isinstance(valor, datetime):
        return valor
    if isinstance(valor, str):
        return datetime.fromisoformat(valor)
    raise TypeError("Fecha SQLite no reconocida.")


class SqlAlchemyProfessionalRepository(ProfessionalRepository):
    """Consulta pertenencia, sin autenticar ni administrar la conexión prestada."""

    def __init__(self, *, connection: Connection) -> None:
        self._connection = connection

    def exists(self, *, tenant_id: str, professional_id: str) -> bool:
        """Indica si el profesional pertenece al tenant, no si tiene permisos."""
        resultado = self._connection.execute(
            text("SELECT 1 FROM professional WHERE tenant_id = :tenant_id AND id = :professional_id"),
            {"tenant_id": tenant_id, "professional_id": professional_id},
        )
        return resultado.first() is not None


class SqlAlchemyPatientRepository(PatientRepository):
    """Alta y asignación de pacientes usando la conexión prestada."""

    def __init__(self, *, connection: Connection) -> None:
        self._connection = connection

    def add(
        self,
        *,
        tenant_id: str,
        professional_id: str,
        patient_id: str,
        created_at: datetime,
    ) -> bool:
        """Inserta solo si el profesional pertenece al tenant."""
        sentencia = text(
            "INSERT INTO patient (id, tenant_id, professional_id, created_at) "
            "SELECT :patient_id, tenant_id, id, :created_at FROM professional "
            "WHERE tenant_id = :tenant_id AND id = :professional_id RETURNING 1"
        ).bindparams(bindparam("created_at", type_=DateTime()))
        try:
            resultado = self._connection.execute(
                sentencia,
                {
                    "tenant_id": tenant_id,
                    "professional_id": professional_id,
                    "patient_id": patient_id,
                    "created_at": created_at,
                },
            )
            return resultado.first() is not None
        except IntegrityError as error:
            original = error.orig
            if isinstance(original, sqlite3.IntegrityError) and (
                (
                    getattr(original, "sqlite_errorcode", None)
                    == sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY
                    and str(original) == "UNIQUE constraint failed: patient.id"
                )
                or (
                    getattr(original, "sqlite_errorcode", None)
                    == sqlite3.SQLITE_CONSTRAINT_UNIQUE
                    and str(original) == "UNIQUE constraint failed: patient.tenant_id, patient.id"
                )
            ):
                raise DuplicateIdentifierError("Identificador duplicado.") from None
            raise

    def is_assigned(
        self, *, tenant_id: str, professional_id: str, patient_id: str
    ) -> bool:
        """Comprueba conjuntamente tenant, responsable y paciente."""
        resultado = self._connection.execute(
            text(
                "SELECT 1 FROM patient WHERE tenant_id = :tenant_id "
                "AND professional_id = :professional_id AND id = :patient_id"
            ),
            {
                "tenant_id": tenant_id,
                "professional_id": professional_id,
                "patient_id": patient_id,
            },
        )
        return resultado.first() is not None


class SqlAlchemySessionRepository(SessionRepository):
    """Agenda y reprograma citas usando la conexión prestada."""

    def __init__(self, *, connection: Connection) -> None:
        self._connection = connection

    def schedule(
        self,
        *,
        tenant_id: str,
        professional_id: str,
        patient_id: str,
        session_id: str,
        scheduled_at: datetime,
        created_at: datetime,
    ) -> bool:
        """Inserta solo si el paciente está asignado al profesional."""
        sentencia = text(
            "INSERT INTO session "
            "(id, tenant_id, patient_id, professional_id, scheduled_at, occurred_at, "
            "status, sanitized_text, created_at) "
            "SELECT :session_id, tenant_id, id, professional_id, :scheduled_at, "
            "NULL, 'scheduled', NULL, :created_at FROM patient "
            "WHERE tenant_id = :tenant_id AND id = :patient_id "
            "AND professional_id = :professional_id RETURNING 1"
        ).bindparams(
            bindparam("scheduled_at", type_=DateTime()),
            bindparam("created_at", type_=DateTime()),
        )
        try:
            resultado = self._connection.execute(
                sentencia,
                {
                    "tenant_id": tenant_id,
                    "professional_id": professional_id,
                    "patient_id": patient_id,
                    "session_id": session_id,
                    "scheduled_at": scheduled_at,
                    "created_at": created_at,
                },
            )
            return resultado.first() is not None
        except IntegrityError as error:
            original = error.orig
            if (
                isinstance(original, sqlite3.IntegrityError)
                and getattr(original, "sqlite_errorcode", None)
                == sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY
                and str(original) == "UNIQUE constraint failed: session.id"
            ):
                raise DuplicateIdentifierError("Identificador duplicado.") from None
            raise

    def reschedule(
        self,
        *,
        tenant_id: str,
        professional_id: str,
        session_id: str,
        scheduled_at: datetime,
    ) -> bool:
        """Cambia solo la fecha de una cita pendiente del profesional histórico."""
        sentencia = text(
            "UPDATE session SET scheduled_at = :scheduled_at "
            "WHERE tenant_id = :tenant_id AND professional_id = :professional_id "
            "AND id = :session_id AND status = 'scheduled' RETURNING 1"
        ).bindparams(bindparam("scheduled_at", type_=DateTime()))
        resultado = self._connection.execute(
            sentencia,
            {
                "tenant_id": tenant_id,
                "professional_id": professional_id,
                "session_id": session_id,
                "scheduled_at": scheduled_at,
            },
        )
        return resultado.first() is not None


class SqlAlchemySoapReportRepository(SoapReportRepository):
    """Informes SOAP usando la conexión prestada, sin administrar transacciones."""

    def __init__(self, *, connection: Connection) -> None:
        self._connection = connection

    def add(
        self,
        *,
        tenant_id: str,
        professional_id: str,
        session_id: str,
        report_id: str,
        version: int,
        content: str,
        approval: SoapApproval,
        created_at: datetime,
    ) -> bool:
        """Inserta solo si la sesión pertenece conjuntamente al tenant y profesional."""
        sentencia = text(
            "INSERT INTO soap_report "
            "(id, tenant_id, session_id, version, content, approval, created_at) "
            "SELECT :report_id, tenant_id, id, :version, :content, :approval, :created_at "
            "FROM session "
            "WHERE tenant_id = :tenant_id AND id = :session_id "
            "AND professional_id = :professional_id RETURNING 1"
        ).bindparams(bindparam("created_at", type_=DateTime()))
        try:
            resultado = self._connection.execute(
                sentencia,
                {
                    "tenant_id": tenant_id,
                    "professional_id": professional_id,
                    "session_id": session_id,
                    "report_id": report_id,
                    "version": version,
                    "content": content,
                    "approval": approval,
                    "created_at": created_at,
                },
            )
            return resultado.first() is not None
        except IntegrityError as error:
            original = error.orig
            if isinstance(original, sqlite3.IntegrityError):
                codigo = getattr(original, "sqlite_errorcode", None)
                mensaje = str(original)
                if (
                    codigo == sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY
                    and mensaje == "UNIQUE constraint failed: soap_report.id"
                ):
                    raise DuplicateIdentifierError("Identificador duplicado.") from None
                if codigo == sqlite3.SQLITE_CONSTRAINT_UNIQUE:
                    if mensaje == "UNIQUE constraint failed: soap_report.session_id, soap_report.version":
                        raise DuplicateSoapReportVersionError(
                            "Versión de informe duplicada."
                        ) from None
                    if mensaje == "UNIQUE constraint failed: soap_report.session_id":
                        raise ApprovedSoapReportExistsError(
                            "Ya existe un informe aprobado para la sesión."
                        ) from None
            raise

    def get_official(
        self, *, tenant_id: str, professional_id: str, session_id: str
    ) -> SoapReportRecord | None:
        """Devuelve el informe aprobado de la sesión dentro del ámbito indicado."""
        sentencia = text(
            "SELECT r.id, r.tenant_id, r.session_id, r.version, r.content, "
            "r.approval, r.created_at "
            "FROM soap_report AS r "
            "JOIN session AS s ON s.tenant_id = r.tenant_id AND s.id = r.session_id "
            "WHERE r.tenant_id = :tenant_id AND s.professional_id = :professional_id "
            "AND r.session_id = :session_id AND r.approval = 'approved'"
        )
        fila = self._connection.execute(
            sentencia,
            {
                "tenant_id": tenant_id,
                "professional_id": professional_id,
                "session_id": session_id,
            },
        ).first()
        if fila is None:
            return None
        return SoapReportRecord(
            id=fila[0],
            tenant_id=fila[1],
            session_id=fila[2],
            version=fila[3],
            content=fila[4],
            approval=fila[5],
            created_at=_como_datetime(fila[6]),
        )

    def list_versions(
        self, *, tenant_id: str, professional_id: str, session_id: str
    ) -> Sequence[SoapReportRecord]:
        """Lista las versiones de la sesión dentro del ámbito por versión ascendente."""
        sentencia = text(
            "SELECT r.id, r.tenant_id, r.session_id, r.version, r.content, "
            "r.approval, r.created_at "
            "FROM soap_report AS r "
            "JOIN session AS s ON s.tenant_id = r.tenant_id AND s.id = r.session_id "
            "WHERE r.tenant_id = :tenant_id AND s.professional_id = :professional_id "
            "AND r.session_id = :session_id ORDER BY r.version ASC"
        )
        filas = self._connection.execute(
            sentencia,
            {
                "tenant_id": tenant_id,
                "professional_id": professional_id,
                "session_id": session_id,
            },
        ).all()
        return tuple(
            SoapReportRecord(
                id=fila[0],
                tenant_id=fila[1],
                session_id=fila[2],
                version=fila[3],
                content=fila[4],
                approval=fila[5],
                created_at=_como_datetime(fila[6]),
            )
            for fila in filas
        )


class SqlAlchemyAuditEventRepository(AuditEventRepository):
    """Eventos de auditoría de solo inserción y lectura con la conexión prestada."""

    def __init__(self, *, connection: Connection) -> None:
        self._connection = connection

    def append(
        self,
        *,
        tenant_id: str,
        professional_id: str,
        session_id: str,
        event_id: str,
        actor: str,
        action: str,
        timestamp: datetime,
    ) -> bool:
        """Inserta solo si la sesión pertenece conjuntamente al tenant y profesional."""
        sentencia = text(
            "INSERT INTO audit_event "
            "(id, tenant_id, session_id, actor, action, timestamp) "
            "SELECT :event_id, tenant_id, id, :actor, :action, :timestamp "
            "FROM session "
            "WHERE tenant_id = :tenant_id AND id = :session_id "
            "AND professional_id = :professional_id RETURNING 1"
        ).bindparams(bindparam("timestamp", type_=DateTime()))
        try:
            resultado = self._connection.execute(
                sentencia,
                {
                    "tenant_id": tenant_id,
                    "professional_id": professional_id,
                    "session_id": session_id,
                    "event_id": event_id,
                    "actor": actor,
                    "action": action,
                    "timestamp": timestamp,
                },
            )
            return resultado.first() is not None
        except IntegrityError as error:
            original = error.orig
            if (
                isinstance(original, sqlite3.IntegrityError)
                and getattr(original, "sqlite_errorcode", None)
                == sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY
                and str(original) == "UNIQUE constraint failed: audit_event.id"
            ):
                raise DuplicateIdentifierError("Identificador duplicado.") from None
            raise

    def list_for_session(
        self, *, tenant_id: str, professional_id: str, session_id: str
    ) -> Sequence[AuditEventRecord]:
        """Lista eventos de la sesión por fecha y ID ascendentes dentro del ámbito."""
        sentencia = text(
            "SELECT a.id, a.tenant_id, a.session_id, a.actor, a.action, a.timestamp "
            "FROM audit_event AS a "
            "JOIN session AS s ON s.tenant_id = a.tenant_id AND s.id = a.session_id "
            "WHERE a.tenant_id = :tenant_id AND s.professional_id = :professional_id "
            "AND a.session_id = :session_id ORDER BY a.timestamp ASC, a.id ASC"
        )
        filas = self._connection.execute(
            sentencia,
            {
                "tenant_id": tenant_id,
                "professional_id": professional_id,
                "session_id": session_id,
            },
        ).all()
        return tuple(
            AuditEventRecord(
                id=fila[0],
                tenant_id=fila[1],
                session_id=fila[2],
                actor=fila[3],
                action=fila[4],
                timestamp=_como_datetime(fila[5]),
            )
            for fila in filas
        )
