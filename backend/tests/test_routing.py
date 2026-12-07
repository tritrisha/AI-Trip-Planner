from backend.app import planning


def test_route_uses_current_heigit_endpoint(monkeypatch):
    monkeypatch.setenv("OPENROUTESERVICE_API_KEY", "fixture-key")

    class RouteResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"routes": [{"summary": {"distance": 12000, "duration": 1800}}]}

    def post(url, *, headers, json, timeout):
        assert url == "https://api.heigit.org/openrouteservice/v2/directions/driving-car/json"
        assert headers == {"Authorization": "fixture-key"}
        assert json == {"coordinates": [[77.2, 28.6], [76.7, 32.0]]}
        return RouteResponse()

    monkeypatch.setattr(planning.httpx, "post", post)
    result = planning.get_route([77.2, 28.6], {"longitude": 76.7, "latitude": 32.0})
    assert (result["status"], result["km"], result["minutes"]) == ("route", 12, 30)
