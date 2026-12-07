from backend.app.world_map import nearest_city


def test_world_map_returns_catalog_details_for_paris():
    result = nearest_city(48.8566, 2.3522)
    assert result["city"].name == "Paris"
    assert result["city"].country_code == "FR"
    assert result["city"].catalog_id == "paris"
    assert result["details"]["activities"]
    assert result["distance_km"] <= 3


def test_world_map_finds_cities_beyond_the_catalog():
    result = nearest_city(-22.9068, -43.1729)
    assert result["city"].name == "Rio de Janeiro"
    assert result["city"].country_code == "BR"
    assert result["population"] > 0
    assert result["source"].startswith("https://www.geonames.org/")


def test_ocean_click_returns_nearest_indexed_city_with_distance():
    result = nearest_city(-40, -130)
    assert result["city"].name
    assert result["distance_km"] > 500


def test_random_destination_excludes_current_city():
    from backend.app.world_map import random_destination
    from starlette.requests import Request

    request = Request({"type": "http", "client": ("test-random-map", 0)})
    first = random_destination(request, exclude="")
    second = random_destination(request, exclude=first["city"].catalog_id)
    assert first["details"]
    assert second["details"]
    assert first["city"].catalog_id != second["city"].catalog_id
