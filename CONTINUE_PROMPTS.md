# SkyTune — prompts + files for another AI

Copy the block for the task you want, paste it into the other AI **with the file list under it**.
Everything is already on disk; the other AI only needs these paths and the repo.

Repo root: `C:/Users/viper/.abacusai-bot/session-home/SkyTune`
Branch: `feature/game-readiness-check` · PR #8 · last commit `82ad9ee`

---

## 0. Master prompt (paste first — gives the other AI the whole picture)

```
You are continuing work on SkyTune, a Windows desktop app (Electron + Python engine) that tunes
Microsoft Flight Simulator and PC games. The repo is at
C:/Users/viper/.abacusai-bot/session-home/SkyTune on branch feature/game-readiness-check (PR #8,
origin Sierra-Originals/SkyTune). Read CONTINUE_HERE.md in the repo root first: it lists the
environment, what already exists, the exact build commands and the gotchas.

Rules that must not be broken:
- Never touch game/simulator files for a theme or UI change.
- source/assets/app.png must stay exactly 256 px (tests/test_v132.py::AppIcon.test_png_logo).
- source/tests/run_release_checks.py is the source of truth for tests (currently 174 tests,
  2 skipped, OK). Ignore the 19 pre-existing failures under full unittest discover.
- Writes to user files always go through a preview/review token, then a recovery record, then save.
- Push with: git push -q "https://x-access-token:$GH_TOKEN@github.com/Sierra-Originals/SkyTune.git" feature/game-readiness-check
  (plain git push fails auth). Never print the token.
- The Electron UI has never been visually verified — only tests and node --check. Say so; do not
  claim a page is visibly working.
- Engine methods snake_case, IPC names camelCase, renderer helpers: el('id'), perform(fn, label),
  message(text), navigate(page), showPage(page), refreshPageData().

Work in small steps, run `cd source && python tests/run_release_checks.py` after each change, and
commit + push when green.
```

---

## 1. Prompt: rebuild, install and upload 3.5.0

```
Task: build SkyTune 3.5.0 and publish it.

1. In C:/Users/viper/.abacusai-bot/session-home/SkyTune/source run the five build steps from
   CONTINUE_HERE.md ("Build / install commands"): PyInstaller Trimline.exe, electron-forge package
   with SKYTUNE_FORGE_ENGINE / SKYTUNE_FORGE_OUT / SKYTUNE_ELECTRON_ZIP_DIR (the cached zip is
   $LOCALAPPDATA/electron/Cache/63946acb.../electron-v45.4.1-win32-x64.zip), copy PresentMon.exe,
   SkyTuneCapture.exe and SkyTuneUninstall.exe, stage the payload with package_desktop.py into
   wizard/payload/SkyTune.zip, then go build the installer into dist/forge-tmp/SkyTuneSetup.exe.
2. Confirm the packaged resources/app/package.json says version 3.5.0 and the installer exists.
3. Ask me before installing; then run SkyTuneSetup.exe /S /D=C:\Users\viper\AppData\Local\Programs\SkyTune
   and verify .skytune-install.json now says 3.5.0.
4. Upload to GitHub: create release v3.5.0 on Sierra-Originals/SkyTune and attach
   SkyTuneSetup.exe (the in-app updater looks for exactly that asset name at
   https://github.com/Sierra-Originals/SkyTune/releases/download/v3.5.0/SkyTuneSetup.exe).
5. Commit the rebuilt wizard/payload/SkyTune.zip and any version bumps, push, and update PR #8.
```

Files: `CONTINUE_HERE.md`, `source/build_desktop.ps1`, `source/package_desktop.py`,
`source/desktop/forge.config.cjs`, `source/wizard/install.go`, `source/trimline_app_updates.py`.

---

## 2. Prompt: the SkyTune font

```
Task: make SkyTune's own typeface and use it in the app and in CapCut.

- fonttools 4.69.1 is installed (python -m fontTools). Base: Montserrat SemiBold/Bold from
  C:/Windows/Fonts (Montserrat-Regular/Medium/SemiBold/Bold.ttf). Derive a family named
  "SkyTune" — rename the family/full/PostScript names, keep the licence notice, add the teal ST
  treatment used by the logo where it fits.
- Deliver: SkyTune-Regular.ttf and SkyTune-Bold.ttf in source/assets/fonts/, an @font-face block
  in source/desktop/style.css (family "SkyTune Display" for headings, "SkyTune" for body),
  and copies in a fonts/ folder for CapCut.
- Keep the existing fallback stack so the app still renders if the font is missing.
- Add a test that both files exist, load with fontTools, and report the expected family name.
- Then run the release checks and commit.
```

Files: `source/desktop/style.css`, `source/assets/`, `source/tests/run_release_checks.py`.

---

## 3. Prompt: the CapCut template

```
Task: build a reusable CapCut draft template for every SkyTune video.

Target: Windows CapCut 9.7.1 draft format. Copy the schema from the reference draft at
$LOCALAPPDATA/CapCut/User Data/Projects/com.lveditor.draft/A320 Aviation Trailer Template
(draft_content.json, draft_meta_info.json, draft_settings, Resources/, new_version 191.0.0,
fps 30, canvas 1920x1080, duration in microseconds).

Content: the same title card as C:/Users/viper/.abacusai-bot/session-home/skytune-intro
(navy #0d1524 ground, teal accent #7de3cc, the ST tile assets/skytune-mark.png, the two-tone
wordmark "Sky" + "Tune", the subtitle "— Flight sim graphics, tuned"), 8 seconds, with:
- the wordmark and subtitle as NATIVE text materials (editable in CapCut, not baked pixels)
  using the SkyTune font files, font_path pointing inside Resources/Font/;
- assets/music.wav as an audio track on its own track;
- the ST tile as an image segment on a video track;
- clearly named tracks so a user can swap text per video.
Write it with a Python script (source/tools/make_capcut_template.py) that emits the draft folder,
and document where to drop it in README/CONTINUE_HERE.md. Verify by parsing the emitted JSON
back and asserting tracks, segments, text materials and font paths.
```

Files: `skytune-intro/compositions/hook.html`, `skytune-intro/compositions/endcard.html`,
`skytune-intro/assets/skytune-mark.png`, `skytune-intro/assets/music.wav`,
`skytune-intro/tools/make_music.py`.

---

## 4. Prompt: cleanup + PR hygiene

```
Task: tidy the branch. Fix the stray indented comment inside check()'s urlopen block in
source/trimline_app_updates.py, re-run source/tests/run_release_checks.py, check the
release-checks GitHub Actions run for the latest commit via the API, and update PR #8's body
with the current state.
```

---

## Files the other AI should read (all absolute paths)

Core app
- `C:/Users/viper/.abacusai-bot/session-home/SkyTune/CONTINUE_HERE.md`  ← start here
- `.../SkyTune/CONTINUE_PROMPTS.md` (this file)
- `.../SkyTune/CHANGELOG.md`
- `.../SkyTune/source/trimline_engine.py` — engine + command allowlist
- `.../SkyTune/source/trimline_profiles.py` — game tuning profiles (presets, saved profiles, advice)
- `.../SkyTune/source/trimline_nvidia.py` — driver read/write, open_session(), apply_profile()
- `.../SkyTune/source/trimline_games.py` — game library, readiness checks
- `.../SkyTune/source/trimline_app_updates.py` — in-app updater
- `.../SkyTune/source/msfs_tweaker.py` — MSFS settings, VERSION = "3.5.0"
- `.../SkyTune/source/desktop/main.cjs` — IPC handlers (incl. gameProfiles/reviewGameProfile/applyGameProfile)
- `.../SkyTune/source/desktop/preload.cjs` — exposed API names
- `.../SkyTune/source/desktop/index.html` — pages: #optimiser, #gameprofiles, #creators, #profiles
- `.../SkyTune/source/desktop/renderer.js` — showPage list, creator page, previewCreator()
- `.../SkyTune/source/desktop/gameprofiles.js` — Game Tuning Profiles UI
- `.../SkyTune/source/desktop/style.css` — theme + new page styles

Tests
- `.../SkyTune/source/tests/run_release_checks.py`
- `.../SkyTune/source/tests/test_game_profiles.py`
- `.../SkyTune/source/tests/test_app_updates.py`
- `.../SkyTune/source/tests/test_games.py`

Build
- `.../SkyTune/source/package_desktop.py`, `.../SkyTune/source/desktop/forge.config.cjs`,
  `.../SkyTune/source/wizard/install.go`, `.../SkyTune/source/build_desktop.ps1`

Brand + video
- `.../skytune-intro/index.html`, `.../skytune-intro/compositions/hook.html`,
  `.../skytune-intro/compositions/endcard.html`, `.../skytune-intro/assets/music.wav`,
  `.../skytune-intro/tools/make_music.py`, `.../skytune-intro/out/skytune-intro.mp4`
- Logo generator: `C:/Users/viper/AppData/Local/Temp/iconwork7/make11.py`
  (copies: `.../SkyTune/source/assets/app.png` 256 px, `app.ico`, `app_512.png`,
   `.../SkyTune/source/desktop/app.png` 1024 px)
