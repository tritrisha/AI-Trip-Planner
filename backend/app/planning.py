import os
from datetime import date

import httpx
from fastapi import HTTPException
from sqlalchemy import select

from .annapurna import abc_requested
from .database import destinations, engine
from .retrieval import retrieve
from .places import catalog_city, normalize
from .schemas import SearchRequest, TripRequest
from .treks import TREKS, apply_trek, named_trek, wants_trek

OPEN_METEO_SOURCE = "https://open-meteo.com/en/docs"
ROUTE_SOURCE = "https://openrouteservice.org/"


def destination(destination_id):
    with engine.connect() as connection:
        item = connection.scalar(select(destinations.c.data).where(destinations.c.id == destination_id))
    if not item:
        raise HTTPException(404, "Destination unavailable.")
    return item


def cost(daily, days, stay_per_night=None):
    lodging = stay_per_night if stay_per_night is not None else daily * 44 // 100
    return {
        "currency": "INR",
        "lodging": lodging * (days - 1),
        "food": daily * 28 // 100 * days,
        "local_transport": daily * 16 // 100 * days,
        "activities": (daily - daily * 44 // 100 - daily * 28 // 100 - daily * 16 // 100) * days,
    }


def verify(plan):
    scheduled = [slot for day in plan["schedule"] for slot in day.values() if slot not in {
        "Free time", "Dinner and rest", "Prepare for onward travel",
    }]
    if len({item.casefold().strip() for item in scheduled}) != len(scheduled):
        raise HTTPException(422, "Duplicate activities. Give repeated visits distinct descriptions.")
    if len(plan["schedule"]) != plan["days"]:
        raise HTTPException(422, "The schedule must cover every trip day.")
    if plan.get("end_date"):
        if not plan.get("start_date") or (date.fromisoformat(plan["end_date"]) - date.fromisoformat(plan["start_date"])).days + 1 != plan["days"]:
            raise HTTPException(422, "Travel dates must match the itinerary duration.")
    if plan.get("daily_budget") is None:
        return {**plan, "costs": None, "total": None}
    breakdown = cost(plan["daily_budget"], plan["days"], plan["stay_per_night"])
    plan["costs"] = breakdown
    plan["total"] = sum(value for key, value in breakdown.items() if key != "currency")
    if plan["total"] > plan["budget"]:
        raise HTTPException(422, f"The estimated local cost is ₹{plan['total']:,}, above this budget.")
    return plan


def draft(trip: TripRequest, profile, history):
    trekking = wants_trek(trip.query)
    route_name = named_trek(trip.query) if trekking else None
    if trip.destination_id:
        item = destination(trip.destination_id)
    elif trip.destination_city and trip.destination_city.catalog_id:
        item = destination(trip.destination_city.catalog_id)
    elif trip.destination_city:
        city = trip.destination_city
        schedule = [{"morning": "Free time", "afternoon": "Free time", "evening": "Dinner and rest"}
                    for _ in range(trip.days)]
        trek = apply_trek(schedule, None, city.name, trip.query, trip.start_date) if trekking else None
        return {
            **trip.model_dump(mode="json"),
            "destination": city.name, "country": city.country, "destination_id": None,
            "schedule": schedule, "trek": trek, "sources": [trek["source"]] if trek and trek.get("source") else [],
            "costs": None, "total": None,
            "assumptions": ["Local costs are unavailable for this city. Confirm activity and transport prices separately."],
        }
    elif route_name:
        item = destination(route_name)
    else:
        candidates = retrieve(SearchRequest(
            query=trip.query[:500], region=trip.region, budget=trip.budget, days=trip.days,
            limit=60 if trekking else 1, personalize=True,
        ), profile, history)["results"]
        if not candidates:
            raise HTTPException(422, "No matching destination fits the requested duration and local budget.")
        item = next((candidate for candidate in candidates if candidate["id"] in TREKS), candidates[0]) if trekking else candidates[0]
    identified_city = catalog_city(item["id"])
    query = normalize(trip.query)
    preferred = {name: position for position, name in enumerate(profile.get("activity_order", []))}
    query_words = set(query.split()) - {"a", "an", "to", "in", "the", "i", "want", "and", "with", "of"}
    activities = iter(sorted(item["activities"], key=lambda activity: (
        normalize(activity) not in query,
        preferred.get(activity, len(preferred)),
        -len(query_words.intersection(normalize(activity).split())),
    )))
    schedule = []
    for day in range(trip.days):
        schedule.append({
            "morning": next(activities, "Free time"),
            "afternoon": next(activities, "Free time") if profile.get("pace") != "relaxed" else "Free time",
            "evening": "Prepare for onward travel" if day == trip.days - 1 else "Dinner and rest",
        })
    trek = apply_trek(schedule, item["id"], item["name"], trip.query, trip.start_date) if trekking else None
    sources = [item["source"]] + ([trek["source"]] if trek and trek.get("source") else [])
    assumptions = [
        "Local estimates per person. Intercity transport, live availability, and booking prices are excluded.",
        "Check opening hours, local transfers and permits before travelling.",
    ]
    if trek:
        assumptions.append("Trek guides, permits, gear hire and trailhead transfers need separate quotes.")
    daily_budget = item["daily_budget"]
    if abc_requested(trip.query):
        daily_budget = None
        assumptions[0] = "Get a separate trek quote for guiding, permits, lodges, meals and road transfers. The city budget estimate does not apply."
    return verify({
        **trip.model_dump(mode="json"), "destination_id": item["id"], "destination": item["name"], "country": item["country"],
        "destination_city": identified_city.model_dump(mode="json") if identified_city else None,
        "daily_budget": daily_budget, "schedule": schedule, "sources": sources, "trek": trek,
        "food_preferences": profile.get("food", ""), "accommodation": profile.get("accommodation", ""),
        "transportation": profile.get("transportation", ""),
        "assumptions": assumptions,
    })


def get_weather(item):
    if item["latitude"] is None:
        return {"status": "unavailable", "reason": "Destination coordinates are unavailable."}
    try:
        response = httpx.get("https://api.open-meteo.com/v1/forecast", params={
            "latitude": item["latitude"], "longitude": item["longitude"],
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "timezone": "Asia/Kolkata", "forecast_days": 5,
        }, timeout=5)
        response.raise_for_status()
        return {"status": "forecast", "source": OPEN_METEO_SOURCE, "data": response.json()["daily"]}
    except (httpx.HTTPError, ValueError, KeyError):
        return {"status": "unavailable", "reason": "The weather service did not return a forecast."}


def get_route(origin, item):
    api_key = os.getenv("OPENROUTESERVICE_API_KEY")
    if not api_key or item["longitude"] is None:
        return {"status": "unavailable", "reason": "Routing key or destination coordinates are unavailable."}
    try:
        response = httpx.post("https://api.heigit.org/openrouteservice/v2/directions/driving-car/json",
                              headers={"Authorization": api_key}, json={
            "coordinates": [origin, [item["longitude"], item["latitude"]]],
        }, timeout=5)
        response.raise_for_status()
        summary = response.json()["routes"][0]["summary"]
        return {"status": "route", "source": ROUTE_SOURCE, "km": round(summary["distance"] / 1000, 1),
                "minutes": round(summary["duration"] / 60)}
    except (httpx.HTTPError, ValueError, KeyError, IndexError):
        return {"status": "unavailable", "reason": "The routing provider did not return a road route."}
