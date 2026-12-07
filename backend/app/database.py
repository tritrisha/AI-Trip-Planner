import os
from pathlib import Path

from sqlalchemy import (
    JSON, Column, ForeignKey, Integer, MetaData, String, Table, Text,
    create_engine, event,
)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATABASE = ROOT / ".tripwise" / "tripwise.sqlite3"


def database_url():
    url = os.getenv("DATABASE_URL")
    if url:
        return url.replace("postgres://", "postgresql+psycopg://", 1).replace(
            "postgresql://", "postgresql+psycopg://", 1
        )
    local = os.getenv("TRIPWISE_DB_PATH", str(DEFAULT_DATABASE))
    Path(local).parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{local}"


engine = create_engine(database_url(), pool_pre_ping=True, hide_parameters=True)

if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, _):
        dbapi_connection.execute("PRAGMA foreign_keys = ON")
        dbapi_connection.execute("PRAGMA journal_mode = WAL")


metadata = MetaData()
users = Table(
    "users", metadata,
    Column("id", String(36), primary_key=True),
    Column("email", String(254), unique=True, nullable=False),
    Column("password_hash", Text, nullable=False),
    Column("created_at", Integer, nullable=False),
)
sessions = Table(
    "auth_sessions", metadata,
    Column("digest", String(64), primary_key=True),
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False),
    Column("expires_at", Integer, index=True, nullable=False),
)
preferences = Table(
    "user_preferences", metadata,
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("data", JSON, nullable=False),
)
destinations = Table(
    "destinations", metadata,
    Column("id", String(64), primary_key=True),
    Column("data", JSON, nullable=False),
    Column("updated_at", Integer, nullable=False),
)
documents = Table(
    "destination_documents", metadata,
    Column("id", String(100), primary_key=True),
    Column("destination_id", ForeignKey("destinations.id", ondelete="CASCADE"), index=True, nullable=False),
    Column("text", Text, nullable=False),
    Column("source", Text, nullable=False),
    Column("checksum", String(64), nullable=False),
)
embeddings = Table(
    "destination_embeddings", metadata,
    Column("document_id", ForeignKey("destination_documents.id", ondelete="CASCADE"), primary_key=True),
    Column("model", String(120), primary_key=True),
    Column("vector", JSON, nullable=False),
)
itineraries = Table(
    "itineraries", metadata,
    Column("id", String(36), primary_key=True),
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False),
    Column("data", JSON, nullable=False),
    Column("revision", Integer, nullable=False),
    Column("updated_at", Integer, nullable=False),
)
feedback = Table(
    "user_feedback", metadata,
    Column("id", String(36), primary_key=True),
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False),
    Column("itinerary_id", ForeignKey("itineraries.id", ondelete="CASCADE"), nullable=False),
    Column("rating", Integer, nullable=False),
    Column("comment", String(1000), nullable=False),
)
destination_history = Table(
    "destination_history", metadata,
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("destination_id", ForeignKey("destinations.id", ondelete="CASCADE"), primary_key=True),
    Column("kind", String(12), primary_key=True),
    Column("created_at", Integer, nullable=False),
)


def upsert(connection, table, data, key_columns):
    if connection.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    statement = insert(table).values(**data)
    updates = {key: statement.excluded[key] for key in data if key not in key_columns}
    conflict = (
        statement.on_conflict_do_update(index_elements=key_columns, set_=updates)
        if updates else statement.on_conflict_do_nothing(index_elements=key_columns)
    )
    connection.execute(conflict)
