"""money to decimal + lockout fields

Revision ID: 96d6fe559301
Revises: 0003_webhook_events
Create Date: 2025-08-16 02:34:58.178006

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '96d6fe559301'
down_revision: Union[str, Sequence[str], None] = '0003_webhook_events'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
