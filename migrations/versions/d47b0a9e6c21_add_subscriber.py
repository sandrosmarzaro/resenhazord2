"""add subscriber

Revision ID: d47b0a9e6c21
Revises: c92a4e7d1f38
Create Date: 2026-12-27 02:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd47b0a9e6c21'
down_revision: Union[str, Sequence[str], None] = 'c92a4e7d1f38'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'subscriber',
        sa.Column('platform', sa.String(length=16), nullable=False),
        sa.Column('contact_hash', sa.String(length=64), nullable=False),
        sa.Column('contact_encrypted', sa.Text(), nullable=False),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('platform', 'contact_hash', name='uq_subscriber_platform_contact'),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('subscriber')
