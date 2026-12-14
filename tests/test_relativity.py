import math
import unittest

from workbench import relativity as r


class CaptureThreshold(unittest.TestCase):
    def test_analytic_value(self):
        self.assertAlmostEqual(r.B_CRITICAL_RS, 3.0 * math.sqrt(3.0) / 2.0, places=12)

    def test_rays_either_side(self):
        self.assertEqual(r.integrate_ray(2.55).outcome, "captured")
        self.assertEqual(r.integrate_ray(2.65).outcome, "escaped")

    def test_bisection_reproduces_threshold(self):
        found = r.critical_impact_scan(low=2.0, high=3.2, tolerance=5.0e-4)
        self.assertAlmostEqual(found, r.B_CRITICAL_RS, delta=5.0e-3)

    def test_no_spurious_capture_far_out(self):
        for b in (5.0, 20.0, 100.0):
            self.assertEqual(r.integrate_ray(b, step=1e-3).outcome, "escaped")


class WeakField(unittest.TestCase):
    def test_deflection_approaches_two_over_b(self):
        ray = r.integrate_ray(200.0, step=1e-3)
        self.assertEqual(ray.outcome, "escaped")
        weak = r.weak_field_deflection_rad(200.0)
        self.assertLess(abs(ray.deflection_rad / weak - 1.0), 1.0e-3)

    def test_two_term_formula(self):
        self.assertAlmostEqual(r.weak_field_deflection_rad(10.0),
                               0.2 + 15.0 * math.pi / 1600.0, places=12)


class ClosedForms(unittest.TestCase):
    def test_clock(self):
        self.assertAlmostEqual(r.clock_rate(4.0), math.sqrt(0.75), places=12)
        self.assertAlmostEqual(r.clock_rate(1e9), 1.0, places=8)
        with self.assertRaises(r.RelativityError):
            r.clock_rate(1.0)

    def test_shadow_limit(self):
        check = r.shadow_ratio_check(1.0e5)
        self.assertLess(check["relative_difference"], 1.0e-4)
        with self.assertRaises(r.RelativityError):
            r.shadow_angular_radius_rad(1.4)

    def test_schwarzschild_radius(self):
        self.assertAlmostEqual(r.schwarzschild_radius_km(1.0), 2.95325008, places=8)
        self.assertGreater(r.schwarzschild_radius_km(6.5e9), 1.0e10)

    def test_unmodelled_is_declared(self):
        facts = r.catalog_facts()
        self.assertIn("spin", facts["not_modelled"])
        self.assertGreaterEqual(len(facts["validated"]), 3)


if __name__ == "__main__":
    unittest.main()
