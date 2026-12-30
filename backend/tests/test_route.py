from itertools import pairwise

import pytest

from tests.helpers import encode_polyline, make_route
from trips.domain.checkpoints import AssessedCheckpoint, place_checkpoints, summarize
from trips.domain.geo import Point, decode_polyline, distance_miles, distance_to_path
from trips.domain.risk import Conditions, RiskLevel, assess
from trips.domain.route import Route, Step

HOUR = 3600


def test_decodes_the_documented_polyline():
    assert decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@") == [
        (38.5, -120.2),
        (40.7, -120.95),
        (43.252, -126.453),
    ]


def test_distances():
    chicago, denver = Point(41.8781, -87.6298), Point(39.7392, -104.9903)
    assert distance_miles(chicago, denver) == pytest.approx(919, abs=3)
    # One degree of latitude north of the middle of a line
    line = [Point(40, -101), Point(40, -99)]
    assert distance_to_path(Point(41, -100), line) == pytest.approx(69.1, abs=0.2)


def test_eta_follows_each_steps_own_speed():
    # An hour at 60 mph, then an hour at 30 mph
    route = Route.for_truck(
        "",
        encode_polyline([Point(40, -100), Point(40, -98)]),
        [
            Step(60, HOUR),
            Step(30, HOUR),
        ],
    )
    assert route.seconds_at(60) == HOUR
    assert route.seconds_at(75) == 1.5 * HOUR  # not the 1.67 h an average speed would give
    assert route.seconds == 2 * HOUR


def test_trucks_are_held_to_65_mph():
    fast = make_route(miles=130, mph=80)
    assert fast.seconds == pytest.approx(2 * HOUR)
    slow = make_route(miles=130, mph=40)
    assert slow.seconds == pytest.approx(3.25 * HOUR)


def test_positions_are_scaled_when_the_polyline_is_shorter_than_the_road():
    route = make_route(path=[(40, -100), (40, -98)], miles=200)  # Drawn length is 106 miles
    assert route.point_at(100).lng == pytest.approx(-99, abs=0.01)
    assert route.point_at(200) == (40, -98)


@pytest.mark.parametrize("interval", [10, 25, 50])
def test_checkpoints_sit_at_every_interval_and_both_ends(interval):
    checkpoints = place_checkpoints(make_route(miles=220, mph=55), interval, departure=1000)
    miles = [c.mile for c in checkpoints]
    assert miles[0] == 0
    assert miles[1:-1] == [interval * i for i in range(1, len(miles) - 1)]
    assert miles[-1] == 220
    assert 0 < 220 - miles[-2] <= interval + 1
    assert checkpoints[0].eta == 1000
    assert checkpoints[-1].eta == pytest.approx(1000 + 4 * HOUR)


def test_checkpoint_stretches_cover_the_route_exactly_once():
    checkpoints = place_checkpoints(make_route(miles=112), 25, departure=0)
    assert checkpoints[0].from_mile == 0
    assert checkpoints[-1].to_mile == 112
    for a, b in pairwise(checkpoints):
        assert a.to_mile == b.from_mile
    assert sum(c.covered_miles for c in checkpoints) == pytest.approx(112)


def test_route_shorter_than_the_interval_still_has_both_ends():
    assert [c.mile for c in place_checkpoints(make_route(miles=8), 50, 0)] == [0, 8]


def test_summary_weights_risk_by_miles():
    checkpoints = place_checkpoints(make_route(miles=100), 50, departure=0)  # 25, 50 and 25 miles
    winds = [10, 40, 50]  # Low, High, Severe
    summary = summarize(
        [
            AssessedCheckpoint(c, weather, assess(weather, load_lb=0), "UTC")
            for c, wind in zip(checkpoints, winds)
            for weather in [Conditions(wind, wind, 0, 0)]
        ]
    )
    assert summary.miles[RiskLevel.LOW] == 25
    assert summary.miles[RiskLevel.HIGH] == 50
    assert summary.miles[RiskLevel.SEVERE] == 25
    assert summary.average == pytest.approx((0 * 25 + 2 * 50 + 3 * 25) / 100)
    assert summary.worst is RiskLevel.SEVERE
