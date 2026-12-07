import time
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import JSON, BigInteger, Column, ForeignKey, Integer, String, Table, delete, insert, select

from .accounts import limit, require_user
from .database import engine, metadata, users
from .groups import group_access, members
from .schemas import Short

router = APIRouter(prefix="/groups", tags=["Group expenses"])
expenses = Table(
    "trip_group_expenses", metadata,
    Column("id", String(36), primary_key=True),
    Column("group_id", ForeignKey("trip_groups.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("created_by", ForeignKey("users.id", ondelete="SET NULL")),
    Column("description", String(120), nullable=False),
    Column("amount_paise", Integer, nullable=False),
    Column("payer_id", String(36), nullable=False),
    Column("participant_ids", JSON, nullable=False),
    Column("created_at", BigInteger, nullable=False),
)


class ExpenseInput(BaseModel):
    description: Short
    amount_paise: Annotated[int, Field(strict=True, gt=0, le=1_000_000_000)]
    payer_id: UUID
    participant_ids: list[UUID] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_participants(self):
        if len(set(self.participant_ids)) != len(self.participant_ids):
            raise ValueError("Choose each participant once.")
        return self


def group_people(connection, group_id):
    return connection.execute(
        select(users.c.id, users.c.email)
        .join(members, members.c.user_id == users.c.id)
        .where(members.c.group_id == group_id)
        .order_by(users.c.email, users.c.id)
    ).all()


def expense_payload(entry, user, group):
    return {key: entry[key] for key in ("id", "description", "amount_paise", "payer_id", "participant_ids")} | {
        "can_remove": entry["created_by"] == user["id"] or group["owner_id"] == user["id"]
    }


@router.get("/{group_id}/expenses")
def list_expenses(group_id: str, user=Depends(require_user)):
    with engine.connect() as connection:
        group = group_access(connection, group_id, user["id"])
        people = group_people(connection, group_id)
        rows = connection.execute(select(expenses).where(expenses.c.group_id == group_id)
                                  .order_by(expenses.c.created_at.desc(), expenses.c.id.desc())).mappings().all()
        return {
            "people": [{"id": person.id, "name": person.email.split("@", 1)[0],
                        "is_you": person.id == user["id"]} for person in people],
            "expenses": [expense_payload(row, user, group) for row in rows],
        }


@router.post("/{group_id}/expenses", status_code=201)
def add_expense(group_id: str, data: ExpenseInput, request: Request, user=Depends(require_user)):
    limit(request, "group_expenses", 50, 60)
    row = {"id": str(uuid4()), "group_id": group_id, "created_by": user["id"],
           **data.model_dump(mode="json"), "created_at": int(time.time() * 1000)}
    with engine.begin() as connection:
        group = group_access(connection, group_id, user["id"])
        allowed = {person.id for person in group_people(connection, group_id)}
        if row["payer_id"] not in allowed or not set(row["participant_ids"]).issubset(allowed):
            raise HTTPException(422, "Choose a payer and participants from this group.")
        connection.execute(insert(expenses).values(**row))
    return expense_payload(row, user, group)


@router.delete("/{group_id}/expenses/{expense_id}", status_code=204)
def remove_expense(group_id: str, expense_id: str, user=Depends(require_user)):
    with engine.begin() as connection:
        group = group_access(connection, group_id, user["id"])
        statement = delete(expenses).where(expenses.c.group_id == group_id, expenses.c.id == expense_id)
        if group["owner_id"] != user["id"]:
            statement = statement.where(expenses.c.created_by == user["id"])
        result = connection.execute(statement)
        if result.rowcount != 1:
            raise HTTPException(404, "Expense not found or you cannot remove it.")
