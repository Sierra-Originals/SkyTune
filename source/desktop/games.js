'use strict';

const gameDesk = {items: [], selected: '', tests: [], driver: null, review: null, capture: null, timer: null, bottleneck: null, readinessByGame: {}, filter: 'all', sort: 'library'};
try {
  const stored = JSON.parse(localStorage.getItem('skytune-readiness') || '{}');
  if (stored && typeof stored === 'object' && !Array.isArray(stored)) Object.assign(gameDesk.readinessByGame, stored);
} catch { /* keep an empty readiness cache */ }
function saveReadinessCache() {
  try { localStorage.setItem('skytune-readiness', JSON.stringify(gameDesk.readinessByGame)); } catch { /* keep the session cache */ }
}
const gameNode = (tag, text, className = '') => {
  const node = document.createElement(tag); node.textContent = text; node.className = className; return node;
};
const currentGame = () => gameDesk.items.find(row => row.id === gameDesk.selected);
const gameSampleHeld = () => ['recording', 'ready'].includes(gameDesk.capture?.state);
function gameCover(row) {
  const name = (row?.name || '').toLocaleLowerCase();
  if (name.includes('flight simulator')) return 'covers/msfs2024.jpg';
  return '';
}
function gameReadinessState(row) {
  const readiness = gameDesk.readinessByGame?.[row.id];
  if (readiness) {
    const attention = readiness.checks.filter(check => check.state !== 'ready').length;
    return { attention, label: attention ? `${attention} need${attention === 1 ? 's' : ''} you` : 'Ready to test', state: readiness.state, api: readiness.api || '' };
  }
  return { attention: row.available ? 0 : 1, label: row.available ? 'Ready to test' : 'Needs attention', state: row.available ? 'ready' : 'unavailable', api: '' };
}
function updateReadinessSummary() {
  const summary = el('games-readiness-summary');
  if (!summary) return;
  const rows = gameDesk.items;
  if (!rows.length) { summary.textContent = ''; return; }
  const cached = rows.filter(row => gameDesk.readinessByGame[row.id]);
  if (!cached.length) { summary.textContent = 'Check all games to see what is ready to test.'; return; }
  const ready = cached.filter(row => gameReadinessState(row).attention === 0).length;
  const attention = cached.length - ready;
  summary.textContent = `${cached.length} of ${rows.length} game${rows.length === 1 ? '' : 's'} checked · ${ready} ready · ${attention} need you. Readiness is saved on this PC.`;
}

function refreshGameControls() {
  const game = currentGame(), held = gameSampleHeld(), recording = gameDesk.capture?.state === 'recording';
  for (const id of ['games-add', 'games-steam', 'game-remove']) el(id).disabled ||= held;
  for (const button of el('game-list').querySelectorAll('button')) button.disabled = state.busy || held;
  for (const button of el('steam-results').querySelectorAll('button')) button.disabled = state.busy || held;
  for (const id of ['game-launch', 'game-folder', 'game-record', 'game-record-elevated', 'game-driver-read']) el(id).disabled ||= !game?.available;
  for (const id of ['game-test-settings', 'game-duration']) el(id).disabled ||= held;
  el('game-record').disabled ||= held;
  el('game-record-elevated').disabled ||= held;
  el('game-record-cancel').hidden = !recording;
  el('game-record-save').hidden = gameDesk.capture?.state !== 'ready';
  el('game-record-discard').hidden = gameDesk.capture?.state !== 'ready';
  el('game-record-save').disabled ||= !el('game-test-name').value.trim();
  for (const id of ['game-compare', 'game-export']) el(id).disabled ||= gameDesk.tests.length < 2 || el('game-before').value === el('game-after').value;
  el('game-driver-preview').disabled ||= !gameDesk.driver?.available;
  el('game-driver-undo').disabled ||= !gameDesk.driver?.can_restore;
  el('game-driver-apply').disabled ||= !gameDesk.review?.changes.length;
  el('bottleneck-analyze').disabled ||= !el('bottleneck-test').value;
  el('bottleneck-export').disabled ||= !gameDesk.bottleneck;
  el('bottleneck-record').disabled ||= !game?.available || held;
  for (const node of el('game-driver-controls').querySelectorAll('input,select')) node.disabled = state.busy || node.dataset.unsupported === 'true';
}

async function showGames() {
  gameDesk.items = (await api.gameLibrary()).items;
  if (!currentGame()) gameDesk.selected = gameDesk.items[0]?.id || '';
  renderGameList();
  await renderGameDetail();
  if (typeof showHomeWorkflow === 'function') await showHomeWorkflow();
}

function renderGameList() {
  const query = el('game-search').value.trim().toLocaleLowerCase();
  let rows = gameDesk.items.filter(row => {
    const readiness = gameReadinessState(row);
    const matchesQuery = row.name.toLocaleLowerCase().includes(query);
    const matchesFilter = gameDesk.filter === 'all' ||
      (gameDesk.filter === 'ready' && readiness.attention === 0) ||
      (gameDesk.filter === 'attention' && readiness.attention > 0) ||
      (gameDesk.filter === 'favourites' && row.favourite);
    return matchesQuery && matchesFilter;
  });
  if (gameDesk.sort === 'name') rows = [...rows].sort((a, b) => a.name.localeCompare(b.name));
  else if (gameDesk.sort === 'readiness') rows = [...rows].sort((a, b) => gameReadinessState(a).attention - gameReadinessState(b).attention || a.name.localeCompare(b.name));
  el('games-count').textContent = gameDesk.items.length + ' saved';
  const sideCount = el('side-count');
  if (sideCount) sideCount.textContent = String(gameDesk.items.length);
  if (typeof updateHomeGreeting === 'function') updateHomeGreeting();
  updateReadinessSummary();
  el('game-list').replaceChildren(...rows.map(row => {
    const button = document.createElement('button'); button.className = 'game-card'; button.dataset.gameId = row.id;
    button.classList.toggle('selected', row.id === gameDesk.selected); button.setAttribute('aria-pressed', String(row.id === gameDesk.selected));
    const cover = gameCover(row);
    if (cover) {
      const img = document.createElement('img'); img.className = 'game-cover'; img.src = cover; img.alt = ''; img.loading = 'lazy';
      button.append(img);
    } else {
      button.append(gameNode('span', row.favourite ? '★' : row.name.slice(0, 1).toUpperCase(), 'game-monogram'));
    }
    button.append(gameNode('strong', row.name), gameNode('small', row.available ? row.process : 'Executable missing'));
    const readiness = gameReadinessState(row);
    const badges = gameNode('span', '', 'game-badges');
    badges.append(gameNode('span', row.store || (row.steam_id ? 'Steam' : 'Windows'), 'game-badge'));
    if (readiness.api) badges.append(gameNode('span', readiness.api, 'game-badge'));
    if (row.favourite) badges.append(gameNode('span', '★ Favourite', 'game-badge'));
    button.append(badges);
    button.append(gameNode('small', readiness.label, 'game-card-status' + (readiness.attention ? ' attention' : '')));
    const dot = gameNode('span', '', 'game-status-dot' + (readiness.attention ? ' attention' : '')); dot.setAttribute('aria-hidden', 'true'); dot.title = readiness.label; button.append(dot);
    button.onclick = () => perform(async () => {
      if (gameSampleHeld()) return;
      gameDesk.selected = row.id; resetGameDriver(); renderGameList(); await renderGameDetail(true);
    });
    return button;
  }));
  if (!rows.length) el('game-list').append(gameNode('p', gameDesk.items.length ? 'No games match this filter.' : 'Your games will appear here.', 'empty'));
  renderHomeGames();
}

async function renderGameDetail(reset = false) {
  const game = currentGame();
  el('game-detail').hidden = !game; el('game-empty').hidden = !!game;
  if (!game) return;
  const hero = el('game-detail').querySelector('.game-hero');
  if (hero) { const cover = gameCover(game); hero.style.setProperty('--game-cover', cover ? `url('${cover}')` : 'none'); }
  if (reset && typeof selectGamePane === 'function') selectGamePane('overview', false);
  el('game-name').textContent = game.name; el('game-edit-name').value = game.name;
  el('game-favourite').checked = game.favourite; el('game-notes').value = game.notes;
  el('game-source').textContent = (game.store || (game.steam_id ? 'Steam' : 'Windows')).toUpperCase() + ' / GAME PROFILE';
  el('game-exe').textContent = game.exe;
  el('game-availability').textContent = game.available ? 'Ready · ' + game.process : 'This executable is missing. Add the game from its new location; saved tests are still available here.';
  if (reset) {
    gameDesk.capture = null; el('game-test-name').value = ''; el('game-test-scene').value = ''; el('game-test-settings').value = '';
    el('game-capture-result').hidden = true; el('game-capture-progress').hidden = true;
    frameGraph('game-frame-graph', []);
    el('game-record-status').textContent = 'Eight seconds to switch back to your game before recording starts. Press Insert in-game for the SkyTune Capture menu.';
    el('game-record-elevated').hidden = true;
  }
  await loadGameTests();
}

async function checkGameReadiness() {
  const game = currentGame();
  if (!game) return;
  el('game-readiness-status').textContent = 'Checking this game…';
  const result = await api.gameReadiness(game.id);
  const row = result.items[0];
  gameDesk.readinessByGame[game.id] = row;
  saveReadinessCache();
  renderGameList();
  el('game-readiness-status').textContent = `${row.label} · ${row.checks.filter(check => check.state === 'ready').length} of ${row.checks.length} checks ready`;
  el('game-readiness-list').replaceChildren(...row.checks.map(check => {
    const item = gameNode('li', '', 'game-readiness-row ' + check.state);
    item.append(gameNode('span', '', 'status-dot'), gameNode('strong', check.label), gameNode('span', check.detail));
    return item;
  }));
  el('game-readiness-warnings').replaceChildren(...row.warnings.map(text => gameNode('li', text)));
  if (typeof renderPerformanceReadiness === 'function') renderPerformanceReadiness();
  if (typeof renderWizardReadiness === 'function') renderWizardReadiness();
  return result;
}

async function checkAllGamesReadiness() {
  if (!gameDesk.items.length) { message('Add a game in Game Library first.'); return; }
  el('games-readiness-summary').textContent = 'Checking every game in your library…';
  const result = await api.gameReadiness(null);
  for (const row of result.items) gameDesk.readinessByGame[row.id] = row;
  saveReadinessCache();
  renderGameList();
  const counts = result.counts || {};
  el('games-readiness-summary').textContent = `${result.items.length} game${result.items.length === 1 ? '' : 's'} checked · ${counts.ready || 0} ready · ${counts.attention || 0} need you · ${counts.unavailable || 0} unavailable. Readiness is saved on this PC.`;
  if (typeof renderPerformanceReadiness === 'function') renderPerformanceReadiness();
  if (typeof renderWizardReadiness === 'function') renderWizardReadiness();
}

async function addGame(steamId = '') {
  const game = await api.addGame(steamId);
  if (game.cancelled) return;
  gameDesk.selected = game.id; resetGameDriver(); await showGames(); await renderGameDetail(true);
  message('Game added. Choose a repeatable scene and record your first baseline.');
}

async function findInstalledGames() {
  const result = await api.discoverGames();
  el('steam-discovery').hidden = false;
  el('steam-results').replaceChildren(...result.items.map(row => {
    const article = gameNode('article', '', 'steam-game');
    const copy = gameNode('div', ''); copy.append(gameNode('small', row.store || 'Steam', 'eyebrow'), gameNode('strong', row.name), gameNode('small', row.folder, 'game-path'));
    const linked = gameDesk.items.some(game => game.steam_id === row.id);
    const button = gameNode('button', linked ? 'Linked · choose another EXE' : 'Choose game EXE', 'button compact'); button.dataset.task = '';
    button.onclick = () => perform(() => addGame(row.id)); article.append(copy, button); return article;
  }));
  if (!result.items.length) el('steam-results').append(gameNode('p', 'No supported installed-game metadata was found. Use Add a game for any launcher, including newer Epic formats.', 'empty'));
}

async function loadGameTests() {
  const previous = [el('game-before').value, el('game-after').value];
  gameDesk.tests = (await api.gameBenchmarks(gameDesk.selected)).items;
  el('game-test-count').textContent = gameDesk.tests.length ? gameDesk.tests.length + ' saved tests · latest first' : 'Record and save two tests to compare a change.';
  for (const [index, id] of ['game-before', 'game-after'].entries()) {
    el(id).replaceChildren(...gameDesk.tests.map(row => new Option(row.name + ' · ' + new Date(row.created).toLocaleString(), row.id)));
    const fallback = gameDesk.tests[index === 0 && gameDesk.tests.length > 1 ? 1 : 0]?.id || '';
    el(id).value = gameDesk.tests.some(row => row.id === previous[index]) ? previous[index] : fallback;
  }
  el('game-comparison').hidden = true;
  const latest = gameDesk.tests[0];
  el('game-insights-panel').hidden = !latest;
  el('game-insights-source').textContent = latest ? latest.name + ' · ' + new Date(latest.created).toLocaleString() : '';
  el('game-insights').replaceChildren(...(latest?.insights || []).map(note => gameNode('li', note)));
  el('bottleneck-test').replaceChildren(...gameDesk.tests.map(row => new Option(row.name + ' · ' + new Date(row.created).toLocaleString(), row.id)));
  el('bottleneck-limiter').value = 'unknown';
  invalidateBottleneck();
  if (latest) await findBottleneck();
  if (typeof renderGameOverview === 'function') renderGameOverview();
}

function invalidateBottleneck() {
  gameDesk.bottleneck = null;
  el('bottleneck-result').hidden = true;
  el('bottleneck-status').textContent = gameDesk.tests.length ? 'Choose the cap / V-Sync settings used during this recording, then analyse.' :
    'Record and save a baseline above to find what is holding this scene back.';
  refreshControls();
}

async function findBottleneck() {
  const game = gameDesk.selected, run = el('bottleneck-test').value;
  const target = Number(el('bottleneck-target').value), limiter = el('bottleneck-limiter').value;
  if (!el('bottleneck-target').checkValidity()) throw new Error('Choose a target between 20 and 360 FPS.');
  const result = await api.findGameBottleneck(game, run, target, limiter);
  if (game !== gameDesk.selected || run !== el('bottleneck-test').value || target !== Number(el('bottleneck-target').value) || limiter !== el('bottleneck-limiter').value) return;
  gameDesk.bottleneck = result;
  el('bottleneck-result').hidden = false;
  el('bottleneck-result').dataset.state = result.status;
  el('bottleneck-verdict').textContent = result.title;
  el('bottleneck-explanation').textContent = result.explanation;
  el('bottleneck-status').textContent = result.coverage + '% of recorded frames have paired CPU / GPU timings. Analysis applies to this test only.';
  const timing = result.timing;
  const measures = [
    ['CPU busy', timing?.cpu_busy_ms, 'ms · median'], ['GPU busy', timing?.gpu_busy_ms, 'ms · median'],
    ['CPU wait', timing?.cpu_wait_ms, 'ms · median'], ['Frame budget', result.budget_ms, `ms · ${target} FPS target`],
  ];
  el('bottleneck-meters').replaceChildren(...measures.map(([label, value, suffix]) => {
    const row = gameNode('div', '', 'bottleneck-meter');
    row.append(gameNode('span', label), gameNode('strong', value == null ? 'Unavailable' : value.toFixed(2)), gameNode('small', suffix));
    if (value != null) {
      const meter = document.createElement('meter'); meter.min = 0; meter.max = Math.max(result.budget_ms * 1.5, value); meter.value = value;
      meter.setAttribute('aria-label', `${label}: ${value.toFixed(2)} ${suffix}`); row.append(meter);
    }
    return row;
  }));
  el('bottleneck-budget').textContent = `${result.average_ms.toFixed(2)} ms average present interval · ${result.target_met ? 'Average meets' : 'Average falls short of'} your ${target} presented-FPS target. ${result.pacing}.`;
  el('bottleneck-steps').replaceChildren(...result.steps.map(note => gameNode('li', note)));
  el('bottleneck-notes').replaceChildren(...result.notes.map(note => gameNode('li', note)));
  refreshControls();
}

function gameMetrics(container, metrics) {
  container.replaceChildren(...[
    ['Presented FPS', metrics.present_fps], ['1% low FPS', metrics.low_1_fps], ['99th percentile', metrics.p99_ms + ' ms'],
  ].map(([label, value]) => {const row = gameNode('div', ''); row.append(gameNode('span', label), gameNode('strong', String(value))); return row;}));
}

function renderGameCapture(result) {
  gameDesk.capture = result;
  const recording = result.state === 'recording';
  el('game-capture-progress').hidden = !recording;
  if (recording) {
    const remaining = Math.max(0, Math.ceil(result.delay - result.elapsed));
    el('game-record-status').textContent = remaining ? `Switch to your game · starts in ${remaining}s` :
      `Recording · ${Math.min(result.duration, Math.floor(result.elapsed - result.delay))} / ${result.duration}s. Keep the game in focus.`;
    el('game-capture-progress').value = Math.max(0, (result.elapsed - result.delay) / result.duration * 100);
  } else if (result.state === 'ready') {
    el('game-record-status').textContent = 'Capture complete. Name and save this test, or discard it to record again.';
    el('game-capture-result').hidden = false; gameMetrics(el('game-capture-result'), result.metrics);
    recordedGraph('game-frame-graph', result.metrics);
  } else if (result.state === 'permission_required') {
    el('game-record-status').textContent = 'Windows denied performance recording. Use the permission button to allow this timed recording.';
    el('game-record-elevated').hidden = false;
  }
  refreshControls();
}

async function startGameRecording(elevated = false) {
  const result = await api.startGameCapture(gameDesk.selected, Number(el('game-duration').value), el('game-test-settings').value, elevated);
  if (result.cancelled) return;
  el('game-capture-result').hidden = true; frameGraph('game-frame-graph', []);
  renderGameCapture(result);
  clearInterval(gameDesk.timer);
  let polling = false;
  gameDesk.timer = setInterval(async () => {
    if (polling || state.busy) return;
    polling = true;
    try {
      const next = await api.captureStatus(); renderGameCapture(next);
      if (next.state !== 'recording') clearInterval(gameDesk.timer);
    } catch (error) {
      clearInterval(gameDesk.timer); gameDesk.capture = null;
      el('game-record-status').textContent = String(error.message).replace(/^Error invoking remote method '[^']+': (Error: )?/, '');
      refreshControls();
    } finally {polling = false;}
  }, 1000);
}

async function discardGameCapture() {
  clearInterval(gameDesk.timer); await api.cancelCapture(); gameDesk.capture = null;
  el('game-capture-result').hidden = true; el('game-capture-progress').hidden = true; frameGraph('game-frame-graph', []);
  el('game-record-status').textContent = 'Ready for another recording. Your saved tests are kept.';
}

async function compareGameTests() {
  const result = await api.compareGameBenchmarks(gameDesk.selected, el('game-before').value, el('game-after').value);
  const output = el('game-comparison'); output.hidden = false;
  output.replaceChildren(gameNode('h3', result.first.name + ' → ' + result.second.name));
  for (const row of result.changes) {
    const line = gameNode('div', '', 'game-compare-row');
    line.append(gameNode('span', row.label), gameNode('strong', `${row.before} → ${row.after}`), gameNode('span', `${row.delta > 0 ? '+' : ''}${row.delta}`)); output.append(line);
  }
  for (const warning of result.warnings) output.append(gameNode('p', warning, 'flight-note'));
  output.append(gameNode('p', 'Higher FPS and lower frame intervals can indicate smoother performance. Repeat the same scene to check whether a change is consistent.', 'flight-note'));
}

function resetGameDriver() {
  gameDesk.driver = gameDesk.review = null; el('game-driver-controls').replaceChildren();
  el('game-driver-review').hidden = true;
  el('game-driver-status').textContent = 'Read the profile to see which settings your driver supports.';
}

async function readGameDriver() {
  resetGameDriver(); const result = await api.scanGameNvidia(gameDesk.selected); gameDesk.driver = result;
  el('game-driver-status').textContent = result.available ? `${result.gpu} · driver ${result.driver} · ${result.profile} · ${result.applications} executable entries share this profile.` : result.message;
  if (!result.available) return;
  el('game-driver-controls').replaceChildren(...result.settings.map(row => {
    const group = gameNode('div', '', 'display-control'); const label = gameNode('label', row.label);
    const select = document.createElement('select'); select.id = 'game-driver-' + row.id; select.dataset.setting = row.id;
    select.dataset.unsupported = String(!row.supported); select.dataset.task = '';
    select.replaceChildren(...row.choices.map(choice => new Option(choice.label, choice.id))); label.htmlFor = select.id;
    group.append(label, gameNode('p', 'Current: ' + row.current, 'flight-note'), select);
    if (row.custom) {
      const custom = document.createElement('input'); custom.type = 'number'; custom.min = '1'; custom.max = '1000'; custom.step = '1';
      custom.placeholder = 'Optional custom FPS cap'; custom.id = 'game-custom-fps'; custom.dataset.task = ''; custom.dataset.unsupported = String(!row.supported);
      const customLabel = gameNode('label', 'Custom limit (1–1000 FPS)'); customLabel.htmlFor = custom.id;
      custom.oninput = () => {if (custom.value) select.value = 'keep'; gameDesk.review = null; el('game-driver-review').hidden = true; refreshControls();};
      group.append(customLabel, custom); select.onchange = () => {custom.value = ''; gameDesk.review = null; el('game-driver-review').hidden = true; refreshControls();};
    } else select.onchange = () => {gameDesk.review = null; el('game-driver-review').hidden = true; refreshControls();};
    group.append(gameNode('small', row.help)); return group;
  }));
}

async function reviewGameDriver(restore = false) {
  const values = Object.fromEntries(Array.from(el('game-driver-controls').querySelectorAll('select'), select => [select.dataset.setting, select.value]));
  const custom = el('game-custom-fps');
  if (custom?.value) {if (!custom.checkValidity()) {custom.reportValidity(); return;} values.fps = custom.value;}
  gameDesk.review = null; el('game-driver-review').hidden = true;
  const result = await api.reviewGameNvidia(gameDesk.selected, values, restore); gameDesk.review = result;
  el('game-driver-review').hidden = false;
  el('game-driver-scope').textContent = `${result.profile} · ${result.exe} · ${result.applications} executable entries share this application profile.`;
  el('game-driver-changes').replaceChildren(...result.changes.map(row => gameNode('p', `${row.label}: ${row.before} → ${row.after}`)));
  if (!result.changes.length) el('game-driver-changes').append(gameNode('p', 'No changes to save. Choose an option above and preview again.'));
}

el('games-nav').onclick = () => navigate('games');
el('games-add').onclick = () => perform(() => addGame());
el('games-steam').onclick = () => perform(findInstalledGames, 'Reading Steam, Epic and GOG installations…');
el('games-steam-close').onclick = () => {el('steam-discovery').hidden = true;};
el('game-search').oninput = () => {renderGameList(); refreshControls();};
for (const button of document.querySelectorAll('[data-game-filter]')) button.onclick = () => {
  gameDesk.filter = button.dataset.gameFilter;
  for (const other of document.querySelectorAll('[data-game-filter]')) {
    other.classList.toggle('current', other === button);
    other.setAttribute('aria-pressed', String(other === button));
  }
  renderGameList(); refreshControls();
};
el('game-sort').onchange = () => { gameDesk.sort = el('game-sort').value; renderGameList(); };
el('games-check-all').onclick = () => perform(checkAllGamesReadiness, 'Checking every game…');
el('game-edit-form').onsubmit = event => {event.preventDefault(); perform(async () => {
  await api.updateGame(gameDesk.selected, el('game-edit-name').value, el('game-notes').value, el('game-favourite').checked);
  await showGames(); message('Game notes saved in AppData.');
});};
el('game-remove').onclick = () => perform(async () => {const result = await api.removeGame(gameDesk.selected); if (!result.cancelled) {resetGameDriver(); await showGames();}});
el('game-launch').onclick = () => perform(() => api.launchGame(gameDesk.selected));
el('game-folder').onclick = () => perform(() => api.openGameFolder(gameDesk.selected));
el('game-record').onclick = () => perform(() => startGameRecording());
el('game-record-elevated').onclick = () => perform(() => startGameRecording(true));
el('game-record-cancel').onclick = el('game-record-discard').onclick = () => perform(discardGameCapture);
el('game-record-save').onclick = () => perform(async () => {
  await api.saveGameBenchmark(gameDesk.selected, gameDesk.capture?.token, el('game-test-name').value, el('game-test-scene').value, el('game-test-settings').value);
  gameDesk.capture = null; await loadGameTests(); el('game-record-status').textContent = 'Test saved. Change one setting, repeat the same scene and record again.';
});
el('game-test-name').oninput = refreshControls;
for (const id of ['bottleneck-test', 'bottleneck-target', 'bottleneck-limiter']) el(id).addEventListener('input', invalidateBottleneck);
el('bottleneck-analyze').onclick = () => perform(findBottleneck);
el('bottleneck-export').onclick = () => perform(async () => {
  const result = await api.exportGameBottleneck(gameDesk.selected, el('bottleneck-test').value, Number(el('bottleneck-target').value), el('bottleneck-limiter').value);
  if (!result.cancelled) message('Bottleneck report exported.');
});
el('bottleneck-record').onclick = () => {
  selectGamePane('tests', false);
  el('game-test-name').focus(); el('game-test-name').scrollIntoView({block: 'center', behavior: 'smooth'});
};
el('game-find-bottleneck').onclick = () => {
  selectGamePane('tests', false);
  el('bottleneck-title').scrollIntoView({block: 'start', behavior: 'smooth'}); el('bottleneck-title').focus({preventScroll: true});
};
el('game-before').onchange = el('game-after').onchange = () => {el('game-comparison').hidden = true; refreshControls();};
el('game-compare').onclick = () => perform(compareGameTests);
el('game-export').onclick = () => perform(async () => {const result = await api.exportGameComparison(gameDesk.selected, el('game-before').value, el('game-after').value); if (!result.cancelled) message('Game comparison exported.');});
el('game-driver-read').onclick = () => perform(readGameDriver);
el('game-readiness-check').onclick = () => perform(checkGameReadiness, 'Checking this game…');
el('game-driver-preview').onclick = () => perform(() => reviewGameDriver());
el('game-driver-undo').onclick = () => perform(() => reviewGameDriver(true));
el('game-driver-panel').onclick = () => perform(() => api.openNvidia('panel'));
el('game-driver-apply').onclick = () => perform(async () => {
  const result = await api.applyGameNvidia(gameDesk.review?.token);
  if (!result.cancelled) {await readGameDriver(); message('Game driver settings saved. Restart the game and compare the same scene.');}
});

const gamesHome = gameNode('section', '', 'home-start');
gamesHome.setAttribute('aria-labelledby', 'home-start-title');
const gamesHomeHead = gameNode('div', '', 'home-start-head');
const gamesHomeCopy = gameNode('div', '');
gamesHomeCopy.append(gameNode('span', 'START WITH ONE OF THESE', 'eyebrow'), gameNode('h2', 'Your games', ''));
gamesHomeCopy.querySelector('h2').id = 'home-start-title';
const gamesHomeButton = gameNode('button', 'Open Game Library →', 'text-button'); gamesHomeButton.onclick = () => navigate('games'); gamesHomeButton.dataset.task = '';
gamesHomeHead.append(gamesHomeCopy, gamesHomeButton);
const homeGameCards = gameNode('div', '', 'home-game-cards'); homeGameCards.id = 'home-game-cards';
gamesHome.append(gamesHomeHead, homeGameCards);
el('home').querySelector('.home-hero').after(gamesHome);

function renderHomeGames() {
  const cards = el('home-game-cards');
  if (!cards) return;
  const rows = gameDesk.items.slice(0, 4);
  cards.replaceChildren(...rows.map(row => {
    const card = document.createElement('button'); card.type = 'button'; card.className = 'home-game-card'; card.dataset.gameId = row.id;
    const cover = gameCover(row);
    const art = document.createElement('span'); art.className = 'home-game-cover';
    if (cover) art.style.backgroundImage = `url('${cover}')`;
    else art.style.background = 'linear-gradient(135deg, var(--panel-2), var(--input))';
    const readiness = gameReadinessState(row);
    const status = gameNode('span', readiness.label, 'home-game-status');
    const name = gameNode('strong', row.name, '');
    const cta = gameNode('span', 'Set it up →', 'home-game-cta');
    card.append(art, status, name, cta);
    card.onclick = () => { if (gameSampleHeld()) return; gameDesk.selected = row.id; navigate('games'); };
    return card;
  }));
  if (!rows.length) cards.append(gameNode('p', 'Add a game in Game Library to see it here.', 'empty'));
}
renderHomeGames();
