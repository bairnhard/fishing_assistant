"""Turn hourly weather and astronomy events into daily fishing scores."""

from collections.abc import Mapping
from datetime import date, datetime
from typing import Any

from .astro import DayEvents

PRESSURE_TREND_HOURS = 3
WINDOW_HOURS = 3

BASE_WEIGHTS = {
    "temp": 0.25,
    "cloud": 0.1,
    "pressure": 0.15,
    "wind": 0.1,
    "precip": 0.1,
    "twilight": 0.15,
    "solunar": 0.1,
    "moon": 0.05,
}
BODY_WEIGHTS = {
    "lake": {},
    "river": {"pressure": 0.05, "solunar": 0.05, "precip": 0.2},
    "pond": {"temp": 0.3, "precip": 0.2, "pressure": 0.2},
    "reservoir": {"pressure": 0.1, "solunar": 0.08, "moon": 0.07},
}


def profile_weights(body_type: str) -> dict[str, float]:
    """Return the factor weights for a water body type, summing to 1."""
    weights = BASE_WEIGHTS | BODY_WEIGHTS.get(body_type, {})
    total = sum(weights.values())
    return {key: value / total for key, value in weights.items()}


def scale_score(score: float) -> int:
    """Map the realistic 0.50-0.85 band onto 0-10."""
    return max(0, min(10, round((score - 0.5) / (0.85 - 0.5) * 10)))


def score_temp(temp: float, ideal_range: tuple[float, float]) -> float:
    """Score air temperature (°C), used as a proxy for water temperature."""
    low, high = ideal_range
    if temp < low:
        return max(0, (temp - (low - 10)) / 10)
    if temp > high:
        return max(0, (high + 10 - temp) / 10)
    return 1.0


def score_pressure_trend(change: float | None) -> float:
    """Score the pressure change (hPa) over the last three hours."""
    if change is None:
        return 0.7
    if change < -2:
        return 1.0
    if change > 2:
        return 0.4
    return 0.7


def score_wind(speed: float) -> float:
    """Score wind speed in km/h."""
    if speed < 2:
        return 0.8
    if speed < 6:
        return 1.0
    if speed < 10:
        return 0.6
    return 0.2


def score_precip(amount: float) -> float:
    """Score precipitation in mm per hour."""
    if amount == 0:
        return 0.7
    if amount < 1:
        return 1.0
    if amount < 5:
        return 0.5
    return 0.2


def _near(hour: int, event: datetime | None) -> bool:
    return event is not None and abs(hour - event.hour) <= 1


def score_twilight(hour: int, events: DayEvents) -> float:
    """Boost the hours around sunrise and sunset."""
    return 1.0 if _near(hour, events.sunrise) or _near(hour, events.sunset) else 0.7


def score_moon_phase(phase: float) -> float:
    """Boost the days around new moon."""
    return 1.0 if phase < 0.1 or phase > 0.9 else 0.7


def score_solunar(hour: int, events: DayEvents) -> float:
    """Boost major (transit, underfoot) and minor (rise, set) periods."""
    major = (events.moon_transit, events.moon_underfoot)
    minor = (events.moonrise, events.moonset)
    boost = sum(0.5 for event in major if _near(hour, event))
    boost += sum(0.25 for event in minor if _near(hour, event))
    return min(1.0, 0.6 + boost)


def forecast_days(hourly: Mapping[str, list]) -> list[date]:
    """Return the local dates covered by the weather data."""
    return sorted({datetime.fromisoformat(value).date() for value in hourly["time"]})


def score_forecast(
    hourly: Mapping[str, list],
    events: Mapping[date, DayEvents],
    profile: Mapping[str, Any],
    body_type: str,
) -> dict[str, dict[str, Any]]:
    """Return score and best window per day, keyed by ISO date."""
    weights = profile_weights(body_type)
    pressure = hourly["pressure_msl"]
    days: dict[date, list[tuple[int, float]]] = {}

    for index, value in enumerate(hourly["time"]):
        moment = datetime.fromisoformat(value)
        temp = hourly["temperature_2m"][index]
        cloud = hourly["cloud_cover"][index]
        wind = hourly["wind_speed_10m"][index]
        precip = hourly["precipitation"][index]
        if None in (temp, cloud, wind, precip):
            continue

        earlier = (
            pressure[index - PRESSURE_TREND_HOURS]
            if index >= PRESSURE_TREND_HOURS
            else None
        )
        change = (
            None
            if earlier is None or pressure[index] is None
            else pressure[index] - earlier
        )
        day = events[moment.date()]
        factors = {
            "temp": score_temp(temp, profile["temp_range"]),
            "cloud": 1 - abs(cloud - profile["ideal_cloud"]) / 100,
            "pressure": score_pressure_trend(change),
            "wind": score_wind(wind),
            "precip": score_precip(precip),
            "twilight": score_twilight(moment.hour, day),
            "solunar": score_solunar(moment.hour, day),
            "moon": score_moon_phase(day.moon_phase),
        }
        total = sum(factors[key] * weights[key] for key in weights)
        days.setdefault(moment.date(), []).append((moment.hour, total))

    forecast = {}
    for day, hours in days.items():
        windows = [
            hours[start : start + WINDOW_HOURS]
            for start in range(len(hours) - WINDOW_HOURS + 1)
        ]
        best_window = None
        if windows:
            best = max(windows, key=lambda window: sum(s for _, s in window))
            # The end is the end of the last hour, not its start.
            best_window = f"{best[0][0]:02}:00 – {best[-1][0] + 1:02}:00"
        forecast[day.isoformat()] = {
            "score": scale_score(sum(s for _, s in hours) / len(hours)),
            "best_window": best_window,
        }
    return forecast
