"""semantic search

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import HALFVEC

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


_JOB_TYPE = op.f("ck_processing_jobs_job_type")


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "page_passages",
        sa.Column("page_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("start_offset", sa.Integer(), nullable=False),
        sa.Column("end_offset", sa.Integer(), nullable=False),
        sa.Column("embedding", HALFVEC(384), nullable=False),
        sa.CheckConstraint(
            "start_offset >= 0 AND end_offset > start_offset",
            name=op.f("ck_page_passages_offsets"),
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_page_passages_document_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["page_id"],
            ["document_pages.id"],
            name=op.f("fk_page_passages_page_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("page_id", "position", name=op.f("pk_page_passages")),
    )
    op.create_index(
        op.f("ix_page_passages_document_id"), "page_passages", ["document_id"], unique=False
    )
    # Empty for the pages that are already stored, so the scheduler has them indexed too.
    op.add_column(
        "document_pages", sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_index(
        "ix_document_pages_not_indexed",
        "document_pages",
        ["document_id"],
        unique=False,
        postgresql_where=sa.text("indexed_at IS NULL"),
    )
    op.drop_constraint(_JOB_TYPE, "processing_jobs", type_="check")
    op.create_check_constraint(
        _JOB_TYPE,
        "processing_jobs",
        "job_type IN ('text_extraction', 'invoice_extraction', 'validation', 'search_indexing')",
    )


def downgrade() -> None:
    op.execute("DELETE FROM processing_jobs WHERE job_type = 'search_indexing'")
    op.drop_constraint(_JOB_TYPE, "processing_jobs", type_="check")
    op.create_check_constraint(
        _JOB_TYPE,
        "processing_jobs",
        "job_type IN ('text_extraction', 'invoice_extraction', 'validation')",
    )
    op.drop_index(
        "ix_document_pages_not_indexed",
        table_name="document_pages",
        postgresql_where=sa.text("indexed_at IS NULL"),
    )
    op.drop_column("document_pages", "indexed_at")
    op.drop_index(op.f("ix_page_passages_document_id"), table_name="page_passages")
    op.drop_table("page_passages")
    op.execute("DROP EXTENSION vector")
