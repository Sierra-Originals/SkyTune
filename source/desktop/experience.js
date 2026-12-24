'use strict';

// One game stays selected while its saved tests, notes and driver review change views.
const gamePanes = new Map();
const detailSections = Array.from(el('game-detail').children);
const paneTabs = gameNode('div', '', 'game-pane-tabs'); paneTabs.setAttribute('role', 'tablist'); paneTabs.setAttribute('aria-label', 'Game workspace');
const paneNames = {overview:'Overview', tests:'Tests & bottleneck', driver:'Driver settings', notes:'Notes', recovery:'Recovery'};
for (const [id, label] of Object.entries(paneNames)) {
  const button = gameNode('button', label); button.id = 'game-tab-' + id; button.type = 'button';
  button.setAttribute('role','tab'); button.setAttribute('aria-controls','game-pane-' + id);
  button.onclick = () => selectGamePane(id);
  button.onkeydown = event => {
    const ids = Object.keys(paneNames), current = ids.indexOf(id);
    const next = event.key === 'Home' ? 0 : event.key === 'End' ? ids.length - 1 :
      event.key === 'ArrowRight' ? (current + 1) % ids.length : event.key === 'ArrowLeft' ? (current + ids.length - 1) % ids.length : -1;
    if (next >= 0) {event.preventDefault(); selectGamePane(ids[next]);}
  };
  paneTabs.append(button);
  const pane = gameNode('div', '', 'game-pane'); pane.id = 'game-pane-' + id;
  pane.setAttribute('role','tabpanel'); pane.setAttribute('aria-labelledby',button.id); pane.tabIndex = 0;
  gamePanes.set(id,pane); el('game-detail').append(pane);
}
detailSections[0].after(paneTabs);
const readinessSection = detailSections.find(section => section.classList.contains('game-readiness'));
const whatSection = detailSections.find(section => section.classList.contains('game-what'));
const driverSection = detailSections.find(section => section.querySelector('#game-driver-read'));
const testSections = detailSections.filter(section => section !== detailSections[0] && section !== readinessSection && section !== whatSection && section !== driverSection);
for (const section of testSections) gamePanes.get('tests').append(section);
if (readinessSection) gamePanes.get('overview').prepend(readinessSection);
if (whatSection) gamePanes.get('overview').append(whatSection);
if (driverSection) gamePanes.get('driver').append(driverSection);
const notesPanel = gameNode('section','','panel review');
const notes = detailSections[0].querySelector('.game-notes'); notes.open = true;
notesPanel.append(notes); gamePanes.get('notes').append(notesPanel);
const overview = gameNode('section','','panel game-overview');
overview.innerHTML = '<span class="eyebrow">YOUR NEXT SESSION</span><h3 id="game-overview-title">Start with a baseline.</h3><p id="game-overview-copy" class="flight-note"></p><div id="game-overview-metrics" class="game-metrics"></div><div class="button-row"><button id="game-overview-test" class="button primary">Prepare a test →</button><button id="game-overview-driver" class="button">Review driver settings</button></div><div class="game-workflow"><div><b>01 · Measure</b><p>Warm up a repeatable scene and save a baseline.</p></div><div><b>02 · Change</b><p>Use the timing evidence to choose one setting.</p></div><div><b>03 · Compare</b><p>Repeat the scene and check the saved results.</p></div></div>';
gamePanes.get('overview').append(overview);
const recovery = gameNode('section','','panel review game-recovery');
recovery.innerHTML = '<span class="eyebrow">A WAY BACK</span><h3>Recover one change at a time.</h3><p>SkyTune keeps your saved tests and notes in AppData. Driver recovery records belong to this game’s NVIDIA application profile.</p><button id="game-recovery-driver" class="button">Review previous driver settings →</button><h4>After a driver or simulator update</h4><p>Cache cleanup is a separate tool. Shared graphics caches affect other games too, and shaders may stutter while rebuilding. Scan and review the file list before choosing a cache.</p><button id="game-recovery-cache" class="button">Review shared cache tools →</button><h4>MSFS graphics backups</h4><p>Choose the matching simulator in MSFS tools before reviewing a graphics backup or Undo. Other games keep their settings in their own graphics menus.</p><button id="game-recovery-msfs" class="text-button">Choose an MSFS installation →</button>';
gamePanes.get('recovery').append(recovery);
function selectGamePane(id, focus = true) {
  if (!gamePanes.has(id)) return;
  for (const [name,pane] of gamePanes) {
    pane.hidden = name !== id;
    const button = el('game-tab-' + name); button.setAttribute('aria-selected',String(name === id)); button.tabIndex = name === id ? 0 : -1;
  }
  if (focus) el('game-tab-' + id).focus();
}
function renderGameOverview() {
  const latest = gameDesk.tests[0];
  el('game-overview-title').textContent = latest ? 'Pick up where you left off.' : 'Start with a baseline.';
  el('game-overview-copy').textContent = latest ? `${gameDesk.tests.length} saved tests · latest: ${latest.name} · ${new Date(latest.created).toLocaleString()}` :
    'A repeatable recording gives you something useful to compare. SkyTune can prepare a test without changing this game’s settings.';
  el('game-overview-metrics').hidden = !latest;
  if (latest) gameMetrics(el('game-overview-metrics'),latest.metrics);
}
el('game-overview-test').onclick = () => {selectGamePane('tests',false); el('game-test-name').focus();};
el('game-overview-driver').onclick = () => selectGamePane('driver');
el('game-recovery-driver').onclick = () => {selectGamePane('driver'); perform(readGameDriver);};
el('game-recovery-cache').onclick = () => navigate('cleaner');
el('game-recovery-msfs').onclick = () => navigate('library');
selectGamePane('overview',false);

// First-run tour is distinct from simulator tuning preferences and can be replayed.
const tour = document.createElement('dialog'); tour.id = 'product-tour'; tour.setAttribute('aria-labelledby','tour-title');
tour.innerHTML = '<div class="tour-brand"><img src="app.png" alt="SkyTune S/T logo" width="44" height="44"><div><strong class="wordmark"><span class="wm-sky">Sky</span><span class="wm-tune">Tune</span></strong><span>Sierra Originals</span></div><button id="tour-close" class="text-button" aria-label="Close tour">✕</button></div><p id="tour-count" class="eyebrow"></p><h2 id="tour-title" tabindex="-1"></h2><p id="tour-copy"></p><ol id="tour-points"></ol><div class="tour-progress" id="tour-progress" aria-label="Tour progress"></div><p id="tour-error" class="welcome-error" role="alert" hidden></p><footer class="panel-footer"><button id="tour-skip" class="text-button">Skip tour</button><div class="button-row"><button id="tour-back" class="button">Back</button><button id="tour-next" class="button primary">Next →</button></div></footer>';
document.body.append(tour);
const tourSteps = [
  {title:'Your games, one performance desk.', page:'games', copy:'Add a Windows game or find installed Steam, Epic and GOG titles. Start with the actual gameplay executable.', points:['Your game’s tests, notes and driver recovery stay together.','MSFS is optional. Its dedicated tools remain in the sidebar.']},
  {title:'Measure before you change.', page:'games', pane:'tests', copy:'Use Tests & bottleneck to record a warmed-up scene with SkyTune Capture, then name and save it.', points:['Keep the scene, route and conditions the same.','Bottleneck Finder explains the timings it has; older captures may need a fresh recording.']},
  {title:'Make one deliberate change.', page:'games', pane:'driver', copy:'Review supported NVIDIA application settings before saving. Use the game’s graphics menu for its own quality settings.', points:['Changes need a supported NVIDIA driver and game profile.','Close the game before applying driver settings. Recovery lets you review previous values.']},
  {title:'Review a cleanup before selecting it.', page:'cleaner', copy:'Cache scans show locations, file counts and the largest files. Open a row to see what a cleanup would affect.', points:['Shared shader caches affect other games too.','Clearing caches can cause rebuilding or downloads; it does not guarantee more FPS.']},
  {title:'Keep a clear way forward.', page:'settings', copy:'Check for updates when you choose. Review the official release, close SkyTune and run Setup to upgrade or repair.', points:['A failed check keeps the last successful result clearly dated.','Replay this tour here whenever you need it. Your data stays in AppData.']},
];
let tourIndex = 0, tourOffered = false, tourReturn = null;
async function drawTour() {
  const step = tourSteps[tourIndex];
  showPage(step.page); await refreshPageData();
  if (step.pane && currentGame()) selectGamePane(step.pane,false);
  el('tour-title').textContent = step.title; el('tour-copy').textContent = step.copy;
  el('tour-count').textContent = `QUICK TOUR / ${tourIndex + 1} OF ${tourSteps.length}`;
  el('tour-points').replaceChildren(...step.points.map(text => gameNode('li',text)));
  el('tour-progress').replaceChildren(...tourSteps.map((item,index) => {const dot = gameNode('span',''); if(index === tourIndex) dot.setAttribute('aria-current','step'); return dot;}));
  el('tour-back').disabled = tourIndex === 0; el('tour-next').textContent = tourIndex === tourSteps.length - 1 ? 'Open my games →' : 'Next →';
  el('tour-title').focus();
}
async function openProductTour() {
  if (gameSampleHeld() || capture?.state === 'recording') {message('Finish or discard the current recording before opening the tour.'); return;}
  tourReturn = document.activeElement; tourIndex = 0; el('tour-error').hidden = true;
  tour.showModal(); await drawTour();
}
async function finishProductTour() {
  state.setup = await api.finishTour(); tour.close(); el('games-tour-banner').hidden = true;
  el('welcome-banner').hidden = true; showPage('games'); await refreshPageData();
  if (tourReturn?.isConnected && tourReturn.tabIndex >= 0 && !tourReturn.disabled && !tourReturn.closest('[hidden]')) tourReturn.focus(); else el('games-add').focus();
}
async function tourAction(task) {
  const buttons = [...tour.querySelectorAll('button')]; buttons.forEach(button=>button.disabled=true);
  try {await task();} catch(error) {el('tour-error').textContent = 'Could not save tour progress. Close this message and try again. ' + String(error.message).replace(/^Error invoking remote method '[^']+': (Error: )?/,''); el('tour-error').hidden=false;}
  finally {buttons.forEach(button=>button.disabled=false); el('tour-back').disabled = tourIndex === 0;}
}
el('tour-next').onclick = () => tourAction(async () => {if(tourIndex === tourSteps.length - 1) await finishProductTour(); else {tourIndex++; await drawTour();}});
el('tour-back').onclick = () => tourAction(async () => {tourIndex = Math.max(0,tourIndex-1); await drawTour();});
el('tour-close').onclick = el('tour-skip').onclick = () => tourAction(finishProductTour);
tour.oncancel = event => {event.preventDefault(); tourAction(finishProductTour);};
const tourBanner = gameNode('section','','panel games-tour-banner'); tourBanner.id='games-tour-banner'; tourBanner.hidden=true;
tourBanner.innerHTML = '<div><span class="eyebrow">START HERE</span><h2>Get to know your performance desk.</h2><p>A short tour of games, recordings, cleanup and recovery.</p></div><button id="games-tour-open" class="button">Take the quick tour →</button>';
el('games').querySelector('.game-intro').after(tourBanner);
const replay = gameNode('button','Replay app tour','button'); replay.id='settings-product-tour'; replay.onclick=()=>perform(openProductTour);
el('settings-welcome').parentElement.append(replay); el('games-tour-open').onclick=()=>perform(openProductTour);
function maybeOfferTour(setup) {
  tourBanner.hidden = !!setup?.tour_completed;
  if (!tourOffered && setup && !setup.tour_completed && !setup.returning && !setup.completed) {tourOffered=true; openProductTour().catch(error=>message(error.message,true));}
}

// The checker has a genuine indeterminate network phase, never a simulated percentage.
const updateExtras = gameNode('div','','update-experience');
updateExtras.innerHTML = '<div id="app-update-progress" hidden><progress aria-label="Checking the published release"></progress><p id="app-update-elapsed" class="flight-note" role="status"></p></div><p id="app-update-last-good" class="flight-note" hidden></p><section id="app-update-recovery" class="update-recovery" hidden><h3>Keep using SkyTune while you check.</h3><ol><li>Check your connection and try again. A failed check does not change the installed app.</li><li>Open an official release page if the checker is unavailable.</li><li>For an upgrade or repair, close SkyTune and run SkyTuneSetup.exe for your current installation. Your data remains in AppData.</li></ol></section><div class="button-row"><button id="app-update-retry" class="button" data-task hidden>Retry check</button><button id="app-update-github" class="text-button" data-task>GitHub releases ↗</button><button id="app-update-help" class="text-button" data-task>Setup & recovery help</button></div>';
el('app-update-panel')?.append(updateExtras);
if (!updateExtras.isConnected) el('app-update-title').closest('section').append(updateExtras);
const baseRenderUpdate = renderAppUpdate;
renderAppUpdate = result => {
  baseRenderUpdate(result);
  const failed = result.status === 'unavailable';
  el('app-update-retry').hidden = !failed; el('app-update-recovery').hidden = !failed;
  const last = result.last_success;
  el('app-update-last-good').hidden = !failed || !last?.version;
  el('app-update-last-good').textContent = last?.version ? `Last successful check: v${last.version}${last.checked_at ? ' · ' + new Date(last.checked_at).toLocaleString() : ''}. This is historical, not a current update check.` : '';
};
checkAppUpdate = async () => {
  el('app-update-progress').hidden = false; el('app-update-state').textContent = 'Checking…';
  el('app-update-message').textContent = 'Contacting Flightsim.to and verifying the SkyTune listing and version…';
  el('app-update-retry').hidden = true; el('app-update-recovery').hidden = true;
  const start = Date.now();
  const elapsed = () => {el('app-update-elapsed').textContent = `Waiting for the release service · ${Math.floor((Date.now()-start)/1000)}s elapsed. The network request has a 10s timeout.`;};
  elapsed(); const timer = setInterval(elapsed,1000);
  try {renderAppUpdate(await api.checkAppUpdates());}
  catch(error) {renderAppUpdate({status:'unavailable',installed_version:el('engine-state').textContent.replace(/^.*v/,''),message:'The update check could not finish. Retry or open an official release page.'}); throw error;}
  finally {clearInterval(timer); el('app-update-progress').hidden = true;}
};
el('app-update-retry').onclick=()=>perform(checkAppUpdate,'Checking for app updates…');
el('app-update-github').onclick=()=>perform(()=>api.openAppGithub());
el('app-update-help').onclick=()=>navigate('tools');
