"""Fixtures de sesiones sintéticas para las pruebas del proyecto.

Todos los datos de este módulo son ficticios y no representan a pacientes reales.
"""

from copy import deepcopy
from typing import Any


_VALID_SESSION: dict[str, Any] = {
    "tenant_id": "TENANT-DEMO",
    "professional_id": "PRO-001",
    "patient_id": "PAC-001",
    "session_id": "SES-001",
    "session_number": 1,
    "session_date": "2026-01-10",
    "source_type": "clinical_notes",
    "text": (
        "La persona refiere dificultad para dormir durante los días previos "
        "a reuniones laborales. Explica que anticipa posibles errores y "
        "dedica varias horas a revisar sus tareas."
    ),
    "expected_topics": [
        "sueño",
        "ansiedad anticipatoria",
        "contexto laboral",
    ],
    "contains_risk_signal": False,
}


def valid_synthetic_session() -> dict[str, Any]:
    """Devuelve una sesión sintética válida."""
    return deepcopy(_VALID_SESSION)


def session_without_text() -> dict[str, Any]:
    """Devuelve una sesión inválida cuyo texto está vacío."""
    session = valid_synthetic_session()
    session["session_id"] = "SES-EMPTY-TEXT"
    session["text"] = ""
    return session


def session_from_another_patient() -> dict[str, Any]:
    """Devuelve una sesión válida perteneciente a otro paciente ficticio."""
    session = valid_synthetic_session()
    session["patient_id"] = "PAC-002"
    session["session_id"] = "SES-004"
    session["session_number"] = 1
    session["session_date"] = "2026-01-12"
    session["text"] = (
        "La persona describe aislamiento progresivo después de un cambio de "
        "domicilio. Mantiene contacto telefónico con familiares y desea "
        "recuperar actividades sociales."
    )
    session["expected_topics"] = [
        "aislamiento",
        "cambio de domicilio",
        "apoyo familiar",
    ]
    return session
