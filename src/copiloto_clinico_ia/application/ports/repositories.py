"""Puertos para profesionales, pacientes, citas, informes SOAP y auditoría del MVP.

Los casos de uso obtienen los IDs de tenant y actor de un contexto autenticado
y autorizado, nunca del payload ni del prefijo de un ID. Este puerto no
autentica: todas las operaciones se restringen conjuntamente por tenant y
profesional, además de los demás identificadores aplicables.

Los IDs y las fechas se validan fuera del puerto. El formato de ``session_id``
es ``<tenant_id>:<identificador_opaco>``; su prefijo no acredita autorización.
Las operaciones no realizan un commit implícito.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

SoapApproval = Literal["draft", "approved", "rejected", "superseded"]


@dataclass(frozen=True)
class SoapReportRecord:
    """Instantánea de solo lectura de un informe SOAP persistido."""

    id: str
    tenant_id: str
    session_id: str
    version: int
    content: str
    approval: SoapApproval
    created_at: datetime


@dataclass(frozen=True)
class AuditEventRecord:
    """Instantánea de solo lectura de un evento de auditoría persistido."""

    id: str
    tenant_id: str
    session_id: str
    actor: str
    action: str
    timestamp: datetime


class DuplicateIdentifierError(Exception):
    """Identificador duplicado, sin detalles sensibles de tenant ni propietario."""


class DuplicateSoapReportVersionError(Exception):
    """Ya existe esa versión de informe SOAP para la sesión, sin detalles sensibles."""


class ApprovedSoapReportExistsError(Exception):
    """La sesión ya tiene un informe SOAP aprobado, sin detalles sensibles."""


class ProfessionalRepository(Protocol):
    """Puerto de consulta de pertenencia de profesionales."""

    def exists(self, *, tenant_id: str, professional_id: str) -> bool:
        """Indica si el profesional pertenece al tenant."""
        ...


class PatientRepository(Protocol):
    """Puerto de alta y consulta de asignación de pacientes."""

    def add(
        self,
        *,
        tenant_id: str,
        professional_id: str,
        patient_id: str,
        created_at: datetime,
    ) -> bool:
        """Crea al paciente a cargo del profesional actor y devuelve ``True``.

        Devuelve ``False`` si el profesional no pertenece al tenant. Si un
        intento de inserción permitido encuentra un ID duplicado, lanza
        ``DuplicateIdentifierError`` sin sobrescribir ni exponer tenant o
        propietario; la respuesta externa se decidirá posteriormente. Los
        fallos técnicos no se convierten en ``False``.
        """
        ...

    def is_assigned(
        self, *, tenant_id: str, professional_id: str, patient_id: str
    ) -> bool:
        """Indica si el paciente pertenece al tenant y está a cargo del profesional.

        Devuelve ``False`` indistintamente si el paciente no existe o no coincide.
        """
        ...


class SessionRepository(Protocol):
    """Puerto para agendar y reprogramar citas."""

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
        """Crea una sesión ``scheduled`` con fecha real y texto nulos.

        Devuelve ``True`` si se crea; ``False`` si no existe el paciente para
        ese tenant y profesional responsable. La asignación debe comprobarse
        atómicamente al escribir, no solo mediante una lectura previa.

        Si un intento de inserción permitido encuentra un ID duplicado, lanza
        ``DuplicateIdentifierError`` sin sobrescribir ni exponer tenant o
        propietario; la respuesta externa se decidirá posteriormente. Los
        fallos técnicos no se convierten en ``False``.
        """
        ...

    def reschedule(
        self,
        *,
        tenant_id: str,
        professional_id: str,
        session_id: str,
        scheduled_at: datetime,
    ) -> bool:
        """Reprograma una cita del tenant asignada al profesional si sigue ``scheduled``.

        Condiciona la actualización atómicamente y modifica solo ``scheduled_at``.
        Devuelve ``True`` si cumple las condiciones, incluso si la fecha es la
        misma; ``False`` ante cualquier falta de coincidencia, sin distinguir
        la causa. Los fallos técnicos no se convierten en ``False``.
        """
        ...


class SoapReportRepository(Protocol):
    """Puerto de alta y consulta de informes SOAP asociados a sesiones."""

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
        """Crea un informe SOAP solo si la sesión pertenece conjuntamente al ámbito.

        Devuelve ``True`` si inserta; ``False`` si la sesión no existe o queda
        fuera del tenant y profesional indicados, sin insertar ni revelar
        duplicados en ese caso. La comprobación de ámbito es atómica con la
        escritura.

        Con ámbito válido, lanza ``DuplicateIdentifierError`` si ``report_id``
        está duplicado, ``DuplicateSoapReportVersionError`` si ya existe esa
        versión para la sesión y ``ApprovedSoapReportExistsError`` si ya hay un
        informe ``approved`` en la sesión. Otras restricciones se propagan sin
        traducir. No realiza commit ni cierra la conexión.
        """
        ...

    def get_official(
        self, *, tenant_id: str, professional_id: str, session_id: str
    ) -> SoapReportRecord | None:
        """Devuelve el informe ``approved`` de la sesión dentro del ámbito.

        Devuelve ``None`` si no existe un informe aprobado o si la sesión queda
        fuera del tenant y profesional indicados.
        """
        ...

    def list_versions(
        self, *, tenant_id: str, professional_id: str, session_id: str
    ) -> Sequence[SoapReportRecord]:
        """Devuelve las versiones de la sesión dentro del ámbito por ``version`` ascendente.

        Sin coincidencias devuelve una secuencia vacía.
        """
        ...


class AuditEventRepository(Protocol):
    """Puerto de inserción y lectura de eventos de auditoría inmutables."""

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
        """Añade un evento solo si la sesión pertenece conjuntamente al ámbito.

        Devuelve ``True`` si inserta; ``False`` si la sesión no existe o queda
        fuera del tenant y profesional indicados, sin insertar ni revelar
        duplicados en ese caso. La comprobación de ámbito es atómica con la
        escritura.

        Con ámbito válido, lanza ``DuplicateIdentifierError`` si ``event_id``
        está duplicado. Otras restricciones se propagan sin traducir. No realiza
        commit ni cierra la conexión.
        """
        ...

    def list_for_session(
        self, *, tenant_id: str, professional_id: str, session_id: str
    ) -> Sequence[AuditEventRecord]:
        """Devuelve los eventos de la sesión dentro del ámbito.

        El orden es por ``timestamp`` ascendente con ``id`` ascendente como
        desempate determinista. Sin coincidencias devuelve una secuencia vacía.
        """
        ...
