import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from trimline_bottleneck import analyze, clean_timings, summarize_timings
from trimline_engine import TrimlineEngine
from trimline_flights import readout_values
from trimline_presentmon import PresentMon, frame_summary


class BottleneckTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.enterContext(patch.dict(os.environ, {'APPDATA': str(self.root)}))

    def metrics(self, cpu=5, gpu=18, wait=15, count=1500):
        file = self.root / 'frames.csv'
        file.write_text('Application,ProcessID,SwapChainAddress,MsBetweenPresents,MsCPUBusy,MsGPUBusy,MsCPUWait\n' +
                        f'Game.exe,123,0x1,20,{cpu},{gpu},{wait}\n' * count)
        return frame_summary(file, 'Game.exe', 30, 123)

    def test_gpu_bound_capture_and_goal_budget(self):
        result = analyze(self.metrics(), 60)
        self.assertEqual(result['status'], 'gpu')
        self.assertEqual(result['coverage'], 100)
        self.assertEqual(result['budget_ms'], 16.67)
        self.assertFalse(result['target_met'])
        self.assertEqual(result['timing']['gpu_busy_ms'], 18)
        self.assertEqual(analyze(self.metrics(), 40)['status'], 'gpu')
        self.assertTrue(analyze(self.metrics(), 40)['target_met'])
        self.assertIn('render scale', result['steps'][0])

    def test_cpu_requires_explicit_cap_context(self):
        metrics = self.metrics(19, 5, 1)
        self.assertEqual(analyze(metrics)['status'], 'check_cap')
        self.assertEqual(analyze(metrics, limiter='off')['status'], 'cpu')
        self.assertEqual(analyze(metrics, limiter='on')['status'], 'limited')

    def test_cap_overrides_gpu_and_mixed_verdict(self):
        self.assertEqual(analyze(self.metrics(), limiter='on')['status'], 'limited')
        self.assertEqual(analyze(self.metrics(18, 18, 2))['status'], 'mixed')
        self.assertEqual(analyze(self.metrics(5, 5, 15), limiter='off')['status'], 'uncertain')

    def test_large_gpu_scheduling_discrepancy_is_not_a_hardware_verdict(self):
        self.assertEqual(analyze(self.metrics(5, 40, 15))['status'], 'uncertain')

    def test_missing_old_and_zero_gpu_do_not_fabricate_a_limit(self):
        for metrics in (self.metrics(), self.metrics(5, 0, 15)):
            metrics.pop('timing', None)
            for fps in (12, 240):
                result = analyze({**metrics, 'present_fps': fps})
                self.assertEqual(result['status'], 'insufficient')
                self.assertIsNone(result['timing'])

    def test_insufficient_coverage_and_bad_fields_are_ignored(self):
        metrics = self.metrics()
        for change in ({'samples': 1199}, {'samples': 99}, {'samples': 1501}, {'samples': True},
                       {'gpu_busy_ms': float('nan')}, {'cpu_busy_ms': float('inf')}, {'cpu_wait_ms': -1},
                       {'frame_ms': 0}, {'gpu_dominant_pct': 101}, {'cpu_dominant_pct': 80}):
            with self.subTest(change=change):
                data = {**metrics, 'timing': {**metrics['timing'], **change}}
                self.assertEqual(analyze(data)['status'], 'insufficient')

    def test_coverage_threshold_and_dominance_threshold(self):
        metrics = self.metrics()
        metrics['timing']['samples'] = 1200
        metrics['timing']['gpu_dominant_pct'] = 70
        self.assertEqual(analyze(metrics)['status'], 'gpu')
        metrics['timing']['gpu_dominant_pct'] = 69.9
        self.assertEqual(analyze(metrics)['status'], 'uncertain')

    def test_missing_cells_excluded_without_discarding_frame_intervals(self):
        file = self.root / 'partial.csv'
        header = 'Application,ProcessID,SwapChainAddress,MsBetweenPresents,MsCPUBusy,MsGPUBusy,MsCPUWait\n'
        rows = 'Game.exe,123,0x1,20,5,18,15\n' * 1000
        rows += 'Game.exe,123,0x1,20,5,NA,15\n' * 200
        rows += 'Game.exe,123,0x1,20,5,nan,15\n' * 100
        rows += 'Game.exe,123,0x1,20,5,-10,15\n' * 100
        rows += 'Game.exe,123,0x1,20,5,18,\n' * 100
        file.write_text(header + rows, encoding='utf-16')
        metrics = frame_summary(file, 'Game.exe', 30)
        self.assertEqual(metrics['frames'], 1500)
        self.assertEqual(metrics['timing']['samples'], 1000)
        self.assertEqual(analyze(metrics)['status'], 'insufficient')

    def test_timings_are_scoped_to_selected_pid_and_primary_swapchain(self):
        file = self.root / 'frames.csv'
        self.metrics()
        with file.open('a') as stream:
            stream.write('Game.exe,123,0x2,20,19,1,1\n' * 300)
            stream.write('Game.exe,999,0x1,20,19,1,1\n' * 2000)
            stream.write('Other.exe,123,0x1,20,19,1,1\n' * 2000)
        metrics = frame_summary(file, 'Game.exe', 30, 123)
        self.assertEqual(metrics['frames'], 1500)
        self.assertEqual(analyze(metrics)['status'], 'gpu')

    def test_spike_warning_does_not_claim_a_cause(self):
        metrics = self.metrics()
        result = analyze({**metrics, 'p99_ms': 150, 'low_1_fps': 7})
        self.assertEqual(result['status'], 'gpu')
        self.assertEqual(result['pacing'], 'Frame-time spikes detected')
        self.assertIn('do not identify the cause', result['steps'][-1])

    def test_analysis_options_are_validated_at_backend(self):
        for target in (True, 19, 361, 60.5, '60', None):
            with self.subTest(target=target), self.assertRaises(ValueError):
                analyze(self.metrics(), target)
        for limiter in ('disabled', True, None, {}):
            with self.subTest(limiter=limiter), self.assertRaises(ValueError):
                analyze(self.metrics(), limiter=limiter)

    def test_saved_test_survives_restart_export_without_paths_or_mutation(self):
        exe = self.root / 'Game.exe'; exe.write_bytes(b'MZtest fixture; never execute')
        engine = TrimlineEngine()
        game = engine.game_add(str(exe), 'Test game')
        run = engine.games.save_benchmark(game['id'], 'Baseline', 'Same scene', 'High', self.metrics())
        store = engine.games.root / game['id'] / 'benchmarks.json'
        before = store.read_bytes()
        fresh = TrimlineEngine()
        result = fresh.game_bottleneck(game['id'], run['id'], 90, 'off')
        self.assertEqual(result['status'], 'gpu')
        self.assertIn('Target: 90 FPS', result['text'])
        self.assertIn('Test: Baseline', result['text'])
        self.assertNotIn(str(self.root), result['text'])
        self.assertEqual(store.read_bytes(), before)
        other_exe = self.root / 'Other.exe'; other_exe.write_bytes(b'MZtest fixture')
        other = engine.game_add(str(other_exe))
        with self.assertRaisesRegex(ValueError, 'from this game'):
            fresh.game_bottleneck(other['id'], run['id'])

    def test_msfs_recordings_preserve_valid_new_timings_and_ignore_corrupt_extra_data(self):
        metrics = self.metrics()
        self.assertEqual(readout_values(metrics), metrics)
        corrupt = {**metrics, 'timing': {**metrics['timing'], 'gpu_busy_ms': float('inf')}}
        self.assertNotIn('timing', readout_values(corrupt))
        self.assertEqual(readout_values(corrupt)['present_fps'], metrics['present_fps'])

    def test_capture_tool_and_permission_helper_use_the_same_verified_binaries(self):
        source = Path(__file__).resolve().parents[1]
        for file in (source / 'trimline_presentmon.py', source / 'wizard/cmd/capture/main_windows.go'):
            content = file.read_text()
            self.assertIn('SkyTunePresentMon.exe', content)
            self.assertIn('SkyTuneHook.dll', content)
        hook = (source / 'native/skytune-capture/hook.c').read_text()
        for column in ('MsBetweenPresents', 'MsCPUBusy', 'MsGPUBusy', 'MsCPUWait'):
            self.assertIn(column, hook)

    def test_hook_capture_uses_cpu_only_timings_without_fabricating_gpu(self):
        header = 'Application,ProcessID,SwapChainAddress,CaptureMethod,MsBetweenPresents,MsInPresentAPI,MsCPUBusy,MsCPUWait,MsGPUBusy,MsGPUWait\n'
        file = self.root / 'hook.csv'
        file.write_text(header + 'Game.exe,123,0x1,SkyTuneHook,20,0.2,19.8,0.2,0,0\n' * 1500)
        metrics = frame_summary(file, 'Game.exe', 30, 123)
        self.assertEqual(metrics['timing']['version'], 2)
        self.assertEqual(metrics['timing']['cpu_busy_ms'], 19.8)
        self.assertEqual(analyze(metrics)['status'], 'check_cap')
        self.assertEqual(analyze(metrics, limiter='off')['status'], 'cpu')
        self.assertEqual(analyze(metrics, limiter='on')['status'], 'limited')
        file.write_text(header + 'Game.exe,123,0x1,SkyTuneHook,20,15,5,15,0,0\n' * 1500)
        metrics = frame_summary(file, 'Game.exe', 30, 123)
        self.assertEqual(analyze(metrics)['status'], 'check_cap')
        self.assertEqual(analyze(metrics, limiter='off')['status'], 'gpu')
        self.assertEqual(analyze(metrics, limiter='on')['status'], 'limited')
        for change in ({'samples': 99}, {'cpu_busy_pct': 101}, {'frame_ms': 0}, {'cpu_wait_ms': -1}):
            with self.subTest(change=change):
                data = {**metrics, 'timing': {**metrics['timing'], **change}}
                self.assertEqual(analyze(data)['status'], 'insufficient')


if __name__ == '__main__':
    unittest.main()
