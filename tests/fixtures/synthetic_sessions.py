"""Sesiones sintéticas para las pruebas del proyecto.

Todos los datos de este módulo son ficticios y no representan a pacientes reales.
"""

from copy import deepcopy
from typing import Any

_VALID_SESSION: dict[str, Any] = {
    "tenant_id": "TEN-DEMO-01",
    "professional_id": "PRO-DEMO-01",
    "patient_id": "PAC-001",
    "session_id": "TEN-DEMO-01:SES-PAC001-001",
    "session_number": 1,
    "session_date": "2026-01-10",
    "source_type": "clinical_notes",
    "text": (
        "La persona refiere dificultad para dormir durante los días previos a reuniones "
        "laborales. Explica que anticipa posibles errores y dedica varias horas a revisar "
        "sus tareas. Señala que esta preocupación está afectando a su descanso."
    ),
    "expected_topics": [
        "sueño",
        "ansiedad anticipatoria",
        "contexto laboral",
        "revisión reiterada",
    ],
    "contains_risk_signal": False,
}


def valid_synthetic_session() -> dict[str, Any]:
    """Devuelve una sesión sintética válida."""
    return deepcopy(_VALID_SESSION)


def session_without_text() -> dict[str, Any]:
    """Devuelve una sesión inválida cuyo texto está vacío."""
    session = valid_synthetic_session()
    session["text"] = ""
    return session


def session_from_another_patient() -> dict[str, Any]:
    """Devuelve una sesión válida perteneciente a otro paciente ficticio."""
    session = valid_synthetic_session()
    session["patient_id"] = "PAC-002"
    session["session_id"] = "TEN-DEMO-01:SES-PAC002-001"
    session["session_number"] = 1
    session["session_date"] = "2026-01-12"
    session["text"] = (
        "La persona describe aislamiento progresivo después de un cambio de domicilio. "
        "Señala que todavía mantiene contacto telefónico con familiares y que desea "
        "recuperar algunas actividades sociales que realizaba anteriormente."
    )
    session["expected_topics"] = [
        "aislamiento",
        "cambio de domicilio",
        "apoyo familiar",
        "actividades sociales",
    ]
    return session
