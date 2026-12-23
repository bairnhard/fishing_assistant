"""Sun and moon events for one local day, calculated offline with PyEphem."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, tzinfo
from functools import partial

import ephem


@dataclass(frozen=True)
class DayEvents:
    """Local times of the events used for scoring. None if one does not occur."""

    moon_phase: float  # 0 = new moon, 0.5 = full moon
    sunrise: datetime | None
    sunset: datetime | None
    moonrise: datetime | None
    moonset: datetime | None
    moon_transit: datetime | None
    moon_underfoot: datetime | None


def _ephem_date(value: datetime) -> ephem.Date:
    return ephem.Date(value.astimezone(UTC).replace(tzinfo=None))


def day_events(day: date, tz: tzinfo, latitude: float, longitude: float) -> DayEvents:
    """Calculate the events for a calendar day at a location."""
    observer = ephem.Observer()
    observer.lat = str(latitude)
    observer.lon = str(longitude)
    # 34' of refraction. Sunrise uses the upper limb, moonrise the centre.
    observer.pressure = 0
    observer.horizon = "-0:34"
    midnight = _ephem_date(datetime.combine(day, time(), tz))

    def first(find: Callable, body: ephem.Body) -> datetime | None:
        observer.date = midnight
        try:
            found = find(body)
        except ephem.CircumpolarError:
            return None
        local = found.datetime().replace(tzinfo=UTC).astimezone(tz)
        return local if local.date() == day else None

    noon = _ephem_date(datetime.combine(day, time(12), tz))
    previous_new = ephem.previous_new_moon(noon)
    next_new = ephem.next_new_moon(noon)

    return DayEvents(
        moon_phase=(noon - previous_new) / (next_new - previous_new),
        sunrise=first(observer.next_rising, ephem.Sun()),
        sunset=first(observer.next_setting, ephem.Sun()),
        moonrise=first(partial(observer.next_rising, use_center=True), ephem.Moon()),
        moonset=first(partial(observer.next_setting, use_center=True), ephem.Moon()),
        moon_transit=first(observer.next_transit, ephem.Moon()),
        moon_underfoot=first(observer.next_antitransit, ephem.Moon()),
    )


def week_events(
    days: list[date], tz: tzinfo, latitude: float, longitude: float
) -> dict[date, DayEvents]:
    """Calculate events for several days (CPU bound, run in an executor)."""
    return {day: day_events(day, tz, latitude, longitude) for day in days}
