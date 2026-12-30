"""Weather checkpoints along a route, and the risk summary built from them."""

from dataclasses import dataclass
from itertools import pairwise

from .geo import Point
from .risk import Conditions, RiskAssessment, RiskLevel
from .route import Route


@dataclass(frozen=True)
class Checkpoint:
    """A place where weather is sampled at the truck's arrival time.

    It speaks for the road from `from_mile` to `to_mile`: halfway to its
    neighbours on each side. Those stretches add up to the whole route.
    """

    mile: float
    from_mile: float
    to_mile: float
    point: Point
    eta: float  # Unix time

    @property
    def covered_miles(self) -> float:
        return self.to_mile - self.from_mile


@dataclass(frozen=True)
class AssessedCheckpoint:
    checkpoint: Checkpoint
    conditions: Conditions
    risk: RiskAssessment
    timezone: str


@dataclass(frozen=True)
class RiskSummary:
    miles: dict[RiskLevel, float]
    average: float  # Mile-weighted level: 0 is all Low, 4 is all No Travel
    worst: RiskLevel


def place_checkpoints(route: Route, interval_miles: float, departure: float) -> list[Checkpoint]:
    """Checkpoints at the origin, every `interval_miles`, and the destination."""
    miles = [0.0]
    # A last interval stop almost on top of the destination would add nothing.
    while miles[-1] + interval_miles < route.miles - 1:
        miles.append(miles[-1] + interval_miles)
    miles.append(route.miles)

    midpoints = [(a + b) / 2 for a, b in pairwise(miles)]
    return [
        Checkpoint(
            mile=mile,
            from_mile=start,
            to_mile=end,
            point=route.point_at(mile),
            eta=departure + route.seconds_at(mile),
        )
        for mile, start, end in zip(miles, [0.0, *midpoints], [*midpoints, route.miles])
    ]


def summarize(checkpoints: list[AssessedCheckpoint]) -> RiskSummary:
    miles = dict.fromkeys(RiskLevel, 0.0)
    for item in checkpoints:
        miles[item.risk.level] += item.checkpoint.covered_miles
    total = sum(miles.values())
    return RiskSummary(
        miles=miles,
        average=sum(level * covered for level, covered in miles.items()) / total,
        worst=max(item.risk.level for item in checkpoints),
    )
