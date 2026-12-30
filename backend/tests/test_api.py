import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from tests.helpers import FakeMaps, make_forecast, make_route
from trips import planner, views
from trips.errors import UpstreamError

CHICAGO, DENVER = "41.88,-87.63", "39.74,-104.99"
CHICAGO_TIME = ZoneInfo("America/Chicago")


def path(lat: float) -> list[tuple[float, float]]:
    return [(41.88, -87.63), (lat, -96.0), (39.74, -104.99)]


@pytest.fixture
def weather(monkeypatch):
    """Weather per grid cell. Tests replace `weather.rule` to make it bad somewhere."""

    class Weather:
        rule = staticmethod(lambda cell: {})

    def fetch(cells, start, end):
        first = int(start // 3600) * 3600
        return {cell: make_forecast(first, hours=120, **Weather.rule(cell)) for cell in cells}

    monkeypatch.setattr(planner, "fetch_forecasts", fetch)
    return Weather


@pytest.fixture
def client(monkeypatch, weather):
    cache.clear()
    maps = FakeMaps(
        [
            make_route(path(41), miles=1000, mph=60, name="North"),
            make_route(path(39), miles=1050, mph=60, name="Middle"),
            make_route(path(36), miles=1150, mph=60, name="South"),
        ]
    )
    monkeypatch.setattr(views, "maps_provider", lambda: maps)
    monkeypatch.setattr(views, "timezone_at", lambda point: "America/Chicago")
    return APIClient()


def plan(client, **changes):
    body = {
        "origin": CHICAGO,
        "destination": DENVER,
        "departure": None,
        "load_lb": 42_000,
        "interval_miles": 50,
    } | changes
    return client.post("/api/plan", body, format="json")


def test_calm_weather_recommends_the_fastest_route(client):
    response = plan(client)
    assert response.status_code == 200
    data = response.json()
    assert [r["name"] for r in data["routes"]] == ["North", "Middle", "South"]
    assert data["recommendation"] == {
        "route_id": "1",
        "ranking": ["1", "2", "3"],
        "decided_by": "minutes",
    }
    route = data["routes"][0]
    assert route["miles_by_level"]["low"] == 1000
    assert route["checkpoints"][0]["eta"] == data["departure"]
    assert route["checkpoints"][-1]["eta"] - data["departure"] == pytest.approx(1000 * 60, abs=2)


def test_bad_weather_moves_the_recommendation_and_explains_why(client, weather):
    # 40 mph is High, raised to Severe by a load above 40,000 lb
    weather.rule = staticmethod(lambda cell: {"wind_mph": 40.0} if cell.lat > 40.4 else {})
    data = plan(client, load_lb=42_000).json()
    assert data["recommendation"]["route_id"] != "1"
    assert data["limits"]["wind"] == [25, 35, 35, 45]
    windy = [c for c in data["routes"][0]["checkpoints"] if c["level"] == "severe"]
    assert windy
    assert all(c["raised_by_load"] and c["causes"] == ["wind"] for c in windy)

    lighter = plan(client, load_lb=40_000).json()
    assert lighter["routes"][0]["miles_by_level"]["severe"] == 0
    assert lighter["routes"][0]["miles_by_level"]["high"] > 0


def test_no_route_is_recommended_when_all_are_no_travel(client, weather):
    weather.rule = staticmethod(lambda cell: {"wind_mph": 60.0})
    data = plan(client).json()
    assert data["recommendation"]["route_id"] is None
    assert len(data["recommendation"]["ranking"]) == 3


def test_heatmap_has_a_frame_for_every_hour_from_0_to_48(client):
    heatmap = plan(client).json()["heatmap"]
    for layer in ("wind", "rain", "snow"):
        assert len(heatmap[layer]) == 49
        assert all(len(frame) == len(heatmap["points"]) for frame in heatmap[layer])
    assert len(heatmap["points"]) <= planner.MAX_HEATMAP_CELLS + planner.MAX_CHECKPOINT_CELLS


def test_checkpoints_between_forecasts_are_blended_by_distance(client, weather, monkeypatch):
    weather.rule = staticmethod(lambda cell: {"wind_mph": round(-cell.lng, 1) / 4})
    every_one = plan(client).json()
    assert every_one["weather_every_miles"] == 50
    monkeypatch.setattr(planner, "MAX_CHECKPOINT_CELLS", 30)
    sparse = plan(client).json()
    assert sparse["weather_every_miles"] > 50
    for exact, blended in zip(every_one["routes"], sparse["routes"]):
        assert len(exact["checkpoints"]) == len(blended["checkpoints"])
        for a, b in zip(exact["checkpoints"], blended["checkpoints"]):
            assert a["wind_mph"] == pytest.approx(b["wind_mph"], abs=0.2)


def test_readings_are_never_shown_rounded_up_to_a_limit(client, weather):
    weather.rule = staticmethod(lambda cell: {"wind_mph": 34.97, "rain_in": 0.2499})
    checkpoint = plan(client).json()["routes"][0]["checkpoints"][0]
    assert checkpoint["level"] == "moderate"
    assert (checkpoint["wind_mph"], checkpoint["rain_in_hr"]) == (34.9, 0.249)


def test_departure_is_local_to_the_origin(client):
    local = (datetime.now(CHICAGO_TIME) + timedelta(days=1)).replace(tzinfo=None, microsecond=0)
    data = plan(client, departure=local.isoformat()).json()
    assert data["departure"] == round(local.replace(tzinfo=CHICAGO_TIME).timestamp())


@pytest.mark.parametrize(("days", "message"), [(-1, "already passed"), (11, "10 days ahead")])
def test_departure_must_be_within_the_forecast(client, days, message):
    local = (datetime.now(CHICAGO_TIME) + timedelta(days=days)).replace(tzinfo=None)
    response = plan(client, departure=local.isoformat())
    assert response.status_code == 400
    assert message in response.json()["departure"][0]


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"load_lb": -1}, "load_lb"),
        ({"load_lb": None}, "load_lb"),
        ({"interval_miles": 30}, "interval_miles"),
        ({"departure": "tomorrow"}, "departure"),
        ({"departure": "2026-12-30T08:00Z"}, "departure"),
        ({"origin": ""}, "origin"),
        ({"origin": "Denver"}, "origin"),
        ({"origin": "91,0"}, "origin"),
        ({"destination": CHICAGO}, "destination"),
    ],
)
def test_invalid_input_names_the_field(client, changes, field):
    response = plan(client, **changes)
    assert response.status_code == 400
    assert list(response.json()) == [field]


def test_missing_forecast_is_an_error_not_low_risk(client, weather):
    weather.rule = staticmethod(lambda cell: {"wind_mph": [None] * 120})
    response = plan(client)
    assert response.status_code == 502
    assert "forecast" in response.json()["detail"].lower()


def test_upstream_failure_is_reported(client, monkeypatch):
    def fail(*args):
        raise UpstreamError("The weather service can't be reached. Try again shortly.")

    monkeypatch.setattr(planner, "fetch_forecasts", fail)
    response = plan(client)
    assert (response.status_code, response.json()["detail"]) == (
        502,
        "The weather service can't be reached. Try again shortly.",
    )


def test_planning_is_rate_limited(client):
    statuses = [plan(client, load_lb=-1).status_code for _ in range(16)]
    assert statuses == [400] * 15 + [429]


def test_config_exposes_only_the_browser_key(client):
    response = client.get("/api/config")
    assert response.json()["map_style"].endswith("key=browser-key")
    assert "server-key" not in response.content.decode()


def test_health(client):
    started = time.time()
    assert client.get("/api/health").json() == {"status": "ok"}
    assert time.time() - started < 1


def test_place_searches_can_be_cached_but_errors_and_plans_cannot(client):
    assert "s-maxage" in client.get("/api/places?q=denver")["Cache-Control"]
    assert "Cache-Control" not in client.get("/api/places?q=d")
    assert "Cache-Control" not in plan(client)
