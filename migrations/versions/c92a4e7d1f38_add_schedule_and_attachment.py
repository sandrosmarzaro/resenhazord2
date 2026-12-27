"""add schedule and attachment to announcement

Revision ID: c92a4e7d1f38
Revises: b81f3d6c5e20
Create Date: 2026-12-27 01:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c92a4e7d1f38'
down_revision: Union[str, Sequence[str], None] = 'b81f3d6c5e20'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'announcement', sa.Column('scheduled_for', sa.DateTime(timezone=True), nullable=True)
    )
    op.create_table(
        'announcement_attachment',
        sa.Column('announcement_id', sa.Uuid(), nullable=False),
        sa.Column('kind', sa.String(length=16), nullable=False),
        sa.Column('filename', sa.Text(), nullable=False),
        sa.Column('mimetype', sa.Text(), nullable=False),
        sa.Column('data', sa.LargeBinary(), nullable=True),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['announcement_id'], ['announcement.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('announcement_id'),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('announcement_attachment')
    op.drop_column('announcement', 'scheduled_for')
