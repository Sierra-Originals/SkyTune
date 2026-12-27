"""Checks for restarting SkyTune when Chromium's graphics process keeps failing."""

from pathlib import Path
import shutil
import subprocess
import unittest

DESKTOP = Path(__file__).resolve().parents[1] / "desktop"
SCRIPT = r"""
const assert = require('node:assert/strict');
const { EventEmitter } = require('node:events');
const { installGpuRecovery, SAFE_GRAPHICS } = require('./gpu-recovery.cjs');

function setup({ argv = ['SkyTune.exe'], writing = () => false } = {}) {
  const app = new EventEmitter();
  const state = { relaunches: [], exits: 0, software: 0, time: 0 };
  app.relaunch = (options) => state.relaunches.push(options.args);
  app.exit = () => { state.exits += 1; };
  app.disableHardwareAcceleration = () => { state.software += 1; };
  installGpuRecovery(app, { argv, isWriting: writing, now: () => state.time });
  state.fail = (type = 'GPU', reason = 'crashed') => app.emit('child-process-gone', {}, { type, reason });
  return state;
}

let run = setup();
run.fail(); run.fail();
assert.equal(run.relaunches.length, 0, 'two failures are left to Chromium');
run.fail(); run.fail();
assert.deepEqual(run.relaunches, [[SAFE_GRAPHICS]], 'restarts exactly once');
assert.equal(run.exits, 1);
assert.equal(run.software, 0, 'a normal launch keeps hardware acceleration');

run = setup();
for (let i = 0; i < 5; i += 1) { run.fail('Utility'); run.fail('GPU', 'clean-exit'); }
assert.equal(run.relaunches.length, 0, 'other processes and clean exits are ignored');

run = setup();
for (let i = 0; i < 5; i += 1) { run.fail(); run.time += 60000; }
assert.equal(run.relaunches.length, 0, 'occasional failures do not add up');

run = setup({ argv: ['SkyTune.exe', '--example', SAFE_GRAPHICS] });
for (let i = 0; i < 5; i += 1) run.fail();
assert.equal(run.software, 1, 'recovery launch uses software rendering');
assert.equal(run.relaunches.length, 0, 'recovery launch never loops');

let busy = true;
run = setup({ argv: ['SkyTune.exe', '--example'], writing: () => busy });
for (let i = 0; i < 4; i += 1) run.fail();
assert.equal(run.relaunches.length, 0, 'never restarts while saving changes');
busy = false;
run.fail();
assert.deepEqual(run.relaunches, [['--example', SAFE_GRAPHICS]], 'restarts after saving and keeps arguments');
"""


class GpuRecovery(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
    def test_repeated_gpu_failures_restart_once_with_software_rendering(self):
        result = subprocess.run(["node", "-e", SCRIPT], cwd=DESKTOP, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_recovery_is_installed_before_the_window_opens(self):
        main = (DESKTOP / "main.cjs").read_text(encoding="utf-8")
        self.assertIn("installGpuRecovery(app, { isWriting: () => writing });", main)
        self.assertLess(main.index("installGpuRecovery(app,"), main.index("app.requestSingleInstanceLock()"))


if __name__ == "__main__":
    unittest.main()