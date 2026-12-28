# Changelog — SkyTune

## Unreleased

- New Crash Check page under Fix & restore. It reads the crash records Windows and MSFS 2020/2024 already keep, suggests a likely, possible or unclear cause with the evidence, and lists what to try first. It also shows graphics driver, low memory and restart records from the same period. It is read-only, stays on this PC, and can save a text report without file paths or user names.
- New text and button size setting: standard, 110%, 125% or 150%. Ctrl with plus, minus or 0 also changes it.
- New high contrast setting. It follows Windows' contrast preference until you choose.

## v4.1.2 — 2026-12-28

- Fixed in-app updates. The update check now asks GitHub first and falls back to Flightsim.to, and downloads run in the background with a progress bar. SkyTune checks the installer's size and SHA-256 before it runs. Versions 4.1.1 and older need this one update to be downloaded by hand.
- AI Advisor understands far more ways of describing a problem, including what is not wrong, such as "no stutters, just low FPS". It now shows why it reached a conclusion, asks a follow-up question when it needs one, and lists each setting before and after.
- The advisor uses your newest saved flight test when it was recorded with the same settings you use now.
- Optional AI providers can now be used from the advisor. Added Ollama, which runs a model on your own PC with no key or cost. Updated the default OpenAI and Anthropic models, because the previous ones are retired or being retired.
- New Christmas look: illustrated winter airfield, fairy lights, garland, a snowy treeline and soft falling snow. It runs from 1 December to 6 January every year. Snow has its own switch, rests while another window is in front, and stays still when animations are off.
- New scenery on MSFS Overview, softer cards, clearer steps on Performance, and a custom highlight colour now reaches every tinted border and selection.
- Ctrl+K search accepts typing mistakes and everyday words such as "stutter" or "snow", using Fuse.js.

## v4.1.1 — 2026-12-27

- New look: cyan highlights on a deeper navy background, with a wider sidebar, on every page. Tabs, borders, selected cards and graphs now match. The green "That change helped" result and the Christmas look are unchanged.
- Cyan is the default highlight colour. A custom highlight colour is kept, and now also applies to the Game Library tabs.

## v4.1.0 — 2026-12-27

- Fixed SkyTune closing a few seconds after launch with "GPU process isn't usable" when Windows repeatedly stops its graphics process. SkyTune now restarts once with software rendering instead. It never restarts while saving settings, and the next normal launch uses hardware graphics again.
- Restored SkyTune's 3.4 design: the wing logo, the original sidebar and the navy and teal look, on every page. Performance, Guided Tuning Wizard, readiness checks, library filters and sorting, badges, profile share codes, What's new and the Christmas look all remain.
- Moved the opening page, highlight colour, tighter spacing, animations and update-check choices into one Display and startup panel in Settings.
- Page titles now match the sidebar, with one shared header for every page, and Settings uses two columns with switches.
- Search for pages and games from the top bar on every page.
- Clearer check boxes, spacing, small text and driver setting rows. Custom highlight colours are lightened when needed so they stay readable.
- Games are only called Unavailable when their file is missing; checks that have not been run now say Needs attention.
- Fixed the update check's progress bar, which never appeared, and a second GitHub link that did nothing.
- Grouped the sidebar by what you want to do: Your games, Tune MSFS, Plan & test flights, and Fix & restore. Groups open and close and remember your choice; Tools & Help and Settings are always visible.
- Added a plain-language result after each comparison: the change helped, made it slower, had a mixed result or made no clear difference. Differences under 3% count as normal variation, and tests with different scenes or lengths are not judged.
- Added Results over time, a target FPS for each game and a game picker to Performance.
- Repeat tests are easier: SkyTune suggests a name, keeps the last scene and length, and compares with the last matching test when you save.
- Added optional sounds when a recording starts and finishes, a Favourite button in the game header, and games in Quick jump.
- MSFS pages now say when a simulator is needed and offer the way to choose one.
- Removed the Graphite, Plum, Pearl, AirborneGeek and Sierra themes, the game cover art, and the in-app trailer, which showed the previous design.

## v4.0.0 — 2026-12-26

SkyTune v4 is the performance desk release: one place to find a game, measure it, change one thing, compare the result and keep a way back.

- **Performance Dashboard** — a new Performance page in the rail shows the selected game's latest saved test, presented FPS, 1% low, 99th percentile, the recorded frame-interval graph, recent tests with deltas, readiness and a bottleneck summary. Record baseline, Record after and Compare latest tests jump straight into the game's Tests & bottleneck pane.
- **Guided Tuning Wizard** — a new step-by-step page follows the selected game's measure → change → compare loop using Trimline Engine's workflow stages, shows the next useful action, lists saved evidence, checks readiness and can save the result as a game tuning profile with in-game settings.
- **Readiness 2.0** — Check all games checks the whole library in one action, readiness is cached per game in local storage so status survives a restart, and game cards show a clear Ready / Needs you / Unavailable status.
- **Game Library 2.0** — filter pills for All, Ready, Needs you and Favourites, sorting by library order, name or readiness, store and graphics-API badges, and a readiness status line on every game card.
- **Profile sharing** — copy a compact `SKYTUNE1:` share code for a saved game tuning profile and import a friend's code from the Game Tuning Profiles page. No account or server is required.
- **What's new and updates** — a What's new in SkyTune v4 dialog opens after the update, Settings has a Check for updates on launch toggle, and the app checks for a newer release on launch when enabled.
- **Trailer and polish** — the 45-second SkyTune v4 brand trailer plays inside SkyTune from Home and Settings, with the "Epic Trailer" by Rafael Krux (CC BY 4.0) credit. Settings adds Compact mode and a custom accent colour.
- **Home layout fix** — the home hero now stretches its content correctly and wraps its action buttons instead of clipping the copy.
- SkyTune, SkyTune Setup, SkyTune Capture and SkyTune Uninstall now report version 4.0.0.

## v3.6.0 — 2026-12-24

- Fixed the desktop renderer crash caused by stale references to the old home-page workflow buttons. The crash stopped the rest of the interface from initialising, which left the app unresponsive and Trimline Engine showing as disconnected.
- Wired the Home measure-change-compare cards to the selected game's Tests and Driver settings panes, and replaced the last leftover "Intel PresentMon" badge with SkyTune Capture.
- Fixed the Game Tuning Profiles and Creator Setups sidebar buttons, which had no click handlers.
- Fixed Game Tuning Profiles preset review in Trimline Engine: the game driver session factory now accepts both call styles, and presets skip driver settings that are unavailable in the installed driver instead of failing the whole review.
- Made settings backup names unique when two backups are created in the same Windows clock tick, preventing a quick Undo from overwriting the backup it needs.
- Improved the Christmas look: a glowing garland and fairy lights, a fuller layered snowfall with sparkles, a gold and red festive palette, a Santa hat angled over the SkyTune logo, a sidebar greeting with a CSS Christmas tree, a "Merry Christmas from Sierra Originals" ribbon on the home hero, a snow drift and frost vignette, shimmering lights, candy-stripe scrollbars, and an Auto (December) option alongside On and Off.
- Added an in-game SkyTune Capture menu. Press Insert or Ctrl+Shift+O during a recording session to show or hide a topmost overlay with the warm-up countdown, recording progress, live FPS, and Start now, Cancel and Hide controls. In December the menu uses the Christmas theme with an angled Santa hat, tree, snow and festive buttons. The controller now waits for the hook's completion signal, and cancelling from the menu returns the app to idle.
- SkyTune Capture 1.1.1: rebuilt hook with the Christmas in-game menu and Ctrl+Shift+O shortcut; the app and permission helper verify the new SHA-256 hashes.
- SkyTune Setup now removes older `.previous-*` backup folders after a successful install (keeping the newest), and SkyTune Uninstall removes them too.
- SkyTune Setup detects a running SkyTune and offers to close it before installing, checks for at least 700 MB free on the target drive, writes `%LOCALAPPDATA%\SkyTune\setup.log`, and shows Repair wording when the same version is already installed.
- SkyTune Setup, SkyTune Capture and SkyTune Uninstall now carry the SkyTune icon and 3.6.0 Windows version information.
- Fixed the missing window icon warning in the packaged app.

## v3.5.1 — 2026-12-24

- Replaced the bundled Intel PresentMon recorder with SkyTune Capture, SkyTune's own in-game frame-time recorder. A small hook DLL measures the game's own Present calls on DirectX 9, 11 and 12 swap chains without administrator rights or game-file changes; the controller and hook are SHA-256 verified before every recording.
- SkyTune Capture writes a PresentMon-compatible CSV with CPU busy, CPU wait and present intervals. Bottleneck Finder adds a CPU-only analysis mode for these captures and keeps GPU-aware analysis for older PresentMon recordings.
- Added silent install support (`/S`, `/D=path`, `/R`) to SkyTune Setup and wired the in-app updater to launch it directly.
- Made local JSON writes retry briefly on Windows sharing violations.
- Updated the edition window title checks for 3.5.1.

## Unreleased

- SkyTune 3.5.0: the ST tile mark, two-tone wordmark, keyboard shortcuts panel, per-game workflow card, Christmas look and in-app updates (install, progress, restart).

- Redrew the SkyTune logo as an 'ST' monogram and exported it at every Windows icon size. SkyTune has since returned to its wing logo.
- Swapped the window and taskbar icon, the setup wizard's icon and the updater dialog over to the new S/T mark; the updater now opens a dialog that shows the mark, the wordmark and the three install steps.
- Added a two-tone wordmark lockup: the S/T mark beside "Sky" in ice white and "Tune" in teal, in the sidebar, the welcome guide and the product tour.
- Added a keyboard shortcuts panel (Ctrl + /) with Ctrl + K quick jump, Ctrl + Shift + G, O and T page jumps.
- The Home measure-change-compare card now follows the selected game's own loop and shows its next step instead of fixed copy.
- Added a Christmas look for December: snowfall, a garland in the sidebar and a festive accent, with on/off buttons in Settings. It only changes the interface.
- Updates can now be installed from inside SkyTune: check for updates, download the published SkyTuneSetup.exe from GitHub, then let it install into the same folder and reopen the app. One download from GitHub or Flightsim.to is enough from now on. Copies that were not installed by SkyTune Setup, or installs with a mismatched version, are still sent to the release page instead of being overwritten.

- Added a per-game readiness check on the Overview tab: it reads the game folder, saved tests and library state and says whether the game is ready to test, needs attention or is unavailable, with the detail behind each check. It never installs, launches or changes anything.
- Added `game_readiness` to Trimline Engine and the desktop `gameReadiness` command, with tests for missing executables, saved baselines and graphics-API hints read from the game folder.

## v3.4.0 — 2026-12-15

- Added a five-step app tour with automatic first-run presentation, skip, keyboard focus and replay from Settings. Completion stays in AppData without changing tuning preferences.
- Reorganised each Windows game into Overview, Tests & bottleneck, Driver settings, Notes and Recovery tabs. Added latest-test metrics and a clear next action.
- Added keyboard navigation for game tabs and kept test, notes and driver recovery context with the selected game.
- Added read-only cache inventories to AI Cleaner and Update Cleaner: location, eligible file count, protected/unreadable entries and up to five largest files. Existing scan-token and confirmation protections remain.
- Added real waiting progress and elapsed time to manual update checks, historical last-success information, clearer failure reasons, retry and official release/recovery shortcuts.
- Preserved the SkyTune name, navy/teal palette, wing logo, Sierra Originals credit, PresentMon integration, Bottleneck Finder and dedicated MSFS tools.
- Updates remain user initiated. This local build does not silently download or install updates.

## v3.3.0 — 2026-12-11

- Added Performance Bottleneck Finder to Game Library, with a Find bottleneck shortcut for the selected game.
- Enabled CPU busy, GPU busy and CPU wait measurements in both ordinary PresentMon recordings and the bounded Windows permission helper.
- Added explainable likely CPU / GPU, mixed-load, cap / V-Sync and inconclusive results based on paired frame timings, with explicit data-coverage requirements.
- Added a target presented-FPS frame budget, a separate p99 frame-time spike check, and practical next tests for each assessment.
- Added text-report export containing the selected test, conditions, timings, user-reported cap context, next steps and measurement limits.
- Preserved older interval-only recordings and MSFS tests. Missing timing data prompts a fresh capture instead of a guessed bottleneck.
- Kept analysis local and read-only. Changing the selected recording or analysis choices hides stale results.
- Added regression coverage for classification thresholds, invalid and missing data, process isolation, persistence, report privacy and the Electron interface.

## v3.2.0 — 2026-12-05

- Made Game Library the opening screen. Games and benchmarks work without an MSFS installation or UserCfg.opt file.
- Kept Steam discovery across library folders and launching through Steam. Linking an existing manual entry to Steam now preserves its notes, favourites and tests.
- Added standard Epic Games manifest discovery and installed GOG registry discovery, with explicit gameplay EXE selection.
- Kept manual EXE selection for other Windows launchers and unsupported discovery formats.
- Added measured performance insights to each game's latest saved test, without guessing a CPU/GPU bottleneck or promising a frame-rate gain.
- Kept per-game PresentMon recording, comparisons, settings notes and supported NVIDIA application-profile controls.
- Removed the DLSS 5 / experimental NR page, renderer configuration writes, linking, model controls and component downloader from the app and setup.
- Removed the separate 1.13 GB renderer download from installation. The bundled PresentMon recorder remains included.
- Kept established MSFS graphics, PC/VR profiles, drafts, cleaner and backup tools in their own navigation group.
- Preserved existing user data and externally installed renderer files; removing the feature does not uninstall mods from games.

## v3.1.1 — 2026-12-04

- Simplified the product name to SkyTune throughout app branding and welcome messages.
- Kept release numbers in version and update information, separate from the product name.
- Retained the Game Library, benchmarks, NVIDIA profiles and MSFS tools from v3.1.0.

## v3.1.0 — 2026-12-04

- Added a Windows Game Library with executable selection, Steam library discovery, favourites, settings notes and launch/folder actions.
- Added per-game timed PresentMon recordings, frame interval graphs, named benchmark history, before/after comparisons and text exports.
- Verified executable paths against running processes and targeted captures by process ID, including the Windows permission helper.
- Extended NVIDIA profile reading, preview, confirmed writes and recovery to selected games with existing driver profiles.
- Kept game data in AppData and retained benchmark history when removing a library entry.
- Added Game Library to Home and Quick Jump; kept native graphics editing and cleanup explicitly scoped to MSFS.
- Created a new navy/teal Canva website draft with accurate compatibility and release-status wording.

## v3.0.1 — 2026-12-03

- Added the NR model selector, including independent INT8 models and their distinct runtime requirements.
- Added model-dependent readiness checks, master-switch guidance and prepared-file SHA-256 verification.
- Added look intensity, local structure, local tone, skin-mask and highlight-guard controls when present.
- Added named NR looks per simulator, preview-only loading, staged INT8/off shortcuts and confirmed removal.
- Fixed mixed-case INI keys, UTF-16 encoding support and recovery preservation after a denied renderer write.
- Strengthened prepared-package inventory checks to detect incomplete installations.
- Added the redesigned navy/teal flight desk, draft/backup shortcuts and hardware facts.
- Added Tools & Help with read-only recorder checks and five practical troubleshooting workflows.
- Refined the existing SkyTune wing logo while preserving its navy, white and cyan/teal identity.


## v3.0.0 – 2026-11-27

### 2 December 2026 — flight desk and tool help

- Redesigned the flight desk with SkyTune navy/teal colours, quieter surfaces, a selected-simulator panel, saved-draft and backup shortcuts, and a structured hardware overview.
- Added Tools & Help with read-only checks for the bundled PresentMon checksum, permission-helper presence, NVIDIA GPU detection and optional NR setup. File checks do not claim live rendering support.
- Added five practical troubleshooting guides covering blocked recording, stutters/low FPS, blur/cockpit ghosting, update recovery and graphics Undo, with direct links to the relevant controls.
- Added tool status to the support report while continuing to exclude private paths, AI keys and flight notes.
- Replaced the misleading ready/total count with the number of checks that need review. Version remains 3.0.0.

- Added experimental DLSS 5 controls for a separately installed OptiScaler NR renderer, with read-only preview, AppData backups, verified restore and simulator-running protection. Setup prepares the renderer and bundled models in AppData; the proprietary NVIDIA runtime is not included. Live output is unverified.

- Added a three-step welcome guide for tuning goals, traffic preferences and simulator selection.
- Existing installations can open the guide when ready; new installations show it on first launch.
- Added up to twelve personal pre-flight checks per simulator, with progress and individual removal.
- Added logging for completed flight preparations, including aircraft, conditions, notes and the checklist snapshot.
- Added Session Journal to combine prepared flights, saved tests and completed changes.
- Added journal search, simulator/type/date filters, recorded-result links and filtered text export.
- Preserved existing profiles, backups, preferences, simulator library and saved test history.
- Updated the desktop app, advanced tools, Windows metadata and setup release to 3.0.0.


- Setup now prepares the complete verified NR renderer/model package in AppData, reuses verified cached components and supports skipping or continuing after a failed NR download.
- Added an in-app manual NR installation and recovery guide, component status and an installed-files shortcut. Version remains 3.0.0.

- Added native DLSS/FSR/TAA quality, TAA render resolution, sharpening, supported frame generation and simulator FPS-cap controls directly in the Electron Optimiser.
- Added separate PC and VR display editing while keeping the other mode's settings intact.
- Added GPU/scheduling checks and coupled previews for frame-generation multipliers, with backup and Undo. Version remains 3.0.0.

- Replaced the separate legacy Advanced Tools window with Advanced Tuning inside the Electron app.
- Added searchable individual terrain, cloud, texture, shadow, traffic and cockpit controls, plus optional beyond-menu ranges and reviewed backup/Undo.
- Moved external AI provider settings into Electron, with encrypted new keys, remove-key controls and no request sent when saving.
- Removed the old SkyTuneTools executable from the build and installer. Version remains 3.0.0.

- Added independent PC and VR graphics controls, including VR terrain/object LOD, textures, clouds and shadows where present.
- Added explicit effect switches and quality controls for motion blur, depth of field, ambient occlusion, reflections, light shafts, particles and existing legacy post-processing fields.
- Added simulator-specific traffic, character and wildlife detail fields when present.
- Added linked sliders and exact numeric entry, individual resets, reset-all and a staged-only filter.
- Unsaved PC and VR choices survive page/scope changes for the current app session. Only the reviewed mode is applied; VR changes keep monitor graphics intact.
- Extended-range changes are validated before applying, and per-mode Custom preset dependencies stay attached to selected graphics changes. Version remains 3.0.0.
- Fixed blank/out-of-range number validation before preview and cleared stale errors when a choice is corrected or reset.

- Refined the navy/teal interface with consistent line icons, clearer labels, calmer panels and more readable controls.
- Added a persistent staged-choice action bar in Advanced Tuning and keyboard navigation access.
- Added Settings > App updates and a Quick jump action. Checks compare the installed version with the public SkyTune Flightsim.to listing, show the last check, handle offline/unverified responses and open the release page on request.
- Updated app, installer and Windows metadata to credit Sierra Originals only.

## v2.7.0 – 2026-11-27

- Refreshed the app's dark styling, navigation, buttons, simulator cards and graphics summaries.

- Added a simulator library with custom names, pinned favourites and remembered manual locations.
- Added a graphics summary and settings-folder shortcut to each available simulator card.
- Unavailable saved locations remain visible and can be forgotten without deleting simulator files.
- Added per-simulator pre-flight preparation with aircraft, conditions, notes and manual checks.
- Added current simulator and graphics checks to the pre-flight workspace.
- Prepared aircraft and flight conditions can be carried into a new Flight Test.

## v2.6.0 – 2026-11-27

- Added a Windows permission retry for blocked performance recordings.
- Added a bounded recording helper that can stop its elevated PresentMon child when cancelled.
- Added NVIDIA background frame cap, texture filtering quality and optimisations, negative LOD bias and preferred refresh rate.
- Added a custom driver FPS cap from 1 to 1000 FPS.
- Earlier NVIDIA recovery records remain usable when their recorded driver state still matches.

## v2.5.0 – 2026-11-27

- Added frame-time graphs for new PresentMon recordings and saved results.
- Added intervals over 50 ms and 33.3 ms and the longest interval to recording details.
- Added saved-run search by name, aircraft, flight conditions and recording method.
- Added an individual result viewer and per-flight text export with frame-time buckets.
- Added an optional Ctrl+Shift+F9 shortcut to start a timed recording while MSFS has focus.
- Comparisons can show both recordings' peak frame intervals on the same chart.
- Earlier saved tests remain readable.

## v2.4.0 – 2026-11-27

- Bundled Intel PresentMon 2.6.0 in the offline installer with its MIT license.
- Added timed MSFS recordings and saved average present FPS, 1% low FPS and 99th percentile frame time.
- Integrated recordings with guided tests, comparisons and text reports.
- Grouped navigation and refreshed the Home workspace and Flight Tests layout.

## v2.3.0 – 2026-11-27

- Added flight scenarios to hardware tuning: Busy airport, VFR scenery and Airliner cockpit.
- A pasted DevMode sample can focus a Balanced or Smooth & steady preview on CPU or GPU work while preserving unrelated quality settings.
- Multiple samples are rejected and contradictory timing/limit evidence is called out.
- The simulator frame limit is now an explicit choice in hardware tuning; the current cap is kept by default and by creator presets. Render scaling is also preserved.
- Added workload and trade-off explanations to individual proposed settings.
- Added a guided baseline/change/after workflow that survives app restarts, protects an active baseline and checks it against current settings.
- Guided after samples reuse the baseline's aircraft and conditions and require confirmation that the flight was repeated consistently.
- Flight comparisons now show relative differences, timing bars and an assessment that calls out mismatched conditions and mixed results.
- Added comparison-report export, including flight labels and recorded settings changes while excluding file paths, AI keys and flight notes.
- Guided test completion can retry after a metadata-write failure without creating duplicate after samples.
- Fixed a startup case where the app finished loading but its window stayed hidden while waiting for the first screen paint.

## v2.2.0 – 2026-11-27

- Added a Home screen with PC hardware, simulator checks, backup availability, Community state and recent completed changes.
- Added individual setting selection to every Optimiser, AI Advisor and saved-profile preview. Required Custom-preset dependencies are kept together.
- Quick Undo now survives an app or engine restart and verifies both the current settings and original backup.
- Added a searchable creator library with source links and hardware notes for all ten presets.
- Added desktop Settings for the default tuning goal, traffic preference and remembered simulator.
- Added a support-report export that excludes paths, user names, add-on lists, flight notes and AI keys.
- Improved Cleaner advice when shaders or caches have already been rebuilt, avoiding repeated reset suggestions.
- Added completed-change history under AppData and a clearer engine-disconnected state.
- Improved narrow and shorter window layouts, working indicators and keyboard access.
- Windows settings writes retry temporary file locks without deleting the original or changing its permissions. The reviewed file is rechecked before each retry.

## v2.1.2 – 2026-11-27

- Redesigned SkyTune Setup with a compact layout, integrated header, and clearer agreement and shortcut options.
- Setup shrinks to a completion screen with Close and Open SkyTune actions when installation finishes.
- The progress screen reports when setup is copying files and when it is finishing the Windows installation.
- Added DAZZA, Alpha Originals, AirNOTT and TwoToneMurphy settings from their linked guides, bringing the desktop library to ten creator and guide presets.
- NVIDIA Control reads the installed GPU, driver and simulator profile, with reviewed power, VSync and frame-limit changes and recovery of the last SkyTune change.
- Update Cleaner now runs in the Electron app, with selective post-update cache cleanup and reversible Community → Community-old isolation.
- Restore Community preserves current graphics settings and refuses to overwrite newly added Community content.
- Added the new wing-and-horizon SkyTune logo to the app, setup and Windows icons.

## v2.1.1 – 2026-11-25

- SkyTune Setup registers the app under Windows Settings → Apps → Installed apps for the current Windows account.
- The Installed apps entry shows the SkyTune icon and version, and opens the SkyTune uninstaller.
- Uninstall removes the app and its shortcuts while preserving profiles, flight tests, simulator settings, and backups.
- SkyTune stores its persistent data in AppData and imports earlier settings and control-binding backups into its own backup folder.

## v2.1.0 – 2026-11-25

- The Windows app is packaged with Electron Forge. The Go installer continues to handle installation and upgrades.
- The desktop app, installer, and Windows shortcuts display the SkyTune icon.
- Windows file properties show the SkyTune 2.1 version for the desktop app and installer.
- The Windows build can apply and verify timestamped signatures with a code-signing certificate or Microsoft Artifact Signing.

## v2.0.0 – 2026-11-24

- Flight Tests saves DevMode performance samples with aircraft, test conditions, notes and the graphics settings on disk. Compare saved tests by FPS, CPU and GPU timings, and changed graphics settings.
- Review a saved flight test’s graphics settings in the Optimiser before applying them again.
- Graphics Profiles moves named setups into the desktop app, with JSON import and export and compatibility with existing SkyTune profiles.
- AI Advisor can send a pasted DevMode sample to the Flight Tests form.
- Updated Windows setup and release artwork for SkyTune 2.0.

## v1.9.0 – 2026-11-24

- New Electron desktop interface and per-user Windows setup wizard built in Go, with an in-installer terms step, install progress and optional shortcuts.
- Trimline Engine previews, backs up, applies and verifies settings changes.
- The local AI Advisor ranks individual fixes and shows the limit and timings from a pasted DevMode FPS sample.
- Flight comparison shows changes in FPS and frame times between two pasted samples.
- AI Cleaner distinguishes temporary loading dips from persistent stutters and asks for clarification when symptoms are mixed. Cache suggestions show actual sizes and require confirmation to clear.
- Six Creator setups for MSFS 2024, including both EasyjetSimPilot choices, two MSFS Addons tiers, PC Guide and MerDeNomsX.
- Backup History compares and restores earlier settings directly in the desktop app. Saved profiles, control bindings and other classic features are available in Advanced tools.

## v1.7.0 – 2026-11-14 (EasyjetSimPilot presets)
Since-last-write, flight situations, profiles and checked restore stay. This version adds two built-in MSFS 2024 setups taken from settings EasyjetSimPilot showed on screen.

**Creator setup**
- **EasyjetSimPilot (MSFS 2024 SU7)** fills Step 3 with the video's graphics choices for every setting SkyTune can already write. Resolution and display mode are not changed.
- **EasyjetSimPilot - 8 GB VRAM** is the same list with three changes for an 8 GB card at 1080p: terrain detail 125 → 100, off-screen pre-caching High → Medium, and clouds Ultra → High. Texture resolution stays High, because SkyTune treats Ultra as the step that needs more than 8 GB.
- These setups appear only when the loaded file is MSFS 2024. They are hidden for MSFS 2020.
- The credit line is “Based on settings shown in EasyjetSimPilot's video”, with the video address. The creator has not endorsed SkyTune.
- A 240 Hz screen without variable refresh may need V-Sync or a frame cap. SkyTune does not change V-Sync. There is no frame-rate promise.
- Choosing a setup only prepares the list. **Yes, write** still asks, makes a backup and a review note, and a restore still checks the file. Saved profiles can be compared with either setup. Nothing is written until you confirm.
- Settings with no verified SkyTune control are left out: HDR10, exposure, V-Sync, Reflex, dynamic settings, depth of field, motion blur, particles, the variety and character-quality rows, and seatbelts.

**Also in 1.7.0**
- A sim-update check compares the file with SkyTune's last write, or the newest backup. When many known settings differ and the file is newer, Step 3 says the settings may have been reset. **Put my settings back** only fills the list. **Yes, write** still asks.
- **PC health** is read only: free space, GPU, video memory, RAM, page file, HAGS, Memory Integrity, and the main display's refresh rate. A missing reading stays Unknown. SkyTune does not change Windows. An 8 GB card gets a suggestion to consider the 8 GB creator setup, which is not selected for you. A screen faster than 144 Hz gets a note about V-Sync or a frame cap.
- **Control bindings** are copied only when Steam `inputprofile_` files are found under userdata for MSFS 2020 or 2024. Otherwise the row says Not found. The Microsoft Store cloud-save folder is not copied.
- SkyTune Pro, a separate build, adds **Test a change** and **Snapshot history**. The free build does not contain that code. The free window says those tools are available in SkyTune Pro, without a popup or a timer.

The Windows download includes an unsigned `SkyTune.exe`. Download it only from the official Flightsim.to page. Changing settings is at your own risk: SkyTune backs up your file before every write, and you should keep a copy of your own as well. Results depend on your hardware, so frame rates are not guaranteed. SkyTune is a free, independent community project, not affiliated with or endorsed by Microsoft or Asobo Studio.

## v1.6.0 – 2026-11-14 (since last write)
Flight situations, the local diagnostic, saved profiles, review notes and checked restore stay. This version shows what changed in the settings file after SkyTune last wrote it.

**Since last write**
- After a confirmed write or a checked restore, SkyTune remembers the known graphics settings. The note stays in SkyTune's own folder. It has no file path, no account name and no API key.
- Next time that file is opened, Step 3 says how many of those settings now differ, with the old and new labels. A busy airport, a goal, or a profile does not do this. This is only the difference from SkyTune's own last write.
- **Keep the sim's values** leaves those settings out of the next write. **Include them again** puts them back on the list. Neither one writes. **Yes, write** is still required, and **Cancel** still leaves the file alone.
- A last write for MSFS 2020 is not compared with an MSFS 2024 file, or the other way around.
- A stored note that contains a key, a path, or a setting SkyTune does not know is ignored.

The Windows download includes an unsigned `SkyTune.exe`. Download it only from the official Flightsim.to page. Rebuild with `source\build_exe.bat` if you want to compile it yourself.

## v1.5.0 – 2026-11-07 (flight situations, local diagnostic, in-window confirm)
Saved profiles, review notes and checked restore stay. This version adds a situation for the flight you are about to make, and a diagnostic note you save yourself.

**This flight**
- Choose **Busy airport**, **VFR scenery** or **Airliner cockpit**. Each one adjusts the change list and says what you give up.
- Busy airport lowers traffic and object distance unless you already set a traffic level. VFR raises terrain and trees only as far as video memory allows. Airliner cockpit sharpens instruments and simplifies clouds.
- Your smooth-edges and extra-frames choices are kept. Nothing is written until you confirm.

**Confirm in the window**
- **Optimise** and **Undo** no longer rely on a small popup in the simple view. A **Yes, write** or **Yes, restore** button appears, with **Cancel**.
- Cancel leaves the settings file unchanged. Yes writes, keeps a backup and a review note, and a restore checks the file. If that check fails, the previous file is put back.
- The backup copy is a normal read and write of the file. Python 3.12's file copy calls the Windows CopyFile2 function, and Wine aborts the program on that call instead of reporting an error, so a confirmed write never landed. The settings file is copied without that call.

**Diagnostic**
- **Save diagnostic…** writes a text file where you choose. It lists the detected hardware, sim edition, goal, preferences, profile names and backup count. Account names in paths are replaced with `<user>`. API keys are not included. SkyTune does not upload the file.

**Compare**
- In Saved profiles, **Compare** shows how a profile differs from the file that is loaded. It does not write.

The Windows download includes an unsigned `SkyTune.exe` built from this source. Verify you trust the download before you run it. Rebuild with `source\build_exe.bat` if you want to compile it yourself.

## v1.4.0 – 2026-11-07 (saved profiles, change review, checked restore)
One-click hardware tuning, cache cleanup, Update Cleanup and the offline assistant are unchanged. This release adds a way to keep a setup, see exactly what a backup would put back, and refuse a restore that does not check out.

**Saved profiles**
- **Saved profiles…** on Step 3 and in Advanced settings. Save the settings on screen under a name and an optional note. They are stored in `%APPDATA%\SkyTune\profiles` (Windows) or `~/SkyTune/profiles` (Linux), next to `state.json`.
- A profile does not store screen resolution, file paths, your user name, or an API key. Unknown keys and out-of-range values are dropped. At most 24 profiles.
- **Use** only prepares Step 3. **Import…** / **Export…** are JSON files. **Delete** does not touch the simulator.
- Optimise and Apply still ask **Yes** before writing. Choosing No writes nothing. A profile is not replaced by a fresh hardware check at the moment you confirm it.

**Review and restore**
- Each new backup gets a `.review.json` note beside it: which recognised settings changed, the old and new labels, and why (optimise, assistant, profile, manual apply, or restore). The note stores a content hash of that backup, not a path.
- **Review backups…** shows the saved note, or a live difference for backups made before 1.4.0.
- Restore asks with that difference, then copies the backup and reads the result. If the file does not match, the previous file is put back. A backup that does not parse is refused. A 2020/2024 mismatch is called out in the question.
- **Worse** after an assistant fix uses the same checked restore.
- Cache deletion is unchanged: it still asks, and it still only clears whitelisted cache folders you ticked.

Version info now says 1.4.0. New `tests/test_v140.py`. The test suite has 217 tests. The Flightsim.to download includes `SkyTune.exe`, built from this source with PyInstaller. It is not code-signed. Rebuild on Windows with `source\build_exe.bat` if you want to compile it yourself.

## v1.3.2 – 2026-10-23 (looks and speed)
**Looks**
- Cleaner dark theme on an even spacing grid: rounded cards, clearer section headers, consistent fonts and sizes, and a status bar at the bottom.
- Text and button colours meet WCAG AA contrast (4.5:1 for normal text). The blue accent is a little deeper so white text on it stays readable.
- Every button now has hover and pressed states. The **✈ Optimise my sim** button is bigger and stands out more.
- Small drawn icons, status chips (sim closed / running), and sharper text on high-DPI screens (per-monitor DPI aware on Windows). New, sharper app icon: anti-aliased, with every Windows size from 16 to 256 px.
- Checked for cut-off text at 1024×600, 1280×800, 1366×768 at 125 %, 1920×1080 and 144 DPI.

**Speed**
- More responsive: network, encoding and fuzzy-matching modules load only when first used.
- **Hardware check runs in the background** with a spinner, so the window never freezes. The result is remembered on this PC for 30 days, so the next start is instant. Click **Re-check** to run it again (for example after a new graphics card). A card you pick with *Wrong graphics card?* is remembered too.
- Cache scans and cache sizes run in the background. The *Clean up* tab measures cache folders only the first time you open it.
- The "is the sim running?" check takes one cheap process snapshot instead of starting `tasklist` every few seconds, and checks less often while SkyTune is minimised. Idle CPU use is much lower.
- Slightly smaller exe (about 0.3 MB less): unused Python modules (unit testing, documentation, compression formats, decimal maths and similar) are left out of the build. No UPX packing, as it often triggers antivirus false alarms.
- Auto-detect tuning is unchanged: no settings were found that clearly needed it. No new settings keys.
- Version info now says 1.3.2. New `tests/test_v132.py` (hardware cache, process snapshot, lazy imports, icons, colour contrast, background check); the test suite has 207 tests.

## v1.3.1 – 2026-10-23 (fixes from testing, multi-problem assistant, AI guide, polish)
- **Fix: truncated Tools buttons** ("Update Cleanu") at 1280×800, 1366×768 @125% and 1920×1080. The buttons now size to their text, and an automatic check confirms no button text is cut at 1024×600 → 1920×1080 and 100–150% scaling.
- **Advanced: readable IN FILE column**: -1 Off, 0 Low, 1 Medium, 2 High, 3 Ultra; FSRFG → AMD FSR; NONE → Off (every choice setting shows its label, not the raw code).
- **Advanced: frame-generation-only controls**: when Frame generation is Off, the frame multiplier is greyed out with a hint and is never written. Turning frame generation on enables it again (AMD FSR: 2x only; DLSS FG: 2x, or up to 4x on RTX 50).
- **In-app "How to use AI" guide**: open it from **? How to use AI** next to the AI checkbox or from *AI settings*. Explains that SkyTune works offline without a key, how to get and paste a key, optional base URL / model, that the provider bills usage (no prices), that the key stays on this PC, what is sent, and how to remove the key. Also added to the README.
- **Several problems at once**: the quick buttons (Stutters, Low FPS, Blurry, Pop-in, Crashes, After update) are now toggles, highlighted when selected, and combine with typed text. **Ask** gives one combined diagnosis (a cause line per problem) with one merged, de-duplicated, ranked fix list; each fix says which problems it helps with. AI mode sends all selected problems. **Start over** clears the selection. Nothing new is saved between runs.

### Polish ("make it better")
- (a) **Step bar**: a compact *1 Check my PC › 2 What matters most › 3 Optimise* bar stays visible at the top of the simple view; it highlights where you are, ticks finished steps, and jumps to a step when clicked.
- (b) **Sim running banner**: a friendly banner ("The sim is running…") with a **Check again** button. Optimise, Undo, Apply, Restore, Clear selected, Fix stutters and Update Cleanup are disabled while it shows, and their tooltip explains why.
- (c) **Plain summary after Optimise**: "✓ Done! Cloud quality High → Ultra, AI aircraft traffic Medium → Low and 3 more. Not happy? Click Undo." Hover for the full list.
- (d) **Shorter Advanced warning**: one plain sentence ("Close the sim before applying – changing graphics in its own menu can overwrite anything you set here."). The frame-generation details moved to the Frame generation side card.
- (e) **Cache list**: a clear "N items ticked · X to free" total and a one-line "Safe to clear" note. The *Choose caches…* window now sizes itself to fit (it scrolls on short screens, and Close is always visible).
- (f) **Consistent buttons, no cut-off text**: equal-width problem buttons, the preset row wraps on narrow windows, and the layout self-check now measures every button in the simple view, all Advanced tabs and the AI guide.
- Version info now says 1.3.1. The test suite has 178 tests.

## v1.3.0 – 2026-10-23 (easier to use, plus an assistant)
- **A simple 3-step view**: **Step 1 · Check my PC** (auto-detect, with *Details* and *Wrong graphics card?* links), **Step 2 · What matters most?** (goal) with an optional **Anything bothering you?** box, and **Step 3 · Optimise my sim**, which shows what will change. A big **✈ Optimise my sim** button and **↶ Undo** stay in a fixed footer.
- **A clear result line**: after applying, you see "✓ Done! Start the sim and fly. Not happy? Click Undo." instead of a pop-up. After Undo: "↶ Undone – your previous settings are back."
- **Assistant ("Anything bothering you?")**: type a problem in plain words (typos are OK) or use the quick buttons Stutters / Low FPS / Blurry / Pop-in / Crashes / After update. SkyTune shows:
  - the likely bottleneck, with a confidence label;
  - follow-up question chips and a short chat history;
  - ranked fixes, each with an impact badge (Big help / Helps / Small help) and a trade-off line;
  - **Use top fix** or **Use ticked fixes**. Nothing is written until **Optimise my sim**.
- **Understands the sim's own performance readout**: paste the MSFS 2024 dev-mode line ("Limited by Graphics Queue", GPU / main-thread ms, LOD factor 0.50). A measured limit beats guesses from symptoms. When the graphics card is the limit, only graphics-card fixes are offered. LOD readouts at 0.50 are explained as Dynamic Settings being at its floor. A real user report (RTX 3070 Ti, Ryzen 7 8700F, 1080p, A320neo V2 at EGLL: ~51 FPS, GPU-bound) is now a test case.
- **New problem type: "Slow after loading in"** (spawning, loading into an airport, the first minute). SkyTune explains that the dip is temporary (scenery streaming, shader compilation, especially after clearing caches or a driver or sim update, and rolling-cache fill). It suggests waiting a minute on the ground and says not to clear shader caches before every flight. It only offers to set terrain pre-caching to a sensible level and keep Terrain LOD within video memory. A crash during loading is not treated as a dip. A real user report (5.8 FPS while spawning at EGLL, then ~51) is a test case.
- Fix: when the sim's readout says the graphics card is the limit, processor-only fixes such as less AI traffic are never suggested, even if those settings are still high. If the graphics settings are already light, SkyTune says there's little left to trim. If you let SkyTune choose smoothing, it offers DLSS/FSR on Balanced instead. It no longer says "Try Fix stutters" in that case.
- Fix: the word "loading" alone no longer counts as pop-in, and "caches" no longer matches "crashes" as a typo.
- **Better / Same / Worse feedback**: after a flight, **Worse** restores the backup made before the fix and suggests the next fix.
- **Optional AI mode** (off by default, your own key): OpenAI-compatible (with a configurable base URL and model, so local servers work too) or Anthropic.
  - A privacy note lists exactly what is sent. No file paths, user names or add-on lists are sent.
  - Answers must be strict JSON. Only whitelisted settings and value ranges are accepted.
  - If the AI fails or times out, SkyTune falls back to its offline answer.
  - Keys are stored with Windows DPAPI where available. Otherwise they go in a plain file, with a clear warning. There's a **Remove key** button, and no key ships with SkyTune.
- **My preferences**: a collapsed section with a one-line summary for edge smoothing (TAA / DLSS / FSR), extra frames (frame generation) and traffic. Traffic now defaults to *SkyTune decides*. Your choices are never overridden unless your message to the assistant is about them.
- **Tools row**: **⚡ Fix stutters** and **↻ Update Cleanup**, each with a one-line explanation, plus *Choose caches…* and *Undo Update Cleanup* links.
- **Remembers your choices** between runs (goal, preferences, whether the section is open) in `%APPDATA%\SkyTune\state.json`.
- **Friendlier wording**: no jargon in the simple view ("Smooth edges", "Extra frames", "Ground sharpness at a distance"…), and tooltips explain the terms. Advanced settings is unchanged.
- Fixed: the simple view could fall back to one column after the assistant answered, when the scrollbar appeared, on Windows font metrics.
- Version info now says 1.3.0 / "SkyTune for MSFS 2020 and 2024". The test suite has 150 tests.

## v1.2.1 (base for v1.3.0)
- Supports MSFS 2020 and MSFS 2024 (Steam and MS Store/Xbox, with a choice when both are installed). Update Cleanup is limited to MSFS 2024.
- Traffic Off fix: Off writes `-1` and Low writes `0` for the supported traffic and people settings.
- Frame generation is Off by default. AMD FSR upscaling is offered.

## v1.0.0 – 2026-10-21 (initial release)
- **Simple view**: welcome with three steps, a **What matters most to you?** goal picker (Best visuals / Balanced / Smooth & steady), a big **Auto-detect & Optimise** button, a plain-English "What will change" summary, a big **Apply** button and **Undo (restore last backup)**. Manual presets (Performance / Balanced / Quality / Ultra+) are in Advanced settings.
- **Goals**: auto-detect combines your hardware score with your goal and explains the result in plain English. Smooth & steady lowers CPU-heavy settings and sets a frame-rate cap (`FrameLimiter`).
- **Traffic level**: one dropdown (Off / Low / Medium / High / Ultra) for all confirmed traffic types, never overridden by goals or presets; per-type controls in Advanced.
- **Fix stutters and Clean up caches**: one click clears the sim cache folder and the Windows, NVIDIA and AMD shader caches linked to stutters; a checklist with live sizes also covers the rolling cache (ROLLINGCACHE.CCC in the Steam roaming folder or Store LocalCache), scenery indexes and old crash reports. Unconfirmed items (tmcache, RAIDumps) and profile/aircraft/mission/WASM folders are never touched. Whitelisted folders only, protected folders never touched, locked files skipped, confirmation shows the total size, blocked while the sim runs.
- **Your choices**: Anti-aliasing (TAA / NVIDIA DLSS) and Frame generation (Off / AMD FSR 3 / NVIDIA DLSS FG) dropdowns. The default is TAA + AMD FSR 3, and presets and auto-detect always keep your choice. DLSS options are hidden when the detected GPU can't use them (DLSS FG needs RTX 40/50 + HAGS).
- **Sim status light**: green "Sim closed – safe to apply" or red "MSFS 2024 is running – close it first", refreshed every few seconds. Apply and Undo are blocked while the sim runs.
- **Hardware auto-detect**: GPU, VRAM (registry qwMemorySize), CPU, RAM and display. A documented scoring table picks a preset, and the reasoning is shown before anything is applied. Includes a Balanced variant tuned to stay above 30 FPS at busy airports on 8 GB GPUs.
- **Advanced settings**: every in-game setting (render scaling, upscaler modes, LODs, textures, clouds, shadows, effects, buildings and vegetation, traffic and people) plus beyond-menu values (terrain detail up to 800, object detail up to 400, 4096 shadows, shadow cascades, parallax distances). Screen resolution is only changed if you opt in.
- **Update Cleanup**: after a sim update – backs up UserCfg.opt, renames Community to Community-old (never deletes; found via InstalledPackagesPath), creates a fresh Community folder, asks whether to keep current graphics (default) or reset to safe defaults, clears stutter caches and rebuilds scenery indexes. All-or-nothing with rollback, logged, and **Undo Update Cleanup** with safe merging.
- **Safety**: a timestamped backup before every write, one-click Undo, and a parser that keeps the file byte-for-byte apart from the changed values. Steam settings file detected first, with MS Store/Xbox as fallback.
- **Works on any PC**: GPU tiers from GTX 900 / RX 400 to RTX 50 / RX 9000, Intel Arc, integrated and laptop chips (discrete preferred, virtual adapters ignored, unknown GPUs judged by VRAM); CPU tiers incl. hybrid and X3D. Layered detection (registry → PowerShell → WMIC → dxdiag, with time limits) and **Pick my GPU…** if nothing is found. Ultrawide/4K aware; DPI-aware, resizable, scrollable window.
- **Linux and Steam Deck (Proton)**: finds the MSFS 2024 prefix (app 2537590) in native, Flatpak and Snap Steam and all libraries; runs natively with Python + Tk or via protontricks-launch; Linux detection (/sys, lspci, /proc, xrandr) and Linux shader caches; Steam Deck profile.
- **Missing or damaged UserCfg.opt**: offers to restore a backup or explains how to let the sim write a fresh one. Non-UTF-8 bytes and non-ASCII paths preserved.
- **Small screens**: works at 1280×800 (Steam Deck), 1024×600 and 1366×768 at 125–150% scaling. Apply and Undo stay in a fixed footer, "What will change" scrolls on its own, the whole simple view scrolls, columns and header stack on narrow windows, the file path is shortened in the middle (full path on hover), and text wraps to the window width.
- Dark aviation-style interface, single-file `SkyTune.exe` with embedded icon and version info.

28 November 2026 — saved drafts, cleanup review and setup progress (still v3.0.0)
- Added Save draft for separate PC/VR display and graphics choices, persisted in AppData and shared with the integration candidate.
- Added Saved drafts and a Home continuation panel, restart recovery and explicit review when simulator settings changed on disk.
- Reading current controls now keeps staged choices; display choices survive page and scope changes. Applied selections are removed from the saved draft while unselected choices stay available.
- Added cleaner symptom shortcuts, selected-only review, Keep all caches, estimated selected space and concrete rebuild/shared-cache effects before deletion.
- Installer progress now follows real downloaded bytes, expanded bytes and verified files, without a backwards jump between app installation and NR preparation. Skipping NR leaves the app installed with a clear manual guide.


2 December 2026 — copyright notice (still v3.0.0)
- Added copyright notices for Sierra Originals to source packages, visible desktop/EFBx credits, the local website, terms and Windows app/setup metadata. Third-party notices remain unchanged.


2 December 2026 — SkyTune YouTube channel (still v3.0.0)
- Updated the desktop YouTube button, Quick jump, local website, terms, EFBx publisher link and current documentation to https://www.youtube.com/@SkyTuneMSFS. Sierra Originals remains the creator and copyright holder.
