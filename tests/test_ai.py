import unittest

from workbench import ai
from workbench.catalog import Catalog
from workbench.tour import DEFAULT_TOUR, load_tour


class OptionalNarrator(unittest.TestCase):
    def setUp(self):
        self.catalog = Catalog()
        self.stop = load_tour(DEFAULT_TOUR, self.catalog).stops[3]
        self.record = self.catalog.get(self.stop.object_id)

    def test_no_server_is_a_clean_error(self):
        # Port 9 is closed; the app must fall back to scripted text.
        with self.assertRaises(ai.NarratorUnavailable):
            ai.narrate(self.stop, self.record, "Ollama", "llama3", port=9)

    def test_bad_model_name(self):
        with self.assertRaises(ai.NarratorUnavailable):
            ai.narrate(self.stop, self.record, "LM Studio", "")

    def test_proposals_are_filtered_to_known_ids(self):
        reply = "Try earth, moon, trappist-1e, m87-star, and imaginary-planet."
        ids = ai.propose_stop_ids(reply, self.catalog)
        self.assertEqual(ids, ["earth", "moon", "trappist-1e", "m87-star"])
        self.assertNotIn("imaginary-planet", ids)

    def test_source_guard_removes_all_links(self):
        text = ("See https://invented.example/paper, ftp://files.example/x, "
                "file:///etc/passwd and www.invented.example")
        cleaned = ai.source_guard(text, self.record)
        for marker in ("http", "ftp://", "file://", "www."):
            self.assertNotIn(marker, cleaned)
        self.assertIn("Sources drawer", cleaned)

    def test_scripted_text_never_needs_the_model(self):
        project = load_tour(DEFAULT_TOUR, self.catalog)
        self.assertIn("TRAPPIST-1 e", project.stops[3].narration)


if __name__ == "__main__":
    unittest.main()
