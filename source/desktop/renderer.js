const el = (id) => document.getElementById(id);
const api = window.skyTune;
const navigationIcons = {
  games: ['M3 6h18v13H3z','M7 10v5M4.5 12.5h5M15 11h.01M18 14h.01'],
  home: ['M3 10 12 3l9 7v10H6V10','M9 20v-7h6v7'],
  library: ['M3 4h18v13H3z','M8 21h8M12 17v4'],
  preflight: ['M8 4H5v17h14V4h-3','M8 2h8v4H8z','m8 12 2 2 5-5M8 18h7'],
  optimiser: ['M4 18a9 9 0 1 1 16 0','m12 13 4-5','M8 18h8'],
  profiles: ['M3 7h7l2 2h9v11H3z','M3 7V4h7l2 3'],
  flights: ['M3 3v18h18','m6 15 4-5 4 3 5-8'],
  journal: ['M4 3h14v18H4z','M8 7h6M8 11h6M8 15h4','M20 5v14'],
  advisor: ['M4 4h16v12h-9l-5 4v-4H4z','M8 8h8M8 12h5'],
  cleaner: ['m14 3 2 5 5 2-5 2-2 5-2-5-5-2 5-2z','M5 15v6M2 18h6'],
  updates: ['M20 8a8 8 0 0 0-14-3L3 8','M3 3v5h5','M4 16a8 8 0 0 0 14 3l3-3','M16 16h5v5'],
  nvidia: ['M6 6h12v12H6zM9 9h6v6H9z','M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4'],
  backups: ['M3 11a9 9 0 1 1 3 8','M3 4v7h7','M12 7v5l3 2'],
  settings: ['M4 6h16M4 12h16M4 18h16','M8 3v6M16 9v6M10 15v6'],
  advanced: ['M6 3v18M18 3v18','M3 7h6v4H3zM15 13h6v4h-6z'],
  tools: ['M14 6a5 5 0 0 0-6 6L3 17l4 4 5-5a5 5 0 0 0 6-6l-3 3-4-4z'],
  performance: ['M3 12h4l2-7 4 14 2-7h6'],
  wizard: ['M12 3l2.5 5.5L20 11l-5.5 2.5L12 19l-2.5-5.5L4 11l5.5-2.5z'],
};
for (const [name, paths] of Object.entries(navigationIcons)) {
  const slot = el(name + '-nav').querySelector('span');
  const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
  for (const [key,value] of Object.entries({viewBox:'0 0 24 24',fill:'none',stroke:'currentColor','stroke-width':'1.65','stroke-linecap':'round','stroke-linejoin':'round'})) svg.setAttribute(key,value);
  for (const d of paths) {const shape=document.createElementNS(svg.namespaceURI,'path');shape.setAttribute('d',d);svg.append(shape);}
  slot.replaceChildren(svg);
}
const state = { installs: [], creators: [], selected: '', page: 'home', busy: false, preview: null, cache: null,
  backup: null, backups: [], undo: '', updates: null, nvidia: null, driverReview: null, preferences: null, home: null, trial: null };
let capture = null;
let capturePath = '';
let captureTimer;
let captureRevision = 0;
let flightCaptureToken = '';
let trialCaptureToken = '';
let savedFlights = [];
let flightDetailId = '';
let preflightPath = '';
let preparation = null;
let displayControls = null;
let advancedControls = null;
const advancedDrafts = new Map();
let creatorEdition = 'unknown';
let creatorPreview = null;
const displayDrafts = new Map();
let aiProviderSettings = null;
let preparationTasks = {};
let welcomeStep = 0;
let welcomeOffered = false;
let openingDesk = true;
let journalRows = [];
let journalRequest = 0;
const graphData = new WeakMap();
const graphObserver = new ResizeObserver(entries => {
  for (const entry of entries) drawFrameGraph(entry.target);
});

function frameGraph(id, series) {
  const canvas = el(id);
  canvas.parentElement.hidden = !series.length;
  graphData.set(canvas, series);
  graphObserver.observe(canvas);
  drawFrameGraph(canvas);
}

function drawFrameGraph(canvas) {
  const series = graphData.get(canvas);
  const width = canvas.clientWidth;
  if (!series?.length || !width) return;
  const height = 190;
  const scale = window.devicePixelRatio || 1;
  canvas.width = Math.round(width * scale);
  canvas.height = height * scale;
  const context = canvas.getContext('2d');
  context.scale(scale, scale);
  const left = 52, top = 17, right = width - 12, bottom = height - 30;
  const maximum = Math.max(40, ...series.flatMap(line => line.values.filter(value => value != null))) * 1.1;
  const duration = Math.max(...series.map(line => line.seconds));
  const y = value => bottom - value / maximum * (bottom - top);
  context.font = '11px Segoe UI';
  context.fillStyle = '#a6b8cc';
  context.strokeStyle = '#2b4157';
  context.lineWidth = 1;
  for (const value of [0, maximum / 2, maximum]) {
    context.beginPath(); context.moveTo(left, y(value)); context.lineTo(right, y(value)); context.stroke();
    context.fillText(value.toFixed(0) + ' ms', 2, y(value) + 4);
  }
  context.fillText('0 s', left, height - 8);
  context.fillText(duration.toFixed(1) + ' s', Math.max(left, right - 42), height - 8);
  context.setLineDash([4, 4]);
  context.strokeStyle = 'rgba(138, 180, 214, 0.34)';
  context.beginPath(); context.moveTo(left, y(33.3)); context.lineTo(right, y(33.3)); context.stroke();
  context.fillStyle = 'rgba(166, 184, 204, 0.72)';
  context.fillText('30 FPS (33.3 ms)', left + 6, Math.max(top + 10, y(33.3) - 5));
  context.setLineDash([]);
  context.lineCap = 'round';
  context.lineJoin = 'round';
  for (const [seriesIndex, line] of series.entries()) {
    context.strokeStyle = line.color;
    context.lineWidth = seriesIndex === 0 ? 2.1 : 1.6;
    context.beginPath();
    let started = false;
    let firstX = null;
    let lastX = null;
    line.values.forEach((value, index) => {
      if (value == null) { started = false; return; }
      const x = left + (index + 1) / line.values.length * line.seconds / duration * (right - left);
      if (firstX == null) firstX = x;
      lastX = x;
      if (started) context.lineTo(x, y(value)); else context.moveTo(x, y(value));
      started = true;
    });
    context.stroke();
    if (seriesIndex === 0 && firstX != null && lastX != null) {
      context.lineTo(lastX, bottom);
      context.lineTo(firstX, bottom);
      context.closePath();
      const fill = context.createLinearGradient(0, top, 0, bottom);
      fill.addColorStop(0, 'rgba(121, 232, 206, 0.18)');
      fill.addColorStop(1, 'rgba(121, 232, 206, 0.0)');
      context.fillStyle = fill;
      context.fill();
    }
  }
  canvas.setAttribute('aria-label', series.map(line =>
    `${line.label}, ${line.seconds.toFixed(1)} seconds, maximum ${Math.max(...line.values.filter(value => value != null)).toFixed(1)} ms`
  ).join('. '));
}

function recordedGraph(id, metrics) {
  const series = metrics.timeline ? [0, 1].map((column, index) => ({
    label: index ? 'Peak frame interval' : 'Mean frame interval',
    color: index ? '#fac580' : '#71eed7',
    seconds: metrics.span_seconds,
    values: metrics.timeline.map(point => point?.[column] ?? null),
  })) : [];
  frameGraph(id, series);
}

function pacingText(metrics) {
  if (metrics.slow_frames == null) return '';
  return `${metrics.slow_frames.toLocaleString()} intervals over 50 ms (${(metrics.slow_frames / metrics.frames * 100).toFixed(2)}%) · ${metrics.over_33.toLocaleString()} over 33.3 ms · longest ${metrics.peak_ms.toFixed(1)} ms`;
}

function selectedSettings() {
  return Array.from(el('changes').querySelectorAll('input:checked'), input => input.value);
}

function message(text, error = false) {
  const notice = el('notice');
  notice.textContent = text;
  notice.hidden = !text;
  notice.classList.toggle('error', error);
}

function selectedCaches() {
  return Array.from(el('caches').querySelectorAll('input:checked'), input => input.value);
}

function refreshControls() {
  for (const button of document.querySelectorAll('[data-task]')) button.disabled = state.busy;
  el('sim').disabled = state.busy || state.installs.length === 0;
  for (const radio of document.querySelectorAll('[name="goal"]')) radio.disabled = state.busy;
  el('preview').disabled ||= !state.selected;
  el('refresh-display').disabled ||= !state.selected;
  el('preview-display').disabled ||= !state.selected || !displayControls?.controls.length;
  el('advanced-read').disabled ||= !state.selected;
  el('advanced-preview').disabled ||= !state.selected || !advancedControls?.controls.length || !advancedDrafts.has(advancedScopeKey());
  el('advanced-preview').disabled ||= !Object.keys(advancedDrafts.get(advancedScopeKey()) || {}).length;
  el('advanced-reset').disabled ||= !Object.keys(advancedDrafts.get(advancedScopeKey()) || {}).length;
  el('advanced-save-draft').disabled ||= !state.selected || !advancedControls || !Object.keys(advancedDrafts.get(advancedScopeKey()) || {}).length;
  el('display-save-draft').disabled ||= !state.selected || !displayControls || !Object.keys(displayDrafts.get(displayScopeKey()) || {}).length;
  el('display-reset').disabled ||= !Object.keys(displayDrafts.get(displayScopeKey()) || {}).length;
  el('saved-drafts-open').disabled ||= !state.selected;
  el('home-draft-stat').disabled ||= !state.selected;
  el('home-backup-stat').disabled ||= !state.selected;
  el('ai-remove-key').disabled ||= !aiProviderSettings?.has_key;
  el('apply').disabled ||= !state.preview?.changes.length || !selectedSettings().length;
  el('preview').classList.toggle('primary', !state.preview?.changes.length);
  el('undo').disabled ||= !state.undo || state.undo !== state.selected;
  el('suggest').disabled ||= !state.cache || !(el('reason').value || el('symptom').value.trim());
  el('clear').disabled ||= !state.cache || selectedCaches().length === 0;
  el('run-advisor').disabled ||= !state.selected;
  el('refresh-backups').disabled ||= !state.selected;
  el('backup-select').disabled ||= !state.backups.length;
  el('restore-backup').disabled ||= !state.backup?.differs;
  el('save-profile').disabled ||= !state.selected;
  el('open-flight-form').disabled ||= !state.selected;
  el('save-flight').disabled ||= !state.selected;
  for (const button of document.querySelectorAll('[data-review-setup]')) button.disabled ||= !state.selected;
  for (const input of el('caches').querySelectorAll('input')) input.disabled = state.busy || input.dataset.empty === 'true';
  el('scan-updates').disabled ||= !state.selected;
  el('isolate-community').disabled = state.busy || !state.updates?.can_isolate;
  el('restore-community').disabled ||= !state.updates?.isolated;
  el('clean-updates').disabled ||= !state.updates || (!el('isolate-community').checked && !updateIds().length);
  for (const input of el('update-caches').querySelectorAll('input')) input.disabled = state.busy || input.dataset.empty === 'true';
  el('refresh-nvidia').disabled ||= !state.selected;
  el('preview-nvidia').disabled ||= !state.nvidia?.available;
  el('undo-nvidia').disabled ||= !state.nvidia?.can_restore;
  el('apply-nvidia').disabled ||= !state.driverReview?.changes.length;
  for (const input of el('nvidia-controls').querySelectorAll('select')) input.disabled = state.busy || input.dataset.unsupported === 'true';
  for (const input of el('changes').querySelectorAll('input')) input.disabled = state.busy || input.dataset.required === 'true';
  el('home-tune').disabled ||= !state.selected;
  el('home-advisor').disabled ||= !state.selected;
  el('home-tests').disabled ||= !state.selected;
  el('home-backups').disabled ||= !state.selected;
  el('home-undo').disabled ||= state.undo !== state.selected || !state.undo;
  if (el('preview-creator')) el('preview-creator').disabled ||= !el('creator').value || !state.selected || creatorEdition !== '2024';
  for (const id of ['tuning-scenario', 'tuning-cap', 'tuning-readout']) el(id).disabled = state.busy;
  el('trial-start').disabled ||= !state.selected || !el('trial-baseline').value || !!state.trial?.active;
  el('trial-open-after').disabled ||= !state.trial?.can_finish;
  el('trial-save-after').disabled ||= !state.trial?.can_finish || !el('trial-confirm').checked;
  el('export-comparison').disabled ||= !el('flight-first').value || !el('flight-second').value || el('flight-first').value === el('flight-second').value;
  const recording = capture?.state === 'recording';
  el('library-add').disabled ||= recording;
  for (const button of document.querySelectorAll('[data-simulator-action]')) button.disabled ||= recording || button.dataset.unavailable === 'true';
  for (const id of ['preflight-refresh', 'preflight-tune', 'preflight-reset', 'save-preflight', 'preflight-test', 'preflight-log', 'add-personal-check']) el(id).disabled ||= !state.selected;
  el('preflight-log').disabled ||= !checklistReady();
  el('welcome-back').disabled ||= welcomeStep === 0;
  el('welcome-browse').disabled ||= recording;
  for (const id of ['welcome-open', 'settings-welcome', 'welcome-sim', 'welcome-next']) el(id).disabled ||= recording;
  el('journal-scope').options[1].disabled = !state.selected;
  el('sim').disabled ||= recording;
  el('browse').disabled ||= recording;
  el('capture-start').disabled ||= !state.selected || capture?.installed === false || recording || capture?.state === 'ready';
  el('capture-elevated').disabled ||= !state.selected || recording || capture?.state === 'ready';
  el('capture-duration').disabled ||= recording || capture?.state === 'ready';
  el('capture-use').disabled ||= !state.selected || capturePath !== state.selected;
  el('capture-use-after').disabled ||= capturePath !== state.selected;
  el('capture-use-after').hidden = !state.trial?.can_finish ||
    state.trial.baseline?.metrics.duration !== capture?.metrics?.duration;
  for (const input of el('display-controls').querySelectorAll('[data-display-number]')) input.disabled = state.busy || !input.parentElement.querySelector('input[type=checkbox]').checked;
  for (const input of el('advanced-controls').querySelectorAll('input[type=number],input[type=range]')) input.disabled = state.busy || !input.parentElement.querySelector('input[type=checkbox]').checked;
  for (const button of el('advanced-controls').querySelectorAll('[data-reset]')) button.disabled = state.busy || button.closest('[data-path]').dataset.staged !== 'true';
  el('working').hidden = !state.busy;
  document.querySelector('main').setAttribute('aria-busy', String(state.busy));
  if (typeof refreshGameControls === 'function') refreshGameControls();
}

async function perform(task, progress = '') {
  if (state.busy) return;
  state.busy = true;
  if (progress) message(progress);
  refreshControls();
  try {
    await task();
  } catch (error) {
    const text = String(error.message || error).replace(/^Error invoking remote method '[^']+': (Error: )?/, '');
    message(text, true);
    if (el('welcome-guide').open) { el('welcome-error').textContent = text; el('welcome-error').hidden = false; }
    if (text.includes('changed on disk')) {
      invalidatePreview();
      invalidateBackup();
      el('backup-select').value = '';
    }
  } finally {
    if (progress && el('notice').textContent === progress) message('');
    state.busy = false;
    refreshControls();
  }
}

function simState(info) {
  el('engine-state').textContent = `Connected · v${info.version}`;
  el('engine-dot').classList.add('connected');
  el('engine-dot').classList.remove('disconnected');
  const status = info.running === true ? 'MSFS is running' : info.running === false ? 'MSFS is closed' : 'MSFS status unknown';
  el('sim-status').textContent = status;
  el('sim-dot').className = info.running === true ? 'running' : info.running === false ? 'closed' : '';
  el('refresh').dataset.state = info.running === true ? 'running' : info.running === false ? 'closed' : 'unknown';
}

function setInstalls(installs) {
  state.installs = installs;
  const sim = el('sim');
  sim.replaceChildren();
  for (const item of installs) {
    const option = new Option(item.label, item.path);
    option.title = item.path;
    sim.add(option);
  }
  if (!installs.length) sim.add(new Option('No MSFS settings file found', ''));
  if (!installs.some(item => item.path === state.selected)) selectInstall(installs[0]?.path || '');
  sim.value = state.selected;
  sim.title = state.selected;
  const edition = installs.find(item => item.path === state.selected)?.edition;
  creatorEdition = edition || 'unknown';
}

function selectInstall(file) {
  if (state.selected === file) return;
  state.selected = file;
  advancedControls = null;
  el('advanced-controls').replaceChildren();
  el('creator').value = '';
  el('advisor-results').hidden = true;
  creatorEdition = state.installs.find(item => item.path === file)?.edition || 'unknown';
  showCreator();
  el('sim').title = file;
  invalidatePreview();
  invalidateCaches();
  state.home = null;
  state.trial = null;
  preflightPath = '';
  preparation = null;
  preparationTasks = {};
  el('personal-check').value = '';
  el('tuning-scenario').value = '';
  el('tuning-cap').value = 'keep';
  el('tuning-readout').value = '';
  el('trial-after-form').reset();
  el('trial-after-form').hidden = true;
  trialCaptureToken = '';
  flightCaptureToken = '';
  state.updates = state.nvidia = state.driverReview = null;
  el('update-caches').replaceChildren();
  el('community-status').textContent = 'Scan to find this simulator’s Community folder.';
  el('community-path').textContent = '';
  el('isolate-community').checked = false;
  el('update-size').textContent = '0 B selected';
  el('nvidia-controls').replaceChildren();
  el('nvidia-status').textContent = 'Choose a simulator and refresh to read its NVIDIA settings.';
  el('nvidia-gpu').textContent = el('nvidia-scope').textContent = '';
  el('nvidia-review').hidden = true;
  state.backups = [];
  el('backup-select').replaceChildren();
  invalidateBackup();
  flightForm(false);
  el('flight-form').reset();
}

async function scan() {
  const info = await api.scan();
  state.setup = info.setup;
  el('welcome-banner').hidden = !!info.setup?.completed;
  state.creators = info.creators;
  const chosen = el('creator').value;
  el('creator').replaceChildren(new Option('Choose a creator setup…', ''), ...info.creators.map(item => new Option(item.name, item.id)));
  el('creator').value = state.creators.some(item => item.id === chosen) ? chosen : '';
  const custom = state.installs.filter(item => item.custom && !info.installs.some(detected => detected.path === item.path));
  state.preferences = info.preferences;
  if (!state.selected && info.preferences?.remember_simulator && [...info.installs, ...custom].some(item => item.path === info.preferences.selected_path)) {
    selectInstall(info.preferences.selected_path);
  }
  setInstalls([...info.installs, ...custom]);
  simState(info);
  if (info.hardware) showHardware(info.hardware);
  if (!document.querySelector('[name="goal"]:checked') || !state.preview) {
    const radio = Array.from(document.querySelectorAll('[name="goal"]')).find(input => input.value === info.preferences.goal);
    if (radio) radio.checked = true;
  }
  el('settings-version').textContent = `SkyTune ${info.version} · Created by Sierra Originals · Electron desktop · Trimline Engine`;
  const railVersion = el('rail-version');
  if (railVersion) railVersion.textContent = `v${info.version}`;
  if (openingDesk) {openingDesk = false; showPage(startPageChoice());}
  await refreshPageData();
  message(state.page === 'games' || state.selected ? '' : 'Browse for UserCfg.opt, or launch Flight Simulator once and quit normally.');
  if (typeof maybeOfferTour === 'function') maybeOfferTour(info.setup);
  if (!info.hardware) {
    showHardware(await api.hardware(false));
    message(state.page === 'games' || state.selected ? '' : 'Browse for UserCfg.opt, or launch Flight Simulator once and quit normally.');
  }
}

function showCreator() {
  const setup = state.creators.find(item => item.id === el('creator').value);
  el('creator-source').hidden = !setup;
  el('creator-notes').hidden = !setup;
  el('creator-notes').textContent = setup?.notes || '';
  el('creator-apply-note').hidden = !setup;
  el('creator-apply-status').textContent = !state.selected ? 'Choose a simulator in the top bar to use a creator setup.'
    : creatorEdition !== '2024' ? 'Creator setups are published for MSFS 2024. Choose a 2024 simulator to review one.'
    : setup ? 'Review this setup to see exactly what would change on your PC.' : 'Choose a creator setup, or pick one from the library below.';
  el('preview-creator').disabled = !setup || !state.selected || creatorEdition !== '2024' || state.busy;
  if (!setup) {
    creatorPreview = null;
    el('creator-apply').disabled = true;
    el('creator-change-list').hidden = true;
    el('creator-reasons').hidden = true;
    el('creator-review-empty').hidden = false;
    el('creator-review-empty').textContent = 'Choose a creator setup and preview it to see the exact changes.';
  }
}

function showHardware(hw) {
  el('gpu').textContent = hw.gpu || 'Unknown';
  el('cpu').textContent = hw.cpu ? `${hw.cpu}${hw.cores ? ` · ${hw.cores} cores` : ''}` : 'Unknown';
  el('vram').textContent = hw.vram_gb ? `${Number(hw.vram_gb.toFixed(1))} GB` : 'Unknown';
  el('ram').textContent = hw.ram_gb ? `${Number(hw.ram_gb.toFixed(1))} GB` : 'Unknown';
  el('display').textContent = hw.width && hw.height ? `${hw.width} × ${hw.height}` : 'Unknown';
  el('home-gpu').textContent = hw.gpu || 'Hardware check unavailable';
  el('home-hardware').textContent = 'Reported hardware · refresh after changing your setup';
  el('home-specs').replaceChildren(...[['Processor', el('cpu').textContent], ['Memory', el('ram').textContent],
    ['Video memory', el('vram').textContent], ['Display', el('display').textContent]].map(([label, value]) => {
    const row = document.createElement('div');
    const term = document.createElement('dt'); term.textContent = label;
    const detail = document.createElement('dd'); detail.textContent = value;
    row.append(term, detail); return row;
  }));
}

function invalidatePreview() {
  state.preview = null;
  el('review-subtitle').textContent = 'Review every change before applying it.';
  el('review-empty').textContent = 'Choose your simulator and tuning goal to generate a preview.';
  el('review-empty').hidden = false;
  el('change-list').hidden = true;
  el('reasons').hidden = true;
  el('selection-tools').hidden = true;
  el('changes').replaceChildren();
  el('tuning-focus').hidden = true;
}

function showPreview(result) {
  state.preview = result;
  showHardware(result.hardware);
  el('review-subtitle').textContent = `${result.preset} · ${result.changes.length} change${result.changes.length === 1 ? '' : 's'}`;
  el('changes').replaceChildren(...result.changes.map(change => {
    const row = document.createElement('tr');
    const tick = document.createElement('td');
    const input = document.createElement('input');
    input.type = 'checkbox';
    input.checked = true;
    input.value = change.id;
    input.dataset.required = String(change.required);
    input.setAttribute('aria-label', `Apply ${change.label}`);
    input.onchange = () => perform(syncSelectedSettings);
    tick.append(input);
    row.append(tick);
    for (const key of ['label', 'before', 'after']) {
      const cell = document.createElement('td');
      cell.textContent = change[key];
      if (key === 'label' && change.required) {
        const note = document.createElement('span');
        note.className = 'required-setting';
        note.textContent = change.required_note || 'Needed for custom graphics';
        cell.append(note);
      } else if (key === 'label' && change.explanation) {
        const details = document.createElement('details');
        details.className = 'change-explanation';
        const summary = document.createElement('summary');
        summary.textContent = change.workload + ' · Why this change?';
        const explanation = document.createElement('p');
        explanation.textContent = change.explanation;
        details.append(summary, explanation);
        cell.append(details);
      }
      row.append(cell);
    }
    return row;
  }));
  el('selection-tools').hidden = !result.changes.length || result.manual;
  updateSelectionCount();
  el('reason-list').replaceChildren(...result.reasons.map(text => {
    const item = document.createElement('li');
    item.textContent = text;
    return item;
  }));
  el('reasons').hidden = !result.reasons.length;
  el('change-list').hidden = !result.changes.length;
  el('review-empty').hidden = !!result.changes.length;
  el('review-empty').textContent = 'Your settings already match this recommendation.';
  const focus = result.context?.focus;
  el('tuning-focus').hidden = !Object.keys(result.context?.sample || {}).length;
  el('tuning-focus').textContent = focus ? `${focus === 'CPU' ? 'Main-thread' : 'Graphics-queue'} focused preview · based on one DevMode sample` : result.context?.note || '';
  el('review-title').scrollIntoView({ block: 'start' });
}

function tuningOptions() {
  return { scenario: el('tuning-scenario').value, frame_cap: el('tuning-cap').value,
    readout: el('tuning-readout').value };
}

function updateSelectionCount() {
  const count = selectedSettings().length;
  el('selection-count').textContent = `${count} of ${state.preview?.changes.length || 0} changes selected`;
  el('apply').textContent = count ? `Apply ${count} change${count === 1 ? '' : 's'}` : 'Apply changes';
}

async function syncSelectedSettings() {
  if (!state.preview) return;
  const result = await api.selectSettings(state.preview.token, selectedSettings());
  const ids = new Set(result.ids);
  for (const input of el('changes').querySelectorAll('input')) input.checked = ids.has(input.value);
  updateSelectionCount();
}

async function showHome() {
  state.home = await api.dashboard(state.selected);
  const home = state.home;
  const saved = state.selected ? await api.savedDrafts(state.selected) : {items:[]};
  el('home-drafts').hidden = !saved.items.length;
  el('home-draft-count').textContent = state.selected ? String(saved.items.length) : '—';
  el('home-backup-count').textContent = state.selected ? String(home.backup_count) : '—';
  el('home-sim-name').textContent = state.installs.find(item => item.path === state.selected)?.label || 'Choose a simulator';
  el('home-session-note').textContent = !state.selected ? 'Add a simulator to get started.' : home.running === true ?
    'MSFS is running. Review now; close it before applying changes.' : home.running === false ?
    'MSFS is closed. Your next change starts with a preview.' : 'Simulator status unavailable. Refresh before applying changes.';
  el('home-drafts-summary').textContent = `${saved.items.length} saved ${saved.items.length === 1 ? 'draft' : 'drafts'} for this simulator${saved.items.some(item=>item.stale) ? ' · Some settings changed since saving' : ' · Ready to continue'}.`;
  el('home-tests').textContent = home.guided?.active ? 'Continue guided test →' : 'Open Flight Tests →';
  state.undo = home.can_undo ? state.selected : '';
  el('home-summary').textContent = state.selected ? `MSFS ${home.edition} · Review changes, keep a backup, then test your next flight.` :
    'Choose a simulator above. If it is not detected, browse for its UserCfg.opt file.';
  const readinessPill = el('home-readiness-pill');
  if (readinessPill) {
    const attention = home.checks.filter(check => check.state === 'attention').length;
    readinessPill.hidden = !home.checks.length;
    readinessPill.textContent = attention ? `${attention} to review` : 'No issues found in these checks';
    readinessPill.classList.toggle('all-ready', !attention);
  }
  el('home-checks').replaceChildren(...home.checks.map(check => {
    const button = document.createElement('button');
    button.className = `readiness-row ${check.state}`;
    button.dataset.task = '';
    const dot = document.createElement('span');
    dot.className = 'status-dot';
    const name = document.createElement('strong');
    name.textContent = check.title;
    const detail = document.createElement('span');
    detail.textContent = check.value;
    const arrow = document.createElement('span');
    arrow.textContent = '→';
    button.append(dot, name, detail, arrow);
    button.onclick = () => navigate(check.page);
    return button;
  }));
  el('activity-empty').hidden = !!home.activity.length;
  el('activity-list').replaceChildren(...home.activity.map(item => {
    const row = document.createElement('li');
    const content = document.createElement('div');
    const title = document.createElement('strong');
    title.textContent = item.title;
    const detail = document.createElement('small');
    detail.textContent = item.detail;
    const date = document.createElement('time');
    date.dateTime = item.created;
    date.textContent = new Date(item.created).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
    content.append(title, detail);
    row.append(content, date);
    return row;
  }));
}

async function showPreferences() {
  state.preferences = await api.preferences();
  el('preferred-goal').value = state.preferences.goal;
  el('preferred-traffic').value = state.preferences.traffic;
  el('remember-sim').checked = state.preferences.remember_simulator;
}

function renderCreatorLibrary() {
  const searchable = value => value.normalize('NFKC').toLocaleLowerCase().replace(/\s+/g, '');
  const query = searchable(el('creator-search').value);
  const matches = state.creators.filter(item => searchable(`${item.name} ${item.notes}`).includes(query));
  el('creator-library-empty').hidden = !!matches.length;
  el('creator-cards').replaceChildren(...matches.map(setup => {
    const card = document.createElement('article');
    card.className = 'creator-card';
    const title = document.createElement('h3');
    title.textContent = setup.name;
    const note = document.createElement('p');
    note.textContent = setup.notes;
    const actions = document.createElement('div');
    actions.className = 'button-row';
    const source = document.createElement('button');
    source.className = 'text-button';
    source.textContent = 'Creator source ↗';
    source.onclick = () => perform(() => api.creatorSource(setup.id));
    const choose = document.createElement('button');
    choose.className = 'button';
    choose.textContent = 'Review this setup';
    choose.dataset.task = '';
    choose.onclick = () => {
      el('creator').value = setup.id;
      showCreator();
      previewCreator();
    };
    actions.append(source, choose);
    card.append(title, note, actions);
    return card;
  }));
}

function fillTable(target, changes, columns = ['label', 'before', 'after']) {
  el(target).replaceChildren(...changes.map(change => {
    const row = document.createElement('tr');
    if (change.trend) row.className = change.trend;
    for (const column of columns) {
      const cell = document.createElement('td');
      cell.textContent = change[column] ?? '—';
      row.append(cell);
    }
    return row;
  }));
}

function invalidateBackup() {
  state.backup = null;
  el('backup-warnings').hidden = true;
  el('backup-table').hidden = true;
  el('backup-status').textContent = 'Choose a backup to see what it would restore.';
}

async function showBackups() {
  invalidateBackup();
  if (!state.selected) {
    el('backup-status').textContent = 'Choose a simulator above to see its backups.';
    return;
  }
  const { backups } = await api.backupHistory(state.selected);
  state.backups = backups;
  el('backup-select').replaceChildren(new Option(backups.length ? 'Choose a backup' : 'No saved backups', ''),
    ...backups.map(item => new Option(item.label, item.id)));
  if (!backups.length) el('backup-status').textContent = 'Your first backup will appear here after applying settings.';
}

async function compareBackup(id) {
  message('');
  invalidateBackup();
  if (!id) return;
  const result = await api.backupPreview(state.selected, id);
  state.backup = result;
  el('backup-status').textContent = !result.differs ? 'This backup matches the current file.' : result.changes.length ?
    `${result.changes.length} known settings differ.` : 'The files differ outside the settings shown by SkyTune.';
  fillTable('backup-changes', result.changes);
  el('backup-table').hidden = !result.changes.length;
  el('backup-warnings').replaceChildren(...result.warnings.map(text => {
    const row = document.createElement('li');
    row.textContent = text;
    return row;
  }));
  el('backup-warnings').hidden = !result.warnings.length;
}

function formatSize(bytes) {
  let amount = bytes;
  for (const unit of ['B', 'KB', 'MB', 'GB', 'TB']) {
    if (amount < 1024 || unit === 'TB') return `${amount.toFixed(unit === 'B' ? 0 : 1)} ${unit}`;
    amount /= 1024;
  }
}

function updateCacheTotal() {
  const ids = new Set(selectedCaches());
  const amount = state.cache?.items.reduce((total, item) => total + (ids.has(item.id) ? item.size : 0), 0) || 0;
  el('cache-size').textContent = `${formatSize(amount)} selected`;
  el('cache-total').textContent = ids.size ? `${ids.size} cache${ids.size === 1 ? '' : 's'} selected` : 'No caches selected';
  const selected = (state.cache?.items || []).filter(item => ids.has(item.id));
  el('cleanup-impact').hidden = !selected.length;
  el('cleanup-impact-size').textContent = `Estimated space: ${formatSize(amount)}`;
  el('cleanup-impact-list').replaceChildren(...selected.map(item => {
    const li = document.createElement('li');
    const title = document.createElement('strong'); title.textContent = `${item.title}${item.shared ? ' · Shared cache' : ''}`;
    const detail = document.createElement('span'); detail.textContent = `${item.files == null ? '' : item.files.toLocaleString() + ' measured files · '}${item.impact || item.description}`;
    li.append(title,detail); return li;
  }));
  for (const row of el('caches').children) row.hidden = el('cache-selected-only').checked && !row.querySelector('input').checked;
  refreshControls();
}

function invalidateCaches() {
  state.cache = null;
  el('caches').replaceChildren();
  el('ai-note').hidden = true;
  el('cache-evidence').hidden = true;
  el('cache-advice').textContent = 'Scan first to see what’s available.';
  updateCacheTotal();
}

async function scanCaches() {
  invalidateCaches();
  state.cache = await api.scanCaches(state.selected);
  el('cache-advice').textContent = state.cache.items.some(item => item.size > 0) ?
    (state.selected ? 'Tick the caches you want to clear.' : 'Choose a simulator for its caches. Shared graphics caches are listed below.') : 'No non-empty caches found.';
  renderCacheRows('caches', state.cache.items, updateCacheTotal);
  updateCacheTotal();
}

function renderCacheRows(target, items, changed) {
  el(target).replaceChildren(...items.map(item => {
    const row = document.createElement('div');
    row.className = item.size ? 'cache' : 'cache empty-cache';
    const check = document.createElement('input');
    check.type = 'checkbox';
    check.value = item.id;
    check.id = `${target === 'caches' ? 'cache' : target}-${item.id}`;
    check.dataset.empty = String(!item.size);
    const label = document.createElement('label');
    label.htmlFor = check.id;
    const name = document.createElement('strong');
    name.textContent = item.title;
    const recommendation = document.createElement('span');
    recommendation.className = 'suggested';
    recommendation.textContent = 'Suggested';
    recommendation.hidden = true;
    check.addEventListener('change', () => {
      recommendation.hidden = true;
      changed();
    });
    const description = document.createElement('small');
    description.textContent = item.description;
    label.append(name, recommendation, description);
    const size = document.createElement('span');
    size.className = 'size';
    size.textContent = formatSize(item.size);
    row.append(check, label, size);
    if (item.path) {
      const details = document.createElement('details'); details.className = 'cache-inventory';
      const summary = document.createElement('summary'); summary.textContent = `Review location & files${item.shared ? ' · shared across games' : ''}`;
      const location = document.createElement('p'); location.className = 'game-path'; location.textContent = item.path;
      const note = document.createElement('p'); note.className = 'flight-note';
      note.textContent = `${(item.files || 0).toLocaleString()} eligible ${item.files === 1 ? 'file' : 'files'} · ${item.protected || 0} protected entries excluded · ${item.unreadable || 0} unreadable entries. Largest files at scan time:`;
      const list = document.createElement('ul');
      for (const entry of item.examples || []) {const li = document.createElement('li'); li.textContent = `${entry.name} — ${formatSize(entry.size)}`; list.append(li);}
      details.append(summary, location, note, list); row.append(details);
    }
    return row;
  }));
}

function updateIds() {
  return Array.from(el('update-caches').querySelectorAll('input:checked'), input => input.value);
}

function updateCleanerTotal() {
  const ids = new Set(updateIds());
  const size = state.updates?.items.reduce((total, item) => total + (ids.has(item.id) ? item.size : 0), 0) || 0;
  el('update-size').textContent = `${formatSize(size)} selected`;
  refreshControls();
}

async function scanUpdates() {
  state.updates = null;
  el('isolate-community').checked = false;
  el('update-caches').replaceChildren();
  if (!state.selected) return;
  state.updates = await api.scanUpdates(state.selected);
  const update = state.updates;
  el('community-status').textContent = update.community_note || 'Move your add-ons aside, test MSFS, then restore them when ready.';
  el('community-path').textContent = update.isolated ? `Saved add-ons: ${update.restore_from}` : update.community;
  renderCacheRows('update-caches', update.items, updateCleanerTotal);
  updateCleanerTotal();
}

async function scanNvidia() {
  state.nvidia = state.driverReview = null;
  el('nvidia-review').hidden = true;
  el('nvidia-controls').replaceChildren();
  el('nvidia-gpu').textContent = el('nvidia-scope').textContent = '';
  if (!state.selected) return;
  state.nvidia = await api.scanNvidia(state.selected);
  const driver = state.nvidia;
  el('nvidia-status').textContent = driver.available ? `${driver.profile} · Driver ${driver.driver}` : driver.message;
  if (!driver.available) return;
  el('nvidia-gpu').textContent = driver.gpu;
  el('nvidia-scope').textContent = `${driver.exe} · ${driver.applications} executable entries share this NVIDIA profile. Global driver settings are kept.`;
  for (const setting of driver.settings) {
    const label = document.createElement('label');
    const title = document.createElement('strong');
    title.textContent = setting.label;
    const current = document.createElement('small');
    current.textContent = `Current: ${setting.current}`;
    const select = document.createElement('select');
    select.dataset.key = setting.id;
    select.dataset.unsupported = String(!setting.supported);
    for (const choice of setting.choices) select.add(new Option(choice.label, choice.id));
    const invalidate = () => { state.driverReview = null; el('nvidia-review').hidden = true; refreshControls(); };
    select.onchange = invalidate;
    label.append(title, current, select);
    if (setting.custom) {
      select.add(new Option('Custom FPS limit…', 'custom'));
      const custom = document.createElement('input');
      custom.type = 'number'; custom.min = '1'; custom.max = '1000'; custom.step = '1'; custom.value = '60';
      custom.className = 'driver-custom'; custom.hidden = true; custom.dataset.task = '';
      custom.setAttribute('aria-label', 'Custom driver frame rate limit');
      custom.oninput = invalidate;
      select.customInput = custom;
      select.onchange = () => { custom.hidden = select.value !== 'custom'; invalidate(); };
      label.append(custom);
    }
    const help = document.createElement('small');
    help.className = 'driver-help'; help.textContent = setting.help;
    label.append(help);
    el('nvidia-controls').append(label);
  }
}

async function reviewNvidia(restore = false) {
  state.driverReview = null;
  const values = Object.fromEntries(Array.from(el('nvidia-controls').querySelectorAll('select'),
    field => [field.dataset.key, field.value === 'custom' ? field.customInput.value : field.value]));
  state.driverReview = await api.reviewNvidia(state.selected, values, restore);
  el('nvidia-review').hidden = false;
  el('nvidia-review-title').textContent = restore ? 'Restore last SkyTune driver change' : 'Driver change preview';
  el('nvidia-review-status').textContent = state.driverReview.changes.length ?
    `${state.driverReview.profile} · ${state.driverReview.changes.length} change${state.driverReview.changes.length === 1 ? '' : 's'} to review` : 'Your selections match the current profile.';
  fillTable('nvidia-changes', state.driverReview.changes);
}

async function useSimulator(item, page) {
  if (capture?.state === 'recording') throw new Error('Finish or cancel the recording before switching simulators.');
  if (!state.installs.some(known => known.path === item.path)) {
    setInstalls([...state.installs, {path: item.path, label: item.label, edition: item.edition, custom: !item.detected}]);
  }
  selectInstall(item.path);
  el('sim').value = item.path;
  await api.savePreferences({selected_path: item.path});
  showPage(page);
  await refreshPageData();
}

async function showLibrary() {
  const {items} = await api.simulatorLibrary();
  el('library-empty').hidden = !!items.length;
  el('simulator-cards').replaceChildren(...items.map(item => {
    const card = document.createElement('article');
    card.className = 'simulator-card';
    const heading = document.createElement('div'); heading.className = 'panel-heading';
    const title = document.createElement('h3'); title.textContent = item.label;
    const pin = document.createElement('button'); pin.className = 'text-button'; pin.dataset.task = '';
    pin.textContent = item.favourite ? '★ Pinned' : '☆ Pin';
    pin.setAttribute('aria-pressed', String(item.favourite));
    pin.onclick = () => perform(async () => {
      await api.updateSimulator(item.id, item.name, !item.favourite); await scan();
    });
    heading.append(title, pin);
    const status = document.createElement('p');
    status.className = 'simulator-state ' + (item.available ? 'available' : '');
    status.textContent = item.available ? `MSFS ${item.edition} · Settings available` : 'Settings file unavailable';
    const summary = document.createElement('dl');
    for (const setting of item.summary) {
      const group = document.createElement('div');
      const name = document.createElement('dt'); name.textContent = setting.label;
      const value = document.createElement('dd'); value.textContent = setting.value;
      group.append(name, value); summary.append(group);
    }
    const actions = document.createElement('div'); actions.className = 'library-actions';
    for (const [title, action] of [
      ['Pre-flight', () => useSimulator(item, 'preflight')],
      ['Tune settings', () => useSimulator(item, 'optimiser')],
      ['Flight Tests', () => useSimulator(item, 'flights')],
      ['Open settings folder', () => api.openSimulatorFolder(item.path)],
    ]) {
      const button = document.createElement('button'); button.textContent = title;
      button.className = title === 'Pre-flight' ? 'button primary' : 'button';
      button.dataset.task = ''; button.dataset.simulatorAction = '';
      button.dataset.unavailable = String(!item.available);
      button.onclick = () => perform(action);
      actions.append(button);
    }
    const details = document.createElement('details'); details.className = 'library-details';
    const caption = document.createElement('summary'); caption.textContent = 'Name and settings location';
    const location = document.createElement('p'); location.textContent = item.path;
    const form = document.createElement('form'); form.className = 'library-name-form';
    const label = document.createElement('label'); label.textContent = 'Display name';
    const name = document.createElement('input'); name.maxLength = 48; name.value = item.name; name.placeholder = item.label;
    name.dataset.task = ''; label.append(name);
    const save = document.createElement('button'); save.type = 'submit'; save.className = 'button';
    save.dataset.task = ''; save.textContent = 'Save name';
    form.append(label, save);
    form.onsubmit = event => { event.preventDefault(); perform(async () => {
      await api.updateSimulator(item.id, name.value, item.favourite); await scan(); message('Simulator details saved.');
    }); };
    details.append(caption, location, form);
    if (item.saved) {
      const remove = document.createElement('button'); remove.className = 'text-button'; remove.dataset.task = '';
      remove.dataset.simulatorAction = ''; remove.textContent = item.detected ? 'Reset library details' : 'Forget saved location';
      remove.onclick = () => perform(async () => {
        await api.removeSimulator(item.id);
        if (!item.detected) {
          if (state.selected === item.path) selectInstall('');
          state.installs = state.installs.filter(known => known.path !== item.path);
        }
        await scan(); message('Library entry updated. Simulator files are kept.');
      });
      details.append(remove);
    }
    card.append(heading, status, summary, actions, details);
    return card;
  }));
}

function preparationValues() {
  return {aircraft: el('preflight-aircraft').value, conditions: el('preflight-conditions').value,
    note: el('preflight-note').value,
    checks: Array.from(el('preflight-tasks').querySelectorAll('input:checked'), input => input.value)};
}

async function savePreparation() {
  preparation = await api.savePreflight(state.selected, preparationValues());
  preflightPath = state.selected;
  el('preflight-saved').textContent = 'Preparation saved for this simulator.';
  updateChecklistProgress();
}

async function showPreflight() {
  el('preflight-checks').replaceChildren();
  el('preflight-settings').replaceChildren();
  if (!state.selected) {
    el('preflight-checked').textContent = 'Choose a simulator to review your flight preparation.';
    el('preflight-form').reset();
    el('preflight-tasks').replaceChildren();
    preparationTasks = {};
    updateChecklistProgress();
    return;
  }
  const result = await api.preflight(state.selected);
  preparation = result.plan;
  preflightPath = state.selected;
  el('preflight-checked').textContent = 'Checked ' + new Date().toLocaleTimeString();
  for (const check of result.checks) {
    const row = document.createElement('button'); row.className = 'readiness-row ' + check.state; row.dataset.task = '';
    const dot = document.createElement('span'); dot.className = 'status-dot';
    const name = document.createElement('strong'); name.textContent = check.title;
    const value = document.createElement('span'); value.textContent = check.value;
    const arrow = document.createElement('span'); arrow.textContent = '→';
    row.append(dot, name, value, arrow); row.onclick = () => navigate(check.page);
    el('preflight-checks').append(row);
  }
  for (const setting of result.settings) {
    const group = document.createElement('div');
    const label = document.createElement('dt'); label.textContent = setting.label;
    const value = document.createElement('dd'); value.textContent = setting.value;
    group.append(label, value); el('preflight-settings').append(group);
  }
  el('preflight-aircraft').value = result.plan.aircraft;
  el('preflight-conditions').value = result.plan.conditions;
  el('preflight-note').value = result.plan.note;
  el('preflight-saved').textContent = 'Save changes before switching pages.';
  preparationTasks = result.tasks;
  renderPreparationTasks();

}

function fillFlightPreparation() {
  if (preflightPath === state.selected && preparation) {
    if (!el('flight-aircraft').value) el('flight-aircraft').value = preparation.aircraft;
    if (!el('flight-scenario').value) el('flight-scenario').value = preparation.conditions;
  }
}

const HELP_GUIDES = [
  {id:'recording', label:'Recording is blocked', title:'Get a usable performance sample',
    summary:'A verified recorder can still need Windows permission. SkyTune only requests it when you start a recording.',
    steps:['Add your gameplay EXE in Game Library, load a repeatable scene and start a normal recording. MSFS-specific recording is also available in Flight Tests.',
      'If Windows denies the capture, use “Record with Windows permission” and approve the Windows prompt yourself.',
      'If you cannot approve the prompt, add a DevMode sample instead. Keep the FPS reading and MainThread / GPU times together.'],
    actions:[['Open recorder','flights','capture-title'],['Add DevMode sample','flights','flight-capture-title']]},
  {id:'stutters', label:'Stutters or low FPS', title:'Find the limit before changing settings',
    summary:'One repeatable sample gives you a better starting point than changing several settings at once.',
    steps:['Record a baseline in the aircraft, airport and weather where the problem occurs.',
      'Use the Advisor with your DevMode reading, or review a recommendation in the Optimiser. Select only the changes you want.',
      'Repeat the same flight with the same FPS measure and compare the saved samples. Recently cleared shader caches need time to rebuild.'],
    actions:[['Record a baseline','flights','capture-title'],['Open AI Advisor','advisor']]},
  {id:'blur', label:'Blur or cockpit ghosting', title:'Review image clarity one setting at a time',
    summary:'Native anti-aliasing, render scale and sharpening affect image clarity in different ways.',
    steps:['Read the saved PC or VR display settings. Check anti-aliasing and render scale before making a change.',
      'Save a graphics profile, then preview your selected display changes. Close MSFS before applying them.',
      'If you use an external renderer, compare with its optional effects disabled in that renderer. Use the renderer’s own documentation for troubleshooting.'],
    actions:[['Review display settings','optimiser','display-controls-title'],['Save a graphics profile','profiles']]},
  {id:'update', label:'Problems after an update', title:'Test the simulator with a clear recovery path',
    summary:'Keep your add-ons and choose cache resets deliberately. Rebuilding caches can briefly increase stutter.',
    steps:['Close MSFS and scan Update Cleaner. Review the cache descriptions before selecting anything.',
      'If you want to rule out Community add-ons, review moving Community to Community-old. SkyTune checks for name conflicts first.',
      'Test a flight with the isolated add-ons. Return to Update Cleaner to restore Community when you are ready.'],
    actions:[['Review Update Cleaner','updates'],['Review backups','backups']]},
  {id:'undo', label:'Undo a graphics change', title:'Return to a known setup',
    summary:'Start with the change you made most recently. A graphics backup does not restore driver settings or renderer files.',
    steps:['Close MSFS. Use Undo last graphics apply on Home if it is available.',
      'Otherwise open Backup History, compare the saved values and confirm the backup you want to restore.',
      'For a SkyTune NVIDIA change, use the restore control on its page. It checks whether the saved recovery still matches the current driver profile.'],
    actions:[['Review graphics backups','backups'],['Open NVIDIA Control','nvidia']]},
];

function openHelpDestination(page, target) {
  perform(async () => {
    if (!state.selected) { showPage('library'); await showLibrary(); message('Choose a simulator to use this tool.'); return; }
    showPage(page); await refreshPageData();
    if (target === 'flight-capture-title') flightForm(true);
    if (target) el(target)?.scrollIntoView({block:'start'});
  });
}

function selectHelpTopic(id) {
  const guide = HELP_GUIDES.find(item => item.id === id) || HELP_GUIDES[0];
  for (const button of el('help-topics').children) button.setAttribute('aria-pressed', String(button.dataset.topic === guide.id));
  el('help-title').textContent = guide.title;
  el('help-summary').textContent = guide.summary;
  el('help-steps').replaceChildren(...guide.steps.map(text => {const item = document.createElement('li'); item.textContent = text; return item;}));
  el('help-actions').replaceChildren(...guide.actions.map(([title, page, target], index) => {
    const button = document.createElement('button'); button.className = 'button' + (index ? '' : ' primary');
    button.textContent = title; button.dataset.task = '';
    button.onclick = () => openHelpDestination(page, target); return button;
  }));
  refreshControls();
}

async function showTools() {
  if (!el('help-title').textContent) selectHelpTopic('recording');
  el('tools-checked').textContent = 'Checking bundled and linked files…';
  el('tool-cards').replaceChildren();
  let health;
  try { health = await api.toolHealth(state.selected); }
  catch (error) { el('tools-checked').textContent = 'Tool check unavailable. Refresh to try again.'; throw error; }
  el('tool-cards').replaceChildren(...health.items.map(item => {
    const card = document.createElement('article'); card.className = 'tool-card'; card.dataset.tool = item.id;
    const badge = document.createElement('span'); badge.className = 'tool-state ' + item.state; badge.textContent = item.status;
    const heading = document.createElement('h3'); heading.textContent = item.title;
    const note = document.createElement('p'); note.textContent = item.note;
    const button = document.createElement('button'); button.className = 'text-button'; button.textContent = item.action + ' →';
    button.dataset.task = ''; button.onclick = () => openHelpDestination(item.page);
    card.append(badge, heading, note, button); return card;
  }));
  el('tools-checked').textContent = 'Checked ' + new Date().toLocaleTimeString(undefined, {hour:'2-digit',minute:'2-digit'}) + ' · read-only checks';
}

const SEASONAL = {
  start: new Date(2026, 11, 1), end: new Date(2026, 11, 31, 23, 59, 59),
};
function christmasSeason(now = new Date()) {
  return now >= SEASONAL.start && now <= SEASONAL.end;
}
function seasonChoice() {
  try { return localStorage.getItem('skytune-season') || 'auto'; } catch { return 'auto'; }
}
function seasonStatusText() {
  const stored = seasonChoice();
  const on = document.documentElement.dataset.season === 'christmas';
  if (stored === 'auto') return on ? 'Christmas look is on automatically for December.' : 'Christmas look is off; it turns on automatically each December.';
  return on ? 'Christmas look is on.' : 'Christmas look is off.';
}
function applySeason(now = new Date()) {
  const stored = seasonChoice();
  const on = stored === 'christmas' || (stored === 'auto' && christmasSeason(now));
  document.documentElement.dataset.season = on ? 'christmas' : '';
  if (!on) {
    for (const selector of ['.snow-layer', '.season-garland', '.season-greeting', '.season-lights', '.season-ribbon', '.season-snowdrift', '.season-frost']) document.querySelector(selector)?.remove();
    return on;
  }
  let layer = document.querySelector('.snow-layer');
  if (!layer) {
    layer = document.createElement('div');
    layer.className = 'snow-layer';
    layer.setAttribute('aria-hidden', 'true');
    for (let index = 0; index < 80; index += 1) {
      const flake = document.createElement('span');
      const sparkle = index % 8 === 0;
      const near = index % 7 === 0;
      flake.textContent = sparkle ? '✦' : index % 3 === 0 ? '❄' : '•';
      if (sparkle) flake.classList.add('sparkle');
      if (near) flake.classList.add('near');
      flake.style.left = `${(index * 17.3 + (index % 7) * 5.1) % 100}%`;
      flake.style.setProperty('--size', `${near ? 16 + (index % 4) * 4 : 7 + (index % 6) * 2.5}px`);
      flake.style.setProperty('--duration', `${near ? 7 + (index % 5) * 1.4 : 11 + (index % 8) * 1.8}s`);
      flake.style.setProperty('--delay', `${-(index * 0.73) % 20}s`);
      flake.style.setProperty('--drift', `${((index % 9) - 4) * 9}px`);
      flake.style.setProperty('--opacity', `${near ? 0.35 + (index % 4) * 0.1 : 0.35 + (index % 5) * 0.12}`);
      flake.style.setProperty('--blur', `${near ? 1.2 + (index % 3) * 0.6 : 0}px`);
      flake.style.setProperty('--twinkle', `${1.8 + (index % 5) * 0.5}s`);
      layer.append(flake);
    }
    document.body.append(layer);
  }
  if (!document.querySelector('.season-garland')) {
    const garland = document.createElement('div');
    garland.className = 'season-garland';
    garland.setAttribute('aria-hidden', 'true');
    const colors = ['#ff5c5c', '#ffd166', '#3ddc84', '#60a5fa', '#ff8a5c', '#f472b6'];
    for (let index = 0; index < 11; index += 1) {
      const bulb = document.createElement('span');
      bulb.className = 'bulb';
      bulb.style.setProperty('--c', colors[index % colors.length]);
      bulb.style.setProperty('--d', `${(index % 4) * 0.35}s`);
      garland.append(bulb);
    }
    document.querySelector('.sidebar')?.prepend(garland);
  }
  if (!document.querySelector('.season-greeting')) {
    const greeting = document.createElement('div');
    greeting.className = 'season-greeting';
    greeting.setAttribute('aria-hidden', 'true');
    const tree = document.createElement('span'); tree.className = 'season-tree';
    const star = document.createElement('i'); star.className = 'tree-star'; star.textContent = '★';
    const t1 = document.createElement('i'); t1.className = 'tree-tier t1';
    const t2 = document.createElement('i'); t2.className = 'tree-tier t2';
    const t3 = document.createElement('i'); t3.className = 'tree-tier t3';
    const trunk = document.createElement('i'); trunk.className = 'tree-trunk';
    tree.append(star, t1, t2, t3, trunk);
    const text = document.createElement('strong'); text.textContent = 'Merry Christmas';
    const right = document.createElement('span'); right.textContent = '❄';
    greeting.append(tree, text, right);
    const engine = document.querySelector('.sidebar .engine');
    if (engine) engine.before(greeting); else document.querySelector('.sidebar')?.append(greeting);
  }
  if (!document.querySelector('.season-lights')) {
    const lights = document.createElement('div');
    lights.className = 'season-lights';
    lights.setAttribute('aria-hidden', 'true');
    const colors = ['#ff5c5c', '#ffd166', '#3ddc84', '#60a5fa', '#ff8a5c'];
    for (let index = 0; index < 22; index += 1) {
      const light = document.createElement('span');
      light.style.setProperty('--c', colors[index % colors.length]);
      light.style.setProperty('--d', `${(index % 5) * 0.28}s`);
      lights.append(light);
    }
    document.querySelector('main')?.prepend(lights);
  }
  if (!document.querySelector('.season-ribbon')) {
    const ribbon = document.createElement('div');
    ribbon.className = 'season-ribbon';
    ribbon.setAttribute('aria-hidden', 'true');
    ribbon.textContent = 'Merry Christmas from Sierra Originals';
    document.querySelector('.home-hero')?.append(ribbon);
  }
  if (!document.querySelector('.season-snowdrift')) {
    const drift = document.createElement('div');
    drift.className = 'season-snowdrift';
    drift.setAttribute('aria-hidden', 'true');
    document.body.append(drift);
  }
  if (!document.querySelector('.season-frost')) {
    const frost = document.createElement('div');
    frost.className = 'season-frost';
    frost.setAttribute('aria-hidden', 'true');
    document.body.append(frost);
  }
  return on;
}
function syncSeasonButtons() {
  const stored = seasonChoice();
  const mode = stored === 'christmas' ? 'christmas' : stored === 'off' ? 'off' : 'auto';
  for (const button of document.querySelectorAll('[data-season-choice]')) {
    const active = button.dataset.seasonChoice === mode;
    button.setAttribute('aria-pressed', String(active));
    button.classList.toggle('primary', active);
  }
  const status = document.getElementById('season-status');
  if (status) status.textContent = seasonStatusText();
}
function setSeasonChoice(choice) {
  try { localStorage.setItem('skytune-season', choice); } catch { /* A locked-down profile keeps the automatic season. */ }
  applySeason();
  syncSeasonButtons();
}
for (const button of document.querySelectorAll('[data-season-choice]')) {
  button.onclick = () => setSeasonChoice(button.dataset.seasonChoice);
}
applySeason();
syncSeasonButtons();

const PAGE_GROUPS = {
  home: 'home', games: 'games', performance: 'performance',
  wizard: 'tuning', gameprofiles: 'tuning', optimiser: 'tuning', advanced: 'tuning',
  preflight: 'flight', flights: 'flight', journal: 'flight',
  library: 'tools', profiles: 'tools', creators: 'tools', advisor: 'tools', cleaner: 'tools', updates: 'tools', nvidia: 'tools', backups: 'tools', tools: 'tools',
  settings: 'settings',
};
const GROUP_PAGES = {
  home: ['home'], games: ['games'], performance: ['performance'],
  tuning: ['wizard', 'gameprofiles', 'optimiser', 'advanced'],
  flight: ['preflight', 'flights', 'journal'],
  tools: ['library', 'profiles', 'creators', 'advisor', 'cleaner', 'updates', 'nvidia', 'backups', 'tools'],
  settings: ['settings'],
};
const GROUP_TITLES = { home: 'Home', games: 'Games', performance: 'Performance', tuning: 'Tuning', flight: 'Flight', tools: 'Tools', settings: 'Settings' };
const PAGE_META = {
  home: ['Home', 'MSFS overview'], games: ['Games', 'Your library'], performance: ['Performance', 'Dashboard'],
  wizard: ['Tuning', 'Guided Tuning Wizard'], gameprofiles: ['Tuning', 'Game Tuning Profiles'],
  optimiser: ['Tuning', 'Optimiser'], advanced: ['Tuning', 'Advanced Tuning'], preflight: ['Flight', 'Pre-flight'],
  flights: ['Flight', 'Flight Tests'], journal: ['Flight', 'Session Journal'], library: ['Tools', 'Simulators'],
  profiles: ['Tools', 'Graphics Profiles'], creators: ['Tools', 'Creator Setups'], advisor: ['Tools', 'AI Advisor'],
  cleaner: ['Tools', 'AI Cleaner'], updates: ['Tools', 'Update Cleaner'], nvidia: ['Tools', 'MSFS NVIDIA'],
  backups: ['Tools', 'Backup History'], tools: ['Tools', 'Tools & Help'], settings: ['Settings', 'Appearance & preferences'],
};
state.group = 'home';
state.lastPageByGroup = {};
state.theme = 'plum';

function toast(title, detail = '') {
  const stack = el('toast-stack');
  if (!stack) return;
  const node = document.createElement('div');
  node.className = 'toast';
  const icon = document.createElement('span'); icon.className = 'toast-icon'; icon.textContent = '✓';
  const copy = document.createElement('div');
  const strong = document.createElement('strong'); strong.textContent = title;
  copy.append(strong);
  if (detail) { const small = document.createElement('small'); small.textContent = detail; copy.append(small); }
  node.append(icon, copy);
  stack.append(node);
  setTimeout(() => { node.classList.add('out'); setTimeout(() => node.remove(), 300); }, 3600);
}

function themeChoice() {
  try { const stored = localStorage.getItem('skytune-theme'); if (['graphite', 'plum', 'pearl', 'airborne', 'sierra'].includes(stored)) return stored; } catch { /* keep default */ }
  return 'plum';
}
function applyTheme(theme, announce = false) {
  const next = ['graphite', 'plum', 'pearl', 'airborne', 'sierra'].includes(theme) ? theme : 'plum';
  state.theme = next;
  document.documentElement.dataset.theme = next;
  try { localStorage.setItem('skytune-theme', next); } catch { /* keep default */ }
  for (const button of document.querySelectorAll('[data-theme-choice]')) {
    button.setAttribute('aria-pressed', String(button.dataset.themeChoice === next));
  }
  if (announce) {
    const names = { graphite: 'Graphite', plum: 'Plum', pearl: 'Pearl', airborne: 'AirborneGeek', sierra: 'Sierra' };
    toast('Theme changed', `You're now using ${names[next]}.`);
  }
}
function applyMotion() {
  let reduced = false;
  try { reduced = localStorage.getItem('skytune-motion') === 'reduced'; } catch { /* keep default */ }
  if (reduced) document.documentElement.dataset.motion = 'reduced';
  else delete document.documentElement.dataset.motion;
  const toggle = el('subtle-motion');
  if (toggle) toggle.checked = !reduced;
}
function startPageChoice() {
  try { const stored = localStorage.getItem('skytune-start-page'); if (['home', 'performance', 'games', 'wizard', 'flights', 'settings'].includes(stored)) return stored; } catch { /* keep default */ }
  return 'games';
}
function syncStartPage() {
  const select = el('start-page');
  if (select) select.value = startPageChoice();
}
function updateHomeGreeting() {
  const title = el('home-greeting-title');
  if (title) {
    const hour = new Date().getHours();
    title.textContent = hour < 12 ? 'Good morning.' : hour < 18 ? 'Good afternoon.' : 'Good evening.';
  }
  const sub = el('home-greeting-sub');
  if (sub) {
    const games = typeof gameDesk !== 'undefined' && Array.isArray(gameDesk.items) ? gameDesk.items.length : 0;
    const sims = state.installs?.length || 0;
    sub.textContent = `${games} game${games === 1 ? '' : 's'} on this PC · ${sims} simulator${sims === 1 ? '' : 's'} ready`;
  }
}
function filterSideNav() {
  const input = el('side-search');
  const query = input ? input.value.trim().toLocaleLowerCase() : '';
  for (const button of document.querySelectorAll('#side-nav .nav')) {
    if (button.hidden) continue;
    button.style.display = !query || button.textContent.toLocaleLowerCase().includes(query) ? '' : 'none';
  }
}
function syncChrome(page) {
  const group = PAGE_GROUPS[page] || 'home';
  state.group = group;
  state.lastPageByGroup[group] = page;
  for (const button of document.querySelectorAll('.rail-btn')) {
    const active = button.dataset.group === group;
    button.classList.toggle('current', active);
    if (active) button.setAttribute('aria-current', 'page'); else button.removeAttribute('aria-current');
  }
  const sideNav = el('side-nav');
  const sideGames = el('side-games');
  if (sideNav && sideGames) {
    sideNav.hidden = group === 'games';
    sideGames.hidden = group !== 'games';
  }
  const sideTitle = el('side-title');
  if (sideTitle) sideTitle.textContent = GROUP_TITLES[group] || 'Home';
  const sideCount = el('side-count');
  if (sideCount) {
    if (group === 'games') sideCount.textContent = (el('games-count')?.textContent || '').replace(' saved', '');
    else sideCount.textContent = String(GROUP_PAGES[group]?.length || 0);
  }
  const sideSearchWrap = el('side-search-wrap');
  if (sideSearchWrap) sideSearchWrap.hidden = group === 'games';
  const sideAdd = el('side-add');
  if (sideAdd) sideAdd.hidden = group !== 'games';
  const sideTip = el('side-tip');
  if (sideTip) sideTip.hidden = group === 'games';
  const sideSearch = el('side-search');
  if (sideSearch && group !== 'games') sideSearch.value = '';
  for (const button of document.querySelectorAll('#side-nav .nav')) {
    const match = button.dataset.group === group;
    button.hidden = !match;
    if (match) button.style.display = '';
  }
  const meta = PAGE_META[page] || [GROUP_TITLES[group] || 'Home', ''];
  const topTitle = el('topbar-title');
  if (topTitle) topTitle.textContent = meta[0];
  const topSub = el('topbar-sub');
  if (topSub) topSub.textContent = meta[1];
  if (page === 'home') updateHomeGreeting();
  document.body.classList.remove('side-open');
}
function showPage(page) {
  state.page = page;
  message('');
  const seasonStatus = document.getElementById('season-status');
  if (seasonStatus) seasonStatus.textContent = seasonStatusText();
  for (const name of ['home', 'games', 'performance', 'wizard', 'gameprofiles', 'library', 'preflight', 'optimiser', 'creators', 'profiles', 'flights', 'journal', 'advisor', 'cleaner', 'updates', 'nvidia', 'backups', 'advanced', 'settings', 'tools']) {
    el(name).hidden = page !== name;
    el(`${name}-nav`).classList.toggle('current', page === name);
    if (page === name) el(`${name}-nav`).setAttribute('aria-current', 'page');
    else el(`${name}-nav`).removeAttribute('aria-current');
  }
  const gamePage = ['games', 'performance', 'wizard'].includes(page);
  document.querySelector('.sim-picker').hidden = gamePage;
  el('game-topbar').hidden = true;
  el('refresh').hidden = gamePage;
  el('saved-drafts-open').hidden = gamePage;
  syncChrome(page);
  window.scrollTo(0, 0);
}

for (const button of document.querySelectorAll('.rail-btn')) {
  button.onclick = () => {
    const group = button.dataset.group;
    const page = state.lastPageByGroup[group] || GROUP_PAGES[group]?.[0];
    if (page) navigate(page);
  };
}
el('rail-help').onclick = () => el('shortcuts-open').click();
el('side-toggle').onclick = () => document.body.classList.toggle('side-open');
el('side-add').onclick = () => el('games-add').click();
el('side-refresh').onclick = () => perform(refreshPageData);
el('side-search').oninput = filterSideNav;
el('home-tools').onclick = () => navigate('tools');
for (const button of document.querySelectorAll('.ingame-tab')) button.onclick = () => navigate(button.dataset.goto);
for (const button of document.querySelectorAll('[data-theme-choice]')) button.onclick = () => applyTheme(button.dataset.themeChoice, true);
el('subtle-motion').onchange = (event) => {
  try { localStorage.setItem('skytune-motion', event.target.checked ? 'subtle' : 'reduced'); } catch { /* keep default */ }
  applyMotion();
  toast('Motion changed', event.target.checked ? 'Subtle motion is on.' : 'Animations are off.');
};
el('start-page').onchange = (event) => {
  try { localStorage.setItem('skytune-start-page', event.target.value); } catch { /* keep default */ }
  toast('Start page changed', `SkyTune will open on ${event.target.selectedOptions[0]?.textContent || event.target.value}.`);
};
applyTheme(themeChoice());
applyMotion();
syncStartPage();

async function refreshPageData() {
  if (state.page === 'games') await showGames();
  if (state.page === 'performance' && typeof showPerformance === 'function') await showPerformance();
  if (state.page === 'wizard' && typeof showWizard === 'function') await showWizard();
  if (state.page === 'gameprofiles' && typeof gpShow === 'function') await gpShow();
  if (state.page === 'tools') await showTools();
  if (state.page === 'settings') renderAppUpdate(await api.appUpdateStatus());
  if (state.page === 'advanced') await showAdvancedControls();
  if (state.page === 'optimiser') await showDisplayControls();
  if (state.page === 'creators') { renderCreatorLibrary(); showCreator(); }
  if (state.page === 'journal') await showJournal();
  if (state.page === 'library') await showLibrary();
  if (state.page === 'preflight') await showPreflight();
  if (state.page === 'home') await showHome();
  if (state.page === 'settings') await showPreferences();
  if (state.page === 'profiles') await showProfiles();
  if (state.page === 'flights') await showFlightTests();
  if (state.page === 'cleaner' && !state.cache) await scanCaches();
  if (state.page === 'backups') await showBackups();
  if (state.page === 'updates' && !state.updates) await scanUpdates();
  if (state.page === 'nvidia' && !state.nvidia) await scanNvidia();
}

function navigate(page) {
  if (state.busy || page === state.page) return;
  showPage(page);
  perform(refreshPageData);
}

function reviewSetup(result) {
  showPage('optimiser');
  el('creator').value = '';
  showCreator();
  showPreview(result);
  el('review-title').scrollIntoView({ block: 'nearest' });
}

function savedCard(item, line, detail, actions) {
  const row = document.createElement('article');
  row.className = 'fix';
  const content = document.createElement('div');
  const title = document.createElement('h3');
  title.textContent = item.name;
  const meta = document.createElement('p');
  meta.textContent = line;
  const note = document.createElement('small');
  note.textContent = detail;
  note.hidden = !detail;
  content.append(title, meta, note);
  const buttons = document.createElement('div');
  buttons.className = 'button-row';
  for (const [label, action, isReview] of actions) {
    const button = document.createElement('button');
    button.className = 'button compact';
    button.textContent = label;
    button.dataset.task = '';
    if (isReview) button.dataset.reviewSetup = '';
    button.onclick = () => perform(action);
    buttons.append(button);
  }
  row.append(content, buttons);
  return row;
}

async function showProfiles() {
  const { profiles } = await api.profiles();
  el('profiles-empty').hidden = !!profiles.length;
  el('profile-list').replaceChildren(...profiles.map(item => {
    const edition = ['2020', '2024'].includes(item.edition) ? `MSFS ${item.edition}` : 'Simulator edition unspecified';
    return savedCard(item, `${edition} · ${item.count} settings`, item.note, [
      ['Review settings', async () => reviewSetup(await api.reviewProfile(state.selected, item.id)), true],
      ['Export', async () => { if (await api.exportProfile(item.id)) message('Profile exported.'); }],
      ['Delete', async () => {
        const result = await api.deleteProfile(item.id);
        if (result.deleted) { await showProfiles(); message('Profile deleted.'); }
      }],
    ]);
  }));
}

function showCapture(next, note = '') {
  capture = next;
  const recording = next.state === 'recording';
  const ready = next.state === 'ready';
  const progress = el('capture-progress');
  progress.hidden = !recording;
  el('capture-cancel').hidden = !recording;
  el('capture-elevated').hidden = next.state !== 'permission_required';
  el('capture-result').hidden = !ready;
  const status = el('capture-status');
  let text = 'Load into a flight. You’ll have 8 seconds to switch back to MSFS. Press Insert in-game for the SkyTune Capture menu.';
  if (recording) {
    progress.max = next.duration;
    progress.value = Math.max(0, next.elapsed - next.delay);
    text = next.elapsed < next.delay
      ? `Return to MSFS. Recording starts in ${Math.ceil(next.delay - next.elapsed)} s.`
      : `Recording MSFS · ${Math.max(0, Math.ceil(next.duration - progress.value))} s remaining`;
  } else if (ready) {
    const metrics = next.metrics;
    el('capture-fps').textContent = metrics.present_fps.toFixed(1);
    el('capture-low').textContent = metrics.low_1_fps.toFixed(1);
    el('capture-p99').textContent = `${metrics.p99_ms.toFixed(1)} ms`;
    text = `${metrics.duration} seconds · ${metrics.frames.toLocaleString()} frame intervals · ready to save`;
    el('capture-pacing').textContent = pacingText(metrics);
    recordedGraph('capture-canvas', metrics);
  } else if (next.state === 'permission_required') {
    text = 'Windows needs permission to record performance. Choose Record with Windows permission, then approve the Windows prompt.';
  } else if (next.installed === false) {
    text = 'SkyTune Capture is unavailable. Run SkyTune Setup to restore it.';
  }
  if (status.textContent !== (note || text)) status.textContent = note || text;
  el('capture-badge').textContent = recording ? 'Recording' : ready ? 'Capture complete' :
    next.installed === false ? 'Unavailable' : 'SkyTune Capture';
  el('capture-badge').classList.toggle('active', recording);
  refreshControls();
}

function clearCapture(note = '', next = {state: 'idle'}) {
  clearTimeout(captureTimer);
  captureRevision++;
  capturePath = '';
  if (flightCaptureToken) flightForm(false);
  if (trialCaptureToken) el('trial-after-form').hidden = true;
  trialCaptureToken = '';
  showCapture(next, note);
}

function pollCapture(revision) {
  captureTimer = setTimeout(async () => {
    try {
      const next = await api.captureStatus();
      if (revision !== captureRevision) return;
      showCapture(next);
      if (next.state === 'recording') pollCapture(revision);
    } catch (error) {
      if (revision === captureRevision) clearCapture(String(error.message || error)
        .replace(/^Error invoking remote method '[^']+': (Error: )?/, ''));
    }
  }, 500);
}

function flightForm(open, token = '') {
  flightCaptureToken = open ? token : '';
  el('flight-recorded-source').hidden = !flightCaptureToken;
  el('flight-readout-field').hidden = !!flightCaptureToken;
  el('flight-readout').required = !flightCaptureToken;
  el('flight-form').hidden = !open;
  el('open-flight-form').setAttribute('aria-expanded', String(open));
  if (open) { fillFlightPreparation(); el('flight-name').focus(); }
}

async function showFlightTests(latestId = '') {
  if (!capture) showCapture(await api.captureStatus());
  const { tests } = state.selected ? await api.flightTests(state.selected) : { tests: [] };
  savedFlights = tests;
  renderSavedFlights();
  if (!tests.some(test => test.id === flightDetailId)) {
    flightDetailId = '';
    el('flight-detail').hidden = true;
  }
  el('flight-pickers').hidden = tests.length < 2;
  const ids = new Set(tests.map(item => item.id));
  for (const [target, fallback] of [['flight-first', tests[1]], ['flight-second', tests[0]]]) {
    const select = el(target);
    const old = select.value;
    select.replaceChildren(...tests.map(item => new Option(item.name, item.id)));
    select.value = ids.has(old) ? old : fallback?.id || '';
  }
  if (latestId) {
    el('flight-second').value = latestId;
    if (el('flight-first').value === latestId) el('flight-first').value = tests.find(test => test.id !== latestId)?.id || '';
  }
  await showTrial(tests, latestId);
  await showFlightComparison();
}

function renderSavedFlights() {
  const query = el('flight-search').value.trim().toLocaleLowerCase();
  const tests = savedFlights.filter(item => [item.name, item.aircraft, item.scenario,
    item.metrics.duration ? 'SkyTune Capture' : 'DevMode'].join(' ').toLocaleLowerCase().includes(query));
  el('flights-empty').hidden = !!tests.length;
  el('flights-empty').textContent = query ? 'No saved tests match your search.' :
    state.selected ? 'Saved samples for this simulator appear here.' : 'Choose a simulator to see its flight tests.';
  el('flight-list').replaceChildren(...tests.map(item => {
    const labels = [new Date(item.created).toLocaleDateString(), item.aircraft, item.scenario];
    if (item.metrics.fps) labels.push(`${item.metrics.fps} FPS`);
    if (item.metrics.present_fps) labels.push(`SkyTune Capture · ${item.metrics.duration} s · ${item.metrics.present_fps} FPS · ${item.metrics.low_1_fps} FPS 1% low`);
    return savedCard(item, labels.filter(Boolean).join(' · '), item.notes, [
      ['View results', () => showFlightDetail(item.id)],
      ['Review settings', async () => reviewSetup(await api.reviewFlightTest(state.selected, item.id)), true],
      ['Delete', async () => {
        const result = await api.deleteFlightTest(item.id);
        if (result === true) { await showFlightTests(); message('Flight test deleted.'); }
      }],
    ]);
  }));
}

async function showFlightDetail(id) {
  const test = await api.flightDetails(id);
  flightDetailId = id;
  el('flight-detail').hidden = false;
  el('flight-detail-title').textContent = test.name;
  el('flight-detail-meta').textContent = [new Date(test.created).toLocaleString(), test.aircraft, test.scenario].filter(Boolean).join(' · ');
  const labels = {fps: 'DevMode FPS', main_ms: 'Main-thread time', gpu_ms: 'GPU time',
    present_fps: 'Average present FPS', low_1_fps: '1% low FPS', p99_ms: '99th percentile frame time'};
  el('flight-detail-metrics').replaceChildren(...Object.entries(labels).filter(([key]) => key in test.metrics).map(([key, label]) => {
    const group = document.createElement('div');
    const term = document.createElement('dt'); term.textContent = label;
    const value = document.createElement('dd');
    value.textContent = test.metrics[key].toFixed(1) + (key.endsWith('_ms') ? ' ms' : '');
    group.append(term, value);
    return group;
  }));
  el('flight-detail-pacing').textContent = pacingText(test.metrics);
  recordedGraph('flight-detail-canvas', test.metrics);
  el('flight-detail').scrollIntoView({block: 'start'});
}

async function showTrial(tests, latestId = '') {
  state.trial = state.selected ? await api.trialStatus(state.selected) : null;
  const trial = state.trial;
  const selected = latestId || el('trial-baseline').value;
  el('trial-baseline').replaceChildren(...tests.map(test => new Option(test.name, test.id)));
  if (tests.some(test => test.id === selected)) el('trial-baseline').value = selected;
  el('trial-start-area').hidden = !!trial?.active;
  el('trial-active').hidden = !trial?.active;
  if (!trial?.active) el('trial-after-form').hidden = true;
  el('trial-last-result').hidden = !trial?.completed;
  el('trial-status').textContent = trial?.message || (trial?.active ? (trial.can_finish ?
    `${trial.changed} ${trial.changed === 1 ? 'setting differs' : 'settings differ'} from the baseline. Repeat the flight and record the after sample.` :
    'Baseline linked. Review and apply a graphics change, then return here for the after sample.') :
    'Start with a saved baseline whose settings match the simulator’s current file. Record the aircraft and conditions so you can repeat them.');
  el('trial-baseline-detail').textContent = trial?.baseline ? `${trial.baseline.name} · ${trial.baseline.aircraft} · ${trial.baseline.scenario}` : '';
}

async function showFlightComparison() {
  el('test-comparison').hidden = true;
  const first = el('flight-first').value;
  const second = el('flight-second').value;
  const status = el('flight-compare-status');
  if (!first || !second) { status.textContent = 'Save two samples from the same flight conditions.'; return; }
  if (first === second) { status.textContent = 'Choose two different flight tests.'; return; }
  const result = await api.compareFlightTests(first, second);
  frameGraph('comparison-canvas', result.timelines.filter(Boolean).length === 2
    ? result.timelines.map((metrics, index) => ({
      label: index ? 'After peak intervals' : 'Baseline peak intervals',
      color: index ? '#71eed7' : '#8ca9c3', seconds: metrics.span_seconds,
      values: metrics.timeline.map(point => point?.[1] ?? null),
    })) : []);
  status.textContent = result.mismatches.length
    ? `Different ${result.mismatches.join(' and ')} can affect the results.`
    : 'Match aircraft, route, position and weather for the most useful comparison.';
  if (!result.metrics.length) status.textContent += ' Add a shared metric to compare performance.';
  el('test-comparison').hidden = false;
  el('comparison-assessment').className = 'comparison-assessment ' + result.assessment.status;
  el('comparison-verdict').textContent = result.assessment.title;
  el('comparison-note').textContent = result.assessment.notes.join(' ');
  el('comparison-warnings').replaceChildren(...result.assessment.warnings.map(text => {
    const row = document.createElement('li'); row.textContent = text; return row;
  }));
  el('comparison-warnings').hidden = !result.assessment.warnings.length;
  el('flight-limits').textContent = result.captures.some(Boolean)
    ? result.captures.map(seconds => seconds ? `SkyTune Capture · ${seconds} s` : 'DevMode').join(' → ')
    : `Reported limit · ${result.limits.before} → ${result.limits.after}`;
  el('test-metrics').hidden = !result.metrics.length;
  fillTable('test-deltas', result.metrics, ['label', 'before', 'after', 'change', 'percent']);
  el('comparison-bars').replaceChildren(...result.assessment.bars.map(metric => {
    const card = document.createElement('div');
    card.className = 'metric-comparison ' + metric.trend;
    const title = document.createElement('strong');
    title.textContent = metric.label;
    const direction = document.createElement('small');
    direction.textContent = metric.direction;
    card.append(title, direction);
    for (const [key, label] of [['before', 'Baseline'], ['after', 'After']]) {
      const caption = document.createElement('span');
      caption.textContent = `${label} · ${metric[key]} ${metric.unit || 'FPS'}`;
      const bar = document.createElement('progress');
      bar.className = key;
      bar.max = Math.max(metric.before, metric.after);
      bar.value = metric[key];
      bar.setAttribute('aria-label', `${label} ${metric.label}: ${metric[key]}`);
      card.append(caption, bar);
    }
    return card;
  }));
  el('test-setting-review').hidden = !result.settings.length;
  el('test-setting-count').textContent = `Graphics settings changed (${result.settings.length})`;
  fillTable('test-settings', result.settings);
}

async function suggestCaches() {
  const result = await api.suggestCaches(state.cache.token, el('reason').value, el('symptom').value, el('ask-ai').checked);
  const ids = new Set(result.ids);
  for (const input of el('caches').querySelectorAll('input')) {
    input.checked = ids.has(input.value);
    input.closest('.cache').querySelector('.suggested').hidden = !input.checked;
  }
  el('cache-advice').textContent = result.note;
  el('cache-evidence').textContent = result.evidence || '';
  el('cache-evidence').hidden = !result.evidence;
  el('ai-note').textContent = result.ai || '';
  el('ai-note').hidden = !result.ai;
  updateCacheTotal();
}

async function seeFix(token, fix) {
  if (fix.tool === 'updates') { showPage('updates'); await scanUpdates(); return; }
  if (fix.tool === 'advanced') { showPage('advanced'); await showAdvancedControls(); return; }
  if (fix.tool === 'cleaner') {
    showPage('cleaner');
    await scanCaches();
    el('reason').value = fix.reason;
    el('symptom').value = '';
    await suggestCaches();
    return;
  }
  const result = await api.reviewAdvice(token, fix.id);
  reviewSetup(result);
}

function showAdvice(result) {
  el('advisor-results').hidden = false;
  el('advisor-summary').textContent = result.summary;
  el('advisor-confidence').textContent = result.measured ? 'From DevMode' : result.cause ? `${result.confidence} confidence` : '';
  el('advisor-confidence').title = result.cause ? `Likely limit: ${result.cause}` : '';
  el('advisor-comparison').hidden = !result.comparison.length;
  fillTable('advisor-deltas', result.comparison, ['label', 'before', 'after', 'change']);
  el('advisor-save-area').hidden = !result.evidence.some(item => item.label !== 'Reported limit') ||
    result.notes.some(note => note.includes('both limit labels'));
  el('advisor-notes').replaceChildren(...result.notes.map(text => {
    const note = document.createElement('li');
    note.textContent = text;
    return note;
  }));
  for (const [target, rows] of [['advisor-checks', result.checks], ['advisor-evidence', result.evidence]]) {
    const list = el(target);
    list.hidden = !rows.length;
    list.replaceChildren(...rows.map(({ label, value }) => {
      const row = document.createElement('div');
      const title = document.createElement('dt');
      const detail = document.createElement('dd');
      title.textContent = label;
      detail.textContent = String(value);
      row.append(title, detail);
      return row;
    }));
  }
  el('advisor-fixes').replaceChildren(...result.fixes.map(fix => {
    const row = document.createElement('article');
    row.className = 'fix';
    const content = document.createElement('div');
    const title = document.createElement('h3');
    const detail = document.createElement('p');
    const tradeoff = document.createElement('small');
    title.textContent = fix.title;
    detail.textContent = fix.why;
    tradeoff.textContent = `${fix.category} · ${fix.where} · ${fix.cost}`;
    content.append(title, detail, tradeoff);
    const button = document.createElement('button');
    button.className = 'button';
    button.dataset.task = '';
    button.textContent = fix.tool === 'cleaner' ? 'Review caches' : fix.tool === 'advanced' ? 'Advanced tools' : 'Review fix';
    button.onclick = () => perform(() => seeFix(result.token, fix));
    row.append(content, button);
    return row;
  }));
}

el('performance-nav').onclick = () => navigate('performance');
el('wizard-nav').onclick = () => navigate('wizard');
el('optimiser-nav').onclick = () => navigate('optimiser');
el('gameprofiles-nav').onclick = () => navigate('gameprofiles');
el('creators-nav').onclick = () => navigate('creators');
el('home-nav').onclick = () => navigate('home');
el('library-nav').onclick = () => navigate('library');
el('journal-nav').onclick = () => navigate('journal');
el('preflight-nav').onclick = () => navigate('preflight');
el('library-refresh').onclick = () => perform(scan);
el('library-add').onclick = () => el('browse').click();
el('preflight-refresh').onclick = () => perform(showPreflight);
el('preflight-tune').onclick = () => navigate('optimiser');
el('preflight-form').onsubmit = event => { event.preventDefault(); perform(savePreparation); };
el('preflight-reset').onclick = () => perform(async () => {
  for (const input of el('preflight-tasks').querySelectorAll('input')) input.checked = false;
  await savePreparation();
});
el('preflight-test').onclick = () => perform(async () => {
  await savePreparation();
  showPage('flights');
  await showFlightTests();
  flightForm(true);
  el('flight-form').scrollIntoView({block: 'nearest'});
});
el('settings-nav').onclick = () => navigate('settings');
el('profiles-nav').onclick = () => navigate('profiles');
el('flights-nav').onclick = () => navigate('flights');
el('advisor-nav').onclick = () => navigate('advisor');
el('cleaner-nav').onclick = () => navigate('cleaner');
el('updates-nav').onclick = () => navigate('updates');
el('nvidia-nav').onclick = () => navigate('nvidia');
el('backups-nav').onclick = () => navigate('backups');
el('refresh').onclick = () => perform(scan, 'Checking simulator status…');
el('sim').onchange = (event) => {
  selectInstall(event.target.value);
  perform(async () => {
    await api.savePreferences({ selected_path: state.selected });
    await refreshPageData();
  });
};
el('browse').onclick = () => perform(async () => {
  const item = await api.browse();
  if (!item) return;
  const installs = state.installs.some(known => known.path === item.path) ? state.installs : [...state.installs, { ...item, custom: true }];
  selectInstall(item.path);
  setInstalls(installs);
  await api.savePreferences({ selected_path: state.selected });
  await refreshPageData();
  message('');
});
el('profile-form').onsubmit = event => {
  event.preventDefault();
  perform(async () => {
    const saved = await api.saveProfile(state.selected, el('profile-name').value, el('profile-note').value);
    el('profile-form').reset();
    await showProfiles();
    message(`Saved “${saved.name}”.`);
  });
};
el('import-profile').onclick = () => perform(async () => {
  const saved = await api.importProfile();
  if (saved) { await showProfiles(); message(`Imported “${saved.name}”.`); }
});
function beginRecording(elevated = false) { return perform(async () => {
  try {
    const next = await api.startCapture(state.selected, Number(el('capture-duration').value), elevated === true);
    if (next.cancelled) return;
    capturePath = state.selected;
    showCapture(next);
    if (next.state === 'recording') pollCapture(++captureRevision);
  } catch (error) {
    clearCapture(String(error.message || error).replace(/^Error invoking remote method '[^']+': (Error: )?/, ''));
  }
}); }
el('capture-start').onclick = () => beginRecording();
el('capture-elevated').onclick = () => beginRecording(true);
el('capture-shortcut').onchange = () => perform(async () => {
  try {
    const result = await api.setCaptureShortcut(el('capture-shortcut').checked);
    el('capture-shortcut').checked = result.enabled;
    el('capture-shortcut-status').textContent = result.enabled
      ? 'Ctrl+Shift+F9 is enabled while SkyTune stays open. Each press starts the selected recording length.'
      : 'Shortcut disabled. Start recordings with the button.';
  } catch (error) {
    el('capture-shortcut').checked = false;
    throw error;
  }
});
api.onCaptureShortcut?.(() => {
  if (!state.busy && !el('capture-start').disabled) {
    showPage('flights');
    beginRecording();
  }
});
el('flight-search').oninput = renderSavedFlights;
el('close-flight-detail').onclick = () => { el('flight-detail').hidden = true; };
el('export-flight-test').onclick = () => perform(async () => {
  if (!flightDetailId) return;
  const result = await api.exportFlightTest(flightDetailId);
  if (result.saved) message('Flight test report saved.');
});
el('capture-cancel').onclick = el('capture-discard').onclick = () => perform(async () => {
  ++captureRevision;
  clearTimeout(captureTimer);
  const next = await api.cancelCapture();
  clearCapture(next.state === 'recording' ? 'Stopping recording…' : 'Recording cleared.', next);
  if (next.state === 'recording') pollCapture(++captureRevision);
});
el('capture-use').onclick = () => {
  if (capture?.state === 'ready') {
    flightForm(true, capture.token);
    el('flight-form').scrollIntoView({block: 'nearest'});
  }
};
el('capture-use-after').onclick = () => {
  if (capture?.state === 'ready') {
    openTrialAfter(capture.token);
    el('trial-after-form').scrollIntoView({block: 'nearest'});
  }
};
el('open-flight-form').onclick = () => flightForm(el('flight-form').hidden || !!flightCaptureToken);
el('cancel-flight-form').onclick = () => flightForm(false);
el('flight-form').onsubmit = event => {
  event.preventDefault();
  perform(async () => {
    const fields = ['flight-name', 'flight-aircraft', 'flight-scenario', 'flight-notes', 'flight-readout'];
    const saved = await api.saveFlightTest(state.selected, ...fields.map(id => el(id).value), flightCaptureToken);
    if (flightCaptureToken) clearCapture();
    el('flight-form').reset();
    flightForm(false);
    await showFlightTests(saved.id);
    message(`Saved “${saved.name}”.`);
  });
};
el('flight-first').onchange = el('flight-second').onchange = () => perform(showFlightComparison);
el('advisor-save-sample').onclick = () => perform(async () => {
  const readout = ['advisor-followup', 'advisor-readout', 'advisor-text'].map(id => el(id).value.trim()).find(Boolean);
  showPage('flights');
  await showFlightTests();
  el('flight-readout').value = readout || '';
  flightForm(true);
});
el('check-pc').onclick = () => perform(async () => { showHardware(await api.hardware(true)); message(''); }, 'Checking your PC…');
for (const radio of document.querySelectorAll('[name="goal"]')) radio.onchange = () => { invalidatePreview(); refreshControls(); };
el('creator').onchange = () => { creatorPreview = null; showCreator(); };
el('preview-creator').onclick = () => previewCreator();
el('creator-apply').onclick = () => perform(async () => {
  if (!creatorPreview) return;
  const result = await api.apply(creatorPreview.token);
  if (result.cancelled) return;
  creatorPreview = null;
  el('creator-apply').disabled = true;
  el('creator-change-list').hidden = true;
  el('creator-reasons').hidden = true;
  el('creator-review-empty').hidden = false;
  el('creator-review-empty').textContent = 'Applied. A backup of your previous settings was saved.';
  message(`${result.changed} creator setting${result.changed === 1 ? '' : 's'} applied. Backup saved as ${result.backup}.`);
}, 'Applying the creator setup…');

function previewCreator() {
  const id = el('creator').value;
  if (!id || !state.selected) return;
  if (creatorEdition !== '2024') { message('Creator setups are published for MSFS 2024.'); return; }
  perform(async () => {
    creatorPreview = null;
    el('creator-apply').disabled = true;
    const result = await api.preview(state.selected, 'Balanced', id);
    creatorPreview = result;
    el('creator-review-subtitle').textContent = `${result.preset} · ${result.changes.length} change${result.changes.length === 1 ? '' : 's'}`;
    el('creator-changes').replaceChildren(...result.changes.map(change => {
      const row = document.createElement('tr');
      for (const key of ['label', 'before', 'after']) {
        const cell = document.createElement('td'); cell.textContent = change[key]; row.append(cell);
      }
      return row;
    }));
    el('creator-reason-list').replaceChildren(...result.reasons.map(text => {
      const item = document.createElement('li'); item.textContent = text; return item;
    }));
    el('creator-change-list').hidden = !result.changes.length;
    el('creator-reasons').hidden = !result.reasons.length;
    el('creator-review-empty').hidden = !!result.changes.length;
    el('creator-review-empty').textContent = 'Your settings already match this creator setup.';
    el('creator-apply').disabled = !result.changes.length;
  }, 'Preparing this creator’s settings…');
}
el('creator-source').onclick = () => perform(() => api.creatorSource(el('creator').value));
el('preview').onclick = () => perform(async () => {
  invalidatePreview();
  showPreview(await api.preview(state.selected, document.querySelector('[name="goal"]:checked').value, '', tuningOptions()));
  message('');
}, 'Preparing your settings preview…');
el('apply').onclick = () => perform(async () => {
  const result = await api.apply(state.preview.token);
  if (result.cancelled) return;
  for (const [kind, scope] of [['advanced',state.preview.advanced_scope],['display',state.preview.display_scope]]) {
    if (!scope) continue;
    const map = kind === 'advanced' ? advancedDrafts : displayDrafts;
    const key = JSON.stringify([state.selected,scope]);
    map.set(key,Object.fromEntries(Object.entries(map.get(key) || {}).filter(([path]) => !result.applied_paths.includes(path))));
  }
  state.undo = state.selected;
  invalidatePreview();
  await showDisplayControls();
  message(`${result.changed} setting${result.changed === 1 ? '' : 's'} updated. Backup saved as ${result.backup}. ${result.draft_warning || ''}`.trim());
});
el('undo').onclick = () => perform(async () => {
  const result = await api.undo(state.selected);
  if (result.cancelled) return;
  state.undo = '';
  invalidatePreview();
  await showDisplayControls();
  message('Your previous settings were restored.');
});
el('rescan').onclick = () => perform(async () => { await scanCaches(); message(''); }, 'Measuring caches…');
function resetCacheSuggestion() {
  for (const badge of el('caches').querySelectorAll('.suggested:not([hidden])')) {
    badge.hidden = true;
    badge.closest('.cache').querySelector('input').checked = false;
  }
  el('cache-evidence').hidden = true;
  el('ai-note').hidden = true;
  if (state.cache?.items.some(item => item.size > 0)) el('cache-advice').textContent = 'Suggest caches or choose them from the scan.';
  updateCacheTotal();
}
el('reason').onchange = resetCacheSuggestion;
el('symptom').oninput = resetCacheSuggestion;
el('suggest').onclick = () => perform(async () => {
  await suggestCaches();
  message('');
}, 'Preparing cache recommendations…');
el('clear').onclick = () => perform(async () => {
  const result = await api.clearCaches(state.cache.token, selectedCaches());
  if (result.cancelled) return;
  await scanCaches();
  const skipped = result.skipped ? ` ${result.skipped} entries were inaccessible or in use.` : '';
  const refused = result.refused ? ` ${result.refused} protected or redirected entries were left in place.` : '';
  message(`Removed ${result.deleted} file${result.deleted === 1 ? '' : 's'} (${formatSize(result.freed)} of cache data).${skipped}${refused}`);
});
el('advanced-nav').onclick = () => navigate('advanced');
el('ai-settings').onclick = () => perform(openAiSettings);
for (const id of ['advisor-goal', 'advisor-symptom', 'advisor-where', 'advisor-when', 'advisor-text', 'advisor-readout', 'advisor-followup']) {
  el(id).oninput = () => { el('advisor-results').hidden = true; };
}
el('run-advisor').onclick = () => perform(async () => {
  el('advisor-results').hidden = true;
  const result = await api.scanAdvice(state.selected, el('advisor-goal').value, el('advisor-symptom').value,
    el('advisor-where').value, el('advisor-text').value, el('advisor-readout').value, el('advisor-when').value, el('advisor-followup').value);
  showAdvice(result);
  message('');
}, 'Checking your PC and simulator settings…');
el('refresh-backups').onclick = () => perform(showBackups);
el('backup-select').onchange = event => perform(() => compareBackup(event.target.value));
el('restore-backup').onclick = () => perform(async () => {
  const result = await api.restoreBackup(state.backup.token);
  if (result.cancelled) return;
  state.undo = '';
  invalidatePreview();
  el('advisor-results').hidden = true;
  await showBackups();
  message('Backup restored and verified.');
});

el('scan-updates').onclick = () => perform(scanUpdates, 'Measuring post-update caches…');
el('isolate-community').onchange = refreshControls;
el('clean-updates').onclick = () => perform(async () => {
  const result = await api.cleanUpdates(state.updates.token, updateIds(), el('isolate-community').checked);
  if (result.cancelled) return;
  invalidateCaches();
  await scanUpdates();
  message(`Removed ${formatSize(result.freed)} of cache data.${result.isolated ? ' Your add-ons are kept in Community-old. Use Restore Community when ready.' : ''}` +
    `${result.skipped ? ` ${result.skipped} entries were in use or inaccessible.` : ''}${result.refused ? ` ${result.refused} protected entries were kept.` : ''}`);
});
el('restore-community').onclick = () => perform(async () => {
  const review = await api.reviewCommunity(state.selected);
  const result = await api.restoreCommunity(review.token);
  if (result.cancelled) return;
  await scanUpdates();
  message('Community-old has been restored to Community. Your add-ons are ready to use.');
});
el('refresh-nvidia').onclick = () => perform(scanNvidia, 'Reading NVIDIA driver settings…');
el('preview-nvidia').onclick = () => perform(() => reviewNvidia());
el('undo-nvidia').onclick = () => perform(() => reviewNvidia(true));
el('apply-nvidia').onclick = () => perform(async () => {
  const result = await api.applyNvidia(state.driverReview.token);
  if (result.cancelled) return;
  await scanNvidia();
  message(result.restored ? 'The previous NVIDIA settings have been restored.' : `Saved ${result.changed} NVIDIA settings. Start MSFS to test them.`);
});
el('open-nvidia-panel').onclick = () => perform(() => api.openNvidia('panel'));
el('open-nvidia-app').onclick = () => perform(() => api.openNvidia('app'));

el('tools-nav').onclick = () => navigate('tools');
el('tools-refresh').onclick = () => perform(showTools, 'Checking tool files…');
el('tools-export').onclick = () => el('export-support').click();
el('help-topics').replaceChildren(...HELP_GUIDES.map(guide => {
  const button = document.createElement('button'); button.type = 'button'; button.className = 'help-topic';
  button.textContent = guide.label; button.dataset.topic = guide.id;
  button.onclick = () => selectHelpTopic(guide.id); return button;
}));
el('home-library').onclick = () => navigate('library');
el('home-draft-stat').onclick = () => perform(openSavedDrafts);
el('home-backup-stat').onclick = () => navigate('backups');
el('home-tool-stat').onclick = () => navigate('tools');
el('home-tune').onclick = () => navigate('optimiser');
el('home-advisor').onclick = () => navigate('advisor');
el('home-tests').onclick = () => navigate('flights');
function openGameWorkflow(pane, target) {
  return perform(async () => {
    showPage('games');
    await refreshPageData();
    if (!gameDesk.items.length) { el('games-add').focus(); return; }
    selectGamePane(pane, false);
    const control = el(target);
    control.focus({preventScroll: true});
    control.scrollIntoView({block: 'center', behavior: 'smooth'});
  });
}
el('home-workflow-0').onclick = () => openGameWorkflow('tests', 'game-test-name');
el('home-workflow-1').onclick = () => openGameWorkflow('driver', 'game-driver-read');
el('home-workflow-2').onclick = () => openGameWorkflow('tests', 'game-compare');
el('home-backups').onclick = () => navigate('backups');
el('refresh-home').onclick = () => perform(showHome, 'Checking your simulator…');
el('home-check-pc').onclick = () => perform(async () => { showHardware(await api.hardware(true)); message('Hardware check refreshed.'); }, 'Checking your PC…');
el('home-undo').onclick = () => perform(async () => {
  const result = await api.undo(state.selected);
  if (result.cancelled) return;
  invalidatePreview();
  await showHome();
  message('Your previous graphics settings were restored.');
});
el('select-all-settings').onclick = () => perform(async () => {
  for (const input of el('changes').querySelectorAll('input')) input.checked = true;
  await syncSelectedSettings();
});
el('select-no-settings').onclick = () => perform(async () => {
  for (const input of el('changes').querySelectorAll('input')) input.checked = false;
  await syncSelectedSettings();
});
el('preferences-form').onsubmit = event => {
  event.preventDefault();
  perform(async () => {
    state.preferences = await api.savePreferences({ goal: el('preferred-goal').value, traffic: el('preferred-traffic').value,
      remember_simulator: el('remember-sim').checked, selected_path: state.selected });
    const radio = Array.from(document.querySelectorAll('[name="goal"]')).find(input => input.value === state.preferences.goal);
    if (radio) radio.checked = true;
    invalidatePreview();
    el('advisor-results').hidden = true;
    message('Preferences saved. Your next recommendation will use these choices.');
  });
};
el('open-data').onclick = () => perform(() => api.openDataFolder());
el('creator-youtube').onclick = () => perform(() => api.openCreatorChannel('youtube'));

const QUICK_JUMP_ITEMS = [
  { title: 'Performance Dashboard', desc: 'Latest test, frame pacing, readiness and next step for the selected game', run: () => navigate('performance') },
  { title: 'Guided Tuning Wizard', desc: 'Measure a baseline, change one option, repeat and compare', run: () => navigate('wizard') },
  { title: 'Game Library', desc: 'Windows games, Steam / Epic / GOG discovery, benchmarks and NVIDIA controls', run: () => navigate('games') },
  { title: 'Game Tuning Profiles', desc: 'Driver and in-game profiles for every Windows game, separate from MSFS presets', run: () => navigate('gameprofiles') },
  { title: 'Tools & Help', desc: 'Verify SkyTune Capture and troubleshoot recording or driver controls', run: () => navigate('tools') },
  { title: 'Saved graphics drafts', desc: 'Continue PC or VR choices saved for later', run: () => perform(openSavedDrafts) },
  { title: 'Check for app updates', desc: 'Compare with the published SkyTune release', run: () => {showPage('settings');perform(async () => {await showPreferences();await checkAppUpdate();});} },
  { title: 'Home', desc: 'Flight deck overview & simulator checks', run: () => navigate('home') },
  { title: 'Simulators', desc: 'Library, favourites & custom UserCfg.opt', run: () => navigate('library') },
  { title: 'Pre-flight', desc: 'Personal checklist & flight preparation', run: () => navigate('preflight') },
  { title: 'Optimiser', desc: 'PC/VR tuning goals, DLSS & preview', run: () => navigate('optimiser') },
  { title: 'Creator Setups', desc: 'Community-published MSFS 2024 graphics values, on their own page', run: () => navigate('creators') },
  { title: 'Profiles', desc: 'Saved graphics profiles & import/export', run: () => navigate('profiles') },
  { title: 'Flight Tests', desc: 'SkyTune Capture captures & comparisons', run: () => navigate('flights') },
  { title: 'Session Journal', desc: 'Searchable log of preparations & runs', run: () => navigate('journal') },
  { title: 'AI Advisor', desc: 'Diagnose stutters, blur & pop-in', run: () => navigate('advisor') },
  { title: 'AI Cleaner', desc: 'Inspect & clear shader/sim caches', run: () => navigate('cleaner') },
  { title: 'Update Cleaner', desc: 'Community folder isolation & update prep', run: () => navigate('updates') },
  { title: 'NVIDIA Control', desc: 'Driver frame caps & texture filtering', run: () => navigate('nvidia') },
  { title: 'Backup History', desc: 'Compare & restore saved UserCfg backups', run: () => navigate('backups') },
  { title: 'Advanced Tuning', desc: 'Per-setting sliders & extended LODs', run: () => navigate('advanced') },
  { title: 'Settings', desc: 'Preferences, support report & creator links', run: () => navigate('settings') },
  { title: 'Refresh simulator status', desc: 'Re-scan MSFS installations & running state', run: () => perform(scan, 'Checking simulator status…') },
  { title: 'Open SkyTune data folder', desc: 'Open %APPDATA%\\SkyTune in Explorer', run: () => perform(() => api.openDataFolder()) },
  { title: 'Sierra Originals · YouTube (@Sierra-Originals)', desc: 'Open Sierra Originals on YouTube', run: () => perform(() => api.openCreatorChannel('youtube')) },
  { title: 'Watch the SkyTune v4 trailer', desc: 'Play the brand trailer inside SkyTune', run: () => openTrailer() },
  { title: 'What\'s new in SkyTune v4', desc: 'See the v4 highlights', run: () => openWhatsNew() },
];
let quickJumpActive = 0;

function renderQuickJump(filter = '') {
  const query = filter.trim().toLowerCase();
  const matches = QUICK_JUMP_ITEMS.filter(item =>
    !query || item.title.toLowerCase().includes(query) || item.desc.toLowerCase().includes(query));
  const list = el('quick-jump-list');
  list.replaceChildren();
  quickJumpActive = Math.min(quickJumpActive, Math.max(0, matches.length - 1));
  if (!matches.length) {
    const empty = document.createElement('p');
    empty.className = 'quick-jump-empty';
    empty.textContent = 'No matching pages or actions.';
    list.append(empty);
    return;
  }
  matches.forEach((item, index) => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'quick-jump-item' + (index === quickJumpActive ? ' active' : '');
    btn.setAttribute('role', 'option');
    btn.setAttribute('aria-selected', String(index === quickJumpActive));
    const title = document.createElement('strong'); title.textContent = item.title;
    const desc = document.createElement('small'); desc.textContent = item.desc;
    btn.append(title, desc);
    btn.onclick = () => { el('quick-jump').close(); item.run(); };
    list.append(btn);
  });
  list.querySelector('.quick-jump-item.active')?.scrollIntoView({ block: 'nearest' });
}

function openQuickJump() {
  if (state.busy) return;
  const dialog = el('quick-jump');
  if (dialog.open) { dialog.close(); return; }
  quickJumpActive = 0;
  el('quick-jump-input').value = '';
  renderQuickJump('');
  dialog.showModal();
  el('quick-jump-input').focus();
}

el('quick-jump-open').onclick = openQuickJump;
el('quick-jump-close').onclick = () => el('quick-jump').close();
el('quick-jump').onclick = (event) => { if (event.target === el('quick-jump')) el('quick-jump').close(); };
el('quick-jump-input').oninput = (event) => { quickJumpActive = 0; renderQuickJump(event.target.value); };
el('quick-jump-input').onkeydown = (event) => {
  const buttons = Array.from(el('quick-jump-list').querySelectorAll('.quick-jump-item'));
  if (!buttons.length) return;
  if (event.key === 'ArrowDown') {
    event.preventDefault();
    quickJumpActive = (quickJumpActive + 1) % buttons.length;
    renderQuickJump(el('quick-jump-input').value);
  } else if (event.key === 'ArrowUp') {
    event.preventDefault();
    quickJumpActive = (quickJumpActive - 1 + buttons.length) % buttons.length;
    renderQuickJump(el('quick-jump-input').value);
  } else if (event.key === 'Enter') {
    event.preventDefault();
    buttons[quickJumpActive]?.click();
  }
};
window.addEventListener('keydown', (event) => {
  if ((event.ctrlKey || event.metaKey) && !event.shiftKey && !event.altKey && event.key.toLowerCase() === 'k') {
    event.preventDefault();
    openQuickJump();
  }
});

const SHORTCUTS = [
  ['Ctrl + K', 'Quick jump to any page', () => openQuickJump()],
  ['Ctrl + /', 'Show this list', () => openShortcuts()],
  ['Ctrl + Shift + G', 'Game Library', () => navigate('games')],
  ['Ctrl + Shift + O', 'MSFS Optimiser', () => navigate('optimiser')],
  ['Ctrl + Shift + T', 'Tools & Help', () => navigate('tools')],
  ['Esc', 'Close the open panel', null],
];
function renderShortcuts() {
  el('shortcuts-list').replaceChildren(...SHORTCUTS.map(([keys, label]) => {
    const row = document.createElement('li');
    const key = document.createElement('kbd'); key.textContent = keys;
    const text = document.createElement('span'); text.textContent = label;
    row.append(key, text); return row;
  }));
}
function openShortcuts() { renderShortcuts(); if (!el('shortcuts-dialog').open) el('shortcuts-dialog').showModal(); }
el('shortcuts-open').onclick = openShortcuts;
el('shortcuts-close').onclick = () => el('shortcuts-dialog').close();
el('shortcuts-dialog').onclick = (event) => { if (event.target === el('shortcuts-dialog')) el('shortcuts-dialog').close(); };
window.addEventListener('keydown', (event) => {
  const mod = event.ctrlKey || event.metaKey;
  if (mod && !event.shiftKey && !event.altKey && event.key === '/') { event.preventDefault(); openShortcuts(); return; }
  if (mod && event.shiftKey && !event.altKey) {
    const key = event.key.toLowerCase();
    const page = key === 'g' ? 'games' : key === 'o' ? 'optimiser' : key === 't' ? 'tools' : '';
    if (page) { event.preventDefault(); navigate(page); }
  }
});

async function showHomeWorkflow() {
  const game = gameDesk.items.find(row => row.id === gameDesk.selected) || gameDesk.items[0];
  const note = el('home-workflow-game');
  if (!game) { note.textContent = 'Choose a game in Game Library to follow its own measure, change and compare loop.'; return; }
  const result = await api.gameWorkflow(game.id, el('game-before')?.value || null, el('game-after')?.value || null);
  note.textContent = `${game.name} · ${result.stage}`;
  result.steps.forEach((step, index) => {
    const button = el('home-workflow-' + index);
    if (button) button.classList.toggle('current', step.current);
  });
  const card = el('home-workflow-' + Math.min(result.index, 2));
  if (card) card.querySelector('small').textContent = result.next;
}
el('export-support').onclick = () => perform(async () => {
  const result = await api.exportSupport(state.selected);
  if (!result.cancelled) message('Support report saved. You can review it before sharing.');
});
el('browse-creators').onclick = () => {
  el('creator-search').value = '';
  renderCreatorLibrary();
  el('creator-search').focus();
  el('creator-search').scrollIntoView({block: 'center'});
};
el('creator-search').oninput = renderCreatorLibrary;
for (const id of ['tuning-scenario', 'tuning-cap', 'tuning-readout']) {
  el(id).oninput = () => { invalidatePreview(); refreshControls(); };
}
el('trial-baseline').onchange = refreshControls;
el('trial-start').onclick = () => perform(async () => {
  await api.startTrial(state.selected, el('trial-baseline').value);
  await showFlightTests();
  message('Baseline linked. Review a graphics change, then repeat the same flight conditions.');
});
el('trial-tune').onclick = () => navigate('optimiser');
function openTrialAfter(token = '') {
  trialCaptureToken = token;
  el('trial-after-form').reset();
  el('trial-after-form').hidden = false;
  el('trial-readout').required = !token;
  el('trial-readout').parentElement.hidden = !!token;
  el('trial-recorded-source').hidden = !token;
  el(token ? 'trial-confirm' : 'trial-readout').focus();
  refreshControls();
}
el('trial-open-after').onclick = () => {
  const duration = state.trial?.baseline?.metrics.duration;
  if (duration) {
    if (capture?.state === 'ready' && capturePath === state.selected && capture.metrics.duration === duration) {
      openTrialAfter(capture.token);
      return;
    }
    el('capture-duration').value = String(duration);
    el('capture-title').closest('section').scrollIntoView({block: 'start'});
    el('capture-start').focus();
    el('capture-status').textContent = `Record another ${duration}-second flight in the same conditions.`;
  } else openTrialAfter();
};
el('trial-confirm').onchange = refreshControls;
el('trial-after-form').onsubmit = event => {
  event.preventDefault();
  perform(async () => {
    const result = await api.finishTrial(state.selected, el('trial-readout').value, el('trial-notes').value,
      el('trial-confirm').checked, trialCaptureToken);
    if (trialCaptureToken) clearCapture();
    el('trial-after-form').reset();
    await showFlightTests(result.after);
    el('flight-first').value = result.baseline;
    el('flight-second').value = result.after;
    await showFlightComparison();
    message('After sample saved and linked to the baseline. Review the recorded differences below.');
  });
};
el('trial-end').onclick = () => perform(async () => {
  await api.endTrial(state.selected);
  await showFlightTests();
  message('Guided test ended. Your saved samples and simulator settings were kept.');
});
el('trial-last-result').onclick = () => perform(async () => {
  el('flight-first').value = state.trial.baseline.id;
  el('flight-second').value = state.trial.after;
  await showFlightComparison();
});
el('export-comparison').onclick = () => perform(async () => {
  const result = await api.exportComparison(el('flight-first').value, el('flight-second').value);
  if (!result.cancelled) message('Flight comparison saved. Review the report before sharing.');
});
api.onEngineState?.(info => {
  if (!info.connected) {
    clearCapture();
    el('engine-state').textContent = 'Disconnected · click Refresh';
    el('engine-dot').classList.remove('connected');
    el('engine-dot').classList.add('disconnected');
    invalidatePreview();
    invalidateCaches();
    invalidateBackup();
    state.updates = state.nvidia = state.driverReview = null;
    state.undo = '';
    el('isolate-community').checked = false;
    el('update-caches').replaceChildren();
    el('nvidia-review').hidden = true;
    el('advisor-results').hidden = true;
    state.home = null;
    refreshControls();
  }
});

function checklistReady() {
  const inputs = Array.from(el('preflight-tasks').querySelectorAll('input'));
  return inputs.length > 0 && inputs.every(input => input.checked) && !!el('preflight-aircraft').value.trim() && !!el('preflight-conditions').value.trim();
}

function updateChecklistProgress() {
  const total = Object.keys(preparationTasks).length;
  const checked = el('preflight-tasks').querySelectorAll('input:checked').length;
  el('preflight-progress').textContent = `${checked} of ${total} complete`;
  el('checklist-progress').max = total || 1;
  el('checklist-progress').value = checked;
}

function renderPreparationTasks() {
  el('preflight-tasks').replaceChildren(...Object.entries(preparationTasks).map(([id, title]) => {
    const row = document.createElement('div'); row.className = 'personal-check-row';
    const label = document.createElement('label'); label.className = 'checkbox-label';
    const input = document.createElement('input'); input.type = 'checkbox'; input.value = id; input.dataset.task = '';
    input.checked = preparation.checks.includes(id); input.onchange = () => perform(savePreparation);
    label.append(input, document.createTextNode(title)); row.append(label);
    if (id.startsWith('custom_')) {
      const remove = document.createElement('button'); remove.type = 'button'; remove.className = 'text-button';
      remove.textContent = 'Remove'; remove.setAttribute('aria-label', 'Remove check: ' + title); remove.dataset.task = '';
      remove.onclick = () => perform(async () => {
        await savePreparation(); await api.preflightTask(state.selected, null, id); await showPreflight();
      }); row.append(remove);
    }
    return row;
  }));
  updateChecklistProgress();
}

el('add-personal-check').onclick = () => perform(async () => {
  await savePreparation();
  await api.preflightTask(state.selected, el('personal-check').value, null);
  el('personal-check').value = '';
  await showPreflight();
  message('Personal check added for this simulator.');
});
el('personal-check').onkeydown = event => { if (event.key === 'Enter') { event.preventDefault(); el('add-personal-check').click(); } };
for (const id of ['preflight-aircraft', 'preflight-conditions']) el(id).addEventListener('input', refreshControls);
el('preflight-log').onclick = () => perform(async () => {
  await api.finishPreflight(state.selected, preparationValues());
  await showPreflight();
  message('Prepared flight logged. Open Session Journal to see its notes and completed checklist.');
});

function openWelcome() {
  welcomeStep = 0;
  el('welcome-goal').value = state.preferences?.goal || 'Balanced';
  el('welcome-traffic').value = state.preferences?.traffic || 'SkyTune decides';
  fillWelcomeSimulators();
  updateWelcome();
  if (!el('welcome-guide').open) el('welcome-guide').showModal();
  el('welcome-goal').focus();
}
function fillWelcomeSimulators() {
  el('welcome-sim').replaceChildren(...state.installs.map(item => new Option(item.label, item.path)));
  if (!state.installs.length) el('welcome-sim').add(new Option('Add a simulator later', ''));
  el('welcome-sim').value = state.selected;
  el('welcome-sim-note').textContent = state.installs.length ? 'Choose the simulator you use most. You can switch it at the top of the app.' :
    'No simulator found yet. Launch MSFS once and quit normally, or browse for its settings. You can finish setup without one.';
}
function updateWelcome() {
  for (let step = 0; step < 3; step++) {
    el('welcome-step-' + step).hidden = step !== welcomeStep;
    const marker = el('welcome-guide').querySelectorAll('.welcome-steps li')[step];
    marker.classList.toggle('active', step === welcomeStep);
    if (step === welcomeStep) marker.setAttribute('aria-current', 'step'); else marker.removeAttribute('aria-current');
  }
  el('welcome-next').textContent = welcomeStep === 2 ? 'Open my flight desk →' : 'Continue →';
  el('welcome-back').hidden = welcomeStep === 0;
  el('welcome-error').hidden = true;
  const selected = state.installs.find(item => item.path === el('welcome-sim').value);
  el('welcome-summary').textContent = `${el('welcome-goal').value} · ${el('welcome-traffic').value} traffic · ${selected?.label || 'Add your simulator when ready'}`;
  refreshControls();
}
async function dismissWelcome() {
  state.setup = await api.finishSetup();
  el('welcome-banner').hidden = true;
  el('welcome-guide').close();
}
el('welcome-open').onclick = openWelcome;
el('settings-welcome').onclick = openWelcome;
el('welcome-back').onclick = () => { welcomeStep = Math.max(0, welcomeStep - 1); updateWelcome(); };
el('welcome-next').onclick = () => perform(async () => {
  if (welcomeStep < 2) { welcomeStep++; updateWelcome(); return; }
  const file = el('welcome-sim').value;
  state.setup = await api.finishSetup({goal: el('welcome-goal').value, traffic: el('welcome-traffic').value,
    selected_path: file});
  selectInstall(file); setInstalls(state.installs);
  state.preferences = await api.preferences();
  const radio = Array.from(document.querySelectorAll('[name="goal"]')).find(input => input.value === state.preferences.goal);
  if (radio) radio.checked = true;
  el('welcome-banner').hidden = true;
  el('welcome-guide').close();
  showPage(file ? 'preflight' : 'library'); await refreshPageData();
  message('Welcome to SkyTune. Your flight desk is ready.');
});
el('welcome-browse').onclick = () => perform(async () => {
  const item = await api.browse();
  if (item) { if (!state.installs.some(row => row.path === item.path)) state.installs.push({...item, custom: true});
    selectInstall(item.path); setInstalls(state.installs); fillWelcomeSimulators(); }
});
el('welcome-skip').onclick = () => perform(dismissWelcome);
el('welcome-guide').oncancel = event => { event.preventDefault(); perform(dismissWelcome); };

function journalFilters() {
  return {kind: el('journal-kind').value, search: el('journal-search').value, days: Number(el('journal-days').value)};
}
function journalPath() { return el('journal-scope').value === 'current' ? state.selected : ''; }
async function showJournal() {
  const revision = ++journalRequest;
  const result = await api.sessionHistory(journalPath());
  if (revision !== journalRequest) return;
  journalRows = result.items;
  renderJournal();
}
function renderJournal() {
  const {kind, search, days} = journalFilters();
  const query = search.trim().toLocaleLowerCase();
  const cutoff = Date.now() - days * 86400000;
  const rows = journalRows.filter(row => (kind === 'all' || row.kind === kind) && (!days || Date.parse(row.created) >= cutoff) &&
    (!query || [row.title, row.detail, row.notes, ...row.checks].join(' ').toLocaleLowerCase().includes(query)));
  el('journal-count').textContent = `${rows.length} ${rows.length === 1 ? 'entry' : 'entries'} · ${el('journal-scope').value === 'current' ? 'Selected simulator' : 'All simulators'}`;
  el('journal-empty').hidden = !!rows.length;
  el('journal-empty').textContent = journalRows.length ? 'No entries match. Try another search or filter.' :
    'Log a prepared flight, save a Flight Test or complete a change to start your journal.';
  el('journal-list').replaceChildren(...rows.map(row => {
    const item = document.createElement('li'); item.className = 'journal-entry ' + row.kind;
    const header = document.createElement('div'); header.className = 'journal-entry-heading';
    const kind = document.createElement('span'); kind.className = 'journal-tag';
    kind.textContent = {preparation:'Prepared flight', flight:'Flight test', change:'Completed change'}[row.kind];
    const date = document.createElement('time'); date.dateTime = row.created;
    date.textContent = new Date(row.created).toLocaleString(undefined, {day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit'});
    header.append(kind, date);
    const title = document.createElement('h3'); title.textContent = row.title;
    const detail = document.createElement('p'); detail.textContent = row.detail;
    item.append(header, title, detail);
    if (row.notes) { const note = document.createElement('p'); note.className = 'journal-note'; note.textContent = row.notes; item.append(note); }
    if (row.checks.length) {
      const details = document.createElement('details'); const summary = document.createElement('summary');
      summary.textContent = `${row.checks.length} completed checks`; const list = document.createElement('ul');
      for (const text of row.checks) { const li = document.createElement('li'); li.textContent = text; list.append(li); }
      details.append(summary, list); item.append(details);
    }
    if (row.kind === 'flight') {
      const open = document.createElement('button'); open.className = 'text-button'; open.textContent = 'Open recorded result →'; open.dataset.task = '';
      open.onclick = () => perform(async () => { showPage('flights'); await showFlightTests(); await showFlightDetail(row.id); }); item.append(open);
    }
    return item;
  }));
}
el('journal-search').oninput = renderJournal;
for (const id of ['journal-kind', 'journal-days']) el(id).onchange = renderJournal;
el('journal-scope').onchange = () => perform(showJournal);
el('journal-refresh').onclick = () => perform(showJournal);
el('journal-export').onclick = () => perform(async () => {
  const result = await api.exportSessionHistory(journalPath(), journalFilters());
  if (!result.cancelled) message('Journal exported. The report includes matching flight notes; review it before sharing.');
});
function advancedScopeKey(scope = el('advanced-mode').value) {
  return JSON.stringify([state.selected,scope]);
}
function advancedRowValue(row) {
  const select = row.querySelector('select');
  const input = row.querySelector('input[type=number]');
  return select ? select.value : row.querySelector('input[type=checkbox]').checked ? input.value === '' ? '' : Number(input.value) : 'keep';
}
function saveAdvancedDraft() {
  const values = {};
  for (const row of el('advanced-controls').children) {
    const value = advancedRowValue(row);
    if (value !== 'keep') values[row.dataset.path] = value;
  }
  advancedDrafts.set(advancedScopeKey(),values);
}
function filterAdvancedControls() {
  const query = el('advanced-search').value.trim().toLowerCase();
  const group = el('advanced-group').value;
  const rows = [...el('advanced-controls').children];
  for (const row of rows) {
    const staged = row.querySelector('select') ? row.querySelector('select').value !== 'keep' : row.querySelector('input[type=checkbox]').checked;
    row.dataset.staged = String(staged); row.classList.toggle('staged',staged);
    row.hidden = (el('advanced-staged').checked && !staged) || (!!group && row.dataset.group !== group) || (!!query && !row.textContent.toLowerCase().includes(query));
  }
  const count = rows.filter(row => row.dataset.staged === 'true').length;
  el('advanced-action-summary').textContent = count ? `${count} ${el('advanced-mode').value === 'vr' ? 'VR' : 'PC'} ${count === 1 ? 'choice' : 'choices'} staged. Review before saving.` : 'Choose settings above. Applying a preview saves a backup.';
  el('advanced-count').textContent = !state.selected ? 'Choose a simulator to read its graphics settings.' : !rows.length ? `No matching ${el('advanced-mode').value === 'vr' ? 'VR' : 'PC'} graphics settings found. No fields will be added.` : `${rows.filter(row => !row.hidden).length} of ${rows.length} settings shown · ${count} ${count === 1 ? 'choice' : 'choices'} staged for ${el('advanced-mode').value === 'vr' ? 'VR' : 'PC'} · nothing saved yet`;
}
async function showAdvancedControls() {
  advancedControls = null;
  el('advanced-controls').replaceChildren();
  if (!state.selected) { filterAdvancedControls(); return; }
  await recoverSavedDraft('advanced', el('advanced-mode').value);
  advancedControls = await api.advancedControls(state.selected, el('advanced-extended').checked, el('advanced-mode').value);
  const draft = advancedDrafts.get(advancedScopeKey()) || {};
  for (const control of advancedControls.controls) {
    const row = document.createElement('div'); row.className = 'display-control'; row.dataset.path = control.path; row.dataset.group = control.group;
    const id = 'advanced-field-' + control.path.replaceAll('/','-');
    const label = document.createElement('label'); label.htmlFor = id;
    const title = document.createElement('strong'); title.textContent = control.label;
    const current = document.createElement('small'); current.textContent = 'Saved: ' + control.current;
    label.append(title,current);
    const fields = document.createElement('div'); fields.className = 'display-control-fields';
    const changed = () => {message('');saveAdvancedDraft();invalidatePreview();filterAdvancedControls();refreshControls();};
    if (control.kind === 'choice') {
      const select = document.createElement('select'); select.id = id; select.dataset.task = '';
      for (const choice of control.choices) select.add(new Option(choice.label,choice.id));
      if (control.choices.some(choice => choice.id === draft[control.path])) select.value = draft[control.path];
      select.onchange = changed; fields.append(select);
    } else {
      const keep = document.createElement('label'); keep.className = 'checkbox-label';
      const tick = document.createElement('input'); tick.type = 'checkbox'; tick.dataset.task = '';
      keep.append(tick,document.createTextNode('Change'));
      const input = document.createElement('input'); input.id = id; input.type = 'number'; input.required = true;
      input.min = control.min; input.max = control.max; input.step = control.step; input.value = draft[control.path] ?? control.value; input.dataset.task = ''; input.disabled = true;
      tick.checked = Object.hasOwn(draft,control.path);
      const slider = document.createElement('input'); slider.type = 'range'; slider.min = control.min; slider.max = control.max; slider.step = control.step; slider.value = input.value; slider.dataset.task = ''; slider.disabled = true;
      slider.setAttribute('aria-label',control.label + ' slider');
      tick.onchange = changed; input.oninput = changed;
      input.oninput = () => {if(input.value !== '') slider.value = input.value;changed();};
      slider.oninput = () => {input.value = slider.value;changed();};
      fields.classList.add('advanced-numeric'); fields.append(keep,input,slider);
    }
    const help = document.createElement('p'); help.className = 'flight-note'; help.textContent = control.help;
    const reset = document.createElement('button'); reset.type = 'button'; reset.className = 'text-button advanced-row-reset'; reset.textContent = 'Reset choice'; reset.dataset.task = ''; reset.dataset.reset = '';
    reset.setAttribute('aria-label','Reset ' + control.label);
    reset.onclick = () => {
      const select = row.querySelector('select');
      if(select) select.value = 'keep';
      else {row.querySelector('input[type=checkbox]').checked=false;row.querySelector('input[type=number]').value=control.value;row.querySelector('input[type=range]').value=control.value;}
      changed();
    };
    row.append(label,fields,help,reset); el('advanced-controls').append(row);
  }
  saveAdvancedDraft();
  filterAdvancedControls();
}
el('advanced-search').oninput = filterAdvancedControls;
el('advanced-group').onchange = filterAdvancedControls;
el('advanced-staged').onchange = filterAdvancedControls;
el('advanced-mode').onchange = el('advanced-extended').onchange = () => perform(async () => {message('');invalidatePreview();await showAdvancedControls();});
el('advanced-read').onclick = () => perform(async () => {message('');invalidatePreview();await showAdvancedControls();});
el('advanced-reset').onclick = () => perform(async () => {message('');advancedDrafts.set(advancedScopeKey(),{});invalidatePreview();await showAdvancedControls();});
el('advanced-preview').onclick = () => {
  if (state.busy) return;
  // Validate before perform() disables inputs; disabled fields skip browser validation.
  for (const row of el('advanced-controls').children) {
    const input = row.querySelector('input[type=number]');
    if (input && row.querySelector('input[type=checkbox]').checked && !input.checkValidity()) {
      el('advanced-search').value='';el('advanced-group').value='';filterAdvancedControls();input.scrollIntoView({block:'center'});input.reportValidity();return;
    }
  }
  return perform(async () => {
  const values = {};
  for (const row of el('advanced-controls').children) {
    const select = row.querySelector('select');
    if (select) values[row.dataset.path] = select.value;
    else {
      const input = row.querySelector('input[type=number]');
      const enabled = row.querySelector('input[type=checkbox]').checked;
      values[row.dataset.path] = enabled ? Number(input.value) : 'keep';
    }
  }
  const result = await api.reviewAdvanced(state.selected, values, el('advanced-extended').checked, el('advanced-mode').value);
  showPage('optimiser'); showPreview(result);
  }, 'Preparing your advanced graphics changes…');
};

function renderAppUpdate(result) {
  const names = {not_checked:'Not checked',current:'Up to date',available:'Update available',ahead:'Newer build',unavailable:'Could not check'};
  el('app-update-state').textContent = names[result.status] || 'Not checked';
  el('app-update-state').dataset.state = result.status;
  el('app-update-message').textContent = result.message;
  const checked = result.checked_at ? new Date(result.checked_at).toLocaleString() : '';
  el('app-update-detail').textContent = `Installed: ${result.installed_version}` + (result.latest_version ? ` · Published: ${result.latest_version}` : '') + (checked ? ` · Last check: ${checked}` : '');
  const install = el('app-update-install');
  if (install) {
    const offered = result.status === 'available' && !!result.installer_url;
    install.hidden = !offered;
    install.textContent = offered ? `Install ${result.latest_version}` : 'Install update';
  }
}
let updateDownloadTimer = 0;
function updateProgress(state) {
  const bar = el('app-update-progress');
  if (!bar) return;
  if (state.state === 'idle') { bar.hidden = true; return; }
  bar.hidden = false;
  bar.textContent = updateProgressText(state);
}
function updateProgressText(state) {
  if (state.state === 'downloading') {
    const total = state.total ? ` of ${(state.total / 1048576).toFixed(1)} MB` : '';
    return `Downloading SkyTuneSetup.exe · ${(state.received / 1048576).toFixed(1)} MB${total}`;
  }
  if (state.state === 'ready') return 'Download ready. Installing closes SkyTune and reopens it in the new version.';
  return state.message || 'The update download did not finish.';
}
async function downloadUpdate() {
  el('app-update-install').disabled = true;
  const timer = setInterval(async () => {
    try { updateProgress(await api.appUpdateDownloadState()); } catch { /* progress is best effort */ }
  }, 700);
  try {
    updateProgress({ state: 'downloading', received: 0, total: 0 });
    await api.appUpdateDownload();
    updateProgress(await api.appUpdateDownloadState());
  } finally { clearInterval(timer); el('app-update-install').disabled = false; }
}
function updateDialogError(text) {
  const box = el('app-update-dialog-error');
  if (!box) return;
  box.hidden = !text;
  box.textContent = text || '';
}
function renderUpdateDialog(plan) {
  const version = el('app-update-dialog-version');
  if (version) version.textContent = plan.version ? `Installing ${plan.version} over ${plan.installed_version}` : `Installed ${plan.installed_version}`;
  const list = el('app-update-dialog-steps');
  if (list) list.innerHTML = (plan.steps || []).map((step, index) => `<li><span>${index + 1}</span><p>${step}</p></li>`).join('');
  const note = el('app-update-dialog-note');
  if (note) note.textContent = plan.note || '';
  const bar = el('app-update-dialog-progress');
  if (bar) { bar.hidden = true; bar.textContent = ''; }
  updateDialogError('');
  const install = el('app-update-dialog-install');
  if (install) { install.disabled = false; install.textContent = plan.version ? `Install ${plan.version}` : 'Install update'; }
  const dialog = el('app-update-dialog');
  if (dialog && typeof dialog.showModal === 'function') { if (!dialog.open) dialog.showModal(); }
}
async function installUpdate() {
  const plan = await api.appUpdatePlan();
  if (!plan.supported) { message(plan.note || 'There is no published update to install right now.', true); return; }
  renderUpdateDialog(plan);
}
async function confirmInstallUpdate() {
  const plan = await api.appUpdatePlan();
  if (!plan.supported) { message(plan.note || 'There is no published update to install right now.', true); return; }
  const install = el('app-update-dialog-install');
  const bar = el('app-update-dialog-progress');
  if (install) install.disabled = true;
  updateDialogError('');
  const timer = setInterval(async () => {
    try {
      const state = await api.appUpdateDownloadState();
      if (bar && state.state !== 'idle') { bar.hidden = false; bar.textContent = updateProgressText(state); }
    } catch { /* progress is best effort */ }
  }, 700);
  try {
    if (bar) { bar.hidden = false; bar.textContent = updateProgressText({ state: 'downloading', received: 0, total: 0 }); }
    await api.appUpdateDownload();
    const state = await api.appUpdateDownloadState();
    if (bar) bar.textContent = updateProgressText(state);
    if (state.state !== 'ready') throw new Error(state.message || 'The update download did not finish. Try again in a moment.');
    await api.appUpdateInstall();
    const dialog = el('app-update-dialog');
    if (dialog && dialog.open) dialog.close();
    message('SkyTune is installing the update. The app closes and reopens when it is done.');
  } catch (error) {
    updateDialogError(String(error && error.message ? error.message : error));
    if (install) install.disabled = false;
  } finally { clearInterval(timer); }
}
async function checkAppUpdate() {
  el('app-update-message').textContent = 'Checking the published SkyTune release…';
  renderAppUpdate(await api.checkAppUpdates());
}
el('app-update-check').onclick = () => perform(checkAppUpdate, 'Checking for app updates…');
el('app-update-install').onclick = () => perform(installUpdate, 'Preparing your SkyTune update…');
el('app-update-dialog-install').onclick = () => perform(confirmInstallUpdate, 'Preparing your SkyTune update…');
el('app-update-dialog-cancel').onclick = () => el('app-update-dialog').close();
el('app-update-dialog-close').onclick = () => el('app-update-dialog').close();
el('app-update-github').onclick = () => perform(() => api.openAppReleasePage());
el('app-update-open').onclick = () => perform(() => api.openAppRelease());

function aiDefaults() {
  const provider = aiProviderSettings?.providers.find(row => row.id === el('ai-provider').value);
  el('ai-defaults').textContent = provider ? `Defaults: ${provider.base_url} · ${provider.model}` : '';
}
function fillAiSettings(result) {
  aiProviderSettings = result;
  el('ai-provider').replaceChildren(...result.providers.map(row => new Option(row.label,row.id)));
  el('ai-provider').value = result.provider;
  el('ai-base-url').value = result.base_url;
  el('ai-model').value = result.model;
  el('ai-new-key').value = '';
  el('ai-key-state').textContent = !result.has_key ? 'No API key saved. New keys are encrypted for your Windows account.' : result.storage === 'dpapi' ? 'A key is saved and encrypted for your Windows account. It is never shown here.' : 'An older key is saved without encryption. Enter it again to replace it with Windows-encrypted storage, or remove it.';
  aiDefaults();
}
async function openAiSettings() {
  fillAiSettings(await api.aiSettings());
  el('ai-provider-error').hidden = true;
  el('ai-provider-dialog').showModal();
}
el('advanced-ai').onclick = () => perform(openAiSettings);
el('ai-provider').onchange = aiDefaults;
el('ai-provider-close').onclick = () => {el('ai-new-key').value='';el('ai-provider-dialog').close();};
el('ai-provider-dialog').addEventListener('cancel', event => {if(state.busy) event.preventDefault();else el('ai-new-key').value='';});
el('ai-provider-form').onsubmit = event => {
  event.preventDefault();
  perform(async () => {
    try {
      fillAiSettings(await api.saveAiSettings(el('ai-provider').value,el('ai-base-url').value,el('ai-model').value,el('ai-new-key').value));
      el('ai-provider-error').hidden = true;
      el('ai-key-state').textContent += ' Settings saved.';
    } catch(error) {el('ai-provider-error').textContent=error.message;el('ai-provider-error').hidden=false;}
  });
};
el('ai-remove-key').onclick = () => perform(async () => {
  try {fillAiSettings(await api.removeAiKey());el('ai-provider-error').hidden=true;}
  catch(error) {el('ai-provider-error').textContent=error.message;el('ai-provider-error').hidden=false;}
});

function displayValues() {
  const values = {};
  for (const row of el('display-controls').querySelectorAll('[data-display-path]')) {
    const select = row.querySelector('select');
    if (select) values[row.dataset.displayPath] = select.value;
    else {
      const tick = row.querySelector('input[type=checkbox]');
      values[row.dataset.displayPath] = tick.checked ? Number(row.querySelector('input[type=number]').value) : 'keep';
    }
  }
  return values;
}
async function showDisplayControls() {
  displayControls = null;
  el('display-controls').replaceChildren();
  if (!state.selected) return;
  await recoverSavedDraft('display', el('display-mode').value);
  const result = await api.displayControls(state.selected, el('display-mode').value);
  displayControls = result;
  const draft = displayDrafts.get(displayScopeKey()) || {};
  el('display-controls-status').textContent = result.controls.length ? `${result.scope === 'vr' ? 'VR' : 'PC'} settings · ${result.gpu} · Windows GPU scheduling: ${result.hags}` : `No matching ${result.scope === 'vr' ? 'VR' : 'PC'} display settings were found in this file. No new settings will be added.`;
  for (const control of result.controls) {
    const row = document.createElement('div'); row.className = 'display-control'; row.dataset.displayPath = control.path;
    const label = document.createElement('label');
    const title = document.createElement('strong'); title.textContent = control.label;
    const current = document.createElement('small'); current.textContent = 'Saved: ' + control.current;
    const id = 'display-field-' + control.path.replaceAll('/','-'); label.htmlFor = id; label.append(title,current);
    const fields = document.createElement('div'); fields.className = 'display-control-fields';
    const changed = () => { message(''); saveDisplayDraft(); invalidatePreview(); refreshControls(); };
    if (control.kind === 'choice') {
      const select = document.createElement('select'); select.id = id; select.dataset.task = '';
      for (const choice of control.choices) select.add(new Option(choice.label,choice.id));
      if (control.choices.some(choice => choice.id === draft[control.path])) select.value = draft[control.path];
      select.onchange = changed; fields.append(select);
    } else {
      const keep = document.createElement('label'); keep.className = 'checkbox-label';
      const tick = document.createElement('input'); tick.type = 'checkbox'; tick.dataset.task = '';
      keep.append(tick,document.createTextNode('Change'));
      const input = document.createElement('input'); input.id = id; input.type = 'number'; input.min = control.min; input.max = control.max; input.step = control.step; input.required = true;
      input.value = draft[control.path] ?? control.value; input.dataset.task = ''; input.disabled = true;
      tick.checked = Object.hasOwn(draft,control.path);
      input.dataset.displayNumber = 'true'; input.setAttribute('aria-label',control.label + (control.percent ? ' percent' : ' FPS'));
      tick.onchange = () => { changed(); input.disabled = !tick.checked || state.busy; };
      input.oninput = changed;
      fields.append(keep,input);
    }
    const help = document.createElement('p'); help.className = 'flight-note'; help.textContent = control.help;
    row.append(label,fields,help); el('display-controls').append(row);
  }
  el('display-controls-help').textContent = result.notes.join(' ');
  saveDisplayDraft();
}
el('jump-display').onclick = () => el('display-controls-title').scrollIntoView({block:'start'});
el('display-mode').onchange = () => perform(async () => {invalidatePreview();await showDisplayControls();});
el('refresh-display').onclick = () => perform(async () => {invalidatePreview();await showDisplayControls();}, 'Reading native MSFS display settings…');
el('preview-display').onclick = () => {
  if (state.busy) return;
  for (const input of el('display-controls').querySelectorAll('input[type=number]')) {
    if (input.parentElement.querySelector('input[type=checkbox]').checked && !input.reportValidity()) return;
  }
  return perform(async () => {
    showPreview(await api.reviewDisplay(state.selected,displayValues(),el('display-mode').value));
  }, 'Preparing your native display changes…');
};

function displayScopeKey(scope = el('display-mode').value) {
  return JSON.stringify([state.selected,scope]);
}
function saveDisplayDraft() {
  const values = {};
  for (const row of el('display-controls').children) {
    const select = row.querySelector('select');
    if (select && select.value !== 'keep') values[row.dataset.displayPath] = select.value;
    if (!select && row.querySelector('input[type=checkbox]').checked) {
      const value = row.querySelector('input[type=number]').value;
      values[row.dataset.displayPath] = value === '' ? '' : Number(value);
    }
    row.classList.toggle('staged',Object.hasOwn(values,row.dataset.displayPath));
  }
  displayDrafts.set(displayScopeKey(),values);
  el('display-draft-note').textContent = Object.keys(values).length ?
    `${Object.keys(values).length} choices staged. Save a draft to continue after restarting SkyTune.` : 'Stage your choices, then preview them or save a draft for later.';
}
async function recoverSavedDraft(kind,scope) {
  const map = kind === 'advanced' ? advancedDrafts : displayDrafts;
  const key = JSON.stringify([state.selected,scope]);
  if (map.has(key)) return;
  const data = await api.savedDrafts(state.selected);
  const draft = data.items.find(item => item.kind === kind && item.scope === scope);
  map.set(key,draft && !draft.stale ? {...draft.values} : {});
  if (draft && !draft.stale && kind === 'advanced') el('advanced-extended').checked = draft.extended;
  if (draft?.stale) message('A saved draft needs your review because MSFS settings changed. Open Saved drafts to load it against the current values.');
}
async function saveChoicesForLater(kind) {
  const advanced = kind === 'advanced';
  const scope = el(advanced ? 'advanced-mode' : 'display-mode').value;
  const controls = advanced ? advancedControls : displayControls;
  const values = (advanced ? advancedDrafts : displayDrafts).get(JSON.stringify([state.selected,scope])) || {};
  await api.saveDraft(state.selected,kind,scope,values,controls.revision,advanced && el('advanced-extended').checked);
  message(`${scope.toUpperCase()} ${advanced ? 'graphics' : 'display'} draft saved for this simulator. You can close SkyTune and continue later. Nothing was applied to MSFS.`);
}
function renderDraftList(data) {
  el('saved-drafts-empty').hidden = !!data.items.length;
  el('saved-drafts-list').replaceChildren(...data.items.map(item => {
    const article = document.createElement('article'); article.className = 'draft-card';
    const content = document.createElement('div');
    const title = document.createElement('h3'); title.textContent = `${item.scope.toUpperCase()} · ${item.kind === 'advanced' ? 'Graphics tuning' : 'Display and clarity'}`;
    const count = Object.keys(item.values).length;
    const detail = document.createElement('p'); detail.textContent = `${count} ${count === 1 ? 'choice' : 'choices'} · ${new Date(item.updated).toLocaleString()}`;
    const status = document.createElement('p'); status.className = item.stale ? 'draft-conflict' : 'draft-ready';
    status.textContent = item.stale ? 'Settings changed since this draft. Loading it uses the current saved values for your next preview.' : 'Ready to continue. Your MSFS settings have not changed since this draft.';
    content.append(title,detail,status);
    const actions = document.createElement('div'); actions.className = 'button-row';
    const resume = document.createElement('button'); resume.className = 'button primary'; resume.dataset.task = ''; resume.textContent = item.stale ? 'Load for review' : 'Continue draft';
    resume.onclick = () => perform(async () => {
      const latest = await api.resumeDraft(state.selected,item.kind,item.scope,data.revision);
      const restored = latest.items.find(row => row.kind === item.kind && row.scope === item.scope);
      if (!restored) throw new Error('This draft is no longer available. Open Saved drafts again.');
      const advanced = item.kind === 'advanced';
      (advanced ? advancedDrafts : displayDrafts).set(JSON.stringify([state.selected,item.scope]),{...restored.values});
      el(advanced ? 'advanced-mode' : 'display-mode').value = item.scope;
      if (advanced) el('advanced-extended').checked = item.extended;
      el('saved-drafts-dialog').close(); showPage(advanced ? 'advanced' : 'optimiser');
      invalidatePreview(); await refreshPageData();
      message('Draft loaded. Check the saved values and preview your choices before applying.');
    });
    const discard = document.createElement('button'); discard.className = 'text-button'; discard.dataset.task = ''; discard.textContent = 'Discard draft';
    discard.onclick = () => perform(async () => {
      const latest = await api.discardDraft(state.selected,item.kind,item.scope);
      (item.kind === 'advanced' ? advancedDrafts : displayDrafts).set(JSON.stringify([state.selected,item.scope]),{});
      renderDraftList(latest);
      if (state.page === 'advanced' || state.page === 'optimiser') await refreshPageData();
    });
    actions.append(resume,discard); article.append(content,actions); return article;
  }));
}
async function openSavedDrafts() {
  renderDraftList(await api.savedDrafts(state.selected));
  el('saved-drafts-dialog').showModal();
}
el('saved-drafts-open').onclick = () => perform(openSavedDrafts);
el('home-continue-draft').onclick = () => perform(openSavedDrafts);
el('saved-drafts-close').onclick = () => {if (!state.busy) el('saved-drafts-dialog').close();};
el('saved-drafts-dialog').addEventListener('cancel',event => {if(state.busy) event.preventDefault();});
el('advanced-save-draft').onclick = () => perform(() => saveChoicesForLater('advanced'));
el('display-save-draft').onclick = () => perform(() => saveChoicesForLater('display'));
el('display-reset').onclick = () => perform(async () => {displayDrafts.set(displayScopeKey(),{});invalidatePreview();await showDisplayControls();});
el('cache-selected-only').onchange = updateCacheTotal;
el('cache-keep-all').onclick = () => {
  for (const input of el('caches').querySelectorAll('input')) input.checked = false;
  for (const badge of el('caches').querySelectorAll('.suggested')) badge.hidden = true;
  updateCacheTotal();
};
for (const button of document.querySelectorAll('[data-cleanup-example]')) button.onclick = () => {
  el('reason').value = button.dataset.reason;
  el('symptom').value = button.dataset.cleanupExample;
  resetCacheSuggestion(); refreshControls(); el('suggest').focus();
};

perform(scan, 'Opening your game library…');
