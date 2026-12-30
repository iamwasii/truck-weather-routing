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
    """Decode the encoded polyline format (precision 5)."""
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


def encode_polyline(points: list[Point]) -> str:
    """The reverse of `decode_polyline`."""
    out: list[str] = []
    previous = (0, 0)
    for point in points:
        current = (round(point.lat * 1e5), round(point.lng * 1e5))
        for new, old in zip(current, previous):
            value = (new - old) << 1
            value = ~value if value < 0 else value
            while value >= 0x20:
                out.append(chr((0x20 | (value & 0x1F)) + 63))
                value >>= 5
            out.append(chr(value + 63))
        previous = current
    return "".join(out)


def simplify(path: list[Point], max_error_miles: float) -> list[Point]:
    """Drop points that move the line by less than `max_error_miles`.

    Douglas-Peucker on short pieces, which keeps the cost in step with the
    length of the path. A cross-country route starts with some 40,000 points.
    """
    piece = 200
    kept: list[Point] = []
    for start in range(0, len(path) - 1, piece):
        kept += _simplify_piece(path[start : start + piece + 1], max_error_miles)[:-1]
    return [*kept, path[-1]]


def _simplify_piece(path: list[Point], max_error: float) -> list[Point]:
    shrink = math.cos(math.radians(path[0].lat))
    xy = [(p.lng * shrink * MILES_PER_DEGREE_LAT, p.lat * MILES_PER_DEGREE_LAT) for p in path]
    keep = {0, len(path) - 1}
    pending = [(0, len(path) - 1)]
    while pending:
        first, last = pending.pop()
        (ax, ay), (bx, by) = xy[first], xy[last]
        dx, dy = bx - ax, by - ay
        length_squared = dx * dx + dy * dy
        worst, farthest = max_error, None
        for i in range(first + 1, last):
            px, py = xy[i][0] - ax, xy[i][1] - ay
            t = min(1.0, max(0.0, (px * dx + py * dy) / length_squared)) if length_squared else 0
            error = math.hypot(px - t * dx, py - t * dy)
            if error > worst:
                worst, farthest = error, i
        if farthest is not None:
            keep.add(farthest)
            pending += [(first, farthest), (farthest, last)]
    return [path[i] for i in sorted(keep)]
