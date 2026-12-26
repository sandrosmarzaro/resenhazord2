"""create global_block

Revision ID: c40f8a6e2b17
Revises: a71c05e9d3f4
Create Date: 2026-12-26 22:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c40f8a6e2b17'
down_revision: Union[str, Sequence[str], None] = 'a71c05e9d3f4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'global_block',
        sa.Column('platform', sa.String(length=16), nullable=False),
        sa.Column('kind', sa.String(length=8), nullable=False),
        sa.Column('native_id', sa.String(length=64), nullable=False),
        sa.Column('alt_id', sa.String(length=64), nullable=True),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('platform', 'native_id', name='uq_global_block_platform_native'),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('global_block')
