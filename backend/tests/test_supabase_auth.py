from uuid import uuid4

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from backend.app import accounts, database, main, supabase_auth, trip_searches


def test_supabase_confirmation_and_guest_history_import(monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    database.metadata.create_all(engine)
    monkeypatch.setattr(accounts, "engine", engine)
    monkeypatch.setattr(trip_searches, "engine", engine)
    monkeypatch.setenv("SUPABASE_URL", "https://project.example.test")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "test-key")
    monkeypatch.delenv("TRIPWISE_SECURE_COOKIES", raising=False)
    identities = {}

    def provider(method, url, *, headers, json, timeout):
        assert method == "POST"
        assert headers == {"apikey": "test-key"}
        email = json["email"]
        user = identities.setdefault(email, {"id": str(uuid4()), "email": email})
        assert url.startswith("https://project.example.test/auth/v1/")
        if url.endswith("/signup"):
            return httpx.Response(200, json=user)
        return httpx.Response(200, json={"user": user, "access_token": "test-token"})

    monkeypatch.setattr(supabase_auth.httpx, "request", provider)
    guest = {
        "id": str(uuid4()), "kind": "itinerary", "request": {"destination_id": "bir"},
        "updated_at": 1760000000000,
    }
    credentials = {"email": "member@example.com", "password": "test-only-password"}
    with TestClient(main.app) as member, TestClient(main.app) as other:
        assert member.post("/trip-searches/import", json=[guest]).status_code == 401
        assert member.post("/auth/register", json=credentials).json() == {"confirmation_required": True}
        assert member.get("/users/me").status_code == 401
        sign_in = member.post("/auth/login", json=credentials)
        assert sign_in.json() == identities[credentials["email"]]
        assert "tripwise_supabase_session=" in sign_in.headers["set-cookie"]
        for _ in range(2):
            imported = member.post("/trip-searches/import", json=[guest])
            assert imported.json() == {"imported_ids": [guest["id"]]}
        history = member.get("/trip-searches").json()["results"]
        assert len(history) == 1
        assert history[0]["request"]["destination_id"] == "bir"
        assert history[0]["updated_at"] == guest["updated_at"]

        assert other.post("/auth/login", json={**credentials, "email": "other@example.com"}).status_code == 200
        assert other.get("/trip-searches").json()["results"] == []
        assert other.delete("/trip-searches/" + history[0]["id"]).status_code == 404
        assert member.post("/auth/logout").status_code == 204
        assert member.get("/trip-searches").status_code == 401
        assert member.post("/auth/login", json=credentials).status_code == 200
        assert member.get("/trip-searches").json()["results"] == history
