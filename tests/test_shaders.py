"""Shader-source checks for GLSL constructs that are undefined on some drivers."""
import unittest

from workbench.render import shaders


class SmoothstepEdges(unittest.TestCase):
    def test_night_side_uses_increasing_edges(self):
        self.assertNotIn("smoothstep(0.35, -0.15", shaders.SPHERE_FRAG)
        self.assertIn("1.0 - smoothstep(-0.15, 0.35", shaders.SPHERE_FRAG)

    def test_star_disc_uses_increasing_edges(self):
        self.assertNotIn("smoothstep(0.16, 0.0", shaders.BH_FRAG)
        self.assertIn("1.0 - smoothstep(0.0, 0.16", shaders.BH_FRAG)


if __name__ == "__main__":
    unittest.main()
