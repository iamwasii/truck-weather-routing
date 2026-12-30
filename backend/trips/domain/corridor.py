"""Where to ask for the weather.

Places snap to a fine grid, so checkpoints close together share one forecast.
The weather service limits how many places can be asked about each minute. When
a trip has more checkpoints than that allows, every second (or third, ...) one is
looked up and those between are blended from their neighbours on the road. The
heatmap's own grid gets coarser instead.
"""

import math
from collections.abc import Iterator
from itertools import count

from .geo import MILES_PER_DEGREE_LAT, Point, distance_miles
from .route import Route

FINEST_STEP = 0.1  # Degrees, about 7 miles
STEP_GROWTH = 1.1


def snap(point: Point, step: float = FINEST_STEP) -> Point:
    return Point(round(round(point.lat / step) * step, 3), round(round(point.lng / step) * step, 3))


def _steps() -> Iterator[float]:
    step = FINEST_STEP
    while True:
        yield step
        step *= STEP_GROWTH


def looked_up(total: int, stride: int) -> list[int]:
    """Indices of the checkpoints whose own forecast is fetched, always with both ends."""
    return sorted({*range(0, total, stride), total - 1})


def lookup_stride(paths: list[list[Point]], max_cells: int) -> int:
    """The smallest stride that needs at most `max_cells` forecasts for all routes."""
    longest = max(len(path) for path in paths)
    for stride in count(1):
        cells = {snap(path[i]) for path in paths for i in looked_up(len(path), stride)}
        if len(cells) <= max_cells or stride >= longest:
            return stride
    raise AssertionError("unreachable: the stride grows without limit")


def corridor_width(routes: list[Route]) -> float:
    """Miles shown on each side of the routes: wider for longer trips."""
    return min(40.0, max(15.0, min(route.miles for route in routes) * 0.07))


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
