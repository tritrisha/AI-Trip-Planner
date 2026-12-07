import logging
import os
import time
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import SQLAlchemyError

from . import accounts, expenses, groups, places, transport, trip_searches, world_map
from .accounts import authenticate, limit, read_profile, require_user
from .agent import respond
from .database import destination_history, destinations, engine, feedback, itineraries, upsert
from .planning import destination, draft, get_route, get_weather, verify
from .retrieval import retrieve
from .schemas import ChatRequest, Feedback, SearchRequest, TripCreate, TripEdit, TripRequest


class HealthResponse(BaseModel):
    status: Literal["ok"]


class OriginCoordinates(BaseModel):
    longitude: float = Field(ge=-180, le=180)
    latitude: float = Field(ge=-90, le=90)


app = FastAPI(title="TripWise AI", version="0.2.0")
app.include_router(accounts.router)
app.include_router(groups.router)
app.include_router(expenses.router)
app.include_router(places.router)
app.include_router(transport.router)
app.include_router(trip_searches.router)
app.include_router(world_map.router)
logger = logging.getLogger("uvicorn.error")


@app.middleware("http")
async def request_metadata(request: Request, call_next):
    started = time.perf_counter()
    request_id = str(uuid4())
    origin = request.headers.get("origin")
    expected = {urlsplit(value).netloc for value in os.getenv("TRIPWISE_ALLOWED_ORIGINS", "").split(",") if value}
    expected.add(request.headers.get("host", ""))
    if os.getenv("TRIPWISE_SECURE_COOKIES") != "1":
        expected.update({"127.0.0.1:3000", "localhost:3000"})
    if request.method not in {"GET", "HEAD", "OPTIONS"} and origin and urlsplit(origin).netloc not in expected:
        return JSONResponse({"detail": "Request origin is not allowed."}, status_code=403)
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    if request.url.path.startswith(("/auth", "/users", "/itineraries", "/agent", "/groups", "/trip-searches")):
        response.headers["Cache-Control"] = "no-store"
    logger.info("request_id=%s method=%s status=%s duration_ms=%.1f",
                request_id, request.method, response.status_code, (time.perf_counter() - started) * 1000)
    return response


@app.get("/health", response_model=HealthResponse)
def health():
    return HealthResponse(status="ok")


@app.get("/ready")
def ready():
    try:
        with engine.connect() as connection:
            if connection.scalar(select(destinations.c.id).limit(1)) is None:
                raise HTTPException(503, "Destination catalog has not been loaded.")
    except SQLAlchemyError as error:
        raise HTTPException(503, "Database is unavailable.") from error
    return {"status": "ready"}


@app.get("/destinations")
def list_destinations(offset: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=60)] = 24):
    with engine.connect() as connection:
        results = connection.scalars(select(destinations.c.data).order_by(destinations.c.id).offset(offset).limit(limit + 1)).all()
    return {"results": results[:limit], "next_offset": offset + limit if len(results) > limit else None}


@app.get("/destinations/{destination_id}")
def get_destination(destination_id: str):
    return destination(destination_id)


def user_history(user):
    history = {"saved": [], "visited": [], "rejected": []}
    if user:
        with engine.connect() as connection:
            rows = connection.execute(select(destination_history.c.kind, destination_history.c.destination_id)
                                      .where(destination_history.c.user_id == user["id"]))
            for kind, item in rows:
                history[kind].append(item)
    return history


@app.get("/users/history")
def get_history(user=Depends(require_user)):
    return user_history(user)


@app.put("/destinations/{destination_id}/history/{kind}", status_code=204)
def save_destination(destination_id: str, kind: Literal["saved", "visited", "rejected"], user=Depends(require_user)):
    destination(destination_id)
    with engine.begin() as connection:
        upsert(connection, destination_history, {"user_id": user["id"], "destination_id": destination_id,
               "kind": kind, "created_at": int(time.time())}, ["user_id", "destination_id", "kind"])


@app.delete("/destinations/{destination_id}/history/{kind}", status_code=204)
def remove_destination(destination_id: str, kind: Literal["saved", "visited", "rejected"], user=Depends(require_user)):
    with engine.begin() as connection:
        connection.execute(delete(destination_history).where(
            destination_history.c.user_id == user["id"], destination_history.c.destination_id == destination_id,
            destination_history.c.kind == kind,
        ))


@app.post("/search")
@app.post("/recommendations")
def search(data: SearchRequest, request: Request, user=Depends(authenticate)):
    limit(request, "search", 100, 60)
    if request.url.path == "/recommendations":
        data = data.model_copy(update={"personalize": True})
    try:
        return retrieve(data, read_profile(user), user_history(user))
    except LookupError as error:
        raise HTTPException(503, str(error)) from error


@app.post("/itineraries/preview")
def preview(data: TripRequest, request: Request, user=Depends(authenticate)):
    limit(request, "planner", 40, 60)
    return draft(data, read_profile(user), user_history(user))


def stored_trip(connection, itinerary_id, user):
    row = connection.execute(select(itineraries).where(
        itineraries.c.id == itinerary_id, itineraries.c.user_id == user["id"]
    )).mappings().one_or_none()
    if not row:
        raise HTTPException(404, "Itinerary not found.")
    return {**row["data"], "id": row["id"], "revision": row["revision"]}


def validate_trip(data, user):
    plan = draft(TripRequest.model_validate(data.model_dump()), read_profile(user), user_history(user))
    if data.schedule is not None:
        return verify({**plan, "schedule": [day.model_dump() for day in data.schedule],
                       "schedule_origin": data.schedule_origin})
    return plan


@app.post("/itineraries/validate")
def validate_preview(data: TripCreate, request: Request, user=Depends(authenticate)):
    limit(request, "planner", 40, 60)
    return validate_trip(data, user)


@app.post("/itineraries", status_code=201)
def create_trip(data: TripCreate, user=Depends(require_user)):
    plan = validate_trip(data, user)
    itinerary_id = str(uuid4())
    with engine.begin() as connection:
        connection.execute(insert(itineraries).values(
            id=itinerary_id, user_id=user["id"], data=plan, revision=1, updated_at=int(time.time()),
        ))
    return {**plan, "id": itinerary_id, "revision": 1}


@app.get("/itineraries")
def all_trips(offset: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=60)] = 24,
              user=Depends(require_user)):
    with engine.connect() as connection:
        rows = connection.execute(select(itineraries).where(itineraries.c.user_id == user["id"])
                                  .order_by(itineraries.c.updated_at.desc(), itineraries.c.id)
                                  .offset(offset).limit(limit + 1)).mappings().all()
    return {"results": [{**row["data"], "id": row["id"], "revision": row["revision"]} for row in rows[:limit]],
            "next_offset": offset + limit if len(rows) > limit else None}


@app.get("/itineraries/{itinerary_id}")
def get_trip(itinerary_id: str, user=Depends(require_user)):
    with engine.connect() as connection:
        return stored_trip(connection, itinerary_id, user)


@app.patch("/itineraries/{itinerary_id}")
def update_trip(itinerary_id: str, data: TripEdit, user=Depends(require_user)):
    with engine.begin() as connection:
        existing = stored_trip(connection, itinerary_id, user)
        if existing.pop("revision") != data.revision:
            raise HTTPException(409, "This itinerary was edited elsewhere. Reload before trying again.")
        existing.pop("id")
        updates = data.model_dump(mode="json", exclude_unset=True, exclude={"revision"})
        for key in ("schedule", "budget"):
            if key in updates and updates[key] is None:
                raise HTTPException(422, f"{key} cannot be empty.")
        plan = verify({**existing, **updates})
        next_revision = data.revision + 1
        result = connection.execute(update(itineraries).where(
            itineraries.c.id == itinerary_id, itineraries.c.user_id == user["id"],
            itineraries.c.revision == data.revision,
        ).values(data=plan, revision=next_revision, updated_at=int(time.time())))
        if result.rowcount != 1:
            raise HTTPException(409, "This itinerary was edited elsewhere. Reload before trying again.")
    return {**plan, "id": itinerary_id, "revision": next_revision}


@app.delete("/itineraries/{itinerary_id}", status_code=204)
def delete_trip(itinerary_id: str, user=Depends(require_user)):
    with engine.begin() as connection:
        deleted = connection.execute(delete(itineraries).where(
            itineraries.c.id == itinerary_id, itineraries.c.user_id == user["id"]
        ))
        if deleted.rowcount != 1:
            raise HTTPException(404, "Itinerary not found.")


@app.post("/itineraries/{itinerary_id}/feedback", status_code=201)
def rate_trip(itinerary_id: str, data: Feedback, request: Request, user=Depends(require_user)):
    limit(request, "feedback", 20, 60)
    with engine.begin() as connection:
        stored_trip(connection, itinerary_id, user)
        connection.execute(insert(feedback).values(id=str(uuid4()), user_id=user["id"], itinerary_id=itinerary_id,
                                                   rating=data.rating, comment=data.comment))
    return {"status": "recorded"}


@app.post("/agent/chat")
def chat(data: ChatRequest, request: Request, user=Depends(authenticate)):
    limit(request, "agent", 12, 60)
    current = None
    if data.itinerary_id:
        require_user(user)
        with engine.connect() as connection:
            current = stored_trip(connection, data.itinerary_id, user)
    return respond(data.message, data.request, current, read_profile(user), user_history(user),
                   account_id=user["id"] if user else None)


@app.get("/destinations/{destination_id}/weather")
def weather(destination_id: str, request: Request):
    limit(request, "live", 20, 60)
    return get_weather(destination(destination_id))


@app.post("/destinations/{destination_id}/route")
def route(destination_id: str, origin: OriginCoordinates, request: Request):
    limit(request, "live", 20, 60)
    return get_route([origin.longitude, origin.latitude], destination(destination_id))
