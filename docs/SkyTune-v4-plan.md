# SkyTune v4 — product plan

SkyTune v4 is the "flight sim performance desk" release: one place to find a game, measure it, change one thing, compare the result, and keep a way back. It keeps the OptiShade-style rail + side panel + main layout and the Sierra Originals brand, and turns the existing tools into a guided, trustworthy workflow.

## Principles

- **Measure before changing.** Every recommendation starts from a saved baseline.
- **One change at a time.** The app should make the next single change obvious.
- **A way back.** Backups, recovery and undo stay visible, not buried.
- **No background service.** Nothing runs unless the user opens SkyTune or starts a capture.
- **Brand first.** SkyTune and Sierra Originals identity, not a clone of another launcher.
- **Works offline.** Local analysis and local profiles work without an account or network.

## What is already in 3.6

- OptiShade-style icon rail, section side panel and main content area.
- Home dashboard with greeting, simulator checks, hardware panel, recent changes and in-game bar.
- Game Library with cover art, readiness status, game hero, tabs and "What SkyTune does in this game".
- SkyTune Capture, Bottleneck Finder, NVIDIA driver profiles, game tuning profiles, backups and recovery.
- MSFS tools: Simulators, Pre-flight, Optimiser, Graphics Profiles, Creator Setups, Flight Tests, Session Journal, AI Advisor, AI Cleaner, Update Cleaner, MSFS NVIDIA, Backup History, Tools & Help, Advanced Tuning.
- In-game capture menu with Insert and Ctrl+Shift+O.
- Themes: Graphite, Plum, Pearl, AirborneGeek and Sierra (teal/blue brand theme); Christmas look; subtle motion; start page.
- App update checker and support report.

## v4 feature set

### P0 — the core v4 story

1. **Performance Dashboard**
   - New `Performance` page in the rail.
   - Live FPS, 1% low, frame time and a rolling frame-time graph for the selected game or simulator.
   - One-click "Record baseline" and "Record after" buttons that reuse SkyTune Capture.
   - Recent tests, bottleneck summary and a "what changed" card.
   - Implementation: reuse `frameGraph`, `gameMetrics`, `gameDesk.tests` and the capture APIs; add a `performance` page and a small live-data bridge from the capture hook.

2. **Guided Tuning Wizard**
   - A step-by-step flow: choose game → record baseline → pick one suggested change → preview → apply → repeat the same scene → compare.
   - Shows one recommendation at a time with a plain-English reason and a "why this?" link.
   - Saves the result as a game tuning profile.
   - Implementation: extend the Home workflow cards and the game Overview "next session" panel into a shared wizard state machine; reuse the existing capture, driver preview/apply and comparison APIs.

3. **Readiness 2.0**
   - Readiness status on every game card and Home game card (done in the current branch).
   - "Check all games" action on the Games page.
   - Clear warnings for protected/anti-cheat games and missing executables.
   - Persist the last readiness result per game so the status survives a restart.
   - Implementation: extend `gameDesk.readinessByGame`, add a bulk check action and a small persisted cache in AppData.

### P1 — the features that make v4 feel complete

4. **Game Library 2.0**
   - Cover art, store/DirectX badges and feature chips on each game row.
   - Filter pills: All, Ready, Needs you, Favourites.
   - Search and sort (recent, name, readiness).
   - "Set up" action that opens the game's Overview with the next step highlighted.
   - Implementation: extend `games.js` and the Games page; keep the side panel list as the quick switcher.

5. **In-game overlay 2.0**
   - Live FPS and frame-time readout in the overlay.
   - Quick "Baseline" and "After" capture buttons, plus the existing Start now / Cancel / Hide.
   - Compact mode for small screens and a "saved" confirmation.
   - Implementation: extend the C++ hook/injector overlay and the IPC messages; keep Insert and Ctrl+Shift+O.

6. **Profile sharing**
   - Export a game tuning profile as a `.skytune` file and import one from a friend.
   - A share code that copies a compact profile summary to the clipboard.
   - A "Community" tab for imported profiles, kept separate from local profiles.
   - Implementation: extend the existing profile export/import; no server required.

7. **Auto-update and What's new**
   - Check for updates on launch (with an opt-out in Settings).
   - Download, verify and install on restart.
   - A "What's new" dialog after an update, with a link to the trailer.
   - Implementation: extend the existing update checker in `main.cjs`; add a `whats-new` dialog and a Settings toggle.

### P2 — polish and delight

8. **Theme editor**
   - Custom accent colour, background tint and density (comfortable / compact).
   - More built-in themes, including a Sierra Originals teal theme and a Christmas theme.
   - Implementation: CSS variables + Settings UI; store in localStorage.

9. **Performance presets**
   - One-click "Best visuals", "Balanced" and "Smooth & steady" presets with hardware-aware recommendations.
   - Preview before applying, with a backup and undo.
   - Implementation: reuse the Optimiser and tuning preferences; add preset cards to Home and Optimiser.

10. **Trailer and onboarding**
    - Embed the SkyTune trailer in the welcome guide and the About panel.
    - Update the product tour with the v4 workflow and the in-game menu.
    - Add a "Watch the trailer" button on Home.
    - The 45-second brand trailer is already rendered at `youtube-kit/video/skytune-trailer-brand.mp4` with "Epic Trailer" by Rafael Krux (CC BY 4.0).
    - Implementation: local MP4 in `source/desktop/media/` and a dialog player; no external network required.

## Release milestones

- **4.0** — Performance Dashboard, Guided Tuning Wizard, Readiness 2.0, Game Library 2.0, Auto-update/What's new.
- **4.1** — In-game overlay 2.0, Profile sharing, Theme editor.
- **4.2** — Performance presets, Trailer/onboarding, community profile gallery.

## Non-goals

- No background service, tray app or scheduled task.
- No kernel driver, anti-cheat bypass or game-file modification without a backup.
- No telemetry without explicit consent.
- No account requirement for local features.

## Success measures

- Time to first saved baseline.
- Percentage of users who complete a baseline → change → compare loop.
- Crash-free sessions and update adoption.
- Trailer views, click-through rate and channel subscribers.
- Support reports per 100 installs.

## Release checklist

- [ ] Release checks (`python tests/run_release_checks.py`) and Go tests pass.
- [ ] Installer built and installed over the previous version with AppData preserved.
- [ ] Trimline Engine connects on launch.
- [ ] Changelog and README updated.
- [ ] YouTube trailer, thumbnail, description and pinned comment updated.
- [ ] Screenshots refreshed for the store and README.
