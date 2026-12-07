from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from pydantic import ValidationError

from backend.app import places, transport
from backend.app.schemas import City, TripRequest


def upcoming(days):
    return datetime.now(ZoneInfo("Asia/Kolkata")).date() + timedelta(days=days)


def test_city_autocomplete_and_passenger_airports(monkeypatch):
    monkeypatch.setattr(places, "lookup_geonames", lambda *_: ())
    delhi = places.search_cities("Delh")[0]
    assert delhi.name == "Delhi"
    assert places.nearest_airport(delhi)["iata"] == "DEL"
    assert places.search_cities("Bangok")[0].name == "Bangkok"
    raw = City(name="Delhi", country_code="IN")
    assert places.resolve_city(raw).latitude is not None


def test_dates_drive_duration_and_validate_ranges():
    start, end = upcoming(5), upcoming(8)
    assert TripRequest(start_date=start, end_date=end).days == 4
    with pytest.raises(ValidationError):
        TripRequest(start_date=end, end_date=start)
    with pytest.raises(ValidationError):
        TripRequest(end_date=end)


def test_live_flights_and_train_return_options(monkeypatch):
    monkeypatch.setenv("SERPAPI_API_KEY", "test-key")
    start, end = upcoming(1), upcoming(4)
    trip = transport.TransportRequest(
        origin=City(name="Delhi", country_code="IN"),
        destination=City(name="Jaipur", country_code="IN"),
        start_date=start, end_date=end,
    )

    def flight_provider(url, params, timeout):
        assert url == "https://serpapi.com/search.json"
        assert params["type"] == 1
        assert params["currency"] == "INR"
        assert params["outbound_date"] == start.isoformat()
        assert params["return_date"] == end.isoformat()
        return httpx.Response(200, request=httpx.Request("GET", url), json={
            "best_flights": [{"price": 7200, "flights": [{"airline": "Fixture Air"}]}],
            "other_flights": [{"price": 6500, "flights": [{"airline": "Fixture Air"}]}],
        })

    monkeypatch.setattr(transport.httpx, "get", flight_provider)
    offers, message = transport.live_flights(trip, {"iata": "DEL"}, {"iata": "JAI"})
    assert not message
    assert [offer["price_inr"] for offer in offers] == [6500, 7200]
    rail = transport.rail_options(trip)
    assert rail["status"] == "estimate"
    assert [leg["date"] for leg in rail["options"]] == [start, end]
    assert rail["low_total_inr"] == sum(leg["low_inr"] for leg in rail["options"])
