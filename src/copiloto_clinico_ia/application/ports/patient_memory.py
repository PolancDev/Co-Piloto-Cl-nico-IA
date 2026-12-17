from collections.abc import Sequence
from typing import Protocol

from copiloto_clinico_ia.application.dto.patient_memory import PatientMemoryWriteRecord
from copiloto_clinico_ia.domain.value_objects.patient_memory import PatientMemoryScope


class PatientMemoryScopeConflictError(Exception):
    """Colisión de un ID con otro ámbito o procedencia, sin detalles sensibles."""


class PatientMemoryWriter(Protocol):
    """Puerto dedicado de escritura de la memoria vectorial de paciente.

    Valida estructura, ámbito y procedencia. La autorización del profesional,
    tenant, paciente, sesión y del informe SOAP aprobado corresponde al caso de
    uso; este puerto no autentica ni autoriza por sí mismo.
    """

    def upsert_patient_memory(
        self,
        *,
        scope: PatientMemoryScope,
        records: Sequence[PatientMemoryWriteRecord],
    ) -> None:
        """Escribe un lote en `patient_memory` dentro del ámbito y procedencia indicados.

        Construye los metadatos autorizados a partir de `scope` y `chunk_index`.
        Un lote vacío no accede al almacén. Un `record_id` existente solo se
        admite si coincide el mismo ámbito y procedencia; en otro caso lanza
        `PatientMemoryScopeConflictError` sin escribir nada. No captura errores
        del backend ni los convierte en éxito.
        """
        ...
