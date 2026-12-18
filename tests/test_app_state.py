"""Tour pause/explore state without opening a GPU window."""
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from workbench.render.app import Workbench, orbits_visible, tour_start_index


def fake_app(paused: bool):
    director = SimpleNamespace(exploring=False, playing=True)

    def explore():
        director.exploring = True

    def return_to_tour():
        director.exploring = False
        return "stop"

    director.explore = explore
    director.return_to_tour = return_to_tour
    return SimpleNamespace(
        tour_active=True,
        tour_paused=paused,
        _paused_before_explore=False,
        director=director,
        status="",
        apply_stop=lambda stop, instant=True: None,
    )


class AppHelpers(unittest.TestCase):
    def test_orbits_only_belong_to_the_solar_view(self):
        self.assertTrue(orbits_visible("solar", 1.0e9))
        self.assertFalse(orbits_visible("deep", 1.0e9))
        self.assertFalse(orbits_visible("solar", 1.0e8))

    def test_cli_stop_number_is_one_based(self):
        self.assertEqual(tour_start_index(1), 0)
        self.assertEqual(tour_start_index(5), 4)
        self.assertEqual(tour_start_index(0), 0)

    def test_escape_closes_debug_before_the_window(self):
        app = SimpleNamespace(sources_open=False, show_ai=False, show_debug=True)
        self.assertEqual(Workbench._escape_action(app), "debug")
        app.show_debug = False
        self.assertEqual(Workbench._escape_action(app), "close")

    def test_sphere_uses_the_body_color_not_the_selected_color(self):
        class Program(dict):
            def use(self):
                pass

        program = Program()
        mesh = SimpleNamespace(draw=lambda mode: None)
        fake_gl = SimpleNamespace(
            GL_TEXTURE0=0, GL_TEXTURE_2D=0, GL_DEPTH_TEST=0, GL_LEQUAL=0,
            GL_TRUE=1, GL_BLEND=0, GL_TRIANGLES=0,
            glActiveTexture=lambda *args: None, glBindTexture=lambda *args: None,
            glEnable=lambda *args: None, glDisable=lambda *args: None,
            glDepthFunc=lambda *args: None, glDepthMask=lambda *args: None,
        )
        app = SimpleNamespace(time_if_any=lambda: 0.0)
        with patch("workbench.render.app.gl", fake_gl):
            Workbench._sphere(
                app, program, mesh, (0.0, 0.0, 0.0), 1.0, (0.0, 0.0, 1.0),
                None, False, 0, spin=0.0, view=(), proj=(),
                base_color=(0.1, 0.2, 0.3),
            )
        self.assertEqual(program["u_base"], (0.1, 0.2, 0.3))

    def test_no_model_shows_scripted_narration(self):
        app = SimpleNamespace(
            tour_active=True,
            director=SimpleNamespace(scripted_text=lambda: "scripted words"),
            selected=SimpleNamespace(summary="record summary"),
            narrator_text="",
            narrator_status="",
            ai_asked=False,
            _ai_thread=None,
            show_ai=True,
            status="",
        )
        with patch.dict(os.environ, {}, clear=True):
            Workbench.request_narration(app)
        self.assertEqual(app.narrator_text, "scripted words")
        self.assertFalse(app.show_ai)
        self.assertIn("scripted", app.narrator_status.lower())


class ExploreState(unittest.TestCase):
    def test_paused_tour_stays_paused_after_explore(self):
        app = fake_app(paused=True)
        self.assertTrue(Workbench._enter_explore(app))
        self.assertTrue(app.director.exploring)
        self.assertTrue(app.tour_paused)
        self.assertTrue(Workbench._return_from_explore(app))
        self.assertTrue(app.tour_paused)
        self.assertFalse(app.director.playing)

    def test_playing_tour_resumes_after_explore(self):
        app = fake_app(paused=False)
        self.assertTrue(Workbench._enter_explore(app))
        self.assertTrue(Workbench._return_from_explore(app))
        self.assertFalse(app.tour_paused)
        self.assertTrue(app.director.playing)

    def test_repeat_calls_do_not_overwrite_saved_state(self):
        app = fake_app(paused=False)
        self.assertTrue(Workbench._enter_explore(app))
        self.assertFalse(Workbench._enter_explore(app))
        self.assertTrue(Workbench._return_from_explore(app))
        self.assertFalse(Workbench._return_from_explore(app))
        self.assertFalse(app.director.exploring)


if __name__ == "__main__":
    unittest.main()
