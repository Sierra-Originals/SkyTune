"""Small, per-application NVIDIA DRS client. No global profile or clock controls.

ABI and public setting IDs: https://github.com/NVIDIA/nvapi (nvapi.h,
nvapi_interface.h and NvApiDriverSettings.h). The driver supplies nvapi64.dll.
"""
import ctypes as c
from contextlib import AbstractContextManager
import os
import datetime
import json
from pathlib import Path
from uuid import uuid4
from trimline_games import process_name

U32 = c.c_uint32
HANDLE = c.c_void_p
TEXT = c.c_uint16 * 2048


class Binary(c.Structure):
    _fields_ = [("length", U32), ("data", c.c_ubyte * 4096)]


class Value(c.Union):
    _pack_ = 4
    _fields_ = [("number", U32), ("binary", Binary), ("text", TEXT), ("wide", c.c_uint64)]


class Setting(c.Structure):
    _pack_ = 4
    _fields_ = [("version", U32), ("name", TEXT), ("id", U32), ("type", U32),
                ("location", U32), ("predefined", U32), ("valid", U32),
                ("default", Value), ("current", Value)]


class Application(c.Structure):
    _fields_ = [("version", U32), ("predefined", U32), ("name", TEXT), ("friendly", TEXT), ("launcher", TEXT)]


class Profile(c.Structure):
    _fields_ = [("version", U32), ("name", TEXT), ("gpu", U32), ("predefined", U32), ("apps", U32), ("settings", U32)]


def structure(kind):
    value = kind()
    value.version = c.sizeof(kind) | (1 << 16)
    return value


def text(value):
    raw = value.encode("utf-16-le")
    if len(raw) >= c.sizeof(TEXT):
        raise ValueError("The NVIDIA profile name is too long.")
    result = TEXT()
    c.memmove(result, raw, len(raw))
    return result


def string(value):
    return bytes(value).decode("utf-16-le").split("\0", 1)[0]


SETTINGS = {
    "power": (0x1057EB71, "Power management", {
        "normal": (0, "Normal / adaptive"), "maximum": (1, "Prefer maximum performance"),
    }),
    "vsync": (0x00A879CF, "Vertical sync", {
        "application": (0x60925292, "Use the simulator setting"),
        "off": (0x08416747, "Off"), "on": (0x47814940, "On"),
    }),
    "fps": (0x10835002, "Driver frame rate limit", {
        **{"off": (0, "Off")},
        **{str(fps): (fps, f"{fps} FPS") for fps in (30, 40, 45, 60, 72, 90, 120, 144, 165, 240)},
    }),
    "background_fps": (0x10835016, "Background frame rate limit", {
        "off": (0, "Off"), **{str(fps): (fps, f"{fps} FPS") for fps in (20, 30, 40, 60, 90)},
    }),
    "texture_quality": (0x00CE2691, "Texture filtering quality", {
        "high_quality": (0xFFFFFFF6, "High quality"), "quality": (0, "Quality"),
        "performance": (10, "Performance"), "high_performance": (20, "High performance"),
    }),
    "trilinear": (0x002ECAF2, "Trilinear optimisation", {"off": (0, "Off"), "on": (1, "On")}),
    "aniso_samples": (0x00E73211, "Anisotropic sample optimisation", {"off": (0, "Off"), "on": (1, "On")}),
    "negative_lod": (0x0019BB68, "Negative LOD bias", {"allow": (0, "Allow"), "clamp": (1, "Clamp")}),
    "refresh_rate": (0x0064B541, "Preferred refresh rate", {
        "application": (0, "Application controlled"), "highest": (1, "Highest available"),
    }),
}
TIPS = {
    "power": "Maximum performance may increase power use and temperature. Compare it in the same flight.",
    "vsync": "Controls synchronisation for this profile. Check it alongside the simulator's own VSync setting.",
    "fps": "A driver cap limits output. Choose Off or enter a custom limit from 1 to 1000 FPS.",
    "background_fps": "Limits the app while it is in the background. Alt-tabbing during a recording can affect the result.",
    "texture_quality": "Quality favours filtering detail. Performance levels permit more filtering shortcuts.",
    "trilinear": "Permits a filtering optimisation that can trade some texture blending quality for performance.",
    "aniso_samples": "Permits fewer anisotropic samples in eligible rendering paths, which can change distant texture detail.",
    "negative_lod": "Clamp can reduce texture shimmering in rendering paths that honour this driver preference.",
    "refresh_rate": "Requests the highest available refresh rate in eligible display modes. The active mode remains controlled by Windows and the simulator.",
}
EXECUTABLES = {"2020": "FlightSimulator.exe", "2024": "FlightSimulator2024.exe"}


def open_session(session, edition, executable=None):
    """Call a session factory with or without an executable argument."""
    if executable is None:
        return session(edition)
    return session(edition, executable)

def label(key, current):
    if current is None:
        return "Unavailable in this driver"
    number = current["value"]
    name = next((title for value, title in SETTINGS[key][2].values() if value == number), None)
    if key == "power" and number in (2, 3, 4, 5):
        name = {2: "Driver controlled", 3: "Consistent performance", 4: "Minimum power", 5: "Optimal power"}[number]
    if key in ("fps", "background_fps") and name is None:
        name = f"{number} FPS" if 0 <= number <= 1023 else None
    name = name or f"Other driver value (0x{number:08X})"
    return name + (" · inherited" if current["location"] != 0 else "")


def choices(key):
    return [{"id": "keep", "label": "Keep current"}, {"id": "inherit", "label": "Use global / driver default"},
            *[{"id": key, "label": title} for key, (_value, title) in SETTINGS[key][2].items()]]


def targets(values, snapshot):
    if not isinstance(values, dict) or set(values) - SETTINGS.keys():
        raise ValueError("Choose NVIDIA settings from the controls shown.")
    result = {}
    for key, choice in values.items():
        if choice == "keep":
            continue
        current = snapshot["settings"].get(key)
        if current is None:
            raise ValueError("This NVIDIA setting is unavailable in the installed driver.")
        if choice == "inherit":
            if current["location"] == 0 and not current["predefined"]:
                result[key] = {"inherit": True}
        elif key == "fps" and isinstance(choice, str) and choice.isascii() and choice.isdecimal() and 1 <= int(choice) <= 1000:
            number = int(choice)
            if number != current["value"] or current["location"] != 0:
                result[key] = {"value": number, "location": 0, "predefined": 0}
        elif choice in SETTINGS[key][2]:
            number = SETTINGS[key][2][choice][0]
            if number != current["value"] or current["location"] != 0:
                result[key] = {"value": number, "location": 0, "predefined": 0}
        else:
            raise ValueError("Choose NVIDIA settings from the controls shown.")
    return result


class NvidiaError(ValueError):
    pass


class DriverSession(AbstractContextManager):
    def __init__(self, edition, executable=None):
        if executable is not None:
            self.exe = process_name(executable)
        elif edition in EXECUTABLES:
            self.exe = EXECUTABLES[edition]
        else:
            raise NvidiaError("Choose a recognised MSFS 2020 or 2024 settings file first.")
        self.handle = HANDLE()
        self.profile = HANDLE()
        self.functions = {}
        self.dll = None

    def call(self, identifier, signature, *args, allow=()):
        if identifier not in self.functions:
            pointer = self.query(identifier)
            if not pointer:
                raise NvidiaError("This NVIDIA driver does not support the required profile controls. Update the NVIDIA driver and try again.")
            self.functions[identifier] = c.CFUNCTYPE(c.c_int, *signature)(pointer)
        status = self.functions[identifier](*args)
        if status != 0 and status not in allow:
            if status == -137:
                raise NvidiaError("The NVIDIA driver requires administrator access for this profile. No driver changes were saved.")
            raise NvidiaError(f"NVIDIA could not complete this profile operation (code {status}). No further changes were saved.")
        return status

    def __enter__(self):
        if os.name != "nt" or c.sizeof(HANDLE) != 8:
            raise NvidiaError("NVIDIA controls require 64-bit Windows and an installed NVIDIA display driver.")
        system = c.create_unicode_buffer(32768)
        kernel = c.WinDLL("kernel32", use_last_error=True)
        if not kernel.GetSystemDirectoryW(system, len(system)):
            raise NvidiaError("Could not locate the Windows system directory.")
        try:
            self.dll = c.CDLL(os.path.join(system.value, "nvapi64.dll"), winmode=0x00000800)
            self.query = self.dll.nvapi_QueryInterface
            self.query.argtypes = [U32]
            self.query.restype = HANDLE
            self.call(0x0150E828, [])
            self.call(0x0694D52E, [c.POINTER(HANDLE)], c.byref(self.handle))
            self.call(0x375DBD6B, [HANDLE], self.handle)
            application = structure(Application)
            code = self.call(0xEEE566B2, [HANDLE, TEXT, c.POINTER(HANDLE), c.POINTER(Application)],
                             self.handle, text(self.exe), c.byref(self.profile), c.byref(application), allow=(-163, -166))
            if code:
                raise NvidiaError(f"The NVIDIA driver has no profile for {self.exe}. Add the game in NVIDIA Control Panel → Manage 3D settings → Program Settings, then refresh here.")
            for identifier in (0x617BFF9F, 0xDA8466A0):
                global_profile = HANDLE()
                self.call(identifier, [HANDLE, c.POINTER(HANDLE)], self.handle, c.byref(global_profile))
                if not self.profile or self.profile.value == global_profile.value:
                    raise NvidiaError("NVIDIA did not return a separate application profile. SkyTune will not edit global driver settings.")
            self.info = structure(Profile)
            self.call(0x61CD6FD6, [HANDLE, HANDLE, c.POINTER(Profile)], self.handle, self.profile, c.byref(self.info))
            version, branch = U32(), c.create_string_buffer(64)
            self.call(0x2926AAAD, [c.POINTER(U32), c.c_char_p], c.byref(version), branch)
            self.driver_version = f"{version.value // 100}.{version.value % 100:02}"
            handles, count = (HANDLE * 64)(), U32()
            self.call(0xE5AC921F, [c.POINTER(HANDLE), c.POINTER(U32)], handles, c.byref(count))
            names = []
            for handle in handles[:min(count.value, 64)]:
                name = c.create_string_buffer(64)
                self.call(0xCEEE8E9F, [HANDLE, c.c_char_p], handle, name)
                names.append(name.value.decode("utf-8", "replace"))
            self.gpu = ", ".join(names)
            return self
        except OSError as error:
            self.__exit__(None, None, None)
            raise NvidiaError("NVIDIA controls are unavailable. Install a current NVIDIA display driver, then refresh.") from error
        except Exception:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *_args):
        if self.handle:
            try:
                self.call(0xDAD9CFF8, [HANDLE], self.handle)
            finally:
                self.handle = HANDLE()
        if self.dll and hasattr(self, "query"):
            try:
                self.call(0xD22BDD7E, [])
            except NvidiaError:
                pass
        return False

    def snapshot(self):
        settings = {}
        for key, (identifier, _label, _choices) in SETTINGS.items():
            item = structure(Setting)
            code = self.call(0x73BF8338, [HANDLE, HANDLE, U32, c.POINTER(Setting)],
                             self.handle, self.profile, identifier, c.byref(item), allow=(-160,))
            settings[key] = None if code or item.type != 0 else {
                "value": item.current.number, "location": item.location, "predefined": item.predefined}
        return {"profile": string(self.info.name), "applications": self.info.apps,
                "exe": self.exe, "driver": self.driver_version, "settings": settings}

    def stage(self, key, target):
        identifier = SETTINGS[key][0]
        if target.get("inherit") or target.get("location", 0) != 0:
            self.call(0xE4A26362, [HANDLE, HANDLE, U32], self.handle, self.profile, identifier, allow=(-160,))
        elif target.get("predefined"):
            self.call(0x53F0381E, [HANDLE, HANDLE, U32], self.handle, self.profile, identifier)
        else:
            item = structure(Setting)
            item.id = identifier
            item.current.number = target["value"]
            self.call(0x577DD202, [HANDLE, HANDLE, c.POINTER(Setting)], self.handle, self.profile, c.byref(item))

    def save(self):
        self.call(0xFCBC7E14, [HANDLE], self.handle)


class NvidiaControls:
    def __init__(self, session=DriverSession):
        self.session = session
        self.review = None

    @staticmethod
    def history(directory, current):
        for file in sorted(Path(directory).glob("nvidia-*.json"), reverse=True)[:30]:
            try:
                record = json.loads(file.read_text(encoding="utf-8"))
                saved_after = record["after"]
                matches = (all(saved_after[key] == current[key] for key in ("profile", "exe", "applications", "driver"))
                           and set(saved_after["settings"]) <= set(current["settings"])
                           and all(value == current["settings"][key] for key, value in saved_after["settings"].items()))
                if (matches and record["before"]["profile"] == current["profile"]
                        and record["before"]["exe"] == current["exe"] and record["changes"]
                        and set(record["changes"]) <= SETTINGS.keys()):
                    for key in record["changes"]:
                        old = record["before"]["settings"][key]
                        if (type(old["value"]) is not int or not 0 <= old["value"] <= 0xFFFFFFFF
                                or old["location"] not in (0, 1, 2, 3) or old["predefined"] not in (0, 1)):
                            raise ValueError("Invalid saved NVIDIA setting")
                    return record
            except (OSError, ValueError, TypeError, KeyError):
                continue
        return None

    def apply_profile(self, review):
        """Stage and save a reviewed set of driver settings read from an earlier snapshot."""
        if not isinstance(review, dict) or not review.get("targets"):
            raise ValueError("Review the game profile changes before applying them.")
        with open_session(self.session, review.get("edition"), review.get("executable")) as driver:
            if driver.snapshot() != review["before"]:
                raise ValueError("The NVIDIA profile changed since the preview. Refresh and review it again.")
            for key, target in review["targets"].items():
                driver.stage(key, target)
            after = driver.snapshot()
            directory = Path(review["directory"])
            directory.mkdir(parents=True, exist_ok=True)
            stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
            recovery = directory / f"nvidia-{stamp}-{uuid4().hex[:8]}.json"
            with recovery.open("x", encoding="utf-8") as file:
                json.dump({"before": review["before"], "after": after, "changes": list(review["targets"])}, file)
                file.flush()
                os.fsync(file.fileno())
            driver.save()
        return {"changed": len(review["targets"]), "profile": review["before"]["profile"], "restored": False}

    def scan(self, edition, directory, executable=None):
        self.review = None
        try:
            with open_session(self.session, edition, executable) as driver:
                current = driver.snapshot()
                return {"available": True, "profile": current["profile"], "exe": current["exe"],
                        "applications": current["applications"], "driver": current["driver"], "gpu": driver.gpu,
                        "can_restore": self.history(directory, current) is not None,
                        "settings": [{"id": key, "label": title, "current": label(key, current["settings"][key]),
                                      "supported": current["settings"][key] is not None, "choices": choices(key),
                                      "help": TIPS[key], "custom": key == "fps"}
                                     for key, (_identifier, title, _values) in SETTINGS.items()]}
        except NvidiaError as error:
            return {"available": False, "message": str(error)}

    def preview(self, edition, directory, values, restore=False, executable=None):
        self.review = None
        with open_session(self.session, edition, executable) as driver:
            before = driver.snapshot()
        if restore:
            saved = self.history(directory, before)
            if not saved:
                raise ValueError("The NVIDIA profile no longer matches the last SkyTune change. Refresh the controls and review it again.")
            proposed = {key: saved["before"]["settings"][key] for key in saved["changes"]}
        else:
            proposed = targets(values, before)
        changes = [{"label": SETTINGS[key][1], "before": label(key, before["settings"][key]),
                    "after": "Use global / driver default" if target.get("inherit") else label(key, target)}
                   for key, target in proposed.items()]
        token = uuid4().hex
        self.review = {"token": token, "edition": edition, "directory": directory, "executable": executable,
                       "before": before, "targets": proposed, "restore": restore}
        return {"token": token, "changes": changes, "profile": before["profile"], "exe": before["exe"],
                "applications": before["applications"], "restore": restore}

    def apply(self, token):
        review = self.review
        if not review or review["token"] != token or not review["targets"]:
            raise ValueError("Review the NVIDIA changes before applying them.")
        with open_session(self.session, review["edition"], review.get("executable")) as driver:
            if driver.snapshot() != review["before"]:
                self.review = None
                raise ValueError("The NVIDIA profile changed since the preview. Refresh and review it again.")
            for key, target in review["targets"].items():
                driver.stage(key, target)
            after = driver.snapshot()
            directory = Path(review["directory"])
            directory.mkdir(parents=True, exist_ok=True)
            stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
            recovery = directory / f"nvidia-{stamp}-{uuid4().hex[:8]}.json"
            # Recovery is durable before the driver's single commit. A failed commit
            # cannot make an unrelated recovery file eligible for Undo.
            with recovery.open("x", encoding="utf-8") as file:
                json.dump({"before": review["before"], "after": after, "changes": list(review["targets"])}, file)
                file.flush()
                os.fsync(file.fileno())
            self.review = None
            driver.save()
        return {"changed": len(review["targets"]), "profile": review["before"]["profile"], "restored": review["restore"]}
