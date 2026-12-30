"""The brief's risk table and load rules, checked at every boundary."""

import pytest

from trips.domain.risk import (
    RAIN_LIMITS_IN_HR,
    SNOW_LIMITS_IN_HR,
    Conditions,
    RiskLevel,
    assess,
    classify_precipitation,
    classify_wind,
)

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = RiskLevel


def conditions(wind=0.0, rain=0.0, snow=0.0, gust=0.0) -> Conditions:
    return Conditions(wind_mph=wind, gust_mph=gust, rain_in_hr=rain, snow_in_hr=snow)


@pytest.mark.parametrize(
    ("mph", "expected"),
    [
        (0, LOW),
        (24.9, LOW),
        (25, MODERATE),
        (34, MODERATE),
        (34.9, MODERATE),
        (35, HIGH),
        (44.9, HIGH),
        (45, SEVERE),
        (54.9, SEVERE),
        (55, NO_TRAVEL),
        (90, NO_TRAVEL),
    ],
)
def test_wind(mph, expected):
    assert classify_wind(mph) is expected


@pytest.mark.parametrize(
    ("rate", "expected"),
    [
        (0, LOW),
        (0.099, LOW),
        (0.10, MODERATE),
        (0.249, MODERATE),
        (0.25, HIGH),
        (0.499, HIGH),
        (0.50, SEVERE),
        (1.00, SEVERE),  # No Travel is strictly more than 1.00
        (1.001, NO_TRAVEL),
    ],
)
def test_rain(rate, expected):
    assert classify_precipitation(rate, RAIN_LIMITS_IN_HR) is expected


@pytest.mark.parametrize(
    ("rate", "expected"),
    [
        (0.49, LOW),
        (0.5, MODERATE),
        (1.0, HIGH),
        (1.99, HIGH),
        (2.0, SEVERE),
        (3.0, SEVERE),  # No Travel is strictly more than 3.0
        (3.01, NO_TRAVEL),
    ],
)
def test_snow(rate, expected):
    assert classify_precipitation(rate, SNOW_LIMITS_IN_HR) is expected


@pytest.mark.parametrize(
    ("mph", "load_lb", "expected"),
    [
        # 55 mph or more is No Travel for any load
        (55, 0, NO_TRAVEL),
        (55, 80_000, NO_TRAVEL),
        # 45-54 mph is No Travel above 30,000 lb
        (45, 30_000, SEVERE),
        (45, 30_001, NO_TRAVEL),
        (54, 30_001, NO_TRAVEL),
        (45, 45_000, NO_TRAVEL),
        # 35-44 mph is Severe above 40,000 lb
        (35, 40_000, HIGH),
        (35, 40_001, SEVERE),
        (44, 40_001, SEVERE),
        # Load changes nothing below 35 mph
        (34, 80_000, MODERATE),
        (24, 80_000, LOW),
    ],
)
def test_load_rules(mph, load_lb, expected):
    assert assess(conditions(wind=mph), load_lb).level is expected


def test_worst_condition_sets_the_level():
    result = assess(conditions(wind=30, rain=0.6, snow=0.1), load_lb=20_000)
    assert result.level is SEVERE
    assert result.causes == ["rain"]
    assert not result.raised_by_load


def test_equally_bad_conditions_are_all_reported():
    assert assess(conditions(wind=36, snow=1.5), load_lb=0).causes == ["wind", "snow"]


def test_reports_when_the_load_raised_the_level():
    assert assess(conditions(wind=40), load_lb=42_000).raised_by_load
    # Rain is already worse than the raised wind level, so the load is not the reason.
    assert not assess(conditions(wind=40, rain=1.5), load_lb=42_000).raised_by_load


def test_load_does_not_affect_rain_or_snow():
    assert assess(conditions(rain=0.3, snow=1.2), load_lb=80_000).level is HIGH


def test_gusts_are_shown_but_do_not_change_the_level():
    assert assess(conditions(wind=20, gust=60), load_lb=45_000).level is LOW
