"""Validación de informe SOAP, auditoría inmutable e integridad por tenant."""

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.config import CommandLine

CREADO = "2040-01-01 00:00:00"
FECHA_CITA = "2040-01-02 10:00:00"
FECHA_INFORME = "2040-01-02 12:00:00"

SESION_A_1 = "tenant-a:sesion-1"
SESION_A_2 = "tenant-a:sesion-2"
SESION_B = "tenant-b:sesion-b"


def _migrar(db: Path, *argumentos: str) -> None:
    repo_root = Path(__file__).resolve().parents[2]
    CommandLine().main(
        [
            "-c",
            str(repo_root / "alembic.ini"),
            "-x",
            f"db_path={db}",
            *argumentos,
        ]
    )


@pytest.fixture
def conexion(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    """Migra una base temporal a la revisión 0002 y activa claves foráneas."""
    db = tmp_path / "soap_audit.sqlite"
    _migrar(db, "upgrade", "0002_soap_audit")
    conexion = sqlite3.connect(db)
    try:
        conexion.execute("PRAGMA foreign_keys = ON")
        assert conexion.execute("PRAGMA foreign_keys").fetchone() == (1,)
        yield conexion
    finally:
        conexion.close()


@pytest.fixture
def base_sintetica(conexion: sqlite3.Connection) -> sqlite3.Connection:
    """Prepara dos tenants con profesionales, pacientes y sesiones sintéticas."""
    conexion.executemany(
        "INSERT INTO tenant (id, name, created_at) VALUES (?, ?, ?)",
        [
            ("tenant-a", "Tenant A sintético", CREADO),
            ("tenant-b", "Tenant B sintético", CREADO),
        ],
    )
    conexion.executemany(
        "INSERT INTO professional (id, tenant_id, role, created_at) VALUES (?, ?, ?, ?)",
        [
            ("profesional-a", "tenant-a", "sintético", CREADO),
            ("profesional-b", "tenant-b", "sintético", CREADO),
        ],
    )
    conexion.executemany(
        "INSERT INTO patient (id, tenant_id, professional_id, created_at) VALUES (?, ?, ?, ?)",
        [
            ("paciente-a", "tenant-a", "profesional-a", CREADO),
            ("paciente-b", "tenant-b", "profesional-b", CREADO),
        ],
    )
    conexion.executemany(
        """
        INSERT INTO session
            (id, tenant_id, patient_id, professional_id, scheduled_at,
             occurred_at, status, sanitized_text, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (SESION_A_1, "tenant-a", "paciente-a", "profesional-a",
             FECHA_CITA, None, "scheduled", None, CREADO),
            (SESION_A_2, "tenant-a", "paciente-a", "profesional-a",
             FECHA_CITA, None, "scheduled", None, CREADO),
            (SESION_B, "tenant-b", "paciente-b", "profesional-b",
             FECHA_CITA, None, "scheduled", None, CREADO),
        ],
    )
    return conexion


def insertar_informe(
    conexion: sqlite3.Connection,
    *,
    id_informe: str = "informe-1",
    tenant_id: str = "tenant-a",
    session_id: str = SESION_A_1,
    version: int = 1,
    contenido: str = "Contenido sintético del informe",
    approval: str = "draft",
    created_at: str = FECHA_INFORME,
) -> None:
    conexion.execute(
        """
        INSERT INTO soap_report
            (id, tenant_id, session_id, version, content, approval, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (id_informe, tenant_id, session_id, version, contenido, approval, created_at),
    )


def insertar_evento(
    conexion: sqlite3.Connection,
    *,
    id_evento: str = "evento-1",
    tenant_id: str = "tenant-a",
    session_id: str = SESION_A_1,
    actor: str = "profesional-a",
    action: str = "crear_informe",
    timestamp: str = FECHA_INFORME,
) -> None:
    conexion.execute(
        """
        INSERT INTO audit_event
            (id, tenant_id, session_id, actor, action, timestamp)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (id_evento, tenant_id, session_id, actor, action, timestamp),
    )


def test_revision_crea_tablas_columnas_y_version(conexion: sqlite3.Connection) -> None:
    tablas = {
        fila[0]
        for fila in conexion.execute(
            "SELECT name FROM sqlite_master WHERE type = ? AND name NOT LIKE ?",
            ("table", "sqlite_%"),
        )
    }
    assert tablas == {
        "tenant",
        "professional",
        "patient",
        "session",
        "soap_report",
        "audit_event",
        "alembic_version",
    }
    assert conexion.execute("SELECT version_num FROM alembic_version").fetchall() == [
        ("0002_soap_audit",)
    ]
    columnas = {
        "soap_report": {
            "id",
            "tenant_id",
            "session_id",
            "version",
            "content",
            "approval",
            "created_at",
        },
        "audit_event": {
            "id",
            "tenant_id",
            "session_id",
            "actor",
            "action",
            "timestamp",
        },
    }
    for tabla, esperadas in columnas.items():
        obtenidas = {
            fila[0] for fila in conexion.execute("SELECT name FROM pragma_table_info(?)", (tabla,))
        }
        assert obtenidas == esperadas


def test_alta_valida_informe_y_evento(base_sintetica: sqlite3.Connection) -> None:
    insertar_informe(base_sintetica)
    insertar_evento(base_sintetica)
    assert base_sintetica.execute(
        "SELECT id, version, approval FROM soap_report"
    ).fetchall() == [("informe-1", 1, "draft")]
    assert base_sintetica.execute(
        "SELECT id, actor, action FROM audit_event"
    ).fetchall() == [("evento-1", "profesional-a", "crear_informe")]


@pytest.mark.parametrize(
    ("tenant_id", "session_id"),
    [
        pytest.param("tenant-a", SESION_B, id="sesion-de-otro-tenant"),
        pytest.param("tenant-b", SESION_A_1, id="tenant-incoherente-con-sesion"),
        pytest.param("tenant-a", "tenant-a:inexistente", id="sesion-inexistente"),
    ],
)
def test_informe_rechaza_relacion_de_otro_tenant(
    base_sintetica: sqlite3.Connection, tenant_id: str, session_id: str
) -> None:
    with pytest.raises(sqlite3.IntegrityError) as error:
        insertar_informe(base_sintetica, tenant_id=tenant_id, session_id=session_id)
    assert error.value.sqlite_errorname == "SQLITE_CONSTRAINT_FOREIGNKEY"


@pytest.mark.parametrize(
    ("tenant_id", "session_id"),
    [
        pytest.param("tenant-a", SESION_B, id="sesion-de-otro-tenant"),
        pytest.param("tenant-b", SESION_A_1, id="tenant-incoherente-con-sesion"),
        pytest.param("tenant-a", "tenant-a:inexistente", id="sesion-inexistente"),
    ],
)
def test_evento_rechaza_relacion_de_otro_tenant(
    base_sintetica: sqlite3.Connection, tenant_id: str, session_id: str
) -> None:
    with pytest.raises(sqlite3.IntegrityError) as error:
        insertar_evento(base_sintetica, tenant_id=tenant_id, session_id=session_id)
    assert error.value.sqlite_errorname == "SQLITE_CONSTRAINT_FOREIGNKEY"


def test_informe_rechaza_version_duplicada_y_permite_otra_version(
    base_sintetica: sqlite3.Connection,
) -> None:
    insertar_informe(base_sintetica, version=1)
    with pytest.raises(sqlite3.IntegrityError) as error:
        insertar_informe(base_sintetica, id_informe="informe-2", version=1)
    assert error.value.sqlite_errorname == "SQLITE_CONSTRAINT_UNIQUE"

    insertar_informe(base_sintetica, id_informe="informe-2", version=2)
    assert base_sintetica.execute(
        "SELECT version FROM soap_report ORDER BY version"
    ).fetchall() == [(1,), (2,)]


@pytest.mark.parametrize(
    ("campo", "valor", "restriccion"),
    [
        pytest.param("approval", "published", "ck_soap_report_approval", id="approval"),
        pytest.param("version", 0, "ck_soap_report_version", id="version-cero"),
        pytest.param("version", -1, "ck_soap_report_version", id="version-negativa"),
        pytest.param("contenido", "", "ck_soap_report_content_no_vacio", id="content-vacio"),
        pytest.param("contenido", "   ", "ck_soap_report_content_no_vacio", id="content-espacios"),
        pytest.param("id_informe", "", "ck_soap_report_id_no_vacio", id="id-vacio"),
        pytest.param("id_informe", "   ", "ck_soap_report_id_no_vacio", id="id-espacios"),
    ],
)
def test_informe_rechaza_valores_invalidos(
    base_sintetica: sqlite3.Connection,
    campo: str,
    valor: object,
    restriccion: str,
) -> None:
    with pytest.raises(sqlite3.IntegrityError, match=restriccion) as error:
        insertar_informe(base_sintetica, **{campo: valor})  # type: ignore[arg-type]
    assert error.value.sqlite_errorname == "SQLITE_CONSTRAINT_CHECK"


def test_informe_permite_un_solo_aprobado_por_sesion(
    base_sintetica: sqlite3.Connection,
) -> None:
    insertar_informe(base_sintetica, id_informe="informe-1", version=1, approval="approved")

    with pytest.raises(sqlite3.IntegrityError) as error:
        insertar_informe(
            base_sintetica,
            id_informe="informe-2",
            version=2,
            approval="approved",
        )
    assert error.value.sqlite_errorname == "SQLITE_CONSTRAINT_UNIQUE"

    insertar_informe(base_sintetica, id_informe="informe-2", version=2, approval="draft")
    insertar_informe(
        base_sintetica,
        id_informe="informe-3",
        tenant_id="tenant-b",
        session_id=SESION_B,
        version=1,
        approval="approved",
    )
    assert base_sintetica.execute(
        "SELECT id, tenant_id, session_id, approval FROM soap_report ORDER BY id"
    ).fetchall() == [
        ("informe-1", "tenant-a", SESION_A_1, "approved"),
        ("informe-2", "tenant-a", SESION_A_1, "draft"),
        ("informe-3", "tenant-b", SESION_B, "approved"),
    ]


def test_informe_permite_aprobado_en_sesiones_distintas(
    base_sintetica: sqlite3.Connection,
) -> None:
    insertar_informe(base_sintetica, id_informe="informe-1", approval="approved")
    insertar_informe(
        base_sintetica,
        id_informe="informe-2",
        session_id=SESION_A_2,
        version=1,
        approval="approved",
    )
    assert base_sintetica.execute(
        "SELECT count(*) FROM soap_report WHERE approval = 'approved'"
    ).fetchone() == (2,)


@pytest.mark.parametrize(
    ("campo", "valor", "restriccion"),
    [
        pytest.param("id_evento", "", "ck_audit_event_id_no_vacio", id="id-vacio"),
        pytest.param("id_evento", "   ", "ck_audit_event_id_no_vacio", id="id-espacios"),
        pytest.param("actor", "", "ck_audit_event_actor_no_vacio", id="actor-vacio"),
        pytest.param("actor", "   ", "ck_audit_event_actor_no_vacio", id="actor-espacios"),
        pytest.param("action", "", "ck_audit_event_action_no_vacio", id="action-vacio"),
        pytest.param("action", "   ", "ck_audit_event_action_no_vacio", id="action-espacios"),
    ],
)
def test_evento_rechaza_valores_invalidos(
    base_sintetica: sqlite3.Connection,
    campo: str,
    valor: object,
    restriccion: str,
) -> None:
    with pytest.raises(sqlite3.IntegrityError, match=restriccion) as error:
        insertar_evento(base_sintetica, **{campo: valor})  # type: ignore[arg-type]
    assert error.value.sqlite_errorname == "SQLITE_CONSTRAINT_CHECK"


def test_evento_es_inmutable_ante_update_y_delete(
    base_sintetica: sqlite3.Connection,
) -> None:
    insertar_evento(base_sintetica)

    with pytest.raises(sqlite3.IntegrityError, match="audit_event es inmutable") as error:
        base_sintetica.execute(
            "UPDATE audit_event SET action = ? WHERE id = ?",
            ("otra", "evento-1"),
        )
    assert error.value.sqlite_errorname == "SQLITE_CONSTRAINT_TRIGGER"

    with pytest.raises(sqlite3.IntegrityError, match="audit_event es inmutable") as error:
        base_sintetica.execute("DELETE FROM audit_event WHERE id = ?", ("evento-1",))
    assert error.value.sqlite_errorname == "SQLITE_CONSTRAINT_TRIGGER"

    assert base_sintetica.execute(
        "SELECT id, action FROM audit_event"
    ).fetchall() == [("evento-1", "crear_informe")]

    insertar_evento(base_sintetica, id_evento="evento-2")
    assert base_sintetica.execute("SELECT count(*) FROM audit_event").fetchone() == (2,)


def test_downgrade_es_reversible_y_conserva_datos_0001(tmp_path: Path) -> None:
    db = tmp_path / "downgrade.sqlite"
    _migrar(db, "upgrade", "0002_soap_audit")

    conexion = sqlite3.connect(db)
    try:
        conexion.execute("PRAGMA foreign_keys = ON")
        assert conexion.execute("PRAGMA foreign_keys").fetchone() == (1,)
        conexion.execute(
            "INSERT INTO tenant (id, name, created_at) VALUES (?, ?, ?)",
            ("tenant-a", "Tenant A sintético", CREADO),
        )
        conexion.execute(
            "INSERT INTO professional (id, tenant_id, role, created_at) VALUES (?, ?, ?, ?)",
            ("profesional-a", "tenant-a", "sintético", CREADO),
        )
        conexion.execute(
            "INSERT INTO patient (id, tenant_id, professional_id, created_at) VALUES (?, ?, ?, ?)",
            ("paciente-a", "tenant-a", "profesional-a", CREADO),
        )
        conexion.execute(
            """
            INSERT INTO session
                (id, tenant_id, patient_id, professional_id, scheduled_at,
                 occurred_at, status, sanitized_text, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (SESION_A_1, "tenant-a", "paciente-a", "profesional-a",
             FECHA_CITA, None, "scheduled", None, CREADO),
        )
        conexion.commit()
    finally:
        conexion.close()

    _migrar(db, "downgrade", "0001_longitudinal")

    conexion = sqlite3.connect(db)
    try:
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
        assert conexion.execute("SELECT id FROM session").fetchall() == [(SESION_A_1,)]
        indices = {
            fila[0]
            for fila in conexion.execute(
                "SELECT name FROM sqlite_master WHERE type = ?",
                ("index",),
            )
        }
        assert "uq_session_tenant_id_id" not in indices
        assert "uq_soap_report_session_approved" not in indices
        triggers = conexion.execute(
            "SELECT name FROM sqlite_master WHERE type = ?",
            ("trigger",),
        ).fetchall()
        assert triggers == []
    finally:
        conexion.close()
