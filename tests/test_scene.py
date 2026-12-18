import math
import unittest

from workbench import ephemeris
from workbench.catalog import Catalog
from workbench.render import scene as sc
from workbench.units import AU_M


class ScaleContinuity(unittest.TestCase):
    def test_focus_maps_to_origin(self):
        focus = (1.0e11, -2.0e11, 3.0e10)
        for blend in (0.0, 0.5, 1.0):
            self.assertEqual(sc.relative(focus, focus, "exploration", blend), (0.0, 0.0, 0.0))

    def test_compression_is_monotonic_and_direction_preserving(self):
        previous = -1.0
        for distance in (1.0e5, 1.0e7, 1.0e9, 1.0e11, 1.0e13, 1.0e15):
            point = (distance, 0.0, 0.0)
            out = sc.compress(point)
            self.assertGreater(math.dist(out, (0.0, 0.0, 0.0)), previous)
            self.assertLessEqual(out[0], point[0])
            self.assertAlmostEqual(out[1], 0.0)
            previous = math.dist(out, (0.0, 0.0, 0.0))

    def test_scale_change_is_smooth(self):
        focus = (0.0, 0.0, 0.0)
        point = (4.0e11, 1.0e11, 0.0)
        last = None
        for i in range(61):
            blend = i / 60.0
            current = sc.relative(point, focus, "exploration", blend)
            if last is not None:
                step = math.dist(current, last)
                self.assertLess(step, 0.02 * math.dist(point, focus))
            last = current

    def test_label_change_does_not_snap_when_blend_is_complete(self):
        focus = (0.0, 0.0, 0.0)
        point = (1.0e11, 0.0, 0.0)
        physical = sc.relative(point, focus, "physical", 0.0)
        exploration = sc.relative(point, focus, "exploration", 1.0)
        self.assertEqual(len(physical), len(exploration))
        # A full blend must give the compressed value even if the label says
        # "physical"; the label alone must never snap the geometry.
        mislabelled = sc.relative(point, focus, "physical", 1.0)
        self.assertAlmostEqual(math.dist(mislabelled, exploration), 0.0, places=6)

    def test_return_from_close_orbit_to_star_scale(self):
        catalog = Catalog()
        earth = ephemeris.heliocentric_au("earth", 2461041.5)
        moon = ephemeris.heliocentric_au("moon", 2461041.5)
        earth_m = tuple(v * AU_M for v in earth)
        moon_m = tuple(v * AU_M for v in moon)
        offsets = []
        for blend in (0.0, 0.25, 0.5, 0.75, 1.0):
            offsets.append(sc.relative(moon_m, earth_m, "exploration", blend))
        for offset in offsets:
            self.assertTrue(all(math.isfinite(v) for v in offset))
            self.assertLess(math.dist(offset, (0.0, 0.0, 0.0)), 1.0e13)


class SpritesAndMarkers(unittest.TestCase):
    def test_star_size_never_explodes(self):
        for value in (-10.0, 0.0, 0.5, 1.0, 100.0):
            self.assertLessEqual(sc.star_point_size(value), 4.0)
            self.assertGreaterEqual(sc.star_point_size(value), 1.0)

    def test_lod_increases_with_size(self):
        low = sc.lod_for_screen_radius(2.0)
        high = sc.lod_for_screen_radius(400.0)
        self.assertLess(low[0], high[0])
        self.assertLess(low[1], high[1])

    def test_minimum_camera_distance_is_outside_the_body(self):
        earth_radius = 6.371e6
        self.assertGreater(sc.minimum_camera_distance(earth_radius), earth_radius)
        self.assertGreaterEqual(sc.minimum_camera_distance(1.0), 1.0e5)

    def test_solar_bodies_use_their_own_colors(self):
        catalog = Catalog()
        bodies = {body.id: body for body in sc.solar_bodies(2461041.5, catalog)}
        self.assertNotEqual(bodies["earth"].color, bodies["mars"].color)
        self.assertEqual(bodies["earth"].color, sc.rgb(catalog.get("earth").color))

    def test_screen_radius_uses_distance(self):
        near = sc.screen_radius_px(6.371e6, 2.6e7, 55.0, 900)
        far = sc.screen_radius_px(6.371e6, 2.6e8, 55.0, 900)
        self.assertGreater(near, far)
        self.assertGreater(near, 50.0)


class SolarScene(unittest.TestCase):
    def test_all_bodies_present_and_finite(self):
        bodies = sc.solar_bodies(2461041.5)
        self.assertEqual(len(bodies), 10)
        ids = {body.id for body in bodies}
        self.assertIn("earth", ids)
        self.assertIn("moon", ids)
        for body in bodies:
            self.assertTrue(all(math.isfinite(v) for v in body.position_m))
            self.assertGreater(body.radius_m, 0.0)

    def test_deep_positions_keep_direction(self):
        catalog = Catalog()
        record = catalog.get("trappist-1e")
        point = sc.deep_position(record)
        radius = math.dist(point, (0.0, 0.0, 0.0))
        self.assertGreater(radius, 0.0)
        ra = math.radians(record.ra_deg)
        dec = math.radians(record.dec_deg)
        expected = sc.to_world((math.cos(dec) * math.cos(ra),
                                math.cos(dec) * math.sin(ra), math.sin(dec)))
        unit = tuple(v / radius for v in point)
        self.assertLess(math.dist(unit, expected), 1e-12)


if __name__ == "__main__":
    unittest.main()
