"""Keyless provider for development: OSRM's demo server and Open-Meteo place search.

Runs the whole app without a Google key. The OSRM demo server is not meant for
production traffic, and settings refuse this provider outside debug mode.
"""

from collections import defaultdict
from typing import Any

from ..domain.geo import Point
from ..domain.route import Route, Step
from .base import PlaceSuggestion
from .http import request_json

OSRM_URL = "https://router.project-osrm.org/route/v1/driving"
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
METERS_PER_MILE = 1609.344
COUNTRIES = {"US", "CA", "MX"}


class OpenDataMaps:
    def suggest(self, query: str, session: str) -> list[PlaceSuggestion]:
        # This search matches place names only, not "Denver, CO".
        params = {"name": query.split(",")[0], "count": 20}
        data = request_json("place search", "GET", GEOCODING_URL, params=params)
        matches = [r for r in data.get("results", []) if r.get("country_code") in COUNTRIES]
        return [
            PlaceSuggestion(
                id=f"{r['latitude']},{r['longitude']}",
                name=r["name"],
                detail=", ".join(filter(None, (r.get("admin1"), r["country_code"]))),
            )
            for r in matches[:5]
        ]

    def locate(self, place_id: str, session: str) -> Point:
        try:
            lat, lng = map(float, place_id.split(","))
        except ValueError as error:
            raise LookupError(place_id) from error
        if not (-90 <= lat <= 90 and -180 <= lng <= 180):
            raise LookupError(place_id)
        return Point(lat, lng)

    def routes(self, origin: Point, destination: Point, departure: float) -> list[Route]:
        return self._compute([origin, destination], alternatives="3")

    def route_via(
        self, origin: Point, via: Point, destination: Point, departure: float
    ) -> Route | None:
        routes = self._compute([origin, via, destination], alternatives="false")
        return routes[0] if routes else None

    def _compute(self, stops: list[Point], alternatives: str) -> list[Route]:
        coordinates = ";".join(f"{p.lng:.5f},{p.lat:.5f}" for p in stops)
        params = {"alternatives": alternatives, "steps": "true", "overview": "simplified"}
        data = request_json("routing service", "GET", f"{OSRM_URL}/{coordinates}", params=params)
        return [_parse_route(route) for route in data["routes"]]


def _parse_route(data: dict[str, Any]) -> Route:
    steps = [step for leg in data["legs"] for step in leg["steps"]]
    return Route.for_truck(
        name=_name(steps),
        polyline=data["geometry"],
        car_steps=[Step(s["distance"] / METERS_PER_MILE, s["duration"]) for s in steps],
    )


def _name(steps: list[dict[str, Any]]) -> str:
    """Name a route after the two roads it follows for longest, in driving order."""
    distances: dict[str, float] = defaultdict(float)
    for step in steps:
        if road := step.get("ref", "").split(";")[0].strip().replace(" ", "-", 1):
            distances[road] += step["distance"]
    longest = sorted(distances, key=distances.__getitem__, reverse=True)[:2]
    return " and ".join(road for road in distances if road in longest)
