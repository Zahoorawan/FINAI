"""how each transaction's category was decided

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-06 18:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("transactions", sa.Column("category_source", sa.String(length=10), nullable=True))
    op.add_column("transactions", sa.Column("category_confidence", sa.REAL(), nullable=True))


def downgrade() -> None:
    op.drop_column("transactions", "category_confidence")
    op.drop_column("transactions", "category_source")
