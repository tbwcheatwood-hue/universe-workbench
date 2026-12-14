"""Units, constants and the explicit reference frames used by the workbench.

All physics runs in double-precision Python floats with SI or astronomical
units named in the function signatures.  Scene rendering converts to
camera-relative metres only at the last step.
"""
from __future__ import annotations

from dataclasses import dataclass

AU_KM = 149_597_870.7
AU_M = AU_KM * 1000.0
LY_M = 9.4607304725808e15
PARSEC_M = 3.0856775814913673e16
DAY_S = 86_400.0
YEAR_S = 365.25 * DAY_S
C_M_S = 299_792_458.0
G_M3_KG_S2 = 6.67430e-11
SOLAR_MASS_KG = 1.98847e30
SOLAR_RADIUS_KM = 695_700.0
EARTH_RADIUS_KM = 6_371.0
MOON_RADIUS_KM = 1_737.4
JUPITER_RADIUS_KM = 69_911.0
KM_PER_LY = LY_M / 1000.0
KM_PER_PC = PARSEC_M / 1000.0
J2000_JD = 2_451_545.0
RS_SUN_KM = 2.953_250_08
# TDB is approximated with a Delta T table in workbench/timebase.py.  There is
# no single offset that is valid from 1800 to 2050.


@dataclass(frozen=True)
class Frame:
    """A named coordinate frame with its epoch, centre and time scale."""

    name: str
    center: str
    orientation: str
    time_scale: str
    units: str
    note: str = ""


# The export frame used by sim/ephemeris.py for every Solar System position.
ECLIPTIC_J2000 = Frame(
    name="ECL-J2000",
    center="Sun body centre",
    orientation="mean ecliptic and equinox of J2000.0",
    time_scale="TDB",
    units="AU",
    note="Keplerian elements from JPL's approximate planetary tables; "
         "valid 1800-01-01 to 2050-12-31. Planets are already J2000; the lunar "
         "model applies a mean-equinox precession correction. The JPL Earth row "
         "is the Earth-Moon barycentre and is corrected to Earth's centre at run time.",
)

ICRS = Frame(
    name="ICRS",
    center="Solar System barycentre",
    orientation="right ascension / declination",
    time_scale="not time-dependent",
    units="degrees, light-years",
    note="Deep-sky directions only; distances are displayed, never used to infer "
         "a three-dimensional position the catalogue does not measure.",
)

BODY_RADIUS_KM = {
    "sun": SOLAR_RADIUS_KM,
    "mercury": 2_439.7,
    "venus": 6_051.8,
    "earth": EARTH_RADIUS_KM,
    "moon": MOON_RADIUS_KM,
    "mars": 3_389.5,
    "jupiter": JUPITER_RADIUS_KM,
    "saturn": 58_232.0,
    "uranus": 25_362.0,
    "neptune": 24_622.0,
}


def au_to_m(value: float) -> float:
    return value * AU_M


def m_to_au(value: float) -> float:
    return value / AU_M


def km_to_m(value: float) -> float:
    return value * 1000.0


def m_to_km(value: float) -> float:
    return value / 1000.0


def format_distance(meters: float) -> str:
    """Short human-readable distance, using km, AU, ly or Mly."""
    meters = abs(float(meters))
    if meters < 1.0e6:
        return f"{meters / 1000.0:,.0f} km"
    if meters < 0.05 * AU_M:
        return f"{meters / 1000.0:,.0f} km"
    if meters < 0.01 * LY_M:
        return f"{meters / AU_M:,.3f} AU"
    if meters < 1.0e9 * LY_M:
        return f"{meters / LY_M:,.1f} ly"
    return f"{meters / LY_M / 1.0e6:,.2f} Mly"


def format_angle_deg(degrees: float) -> str:
    degrees = abs(float(degrees))
    if degrees < 1.0 / 60.0:
        return f"{degrees * 3600.0:,.2f} arcsec"
    if degrees < 1.0:
        return f"{degrees * 60.0:,.1f} arcmin"
    return f"{degrees:,.2f} deg"
