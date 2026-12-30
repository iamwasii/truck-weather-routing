"""TomTom: truck routing and place search."""

from collections import defaultdict
from datetime import UTC, datetime
from itertools import accumulate, pairwise
from threading import Lock
from time import monotonic, sleep, time
from typing import Any
from urllib.parse import quote

from django.core.cache import cache

from ..domain.geo import Point, decode_polyline, distance_miles, encode_polyline, simplify
from ..domain.route import TRUCK_MAX_MPH, Route, Step
from ..errors import UpstreamError
from .base import PlaceSuggestion
from .http import request_json

API_URL = "https://api.tomtom.com"
COUNTRIES = "US,CA,MX"
SEARCH_CACHE_SECONDS = 24 * 3600
SECONDS_BETWEEN_REQUESTS = 0.25  # The free plan allows about five a second

METERS_PER_MILE = 1609.344
KG_PER_LB = 0.45359237

# A typical tractor and dry van. The form asks for the load, but roads and
# bridges are limited by what the whole truck weighs.
EMPTY_TRUCK_LB = 35_000

ALTERNATIVES = 4  # Besides the best route. Some are dropped as too slow or too similar.
VIA_RADIUS_METERS = 3000  # A detour may pass this close instead of touching the point
MAX_LINE_ERROR_MILES = 0.02

# TomTom's names for "there is no such route", as opposed to a fault.
NO_ROUTE_CODES = ("NO_ROUTE_FOUND", "MAP_MATCHING_FAILURE", "CANNOT_RESTORE_BASEROUTE")


class TomTom:
    def __init__(self, api_key: str):
        self._api_key = api_key
        self._turn = Lock()
        self._next_request = 0.0

    def suggest(self, query: str) -> list[PlaceSuggestion]:
        text = " ".join(query.lower().split())
        return cache.get_or_set(
            f"places:{quote(text, safe='')}", lambda: self._search(text), SEARCH_CACHE_SECONDS
        )

    def routes(
        self, origin: Point, destination: Point, departure: float, load_lb: float
    ) -> list[Route]:
        stops = [_position(origin), _position(destination)]
        return self._compute(stops, departure, load_lb, maxAlternatives=ALTERNATIVES)

    def route_via(
        self, origin: Point, via: Point, destination: Point, departure: float, load_lb: float
    ) -> Route | None:
        # A circle is passed through without stopping and can be missed by its radius.
        circle = f"circle({_position(via)},{VIA_RADIUS_METERS})"
        stops = [_position(origin), circle, _position(destination)]
        routes = self._compute(stops, departure, load_lb)
        return routes[0] if routes else None

    def _search(self, text: str) -> list[PlaceSuggestion]:
        data = self._get(
            "place search",
            f"/search/2/search/{quote(text, safe='')}.json",
            {
                "typeahead": "true",
                "countrySet": COUNTRIES,
                "idxSet": "Geo,PAD,Addr,Str",  # Places and addresses, not businesses
                "limit": 5,
            },
        )
        return [_parse_place(result) for result in data["results"]]

    def _compute(
        self, stops: list[str], departure: float, load_lb: float, **options: Any
    ) -> list[Route]:
        params = {
            "travelMode": "truck",
            "vehicleCommercial": "true",
            "vehicleWeight": round((load_lb + EMPTY_TRUCK_LB) * KG_PER_LB),
            "vehicleMaxSpeed": round(TRUCK_MAX_MPH * METERS_PER_MILE / 1000),
            "traffic": "true",
            "routeRepresentation": "encodedPolyline",
            "extendedRouteRepresentation": ["distance", "travelTime"],
            "sectionType": "importantRoadStretch",
            **options,
        }
        # TomTom rejects departure times in the past; leaving it out means "now".
        if departure > time() + 60:
            params["departAt"] = datetime.fromtimestamp(departure, UTC).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
        path = f"/routing/1/calculateRoute/{quote(':'.join(stops), safe=':,()')}/json"
        try:
            data = self._get("routing service", path, params)
        except UpstreamError as error:
            if any(code in error.body for code in NO_ROUTE_CODES):
                return []
            raise
        return [_parse_route(route) for route in data["routes"]]

    def _get(self, service: str, path: str, params: dict[str, Any]) -> Any:
        """Call TomTom, spacing requests out and trying again once if still too fast."""
        params = {"key": self._api_key, **params}
        for last_attempt in (False, True):
            with self._turn:
                start = max(monotonic(), self._next_request)
                self._next_request = start + SECONDS_BETWEEN_REQUESTS
            sleep(max(0.0, start - monotonic()))
            try:
                return request_json(service, "GET", API_URL + path, params=params)
            except UpstreamError as error:
                if last_attempt or not error.over_limit:
                    raise
                sleep(1)
        raise AssertionError("unreachable: the last attempt returns or raises")


def _position(point: Point) -> str:
    return f"{point.lat:.5f},{point.lng:.5f}"


def _parse_place(result: dict[str, Any]) -> PlaceSuggestion:
    address, position = result["address"], result["position"]
    # "Denver, CO", or "1600 Penn Avenue, Reading, PA 19610"
    name, _, detail = address["freeformAddress"].partition(", ")
    country = address.get("countryCode", "")
    return PlaceSuggestion(
        id=f"{position['lat']},{position['lon']}",
        name=name,
        detail=", ".join(filter(None, (detail, country))),
    )


def _parse_route(data: dict[str, Any]) -> Route:
    path = [point for leg in data["legs"] for point in decode_polyline(leg["encodedPolyline"])]
    # Distance and time from the start, at every few miles or change of speed.
    progress = data["progress"]
    return Route.for_truck(
        name=_name(data.get("sections", []), path),
        polyline=encode_polyline(simplify(path, MAX_LINE_ERROR_MILES)),
        steps=[
            Step(
                miles=(b["distanceInMeters"] - a["distanceInMeters"]) / METERS_PER_MILE,
                seconds=b["travelTimeInSeconds"] - a["travelTimeInSeconds"],
            )
            for a, b in pairwise(progress)
        ],
    )


def _name(sections: list[dict[str, Any]], path: list[Point]) -> str:
    """Name a route after the two roads it follows for longest, in driving order."""
    miles = list(accumulate((distance_miles(a, b) for a, b in pairwise(path)), initial=0.0))
    distances: dict[str, float] = defaultdict(float)
    for section in sections:
        if numbers := section.get("roadNumbers"):
            road = numbers[0]["text"].split(" ")[0]  # "I-45 S" is I-45 southbound
            distances[road] += miles[section["endPointIndex"]] - miles[section["startPointIndex"]]
    longest = sorted(distances, key=distances.__getitem__, reverse=True)[:2]
    return " and ".join(road for road in distances if road in longest)
