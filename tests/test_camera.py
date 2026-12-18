import math
import unittest

from workbench.render.camera import Camera


class Basis(unittest.TestCase):
    def test_up_is_up(self):
        camera = Camera()
        camera.set_pose(0.0, 0.0, 10.0, 55.0, instant=True)
        camera.focus((0.0, 0.0, 0.0), 10.0, instant=True)
        forward, right, up = camera.basis()
        self.assertAlmostEqual(up[1], 1.0, places=6)
        self.assertAlmostEqual(right[0], 1.0, places=6)
        self.assertAlmostEqual(forward[2], 1.0, places=6)
        point = camera.screen_offset((0.0, 2.0, 10.0), 800, 600)
        self.assertIsNotNone(point)
        self.assertGreater(point[1], 300.0, "a point above the target must project above centre")

    def test_eye_orbit_geometry(self):
        camera = Camera()
        camera.focus((5.0, 0.0, 0.0), 10.0, instant=True)
        camera.set_pose(0.0, 0.0, 10.0, 55.0, instant=True)
        eye = camera.eye()
        self.assertAlmostEqual(eye[0], 5.0, places=6)
        self.assertAlmostEqual(eye[2], -10.0, places=6)
        self.assertAlmostEqual(math.dist(eye, (5.0, 0.0, 0.0)), 10.0, places=6)


class Damping(unittest.TestCase):
    def test_focus_does_not_jump_instantly(self):
        camera = Camera()
        camera.focus((0.0, 0.0, 0.0), 10.0, instant=True)
        camera.focus((1.0e9, 0.0, 0.0), 10.0)
        camera.update(1 / 60)
        self.assertGreater(camera.target[0], 0.0)
        self.assertLess(camera.target[0], 1.0e9)

    def test_leaving_fly_mode_keeps_the_eye_in_place(self):
        camera = Camera()
        camera.focus((0.0, 0.0, 0.0), 10.0, instant=True)
        camera.set_pose(0.0, 0.0, 10.0, 55.0, instant=True)
        before = camera.eye()
        camera.set_mode("fly")
        camera.set_mode("orbit")
        after = camera.eye()
        self.assertAlmostEqual(math.dist(before, after), 0.0, places=6)

    def test_zoom_is_bounded(self):
        camera = Camera(min_distance=4.0, max_distance=100.0)
        camera.distance = camera.distance_goal = 26.0
        camera.zoom(1000.0)
        self.assertGreaterEqual(camera.distance_goal, 4.0)
        camera.zoom(1e-6)
        self.assertLessEqual(camera.distance_goal, 100.0)


if __name__ == "__main__":
    unittest.main()
