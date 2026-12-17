"""Validación de la revisión longitudinal con datos exclusivamente sintéticos."""

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.config import CommandLine

CREADO = "2040-01-01 00:00:00"
FECHA_CITA = "2040-01-02 10:00:00"
NUEVA_FECHA = "2040-01-03 11:00:00"


@pytest.fixture
def conexion(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    """Migra una base temporal independiente y activa sus claves foráneas."""
    repo_root = Path(__file__).resolve().parents[2]
    db = tmp_path / "longitudinal.sqlite"
    CommandLine().main(
        [
            "-c",
            str(repo_root / "alembic.ini"),
            "-x",
            f"db_path={db}",
            "upgrade",
            "0001_longitudinal",
        ]
    )
    conexion = sqlite3.connect(db)
    try:
        conexion.execute("PRAGMA foreign_keys = ON")
        assert conexion.execute("PRAGMA foreign_keys").fetchone() == (1,)
        yield conexion
    finally:
        conexion.close()


@pytest.fixture
def profesionales(conexion: sqlite3.Connection) -> sqlite3.Connection:
    """Prepara dos tenants con un profesional sintético en cada uno."""
    conexion.executemany(
        "INSERT INTO tenant (id, name, created_at) VALUES (?, ?, ?)",
        [
            ("tenant-a", "Tenant A sintético", CREADO), 
            ("tenant-b", "Tenant B sintético", CREADO)
         ],
    )
    conexion.executemany(
        "INSERT INTO professional (id, tenant_id, role, created_at) VALUES (?, ?, ?, ?)",
        [
            ("profesional-a", "tenant-a", "sintético", CREADO),
            ("profesional-b", "tenant-b", "sintético", CREADO),
        ],
    )
    return conexion


@pytest.fixture
def pacientes(profesionales: sqlite3.Connection) -> sqlite3.Connection:
    """Prepara un paciente sintético por tenant."""
    profesionales.executemany(
        "INSERT INTO patient (id, tenant_id, professional_id, created_at) VALUES (?, ?, ?, ?)",
        [
            ("paciente-a", "tenant-a", "profesional-a", CREADO),
            ("paciente-b", "tenant-b", "profesional-b", CREADO),
        ],
    )
    return profesionales


def insertar_sesion(
    conexion: sqlite3.Connection,
    *,
    id_sesion: str = "tenant-a:sesion-1",
    paciente: str = "paciente-a",
    profesional: str = "profesional-a",
    estado: str = "scheduled",
    texto: str | None = None,
) -> None:
    conexion.execute(
        """
        INSERT INTO session
            (id, tenant_id, patient_id, professional_id, scheduled_at,
             occurred_at, status, sanitized_text, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (id_sesion, "tenant-a", paciente, profesional, FECHA_CITA, None, estado, texto, CREADO),
    )


def test_revision_crea_tablas_y_columnas_esperadas(conexion: sqlite3.Connection) -> None:
    tablas = {
        fila[0]
        for fila in conexion.execute(
            "SELECT name FROM sqlite_master WHERE type = ? AND name NOT LIKE ?",
            ("table", "sqlite_%"),
        )
    }
    assert tablas == {"tenant", "professional", "patient", "session", "alembic_version"}
    assert conexion.execute("SELECT version_num FROM alembic_version").fetchall() == [
        ("0001_longitudinal",)
    ]
    columnas = {
        "tenant": {"id", "name", "created_at"},
        "professional": {"id", "tenant_id", "role", "created_at"},
        "patient": {"id", "tenant_id", "professional_id", "created_at"},
        "session": {
            "id",
            "tenant_id",
            "patient_id",
            "professional_id",
            "scheduled_at",
            "occurred_at",
            "status",
            "sanitized_text",
            "created_at",
        },
        "alembic_version": {"version_num"},
    }
    for tabla, esperadas in columnas.items():
        obtenidas = {
            fila[0] for fila in conexion.execute("SELECT name FROM pragma_table_info(?)", (tabla,))
        }
        assert obtenidas == esperadas


def test_alta_de_paciente_no_crea_cita(profesionales: sqlite3.Connection) -> None:
    profesionales.execute(
        "INSERT INTO patient (id, tenant_id, professional_id, created_at) VALUES (?, ?, ?, ?)",
        ("paciente-a", "tenant-a", "profesional-a", CREADO),
    )
    assert profesionales.execute("SELECT id FROM patient").fetchall() == [("paciente-a",)]
    assert profesionales.execute("SELECT count(*) FROM session").fetchone() == (0,)


def test_agendar_sin_texto_ni_fecha_real(pacientes: sqlite3.Connection) -> None:
    insertar_sesion(pacientes)
    assert pacientes.execute(
        "SELECT id, scheduled_at, occurred_at, status, sanitized_text FROM session"
    ).fetchall() == [("tenant-a:sesion-1", FECHA_CITA, None, "scheduled", None)]


def test_reprogramar_conserva_id_y_una_sola_fila(pacientes: sqlite3.Connection) -> None:
    insertar_sesion(pacientes)
    pacientes.execute(
        "UPDATE session SET scheduled_at = ? WHERE id = ?",
        (NUEVA_FECHA, "tenant-a:sesion-1"),
    )
    assert pacientes.execute("SELECT id, scheduled_at FROM session").fetchall() == [
        ("tenant-a:sesion-1", NUEVA_FECHA)
    ]


def test_paciente_rechaza_responsable_de_otro_tenant(profesionales: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError) as error:
        profesionales.execute(
            "INSERT INTO patient (id, tenant_id, professional_id, created_at) VALUES (?, ?, ?, ?)",
            ("paciente-nuevo", "tenant-a", "profesional-b", CREADO),
        )
    assert error.value.sqlite_errorname == "SQLITE_CONSTRAINT_FOREIGNKEY"


@pytest.mark.parametrize(
    ("paciente", "profesional"),
    [
        pytest.param("paciente-b", "profesional-a", id="paciente-de-otro-tenant"),
        pytest.param("paciente-a", "profesional-b", id="profesional-de-otro-tenant"),
    ],
)
def test_sesion_rechaza_relaciones_de_otro_tenant(
    pacientes: sqlite3.Connection, paciente: str, profesional: str
) -> None:
    with pytest.raises(sqlite3.IntegrityError) as error:
        insertar_sesion(pacientes, paciente=paciente, profesional=profesional)
    assert error.value.sqlite_errorname == "SQLITE_CONSTRAINT_FOREIGNKEY"


@pytest.mark.parametrize(
    ("sentencia", "valores"),
    [
        pytest.param(
            "INSERT INTO tenant (id, name, created_at) VALUES (?, ?, ?)",
            ("tenant-a", "Duplicado sintético", CREADO),
            id="tenant",
        ),
        pytest.param(
            "INSERT INTO professional (id, tenant_id, role, created_at) VALUES (?, ?, ?, ?)",
            ("profesional-a", "tenant-b", "sintético", CREADO),
            id="profesional-entre-tenants",
        ),
        pytest.param(
            "INSERT INTO patient (id, tenant_id, professional_id, created_at) VALUES (?, ?, ?, ?)",
            ("paciente-a", "tenant-b", "profesional-b", CREADO),
            id="paciente-entre-tenants",
        ),
        pytest.param(
            """
            INSERT INTO session
                (id, tenant_id, patient_id, professional_id, scheduled_at, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "tenant-a:sesion-1",
                "tenant-a",
                "paciente-a",
                "profesional-a",
                FECHA_CITA,
                "scheduled",
                CREADO,
            ),
            id="sesion",
        ),
    ],
)
def test_rechaza_ids_globales_duplicados(
    pacientes: sqlite3.Connection, sentencia: str, valores: tuple[str, ...]
) -> None:
    insertar_sesion(pacientes)
    with pytest.raises(sqlite3.IntegrityError) as error:
        pacientes.execute(sentencia, valores)
    assert error.value.sqlite_errorname == "SQLITE_CONSTRAINT_PRIMARYKEY"


def test_sesion_rechaza_prefijo_de_otro_tenant(pacientes: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError, match="ck_session_id_formato") as error:
        insertar_sesion(pacientes, id_sesion="tenant-b:sesion-1")
    assert error.value.sqlite_errorname == "SQLITE_CONSTRAINT_CHECK"


@pytest.mark.parametrize(
    ("estado", "texto", "restriccion"),
    [
        pytest.param("completed", None, "ck_session_occurred_at", id="completed-sin-fecha-real"),
        pytest.param(
            "scheduled", "Texto sintético", "ck_session_sanitized_text", id="scheduled-con-texto"
        ),
    ],
)
def test_sesion_rechaza_estado_incoherente(
    pacientes: sqlite3.Connection, estado: str, texto: str | None, restriccion: str
) -> None:
    with pytest.raises(sqlite3.IntegrityError, match=restriccion) as error:
        insertar_sesion(pacientes, estado=estado, texto=texto)
    assert error.value.sqlite_errorname == "SQLITE_CONSTRAINT_CHECK"
