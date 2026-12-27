"""users, corrections and keyword search

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sign_in_attempts",
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sign_in_attempts")),
    )
    op.create_index(
        op.f("ix_sign_in_attempts_created_at"), "sign_in_attempts", ["created_at"], unique=False
    )
    op.create_index(
        op.f("ix_sign_in_attempts_username_created_at"),
        "sign_in_attempts",
        ["username", "created_at"],
        unique=False,
    )
    op.create_table(
        "users",
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "role",
            sa.Enum(
                "viewer",
                "editor",
                name="role",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("username", name=op.f("uq_users_username")),
    )
    op.create_table(
        "user_sessions",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_sha256", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_user_sessions_user_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_sessions")),
        sa.UniqueConstraint("token_sha256", name=op.f("uq_user_sessions_token_sha256")),
    )
    op.create_index(
        op.f("ix_user_sessions_expires_at"), "user_sessions", ["expires_at"], unique=False
    )
    op.create_index(op.f("ix_user_sessions_user_id"), "user_sessions", ["user_id"], unique=False)
    op.create_table(
        "corrections",
        sa.Column("invoice_id", sa.Uuid(), nullable=False),
        sa.Column("line_item_id", sa.Uuid(), nullable=True),
        sa.Column("field", sa.String(length=64), nullable=False),
        sa.Column("previous_value", sa.Text(), nullable=True),
        sa.Column("corrected_value", sa.Text(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("is_current", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["invoice_id"],
            ["invoices.id"],
            name=op.f("fk_corrections_invoice_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["line_item_id"],
            ["line_items.id"],
            name=op.f("fk_corrections_line_item_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_corrections_user_id"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_corrections")),
    )
    op.create_index(
        op.f("ix_corrections_invoice_id_created_at"),
        "corrections",
        ["invoice_id", "created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_corrections_line_item_id"), "corrections", ["line_item_id"], unique=False
    )
    op.create_index(
        "uq_corrections_current",
        "corrections",
        ["invoice_id", "line_item_id", "field"],
        unique=True,
        postgresql_where=sa.text("is_current"),
        postgresql_nulls_not_distinct=True,
    )
    op.add_column(
        "document_pages",
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed(
                "to_tsvector('simple', regexp_replace(left(content, 200000), '[\\W_]+', ' ', 'g'))",
                persisted=True,
            ),
            nullable=False,
        ),
    )
    op.create_index(
        op.f("ix_document_pages_search_vector"),
        "document_pages",
        ["search_vector"],
        unique=False,
        postgresql_using="gin",
    )
    op.add_column("invoice_validations", sa.Column("invoice_date", sa.Date(), nullable=True))
    op.add_column("invoice_validations", sa.Column("total", sa.Numeric(), nullable=True))
    op.execute(
        """
        UPDATE invoice_validations SET invoice_date = invoices.invoice_date, total = invoices.total
        FROM invoices WHERE invoices.id = invoice_validations.invoice_id
        """
    )
    op.create_index(
        op.f("ix_invoice_validations_invoice_date_total"),
        "invoice_validations",
        ["invoice_date", "total"],
        unique=False,
    )
    op.add_column("processing_events", sa.Column("user_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_processing_events_user_id"),
        "processing_events",
        "users",
        ["user_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_processing_events_user_id"), "processing_events", type_="foreignkey"
    )
    op.drop_column("processing_events", "user_id")
    op.drop_index(
        op.f("ix_invoice_validations_invoice_date_total"), table_name="invoice_validations"
    )
    op.drop_column("invoice_validations", "total")
    op.drop_column("invoice_validations", "invoice_date")
    op.drop_index(
        op.f("ix_document_pages_search_vector"), table_name="document_pages", postgresql_using="gin"
    )
    op.drop_column("document_pages", "search_vector")
    op.drop_index(
        "uq_corrections_current",
        table_name="corrections",
        postgresql_where=sa.text("is_current"),
        postgresql_nulls_not_distinct=True,
    )
    op.drop_index(op.f("ix_corrections_line_item_id"), table_name="corrections")
    op.drop_index(op.f("ix_corrections_invoice_id_created_at"), table_name="corrections")
    op.drop_table("corrections")
    op.drop_index(op.f("ix_user_sessions_user_id"), table_name="user_sessions")
    op.drop_index(op.f("ix_user_sessions_expires_at"), table_name="user_sessions")
    op.drop_table("user_sessions")
    op.drop_table("users")
    op.drop_index(op.f("ix_sign_in_attempts_username_created_at"), table_name="sign_in_attempts")
    op.drop_index(op.f("ix_sign_in_attempts_created_at"), table_name="sign_in_attempts")
    op.drop_table("sign_in_attempts")
