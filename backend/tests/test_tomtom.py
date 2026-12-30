"""Requests to and responses from TomTom, in the shape its API returns them."""

import time

import httpx
import pytest
import respx
from django.core.cache import cache

from trips.domain.geo import Point, decode_polyline, distance_to_path, encode_polyline, simplify
from trips.errors import UpstreamError
from trips.providers.tomtom import TomTom

A, B = Point(41.88, -87.63), Point(39.74, -104.99)
MIDDLE = Point(41.26, -95.93)
ROUTING = {"host": "api.tomtom.com", "path__startswith": "/routing/1/calculateRoute/"}
SEARCH = {"host": "api.tomtom.com", "path__startswith": "/search/2/search/"}


@pytest.fixture
def maps():
    cache.clear()
    return TomTom("secret-key")


def route_json() -> dict:
    def section(start: int, end: int, *roads: str) -> dict:
        numbers = [{"text": road} for road in roads]
        return {"startPointIndex": start, "endPointIndex": end, "roadNumbers": numbers}

    return {
        "legs": [{"encodedPolyline": encode_polyline([A, MIDDLE, B])}],
        "progress": [
            {"pointIndex": 0, "distanceInMeters": 0, "travelTimeInSeconds": 0},
            {"pointIndex": 1, "distanceInMeters": 80467, "travelTimeInSeconds": 3600},
            {"pointIndex": 2, "distanceInMeters": 160934, "travelTimeInSeconds": 10800},
        ],
        "sections": [section(0, 1, "I-80 W", "US-6 W"), section(1, 2, "I-76 W")],
    }


@respx.mock
def test_asks_for_truck_routes_at_the_whole_trucks_weight(maps):
    call = respx.get(**ROUTING).respond(json={"routes": [route_json(), route_json()]})
    routes = maps.routes(A, B, time.time() + 86400, load_lb=42_000)

    url = call.calls.last.request.url
    assert url.path.endswith("/41.88000,-87.63000:39.74000,-104.99000/json")
    assert url.params["travelMode"] == "truck"
    assert url.params["vehicleWeight"] == "34927"  # 42,000 lb and a 35,000 lb truck, in kg
    assert url.params["vehicleMaxSpeed"] == "105"  # 65 mph in km/h
    assert url.params["maxAlternatives"] == "4"
    assert url.params["departAt"].endswith("Z")

    assert len(routes) == 2
    assert routes[0].name == "I-80 and I-76"
    assert routes[0].miles == pytest.approx(100, abs=0.01)
    # Arrival times follow the timing along the route, not its average speed.
    assert routes[0].seconds_at(50) == pytest.approx(3600, abs=1)
    assert routes[0].seconds == 10800


@respx.mock
def test_leaving_now_sends_no_departure_time(maps):
    call = respx.get(**ROUTING).respond(json={"routes": [route_json()]})
    maps.routes(A, B, time.time(), 0)
    assert "departAt" not in call.calls.last.request.url.params


@respx.mock
def test_detours_pass_near_a_point_without_stopping(maps):
    call = respx.get(**ROUTING).respond(json={"routes": [route_json()]})
    assert maps.route_via(A, MIDDLE, B, 0, 0) is not None
    url = call.calls.last.request.url
    assert ":circle(41.26000,-95.93000,3000):" in url.path
    assert "maxAlternatives" not in url.params


@respx.mock
@pytest.mark.parametrize("code", ["NO_ROUTE_FOUND", "MAP_MATCHING_FAILURE"])
def test_no_route_found(maps, code):
    respx.get(**ROUTING).respond(400, json={"detailedError": {"code": code}})
    assert maps.routes(A, B, 0, 0) == []
    assert maps.route_via(A, B, B, 0, 0) is None


@respx.mock
def test_waits_and_tries_again_when_over_the_rate_limit(maps, monkeypatch):
    waits = []
    monkeypatch.setattr("trips.providers.tomtom.sleep", waits.append)
    call = respx.get(**ROUTING)
    call.side_effect = [httpx.Response(429), httpx.Response(200, json={"routes": [route_json()]})]
    assert len(maps.routes(A, B, 0, 0)) == 1
    assert 1 in waits

    call.side_effect = [httpx.Response(429), httpx.Response(429)]
    with pytest.raises(UpstreamError, match="request limit"):
        maps.routes(A, B, 0, 0)


@respx.mock
def test_refused_key_gives_a_plain_error_without_details(maps):
    respx.get(**ROUTING).respond(403, text="Developer Inactive: secret-key")
    with pytest.raises(UpstreamError) as error:
        maps.routes(A, B, 0, 0)
    assert "key" not in str(error.value).lower()


@respx.mock
def test_places_are_searched_once_a_day(maps):
    result = {
        "address": {"freeformAddress": "Denver, CO", "countryCode": "US"},
        "position": {"lat": 39.74, "lon": -104.99},
    }
    call = respx.get(**SEARCH).respond(json={"results": [result]})
    [place] = maps.suggest("denv")
    assert (place.id, place.name, place.detail) == ("39.74,-104.99", "Denver", "CO, US")
    assert maps.suggest(" Denv ") == [place]
    assert call.call_count == 1


@respx.mock
def test_search_text_cannot_reach_other_endpoints(maps):
    call = respx.get(host="api.tomtom.com").respond(json={"results": []})
    maps.suggest("../../routing/1?x=1")
    assert call.calls.last.request.url.raw_path.startswith(b"/search/2/search/..%2F..%2Frouting")


def test_simplified_lines_stay_on_the_road():
    path = [Point(40 + (i % 7) * 0.0001, -100 + i * 0.001) for i in range(1000)]
    path[500] = Point(40.05, path[500].lng)
    short = simplify(path, 0.02)
    assert len(short) < len(path) / 3
    assert (short[0], short[-1]) == (path[0], path[-1])
    assert path[500] in short
    assert all(distance_to_path(p, short) <= 0.021 for p in path)
    assert decode_polyline(encode_polyline(short)) == [pytest.approx(p) for p in short]
