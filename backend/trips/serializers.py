"""Request validation and the JSON shape of a plan (mirrored in frontend/src/api.ts)."""

import math
from datetime import datetime
from typing import Any, ClassVar

from rest_framework import serializers

from .domain.checkpoints import AssessedCheckpoint
from .domain.ranking import Candidate
from .domain.risk import RAIN_LIMITS_IN_HR, SNOW_LIMITS_IN_HR, RiskLevel, wind_limits
from .planner import Heatmap, PlannedRoute, TripPlan


class LocalDateTimeField(serializers.Field):
    """A wall-clock time such as 2026-12-30T08:00, with no time zone attached."""

    default_error_messages: ClassVar = {"invalid": "Enter a date and time."}

    def to_internal_value(self, data: Any) -> datetime:
        try:
            value = datetime.fromisoformat(data)
        except TypeError, ValueError:
            self.fail("invalid")
        if value.tzinfo:
            self.fail("invalid")
        return value


class PlanRequest(serializers.Serializer):
    origin = serializers.CharField(max_length=300)
    destination = serializers.CharField(max_length=300)
    departure = LocalDateTimeField(allow_null=True, help_text="Local to the origin. Null is now.")
    load_lb = serializers.IntegerField(
        min_value=0,
        max_value=200_000,
        error_messages={
            "invalid": "Enter the load weight in pounds.",
            "min_value": "Load weight can't be negative.",
            "max_value": "Enter a load of 200,000 lb or less.",
        },
    )
    interval_miles = serializers.ChoiceField(choices=[10, 25, 50])
    session = serializers.UUIDField()


class PlacesRequest(serializers.Serializer):
    q = serializers.CharField(min_length=2, max_length=200)
    session = serializers.UUIDField()


def shown(value: float, digits: int) -> float:
    """Rounds down, so a reading just under a limit never displays as the limit.

    34.6 mph is Moderate. Shown as 35 it would look like a High that was missed.
    """
    scale = 10**digits
    return math.floor(value * scale + 1e-6) / scale


def plan_to_json(plan: TripPlan) -> dict[str, Any]:
    return {
        "departure": round(plan.departure),
        "load_lb": plan.load_lb,
        # The limits after the load rules, so the map colours match the ratings.
        "limits": {
            "wind": wind_limits(plan.load_lb),
            "rain": RAIN_LIMITS_IN_HR,
            "snow": SNOW_LIMITS_IN_HR,
        },
        "weather_every_miles": plan.weather_every_miles,
        "routes": [_route_to_json(planned) for planned in plan.routes],
        "recommendation": {
            "route_id": plan.recommendation.recommended,
            "ranking": plan.recommendation.ranking,
            "decided_by": plan.recommendation.decided_by,
        },
        "heatmap": _heatmap_to_json(plan.heatmap),
    }


def _route_to_json(planned: PlannedRoute) -> dict[str, Any]:
    # Reported through Candidate, so the driver sees the numbers that were compared.
    compared = Candidate(planned.id, planned.route.seconds, planned.risk)
    return {
        "id": planned.id,
        "name": planned.route.name,
        "polyline": planned.route.polyline,
        "miles": round(planned.route.miles, 1),
        "minutes": compared.minutes,
        "worst_level": planned.risk.worst.key,
        "average_risk": compared.average_risk,
        "miles_by_level": {level.key: compared.miles_at(level) for level in RiskLevel},
        "checkpoints": [_checkpoint_to_json(item) for item in planned.checkpoints],
    }


def _checkpoint_to_json(item: AssessedCheckpoint) -> dict[str, Any]:
    checkpoint, conditions, risk = item.checkpoint, item.conditions, item.risk
    return {
        "mile": round(checkpoint.mile, 1),
        "from_mile": round(checkpoint.from_mile, 1),
        "to_mile": round(checkpoint.to_mile, 1),
        "lat": round(checkpoint.point.lat, 5),
        "lng": round(checkpoint.point.lng, 5),
        "eta": round(checkpoint.eta),
        "timezone": item.timezone,
        "wind_mph": shown(conditions.wind_mph, 1),
        "gust_mph": shown(conditions.gust_mph, 1),
        "rain_in_hr": shown(conditions.rain_in_hr, 3),
        "snow_in_hr": shown(conditions.snow_in_hr, 2),
        "level": risk.level.key,
        "causes": risk.causes,
        "raised_by_load": risk.raised_by_load,
    }


def _heatmap_to_json(heatmap: Heatmap) -> dict[str, Any]:
    return {
        "step": heatmap.step,
        "width_miles": round(heatmap.width_miles, 1),
        "points": heatmap.points,
        "wind": [[shown(c.wind_mph, 1) for c in frame] for frame in heatmap.frames],
        "rain": [[shown(c.rain_in_hr, 3) for c in frame] for frame in heatmap.frames],
        "snow": [[shown(c.snow_in_hr, 2) for c in frame] for frame in heatmap.frames],
    }
