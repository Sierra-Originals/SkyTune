"""Timed, local SkyTune Capture recordings for the selected simulator or game."""
import csv
import hashlib
import math
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time
from uuid import uuid4

import msfs_tweaker as sim
from trimline_capture_access import ElevatedRecorder
from trimline_games import process_name
from trimline_bottleneck import summarize_timings

VERSION = "1.1.1"
SHA256 = "6601bca3ba921c44dd0fd3b6c2b54d9247b3db7eb49f6e70fdbd1d919aa58f0a"
HOOK_SHA256 = "fe8c6f2a90f244011e71c235d8c00897210af34df2e90ddcc78727c67890e856"
PROCESSES = {"2020": "FlightSimulator.exe", "2024": "FlightSimulator2024.exe"}
DURATIONS = (30, 60, 90)
DELAY = 8
MAX_CSV = 32 * 1024 * 1024
UTF16_BOMS = (b"\xff\xfe", b"\xfe\xff")


def bundled_executable():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent.parent / "capture" / "SkyTunePresentMon.exe"
    return Path(__file__).with_name("vendor") / "skytune-capture" / "SkyTunePresentMon.exe"


def bundled_hook():
    return bundled_executable().with_name("SkyTuneHook.dll")


def _verified(path, expected):
    try:
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest() == expected
    except OSError:
        return False


def frame_summary(file, process, seconds, process_id=None):
    if not file.is_file() or not 0 < file.stat().st_size <= MAX_CSV:
        raise ValueError("SkyTune Capture did not return usable frame data. Load into gameplay and keep the selected game in view during recording.")
    chains = {}
    hook_capture = False
    with file.open("rb") as stream:
        encoding = "utf-16" if stream.read(2) in UTF16_BOMS else "utf-8-sig"
    with file.open(encoding=encoding, errors="replace", newline="") as stream:
        rows = csv.DictReader(stream)
        required = {"Application", "ProcessID", "SwapChainAddress", "MsBetweenPresents"}
        if not required.issubset(rows.fieldnames or ()):
            raise ValueError("SkyTune Capture did not return the expected frame data.")
        hook_capture = "CaptureMethod" in (rows.fieldnames or ())
        for row in rows:
            if (row["Application"] or "").casefold() != process.casefold():
                continue
            if process_id is not None and row['ProcessID'] != str(process_id):
                continue
            try:
                frame_ms = float(row["MsBetweenPresents"])
            except (TypeError, ValueError):
                continue
            if math.isfinite(frame_ms) and 0 < frame_ms <= 60_000:
                timings = []
                for key in ('MsCPUBusy', 'MsGPUBusy', 'MsCPUWait'):
                    try:
                        timings.append(float(row.get(key, '')))
                    except (TypeError, ValueError):
                        timings.append(None)
                chains.setdefault((row["ProcessID"], row["SwapChainAddress"]), []).append((frame_ms, *timings))
    if len({pid for pid, _ in chains}) > 1:
        raise ValueError("More than one copy of this game was captured. Close the extra copy and record again.")
    primary = max(chains.values(), key=len, default=[])
    frames = [row[0] for row in primary]
    span = sum(frames) / 1000
    if len(frames) < 100 or not seconds * .8 <= span <= seconds + 2:
        raise ValueError("The capture was incomplete. Stay in the same active scene until the timer finishes.")
    ordered = sorted(frames)
    slow = ordered[-math.ceil(len(ordered) / 100):]
    buckets = [[] for _ in range(seconds)]
    elapsed = 0
    for frame in frames:
        elapsed += frame / 1000
        index = min(seconds - 1, int(elapsed / span * seconds))
        buckets[index].append(frame)
    timeline = [[round(statistics.mean(bucket), 2), round(max(bucket), 2)] if bucket else None
                for bucket in buckets]
    result = {"present_fps": round(len(frames) / span, 2),
            "low_1_fps": round(1000 / statistics.mean(slow), 2),
            "p99_ms": round(ordered[math.ceil(len(ordered) * .99) - 1], 2),
            "frames": len(frames), "duration": seconds,
            "slow_frames": sum(frame > 50 for frame in frames),
            "over_33": sum(frame > 33.3 for frame in frames),
            "peak_ms": round(max(frames), 2), "span_seconds": round(span, 3), "timeline": timeline}
    timing = summarize_timings(primary, seconds, cpu_only=hook_capture)
    if timing:
        result['timing'] = timing
    return result


class PresentMon:
    def __init__(self):
        self.binary = bundled_executable()
        self.job = None
        self.result = None
        self.permission_needed = False

    def installation_health(self):
        """Inspect bundled files without injecting or requesting elevation."""
        hook = self.binary.with_name("SkyTuneHook.dll")
        if not self.binary.is_file() or not hook.is_file():
            return {"state": "attention", "status": "Recorder missing", "note": "Run SkyTune Setup again to restore SkyTune Capture."}
        if not _verified(self.binary, SHA256) or not _verified(hook, HOOK_SHA256):
            return {"state": "attention", "status": "Verification failed", "note": "Run SkyTune Setup again to replace the recorder. It will not be started."}
        helper = self.binary.with_name("SkyTuneCapture.exe").is_file()
        return {"state": "ready" if helper else "attention", "status": "Recorder verified" if helper else "Permission helper missing",
                "note": f"SkyTune Capture {VERSION} passed its SHA-256 check. " +
                ("Recording permission is checked when a capture starts." if helper else "Normal recording is available. Run SkyTune Setup to restore the Windows permission helper.")}

    def start(self, edition, source, settings, seconds, elevated=False):
        if edition not in PROCESSES:
            raise ValueError("Choose MSFS 2020 or 2024 and a recording length.")
        return self.start_process(PROCESSES[edition], source, settings, seconds, elevated, edition)

    def start_process(self, process, source, settings, seconds, elevated=False, edition=None, process_id=None):
        process_name(process)
        if self.job:
            raise ValueError("Finish or cancel the current recording first.")
        if type(elevated) is not bool or type(seconds) is not int or seconds not in DURATIONS:
            raise ValueError("Choose a recording length of 30, 60 or 90 seconds.")
        if process_id is not None and (type(process_id) is not int or not 1 <= process_id <= 0xFFFFFFFF):
            raise ValueError('Choose a running game before recording.')
        hook = self.binary.with_name("SkyTuneHook.dll")
        if sys.platform != "win32" or not self.binary.is_file() or not hook.is_file():
            raise ValueError("SkyTune Capture is missing. Run SkyTune Setup to restore it.")
        if not _verified(self.binary, SHA256) or not _verified(hook, HOOK_SHA256):
            raise ValueError("SkyTune Capture could not be verified. Run SkyTune Setup to restore it.")
        token = uuid4().hex
        root = Path(sim.skytune_data_dir()) / "performance"
        root.mkdir(parents=True, exist_ok=True)
        temporary = tempfile.TemporaryDirectory(prefix="capture-", dir=root, ignore_cleanup_errors=True)
        folder = Path(temporary.name)
        target = ["--process-id", str(process_id)] if process_id else ["--process", process]
        args = [str(self.binary), "--folder", str(folder), "--delay", str(DELAY), "--seconds", str(seconds), *target]
        try:
            if elevated:
                helper = self.binary.with_name("SkyTuneCapture.exe")
                if not helper.is_file():
                    raise ValueError("Recording support is missing. Run SkyTune Setup to repair it.")
                child = (ElevatedRecorder(helper, folder, edition, seconds) if edition else
                         ElevatedRecorder(helper, folder, None, seconds, process=process, process_id=process_id))
            else:
                with (folder / "capture.log").open("wb") as errors:
                    child = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=errors, stderr=errors,
                                             cwd=self.binary.parent, creationflags=subprocess.CREATE_NO_WINDOW)
        except (OSError, ValueError):
            temporary.cleanup()
            raise
        self.result = None
        self.job = {"child": child, "temporary": temporary, "folder": folder, "started": time.monotonic(),
                    "process": process, "seconds": seconds, "token": token,
                    "source": source, "settings": settings}
        self.job["elevated"] = elevated
        self.job['process_id'] = process_id
        self.permission_needed = False
        return self.status()

    def status(self):
        if not self.job:
            if self.result:
                return self.public_result()
            return {"state": "permission_required" if self.permission_needed else "idle", "installed": self.binary.is_file()}
        job = self.job
        elapsed = time.monotonic() - job["started"]
        code = job["child"].poll()
        if code is None:
            if elapsed > job["seconds"] + DELAY + 15:
                self.cancel()
                raise ValueError("SkyTune Capture did not finish. Try recording again.")
            return {"state": "recording", "elapsed": elapsed, "duration": job["seconds"], "delay": DELAY}
        self.job = None
        try:
            if job.get("discard"):
                return {"state": "idle", "installed": self.binary.is_file()}
            if code == 10 and job.get("elevated"):
                raise ValueError("The recording helper could not verify its files. Run SkyTune Setup to repair recording support.")
            with (job["folder"] / "capture.log").open("rb") as stream:
                raw = stream.read(8192)
            encoding = "utf-16" if raw.startswith(UTF16_BOMS) else "utf-8-sig"
            diagnostic = raw.decode(encoding, errors="replace").casefold()
            if code == 5 or "access is denied" in diagnostic or "access denied" in diagnostic or "0x80070005" in diagnostic:
                self.permission_needed = True
                return {"state": "permission_required", "installed": True}
            if code == 2:
                return {"state": "idle", "installed": self.binary.is_file()}
            if code != 0:
                raise ValueError("SkyTune Capture could not finish the recording. Check that the selected game is running and try again.")
            metrics = frame_summary(job["folder"] / "frames.csv", job["process"], job["seconds"], job.get('process_id'))
            self.result = {key: job[key] for key in ("token", "source", "settings")}
            self.result["metrics"] = metrics
            return self.public_result()
        finally:
            job["temporary"].cleanup()

    def public_result(self):
        return {"state": "ready", "token": self.result["token"], "metrics": self.result["metrics"]}

    def take(self, token, source, settings):
        result = self.result
        if not result or token != result["token"] or source != result["source"]:
            raise ValueError("Record a performance sample for this simulator first.")
        if settings != result["settings"]:
            raise ValueError("Graphics settings changed during or after recording. Record again with the current settings.")
        return result["metrics"]

    def cancel(self):
        job = self.job
        self.result = None
        if not job:
            return {"state": "idle", "installed": self.binary.is_file()}
        child = job["child"]
        if job.get("elevated") and child.poll() is None:
            job["discard"] = True
            child.kill()
            try:
                child.wait(timeout=8)
            except subprocess.TimeoutExpired:
                return self.status()
        self.job = None
        try:
            if child.poll() is None:
                try:
                    (job["folder"] / "cancel").touch()
                    child.wait(timeout=3)
                except (OSError, subprocess.TimeoutExpired):
                    child.kill()
                    child.wait(timeout=3)
        finally:
            job["temporary"].cleanup()
        return {"state": "idle", "installed": self.binary.is_file()}
