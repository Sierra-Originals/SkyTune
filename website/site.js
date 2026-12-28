// The hero ridge doubles as a frame-time graph. The two shapes are illustrative, not measurements.
const ridge = document.getElementById('ridge');
const trace = document.getElementById('trace');
const control = document.querySelector('.ridge-control');
const choices = [...document.querySelectorAll('input[name=ridge]')];
const calm = matchMedia('(prefers-reduced-motion: reduce)');

const POINTS = 151, WIDTH = 900, BASE = 226;
const wobble = i => Math.sin(i * .31) * 3 + Math.sin(i * .83 + 1) * 2 + Math.sin(i * 2.1) * 1.2;
const spikes = {9: 16, 17: 24, 24: 14, 38: 28, 45: 18, 58: 34, 66: 52, 73: 34, 84: 74, 91: 112, 97: 50, 109: 86, 117: 42, 126: 70, 134: 38, 143: 58};
const shapes = {before: [], after: []};
for (let i = 0; i < POINTS; i++) {
  let peak = 0;
  for (const [at, height] of Object.entries(spikes)) peak = Math.max(peak, height * Math.max(0, 1 - Math.abs(i - at) / 3.2));
  shapes.before.push(BASE - 6 + wobble(i) * 1.5 - peak);
  shapes.after.push(BASE + wobble(i) * .8);
}

let current = [...shapes.before];
let frame = 0;
function draw() {
  const line = current.map((y, i) => `${i ? 'L' : 'M'}${(i * WIDTH / (POINTS - 1)).toFixed(1)} ${y.toFixed(1)}`).join('');
  trace.setAttribute('d', line);
  ridge.setAttribute('d', `${line}V320H0Z`);
}
function show(name) {
  cancelAnimationFrame(frame);
  const from = [...current], to = shapes[name];
  if (calm.matches) { current = [...to]; draw(); return; }
  const start = performance.now();
  const step = now => {
    // The change sweeps left to right, the way a recording plays back.
    const t = (now - start) / 1500;
    current = to.map((y, i) => {
      const p = Math.min(1, Math.max(0, t * 1.6 - i / POINTS * .6));
      return from[i] + (y - from[i]) * (1 - (1 - p) ** 3);
    });
    draw();
    if (t < 1) frame = requestAnimationFrame(step);
  };
  frame = requestAnimationFrame(step);
}
choices.forEach(choice => { choice.onchange = () => { clearTimeout(intro); show(choice.value); }; });
const intro = setTimeout(() => { choices[1].checked = true; show('after'); }, calm.matches ? 0 : 1800);
control.hidden = false;
draw();
