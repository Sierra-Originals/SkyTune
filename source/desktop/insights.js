'use strict';

// Plain-language results from saved tests. Pure functions: no page or file access.
const VERDICT_MARGIN = 3; // Percent. Smaller differences are treated as normal run-to-run variation.

function percentChange(before, after) {
  before = Number(before); after = Number(after);
  return Number.isFinite(before) && Number.isFinite(after) && before > 0 ? (after - before) / before * 100 : null;
}
function signedPercent(value) {
  const rounded = Math.round(value);
  return `${rounded > 0 ? '+' : ''}${rounded === 0 ? 0 : rounded}%`;
}
const sceneKey = test => String(test?.scene || '').trim().toLocaleLowerCase();

function testVerdict(before, after) {
  if (!before?.metrics || !after?.metrics) return null;
  const average = percentChange(before.metrics.present_fps, after.metrics.present_fps);
  const low = percentChange(before.metrics.low_1_fps, after.metrics.low_1_fps);
  if (average == null || low == null) return null;
  const detail = `Average ${before.metrics.present_fps} → ${after.metrics.present_fps} FPS (${signedPercent(average)}). ` +
    `1% low ${before.metrics.low_1_fps} → ${after.metrics.low_1_fps} FPS (${signedPercent(low)}).`;
  if (!sceneKey(before) || sceneKey(before) !== sceneKey(after)) {
    return {state: 'unfair', icon: '?', title: 'Not a fair comparison yet', detail,
      next: 'These tests do not name the same scene. Record both in the same place and give them the same scene name.'};
  }
  if (before.metrics.duration !== after.metrics.duration) {
    return {state: 'unfair', icon: '?', title: 'Not a fair comparison yet', detail,
      next: 'The recordings have different lengths. Use the same length for both.'};
  }
  const direction = value => value >= VERDICT_MARGIN ? 1 : value <= -VERDICT_MARGIN ? -1 : 0;
  const averageMove = direction(average), lowMove = direction(low);
  if (!averageMove && !lowMove) return {state: 'same', icon: '=', title: 'No clear difference', detail,
    next: `Both results moved by less than ${VERDICT_MARGIN}%, which can happen between identical runs. Keep whichever setting looks better.`};
  if (averageMove >= 0 && lowMove >= 0) return {state: 'better', icon: '↑', title: 'That change helped', detail,
    next: 'Repeat the test once more to confirm it before moving on.'};
  if (averageMove <= 0 && lowMove <= 0) return {state: 'worse', icon: '↓', title: 'That change made it slower', detail,
    next: 'Put the setting back, then try a different one.'};
  return {state: 'mixed', icon: '±', title: 'Mixed result', detail,
    next: lowMove < 0 ? 'The average rose but the slowest moments got worse, so it may feel less smooth.' : 'The slowest moments improved but the average fell, so it may feel steadier with fewer frames.'};
}

// The newest earlier test that can fairly be compared with the latest one, or simply the one before it.
function previousTest(tests) {
  const [latest, ...earlier] = tests;
  return earlier.find(test => testVerdict(test, latest)?.state !== 'unfair') || earlier[0] || null;
}

// Oldest first, limited to the newest test's scene so unlike recordings are never joined by a line.
function comparableHistory(tests, limit = 12) {
  if (!tests.length) return [];
  const key = sceneKey(tests[0]);
  return tests.filter(test => sceneKey(test) === key).slice(0, limit).reverse();
}
function suggestedTestName(tests) { return tests.length ? `Test ${tests.length + 1}` : 'Baseline'; }

if (typeof module !== 'undefined') module.exports = {testVerdict, previousTest, comparableHistory, suggestedTestName, signedPercent};
