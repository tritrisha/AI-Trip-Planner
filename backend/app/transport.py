import os
from datetime import date, datetime
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Request
from pydantic import BaseModel, model_validator

from .accounts import limit
from .places import distance_km, nearest_airport, normalize, resolve_city
from .schemas import City

router = APIRouter(prefix="/transport", tags=["Transport"])
GOOGLE_FLIGHTS = "https://www.google.com/travel/flights"
INDIAN_RAILWAYS = "https://www.indianrail.gov.in/enquiry/FARE/FareEnquiry.jsp?locale=en"
RAIL_CORRIDORS = {
    ("agra", "delhi"): (450, 1450, INDIAN_RAILWAYS),
    ("delhi", "jaipur"): (550, 1900, INDIAN_RAILWAYS),
    ("delhi", "lucknow"): (650, 2200, INDIAN_RAILWAYS),
    ("delhi", "varanasi"): (750, 2800, INDIAN_RAILWAYS),
    ("amritsar", "delhi"): (650, 2000, INDIAN_RAILWAYS),
    ("delhi", "udaipur"): (750, 2700, INDIAN_RAILWAYS),
    ("bengaluru", "chennai"): (500, 1800, INDIAN_RAILWAYS),
    ("bengaluru", "mysuru"): (350, 1200, INDIAN_RAILWAYS),
    ("mumbai", "pune"): (350, 1300, INDIAN_RAILWAYS),
    ("ahmedabad", "mumbai"): (600, 2300, INDIAN_RAILWAYS),
    ("chennai", "kochi"): (750, 2400, INDIAN_RAILWAYS),
    ("kyoto", "tokyo"): (7000, 11000, "https://global.jr-central.co.jp/en/"),
    ("london", "paris"): (6500, 20000, "https://www.eurostar.com/"),
    ("barcelona", "madrid"): (2500, 10000, "https://www.renfe.com/es/en"),
}


class TransportRequest(BaseModel):
    origin: City
    destination: City
    start_date: date
    end_date: date | None = None

    @model_validator(mode="after")
    def check_dates_and_cities(self):
        if self.start_date < datetime.now(ZoneInfo("Asia/Kolkata")).date():
            raise ValueError("Choose a departure date today or later.")
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("Return date must be on or after departure.")
        if (normalize(self.origin.name) == normalize(self.destination.name)
                and self.origin.country_code == self.destination.country_code):
            raise ValueError("Choose different starting and destination cities.")
        return self


def flight_link(request, origin_airport, destination_airport):
    origin = origin_airport["iata"] if origin_airport else request.origin.name
    destination = destination_airport["iata"] if destination_airport else request.destination.name
    query = f"Flights from {origin} to {destination} on {request.start_date.isoformat()}"
    if request.end_date:
        query += f" returning {request.end_date.isoformat()}"
    return GOOGLE_FLIGHTS + "?" + urlencode({"q": query, "curr": "INR"})


def live_flights(request, origin_airport, destination_airport):
    key = os.getenv("SERPAPI_API_KEY")
    if not key:
        return [], "Add SERPAPI_API_KEY to enable live flight quotes."
    if not origin_airport or not destination_airport:
        return [], "A nearby passenger airport lookup was unavailable for one of these cities."
    if origin_airport["iata"] == destination_airport["iata"]:
        return [], "The nearest airport is the same for both cities."
    parameters = {
        "engine": "google_flights", "departure_id": origin_airport["iata"],
        "arrival_id": destination_airport["iata"], "outbound_date": request.start_date.isoformat(),
        "type": 1 if request.end_date else 2, "currency": "INR", "hl": "en", "gl": "in", "adults": 1,
        "api_key": key,
    }
    if request.end_date:
        parameters["return_date"] = request.end_date.isoformat()
    try:
        response = httpx.get("https://serpapi.com/search.json", params=parameters, timeout=12)
        response.raise_for_status()
        data = response.json()
        if data.get("error"):
            return [], "The flight provider did not return a price for this search."
        offers = {}
        for result in (data.get("best_flights") or []) + (data.get("other_flights") or []):
            price = result.get("price")
            flights = result.get("flights") or []
            if not isinstance(price, int) or isinstance(price, bool) or price <= 0 or not flights:
                continue
            carrier = " + ".join(dict.fromkeys(flight["airline"] for flight in flights if flight.get("airline")))
            depart = flights[0].get("departure_airport", {}).get("time")
            arrive = flights[-1].get("arrival_airport", {}).get("time")
            offer = {"price_inr": price, "carrier": carrier, "stops": len(flights) - 1,
                     "departure": depart, "arrival": arrive}
            offers[(price, carrier, depart)] = offer
        ordered = sorted(offers.values(), key=lambda offer: offer["price_inr"])[:4]
        return ordered, "" if ordered else "The provider found no priced flight offers for these dates."
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        return [], "Live flight prices are temporarily unavailable."


def rail_options(request):
    labels = tuple(sorted(normalize(city.name).replace("new delhi", "delhi")
                          for city in (request.origin, request.destination)))
    bracket = RAIL_CORRIDORS.get(labels)
    if not bracket:
        domestic_india = request.origin.country_code == request.destination.country_code == "IN"
        return {"status": "unavailable", "options": [], "source": INDIAN_RAILWAYS if domestic_india else None,
                "message": "A rail fare estimate is unavailable for this route."}
    low, high, source = bracket
    legs = [{"date": request.start_date, "direction": "Outbound"}]
    if request.end_date:
        legs.append({"date": request.end_date, "direction": "Return"})
    return {
        "status": "estimate", "source": source, "options": [
            {**leg, "low_inr": low, "high_inr": high} for leg in legs
        ],
        "low_total_inr": low * len(legs), "high_total_inr": high * len(legs),
        "message": "Illustrative fare range per adult. Check the rail operator for actual date-specific prices and seats.",
    }


@router.post("/options")
def options(data: TransportRequest, request: Request):
    limit(request, "transport_search", 12, 60)
    origin = resolve_city(data.origin)
    destination = resolve_city(data.destination)
    origin_airport = nearest_airport(origin)
    destination_airport = nearest_airport(destination)
    offers, message = live_flights(data, origin_airport, destination_airport)
    estimate = {}
    if not offers and origin_airport and destination_airport and origin_airport["iata"] != destination_airport["iata"]:
        distance = distance_km(origin.latitude, origin.longitude, destination.latitude, destination.longitude)
        if distance >= 200:
            domestic = bool(origin.country_code and origin.country_code == destination.country_code)
            base, per_km = (2800, 1.5) if domestic else (7500, 2.5)
            low = round((base + distance * per_km) / 500) * 500
            high = round(low * 2.1 / 500) * 500
            legs = 2 if data.end_date else 1
            estimate = {"low_inr": low * legs, "high_inr": high * legs}
            message = "Distance-based budget estimate. Check Google Flights for real fares and availability on these dates."
    return {
        "start_date": data.start_date, "end_date": data.end_date, "currency": "INR",
        "flight": {
            "status": "live" if offers else "estimate" if estimate else "unavailable",
            **estimate,
            "options": offers, "message": message, "source": flight_link(data, origin_airport, destination_airport),
            "origin_airport": origin_airport, "destination_airport": destination_airport,
            "trip_type": "round_trip" if data.end_date else "one_way",
        },
        "train": rail_options(data),
    }
