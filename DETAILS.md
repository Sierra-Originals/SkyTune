# SkyTune — Compatibility and data

Build version: 3.4.0

## Windows games

Game Library opens by default and requires no MSFS settings file. Steam library folders, standard Epic `.item` manifests and installed GOG registry entries are read without executing launch commands. Gameplay EXE selection is explicit and must stay inside the selected discovered installation folder. Other launchers and new metadata formats use Add a game.

Steam-linked games launch through Steam. Other entries launch the selected EXE without shell commands or elevated permissions. If a game needs its own launcher, open it normally there before recording.

SkyTune Capture verifies its bundled controller and hook DLL before recording and targets the selected executable's verified running process ID. A different game with the same EXE filename is not substituted. During a recording session, pressing Insert or Ctrl+Shift+O shows a topmost in-game menu with the warm-up countdown, recording progress, live FPS and Start now, Cancel and Hide controls; in December the menu uses the Christmas theme. The menu works in windowed and borderless games and may not appear in exclusive fullscreen. Recording still depends on the game's rendering path and Windows permissions. Application presents are not final displayed or generated FPS.

NVIDIA controls update supported settings in an existing per-application driver profile. Writes require preview, confirmation and a closed game. Recovery records and shared-profile executable counts are retained. No global driver settings are changed.

## Performance Bottleneck Finder

Game Library analyses a selected saved recording locally. SkyTune Capture provides CPU busy and CPU wait times for the verified process and its primary swap chain; older PresentMon recordings with GPU busy times remain readable. Hardware assessment requires at least 100 paired frames and 80% coverage. CPU results additionally require user-reported cap / V-Sync-off context. Scheduling and game-engine waits can affect these estimates. Inconclusive data stays inconclusive; no hardware fault, upgrade recommendation or promised gain is inferred.

A target presented-FPS budget and p99 spike check are independent of the workload verdict. Saved interval-only tests remain readable and comparable but need a new recording for CPU / GPU evidence. Reports are exported through a Save dialog. No settings or driver values are changed by analysis. See docs/PERFORMANCE_BOTTLENECK_FINDER.md in the app source for the thresholds and limitations.

## MSFS tools

MSFS 2020/2024 retains native graphics editing, PC/VR profiles, saved drafts, previewed changes, backups, Undo, the cleaner, update-cache review and Community isolation/recovery. These tools do not edit other games' proprietary graphics files. Deleted caches must rebuild; graphics Undo does not recover cleared caches.

## Removed renderer

The DLSS 5 / experimental NR UI, backend actions, linking, configuration writes, model controls and installer downloader were removed in 3.2. Setup includes the app and verified SkyTune Capture recorder. It performs no optional model download. Existing AppData, backups and renderer files already deployed into games are preserved.

## Data and validation

Library, notes, test history and driver recovery records are stored below %APPDATA%\SkyTune\games. Removing a library entry keeps the game and saved history. Normal Steam re-linking preserves the same game ID and records.

The automated suite uses disposable files and mocked driver/recorder operations. Actual gameplay and hardware behaviour across every game have not been validated. Protected applications may prevent executable access or usable frame measurements. No graphics API, GPU vendor or launcher is universally guaranteed.
