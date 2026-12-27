"""validation tables

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


_JOB_TYPE = op.f("ck_processing_jobs_job_type")


def upgrade() -> None:
    op.create_table(
        "invoice_validations",
        sa.Column("invoice_id", sa.Uuid(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "valid",
                "needs_review",
                "invalid",
                name="status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            server_default="needs_review",
            nullable=False,
        ),
        sa.Column("checks", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("number_key", sa.String(length=128), nullable=True),
        sa.Column("supplier_key", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["invoice_id"],
            ["invoices.id"],
            name=op.f("fk_invoice_validations_invoice_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("invoice_id", name=op.f("pk_invoice_validations")),
    )
    op.create_index(
        op.f("ix_invoice_validations_created_at"),
        "invoice_validations",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_invoice_validations_number_key"),
        "invoice_validations",
        ["number_key"],
        unique=False,
    )
    op.create_index(
        op.f("ix_invoice_validations_status"), "invoice_validations", ["status"], unique=False
    )
    op.create_table(
        "verifications",
        sa.Column(
            "kind",
            sa.Enum(
                "document_to_document",
                "document_to_spreadsheet",
                "spreadsheet_to_spreadsheet",
                name="kind",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("invoice_a_id", sa.Uuid(), nullable=False),
        sa.Column("invoice_b_id", sa.Uuid(), nullable=False),
        sa.Column(
            "match_status",
            sa.Enum(
                "matched",
                "possible",
                name="match_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("match_criteria", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("comparisons", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("requires_review", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.CheckConstraint(
            "invoice_a_id <> invoice_b_id", name=op.f("ck_verifications_different_invoices")
        ),
        sa.ForeignKeyConstraint(
            ["invoice_a_id"],
            ["invoices.id"],
            name=op.f("fk_verifications_invoice_a_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["invoice_b_id"],
            ["invoices.id"],
            name=op.f("fk_verifications_invoice_b_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_verifications")),
        sa.UniqueConstraint(
            "invoice_a_id", "invoice_b_id", name=op.f("uq_verifications_invoice_a_id_invoice_b_id")
        ),
    )
    op.create_index(
        op.f("ix_verifications_created_at"), "verifications", ["created_at"], unique=False
    )
    op.create_index(
        op.f("ix_verifications_invoice_b_id"), "verifications", ["invoice_b_id"], unique=False
    )
    op.create_table(
        "validation_findings",
        sa.Column("invoice_id", sa.Uuid(), nullable=False),
        sa.Column("verification_id", sa.Uuid(), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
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
        sa.Column(
            "severity",
            sa.Enum(
                "info",
                "warning",
                "error",
                name="severity",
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
        sa.Column("source_references", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("requires_review", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["invoice_id"],
            ["invoice_validations.invoice_id"],
            name=op.f("fk_validation_findings_invoice_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["verification_id"],
            ["verifications.id"],
            name=op.f("fk_validation_findings_verification_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_validation_findings")),
    )
    op.create_index(
        op.f("ix_validation_findings_invoice_id"),
        "validation_findings",
        ["invoice_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_validation_findings_rule"), "validation_findings", ["rule"], unique=False
    )
    op.create_index(
        op.f("ix_validation_findings_verification_id"),
        "validation_findings",
        ["verification_id"],
        unique=False,
    )
    op.drop_index(op.f("ix_invoices_invoice_date"), table_name="invoices")
    op.create_index(
        op.f("ix_invoices_invoice_date_total"), "invoices", ["invoice_date", "total"], unique=False
    )
    op.drop_constraint(_JOB_TYPE, "processing_jobs", type_="check")
    op.create_check_constraint(
        _JOB_TYPE,
        "processing_jobs",
        "job_type IN ('text_extraction', 'invoice_extraction', 'validation')",
    )
    # Check the invoices that are already stored. The scheduler sends waiting jobs to the worker.
    op.execute(
        """
        WITH waiting AS (
            UPDATE documents SET status = 'queued'
            FROM extractions
            WHERE extractions.document_id = documents.id AND extractions.is_current
              AND documents.status IN ('completed', 'needs_review')
            RETURNING documents.id
        )
        INSERT INTO processing_jobs (document_id, job_type) SELECT id, 'validation' FROM waiting
        """
    )


def downgrade() -> None:
    # A document that was still waiting for its checks goes back to a person.
    op.execute(
        """
        UPDATE documents SET status = 'needs_review'
        FROM processing_jobs
        WHERE processing_jobs.document_id = documents.id
          AND processing_jobs.job_type = 'validation'
          AND documents.status IN ('queued', 'processing')
          AND processing_jobs.status IN ('queued', 'running')
        """
    )
    op.execute("DELETE FROM processing_jobs WHERE job_type = 'validation'")
    op.drop_constraint(_JOB_TYPE, "processing_jobs", type_="check")
    op.create_check_constraint(
        _JOB_TYPE, "processing_jobs", "job_type IN ('text_extraction', 'invoice_extraction')"
    )
    op.drop_index(op.f("ix_invoices_invoice_date_total"), table_name="invoices")
    op.create_index(op.f("ix_invoices_invoice_date"), "invoices", ["invoice_date"], unique=False)
    op.drop_index(op.f("ix_validation_findings_verification_id"), table_name="validation_findings")
    op.drop_index(op.f("ix_validation_findings_rule"), table_name="validation_findings")
    op.drop_index(op.f("ix_validation_findings_invoice_id"), table_name="validation_findings")
    op.drop_table("validation_findings")
    op.drop_index(op.f("ix_verifications_invoice_b_id"), table_name="verifications")
    op.drop_index(op.f("ix_verifications_created_at"), table_name="verifications")
    op.drop_table("verifications")
    op.drop_index(op.f("ix_invoice_validations_status"), table_name="invoice_validations")
    op.drop_index(op.f("ix_invoice_validations_number_key"), table_name="invoice_validations")
    op.drop_index(op.f("ix_invoice_validations_created_at"), table_name="invoice_validations")
    op.drop_table("invoice_validations")
