import time
from datetime import date
from typing import Literal
from uuid import UUID, uuid4, uuid5

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import JSON, BigInteger, Column, ForeignKey, String, Table, delete, insert, select, update

from .accounts import limit, require_user
from .database import engine, metadata
from .schemas import City

router = APIRouter(prefix="/trip-searches", tags=["Trip search history"])
searches = Table(
    "trip_searches", metadata,
    Column("id", String(36), primary_key=True),
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("data", JSON, nullable=False),
    Column("updated_at", BigInteger, nullable=False),
)


class SearchCriteria(BaseModel):
    destination_id: str | None = Field(default=None, max_length=64)
    destination_city: City | None = None
    origin_city: City | None = None
    origin: str = Field(default="", max_length=120)
    days: int = Field(default=3, ge=1, le=14)
    budget: int = Field(default=12000, gt=0, le=10_000_000)
    start_date: date | None = None
    end_date: date | None = None


class SearchEntry(BaseModel):
    kind: Literal["itinerary", "description", "transport"]
    request: SearchCriteria
    description: str = Field(default="", max_length=1200)

    @model_validator(mode="after")
    def validate_kind(self):
        self.description = self.description.strip()
        if self.kind == "description" and not self.description:
            raise ValueError("Add a trip description.")
        if self.kind != "description":
            self.description = ""
        return self


class GuestSearch(SearchEntry):
    id: UUID
    updated_at: int = Field(ge=0, le=253402300799999)


def response(row):
    return {"id": row["id"], "updated_at": row["updated_at"], **row["data"]}


@router.get("")
def list_searches(offset: int = Query(default=0, ge=0), user=Depends(require_user)):
    with engine.connect() as conn:
        rows = conn.execute(select(searches).where(searches.c.user_id == user["id"])
                            .order_by(searches.c.updated_at.desc(), searches.c.id.desc())
                            .offset(offset).limit(31)).mappings().all()
    return {"results": [response(row) for row in rows[:30]],
            "next_offset": offset + 30 if len(rows) > 30 else None}


@router.post("", status_code=201)
def create_search(entry: SearchEntry, request: Request, user=Depends(require_user)):
    limit(request, "trip_search_history", 100, 60)
    row = {"id": str(uuid4()), "user_id": user["id"], "data": entry.model_dump(mode="json"),
           "updated_at": int(time.time() * 1000)}
    with engine.begin() as conn:
        conn.execute(insert(searches).values(**row))
    return response(row)


@router.post("/import")
def import_guest_searches(entries: list[GuestSearch], request: Request, user=Depends(require_user)):
    limit(request, "trip_search_import", 30, 60)
    if len(entries) > 50:
        raise HTTPException(422, "Import up to 50 guest trips at a time.")
    rows = [
        {
            "id": str(uuid5(UUID(user["id"]), str(entry.id))),
            "user_id": user["id"],
            "data": entry.model_dump(mode="json", exclude={"id", "updated_at"}),
            "updated_at": min(entry.updated_at, int(time.time() * 1000)),
        }
        for entry in entries
    ]
    if rows:
        with engine.begin() as conn:
            if conn.dialect.name == "postgresql":
                from sqlalchemy.dialects.postgresql import insert as conflict_insert
            else:
                from sqlalchemy.dialects.sqlite import insert as conflict_insert
            conn.execute(conflict_insert(searches).values(rows).on_conflict_do_nothing(index_elements=["id"]))
    return {"imported_ids": [str(entry.id) for entry in entries]}


@router.put("/{search_id}")
def edit_search(search_id: str, entry: SearchEntry, user=Depends(require_user)):
    row = {"id": search_id, "data": entry.model_dump(mode="json"), "updated_at": int(time.time() * 1000)}
    with engine.begin() as conn:
        result = conn.execute(update(searches).where(searches.c.id == search_id, searches.c.user_id == user["id"])
                              .values(data=row["data"], updated_at=row["updated_at"]))
        if result.rowcount != 1:
            raise HTTPException(404, "Trip search not found.")
    return response(row)


@router.delete("/{search_id}", status_code=204)
def delete_search(search_id: str, user=Depends(require_user)):
    with engine.begin() as conn:
        result = conn.execute(delete(searches).where(searches.c.id == search_id, searches.c.user_id == user["id"]))
        if result.rowcount != 1:
            raise HTTPException(404, "Trip search not found.")
