"""Tests for the astronomy and scoring functions."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from custom_components.fishing_assistant.astro import day_events, week_events
from custom_components.fishing_assistant.fish_profiles import FISH_PROFILES
from custom_components.fishing_assistant.score import (
    forecast_days,
    profile_weights,
    score_forecast,
    score_moon_phase,
)
from custom_components.fishing_assistant.sensor import window_status

from .conftest import weather

BERLIN = ZoneInfo("Europe/Berlin")


@pytest.mark.parametrize(
    ("day", "expected"),
    [(date(2026, 12, 9), 0.0), (date(2026, 12, 17), 0.25), (date(2026, 12, 24), 0.5)],
)
def test_moon_phase(day, expected):
    """New moon, first quarter and full moon are told apart."""
    phase = day_events(day, BERLIN, 48.0, 11.1).moon_phase
    assert min(abs(phase - expected), abs(phase - expected - 1)) < 0.04


def test_full_moon_gets_no_new_moon_boost():
    assert (
        score_moon_phase(day_events(date(2026, 12, 24), BERLIN, 48, 11.1).moon_phase)
        == 0.7
    )


def test_sun_times():
    events = day_events(date(2026, 12, 23), BERLIN, 48.137, 11.575)
    assert events.sunrise.strftime("%H:%M") in ("08:01", "08:02", "08:03")
    assert events.sunset.strftime("%H:%M") in ("16:22", "16:23", "16:24")


@pytest.mark.parametrize("latitude", [89.0, -89.0])
def test_polar_day_and_night(latitude):
    events = day_events(date(2026, 12, 23), BERLIN, latitude, 0.0)
    assert events.sunrise is None and events.sunset is None


@pytest.mark.parametrize("body", ["lake", "river", "pond", "reservoir", "unknown"])
def test_weights_sum_to_one(body):
    assert sum(profile_weights(body).values()) == pytest.approx(1)


def _forecast(data, fish="pike"):
    hourly = data["hourly"]
    events = week_events(forecast_days(hourly), BERLIN, 48.0, 11.1)
    return score_forecast(hourly, events, FISH_PROFILES[fish], "lake")


def test_forecast_shape():
    forecast = _forecast(weather())
    assert len(forecast) == 7
    for day in forecast.values():
        assert 0 <= day["score"] <= 10
        start, end = day["best_window"].split(" – ")
        assert int(end[:2]) - int(start[:2]) == 3


def test_falling_pressure_raises_score():
    steady = weather(1)
    falling = weather(1)
    falling["hourly"]["pressure_msl"] = [1030.0 - hour for hour in range(24)]
    # Cool and windy, so neither score is clipped at 10.
    for data in (steady, falling):
        data["hourly"]["temperature_2m"] = [7.0] * 24
        data["hourly"]["wind_speed_10m"] = [8.0] * 24
    assert sum(d["score"] for d in _forecast(falling).values()) > sum(
        d["score"] for d in _forecast(steady).values()
    )


def test_missing_values_are_skipped():
    data = weather(2)
    data["hourly"]["temperature_2m"][:24] = [None] * 24
    data["hourly"]["pressure_msl"][30] = None
    assert len(_forecast(data)) == 1


def test_window_status():
    forecast = {
        "2026-12-23": {"best_window": "04:00 – 07:00"},
        "2026-12-24": {"best_window": "21:00 – 24:00"},
    }

    def at(day, hour, minute=0):
        return window_status(
            forecast, datetime(2026, 12, day, hour, minute, tzinfo=BERLIN)
        )

    assert at(23, 3, 59) == ("Today: 04:00 – 07:00", False)
    assert at(23, 6, 30) == ("Today: 04:00 – 07:00", True)
    assert at(23, 7) == ("Tomorrow: 21:00 – 24:00", False)
    assert at(24, 23, 59) == ("Today: 21:00 – 24:00", True)
    assert at(25, 12) == ("No data", False)
