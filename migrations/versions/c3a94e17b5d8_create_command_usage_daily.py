"""create command_usage_daily

Revision ID: c3a94e17b5d8
Revises: f0bad2d6baa2
Create Date: 2026-12-26 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3a94e17b5d8'
down_revision: Union[str, Sequence[str], None] = 'f0bad2d6baa2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'command_usage_daily',
        sa.Column('chat_id', sa.Uuid(), nullable=False),
        sa.Column('command_name', sa.String(length=64), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('count', sa.Integer(), nullable=False),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['chat_id'], ['chat.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('chat_id', 'command_name', 'day', name='uq_usage_chat_command_day'),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('command_usage_daily')
