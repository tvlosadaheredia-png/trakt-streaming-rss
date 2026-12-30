import unittest
from src.main import normalize, find_provider, release_date

class MainLogicTests(unittest.TestCase):
    def test_provider_name_normalization(self):
        self.assertEqual(normalize("Apple TV+"), "appletv")

    def test_provider_resolution_uses_catalog_id(self):
        providers = [{"provider_name": "Netflix", "provider_id": 8}]
        self.assertEqual(find_provider(providers, ["Netflix"]), 8)

    def test_provider_missing_returns_none(self):
        self.assertIsNone(find_provider([], ["Crunchyroll"]))

    def test_release_date_by_media_type(self):
        self.assertEqual(release_date({"release_date": "2026-12-01"}, "movie"), "2026-12-01")
        self.assertEqual(release_date({"first_air_date": "2026-11-20"}, "tv"), "2026-11-20")

if __name__ == "__main__":
    unittest.main()
