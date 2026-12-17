"""Pruebas de contrato y PII sobre el dataset sintético versionado."""

from __future__ import annotations

import importlib.util
import json
import re
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any

RAIZ = Path(__file__).resolve().parents[2]
DATASET = RAIZ / "data" / "synthetic" / "dataset.example.jsonl"
GOLDEN = RAIZ / "data" / "evaluation" / "golden_dataset.example.jsonl"
MANIFIESTO = RAIZ / "data" / "synthetic" / "manifest.json"
FIXTURES = RAIZ / "tests" / "fixtures" / "synthetic_sessions.py"

CLAVES_CANONICAS = {
    "tenant_id",
    "professional_id",
    "patient_id",
    "session_id",
    "session_number",
    "session_date",
    "source_type",
    "text",
    "expected_topics",
    "contains_risk_signal",
}
CLAVES_OBSOLETAS = {"notes", "expected_risk_flag"}

PATRONES_PII: dict[str, re.Pattern[str]] = {
    "correo": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "telefono": re.compile(r"(?<!\w)(?:\+34[\s.-]?)?[6789](?:[\s.-]?\d){8}(?!\w)"),
    "dni": re.compile(r"(?<![A-Za-z0-9])\d{8}[\s-]?[A-Za-z](?![A-Za-z0-9])"),
    "nie": re.compile(r"(?<![A-Za-z0-9])[XYZxyz][\s-]?\d{7}[\s-]?[A-Za-z](?![A-Za-z0-9])"),
}


def _leer_jsonl(ruta: Path) -> list[dict[str, Any]]:
    lineas = ruta.read_text(encoding="utf-8").splitlines()
    return [json.loads(linea) for linea in lineas if linea.strip()]


def _cargar_fixtures() -> ModuleType:
    spec = importlib.util.spec_from_file_location("synthetic_sessions_fixture", FIXTURES)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _sesiones() -> list[dict[str, Any]]:
    return _leer_jsonl(DATASET)


def _casos_golden() -> list[dict[str, Any]]:
    return _leer_jsonl(GOLDEN)


def test_dataset_tiene_al_menos_seis_sesiones_con_contrato_canonico() -> None:
    sesiones = _sesiones()
    assert len(sesiones) >= 6
    for sesion in sesiones:
        assert set(sesion) == CLAVES_CANONICAS
        assert isinstance(sesion["tenant_id"], str) and sesion["tenant_id"].strip()
        assert isinstance(sesion["professional_id"], str) and sesion["professional_id"].strip()
        assert isinstance(sesion["patient_id"], str) and sesion["patient_id"].strip()
        assert isinstance(sesion["session_id"], str) and sesion["session_id"].strip()
        assert type(sesion["session_number"]) is int and sesion["session_number"] >= 1
        assert isinstance(sesion["session_date"], str) and sesion["session_date"].strip()
        assert isinstance(sesion["source_type"], str) and sesion["source_type"].strip()
        assert isinstance(sesion["text"], str) and sesion["text"].strip()
        topics = sesion["expected_topics"]
        assert isinstance(topics, list) and topics
        assert all(isinstance(topic, str) and topic.strip() for topic in topics)
        assert isinstance(sesion["contains_risk_signal"], bool)


def test_dataset_no_contiene_claves_obsoletas() -> None:
    for sesion in _sesiones():
        assert CLAVES_OBSOLETAS.isdisjoint(sesion)


def test_dataset_tiene_session_id_unico_y_con_formato_canonico() -> None:
    sesiones = _sesiones()
    ids = [sesion["session_id"] for sesion in sesiones]
    assert len(ids) == len(set(ids))
    for sesion in sesiones:
        prefijo, separador, opaco = sesion["session_id"].partition(":")
        assert separador == ":"
        assert prefijo == sesion["tenant_id"]
        assert opaco.strip()
        assert ":" not in opaco


def test_dataset_tiene_fechas_iso_validas() -> None:
    for sesion in _sesiones():
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", sesion["session_date"])
        date.fromisoformat(sesion["session_date"])


def test_dataset_numeracion_de_sesiones_por_paciente_es_continua_sin_duplicados() -> None:
    por_paciente: dict[str, list[int]] = {}
    for sesion in _sesiones():
        por_paciente.setdefault(sesion["patient_id"], []).append(sesion["session_number"])
    for numeros in por_paciente.values():
        assert len(numeros) == len(set(numeros))
        assert sorted(numeros) == list(range(1, len(numeros) + 1))


def test_dataset_no_contiene_pii_en_textos_ni_topics() -> None:
    for sesion in _sesiones():
        muestras = [sesion["text"], *sesion["expected_topics"]]
        for muestra in muestras:
            for nombre, patron in PATRONES_PII.items():
                assert not patron.search(muestra), f"Posible {nombre} en: {muestra!r}"


def test_golden_referencia_sesiones_existentes_del_mismo_paciente() -> None:
    sesiones = _sesiones()
    sesiones_por_id = {sesion["session_id"]: sesion for sesion in sesiones}
    pacientes = {sesion["patient_id"] for sesion in sesiones}

    casos = _casos_golden()
    ids_casos = [caso["case_id"] for caso in casos]
    assert len(ids_casos) == len(set(ids_casos))
    for caso in casos:
        assert caso["patient_id"] in pacientes
        assert isinstance(caso["expected_session_ids"], list) and caso["expected_session_ids"]
        for session_id in caso["expected_session_ids"]:
            assert session_id in sesiones_por_id
            assert sesiones_por_id[session_id]["patient_id"] == caso["patient_id"]


def test_fixtures_usan_identificadores_y_textos_del_dataset() -> None:
    fixtures = _cargar_fixtures()
    sesiones = _sesiones()
    tenants = {sesion["tenant_id"] for sesion in sesiones}
    profesionales = {sesion["professional_id"] for sesion in sesiones}
    pacientes = {sesion["patient_id"] for sesion in sesiones}
    sesiones_por_id = {sesion["session_id"]: sesion for sesion in sesiones}

    for sesion in (
        fixtures.valid_synthetic_session(),
        fixtures.session_from_another_patient(),
    ):
        assert set(sesion) == CLAVES_CANONICAS
        assert sesion["tenant_id"] in tenants
        assert sesion["professional_id"] in profesionales
        assert sesion["patient_id"] in pacientes
        assert sesion["session_id"] in sesiones_por_id
        assert sesiones_por_id[sesion["session_id"]]["patient_id"] == sesion["patient_id"]
        assert sesion == sesiones_por_id[sesion["session_id"]]


def test_fixture_sin_texto_conserva_session_id_del_dataset() -> None:
    fixtures = _cargar_fixtures()
    sesiones_por_id = {sesion["session_id"] for sesion in _sesiones()}
    sesion = fixtures.session_without_text()
    assert sesion["text"] == ""
    assert sesion["session_id"] in sesiones_por_id


def test_manifiesto_del_dataset_es_valido() -> None:
    assert MANIFIESTO.is_file()
    manifiesto = json.loads(MANIFIESTO.read_text(encoding="utf-8"))
    assert isinstance(manifiesto["dataset_version"], str)
    assert manifiesto["dataset_version"].strip()
    assert isinstance(manifiesto["change_note"], str)
    assert manifiesto["change_note"].strip()
    assert manifiesto["synthetic"] is True
    archivos = manifiesto["files"]
    assert isinstance(archivos, list) and archivos
    for archivo in archivos:
        assert isinstance(archivo, str) and archivo.strip()
        assert (MANIFIESTO.parent / archivo).is_file()
