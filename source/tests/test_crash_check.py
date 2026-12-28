"""Crash Check: Windows records and simulator reports become careful, private explanations."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import trimline_crashes as crashes
from trimline_engine import TrimlineEngine

NOW = datetime(2026, 12, 28, 12, tzinfo=timezone.utc)
GAME = r"C:\Users\Secret Name\MSFS2024"


def event(source, identifier, when, data="", body=""):
    return (f"<Event xmlns='http://schemas.microsoft.com/win/2004/08/events/event'><System><Provider Name='{source}'/><EventID Qualifiers='1'>{identifier}</EventID>"
            f"<TimeCreated SystemTime='{when:%Y-%m-%dT%H:%M:%S}.1234567Z'/><Computer>SECRET-PC</Computer></System>{body or f'<EventData>{data}</EventData>'}</Event>")


def crash(when, module="FlightSimulator2024.exe", code="c0000005", offset="01", module_path="", named=True, version="1.9.37.0"):
    names = ("AppName AppVersion AppTimeStamp ModuleName ModuleVersion ModuleTimeStamp ExceptionCode FaultingOffset ProcessId "
             "ProcessCreationTime AppPath ModulePath IntegratorReportId").split()
    values = ["FlightSimulator2024.exe", version, "0", module, "1", "0", code, offset, "0x1", "0x2", GAME + r"\FlightSimulator2024.exe",
              module_path or r"C:\Windows\System32" + "\\" + module, "id"]
    return event("Application Error", 1000, when, "".join(f"<Data Name='{name}'>{value}</Data>" if named else f"<Data>{value}</Data>" for name, value in zip(names, values)))


def low_memory(when, program="Traffic.exe", size=80):
    return event("Microsoft-Windows-Resource-Exhaustion-Detector", 2004, when, body=f"<UserData><MemoryExhaustionInfo xmlns='http://example/x'><ProcessInfo><Process_1>"
                 f"<Name>{program}</Name><CommitCharge>{size * 1024 ** 3}</CommitCharge></Process_1></ProcessInfo></MemoryExhaustionInfo></UserData>")


def sim_report(when, where="Main_Z Update", states=" MainState:GAME SubState:GAME_PLAY", used=5, budget=6, exiting="false"):
    return (f'\n/!/ CRASH /!/TOML\n[LastKnownDump]\nWhere="{where}"\n[Engine]\nExitApp={exiting}\nTimeUTC={when:%Y-%m-%dT%H:%M:%SZ}\nBuildVersion="1.9.37.0"\n'
            f'TimeSpentRunningMs=780000.5\n[Renderer]\nVR_State="Inactive"\nVideoMemoryBudget={budget * 1024 ** 3}\n[Renderer_Window0]\nIsVR=false\n'
            f'[MemoryTrace]\nGPUMem={used * 1024 ** 3}\n[FlightSimulator]\nUserContainerTitle="A320neo"\nLastStates="{states}"\n'
            '[FlightSimulator_Packages]\nmy-private-addon=["manifest=1","Community"]\nairport=["manifest=1","Market"]\n')


class CrashCheckTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.folder = self.root / "Microsoft Flight Simulator 2024"
        (self.folder / "AsoboReport-OldCrashes").mkdir(parents=True)
        self.enterContext(patch.dict(os.environ, {"APPDATA": str(self.root), "LOCALAPPDATA": str(self.root / "Local")}))

    def check(self, application="", system="", days=30):
        def answer(channel, condition, limit=400):
            if channel == "System":
                return system
            return "" if "LiveKernelEvent" in condition else application
        with patch.object(crashes, "query_log", side_effect=answer):
            return crashes.crash_check(days, NOW)

    def ago(self, **values):
        return NOW - timedelta(**values)

    def cause(self, *args, **kwargs):
        return self.check(*args, **kwargs)["crashes"][0]

    def test_no_crashes(self):
        result = self.check()
        self.assertEqual((result["headline"]["state"], result["crashes"]), ("ready", []))

    def test_windows_10_and_11_records_read_the_same(self):
        when = self.ago(days=1)
        self.assertEqual(self.check(crash(when)), self.check(crash(when, named=False)))

    def test_other_programs_and_damaged_records_are_ignored(self):
        other = crash(self.ago(days=1)).replace("FlightSimulator2024.exe</Data>", "Other.exe</Data>", 1)
        result = self.check("<Event broken </Event>" + other + crash(self.ago(days=2)))
        self.assertEqual(len(result["crashes"]), 1)

    def test_nearby_driver_problem_is_likely_and_distant_one_is_not(self):
        when = self.ago(days=1)
        driver = lambda gap: event("nvlddmkm", 153, when - timedelta(minutes=gap), "<Data>x</Data>")
        close = self.cause(crash(when), driver(1))
        self.assertEqual((close["cause"], close["confidence"]), ("driver", "Likely"))
        far = self.check(crash(when), driver(20))
        self.assertEqual(far["crashes"][0]["cause"], "unclear")
        self.assertIn("1 graphics driver problem", far["headline"]["detail"])

    def test_low_memory_names_the_largest_program(self):
        when = self.ago(days=1)
        row = self.cause(crash(when), low_memory(when - timedelta(minutes=4)))
        self.assertEqual(row["cause"], "memory")
        self.assertIn("Traffic.exe was using the most: 80 GB", " ".join(row["evidence"]))

    def test_system_dxgi_is_graphics_but_a_copy_beside_the_sim_is_a_mod(self):
        when = self.ago(days=1)
        self.assertEqual(self.cause(crash(when, "dxgi.dll"))["cause"], "driver")
        self.assertEqual(self.cause(crash(when, "dxgi.dll", module_path=GAME + r"\dxgi.dll"))["cause"], "inside")
        self.assertIn("RivaTuner", self.cause(crash(when, "RTSSHooks64.dll"))["evidence"][0])

    def test_repeats_need_three_in_the_same_place_and_version(self):
        same = "".join(crash(self.ago(days=day), offset="0abc") for day in (1, 2, 3))
        self.assertEqual({row["cause"] for row in self.check(same)["crashes"]}, {"repeat"})
        mixed = "".join(crash(self.ago(days=day), offset="0abc", version=f"1.{day}") for day in (1, 2, 3))
        self.assertEqual({row["cause"] for row in self.check(mixed)["crashes"]}, {"unclear"})

    def test_sim_report_joins_its_windows_record_once(self):
        when = self.ago(days=1)
        (self.folder / "AsoboReport-Crash.txt").write_text(sim_report(when + timedelta(seconds=40), used=7), encoding="utf-8")
        result = self.check(crash(when))
        self.assertEqual(len(result["crashes"]), 1)
        self.assertEqual(result["crashes"][0]["cause"], "vram")
        self.assertEqual(result["crashes"][0]["situation"], "In flight · 13 min after launch · A320neo · 1 Community add-on")

    def test_sim_only_report_and_closing_crash_never_leads(self):
        old = self.folder / "AsoboReport-OldCrashes"
        (old / "AsoboReport-Crash-1.txt").write_text(sim_report(self.ago(days=1), where="Main_Z CloseProgram"), encoding="utf-8")
        result = self.check(crash(self.ago(days=3), "RTSSHooks64.dll"))
        self.assertEqual([row["cause"] for row in result["crashes"]], ["closing", "inside"])
        self.assertEqual(result["headline"]["title"], crashes.CAUSES["inside"][0])

    def test_reports_outside_the_period_or_not_crashes_are_left_out(self):
        (self.folder / "AsoboReport-Crash.txt").write_text(sim_report(self.ago(days=60)), encoding="utf-8")
        (self.folder / "AsoboReport-Crash-2.txt").write_text(sim_report(self.ago(days=1)).replace("CRASH", "RUNNING"), encoding="utf-8")
        self.assertEqual(self.check()["crashes"], [])

    def test_one_incident_is_listed_once_with_its_worst_record(self):
        when = self.ago(days=2)
        system = "".join(event("nvlddmkm", 153, when + timedelta(seconds=n), "<Data>x</Data>") for n in range(5))
        system += event("Microsoft-Windows-WER-SystemErrorReporting", 1001, when + timedelta(minutes=2), "<Data>0x00000116 (0xffff)</Data>")
        system += event("Microsoft-Windows-Kernel-Power", 41, when + timedelta(minutes=2), "<Data>0</Data>")
        rows = self.check(system=system)["pc"]
        self.assertEqual(rows[0]["title"], "Windows crashed and restarted")
        self.assertIn("graphics driver (0x116)", rows[0]["detail"])
        self.assertNotIn("The PC restarted without shutting down", [row["title"] for row in rows])

    def test_blocked_event_log_still_shows_sim_reports(self):
        (self.folder / "AsoboReport-Crash.txt").write_text(sim_report(self.ago(days=1)), encoding="utf-8")
        with patch.object(crashes, "query_log", side_effect=crashes.CrashCheckError("Windows would not open its event log.")):
            result = crashes.crash_check(30, NOW)
        self.assertEqual((len(result["crashes"]), len(result["notes"])), (1, 2))

    def test_results_and_report_are_private(self):
        when = self.ago(days=1)
        (self.folder / "AsoboReport-Crash.txt").write_text(sim_report(when), encoding="utf-8")
        result = self.check(crash(when, "dxgi.dll", module_path=GAME + r"\dxgi.dll"), low_memory(self.ago(days=3)))
        for text in (json.dumps(result), crashes.crash_report(result)):
            for private in ("Secret", "SECRET-PC", "my-private-addon", "C:\\"):
                self.assertNotIn(private, text)
        self.assertIn("not proof", crashes.crash_report(result))

    def test_days_are_checked(self):
        for days in (0, 365, "30", None):
            with self.subTest(days=days), self.assertRaises(ValueError):
                TrimlineEngine().crash_check(days)

    def test_every_step_opens_a_real_page(self):
        page = Path(__file__).resolve().parents[1].joinpath("desktop", "index.html").read_text(encoding="utf-8")
        for _title, steps in crashes.CAUSES.values():
            for step in steps:
                if "page" in step:
                    self.assertIn(f'<section id="{step["page"]}"', page)

    def test_page_and_commands_are_connected(self):
        desktop = Path(__file__).resolve().parents[1] / "desktop"
        read = lambda name: (desktop / name).read_text(encoding="utf-8")
        self.assertIn("el('crashes-nav').onclick", read("renderer.js"))
        self.assertIn("'advisor', 'crashes', 'cleaner'", read("renderer.js"))
        self.assertIn('<script src="crashcheck.js" defer>', read("index.html"))
        for command in ("crashCheck", "exportCrashReport"):
            self.assertIn(command, read("main.cjs"))
            self.assertIn(f"'{command}'", read("preload.cjs"))

    @unittest.skipUnless(os.name == "nt", "Reads the Windows event log")
    def test_windows_accepts_every_query(self):
        self.assertEqual(crashes.crash_check(7)["notes"], [])


if __name__ == "__main__":
    unittest.main()
