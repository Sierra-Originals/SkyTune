# SkyTune Capture

SkyTune's own in-game frame-time recorder. It replaces the bundled Intel PresentMon console tool with two small native binaries built from the source in this folder:

- `SkyTuneHook.dll` — injected into the game process. It hooks `IDXGISwapChain::Present` / `Present1` (DirectX 10, 11 and 12) and `IDirect3DDevice9::Present` (DirectX 9), writes a PresentMon-compatible CSV, and runs the in-game menu overlay.
- `SkyTunePresentMon.exe` — the controller. It finds the selected game process, writes `SkyTuneHook.cfg` next to the DLL, injects the hook with `CreateRemoteThread(LoadLibraryW)`, waits for the hook's `done` marker (or cancel) and exits.

## In-game menu

During a recording session the hook creates a small topmost overlay window. Press **Insert** or **Ctrl+Shift+O** in the game to show or hide it. The menu shows:

- the warm-up countdown or recording progress and frame count;
- the live presented FPS;
- **Start now** — skip the remaining warm-up and start recording immediately;
- **Cancel** — stop the session and return SkyTune to idle (the controller exits with code 2);
- **Hide** — hide the menu until Insert or Ctrl+Shift+O is pressed again.

In December (or when `theme=christmas` is set in `SkyTuneHook.cfg`) the menu uses the Christmas theme: an evergreen panel with a gold border, a Santa hat over the title, a small tree, snow dots, a festive top stripe and green/red/gold buttons. Set `theme=off` to force the standard dark theme; `theme=auto` is the default.

The menu is shown briefly when the hook loads and hides automatically when recording starts unless you opened it with Insert. It works in windowed and borderless games; exclusive fullscreen games may cover it. The overlay does not take focus from the game.

No administrator rights are needed when SkyTune and the game run at the same privilege level. The existing `SkyTuneCapture.exe` Go helper runs the same controller elevated when a game requires it.

## CLI

```
SkyTunePresentMon.exe --process <name> | --process-id <pid>
                      --folder <capture folder>
                      [--delay <seconds>] [--seconds <seconds>]
                      [--dll <path to SkyTuneHook.dll>]
```

`--delay` defaults to 8 seconds and `--seconds` to 30. SkyTune uses 30, 60 or 90 second recordings. The controller writes `capture.log` diagnostics to stdout/stderr; the hook writes `hook.log` and `frames.csv` in the capture folder. Creating a `cancel` file in the capture folder stops the recording. The hook writes a `done` marker when recording finishes or is cancelled; the controller exits 0 on completion, 2 on cancel, 5 on access denied and 6 when the game closes or returns no data.

## CSV

```
Application,ProcessID,SwapChainAddress,CaptureMethod,MsBetweenPresents,MsInPresentAPI,MsCPUBusy,MsCPUWait,MsGPUBusy,MsGPUWait
```

- `MsBetweenPresents` — time between consecutive `Present` starts on the swap chain.
- `MsInPresentAPI` / `MsCPUWait` — time spent inside the `Present` call.
- `MsCPUBusy` — time between the previous `Present` returning and the next `Present` starting.
- `MsGPUBusy` / `MsGPUWait` — written as `0`; the hook does not measure GPU busy time. SkyTune's Bottleneck Finder uses the CPU-only schema version 2 for these captures.
- `CaptureMethod` — `SkyTuneHook`.

## Limits

- DirectX 9, 11 and 12 are supported. Vulkan and OpenGL games are not captured yet.
- Games with anti-cheat that block DLL injection may refuse the hook or close. Use SkyTune Capture with single-player and offline games.
- The hook does not modify game files and does not persist after the game exits.
- GPU busy time requires ETW (the old Intel PresentMon path). SkyTune Capture reports CPU frame preparation and present intervals only.

## Build

The binaries are built with Zig's bundled clang and mingw-w64 headers (no Visual Studio needed) and committed under `source/vendor/skytune-capture/`:

```powershell
.\build.ps1 -Zig C:\path\to\zig.exe
```

After rebuilding, update `SHA256` and `HOOK_SHA256` in `source/trimline_presentmon.py` and `injectorHash` / `hookHash` in `source/wizard/cmd/capture/main_windows.go` with the new SHA-256 values printed by the build script.

## Test fixture

`testapp.c` is a minimal DirectX 11 window that presents for a fixed number of seconds. Build it with the same Zig toolchain and run `SkyTunePresentMon.exe --process testapp.exe --folder <folder> --delay 1 --seconds 5` to verify the hook end to end without a game.
