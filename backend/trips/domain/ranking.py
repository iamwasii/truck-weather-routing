"""Route recommendation.

The brief's order of preference is: fewest Severe miles, fewest High miles,
lowest average risk, shortest travel time.

It leaves out No Travel, and followed literally that would favour a route
through 60 mph wind because it has "0 Severe miles". So No Travel comes first
here: such a route ranks below every other and is never recommended.

Routes are compared on the rounded numbers shown to the driver (whole miles,
risk to two decimals, whole minutes). A difference too small to display is a tie
and falls through to the next criterion, which is what lets travel time decide
between routes of practically equal risk.
"""

from collections.abc import Callable
from dataclasses import dataclass

from .checkpoints import RiskSummary
from .risk import RiskLevel


@dataclass(frozen=True)
class Candidate:
    id: str
    seconds: float
    risk: RiskSummary

    def miles_at(self, level: RiskLevel) -> int:
        """Whole miles at a level. Any exposure counts as at least one mile."""
        miles = self.risk.miles[level]
        return max(1, round(miles)) if miles > 0 else 0

    @property
    def average_risk(self) -> float:
        return round(self.risk.average, 2)

    @property
    def minutes(self) -> int:
        return round(self.seconds / 60)


@dataclass(frozen=True)
class Criterion:
    key: str
    value: Callable[[Candidate], float]


CRITERIA = (
    Criterion("no_travel_miles", lambda c: c.miles_at(RiskLevel.NO_TRAVEL)),
    Criterion("severe_miles", lambda c: c.miles_at(RiskLevel.SEVERE)),
    Criterion("high_miles", lambda c: c.miles_at(RiskLevel.HIGH)),
    Criterion("average_risk", lambda c: c.average_risk),
    Criterion("minutes", lambda c: c.minutes),
)


@dataclass(frozen=True)
class Recommendation:
    ranking: list[str]
    recommended: str | None  # None when every route includes No Travel weather
    decided_by: str | None  # The first criterion separating the top two routes


def recommend(candidates: list[Candidate]) -> Recommendation:
    ranked = sorted(candidates, key=lambda c: [criterion.value(c) for criterion in CRITERIA])
    best = ranked[0]
    decided_by = None
    if len(ranked) > 1:
        runner_up = ranked[1]
        decided_by = next(
            (c.key for c in CRITERIA if c.value(best) != c.value(runner_up)),
            None,
        )
    return Recommendation(
        ranking=[c.id for c in ranked],
        recommended=None if best.miles_at(RiskLevel.NO_TRAVEL) else best.id,
        decided_by=decided_by,
    )
