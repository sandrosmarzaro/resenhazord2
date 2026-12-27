"""add name and presence to chat

Revision ID: e5b27c91a4d6
Revises: c40f8a6e2b17
Create Date: 2026-12-26 23:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e5b27c91a4d6'
down_revision: Union[str, Sequence[str], None] = 'c40f8a6e2b17'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('chat', sa.Column('name', sa.String(length=256), nullable=True))
    op.add_column('chat', sa.Column('last_seen_on', sa.Date(), nullable=True))
    op.add_column('chat', sa.Column('left_at', sa.DateTime(timezone=True), nullable=True))
    op.execute(
        'UPDATE chat SET last_seen_on = '
        '(SELECT max(day) FROM command_usage_daily WHERE chat_id = chat.id)'
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('chat', 'left_at')
    op.drop_column('chat', 'last_seen_on')
    op.drop_column('chat', 'name')
