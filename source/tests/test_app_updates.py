import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from trimline_app_updates import AppUpdates, published_version, version_parts, RELEASE_API, github_release, install_target, manifest_version


class AppUpdateTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.enterContext(patch.dict(os.environ,APPDATA=temporary.name,LOCALAPPDATA=temporary.name))
        self.service=AppUpdates()

    def response(self,version='3.0.0',id=117307):
        return io.BytesIO(json.dumps({'data':[{'id':id,'version':version}]}).encode())

    def test_status_makes_no_network_request(self):
        with patch('trimline_app_updates.urlopen') as network:
            self.assertEqual(self.service.status()['status'],'not_checked')
            network.assert_not_called()

    def test_current_newer_and_ahead_versions(self):
        self.enterContext(patch('trimline_app_updates.sim.VERSION','3.0.0'))
        for latest,expected in [('3.0.0','current'),('3.1','available'),('3.0.1','available'),('2.9.0','ahead')]:
            with self.subTest(latest=latest), patch('trimline_app_updates.urlopen',return_value=self.response(latest)) as network:
                result=self.service.check()
                self.assertEqual(result['status'],expected)
                self.assertEqual(AppUpdates().status()['latest_version'],latest)
                self.assertEqual(network.call_args_list[0].args[0].full_url,RELEASE_API)

    def test_wrong_listing_malformed_and_oversized_response_are_not_current(self):
        for body in (self.response(id=123),io.BytesIO(b'not json'),io.BytesIO(b'x'*262145),self.response('3.1-beta')):
            with patch('trimline_app_updates.urlopen',return_value=body):
                self.assertEqual(self.service.check()['status'],'unavailable')
        with self.assertRaises(ValueError): published_version({'data':[{'id':117307,'version':'3.1'},{'id':117307,'version':'3.2'}]})

    def test_offline_is_reported_without_claiming_up_to_date(self):
        with patch('trimline_app_updates.urlopen',side_effect=OSError('offline')):
            result=self.service.check()
        self.assertEqual(result['status'],'unavailable')
        self.assertNotIn('offline',result['message'])
        self.assertTrue(result['checked_at'])

    def test_versions_compare_numerically(self):
        self.assertGreater(version_parts('3.10'),version_parts('3.9.9'))
        self.assertEqual(version_parts('v3'),version_parts('3.0.0'))
        for bad in ('3.1.0.1','latest','9999.0',None,3):
            with self.assertRaises(ValueError): version_parts(bad)

    def test_upgrade_recomputes_cached_status_without_network(self):
        with patch('trimline_app_updates.sim.VERSION','3.0.0'),patch('trimline_app_updates.urlopen',return_value=self.response('3.1.0')):
            self.assertEqual(self.service.check()['status'],'available')
        with patch('trimline_app_updates.sim.VERSION','3.1.0'),patch('trimline_app_updates.urlopen') as network:
            self.assertEqual(AppUpdates().status()['status'],'current')
            network.assert_not_called()


class InAppUpdateTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory(); self.addCleanup(temporary.cleanup)
        self.enterContext(patch.dict(os.environ,APPDATA=temporary.name,LOCALAPPDATA=temporary.name))
        self.service=AppUpdates()

    def test_github_release_needs_a_windows_installer(self):
        rows=[{"tag_name":"v3.5.0","draft":False,"prerelease":False,"html_url":"https://github.com/o/r/releases/tag/v3.5.0",
               "assets":[{"name":"SkyTuneSetup.exe","browser_download_url":"https://github.com/o/r/releases/download/v3.5.0/SkyTuneSetup.exe","size":5}]}]
        self.assertEqual(github_release(rows)["version"],"3.5.0")
        self.assertEqual(github_release(rows)["url"],"https://github.com/o/r/releases/download/v3.5.0/SkyTuneSetup.exe")
        for broken in ([], [{"tag_name":"v3.5.0","assets":[]}], [{"tag_name":"v3.5.0","assets":[{"name":"notes.txt","browser_download_url":"https://github.com/o/r/x"}]}],
                       [{"tag_name":"v3.5.0","draft":True,"assets":rows[0]["assets"]}], [{"tag_name":"3.5.0","assets":[{"name":"SkyTuneSetup.exe","browser_download_url":"https://evil.example/SkyTuneSetup.exe"}]}]):
            with self.assertRaises(ValueError): github_release(broken)

    def test_plan_is_empty_until_an_update_is_published(self):
        self.assertFalse(self.service.update_plan()["supported"])
        with patch('trimline_app_updates.urlopen',return_value=io.BytesIO(json.dumps({'data':[{'id':117307,'version':'9.9.0'}]}).encode())):
            with patch.object(AppUpdates,'find_installer',return_value={"installer_url":"https://github.com/o/r/releases/download/v9.9.0/SkyTuneSetup.exe","installer_size":2000000,"installer_page":"https://github.com/o/r/releases/tag/v9.9.0"}):
                self.service.check()
        plan=self.service.update_plan()
        self.assertTrue(plan["supported"])
        self.assertEqual(plan["version"],"9.9.0")
        self.assertEqual(len(plan["steps"]),3)
        self.assertIn("AppData",plan["note"])

    def test_download_refuses_when_there_is_no_update(self):
        with self.assertRaises(ValueError): self.service.download_update()
        self.assertEqual(self.service.download_state()["state"],"idle")

    def test_install_refuses_without_a_downloaded_installer(self):
        with self.assertRaises(ValueError): self.service.install_update()
        self.service.staged_file.parent.mkdir(parents=True,exist_ok=True)
        self.service.staged_file.write_bytes(b"x"*2048)
        with self.assertRaises(ValueError): self.service.install_update()

    def test_install_target_is_only_a_skytune_setup_installation(self):
        self.assertEqual(install_target(),"")
        folder=Path(os.environ["APPDATA"])/"SkyTune"
        folder.mkdir(parents=True,exist_ok=True)
        (folder/"SkyTune.exe").write_bytes(b"exe")
        (folder/".skytune-install.json").write_text(json.dumps({"app":"SkyTune","version":"3.4.0"}),encoding="utf-8")
        with patch('trimline_app_updates.__file__',str(folder/"resources"/"trimline"/"x.py")):
            self.assertEqual(install_target(),folder.resolve())
            self.assertEqual(manifest_version(folder),"3.4.0")
        # A folder written by an older SkyTune Setup is never overwritten by the in-app installer.
        self.service.staged_file.parent.mkdir(parents=True,exist_ok=True)
        self.service.staged_file.write_bytes(b"x"*(1024*1024+1))
        with patch.object(AppUpdates,'status',return_value={"status":"available","latest_version":"3.5.0"}):
            with patch('trimline_app_updates.sim.VERSION','3.4.0'):
                with patch('trimline_app_updates.__file__',str(folder/"resources"/"trimline"/"x.py")):
                    with self.assertRaises(ValueError): self.service.install_update()
        (folder/".skytune-install.json").write_text(json.dumps({"app":"SkyTune","version":"3.4.0","terms_version":"2.0","install_id":"x","files":["SkyTune.exe"]}),encoding="utf-8")
        launches=[]
        with patch.object(AppUpdates,'status',return_value={"status":"available","latest_version":"3.5.0"}):
            with patch('trimline_app_updates.sim.VERSION','3.4.0'):
                with patch('trimline_app_updates.__file__',str(folder/"resources"/"trimline"/"x.py")):
                    result=self.service.install_update(launch=launches.append)
        self.assertTrue(result['ok'] and result['restart'])
        self.assertEqual(launches[0][0],str(self.service.staged_file))
        self.assertEqual(launches[0][1:],['/S','/D='+str(folder.resolve())])


if __name__=='__main__':unittest.main()
