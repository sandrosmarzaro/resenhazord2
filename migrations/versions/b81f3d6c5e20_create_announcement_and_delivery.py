"""create announcement and delivery

Revision ID: b81f3d6c5e20
Revises: e5b27c91a4d6
Create Date: 2026-12-27 00:30:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'b81f3d6c5e20'
down_revision: str | Sequence[str] | None = 'e5b27c91a4d6'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'announcement',
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('audience', postgresql.JSONB(), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('stop_reason', sa.String(length=16), nullable=True),
        sa.Column('created_by', sa.Text(), nullable=False),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_table(
        'announcement_delivery',
        sa.Column('announcement_id', sa.Uuid(), nullable=False),
        sa.Column('target', sa.Uuid(), nullable=False),
        sa.Column('platform', sa.String(length=16), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('message_id', sa.String(length=64), nullable=True),
        sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('error', sa.String(length=64), nullable=True),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['announcement_id'], ['announcement.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('announcement_id', 'target', name='uq_delivery_announcement_target'),
    )
    op.create_index(
        'ix_delivery_platform_status', 'announcement_delivery', ['platform', 'status']
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('announcement_delivery')
    op.drop_table('announcement')
