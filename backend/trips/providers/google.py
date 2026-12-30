"""Google Maps Platform: Places API (New) and Routes API."""

import re
import time
from datetime import UTC, datetime
from typing import Any

from ..domain.geo import Point
from ..domain.route import Route, Step
from .base import PlaceSuggestion
from .http import request_json

PLACES_URL = "https://places.googleapis.com/v1"
ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
METERS_PER_MILE = 1609.344
REGIONS = ["us", "ca", "mx"]

ROUTE_FIELDS = ",".join(
    f"routes.{field}"
    for field in (
        "description",
        "duration",
        "staticDuration",
        "polyline.encodedPolyline",
        "legs.steps.distanceMeters",
        "legs.steps.staticDuration",
    )
)


class GoogleMaps:
    def __init__(self, api_key: str):
        self._api_key = api_key

    def suggest(self, query: str, session: str) -> list[PlaceSuggestion]:
        data = request_json(
            "place search",
            "POST",
            f"{PLACES_URL}/places:autocomplete",
            headers=self._headers(),
            json={"input": query, "sessionToken": session, "includedRegionCodes": REGIONS},
        )
        predictions = [s["placePrediction"] for s in data.get("suggestions", [])]
        return [
            PlaceSuggestion(
                id=p["placeId"],
                name=p["structuredFormat"]["mainText"]["text"],
                detail=p["structuredFormat"].get("secondaryText", {}).get("text", ""),
            )
            for p in predictions
        ]

    def locate(self, place_id: str, session: str) -> Point:
        if not re.fullmatch(r"[\w-]+", place_id):
            raise LookupError(place_id)
        data = request_json(
            "place search",
            "GET",
            f"{PLACES_URL}/places/{place_id}",
            headers=self._headers("location"),
            params={"sessionToken": session},
        )
        return Point(data["location"]["latitude"], data["location"]["longitude"])

    def routes(self, origin: Point, destination: Point, departure: float) -> list[Route]:
        return self._compute(origin, destination, departure, computeAlternativeRoutes=True)

    def route_via(
        self, origin: Point, via: Point, destination: Point, departure: float
    ) -> Route | None:
        intermediates = [{**_waypoint(via), "via": True}]
        routes = self._compute(origin, destination, departure, intermediates=intermediates)
        return routes[0] if routes else None

    def _compute(
        self, origin: Point, destination: Point, departure: float, **options: Any
    ) -> list[Route]:
        body = {
            "origin": _waypoint(origin),
            "destination": _waypoint(destination),
            "travelMode": "DRIVE",
            "routingPreference": "TRAFFIC_AWARE",
            **options,
        }
        # Google rejects departure times in the past; leaving it out means "now".
        if departure > time.time() + 60:
            body["departureTime"] = datetime.fromtimestamp(departure, UTC).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
        data = request_json(
            "routing service", "POST", ROUTES_URL, headers=self._headers(ROUTE_FIELDS), json=body
        )
        return [_parse_route(route) for route in data.get("routes", [])]

    def _headers(self, fields: str | None = None) -> dict[str, str]:
        headers = {"X-Goog-Api-Key": self._api_key}
        if fields:
            headers["X-Goog-FieldMask"] = fields
        return headers


def _waypoint(point: Point) -> dict[str, Any]:
    return {"location": {"latLng": {"latitude": point.lat, "longitude": point.lng}}}


def _seconds(duration: str) -> float:
    return float(duration.removesuffix("s"))


def _parse_route(data: dict[str, Any]) -> Route:
    # Steps only carry traffic-free times. Spread the route's traffic delay over them.
    static = _seconds(data["staticDuration"])
    traffic = _seconds(data["duration"]) / static if static else 1.0
    return Route.for_truck(
        name=data.get("description", ""),
        polyline=data["polyline"]["encodedPolyline"],
        car_steps=[
            Step(
                miles=step.get("distanceMeters", 0) / METERS_PER_MILE,
                seconds=_seconds(step.get("staticDuration", "0s")) * traffic,
            )
            for leg in data["legs"]
            for step in leg.get("steps", [])
        ],
    )
