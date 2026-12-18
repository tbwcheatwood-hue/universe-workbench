import unittest
from pathlib import Path

from workbench.catalog import Catalog, CatalogError
from workbench.provenance import Item, ProvenanceError

ROOT = Path(__file__).resolve().parent.parent


class Catalogue(unittest.TestCase):
    def setUp(self):
        self.catalog = Catalog()

    def test_every_object_has_evidence(self):
        self.assertGreaterEqual(len(self.catalog.objects), 10)
        for record in self.catalog.objects:
            self.assertTrue(record.items, record.id)
            for item in record.items:
                item.validate()

    def test_assets_exist(self):
        for record in self.catalog.objects:
            for item in record.items:
                if item.asset:
                    self.assertTrue((ROOT / "assets" / "images" / item.asset).is_file(), item.asset)

    def test_kinds_are_explicit(self):
        earth = self.catalog.get("earth")
        kinds = {item.kind for item in earth.items}
        self.assertIn("observation", kinds)
        self.assertIn("ephemeris", kinds)
        m87 = self.catalog.get("m87-star")
        self.assertIn("reconstruction", {item.kind for item in m87.items})
        self.assertIn("simulation", {item.kind for item in m87.items})

    def test_unknown_stays_unknown(self):
        record = self.catalog.get("trappist-1e")
        text = " ".join(record.unknown).casefold()
        self.assertIn("atmosphere", text)
        self.assertIn("surface", text)
        self.assertIn("eccentricity", text)

    def test_drawer_shows_rights_and_access(self):
        text = "\n".join(self.catalog.get("trappist-1e").drawer())
        m87 = "\n".join(self.catalog.get("m87-star").drawer())
        self.assertIn("CC BY 4.0", m87)
        self.assertIn("accessed 2026-12-14", text)
        self.assertIn("NASA Exoplanet Archive", text)
        self.assertIn("reconstruction", m87)

    def test_search(self):
        self.assertEqual(self.catalog.search("trapp")[0].id, "trappist-1e")
        self.assertEqual(self.catalog.search("m87")[0].id, "m87-star")

    def _catalog_with(self, mutate):
        import json, tempfile
        raw = json.loads((ROOT / "workbench" / "data" / "objects.json").read_text(encoding="utf-8"))
        mutate(raw)
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(raw, handle)
            path = handle.name
        self.addCleanup(Path(path).unlink)
        return Catalog(path)

    def test_non_object_record_is_rejected(self):
        with self.assertRaises(CatalogError):
            self._catalog_with(lambda raw: raw["objects"].__setitem__(0, []))

    def test_texture_path_traversal_is_rejected(self):
        with self.assertRaises(CatalogError):
            self._catalog_with(lambda raw: raw["objects"][0].__setitem__("texture", "../earth-night.jpg"))

    def test_unpaired_sky_direction_is_rejected(self):
        def mutate(raw):
            raw["objects"][0]["ra_deg"] = 10.0
        with self.assertRaises(CatalogError):
            self._catalog_with(mutate)


class StrictItems(unittest.TestCase):
    def test_missing_rights_is_rejected(self):
        item = Item("X", "T", "P", "https://example.org", "2026-12-14", "observation", "")
        with self.assertRaises(ProvenanceError):
            item.validate()

    def test_insecure_url_is_rejected(self):
        item = Item("X", "T", "P", "http://example.org", "2026-12-14", "observation", "PD")
        with self.assertRaises(ProvenanceError):
            item.validate()

    def test_unknown_kind_is_rejected(self):
        item = Item("X", "T", "P", "https://example.org", "2026-12-14", "photo", "PD")
        with self.assertRaises(ProvenanceError):
            item.validate()

    def test_malformed_url_is_rejected(self):
        item = Item("X", "T", "P", "https://[", "2026-12-14", "observation", "PD")
        with self.assertRaises(ProvenanceError):
            item.validate()

    def test_bad_catalogue_is_rejected(self):
        import json, tempfile
        raw = {"objects": [{"id": "x", "name": "X", "group": "G", "kind": "planet",
                            "summary": "s", "items": []}]}
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(raw, handle)
            path = handle.name
        with self.assertRaises(CatalogError):
            Catalog(path)
        Path(path).unlink()


if __name__ == "__main__":
    unittest.main()
