import asyncio
from uuid import uuid4

import httpx
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from backend.app import accounts, database, expenses, groups, ingest, main, planning, retrieval, trip_searches


def test_member_and_planner_workflows(monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    for module in (database, accounts, expenses, groups, ingest, main, planning, retrieval, trip_searches):
        monkeypatch.setattr(module, "engine", engine)
    database.metadata.create_all(engine)
    assert ingest.ingest() == 76

    async def workflow():
        transport = httpx.ASGITransport(app=main.app)
        async with (
            httpx.AsyncClient(transport=transport, base_url="http://test") as member,
            httpx.AsyncClient(transport=transport, base_url="http://test") as other,
        ):
            assert (await member.get("/ready")).status_code == 200
            assert (await member.get("/users/me")).status_code == 401
            assert (await member.post("/search", headers={"Origin": "https://example.invalid"}, json={})).status_code == 403
            for client in (member, other):
                response = await client.post("/auth/register", json={
                    "email": f"{uuid4()}@example.test", "password": "test-only-password",
                })
                assert response.status_code == 201, response.text
                assert "HttpOnly" in response.headers["set-cookie"]
            assert (await member.put("/users/preferences", json={"interests": ["mountains"]})).status_code == 200
            assert (await member.put("/destinations/bir/history/saved")).status_code == 204
            assert (await member.get("/users/history")).json()["saved"] == ["bir"]
            assert (await other.get("/users/history")).json()["saved"] == []
            result = await member.post("/search", json={"query": "Taj Mahal", "method": "keyword"})
            assert result.json()["results"][0]["id"] == "agra"
            international = await member.post("/search", json={
                "query": "Tokyo", "region": "international", "method": "keyword",
            })
            assert international.json()["results"][0]["country"] == "Japan"
            domestic = await member.post("/search", json={
                "query": "Tokyo", "region": "india", "method": "keyword",
            })
            assert domestic.json()["results"] == []
            international_trip = await member.post("/itineraries/preview", json={
                "destination_id": "bangkok", "region": "international", "budget": 20000,
            })
            assert international_trip.json()["country"] == "Thailand"

            created_group = await member.post("/groups", json={"name": "Thailand friends"})
            assert created_group.status_code == 201, created_group.text
            group = created_group.json()
            group_path = "/groups/" + group["id"]
            assert (await other.get(group_path)).status_code == 404
            ledger_path = group_path + "/expenses"
            assert (await other.get(ledger_path)).status_code == 404
            assert (await other.post(group_path + "/notes", json={"place": "Wat Arun"})).status_code == 404
            link_data = {"album_url": "https://photos.app.goo.gl/example", "expense_url": "https://expenses.example.com/trip"}
            assert (await member.put(group_path + "/links", json=link_data)).status_code == 204
            assert (await member.put(group_path + "/links", json={"album_url": "https://example.com/album"})).status_code == 422
            join = await other.post("/groups/join", json={"invite": group["invite"]})
            assert join.status_code == 200 and not join.json()["is_owner"]
            assert (await other.post("/groups/join", json={"invite": group["invite"]})).status_code == 200
            shared = await other.get(group_path)
            assert shared.json()["album_url"] == link_data["album_url"]
            assert shared.json()["expense_url"] == link_data["expense_url"]
            assert shared.json()["member_count"] == 2
            ledger = (await member.get(ledger_path)).json()
            payer = next(person["id"] for person in ledger["people"] if person["is_you"])
            participants = [person["id"] for person in ledger["people"]]
            bill = {"description": "Dinner", "amount_paise": 120001, "payer_id": payer,
                    "participant_ids": participants}
            assert (await member.post(ledger_path, json={**bill, "payer_id": str(uuid4())})).status_code == 422
            saved_bill = await member.post(ledger_path, json=bill)
            assert saved_bill.status_code == 201, saved_bill.text
            other_bill = (await other.get(ledger_path)).json()["expenses"][0]
            assert other_bill["amount_paise"] == 120001 and not other_bill["can_remove"]
            path_bill = ledger_path + "/" + other_bill["id"]
            assert (await other.delete(path_bill)).status_code == 404
            assert (await member.delete(path_bill)).status_code == 204
            assert (await other.put(group_path + "/links", json={})).status_code == 403
            assert (await other.post(group_path + "/notes", json={"place": "Wat Arun", "note": "Visited at sunset."})).status_code == 201
            assert (await member.get(group_path)).json()["notes"][0]["place"] == "Wat Arun"
            assert (await member.post(group_path + "/invite")).status_code == 200
            assert (await other.post("/groups/join", json={"invite": group["invite"]})).status_code == 404

            assert (await member.post("/itineraries/preview", json={
                "destination_id": "bir", "days": 3, "budget": 100,
            })).status_code == 422
            history_input = {"kind": "description", "description": "Weekend in Jaipur", "request": {"budget": 15000}}
            stored = await member.post("/trip-searches", json=history_input)
            assert stored.status_code == 201, stored.text
            search_path = "/trip-searches/" + stored.json()["id"]
            assert (await other.get("/trip-searches")).json()["results"] == []
            assert (await other.put(search_path, json=history_input)).status_code == 404
            history_input["description"] = "Four days in Jaipur"
            edit = await member.put(search_path, json=history_input)
            assert edit.json()["description"] == "Four days in Jaipur"
            recent = (await member.get("/trip-searches")).json()["results"]
            assert len(recent) == 1 and recent[0]["id"] == stored.json()["id"]
            assert (await member.delete(search_path)).status_code == 204
            created = await member.post("/itineraries", json={"destination_id": "bir", "days": 3})
            assert created.status_code == 201, created.text
            plan = created.json()
            path = "/itineraries/" + plan["id"]
            assert (await other.get(path)).status_code == 404
            conversation = await member.post("/agent/chat", json={
                "message": "Reduce accommodation budget", "itinerary_id": plan["id"],
            })
            assert conversation.status_code == 200, conversation.text
            proposal = conversation.json()["itinerary"]
            assert proposal["total"] < plan["total"]
            patch = {"revision": plan["revision"], "stay_per_night": proposal["stay_per_night"]}
            changed = await member.patch(path, json=patch)
            assert changed.status_code == 200 and changed.json()["revision"] == 2
            assert (await member.patch(path, json=patch)).status_code == 409
            assert (await member.post(path + "/feedback", json={"rating": 5})).status_code == 201
            assert (await member.delete("/users/me")).status_code == 204
            assert (await member.get("/users/me")).status_code == 401

    asyncio.run(workflow())
    engine.dispose()
