import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import trimline_profiles as profiles
from trimline_engine import TrimlineEngine, sim


def snapshot():
    settings = {}
    for key, (_identifier, _title, values) in profiles.DRIVER_SETTINGS.items():
        first = next(iter(values.values()))[0]
        settings[key] = {"value": first, "location": 0, "predefined": 0}
    return {"profile": "Apex Legends", "applications": 1, "exe": "r5apex.exe", "driver": "590.12", "settings": settings}


class FakeGameDriver:
    """Stands in for the NVIDIA driver: one profile, staged then saved."""

    def __init__(self, owner):
        self.owner = owner

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def snapshot(self):
        return json.loads(json.dumps(self.owner.current))

    def stage(self, key, target):
        if target.get("inherit"):
            self.owner.current["settings"][key]["location"] = 1
        else:
            self.owner.current["settings"][key] = {"value": target["value"], "location": 0, "predefined": 0}

    def save(self):
        self.owner.saves += 1


class GameProfileTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.local = Path(temporary.name) / "Local"
        self.local.mkdir()
        self.enterContext(patch.dict(os.environ, {"APPDATA": str(self.local), "LOCALAPPDATA": str(self.local)}))
        self.engine = TrimlineEngine()
        self.engine.hardware = dict(sim.DEMO_HW)
        self.game = {"id": "g1", "name": "Apex Legends", "process": "r5apex.exe", "available": True}
        self.engine.games.root = self.local / "skytune" / "games"
        self.driver = FakeGameDriver(self)
        self.current = snapshot()
        self.saves = 0
        self.engine.game_driver.session = lambda edition, executable=None: self.driver
        self.engine.games.get = lambda item_id, available=True: self.game

    def test_default_game_driver_session_accepts_both_call_styles(self):
        engine = TrimlineEngine()
        self.assertEqual(engine.game_driver.session("r5apex.exe").exe, "r5apex.exe")
        self.assertEqual(engine.game_driver.session(None, "r5apex.exe").exe, "r5apex.exe")

    def test_catalogue_is_separate_from_msfs_profiles(self):
        data = self.engine.game_profiles()
        names = [row["id"] for row in data["presets"]]
        self.assertEqual(names, ["competitive", "balanced", "cinematic", "laptop", "streaming"])
        self.assertEqual(len(data["controls"]), len(profiles.DRIVER_SETTINGS))
        self.assertNotIn("profiles", data)          # never the MSFS list
        self.assertEqual(self.engine.profiles()["profiles"], [])

    def test_preset_preview_lists_changes_without_writing(self):
        before = json.loads(json.dumps(self.current))
        result = self.engine.game_profile_preview("g1", preset="competitive")
        self.assertTrue(result["changes"])
        labels = [row["label"] for row in result["changes"]]
        self.assertIn("Power management", labels)
        self.assertEqual(self.current, before)
        self.assertEqual(self.saves, 0)

    def test_apply_writes_only_after_review_and_keeps_a_recovery_record(self):
        review = self.engine.game_profile_preview("g1", preset="competitive")
        with self.assertRaisesRegex(ValueError, "Review"):
            self.engine.game_profile_apply("stale-token")
        result = self.engine.game_profile_apply(review["token"])
        self.assertEqual(result["changed"], len(review["changes"]))
        self.assertEqual(self.saves, 1)
        self.assertEqual(self.current["settings"]["power"]["value"], 1)
        backups = list((self.engine.games.root / "g1" / "driver-backups").glob("nvidia-*.json"))
        self.assertEqual(len(backups), 1)

    def test_saved_profile_round_trip(self):
        saved = self.engine.game_profile_save({"name": "Apex · 144 Hz", "game": "Apex Legends",
                                               "driver": {"power": "maximum", "fps": "144"},
                                               "ingame": {"resolution": "2560x1440", "upscaler": "DLSS Quality"}})
        rows = self.engine.game_profiles()["saved"]
        self.assertEqual([row["id"] for row in rows], [saved["id"]])
        self.assertEqual(rows[0]["ingame"]["resolution"], "2560x1440")
        review = self.engine.game_profile_preview("g1", profile_id=saved["id"])
        self.assertTrue(review["changes"])
        self.assertEqual(self.engine.game_profile_delete(saved["id"])["deleted"], True)
        self.assertEqual(self.engine.game_profiles()["saved"], [])

    def test_profile_validation(self):
        with self.assertRaises(ValueError):
            self.engine.game_profile_save({"name": "", "game": "Apex Legends", "driver": {}})
        with self.assertRaises(ValueError):
            self.engine.game_profile_save({"name": "Bad", "game": "Apex Legends", "driver": {"global": "maximum"}})
        with self.assertRaises(ValueError):
            self.engine.game_profile_preview("g1", preset="nope")

    def test_preset_skips_settings_unavailable_in_driver(self):
        self.current["settings"]["refresh_rate"] = None
        result = self.engine.game_profile_preview("g1", preset="competitive")
        self.assertIn("Preferred refresh rate", result["skipped"])
        self.assertTrue(result["changes"])
        self.assertNotIn("Preferred refresh rate", [row["label"] for row in result["changes"]])
        with self.assertRaisesRegex(ValueError, "unavailable"):
            self.engine.game_profile_preview("g1", values={"refresh_rate": "highest"})

    def test_profile_matches_current_settings(self):
        self.engine.game_profile_apply(self.engine.game_profile_preview("g1", preset="balanced")["token"])
        again = self.engine.game_profile_preview("g1", preset="balanced")
        self.assertEqual(again["changes"], [])


if __name__ == "__main__":
    unittest.main()
