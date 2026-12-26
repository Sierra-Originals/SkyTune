'use strict';

// Game Tuning Profiles: one reviewed driver + in-game choice set per game.
// Separate from MSFS Graphics Profiles, which stay in renderer.js.
const gameProfileDesk = {catalog: null, games: [], selected: '', review: null, values: {}, ingame: {}};

function gpNode(tag, text, className = '') {
  const node = document.createElement(tag); node.textContent = text; node.className = className; return node;
}

async function gpLoad() {
  gameProfileDesk.catalog = await api.gameProfiles();
  const library = await api.gameLibrary();
  gameProfileDesk.games = library.items;
  const ids = gameProfileDesk.games.map(row => row.id);
  if (!ids.includes(gameProfileDesk.selected)) gameProfileDesk.selected = ids[0] || '';
  el('gp-game').replaceChildren(...gameProfileDesk.games.map(row => new Option(row.name, row.id)));
  el('gp-game').value = gameProfileDesk.selected;
  el('gp-game-empty').hidden = !!gameProfileDesk.games.length;
  gpRenderPresets();
  gpRenderControls();
  gpRenderSaved();
  el('gp-status').textContent = gameProfileDesk.games.length
    ? 'Choose a preset or a saved profile, then review the changes before saving.'
    : 'Add a game in Game Library first.';
}

function gpRenderPresets() {
  const presets = gameProfileDesk.catalog?.presets || [];
  el('gp-presets').replaceChildren(...presets.map(preset => {
    const card = gpNode('article', '', 'preset-card');
    card.append(gpNode('h3', preset.name), gpNode('p', preset.summary, 'flight-note'),
      gpNode('p', preset.settings.join(' · '), 'preset-settings'));
    const button = gpNode('button', 'Review this preset', 'button compact');
    button.dataset.task = '';
    button.disabled = !gameProfileDesk.selected;
    button.onclick = () => gpReview({preset: preset.id});
    card.append(button);
    return card;
  }));
}

function gpRenderControls() {
  const controls = gameProfileDesk.catalog?.controls || [];
  el('gp-controls').replaceChildren(...controls.map(control => {
    const wrap = document.createElement('label');
    wrap.append(gpNode('span', control.label));
    const select = document.createElement('select');
    select.dataset.control = control.id;
    select.onchange = () => { gameProfileDesk.values[control.id] = select.value; };
    select.replaceChildren(...control.choices.map(choice => new Option(choice.label, choice.id)));
    wrap.append(select);
    if (control.help) wrap.append(gpNode('small', control.help, 'flight-note'));
    return wrap;
  }));
  const fields = gameProfileDesk.catalog?.ingame || [];
  el('gp-ingame').replaceChildren(...fields.map(field => {
    const label = document.createElement('label');
    label.append(document.createTextNode(field.label));
    const input = document.createElement('input');
    input.dataset.ingame = field.id;
    input.placeholder = field.hint;
    input.maxLength = 120;
    input.oninput = () => { gameProfileDesk.ingame[field.id] = input.value; };
    label.append(input);
    return label;
  }));
}

function gpRenderSaved() {
  const saved = gameProfileDesk.catalog?.saved || [];
  el('gp-saved-empty').hidden = !!saved.length;
  el('gp-saved').replaceChildren(...saved.map(profile => {
    const row = gpNode('article', '', 'profile-row');
    const text = document.createElement('div');
    text.append(gpNode('h3', profile.name), gpNode('p', `${profile.game} · ${Object.keys(profile.driver).length} driver settings`, 'flight-note'));
    if (profile.note) text.append(gpNode('p', profile.note, 'flight-note'));
    const actions = gpNode('div', '', 'button-row');
    const review = gpNode('button', 'Review on this game', 'button compact');
    review.dataset.task = '';
    review.disabled = !gameProfileDesk.selected;
    review.onclick = () => gpReview({profileId: profile.id});
    const share = gpNode('button', 'Copy share code', 'text-button');
    share.dataset.task = '';
    share.onclick = () => perform(async () => {
      const code = gpShareCode(profile);
      try {
        await navigator.clipboard.writeText(code);
        el('gp-share-status').textContent = `Share code for “${profile.name}” copied to the clipboard.`;
        message('Share code copied. Paste it to a friend.');
      } catch {
        el('gp-share-code').value = code;
        el('gp-share-status').textContent = `Share code for “${profile.name}” is in the box above. Copy it from there.`;
      }
    });
    const remove = gpNode('button', 'Delete', 'text-button');
    remove.dataset.task = '';
    remove.onclick = () => perform(async () => {
      await api.deleteGameProfile(profile.id);
      await gpLoad();
      message('Game profile deleted.');
    });
    actions.append(review, share, remove);
    row.append(text, actions);
    return row;
  }));
}

async function gpReview(options) {
  if (!gameProfileDesk.selected) { message('Add a game in Game Library first.'); return; }
  await perform(async () => {
    el('gp-review').hidden = true;
    const result = await api.reviewGameProfile(gameProfileDesk.selected, options);
    gameProfileDesk.review = result;
    el('gp-review').hidden = false;
    el('gp-review-status').textContent = `${result.profile.name} · ${result.changes.length} change${result.changes.length === 1 ? '' : 's'} in ${result.exe}`;
    el('gp-changes').replaceChildren(...result.changes.map(row => {
      const tr = document.createElement('tr');
      for (const key of ['label', 'before', 'after']) tr.append(gpNode('td', row[key]));
      return tr;
    }));
    el('gp-review-table').hidden = !result.changes.length;
    el('gp-review-none').hidden = !!result.changes.length;
    el('gp-review-none').textContent = (result.skipped || []).length
      ? 'No supported changes to save. Skipped settings are not available in this driver.'
      : 'This game already matches the profile. Nothing would change.';
    const skipped = result.skipped || [];
    el('gp-review-skipped').hidden = !skipped.length;
    el('gp-review-skipped').textContent = skipped.length ? 'Not available in this driver, so skipped: ' + skipped.join(' · ') + '.' : '';
    el('gp-apply').disabled = !result.changes.length;
    const advice = result.advice || [];
    el('gp-review-advice').hidden = !advice.length;
    el('gp-review-advice').replaceChildren(...advice.map(line => gpNode('li', line)));
    const ingame = Object.entries(result.ingame || {});
    el('gp-review-ingame').hidden = !ingame.length;
    el('gp-review-ingame').textContent = ingame.length
      ? 'In-game settings recorded with this profile: ' + ingame.map(([key, value]) => `${key}: ${value}`).join(' · ') + '. Set these in the game’s own menu.'
      : '';
    el('gp-review').scrollIntoView({block: 'nearest'});
  }, 'Reading this game’s driver profile…');
}

el('gp-refresh').onclick = () => perform(gpLoad);
el('gp-game').onchange = () => {
  gameProfileDesk.selected = el('gp-game').value;
  gameProfileDesk.review = null;
  el('gp-review').hidden = true;
  gpRenderPresets(); gpRenderSaved();
};
el('gp-preview-custom').onclick = () => gpReview({values: {...gameProfileDesk.values}});
el('gp-save-custom').onclick = () => perform(async () => {
  if (!gameProfileDesk.selected) { message('Add a game in Game Library first.'); return; }
  const game = gameProfileDesk.games.find(row => row.id === gameProfileDesk.selected);
  const saved = await api.saveGameProfile({
    name: el('gp-name').value, game: game?.name || '', note: '',
    driver: {...gameProfileDesk.values}, ingame: {...gameProfileDesk.ingame},
  });
  await gpLoad();
  message(`Saved “${saved.name}”.`);
}, 'Saving the game profile…');
el('gp-apply').onclick = () => perform(async () => {
  if (!gameProfileDesk.review) return;
  const result = await api.applyGameProfile(gameProfileDesk.review.token);
  if (result.cancelled) return;
  el('gp-review').hidden = true;
  message(`${result.changed} driver setting${result.changed === 1 ? '' : 's'} saved for this game.`);
}, 'Saving driver settings…');

function gpShareCode(profile) {
  const payload = { v: 1, name: profile.name, game: profile.game, note: profile.note || '', driver: profile.driver || {}, ingame: profile.ingame || {} };
  return 'SKYTUNE1:' + btoa(unescape(encodeURIComponent(JSON.stringify(payload))));
}
function gpDecodeShareCode(raw) {
  const code = raw.startsWith('SKYTUNE1:') ? raw.slice(9) : raw;
  return JSON.parse(decodeURIComponent(escape(atob(code))));
}
el('gp-import-code').onclick = () => perform(async () => {
  const raw = el('gp-share-code').value.trim();
  if (!raw) throw new Error('Paste a SkyTune share code first.');
  let data;
  try { data = gpDecodeShareCode(raw); } catch { throw new Error('That share code is not valid. Copy the whole code and try again.'); }
  if (!data || data.v !== 1 || !data.name || !data.game) throw new Error('That share code is missing a profile name or game.');
  const saved = await api.saveGameProfile({
    name: String(data.name).slice(0, 80), game: String(data.game).slice(0, 80), note: String(data.note || '').slice(0, 400),
    driver: data.driver && typeof data.driver === 'object' ? data.driver : {},
    ingame: data.ingame && typeof data.ingame === 'object' ? data.ingame : {},
  });
  el('gp-share-code').value = '';
  el('gp-share-status').textContent = `Imported “${saved.name}” from a share code.`;
  await gpLoad();
  message(`Imported “${saved.name}” from a share code.`);
}, 'Importing the shared profile…');

function gpShow() {
  return gpLoad();
}
