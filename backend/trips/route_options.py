"""Finding three genuinely different routes.

Routing APIs treat alternatives as optional and often return only one or two.
The rest are found by routing through a place off to the side: first through
cities that make a natural detour, which keeps the truck on interstates, then,
for trips too short to have one, through a point beside the direct line.
"""

import math
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from itertools import batched

from .domain.geo import MILES_PER_DEGREE_LAT, Point, distance_miles, distance_to_path
from .domain.route import Route
from .hubs import HUBS
from .providers.base import MapsProvider

ROUTE_COUNT = 3
MAX_DETOUR_REQUESTS = 9
PARALLEL_REQUESTS = 3

MAX_TIME_RATIO = 1.5  # Against the fastest route
MIN_DISTINCT_SHARE = 0.15  # Share of a route's miles that no other option uses
SAME_ROAD_MILES = 2.0

MAX_HUB_DETOUR_RATIO = 1.3  # Straight-line distance through the hub against direct
SIDE_OFFSETS = (0.12, -0.12, 0.22, -0.22)  # Share of the trip's straight-line distance


def find_route_options(
    provider: MapsProvider, origin: Point, destination: Point, departure: float
) -> list[Route]:
    """Up to three routes, fastest first. Empty when no road connects the places."""
    options = provider.routes(origin, destination, departure)[:ROUTE_COUNT]
    if not options:
        return []

    detours = _detour_points(origin, destination, options)
    with ThreadPoolExecutor(PARALLEL_REQUESTS) as pool:
        for batch in batched(detours, PARALLEL_REQUESTS, strict=False):
            if len(options) == ROUTE_COUNT:
                break
            found = pool.map(
                lambda via: provider.route_via(origin, via, destination, departure), batch
            )
            for route in found:
                if route and len(options) < ROUTE_COUNT and _is_worthwhile(route, options):
                    options.append(route)
    return sorted(options, key=lambda route: route.seconds)


def _detour_points(origin: Point, destination: Point, existing: list[Route]) -> list[Point]:
    points = [*_hub_detours(origin, destination, existing), *_side_detours(origin, destination)]
    return points[:MAX_DETOUR_REQUESTS]


def _hub_detours(origin: Point, destination: Point, existing: list[Route]) -> list[Point]:
    """Cities worth routing through, smallest detour first."""
    direct = distance_miles(origin, destination)
    # Nearer to a known route than this and the detour would just rejoin it.
    clearance = max(15.0, direct * 0.06)
    candidates = []
    for hub in HUBS:
        from_origin, to_destination = distance_miles(origin, hub), distance_miles(hub, destination)
        ratio = (from_origin + to_destination) / direct if direct else math.inf
        if ratio > MAX_HUB_DETOUR_RATIO or min(from_origin, to_destination) < direct * 0.15:
            continue
        if all(distance_to_path(hub, route.path) > clearance for route in existing):
            candidates.append((ratio, hub))
    # Leave room for side detours, and don't spend requests on neighbouring cities.
    chosen: list[Point] = []
    for _, hub in sorted(candidates):
        if all(distance_miles(hub, other) > clearance * 2 for other in chosen):
            chosen.append(hub)
    return chosen[: MAX_DETOUR_REQUESTS - PARALLEL_REQUESTS]


def _side_detours(origin: Point, destination: Point) -> Iterator[Point]:
    """Points beside the middle of the direct line, on alternating sides."""
    middle = Point((origin.lat + destination.lat) / 2, (origin.lng + destination.lng) / 2)
    miles_per_degree_lng = MILES_PER_DEGREE_LAT * math.cos(math.radians(middle.lat))
    east = (destination.lng - origin.lng) * miles_per_degree_lng
    north = (destination.lat - origin.lat) * MILES_PER_DEGREE_LAT
    for offset in SIDE_OFFSETS:
        yield Point(
            middle.lat + east * offset / MILES_PER_DEGREE_LAT,
            middle.lng - north * offset / miles_per_degree_lng,
        )


def _is_worthwhile(route: Route, options: list[Route]) -> bool:
    fastest = min(option.seconds for option in options)
    if route.seconds > fastest * MAX_TIME_RATIO:
        return False
    return all(distinct_share(route, option) >= MIN_DISTINCT_SHARE for option in options)


def distinct_share(route: Route, other: Route) -> float:
    """Share of `route` that runs on different roads from `other`."""
    samples = route.points_every(route.miles / 60)
    apart = sum(distance_to_path(point, other.path) > SAME_ROAD_MILES for point in samples)
    return apart / len(samples)
