"""Add pgvector, hybrid FTS indexes, knowledge RAG tables, and episodic summaries.

Revision ID: 0005_rag_knowledge_episodic
Revises: 0004_telegram_update_lifecycle
Create Date: 2026-12-22 06:30:00.000000+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.infrastructure.database.types import PgVector

_MIGRATION_EMBEDDING_DIMENSIONS = 768

revision: str = "0005_rag_knowledge_episodic"
down_revision: str | Sequence[str] | None = "0004_telegram_update_lifecycle"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.add_column(
        "memories",
        sa.Column("embedding", PgVector(_MIGRATION_EMBEDDING_DIMENSIONS), nullable=True),
    )
    op.create_index("ix_memories_user_created", "memories", ["user_id", "created_at"])
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_memories_fts ON memories "
        "USING gin (to_tsvector('english', content))"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_memories_embedding_hnsw ON memories "
        "USING hnsw (embedding vector_cosine_ops)"
    )

    op.create_table(
        "knowledge_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("chunk_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("metadata_json", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_knowledge_documents_user_created",
        "knowledge_documents",
        ["user_id", "created_at"],
    )

    op.create_table(
        "knowledge_chunks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("token_estimate", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("embedding", PgVector(_MIGRATION_EMBEDDING_DIMENSIONS), nullable=True),
        sa.Column("metadata_json", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_knowledge_chunks_user_doc",
        "knowledge_chunks",
        ["user_id", "document_id", "chunk_index"],
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_knowledge_chunks_fts ON knowledge_chunks "
        "USING gin (to_tsvector('english', content))"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_knowledge_chunks_embedding_hnsw ON knowledge_chunks "
        "USING hnsw (embedding vector_cosine_ops)"
    )

    op.create_table(
        "conversation_summaries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "conversation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("conversations.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("messages_covered", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_index(
        "ix_conversations_user_channel_created",
        "conversations",
        ["user_id", "channel", "created_at"],
    )
    op.create_index(
        "ix_telegram_updates_status_claimed",
        "telegram_updates",
        ["status", "claimed_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_telegram_updates_status_claimed", table_name="telegram_updates")
    op.drop_index("ix_conversations_user_channel_created", table_name="conversations")
    op.drop_table("conversation_summaries")
    op.execute("DROP INDEX IF EXISTS ix_knowledge_chunks_embedding_hnsw")
    op.execute("DROP INDEX IF EXISTS ix_knowledge_chunks_fts")
    op.drop_index("ix_knowledge_chunks_user_doc", table_name="knowledge_chunks")
    op.drop_table("knowledge_chunks")
    op.drop_index("ix_knowledge_documents_user_created", table_name="knowledge_documents")
    op.drop_table("knowledge_documents")
    op.execute("DROP INDEX IF EXISTS ix_memories_embedding_hnsw")
    op.execute("DROP INDEX IF EXISTS ix_memories_fts")
    op.drop_index("ix_memories_user_created", table_name="memories")
    op.drop_column("memories", "embedding")
