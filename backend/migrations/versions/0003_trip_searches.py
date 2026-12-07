"""Account-owned trip search history."""

from alembic import op

from backend.app.trip_searches import searches

revision = "0003_trip_searches"
down_revision = "0002_groups"
branch_labels = None
depends_on = None


def upgrade():
    searches.create(op.get_bind())


def downgrade():
    searches.drop(op.get_bind())
