import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from trimline_app_updates import AppUpdates
from trimline_cache_inventory import inventory
from trimline_workspace import Workspace


class ExperienceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enterContext(patch.dict(os.environ, APPDATA=temp.name, LOCALAPPDATA=temp.name))

    def test_inventory_matches_eligible_size_and_bounds_examples(self):
        folder = self.root / 'cache'; folder.mkdir()
        for index in range(12):
            (folder / f'entry-{index}.bin').write_bytes(b'x' * index)
        result = inventory(str(folder))
        self.assertEqual(result['files'], 12)
        self.assertEqual(result['size'], 66)
        self.assertEqual(len(result['examples']), 5)
        self.assertEqual(result['examples'][0], {'name':'entry-11.bin', 'size':11})
        self.assertEqual(len(list(folder.iterdir())), 12)

    def test_inventory_excludes_protected_directories(self):
        folder = self.root / 'cache'; folder.mkdir()
        protected = folder / 'Community'; protected.mkdir()
        (protected / 'addon.txt').write_bytes(b'do not touch')
        (folder / 'shader.bin').write_bytes(b'123')
        result = inventory(str(folder))
        self.assertEqual((result['files'], result['size'], result['protected']), (1,3,1))
        self.assertTrue((protected / 'addon.txt').exists())

    def test_inventory_link_root_is_refused(self):
        with patch('trimline_cache_inventory.sim._redirected_cache_root', return_value=True):
            result = inventory(str(self.root))
        self.assertEqual(result['size'], 0)
        self.assertEqual(result['protected'], 1)

    def test_tour_completion_persists_without_changing_preferences(self):
        workspace = Workspace()
        before = workspace.preferences()
        self.assertFalse(workspace.setup_status()['tour_completed'])
        self.assertTrue(workspace.finish_tour()['tour_completed'])
        self.assertTrue(Workspace().setup_status()['tour_completed'])
        self.assertEqual(before, Workspace().preferences())
        workspace.finish_setup()
        self.assertTrue(Workspace().setup_status()['tour_completed'])

    def test_failed_update_keeps_dated_success_without_claiming_current(self):
        service = AppUpdates()
        body = json.dumps({'data':[{'id':117307,'version':'3.5.0'}]}).encode()
        with patch('trimline_app_updates.urlopen', side_effect=lambda *_, **__: io.BytesIO(body)):
            successful = service.check()
        with patch('trimline_app_updates.urlopen', side_effect=HTTPError('https://example.invalid',429,'rate limit',{},None)):
            failed = service.check()
        self.assertEqual(failed['status'], 'unavailable')
        self.assertEqual(failed['failure'], 'rate_limit')
        self.assertEqual(failed['latest_version'], '')
        self.assertEqual(failed['last_success']['version'], '3.5.0')
        self.assertEqual(failed['last_success']['checked_at'], successful['checked_at'])
        self.assertEqual(AppUpdates().status()['status'], 'unavailable')


if __name__ == '__main__':
    unittest.main()
