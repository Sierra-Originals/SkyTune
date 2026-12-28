const { app, BrowserWindow, dialog, ipcMain, session, shell, globalShortcut } = require('electron');
const { spawn } = require('node:child_process');
const { mkdirSync, existsSync } = require('node:fs');
const { writeFile } = require('node:fs/promises');
const { createInterface } = require('node:readline');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { installGpuRecovery } = require('./gpu-recovery.cjs');

const index = path.join(__dirname, 'index.html');
const rendererURL = pathToFileURL(index).href;
const goals = ['Best visuals', 'Balanced', 'Smooth & steady'];
const pending = new Map();
const knownPaths = new Set();
const knownGames = new Set();
const creators = new Map();
let engine;
let window;
let requestId = 0;
let settingsReview;
let cacheReview;
let backupReview;
let updateReview;
let communityReview;
let nvidiaReview;
let gameDriverReview;
let gameProfileReview;
let writing = false;

function executable(name) {
  return path.join(process.resourcesPath, 'trimline', name);
}

function startEngine() {
  const python = !app.isPackaged && (process.env.SKYTUNE_DEV_PYTHON || 'python');
  const binary = python || executable('Trimline.exe');
  const args = python ? ['-u', path.join(__dirname, '..', 'trimline_engine.py')] : [];
  const processHandle = spawn(binary, args, { windowsHide: true, stdio: ['pipe', 'pipe', 'ignore'] });
  const replies = createInterface({ input: processHandle.stdout });
  replies.on('line', (line) => {
    let reply;
    try { reply = JSON.parse(line); } catch { return; }
    const request = pending.get(reply.id);
    if (!request) return;
    pending.delete(reply.id);
    clearTimeout(request.timer);
    if (reply.error) request.reject(new Error(reply.error));
    else request.resolve(reply.result);
  });
  const disconnect = (error) => {
    if (engine !== processHandle) return;
    engine = null;
    processHandle.stdin?.destroy();
    replies.close();
    processHandle.stdout?.destroy();
    settingsReview = cacheReview = backupReview = updateReview = communityReview = nvidiaReview = null;
    gameDriverReview = null;
    if (window && !window.isDestroyed()) window.webContents.send('skytune:engineState', { connected: false });
    for (const request of pending.values()) {
      clearTimeout(request.timer);
      request.reject(error);
    }
    pending.clear();
  };
  processHandle.once('error', () => disconnect(new Error('Could not start Trimline Engine. Run SkyTune Setup to repair the installation.')));
  processHandle.once('exit', () => disconnect(new Error('Trimline Engine closed. Try the operation again.')));
  processHandle.stdin.on('error', () => disconnect(new Error('Trimline Engine connection closed. Try again.')));
  engine = processHandle;
  return processHandle;
}

function request(action, params = {}, mutation = false) {
  const backend = engine || startEngine();
  const id = ++requestId;
  return new Promise((resolve, reject) => {
    // Writes are allowed to finish before the window can close.
    const timer = mutation ? undefined : setTimeout(() => {
      pending.delete(id);
      reject(new Error('Trimline Engine took too long. Try again.'));
    }, 90_000);
    pending.set(id, { resolve, reject, timer });
    backend.stdin.write(JSON.stringify({ id, action, params }) + '\n');
  });
}

function requirePath(file) {
  if (!knownPaths.has(file)) throw new Error('Choose a simulator settings file first.');
  return file;
}

function requireGame(id) {
  if (!knownGames.has(id)) throw new Error('Choose a game from the library first.');
  return id;
}

async function confirmWrite(title, message, detail, operation) {
  if (writing) throw new Error('SkyTune is already writing changes.');
  writing = true;
  try {
    const { response } = await dialog.showMessageBox(window, {
      type: 'warning', title: 'SkyTune', message, detail, buttons: ['Cancel', title], defaultId: 0, cancelId: 0,
    });
    return response === 1 ? await operation() : { cancelled: true };
  } finally {
    writing = false;
  }
}

const commands = {
  async gameLibrary() {
    const result = await request('game_library');
    knownGames.clear();
    for (const row of result.items) knownGames.add(row.id);
    return result;
  },
  discoverGames: () => request('game_discover'),
  async addGame(steamId = '') {
    const steam = steamId ? await request('game_steam_folder', {steam_id: steamId}) : null;
    const result = await dialog.showOpenDialog(window, {title: 'Choose the game executable used during gameplay',
      defaultPath: steam?.folder, properties: ['openFile'], filters: [{name: 'Windows game', extensions: ['exe']}]});
    if (result.canceled) return {cancelled: true};
    const game = await request('game_add', {exe: result.filePaths[0], name: steam?.name || '', steam_id: steamId}, true);
    knownGames.add(game.id);
    return game;
  },
  updateGame: (id, name, notes, favourite) => request('game_update', {item_id: requireGame(id), name, notes, favourite}, true),
  removeGame: id => confirmWrite('Remove game', 'Remove this game from SkyTune?',
    'The game, its settings and saved benchmark files are kept.', async () => {
      const result = await request('game_remove', {item_id: requireGame(id)}, true); knownGames.delete(id); return result;
    }),
  async launchGame(id) {
    const target = await request('game_target', {item_id: requireGame(id)});
    if (/^[0-9]+$/.test(target.steam_id)) return shell.openExternal('steam://rungameid/' + target.steam_id);
    await new Promise((resolve, reject) => {
      const child = spawn(target.exe, [], {cwd: target.folder, detached: true, stdio: 'ignore'});
      child.once('spawn', () => {child.unref(); resolve();});
      child.once('error', () => reject(new Error('Windows could not start the game. Open it from its usual launcher.')));
    });
    return {launched: true};
  },
  async openGameFolder(id) {
    const target = await request('game_target', {item_id: requireGame(id)});
    const error = await shell.openPath(target.folder);
    if (error) throw new Error('Windows could not open the game folder.');
  },
  gameBenchmarks: id => request('game_benchmarks', {item_id: requireGame(id)}),
  gameReadiness: id => request('game_readiness', {item_id: id ? requireGame(id) : null}),
  gameWorkflow: (id, first, second) => request('game_workflow', {item_id: requireGame(id), first_id: first || null, second_id: second || null}),
  findGameBottleneck: (id, run, target, limiter) => request('game_bottleneck', {item_id: requireGame(id), run_id: run, target_fps: target, limiter}),
  async exportGameBottleneck(id, run, target, limiter) {
    const report = await request('game_bottleneck', {item_id: requireGame(id), run_id: run, target_fps: target, limiter});
    const result = await dialog.showSaveDialog(window, {title: 'Export bottleneck report', defaultPath: 'SkyTune-bottleneck-report.txt',
      filters: [{name: 'Text report', extensions: ['txt']}]});
    if (result.canceled) return {cancelled: true};
    await writeFile(result.filePath, report.text, {encoding: 'utf8'}); return {saved: true};
  },
  startGameCapture(id, seconds, settings, elevated = false) {
    const params = {item_id: requireGame(id), seconds, settings, elevated};
    if (elevated) return confirmWrite('Request recording permission', 'Allow this timed recording to request Windows administrator permission?',
      'Only the bundled performance recorder runs with this permission. SkyTune and the game keep their normal permissions.',
      () => request('game_capture_start', params));
    return request('game_capture_start', params);
  },
  saveGameBenchmark: (id, token, name, scene, settings) => request('game_benchmark_save', {item_id: requireGame(id), token, name, scene, settings}, true),
  compareGameBenchmarks: (id, first, second) => request('game_compare', {item_id: requireGame(id), first_id: first, second_id: second}),
  async exportGameComparison(id, first, second) {
    const report = await request('game_report', {item_id: requireGame(id), first_id: first, second_id: second});
    const result = await dialog.showSaveDialog(window, {title: 'Export game comparison', defaultPath: 'SkyTune-game-comparison.txt',
      filters: [{name: 'Text report', extensions: ['txt']}]});
    if (result.canceled) return {cancelled: true};
    await writeFile(result.filePath, report.text, {encoding: 'utf8'}); return {saved: true};
  },
  gameProfiles: () => request('game_profiles'),
  saveGameProfile: profile => request('game_profile_save', { profile }, true),
  deleteGameProfile: profileId => request('game_profile_delete', { profile_id: String(profileId || '') }, true),
  reviewGameProfile: (id, options = {}) => {
    gameProfileReview = null;
    if (!options || typeof options !== 'object' || Array.isArray(options)) throw new Error('Choose a game profile to review.');
    const params = { item_id: requireGame(id) };
    if (options.profileId) params.profile_id = String(options.profileId);
    else if (options.preset) params.preset = String(options.preset);
    else params.values = options.values && typeof options.values === 'object' ? options.values : {};
    return request('game_profile_preview', params).then(result => (gameProfileReview = result));
  },
  async applyGameProfile(token) {
    if (!gameProfileReview || gameProfileReview.token !== token || !gameProfileReview.changes.length) throw new Error('Review the game profile changes first.');
    return confirmWrite('Save game driver settings',
      `Save ${gameProfileReview.changes.length} driver setting${gameProfileReview.changes.length === 1 ? '' : 's'} for ${gameProfileReview.exe}?`,
      `Profile: ${gameProfileReview.profile_name}\nGame: ${gameProfileReview.exe}\n\n` +
        gameProfileReview.changes.map(row => `${row.label}: ${row.before} → ${row.after}`).join('\n') +
        '\n\nClose the game first. A recovery record is kept before saving.',
      async () => { const result = await request('game_profile_apply', { token }, true); gameProfileReview = null; return result; });
  },
  scanGameNvidia(id) {gameDriverReview = null; return request('game_nvidia_scan', {item_id: requireGame(id)});},
  async reviewGameNvidia(id, values, restore = false) {
    gameDriverReview = null;
    gameDriverReview = await request('game_nvidia_preview', {item_id: requireGame(id), values, restore});
    return gameDriverReview;
  },
  applyGameNvidia(token) {
    if (!gameDriverReview || gameDriverReview.token !== token || !gameDriverReview.changes.length) throw new Error('Preview the driver changes first.');
    return confirmWrite('Save game driver settings', 'Save these NVIDIA application profile changes?',
      `Profile: ${gameDriverReview.profile}\nGame: ${gameDriverReview.exe}\n${gameDriverReview.applications} executable entries share this profile.\n\n` +
      gameDriverReview.changes.map(row => `${row.label}: ${row.before} → ${row.after}`).join('\n') +
      '\n\nClose the game first. SkyTune saves a recovery record before the driver commit.', async () => {
        const result = await request('game_nvidia_apply', {token}, true); gameDriverReview = null; return result;
      });
  },
  savedDrafts: file => request('drafts', {path: requirePath(file)}),
  saveDraft: (file, kind, scope, values, revision, extended = false) => request('draft_save', {path: requirePath(file), kind, scope, values, revision, extended}, true),
  resumeDraft: (file, kind, scope, revision) => request('draft_resume', {path: requirePath(file), kind, scope, revision}, true),
  discardDraft: (file, kind, scope) => request('draft_clear', {path: requirePath(file), kind, scope}, true),
  finishTour: () => request('finish_tour', {}, true),
  openAppGithub: () => shell.openExternal('https://github.com/Sammy-Avgeek/SkyTune/releases/latest'),
  appUpdateStatus: () => request('app_update_status'),
  checkAppUpdates: () => request('app_update_check'),
  appUpdatePlan: () => request('app_update_plan'),
  appUpdateDownload: () => request('app_update_download'),
  appUpdateDownloadState: () => request('app_update_download_state'),
  async appUpdateInstall() {
    const result = await request('app_update_install');
    if (!result || !result.ok || !result.path || !result.target) throw new Error('SkyTune could not prepare the update.');
    const child = spawn(result.path, ['/S', '/D=' + result.target, '/R'], { detached: true, stdio: 'ignore', windowsHide: true });
    child.once('error', () => {});
    child.unref();
    setTimeout(() => app.quit(), 400);
    return result;
  },
  openAppRelease: () => shell.openExternal('https://flightsim.to/addon/117307/sky-tune'),
  openAppReleasePage: () => shell.openExternal('https://github.com/Sierra-Originals/SkyTune/releases/latest'),
  displayControls: (file, scope = 'pc') => request('display_controls', {path: requirePath(file), scope}),
  async reviewDisplay(file, values, scope = 'pc') {
    settingsReview = null;
    settingsReview = await request('display_preview', {path: requirePath(file), values, scope});
    return settingsReview;
  },
  openCreatorChannel(channel) {
    const urls = {
      youtube: 'https://www.youtube.com/@Sierra-Originals',
    };
    if (!Object.prototype.hasOwnProperty.call(urls, channel)) throw new Error('Unknown creator channel.');
    return shell.openExternal(urls[channel]);
  },
  setCaptureShortcut(enabled) {
    const accelerator = 'CommandOrControl+Shift+F9';
    if (enabled !== true) {
      globalShortcut.unregister(accelerator);
      return {enabled: false};
    }
    if (!globalShortcut.isRegistered(accelerator) && !globalShortcut.register(accelerator, () => {
      if (window && !window.isDestroyed()) window.webContents.send('skytune:captureShortcut');
    })) throw new Error('Ctrl+Shift+F9 is already in use. Start the recording with the button instead.');
    return {enabled: true};
  },
  async scan() {
    const info = await request('scan');
    for (const install of info.installs) knownPaths.add(install.path);
    for (const creator of info.creators) creators.set(creator.id, creator.source);
    return info;
  },
  async browse() {
    const { canceled, filePaths } = await dialog.showOpenDialog(window, {
      title: 'Choose a Microsoft Flight Simulator settings file', properties: ['openFile'],
      filters: [{ name: 'MSFS settings', extensions: ['opt'] }],
    });
    if (canceled) return null;
    const info = await request('inspect', { path: filePaths[0] });
    knownPaths.add(info.path);
    await request('library_add', {path: info.path});
    return info;
  },
  async simulatorLibrary() {
    const result = await request('simulator_library');
    for (const item of result.items) if (item.available) knownPaths.add(item.path);
    return result;
  },
  updateSimulator: (id, name, favourite) => request('library_update', {item_id: id, name, favourite}),
  removeSimulator: id => request('library_remove', {item_id: id}),
  async openSimulatorFolder(file) {
    const folder = await request('simulator_folder', {path: requirePath(file)});
    const error = await shell.openPath(folder);
    if (error) throw new Error('Windows could not open the simulator settings folder.');
  },
  preflight: file => request('preflight', {path: requirePath(file)}),
  savePreflight: (file, values) => request('preflight_save', {path: requirePath(file), values}),
  preflightTask: (file, title, taskId) => request('preflight_task', {path: requirePath(file), title, task_id: taskId}),
  finishPreflight: (file, values) => request('preflight_finish', {path: requirePath(file), values}),
  finishSetup(changes = null) {
    if (changes?.selected_path) requirePath(changes.selected_path);
    return request('finish_setup', {changes});
  },
  sessionHistory: (file, filters = {}) => request('session_history', {path: file ? requirePath(file) : null,
    kind: filters.kind ?? 'all', search: filters.search ?? '', days: filters.days ?? 0}),
  async exportSessionHistory(file, filters = {}) {
    const report = await request('session_report', {path: file ? requirePath(file) : null,
      kind: filters.kind ?? 'all', search: filters.search ?? '', days: filters.days ?? 0});
    const {canceled, filePath} = await dialog.showSaveDialog(window, {
      title: 'Export session journal', defaultPath: 'SkyTune-session-journal.txt',
      filters: [{name: 'Text report', extensions: ['txt']}],
    });
    if (canceled) return {cancelled: true};
    await writeFile(filePath, report, 'utf8');
    return {saved: true};
  },
  hardware: (refresh) => request('check_hardware', { refresh: refresh === true }),
  dashboard: file => request('dashboard', { path: file ? requirePath(file) : null }),
  toolHealth: file => request('tool_health', { path: file ? requirePath(file) : null }),
  crashCheck: days => request('crash_check', { days }),
  async exportCrashReport(days) {
    const report = await request('crash_report', { days });
    const {canceled, filePath} = await dialog.showSaveDialog(window, {
      title: 'Save crash report', defaultPath: 'SkyTune-crash-report.txt', filters: [{name: 'Text report', extensions: ['txt']}],
    });
    if (canceled) return {cancelled: true};
    await writeFile(filePath, report, 'utf8');
    return {saved: true};
  },
  preferences: () => request('preferences'),
  savePreferences(changes) {
    if (!changes || typeof changes !== 'object' || Array.isArray(changes)) throw new Error('Choose preferences from Settings.');
    if (changes.selected_path) requirePath(changes.selected_path);
    return request('save_preferences', { changes });
  },
  async openDataFolder() {
    const error = await shell.openPath(app.getPath('userData'));
    if (error) throw new Error('Windows could not open the SkyTune data folder.');
  },
  async exportSupport(file) {
    const selected = file ? requirePath(file) : null;
    const { canceled, filePath } = await dialog.showSaveDialog(window, {
      title: 'Export a SkyTune support report', defaultPath: 'SkyTune-support.txt',
      filters: [{ name: 'Text report', extensions: ['txt'] }],
    });
    if (canceled) return { cancelled: true };
    const report = await request('support_report', { path: selected });
    await writeFile(filePath, report, 'utf8');
    return { saved: true };
  },
  async preview(file, goal, creator = '', options = {}) {
    if (!goals.includes(goal)) throw new Error('Choose a tuning goal.');
    if (creator && !creators.has(creator)) throw new Error('Choose a creator setup from the list.');
    settingsReview = null;
    if (!options || typeof options !== 'object' || Array.isArray(options)) throw new Error('Choose tuning options from the form.');
    settingsReview = await request('preview', { path: requirePath(file), goal, creator,
      scenario: String(options.scenario || ''), frame_cap: String(options.frame_cap || 'keep'), readout: String(options.readout || '').slice(0, 500) });
    return settingsReview;
  },
  async creatorSource(id) {
    const source = creators.get(id);
    if (typeof source !== 'string' || new URL(source).protocol !== 'https:') throw new Error('No source for this setup.');
    await shell.openExternal(source);
  },
  scanAdvice(file, goal, symptom, where, text, readout, when, followup, askAi) {
    if (!goals.includes(goal)) throw new Error('Choose a tuning goal.');
    return request('system_advice', { path: requirePath(file), goal, symptom, where, when,
      text: String(text || '').slice(0, 500), readout: String(readout || '').slice(0, 500),
      followup: String(followup || '').slice(0, 500), ask_ai: askAi === true });
  },
  async reviewAdvice(token, fixId) {
    settingsReview = null;
    settingsReview = await request('advice_review', { token, fix_id: fixId });
    return settingsReview;
  },
  async selectSettings(token, ids) {
    if (!settingsReview || settingsReview.token !== token) throw new Error('Review the settings first.');
    const result = await request('select_settings', { token, ids });
    settingsReview.selected = result.ids;
    return result;
  },
  apply(token) {
    if (!settingsReview || settingsReview.token !== token || !settingsReview.changes.length) {
      throw new Error('Review the settings changes before applying them.');
    }
    const selected = settingsReview.changes.filter(row => !settingsReview.selected || settingsReview.selected.includes(row.id));
    if (!selected.length) throw new Error('Tick at least one change from the preview.');
    return confirmWrite('Apply settings', `Apply ${selected.length} selected change${selected.length === 1 ? '' : 's'}?`,
      selected.slice(0, 8).map(row => `${row.label}: ${row.before} → ${row.after}`).join('\n') +
      (selected.length > 8 ? `\n…plus ${selected.length - 8} changes listed in your preview.` : '') +
      '\n\nSkyTune backs up your original UserCfg.opt before writing. Close Flight Simulator first.',
      async () => {
        const result = await request('apply', { token }, true);
        settingsReview = null;
        return result;
      });
  },
  undo(file) {
    const selected = requirePath(file);
    return confirmWrite('Restore backup', 'Restore the settings from before the last apply?',
      'SkyTune verifies the current file and the backup before restoring.', () => request('undo', { path: selected }, true));
  },
  backupHistory: file => request('backup_history', { path: requirePath(file) }),
  async backupPreview(file, id) {
    if (typeof id !== 'string' || !/^UserCfg_[\w-]+\.opt$/i.test(id)) throw new Error('Choose a SkyTune backup from the list.');
    backupReview = null;
    backupReview = await request('backup_preview', { path: requirePath(file), backup_id: id });
    return backupReview;
  },
  restoreBackup(token) {
    if (!backupReview || backupReview.token !== token || !backupReview.differs) throw new Error('Review the backup first.');
    const warnings = backupReview.warnings.join('\n');
    return confirmWrite('Restore backup', `Restore ${backupReview.name}?`,
      `SkyTune keeps a copy of your current file before restoring.${warnings ? '\n\n' + warnings : ''}`, async () => {
        const result = await request('backup_restore', { token }, true);
        settingsReview = backupReview = null;
        return result;
      });
  },
  profiles: () => request('profiles'),
  saveProfile(file, name, note) {
    return request('profile_save', { path: requirePath(file), name: String(name || '').slice(0, 40),
      note: String(note || '').slice(0, 240) });
  },
  async importProfile() {
    const { canceled, filePaths } = await dialog.showOpenDialog(window, {
      title: 'Import a SkyTune profile', properties: ['openFile'], filters: [{ name: 'SkyTune profile', extensions: ['json'] }],
    });
    return canceled ? null : request('profile_import', { path: filePaths[0] });
  },
  async exportProfile(id) {
    if (typeof id !== 'string' || !/^[a-z0-9-]{1,40}$/.test(id)) throw new Error('Choose a SkyTune profile.');
    const { canceled, filePath } = await dialog.showSaveDialog(window, {
      title: 'Export a SkyTune profile', defaultPath: `${id}.json`, filters: [{ name: 'SkyTune profile', extensions: ['json'] }],
    });
    return canceled ? null : request('profile_export', { profile_id: id, destination: filePath });
  },
  async reviewProfile(file, id) {
    settingsReview = null;
    settingsReview = await request('profile_preview', { path: requirePath(file), profile_id: id });
    return settingsReview;
  },
  deleteProfile(id) {
    return confirmWrite('Delete profile', 'Delete this saved graphics profile?', 'This removes the profile from SkyTune.',
      () => request('profile_delete', { profile_id: id }, true));
  },
  flightTests: file => request('flight_tests', { path: requirePath(file) }),
  flightDetails: id => request('flight_details', {test_id: id}),
  async exportFlightTest(id) {
    const report = await request('flight_single_report', {test_id: id});
    const {canceled, filePath} = await dialog.showSaveDialog(window, {
      title: 'Export a SkyTune flight test', defaultPath: 'SkyTune-flight-test.txt',
      filters: [{name: 'Text report', extensions: ['txt']}],
    });
    if (canceled) return {cancelled: true};
    await writeFile(filePath, report, 'utf8');
    return {saved: true};
  },
  startCapture(file, seconds, elevated = false) {
    const params = {path: requirePath(file), seconds, elevated: elevated === true};
    if (params.elevated) return confirmWrite('Request Windows permission', 'Allow the recorder to request Windows administrator permission?',
      'Windows will ask permission to run the SkyTune recording helper for this timed recording.',
      () => request('capture_start', params, true));
    return request('capture_start', params);
  },
  captureStatus: () => request('capture_status'),
  cancelCapture: () => request('capture_cancel'),
  saveFlightTest(file, name, aircraft, scenario, notes, readout, captureToken = '') {
    return request('flight_save', { path: requirePath(file), name: String(name || '').slice(0, 56),
      aircraft: String(aircraft || '').slice(0, 48), scenario: String(scenario || '').slice(0, 80),
      notes: String(notes || '').slice(0, 200), readout: String(readout || '').slice(0, 500),
      capture_token: String(captureToken).slice(0, 32) });
  },
  compareFlightTests: (first, second) => request('flight_compare', { first_id: first, second_id: second }),
  trialStatus: file => request('trial_status', { path: requirePath(file) }),
  startTrial: (file, baseline) => request('trial_start', { path: requirePath(file), baseline_id: baseline }),
  finishTrial(file, readout, notes, confirmed, captureToken = '') {
    return request('trial_finish', { path: requirePath(file), readout: String(readout || '').slice(0, 500),
      notes: String(notes || '').slice(0, 200), confirmed: confirmed === true,
      capture_token: String(captureToken).slice(0, 32) });
  },
  endTrial: file => request('trial_end', { path: requirePath(file) }),
  async exportComparison(first, second) {
    const { canceled, filePath } = await dialog.showSaveDialog(window, {
      title: 'Export a SkyTune flight comparison', defaultPath: 'SkyTune-flight-comparison.txt',
      filters: [{ name: 'Text report', extensions: ['txt'] }],
    });
    if (canceled) return { cancelled: true };
    const report = await request('flight_report', { first_id: first, second_id: second });
    await writeFile(filePath, report, 'utf8');
    return { saved: true };
  },
  async reviewFlightTest(file, id) {
    settingsReview = null;
    settingsReview = await request('flight_preview', { path: requirePath(file), test_id: id });
    return settingsReview;
  },
  deleteFlightTest(id) {
    return confirmWrite('Delete test', 'Delete this saved flight test?', 'This removes its sample and settings snapshot from SkyTune.',
      () => request('flight_delete', { test_id: id }, true));
  },
  async scanCaches(file) {
    cacheReview = null;
    cacheReview = await request('cache_scan', { path: file ? requirePath(file) : null });
    return cacheReview;
  },
  suggestCaches(token, reason, text, askAI) {
    if (!cacheReview || cacheReview.token !== token) throw new Error('Scan the caches again first.');
    return request('cache_suggest', { token, reason: String(reason || '').slice(0, 64),
      text: String(text || '').slice(0, 500), ask_ai: askAI === true });
  },
  clearCaches(token, ids) {
    if (!cacheReview || cacheReview.token !== token || !Array.isArray(ids)) throw new Error('Scan the caches again first.');
    const selected = cacheReview.items.filter(item => ids.includes(item.id) && item.size > 0);
    if (!selected.length || selected.length !== ids.length) throw new Error('Select caches from the current scan.');
    const selectedBytes = selected.reduce((total, item) => total + item.size, 0);
    return confirmWrite('Clear caches', `Clear ${selected.length} selected cache${selected.length === 1 ? '' : 's'}?`,
      selected.map(item => item.title).join('\n') + `\n\nEstimated cache data: ${selectedBytes.toLocaleString()} bytes. MSFS may rebuild or download this data on the next flight.`,
      async () => {
        const result = await request('clear', { token, ids }, true);
        cacheReview = null;
        return result;
      });
  },
  async scanUpdates(file) {
    updateReview = communityReview = null;
    updateReview = await request('update_scan', { path: requirePath(file) });
    return updateReview;
  },
  cleanUpdates(token, ids, isolate) {
    if (!updateReview || updateReview.token !== token || !Array.isArray(ids) || typeof isolate !== 'boolean') {
      throw new Error('Scan Update Cleaner again first.');
    }
    const selected = updateReview.items.filter(item => ids.includes(item.id) && item.size > 0);
    if (new Set(ids).size !== ids.length || selected.length !== ids.length || (!selected.length && !isolate) || (isolate && !updateReview.can_isolate)) {
      throw new Error('Choose caches and the Community option from the current scan.');
    }
    const detail = [
      ...selected.map(item => item.title),
      ...(isolate ? [`Rename ${updateReview.community} to ${updateReview.rename_to}, then create an empty Community folder. Your add-ons are kept in Community-old until you restore them.`] : []),
      'Close Flight Simulator first. Cleared caches rebuild on the next start; that first flight can take longer to load.',
    ].join('\n\n');
    return confirmWrite('Run Update Cleaner', 'Run the reviewed post-update cleanup?', detail, async () => {
      const result = await request('update_apply', { token, ids, isolate }, true);
      updateReview = null;
      return result;
    });
  },
  async reviewCommunity(file) {
    communityReview = null;
    communityReview = await request('community_preview', { path: requirePath(file) });
    return communityReview;
  },
  restoreCommunity(token) {
    if (!communityReview || communityReview.token !== token) throw new Error('Review Restore Community first.');
    return confirmWrite('Restore Community', 'Enable your Community add-ons again?',
      `Rename ${communityReview.from} back to ${communityReview.to}.\n\nClose Flight Simulator first. Your current graphics settings are kept.`, async () => {
        const result = await request('community_restore', { token }, true);
        communityReview = updateReview = null;
        return result;
      });
  },
  scanNvidia(file) {
    nvidiaReview = null;
    return request('nvidia_scan', { path: requirePath(file) });
  },
  async reviewNvidia(file, values, restore = false) {
    nvidiaReview = null;
    nvidiaReview = await request('nvidia_preview', { path: requirePath(file), values, restore });
    return nvidiaReview;
  },
  applyNvidia(token) {
    if (!nvidiaReview || nvidiaReview.token !== token || !nvidiaReview.changes.length) throw new Error('Review the NVIDIA changes first.');
    return confirmWrite('Save NVIDIA settings', `Save ${nvidiaReview.changes.length} NVIDIA profile changes?`,
      `Profile: ${nvidiaReview.profile}\nSimulator: ${nvidiaReview.exe}\n${nvidiaReview.applications} executable entries use this driver profile.\n\n` +
      nvidiaReview.changes.map(item => `${item.label}: ${item.before} → ${item.after}`).join('\n') +
      '\n\nClose Flight Simulator first. SkyTune keeps a recovery record before saving.', async () => {
        const result = await request('nvidia_apply', { token }, true);
        nvidiaReview = null;
        return result;
      });
  },
  async openNvidia(which) {
    const root = process.env.ProgramW6432 || process.env.ProgramFiles;
    if (!root || !['app', 'panel'].includes(which)) throw new Error('Choose an NVIDIA application.');
    const file = which === 'app' ? path.join(root, 'NVIDIA Corporation', 'NVIDIA app', 'CEF', 'NVIDIA app.exe') :
      path.join(root, 'NVIDIA Corporation', 'Control Panel Client', 'nvcplui.exe');
    if (existsSync(file)) {
      await new Promise((resolve, reject) => {
        const child = spawn(file, [], { detached: true, stdio: 'ignore', windowsHide: true });
        child.once('spawn', () => { child.unref(); resolve(); });
        child.once('error', () => reject(new Error('Could not open the NVIDIA application.')));
      });
    } else if (which === 'panel') {
      const error = await shell.openPath('shell:AppsFolder\\NVIDIACorp.NVIDIAControlPanel_56jybvy8sckqj!NVIDIACorp.NVIDIAControlPanel');
      if (error) throw new Error('NVIDIA Control Panel was not found. Install it from NVIDIA or the Microsoft Store.');
    } else throw new Error('NVIDIA App was not found in its usual location. Install it from NVIDIA to use this shortcut.');
  },
  advancedControls: (file, extended = false, scope = 'pc') => request('advanced_controls', { path: requirePath(file), extended, scope }),
  async reviewAdvanced(file, values, extended = false, scope = 'pc') {
    settingsReview = null;
    settingsReview = await request('advanced_preview', { path: requirePath(file), values, extended, scope });
    return settingsReview;
  },
  aiSettings: () => request('ai_settings'),
  saveAiSettings: (provider, base_url, model, key) => request('ai_settings_save', { provider, base_url, model, key }, true),
  removeAiKey: () => request('ai_key_remove', {}, true),
};

for (const [name, action] of Object.entries(commands)) {
  ipcMain.handle(`skytune:${name}`, (event, ...args) => {
    if (event.sender !== window?.webContents || event.senderFrame?.url !== rendererURL || event.senderFrame.parent) {
      throw new Error('Unrecognised SkyTune request.');
    }
    return action(...args);
  });
}

if (process.platform === 'win32') {
  const data = path.join(process.env.APPDATA || app.getPath('appData'), 'SkyTune');
  mkdirSync(data, { recursive: true });
  app.setPath('userData', data);
}

installGpuRecovery(app, { isWriting: () => writing });

if (!app.requestSingleInstanceLock()) app.quit();
else {
  app.on('second-instance', () => {
    if (window?.isMinimized()) window.restore();
    window?.focus();
  });
  app.whenReady().then(() => {
    app.setAppUserModelId('SkyTune.Desktop');
    session.defaultSession.setPermissionRequestHandler((_contents, _permission, callback) => callback(false));
    session.defaultSession.setPermissionCheckHandler(() => false);
    window = new BrowserWindow({
      title: 'SkyTune', width: 1220, height: 890, minWidth: 750, minHeight: 580, autoHideMenuBar: true,
      icon: [path.join(__dirname, '..', 'assets', 'app.ico'), path.join(__dirname, 'app.png')].find(existsSync), backgroundColor: '#0b1525', show: false,
      webPreferences: { preload: path.join(__dirname, 'preload.cjs'), contextIsolation: true, sandbox: true, nodeIntegration: false },
    });
    window.setMenu(null);
    window.webContents.on('will-navigate', (event) => event.preventDefault());
    window.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
    const showLoadedWindow = () => {
      if (window && !window.isDestroyed() && !window.isVisible()) window.show();
    };
    window.once('ready-to-show', showLoadedWindow);
    window.webContents.once('did-finish-load', showLoadedWindow);
    window.on('close', (event) => { if (writing) event.preventDefault(); });
    window.loadFile(index);
  });
  app.on('window-all-closed', () => app.quit());
  app.on('will-quit', () => { globalShortcut.unregisterAll(); engine?.stdin.end(); });
}
