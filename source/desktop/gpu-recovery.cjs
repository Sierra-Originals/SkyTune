// Chromium closes the whole app ("GPU process isn't usable") when its graphics process
// keeps failing. Restart once with software rendering before it reaches that point.

const SAFE_GRAPHICS = '--skytune-safe-graphics';
const FAILURE_LIMIT = 3;
const FAILURE_WINDOW_MS = 30000;

function installGpuRecovery(app, { argv = process.argv, isWriting = () => false, now = Date.now } = {}) {
  // Already the recovery launch: use software rendering and never restart again.
  if (argv.includes(SAFE_GRAPHICS)) {
    app.disableHardwareAcceleration();
    return;
  }
  let failures = [];
  let restarting = false;
  app.on('child-process-gone', (_event, details) => {
    if (details.type !== 'GPU' || details.reason === 'clean-exit') return;
    const time = now();
    failures = failures.filter((earlier) => time - earlier < FAILURE_WINDOW_MS).concat(time);
    // Never interrupt SkyTune while it is saving settings.
    if (restarting || failures.length < FAILURE_LIMIT || isWriting()) return;
    restarting = true;
    app.relaunch({ args: argv.slice(1).concat(SAFE_GRAPHICS) });
    app.exit(0);
  });
}

module.exports = { installGpuRecovery, SAFE_GRAPHICS };