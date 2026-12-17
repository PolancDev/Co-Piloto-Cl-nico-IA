"""Esquema longitudinal inicial de cuatro tablas.

Revision ID: 0001_longitudinal
Revises:
"""

import sqlalchemy as sa
from alembic import op

revision = "0001_longitudinal"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Crea las tablas en orden de dependencia, sin generar datos ni valores."""
    op.create_table(
        "tenant",
        sa.Column("id", sa.String(), primary_key=True, nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "length(trim(id)) > 0 AND instr(id, char(58)) = 0",
            name="ck_tenant_id_formato",
        ),
    )

    op.create_table(
        "professional",
        sa.Column("id", sa.String(), primary_key=True, nullable=False),
        sa.Column("tenant_id", sa.String(), nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.UniqueConstraint("tenant_id", "id", name="uq_professional_tenant_id_id"),
    )

    op.create_table(
        "patient",
        sa.Column("id", sa.String(), primary_key=True, nullable=False),
        sa.Column("tenant_id", sa.String(), nullable=False),
        sa.Column("professional_id", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "professional_id"],
            ["professional.tenant_id", "professional.id"],
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_patient_tenant_id_id"),
    )

    op.create_table(
        "session",
        sa.Column("id", sa.String(), primary_key=True, nullable=False),
        sa.Column("tenant_id", sa.String(), nullable=False),
        sa.Column("patient_id", sa.String(), nullable=False),
        sa.Column("professional_id", sa.String(), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("sanitized_text", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "professional_id"],
            ["professional.tenant_id", "professional.id"],
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "patient_id"],
            ["patient.tenant_id", "patient.id"],
        ),
        sa.CheckConstraint(
            "substr(id, 1, length(tenant_id)) = tenant_id "
            "AND instr(id, char(58)) = length(tenant_id) + 1 "
            "AND length(trim(substr(id, length(tenant_id) + 2))) > 0 "
            "AND instr(substr(id, length(tenant_id) + 2), char(58)) = 0",
            name="ck_session_id_formato",
        ),
        sa.CheckConstraint(
            "status IN ('scheduled', 'completed', 'cancelled')",
            name="ck_session_status",
        ),
        sa.CheckConstraint(
            "(status = 'completed' AND occurred_at IS NOT NULL) "
            "OR (status <> 'completed' AND occurred_at IS NULL)",
            name="ck_session_occurred_at",
        ),
        sa.CheckConstraint(
            "status = 'completed' OR sanitized_text IS NULL",
            name="ck_session_sanitized_text",
        ),
    )


def downgrade() -> None:
    """Elimina las tablas en orden inverso; esta operación destruye sus datos."""
    op.drop_table("session")
    op.drop_table("patient")
    op.drop_table("professional")
    op.drop_table("tenant")
