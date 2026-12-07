"""Group expense ledger."""

from alembic import op

from backend.app.expenses import expenses

revision = "0005_group_expenses"
down_revision = "0004_search_timestamps"
branch_labels = None
depends_on = None


def upgrade():
    expenses.create(op.get_bind())


def downgrade():
    expenses.drop(op.get_bind())
