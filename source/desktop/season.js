'use strict';

// Christmas look: artwork, drifting snow and fairy lights. It only changes how SkyTune looks.
const readSetting = (key, fallback) => { try { return localStorage.getItem(key) || fallback; } catch { return fallback; } };

// Every year from 1 December to 6 January.
function christmasSeason(now = new Date()) {
  return now.getMonth() === 11 || (now.getMonth() === 0 && now.getDate() <= 6);
}
function seasonGreeting(now = new Date()) {
  const month = now.getMonth(), day = now.getDate();
  if (month === 11 && day < 24) return day === 23 ? '1 day to Christmas Eve' : `${25 - day} days to Christmas`;
  if (month === 11 && day === 24) return 'It’s Christmas Eve';
  if (month === 11 && day > 25 && day < 31) return 'Happy holidays';
  if ((month === 11 && day === 31) || (month === 0 && day <= 6)) return 'Happy New Year';
  return 'Merry Christmas';
}
function seasonChoice() {
  const stored = readSetting('skytune-season', 'auto');
  return ['christmas', 'off'].includes(stored) ? stored : 'auto';
}
function seasonStatusText() {
  const on = document.documentElement.dataset.season === 'christmas';
  if (seasonChoice() !== 'auto') return `Christmas look is ${on ? 'on' : 'off'}.`;
  return on ? 'On for the season. It switches itself off after 6 January.' : 'It switches itself on from 1 December to 6 January.';
}

const snowfall = (() => {
  let canvas, context, flakes = [], sprites, timer = 0, last = 0, seconds = 0;
  const still = () => document.documentElement.dataset.motion === 'reduced' || matchMedia('(prefers-reduced-motion: reduce)').matches;

  function sprite(size, draw) {
    const picture = document.createElement('canvas');
    picture.width = picture.height = size;
    const pen = picture.getContext('2d');
    pen.translate(size / 2, size / 2);
    draw(pen, size / 2);
    return picture;
  }
  const softFlake = () => sprite(32, (pen, radius) => {
    const glow = pen.createRadialGradient(0, 0, 0, 0, 0, radius);
    glow.addColorStop(0, '#fff'); glow.addColorStop(.35, 'rgba(255,255,255,.85)'); glow.addColorStop(1, 'rgba(255,255,255,0)');
    pen.fillStyle = glow;
    pen.fillRect(-radius, -radius, radius * 2, radius * 2);
  });
  const crystal = () => sprite(64, (pen, radius) => {
    pen.strokeStyle = '#f2fafd'; pen.lineWidth = 2.6; pen.lineCap = 'round';
    for (let arm = 0; arm < 6; arm += 1) {
      pen.beginPath();
      pen.moveTo(0, 0); pen.lineTo(0, -radius * .86);
      for (const [from, reach] of [[.42, .24], [.66, .18]]) {
        pen.moveTo(-radius * reach, -radius * (from + reach * .8)); pen.lineTo(0, -radius * from);
        pen.lineTo(radius * reach, -radius * (from + reach * .8));
      }
      pen.stroke();
      pen.rotate(Math.PI / 3);
    }
  });
  function flake(anywhere) {
    const depth = Math.random() ** 1.6; // Most flakes are small and far away.
    return { depth, x: Math.random() * innerWidth, y: anywhere ? Math.random() * innerHeight : -24, fancy: depth > .62,
      phase: Math.random() * 7, spin: Math.random() - .5, size: depth > .62 ? 9 + depth * 11 : 2.5 + depth * 6 };
  }
  function resize() {
    if (!canvas) return;
    const scale = Math.min(devicePixelRatio || 1, 2);
    canvas.width = innerWidth * scale; canvas.height = innerHeight * scale;
    context.setTransform(scale, 0, 0, scale, 0, 0);
    flakes = Array.from({ length: Math.min(130, Math.round(innerWidth * innerHeight / 10500)) }, () => flake(true));
    draw();
  }
  function draw() {
    context.clearRect(0, 0, innerWidth, innerHeight);
    for (const item of flakes) {
      context.save();
      context.globalAlpha = .28 + item.depth * .5;
      context.translate(item.x + Math.sin(seconds * .7 + item.phase) * (4 + item.depth * 12), item.y);
      if (item.fancy) context.rotate(item.phase + seconds * item.spin * .5);
      context.drawImage(sprites[item.fancy ? 1 : 0], -item.size / 2, -item.size / 2, item.size, item.size);
      context.restore();
    }
  }
  function step(now) {
    timer = requestAnimationFrame(step);
    if (now - last < 32) return; // About 30 frames a second is plenty for snow.
    const passed = Math.min(.1, (now - last) / 1000), wind = 8 + Math.sin(seconds * .13) * 14;
    last = now; seconds += passed;
    for (const item of flakes) {
      item.y += (16 + item.depth * 46) * passed;
      item.x += wind * (.35 + item.depth) * passed;
      if (item.y > innerHeight + 24) Object.assign(item, flake(false));
      if (item.x > innerWidth + 30) item.x = -30; else if (item.x < -30) item.x = innerWidth + 30;
    }
    draw();
  }
  // The snow rests while another window, such as a game, is in front.
  function refresh() {
    cancelAnimationFrame(timer); timer = 0;
    document.documentElement.classList.toggle('season-resting', !document.hasFocus());
    if (canvas && !still() && !document.hidden && document.hasFocus()) { last = performance.now(); timer = requestAnimationFrame(step); }
  }
  addEventListener('resize', resize);
  addEventListener('focus', refresh);
  addEventListener('blur', refresh);
  document.addEventListener('visibilitychange', refresh);
  new MutationObserver(refresh).observe(document.documentElement, { attributeFilter: ['data-motion'] });
  return {
    set(on) {
      if (on && !canvas) {
        canvas = document.createElement('canvas');
        canvas.className = 'season-snow'; canvas.setAttribute('aria-hidden', 'true');
        context = canvas.getContext('2d');
        sprites ||= [softFlake(), crystal()];
        document.body.prepend(canvas);
        resize();
      } else if (!on && canvas) { canvas.remove(); canvas = null; }
      refresh();
    },
  };
})();

function seasonDecoration(className, parent, place = 'append') {
  if (!parent || document.querySelector('.' + className)) return;
  const piece = document.createElement('div');
  piece.className = 'season-piece ' + className;
  piece.setAttribute('aria-hidden', 'true');
  parent[place](piece);
}
function applySeason(now = new Date()) {
  const choice = seasonChoice();
  const on = choice === 'christmas' || (choice === 'auto' && christmasSeason(now));
  if (on) document.documentElement.dataset.season = 'christmas'; else delete document.documentElement.dataset.season;
  snowfall.set(on && readSetting('skytune-snow', 'on') === 'on');
  const badge = document.getElementById('season-badge');
  badge.hidden = !on;
  document.getElementById('season-greeting').textContent = seasonGreeting(now);
  if (!on) { for (const piece of document.querySelectorAll('.season-piece')) piece.remove(); return on; }
  seasonDecoration('season-trees', document.body, 'prepend');
  seasonDecoration('season-lights', document.querySelector('.topbar'));
  seasonDecoration('season-garland', document.querySelector('.brand'));
  return on;
}
function syncSeasonButtons() {
  const mode = seasonChoice();
  for (const button of document.querySelectorAll('[data-season-choice]')) {
    const active = button.dataset.seasonChoice === mode;
    button.setAttribute('aria-pressed', String(active));
    button.classList.toggle('primary', active);
  }
  document.getElementById('season-status').textContent = seasonStatusText();
  document.getElementById('season-snow').checked = readSetting('skytune-snow', 'on') === 'on';
}
function saveSeason(key, value) {
  try { localStorage.setItem(key, value); } catch { /* A locked-down profile keeps the automatic season. */ }
  applySeason();
  syncSeasonButtons();
}
for (const button of document.querySelectorAll('[data-season-choice]')) {
  button.onclick = () => saveSeason('skytune-season', button.dataset.seasonChoice);
}
document.getElementById('season-snow').onchange = event => saveSeason('skytune-snow', event.target.checked ? 'on' : 'off');
document.getElementById('season-badge').onclick = () => {
  navigate('settings');
  document.getElementById('season-title').scrollIntoView({ block: 'center' });
};
applySeason();
syncSeasonButtons();
