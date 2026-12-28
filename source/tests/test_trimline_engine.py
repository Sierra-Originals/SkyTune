import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from trimline_engine import TrimlineEngine, sim
from trimline_ai import DISK, LOADING, OTHER, SCENERY, STUTTERS, predict


class TrimlineTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.roaming = Path(temporary.name) / "Roaming"
        self.local = Path(temporary.name) / "Local"
        self.steam = self.roaming / "Microsoft Flight Simulator 2024"
        self.steam.mkdir(parents=True)
        self.local.mkdir()
        self.config = self.steam / "UserCfg.opt"
        shutil.copyfile(Path(__file__).with_name("sample_UserCfg_2024.opt"), self.config)
        self.original = self.config.read_bytes()
        self.enterContext(patch.dict(os.environ, {"APPDATA": str(self.roaming), "LOCALAPPDATA": str(self.local)}))
        self.enterContext(patch.object(sim, "sim_running", return_value=False))
        self.engine = TrimlineEngine()
        self.engine.hardware = dict(sim.DEMO_HW)

    def preview(self):
        return self.engine.preview(str(self.config), "Smooth & steady")

    def test_review_apply_and_undo_preserve_rendering_preferences(self):
        before = sim.UserCfg.load(self.config)
        preview = self.preview()
        self.assertTrue(preview["changes"])
        self.assertEqual(self.config.read_bytes(), self.original)
        with self.assertRaisesRegex(ValueError, "Review"):
            self.engine.apply("other review")
        applied = self.engine.apply(preview["token"])
        self.assertEqual(applied["changed"], len(preview["changes"]))
        self.assertNotEqual(self.config.read_bytes(), self.original)
        after = sim.UserCfg.load(self.config)
        for key in ("Video/AntiAliasing", "Video/FrameGeneration", "Video/FullScreenResolution", "GraphicsVR/Preset"):
            self.assertEqual(after.get(key), before.get(key))
        backup = Path(sim.backup_dir(self.config)) / applied["backup"]
        self.assertTrue(backup.is_relative_to(self.roaming / "SkyTune" / "backups"))
        self.assertEqual(backup.read_bytes(), self.original)
        self.assertTrue(sim.read_change_review(backup)["verified"])
        self.assertTrue(self.engine.undo(str(self.config))["restored"])
        self.assertEqual(self.config.read_bytes(), self.original)

    def test_sim_running_and_stale_review_each_block_apply(self):
        review = self.preview()
        with patch.object(sim, "sim_running", return_value=True):
            with self.assertRaisesRegex(ValueError, "Close Microsoft Flight Simulator"):
                self.engine.apply(review["token"])
        newer = self.original + b"\r\n"
        self.config.write_bytes(newer)
        with self.assertRaisesRegex(ValueError, "changed on disk"):
            self.engine.apply(review["token"])
        self.assertEqual(self.config.read_bytes(), newer)
        self.assertFalse(sim.list_backups(self.config))

    def test_legacy_backups_and_binding_sidecars_are_copied_to_appdata(self):
        legacy = self.steam / "UserCfg_backups"
        legacy.mkdir()
        backup = legacy / "UserCfg_20261125-120000-000000.opt"
        backup.write_bytes(self.original)
        review = Path(sim.review_sidecar(backup))
        review.write_text('{"legacy": true}', encoding="utf-8")
        bindings = Path(str(backup) + ".bindings")
        bindings.mkdir()
        (bindings / "inputprofile_example").write_bytes(b"bindings")
        result = self.engine.backup_history(str(self.config))
        self.assertEqual([row["id"] for row in result["backups"]], [backup.name])
        copied = Path(sim.backup_dir(self.config)) / backup.name
        self.assertEqual(copied.read_bytes(), self.original)
        self.assertEqual(Path(sim.review_sidecar(copied)).read_bytes(), review.read_bytes())
        self.assertEqual((Path(str(copied) + ".bindings") / "inputprofile_example").read_bytes(), b"bindings")
        self.assertTrue(backup.exists())

    def test_backup_history_reviews_and_restores_across_sessions(self):
        applied = self.engine.apply(self.preview()["token"])
        tuned = self.config.read_bytes()
        restarted = TrimlineEngine()
        path = str(self.config)
        self.assertEqual(restarted.backup_history(path)["backups"][0]["id"], applied["backup"])
        review = restarted.backup_preview(path, applied["backup"])
        self.assertTrue(review["changes"])
        self.assertEqual(self.config.read_bytes(), tuned)
        newer = tuned + b"\r\n"
        self.config.write_bytes(newer)
        with self.assertRaisesRegex(ValueError, "changed on disk"):
            restarted.backup_restore(review["token"])
        self.assertEqual(self.config.read_bytes(), newer)
        review = restarted.backup_preview(path, applied["backup"])
        self.assertTrue(restarted.backup_restore(review["token"])["restored"])
        self.assertEqual(self.config.read_bytes(), self.original)

    def test_named_profiles_share_legacy_storage_and_preview_changes(self):
        path = str(self.config)
        saved = self.engine.profile_save(path, "Busy airport", "My normal settings")
        self.assertEqual(sim.load_profile(None, saved["id"])["note"], "My normal settings")
        with self.assertRaisesRegex(ValueError, "already saved"):
            self.engine.profile_save(path, "Busy airport")
        exported = self.steam / "exported-profile.json"
        self.assertTrue(self.engine.profile_export(saved["id"], str(exported)))
        self.assertTrue(self.engine.profile_delete(saved["id"])["deleted"])
        imported = self.engine.profile_import(str(exported))
        self.assertEqual(TrimlineEngine().profiles()["profiles"][0]["id"], imported["id"])
        self.engine.apply(self.preview()["token"])
        tuned = self.config.read_bytes()
        review = self.engine.profile_preview(path, imported["id"])
        self.assertTrue(review["changes"])
        self.assertEqual(self.config.read_bytes(), tuned)
        applied = self.engine.apply(review["token"])
        note = sim.read_change_review(Path(sim.backup_dir(self.config)) / applied["backup"])
        self.assertEqual((note["reason"], note["profile"]), ("profile", "Busy airport"))

    def test_flight_tests_record_settings_compare_and_reopen(self):
        path = str(self.config)
        before = self.engine.flight_save(path, "Arrival A", "A320neo", "EGLL / overcast", "Baseline",
                                         "42 FPS\nLimited by MainThread\nMainThread 24 ms\nGPU 17 ms")
        self.assertEqual(self.config.read_bytes(), self.original)
        with self.assertRaisesRegex(ValueError, "both limit labels"):
            self.engine.flight_save(path, "Mixed data", "", "", "", "42 FPS Limited by GPU Limited by MainThread")
        self.engine.apply(self.preview()["token"])
        tuned = self.config.read_bytes()
        after = self.engine.flight_save(path, "Arrival B", "A320neo", "EGLL / clear", "Lighter graphics",
                                        "50 FPS, Limited by Graphics Queue, MainThread 20 ms, GPU 18 ms")
        other = TrimlineEngine()
        other.hardware = self.engine.hardware
        self.assertEqual({row["id"] for row in other.flight_tests(path)["tests"]}, {before["id"], after["id"]})
        review = other.flight_compare(before["id"], after["id"])
        self.assertEqual([row["change"] for row in review["metrics"]], ["+8", "-4 ms", "+1 ms"])
        self.assertTrue(review["settings"])
        self.assertEqual(review["mismatches"], ["test conditions"])
        self.assertEqual(review["limits"]["after"], "Graphics queue (GPU)")
        self.assertTrue(other.flight_preview(path, before["id"])["changes"])
        self.assertEqual(self.config.read_bytes(), tuned)
        self.assertTrue(other.flight_delete(after["id"]))
        self.assertEqual(other.flight_tests(path)["tests"][0]["id"], before["id"])

    def test_cleaner_restricts_removal_to_reviewed_eligible_caches(self):
        cache = self.steam / "cache"
        protected = cache / "Community" / "keep.txt"
        protected.parent.mkdir(parents=True)
        protected.write_bytes(b"keep")
        junk = cache / "temporary.bin"
        junk.write_bytes(b"data" * 256)
        scan = self.engine.cache_scan(str(self.config))
        self.assertEqual([(item["id"], item["size"]) for item in scan["items"]], [("simcache_steam", 1024)])
        symptoms = self.engine.cache_suggest(scan["token"], "", "stutters after a driver update")
        self.assertEqual(symptoms["ids"], ["simcache_steam"])
        spawn = self.engine.cache_suggest(scan["token"], "", "low FPS right after spawning")
        self.assertEqual(spawn["ids"], [])
        with self.assertRaisesRegex(ValueError, "measured caches"):
            self.engine.clear(scan["token"], ["Community"])
        result = self.engine.clear(scan["token"], symptoms["ids"])
        self.assertEqual((result["deleted"], result["freed"], result["refused"]), (1, 1024, 1))
        self.assertFalse(junk.exists())
        self.assertTrue(protected.exists())
        self.assertEqual(self.config.read_bytes(), self.original)

    def test_cleaner_abstains_on_ambiguous_or_already_addressed_stutters(self):
        cache = self.steam / "cache"
        cache.mkdir()
        (cache / "temporary.bin").write_bytes(b"data")
        scan = self.engine.cache_scan(str(self.config))["token"]
        cases = (("No stutters, just low FPS since a driver update", ""),
                 ("I already cleared the shader cache and it still stutters", ""),
                 ("My SSD is full and I still stutter after a driver update", ""),
                 ("It hitches right after spawning then goes away", LOADING),
                 ("I spawn normally but it keeps hitching in cruise", STUTTERS))
        for text, expected in cases:
            with self.subTest(text=text):
                result = self.engine.cache_suggest(scan, "", text)
                self.assertEqual(result["reason"], expected)
                self.assertEqual(result["ids"], ["simcache_steam"] if expected == STUTTERS else [])
        self.assertEqual(self.engine.cache_suggest(scan, STUTTERS, "")["ids"], ["simcache_steam"])

    def test_creator_setups_have_distinct_previewed_values(self):
        catalogue = self.engine.scan()["creators"]
        self.assertEqual(len(catalogue), 10)
        for key, expected in (("addons-8gb", "1.000000"), ("addons-12gb", "1.500000"), ("pc-guide", "0.500000"),
                              ("dazza-msfs24", "4.000000"), ("alpha-2026", "0.500000"),
                              ("airnott-midrange", "0.750000"), ("twotone-lod", "2.100000")):
            preview = self.engine.preview(str(self.config), "Balanced", key)
            self.assertTrue(preview["changes"])
            self.assertEqual(self.engine.settings_review.after.get("Graphics/Terrain/LoDFactor"), expected)
        self.assertEqual(self.config.read_bytes(), self.original)

    def test_system_advice_stages_individual_fixes_and_rejects_stale_input(self):
        before = sim.UserCfg.load(self.config)
        before.set("Graphics/ObjectsLoD/LoDFactor", "1.850000")
        before.save(self.config)
        initial = self.config.read_bytes()
        with patch.object(sim, "windows_health_probes", return_value={"hags_raw": 2}):
            advice = self.engine.system_advice(str(self.config), "Balanced", "stutter", "airport",
                                                "Limited by MainThread at busy airports")
        self.assertEqual(len(advice["checks"]), 4)
        fix = next(item for item in advice["fixes"] if item["tool"] == "review")
        preview = self.engine.advice_review(advice["token"], fix["id"])
        self.assertTrue(preview["changes"])
        self.assertEqual(self.config.read_bytes(), initial)
        self.config.write_bytes(initial + b"\n")
        with self.assertRaisesRegex(ValueError, "Settings changed"):
            self.engine.advice_review(advice["token"], fix["id"])

    def test_advisor_uses_dev_mode_sample_and_flags_mixed_readouts(self):
        args = (str(self.config), "Balanced", "low_fps", "airport")
        with patch.object(sim, "windows_health_probes", return_value={}):
            baseline = "42 FPS\nLimited by MainThread\nMainThread 24 ms\nGPU 18 ms"
            advice = self.engine.system_advice(*args, readout=baseline)
            mixed = self.engine.system_advice(*args, readout="Limited by MainThread\nLimited by Graphics Queue")
            cache = self.engine.system_advice(str(self.config), "Balanced", "", "", "my SSD is almost full")
            comparison = self.engine.system_advice(*args, readout=baseline,
                                                   followup="53 FPS\nLimited by Graphics Queue\nMainThread 17.5 ms\nGPU 18 ms")
        self.assertTrue(advice["measured"])
        self.assertIn({"label": "Main-thread time", "value": "24 ms"}, advice["evidence"])
        self.assertFalse(mixed["measured"])
        self.assertIn("both limit labels", mixed["notes"][0])
        self.assertEqual(cache["fixes"][0]["reason"], DISK)
        self.assertEqual(cache["confidence"], "")
        self.assertEqual(comparison["evidence"][0]["value"], "Graphics queue (GPU)")
        self.assertEqual([row["change"] for row in comparison["comparison"]], ["+11", "-6.5 ms", "0 ms"])

    def test_advisor_explains_itself_and_asks_what_is_missing(self):
        with patch.object(sim, "windows_health_probes", return_value={}):
            advice = self.engine.system_advice(str(self.config), "Balanced", "", "", "it stutters on approach to big airports")
        self.assertTrue(advice["cause"] and advice["reasons"])
        self.assertFalse(advice["ai"])
        self.assertLessEqual(len(advice["questions"]), 2)
        for question in advice["questions"]:
            self.assertIn(question["slot"], ("where", "when", "symptom"))
        fix = next(item for item in advice["fixes"] if item["tool"] == "review")
        self.assertTrue(all(step["before"] != step["after"] for step in fix["steps"]))
        self.assertTrue(fix["steps"])

    def test_advisor_only_contacts_a_provider_when_asked_and_survives_its_failure(self):
        ready = {"ready": True, "options": {"provider": "ollama", "base_url": "http://localhost:9/v1", "model": "local", "key": ""}}
        args = (str(self.config), "Balanced", "low_fps", "cruise")
        with patch.object(sim, "windows_health_probes", return_value={}), \
                patch("trimline_engine.trimline_ai_settings.connection", return_value=ready):
            with patch.object(sim, "ai_diagnose") as ask:
                self.engine.system_advice(*args)
            ask.assert_not_called()
            advice = self.engine.system_advice(*args, ask_ai=True)
        self.assertFalse(advice["ai"])
        self.assertTrue(advice["fixes"])
        self.assertIn("did not answer", advice["notes"][0])

    def test_local_ai_handles_paraphrases_without_recommending_cleanup_for_unrelated_fps(self):
        checks = {"My SSD has almost no space left": DISK,
                  "Custom terminal no longer appears after I updated the airport": SCENERY,
                  "Framerate recovers a minute after spawning at the gate": LOADING,
                  "GPU driver update and now it hitches periodically": STUTTERS,
                  "Purple trumpet": "", "Frames stay low throughout cruise": OTHER}
        for symptom, expected in checks.items():
            with self.subTest(symptom=symptom):
                self.assertEqual(predict(symptom).intent, expected)
