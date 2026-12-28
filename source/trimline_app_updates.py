"""Release checks and in-app updates from SkyTune's own GitHub releases, with the Flightsim.to listing as a backup."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import re
from threading import Lock, Thread
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

import msfs_tweaker as sim
from trimline_workspace import read_json, write_json

LISTING_ID = "117307"
RELEASE_PAGE = "https://flightsim.to/addon/117307/sky-tune"
RELEASE_API = "https://flightsim.to/backend/search/fetch-addons?q=SkyTune&per_page=20"
GITHUB_RELEASES = "https://api.github.com/repos/Sierra-Originals/SkyTune/releases?per_page=5"
GITHUB_RELEASE_PAGE = "https://github.com/Sierra-Originals/SkyTune/releases/latest"
INSTALLER_NAME = "SkyTuneSetup.exe"


def version_parts(value):
    if not isinstance(value, str) or not re.fullmatch(r"[vV]?\d{1,3}(?:\.\d{1,3}){0,2}", value.strip()):
        raise ValueError("The release version could not be verified.")
    parts = [int(part) for part in value.strip().lstrip("vV").split(".")]
    return tuple((parts + [0, 0])[:3])


def published_version(payload):
    rows = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise ValueError("The release response could not be verified.")
    matches = [row for row in rows if isinstance(row, dict) and str(row.get("id")) == LISTING_ID]
    if len(matches) != 1:
        raise ValueError("The SkyTune release could not be identified.")
    value = matches[0].get("version")
    version_parts(value)
    return value.strip().lstrip("vV")


def comparison(latest):
    installed, published = version_parts(sim.VERSION), version_parts(latest)
    state = "available" if published > installed else "ahead" if published < installed else "current"
    return {"status": state, "message": {
        "available": f"SkyTune {latest} is available. Download it here, or open the release page to review it first.",
        "ahead": f"This app is newer than the published release ({latest}).",
        "current": f"You’re using the current published release, SkyTune {latest}.",
    }[state]}


def github_release(payload):
    """Pick the newest published GitHub release that carries a Windows installer."""
    if not isinstance(payload, list):
        raise ValueError("The GitHub release list could not be verified.")
    best = None
    for row in payload:
        if not isinstance(row, dict) or row.get("draft") or row.get("prerelease"):
            continue
        tag = row.get("tag_name")
        try:
            version_parts(tag)
        except ValueError:
            continue
        assets = row.get("assets") if isinstance(row.get("assets"), list) else []
        installer = next((asset for asset in assets if isinstance(asset, dict)
                          and str(asset.get("name", "")).lower() == INSTALLER_NAME.lower()
                          and isinstance(asset.get("browser_download_url"), str)
                          and asset["browser_download_url"].startswith("https://github.com/")), None)
        if not installer:
            continue
        if best is None or version_parts(tag) > version_parts(best["version"]):
            best = {"version": str(tag).strip().lstrip("vV"), "url": installer["browser_download_url"],
                    "size": installer.get("size") if isinstance(installer.get("size"), int) else 0,
                    "digest": installer.get("digest") if re.fullmatch(r"sha256:[0-9a-f]{64}", str(installer.get("digest"))) else "",
                    "published": row.get("published_at") if isinstance(row.get("published_at"), str) else "",
                    "page": row.get("html_url") if isinstance(row.get("html_url"), str) else GITHUB_RELEASE_PAGE}
    if best is None:
        raise ValueError("No published SkyTune release with a Windows installer was found.")
    return best


def install_target():
    """Return the SkyTune Setup install folder for this copy, or an empty string."""
    here = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    for candidate in (here, here.parent, here.parent / "resources", here.parent.parent):
        try:
            resolved = candidate.resolve()
        except OSError:
            resolved = candidate
        marker = resolved / ".skytune-install.json"
        if marker.is_file() and (resolved / "SkyTune.exe").is_file():
            return resolved
    return ""


def is_installer_url(url):
    """Only SkyTune's own GitHub release downloads are ever fetched or launched."""
    if not isinstance(url, str) or not url.startswith("https://github.com/"):
        return False
    path = url[len("https://github.com/"):].split("?", 1)[0]
    return bool(re.fullmatch(r"Sierra-Originals/SkyTune/releases/download/[^/]+/SkyTuneSetup\.exe", path))


def _is_prerelease(value):
    return bool(re.search(r"(alpha|beta|rc|pre|nightly)", str(value), re.I))


def _marker_fields(folder):
    try:
        data = read_json(Path(folder) / ".skytune-install.json", {}, 131072)
    except (OSError, ValueError):
        return set()
    return set(data) if isinstance(data, dict) else set()


def manifest_version(folder):
    try:
        data = read_json(Path(folder) / ".skytune-install.json", {}, 131072)
    except (OSError, ValueError):
        return ""
    value = data.get("version") if isinstance(data, dict) else ""
    return value if isinstance(value, str) and value else ""


class AppUpdates:
    def __init__(self):
        self.file = Path(sim.skytune_data_dir()) / "app-updates.json"
        self.download_file = Path(sim.skytune_data_dir()) / "app-update-download.json"
        self.staged_file = Path(sim.skytune_data_dir()) / "SkyTuneSetup.exe"
        self.download = None
        self._lock = Lock()

    def _verify_staged(self, status):
        """The waiting installer must be the published one, not a leftover from an earlier release."""
        size, digest = status.get("installer_size") or 0, status.get("installer_digest") or ""
        if size and self.staged_file.stat().st_size != size:
            raise ValueError("The downloaded installer does not match the published release. Download the update again.")
        if digest:
            found = hashlib.sha256()
            with open(self.staged_file, "rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    found.update(chunk)
            if "sha256:" + found.hexdigest() != digest:
                raise ValueError("The downloaded installer does not match the published release. Download the update again.")

    def install_update(self, launch=None):
        """Install a downloaded update in place by running the verified SkyTune Setup."""
        staged = self.staged_file
        if not staged.is_file() or staged.stat().st_size < 1024 * 1024:
            raise ValueError("Download the update first. SkyTune has not found a ready installer.")
        status = self.status()
        if status.get("status") != "available":
            raise ValueError("There is no published update to install right now.")
        self._verify_staged(status)
        target = install_target()
        if not target:
            raise ValueError("This copy of SkyTune is not a SkyTune Setup installation. Download the installer and run it yourself.")
        installed = manifest_version(target)
        if installed and version_parts(installed) != version_parts(sim.VERSION):
            raise ValueError("The installation folder has a different SkyTune version than this app. Run SkyTune Setup yourself to repair it.")
        if manifest_version(target) and "terms_version" not in _marker_fields(target):
            raise ValueError("This installation predates the current SkyTune Setup. Run SkyTune Setup yourself to repair it.")
        result = {"ok": True, "version": status.get("latest_version", ""), "path": str(staged),
                  "target": str(target), "restart": True, "note":
                  "SkyTune closes, SkyTuneSetup.exe installs the update into the same folder, then SkyTune reopens."}
        if launch is not None:
            launch([str(staged), "/S", "/D=" + str(target)])
        return result

    def _fetch(self, url, accept, limit):
        request = Request(url, headers={"Accept": accept, "User-Agent": "SkyTune/" + sim.VERSION})
        with urlopen(request, timeout=10) as response:
            body = response.read(limit + 1)
        if len(body) > limit:
            raise ValueError("The release response was too large.")
        return json.loads(body.decode("utf-8-sig"))

    def _latest(self):
        """GitHub carries the installer, so it is asked first. Flightsim.to can still confirm a version."""
        try:
            release = github_release(self._fetch(GITHUB_RELEASES, "application/vnd.github+json", 1048576))
            return release["version"], {"installer_url": release["url"], "installer_size": release["size"],
                                        "installer_digest": release["digest"], "installer_page": release["page"]}
        except (OSError, ValueError, TypeError, RecursionError) as first:
            try:
                return published_version(self._fetch(RELEASE_API, "application/json", 262144)), {}
            except (OSError, ValueError, TypeError, RecursionError):
                raise first

    def update_plan(self):
        """Describe the one-click in-app update without downloading anything."""
        status = self.status()
        available = status["status"] == "available" and status.get("installer_url")
        installed = sim.VERSION
        plan = {"supported": bool(available), "version": status.get("latest_version", ""),
                "installed_version": installed, "installer_url": status.get("installer_url", ""),
                "installer_size": status.get("installer_size", 0),
                "installer_page": status.get("installer_page", GITHUB_RELEASE_PAGE),
                "steps": [], "note": ""}
        if not available:
            plan["note"] = status.get("message", "Check for updates when you’re ready.")
            return plan
        plan["steps"] = [
            f"SkyTune downloads {INSTALLER_NAME} for {status['latest_version']} from GitHub.",
            "SkyTune checks the download and then closes so the installer can replace this copy.",
            "SkyTuneSetup.exe installs the update into this folder and reopens SkyTune.",
        ]
        plan["note"] = "Your games, saved tests and settings stay in AppData. Only the app files are replaced."
        return plan

    def status(self):
        result = read_json(self.file, {}, 16384)
        if isinstance(result, dict) and result.get("status") in ("current", "available", "ahead"):
            try:
                result.update(comparison(result["latest_version"]))
            except (ValueError, KeyError):
                result = {}
        if not isinstance(result, dict) or result.get("status") not in ("current", "available", "ahead", "unavailable"):
            result = {"status": "not_checked", "message": "Check the published SkyTune release when you’re ready."}
        return {**result, "installed_version": sim.VERSION, "release_page": RELEASE_PAGE}

    def check(self):
        previous = self.status()
        last_success = previous.get("last_success")
        if previous.get("status") in ("current", "available", "ahead") and previous.get("latest_version"):
            last_success = {"version": previous["latest_version"], "checked_at": previous.get("checked_at", "")}
        result = {"checked_at": datetime.now(timezone.utc).isoformat(), "latest_version": ""}
        if isinstance(last_success, dict):
            result["last_success"] = last_success
        try:
            latest, installer = self._latest()
            # A published release means an update is available, not that the app is up to date.
            result.update(latest_version=latest, **comparison(latest))
            if result["status"] == "available":
                result.update(installer)
            else:
                self.staged_file.unlink(missing_ok=True)  # A finished update no longer needs its installer.
            result["last_success"] = {"version": latest, "checked_at": result["checked_at"]}
        except HTTPError as error:
            result.update(status="unavailable", failure="rate_limit" if error.code == 429 else "service",
                          message="The release service is busy or unavailable. Try again later, or use either official release page.")
        except (URLError, TimeoutError, ConnectionError):
            result.update(status="unavailable", failure="connection", message="Couldn’t reach the release service. Check your connection and retry, or open an official release page.")
        except (OSError, ValueError, TypeError, RecursionError):
            result.update(status="unavailable", failure="verification", message="Couldn’t verify the release response. SkyTune has not marked this app as up to date. Retry or review an official release page.")
        write_json(self.file, result)
        return self.status()

    def start_download(self):
        """Download in the background so the app stays responsive and slow connections can finish."""
        with self._lock:
            if self.download and self.download["state"] == "downloading":
                return self.download_state()
            status = self.status()
            if status.get("status") != "available" or not is_installer_url(status.get("installer_url", "")):
                raise ValueError("There is no published update to download right now. Check for updates first.")
            self.download = {"state": "downloading", "received": 0, "total": status.get("installer_size") or 0}
        Thread(target=self._download_quietly, daemon=True).start()
        return self.download_state()

    def _download_quietly(self):
        try:
            self.download_update()
        except ValueError:
            pass  # download_state carries the message to the window.

    def download_update(self):
        """Fetch the published installer once, check its size and SHA-256, and report progress."""
        status = self.status()
        url = status.get("installer_url", "")
        if status.get("status") != "available" or not is_installer_url(url):
            raise ValueError("There is no published update to download right now. Check for updates first.")
        target = self.staged_file
        part = target.with_suffix(".exe.part")
        expected, digest = status.get("installer_size") or 0, status.get("installer_digest") or ""
        self.download = {"state": "downloading", "received": 0, "total": expected}
        request = Request(url, headers={"Accept": "application/octet-stream", "User-Agent": "SkyTune/" + sim.VERSION})
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            received, found = 0, hashlib.sha256()
            with urlopen(request, timeout=30) as response, open(part, "wb") as handle:
                total = expected or (int(response.headers.get("Content-Length", 0)) or 0)
                while True:
                    chunk = response.read(262144)
                    if not chunk:
                        break
                    handle.write(chunk)
                    found.update(chunk)
                    received += len(chunk)
                    if total and received > total:
                        raise ValueError("The update download was larger than the published installer.")
                    self.download = {"state": "downloading", "received": received, "total": total}
            if expected and received != expected:
                raise ValueError("The update download did not match the published installer size.")
            if received < 1024 * 1024:
                raise ValueError("The update download was too small to be the SkyTune installer.")
            if digest and "sha256:" + found.hexdigest() != digest:
                raise ValueError("The update download did not match the published installer. Nothing was installed; try again.")
            part.replace(target)
            self.download = {"state": "ready", "received": received, "total": received}
            return {"ready": True, "version": status.get("latest_version", ""), "path": str(target),
                    "size": received, "page": status.get("installer_page", GITHUB_RELEASE_PAGE)}
        except Exception as error:  # noqa: BLE001 - the UI needs a plain message for every failure
            if isinstance(error, HTTPError):
                message = "GitHub refused the download. Open the release page and download the installer yourself."
            elif isinstance(error, (URLError, TimeoutError, ConnectionError)):
                message = "Couldn’t reach GitHub. Check your connection and try again."
            elif isinstance(error, (ValueError, OSError)):
                message = str(error) or "The update download could not be saved."
            else:
                message = "The update download could not finish. Try again or use the release page."
            self.download = {"state": "failed", "received": 0, "total": expected, "message": message}
            try:
                part.unlink(missing_ok=True)
            except OSError:
                pass
            raise ValueError(message) from error

    def download_state(self):
        return dict(self.download) if self.download else {"state": "idle", "received": 0, "total": 0}
