"""Elevated wx_channel start without PowerShell: argument round-trip, stale-helper replacement, accounts wiring."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import wx_launch


@unittest.skipUnless(sys.platform.startswith('win'), 'Windows wx_channel launcher')
class StartHelperTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name) / 'wx channel'
        self.dir.mkdir()
        self.helper = self.dir / 'wx_channel.exe'
        self.helper.write_bytes(b'')
        self.config = Path(self.tmp.name) / 'runtime.yaml'
        self.config.write_text('finder_mode: web\n', encoding='utf-8')

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_helper(self):
        with mock.patch.object(wx_launch.subprocess, 'Popen') as popen:
            code = wx_launch.start_helper(self.dir / 'absent.exe', self.config)
        self.assertEqual(code, wx_launch.EXIT_MISSING)
        popen.assert_not_called()

    def test_starts_hidden_with_config(self):
        with mock.patch.object(wx_launch, '_listening', return_value=False), \
             mock.patch.object(wx_launch.subprocess, 'Popen') as popen:
            self.assertEqual(wx_launch.start_helper(self.helper, self.config), wx_launch.EXIT_OK)
        args, kwargs = popen.call_args
        self.assertEqual(args[0], [str(self.helper.resolve()), '--config', str(self.config.resolve())])
        self.assertEqual(kwargs['cwd'], str(self.dir.resolve()))
        self.assertTrue(kwargs['creationflags'] & subprocess.CREATE_NO_WINDOW)

    def test_port_owned_by_other_program_is_left_alone(self):
        import win_process
        with mock.patch.object(wx_launch, '_listening', return_value=True), \
             mock.patch.object(win_process, 'pids_for_image', return_value=[]), \
             mock.patch.object(win_process, 'terminate') as terminate, \
             mock.patch.object(wx_launch.subprocess, 'Popen') as popen:
            code = wx_launch.start_helper(self.helper, self.config)
        self.assertEqual(code, wx_launch.EXIT_PORT_TAKEN)
        terminate.assert_not_called()
        popen.assert_not_called()

    def test_replaces_own_stale_helper(self):
        import win_process
        with mock.patch.object(wx_launch, '_listening', side_effect=[True, False]), \
             mock.patch.object(win_process, 'pids_for_image', return_value=[4321]), \
             mock.patch.object(win_process, 'terminate', return_value=True) as terminate, \
             mock.patch.object(wx_launch.subprocess, 'Popen') as popen:
            self.assertEqual(wx_launch.start_helper(self.helper, self.config), wx_launch.EXIT_OK)
        terminate.assert_called_once_with(4321)
        popen.assert_called_once()


@unittest.skipUnless(sys.platform.startswith('win'), 'Windows command-line quoting')
class ElevationTests(unittest.TestCase):
    helper = Path(r'C:\Program Files\VideoHot\wx channel\wx_channel.exe')
    config = Path(r'D:\VideoHot Data\wx_channel.runtime.yaml')

    def test_frozen_command_round_trips_through_main(self):
        with mock.patch.object(sys, 'frozen', True, create=True), \
             mock.patch.object(sys, 'executable', r'C:\Program Files\VideoHot\VideoHot.exe'):
            exe, params = wx_launch.elevated_command(self.helper, self.config, 2026)
        self.assertEqual(exe, r'C:\Program Files\VideoHot\VideoHot.exe')
        self.assertNotIn('powershell', (exe + params).lower())
        with mock.patch.object(wx_launch, 'start_helper', return_value=0) as start:
            self.assertEqual(wx_launch.main(['--ignored', *_split(params)]), 0)
        start.assert_called_once_with(str(self.helper), str(self.config), 2026)

    def test_source_command_runs_this_module(self):
        with mock.patch.object(sys, 'frozen', False, create=True):
            exe, params = wx_launch.elevated_command(self.helper, None, 2026)
        self.assertEqual(exe, sys.executable)
        args = _split(params)
        self.assertEqual(Path(args[0]), Path(wx_launch.__file__).resolve())
        self.assertIn(wx_launch.LAUNCH_FLAG, args)
        self.assertNotIn('--config', args)

    def test_launch_elevates_only_when_needed(self):
        with mock.patch.object(wx_launch, 'is_admin', return_value=True), \
             mock.patch.object(wx_launch, 'start_helper', return_value=0) as start, \
             mock.patch.object(wx_launch, '_run_elevated') as elevated:
            self.assertTrue(wx_launch.launch(self.helper, self.config, 2026))
        start.assert_called_once()
        elevated.assert_not_called()

        with mock.patch.object(wx_launch, 'is_admin', return_value=False), \
             mock.patch.object(wx_launch, 'start_helper') as start, \
             mock.patch.object(wx_launch, '_run_elevated', return_value=-1) as elevated:
            self.assertFalse(wx_launch.launch(self.helper, self.config, 2026))
        start.assert_not_called()
        elevated.assert_called_once_with(*wx_launch.elevated_command(self.helper, self.config, 2026))


@unittest.skipUnless(sys.platform.startswith('win'), 'Win32 process APIs')
class WinProcessTests(unittest.TestCase):
    def test_finds_current_interpreter(self):
        import win_process
        own = win_process.image_path(os.getpid())
        self.assertTrue(own)
        self.assertIn(os.getpid(), win_process.pids_for_image(own))
        self.assertIn(os.getpid(), win_process.pids_for_image(own.upper()))

    def test_shell_execute_waits_and_returns_exit_code(self):
        code = wx_launch._run_elevated(sys.executable, '-c "raise SystemExit(7)"', verb='open')
        self.assertEqual(code, 7)


class AccountsWiringTests(unittest.TestCase):
    def test_windows_helper_start_never_uses_powershell(self):
        import accounts
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        helper = Path(tmp.name) / 'wx_channel.exe'
        helper.write_bytes(b'')
        cfg = Path(tmp.name) / 'runtime.yaml'
        with mock.patch.object(accounts, 'WX_HELPER', helper), \
             mock.patch.object(accounts, '_ensure_wx_runtime_config', return_value=cfg), \
             mock.patch.object(accounts, 'wx_helper_port', return_value=2026), \
             mock.patch.object(accounts.sys, 'platform', 'win32'), \
             mock.patch.object(wx_launch, 'launch', return_value=True) as launch, \
             mock.patch.object(accounts.subprocess, 'Popen') as popen:
            self.assertTrue(accounts._popen_wx_helper())
        launch.assert_called_once_with(helper, cfg, 2026)
        popen.assert_not_called()


def _split(params: str) -> list:
    """Split exactly like the elevated process will (CommandLineToArgvW); argv[0] is a placeholder."""
    import ctypes
    from ctypes import wintypes
    shell32 = ctypes.WinDLL('shell32')
    shell32.CommandLineToArgvW.restype = ctypes.POINTER(wintypes.LPWSTR)
    shell32.CommandLineToArgvW.argtypes = (wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int))
    count = ctypes.c_int()
    argv = shell32.CommandLineToArgvW('x.exe ' + params, ctypes.byref(count))
    try:
        return [argv[i] for i in range(1, count.value)]
    finally:
        ctypes.windll.kernel32.LocalFree(argv)


if __name__ == '__main__':
    unittest.main()
