import hashlib
import os
import secrets
import time
from collections import defaultdict, deque
from threading import Lock
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, insert, select
from sqlalchemy.exc import IntegrityError

from . import supabase_auth
from .database import engine, preferences, sessions, upsert, users
from .schemas import Credentials, Profile

router = APIRouter()
COOKIE = "tripwise_session"
LIFETIME = 7 * 24 * 60 * 60
PASSWORDS = PasswordHasher(time_cost=2, memory_cost=32768)
DUMMY_HASH = PASSWORDS.hash("unavailable-user-placeholder")
LIMITS = defaultdict(deque)
LIMIT_LOCK = Lock()


def limit(request, scope, attempts, seconds):
    current = time.monotonic()
    key = (scope, request.client.host if request.client else "local")
    with LIMIT_LOCK:
        expired = [entry for entry, hits in LIMITS.items() if hits[-1] <= current - 600]
        for entry in expired:
            del LIMITS[entry]
        hits = LIMITS[key]
        while hits and hits[0] <= current - seconds:
            hits.popleft()
        if len(hits) >= attempts:
            raise HTTPException(429, "Too many requests. Try again shortly.", headers={"Retry-After": str(seconds)})
        hits.append(current)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def cookie_name():
    return "tripwise_supabase_session" if supabase_auth.enabled() else COOKIE


def authenticate(request: Request):
    token = request.cookies.get(cookie_name())
    if not token:
        return None
    with engine.connect() as connection:
        return connection.execute(
            select(users.c.id, users.c.email).join(sessions, sessions.c.user_id == users.c.id)
            .where(sessions.c.digest == digest(token), sessions.c.expires_at > int(time.time()))
        ).mappings().one_or_none()


def require_user(user=Depends(authenticate)):
    if not user:
        raise HTTPException(401, "Sign in to use this feature.")
    return user


def set_session(connection, user_id, request, response):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    connection.execute(delete(sessions).where(sessions.c.expires_at <= now))
    current = request.cookies.get(cookie_name())
    if current:
        connection.execute(delete(sessions).where(sessions.c.digest == digest(current)))
    connection.execute(insert(sessions).values(digest=digest(token), user_id=user_id, expires_at=now + LIFETIME))
    response.set_cookie(
        cookie_name(), token, httponly=True, secure=os.getenv("TRIPWISE_SECURE_COOKIES") == "1",
        samesite="lax", max_age=LIFETIME, path="/",
    )


def sign_in_with_supabase(data, request, response, *, register=False):
    user = supabase_auth.sign_in(data.email.casefold(), data.password, register=register)
    if user is None:
        return {"confirmation_required": True}
    with engine.begin() as connection:
        try:
            existing = connection.scalar(select(users.c.id).where(users.c.id == user["id"]))
            if not existing:
                with connection.begin_nested():
                    connection.execute(insert(users).values(
                        **user, password_hash="!supabase", created_at=int(time.time()),
                    ))
        except IntegrityError as error:
            existing = connection.scalar(select(users.c.id).where(users.c.id == user["id"]))
            if not existing:
                raise HTTPException(409, "This email belongs to an existing TripWise account that needs migration.") from error
        set_session(connection, user["id"], request, response)
    return user


@router.post("/auth/register", status_code=201)
def register(data: Credentials, request: Request, response: Response):
    limit(request, "register", 8, 60)
    if supabase_auth.enabled():
        return sign_in_with_supabase(data, request, response, register=True)
    email = data.email.casefold()
    user_id = str(uuid4())
    hashed = PASSWORDS.hash(data.password)
    try:
        with engine.begin() as connection:
            connection.execute(insert(users).values(id=user_id, email=email, password_hash=hashed, created_at=int(time.time())))
            set_session(connection, user_id, request, response)
    except IntegrityError as error:
        raise HTTPException(409, "An account with that email already exists.") from error
    return {"id": user_id, "email": email}


@router.post("/auth/login")
def login(data: Credentials, request: Request, response: Response):
    limit(request, "login", 10, 60)
    if supabase_auth.enabled():
        return sign_in_with_supabase(data, request, response)
    with engine.begin() as connection:
        user = connection.execute(select(users).where(users.c.email == data.email.casefold())).mappings().one_or_none()
        try:
            PASSWORDS.verify(user["password_hash"] if user else DUMMY_HASH, data.password)
        except (InvalidHashError, VerifyMismatchError) as error:
            raise HTTPException(401, "Invalid email or password.") from error
        if not user:
            raise HTTPException(401, "Invalid email or password.")
        set_session(connection, user["id"], request, response)
    return {"id": user["id"], "email": user["email"]}


@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response):
    token = request.cookies.get(cookie_name())
    if token:
        with engine.begin() as connection:
            connection.execute(delete(sessions).where(sessions.c.digest == digest(token)))
    response.delete_cookie(cookie_name(), path="/")


@router.get("/users/me")
def me(user=Depends(require_user)):
    return dict(user)


@router.delete("/users/me", status_code=204)
def delete_account(response: Response, user=Depends(require_user)):
    if supabase_auth.enabled():
        supabase_auth.delete_user(user["id"])
    with engine.begin() as connection:
        connection.execute(delete(users).where(users.c.id == user["id"]))
    response.delete_cookie(cookie_name(), path="/")


def read_profile(user):
    if user:
        with engine.connect() as connection:
            profile = connection.scalar(select(preferences.c.data).where(preferences.c.user_id == user["id"]))
            if profile:
                return profile
    return Profile().model_dump()


@router.get("/users/preferences")
def get_preferences(user=Depends(require_user)):
    return read_profile(user)


@router.put("/users/preferences")
def put_preferences(profile: Profile, user=Depends(require_user)):
    data = profile.model_dump()
    with engine.begin() as connection:
        upsert(connection, preferences, {"user_id": user["id"], "data": data}, ["user_id"])
    return data


@router.delete("/users/preferences", status_code=204)
def delete_preferences(user=Depends(require_user)):
    with engine.begin() as connection:
        connection.execute(delete(preferences).where(preferences.c.user_id == user["id"]))
