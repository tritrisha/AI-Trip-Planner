"""Initial TripWise data model."""

from alembic import op

from backend.app.database import metadata

revision = "0001_core"
down_revision = None
branch_labels = None
depends_on = None

CORE_TABLES = [metadata.tables[name] for name in (
    "users", "auth_sessions", "user_preferences", "destinations", "destination_documents",
    "destination_embeddings", "itineraries", "user_feedback", "destination_history",
)]


def upgrade():
    metadata.create_all(op.get_bind(), tables=CORE_TABLES, checkfirst=False)


def downgrade():
    metadata.drop_all(op.get_bind(), tables=CORE_TABLES, checkfirst=False)
