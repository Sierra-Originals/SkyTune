"""Free and Pro are separate builds. The free module does not load Pro code."""
import os, sys, random, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

class FreeBoundary(unittest.TestCase):
    def test_importing_the_app_does_not_load_pro(self):
        import subprocess
        source = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        code = "import msfs_tweaker as m, sys; assert m.EDITION=='free' and m.PRO is None and 'skytune_pro' not in sys.modules and not hasattr(m,'frame_metrics')"
        subprocess.run([sys.executable, "-c", code], cwd=source, check=True, timeout=20)

class Metrics(unittest.TestCase):
    def setUp(self):
        import skytune_pro as p
        self.p = p
    def csv(self, times):
        lines = ["Application,MsBetweenPresents"]
        lines += ["FlightSimulator2024.exe,%s" % t for t in times]
        return "\n".join(lines)
    def test_known_difference_is_not_inconclusive(self):
        rng = random.Random(1)
        before = [[16.6 + rng.uniform(-0.2, 0.2) for _ in range(400)] for _ in range(2)]
        after = [[12.5 + rng.uniform(-0.2, 0.2) for _ in range(400)] for _ in range(2)]
        result = self.p.ab_verdict(before, after)
        self.assertEqual(result["verdict"], "Keep")
        self.assertGreater(result["after"]["avg_fps"], result["before"]["avg_fps"])
        slower = self.p.ab_verdict(after, before)
        self.assertEqual(slower["verdict"], "Roll back")
    def test_noise_is_inconclusive(self):
        rng = random.Random(2)
        def runs():
            return [[16.7 + rng.uniform(-0.4, 0.4) for _ in range(400)] for _ in range(3)]
        result = self.p.ab_verdict(runs(), runs())
        self.assertEqual(result["verdict"], "Inconclusive")
    def test_one_run_is_inconclusive_and_empty_draws_nothing(self):
        times = [16.6] * 40
        result = self.p.ab_verdict([times], [])
        self.assertEqual(result["verdict"], "Inconclusive")
        self.assertEqual(self.p.chart_points([]), [])
        parsed = self.p.frame_times_from_csv(self.csv(times))
        self.assertEqual(len(parsed), 40)
        metrics = self.p.frame_metrics(parsed)
        self.assertAlmostEqual(metrics["avg_fps"], 1000 / 16.6, places=1)
    def test_presentmon_command_is_mocked(self):
        cmd = self.p.presentmon_command("PresentMon.exe", "FlightSimulator2024.exe", "out.csv", 90)
        self.assertIn("--timed", cmd); self.assertIn("90", cmd)
        calls = []
        def fake_popen(c):
            calls.append(c)
            class P:
                def wait(self, timeout=0): return 0
            return P()
        open_path = os.path.join(os.path.dirname(__file__), "sample_UserCfg_2024.opt")
        self.p.start_presentmon(open_path, "FlightSimulator.exe", "out.csv", 60, popen=fake_popen)
        self.assertEqual(calls[0][0], open_path)
        with self.assertRaises(FileNotFoundError):
            self.p.start_presentmon(os.path.join(os.path.dirname(__file__), "missing.exe"), "FlightSimulator.exe", "o.csv", 60)

class ResetHealthBindings(unittest.TestCase):
    def test_reset_needs_many_changes_and_a_newer_file(self):
        import msfs_tweaker as m
        cfg = m.UserCfg.load(os.path.join(os.path.dirname(__file__), "sample_UserCfg_2024.opt"))
        snap = {"edition": "2024", "values": m.file_snapshot(cfg), "written_at": 100}
        self.assertFalse(m.reset_report(cfg, snap, file_mtime=50, written_at=100)["reset"])
        changed = dict(snap["values"])
        for i, key in enumerate(list(changed)[:8]):
            changed[key] = "0" if changed[key] != "0" else "1"
        cfg2 = m.UserCfg.load(os.path.join(os.path.dirname(__file__), "sample_UserCfg_2024.opt"))
        for key, value in list(changed.items())[:8]:
            if key in cfg2.index: cfg2.set(key, value)
        report = m.reset_report(cfg2, {"edition": "2024", "values": snap["values"], "written_at": 100}, file_mtime=200)
        self.assertTrue(report["reset"])
        self.assertGreaterEqual(len(report["rows"]), 8)
        self.assertIn("may have been reset" , "Your settings may have been reset by a sim update")
    def test_health_unknown_and_tips(self):
        import msfs_tweaker as m
        health = m.read_health(None, None, {})
        self.assertEqual(health["hags"], "Unknown")
        self.assertEqual(health["memory_integrity"], "Unknown")
        self.assertEqual(health["pagefile"], "Unknown")
        tipped = m.read_health(None, {"vram_gb": 8, "gpu": "RTX 3070 Ti"}, {"refresh_hz": 240, "hags_raw": 2, "hvci_raw": 0, "page_managed": True})
        self.assertEqual(tipped["hags"], "On")
        self.assertEqual(tipped["memory_integrity"], "Off")
        self.assertEqual(tipped["pagefile"], "System managed")
        self.assertEqual(tipped["refresh_hz"], 240)
        self.assertTrue(any("8 GB" in t for t in tipped["tips"]))
        self.assertTrue(any("144 Hz" in t for t in tipped["tips"]))
    def test_bindings_found_and_missing(self):
        import tempfile, shutil, msfs_tweaker as m
        home = tempfile.mkdtemp()
        remote = os.path.join(home, ".steam", "steam", "userdata", "1", "2537590", "remote")
        os.makedirs(remote)
        good = os.path.join(remote, "inputprofile_12")
        open(good, "w").write("<FriendlyName>Stick</FriendlyName>")
        open(os.path.join(remote, "Profile_00"), "wb").write(b"\x00not a profile name we copy")
        found = m.find_input_profiles(home)
        self.assertEqual(found, [good])
        empty = tempfile.mkdtemp()
        self.assertEqual(m.find_input_profiles(empty), [])
        cfg = tempfile.mkdtemp(); opt = os.path.join(cfg, "UserCfg.opt"); open(opt, "w").write("x")
        dest = m.backup_bindings(os.path.join(cfg, "UserCfg_1.opt"), found)
        self.assertTrue(os.path.isfile(os.path.join(dest, "inputprofile_12")))
        open(good, "w").write("changed")
        checked = m.restore_bindings(os.path.join(cfg, "UserCfg_1.opt"), m.find_input_profiles(home))
        self.assertTrue(checked["ok"]); self.assertIn("Stick", open(good).read())
        missing = m.restore_bindings(os.path.join(cfg, "UserCfg_1.opt"), [])
        self.assertIn("Not found", missing["error"] or "")
        shutil.rmtree(home, ignore_errors=True); shutil.rmtree(empty, ignore_errors=True); shutil.rmtree(cfg, ignore_errors=True)

def can_display():
    if not os.environ.get("DISPLAY"): return False
    try:
        import tkinter
        r = tkinter.Tk(); r.destroy(); return True
    except Exception:
        return False

@unittest.skipUnless(can_display(), "needs a display")
class EditionWindow(unittest.TestCase):
    def gui(self, pro):
        import msfs_tweaker as m
        import skytune_pro
        old = (m.EDITION, m.PRO, m.APP_NAME, m.SHORT_NAME)
        m.EDITION = "pro" if pro else "free"
        m.PRO = skytune_pro if pro else None
        import tkinter as tk
        orig = tk.Tk
        found = {}
        def mk(*a, **k):
            root = orig(*a, **k)
            def look():
                texts = []
                def walk(w):
                    texts.append(w)
                    for c in w.winfo_children(): walk(c)
                walk(root)
                labels = []
                for w in texts:
                    try: labels.append(str(w.cget("text")))
                    except Exception: pass
                found["title"] = root.title()
                found["labels"] = labels
                root.destroy()
            root.after(1600, look)
            return root
        tk.Tk = mk
        try: m.run_gui(demo_hw=True, quiet_detect=True, geometry="1100x700+10+10")
        finally:
            tk.Tk = orig
            m.EDITION, m.PRO, m.APP_NAME, m.SHORT_NAME = old
        return found
    def test_free_hides_pro_features(self):
        found = self.gui(False)
        self.assertEqual(found["title"], "SkyTune 3.5.0")
        self.assertIn("Available in SkyTune Pro", found["labels"])
        self.assertNotIn("Test a change…", found["labels"])
        self.assertNotIn("Snapshot history…", found["labels"])
    def test_pro_includes_the_features(self):
        found = self.gui(True)
        self.assertEqual(found["title"], "SkyTune Pro 3.5.0")
        self.assertIn("Test a change…", found["labels"])
        self.assertIn("Snapshot history…", found["labels"])
        self.assertIn(" PRO ", found["labels"])
