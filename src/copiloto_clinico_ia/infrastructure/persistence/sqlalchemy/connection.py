"""Fábrica de motores SQLite locales con claves foráneas obligatorias."""

from pathlib import Path
from sqlite3 import Connection as SQLiteConnection

from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL, Engine
from sqlalchemy.pool import ConnectionPoolEntry


def create_sqlite_engine(*, db_path: Path, allow_create: bool = False) -> Engine:
    """Valida la ruta y prepara un motor; quien lo recibe debe liberarlo."""
    if db_path.is_symlink() and not db_path.exists():
        raise ValueError("La ruta de la base de datos es un enlace sin destino.")
    ruta = db_path.resolve()
    if ruta.suffix.lower() not in {".db", ".sqlite", ".sqlite3"}:
        raise ValueError("La base de datos debe terminar en .db, .sqlite o .sqlite3.")
    if not ruta.parent.is_dir():
        raise ValueError("El directorio padre de la base de datos debe existir.")
    if ruta.exists() and not ruta.is_file():
        raise ValueError("El destino de la base de datos debe ser un archivo regular.")
    if not allow_create and not ruta.is_file():
        raise FileNotFoundError(f"No existe la base de datos SQLite: {ruta}")

    if allow_create:
        url = URL.create("sqlite", database=str(ruta))
    else:
        url = URL.create(
            "sqlite", database=ruta.as_uri(), query={"mode": "rw", "uri": "true"}
        )
    motor = create_engine(url, connect_args={"autocommit": False})

    @event.listens_for(motor, "connect")
    def activar_claves_foraneas(
        conexion: SQLiteConnection, registro: ConnectionPoolEntry
    ) -> None:
        autocommit_anterior = conexion.autocommit
        try:
            conexion.autocommit = True
            cursor = conexion.cursor()
            try:
                cursor.execute("PRAGMA foreign_keys = ON")
                cursor.execute("PRAGMA foreign_keys")
                if cursor.fetchone() != (1,):
                    raise RuntimeError("No se pudieron activar las claves foráneas en SQLite.")
            finally:
                cursor.close()
        finally:
            conexion.autocommit = autocommit_anterior

    return motor
