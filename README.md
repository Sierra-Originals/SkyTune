# SkyTune

A Windows game library, measured performance tests and NVIDIA game-profile controls, with dedicated graphics and maintenance tools for Microsoft Flight Simulator 2020/2024. Created by **Sierra Originals**, powered by **Trimline Engine**.

[Download SkyTune](https://github.com/Sammy-Avgeek/SkyTune/releases/latest) · [Website](https://sierra-originals.github.io/SkyTune/) · [Flightsim.to](https://flightsim.to/addon/117307/sky-tune) · [YouTube](https://www.youtube.com/@Sierra-Originals)

## Install or update

Download **SkyTuneSetup.exe** from the [latest GitHub release](https://github.com/Sammy-Avgeek/SkyTune/releases/latest) and run it directly. If downloading the Windows ZIP from Flightsim.to, extract it first and run **SkyTuneSetup.exe**. Review the terms, choose shortcuts and install. Setup is in English, German, French, Italian, Spanish, Brazilian Portuguese and Dutch, and starts in your Windows language. To upgrade, choose your existing SkyTune installation folder. Setup includes the Electron app, Python Trimline backend and SkyTune Capture recorder. No renderer download is required. The Windows installer is unsigned.

Your library, settings notes, benchmarks and recovery records stay in AppData. SkyTune appears in Windows Settings → Apps → Installed apps.

## v4.1.2

SkyTune 4.1.2 fixes in-app updates, makes AI Advisor better at understanding a problem and explaining its answer, adds optional local AI through [Ollama](https://github.com/ollama/ollama), and brings new scenery and a redrawn Christmas look. If you use 4.1.1 or older, download this update by hand once. See [CHANGELOG.md](CHANGELOG.md) for the full list.

## v4.1.1

SkyTune 4.1.1 has a new look: cyan highlights on a deeper navy background, with a wider sidebar and matching tabs, borders and graphs on every page.

## v4.1.0

SkyTune 4.1 restores the original navy and teal design, groups the sidebar by task and adds page and game search. Performance now gives a plain-language result after each comparison, a graph of saved tests and a target FPS for each game. SkyTune also restarts once in a safe graphics mode if Windows keeps stopping its graphics process. See [CHANGELOG.md](CHANGELOG.md) for the full list.

## v4.0.0

SkyTune v4 adds a **Performance Dashboard**, a **Guided Tuning Wizard**, **Readiness 2.0** with Check all games and saved readiness, **Game Library 2.0** filters, sorting and badges, **profile share codes**, a **What's new** dialog, compact mode and a custom accent colour. See [CHANGELOG.md](CHANGELOG.md) for the full list.

## v3.4.0

A five-step app tour, tabbed game workspace, detailed cache previews and clearer update recovery are included. See [experience notes](source/docs/EXPERIENCE_V34.md) for behavior and validation limits.

## Your games

1. Open **Game Library**. It is the opening screen and works without MSFS.
2. Select **Find installed games** to read installed Steam library manifests, standard Epic `.item` metadata and GOG registry entries. Choose the actual gameplay EXE for each title.
3. For other launchers or unsupported discovery formats, use **Add a game** and choose the gameplay EXE manually. Keep using the normal launcher where the game requires it.
4. Record a 30, 60 or 90 second baseline. Save the scene and settings used, change one option in the game and repeat the same scene.
5. Open **Find bottleneck** for a saved recording. Review CPU / GPU timings, set a target FPS and report whether a cap or V-Sync was active during that test. SkyTune explains the likely limit and suggests one change to compare next.
6. On supported NVIDIA systems, read the game's application profile, preview changes and confirm them while the game is closed. Recovery records are kept.

Steam-linked entries launch through Steam. Other entries launch the chosen executable; games that need launcher authentication should be opened from their usual launcher. Discovery never executes install scripts or manifest launch commands. Adding the same EXE again keeps the existing notes and tests; linking it to Steam updates its launcher association.

![SkyTune 4.1.2 MSFS Overview in the Christmas look](screenshots/v4.1.2-christmas.png)

![SkyTune 4.1.2 Performance page with sample test data](screenshots/v4.1.2-performance.png)

Screenshot uses controlled test data. Actual game measurements depend on the rendering path and driver.

## Compatibility

Any selectable Windows gameplay EXE can be added. Recording uses SkyTune Capture, a small in-game hook that works without administrator rights for same-user games and supports DirectX 9, 11 and 12. Press Insert or Ctrl+Shift+O in-game to open the SkyTune Capture menu with the warm-up countdown, recording progress, live FPS and Start now, Cancel and Hide controls; in December the menu is Christmas-themed. Protected games and some launchers may hide their gameplay EXE or block the hook. Do not change WindowsApps permissions. New or unknown launcher metadata can be handled through manual EXE selection.

Measurements describe application presents, not final displayed or generated FPS. Repeat comparable scenes and warm up shader caches before drawing conclusions. No universal FPS improvement is promised.

## Performance Bottleneck Finder (3.3.0)

New recordings collect CPU busy and CPU wait timings with the included SkyTune Capture recorder. Older PresentMon recordings with GPU busy timings remain readable. The finder distinguishes likely CPU or GPU limits, closely matched load, possible frame caps and inconclusive data. It shows median timings, timing coverage, a target frame-time budget and a separate p99 spike check. Its text report includes the test scene, settings, evidence and next steps.

Older recordings remain available for comparisons. If they lack CPU / GPU timings, the finder asks for a new recording. Analysis is local and does not change game or driver settings. CPU busy is elapsed frame preparation time, not processor utilization; scheduling and engine waits can affect it. Results describe the recorded scene and need confirmation through repeated comparisons. See [the measurement contract](source/docs/PERFORMANCE_BOTTLENECK_FINDER.md).

NVIDIA controls require a supported NVIDIA driver and an existing application profile. The preview shows how many executable entries share the profile. Global driver settings are not edited. AMD and Intel systems can still use the game library, notes and supported recordings.

Native graphics editing, PC/VR presets and drafts, automatic MSFS advice, cache cleanup and Community isolation remain **MSFS-specific**. Other games use their own graphics menu plus the supported driver controls. SkyTune does not guess proprietary configuration formats.

## Removed in 3.2

The DLSS 5 / experimental neural-rendering feature and its installer downloads have been removed. SkyTune no longer links, installs or writes an OptiScaler NR configuration. Existing user backups, AppData and renderer files previously deployed into games are preserved. Remove an existing external renderer using that renderer's own uninstaller or recovery guidance.

## Development

Electron interface, Python backend and Go setup. Build with `source/build_desktop.ps1`, the locked Forge dependencies and a checksum-verified Electron archive. SkyTune Capture is built from source in source/native/skytune-capture.

Focused automated checks cover disposable games, saved frame-data fixtures and mocked driver/recorder operations. Live gameplay across every title has not been validated.

Copyright © 2026 Sierra Originals. All rights reserved. Third-party components retain their own licences.
