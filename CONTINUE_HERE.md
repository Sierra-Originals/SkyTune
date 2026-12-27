# SkyTune — continuation handover

Written 2026-12-26. Repo: `C:/Users/viper/.abacusai-bot/session-home/SkyTune`
(origin `https://github.com/Sierra-Originals/SkyTune`, branch `feature/game-readiness-check`,
PR **#8**). Last commit: `e2bcce5` "Add game tuning profiles and move creator setups to their own page".

## Environment facts (do not rediscover)

- Shell is busybox `ash` on Windows. No `python3`, no `gh`, no `nohup`. Use `python`,
  `node`, `npm`, `git`, `curl`. Paths are native (`C:/Users/...`), `/tmp` is `$TMPDIR`.
- GitHub access: `GH_TOKEN` env var + REST API (`https://api.github.com/repos/Sierra-Originals/SkyTune`).
  `git push origin` fails auth — push with
  `git push -q "https://x-access-token:$GH_TOKEN@github.com/Sierra-Originals/SkyTune.git" feature/game-readiness-check`.
  Never print the token.
- Tests: `cd source && python tests/run_release_checks.py` → **174 tests, 2 skipped, OK**.
  (Full `unittest discover` has 19 pre-existing failures on older modules; ignore those.)
- JS syntax check: `node --check desktop/renderer.js desktop/gameprofiles.js` (from `source/`).
- Installed app copy: `C:/Users/viper/AppData/Local/Programs/SkyTune` (still **3.4.0**).
  `.skytune-install.json` holds `install_id I6BD2O5YHMLN2JRY2ZI3CGNENT`, `terms_version 2.0`.
- Latest GitHub release: `v3.4.0`. Version in source is now **3.5.0**.
- Tools: Go 1.27.4 (`C:/Program Files/Go/bin/go.exe`), Node 26.15.1, npm 11.21.3,
  PyInstaller 6.22.3, fonttools 4.69.1, Pillow 13, numpy 2.5.5, ffmpeg 9.1, yt-dlp 2026.12.12.
  ffmpeg: `C:/Users/viper/AppData/Local/Microsoft/WinGet/Packages/Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-9.1-full_build/bin/ffmpeg.exe`.

## What exists now (all on the branch, all committed)

### 3.5.0 feature work
- **Game readiness check** — `source/trimline_games.py` (`READINESS_STATES`, `graphics_api`, `readiness_checks`),
  `TrimlineEngine.game_readiness` + `"game_readiness"` command, `main.cjs` `gameReadiness`,
  `experience.js` overview pane, `tests/test_games.py`.
- **Per-game workflow + shortcuts** — `STAGES`, `next_step`, `workflow`, `game_workflow`;
  Home workflow card `#home-workflow-*`; `#shortcuts-dialog`, `SHORTCUTS`, `renderShortcuts()`,
  Ctrl+/ Ctrl+Shift+G/O/T.
- **In-app updater** — `source/trimline_app_updates.py` (`GITHUB_RELEASES`, `INSTALLER_NAME = "SkyTuneSetup.exe"`,
  `AppUpdates.update_plan/download_update/install_update`, `is_installer_url` allowlist),
  `tests/test_app_updates.py` (5 tests), `<dialog id="app-update-dialog">` in the renderer.
  Safety: only installs into a real SkyTune Setup folder, needs matching `version` + `terms_version`,
  URL allowlisted, pre-releases ignored.
- **Christmas theme** — seasonal CSS, `christmasSeason()`, `applySeason()`, `localStorage 'skytune-season'`.
- **Design** — SkyTune's own 3.4 design: wing logo, single sidebar, navy and teal palette. Logo files are the v3.4.0 originals:
  `source/assets/app.png`, `app.ico`, `source/desktop/app.png`, `source/wizard/assets/app.ico`.
  Do not base SkyTune's layout, logo, themes or wording on another app.
- **Game Tuning Profiles** (new, this session) — `source/trimline_profiles.py`
  (`INGAME_FIELDS`, `PRESETS` competitive/balanced/cinematic/laptop/streaming, `DRIVER_SETTINGS`,
  `preset_list`, `driver_choices_for_profile`, `plan_game`, `change_rows`, `save_profile`,
  `list_profiles`, `delete_profile`, `display_advice`, `game_display_advice`).
  Engine commands: `game_profiles`, `game_profile_preview`, `game_profile_apply`,
  `game_profile_save`, `game_profile_delete`. IPC: `gameProfiles`, `reviewGameProfile`,
  `applyGameProfile`, `saveGameProfile`, `deleteGameProfile`.
  UI: `#gameprofiles` section + `source/desktop/gameprofiles.js` (nav: **Game Tuning Profiles**).
  `tests/test_game_profiles.py` (6 tests).
- **NVIDIA per-game driver fix** — `trimline_nvidia.py`: `open_session(session, edition, executable=None)`
  helper; `DriverSession(None, executable=...)`; `NvidiaControls.apply_profile(review)` re-checks the
  snapshot and writes a recovery JSON before `driver.save()`.
- **Creator Setups moved to their own page** — `#creator-panel` and the old modal removed from the
  Optimiser; new `#creators` section (nav: **Creator Setups**) with picker, searchable library,
  review table and Apply. Renderer vars `creatorEdition`, `creatorPreview`; `previewCreator()`.
  The Optimiser now always uses the hardware recommendation.

## Open work (in order)

1. **Rebuild + install 3.5.0** (everything needed is already scripted below).
2. **Upload the build to GitHub** (release `v3.5.0`, asset `SkyTuneSetup.exe`).
3. **SkyTune font** — fonttools 4.69.1 is installed; no font file made yet. Plan: derive from
   Montserrat (present in `C:/Windows/Fonts`: Montserrat Regular/Medium/SemiBold/Bold) by renaming
   the family to "SkyTune" and adding the teal ST glyph treatment; output `.ttf`/`.otf` + a
   `@font-face` for the app and a copy for CapCut.
4. **CapCut template** — a real CapCut draft folder (Windows CapCut 9.7.1, `new_version 191.0.0`,
   fps 30, 1920×1080, `draft_content.json` + `draft_meta_info.json` + `draft_settings` + `Resources/`),
   navy `#0d1524`/teal title card matching the intro, **native text materials** (not baked pixels)
   with the SkyTune font, plus `assets/music.wav` as an audio track, so each video is editable.
   Reference draft to copy the schema from:
   `$LOCALAPPDATA/CapCut/User Data/Projects/com.lveditor.draft/A320 Aviation Trailer Template`.
5. Small cleanup: stray indented comment in `trimline_app_updates.py` inside `check()`'s urlopen block.

## Build / install commands (proven this session)

```sh
cd C:/Users/viper/.abacusai-bot/session-home/SkyTune/source
# 1. engine exe
python -m PyInstaller --onefile --console --noupx --name Trimline --icon assets/app.ico --noconfirm trimline_engine.py
# 2. electron shell (no electron dist needed; cached zip is used)
cd desktop && npm ci --ignore-scripts
SKYTUNE_FORGE_ENGINE=<dir with Trimline.exe> \
SKYTUNE_FORGE_OUT=../dist/forge-tmp/desktop \
SKYTUNE_ELECTRON_ZIP_DIR=<dir holding electron-v45.4.1-win32-x64.zip> \
  npm run package -- --platform=win32 --arch=x64
#    cached zip: $LOCALAPPDATA/electron/Cache/63946acb.../electron-v45.4.1-win32-x64.zip
# 3. copy vendor/presentmon/PresentMon.exe + LICENSE.txt, plus SkyTuneCapture.exe and
#    SkyTuneUninstall.exe from the existing install, into the packaged folder
# 4. payload
python package_desktop.py     # -> dist/forge-tmp/payload/SkyTune.zip, then copy to wizard/payload/SkyTune.zip
# 5. installer
cd wizard && go build -buildvcs=false -trimpath -ldflags "-s -w -H=windowsgui" \
  -o ../dist/forge-tmp/SkyTuneSetup.exe .
```
Install over the user's copy only after asking: run `SkyTuneSetup.exe /S /D=C:\Users\viper\AppData\Local\Programs\SkyTune`.

## Intro video project (separate, done)

`C:/Users/viper/.abacusai-bot/session-home/skytune-intro` — HyperFrames 0.10.68 project.
`index.html` (8 s, `--ground: #0d1524`), `compositions/hook.html` (0–4.4 s) and
`compositions/endcard.html` (4.4–8 s), `assets/skytune-mark.png`, `assets/music.wav`
(original 8 s score, 120 bpm A minor, made by `tools/make_music.py`). Output `out/skytune-intro.mp4` (8 s, 1080p30, h264+aac).
Commands: `node "C:/Users/viper/.agents/skills/hyperframes/scripts/plugin-cli.mjs" lint|check --json|snapshot|render`
(run from the project folder).

## Gotchas learned the hard way

- `run_release_checks.py` is the source of truth, not `unittest discover`.
- GSAP in HyperFrames: only transform/opacity/filter — `top` triggers `gsap_non_transform_motion`.
- A HyperFrames render can die with exit code `1073807364` and leave
  `out/.skytune-intro.hf-transaction-*`; delete that stale dir and re-render.
- `renderer.js` uses `el('id')`, `perform(fn, label)`, `message(text)`, `navigate(page)`,
  `showPage(page)` (page list must include the new page name), `refreshPageData()`.
- Engine methods are snake_case, IPC names camelCase, writes go through `request(name, params, true)`.
- The UI has **never** been visually verified in a running Electron window — only tests + `node --check`.
  Say so; don't claim a page is visibly working.
