"""Requests to and responses from Google, against the documented formats."""

import json
import time

import pytest
import respx

from tests.helpers import encode_polyline
from trips.domain.geo import Point
from trips.errors import UpstreamError
from trips.providers.google import PLACES_URL, ROUTES_URL, GoogleMaps

A, B = Point(41.88, -87.63), Point(39.74, -104.99)
LINE = encode_polyline([A, B])


@pytest.fixture
def maps():
    return GoogleMaps("secret-key")


def route_json(**changes) -> dict:
    return {
        "description": "I-80 W and I-76 W",
        "duration": "7920s",
        "staticDuration": "7200s",
        "polyline": {"encodedPolyline": LINE},
        "legs": [
            {
                "steps": [
                    {"distanceMeters": 80467, "staticDuration": "3600s"},
                    {"staticDuration": "0s"},  # Google omits a distance of zero
                    {"distanceMeters": 80467, "staticDuration": "3600s"},
                ]
            }
        ],
    } | changes


@respx.mock
def test_asks_for_alternatives_and_applies_traffic(maps):
    call = respx.post(ROUTES_URL).respond(json={"routes": [route_json(), route_json()]})
    departure = time.time() + 86400
    routes = maps.routes(A, B, departure)

    request = call.calls.last.request
    body = json.loads(request.content)
    assert body["computeAlternativeRoutes"] is True
    assert body["travelMode"] == "DRIVE"
    assert body["departureTime"].endswith("Z")
    assert request.headers["X-Goog-Api-Key"] == "secret-key"
    assert "routes.polyline.encodedPolyline" in request.headers["X-Goog-FieldMask"]
    assert "secret-key" not in str(request.url)

    assert len(routes) == 2
    assert routes[0].name == "I-80 W and I-76 W"
    assert routes[0].miles == pytest.approx(100, abs=0.01)
    assert routes[0].seconds == pytest.approx(7920)  # 10% traffic delay spread over the steps


@respx.mock
def test_leaving_now_sends_no_departure_time(maps):
    call = respx.post(ROUTES_URL).respond(json={"routes": [route_json()]})
    maps.routes(A, B, time.time())
    assert "departureTime" not in json.loads(call.calls.last.request.content)


@respx.mock
def test_detours_pass_through_without_stopping(maps):
    call = respx.post(ROUTES_URL).respond(json={"routes": [route_json()]})
    assert maps.route_via(A, Point(41.26, -95.93), B, 0) is not None
    body = json.loads(call.calls.last.request.content)
    assert body["intermediates"][0]["via"] is True
    assert "computeAlternativeRoutes" not in body


@respx.mock
def test_no_route_found(maps):
    respx.post(ROUTES_URL).respond(json={})
    assert maps.routes(A, B, 0) == []
    assert maps.route_via(A, B, B, 0) is None


@respx.mock
def test_refused_key_gives_a_plain_error_without_details(maps):
    respx.post(ROUTES_URL).respond(403, json={"error": {"message": "API key not valid"}})
    with pytest.raises(UpstreamError) as error:
        maps.routes(A, B, 0)
    assert "key" not in str(error.value).lower()


@respx.mock
def test_places(maps):
    respx.post(f"{PLACES_URL}/places:autocomplete").respond(
        json={
            "suggestions": [
                {
                    "placePrediction": {
                        "placeId": "ChIJ123",
                        "structuredFormat": {
                            "mainText": {"text": "Denver"},
                            "secondaryText": {"text": "CO, USA"},
                        },
                    }
                }
            ]
        }
    )
    [place] = maps.suggest("denv", "session")
    assert (place.id, place.name, place.detail) == ("ChIJ123", "Denver", "CO, USA")

    respx.get(f"{PLACES_URL}/places/ChIJ123").respond(
        json={"location": {"latitude": 39.74, "longitude": -104.99}}
    )
    assert maps.locate("ChIJ123", "session") == B


def test_place_ids_cannot_reach_other_endpoints(maps):
    with pytest.raises(LookupError):
        maps.locate("../photos?x=1", "session")
