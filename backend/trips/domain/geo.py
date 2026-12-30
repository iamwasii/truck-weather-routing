"""Small geographic helpers. Distances are in miles, coordinates in degrees."""

import math
from itertools import pairwise
from typing import NamedTuple

EARTH_RADIUS_MILES = 3958.8
MILES_PER_DEGREE_LAT = math.pi * EARTH_RADIUS_MILES / 180


class Point(NamedTuple):
    lat: float
    lng: float


def distance_miles(a: Point, b: Point) -> float:
    lat_a, lat_b = math.radians(a.lat), math.radians(b.lat)
    half_lat = (lat_b - lat_a) / 2
    half_lng = math.radians(b.lng - a.lng) / 2
    h = math.sin(half_lat) ** 2 + math.cos(lat_a) * math.cos(lat_b) * math.sin(half_lng) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(h)))


def distance_to_path(point: Point, path: list[Point]) -> float:
    """Distance to the nearest point of a polyline.

    Projects onto a plane centred on `point`, which is accurate over the tens
    of miles this is used for and much faster than great-circle maths.
    """
    miles_per_degree_lng = MILES_PER_DEGREE_LAT * math.cos(math.radians(point.lat))
    xy = [
        ((p.lng - point.lng) * miles_per_degree_lng, (p.lat - point.lat) * MILES_PER_DEGREE_LAT)
        for p in path
    ]
    if len(xy) == 1:
        return math.hypot(*xy[0])
    nearest = math.inf
    for (ax, ay), (bx, by) in pairwise(xy):
        dx, dy = bx - ax, by - ay
        length_squared = dx * dx + dy * dy
        t = 0.0
        if length_squared:
            t = min(1.0, max(0.0, -(ax * dx + ay * dy) / length_squared))
        nearest = min(nearest, (ax + t * dx) ** 2 + (ay + t * dy) ** 2)
    return math.sqrt(nearest)


def decode_polyline(encoded: str) -> list[Point]:
    """Decode Google's encoded polyline format (precision 5)."""
    points: list[Point] = []
    values = [0, 0]
    index = 0
    while index < len(encoded):
        for axis in range(2):
            result = shift = 0
            while True:
                chunk = ord(encoded[index]) - 63
                index += 1
                result |= (chunk & 0x1F) << shift
                shift += 5
                if chunk < 0x20:
                    break
            values[axis] += ~(result >> 1) if result & 1 else result >> 1
        points.append(Point(values[0] / 1e5, values[1] / 1e5))
    return points
