"""Store millisecond timestamps in a 64-bit integer."""

import sqlalchemy as sa
from alembic import op

revision = "0004_search_timestamps"
down_revision = "0003_trip_searches"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("trip_searches") as table:
        table.alter_column("updated_at", existing_type=sa.Integer(), type_=sa.BigInteger())


def downgrade():
    # The preceding revision also uses the 64-bit storage model.
    pass
