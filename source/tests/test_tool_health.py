"""Read-only checks distinguish missing files from live renderer support."""
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from trimline_engine import TrimlineEngine, sim
from trimline_presentmon import bundled_executable, bundled_hook


class ToolHealthTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.enterContext(patch.dict(os.environ, {"APPDATA": str(self.root / "private-user/Roaming"), "LOCALAPPDATA": str(self.root / "Local")}))
        self.enterContext(patch.object(sim, "sim_running", return_value=False))
        self.engine = TrimlineEngine()
        self.engine.hardware = dict(sim.DEMO_HW)
        self.engine.presentmon.binary = self.root / "SkyTunePresentMon.exe"
        self.cfg = self.root / "UserCfg.opt"
        shutil.copyfile(Path(__file__).with_name("sample_UserCfg_2024.opt"), self.cfg)
        self.original = self.cfg.read_bytes()

    def item(self, name, path=None):
        return next(row for row in self.engine.tool_health(path)["items"] if row["id"] == name)

    def test_missing_recorder_gives_repair_action_without_starting_it(self):
        with patch("subprocess.Popen") as start:
            row = self.item("recorder")
            self.assertEqual(row["state"], "attention")
            self.assertIn("missing", row["status"])
            self.assertIn("Setup", row["note"])
            start.assert_not_called()

    def test_modified_recorder_never_reports_ready(self):
        shutil.copyfile(bundled_hook(), self.engine.presentmon.binary.with_name("SkyTuneHook.dll"))
        self.engine.presentmon.binary.write_bytes(b"modified file, never execute")
        row = self.item("recorder")
        self.assertEqual(row["status"], "Verification failed")
        self.assertEqual(row["state"], "attention")

    def test_verified_vendor_binary_and_helper_presence_are_separate(self):
        shutil.copyfile(bundled_executable(), self.engine.presentmon.binary)
        shutil.copyfile(bundled_hook(), self.engine.presentmon.binary.with_name("SkyTuneHook.dll"))
        self.assertEqual(self.item("recorder")["status"], "Permission helper missing")
        self.engine.presentmon.binary.with_name("SkyTuneCapture.exe").write_bytes(b"presence fixture, never executed")
        row = self.item("recorder")
        self.assertEqual(row["status"], "Recorder verified")
        self.assertIn("permission is checked", row["note"])

    def test_generic_tools_without_experimental_renderer(self):
        self.engine.hardware['gpu'] = 'AMD Radeon'
        rows = self.engine.tool_health()['items']
        self.assertEqual({row['id'] for row in rows}, {'recorder', 'nvidia'})
        self.assertEqual(self.item('nvidia')['page'], 'games')
        self.assertFalse(hasattr(self.engine, 'dlss5_scan'))
        self.assertFalse(hasattr(self.engine, 'prepare_nr_components'))

    def test_missing_simulator_still_allows_global_tool_checks(self):
        row = self.item("recorder", str(self.root / "gone/UserCfg.opt"))
        self.assertEqual(row["status"], "Recorder missing")

    def test_health_and_report_do_not_modify_config_or_include_private_paths(self):
        before = {p for p in self.root.rglob("*") if p.is_file()}
        self.engine.tool_health(str(self.cfg))
        report = self.engine.support_report(str(self.cfg))
        self.assertIn("Tool checks", report)
        self.assertIn("Performance recorder", report)
        self.assertNotIn(str(self.root), report)
        self.assertNotIn("private-user", report)
        self.assertEqual(self.cfg.read_bytes(), self.original)
        self.assertEqual({p for p in self.root.rglob("*") if p.is_file()}, before)


if __name__ == "__main__":
    unittest.main()
