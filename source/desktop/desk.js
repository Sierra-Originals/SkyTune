'use strict';

// Navigation groups, clearer next steps, result history and recording cues.
const store = {
  read(key, fallback) { try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; } },
  write(key, value) { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* keep this session's choice */ } },
};

// Sidebar groups remember what was open. The group holding the current page opens while you are on it.
const navGroups = [...document.querySelectorAll('.nav-group[aria-controls]')];
function setNavGroup(button, open) {
  button.setAttribute('aria-expanded', String(open));
  el(button.getAttribute('aria-controls')).hidden = !open;
}
const savedGroups = store.read('skytune-nav-groups', {});
const openByDefault = new Set(navGroups.filter(button => button.getAttribute('aria-expanded') === 'true').map(button => button.getAttribute('aria-controls')));
for (const button of navGroups) {
  const id = button.getAttribute('aria-controls');
  if (typeof savedGroups[id] === 'boolean') setNavGroup(button, savedGroups[id]);
  button.onclick = () => {
    const open = button.getAttribute('aria-expanded') !== 'true';
    setNavGroup(button, open); savedGroups[id] = open; store.write('skytune-nav-groups', savedGroups);
  };
}

// Each page header repeats its sidebar icon, so the page and its menu entry read as one place.
for (const intro of document.querySelectorAll('.intro.runway:not(.home-hero)')) {
  const icon = el(`${intro.closest('section').id}-nav`).querySelector('svg')?.cloneNode(true);
  if (!icon) continue;
  const tile = document.createElement('span'); tile.className = 'page-icon'; tile.setAttribute('aria-hidden', 'true');
  tile.append(icon); intro.prepend(tile);
}

// Say why MSFS controls are unavailable instead of leaving a page of greyed-out buttons.
const SIM_PAGES = new Set(['preflight', 'optimiser', 'advanced', 'profiles', 'creators', 'flights', 'advisor', 'updates', 'nvidia', 'backups']);
function refreshDesk() {
  const needed = !openingDesk && !state.selected && SIM_PAGES.has(state.page);
  el('sim-needed').hidden = !needed;
  if (needed) el('sim-needed-copy').textContent = state.installs.length
    ? 'Pick one from the Simulator list at the top. The controls on this page then unlock.'
    : 'SkyTune could not find MSFS settings on this PC. Start MSFS once and quit normally, or choose its UserCfg.opt file yourself.';
  for (const id of ['perf-game', 'wizard-game']) el(id).disabled ||= gameSampleHeld() || !gameDesk.items.length;
  el('perf-target').disabled ||= !v4Game();
}
const baseRefreshControls = refreshControls;
refreshControls = () => { baseRefreshControls(); refreshDesk(); };
const baseShowPage = showPage;
showPage = page => {
  baseShowPage(page);
  const group = el(`${page}-nav`).closest('.nav-items');
  for (const button of navGroups) {
    const id = button.getAttribute('aria-controls');
    setNavGroup(button, id === group?.id || (savedGroups[id] ?? openByDefault.has(id)));
  }
  refreshDesk();
};
el('sim-needed-browse').onclick = () => el('browse').click();
el('sim-needed-library').onclick = () => navigate('library');

// Verdict cards use a word and a symbol as well as colour.
function verdictCard(before, after) {
  const verdict = testVerdict(before, after);
  if (!verdict) return null;
  const card = gameNode('div', '', 'verdict ' + verdict.state);
  const icon = gameNode('span', verdict.icon, 'verdict-icon'); icon.setAttribute('aria-hidden', 'true');
  const copy = gameNode('div', '');
  copy.append(gameNode('strong', verdict.title), gameNode('p', verdict.detail), gameNode('p', verdict.next, 'verdict-next'));
  copy.append(gameNode('small', `Compared: ${before.name} → ${after.name}`));
  card.append(icon, copy); return card;
}
const baseCompareTests = compareGameTests;
compareGameTests = async () => {
  await baseCompareTests();
  const find = id => gameDesk.tests.find(test => test.id === el(id).value);
  const card = verdictCard(find('game-before'), find('game-after'));
  if (card) el('game-comparison').prepend(card);
};
const baseWizardComparison = renderWizardComparison;
renderWizardComparison = async force => {
  await baseWizardComparison(force);
  if (el('wizard-compare-panel').hidden) return;
  const card = verdictCard(previousTest(v4Desk.tests), v4Desk.tests[0]);
  if (card) el('wizard-comparison').prepend(card);
};

// One FPS target per game, shared by Performance and the bottleneck finder.
const targets = store.read('skytune-fps-targets', {});
function targetFor(id) { const value = Number(targets[id]); return Number.isInteger(value) && value >= 20 && value <= 360 ? value : 60; }
function saveTarget(id, value) { if (id) { targets[id] = value; store.write('skytune-fps-targets', targets); } }
el('bottleneck-target').addEventListener('change', event => {
  if (event.target.checkValidity()) saveTarget(gameDesk.selected, Number(event.target.value));
});
el('perf-target').onchange = event => {
  const game = v4Game();
  if (!game || !event.target.reportValidity()) return;
  saveTarget(game.id, Number(event.target.value)); perform(showPerformance);
};

// Performance: game picker, target, verdict and history.
const SVG = 'http://www.w3.org/2000/svg';
function svgNode(tag, attributes, text = '') {
  const node = document.createElementNS(SVG, tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  if (text) node.textContent = text;
  return node;
}
function drawHistory() {
  const box = el('perf-history'), game = v4Game();
  const tests = comparableHistory(v4Desk.tests);
  el('perf-history-panel').hidden = tests.length < 2;
  if (!game || tests.length < 2) { box.replaceChildren(); return; }
  const scene = tests[0].scene?.trim();
  el('perf-history-note').textContent = scene ? `${tests.length} tests of “${scene}”, oldest to newest.` : `${tests.length} tests with no scene name, oldest to newest. Name the scene to keep unlike tests apart.`;
  const target = targetFor(game.id), width = Math.max(300, box.clientWidth), height = 220;
  const left = 38, right = width - 78, top = 14, bottom = height - 26;
  const values = tests.flatMap(test => [test.metrics.present_fps, test.metrics.low_1_fps]).concat(target);
  const step = Math.max(...values) > 160 ? 50 : Math.max(...values) > 70 ? 20 : 10;
  const max = Math.ceil(Math.max(...values) * 1.05 / step) * step;
  const x = index => left + index / (tests.length - 1) * (right - left), y = value => bottom - value / max * (bottom - top);
  const svg = svgNode('svg', {viewBox: `0 0 ${width} ${height}`, width, height, role: 'img',
    'aria-label': `Average and 1% low FPS over ${tests.length} tests. Latest: ${tests.at(-1).metrics.present_fps} average, ${tests.at(-1).metrics.low_1_fps} 1% low. Target ${target}. The same values are listed under Recent tests.`});
  for (let value = 0; value <= max; value += step) svg.append(
    svgNode('line', {x1: left, x2: right, y1: y(value), y2: y(value), class: 'history-grid'}),
    svgNode('text', {x: left - 8, y: y(value) + 4, 'text-anchor': 'end'}, String(value)));
  svg.append(svgNode('line', {x1: left, x2: right, y1: y(target), y2: y(target), class: 'history-target'}));
  const day = test => new Date(test.created).toLocaleDateString(undefined, {day: 'numeric', month: 'short'});
  svg.append(svgNode('text', {x: left, y: height - 6}, day(tests[0])), svgNode('text', {x: right, y: height - 6, 'text-anchor': 'end'}, day(tests.at(-1))));
  const ends = [];
  for (const [key, label, name] of [['present_fps', 'Average', 'average'], ['low_1_fps', '1% low', 'low']]) {
    svg.append(svgNode('polyline', {points: tests.map((test, index) => `${x(index)},${y(test.metrics[key])}`).join(' '), class: 'history-line ' + name}));
    tests.forEach((test, index) => svg.append(svgNode('circle', {cx: x(index), cy: y(test.metrics[key]), r: 4.5, class: 'history-dot ' + name})));
    ends.push([label, y(tests.at(-1).metrics[key])]);
  }
  ends.push(['Target', y(target)]);
  ends.sort((a, b) => a[1] - b[1]);
  ends.forEach((end, index) => { if (index) end[1] = Math.max(end[1], ends[index - 1][1] + 15); });
  const spill = Math.max(0, ends.at(-1)[1] - bottom);
  for (const [label, position] of ends) svg.append(svgNode('text', {x: right + 12, y: position - spill + 4, class: 'history-label'}, label));
  const guide = svgNode('line', {y1: top, y2: bottom, x1: -10, x2: -10, class: 'history-guide'}); svg.append(guide);
  const tip = gameNode('div', '', 'history-tip'); tip.hidden = true;
  svg.onpointermove = event => {
    const index = Math.max(0, Math.min(tests.length - 1, Math.round((event.offsetX - left) / (right - left) * (tests.length - 1)))), test = tests[index];
    guide.setAttribute('x1', x(index)); guide.setAttribute('x2', x(index));
    tip.replaceChildren(gameNode('strong', test.name), gameNode('span', `${test.metrics.present_fps} FPS average`), gameNode('span', `${test.metrics.low_1_fps} FPS 1% low`), gameNode('small', new Date(test.created).toLocaleString()));
    tip.hidden = false; tip.style.left = Math.min(Math.max(0, x(index) + 12), width - tip.offsetWidth) + 'px';
  };
  svg.onpointerleave = () => { tip.hidden = true; guide.setAttribute('x1', -10); guide.setAttribute('x2', -10); };
  box.replaceChildren(svg, tip);
}
let historyFrame = 0;
new ResizeObserver(() => { cancelAnimationFrame(historyFrame); historyFrame = requestAnimationFrame(() => { if (state.page === 'performance') drawHistory(); }); }).observe(el('performance'));

const baseShowPerformance = showPerformance;
showPerformance = async () => {
  await baseShowPerformance();
  const game = v4Game(), latest = game && v4Desk.tests[0];
  el('perf-game').replaceChildren(...gameDesk.items.map(row => new Option(row.name, row.id)));
  if (!game) { v4Desk.tests = []; el('perf-target-status').textContent = ''; el('perf-verdict').replaceChildren(); drawHistory(); return; }
  el('perf-game').value = game.id;
  el('perf-game-note').textContent = `${game.store || (game.steam_id ? 'Steam' : 'Windows')} · ${game.process}`; el('perf-game-note').title = game.exe;
  const target = targetFor(game.id); el('perf-target').value = target;
  const met = latest && latest.metrics.present_fps >= target, lowMet = latest && latest.metrics.low_1_fps >= target;
  el('perf-target-status').textContent = !latest ? `Record a baseline to see how close you are to ${target} FPS.`
    : lowMet ? `✓ You reach ${target} FPS, even in the slowest moments.`
    : met ? `✓ Your average reaches ${target} FPS. The slowest moments drop to ${latest.metrics.low_1_fps}.`
    : `Your average is ${(target - latest.metrics.present_fps).toFixed(1)} FPS short of ${target}.`;
  const card = v4Desk.tests.length > 1 ? verdictCard(previousTest(v4Desk.tests), latest) : null;
  el('perf-verdict').replaceChildren(...(card ? [card] : []));
  drawHistory();
};
el('perf-game').onchange = () => { gameDesk.selected = el('perf-game').value; resetGameDriver(); perform(showPerformance); };
el('wizard-game').onchange = () => { gameDesk.selected = el('wizard-game').value; resetGameDriver(); perform(showWizard); };

// Prepare the next recording from the last one, so repeat tests stay comparable.
let suggestedName = '';
function prepareNextTest() {
  if (gameSampleHeld() || !currentGame()) return;
  const name = el('game-test-name'), scene = el('game-test-scene'), latest = gameDesk.tests[0];
  if (!name.value.trim() || name.value === suggestedName) name.value = suggestedName = suggestedTestName(gameDesk.tests);
  if (!scene.value.trim() && latest?.scene) scene.value = latest.scene;
  if (latest?.metrics?.duration && [...el('game-duration').options].some(option => Number(option.value) === latest.metrics.duration)) el('game-duration').value = String(latest.metrics.duration);
  el('game-test-settings').placeholder = latest?.settings ? `What changed since: ${latest.settings}` : 'Record the settings you are comparing';
  refreshControls();
}
const baseLoadTests = loadGameTests;
loadGameTests = async () => {
  if (gameDesk.selected) el('bottleneck-target').value = targetFor(gameDesk.selected);
  await baseLoadTests(); prepareNextTest();
};
el('game-record-save').onclick = () => perform(async () => {
  await api.saveGameBenchmark(gameDesk.selected, gameDesk.capture?.token, el('game-test-name').value, el('game-test-scene').value, el('game-test-settings').value);
  gameDesk.capture = null; el('game-test-name').value = ''; el('game-test-settings').value = '';
  await loadGameTests();
  const latest = gameDesk.tests[0], previous = previousTest(gameDesk.tests);
  if (!previous) { el('game-record-status').textContent = 'Baseline saved. Change one setting in the game, then record the same scene again.'; return; }
  el('game-record-status').textContent = 'Test saved. See the result under Compare your tests.';
  el('game-before').value = previous.id; el('game-after').value = latest.id;
  await compareGameTests(); el('game-comparison').scrollIntoView({block: 'center'});
});

// Overview: the first thing shown is what to do next, with real progress.
gamePanes.get('overview').prepend(overview);
const baseGameOverview = renderGameOverview;
renderGameOverview = () => {
  baseGameOverview();
  const count = gameDesk.tests.length, stage = Math.min(count, 2);
  el('game-overview-test').textContent = count ? 'Record the next test →' : 'Record a baseline →';
  [...overview.querySelectorAll('.game-workflow > div')].forEach((node, index) => {
    node.classList.toggle('done', index < stage); node.classList.toggle('current', index === stage);
    if (index === stage) node.setAttribute('aria-current', 'step'); else node.removeAttribute('aria-current');
  });
  overview.querySelector('.verdict')?.remove();
  const card = count > 1 ? verdictCard(previousTest(gameDesk.tests), gameDesk.tests[0]) : null;
  if (card) el('game-overview-metrics').after(card);
};

// Favourite from the game header.
function drawStar() {
  const game = currentGame(), button = el('game-star');
  button.setAttribute('aria-pressed', String(!!game?.favourite));
  button.textContent = game?.favourite ? '★ Favourite' : '☆ Favourite';
}
const baseGameDetail = renderGameDetail;
renderGameDetail = async reset => { await baseGameDetail(reset); drawStar(); };
el('game-star').onclick = () => perform(async () => {
  const game = currentGame();
  await api.updateGame(game.id, game.name, game.notes, !game.favourite);
  gameDesk.items = (await api.gameLibrary()).items;
  el('game-favourite').checked = currentGame().favourite; drawStar(); renderGameList();
});

// Short tones, because the game is on screen while SkyTune records.
let audio = null, lastPhase = '';
function recordingSounds() { return store.read('skytune-record-sounds', true) !== false; }
function tone(notes) {
  if (!recordingSounds()) return;
  try {
    audio ||= new AudioContext(); audio.resume();
    notes.forEach((frequency, index) => {
      const note = audio.createOscillator(), level = audio.createGain(), start = audio.currentTime + index * .17;
      note.frequency.value = frequency; level.gain.setValueAtTime(.0001, start);
      level.gain.exponentialRampToValueAtTime(.16, start + .02); level.gain.exponentialRampToValueAtTime(.0001, start + .15);
      note.connect(level).connect(audio.destination); note.start(start); note.stop(start + .16);
    });
  } catch { /* sound is optional */ }
}
function recordingCue(result) {
  const phase = result.state !== 'recording' ? result.state : result.elapsed < result.delay ? 'waiting' : 'recording';
  if (phase !== lastPhase) {
    if (phase === 'recording') tone([660]);
    else if (phase === 'ready' && ['waiting', 'recording'].includes(lastPhase)) tone([660, 880]);
  }
  lastPhase = phase;
}
const baseGameCapture = renderGameCapture;
renderGameCapture = result => { baseGameCapture(result); recordingCue(result); };
const baseCapture = showCapture;
showCapture = (next, note) => { baseCapture(next, note); recordingCue(next); };
el('record-sounds').checked = recordingSounds();
el('record-sounds').onchange = event => {
  store.write('skytune-record-sounds', event.target.checked);
  if (event.target.checked) tone([660, 880]);
  message(event.target.checked ? 'Recording sounds are on.' : 'Recording sounds are off.');
};

// Quick jump also finds games.
const baseQuickJump = renderQuickJump, pageItems = [...QUICK_JUMP_ITEMS];
renderQuickJump = (filter = '') => {
  const games = gameSampleHeld() ? [] : gameDesk.items.map(row => ({title: row.name, desc: 'Open this game in your library', run: () => {
    gameDesk.selected = row.id; resetGameDriver(); showPage('games');
    perform(async () => { await showGames(); await renderGameDetail(true); });
  }}));
  QUICK_JUMP_ITEMS.splice(0, QUICK_JUMP_ITEMS.length, ...pageItems, ...games);
  baseQuickJump(filter);
};
const baseOpenQuickJump = openQuickJump;
openQuickJump = () => {
  baseOpenQuickJump();
  if (!gameDesk.items.length) api.gameLibrary().then(result => { gameDesk.items = result.items; if (el('quick-jump').open) renderQuickJump(el('quick-jump-input').value); }).catch(() => {});
};
el('quick-jump-open').onclick = () => openQuickJump();
