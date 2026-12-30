"""Open-Meteo forecasts, cached per grid cell."""

from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from itertools import batched
from typing import Any

from django.core.cache import cache

from ..domain.forecast import HOUR, CellForecast
from ..domain.geo import Point
from .http import request_json

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
CELLS_PER_REQUEST = 100
PARALLEL_REQUESTS = 4
CACHE_SECONDS = 30 * 60

# Requests are widened to these blocks, so nearby departure times share a cache entry.
BLOCK = 6 * HOUR

# Open-Meteo reads the requested window in each cell's local time. All of North
# America is behind UTC, by at most 10 hours, so asking for an earlier start
# (as if it were UTC) always covers the window. Rows come back with absolute
# timestamps, so nothing depends on this beyond having enough of them.
LOCAL_TIME_PADDING = 10 * HOUR


def fetch_forecasts(cells: Iterable[Point], start: float, end: float) -> dict[Point, CellForecast]:
    """Hourly forecasts covering `start` to `end` (Unix times) for each cell."""
    first = int(start // BLOCK) * BLOCK
    last = int(-(-end // BLOCK)) * BLOCK
    keys = {cell: f"forecast:{cell.lat}:{cell.lng}:{first}:{last}" for cell in set(cells)}

    cached = cache.get_many(keys.values())
    forecasts = {cell: cached[key] for cell, key in keys.items() if key in cached}

    missing = [cell for cell in keys if cell not in forecasts]
    if missing:
        with ThreadPoolExecutor(PARALLEL_REQUESTS) as pool:
            batches = pool.map(
                lambda batch: _request(batch, first, last),
                batched(missing, CELLS_PER_REQUEST, strict=False),
            )
            fetched = {cell: forecast for batch in batches for cell, forecast in batch.items()}
        cache.set_many({keys[cell]: value for cell, value in fetched.items()}, CACHE_SECONDS)
        forecasts |= fetched
    return forecasts


def timezone_at(point: Point) -> str:
    """IANA time zone name of a place."""
    key = f"timezone:{point.lat:.2f}:{point.lng:.2f}"
    params = {"latitude": point.lat, "longitude": point.lng, "timezone": "auto"}
    return cache.get_or_set(
        key,
        lambda: request_json("weather service", "GET", FORECAST_URL, params=params)["timezone"],
        24 * HOUR,
    )


def _request(cells: tuple[Point, ...], first: int, last: int) -> dict[Point, CellForecast]:
    data = request_json(
        "weather service",
        "GET",
        FORECAST_URL,
        params={
            "latitude": ",".join(str(cell.lat) for cell in cells),
            "longitude": ",".join(str(cell.lng) for cell in cells),
            "hourly": "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall",
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "auto",
            "timeformat": "unixtime",
            "start_hour": _hour(first - LOCAL_TIME_PADDING),
            "end_hour": _hour(last),
        },
    )
    # One location comes back as an object, several as a list in request order.
    results = data if isinstance(data, list) else [data]
    return {cell: _parse(result) for cell, result in zip(cells, results, strict=True)}


def _parse(result: dict[str, Any]) -> CellForecast:
    hourly = result["hourly"]
    return CellForecast(
        timezone=result["timezone"],
        start=hourly["time"][0],
        wind_mph=hourly["wind_speed_10m"],
        gust_mph=hourly["wind_gusts_10m"],
        # Large-scale rain and convective showers are reported separately.
        rain_in=[
            None if rain is None or showers is None else rain + showers
            for rain, showers in zip(hourly["rain"], hourly["showers"], strict=True)
        ],
        snow_in=hourly["snowfall"],
    )


def _hour(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, UTC).strftime("%Y-%m-%dT%H:%M")
