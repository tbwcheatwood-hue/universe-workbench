"""J2000 Solar System ephemeris.

Planets use JPL's approximate Keplerian elements (valid 1800-2050).  The Moon
uses the main periodic terms of the Meeus/ELP abridged lunar theory, rotated
from the mean equinox of date to J2000.  Every function names its frame, time
scale and units; nothing extrapolates outside the published coverage.
"""
from __future__ import annotations

from math import atan2, cos, degrees, hypot, pi, radians, sin, sqrt

from workbench.units import ECLIPTIC_J2000, J2000_JD

AU_KM = 149_597_870.7
JPL_SOURCE = "https://ssd.jpl.nasa.gov/planets/approx_pos.html"
COVERAGE_JD = (2_378_496.5, 2_470_172.5)  # 1800-01-01 .. 2050-12-31 TDB
EARTH_MOON_MASS_RATIO = 0.0123000371
_EARTH_FRACTION = EARTH_MOON_MASS_RATIO / (1.0 + EARTH_MOON_MASS_RATIO)
PLANETS = ("mercury", "venus", "earth", "mars", "jupiter", "saturn", "uranus", "neptune")

# a (AU), e, I (deg), L (deg), longitude of perihelion (deg), node (deg);
# second tuple is the rate per Julian century.  NASA/JPL approximate positions.
ELEMENTS = {
    "mercury": ((0.38709927, 0.20563593, 7.00497902, 252.25032350, 77.45779628, 48.33076593),
                (0.00000037, 0.00001906, -0.00594749, 149472.67411175, 0.16047689, -0.12534081)),
    "venus": ((0.72333566, 0.00677672, 3.39467605, 181.97909950, 131.60246718, 76.67984255),
              (0.00000390, -0.00004107, -0.00078890, 58517.81538729, 0.00268329, -0.27769418)),
    "earth": ((1.00000261, 0.01671123, -0.00001531, 100.46457166, 102.93768193, 0.0),
              (0.00000562, -0.00004392, -0.01294668, 35999.37244981, 0.32327364, 0.0)),
    "mars": ((1.52371034, 0.09339410, 1.84969142, -4.55343205, -23.94362959, 49.55953891),
             (0.00001847, 0.00007882, -0.00813131, 19140.30268499, 0.44441088, -0.29257343)),
    "jupiter": ((5.20288700, 0.04838624, 1.30439695, 34.39644051, 14.72847983, 100.47390909),
                (-0.00011607, -0.00013253, -0.00183714, 3034.74612775, 0.21252668, 0.20469106)),
    "saturn": ((9.53667594, 0.05386179, 2.48599187, 49.95424423, 92.59887831, 113.66242448),
               (-0.00125060, -0.00050991, 0.00193609, 1222.49362201, -0.41897216, -0.28867794)),
    "uranus": ((19.18916464, 0.04725744, 0.77263783, 313.23810451, 170.95427630, 74.01692503),
               (-0.00196176, -0.00004397, -0.00242939, 428.48202785, 0.40805281, 0.04240589)),
    "neptune": ((30.06992276, 0.00859048, 1.77004347, -55.12002969, 44.96476227, 131.78422574),
                (0.00026291, 0.00005105, 0.00035372, 218.45945325, -0.32241464, -0.00508664)),
}

# Meeus, Astronomical Algorithms, ch. 47, abridged.  Arguments are integer
# multipliers of D, M, M' and F.  Units: 1e-6 degree, 1e-3 km.
_MOON_LON = (
    (0, 0, 1, 0, 6288774), (2, 0, -1, 0, 1274027), (2, 0, 0, 0, 658314),
    (0, 0, 2, 0, 213618), (0, 1, 0, 0, -185116), (0, 0, 0, 2, -114332),
    (2, 0, -2, 0, 58793), (2, -1, -1, 0, 57066), (2, 0, 1, 0, 53322),
    (2, -1, 0, 0, 45758), (0, 1, -1, 0, -40923), (1, 0, 0, 0, -34720),
    (0, 1, 1, 0, -30383), (2, 0, 0, -2, 15327), (0, 0, 1, 2, -12528),
    (0, 0, 1, -2, 10980), (4, 0, -1, 0, 10675), (0, 0, 3, 0, 10034),
    (4, 0, -2, 0, 8548), (2, 1, -1, 0, -7888), (2, 1, 0, 0, -6766),
    (1, 0, -1, 0, -5163), (1, 1, 0, 0, 4987), (2, -1, 1, 0, 4036),
    (2, 0, 2, 0, 3994), (4, 0, 0, 0, 3861), (2, 0, -3, 0, 3665),
)
_MOON_DIST = (
    (0, 0, 1, 0, -20905355), (2, 0, -1, 0, -3699111), (2, 0, 0, 0, -2955968),
    (0, 0, 2, 0, -569925), (0, 1, 0, 0, 48888), (0, 0, 0, 2, -3149),
    (2, 0, -2, 0, 246158), (2, -1, -1, 0, -152138), (2, 0, 1, 0, -170733),
    (2, -1, 0, 0, -204586), (0, 1, -1, 0, -129620), (1, 0, 0, 0, 108743),
    (0, 1, 1, 0, 104755), (2, 0, 0, -2, 10321), (4, 0, -1, 0, 79661),
    (0, 0, 1, -2, -34782), (0, 0, 1, 2, -23210), (2, -1, -2, 0, -21636),
    (4, 0, -2, 0, 24208), (2, 1, -1, 0, 30824), (1, 0, 1, 0, -8379),
)
_MOON_LAT = (
    (0, 0, 0, 1, 5128122), (0, 0, 1, 1, 280602), (0, 0, 1, -1, 277693),
    (2, 0, 0, -1, 173237), (2, 0, -1, 1, 55413), (2, 0, -1, -1, 46271),
    (2, 0, 0, 1, 32573), (0, 0, 2, 1, 17198), (2, 0, 1, -1, 9266),
    (0, 1, 0, -1, 8822), (2, 0, -2, -1, 8216), (2, 0, 1, 1, 4200),
    (2, 1, 0, -1, -3359), (2, -1, 0, 1, 2463), (2, -1, -1, 1, 2211),
    (0, 1, 1, 1, 2065), (0, 1, -1, -1, -1870), (2, 0, 0, -3, 1828),
)


class EphemerisError(ValueError):
    pass


def coverage(jd_tdb: float) -> bool:
    return COVERAGE_JD[0] <= jd_tdb <= COVERAGE_JD[1]


def _check(jd_tdb: float) -> None:
    if not coverage(jd_tdb):
        raise EphemerisError(
            "Ephemeris coverage is 1800-01-01 to 2050-12-31 TDB. "
            "Scrub inside that interval; the workbench does not extrapolate."
        )


def _solve_eccentric(mean_anomaly: float, e: float) -> float:
    m = (mean_anomaly + pi) % (2 * pi) - pi
    ecc = m if e < 0.8 else pi
    for _ in range(30):
        f = ecc - e * sin(ecc) - m
        step = f / (1 - e * cos(ecc))
        ecc -= step
        if abs(step) < 1e-14:
            break
    return ecc


def _elements(name: str, jd_tdb: float):
    """a, e, i, mean anomaly, argument of perihelion, node.

    The JPL table gives the longitude of perihelion.  The in-plane rotation
    needs the argument of perihelion, w = longitude - node, so the node is not
    applied twice (Earth has node 0, which hid this for every other planet).
    """
    base, rate = ELEMENTS[name]
    t = (jd_tdb - J2000_JD) / 36_525.0
    a, e, inc, lon, peri, node = [b + r * t for b, r in zip(base, rate)]
    return (a, e, radians(inc), radians(((lon - peri + 180) % 360) - 180),
            radians(peri - node), radians(node))


def planet_position_au(name: str, jd_tdb: float) -> tuple[float, float, float]:
    """Keplerian position in AU, J2000 mean ecliptic, TDB.

    The JPL table's ``earth`` row is the Earth-Moon barycentre.  Use
    :func:`earth_center_au` for the Earth's centre.
    """
    _check(jd_tdb)
    if name not in ELEMENTS:
        raise EphemerisError(f"No planetary elements for {name!r}.")
    a, e, inc, mean, peri, node = _elements(name, jd_tdb)
    ecc = _solve_eccentric(mean, e)
    x = a * (cos(ecc) - e)
    y = a * sqrt(1.0 - e * e) * sin(ecc)
    xx = x * cos(peri) - y * sin(peri)
    yy = x * sin(peri) + y * cos(peri)
    return (xx * cos(node) - yy * cos(inc) * sin(node),
            xx * sin(node) + yy * cos(inc) * cos(node),
            yy * sin(inc))


def orbit_au(name: str, jd_tdb: float, samples: int = 128) -> list[tuple[float, float, float]]:
    """Sample one full osculating orbit at the given epoch (closed polyline)."""
    _check(jd_tdb)
    if name not in ELEMENTS:
        raise EphemerisError(f"No orbit for {name!r}.")
    a, e, inc, _mean, peri, node = _elements(name, jd_tdb)
    points = []
    for index in range(samples + 1):
        ecc = 2.0 * pi * index / samples
        x = a * (cos(ecc) - e)
        y = a * sqrt(1.0 - e * e) * sin(ecc)
        xx = x * cos(peri) - y * sin(peri)
        yy = x * sin(peri) + y * cos(peri)
        points.append((xx * cos(node) - yy * cos(inc) * sin(node),
                       xx * sin(node) + yy * cos(inc) * cos(node),
                       yy * sin(inc)))
    return points


def moon_geocentric_au(jd_tdb: float) -> tuple[float, float, float]:
    """Geocentric Moon position in AU, J2000 mean ecliptic, TDB.

    Abridged Meeus/ELP: error is a few thousand km in position, which the
    provenance record labels as a teaching model rather than a navigation
    product.
    """
    _check(jd_tdb)
    t = (jd_tdb - J2000_JD) / 36_525.0
    lp = radians(218.3164477 + 481_267.88123421 * t)
    d = radians(297.8501921 + 445_267.1114034 * t)
    m = radians(357.5291092 + 35_999.0502909 * t)
    mp = radians(134.9633964 + 477_198.8675055 * t)
    f = radians(93.2720950 + 483_202.0175233 * t)
    e = 1.0 - 0.002516 * t - 0.0000074 * t * t

    lon_sum = 0.0
    for cd, cm, cmp_, cf, coeff in _MOON_LON:
        lon_sum += coeff * (e ** abs(cm)) * sin(cd * d + cm * m + cmp_ * mp + cf * f)
    lat_sum = 0.0
    for cd, cm, cmp_, cf, coeff in _MOON_LAT:
        lat_sum += coeff * (e ** abs(cm)) * sin(cd * d + cm * m + cmp_ * mp + cf * f)
    dist_sum = 0.0
    for cd, cm, cmp_, cf, coeff in _MOON_DIST:
        dist_sum += coeff * (e ** abs(cm)) * cos(cd * d + cm * m + cmp_ * mp + cf * f)

    lon = lp + radians(lon_sum / 1.0e6)
    lat = radians(lat_sum / 1.0e6)
    distance_km = 385_000.56 + dist_sum / 1000.0
    # Mean equinox of date -> J2000.  The lunar latitude is left untouched;
    # the residual is far below the model's stated accuracy.
    lon -= radians(1.396_971 * t)
    x = distance_km * cos(lat) * cos(lon)
    y = distance_km * cos(lat) * sin(lon)
    z = distance_km * sin(lat)
    scale = 1.0 / AU_KM
    return (x * scale, y * scale, z * scale)


def earth_center_au(jd_tdb: float) -> tuple[float, float, float]:
    """Earth's centre from the JPL barycentre row minus the lunar offset.

    The correction is q * r_moon, q = m_moon / (m_earth + m_moon), and is at
    most about 4,670 km.  It makes the Earth comparison like-for-like with
    Horizons target 399.
    """
    emb = planet_position_au("earth", jd_tdb)
    mx, my, mz = moon_geocentric_au(jd_tdb)
    return (emb[0] - _EARTH_FRACTION * mx,
            emb[1] - _EARTH_FRACTION * my,
            emb[2] - _EARTH_FRACTION * mz)


def heliocentric_au(name: str, jd_tdb: float) -> tuple[float, float, float]:
    """Heliocentric position for any modelled Solar System body, AU."""
    if name == "sun":
        _check(jd_tdb)
        return (0.0, 0.0, 0.0)
    if name == "earth":
        _check(jd_tdb)
        return earth_center_au(jd_tdb)
    if name == "moon":
        ex, ey, ez = earth_center_au(jd_tdb)
        mx, my, mz = moon_geocentric_au(jd_tdb)
        return (ex + mx, ey + my, ez + mz)
    return planet_position_au(name, jd_tdb)


def distance_au(a: str | tuple, b: str | tuple, jd_tdb: float) -> float:
    pa = heliocentric_au(a, jd_tdb) if isinstance(a, str) else a
    pb = heliocentric_au(b, jd_tdb) if isinstance(b, str) else b
    return sqrt(sum((x - y) ** 2 for x, y in zip(pa, pb)))


def angular_separation_deg(a: tuple, b: tuple) -> float:
    na = sqrt(sum(x * x for x in a)) or 1.0
    nb = sqrt(sum(x * x for x in b)) or 1.0
    dot = sum(x * y for x, y in zip(a, b)) / (na * nb)
    return degrees(_acos(clamp(dot, -1.0, 1.0)))


def _acos(value: float) -> float:
    from math import acos
    return acos(value)


def clamp(value: float, low: float, high: float) -> float:
    return low if value < low else high if value > high else value


def of_date_lon_lat_deg(position_au: tuple) -> tuple[float, float, float]:
    """J2000 ecliptic longitude, latitude and radius, for diagnostics.

    The function name is historical; the input is a J2000 vector, not a
    vector of date.
    """
    x, y, z = position_au
    radius = sqrt(x * x + y * y + z * z)
    return degrees(atan2(y, x)) % 360.0, degrees(atan2(z, hypot(x, y))), radius


__all__ = [
    "AU_KM", "JPL_SOURCE", "COVERAGE_JD", "PLANETS", "ELEMENTS", "EphemerisError",
    "coverage", "planet_position_au", "orbit_au", "moon_geocentric_au",
    "earth_center_au", "EARTH_MOON_MASS_RATIO", "heliocentric_au",
    "distance_au", "angular_separation_deg", "of_date_lon_lat_deg", "ECLIPTIC_J2000",
]
