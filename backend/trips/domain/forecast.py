"""Hourly forecast for one grid cell."""

import math
from dataclasses import dataclass

from .risk import Conditions

HOUR = 3600


class ForecastGap(Exception):
    """The forecast has no value for the requested time."""


@dataclass(frozen=True, slots=True)
class CellForecast:
    timezone: str
    start: int  # Unix time of the first row; rows are one hour apart
    wind_mph: list[float | None]
    gust_mph: list[float | None]
    rain_in: list[float | None]
    snow_in: list[float | None]

    def at(self, when: float) -> Conditions:
        """Conditions at a moment between two hourly rows.

        Wind is a reading at the top of the hour, so it is interpolated. Rain,
        snow and gusts cover the hour *before* their row, so 14:20 falls in the
        15:00 row. An hour's total is also its rate per hour.
        """
        position = (when - self.start) / HOUR
        before, after = math.floor(position), math.ceil(position)
        if before < 0:
            raise ForecastGap
        wind_before, wind_after = _row(self.wind_mph, before), _row(self.wind_mph, after)
        return Conditions(
            wind_mph=wind_before + (wind_after - wind_before) * (position - before),
            gust_mph=_row(self.gust_mph, after),
            rain_in_hr=_row(self.rain_in, after),
            snow_in_hr=_row(self.snow_in, after),
        )


def _row(series: list[float | None], index: int) -> float:
    # A missing value must never read as calm weather.
    if index >= len(series) or (value := series[index]) is None:
        raise ForecastGap
    return value
