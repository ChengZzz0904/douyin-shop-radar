"""Platform-specific contracts of the macOS distribution."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

WEBAPP = Path(__file__).resolve().parent
ROOT = WEBAPP.parent
for _p in (str(WEBAPP), str(ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import app_paths
import env_setup
import updater
from providers import channels


class MacAppTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(tmp).resolve()
        self.enterContext(patch.dict(os.environ, {'VCA_DATA_DIR': '', 'PATH': '/usr/bin:/bin'}))
        self.enterContext(patch.object(Path, 'home', return_value=self.root))
        self.enterContext(patch.object(sys, 'platform', 'darwin'))
        self.enterContext(patch.object(app_paths, 'is_frozen', return_value=True))
        self.enterContext(patch.object(app_paths, 'app_root', return_value=self.root / 'Frameworks'))
        self.enterContext(patch.object(app_paths, 'exe_dir', return_value=self.root / 'MacOS'))

    def test_data_outside_bundle_and_explicit_override(self):
        (self.root / 'MacOS/data').mkdir(parents=True)
        self.assertFalse(app_paths.is_portable_mode())
        self.assertEqual(app_paths.data_dir(), self.root / 'Library/Application Support/VideoHot')
        os.environ['VCA_DATA_DIR'] = str(self.root / '用户 数据')
        self.assertEqual(app_paths.data_dir(), self.root / '用户 数据')
        self.assertTrue(app_paths.data_dir().is_dir())

    def test_finder_path_and_shared_node(self):
        for rel in ['runtime/ffmpeg/ffmpeg', 'runtime/ffmpeg/ffprobe', 'playwright/driver/node']:
            tool = app_paths.app_root() / rel
            tool.parent.mkdir(parents=True, exist_ok=True)
            tool.touch(mode=0o755)
        app_paths.inject_bundled_path()
        self.assertEqual(app_paths.resolve_node(), str(tool))
        self.assertEqual(app_paths.resolve_ffmpeg(), str(app_paths.app_root() / 'runtime/ffmpeg/ffmpeg'))
        path = os.environ['PATH']
        app_paths.inject_bundled_path()
        self.assertEqual(os.environ['PATH'], path)

    def test_macos_updater_ignores_windows_assets_and_matches_arch(self):
        self.assertEqual(updater.install_mode(), 'macos')
        release = {'assets': [{'name': 'VideoHot-v2.0.0-Setup.exe'}, {'name': 'VideoHot-v2.0.0-Portable-win64.zip'}]}
        self.assertEqual(updater._pick_release_assets(release, 'macos'), (None, None))
        with patch.object(updater.platform, 'machine', return_value='arm64'):
            release['assets'].append({'name': 'VideoHot-v2.0.0-macos-x86_64.zip'})
            self.assertEqual(updater._pick_release_assets(release, 'macos'), (None, None))
            arm_zip = {'name': 'VideoHot-v2.0.0-macos-arm64.zip'}
            release['assets'].append(arm_zip)
            self.assertEqual(updater._pick_release_assets(release, 'macos'), (arm_zip, None))

    def test_setup_does_not_modify_application(self):
        with (
            patch.object(env_setup, '_run_cmd') as run,
            patch('asr_worker.is_available', return_value=False),
            patch.object(env_setup, 'find_spec', return_value=object()),
        ):
            self.assertFalse(env_setup.setup_asr()['ok'])
            self.assertTrue(env_setup.setup_douyin()['ok'])
            run.assert_not_called()

    def test_builtin_channels_help(self):
        with patch.object(channels, '_is_local_port_open', return_value=False), \
             patch('wx_helper_macos.is_cert_trusted_macos', return_value=False):
            status = channels.probe_channels_status({})
        self.assertIn('根证书', status['message'])
        self.assertNotIn('Windows', status['health_item']['hint'])

    @unittest.skipUnless(sys.platform == 'darwin', 'Cocoa desktop only')
    def test_loopback_startup_does_not_require_reverse_dns(self):
        import macos_app
        with patch('socket.gethostbyaddr', side_effect=AssertionError('unexpected DNS query')):
            with macos_app.local_server(Mock(), 0) as server:
                self.assertEqual(server.socket.getsockname()[0], '127.0.0.1')
                self.assertGreater(server.port, 0)

    @unittest.skipUnless(sys.platform == 'darwin', 'Cocoa desktop only')
    def test_second_launch_uses_actual_port_and_lock_is_released(self):
        import macos_app
        focus = Mock(return_value=True)
        with macos_app.lock_instance(self.root, focus) as handle:
            handle.write('7807')
            handle.flush()
            self.assertIsNone(macos_app.lock_instance(self.root, focus))
            focus.assert_called_once_with(7807)
        with macos_app.lock_instance(self.root, focus) as handle:
            self.assertEqual(handle.read(), '')


if __name__ == '__main__':
    unittest.main()
