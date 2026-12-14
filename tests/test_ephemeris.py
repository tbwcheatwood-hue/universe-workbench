import json
import math
import re
import unittest
from pathlib import Path

from workbench import ephemeris

HORIZONS = Path(__file__).resolve().parent.parent / "workbench" / "data" / "horizons"


def vectors(path):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))["result"]
    block = re.search(r"\$\$SOE(.*?)\$\$EOE", raw, re.S).group(1).strip().splitlines()
    jd = float(block[0].split()[0])
    text = " ".join(block[1:3])
    xyz = [float(v) for v in re.findall(r"(?<![A-Z])[XYZ]\s*=\s*([-+0-9.E]+)", text)]
    return jd, tuple(xyz)


class HorizonsAgreement(unittest.TestCase):
    def test_earth_against_horizons(self):
        for name in ("earth-1800.json", "earth-2000.json", "earth.json", "earth-2050.json"):
            jd, expected = vectors(HORIZONS / name)
            got = ephemeris.heliocentric_au("earth", jd)
            error_au = math.dist(got, expected)
            self.assertLess(error_au, 1.0e-4, f"{name}: {error_au * ephemeris.AU_KM:.0f} km")

    def test_moon_against_horizons(self):
        for name in ("moon-1800.json", "moon-2000.json", "moon.json", "moon-2050.json"):
            jd, expected = vectors(HORIZONS / name)
            got = ephemeris.heliocentric_au("moon", jd)
            self.assertLess(math.dist(got, expected), 2.0e-4)

    def test_moon_geocentric_against_horizons(self):
        for stem in ("1800", "2000", "", "2050"):
            moon_name = "moon.json" if not stem else f"moon-{stem}.json"
            earth_name = "earth.json" if not stem else f"earth-{stem}.json"
            jd, moon_expected = vectors(HORIZONS / moon_name)
            _, earth_expected = vectors(HORIZONS / earth_name)
            expected = tuple(a - b for a, b in zip(moon_expected, earth_expected))
            got = ephemeris.moon_geocentric_au(jd)
            error_km = math.dist(got, expected) * ephemeris.AU_KM
            self.assertLess(error_km, 400.0, f"{stem or 2026}: {error_km:.0f} km")


class Coverage(unittest.TestCase):
    def test_refuses_to_extrapolate(self):
        with self.assertRaises(ephemeris.EphemerisError):
            ephemeris.heliocentric_au("earth", 2_300_000.0)
        with self.assertRaises(ephemeris.EphemerisError):
            ephemeris.heliocentric_au("earth", 2_480_000.0)

    def test_boundaries_are_usable(self):
        for jd in (2378496.5, 2469807.5, 2470172.4):
            position = ephemeris.heliocentric_au("earth", jd)
            self.assertTrue(math.dist(position, (0.0, 0.0, 0.0)) > 0.9)

    def test_orbit_is_closed(self):
        points = ephemeris.orbit_au("mars", 2_461_041.5, 64)
        self.assertEqual(len(points), 65)
        self.assertAlmostEqual(math.dist(points[0], points[-1]), 0.0, places=9)

    def test_earth_speed(self):
        speed = math.dist(ephemeris.planet_position_au("earth", 2_461_041.0),
                          ephemeris.planet_position_au("earth", 2_461_042.0))
        self.assertAlmostEqual(speed * ephemeris.AU_KM / 86400.0, 29.8, delta=1.5)


if __name__ == "__main__":
    unittest.main()
