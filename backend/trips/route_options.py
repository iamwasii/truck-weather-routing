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
from .errors import UpstreamError
from .hubs import HUBS
from .providers.base import MapsProvider

ROUTE_COUNT = 3
MAX_DETOUR_REQUESTS = 6
PARALLEL_REQUESTS = 3

MAX_TIME_RATIO = 1.5  # Against the fastest route
MIN_DISTINCT_SHARE = 0.15  # Share of a route's miles that no other option uses
# When that leaves fewer than three: first a more similar route, then a slower one.
RELAXED_LIMITS = ((MAX_TIME_RATIO, 0.04), (2.0, MIN_DISTINCT_SHARE))
SAME_ROAD_MILES = 2.0

MAX_HUB_DETOUR_RATIO = 1.3  # Straight-line distance through the hub against direct
SIDE_OFFSETS = (0.12, -0.12, 0.22, -0.22, 0.17, -0.17, 0.32, -0.32, 0.42)


def find_route_options(
    provider: MapsProvider, origin: Point, destination: Point, departure: float, load_lb: float
) -> list[Route]:
    """Up to three routes, fastest first. Empty when no road connects the places."""
    offered = provider.routes(origin, destination, departure, load_lb)
    if not offered:
        return []
    offered = [route for route in offered if not route.turn_back_start()] or offered
    options: list[Route] = []
    for route in offered:
        if len(options) < ROUTE_COUNT and (not options or _is_worthwhile(route, options)):
            options.append(route)

    similar = [route for route in offered if route not in options]
    detours = _detour_points(origin, destination, options)
    with ThreadPoolExecutor(PARALLEL_REQUESTS) as pool:
        for batch in batched(detours, PARALLEL_REQUESTS, strict=False):
            if len(options) == ROUTE_COUNT:
                break
            found = pool.map(
                lambda via: _detour(provider, origin, via, destination, departure, load_lb), batch
            )
            for route in found:
                if not route:
                    continue
                if len(options) < ROUTE_COUNT and _is_worthwhile(route, options):
                    options.append(route)
                else:
                    similar.append(route)
    # Water or mountains can leave no third road as good as we would like.
    for max_ratio, min_share in RELAXED_LIMITS:
        for route in sorted(similar, key=lambda route: route.seconds):
            if len(options) < ROUTE_COUNT and _is_worthwhile(route, options, max_ratio, min_share):
                options.append(route)
    return sorted(options, key=lambda route: route.seconds)


def _detour(
    provider: MapsProvider,
    origin: Point,
    via: Point,
    destination: Point,
    departure: float,
    load_lb: float,
) -> Route | None:
    """A route by way of a point, without any drive up a side road and back.

    When the point is off the through road, a second request goes by way of the
    junction instead. A detour is optional, so one that fails is skipped.
    """
    for _ in range(2):
        try:
            route = provider.route_via(origin, via, destination, departure, load_lb)
        except UpstreamError:
            return None
        if route is None:
            return None
        junction = route.turn_back_start()
        if junction is None:
            return route
        via = junction
    return None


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


def _is_worthwhile(
    route: Route,
    options: list[Route],
    max_ratio: float = MAX_TIME_RATIO,
    min_share: float = MIN_DISTINCT_SHARE,
) -> bool:
    fastest = min(option.seconds for option in options)
    if route.seconds > fastest * max_ratio:
        return False
    return all(distinct_share(route, option) >= min_share for option in options)


def distinct_share(route: Route, other: Route) -> float:
    """Share of `route` that runs on different roads from `other`."""
    samples = route.points_every(route.miles / 60)
    apart = sum(distance_to_path(point, other.path) > SAME_ROAD_MILES for point in samples)
    return apart / len(samples)
