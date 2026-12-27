"""Local desktop preferences, change history and verified undo records."""
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import time
from uuid import uuid4

import msfs_tweaker as sim


def read_json(path, default, limit=262144):
    try:
        file = Path(path)
        if file.is_symlink() or file.stat().st_size > limit:
            return default
        return json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return default


def write_json(path, data):
    file = Path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    temporary = file.with_name(file.name + "." + uuid4().hex + ".tmp")
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=True, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        for attempt in range(5):
            try:
                os.replace(temporary, file)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.02 * (attempt + 1))
    finally:
        temporary.unlink(missing_ok=True)


def config_id(path):
    return sha256(os.fsencode(os.path.normcase(os.path.realpath(path)))).hexdigest()[:24] if path else "shared"


class Workspace:
    def __init__(self):
        self.directory = Path(sim.skytune_data_dir())

    def setup_status(self):
        raw = read_json(self.directory / "welcome.json", {}, 4096)
        return {"completed": isinstance(raw, dict) and raw.get("completed") is True,
                "tour_completed": isinstance(raw, dict) and raw.get("tour_version") == 1,
                "returning": any((self.directory / name).exists() for name in
                                 ("desktop.json", "activity.json", "simulators.json", "flight-tests"))}

    def finish_setup(self, changes=None):
        if changes is not None:
            self.save_preferences(changes)
        tour_completed = self.setup_status()["tour_completed"]
        write_json(self.directory / "welcome.json", {"completed": True, "version": sim.VERSION,
                                                   "tour_version": 1 if tour_completed else 0})
        return self.setup_status()

    def finish_tour(self):
        write_json(self.directory / "welcome.json", {"completed": True, "tour_version": 1, "version": sim.VERSION})
        return self.setup_status()

    def preferences(self):
        raw = read_json(self.directory / "desktop.json", {}, 32768)
        raw = raw if isinstance(raw, dict) else {}
        core = sim.load_prefs()
        path = raw.get("selected_path", "")
        remember = raw.get("remember_simulator", True)
        return {"goal": core["goal"], "traffic": core["traffic"],
                "remember_simulator": remember if type(remember) is bool else True,
                "selected_path": path if isinstance(path, str) and len(path) < 16000 and os.path.isabs(path) and path.lower().endswith(".opt") else ""}

    def save_preferences(self, changes):
        if not isinstance(changes, dict) or set(changes) - {"goal", "traffic", "remember_simulator", "selected_path"}:
            raise ValueError("Choose preferences from the settings shown.")
        current = self.preferences()
        for key, value in changes.items():
            if key == "goal" and value not in sim.GOALS:
                raise ValueError("Choose a tuning goal from the list.")
            if key == "traffic" and value not in sim.TRAFFIC_LEVELS:
                raise ValueError("Choose a traffic preference from the list.")
            if key == "remember_simulator" and type(value) is not bool:
                raise ValueError("Choose whether to remember your simulator.")
            if key == "selected_path" and (not isinstance(value, str) or len(value) >= 16000 or
                    (value and (not os.path.isabs(value) or not value.lower().endswith(".opt")))):
                raise ValueError("Choose an MSFS settings file first.")
            current[key] = value
        if not current["remember_simulator"]:
            current["selected_path"] = ""
        if not sim.save_prefs({key: current[key] for key in ("goal", "traffic")}):
            raise OSError("SkyTune could not save your preferences in AppData. Check that the folder is writable.")
        write_json(self.directory / "desktop.json", {key: current[key] for key in ("remember_simulator", "selected_path")})
        return current

    def history(self, path=None):
        raw = read_json(self.directory / "activity.json", [])
        result = []
        for row in raw if isinstance(raw, list) else []:
            if not isinstance(row, dict) or any(not isinstance(row.get(key), str) for key in ("id", "created", "title", "detail", "config")):
                continue
            try:
                date = datetime.fromisoformat(row["created"])
                if date.tzinfo is None:
                    continue
            except ValueError:
                continue
            if path and row["config"] not in (config_id(path), "shared"):
                continue
            result.append({key: row[key][:300] for key in ("id", "created", "title", "detail", "config")})
        return sorted(result, key=lambda row: (row["created"], row["id"]), reverse=True)[:60]

    def record(self, path, title, detail):
        try:
            row = {"id": uuid4().hex, "created": datetime.now(timezone.utc).isoformat(),
                   "title": title[:100], "detail": detail[:300], "config": config_id(path)}
            write_json(self.directory / "activity.json", [row, *self.history()][:60])
        except OSError:
            pass  # A history failure must not turn a completed operation into an error.

    @staticmethod
    def undo_path(path):
        return Path(sim.backup_dir(path)) / "desktop-undo.json"

    def remember_undo(self, path, record):
        try:
            write_json(self.undo_path(path), {**record, "backup": os.path.basename(record["backup"]), "config": config_id(path)})
        except OSError:
            pass

    def undo_record(self, path, load_config):
        record = read_json(self.undo_path(path), {}, 4096)
        try:
            name = record["backup"]
            if (record["config"] != config_id(path) or not isinstance(name, str) or
                    not re.fullmatch(r"UserCfg_[\w-]+\.opt", name) or record["edition"] not in ("2020", "2024", "unknown")):
                return None
            backup = Path(sim.backup_dir(path)) / name
            if sim._redirected_cache_root(backup):
                return None
            digest = lambda config: sha256(config.text().encode("utf-8", "surrogateescape")).hexdigest()
            if digest(load_config(path)) != record["after"] or digest(load_config(str(backup))) != record["before"]:
                return None
            return {key: record[key] for key in ("before", "after", "edition")} | {"path": path, "backup": str(backup)}
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def forget_undo(self, path):
        try:
            self.undo_path(path).unlink(missing_ok=True)
        except OSError:
            pass
