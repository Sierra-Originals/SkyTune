import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from trimline_engine import TrimlineEngine
from trimline_flights import FlightTests
from trimline_presentmon import frame_summary
from trimline_presentmon import PresentMon
from trimline_trials import settings_snapshot
from trimline_workspace import config_id


class PresentMonTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.enterContext(patch.dict(os.environ, {"APPDATA": str(self.root)}))
        self.cfg = self.root / "UserCfg.opt"
        shutil.copyfile(Path(__file__).with_name("sample_UserCfg_2024.opt"), self.cfg)
        self.engine = TrimlineEngine()
        self.path = str(self.cfg)

    def csv(self, second_pid=False):
        file = self.root / "frames.csv"
        rows = ["Application,ProcessID,SwapChainAddress,MsBetweenPresents"]
        rows.extend("FlightSimulator2024.exe,12,0xaa,20" for _ in range(1450))
        rows.extend("FlightSimulator2024.exe,12,0xaa,100" for _ in range(15))
        rows.extend("FlightSimulator2024.exe,12,0xbb,2" for _ in range(300))
        rows.extend("FlightSimulator.exe,13,0xaa,2" for _ in range(1500))
        rows.extend(["FlightSimulator2024.exe,12,0xaa,nan", "FlightSimulator2024.exe,12,0xaa,0"])
        if second_pid:
            rows.append("FlightSimulator2024.exe,14,0xab,12")
        file.write_text("\n".join(rows), encoding="utf-16")
        return file

    def measured(self):
        return frame_summary(self.csv(), "FlightSimulator2024.exe", 30)

    def attach(self, metrics):
        self.engine.presentmon.result = {"token": "capture", "source": config_id(self.path),
                                         "settings": settings_snapshot(self.engine.load_config(self.path)),
                                         "metrics": metrics}

    def test_primary_stream_metrics_and_partial_capture(self):
        metrics = self.measured()
        self.assertEqual({key: metrics[key] for key in ("present_fps", "low_1_fps", "p99_ms", "frames", "duration")},
                         {"present_fps": 48.03, "low_1_fps": 10.0, "p99_ms": 100.0, "frames": 1465, "duration": 30})
        self.assertEqual(metrics["slow_frames"], 15)
        self.assertEqual(metrics["over_33"], 15)
        self.assertEqual(metrics["peak_ms"], 100)
        self.assertEqual(metrics["span_seconds"], 30.5)
        self.assertEqual(len(metrics["timeline"]), 30)
        self.assertEqual(metrics["timeline"][-1][1], 100)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            frame_summary(self.csv(), "FlightSimulator2024.exe", 60)
        with self.assertRaisesRegex(ValueError, "More than one copy"):
            frame_summary(self.csv(second_pid=True), "FlightSimulator2024.exe", 30)

    def test_guided_capture_keeps_metrics_separate_from_devmode(self):
        metrics = self.measured()
        self.attach(metrics)
        before = self.engine.flight_save(self.path, "Baseline", "A320", "EGLL", "", "", "capture")
        saved = FlightTests().load(before["id"])
        self.assertEqual(saved["metrics"], metrics)
        self.assertIsNone(self.engine.presentmon.result)
        self.engine.trial_start(self.path, before["id"])
        config = self.engine.load_config(self.path)
        config.set("Graphics/Terrain/LoDFactor", "0.600000")
        config.save(self.cfg)
        with self.assertRaisesRegex(ValueError, "same recording method"):
            self.engine.trial_finish(self.path, "50 FPS", confirmed=True)
        self.attach({**metrics, "duration": 60})
        with self.assertRaisesRegex(ValueError, "same recording length"):
            self.engine.trial_finish(self.path, "", confirmed=True, capture_token="capture")
        self.attach({**metrics, "present_fps": 56, "low_1_fps": 12, "p99_ms": 82})
        result = self.engine.trial_finish(self.path, "", confirmed=True, capture_token="capture")
        comparison = self.engine.flight_compare(before["id"], result["after"])
        self.assertEqual(comparison["assessment"]["status"], "better")
        self.assertEqual(comparison["captures"], [30, 30])
        self.assertIn("SkyTune Capture", self.engine.flight_report(before["id"], result["after"]))
        manual = self.engine.flight_save(self.path, "Manual", "A320", "EGLL", "", "50 FPS")
        mixed = self.engine.flight_compare(before["id"], manual["id"])
        self.assertEqual(mixed["metrics"], [])
        self.assertIn("different FPS measures", " ".join(mixed["assessment"]["warnings"]))

    def test_refuses_to_associate_old_capture_with_new_settings(self):
        self.attach(self.measured())
        config = self.engine.load_config(self.path)
        config.set("Graphics/Terrain/LoDFactor", "0.600000")
        config.save(self.cfg)
        with self.assertRaisesRegex(ValueError, "Graphics settings changed"):
            self.engine.flight_save(self.path, "Old sample", "A320", "EGLL", "", "", "capture")

    def test_details_survive_restart_and_export_and_old_captures_still_load(self):
        from trimline_flights import readout_values
        metrics = self.measured()
        self.attach(metrics)
        saved = self.engine.flight_save(self.path, "Detailed flight", "A320", "EGLL", "", "", "capture")
        fresh = TrimlineEngine()
        self.assertEqual(fresh.flight_details(saved["id"])["metrics"], metrics)
        self.assertIn("Frames over 50 ms: 15", fresh.flight_single_report(saved["id"]))
        self.assertNotIn(str(self.root), fresh.flight_single_report(saved["id"]))
        old = {key: metrics[key] for key in ("present_fps", "low_1_fps", "p99_ms", "frames", "duration")}
        self.assertEqual(readout_values(old), old)
        corrupt = {**metrics, "timeline": [[float("nan"), 10]] * 30}
        self.assertEqual(readout_values(corrupt), old)

    def test_access_denial_returns_permission_retry_and_cleans_raw_files(self):
        class Finished:
            def poll(self): return 6
        folder = self.root / "capture-denied"
        folder.mkdir()
        (folder / "capture.log").write_text("error: failed to start trace session: access denied.", encoding="utf-16")
        temporary = unittest.mock.Mock()
        recorder = PresentMon()
        recorder.job = {"child": Finished(), "started": 0, "seconds": 30, "folder": folder, "temporary": temporary}
        self.assertEqual(recorder.status()["state"], "permission_required")
        temporary.cleanup.assert_called_once()
        self.assertEqual(recorder.status()["state"], "permission_required")

    def test_elevated_recording_cancel_uses_helper_signal(self):
        class Running:
            code = None
            def poll(self): return self.code
            def kill(self): self.signalled = True
            def wait(self, timeout): self.code = 2
        child = Running()
        temporary = unittest.mock.Mock()
        recorder = PresentMon()
        recorder.job = {"child": child, "elevated": True, "temporary": temporary}
        self.assertEqual(recorder.cancel()["state"], "idle")
        self.assertTrue(child.signalled)
        temporary.cleanup.assert_called_once()
        self.assertIsNone(recorder.job)

    def test_windows_permission_cancellation_removes_staged_folder(self):
        import hashlib
        recorder = PresentMon()
        recorder.binary = self.root / "SkyTunePresentMon.exe"
        recorder.binary.write_bytes(b"test tool")
        hook = recorder.binary.with_name("SkyTuneHook.dll")
        hook.write_bytes(b"test hook")
        recorder.binary.with_name("SkyTuneCapture.exe").write_bytes(b"test helper")
        with patch("trimline_presentmon.SHA256", hashlib.sha256(b"test tool").hexdigest()), \
                patch("trimline_presentmon.HOOK_SHA256", hashlib.sha256(b"test hook").hexdigest()), \
                patch("trimline_presentmon.ElevatedRecorder", side_effect=ValueError("Windows permission was cancelled")):
            with self.assertRaisesRegex(ValueError, "cancelled"):
                recorder.start("2024", "sample", {}, 30, elevated=True)
        self.assertEqual(list((self.root / "SkyTune/performance").glob("capture-*")), [])
        self.assertIsNone(recorder.job)
