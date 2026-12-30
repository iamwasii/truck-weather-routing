"""Grid cells for weather lookups.

Checkpoints and the heatmap both snap to a grid, so places close together share
one forecast. When a trip would need more cells than the weather service's
per-minute allowance permits, the grid gets coarser instead of the request
failing.
"""

import math
from collections.abc import Iterable, Iterator

from .geo import MILES_PER_DEGREE_LAT, Point, distance_miles
from .route import Route

FINEST_STEP = 0.1  # Degrees, about 7 miles
STEP_GROWTH = 1.25


def snap(point: Point, step: float) -> Point:
    return Point(round(round(point.lat / step) * step, 3), round(round(point.lng / step) * step, 3))


def _steps() -> Iterator[float]:
    step = FINEST_STEP
    while True:
        yield step
        step *= STEP_GROWTH


def checkpoint_grid_step(points: Iterable[Point], max_cells: int) -> float:
    """The finest grid that covers all points with at most `max_cells` cells."""
    points = list(points)
    return next(step for step in _steps() if len({snap(p, step) for p in points}) <= max_cells)


def corridor_width(routes: list[Route]) -> float:
    """Miles shown on each side of the routes: wider for longer trips."""
    return min(70.0, max(15.0, min(route.miles for route in routes) * 0.07))


def corridor_grid(routes: list[Route], width: float, max_cells: int) -> tuple[list[Point], float]:
    """Regular grid of points within `width` miles of any route, and its step."""
    spine = [point for route in routes for point in route.points_every(width / 3)]
    for step in _steps():
        cells = _cells_near(spine, width, step)
        if len(cells) <= max_cells:
            return sorted(cells), step
    raise AssertionError("unreachable: steps grow without limit")


def _cells_near(spine: list[Point], width: float, step: float) -> set[Point]:
    # Half a cell of slack keeps the heatmap filled right up to its edge.
    reach = width + step * MILES_PER_DEGREE_LAT / 2
    cells: set[Point] = set()
    for center in {snap(point, step) for point in spine}:
        rows = math.ceil(reach / (step * MILES_PER_DEGREE_LAT))
        columns = math.ceil(rows / math.cos(math.radians(center.lat)))
        for row in range(-rows, rows + 1):
            for column in range(-columns, columns + 1):
                cell = Point(
                    round(center.lat + row * step, 3), round(center.lng + column * step, 3)
                )
                cell = snap(cell, step)
                if cell not in cells and distance_miles(center, cell) <= reach:
                    cells.add(cell)
    return cells
