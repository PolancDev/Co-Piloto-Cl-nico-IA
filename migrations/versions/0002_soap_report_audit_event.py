"""Informes SOAP, auditoría inmutable e integridad compuesta por tenant.

Revision ID: 0002_soap_audit
Revises: 0001_longitudinal
"""

import sqlalchemy as sa
from alembic import op

revision = "0002_soap_audit"
down_revision = "0001_longitudinal"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Crea informe SOAP, auditoría y sus restricciones sin generar datos."""
    op.create_index(
        "uq_session_tenant_id_id",
        "session",
        ["tenant_id", "id"],
        unique=True,
    )

    op.create_table(
        "soap_report",
        sa.Column("id", sa.String(), primary_key=True, nullable=False),
        sa.Column("tenant_id", sa.String(), nullable=False),
        sa.Column("session_id", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("approval", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "session_id"],
            ["session.tenant_id", "session.id"],
        ),
        sa.UniqueConstraint(
            "session_id",
            "version",
            name="uq_soap_report_session_version",
        ),
        sa.CheckConstraint(
            "length(trim(id)) > 0",
            name="ck_soap_report_id_no_vacio",
        ),
        sa.CheckConstraint(
            "version >= 1",
            name="ck_soap_report_version",
        ),
        sa.CheckConstraint(
            "length(trim(content)) > 0",
            name="ck_soap_report_content_no_vacio",
        ),
        sa.CheckConstraint(
            "approval IN ('draft', 'approved', 'rejected', 'superseded')",
            name="ck_soap_report_approval",
        ),
    )

    op.create_index(
        "ix_soap_report_tenant_session",
        "soap_report",
        ["tenant_id", "session_id"],
    )
    op.create_index(
        "uq_soap_report_session_approved",
        "soap_report",
        ["session_id"],
        unique=True,
        sqlite_where=sa.text("approval = 'approved'"),
    )

    op.create_table(
        "audit_event",
        sa.Column("id", sa.String(), primary_key=True, nullable=False),
        sa.Column("tenant_id", sa.String(), nullable=False),
        sa.Column("session_id", sa.String(), nullable=False),
        sa.Column("actor", sa.String(), nullable=False),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("timestamp", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "session_id"],
            ["session.tenant_id", "session.id"],
        ),
        sa.CheckConstraint(
            "length(trim(id)) > 0",
            name="ck_audit_event_id_no_vacio",
        ),
        sa.CheckConstraint(
            "length(trim(actor)) > 0",
            name="ck_audit_event_actor_no_vacio",
        ),
        sa.CheckConstraint(
            "length(trim(action)) > 0",
            name="ck_audit_event_action_no_vacio",
        ),
    )

    op.create_index(
        "ix_audit_event_tenant_session_timestamp",
        "audit_event",
        ["tenant_id", "session_id", "timestamp"],
    )

    op.execute(
        """
        CREATE TRIGGER trg_audit_event_no_update
        BEFORE UPDATE ON audit_event
        BEGIN
            SELECT RAISE(ABORT, 'audit_event es inmutable');
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_audit_event_no_delete
        BEFORE DELETE ON audit_event
        BEGIN
            SELECT RAISE(ABORT, 'audit_event es inmutable');
        END
        """
    )


def downgrade() -> None:
    """Elimina triggers, tablas nuevas e índice auxiliar de forma reversible."""
    op.execute("DROP TRIGGER IF EXISTS trg_audit_event_no_delete")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_event_no_update")
    op.drop_table("audit_event")
    op.drop_table("soap_report")
    op.drop_index("uq_session_tenant_id_id", table_name="session")
