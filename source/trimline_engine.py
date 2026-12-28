"""SkyTune's Trimline Engine. All simulator and cache writes pass through reviewed plans."""

from dataclasses import dataclass
from hashlib import sha256
from uuid import uuid4
import json
import os
import sys
import shutil
import platform
import atexit

import msfs_tweaker as sim
from trimline_cache_inventory import inventory
from creator_setups import SETUPS, public_setups
from trimline_ai import DISK, LOADING, OTHER, SCENERY, STUTTERS, advise_cleanup
from trimline_flights import FlightTests, LIMIT_LABELS, READOUT_METRICS, compare_readouts, assess_comparison, performance_report
from trimline_updates import UpdateCleaner
from trimline_nvidia import NvidiaControls
from trimline_workspace import Workspace, config_id
from trimline_tuning import tuning_plan, explain_change, sample_readout
from trimline_trials import GuidedTests, settings_snapshot
from trimline_presentmon import PresentMon
from trimline_library import SimulatorLibrary, FlightPreparation, CHECKS, setting_readout
from trimline_journal import SessionJournal
from trimline_display import MANUAL_PATHS, VR_ALIASES, describe as describe_display, plan as plan_display, hags_enabled
from trimline_advanced import describe as describe_advanced, plan as plan_advanced
import trimline_ai_settings
from trimline_app_updates import AppUpdates
from trimline_crashes import crash_check, crash_report
from trimline_drafts import SettingsDrafts, draft_key, clean_values
from trimline_games import (GameLibrary, clean_text as game_text, running as game_running, game_process_id,
                            performance_insights, readiness_checks, workflow)
from trimline_nvidia import DriverSession
from trimline_bottleneck import analyze as analyze_bottleneck, report as bottleneck_report
import trimline_profiles as game_profiles


DISPLAY_PREFERENCES = {"Video/AntiAliasing", "Video/FrameGeneration", "Video/DLSSG", "Video/NBFramesToGenerate",
                       "Video/DLSSMode", "Video/FSRMode", "Video/PrimaryScaling", "Video/SecondaryScaling"}
DISPLAY_PREFERENCES.update(VR_ALIASES)


def fingerprint(text):
    return sha256(text.encode("utf-8", "surrogateescape")).hexdigest()


CAUSE_TITLES = {"CPU": "Your processor is holding things back", "GPU": "Your graphics card is holding things back",
                "VRAM": "Your graphics card is running out of memory", "Cache": "Old cache files are getting in the way",
                "Add-ons": "An add-on is the most likely culprit", "Loading": "The sim is still loading in"}


@dataclass
class SettingsReview:
    token: str
    path: str
    edition: str
    before: str
    after: sim.UserCfg
    changes: list
    reason: str = "optimise"
    profile: str = ""
    selected: object = None
    draft_kind: str = ""
    draft_scope: str = ""


class TrimlineEngine:
    name = "Trimline Engine"

    def __init__(self):
        self.settings_review = None
        self.cache_review = None
        self.restore_review = None
        self.last_write = None
        self.hardware = None
        self.advice = None
        self.updates = UpdateCleaner()
        self.nvidia = NvidiaControls()
        self.workspace = Workspace()
        self.trials = GuidedTests()
        self.presentmon = PresentMon()
        self.library = SimulatorLibrary()
        self.games = GameLibrary()
        self.game_driver = NvidiaControls(session=lambda edition, exe=None: DriverSession(None, executable=exe or edition))
        self.game_driver_id = None
        self.game_profile_review = None
        self.game_profile_id = None
        self.game_profile_item = None
        self.app_updates = AppUpdates()  # One per session, so a download's progress is remembered.

    def game_library(self):
        return self.games.list()

    def game_discover(self):
        return self.games.discover()

    def game_steam_folder(self, steam_id):
        row = self.games.discovered.get(steam_id)
        if not row:
            raise ValueError('Scan installed games again before choosing the game executable.')
        return row

    def game_add(self, exe, name='', steam_id=''):
        return self.games.add(exe, name, steam_id)

    def game_update(self, item_id, name, notes='', favourite=False):
        return self.games.update(item_id, name, notes, favourite)

    def game_remove(self, item_id):
        return self.games.remove(item_id)

    def game_target(self, item_id):
        game = self.games.get(item_id)
        return {'exe': game['exe'], 'folder': os.path.dirname(game['exe']),
                'steam_id': game.get('steam_id', '')}

    def game_benchmarks(self, item_id):
        return {'items': [{**row, 'insights': performance_insights(row['metrics'])}
                          for row in self.games.benchmarks(item_id)['items']]}

    def game_capture_start(self, item_id, seconds, settings='', elevated=False):
        game = self.games.get(item_id)
        pid = game_process_id(game['exe'])
        if not pid:
            raise ValueError('Start the selected game and load into gameplay before recording.' if pid == 0 else
                             'Windows could not verify that the selected game is running. Try again.')
        summary = game_text(settings, 1000, 'settings summary')
        return self.presentmon.start_process(game['process'], 'game:' + item_id, {'summary': summary}, seconds, elevated, process_id=pid)

    def game_bottleneck(self, item_id, run_id, target_fps=60, limiter='unknown'):
        run = next((row for row in self.games.benchmarks(item_id)['items'] if row['id'] == run_id), None)
        if run is None:
            raise ValueError('Choose a saved performance test from this game.')
        analysis = analyze_bottleneck(run['metrics'], target_fps, limiter)
        return {**analysis, 'text': bottleneck_report(run, analysis), 'run_id': run_id}

    def game_benchmark_save(self, item_id, token, name, scene='', settings=''):
        self.games.get(item_id)
        summary = game_text(settings, 1000, 'settings summary')
        metrics = self.presentmon.take(token, 'game:' + item_id, {'summary': summary})
        result = self.games.save_benchmark(item_id, name, scene, summary, metrics)
        self.presentmon.result = None
        return result

    def game_compare(self, item_id, first_id, second_id):
        return self.games.compare(item_id, first_id, second_id)

    def game_report(self, item_id, first_id, second_id):
        result = self.game_compare(item_id, first_id, second_id)
        lines = ['SkyTune game benchmark comparison', result['first']['game'],
                 'Presented frame intervals measured with SkyTune Capture; generated/displayed FPS is not measured.', '']
        for heading, row in (('Baseline', result['first']), ('After', result['second'])):
            lines += [heading + ': ' + row['name'], 'Recorded: ' + row['created'],
                      'Scene: ' + (row['scene'] or 'Not recorded'), 'Settings: ' + (row['settings'] or 'Not recorded')]
        lines += ['', *[f"{row['label']}: {row['before']} → {row['after']} ({row['delta']:+g})" for row in result['changes']],
                  '', *result['warnings'], 'A single comparison is not proof of a repeatable improvement.']
        return {'text': '\n'.join(lines)}

    def game_profiles(self):
        """Preset and saved tuning profiles for Windows games, separate from MSFS graphics presets."""
        return {"presets": game_profiles.preset_list(),
                "controls": game_profiles.driver_choices_for_profile(),
                "ingame": [{"id": key, "label": label, "hint": hint}
                           for key, (label, hint) in game_profiles.INGAME_FIELDS.items()],
                "saved": game_profiles.list_profiles(self.games.root)}

    def game_profile_save(self, profile):
        if not isinstance(profile, dict):
            raise ValueError("Choose the game profile to save.")
        return game_profiles.save_profile(self.games.root, profile)

    def game_profile_delete(self, profile_id):
        return {"deleted": game_profiles.delete_profile(self.games.root, profile_id)}

    def game_profile_preview(self, item_id, profile_id=None, preset=None, values=None):
        """Read this game's NVIDIA profile and say what a tuning profile would change. Nothing is written."""
        game = self.games.get(item_id)
        if game is None:
            raise ValueError('Choose a game from the library first.')
        self.game_profile_review = None
        self.game_profile_id = None
        self.game_profile_item = None
        if profile_id:
            saved = next((row for row in game_profiles.list_profiles(self.games.root) if row["id"] == profile_id), None)
            if saved is None:
                raise ValueError('Choose a saved game profile.')
            profile = saved
        elif preset:
            if preset not in game_profiles.PRESETS:
                raise ValueError('Choose a tuning preset from the list.')
            data = game_profiles.PRESETS[preset]
            profile = {"id": "", "name": data["name"], "game": game["name"], "preset": preset,
                       "note": data["summary"], "driver": dict(data["driver"]), "ingame": {}}
        else:
            if not isinstance(values, dict) or set(values) - game_profiles.DRIVER_SETTINGS.keys():
                raise ValueError('Choose driver settings from the controls shown.')
            profile = {"id": "", "name": "Custom", "game": game["name"], "preset": "custom", "note": "",
                       "driver": dict(values), "ingame": {}}
        try:
            with self.game_driver.session(None, game['process']) as driver:
                current = driver.snapshot()
        except ValueError as error:
            raise ValueError(str(error)) from error
        proposed, skipped = game_profiles.plan_game(profile, current)
        changes = game_profiles.change_rows(proposed, current)
        token = uuid4().hex
        self.game_profile_review = {"token": token, "item_id": item_id, "profile": profile,
                                    "before": current, "targets": proposed}
        self.game_profile_id = item_id
        self.game_profile_item = game['process']
        advice = game_profiles.game_display_advice(self.check_hardware(), profile.get("ingame", {}), hags_enabled())
        return {"token": token, "profile": profile, "changes": changes, "skipped": skipped,
                "profile_name": current["profile"], "exe": current["exe"],
                "applications": current["applications"], "ingame": profile.get("ingame", {}), "advice": advice}

    def game_profile_apply(self, token):
        review = self.game_profile_review
        if not review or review["token"] != token or not review["targets"]:
            raise ValueError('Review the game profile changes before applying them.')
        game = self.games.get(review["item_id"])
        status = game_running(game['process'])
        if status is not False:
            raise ValueError('Close the selected game before saving driver settings.' if status else
                             'Windows could not verify that the game is closed. Try again.')
        result = self.game_driver.apply_profile({**review, "edition": None, "executable": game['process'],
                                                 "directory": self.games.root / review["item_id"] / 'driver-backups'})
        self.game_profile_review = None
        self.workspace.record(None, "Game driver profile applied",
                              f"{result['changed']} driver settings · {review['profile']['name']} · {game['name']}")
        return result

    def game_nvidia_scan(self, item_id):
        game = self.games.get(item_id)
        self.game_driver_id = None
        result = self.game_driver.scan(game['process'], self.games.root / item_id / 'driver-backups')
        for row in result.get('settings', []):
            row['help'] = row['help'].replace('simulator', 'game').replace('same flight', 'same scene')
            for choice in row['choices']:
                choice['label'] = choice['label'].replace('simulator', 'game')
        return result

    def game_nvidia_preview(self, item_id, values=None, restore=False):
        self.game_driver.review = None
        self.game_driver_id = None
        if type(restore) is not bool:
            raise ValueError('Choose a driver operation from the controls shown.')
        game = self.games.get(item_id)
        result = self.game_driver.preview(game['process'], self.games.root / item_id / 'driver-backups', values or {}, restore)
        self.game_driver_id = item_id
        return result

    def game_readiness(self, item_id=None):
        """Say what is ready for a library entry, or for the whole library, without touching a game."""
        items = self.games.list()['items']
        if item_id is not None:
            item = next((row for row in items if row['id'] == item_id), None)
            if item is None:
                raise ValueError('Choose a game from the library first.')
            items = [item]
        results = []
        for item in items:
            runs = len(self.games.benchmarks(item['id'])['items'])
            last = self.games.benchmarks(item['id'])['items'][:1]
            results.append(readiness_checks(item, {}, item['available'], runs, last))
        counts = {'ready': 0, 'attention': 0, 'unavailable': 0}
        for row in results:
            counts[row['state']] += 1
        return {'items': results, 'counts': counts,
                'note': 'Readiness uses the library and the files in each game folder. It does not install, launch or change anything.'}

    def game_workflow(self, item_id, first_id=None, second_id=None):
        """Say where a game is in the measure, change and compare loop."""
        rows = self.games.benchmarks(item_id)['items']
        return workflow(rows, first_id, second_id)

    def game_nvidia_apply(self, token):
        game = self.games.get(self.game_driver_id)
        status = game_running(game['process'])
        if status is not False:
            raise ValueError('Close the selected game before saving driver settings.' if status else
                             'Windows could not verify that the game is closed. Try again.')
        return self.game_driver.apply(token)

    @staticmethod
    def require_sim_closed():
        running = sim.sim_running()
        if running is True:
            raise ValueError("Close Microsoft Flight Simulator completely, then try again.")
        if running is None:
            raise ValueError("Trimline Engine could not verify that Flight Simulator is closed. Close the sim and try again.")

    @staticmethod
    def load_config(path):
        if not isinstance(path, str) or not os.path.isabs(path) or not path.lower().endswith(".opt"):
            raise ValueError("Choose an existing UserCfg.opt file.")
        if os.path.islink(path) or (hasattr(os.path, "isjunction") and os.path.isjunction(path)):
            raise ValueError("Choose the simulator's settings file directly.")
        if os.path.isfile(path) and os.path.getsize(path) > 2 * 1024 * 1024:
            raise ValueError("Choose an MSFS settings file smaller than 2 MB.")
        problem = sim.cfg_problem(path)
        if problem:
            raise ValueError("The selected MSFS settings file is %s." % problem)
        return sim.UserCfg.load(path)

    def scan(self):
        library = self.simulator_library()
        installs = [{"label": item["label"], "path": item["path"], "edition": item["edition"], "custom": not item["detected"]}
                    for item in library["items"] if item["available"]]
        preferences = self.workspace.preferences()
        remembered = preferences["selected_path"] if preferences["remember_simulator"] else ""
        if remembered and all(item["path"] != remembered for item in installs):
            try:
                installs.append({**self.inspect(remembered), "custom": True})
            except (OSError, ValueError):
                pass
        cached, _date = sim.load_hw_cache()
        if not self.hardware and cached:
            self.hardware = cached
        return {"installs": installs, "running": sim.sim_running(), "engine": self.name, "version": sim.VERSION,
                "creators": public_setups(), "preferences": preferences, "library": library,
                "setup": self.workspace.setup_status(),
                "hardware": {key: self.hardware.get(key) for key in ("gpu", "cpu", "cores", "vram_gb", "ram_gb", "width", "height")} if self.hardware else None}

    def preferences(self):
        return self.workspace.preferences()

    def simulator_library(self):
        preferences = self.workspace.preferences()
        remembered = preferences["selected_path"] if preferences["remember_simulator"] else ""
        return {"items": self.library.items(sim.detect_usercfgs(), self.load_config, remembered)}

    def library_add(self, path):
        self.load_config(path)
        self.library.add(path)
        return self.inspect(path)

    def library_item(self, item_id):
        item = next((item for item in self.simulator_library()["items"] if item["id"] == item_id), None)
        if item is None:
            raise ValueError("Refresh the simulator library and choose an entry.")
        return item

    def library_update(self, item_id, name, favourite):
        self.library.update(self.library_item(item_id), name, favourite)
        return self.simulator_library()

    def library_remove(self, item_id):
        item = self.library_item(item_id)
        self.library.remove(item)
        if not item["detected"] and self.workspace.preferences()["selected_path"] == item["path"]:
            self.workspace.save_preferences({"selected_path": ""})
        return {"removed": True}

    def simulator_folder(self, path):
        self.load_config(path)
        return os.path.dirname(path)

    def preflight(self, path):
        config = self.load_config(path)
        values = []
        for key in ("Video/AntiAliasing", "Video/FrameGeneration", "Video/DLSSG", "Video/FrameLimiter",
                    "Graphics/Texture/Quality", "Graphics/VolumetricClouds/Quality",
                    "Graphics/Terrain/LoDFactor", "Graphics/ObjectsLoD/LoDFactor"):
            value = config.get(key)
            if value is not None:
                values.append({"label": sim.setting_label(key), "value": setting_readout(key, value)})
        return {"plan": FlightPreparation(path).load(), "tasks": FlightPreparation(path).tasks(), "settings": values,
                "checks": self.dashboard(path)["checks"]}

    def preflight_save(self, path, values):
        self.load_config(path)
        return FlightPreparation(path).save(values)

    def preflight_task(self, path, title=None, task_id=None):
        self.load_config(path)
        plan = FlightPreparation(path)
        if title is not None and task_id is None:
            plan.add_task(title)
        elif task_id is not None and title is None:
            plan.remove_task(task_id)
        else:
            raise ValueError("Add a personal check or choose one to remove.")
        return self.preflight(path)

    def preflight_finish(self, path, values):
        plan = self.preflight_save(path, values)
        return SessionJournal().save_preparation(path, plan, FlightPreparation(path).tasks())

    def finish_setup(self, changes=None):
        return self.workspace.finish_setup(changes)

    def session_history(self, path=None, kind="all", search="", days=0):
        # History remains readable if an old simulator location has disappeared.
        return {"items": SessionJournal().rows(self.workspace, FlightTests(), path, kind, search, days)}

    def session_report(self, path=None, kind="all", search="", days=0):
        return SessionJournal.report(self.session_history(path, kind, search, days)["items"])

    def save_preferences(self, changes):
        return self.workspace.save_preferences(changes)

    def dashboard(self, path=None):
        checks, edition, undo, backups, guided = [], "unknown", False, [], None
        running = sim.sim_running()
        checks.append({"title": "Simulator", "value": "Running · close before saving changes" if running is True else
                       "Closed · ready to save changes" if running is False else "Status unavailable · refresh before saving",
                       "state": "attention" if running is not False else "ready", "page": "optimiser"})
        if path:
            try:
                config = self.load_config(path)
                edition = sim.detect_simulator_version(path, config)
                checks.append({"title": "Graphics settings", "value": "Found and readable", "state": "ready", "page": "optimiser"})
                backups = self.backup_history(path)["backups"]
                checks.append({"title": "Settings backups", "value": f"{len(backups)} available" if backups else "Your first apply creates a backup",
                               "state": "ready" if backups else "neutral", "page": "backups"})
                old = sim.undo_state(path)
                isolated = bool(old and isinstance(old.get("renamed_to"), str) and os.path.isdir(old["renamed_to"]))
                checks.append({"title": "Community add-ons", "value": "Temporarily isolated · restore when ready" if isolated else "No active SkyTune isolation",
                               "state": "attention" if isolated else "neutral", "page": "updates"})
                packages = sim.installed_packages_path(config)
                disk = packages if packages and os.path.isabs(packages) and os.path.isdir(packages) else os.path.dirname(path)
                try:
                    free = round(shutil.disk_usage(disk).free / 1024**3, 1)
                    checks.append({"title": "Packages drive space" if disk == packages else "Settings drive space", "value": f"{free:g} GB free",
                                   "state": "attention" if free < 10 else "ready", "page": "cleaner"})
                except OSError:
                    pass
                undo = self.workspace.undo_record(path, self.load_config) is not None
                guided = self.trials.status(path, config)
            except (OSError, ValueError) as error:
                checks.append({"title": "Graphics settings", "value": str(error), "state": "attention", "page": "optimiser"})
        return {"edition": edition, "checks": checks, "can_undo": undo, "backup_count": len(backups),
                "activity": self.workspace.history(path)[:12], "running": running, "guided": guided}

    def tool_health(self, path=None):
        """Read-only recorder and driver availability checks."""
        recorder = self.presentmon.installation_health()
        rows = [{"id": "recorder", "title": "Performance recorder", **recorder, "page": "games", "action": "Open game benchmarks"}]
        hardware = self.check_hardware()
        nvidia = "nvidia" in str(hardware.get("gpu", "")).casefold()
        rows.append({"id": "nvidia", "title": "NVIDIA driver controls", "state": "neutral",
                     "status": "NVIDIA GPU detected" if nvidia else "NVIDIA GPU not detected",
                     "note": "Choose a game in Game Library and read its NVIDIA profile to check supported controls." if nvidia else
                     "Driver profile controls need an NVIDIA GPU. Game benchmarks work with other GPU vendors too.",
                     "page": "games", "action": "Open Game Library"})
        return {"items": rows}

    def crash_check(self, days=30):
        return crash_check(days)

    def crash_report(self, days=30):
        return crash_report(crash_check(days))

    def support_report(self, path=None):
        edition = self.inspect(path)["edition"] if path else "unknown"
        hardware = self.check_hardware()
        running = sim.sim_running()
        lines = [f"SkyTune {sim.VERSION} support report", f"System: {platform.system()} {platform.release()} ({platform.machine()})",
                 f"Simulator edition: {edition}", f"Simulator running: {running}"]
        for key, title in (("gpu", "GPU"), ("vram_gb", "Video memory (GB)"), ("cpu", "CPU"),
                           ("ram_gb", "Memory (GB)"), ("width", "Display width"), ("height", "Display height")):
            lines.append(f"{title}: {hardware.get(key) or 'Unknown'}")
        if path:
            lines.append(f"SkyTune settings backups: {len(self.backup_files(path))}")
            config = self.load_config(path)
            for key in ("Graphics/Terrain/LoDFactor", "Graphics/ObjectsLoD/LoDFactor", "Graphics/Texture/Quality", "Graphics/VolumetricClouds/Quality"):
                value = config.get(key)
                if value is not None:
                    lines.append(f"{sim.setting_label(key)}: {sim.in_file_label(key, value)}")
        lines.append("")
        lines.append("Tool checks (file checks do not verify live rendering):")
        lines.extend(f"{item['title']}: {item['status']}" for item in self.tool_health(path)["items"])
        lines.extend(["", "This report excludes file paths, user names, add-on lists, AI keys and flight notes.",
                      "Describe your issue and attach a DevMode sample separately if useful."])
        return "\n".join(lines) + "\n"

    def inspect(self, path):
        config = self.load_config(path)
        edition = sim.detect_simulator_version(path, config)
        return {"path": path, "edition": edition, "label": "MSFS " + edition if edition != "unknown" else "Custom MSFS install"}

    def check_hardware(self, refresh=False):
        if refresh or not self.hardware:
            cached, _date = (None, None) if refresh else sim.load_hw_cache()
            self.hardware = cached or sim.detect_hardware(timeouts=(10, 5, 12))
            if not cached:
                try:
                    sim.save_hw_cache(self.hardware)
                except OSError:
                    pass
        names = ("gpu", "vram_gb", "cpu", "cores", "ram_gb", "width", "height")
        return {name: self.hardware.get(name) for name in names}

    def display_controls(self, path, scope="pc"):
        config = self.load_config(path)
        return {**describe_display(config, self.check_hardware(), hags_enabled(), scope), "revision": fingerprint(config.text())}

    def advanced_controls(self, path, extended=False, scope="pc"):
        config = self.load_config(path)
        return {**describe_advanced(config, extended, scope), "revision": fingerprint(config.text())}

    def drafts(self, path):
        revision = fingerprint(self.load_config(path).text())
        store = SettingsDrafts(path)
        rows = []
        for kind in ("advanced", "display"):
            for scope in ("pc", "vr"):
                data = store.read(kind, scope)
                if data:
                    rows.append({**data, "stale": data["revision"] != revision})
        return {"items": rows, "revision": revision}

    def draft_save(self, path, kind, scope, values, revision, extended=False):
        draft_key(kind, scope)
        config = self.load_config(path)
        if fingerprint(config.text()) != revision:
            raise ValueError("Settings changed on disk. Read the current settings before saving your draft.")
        values = clean_values(values)
        controls = describe_advanced(config, True, scope) if kind == "advanced" else describe_display(config, self.check_hardware(), hags_enabled(), scope)
        allowed = {row["path"]: row for row in controls["controls"]}
        for key, value in values.items():
            row = allowed.get(key)
            if row is None or (row["kind"] == "choice" and value not in {option["id"] for option in row["choices"]}):
                raise ValueError("The draft contains a setting that is unavailable in this simulator and mode.")
            if row["kind"] != "choice" and value != "" and type(value) not in (int, float):
                raise ValueError("Use a number for this draft setting.")
        SettingsDrafts(path).save(kind, scope, values, revision, extended)
        return self.drafts(path)

    def draft_resume(self, path, kind, scope, revision):
        current = fingerprint(self.load_config(path).text())
        if current != revision:
            raise ValueError("Settings changed on disk. Open Saved drafts again to review the latest values.")
        data = SettingsDrafts(path).read(kind, scope)
        if data is None:
            raise ValueError("This saved draft is no longer available.")
        return self.draft_save(path, kind, scope, data["values"], current, data["extended"])

    def draft_clear(self, path, kind, scope):
        self.load_config(path)
        SettingsDrafts(path).clear(kind, scope)
        return self.drafts(path)

    def advanced_preview(self, path, values, extended=False, scope="pc"):
        self.settings_review = None
        before = self.load_config(path)
        values = plan_advanced(before, values, extended, scope)
        notes = ["Only your selected " + ("VR" if scope == "vr" else "PC") + " graphics settings are changed. The other graphics mode, display and upscaling choices are kept.",
                 "Close MSFS before applying. Restart the simulator and compare the same flight after a change."]
        if extended:
            notes.append("Beyond-menu LOD, shadow and terrain values can increase CPU, GPU and memory use. Test them gradually.")
        result = self.make_review(path, sim.detect_simulator_version(path, before), before, "Your " + ("VR" if scope == "vr" else "PC") + " advanced graphics choices", values,
                                  notes, self.check_hardware(), reason="advanced")
        result["advanced_scope"] = scope
        self.settings_review.draft_kind, self.settings_review.draft_scope = "advanced", scope
        return result

    def ai_settings(self):
        return trimline_ai_settings.describe()

    def finish_tour(self):
        return self.workspace.finish_tour()

    def app_update_status(self):
        return self.app_updates.status()

    def app_update_check(self):
        return self.app_updates.check()

    def app_update_plan(self):
        return self.app_updates.update_plan()

    def app_update_download(self):
        return self.app_updates.start_download()

    def app_update_download_state(self):
        return self.app_updates.download_state()

    def app_update_install(self, launch=None):
        return self.app_updates.install_update(launch=launch)

    def ai_settings_save(self, provider, base_url="", model="", key=""):
        return trimline_ai_settings.save(provider, base_url, model, key)

    def ai_key_remove(self):
        return trimline_ai_settings.remove_key()

    def display_preview(self, path, values, scope="pc"):
        self.settings_review = None
        before = self.load_config(path)
        hardware = self.check_hardware()
        values, notes = plan_display(before, hardware, values, hags_enabled(), scope)
        result = self.make_review(path, sim.detect_simulator_version(path, before), before, "Your " + ("VR" if scope == "vr" else "PC") + " display choices", values,
                                  notes, hardware, reason="display")
        self.settings_review.draft_kind, self.settings_review.draft_scope = "display", scope
        result["display_scope"] = scope
        return result

    def preview(self, path, goal, creator="", scenario="", frame_cap="keep", readout=""):
        if goal not in sim.GOALS:
            raise ValueError("Choose a tuning goal.")
        self.settings_review = None
        before = self.load_config(path)
        edition = sim.detect_simulator_version(path, before)
        hardware = self.check_hardware()
        if creator:
            if scenario or frame_cap != "keep" or readout.strip():
                raise ValueError("Creator setups keep their published values. Choose the hardware recommendation to use scenario or measured tuning.")
            if edition != "2024" or creator not in SETUPS:
                raise ValueError("Choose an MSFS 2024 file to review this creator setup.")
            preset, note, _link, values = SETUPS[creator]
            values = {key: value for key, value in values.items() if key != "Video/FrameLimiter"}
            reasons = [note, "Creator graphics values are applied where your file has a matching MSFS setting. Your display, upscaling and current simulator frame limit stay in place."]
            vram, ram = hardware.get("vram_gb") or 0, hardware.get("ram_gb") or 0
            if 0 < vram <= 8 and (values.get("Graphics/Texture/Quality") == 0 or values.get("Graphics/RaytracedShadows/Enabled") == 1):
                reasons.append("Your GPU has 8 GB of VRAM or less. Review ultra textures and ray-traced shadows carefully; these can use the memory needed by complex airports.")
            if 0 < ram < 24 and values.get("Graphics/OffscreenTerrainPreCaching/Quality") == 3:
                reasons.append("Ultra terrain pre-caching uses more system memory. Your PC has less than 24 GB; you can leave this change unticked.")
        else:
            preset, values, reasons, context = tuning_plan(before, self.hardware, goal, scenario, frame_cap, readout, sim.load_prefs()["traffic"])
        result = self.make_review(path, edition, before, preset, values, reasons, hardware,
                                  reason="creator" if creator else "optimise", profile=preset if creator else "")
        result["context"] = {} if creator else context
        return result

    def make_review(self, path, edition, before, preset, values, reasons, hardware, reason="optimise", profile=""):
        after = sim.UserCfg(before.text())
        sim.apply_values(after, {key: value for key, value in values.items()
                                if key in MANUAL_PATHS} if reason == "display" else
                         {key: value for key, value in values.items() if key not in DISPLAY_PREFERENCES
                          and (reason == "advanced" or not key.startswith("GraphicsVR/"))})
        rows = sim.diff_known_settings(before, after)
        token = uuid4().hex
        self.settings_review = SettingsReview(token, path, edition, before.text(), after, rows, reason, profile)
        # Renderers receive labels and reviewed values, never the complete settings file.
        return {"token": token, "changes": [{**{k: row[k] for k in ("label", "before", "after")},
                "id": fingerprint(row["path"])[:12], "required": row["path"] in ("Graphics/Preset", "GraphicsVR/Preset") or reason == "display",
                "required_note": "Part of your display choices" if reason == "display" else "Needed for custom graphics",
                **explain_change(row["path"])} for row in rows],
                "preset": "Balanced" if preset == "Balanced-30" else preset, "reasons": reasons, "hardware": hardware,
                "manual": reason == "display"}

    def select_settings(self, token, ids):
        review = self.settings_review
        if not review or review.token != token:
            raise ValueError("Review the current settings before choosing changes.")
        rows = {fingerprint(row["path"])[:12]: row for row in review.changes}
        if not isinstance(ids, list) or len(set(ids)) != len(ids) or any(key not in rows for key in ids):
            raise ValueError("Choose settings from the current preview.")
        if review.reason == "display" and ids and set(ids) != set(rows):
            raise ValueError("Display choices are reviewed together. Use Keep current above to leave individual settings unchanged.")
        selected = {key for key in ids if rows[key]["path"] not in ("Graphics/Preset", "GraphicsVR/Preset")}
        for section in ("Graphics", "GraphicsVR"):
            if any(rows[key]["path"].startswith(section + "/") for key in selected):
                selected.update(key for key, row in rows.items() if row["path"] == section + "/Preset")
        review.selected = selected
        return {"ids": [key for key in rows if key in selected], "count": len(selected)}

    @staticmethod
    def profile_summary(profile):
        return {key: profile[key] for key in ("id", "name", "note", "edition", "created")} | {"count": len(profile["values"])}

    @staticmethod
    def require_profile(profile_id):
        profile = sim.load_profile(None, profile_id)
        if profile is None:
            raise ValueError("Choose a saved SkyTune profile.")
        return profile

    def profiles(self):
        return {"profiles": [self.profile_summary(profile) for profile in sim.list_profiles()]}

    def profile_save(self, path, name, note=""):
        before = self.load_config(path)
        edition = sim.detect_simulator_version(path, before)
        values = {key: value for key, value in sim.current_values(before).items() if key not in DISPLAY_PREFERENCES}
        profile = sim.build_profile(name, values, note=note, edition=edition)
        return self.profile_summary(sim.save_profile(profile))

    def profile_import(self, path):
        profile, errors = sim.read_profile_file(path)
        if profile is None:
            raise ValueError(errors[0])
        return self.profile_summary(sim.save_profile({**profile, "source": "import"}))

    def profile_export(self, profile_id, destination):
        sim.export_profile(self.require_profile(profile_id), destination)
        return True

    def profile_delete(self, profile_id):
        self.require_profile(profile_id)
        return {"deleted": sim.delete_profile(None, profile_id)}

    def profile_preview(self, path, profile_id):
        return self.saved_settings_review(path, self.require_profile(profile_id))

    def saved_settings_review(self, path, saved):
        self.settings_review = None
        before = self.load_config(path)
        edition = sim.detect_simulator_version(path, before)
        if edition in ("2020", "2024") and saved["edition"] in ("2020", "2024") and saved["edition"] != edition:
            raise ValueError(f"This setup was saved for MSFS {saved['edition']}. Choose that simulator to review it.")
        values = sim.profile_apply_plan(before, saved)["values"]
        reasons = ["Review the monitor graphics settings that differ from your current file. VR graphics, upscaling and frame generation are kept; edit VR graphics in Advanced Tuning."]
        return self.make_review(path, edition, before, saved["name"], values, reasons, self.check_hardware(),
                                reason="profile", profile=saved["name"])

    def flight_tests(self, path):
        return {"tests": FlightTests().list(self.inspect(path)["edition"])}

    def flight_details(self, test_id):
        return FlightTests().load(test_id)

    def flight_single_report(self, test_id):
        return performance_report(FlightTests().load(test_id))

    def capture_start(self, path, seconds, elevated=False):
        config = self.load_config(path)
        if sim.sim_running() is False:
            raise ValueError("Start Microsoft Flight Simulator and load into a flight before recording.")
        return self.presentmon.start(sim.detect_simulator_version(path, config), config_id(path),
                                     settings_snapshot(config), seconds, elevated=elevated)

    def capture_status(self):
        return self.presentmon.status()

    def capture_cancel(self):
        return self.presentmon.cancel()

    def flight_save(self, path, name, aircraft, scenario, notes, readout, capture_token=""):
        before = self.load_config(path)
        edition = sim.detect_simulator_version(path, before)
        clean = settings_snapshot(before)
        source = config_id(path)
        captured = self.presentmon.take(capture_token, source, clean) if capture_token else None
        saved = FlightTests().save(edition, clean, name, aircraft, scenario, notes, readout, source=source, captured=captured)
        if captured is not None:
            self.presentmon.cancel()
        return saved

    def flight_compare(self, first_id, second_id):
        if first_id == second_id:
            raise ValueError("Choose two different flight tests.")
        log = FlightTests()
        first, second = log.load(first_id), log.load(second_id)
        if first["edition"] != second["edition"]:
            raise ValueError("Compare two flight tests from the same simulator edition.")
        before, after = first["settings"], second["settings"]
        settings = []
        for key in before.keys() & after.keys():
            if before[key] != after[key]:
                settings.append({"label": sim.setting_label(key),
                                 "before": sim.in_file_label(key, sim.format_value(sim.KINDS[key], before[key])),
                                 "after": sim.in_file_label(key, sim.format_value(sim.KINDS[key], after[key]))})
        mismatches = [label for field, label in (("aircraft", "aircraft"), ("scenario", "test conditions"))
                      if first[field].casefold() != second[field].casefold()]
        assessment = assess_comparison(first, second)
        metrics = assessment["metrics"]
        limits = {key: LIMIT_LABELS.get(test["metrics"].get("limited"), "Unspecified")
                  for key, test in (("before", first), ("after", second))}
        return {"metrics": metrics, "settings": sorted(settings, key=lambda row: row["label"]),
                "mismatches": mismatches, "limits": limits, "assessment": assessment,
                "captures": [test["metrics"].get("duration") for test in (first, second)],
                "timelines": [test["metrics"] if "timeline" in test["metrics"] else None for test in (first, second)]}

    def flight_report(self, first_id, second_id):
        result = self.flight_compare(first_id, second_id)
        first, second = FlightTests().load(first_id), FlightTests().load(second_id)
        assessment = result["assessment"]
        lines = [f"SkyTune {sim.VERSION} · Flight comparison", "", f"Baseline: {first['name']}", f"After: {second['name']}",
                 f"Baseline aircraft: {first['aircraft'] or 'Not recorded'}", f"After aircraft: {second['aircraft'] or 'Not recorded'}",
                 f"Baseline conditions: {first['scenario'] or 'Not recorded'}", f"After conditions: {second['scenario'] or 'Not recorded'}",
                 "", assessment["title"], ""]
        if any(result["captures"]):
            methods = [f"SkyTune Capture · {seconds} s" if seconds else "DevMode" for seconds in result["captures"]]
            lines.append("Recording methods: " + " → ".join(methods))
        for row in result["metrics"]:
            lines.append(f"{row['label']}: {row['before']} → {row['after']} ({row['change']}, {row['percent']})")
        lines.extend(["", "Settings changed:", *[f"- {row['label']}: {row['before']} → {row['after']}" for row in result["settings"]]])
        if not result["settings"]:
            lines.append("No shared recognised settings differ.")
        lines.extend(["", *assessment["warnings"], *assessment["notes"], "", "Includes your flight labels; file paths, AI keys and flight notes are excluded."])
        return "\n".join(lines) + "\n"

    def trial_status(self, path):
        return self.trials.status(path, self.load_config(path))

    def trial_start(self, path, baseline_id):
        config = self.load_config(path)
        result = self.trials.start(path, config, sim.detect_simulator_version(path, config), baseline_id)
        self.workspace.record(path, "Guided test started", "Baseline linked; review a graphics change, then repeat the same flight conditions.")
        return result

    def trial_finish(self, path, readout, notes="", confirmed=False, capture_token=""):
        config = self.load_config(path)
        captured = self.presentmon.take(capture_token, config_id(path), settings_snapshot(config)) if capture_token else None
        result = self.trials.finish(path, config, sim.detect_simulator_version(path, config), readout, notes, confirmed, captured)
        if captured is not None:
            self.presentmon.cancel()
        self.workspace.record(path, "Guided test completed", "Saved the after sample and paired it with the baseline. Review recorded differences in Flight Tests.")
        return result

    def trial_end(self, path):
        self.load_config(path)
        return self.trials.end(path)

    def flight_preview(self, path, test_id):
        test = FlightTests().load(test_id)
        return self.saved_settings_review(path, {**test, "values": test["settings"]})

    def flight_delete(self, test_id):
        if self.trials.protects(test_id):
            raise ValueError("End the active guided test before deleting one of its samples.")
        FlightTests().remove(test_id)
        return True

    def system_advice(self, path, goal, symptom, where, text="", readout="", when="", followup="", ask_ai=False):
        if goal not in sim.GOALS or (symptom and symptom not in sim.PROBLEMS):
            raise ValueError("Choose a tuning goal and problem from the list.")
        if where not in ("", "airport", "city", "cruise", "everywhere"):
            raise ValueError("Choose where the problem happens.")
        if when not in ("", "sim_update", "driver_update", "long_flight", "always"):
            raise ValueError("Choose when the problem started.")
        self.advice = None
        before = self.load_config(path)
        self.check_hardware()
        text = text[:500].strip()
        report = readout[:500].strip()
        followup = followup[:500].strip()
        first_sample = sim.parse_overlay(report or text)
        telemetry = sim.parse_overlay(followup) if followup else first_sample
        saved_test = None if telemetry else self.matching_test(path, before)
        if saved_test:
            telemetry = first_sample = {key: saved_test["metrics"][key] for key in ("fps", "main_ms", "gpu_ms", "limited") if key in saved_test["metrics"]}
        limit = telemetry.get("limited")
        mixed = limit == "Mixed"
        cleanup = advise_cleanup(text)
        selected = [symptom] if symptom else []
        if not selected:
            selected = {STUTTERS: ["stutter"], LOADING: ["spawn"]}.get(cleanup.intent, [])
        context = {key: value for key, value in (("where", where), ("when", when)) if value}
        context["overlay"] = {} if mixed else telemetry
        prefs = sim.load_prefs()
        locked = ("aa", "fg") + (("traffic",) if prefs["traffic"] != "SkyTune decides" else ())
        diagnosis = dict(hw=self.hardware, cfg=before, goal=goal, ctx=context, locked=locked, selected=selected)
        ai = trimline_ai_settings.connection() if ask_ai else None
        if ai and ai["ready"]:
            result = sim.ai_diagnose(text, edition=sim.detect_simulator_version(path, before), **ai["options"], **diagnosis)
        else:
            result = sim.assistant_diagnose(text, **diagnosis)
        fix_rows, fixes = [], {}
        cache_topic = cleanup.intent in (SCENERY, DISK) and not symptom and not telemetry
        if cache_topic:
            summary = cleanup.explanation
            fix_rows.append({"id": "cache", "title": cleanup.intent, "why": "See which relevant caches are present and how much space they use.",
                             "category": "Caches", "impact": "Med", "cost": "Review the files and size before clearing.",
                             "where": "SkyTune AI Cleaner", "tool": "cleaner", "reason": cleanup.intent})
        else:
            for fix in result["fixes"]:
                tool = fix.get("tool")
                category = "Scenery and caches" if tool else ("Traffic" if any("Traffic/" in key for key in fix["changes"]) else "Graphics")
                route = "cleaner" if tool == "fix_stutters" else "updates" if tool == "update_cleanup" else "advanced" if tool else "review"
                if route == "cleaner" and cleanup.intent != STUTTERS and (
                    when not in ("driver_update", "sim_update") or cleanup.intent in (OTHER, LOADING)
                ):
                    continue
                changes = {key: value for key, value in fix["changes"].items()
                           if key in before.index and key in sim.KINDS and key not in DISPLAY_PREFERENCES}
                if route == "review" and not changes:
                    continue
                fixes[fix["id"]] = changes
                staged = sim.UserCfg(before.text())
                sim.apply_values(staged, changes)
                steps = [{key: row[key] for key in ("label", "before", "after")} for row in sim.diff_known_settings(before, staged)
                         if row["path"] in changes]
                for step in steps:
                    if step["label"].startswith("Frame rate cap") and str(step["before"]) == "0":
                        step["before"] = "Off"
                fix_rows.append({"id": fix["id"], "title": fix["title"], "why": fix["why"], "cost": fix["cost"],
                                 "impact": fix["impact"], "category": category, "where":
                                 ("SkyTune AI Cleaner" if route == "cleaner" else "Update Cleaner" if route == "updates" else "Advanced tools" if route == "advanced" else "MSFS Graphics settings"),
                                 "tool": route, "reason": STUTTERS if route == "cleaner" else "", "steps": steps})
            if result.get("source") == "ai" and result.get("message"):
                summary = result["message"]
            elif result["bottleneck"] == "Loading":
                summary = "Wait for scenery to finish loading, then check FPS again from the same view."
            elif fix_rows:
                summary = f"Start with “{fix_rows[0]['title']}” and test it on the same route and weather."
            elif telemetry or result["problems"]:
                summary = "There are no compatible graphics changes to preview for this result."
            else:
                summary = "No graphics changes to review yet. Add a symptom or paste a DevMode FPS sample from when it happens."
        notes = [] if cache_topic else result["notes"][:3]
        if ask_ai and result.get("source") != "ai" and not cache_topic:
            notes.insert(0, "Your AI provider did not answer (%s), so these are Trimline’s own suggestions."
                         % result.get("fallback_reason", "it is not set up yet"))
        if saved_test:
            notes.insert(0, f"Used your saved flight test “{saved_test['name']}”, recorded with these same settings.")
        if mixed:
            notes.insert(0, "The readout includes both limit labels. Capture one sample where the problem is most noticeable.")
        elif (report or followup) and not telemetry:
            notes.insert(0, "I couldn’t read that sample. Include the FPS, timings or the “Limited by” line.")
        elif result["confidence"] == "Low" and not cache_topic and fix_rows:
            notes.insert(0, "A DevMode FPS sample taken while the problem happens can help narrow this down.")
        evidence = [{"label": label, "value": f"{telemetry[key]:g}{suffix}"}
                    for key, label, suffix in READOUT_METRICS if key in telemetry]
        if limit:
            evidence.insert(0, {"label": "Reported limit", "value": LIMIT_LABELS[limit]})
        comparison = []
        if followup and not mixed and first_sample.get("limited") != "Mixed":
            comparison = compare_readouts(first_sample, telemetry)
            if not comparison and telemetry:
                notes.insert(0, "To compare flights, include FPS, GPU time or main-thread time in both samples.")
        elif followup and not mixed:
            notes.insert(0, "The first readout includes both limit labels. Replace it with a single sample to compare timings.")
        token = uuid4().hex
        edition = sim.detect_simulator_version(path, before)
        self.advice = (token, path, edition, fingerprint(before.text()), fixes)
        pc = sim.read_health(path, self.hardware, sim.windows_health_probes(timeout=5))
        checks = [{"label": "Free space on settings drive", "value": f"{pc['free_gb']} GB" if isinstance(pc["free_gb"], (int, float)) else pc["free_gb"]},
                  {"label": "Hardware GPU scheduling", "value": pc["hags"]},
                  {"label": "Windows page file", "value": pc["pagefile"]},
                  {"label": "Display refresh rate", "value": f"{pc['refresh_hz']} Hz" if isinstance(pc["refresh_hz"], (int, float)) else pc["refresh_hz"]}]
        cause = None if cache_topic else result["bottleneck"]
        return {"token": token, "summary": summary, "cause": CAUSE_TITLES.get(cause, ""),
                "confidence": result["confidence"] if cause else "", "notes": notes, "checks": checks, "evidence": evidence,
                "reasons": [] if cache_topic or not cause else result["why"][:3],
                "problems": [] if cache_topic else result["problem_labels"],
                "questions": [] if cache_topic else [{"slot": slot, "question": question, "options": [{"label": label, "value": value} for label, value in options]}
                                                     for slot, question, options in result["followups"]][:2],
                "ai": result.get("source") == "ai",
                "measured": bool(limit == cause and limit in ("CPU", "GPU")), "comparison": comparison, "fixes": fix_rows}

    @staticmethod
    def matching_test(path, config):
        """The newest saved flight test made with exactly the settings in use now, if it says what the limit was."""
        current = settings_snapshot(config)
        for row in FlightTests().list()[:20]:
            try:
                test = FlightTests().load(row["id"])
            except (OSError, ValueError, TypeError):
                continue
            metrics = test["metrics"]
            if test["source"] == config_id(path) and test["settings"] == current and (
                    metrics.get("limited") or ("gpu_ms" in metrics and "main_ms" in metrics)):
                return test
        return None

    def advice_review(self, token, fix_id):
        if not self.advice or self.advice[0] != token:
            raise ValueError("Run the AI Advisor again before reviewing a fix.")
        _, path, edition, previous, fixes = self.advice
        before = self.load_config(path)
        if fingerprint(before.text()) != previous:
            raise ValueError("Settings changed on disk. Run the AI Advisor again.")
        values = fixes.get(fix_id)
        if not values:
            raise ValueError("Choose a settings fix from the advisor results.")
        return self.make_review(path, edition, before, "AI Advisor fix", values,
                                ["Review this individual fix first, then test a flight on the same route and weather."],
                                self.check_hardware(), reason="assistant")

    def apply(self, token):
        review = self.settings_review
        if not review or review.token != token or not review.changes:
            raise ValueError("Review the settings changes before applying them.")
        self.require_sim_closed()
        if self.load_config(review.path).text() != review.before:
            self.settings_review = None
            raise ValueError("Settings changed on disk. Review the current settings before applying.")
        changes = [row for row in review.changes if review.selected is None or fingerprint(row["path"])[:12] in review.selected]
        if not changes:
            raise ValueError("Tick at least one settings change before applying.")
        after = sim.UserCfg(review.before)
        for row in changes:
            after.set(row["path"], row["after_raw"])
        backup = sim.write_with_backup(after, review.path, expected=review.before, review={
            "reason": review.reason, "edition": review.edition, "changes": changes, "profile": review.profile})
        self.last_write = {"path": review.path, "backup": backup, "before": fingerprint(review.before),
                           "after": fingerprint(after.text()), "edition": review.edition}
        self.workspace.remember_undo(review.path, self.last_write)
        origin = review.profile or ("Native display controls" if review.reason == "display" else "Advanced Tuning" if review.reason == "advanced" else
                                    "AI Advisor fix" if review.reason == "assistant" else "Hardware recommendation")
        self.workspace.record(review.path, "Graphics settings applied", f"{len(changes)} changes · {origin}")
        draft_warning = ""
        if review.draft_kind:
            try:
                SettingsDrafts(review.path).applied(review.draft_kind, review.draft_scope,
                                                   {row["path"] for row in changes}, fingerprint(after.text()))
            except (OSError, ValueError):
                draft_warning = "Your graphics were saved, but the saved draft could not be updated."
        self.settings_review = None
        self.save_snapshot(after, review.edition)
        return {"changed": len(changes), "backup": os.path.basename(backup), "canUndo": True,
                "applied_paths": [row["path"] for row in changes], "draft_warning": draft_warning}

    def undo(self, path):
        last = self.last_write or self.workspace.undo_record(path, self.load_config)
        if not last or last["path"] != path:
            raise ValueError("Open Backup History to review settings from previous sessions.")
        self.require_sim_closed()
        if fingerprint(self.load_config(path).text()) != last["after"]:
            raise ValueError("Settings changed since applying. Open Backup History to compare older settings.")
        if fingerprint(self.load_config(last["backup"]).text()) != last["before"]:
            raise ValueError("The backup changed. Open Backup History to compare older settings.")
        result = sim.apply_restore(path, last["backup"], reason="restore")
        if not result["ok"]:
            raise ValueError(result["error"])
        self.last_write = None
        self.workspace.forget_undo(path)
        self.workspace.record(path, "Previous graphics restored", "Restored the verified backup from before the last SkyTune apply.")
        self.save_snapshot(self.load_config(path), last["edition"])
        return {"restored": True}

    @staticmethod
    def backup_files(path):
        return {os.path.basename(file): file for file in reversed(sim.list_backups(path))
                if os.path.isfile(file) and not os.path.islink(file)}

    def backup_history(self, path):
        self.load_config(path)
        rows = []
        for name, file in self.backup_files(path).items():
            note = sim.read_change_review(file)
            rows.append({"id": name, "label": sim.backup_label(file, note)})
        return {"backups": rows}

    def backup_preview(self, path, backup_id):
        self.restore_review = None
        current = self.load_config(path)
        backup = self.backup_files(path).get(backup_id)
        if not backup:
            raise ValueError("Choose an available SkyTune backup.")
        original = self.load_config(backup)
        plan = sim.plan_restore(path, backup)
        if not plan["ok"]:
            raise ValueError(plan["error"])
        token = uuid4().hex
        self.restore_review = (token, path, backup, fingerprint(current.text()), fingerprint(original.text()))
        return {"token": token, "name": backup_id, "warnings": plan["warnings"],
                "changes": [{key: row[key] for key in ("label", "before", "after")} for row in plan["rows"]],
                "differs": current.text() != original.text()}

    def backup_restore(self, token):
        if not self.restore_review or self.restore_review[0] != token:
            raise ValueError("Review a backup before restoring it.")
        _, path, backup, before, original = self.restore_review
        self.require_sim_closed()
        if fingerprint(self.load_config(path).text()) != before or fingerprint(self.load_config(backup).text()) != original:
            self.restore_review = None
            raise ValueError("Settings or the backup changed on disk. Review the backup again.")
        result = sim.apply_restore(path, backup, reason="restore")
        if not result["ok"]:
            raise ValueError(result["error"])
        self.restore_review = None
        self.settings_review = None
        self.advice = None
        if self.last_write and self.last_write["path"] == path:
            self.last_write = None
        current = self.load_config(path)
        self.workspace.forget_undo(path)
        self.workspace.record(path, "Settings backup restored", "Kept a copy of the current settings before restoring the selected backup.")
        self.save_snapshot(current, sim.detect_simulator_version(path, current))
        return {"restored": True}

    @staticmethod
    def save_snapshot(config, edition):
        try:
            sim.save_last_apply(config, edition)
        except OSError:
            pass

    def cache_scan(self, path):
        edition = self.inspect(path)["edition"] if path else "unknown"
        items = {item["id"]: item for item in sim.resolve_cache_items(sim_version=edition, cfg_path=path) if item["exists"]}
        inventories = {key: inventory(item["path"]) for key, item in items.items()}
        sizes = {key: row["size"] for key, row in inventories.items()}
        token = uuid4().hex
        self.cache_review = (token, items, sizes, path)
        public = [{**inventories[key], "id": key, "title": item["title"], "description": item["explain"], "size": sizes[key], "edition": item["edition"],
                   "shared": item["edition"] == "Windows / GPU" or key == "mesa_cache",
                   "impact": "Downloaded scenery will need to be fetched again. Reduce the rolling-cache size in MSFS if you want a lasting space saving." if key.startswith("rolling_") else
                             "Shared with other games. Shaders rebuild as you play; the first runs can take longer or stutter." if item["edition"] == "Windows / GPU" or key == "mesa_cache" else
                             "Scenery indexes rebuild on the next simulator launch; it may take longer." if key.startswith("sceneryindexes_") else
                             "Removes old diagnostic reports. Keep them if you are investigating a crash." if key.startswith("oldcrashes_") else
                             "Temporary simulator files rebuild. Compare another flight after that rebuild before judging performance."}
                  for key, item in items.items()]
        return {"token": token, "items": public, "edition": edition}

    def check_cache_review(self, token):
        if not self.cache_review or self.cache_review[0] != token:
            raise ValueError("Scan the caches again before continuing.")
        return self.cache_review[1:]

    def cache_suggest(self, token, reason, text="", ask_ai=False):
        items, sizes, path = self.check_cache_review(token)
        text = text[:500].strip()
        if reason and reason not in sim.CLEANUP_REASONS:
            raise ValueError("Choose a cleanup reason from the list.")
        inferred = advise_cleanup(text) if text and not reason else None
        if inferred:
            reason = inferred.intent
        hardware = self.hardware or sim.load_hw_cache()[0] or {}
        ids, note = sim.recommend_cleanup(reason, items.values(), sizes, hardware.get("gpu"))
        if reason == STUTTERS:
            local_ids = {key for key in ids if key.startswith(("simcache_", "steam_shadercache"))}
            if local_ids and local_ids != ids:
                ids = local_ids
                note = "Start with the simulator cache, then test the same flight. The first run may stutter while shaders rebuild."
        if reason == OTHER:
            note = inferred.explanation if inferred else "This sounds like a graphics or simulator problem. Try the AI Advisor before clearing caches."
        elif not reason and inferred:
            note = inferred.explanation
        result = {"ids": sorted(ids), "note": note, "reason": reason if reason in sim.CLEANUP_REASONS else "",
                  "bytes": sum(sizes[item] for item in ids), "local_ai": bool(inferred and reason),
                  "evidence": inferred.explanation if inferred and reason else ""}
        if ask_ai and text:
            ai = trimline_ai_settings.connection()
            if not ai["ready"]:
                result["ai"] = "No AI key is configured. Open AI settings to set up an AI provider."
            else:
                cfg = self.load_config(path) if path else None
                edition = sim.detect_simulator_version(path, cfg) if cfg else "unknown"
                reply = sim.ai_diagnose(text, hw=hardware, cfg=cfg, edition=edition, **ai["options"])
                result["ai"] = (reply["message"] if reply.get("source") == "ai" else
                                "AI could not respond. The listed caches are based on the local scan and your symptom.")
        return result

    def clear(self, token, ids):
        items, sizes, _path = self.check_cache_review(token)
        if not isinstance(ids, list) or not ids or len(ids) != len(set(ids)) or any(not sizes.get(key) for key in ids):
            raise ValueError("Choose measured caches from the current scan.")
        self.require_sim_closed()
        self.cache_review = None
        totals = {"freed": 0, "deleted": 0, "skipped": 0, "refused": 0}
        for key in ids:
            result = sim.clear_item(items[key], items.values())
            totals["freed"] += result["freed"]
            totals["deleted"] += result["deleted"]
            totals["skipped"] += len(result["skipped"])
            totals["refused"] += len(result["refused"])
        self.workspace.record(_path, "Cache cleanup", f"{totals['deleted']} files removed · {sim.human_size(totals['freed'])} · {totals['skipped']} skipped")
        return totals

    def update_scan(self, path):
        config = self.load_config(path)
        return self.updates.scan(path, config, sim.detect_simulator_version(path, config))

    def update_apply(self, token, ids, isolate=False):
        path = self.updates.review["path"] if self.updates.review else None
        result = self.updates.apply(token, ids, isolate, self.load_config, self.require_sim_closed)
        self.workspace.record(path, "Update Cleaner completed", f"{sim.human_size(result['freed'])} cleared" + (" · Community add-ons isolated" if isolate else ""))
        return result

    def community_preview(self, path):
        return self.updates.preview_restore(path, self.load_config(path))

    def community_restore(self, token):
        path = self.updates.restore_review["path"] if self.updates.restore_review else None
        result = self.updates.restore(token, self.load_config, self.require_sim_closed)
        self.workspace.record(path, "Community restored", "Community-old was renamed back to Community.")
        return result

    def nvidia_scan(self, path):
        config = self.load_config(path)
        return self.nvidia.scan(sim.detect_simulator_version(path, config), sim.backup_dir(path))

    def nvidia_preview(self, path, values=None, restore=False):
        if type(restore) is not bool:
            raise ValueError("Choose NVIDIA settings from the controls shown.")
        config = self.load_config(path)
        return self.nvidia.preview(sim.detect_simulator_version(path, config), sim.backup_dir(path), values or {}, restore)

    def nvidia_apply(self, token):
        self.require_sim_closed()
        result = self.nvidia.apply(token)
        self.workspace.record(None, "NVIDIA settings restored" if result["restored"] else "NVIDIA settings applied", f"{result['changed']} settings · {result['profile']}")
        return result


def serve():
    """Serve one private JSON-lines channel to the Electron main process."""
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    engine = TrimlineEngine()
    atexit.register(engine.capture_cancel)
    names = ("scan", "inspect", "check_hardware", "preview", "apply", "undo", "system_advice", "advice_review",
             "backup_history", "backup_preview", "backup_restore",
             "profiles", "profile_save", "profile_import", "profile_export", "profile_preview", "profile_delete",
             "flight_tests", "flight_save", "flight_compare", "flight_preview", "flight_delete",
             "cache_scan", "cache_suggest", "clear", "update_scan", "update_apply", "community_preview", "community_restore",
             "nvidia_scan", "nvidia_preview", "nvidia_apply", "preferences", "save_preferences", "dashboard", "tool_health", "crash_check", "crash_report", "support_report", "select_settings",
             "flight_report", "trial_status", "trial_start", "trial_finish", "trial_end",
             "capture_start", "capture_status", "capture_cancel", "flight_details", "flight_single_report",
             "simulator_library", "library_add", "library_update", "library_remove", "simulator_folder",
             "preflight", "preflight_save", "preflight_task", "preflight_finish", "finish_setup", "session_history", "session_report",
             "display_controls", "display_preview",
             "advanced_controls", "advanced_preview", "ai_settings", "ai_settings_save", "ai_key_remove", "app_update_status", "app_update_check", "app_update_plan", "app_update_download", "app_update_download_state", "app_update_install", "finish_tour",
             "drafts", "draft_save", "draft_resume", "draft_clear",
             "game_library", "game_discover", "game_steam_folder", "game_add", "game_update", "game_remove", "game_target",
             "game_benchmarks", "game_capture_start", "game_benchmark_save", "game_compare", "game_report", "game_bottleneck",
             "game_nvidia_scan", "game_nvidia_preview", "game_nvidia_apply", "game_readiness", "game_workflow",
             "game_profiles", "game_profile_save", "game_profile_delete", "game_profile_preview", "game_profile_apply")
    commands = {name: getattr(engine, name) for name in names}
    for line in sys.stdin:
        request_id = None
        try:
            if len(line) > 32768:
                raise ValueError("The request is too large.")
            request = json.loads(line)
            request_id = request["id"]
            result = commands[request["action"]](**request.get("params", {}))
            response = {"id": request_id, "result": result}
        except (OSError, ValueError, KeyError, TypeError) as error:
            response = {"id": request_id, "error": str(error)}
        except Exception as error:
            print(f"Trimline request failed: {type(error).__name__}", file=sys.stderr)
            response = {"id": request_id, "error": "Trimline Engine could not complete the operation."}
        print(json.dumps(response, ensure_ascii=True), flush=True)


if __name__ == "__main__":
    serve()
