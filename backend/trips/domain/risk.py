"""Weather risk rules.

Bands are continuous: a level starts at its lower bound, so 34.6 mph is still
Moderate and 35 mph is High. Where the brief's bands touch (0.25 in/hr is the
end of Moderate and the start of High) the higher level wins. The one exception
is No Travel for rain and snow, which the brief defines as strictly *more than*
1.00 and 3.0 in/hr.
"""

from dataclasses import dataclass
from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def key(self) -> str:
        return self.name.lower()

    @property
    def label(self) -> str:
        return self.name.replace("_", " ").title()


@dataclass(frozen=True)
class Conditions:
    """Weather at one place and time. Wind in mph, rain and snow in inches per hour."""

    wind_mph: float
    gust_mph: float
    rain_in_hr: float
    snow_in_hr: float

    def blend(self, other: Conditions, share: float) -> Conditions:
        """Conditions `share` of the way from here (0) to `other` (1)."""

        def mix(a: float, b: float) -> float:
            return a + (b - a) * share

        return Conditions(
            wind_mph=mix(self.wind_mph, other.wind_mph),
            gust_mph=mix(self.gust_mph, other.gust_mph),
            rain_in_hr=mix(self.rain_in_hr, other.rain_in_hr),
            snow_in_hr=mix(self.snow_in_hr, other.snow_in_hr),
        )


@dataclass(frozen=True)
class RiskAssessment:
    level: RiskLevel
    wind: RiskLevel
    rain: RiskLevel
    snow: RiskLevel
    raised_by_load: bool

    @property
    def causes(self) -> list[str]:
        """The conditions responsible for the overall level, empty when it is Low."""
        if self.level is RiskLevel.LOW:
            return []
        return [name for name in ("wind", "rain", "snow") if getattr(self, name) is self.level]


# Lower bounds of Moderate, High, Severe and No Travel.
Limits = tuple[float, float, float, float]

WIND_LIMITS_MPH: Limits = (25, 35, 45, 55)
RAIN_LIMITS_IN_HR: Limits = (0.10, 0.25, 0.50, 1.00)
SNOW_LIMITS_IN_HR: Limits = (0.5, 1.0, 2.0, 3.0)

HEAVY_LOAD_LB = 30_000
VERY_HEAVY_LOAD_LB = 40_000


def wind_limits(load_lb: float) -> Limits:
    """Wind limits for a load. The brief's load rules move a band's lower bound:

    * 45-54 mph with more than 30,000 lb is No Travel, so No Travel starts at 45.
    * 35-44 mph with more than 40,000 lb is Severe, so Severe starts at 35.
    """
    moderate, high, severe, no_travel = WIND_LIMITS_MPH
    if load_lb > HEAVY_LOAD_LB:
        no_travel = severe
    if load_lb > VERY_HEAVY_LOAD_LB:
        severe = high
    return (moderate, high, severe, no_travel)


def classify_wind(wind_mph: float, limits: Limits = WIND_LIMITS_MPH) -> RiskLevel:
    return RiskLevel(sum(wind_mph >= limit for limit in limits))


def classify_precipitation(rate_in_hr: float, limits: Limits) -> RiskLevel:
    if rate_in_hr > limits[3]:
        return RiskLevel.NO_TRAVEL
    return RiskLevel(sum(rate_in_hr >= limit for limit in limits[:3]))


def assess(conditions: Conditions, load_lb: float) -> RiskAssessment:
    """Rate each condition, then take the worst as the overall level."""
    wind = classify_wind(conditions.wind_mph, wind_limits(load_lb))
    rain = classify_precipitation(conditions.rain_in_hr, RAIN_LIMITS_IN_HR)
    snow = classify_precipitation(conditions.snow_in_hr, SNOW_LIMITS_IN_HR)
    level = max(wind, rain, snow)
    return RiskAssessment(
        level=level,
        wind=wind,
        rain=rain,
        snow=snow,
        raised_by_load=wind is level and wind > classify_wind(conditions.wind_mph),
    )
