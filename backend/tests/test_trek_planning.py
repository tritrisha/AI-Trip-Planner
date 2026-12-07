from backend.app import agent, planning
from backend.app.catalog import load_catalog
from backend.app.schemas import City, TripCreate, TripRequest


def test_described_trek_includes_trailhead_return_and_saved_metadata(monkeypatch):
    cities = {item["id"]: item for item in load_catalog()}
    monkeypatch.setattr(planning, "destination", cities.__getitem__)
    request = TripRequest(
        origin="Delhi", origin_city=City(name="Delhi"),
        destination_id="dharamshala", days=3,
    )
    result = agent.respond(
        "I want to do a trek from my hotel in McLeod Ganj.", request, None, {}, {},
    )["itinerary"]
    assert result["origin"] == "Delhi"
    assert result["destination"] == "Dharamshala"
    assert result["trek"]["name"] == "Triund Trek"
    assert "Gallu" in result["trek"]["trailhead"]
    assert "arranged ride" in result["trek"]["return_plan"]
    assert any("Triund Trek" in day["morning"] for day in result["schedule"])
    assert result["trek"]["source"] in result["sources"]
    stored = TripCreate.model_validate(result)
    assert stored.query.startswith("I want to do a trek")


def test_trek_unknown_area_returns_verification_steps():
    draft = planning.draft(
        TripRequest(destination_city=City(name="Oslo", country="Norway"), query="I want a trek"),
        {}, {},
    )
    assert draft["trek"]["status"] == "route_unverified"
    assert "source" not in draft["trek"]
    assert draft["total"] is None


def test_explicit_request_to_skip_hiking_does_not_add_a_trek(monkeypatch):
    cities = {item["id"]: item for item in load_catalog()}
    monkeypatch.setattr(planning, "destination", cities.__getitem__)
    draft = planning.draft(TripRequest(destination_id="manali", query="Avoid hiking"), {}, {})
    assert draft["trek"] is None


def test_abc_alias_builds_multiday_kathmandu_route(monkeypatch):
    cities = {item["id"]: item for item in load_catalog()}
    monkeypatch.setattr(planning, "destination", cities.__getitem__)
    trip = planning.draft(
        TripRequest(destination_id="kathmandu", origin="Delhi", query="I want to do abc trek", days=14),
        {}, {},
    )
    assert trip["trek"]["name"] == "Annapurna Base Camp (ABC) Trek"
    assert trip["trek"]["status"] == "multi_day_route"
    assert "Pokhara" in trip["schedule"][1]["morning"]
    assert "Annapurna Base Camp" in trip["schedule"][8]["morning"]
    assert "Descend" in trip["schedule"][8]["afternoon"]
    assert trip["total"] is None
    assert len(trip["trek"]["stages"]) == 14
    TripCreate.model_validate(trip)


def test_abc_typo_does_not_compress_short_route(monkeypatch):
    cities = {item["id"]: item for item in load_catalog()}
    monkeypatch.setattr(planning, "destination", cities.__getitem__)
    trip = planning.draft(
        TripRequest(destination_id="kathmandu", query="I want to do Annupurna Base Camp Trek", days=8), {}, {},
    )
    assert trip["trek"]["status"] == "needs_more_time"
    assert trip["trek"]["minimum_days"] == 14
    assert len(trip["schedule"]) == 8
