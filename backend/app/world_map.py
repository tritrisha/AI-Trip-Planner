import csv
from functools import lru_cache
from math import asin, cos, radians, sin, sqrt
from pathlib import Path
from random import choice

from fastapi import APIRouter, Query, Request

from .accounts import limit
from .catalog import load_catalog
from .places import local_places, normalize
from .schemas import City

router = APIRouter(prefix="/map", tags=["World map"])
WORLD_CITIES = Path(__file__).resolve().parents[1] / "data/world_cities.tsv"
GEONAMES_SOURCE = "https://www.geonames.org/"


def unit_vector(latitude, longitude):
    lat, lon = radians(latitude), radians(longitude)
    scale = cos(lat)
    return scale * cos(lon), scale * sin(lon), sin(lat)


@lru_cache(maxsize=1)
def city_index():
    with WORLD_CITIES.open(encoding="utf-8") as cities:
        result = []
        for row in csv.DictReader(cities, delimiter="\t"):
            latitude, longitude = float(row["latitude"]), float(row["longitude"])
            result.append((unit_vector(latitude, longitude), row, latitude, longitude))
        return result


@lru_cache(maxsize=1)
def catalog_map():
    return {
        (normalize(city.name), city.country_code): city
        for city in local_places() if city.catalog_id
    }


@lru_cache(maxsize=1)
def curated_city_index():
    catalog = catalog_map()
    return [entry for entry in city_index()
            if (normalize(entry[1]["name"]), entry[1]["country_code"]) in catalog]


@lru_cache(maxsize=1)
def destination_details():
    return {item["id"]: item for item in load_catalog()}


def nearest_city(latitude, longitude):
    x, y, z = unit_vector(latitude, longitude)

    def point_score(item):
        a, b, c = item[0]
        return x * a + y * b + z * c

    def kilometers(entry):
        dot = max(-1.0, min(1.0, point_score(entry)))
        return 2 * 6371 * asin(sqrt((1 - dot) / 2))

    closest = max(city_index(), key=point_score)
    country = closest[1]["country_code"]
    curated_match = max((entry for entry in curated_city_index() if entry[1]["country_code"] == country),
                        key=point_score, default=None)
    # Prefer the nearby catalog city over its borough or suburb.
    if curated_match and kilometers(curated_match) <= 12:
        closest = curated_match
    return city_result(closest, kilometers(closest))


def city_result(entry, distance):
    _, row, lat, lon = entry
    key = (normalize(row["name"]), row["country_code"])
    curated = catalog_map().get(key)
    city = City(
        name=curated.name if curated else row["name"],
        country=curated.country if curated else row["country"],
        country_code=row["country_code"],
        admin=curated.admin if curated else "",
        latitude=lat, longitude=lon,
        catalog_id=curated.catalog_id if curated else None,
    )
    return {
        "city": city,
        "distance_km": round(distance),
        "population": int(row["population"]) or None,
        "details": destination_details().get(city.catalog_id),
        "source": GEONAMES_SOURCE + row["id"] + "/",
    }


@router.get("/destination")
def lookup_destination(request: Request, lat: float = Query(ge=-85.05, le=85.05),
                       lon: float = Query(ge=-180, le=180)):
    limit(request, "world_map", 100, 60)
    return nearest_city(lat, lon)


@router.get("/random")
def random_destination(request: Request, exclude: str = Query(default="", max_length=64)):
    limit(request, "world_map", 100, 60)
    entries = curated_city_index()
    catalog = catalog_map()
    choices = [entry for entry in entries
               if catalog[(normalize(entry[1]["name"]), entry[1]["country_code"])].catalog_id != exclude]
    return city_result(choice(choices or entries), 0)
