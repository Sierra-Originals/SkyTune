"""Plain-language test results: verdict direction, fairness rules and comparable history."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

INSIGHTS = Path(__file__).resolve().parents[1] / 'desktop' / 'insights.js'
NODE = shutil.which('node')


def run(expression):
    code = f'const i=require({json.dumps(str(INSIGHTS))});console.log(JSON.stringify({expression}))'
    result = subprocess.run([NODE, '-e', code], capture_output=True, text=True, encoding='utf-8', timeout=30, check=True)
    return json.loads(result.stdout)


def sample(average, low, scene='Lap 1', duration=60):
    return {'scene': scene, 'metrics': {'present_fps': average, 'low_1_fps': low, 'p99_ms': 20, 'duration': duration}}


@unittest.skipUnless(NODE, 'Node.js is needed to run the desktop scripts')
class Verdict(unittest.TestCase):
    def verdict(self, before, after):
        return run(f'i.testVerdict({json.dumps(before)},{json.dumps(after)})')

    def test_directions(self):
        base = sample(60, 40)
        for average, low, state in ((66, 44, 'better'), (66, 40, 'better'), (54, 36, 'worse'), (60, 36, 'worse'),
                                    (61, 40.5, 'same'), (66, 36, 'mixed'), (54, 44, 'mixed')):
            with self.subTest(average=average, low=low):
                self.assertEqual(self.verdict(base, sample(average, low))['state'], state)

    def test_unlike_recordings_are_never_called_better(self):
        for other in (sample(90, 80, 'Lap 2'), sample(90, 80, duration=30)):
            self.assertEqual(self.verdict(sample(60, 40), other)['state'], 'unfair')
        self.assertEqual(self.verdict(sample(60, 40, ''), sample(90, 80, ''))['state'], 'unfair')

    def test_scene_match_ignores_case_and_spaces(self):
        self.assertEqual(self.verdict(sample(60, 40, 'Lap 1'), sample(66, 44, ' lap 1 '))['state'], 'better')

    def test_unusable_numbers_give_no_verdict(self):
        self.assertIsNone(self.verdict(sample(0, 0), sample(60, 40)))
        self.assertIsNone(run('i.testVerdict(undefined,undefined)'))

    def test_previous_test_skips_other_scenes(self):
        tests = [sample(80, 60), sample(50, 30, 'Other'), sample(66, 47), sample(60, 40)]
        self.assertEqual(run(f'i.previousTest({json.dumps(tests)})')['metrics']['present_fps'], 66)
        self.assertEqual(run(f'i.previousTest({json.dumps(tests[:2])})')['metrics']['present_fps'], 50)
        self.assertIsNone(run('i.previousTest([])'))

    def test_history_keeps_only_the_latest_scene_oldest_first(self):
        tests = [sample(3, 1), sample(9, 9, 'Other'), sample(2, 1), sample(1, 1)]
        self.assertEqual([row['metrics']['present_fps'] for row in run(f'i.comparableHistory({json.dumps(tests)})')], [1, 2, 3])
        self.assertEqual(run('i.comparableHistory([])'), [])

    def test_suggested_names(self):
        self.assertEqual(run('[i.suggestedTestName([]),i.suggestedTestName([1,2])]'), ['Baseline', 'Test 3'])


if __name__ == '__main__':
    unittest.main()
