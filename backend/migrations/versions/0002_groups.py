"""Group trips, membership, and shared notes."""

from alembic import op

from backend.app.groups import groups, members, notes

revision = "0002_groups"
down_revision = "0001_core"
branch_labels = None
depends_on = None


def upgrade():
    for table in (groups, members, notes):
        table.create(op.get_bind())


def downgrade():
    for table in (notes, members, groups):
        table.drop(op.get_bind())
