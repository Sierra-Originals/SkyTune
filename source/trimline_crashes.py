"""Crash Check: explains MSFS crashes from records Windows and the simulator already keep. Read-only."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
import os
import re
import subprocess
import xml.etree.ElementTree as ET

import msfs_tweaker as sim

DAY_CHOICES = (7, 30, 90)
SIM_FILES = {"flightsimulator2024.exe": "2024", "flightsimulator.exe": "2020"}
MAX_REPORT = 4 * 1024 * 1024
SAME_CRASH = timedelta(minutes=2)

GRAPHICS_FILES = re.compile(r"^(nvwgf2um|nvoglv|nvlddmkm|nvgpucomp|nvcuda|amdxc|amdxx|atidx|atiumd|amdkmdag|igd|igc|intelocl|dxgi|d3d1[12]|dxcore)", re.I)
# Programs that load a file of their own into the simulator.
INSIDE_SIM = (
    (r"^(nvngx_dlss|_nvngx|sl\.)", "NVIDIA DLSS or frame generation"), (r"^amd_fidelityfx|^ffx_", "AMD FSR"),
    (r"^libxess", "Intel XeSS"), (r"^reshade", "ReShade"), (r"^optiscaler", "OptiScaler"), (r"^rtsshooks", "RivaTuner Statistics Server"),
    (r"^gameoverlayrenderer", "Steam overlay"), (r"^discordhook", "Discord overlay"), (r"^graphics-hook", "OBS game capture"),
    (r"^(nvspcap|nvcamera)", "NVIDIA overlay"), (r"^skytunehook", "SkyTune Capture"),
)
# Names Windows also uses: next to the simulator they normally belong to a graphics mod.
LOADER_FILES = {"dxgi.dll", "d3d11.dll", "d3d12.dll", "winmm.dll", "version.dll", "dinput8.dll", "dbghelp.dll", "winhttp.dll", "wininet.dll"}
WINDOWS_FILES = {"ntdll.dll", "kernelbase.dll", "kernel32.dll", "ucrtbase.dll", "vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll", "combase.dll", "win32u.dll", "user32.dll"}
GRAPHICS_CODES = {"887a0005", "887a0006", "887a0007", "887a0020"}
MEMORY_CODES = {"c0000017", "c000012d", "c000009a"}
GRAPHICS_STOPS = {0x116, 0x117, 0x119, 0x141}
CODE_MEANINGS = {
    "c0000005": "the program used memory it had no access to", "80000003": "the program stopped itself after an internal check failed",
    "c0000409": "Windows stopped the program to protect it from damaged memory", "c0000374": "the program's memory was damaged",
    "80000001": "the program reached a protected part of memory", "c0000006": "Windows could not read a file from the drive",
    "c00000fd": "the program ran out of stack space", "c0000017": "not enough memory was available", "c000012d": "Windows reached its memory limit",
    "887a0005": "the graphics card was no longer available", "887a0006": "the graphics card stopped responding",
}

DRIVER_STEPS = [
    {"text": "Set the graphics card back to its normal speed and voltage if you use an overclock or undervolt."},
    {"text": "Install the latest graphics driver from your card's maker. If this began after a driver update, try the previous version."},
    {"text": "Clear old shader caches so the driver can rebuild them.", "page": "cleaner", "label": "Open AI Cleaner"},
]
ADDON_STEPS = [
    {"text": "Fly once without your Community add-ons. If the crash stops, bring them back in halves to find the one responsible.", "page": "updates", "label": "Open Update Cleaner"},
    {"text": "Repeat the same flight with a default aircraft and a different airport, changing one thing at a time."},
    {"text": "Check the simulator's files with Steam's Verify option or the Xbox app's Verify and repair."},
]
CAUSES = {
    "memory": ("Windows ran out of memory", [
        {"text": "Close other large programs before you fly, starting with the one named here."},
        {"text": "Let Windows manage the page file size, and keep plenty of space free on that drive."},
        {"text": "Lower texture quality or terrain detail.", "page": "optimiser", "label": "Open Optimiser"}]),
    "driver": ("The graphics driver had a problem", DRIVER_STEPS),
    "vram": ("Graphics memory was over its limit", [
        {"text": "Lower texture quality first, then use a faster DLSS or FSR mode.", "page": "optimiser", "label": "Open Optimiser"},
        {"text": "Close other programs that use the graphics card, such as browsers with video."}]),
    "drive": ("Windows could not read a file from the drive", [
        {"text": "Check the drive that holds the simulator for errors in Windows, and its cable if it is external."},
        {"text": "Check the simulator's files with Steam's Verify option or the Xbox app's Verify and repair."}]),
    "inside": ("Another program's file was involved", [
        {"text": "Update that program, or turn it off and repeat the same flight."},
        {"text": "If the crash stops, leave it off and report the problem to its maker."}]),
    "repeat": ("The same crash keeps coming back", ADDON_STEPS),
    "hang": ("The sim stopped responding", [
        {"text": "Give long loading screens more time. Windows also records this when a busy sim is closed early."},
        *ADDON_STEPS[:1]]),
    "closing": ("The sim crashed while closing", [
        {"text": "Your flight was already over, so this one is usually harmless."},
        {"text": "If it happens every time, close add-on programs before the sim, then test without Community add-ons.", "page": "updates", "label": "Open Update Cleaner"}]),
    "unclear": ("The records do not show a clear cause", ADDON_STEPS),
}


class CrashCheckError(ValueError):
    pass


def moment(text):
    """Windows writes seven decimals, which Python's parser does not accept on every version."""
    match = re.match(r"(\d{4}-\d\d-\d\d)[T ](\d\d:\d\d:\d\d)", text or "")
    return datetime.fromisoformat(f"{match[1]}T{match[2]}+00:00") if match else None


def query_log(channel, condition, limit=400):
    """Read matching records with Windows' own event tool. Nothing is written or cleared."""
    tool = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "wevtutil.exe"
    try:
        result = subprocess.run([str(tool), "qe", channel, f"/q:{condition}", "/f:xml", "/rd:true", f"/c:{limit}", "/uni:true"],
                                capture_output=True, timeout=25, stdin=subprocess.DEVNULL,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired) as error:
        raise CrashCheckError("Windows' event log did not answer. Try again.") from error
    if result.returncode:
        raise CrashCheckError("Windows would not open its event log.")
    return result.stdout.decode("utf-16", "replace")


def parse_events(text):
    """Turn exported records into plain rows, skipping any that are damaged."""
    rows = []
    for block in re.findall(r"<Event\b.*?</Event>", text, re.S):
        try:
            root = ET.fromstring(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", block))
        except ET.ParseError:
            continue
        for node in root.iter():
            node.tag = node.tag.rsplit("}", 1)[-1]
        system = root.find("System")
        created = system.find("TimeCreated") if system is not None else None
        when = moment(created.get("SystemTime")) if created is not None else None
        if when is None:
            continue
        data = root.findall("EventData/Data")
        rows.append({"when": when, "source": system.find("Provider").get("Name", ""), "id": int(system.findtext("EventID", "0")),
                     "values": [(item.text or "").strip() for item in data],
                     "named": {item.get("Name"): (item.text or "").strip() for item in data if item.get("Name")}, "xml": root})
    return rows


def field(row, name, position):
    """Windows 11 names each value; Windows 10 only gives their order."""
    if name in row["named"]:
        return row["named"][name]
    return row["values"][position] if position < len(row["values"]) else ""


def windows_crash(row):
    hang = row["source"] == "Application Hang"
    program = field(row, "AppName", 0)
    edition = SIM_FILES.get(program.casefold())
    if not edition:
        return None
    crash = {"when": row["when"], "edition": edition, "version": field(row, "AppVersion", 1), "hang": hang,
             "module": "", "code": "", "offset": "", "beside_sim": False, "report": {}}
    if not hang:
        module = field(row, "ModuleName", 3)
        crash["module"] = "" if module.casefold() == "unknown" else module
        crash["code"] = field(row, "ExceptionCode", 6).casefold().removeprefix("0x")
        crash["offset"] = field(row, "FaultingOffset", 7)
        folder = lambda value: value.replace("/", "\\").rpartition("\\")[0].casefold()
        crash["beside_sim"] = bool(folder(field(row, "ModulePath", 11))) and folder(field(row, "ModulePath", 11)) == folder(field(row, "AppPath", 10))
    return crash


def report_value(text, section, key):
    found = re.search(rf"^\[{re.escape(section)}\]\s*$(.*?)(?=^\[|\Z)", text, re.S | re.M)
    value = re.search(rf"^{re.escape(key)}=(.*)$", found[1], re.M) if found else None
    return value[1].strip().strip('"').strip() if value else ""


def number(text):
    try:
        return float(text)
    except ValueError:
        return 0.0


def sim_activity(states, where, exiting):
    if exiting or "closeprogram" in where.casefold():
        return "closing"
    states = states.upper()
    if "MAINSTATE:BOOT" in states or "PROGRAMINIT" in where.upper():
        return "starting"
    if "GAME_TELEPORT" in states or "TRANSITION" in states or "MAINSTATE:LOADING" in states or "LOAD_GAME" in states:
        return "loading"
    if "GAME_PLAY" in states:
        return "flying"
    return "menus" if "WORLDMAP" in states else ""


def read_sim_report(path, edition):
    """Read one of the simulator's own crash reports. Only named fields are kept."""
    try:
        if path.is_symlink() or path.stat().st_size > MAX_REPORT:
            return None
        text = path.read_text(encoding="utf-8", errors="replace")
        if "CRASH" not in text[:200]:
            return None
        when = moment(report_value(text, "Engine", "TimeUTC")) or datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).replace(microsecond=0)
    except OSError:
        return None
    used, budget = number(report_value(text, "MemoryTrace", "GPUMem")), number(report_value(text, "Renderer", "VideoMemoryBudget"))
    return {"when": when, "edition": edition, "version": report_value(text, "Engine", "BuildVersion"), "hang": False, "module": "",
            "code": "", "offset": "", "beside_sim": False, "report": {
                "activity": sim_activity(report_value(text, "FlightSimulator", "LastStates"), report_value(text, "LastKnownDump", "Where"),
                                         report_value(text, "Engine", "ExitApp") == "true"),
                "minutes": round(number(report_value(text, "Engine", "TimeSpentRunningMs")) / 60000),
                "aircraft": report_value(text, "FlightSimulator", "UserContainerTitle")[:80],
                "vr": report_value(text, "Renderer", "IsVR") == "true" or report_value(text, "Renderer", "VR_State").casefold() == "active",
                "gpu_used": used / 1024 ** 3, "gpu_budget": budget / 1024 ** 3,
                "community": len(re.findall(r'^[^=\n]+=\[.*"Community"\]\s*$', text, re.M))}}


def sim_reports(since):
    rows = []
    for _label, config in sim.candidate_paths():
        folder, edition = Path(config).parent, sim.detect_simulator_version(config)
        try:
            files = [*folder.glob("AsoboReport-Crash*.txt"), *(folder / "AsoboReport-OldCrashes").glob("AsoboReport-Crash*.txt")][:200]
        except OSError:
            continue
        rows.extend(row for file in files if (row := read_sim_report(file, edition)) and row["when"] >= since)
    return rows


def merge(windows, reports):
    """The same crash can be in both places. Keep one entry with the details of both."""
    crashes = sorted(windows, key=lambda row: row["when"])
    for report in sorted(reports, key=lambda row: row["when"]):
        match = min((row for row in crashes if row["edition"] == report["edition"] and not row["report"] and abs(row["when"] - report["when"]) <= SAME_CRASH),
                    key=lambda row: abs(row["when"] - report["when"]), default=None)
        if match:
            match["report"] = report["report"]
        else:
            crashes.append(report)
    return sorted(crashes, key=lambda row: row["when"], reverse=True)


def pc_events(rows):
    """Driver, memory and restart records, with repeats from one incident combined."""
    events = []
    for row in sorted(rows, key=lambda item: item["when"]):
        event = None
        source, identifier = row["source"], row["id"]
        if source == "Display" or source in ("nvlddmkm", "amdkmdag", "amdwddmg") or (source == "Windows Error Reporting" and field(row, "P1", 5) in ("141", "117", "116")):
            event = {"kind": "driver", "title": "Graphics driver problem", "detail": "Windows recorded a problem with the graphics card or its driver."}
        elif source == "Microsoft-Windows-Resource-Exhaustion-Detector":
            name = row["xml"].findtext(".//ProcessInfo/Process_1/Name", "") or ""
            size = number(row["xml"].findtext(".//ProcessInfo/Process_1/CommitCharge", "0")) / 1024 ** 3
            event = {"kind": "memory", "title": "Windows ran low on memory", "program": name[:60], "size": size,
                     "detail": f"{name[:60]} was using the most: {size:.0f} GB." if name and size >= 1 else "Windows did not name the program using the most."}
        elif identifier == 1001:
            code = re.search(r"0x([0-9a-f]+)", " ".join(row["values"]), re.I)
            stop = int(code[1], 16) if code else 0
            event = {"kind": "driver" if stop in GRAPHICS_STOPS else "restart", "title": "Windows crashed and restarted", "weight": 3,
                     "detail": ("The stop code points to the graphics driver" if stop in GRAPHICS_STOPS else "Windows saved a stop code") + (f" (0x{stop:X})." if stop else ".")}
        elif source == "Microsoft-Windows-Kernel-Power":
            event = {"kind": "restart", "title": "The PC restarted without shutting down", "weight": 1,
                     "detail": "This can be a power cut, a held power button or a system crash."}
        elif source == "Microsoft-Windows-WHEA-Logger":
            event = {"kind": "hardware", "title": "Hardware error", "detail": "The processor, memory or another part reported a fault. Return any overclock to normal speeds."}
        if not event:
            continue
        event = {"when": row["when"], "last": row["when"], "count": 1, "weight": 2, **event}
        earlier = next((old for old in reversed(events) if event["when"] - old["last"] <= timedelta(minutes=5) and
                        (old["kind"] == event["kind"] or {old["title"], event["title"]} == {"Windows crashed and restarted", "The PC restarted without shutting down"})), None)
        if not earlier:
            events.append(event)
            continue
        earlier["last"], earlier["count"] = event["when"], earlier["count"] + 1
        if event["weight"] > earlier["weight"] or event.get("size", 0) > earlier.get("size", 0):
            earlier.update({key: event[key] for key in ("kind", "title", "detail", "weight", "program", "size") if key in event})
    return events[::-1]


def inside_name(module):
    return next((name for pattern, name in INSIDE_SIM if re.search(pattern, module, re.I)), "")


def explain(crash, events, same_place):
    """Choose the best-supported cause. Nearby records only show timing, so nothing is called certain."""
    module, code, report = crash["module"], crash["code"], crash["report"]
    lower = module.casefold()
    def near(kind, before, after):
        return next((event for event in events if event["kind"] == kind and
                     event["when"] - timedelta(minutes=after) <= crash["when"] <= event["last"] + timedelta(minutes=before)), None)
    memory, driver = near("memory", 10, 2), near("driver", 3, 2)
    used, budget = report.get("gpu_used", 0), report.get("gpu_budget", 0)
    mod = crash["beside_sim"] and lower in LOADER_FILES
    evidence = []
    if memory or code in MEMORY_CODES:
        cause, confidence = "memory", "Likely"
        if memory:
            evidence.append("Windows warned about low memory at about the same time. " + memory["detail"])
    elif driver:
        cause, confidence = "driver", "Likely"
        evidence.append("Windows recorded a graphics driver problem within a few minutes of this crash.")
    elif code == "c0000006":
        cause, confidence = "drive", "Likely"
    elif report.get("activity") == "closing":
        cause, confidence = "closing", "Likely"
    elif inside_name(module) or mod:
        cause, confidence = "inside", "Possible"
        evidence.append(f"The crash was in {module}, which belongs to {inside_name(module)}." if inside_name(module) else
                        f"The crash was in {module} from the simulator's own folder. Graphics mods often use that name.")
    elif GRAPHICS_FILES.match(lower) or code in GRAPHICS_CODES:
        cause, confidence = "driver", "Possible"
        evidence.append(f"The crash was in {module}, part of the graphics system." if module else "The error code came from the graphics system.")
    elif budget and used > budget * 1.02:
        cause, confidence = "vram", "Possible"
    elif crash["hang"]:
        cause, confidence = "hang", "Possible"
    elif same_place >= 3:
        cause, confidence = "repeat", "Possible"
    else:
        cause, confidence = "unclear", "Unclear"
    if same_place >= 2:
        evidence.append(f"{same_place} crashes in this list failed at exactly the same place, which suggests one shared trigger.")
    if budget and used > budget * 1.02:
        evidence.append(f"The sim was using {used:.1f} GB of graphics memory with {budget:.1f} GB available to it.")
    if code and code in CODE_MEANINGS:
        evidence.append(f"The error code means {CODE_MEANINGS[code]}.")
    if module and cause == "unclear":
        if lower in SIM_FILES:
            evidence.append("The crash was in the simulator itself. An add-on can still have set it off.")
        elif lower in WINDOWS_FILES:
            evidence.append(f"The crash surfaced in {module}, a shared Windows file. The real cause is usually elsewhere.")
        else:
            evidence.append(f"The crash was in {module}.")
    elif not module and code:
        evidence.append("Windows could not say which file the crash was in.")
    title, steps = CAUSES[cause]
    title = "MSFS closed unexpectedly" if cause == "unclear" else title
    return {"cause": cause, "title": title, "confidence": confidence, "evidence": evidence, "steps": steps}


def describe_situation(report):
    parts = {"closing": "While closing", "starting": "While starting", "loading": "While loading", "flying": "In flight", "menus": "In the menus"}
    text = [parts[report["activity"]]] if report.get("activity") in parts else []
    if report.get("minutes"):
        text.append(f"{report['minutes']} min after launch")
    if report.get("aircraft") and report.get("activity") != "starting":
        text.append(report["aircraft"])
    if report.get("vr"):
        text.append("VR")
    if report.get("community"):
        text.append(f"{report['community']} Community add-on{'' if report['community'] == 1 else 's'}")
    return " · ".join(text)


def summary(crashes, days, now, events=()):
    if not crashes:
        return {"state": "ready", "title": f"No MSFS crashes in the last {days} days", "detail": "Neither Windows nor the simulator recorded one.", "steps": []}
    # A crash after the flight matters less, so it only leads when nothing else happened.
    pool = [row for row in crashes if row["cause"] != "closing"] or crashes
    counts = Counter(row["cause"] for row in pool)
    known = [row for row in pool if row["cause"] != "unclear"] or pool
    lead = max(known, key=lambda row: (counts[row["cause"]], row["when"]))
    share = counts[lead["cause"]]
    age = (now - crashes[0]["when"]).days
    recent = "today" if age < 1 else "yesterday" if age == 1 else f"{age} days ago"
    total = f"{len(crashes)} {'crash' if len(crashes) == 1 else 'crashes'} in the last {days} days, most recently {recent}."
    if lead["cause"] == "unclear":
        drivers = sum(event["kind"] == "driver" for event in events)
        memory = next((event for event in events if event["kind"] == "memory"), None)
        warnings = [f"{drivers} graphics driver problem{'' if drivers == 1 else 's'}"] if drivers else []
        if memory:
            warnings.append(f"low memory with {memory['program']} using the most" if memory.get("program") else "low memory")
        if not warnings:
            return {"state": "attention", "title": CAUSES["unclear"][0], "confidence": "Unclear", "steps": lead["steps"],
                    "detail": f"{total} None of the records names a cause, so test one thing at a time."}
        # Not at the same moment as a crash, so these are offered as a place to start and nothing more.
        steps = (DRIVER_STEPS[:2] if drivers else []) + (CAUSES["memory"][1][:1] if memory else []) + lead["steps"][:1]
        if memory and memory.get("program"):
            steps = [{**step, "text": step["text"].replace("the one named here", memory["program"])} for step in steps]
        return {"state": "attention", "title": CAUSES["unclear"][0], "confidence": "Unclear", "steps": steps,
                "detail": f"{total} None names a cause, but Windows also recorded {' and '.join(warnings)} in that time. Start there."}
    # A few explained crashes must not read as the answer to all of them.
    detail = f"{total} This fits {'it' if len(crashes) == 1 else f'{share} of them' if share < len(crashes) else 'all of them'}."
    return {"state": "attention", "title": lead["title"], "detail": detail, "confidence": lead["confidence"], "steps": lead["steps"]}


def crash_check(days=30, now=None):
    if days not in DAY_CHOICES:
        raise ValueError("Choose how far back to look from the list.")
    now = now or datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    age = f"TimeCreated[timediff(@SystemTime) <= {days * 86400000}]"
    names = " or ".join(f"Data='{name}'" for name in ("FlightSimulator2024.exe", "FlightSimulator.exe"))
    notes, windows, events = [], [], []
    try:
        rows = parse_events(query_log("Application", f"*[System[({provider('Application Error')} and EventID=1000) or ({provider('Application Hang')} and EventID=1002)]] and *[System[{age}]] and *[EventData[{names}]]"))
        windows = [crash for row in rows if (crash := windows_crash(row))]
    except CrashCheckError as error:
        notes.append(f"{error} Only the simulator's own crash reports are shown.")
    try:
        rows = parse_events(query_log("System", "*[System[(Provider[@Name='Display'] and EventID=4101) or (Provider[@Name='nvlddmkm'] and (EventID=13 or EventID=14 or EventID=153))"
            " or ((Provider[@Name='amdkmdag'] or Provider[@Name='amdwddmg']) and Level<=2)"
            " or (Provider[@Name='Microsoft-Windows-Resource-Exhaustion-Detector'] and EventID=2004) or (Provider[@Name='Microsoft-Windows-WER-SystemErrorReporting'] and EventID=1001)"
            f" or (Provider[@Name='Microsoft-Windows-Kernel-Power'] and EventID=41) or (Provider[@Name='Microsoft-Windows-WHEA-Logger'] and Level<=2)]] and *[System[{age}]]"))
        rows += parse_events(query_log("Application", f"*[System[{provider('Windows Error Reporting')} and EventID=1001 and {age}]] and *[EventData[Data='LiveKernelEvent']]"))
        events = pc_events(rows)
    except CrashCheckError:
        notes.append("Windows' driver and memory records could not be read, so causes may be missing.")
    crashes = merge(windows, sim_reports(since))
    places = Counter((row["edition"], row["version"], row["module"], row["offset"]) for row in crashes if row["module"] and row["offset"])
    result = [{"when": row["when"].isoformat(), "stamp": row["when"], "edition": f"MSFS {row['edition']}", "version": row["version"], "hang": row["hang"],
               "situation": describe_situation(row["report"]), "module": row["module"], "code": row["code"],
               **explain(row, events, places[(row["edition"], row["version"], row["module"], row["offset"])])} for row in crashes]
    headline = summary([{**row, "when": row["stamp"]} for row in result], days, now, events)
    for row in result:
        del row["stamp"]
    return {"days": days, "checked": now.isoformat(), "headline": headline, "crashes": result, "notes": notes,
            "pc": [{"when": event["when"].isoformat(), "kind": event["kind"], "title": event["title"], "detail": event["detail"], "count": event["count"]} for event in events]}


def provider(name):
    return f"Provider[@Name='{name}']"


def crash_report(result):
    """A plain text copy that leaves out file paths, user and PC names."""
    clock = lambda text: datetime.fromisoformat(text).astimezone().strftime("%d %b %Y %H:%M")
    lines = [f"SkyTune {sim.VERSION} · Crash Check", f"Last {result['days']} days", "", result["headline"]["title"], result["headline"]["detail"], ""]
    lines += [f"{index}. {step['text']}" for index, step in enumerate(result["headline"]["steps"], 1)]
    lines += ["", "MSFS crashes"]
    for row in result["crashes"]:
        lines += ["", f"{clock(row['when'])} · {row['edition']} {row['version']}".rstrip(), f"  {row['title']} ({row['confidence'].lower()})"]
        lines += [f"  {text}" for text in ([row["situation"]] if row["situation"] else []) + row["evidence"]]
        technical = " · ".join(text for text in (row["module"], f"code {row['code']}" if row["code"] else "") if text)
        lines += [f"  Technical: {technical}"] if technical else []
    lines += ["", "Other Windows records"] + [f"{clock(row['when'])} · {row['title']}. {row['detail']}" for row in result["pc"]]
    lines += ["", *result["notes"], "Causes are the best match for the records, not proof. File paths and user names are excluded. Aircraft and program names are included."]
    return "\n".join(lines) + "\n"
