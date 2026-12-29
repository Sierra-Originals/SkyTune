// Renders trailer.html frame by frame in headless Chrome.
// Usage: node render.mjs <work folder> <output frame folder> [fps] [workers] [comma list of seconds for a test]
import { spawn } from 'node:child_process';
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
const [, , work, out, fpsArg = '60', workers = '4', list] = process.argv;
const fps = +fpsArg, here = dirname(fileURLToPath(import.meta.url)), sleep = ms => new Promise(r => setTimeout(r, ms));
mkdirSync(out, { recursive: true });
const frames = list ? list.split(',').map(s => Math.round(s * fps)) : Array.from({ length: 40 * fps }, (_, i) => i);
const url = pathToFileURL(resolve(here, 'trailer.html')) + '?work=' + encodeURIComponent(pathToFileURL(resolve(work)).href);
let done = 0;
async function worker(w) {
  const port = 9500 + w;
  const chrome = spawn('C:/Program Files/Google/Chrome/Application/chrome.exe', ['--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${resolve(work, 'chrome' + w)}`,
    '--allow-file-access-from-files', '--hide-scrollbars', '--force-device-scale-factor=1', '--window-size=1920,1080', '--no-first-run', '--mute-audio', 'about:blank'], { stdio: 'ignore' });
  try {
    let page; for (let i = 0; i < 60 && !page; i++) { await sleep(300); try { page = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(p => p.type === 'page'); } catch {} }
    const ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
    let id = 0; const wait = new Map();
    ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id) { wait.get(d.id)(d); wait.delete(d.id); } };
    const send = async (method, params = {}) => { const n = ++id, d = await new Promise(r => { wait.set(n, r); ws.send(JSON.stringify({ id: n, method, params })); }); if (d.error) throw Error(d.error.message); return d.result; };
    const ev = async expression => { const r = await send('Runtime.evaluate', { expression, awaitPromise: true }); if (r.exceptionDetails) throw Error(r.exceptionDetails.exception?.description); };
    await send('Emulation.setDeviceMetricsOverride', { width: 1920, height: 1080, deviceScaleFactor: 1, mobile: false });
    await send('Page.enable'); await send('Page.navigate', { url }); await sleep(1500); await ev('window.ready');
    for (let i = w; i < frames.length; i += +workers) {
      await ev(`draw(${frames[i] / fps})`);
      const { data } = await send('Page.captureScreenshot', { format: 'jpeg', quality: 96 });
      writeFileSync(`${out}/${String(list ? i : frames[i]).padStart(5, '0')}.jpg`, Buffer.from(data, 'base64'));
      if (++done % 300 === 0) console.log(done, '/', frames.length);
    }
    await send('Browser.close').catch(() => {});
  } finally { chrome.kill(); }
}
await Promise.all(Array.from({ length: +workers }, (_, w) => worker(w)));
console.log('rendered', done); process.exit(0);
