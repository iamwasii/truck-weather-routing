import time
from dataclasses import asdict
from datetime import datetime
from functools import cache
from typing import Any
from zoneinfo import ZoneInfo

from django.conf import settings
from django.http import HttpRequest, JsonResponse
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView, exception_handler

from .domain.geo import Point
from .errors import TripError, UpstreamError
from .planner import plan_trip
from .providers.base import MapsProvider
from .providers.google import GoogleMaps
from .providers.open_data import OpenDataMaps
from .providers.open_meteo import timezone_at
from .serializers import PlacesRequest, PlanRequest, plan_to_json

DAY = 24 * 3600
# Forecasts reach about 15 days. This leaves room for the drive itself.
MAX_DAYS_AHEAD = 10
PAST_TOLERANCE_SECONDS = 15 * 60


@cache
def maps_provider() -> MapsProvider:
    if settings.MAPS_PROVIDER == "google":
        return GoogleMaps(settings.GOOGLE_MAPS_SERVER_KEY)
    return OpenDataMaps()


def health(request: HttpRequest) -> JsonResponse:
    return JsonResponse({"status": "ok"})


class ConfigView(APIView):
    """Public settings for the browser. The browser key is restricted by referrer."""

    def get(self, request: Request) -> Response:
        return Response(
            {
                "maps_key": settings.GOOGLE_MAPS_BROWSER_KEY,
                "map_id": settings.GOOGLE_MAPS_MAP_ID or None,
                "sample_routing": settings.MAPS_PROVIDER == "open",
            }
        )


class PlacesView(APIView):
    throttle_scope = "places"

    def get(self, request: Request) -> Response:
        params = PlacesRequest(data=request.query_params)
        params.is_valid(raise_exception=True)
        query, session = params.validated_data["q"], str(params.validated_data["session"])
        return Response([asdict(place) for place in maps_provider().suggest(query, session)])


class PlanView(APIView):
    throttle_scope = "plan"

    def post(self, request: Request) -> Response:
        params = PlanRequest(data=request.data)
        params.is_valid(raise_exception=True)
        trip = params.validated_data

        origin = _locate("origin", trip["origin"], str(trip["session"]))
        destination = _locate("destination", trip["destination"], str(trip["session"]))
        plan = plan_trip(
            maps_provider(),
            origin,
            destination,
            departure=_departure(trip["departure"], origin),
            load_lb=trip["load_lb"],
            interval_miles=trip["interval_miles"],
        )
        return Response(plan_to_json(plan))


def _locate(field: str, place_id: str, session: str) -> Point:
    try:
        return maps_provider().locate(place_id, session)
    except LookupError as error:
        raise TripError(field, "Pick a place from the list.") from error


def _departure(local: datetime | None, origin: Point) -> float:
    """Unix time of a wall-clock departure in the origin's time zone."""
    now = time.time()
    if local is None:
        return now
    departure = local.replace(tzinfo=ZoneInfo(timezone_at(origin))).timestamp()
    if departure < now - PAST_TOLERANCE_SECONDS:
        raise TripError("departure", "That time has already passed at the origin.")
    if departure > now + MAX_DAYS_AHEAD * DAY:
        raise TripError(
            "departure",
            f"Forecasts only reach {MAX_DAYS_AHEAD} days ahead. Choose an earlier time.",
        )
    return max(departure, now)


def handle_exception(error: Exception, context: dict[str, Any]) -> Response | None:
    if isinstance(error, TripError):
        return Response({error.field: [error.message]}, status.HTTP_400_BAD_REQUEST)
    if isinstance(error, UpstreamError):
        return Response({"detail": str(error)}, status.HTTP_502_BAD_GATEWAY)
    return exception_handler(error, context)
