"""Puerto para delimitar una operación transaccional."""

from types import TracebackType
from typing import Protocol, Self

from copiloto_clinico_ia.application.ports.repositories import (
    AuditEventRepository,
    PatientRepository,
    ProfessionalRepository,
    SessionRepository,
    SoapReportRepository,
)


class UnitOfWork(Protocol):
    """Delimita una operación y una transacción por contexto.

    Cada instancia se usa para una única operación y no es reentrante. Los
    repositorios comparten la misma transacción y solo están disponibles dentro
    del bloque activo, antes de una confirmación exitosa. No deben guardarse ni
    pasarse fuera del contexto.

    La confirmación es explícita, solo puede solicitarse dentro del bloque y
    se permite una única confirmación exitosa. Tras ella la unidad es terminal
    para operaciones. Si no se confirma con éxito, se revierte al salir, incluso
    sin excepción. Una excepción posterior a la confirmación exitosa no deshace
    los cambios ya confirmados.

    La salida siempre libera los recursos y no oculta excepciones ni fallos.
    """

    @property
    def professionals(self) -> ProfessionalRepository:
        """Devuelve el repositorio de profesionales de la transacción activa."""
        ...

    @property #Convierte el metodo en un atributo de solo lectura
    def patients(self) -> PatientRepository:
        """Devuelve el repositorio de pacientes de la transacción activa."""
        ...

    @property
    def sessions(self) -> SessionRepository:
        """Devuelve el repositorio de sesiones de la transacción activa."""
        ...

    @property
    def soap_reports(self) -> SoapReportRepository:
        """Devuelve el repositorio de informes SOAP de la transacción activa."""
        ...

    @property
    def audit_events(self) -> AuditEventRepository:
        """Devuelve el repositorio de auditoría de la transacción activa."""
        ...

    def __enter__(self) -> Self:
        """Inicia el contexto de la operación."""
        ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Finaliza el contexto sin suprimir excepciones."""
        ...

    def commit(self) -> None:
        """Confirma explícitamente la transacción dentro del bloque activo."""
        ...
