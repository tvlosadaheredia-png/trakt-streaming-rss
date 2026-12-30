import unittest
from datetime import datetime, timezone, timedelta
from src.main import normalize, find_provider, release_date, latest_episode_per_show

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

    def test_latest_episode_keeps_one_per_show(self):
        older = {"show_tmdb_id": 42, "aired": datetime(2026, 12, 20, tzinfo=timezone.utc), "episode_id": 1}
        newer = {"show_tmdb_id": 42, "aired": datetime(2026, 12, 26, tzinfo=timezone.utc), "episode_id": 2}
        other = {"show_tmdb_id": 99, "aired": datetime(2026, 12, 24, tzinfo=timezone.utc), "episode_id": 3}
        result = latest_episode_per_show([older, newer, other])
        self.assertEqual(set(result), {42, 99})
        self.assertEqual(result[42]["episode_id"], 2)

    def test_latest_episode_merges_duplicate_tmdb_ids_by_title(self):
        older = {
            "show_tmdb_id": 42,
            "aired": datetime(2026, 12, 20, tzinfo=timezone.utc),
            "episode_id": 1,
        }
        newer = {
            "show_tmdb_id": 84,
            "aired": datetime(2026, 12, 27, tzinfo=timezone.utc),
            "episode_id": 2,
        }
        catalog = {
            42: {"name": "Emily en París"},
            84: {"name": "Emily en Paris"},
        }
        result = latest_episode_per_show([older, newer], catalog)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[84]["episode_id"], 2)

if __name__ == "__main__":
    unittest.main()
