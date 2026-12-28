"""accepted findings

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "finding_acceptances",
        sa.Column("invoice_id", sa.Uuid(), nullable=False),
        sa.Column(
            "rule",
            sa.Enum(
                "missing_field",
                "unconfirmed_field",
                "mixed_signs",
                "zero_total",
                "future_date",
                "currency_mismatch",
                "line_total_mismatch",
                "subtotal_mismatch",
                "tax_mismatch",
                "tax_rate_unusual",
                "total_mismatch",
                "duplicate_invoice",
                "duplicate_invoice_number",
                "possible_duplicate",
                "cross_document_mismatch",
                "uncertain_match",
                name="rule",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("field", sa.String(length=64), nullable=True),
        sa.Column("line_item", sa.Integer(), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("expected_value", sa.Text(), nullable=True),
        sa.Column("actual_value", sa.Text(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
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
            name=op.f("fk_finding_acceptances_invoice_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_finding_acceptances_user_id"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finding_acceptances")),
    )
    op.create_index(
        op.f("ix_finding_acceptances_invoice_id"),
        "finding_acceptances",
        ["invoice_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_finding_acceptances_invoice_id"), table_name="finding_acceptances")
    op.drop_table("finding_acceptances")
