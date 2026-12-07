"""whatsapp_links.last_send_error: why WhatsApp refused FinAI's last reply to the number

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-07 13:40:00
"""
import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("whatsapp_links", sa.Column("last_send_error", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("whatsapp_links", "last_send_error")
