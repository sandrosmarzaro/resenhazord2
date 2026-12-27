"""add moments and visits

Revision ID: a17c5e8d2b90
Revises: d47b0a9e6c21
Create Date: 2026-12-27 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a17c5e8d2b90'
down_revision: Union[str, Sequence[str], None] = 'd47b0a9e6c21'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'command_moment',
        sa.Column('hour', sa.DateTime(timezone=True), nullable=False),
        sa.Column('platform', sa.String(length=16), nullable=False),
        sa.Column('command_name', sa.String(length=64), nullable=False),
        sa.Column('country', sa.String(length=3), nullable=False),
        sa.Column('timezone', sa.String(length=64), nullable=False),
        sa.Column('runs', sa.Integer(), nullable=False),
        sa.Column('failures', sa.Integer(), nullable=False),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint(
            'hour', 'platform', 'command_name', 'country', 'timezone', name='uq_command_moment'
        ),
    )
    op.create_table(
        'chat_visit',
        sa.Column('hour', sa.DateTime(timezone=True), nullable=False),
        sa.Column('address', sa.String(length=45), nullable=False),
        sa.Column('command_name', sa.String(length=64), nullable=False),
        sa.Column('outcome', sa.String(length=16), nullable=False),
        sa.Column('count', sa.Integer(), nullable=False),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('hour', 'address', 'command_name', 'outcome', name='uq_chat_visit'),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('chat_visit')
    op.drop_table('command_moment')
