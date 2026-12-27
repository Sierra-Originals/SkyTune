"""Local storage and comparisons for saved SkyTune flight tests."""

from datetime import datetime, timezone
import json
from pathlib import Path
import re
from uuid import uuid4

import msfs_tweaker as sim
from trimline_tuning import sample_readout
from trimline_bottleneck import clean_timings


READOUT_METRICS = (("fps", "FPS", ""), ("main_ms", "Main-thread time", " ms"), ("gpu_ms", "GPU time", " ms"))
CAPTURE_METRICS = (("present_fps", "Average present FPS", " FPS"), ("low_1_fps", "1% low FPS", " FPS"),
                   ("p99_ms", "99th percentile frame time", " ms"))
LIMIT_LABELS = {"CPU": "Main thread (CPU)", "GPU": "Graphics queue (GPU)", "Mixed": "Main thread and graphics queue"}
MAX_TESTS = 200


def compare_readouts(first, second):
    rows = []
    for key, label, suffix in READOUT_METRICS:
        if key in first and key in second:
            before, after = first[key], second[key]
            change = round(after - before, 2)
            rows.append({"label": label, "before": f"{before:g}{suffix}", "after": f"{after:g}{suffix}",
                         "change": f"{change:+g}{suffix}" if change else f"0{suffix}"})
    return rows


def readout_values(data):
    result = {}
    for key, _, _ in READOUT_METRICS:
        value = data.get(key)
        if type(value) in (int, float) and 0 < value <= (500 if key == "fps" else 999):
            result[key] = value
    if data.get("limited") in ("CPU", "GPU"):
        result["limited"] = data["limited"]
    if (type(data.get("frames")) is int and data["frames"] >= 100 and data.get("duration") in (30, 60, 90)
            and all(type(data.get(key)) in (int, float) and 0 < data[key] <= 60_000 for key, _, _ in CAPTURE_METRICS)):
        result.update({key: data[key] for key in ("frames", "duration", *(key for key, _, _ in CAPTURE_METRICS))})
        timing = clean_timings(data.get('timing'), data['frames'])
        if timing:
            result['timing'] = timing
        timeline = data.get("timeline")
        counts_valid = all(type(data.get(key)) is int and 0 <= data[key] <= data["frames"]
                           for key in ("slow_frames", "over_33"))
        times_valid = (type(data.get("peak_ms")) in (int, float) and 0 < data["peak_ms"] <= 60_000
                       and type(data.get("span_seconds")) in (int, float)
                       and data["duration"] * .8 <= data["span_seconds"] <= data["duration"] + 2)
        timeline_valid = (isinstance(timeline, list) and len(timeline) == data["duration"]
                          and any(point is not None for point in timeline)
                          and all(point is None or (isinstance(point, list) and len(point) == 2
                                  and all(type(value) in (int, float) and 0 < value <= 60_000 for value in point)
                                  and point[0] <= point[1]) for point in timeline))
        if counts_valid and times_valid and timeline_valid:
            result.update({key: data[key] for key in ("slow_frames", "over_33", "peak_ms", "span_seconds", "timeline")})
    return result


def summary(run):
    return {key: run[key] for key in ("id", "name", "aircraft", "scenario", "notes", "created", "metrics", "edition", "source")}


def clean_field(value, limit):
    if not isinstance(value, str):
        raise ValueError("Enter text for the flight test details.")
    return re.sub(r"[\x00-\x1f\x7f]+", " ", value).strip()[:limit]


class FlightTests:
    def __init__(self):
        self.directory = Path(sim.skytune_data_dir()) / "flight-tests"

    def path(self, run_id):
        if not isinstance(run_id, str) or not re.fullmatch(r"[a-f0-9]{32}", run_id):
            raise ValueError("Choose a saved flight test.")
        path = self.directory / (run_id + ".json")
        if path.is_symlink():
            raise ValueError("Choose a saved flight test.")
        return path

    def load(self, run_id):
        path = self.path(run_id)
        if not path.is_file() or path.stat().st_size > 16384:
            raise ValueError("That flight test is missing or unreadable.")
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("format") != 1 or data.get("edition") not in ("2020", "2024", "unknown"):
            raise ValueError("That flight test is unreadable.")
        name = clean_field(data.get("name"), 56)
        metrics = data.get("metrics")
        if not name or not isinstance(metrics, dict) or not readout_values(metrics):
            raise ValueError("That flight test is unreadable.")
        timestamp = datetime.fromisoformat(data.get("created", ""))
        if timestamp.tzinfo is None:
            raise ValueError("That flight test has an invalid date.")
        values, _ = sim.clean_profile_values(data.get("settings"))
        source = data.get("source", "")
        if not isinstance(source, str) or (source and not re.fullmatch(r"[a-f0-9]{24}", source)):
            raise ValueError("That flight test has invalid simulator metadata.")
        return {"id": run_id, "name": name, "edition": data["edition"], "created": timestamp.isoformat(), "source": source,
                "aircraft": clean_field(data.get("aircraft", ""), 48), "scenario": clean_field(data.get("scenario", ""), 80),
                "notes": clean_field(data.get("notes", ""), 200), "metrics": readout_values(metrics), "settings": values}

    def list(self, edition=None):
        runs = []
        for path in self.directory.glob("*.json"):
            try:
                run = self.load(path.stem)
            except (OSError, ValueError, TypeError, RecursionError):
                continue
            if edition is None or run["edition"] == edition:
                runs.append(summary(run))
        return sorted(runs, key=lambda run: (run["created"], run["id"]), reverse=True)

    def save(self, edition, settings, name, aircraft, scenario, notes, readout, source="", run_id=None, captured=None):
        name = clean_field(name, 56)
        if not name:
            raise ValueError("Give this test a name.")
        metrics = readout_values(captured) if captured is not None else readout_values(
            sample_readout(clean_field(readout, 500), require_metric=True))
        if not any(key in metrics for key, _, _ in (*READOUT_METRICS, *CAPTURE_METRICS)):
            raise ValueError("Include FPS, main-thread time or GPU time in the sample.")
        self.directory.mkdir(parents=True, exist_ok=True)
        if sum(1 for _ in self.directory.glob("*.json")) >= MAX_TESTS:
            raise ValueError(f"You have {MAX_TESTS} saved tests. Delete one before saving another.")
        run_id = run_id or uuid4().hex
        if not isinstance(source, str) or (source and not re.fullmatch(r"[a-f0-9]{24}", source)):
            raise ValueError("The flight test has invalid simulator metadata.")
        run = {"format": 1, "edition": edition, "source": source, "name": name, "aircraft": clean_field(aircraft, 48),
               "scenario": clean_field(scenario, 80), "notes": clean_field(notes, 200), "metrics": metrics,
               "settings": settings, "created": datetime.now(timezone.utc).isoformat()}
        destination = self.path(run_id)
        if destination.exists():
            raise ValueError("That flight test already exists. Choose it from the saved tests.")
        staged = destination.with_name(destination.name + "." + uuid4().hex + ".tmp")
        try:
            with staged.open("x", encoding="utf-8") as stream:
                json.dump(run, stream, ensure_ascii=False, indent=2)
            staged.replace(destination)
        finally:
            staged.unlink(missing_ok=True)
        return summary({"id": run_id, **run})

    def remove(self, run_id):
        self.load(run_id)
        self.path(run_id).unlink()


def assess_comparison(first, second):
    """Describe observations without treating one sample as a controlled benchmark."""
    warnings = []
    normalize = lambda text: " ".join(text.casefold().split())
    for key, label in (("aircraft", "aircraft"), ("scenario", "flight conditions")):
        if not first[key] or not second[key]:
            warnings.append(f"The {label} were not recorded in both samples.")
        elif normalize(first[key]) != normalize(second[key]):
            warnings.append(f"The recorded {label} differ.")
    if first.get("source") and second.get("source") and first["source"] != second["source"]:
        warnings.append("The samples came from different simulator settings locations.")
    first_duration, second_duration = (run["metrics"].get("duration") for run in (first, second))
    if bool(first_duration) != bool(second_duration):
        warnings.append("SkyTune Capture and DevMode use different FPS measures. Record both runs with the same method.")
    elif first_duration and first_duration != second_duration:
        warnings.append("The recording lengths differ. Use the same duration for both flights.")
    for key in ("Video/FrameGeneration", "Video/DLSSG", "Video/NBFramesToGenerate"):
        if key in first["settings"] and key in second["settings"] and first["settings"][key] != second["settings"][key]:
            warnings.append("Frame-generation choices changed. Compare the same base or displayed FPS measure in both samples.")
            break
    metrics, bars, movements = [], [], []
    for key, label, suffix in (*READOUT_METRICS, *CAPTURE_METRICS):
        if key not in first["metrics"] or key not in second["metrics"]:
            continue
        before, after = first["metrics"][key], second["metrics"][key]
        delta = after - before
        percent = delta / before * 100
        is_rate = key in ("fps", "present_fps", "low_1_fps")
        improvement = percent if is_rate else -percent
        trend = "close" if abs(improvement) < 3 else "better" if improvement > 0 else "worse"
        movements.append(trend)
        metrics.append({"label": label, "before": f"{before:g}{suffix}", "after": f"{after:g}{suffix}",
                        "change": f"{delta:+g}{suffix}" if delta else f"0{suffix}",
                        "percent": f"{percent:+.1f}%" if delta else "0%", "trend": trend})
        bars.append({"label": label, "before": before, "after": after, "unit": suffix.strip(),
                     "direction": "Higher is better" if is_rate else "Lower is better", "trend": trend})
    if not metrics:
        title, status = "Add a shared performance metric", "incomplete"
    elif warnings:
        title, status = "Check the comparison conditions", "caution"
    elif "better" in movements and "worse" in movements:
        title, status = "The recorded results are mixed", "mixed"
    elif "better" in movements:
        title, status = "The after sample has better readings", "better"
    elif "worse" in movements:
        title, status = "The after sample has worse readings", "worse"
    else:
        title, status = "The recorded samples are close", "close"
    notes = ["This compares the samples you recorded. It cannot prove which setting caused a change.",
             "Repeat the same aircraft, view, location, weather, traffic and FPS measure. Small differences can be sample variation."]
    if first_duration and second_duration:
        notes.append("SkyTune Capture measures app presents. The 1% low uses the mean of the slowest 1% of frame intervals.")
    return {"title": title, "status": status, "warnings": warnings, "notes": notes, "metrics": metrics, "bars": bars}


def performance_report(run):
    lines = [f"SkyTune {sim.VERSION} · Flight test", "", run["name"],
             f"Recorded: {run['created']}", f"Aircraft: {run['aircraft'] or 'Not recorded'}",
             f"Conditions: {run['scenario'] or 'Not recorded'}", ""]
    metrics = run["metrics"]
    if metrics.get("duration"):
        lines.append(f"SkyTune Capture · {metrics['duration']} seconds · {metrics['frames']} frame intervals")
    for key, label, unit in (*READOUT_METRICS, *CAPTURE_METRICS):
        if key in metrics:
            lines.append(f"{label}: {metrics[key]:g}{unit}")
    if "timeline" in metrics:
        lines.extend([f"Frames over 50 ms: {metrics['slow_frames']} ({metrics['slow_frames'] / metrics['frames'] * 100:.2f}%)",
                      f"Frames over 33.3 ms: {metrics['over_33']}", f"Longest interval: {metrics['peak_ms']:g} ms",
                      "", "Frame-time buckets (end seconds, mean ms, peak ms)"])
        for index, point in enumerate(metrics["timeline"], 1):
            end = index * metrics["span_seconds"] / len(metrics["timeline"])
            values = f"{point[0]:g}, {point[1]:g}" if point else "No intervals"
            lines.append(f"{end:.2f}, {values}")
    lines.extend(["", "SkyTune Capture measures intervals between app presents. DevMode readings use their own measure.",
                  "1% low uses the mean of the slowest 1% of frame intervals.",
                  "Repeat the same aircraft, location, weather, traffic, view and recording length.",
                  "Includes flight labels. File paths, API keys and flight notes are excluded."])
    return "\n".join(lines) + "\n"
