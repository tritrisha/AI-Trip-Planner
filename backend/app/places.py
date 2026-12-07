import csv
import math
import re
import time
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

import httpx
from fastapi import APIRouter, Query, Request

from .accounts import limit
from .catalog import load_catalog
from .schemas import City

router = APIRouter(prefix="/places", tags=["Places"])
GEOCODING = "https://geocoding-api.open-meteo.com/v1/search"

COUNTRY_CODES = {
    "India": "IN", "Nepal": "NP", "Sri Lanka": "LK", "Thailand": "TH", "Singapore": "SG",
    "Malaysia": "MY", "Indonesia": "ID", "Vietnam": "VN", "United Arab Emirates": "AE",
    "Japan": "JP", "Türkiye": "TR", "France": "FR", "Italy": "IT",
}
CITY_ALIASES = {
    "delhi": "new delhi", "bangalore": "bengaluru", "bombay": "mumbai", "calcutta": "kolkata",
    "madras": "chennai", "pondicherry": "puducherry",
}
MAJOR_CITIES = [
    ("Delhi", "India", "IN", 28.614, 77.209), ("Mumbai", "India", "IN", 19.076, 72.878),
    ("Bengaluru", "India", "IN", 12.972, 77.595), ("Chennai", "India", "IN", 13.083, 80.271),
    ("Kolkata", "India", "IN", 22.573, 88.364), ("Hyderabad", "India", "IN", 17.385, 78.487),
    ("Agra", "India", "IN", 27.176, 78.008), ("Jaipur", "India", "IN", 26.913, 75.787),
    ("Udaipur", "India", "IN", 24.585, 73.713), ("Varanasi", "India", "IN", 25.318, 82.974),
    ("Lucknow", "India", "IN", 26.847, 80.946), ("Pune", "India", "IN", 18.520, 73.857),
    ("Ahmedabad", "India", "IN", 23.023, 72.571), ("Kochi", "India", "IN", 9.931, 76.267),
    ("Mysuru", "India", "IN", 12.295, 76.639), ("Amritsar", "India", "IN", 31.634, 74.872),
    ("Kathmandu", "Nepal", "NP", 27.717, 85.324), ("Bangkok", "Thailand", "TH", 13.756, 100.502),
    ("Singapore", "Singapore", "SG", 1.352, 103.820), ("Kuala Lumpur", "Malaysia", "MY", 3.139, 101.687),
    ("Tokyo", "Japan", "JP", 35.676, 139.650), ("Kyoto", "Japan", "JP", 35.011, 135.768),
    ("Paris", "France", "FR", 48.857, 2.352), ("Rome", "Italy", "IT", 41.903, 12.496),
    ("London", "United Kingdom", "GB", 51.507, -0.128),
    ("Dubai", "United Arab Emirates", "AE", 25.205, 55.271),
    ("Madrid", "Spain", "ES", 40.417, -3.704), ("Barcelona", "Spain", "ES", 41.388, 2.170),
]


def normalize(value):
    folded = unicodedata.normalize("NFKD", value.casefold())
    return " ".join(re.findall(r"[a-z0-9]+", "".join(char for char in folded if not unicodedata.combining(char))))


@lru_cache(maxsize=1)
def local_places():
    places = {normalize(name): City(name=name, country=country, country_code=code,
                                    latitude=lat, longitude=lon)
              for name, country, code, lat, lon in MAJOR_CITIES}
    for item in load_catalog():
        key = normalize(item["name"])
        existing = places.get(key)
        places[key] = City(
            name=item["name"], country=item["country"], country_code=COUNTRY_CODES.get(item["country"], ""),
            admin=item["state"], catalog_id=item["id"],
            latitude=existing.latitude if existing else item["latitude"],
            longitude=existing.longitude if existing else item["longitude"],
        )
    return list(places.values())


def name_score(query, name):
    if name == query:
        return 3
    if name.startswith(query):
        return 2
    if query in name:
        return 1
    if len(query) < 3:
        return 0
    likeness = max(SequenceMatcher(None, query, name[:len(query)]).ratio(),
                   SequenceMatcher(None, query, name).ratio())
    return likeness if likeness >= 0.7 else 0


@lru_cache(maxsize=512)
def lookup_geonames(query, _cache_window):
    response = httpx.get(GEOCODING, params={"name": query, "count": 10, "language": "en"}, timeout=2.5)
    response.raise_for_status()
    return tuple(City(name=row["name"], admin=row.get("admin1", ""), country=row.get("country", ""),
                      country_code=row.get("country_code", ""), latitude=row["latitude"], longitude=row["longitude"])
                 for row in response.json().get("results", []) if row.get("feature_code", "").startswith("PPL"))


def search_cities(query):
    normalized = normalize(query)
    if not normalized:
        return []
    local_query = CITY_ALIASES.get(normalized, normalized)
    scored = []
    for item in local_places():
        name = normalize(item.name)
        score = max(name_score(normalized, name), name_score(local_query, CITY_ALIASES.get(name, name)))
        if score:
            scored.append((score, item))
    scored.sort(key=lambda item: (-item[0], item[1].name))
    candidates = [item for _, item in scored]
    if len(normalized) >= 3:
        try:
            remote = lookup_geonames(query, int(time.time()) // 3600)
        except (httpx.HTTPError, ValueError, KeyError):
            remote = ()
        seen = {(normalize(city.name), city.country_code) for city in candidates}
        candidates.extend(city for city in remote if (normalize(city.name), city.country_code) not in seen)
    return candidates[:12]


def resolve_city(city):
    if city.latitude is not None and city.longitude is not None:
        return city
    known = next((entry for entry in local_places()
                  if normalize(entry.name) == normalize(city.name) and entry.latitude is not None
                  and (not city.country_code or entry.country_code == city.country_code)), None)
    if known is not None:
        return known
    try:
        results = lookup_geonames(city.name, int(time.time()) // 3600)
    except (httpx.HTTPError, ValueError, KeyError):
        return city
    for result in results:
        if (normalize(result.name) == normalize(city.name)
                and (not city.country_code or result.country_code == city.country_code)):
            return result.model_copy(update={"catalog_id": city.catalog_id})
    return city


@router.get("/cities")
def cities(request: Request, q: str = Query(min_length=2, max_length=100)):
    limit(request, "city_search", 120, 60)
    return {"results": search_cities(q), "source": "https://open-meteo.com/en/docs/geocoding-api"}


def catalog_city(destination_id):
    return next((item for item in local_places() if item.catalog_id == destination_id), None)


@lru_cache(maxsize=1)
def airports():
    source = Path(__file__).resolve().parents[1] / "data/passenger_airports.tsv"
    with source.open(encoding="utf-8") as data:
        return list(csv.DictReader(data, delimiter="\t"))


def distance_km(latitude, longitude, other_latitude, other_longitude):
    lat, lon, other_lat, other_lon = map(math.radians, (latitude, longitude, other_latitude, other_longitude))
    value = math.sin((other_lat - lat) / 2) ** 2 + math.cos(lat) * math.cos(other_lat) * math.sin((other_lon - lon) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(min(1, max(0, value))))


def nearest_airport(city):
    if city.latitude is None or city.longitude is None:
        return None
    candidates = []
    for airport in airports():
        if city.country_code and airport["country_code"] != city.country_code:
            continue
        distance = distance_km(city.latitude, city.longitude, float(airport["latitude"]), float(airport["longitude"]))
        if distance <= 160:
            penalty = 0 if airport["type"] == "large_airport" else 35
            candidates.append((distance + penalty, distance, airport["iata"], airport))
    if not candidates:
        return None
    _, distance, _, result = min(candidates)
    return {"iata": result["iata"], "city": result["municipality"], "distance_km": round(distance)}
