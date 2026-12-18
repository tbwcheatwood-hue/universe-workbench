import json
import tempfile
import unittest
from pathlib import Path

from workbench.catalog import Catalog
from workbench.tour import DEFAULT_TOUR, Director, TourError, effective_lensing, load_tour


class TourProject(unittest.TestCase):
    def setUp(self):
        self.catalog = Catalog()
        self.tour = load_tour(DEFAULT_TOUR, self.catalog)

    def test_route(self):
        self.assertEqual([stop.object_id for stop in self.tour.stops],
                         ["earth", "moon", "sun", "trappist-1e", "m87-star"])
        self.assertEqual(len(self.tour.stops), 5)
        for stop in self.tour.stops:
            self.assertTrue(stop.caption.strip())
            self.assertTrue(stop.narration.strip())
            for source in stop.sources:
                self.catalog.get(stop.object_id).item(source)

    def test_black_hole_stop_is_labelled(self):
        stop = self.tour.stops[-1]
        self.assertTrue(stop.blackhole["lensing"])
        self.assertIn("not a fit", stop.caption.lower() + " " + stop.narration.lower())
        self.assertIn("EHT", stop.caption)

    def test_invalid_source_is_rejected(self):
        raw = json.loads(Path(DEFAULT_TOUR).read_text(encoding="utf-8"))
        raw["stops"][0]["sources"] = ["S-NOT-REAL"]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(raw, handle)
            path = handle.name
        with self.assertRaises(TourError):
            load_tour(path, self.catalog)
        Path(path).unlink()

    def _load_modified(self, mutate):
        raw = json.loads(Path(DEFAULT_TOUR).read_text(encoding="utf-8"))
        mutate(raw)
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(raw, handle)
            path = handle.name
        self.addCleanup(Path(path).unlink)
        return load_tour(path, self.catalog)

    def test_follow_camera_is_rejected(self):
        def mutate(raw):
            raw["stops"][0]["camera"]["mode"] = "follow"
        with self.assertRaises(TourError):
            self._load_modified(mutate)

    def test_black_hole_camera_does_not_require_distance_m(self):
        project = self._load_modified(
            lambda raw: raw["stops"][-1]["camera"].pop("distance_m"))
        self.assertEqual(project.stops[-1].blackhole["distance_rs"], 26.0)

    def test_black_hole_camera_accepts_rs(self):
        project = self._load_modified(
            lambda raw: raw["stops"][-1]["camera"].__setitem__("distance_rs", 12.0))
        self.assertEqual(project.stops[-1].camera["distance_rs"], 12.0)

    def test_sources_must_be_a_list(self):
        with self.assertRaises(TourError):
            self._load_modified(
                lambda raw: raw["stops"][0].__setitem__("sources", "S-EARTH-NIGHT"))

    def test_top_level_lensing_is_validated_and_used(self):
        def top_level_only(raw):
            raw["stops"][-1].pop("blackhole", None)
            raw["stops"][-1]["lensing"] = False
        project = self._load_modified(top_level_only)
        self.assertFalse(effective_lensing(project.stops[-1]))
        with self.assertRaises(TourError):
            self._load_modified(
                lambda raw: raw["stops"][-1].__setitem__("lensing", "no"))

    def test_unknown_black_hole_key_is_rejected(self):
        def mutate(raw):
            raw["stops"][-1]["blackhole"]["show_photon_sphere"] = True
        with self.assertRaises(TourError):
            self._load_modified(mutate)

    def test_untrusted_numbers_are_rejected(self):
        for mutate in (
            lambda raw: raw["stops"][0]["camera"].__setitem__("distance_m", "far"),
            lambda raw: raw["stops"][0]["time"].__setitem__("jd", "tomorrow"),
            lambda raw: raw["stops"][-1]["blackhole"].__setitem__("distance_rs", "far"),
            lambda raw: raw["stops"][-1]["blackhole"].__setitem__("lensing", "false"),
        ):
            raw = json.loads(Path(DEFAULT_TOUR).read_text(encoding="utf-8"))
            mutate(raw)
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
                json.dump(raw, handle)
                path = handle.name
            with self.assertRaises(TourError):
                load_tour(path, self.catalog)
            Path(path).unlink()

    def test_out_of_coverage_is_rejected(self):
        raw = json.loads(Path(DEFAULT_TOUR).read_text(encoding="utf-8"))
        raw["stops"][0]["time"]["jd"] = 2350000.0
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(raw, handle)
            path = handle.name
        with self.assertRaises(TourError):
            load_tour(path, self.catalog)
        Path(path).unlink()


class DirectorPlayback(unittest.TestCase):
    def setUp(self):
        self.director = Director(load_tour(DEFAULT_TOUR, Catalog()))

    def test_start_and_advance(self):
        stop = self.director.start()
        self.assertEqual(stop.id, "earth-night")
        self.assertTrue(self.director.playing)
        advanced = self.director.advance(1000.0)
        self.assertEqual(advanced.id, "moon-pass")
        self.assertEqual(self.director.index, 1)

    def test_pause_explore_return_keeps_place(self):
        self.director.start()
        self.director.advance(5.0)
        self.director.pause()
        index, elapsed = self.director.index, self.director.elapsed
        self.director.explore()
        self.assertTrue(self.director.exploring)
        self.assertIsNone(self.director.advance(100.0))
        stop = self.director.return_to_tour()
        self.assertEqual(self.director.index, index)
        self.assertAlmostEqual(self.director.elapsed, elapsed)
        self.assertFalse(self.director.playing)
        self.assertEqual(stop.id, "earth-night")

    def test_finishes_at_last_stop(self):
        self.director.start(len(self.director.tour.stops) - 1)
        self.assertIsNone(self.director.advance(1000.0))
        self.assertTrue(self.director.finished)
        self.assertFalse(self.director.playing)

    def test_next_wraps(self):
        self.director.start(len(self.director.tour.stops) - 1)
        self.assertEqual(self.director.next().id, "earth-night")
        self.assertTrue(self.director.playing)

    def test_next_after_finish_resumes(self):
        self.director.start(len(self.director.tour.stops) - 1)
        self.director.advance(1000.0)
        self.assertFalse(self.director.playing)
        self.director.next()
        self.assertTrue(self.director.playing)
        self.assertEqual(self.director.advance(1000.0).id, "moon-pass")


if __name__ == "__main__":
    unittest.main()
