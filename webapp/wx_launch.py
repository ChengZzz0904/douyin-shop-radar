"""Start the wx_channel helper with administrator rights without going through PowerShell.

wx_channel needs elevation for its process-proxy driver. A non-elevated VideoHot re-runs itself through the
UAC "runas" verb with LAUNCH_FLAG; that elevated copy only replaces a stale helper and exits.
"""
import argparse
import ctypes
import socket
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

LAUNCH_FLAG = '--wx-helper-launch'
EXIT_OK = 0
EXIT_MISSING = 3
EXIT_PORT_TAKEN = 4

_SEE_MASK_NOCLOSEPROCESS = 0x00000040
_SEE_MASK_NOASYNC = 0x00000100
_SW_HIDE = 0
_ELEVATED_WAIT_MS = 20000


class _ShellExecuteInfo(ctypes.Structure):
    _fields_ = [
        ('cbSize', wintypes.DWORD),
        ('fMask', wintypes.ULONG),
        ('hwnd', wintypes.HWND),
        ('lpVerb', wintypes.LPCWSTR),
        ('lpFile', wintypes.LPCWSTR),
        ('lpParameters', wintypes.LPCWSTR),
        ('lpDirectory', wintypes.LPCWSTR),
        ('nShow', ctypes.c_int),
        ('hInstApp', wintypes.HINSTANCE),
        ('lpIDList', ctypes.c_void_p),
        ('lpClass', wintypes.LPCWSTR),
        ('hkeyClass', wintypes.HKEY),
        ('dwHotKey', wintypes.DWORD),
        ('hIconOrMonitor', wintypes.HANDLE),
        ('hProcess', wintypes.HANDLE),
    ]


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _listening(port: int) -> bool:
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=0.4):
            return True
    except OSError:
        return False


def start_helper(helper, config=None, port: int = 2026) -> int:
    """Needs admin rights: stop our own helper still holding the port, then start a fresh hidden one."""
    import win_process
    helper = Path(helper).resolve()
    if not helper.is_file():
        return EXIT_MISSING
    if _listening(port):
        stale = win_process.pids_for_image(helper)
        if not stale:
            return EXIT_PORT_TAKEN
        for pid in stale:
            win_process.terminate(pid)
        deadline = time.monotonic() + 5
        while _listening(port) and time.monotonic() < deadline:
            time.sleep(0.2)
    args = [str(helper)]
    if config and Path(config).is_file():
        args += ['--config', str(Path(config).resolve())]
    subprocess.Popen(args, cwd=str(helper.parent), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL,
                     creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
    return EXIT_OK


def elevated_command(helper, config=None, port: int = 2026):
    """(executable, parameters) that re-run this app elevated in helper-launch mode."""
    args = [LAUNCH_FLAG, '--helper', str(helper), '--port', str(port)]
    if config:
        args += ['--config', str(config)]
    if getattr(sys, 'frozen', False):
        return sys.executable, subprocess.list2cmdline(args)
    return sys.executable, subprocess.list2cmdline([str(Path(__file__).resolve()), *args])


def _run_elevated(executable: str, parameters: str, verb: str = 'runas') -> int:
    """ShellExecuteEx "runas" and wait for the elevated copy; returns its exit code, -1 if refused or timed out."""
    shell32 = ctypes.WinDLL('shell32', use_last_error=True)
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    shell32.ShellExecuteExW.argtypes = (ctypes.POINTER(_ShellExecuteInfo),)
    shell32.ShellExecuteExW.restype = wintypes.BOOL
    kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)

    info = _ShellExecuteInfo()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = _SEE_MASK_NOCLOSEPROCESS | _SEE_MASK_NOASYNC
    info.lpVerb = verb
    info.lpFile = executable
    info.lpParameters = parameters
    info.lpDirectory = str(Path(executable).parent)
    info.nShow = _SW_HIDE
    if not shell32.ShellExecuteExW(ctypes.byref(info)) or not info.hProcess:
        return -1
    try:
        if kernel32.WaitForSingleObject(info.hProcess, _ELEVATED_WAIT_MS) != 0:
            return -1
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(info.hProcess, ctypes.byref(code)):
            return -1
        return int(code.value)
    finally:
        kernel32.CloseHandle(info.hProcess)


def launch(helper, config=None, port: int = 2026) -> bool:
    """Start wx_channel elevated; shows one UAC prompt when VideoHot itself is not elevated."""
    if is_admin():
        return start_helper(helper, config, port) == EXIT_OK
    return _run_elevated(*elevated_command(helper, config, port)) == EXIT_OK


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if LAUNCH_FLAG in argv:
        argv = argv[argv.index(LAUNCH_FLAG) + 1:]
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--helper', required=True)
    parser.add_argument('--config')
    parser.add_argument('--port', type=int, default=2026)
    opts, _ = parser.parse_known_args(argv)
    return start_helper(opts.helper, opts.config, opts.port)


if __name__ == '__main__':
    raise SystemExit(main())
