import unittest
from datetime import datetime, timezone

from workbench import ephemeris, timebase
from workbench.units import J2000_JD


class JulianDates(unittest.TestCase):
    def test_j2000(self):
        self.assertEqual(timebase.jd_from_utc(datetime(2000, 1, 1, 12, tzinfo=timezone.utc)), J2000_JD)

    def test_round_trip(self):
        value = datetime(2026, 12, 14, 20, 30, tzinfo=timezone.utc)
        jd = timebase.jd_from_utc(value)
        error = abs((timebase.utc_from_jd(jd) - value).total_seconds())
        self.assertLess(error, 1.0e-3)
        self.assertEqual(timebase.format_utc(jd), "2026-12-14 20:30 UTC")

    def test_tdb_offset_is_explicit_and_epoch_dependent(self):
        j2000 = (timebase.jd_tdb_from_jd_utc(J2000_JD) - J2000_JD) * 86400.0
        y1800 = (timebase.jd_tdb_from_jd_utc(2378496.5) - 2378496.5) * 86400.0
        self.assertAlmostEqual(j2000, 63.8, delta=0.2)
        self.assertAlmostEqual(y1800, 13.7, delta=0.2)
        self.assertGreater(j2000, y1800 + 40.0)


class ClockBounds(unittest.TestCase):
    def test_clamps_and_reports(self):
        clock = timebase.Clock(jd=2461041.5)
        self.assertTrue(clock.set_jd(2_350_000.0))
        self.assertTrue(clock.clamped)
        self.assertGreaterEqual(clock.jd, clock.start_jd)

    def test_rate_and_pause(self):
        clock = timebase.Clock(jd=2461041.5)
        clock.set_rate_label("1 day/s")
        self.assertFalse(clock.advance(10.0))
        clock.paused = False
        self.assertTrue(clock.advance(1.0))
        self.assertAlmostEqual(clock.jd, 2461042.5, places=6)
        clock.reverse = True
        clock.advance(1.0)
        self.assertAlmostEqual(clock.jd, 2461041.5, places=6)

    def test_bad_rate(self):
        with self.assertRaises(timebase.TimeError):
            timebase.Clock().set_rate_label("warp 9")

    def test_non_finite_clock_values_are_rejected(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.assertRaises(timebase.TimeError):
                timebase.Clock(jd=value)
        clock = timebase.Clock()
        clock.paused = False
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.assertRaises(timebase.TimeError):
                clock.advance(value)

    def test_last_clock_second_is_inside_the_ephemeris(self):
        clock = timebase.Clock(jd=timebase.jd_from_utc(timebase.COVERAGE_END))
        self.assertLessEqual(clock.jd_tdb, ephemeris.COVERAGE_JD[1])
        # This is the call the renderer makes every frame at the boundary.
        ephemeris.heliocentric_au("earth", clock.jd_tdb)


if __name__ == "__main__":
    unittest.main()
