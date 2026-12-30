"""Plans a trip: routes, checkpoint weather, risk, recommendation and heatmap."""

from dataclasses import dataclass

from .domain.checkpoints import (
    AssessedCheckpoint,
    Checkpoint,
    RiskSummary,
    place_checkpoints,
    summarize,
)
from .domain.corridor import corridor_grid, corridor_width, looked_up, lookup_stride, snap
from .domain.forecast import HOUR, CellForecast, ForecastGap
from .domain.geo import Point, distance_miles
from .domain.ranking import Candidate, Recommendation, recommend
from .domain.risk import Conditions, assess
from .domain.route import Route
from .errors import TripError, UpstreamError
from .providers.base import MapsProvider
from .providers.open_meteo import fetch_forecasts
from .route_options import find_route_options

FORECAST_HOURS = 48

# Open-Meteo counts every location as a call and allows 600 a minute. These keep
# the largest trip inside that. A typical one uses about half.
MAX_CHECKPOINT_CELLS = 330
MAX_HEATMAP_CELLS = 160


@dataclass(frozen=True)
class PlannedRoute:
    id: str
    route: Route
    checkpoints: list[AssessedCheckpoint]
    risk: RiskSummary


@dataclass(frozen=True)
class Heatmap:
    """Forecast around the routes: one row of `frames` for each hour from departure.

    The points are a regular grid, `step` degrees apart, plus every place looked
    up for a checkpoint. The second group costs nothing extra and keeps the map
    in agreement with the checkpoints.
    """

    step: float
    width_miles: float
    points: list[Point]
    frames: list[list[Conditions]]


@dataclass(frozen=True)
class TripPlan:
    departure: float
    load_lb: float
    weather_every_miles: float  # More than the checkpoint interval on very long trips
    routes: list[PlannedRoute]
    recommendation: Recommendation
    heatmap: Heatmap


def plan_trip(
    provider: MapsProvider,
    origin: Point,
    destination: Point,
    departure: float,
    load_lb: float,
    interval_miles: float,
) -> TripPlan:
    if distance_miles(origin, destination) < 1:
        raise TripError("destination", "Choose a destination that isn't the origin.")
    routes = find_route_options(provider, origin, destination, departure, load_lb)
    if not routes:
        raise TripError("destination", "No road connects these two places.")

    checkpoints = [place_checkpoints(route, interval_miles, departure) for route in routes]
    stride = lookup_stride(
        [[c.point for c in group] for group in checkpoints], MAX_CHECKPOINT_CELLS
    )
    width = corridor_width(routes)
    grid, grid_step = corridor_grid(routes, width, MAX_HEATMAP_CELLS)

    checkpoint_cells = {
        snap(group[i].point) for group in checkpoints for i in looked_up(len(group), stride)
    }
    cells = sorted(checkpoint_cells | set(grid))
    end = departure + max(FORECAST_HOURS * HOUR, *(route.seconds for route in routes))
    forecasts = fetch_forecasts(cells, departure, end)

    try:
        planned = [
            _assess_route(str(number), route, group, stride, forecasts, load_lb)
            for number, (route, group) in enumerate(zip(routes, checkpoints, strict=True), start=1)
        ]
        frames = [
            [forecasts[cell].at(departure + hour * HOUR) for cell in cells]
            for hour in range(FORECAST_HOURS + 1)
        ]
    except ForecastGap as error:
        raise UpstreamError(
            "The forecast doesn't cover this whole trip yet. Choose an earlier departure."
        ) from error

    return TripPlan(
        departure=departure,
        load_lb=load_lb,
        weather_every_miles=interval_miles * stride,
        routes=planned,
        recommendation=recommend(
            [Candidate(id=p.id, seconds=p.route.seconds, risk=p.risk) for p in planned]
        ),
        heatmap=Heatmap(step=grid_step, width_miles=width, points=cells, frames=frames),
    )


def _assess_route(
    route_id: str,
    route: Route,
    checkpoints: list[Checkpoint],
    stride: int,
    forecasts: dict[Point, CellForecast],
    load_lb: float,
) -> PlannedRoute:
    assessed = []
    for index, checkpoint in enumerate(checkpoints):
        # The looked-up checkpoints either side. Both are this one if it was looked up.
        before = index if index == len(checkpoints) - 1 else index - index % stride
        after = index if before == index else min(before + stride, len(checkpoints) - 1)
        start, end = checkpoints[before], checkpoints[after]
        forecast, next_forecast = forecasts[snap(start.point)], forecasts[snap(end.point)]
        conditions = forecast.at(checkpoint.eta)
        if after != before:
            share = (checkpoint.mile - start.mile) / (end.mile - start.mile)
            conditions = conditions.blend(next_forecast.at(checkpoint.eta), share)
            forecast = forecast if share < 0.5 else next_forecast
        assessed.append(
            AssessedCheckpoint(
                checkpoint=checkpoint,
                conditions=conditions,
                risk=assess(conditions, load_lb),
                timezone=forecast.timezone,
            )
        )
    return PlannedRoute(id=route_id, route=route, checkpoints=assessed, risk=summarize(assessed))
