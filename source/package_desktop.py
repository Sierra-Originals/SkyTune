"""Embed the Forge-built Windows app and Trimline Engine in the Go installer."""

import argparse
from pathlib import Path
from tempfile import NamedTemporaryFile
import zipfile


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("app", type=Path, help="SkyTune-win32-x64 folder built with Electron Forge")
    parser.add_argument("output", type=Path, help="Go installer payload ZIP")
    args = parser.parse_args()
    required = ("SkyTune.exe", "SkyTuneUninstall.exe", "resources/app/package.json", "resources/app/runway.png",
                "resources/trimline/Trimline.exe",
                "resources/capture/SkyTunePresentMon.exe", "resources/capture/SkyTuneHook.dll",
                "resources/capture/SkyTuneCapture.exe")
    for name in required:
        if not (args.app / name).is_file():
            raise SystemExit(f"The Forge package is missing {name}.")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=args.output.parent, prefix="payload-", suffix=".tmp", delete=False) as temporary:
        staged = Path(temporary.name)
    try:
        with zipfile.ZipFile(staged, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=3) as package:
            for filename in sorted(args.app.rglob("*")):
                if filename.is_file():
                    package.write(filename, filename.relative_to(args.app))
        staged.replace(args.output)
    finally:
        staged.unlink(missing_ok=True)
    print(f"Staged SkyTune for Windows x64. Installer payload is {args.output.stat().st_size:,} bytes.")


if __name__ == "__main__":
    main()
