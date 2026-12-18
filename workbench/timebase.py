"""Simulation time: UTC display, TDB export, bounded playback and scrubbing.

The app clock is UTC.  Ephemeris code receives TDB with a tabulated,
documented offset.  The offset is too small to matter for the approximate
elements, but it is recorded instead of silently dropped.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from math import isfinite

from workbench.units import J2000_JD

UTC = timezone.utc
J2000_EPOCH = datetime(2000, 1, 1, 12, tzinfo=UTC)
COVERAGE_START = datetime(1800, 1, 1, tzinfo=UTC)
# The ephemeris is bounded in TDB, but the clock is UTC.  At 2050 the Delta T
# offset is about 80 s, so 23:59:59 UTC would convert to 2051-01-01 TDB and
# leave the published table.  Stop at 23:58:39 UTC instead: the TDB value is
# still inside the inclusive bound and the clock never asks for extrapolation.
COVERAGE_END = datetime(2050, 12, 31, 23, 58, 39, tzinfo=UTC)

# Label, days of simulated time per real second.
RATES = (
    ("Real time", 1.0 / 86_400.0),
    ("1 min/s", 1.0 / 1_440.0),
    ("1 hour/s", 1.0 / 24.0),
    ("1 day/s", 1.0),
    ("30 days/s", 30.0),
    ("1 year/s", 365.25),
    ("10 years/s", 3_652.5),
)


class TimeError(ValueError):
    pass


def jd_from_utc(value: datetime) -> float:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return J2000_JD + (value.astimezone(UTC) - J2000_EPOCH).total_seconds() / 86_400.0


def utc_from_jd(jd: float) -> datetime:
    if not isfinite(jd):
        raise TimeError("Julian date must be finite.")
    return J2000_EPOCH + timedelta(days=float(jd) - J2000_JD)


def parse_utc(text: str) -> datetime:
    raw = str(text).strip().replace("Z", "+00:00")
    try:
        value = datetime.fromisoformat(raw)
    except ValueError:
        raise TimeError("Use an ISO date such as 2026-12-14 or 2026-12-14T20:00Z.") from None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


# TT-UT1 (Delta T) in seconds at ten-year marks, from the NASA/Espenak-Meeus
# polynomial tables; values after 2020 are extrapolations.  The app labels this
# as an approximation, not a navigation-grade time conversion.
_DELTA_T = (
    (1800, 13.7), (1810, 12.5), (1820, 12.0), (1830, 7.7), (1840, 5.7),
    (1850, 7.1), (1860, 7.9), (1870, 1.6), (1880, -5.5), (1890, -6.0),
    (1900, -2.8), (1910, 10.4), (1920, 21.2), (1930, 24.0), (1940, 24.3),
    (1950, 29.1), (1960, 33.1), (1970, 40.2), (1980, 50.5), (1990, 56.9),
    (2000, 63.8), (2010, 66.1), (2020, 69.4), (2030, 72.5), (2040, 76.0),
    (2050, 80.0),
)
DELTA_T_SOURCE = "https://eclipse.gsfc.nasa.gov/SEcat5/deltatpoly.html"


def delta_t_seconds(jd: float) -> float:
    """Approximate TT-UT1 in seconds, interpolated at ten-year marks."""
    year = 2000.0 + (float(jd) - J2000_JD) / 365.25
    if year <= _DELTA_T[0][0]:
        return _DELTA_T[0][1]
    for (y0, v0), (y1, v1) in zip(_DELTA_T, _DELTA_T[1:]):
        if year <= y1:
            return v0 + (v1 - v0) * (year - y0) / (y1 - y0)
    return _DELTA_T[-1][1]


def jd_tdb_from_jd_utc(jd: float) -> float:
    """Approximate TDB for the export frame.

    TDB-TT is below 2 ms; this uses TT-UT1 from the table above.  It is a
    teaching approximation, not a navigation-grade conversion.
    """
    return float(jd) + delta_t_seconds(jd) / 86_400.0


def in_coverage(jd: float) -> bool:
    return jd_from_utc(COVERAGE_START) <= jd <= jd_from_utc(COVERAGE_END)


def format_utc(jd: float) -> str:
    # Round to the nearest second so float noise never shows 20:29:59.999.
    value = utc_from_jd(jd) + timedelta(microseconds=500_000)
    return value.strftime("%Y-%m-%d %H:%M UTC")


def format_jd(jd: float) -> str:
    return f"JD {jd:,.5f}"


class Clock:
    """A bounded, reversible clock.  It never extrapolates past coverage."""

    def __init__(self, jd: float | None = None, rate_index: int = 4):
        self.start_jd = jd_from_utc(COVERAGE_START)
        self.end_jd = jd_from_utc(COVERAGE_END)
        if jd is not None and not isfinite(jd):
            raise TimeError("Julian date must be finite.")
        self.jd = self.start_jd if jd is None else float(jd)
        self.rate_index = max(0, min(len(RATES) - 1, int(rate_index)))
        self.paused = True
        self.reverse = False
        self.clamped = False
        self._clamp()

    @property
    def rate_label(self) -> str:
        return RATES[self.rate_index][0]

    @property
    def rate_days_per_second(self) -> float:
        value = RATES[self.rate_index][1]
        return -value if self.reverse else value

    @property
    def rate_days_per_day(self) -> float:
        """Signed days of simulated time per real day (for display)."""
        return self.rate_days_per_second * 86_400.0

    def set_rate_index(self, index: int) -> None:
        self.rate_index = max(0, min(len(RATES) - 1, int(index)))

    def set_rate_label(self, label: str) -> None:
        for index, (name, _) in enumerate(RATES):
            if name == label:
                self.rate_index = index
                return
        raise TimeError(f"Unknown rate: {label}")

    def set_jd(self, jd: float) -> bool:
        """Scrub to a Julian date.  Returns True when coverage clamped it."""
        if not isfinite(jd):
            raise TimeError("Julian date must be finite.")
        self.jd = float(jd)
        self._clamp()
        return self.clamped

    def scrub(self, days: float) -> bool:
        return self.set_jd(self.jd + float(days))

    def advance(self, real_seconds: float) -> bool:
        if not isfinite(real_seconds):
            raise TimeError("Elapsed time must be finite.")
        if self.paused or real_seconds <= 0:
            return False
        before = self.jd
        self.jd += real_seconds * self.rate_days_per_second
        self._clamp()
        return self.jd != before

    def _clamp(self) -> bool:
        value = self.jd
        self.jd = max(self.start_jd, min(self.end_jd, self.jd))
        self.clamped = self.jd != value
        return not self.clamped

    @property
    def jd_tdb(self) -> float:
        return jd_tdb_from_jd_utc(self.jd)

    def status(self) -> str:
        text = f"{format_utc(self.jd)}  |  {format_jd(self.jd)}  |  rate {self.rate_label}"
        if self.paused:
            text += "  |  paused"
        if self.clamped:
            text += "  |  at 1800-2050 coverage limit (no extrapolation)"
        return text
