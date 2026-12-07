import httpx
import pytest

from backend.app import agent
from backend.app.schemas import TripRequest


@pytest.mark.parametrize(("base_url", "expected_base"), [
    (None, "https://generativelanguage.googleapis.com/v1beta"),
    ("https://gateway.example.test/gemini/v1beta/", "https://gateway.example.test/gemini/v1beta"),
    ("https://gateway.example.test/", "https://gateway.example.test/v1beta"),
])
def test_gemini_tool_loop_uses_retrieved_destinations(monkeypatch, base_url, expected_base):
    if base_url is None:
        monkeypatch.delenv("BASE_URL", raising=False)
    else:
        monkeypatch.setenv("BASE_URL", base_url)
    monkeypatch.setenv("GEMINI_API_KEY", "fake-provider-key")
    monkeypatch.setenv("GEMINI_MODEL", "fixture-model")
    calls = []

    class Provider:
        def __init__(self, timeout):
            assert timeout == 8

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def post(self, url, headers, json):
            assert url == f"{expected_base}/models/fixture-model:generateContent"
            assert headers["x-goog-api-key"] == "fake-provider-key"
            calls.append(json)
            if len(calls) == 1:
                function = {"name": "search_destinations", "args": {"query": "mountains"}}
            else:
                parts = json["contents"][-1]["parts"]
                assert parts[0]["functionResponse"]["response"]["destinations"][0]["id"] == "bir"
                function = {"name": "propose_change", "args": {"destination_id": "bir"}}
            return httpx.Response(200, request=httpx.Request("POST", url), json={
                "candidates": [{"content": {"role": "model", "parts": [{"functionCall": function}]}}],
            })

    monkeypatch.setattr(agent.httpx, "Client", Provider)
    monkeypatch.setattr(agent, "retrieve", lambda *args: {
        "results": [{"id": "bir", "context": [{"text": "Bir", "source": "https://example.test"}]}],
    })
    proposal = agent.gemini("Plan a mountain trip", TripRequest(), None, {}, {})
    assert proposal.destination_id == "bir"
    assert len(calls) == 2


def test_ai_credit_chat_completions_tool_loop(monkeypatch):
    monkeypatch.setenv("BASE_URL", "https://aicreditapi.com/api/v1")
    monkeypatch.setenv("AICREDIT_API_KEY", "fixture-key")
    monkeypatch.setenv("LLM_MODEL", "fixture-model")
    calls = []

    class Provider:
        def __init__(self, timeout):
            assert timeout == 8

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def post(self, url, headers, json):
            assert url == "https://aicreditapi.com/api/v1/chat/completions"
            assert headers["Authorization"] == "Bearer fixture-key"
            calls.append(json)
            if len(calls) == 1:
                name, args = "search_destinations", '{"query":"mountains"}'
            else:
                assert json["messages"][-1]["role"] == "tool"
                assert json["messages"][-1]["tool_call_id"] == "call-1"
                name, args = "propose_change", '{"destination_id":"bir"}'
            return httpx.Response(200, request=httpx.Request("POST", url), json={
                "choices": [{"message": {"content": None, "tool_calls": [
                    {"id": f"call-{len(calls)}", "type": "function",
                     "function": {"name": name, "arguments": args}},
                ]}}],
            })

    monkeypatch.setattr(agent.httpx, "Client", Provider)
    monkeypatch.setattr(agent, "retrieve", lambda *args: {
        "results": [{"id": "bir", "context": [{"text": "Bir", "source": "https://example.test"}]}],
    })
    proposal = agent.compatible_chat("Plan a mountain trip", TripRequest(), None, {}, {})
    assert proposal.destination_id == "bir"
    assert len(calls) == 2


def test_description_extracts_cities_dates_and_inr_budget():
    request = agent.described_trip(
        "Plan a 3-day trip to Jaipur from Delhi under ₹15k between 2027-02-08 and 2027-02-11.",
        TripRequest(origin="Mumbai"),
    )
    assert request.destination_id == "jaipur"
    assert request.origin_city.name == "Delhi"
    assert request.days == 4
    assert request.budget == 15000
    assert request.end_date.isoformat() == "2027-02-11"


def test_ai_schedule_uses_description_and_verified_trek(monkeypatch):
    from backend.app.catalog import load_catalog
    from backend.app import planning

    cities = {item["id"]: item for item in load_catalog()}
    monkeypatch.setattr(planning, "destination", cities.__getitem__)
    monkeypatch.setattr(agent, "destination", cities.__getitem__)
    monkeypatch.setenv("LLM_API_FORMAT", "openai")
    monkeypatch.setenv("BASE_URL", "https://gateway.example.test/v1")
    monkeypatch.setenv("LLM_API_KEY", "fixture-key")
    monkeypatch.setenv("LLM_MODEL", "fixture-model")
    request = TripRequest(destination_id="dharamshala", origin="Delhi", days=2)
    description = "I want a relaxed trek with no extra evening activities."

    class Provider:
        def __init__(self, timeout):
            assert timeout == 18
            self.attempts = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def post(self, url, headers, json):
            import json as codec

            evidence = codec.loads(json["messages"][1]["content"])
            assert evidence["description"] == description
            assert evidence["days"] == 2
            assert evidence["origin"] == "Delhi"
            assert evidence["trek"]["name"] == "Triund Trek"
            assert evidence["trek_day"] == 2
            assert evidence["pace"] == "relaxed"
            self.attempts += 1
            if self.attempts == 2:
                assert "wrong day count" in json["messages"][0]["content"]
            days = [
                {"morning": "Arrive and get settled in Dharamshala.", "afternoon": "Check Gallu access and pack.",
                 "evening": "Rest at your accommodation."},
                {"morning": "Start at Gallu for a relaxed hike up Triund.", "afternoon": "Descend to Gallu and return to town.",
                 "evening": "Leave the final evening free to recover."},
            ]
            if self.attempts == 1:
                days = days[:1]
            return httpx.Response(200, request=httpx.Request("POST", url), json={
                "choices": [{"message": {"content": codec.dumps({"days": days})}}],
            })

    from backend.app.schedule_cache import ScheduleCache

    monkeypatch.setattr(agent.httpx, "Client", Provider)
    monkeypatch.setattr(agent, "schedule_cache", ScheduleCache())
    response = agent.respond(description, request, None, {}, {}, account_id="member")
    assert response["mode"] == "openai"
    assert response["itinerary"]["schedule_origin"] == "ai"
    assert response["itinerary"]["schedule"][1]["evening"] == "Leave the final evening free to recover."
    assert response["itinerary"]["trek"]["name"] == "Triund Trek"

    def unexpected_provider(*args, **kwargs):
        raise AssertionError("A cache hit should bypass the LLM provider")

    monkeypatch.setattr(agent.httpx, "Client", unexpected_provider)
    assert agent.respond(description, request, None, {}, {}, account_id="member") == response


def test_invalid_ai_schedule_falls_back_to_local(monkeypatch):
    from backend.app.catalog import load_catalog
    from backend.app import planning

    cities = {item["id"]: item for item in load_catalog()}
    monkeypatch.setattr(planning, "destination", cities.__getitem__)
    monkeypatch.setattr(agent, "generate_schedule", lambda *args, **kwargs: None)
    response = agent.respond("Spend the afternoons sightseeing.", TripRequest(destination_id="jaipur"), None, {}, {})
    assert response["mode"] == "local"
    assert response["itinerary"]["schedule_origin"] == "local"
