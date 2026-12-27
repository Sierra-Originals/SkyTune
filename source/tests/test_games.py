import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from trimline_games import GameLibrary, process_name, vdf, game_process_id, epic_installs, performance_insights
from trimline_engine import TrimlineEngine
from trimline_presentmon import PresentMon, frame_summary
from trimline_nvidia import DriverSession


class GamesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enterContext(patch.dict(os.environ, {'APPDATA': str(self.root / 'Roaming')}))
        self.exe = self.root / 'My Game' / 'Racing Game.exe'; self.exe.parent.mkdir()
        self.exe.write_bytes(b'MZsample executable fixture, never run')
        self.engine = TrimlineEngine()
        self.game = self.engine.game_add(str(self.exe))

    def measured(self, seconds=30):
        file = self.root / 'frames.csv'
        file.write_text('Application,ProcessID,SwapChainAddress,MsBetweenPresents\n' +
                        (self.exe.name + ',123,0x1,20\n') * (seconds * 50), encoding='utf-8')
        return frame_summary(file, self.exe.name, seconds)

    def sample(self, token='sample', settings='High', game=None):
        target = game or self.game
        self.engine.presentmon.result = {'token': token, 'source': 'game:' + target['id'],
                                        'settings': {'summary': settings}, 'metrics': self.measured()}

    def test_arbitrary_game_without_usercfg_and_persistence(self):
        before = self.exe.read_bytes()
        self.engine.game_update(self.game['id'], 'My racer', '1440p\nHigh', True)
        fresh = TrimlineEngine().game_library()['items']
        self.assertEqual(len(fresh), 1)
        self.assertEqual(fresh[0]['name'], 'My racer'); self.assertTrue(fresh[0]['favourite'])
        self.assertTrue(fresh[0]['available']); self.assertEqual(self.exe.read_bytes(), before)
        self.assertEqual(self.engine.game_add(str(self.exe))['id'], self.game['id'])
        self.assertEqual(len(self.engine.game_library()['items']), 1)

    def test_executable_validation_and_process_flags(self):
        for bad in ('../game.exe', '--output_stdout.exe', 'x.exe\n', 'C:\\game.exe', 'bad.exe /run', 'bad.exe:stream'):
            with self.subTest(bad=bad), self.assertRaises(ValueError): process_name(bad)
        not_exe = self.root / 'bogus.exe'; not_exe.write_text('not an executable')
        with self.assertRaises(ValueError): self.engine.game_add(str(not_exe))
        self.assertEqual(DriverSession(None, executable=self.exe.name).exe, self.exe.name)

    def test_steam_multilibrary_manifest_and_path_containment(self):
        steam, other = self.root / 'Steam', self.root / 'Another Library'
        (steam / 'steamapps').mkdir(parents=True); apps = other / 'steamapps'; apps.mkdir(parents=True)
        folder = apps / 'common' / 'Racer'; folder.mkdir(parents=True)
        (steam / 'steamapps/libraryfolders.vdf').write_text('"libraryfolders" { "0" { "path" ' + json.dumps(str(other)) + ' } }')
        (apps / 'appmanifest_123.acf').write_text('"AppState" { "appid" "123" "name" "Steam Racer" "installdir" "Racer" }')
        (apps / 'appmanifest_999.acf').write_text('"AppState" { "appid" "999" "name" "Escape" "installdir" "../Outside" }')
        result = self.engine.games.discover([steam])['items']
        self.assertEqual([row['id'] for row in result], ['123'])
        with self.assertRaises(ValueError): self.engine.game_add(str(self.exe), steam_id='123')
        exe = folder / 'Game.exe'; exe.write_bytes(b'MZfixture')
        linked = self.engine.game_add(str(exe), steam_id='123')
        self.assertEqual(linked['name'], 'Steam Racer'); self.assertEqual(linked['steam_id'], '123')

    def test_epic_and_gog_discovery_and_executable_scope(self):
        manifests = self.root / 'EpicManifests'; manifests.mkdir()
        folder = self.root / 'EpicRacer'; folder.mkdir()
        exe = folder / 'Racer.exe'; exe.write_bytes(b'MZfixture')
        base = {'AppName': 'Racer_123', 'DisplayName': 'Epic Racer', 'InstallLocation': str(folder)}
        (manifests / 'valid.item').write_text(json.dumps(base))
        (manifests / 'incomplete.item').write_text(json.dumps({**base, 'AppName':'other', 'bIsIncompleteInstall':True}))
        (manifests / 'invalid.item').write_text(json.dumps({**base, 'AppName':'bad?command=run'}))
        (manifests / 'broken.item').write_text('{broken')
        epic = epic_installs([manifests])
        self.assertEqual([row['id'] for row in epic], ['epic:Racer_123'])
        gog = {'id':'gog:123', 'name':'GOG Racer', 'folder':str(self.root), 'store':'GOG'}
        invalid = {'id':'epic:bad/command', 'name':'Bad', 'folder':str(folder), 'store':'Epic Games'}
        result = self.engine.games.discover([], epic + [gog, invalid])['items']
        self.assertEqual({row['store'] for row in result}, {'Epic Games', 'GOG'})
        with self.assertRaises(ValueError): self.engine.game_add(str(self.exe), steam_id='epic:Racer_123')
        linked = self.engine.game_add(str(exe), steam_id='epic:Racer_123')
        self.assertEqual(linked['store'], 'Epic Games')
        self.assertEqual(linked['name'], 'Epic Racer')
        self.assertEqual(exe.read_bytes(), b'MZfixture')

    def test_link_existing_manual_game_to_steam_keeps_notes_and_history(self):
        self.sample(); self.engine.game_benchmark_save(self.game['id'], 'sample', 'Baseline', 'Track', 'High')
        self.engine.game_update(self.game['id'], 'My custom name', 'Keep these settings', True)
        self.engine.games.discovered = {'123': {'id':'123', 'name':'Steam racer', 'folder':str(self.root), 'store':'Steam'}}
        linked = self.engine.game_add(str(self.exe), steam_id='123')
        self.assertEqual(linked['steam_id'], '123'); self.assertEqual(linked['store'], 'Steam')
        self.assertEqual(linked['notes'], 'Keep these settings'); self.assertTrue(linked['favourite'])
        self.assertEqual(linked['name'], 'My custom name')
        self.assertEqual(len(self.engine.game_benchmarks(linked['id'])['items']), 1)
        self.assertEqual(len(self.engine.game_library()['items']), 1)

    def test_game_insights_describe_evidence_without_guessing_bottleneck(self):
        rows = performance_insights({'present_fps':50, 'low_1_fps':20, 'p99_ms':50})
        self.assertIn('Frame delivery varies', rows[0])
        self.assertIn('cannot identify a CPU or GPU limit', rows[-1])
        self.sample(); self.engine.game_benchmark_save(self.game['id'], 'sample', 'Baseline', 'Track', 'High')
        result = self.engine.game_benchmarks(self.game['id'])['items'][0]
        self.assertEqual(len(result['insights']), 3)
        raw = self.engine.games.root / self.game['id'] / 'benchmarks.json'
        self.assertNotIn('insights', json.loads(raw.read_text())[0])

    def test_malformed_library_is_never_overwritten(self):
        self.engine.games.file.write_text('{broken')
        with self.assertRaises(ValueError): self.engine.game_add(str(self.exe))
        self.assertEqual(self.engine.games.file.read_text(), '{broken')

    def test_missing_game_keeps_notes_and_tests_accessible(self):
        self.sample(); self.engine.game_benchmark_save(self.game['id'], 'sample', 'Baseline', 'Track', 'High')
        self.exe.unlink()
        self.assertFalse(self.engine.game_library()['items'][0]['available'])
        self.assertEqual(len(self.engine.game_benchmarks(self.game['id'])['items']), 1)
        with self.assertRaises(ValueError): self.engine.game_target(self.game['id'])

    def test_recording_targets_game_and_captures_only_verified_binary(self):
        recorder = PresentMon(); recorder.binary = self.root / 'SkyTunePresentMon.exe'; recorder.binary.write_bytes(b'verified fixture')
        hook = recorder.binary.with_name('SkyTuneHook.dll'); hook.write_bytes(b'verified hook')
        child = Mock(); child.poll.return_value = None
        with patch('trimline_presentmon.SHA256', hashlib.sha256(recorder.binary.read_bytes()).hexdigest()), \
             patch('trimline_presentmon.HOOK_SHA256', hashlib.sha256(hook.read_bytes()).hexdigest()), \
             patch('trimline_presentmon.subprocess.Popen', return_value=child) as launch:
            result = recorder.start_process(self.exe.name, 'game:' + self.game['id'], {}, 30)
            args = launch.call_args.args[0]
            self.assertEqual(args[args.index('--process') + 1], self.exe.name)
            self.assertEqual(args[args.index('--seconds') + 1], '30')
            self.assertEqual(result['state'], 'recording')
            child.poll.return_value = 0; recorder.cancel()
        recorder.binary.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'verified'): recorder.start_process(self.exe.name, 'game:x', {}, 30)

    def test_capture_start_requires_running_selected_process(self):
        with patch('trimline_engine.game_process_id', return_value=0):
            with self.assertRaisesRegex(ValueError, 'Start the selected game'): self.engine.game_capture_start(self.game['id'], 30)
        with patch('trimline_engine.game_process_id', return_value=123), patch.object(self.engine.presentmon, 'start_process', return_value={'state':'recording'}) as start:
            self.engine.game_capture_start(self.game['id'], 60, 'High', True)
            self.assertEqual(start.call_args.args, (self.exe.name, 'game:' + self.game['id'], {'summary':'High'}, 60, True))
            self.assertEqual(start.call_args.kwargs, {'process_id':123})

    def test_same_filename_different_game_is_not_captured(self):
        listing = Mock(returncode=0, stdout='"Racing Game.exe","123","Console","1","1 K"\n')
        with patch('trimline_games.subprocess.run', return_value=listing), patch('trimline_games.process_image', return_value=str(self.root / 'Other/Racing Game.exe')):
            self.assertEqual(game_process_id(str(self.exe)), 0)
        with patch('trimline_games.subprocess.run', return_value=listing), patch('trimline_games.process_image', return_value=str(self.exe)):
            self.assertEqual(game_process_id(str(self.exe)), 123)

    def test_samples_cannot_cross_games_or_changed_settings(self):
        second = self.root / 'Other.exe'; second.write_bytes(b'MZfixture'); other = self.engine.game_add(str(second))
        self.sample()
        with self.assertRaises(ValueError): self.engine.game_benchmark_save(other['id'], 'sample', 'Wrong game', '', 'High')
        with self.assertRaises(ValueError): self.engine.game_benchmark_save(self.game['id'], 'sample', 'Wrong settings', '', 'Low')
        self.assertEqual(self.engine.game_benchmarks(self.game['id'])['items'], [])

    def test_comparison_uses_actual_metrics_and_warns_on_conditions(self):
        self.sample('a'); first = self.engine.game_benchmark_save(self.game['id'], 'a', 'Before', 'Track A', 'High')
        self.sample('b'); self.engine.presentmon.result['metrics']['present_fps'] = 55
        second = self.engine.game_benchmark_save(self.game['id'], 'b', 'After', 'Track B', 'High')
        result = self.engine.game_compare(self.game['id'], first['id'], second['id'])
        self.assertEqual(result['changes'][0]['delta'], 5)
        self.assertTrue(result['warnings']); self.assertIsNone(self.engine.presentmon.result)
        self.assertIn('Presented frame intervals', self.engine.game_report(self.game['id'], first['id'], second['id'])['text'])
        with self.assertRaises(ValueError): self.engine.game_compare(self.game['id'], first['id'], first['id'])

    def test_remove_only_library_entry_not_game_or_history(self):
        self.sample(); self.engine.game_benchmark_save(self.game['id'], 'sample', 'Baseline', 'Track', 'High')
        history = self.engine.games.root / self.game['id'] / 'benchmarks.json'; original = history.read_bytes()
        self.engine.game_remove(self.game['id'])
        self.assertEqual(self.engine.game_library()['items'], []); self.assertTrue(self.exe.is_file())
        self.assertEqual(history.read_bytes(), original)
        self.engine.game_add(str(self.exe)); self.assertEqual(len(self.engine.game_benchmarks(self.game['id'])['items']), 1)

    def test_driver_apply_requires_selected_game_closed(self):
        self.engine.game_driver_id = self.game['id']
        with patch('trimline_engine.game_running', return_value=True), patch.object(self.engine.game_driver, 'apply') as apply:
            with self.assertRaisesRegex(ValueError, 'Close the selected game'): self.engine.game_nvidia_apply('token')
            apply.assert_not_called()
        with patch('trimline_engine.game_running', return_value=None), patch.object(self.engine.game_driver, 'apply') as apply:
            with self.assertRaisesRegex(ValueError, 'could not verify'): self.engine.game_nvidia_apply('token')
            apply.assert_not_called()
        with patch('trimline_engine.game_running', return_value=False), patch.object(self.engine.game_driver, 'apply', return_value={'changed':1}) as apply:
            self.assertEqual(self.engine.game_nvidia_apply('token'), {'changed':1})

    def test_readiness_reports_what_is_ready_without_touching_the_game(self):
        before = self.exe.read_bytes()
        result = self.engine.game_readiness(self.game['id'])
        row = result['items'][0]
        self.assertEqual((row['id'], row['name']), (self.game['id'], 'Racing Game'))
        states = {check['id']: check['state'] for check in row['checks']}
        self.assertEqual(states['game_files'], 'ready')
        self.assertEqual(states['benchmarks'], 'attention')
        self.assertTrue(row['warnings'])
        self.assertIn('does not install, launch or change', result['note'])
        self.assertEqual(self.exe.read_bytes(), before)
        self.assertEqual(len(self.engine.game_readiness()['items']), 1)
        with self.assertRaises(ValueError): self.engine.game_readiness('missing')

    def test_readiness_follows_saved_tests_and_a_missing_executable(self):
        self.sample(); self.engine.game_benchmark_save(self.game['id'], 'sample', 'Baseline', 'Track', 'High')
        row = self.engine.game_readiness(self.game['id'])['items'][0]
        states = {check['id']: check['state'] for check in row['checks']}
        self.assertEqual(states['benchmarks'], 'ready')
        self.assertIn('1 saved test', next(check['detail'] for check in row['checks'] if check['id'] == 'benchmarks'))
        self.assertFalse(any('No saved test' in warning for warning in row['warnings']))
        self.exe.unlink()
        gone = self.engine.game_readiness(self.game['id'])['items'][0]
        self.assertEqual({check['id']: check['state'] for check in gone['checks']}['game_files'], 'unavailable')
        self.assertEqual(gone['state'], 'unavailable')
        self.assertTrue(any('missing' in warning for warning in gone['warnings']))
        self.assertEqual(self.engine.game_readiness()['counts']['unavailable'], 1)

    def test_readiness_reads_a_graphics_api_hint_from_the_game_folder(self):
        (self.exe.parent / 'dxgi.dll').write_bytes(b'fixture')
        row = self.engine.game_readiness(self.game['id'])['items'][0]
        self.assertEqual(row['api'], 'DirectX 11')
        self.assertIn('DirectX 11', next(check['detail'] for check in row['checks'] if check['id'] == 'graphics_api'))
        (self.exe.parent / 'dxgi.dll').unlink(); (self.exe.parent / 'vulkan-1.dll').write_bytes(b'fixture')
        self.assertEqual(self.engine.game_readiness(self.game['id'])['items'][0]['api'], 'Vulkan')

    def test_workflow_asks_for_a_baseline_before_a_change(self):
        first = self.engine.game_workflow(self.game['id'])
        self.assertEqual((first['stage'], first['index']), ('Baseline', 0))
        self.assertEqual([step['current'] for step in first['steps']], [True, False, False, False])
        self.assertIn('baseline', first['next'].lower())

    def test_workflow_advances_with_saved_tests_and_a_comparison(self):
        one = self.engine.game_workflow(self.game['id'])
        self.assertEqual(one['index'], 0)
        runs = [{'id': 'a'}, {'id': 'b'}]
        with patch.object(self.engine.games, 'benchmarks', return_value={'items': runs}):
            self.assertEqual(self.engine.game_workflow(self.game['id'])['index'], 1)
            chosen = self.engine.game_workflow(self.game['id'], 'a', 'b')
        self.assertEqual((chosen['stage'], chosen['index']), ('Repeat to confirm', 3))
        self.assertEqual([step['done'] for step in chosen['steps']], [True, True, True, False])

    def test_workflow_asks_for_two_different_tests_before_confirming(self):
        with patch.object(self.engine.games, 'benchmarks', return_value={'items': [{'id': 'a'}, {'id': 'a'}]}):
            row = self.engine.game_workflow(self.game['id'], 'a', 'a')
        self.assertEqual((row['stage'], row['index']), ('Changed one option', 1))

    def test_steam_parser_rejects_unbalanced_input(self):
        with self.assertRaises(ValueError): vdf('"AppState" { "name" "Game"')


if __name__ == '__main__': unittest.main()
