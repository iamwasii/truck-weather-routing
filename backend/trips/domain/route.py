"""A driving route: where the truck is, and when, at any mile."""

from bisect import bisect_left
from dataclasses import dataclass
from functools import cached_property
from itertools import accumulate, pairwise

from .geo import Point, decode_polyline, distance_miles

# Routing APIs return car travel times. Heavy trucks are commonly governed to
# about this speed, so no step may be driven faster.
TRUCK_MAX_MPH = 65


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
        return Point(
            _interpolate(along, self._path_miles, [p.lat for p in self.path]),
            _interpolate(along, self._path_miles, [p.lng for p in self.path]),
        )

    def points_every(self, miles: float) -> list[Point]:
        """Evenly spaced points, always including both ends."""
        count = max(1, round(self.miles / miles))
        return [self.point_at(self.miles * i / count) for i in range(count + 1)]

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
