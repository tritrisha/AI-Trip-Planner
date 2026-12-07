"""Authenticate TripWise accounts with Supabase Auth."""
import os
from uuid import UUID

import httpx
from fastapi import HTTPException


def enabled():
    return bool(os.getenv("SUPABASE_URL") or os.getenv("SUPABASE_PUBLISHABLE_KEY"))


def auth_request(method, path, *, payload=None, admin=False):
    base = os.getenv("SUPABASE_URL", "").rstrip("/")
    key_name = "SUPABASE_SECRET_KEY" if admin else "SUPABASE_PUBLISHABLE_KEY"
    key = os.getenv(key_name)
    if not base or not key:
        raise HTTPException(503, "Supabase Auth is missing required server configuration.")
    headers = {"apikey": key}
    if admin:
        headers["Authorization"] = f"Bearer {key}"
    try:
        return httpx.request(method, base + "/auth/v1" + path, headers=headers, json=payload, timeout=10)
    except httpx.RequestError as error:
        raise HTTPException(503, "Supabase Auth is temporarily unavailable.") from error


def sign_in(email, password, *, register=False):
    path = "/signup" if register else "/token?grant_type=password"
    result = auth_request("POST", path, payload={"email": email, "password": password})
    if result.status_code == 429:
        raise HTTPException(429, "Too many authentication requests. Try again shortly.")
    if result.status_code in (400, 401, 403, 422):
        if register:
            raise HTTPException(400, "Supabase could not create the account. Check your email and password.")
        if result.json().get("error_code") == "email_not_confirmed":
            raise HTTPException(401, "Confirm your email before signing in.")
        raise HTTPException(401, "Invalid email or password.")
    if not result.is_success:
        raise HTTPException(502, "Supabase Auth could not complete the request.")
    try:
        data = result.json()
        if register and not data.get("access_token"):
            return None
        return {"id": str(UUID(data["user"]["id"])), "email": data["user"]["email"].casefold()}
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise HTTPException(502, "Supabase Auth returned an invalid account.") from error


def delete_user(user_id):
    result = auth_request("DELETE", f"/admin/users/{user_id}", admin=True)
    if not result.is_success and result.status_code != 404:
        raise HTTPException(502, "Supabase Auth could not delete the account.")
