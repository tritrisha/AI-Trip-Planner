import secrets
import time
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import AnyHttpUrl, BaseModel, Field, field_validator
from sqlalchemy import Column, ForeignKey, Integer, String, Table, func, insert, select, update

from .accounts import digest, limit, require_user
from .database import engine, metadata, upsert
from .schemas import Short

router = APIRouter(prefix="/groups", tags=["Group trips"])

groups = Table(
    "trip_groups", metadata,
    Column("id", String(36), primary_key=True),
    Column("name", String(120), nullable=False),
    Column("owner_id", ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("invite_digest", String(64), nullable=False, unique=True),
    Column("album_url", String(2048)),
    Column("expense_url", String(2048)),
    Column("created_at", Integer, nullable=False),
)
members = Table(
    "trip_group_members", metadata,
    Column("group_id", ForeignKey("trip_groups.id", ondelete="CASCADE"), primary_key=True),
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True),
)
notes = Table(
    "trip_group_notes", metadata,
    Column("id", String(36), primary_key=True),
    Column("group_id", ForeignKey("trip_groups.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("author_id", ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
    Column("place", String(120), nullable=False),
    Column("note", String(700), nullable=False),
    Column("created_at", Integer, nullable=False),
)


class GroupInput(BaseModel):
    name: Short


class Links(BaseModel):
    album_url: AnyHttpUrl | None = None
    expense_url: AnyHttpUrl | None = None

    @field_validator("album_url", "expense_url")
    @classmethod
    def validate_link(cls, value, info):
        if value is None:
            return None
        if value.username or value.password:
            raise ValueError("Use a link without embedded credentials.")
        if info.field_name == "album_url":
            if value.scheme != "https" or value.host not in {"photos.app.goo.gl", "photos.google.com"}:
                raise ValueError("Use a Google Photos shared album link.")
        elif value.scheme != "https" and value.host not in {"localhost", "127.0.0.1", "[::1]"}:
            raise ValueError("Use an HTTPS link for the expense project.")
        return value


class JoinInput(BaseModel):
    invite: str = Field(min_length=20, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")


class NoteInput(BaseModel):
    place: Short
    note: str = Field(default="", max_length=700)


def group_access(connection, group_id, user_id, owner=False):
    group = connection.execute(
        select(groups).join(members, members.c.group_id == groups.c.id)
        .where(groups.c.id == group_id, members.c.user_id == user_id)
    ).mappings().one_or_none()
    if group is None:
        raise HTTPException(404, "Group not found.")
    if owner and group["owner_id"] != user_id:
        raise HTTPException(403, "Only the group owner can change this setting.")
    return group


def summary(group, user_id):
    return {"id": group["id"], "name": group["name"], "is_owner": group["owner_id"] == user_id}


@router.get("")
def list_groups(user=Depends(require_user)):
    with engine.connect() as conn:
        rows = conn.execute(
            select(groups).join(members, members.c.group_id == groups.c.id)
            .where(members.c.user_id == user["id"]).order_by(groups.c.created_at.desc(), groups.c.id)
        ).mappings()
        return {"results": [summary(group, user["id"]) for group in rows]}


@router.post("", status_code=201)
def create_group(data: GroupInput, request: Request, user=Depends(require_user)):
    limit(request, "group_create", 15, 60)
    invite = secrets.token_urlsafe(24)
    group = {"id": str(uuid4()), "name": data.name, "owner_id": user["id"],
             "invite_digest": digest(invite), "created_at": int(time.time())}
    with engine.begin() as conn:
        conn.execute(insert(groups).values(**group))
        conn.execute(insert(members).values(group_id=group["id"], user_id=user["id"]))
    return {**summary(group, user["id"]), "invite": invite}


@router.post("/join")
def join_group(data: JoinInput, request: Request, user=Depends(require_user)):
    limit(request, "group_join", 30, 60)
    with engine.begin() as conn:
        group = conn.execute(select(groups).where(groups.c.invite_digest == digest(data.invite))
                             .with_for_update()).mappings().one_or_none()
        if group is None:
            raise HTTPException(404, "That invitation is invalid or has been replaced.")
        upsert(conn, members, {"group_id": group["id"], "user_id": user["id"]}, ["group_id", "user_id"])
    return summary(group, user["id"])


@router.get("/{group_id}")
def detail(group_id: str, user=Depends(require_user)):
    with engine.connect() as conn:
        group = group_access(conn, group_id, user["id"])
        member_count = conn.scalar(select(func.count()).select_from(members).where(members.c.group_id == group_id))
        rows = conn.execute(select(notes.c.id, notes.c.place, notes.c.note, notes.c.created_at)
                            .where(notes.c.group_id == group_id)
                            .order_by(notes.c.created_at.desc(), notes.c.id.desc()).limit(100)).mappings().all()
        return {**summary(group, user["id"]), "member_count": member_count, "album_url": group["album_url"],
                "expense_url": group["expense_url"], "notes": [dict(row) for row in rows]}


@router.post("/{group_id}/invite")
def replace_invite(group_id: str, user=Depends(require_user)):
    invite = secrets.token_urlsafe(24)
    with engine.begin() as conn:
        group_access(conn, group_id, user["id"], owner=True)
        conn.execute(update(groups).where(groups.c.id == group_id).values(invite_digest=digest(invite)))
    return {"invite": invite}


@router.put("/{group_id}/links", status_code=204)
def save_links(group_id: str, data: Links, user=Depends(require_user)):
    with engine.begin() as conn:
        group_access(conn, group_id, user["id"], owner=True)
        conn.execute(update(groups).where(groups.c.id == group_id).values(**data.model_dump(mode="json")))


@router.post("/{group_id}/notes", status_code=201)
def add_note(group_id: str, data: NoteInput, request: Request, user=Depends(require_user)):
    limit(request, "group_notes", 50, 60)
    entry = {"id": str(uuid4()), "place": data.place, "note": data.note.strip(), "created_at": int(time.time())}
    with engine.begin() as conn:
        group_access(conn, group_id, user["id"])
        conn.execute(insert(notes).values(**entry, group_id=group_id, author_id=user["id"]))
    return entry
