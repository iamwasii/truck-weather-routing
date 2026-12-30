import httpx
import pytest
import respx
from django.core.cache import cache

from tests.helpers import make_forecast, make_route
from trips.domain.corridor import corridor_grid, looked_up, lookup_stride
from trips.domain.forecast import HOUR, ForecastGap
from trips.domain.geo import Point, distance_to_path
from trips.errors import UpstreamError
from trips.providers.open_meteo import FORECAST_URL, fetch_forecasts


@pytest.fixture(autouse=True)
def empty_cache():
    cache.clear()


def test_wind_is_interpolated_between_readings():
    forecast = make_forecast(wind_mph=[10, 20, 30])
    assert forecast.at(0.5 * HOUR).wind_mph == 15
    assert forecast.at(HOUR).wind_mph == 20


def test_precipitation_comes_from_the_row_that_covers_the_moment():
    # Rows hold the total for the hour before them: 14:20 is in the 15:00 row.
    forecast = make_forecast(rain_in=[0, 0.1, 0.7], snow_in=[0, 1, 2], gust_mph=[0, 30, 60])
    at_1_20 = forecast.at(1 * HOUR + 20 * 60)
    assert (at_1_20.rain_in_hr, at_1_20.snow_in_hr, at_1_20.gust_mph) == (0.7, 2, 60)
    assert forecast.at(HOUR).rain_in_hr == 0.1


@pytest.mark.parametrize("when", [-HOUR, 2.5 * HOUR, 99 * HOUR])
def test_missing_weather_is_an_error_never_calm(when):
    forecast = make_forecast(wind_mph=[10, 10, 10, None])
    with pytest.raises(ForecastGap):
        forecast.at(when)


def location(start: int, hours: int, timezone: str = "America/Denver") -> dict:
    return {
        "timezone": timezone,
        "hourly": {
            "time": [start + i * HOUR for i in range(hours)],
            "wind_speed_10m": [10.0] * hours,
            "wind_gusts_10m": [15.0] * hours,
            "rain": [0.1] * hours,
            "showers": [0.2] * hours,
            "snowfall": [0.0] * hours,
        },
    }


@respx.mock
def test_fetches_in_batches_and_caches():
    def respond(request):
        count = len(request.url.params["latitude"].split(","))
        return httpx.Response(200, json=[location(0, 80)] * count)

    call = respx.get(FORECAST_URL).mock(side_effect=respond)
    cells = [Point(40, -100 + i / 10) for i in range(150)]

    forecasts = fetch_forecasts(cells, start=0, end=48 * HOUR)
    assert call.call_count == 2
    assert set(forecasts) == set(cells)
    assert forecasts[cells[0]].at(HOUR).rain_in_hr == pytest.approx(0.3)  # rain plus showers

    fetch_forecasts(cells, start=HOUR, end=47 * HOUR)
    assert call.call_count == 2


@respx.mock
def test_single_location_is_returned_as_an_object():
    respx.get(FORECAST_URL).respond(json=location(0, 80))
    assert len(fetch_forecasts([Point(40, -100)], 0, HOUR)) == 1


@respx.mock
def test_rate_limit_is_explained():
    respx.get(FORECAST_URL).respond(429, json={"reason": "Minutely API request limit exceeded"})
    with pytest.raises(UpstreamError, match="request limit"):
        fetch_forecasts([Point(40, -100)], 0, HOUR)


@respx.mock
def test_brief_outages_are_retried():
    respx.get(FORECAST_URL).mock(
        side_effect=[httpx.Response(503), httpx.Response(200, json=location(0, 80))]
    )
    assert fetch_forecasts([Point(40, -100)], 0, HOUR)


def test_long_trips_look_up_every_other_checkpoint_and_both_ends():
    path = [Point(40, -100 + i / 5) for i in range(50)]
    assert lookup_stride([path], max_cells=50) == 1
    assert lookup_stride([path], max_cells=30) == 2
    assert looked_up(total=8, stride=3) == [0, 3, 6, 7]


def test_routes_sharing_a_road_share_its_forecasts():
    path = [Point(40, -100 + i / 5) for i in range(50)]
    assert lookup_stride([path, path, path], max_cells=50) == 1


def test_corridor_grid_follows_the_route_within_budget():
    route = make_route(path=[(40, -100), (42, -95), (40, -90)], miles=600)
    grid, step = corridor_grid([route], width=40, max_cells=150)
    assert 60 <= len(grid) <= 150
    margin = 40 + 2 * step * 69
    assert all(distance_to_path(cell, route.path) <= margin for cell in grid)
    # Every part of the route has a grid point close by.
    assert all(
        min(abs(c.lat - p.lat) + abs(c.lng - p.lng) for c in grid) <= step * 1.1
        for p in route.points_every(20)
    )
