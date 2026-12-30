"""Plans a trip: routes, checkpoint weather, risk, recommendation and heatmap."""

from dataclasses import dataclass

from .domain.checkpoints import (
    AssessedCheckpoint,
    RiskSummary,
    place_checkpoints,
    summarize,
)
from .domain.corridor import checkpoint_grid_step, corridor_grid, corridor_width, snap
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
# the largest trip well inside that, and leave room for a second one.
MAX_CHECKPOINT_CELLS = 250
MAX_HEATMAP_CELLS = 120


@dataclass(frozen=True)
class PlannedRoute:
    id: str
    route: Route
    checkpoints: list[AssessedCheckpoint]
    risk: RiskSummary


@dataclass(frozen=True)
class Heatmap:
    """Forecast on a regular grid: one row of `frames` for each hour from departure."""

    step: float
    width_miles: float
    points: list[Point]
    frames: list[list[Conditions]]


@dataclass(frozen=True)
class TripPlan:
    departure: float
    load_lb: float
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
    routes = find_route_options(provider, origin, destination, departure)
    if not routes:
        raise TripError("destination", "No road connects these two places.")

    checkpoints = [place_checkpoints(route, interval_miles, departure) for route in routes]
    step = checkpoint_grid_step(
        (c.point for group in checkpoints for c in group), MAX_CHECKPOINT_CELLS
    )
    width = corridor_width(routes)
    grid, grid_step = corridor_grid(routes, width, MAX_HEATMAP_CELLS)

    cells = {snap(c.point, step) for group in checkpoints for c in group} | set(grid)
    end = departure + max(FORECAST_HOURS * HOUR, *(route.seconds for route in routes))
    forecasts = fetch_forecasts(cells, departure, end)

    try:
        planned = [
            _assess_route(str(number), route, group, step, forecasts, load_lb)
            for number, (route, group) in enumerate(zip(routes, checkpoints, strict=True), start=1)
        ]
        frames = [
            [forecasts[cell].at(departure + hour * HOUR) for cell in grid]
            for hour in range(FORECAST_HOURS + 1)
        ]
    except ForecastGap as error:
        raise UpstreamError(
            "The forecast doesn't cover this whole trip yet. Choose an earlier departure."
        ) from error

    return TripPlan(
        departure=departure,
        load_lb=load_lb,
        routes=planned,
        recommendation=recommend(
            [Candidate(id=p.id, seconds=p.route.seconds, risk=p.risk) for p in planned]
        ),
        heatmap=Heatmap(step=grid_step, width_miles=width, points=grid, frames=frames),
    )


def _assess_route(
    route_id: str,
    route: Route,
    checkpoints: list,
    step: float,
    forecasts: dict[Point, CellForecast],
    load_lb: float,
) -> PlannedRoute:
    assessed = []
    for checkpoint in checkpoints:
        forecast = forecasts[snap(checkpoint.point, step)]
        conditions = forecast.at(checkpoint.eta)
        assessed.append(
            AssessedCheckpoint(
                checkpoint=checkpoint,
                conditions=conditions,
                risk=assess(conditions, load_lb),
                timezone=forecast.timezone,
            )
        )
    return PlannedRoute(id=route_id, route=route, checkpoints=assessed, risk=summarize(assessed))
