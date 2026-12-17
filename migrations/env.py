"""Configuración explícita de migraciones para SQLite local."""

from pathlib import Path

from alembic import context

from copiloto_clinico_ia.infrastructure.persistence.sqlalchemy.connection import (
    create_sqlite_engine,
)


def ruta_base_datos() -> Path:
    """Exige una ruta indicada mediante -x db_path."""
    valor = context.get_x_argument(as_dictionary=True).get("db_path")
    if valor is None or not valor.strip():
        raise ValueError("Indique una ruta SQLite con -x db_path=<ruta>.")
    return Path(valor)


def ejecutar_migraciones() -> None:
    """Ejecuta migraciones únicamente con una conexión SQLite explícita."""
    if context.is_offline_mode():
        raise ValueError("El modo --sql no está disponible; use una conexión SQLite local.")

    motor = create_sqlite_engine(db_path=ruta_base_datos(), allow_create=True)

    try:
        with motor.connect() as conexion:
            context.configure(connection=conexion, transactional_ddl=True)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        motor.dispose()


ejecutar_migraciones()
