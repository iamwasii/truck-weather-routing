"""A driving route: where the truck is, and when, at any mile."""

import math
from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass
from functools import cached_property
from itertools import accumulate, pairwise

from .geo import MILES_PER_DEGREE_LAT, Point, decode_polyline, distance_miles

# Routing APIs return car travel times. Heavy trucks are commonly governed to
# about this speed, so no step may be driven faster.
TRUCK_MAX_MPH = 65

# A route that drives more than this much road twice has gone somewhere and back.
MAX_RETRACED_MILES = 1.0
SAME_ROAD_MILES = 0.15  # Opposite carriageways are well within this
SAMPLE_MILES = 0.25


@dataclass(frozen=True)
class Step:
    miles: float
    seconds: float


@dataclass(frozen=True)
class Route:
    name: str
    polyline: str
    steps: tuple[Step, ...]

    @classmethod
    def for_truck(cls, name: str, polyline: str, car_steps: list[Step]) -> Route:
        """Build a route from a car router's steps, holding each to truck speed."""
        steps = tuple(
            Step(step.miles, max(step.seconds, step.miles / TRUCK_MAX_MPH * 3600))
            for step in car_steps
            if step.miles > 0
        )
        if not steps:
            raise ValueError("A route needs at least one step with a distance")
        return cls(name, polyline, steps)

    @cached_property
    def miles(self) -> float:
        return self._step_miles[-1]

    @cached_property
    def seconds(self) -> float:
        return self._step_seconds[-1]

    @cached_property
    def path(self) -> list[Point]:
        return decode_polyline(self.polyline)

    def seconds_at(self, mile: float) -> float:
        """Driving time from departure to a mile, using each step's own speed."""
        return _interpolate(mile, self._step_miles, self._step_seconds)

    def point_at(self, mile: float) -> Point:
        """Position at a mile.

        The polyline is simplified, so it measures slightly shorter than the
        road. Positions are matched by fraction of the route rather than miles.
        """
        along = mile / self.miles * self._path_miles[-1]
        return self._path_point(along)

    def points_every(self, miles: float) -> list[Point]:
        """Evenly spaced points, always including both ends."""
        count = max(1, round(self.miles / miles))
        return [self.point_at(self.miles * i / count) for i in range(count + 1)]

    def turn_back_start(self) -> Point | None:
        """Where the truck first leaves the through road to drive somewhere and back.

        Found by looking for road that is driven twice. None when there is
        less than `MAX_RETRACED_MILES` of it.
        """
        seen: dict[tuple[int, int], list[tuple[float, Point]]] = defaultdict(list)
        size = SAME_ROAD_MILES / MILES_PER_DEGREE_LAT
        first_pass: list[float] = []
        for i in range(int(self._path_miles[-1] / SAMPLE_MILES) + 1):
            mile = i * SAMPLE_MILES
            point = self._path_point(mile)
            shrink = math.cos(math.radians(point.lat))
            row, column = math.floor(point.lat / size), math.floor(point.lng * shrink / size)
            earlier = [
                passed
                for r in (row - 1, row, row + 1)
                for c in (column - 1, column, column + 1)
                for passed, place in seen.get((r, c), ())
                if mile - passed > 1 and distance_miles(point, place) < SAME_ROAD_MILES
            ]
            if earlier:
                first_pass.append(min(earlier))
            seen[row, column].append((mile, point))
        if len(first_pass) * SAMPLE_MILES < MAX_RETRACED_MILES:
            return None
        return self._path_point(max(0.0, min(first_pass) - 1))

    def _path_point(self, along: float) -> Point:
        return Point(
            _interpolate(along, self._path_miles, self._path_lats),
            _interpolate(along, self._path_miles, self._path_lngs),
        )

    @cached_property
    def _path_lats(self) -> list[float]:
        return [p.lat for p in self.path]

    @cached_property
    def _path_lngs(self) -> list[float]:
        return [p.lng for p in self.path]

    @cached_property
    def _step_miles(self) -> list[float]:
        return list(accumulate((s.miles for s in self.steps), initial=0.0))

    @cached_property
    def _step_seconds(self) -> list[float]:
        return list(accumulate((s.seconds for s in self.steps), initial=0.0))

    @cached_property
    def _path_miles(self) -> list[float]:
        return list(accumulate((distance_miles(a, b) for a, b in pairwise(self.path)), initial=0.0))


def _interpolate(x: float, xs: list[float], ys: list[float]) -> float:
    """Linear interpolation over ascending `xs`, clamped to the ends."""
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    right = bisect_left(xs, x)
    left = right - 1
    t = (x - xs[left]) / (xs[right] - xs[left])
    return ys[left] + t * (ys[right] - ys[left])
