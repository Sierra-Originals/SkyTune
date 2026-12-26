'use strict';

// SkyTune v4: Performance Dashboard, Guided Tuning Wizard, trailer and polish.
const v4Desk = {tests: [], workflow: null, bottleneck: null};

function v4Game() {
  return gameDesk.items.find(row => row.id === gameDesk.selected) || gameDesk.items[0] || null;
}

async function v4LoadLibrary() {
  const library = await api.gameLibrary();
  gameDesk.items = library.items;
  if (!gameDesk.items.some(row => row.id === gameDesk.selected)) gameDesk.selected = gameDesk.items[0]?.id || '';
  return v4Game();
}

function v4ReadinessList(listId, pillId) {
  const list = el(listId);
  if (!list) return;
  const pill = el(pillId);
  const game = v4Game();
  if (!game) {
    list.replaceChildren(gameNode('li', 'Add a game in Game Library first.', 'empty'));
    if (pill) pill.hidden = true;
    return;
  }
  const readiness = gameDesk.readinessByGame[game.id];
  if (!readiness) {
    list.replaceChildren(gameNode('li', 'Check this game to see what is ready.', 'empty'));
    if (pill) { pill.hidden = false; pill.textContent = 'NOT CHECKED'; }
    return;
  }
  if (pill) { pill.hidden = false; pill.textContent = readiness.label.toUpperCase(); }
  list.replaceChildren(...readiness.checks.map(check => {
    const item = gameNode('li', '', 'game-readiness-row ' + check.state);
    item.append(gameNode('span', '', 'status-dot'), gameNode('strong', check.label), gameNode('span', check.detail));
    return item;
  }));
}
function renderPerformanceReadiness() { v4ReadinessList('perf-readiness', 'perf-readiness-pill'); }
function renderWizardReadiness() { v4ReadinessList('wizard-readiness', 'wizard-readiness-pill'); }

function openGameTests(intent = 'baseline') {
  if (state.busy) return;
  perform(async () => {
    if (state.page !== 'games') showPage('games');
    await showGames();
    selectGamePane('tests', false);
    if (intent === 'compare') {
      if (gameDesk.tests.length >= 2) {
        el('game-before').value = gameDesk.tests[1].id;
        el('game-after').value = gameDesk.tests[0].id;
        await compareGameTests();
        el('game-comparison').scrollIntoView({block: 'nearest'});
      } else message('Save two tests for this game to compare them.');
      return;
    }
    el('game-test-name').value = '';
    el('game-test-name').placeholder = intent === 'after' ? 'e.g. After — DLSS Quality' : 'e.g. Baseline — High preset';
    el('game-record-status').textContent = intent === 'after'
      ? 'Record the same scene after one change. Keep the scene, route and conditions the same.'
      : 'Record a repeatable baseline scene. Keep the game in focus.';
    el('game-test-name').focus();
    el('game-test-name').scrollIntoView({block: 'center', behavior: 'smooth'});
  });
}

async function showPerformance() {
  const game = await v4LoadLibrary();
  const title = el('perf-game-title'), note = el('perf-game-note');
  if (!game) {
    title.textContent = 'Choose a game';
    note.textContent = 'Add a game in Game Library to start measuring.';
    el('perf-metrics').hidden = true;
    el('perf-metrics').replaceChildren();
    frameGraph('perf-graph', []);
    el('perf-tests').replaceChildren(gameNode('p', 'No games yet. Add a game in Game Library.', 'empty'));
    el('perf-tests-note').textContent = 'Saved recordings appear here.';
    el('perf-next-copy').textContent = 'Add a game first, then record a baseline.';
    el('perf-steps').replaceChildren();
    el('perf-next-action').textContent = 'Open Game Library →';
    el('perf-next-action').onclick = () => navigate('games');
    el('perf-status').textContent = '';
    el('perf-bottleneck-panel').hidden = true;
    renderPerformanceReadiness();
    return;
  }
  title.textContent = game.name;
  note.textContent = `${game.store || (game.steam_id ? 'Steam' : 'Windows')} · ${game.exe}`;
  const benchmarks = await api.gameBenchmarks(game.id);
  v4Desk.tests = benchmarks.items;
  const first = v4Desk.tests[1]?.id || null, second = v4Desk.tests[0]?.id || null;
  v4Desk.workflow = await api.gameWorkflow(game.id, first, second).catch(() => null);
  const latest = v4Desk.tests[0];
  const metrics = el('perf-metrics');
  if (latest) {
    metrics.hidden = false;
    gameMetrics(metrics, latest.metrics);
    recordedGraph('perf-graph', latest.metrics);
  } else {
    metrics.hidden = true;
    metrics.replaceChildren();
    frameGraph('perf-graph', []);
  }
  el('perf-status').textContent = latest
    ? `Latest test: ${latest.name} · ${new Date(latest.created).toLocaleString()}${latest.scene ? ' · ' + latest.scene : ''}`
    : 'No saved test yet. Record a baseline of a repeatable scene.';
  el('perf-tests-note').textContent = v4Desk.tests.length
    ? `${v4Desk.tests.length} saved test${v4Desk.tests.length === 1 ? '' : 's'} · latest first`
    : 'No saved tests yet.';
  el('perf-tests').replaceChildren(...v4Desk.tests.slice(0, 6).map((test, index) => {
    const card = gameNode('article', '', 'perf-test-card');
    const head = gameNode('div', '', 'perf-test-head');
    head.append(gameNode('strong', test.name), gameNode('small', new Date(test.created).toLocaleString()));
    const row = gameNode('div', '', 'perf-test-metrics');
    row.append(gameNode('span', `${test.metrics.present_fps} FPS`), gameNode('span', `${test.metrics.low_1_fps} 1% low`), gameNode('span', `${test.metrics.p99_ms} ms p99`));
    card.append(head, row);
    if (test.scene) card.append(gameNode('p', test.scene, 'flight-note'));
    if (index === 0 && v4Desk.tests[1]) {
      const delta = Number(test.metrics.present_fps) - Number(v4Desk.tests[1].metrics.present_fps);
      card.append(gameNode('p', `${delta >= 0 ? '+' : ''}${delta.toFixed(1)} FPS vs previous test`, 'perf-delta' + (delta >= 0 ? ' up' : ' down')));
    }
    return card;
  }));
  if (!v4Desk.tests.length) el('perf-tests').append(gameNode('p', 'Record a baseline in Game Library to see it here.', 'empty'));
  const workflow = v4Desk.workflow;
  if (workflow) {
    el('perf-steps').replaceChildren(...workflow.steps.map(step => gameNode('li', step.name, step.current ? 'current' : step.done ? 'done' : '')));
    el('perf-next-copy').textContent = workflow.next;
    el('perf-next-action').textContent = workflow.index === 0 ? 'Record a baseline →' : workflow.index === 1 ? 'Record the after test →' : 'Compare and confirm →';
    el('perf-next-action').onclick = () => {
      if (workflow.index === 0) openGameTests('baseline');
      else if (workflow.index === 1) openGameTests('after');
      else navigate('wizard');
    };
  } else {
    el('perf-steps').replaceChildren();
    el('perf-next-copy').textContent = 'Record a baseline to start the measure, change and compare loop.';
    el('perf-next-action').textContent = 'Record a baseline →';
    el('perf-next-action').onclick = () => openGameTests('baseline');
  }
  const panel = el('perf-bottleneck-panel');
  if (latest) {
    try {
      const result = await api.findGameBottleneck(game.id, latest.id, 60, 'unknown');
      v4Desk.bottleneck = result;
      panel.hidden = false;
      el('perf-bottleneck-copy').textContent = `${result.title} · ${result.explanation}`;
      el('perf-bottleneck-metrics').replaceChildren(...[
        ['CPU busy', result.timing?.cpu_busy_ms, 'ms · median'], ['GPU busy', result.timing?.gpu_busy_ms, 'ms · median'], ['Frame budget', result.budget_ms, 'ms · 60 FPS target'],
      ].map(([label, value, suffix]) => {
        const row = gameNode('div', '');
        row.append(gameNode('span', label), gameNode('strong', value == null ? 'Unavailable' : value.toFixed(2)), gameNode('small', suffix));
        return row;
      }));
      el('perf-bottleneck-steps').replaceChildren(...result.steps.slice(0, 3).map(note => gameNode('li', note)));
    } catch { panel.hidden = true; }
  } else panel.hidden = true;
  renderPerformanceReadiness();
}

function renderWizard() {
  const game = v4Game(), workflow = v4Desk.workflow;
  if (!game || !workflow) return;
  el('wizard-stage-pill').textContent = workflow.stage.toUpperCase();
  el('wizard-stage-note').textContent = `${v4Desk.tests.length} saved test${v4Desk.tests.length === 1 ? '' : 's'} for ${game.name}.`;
  el('wizard-steps').replaceChildren(...workflow.steps.map((step, index) => {
    const item = gameNode('li', '', 'wizard-step' + (step.current ? ' current' : step.done ? ' done' : ''));
    const copy = gameNode('div', '', 'wizard-step-copy');
    copy.append(gameNode('strong', step.name), gameNode('small', step.current ? 'You are here' : step.done ? 'Done' : 'Up next'));
    item.append(gameNode('span', String(index + 1).padStart(2, '0'), 'wizard-step-number'), copy);
    return item;
  }));
  el('wizard-next-title').textContent = workflow.stage;
  el('wizard-next-copy').textContent = workflow.next;
  const primary = el('wizard-primary');
  primary.textContent = workflow.index === 0 ? 'Record baseline' : workflow.index === 1 ? 'Record after test' : 'Compare latest tests';
  primary.onclick = () => {
    if (workflow.index === 0) openGameTests('baseline');
    else if (workflow.index === 1) openGameTests('after');
    else renderWizardComparison(true).then(() => el('wizard-compare-panel').scrollIntoView({block: 'nearest'}));
  };
  el('wizard-secondary').hidden = false;
  el('wizard-secondary').textContent = 'Open game tests';
  el('wizard-secondary').onclick = () => openGameTests('baseline');
  el('wizard-compare').hidden = v4Desk.tests.length < 2;
  el('wizard-compare').onclick = () => renderWizardComparison(true);
  el('wizard-tests-note').textContent = v4Desk.tests.length ? `${v4Desk.tests.length} saved test${v4Desk.tests.length === 1 ? '' : 's'} · latest first` : 'No saved tests yet.';
  el('wizard-tests').replaceChildren(...v4Desk.tests.slice(0, 4).map(test => {
    const row = gameNode('div', '', 'wizard-test');
    row.append(gameNode('strong', test.name), gameNode('small', `${test.metrics.present_fps} FPS · ${test.metrics.low_1_fps} 1% low · ${new Date(test.created).toLocaleString()}`));
    return row;
  }));
  if (!v4Desk.tests.length) el('wizard-tests').append(gameNode('p', 'Record a baseline to start your evidence.', 'empty'));
  const nameInput = el('wizard-profile-name');
  if (nameInput && !nameInput.value) nameInput.value = `${game.name} · Guided tune`;
}

async function renderWizardComparison(force = false) {
  const panel = el('wizard-compare-panel');
  const game = v4Game();
  if (!game || v4Desk.tests.length < 2) { panel.hidden = true; return; }
  if (!force && v4Desk.workflow?.index !== 3) { panel.hidden = true; return; }
  const first = v4Desk.tests[1], second = v4Desk.tests[0];
  try {
    const result = await api.compareGameBenchmarks(game.id, first.id, second.id);
    panel.hidden = false;
    el('wizard-compare-note').textContent = `${first.name} → ${second.name}`;
    const output = el('wizard-comparison');
    output.replaceChildren(gameNode('h3', result.first.name + ' → ' + result.second.name));
    for (const row of result.changes) {
      const line = gameNode('div', '', 'game-compare-row');
      line.append(gameNode('span', row.label), gameNode('strong', `${row.before} → ${row.after}`), gameNode('span', `${row.delta > 0 ? '+' : ''}${row.delta}`));
      output.append(line);
    }
    for (const warning of result.warnings) output.append(gameNode('p', warning, 'flight-note'));
  } catch { panel.hidden = true; }
}

async function showWizard() {
  const game = await v4LoadLibrary();
  const select = el('wizard-game');
  select.replaceChildren(...gameDesk.items.map(row => new Option(row.name, row.id)));
  if (game) select.value = game.id;
  if (!game) {
    el('wizard-status').textContent = 'Add a game in Game Library first.';
    el('wizard-steps').replaceChildren();
    el('wizard-stage-pill').textContent = '';
    el('wizard-stage-note').textContent = '';
    el('wizard-next-title').textContent = 'Start with a game.';
    el('wizard-next-copy').textContent = 'Add a game in Game Library, then return here to follow the measure, change and compare loop.';
    el('wizard-primary').textContent = 'Open Game Library';
    el('wizard-primary').onclick = () => navigate('games');
    el('wizard-secondary').hidden = true;
    el('wizard-compare').hidden = true;
    el('wizard-tests').replaceChildren(gameNode('p', 'No games yet.', 'empty'));
    el('wizard-tests-note').textContent = '';
    el('wizard-compare-panel').hidden = true;
    renderWizardReadiness();
    return;
  }
  el('wizard-status').textContent = `${game.name} · ${game.store || (game.steam_id ? 'Steam' : 'Windows')} · ${game.exe}`;
  const benchmarks = await api.gameBenchmarks(game.id);
  v4Desk.tests = benchmarks.items;
  const first = v4Desk.tests[1]?.id || null, second = v4Desk.tests[0]?.id || null;
  v4Desk.workflow = await api.gameWorkflow(game.id, first, second).catch(() => null);
  renderWizard();
  renderWizardReadiness();
  await renderWizardComparison();
}

function openTrailer() {
  const dialog = el('trailer-dialog');
  if (!dialog) return;
  const video = el('trailer-video');
  if (video) { try { video.currentTime = 0; } catch { /* metadata not loaded yet */ } }
  if (!dialog.open) dialog.showModal();
  if (video) video.play().catch(() => {});
}
function closeTrailer() {
  const dialog = el('trailer-dialog'), video = el('trailer-video');
  if (video) video.pause();
  if (dialog?.open) dialog.close();
}
function openWhatsNew() {
  const dialog = el('whats-new-dialog');
  if (dialog && !dialog.open) dialog.showModal();
}
function closeWhatsNew() {
  const dialog = el('whats-new-dialog');
  if (dialog?.open) dialog.close();
}

function applyDensity() {
  let compact = false;
  try { compact = localStorage.getItem('skytune-density') === 'compact'; } catch { /* keep comfortable */ }
  if (compact) document.documentElement.dataset.density = 'compact';
  else delete document.documentElement.dataset.density;
  const toggle = el('compact-mode');
  if (toggle) toggle.checked = compact;
}
function applyAccent() {
  let accent = '';
  try { accent = localStorage.getItem('skytune-accent') || ''; } catch { /* keep theme accent */ }
  if (accent && /^#[0-9a-f]{6}$/i.test(accent)) {
    document.documentElement.style.setProperty('--accent', accent);
    document.documentElement.style.setProperty('--action', accent);
  } else {
    document.documentElement.style.removeProperty('--accent');
    document.documentElement.style.removeProperty('--action');
  }
  const input = el('accent-color');
  if (input) input.value = accent || '#7de3cc';
}

el('performance-open-games').onclick = () => navigate('games');
el('performance-wizard').onclick = () => navigate('wizard');
el('perf-refresh').onclick = () => perform(showPerformance, 'Refreshing performance…');
el('perf-record-baseline').onclick = () => openGameTests('baseline');
el('perf-record-after').onclick = () => openGameTests('after');
el('perf-compare').onclick = () => openGameTests('compare');
el('perf-check').onclick = () => perform(async () => { await checkGameReadiness(); renderPerformanceReadiness(); }, 'Checking this game…');
el('perf-bottleneck-open').onclick = () => {
  if (state.busy) return;
  perform(async () => {
    if (state.page !== 'games') showPage('games');
    await showGames();
    selectGamePane('tests', false);
    el('bottleneck-title').scrollIntoView({block: 'start', behavior: 'smooth'});
  });
};

el('wizard-open-games').onclick = () => navigate('games');
el('wizard-open-profiles').onclick = () => navigate('gameprofiles');
el('wizard-refresh').onclick = () => perform(showWizard, 'Refreshing the wizard…');
el('wizard-check').onclick = () => perform(async () => { await checkGameReadiness(); renderWizardReadiness(); }, 'Checking this game…');
el('wizard-game').onchange = () => { gameDesk.selected = el('wizard-game').value; perform(showWizard); };
el('wizard-save-profile').onclick = () => perform(async () => {
  const game = v4Game();
  if (!game) throw new Error('Choose a game first.');
  const name = el('wizard-profile-name').value.trim() || `${game.name} · Guided tune`;
  const ingame = {};
  const preset = el('wizard-profile-preset').value.trim();
  if (preset) ingame.preset = preset;
  const notes = el('wizard-profile-notes').value.trim();
  if (notes) ingame.notes = notes;
  const driver = typeof gameProfileDesk !== 'undefined' && gameProfileDesk.values ? {...gameProfileDesk.values} : {};
  const saved = await api.saveGameProfile({
    name, game: game.name,
    note: `Saved from Guided Tuning Wizard after ${v4Desk.tests.length} saved test${v4Desk.tests.length === 1 ? '' : 's'}.`,
    driver, ingame,
  });
  message(`Saved “${saved.name}” as a game tuning profile.`);
  toast('Profile saved', `${saved.name} is ready in Game Tuning Profiles.`);
}, 'Saving the game tuning profile…');

el('trailer-close').onclick = closeTrailer;
el('trailer-dialog').addEventListener('close', () => el('trailer-video')?.pause());
el('trailer-youtube').onclick = () => perform(() => api.openCreatorChannel('youtube'));
el('home-trailer').onclick = openTrailer;
el('settings-trailer').onclick = openTrailer;
el('whats-new-close').onclick = closeWhatsNew;
el('whats-new-ok').onclick = () => { closeWhatsNew(); navigate('performance'); };
el('whats-new-trailer').onclick = () => { closeWhatsNew(); openTrailer(); };
el('settings-whats-new').onclick = openWhatsNew;

el('compact-mode').onchange = event => {
  try { localStorage.setItem('skytune-density', event.target.checked ? 'compact' : 'comfortable'); } catch { /* keep session */ }
  applyDensity();
  toast('Layout changed', event.target.checked ? 'Compact mode is on.' : 'Comfortable spacing is back.');
};
el('accent-color').oninput = event => {
  try { localStorage.setItem('skytune-accent', event.target.value); } catch { /* keep session */ }
  applyAccent();
};
el('accent-reset').onclick = () => {
  try { localStorage.removeItem('skytune-accent'); } catch { /* keep session */ }
  applyAccent();
  toast('Accent reset', 'SkyTune is using its theme accent again.');
};
el('auto-update-check').onchange = event => {
  try { localStorage.setItem('skytune-auto-update', event.target.checked ? 'on' : 'off'); } catch { /* keep session */ }
  toast('Update checks', event.target.checked ? 'SkyTune will check for updates on launch.' : 'SkyTune will only check when you ask.');
};

applyDensity();
applyAccent();

async function v4Init() {
  try {
    const status = await api.appUpdateStatus();
    const version = status.installed_version || '';
    const seen = localStorage.getItem('skytune-seen-version');
    if (version && seen !== version) {
      localStorage.setItem('skytune-seen-version', version);
      if (version.startsWith('4.')) openWhatsNew();
    }
    const auto = localStorage.getItem('skytune-auto-update') !== 'off';
    const toggle = el('auto-update-check');
    if (toggle) toggle.checked = auto;
    if (auto) {
      api.checkAppUpdates().then(result => {
        if (state.page === 'settings' && typeof renderAppUpdate === 'function') renderAppUpdate(result);
      }).catch(() => {});
    }
  } catch { /* keep the app usable offline */ }
}
setTimeout(() => { v4Init().catch(() => {}); }, 1200);
