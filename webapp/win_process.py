"""Minimal Win32 process helpers (toolhelp snapshot, image path, terminate) shared by WeChat and helper logic."""
import ctypes
from ctypes import wintypes
from pathlib import Path

_PROCESS_TERMINATE = 0x0001
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


class _ProcessEntry(ctypes.Structure):
    _fields_ = [
        ('dwSize', wintypes.DWORD),
        ('cntUsage', wintypes.DWORD),
        ('th32ProcessID', wintypes.DWORD),
        ('th32DefaultHeapID', ctypes.c_void_p),
        ('th32ModuleID', wintypes.DWORD),
        ('cntThreads', wintypes.DWORD),
        ('th32ParentProcessID', wintypes.DWORD),
        ('pcPriClassBase', ctypes.c_long),
        ('dwFlags', wintypes.DWORD),
        ('szExeFile', wintypes.WCHAR * 260),
    ]


def _kernel32():
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    k32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    k32.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                               ctypes.POINTER(wintypes.DWORD))
    k32.TerminateProcess.restype = wintypes.BOOL
    k32.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
    k32.Process32FirstW.argtypes = (wintypes.HANDLE, ctypes.POINTER(_ProcessEntry))
    k32.Process32NextW.argtypes = (wintypes.HANDLE, ctypes.POINTER(_ProcessEntry))
    k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    return k32


def processes() -> list:
    """[(pid, lower-case exe name)] for every running process."""
    k32 = _kernel32()
    snap = k32.CreateToolhelp32Snapshot(0x00000002, 0)
    if not snap or snap == wintypes.HANDLE(-1).value:
        raise OSError('process snapshot failed')
    try:
        entry = _ProcessEntry()
        entry.dwSize = ctypes.sizeof(_ProcessEntry)
        found = []
        ok = k32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            found.append((int(entry.th32ProcessID), str(entry.szExeFile or '').lower()))
            ok = k32.Process32NextW(snap, ctypes.byref(entry))
        return found
    finally:
        k32.CloseHandle(snap)


def image_path(pid: int) -> str:
    """Full executable path of pid, or '' when it cannot be queried."""
    k32 = _kernel32()
    handle = k32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ''
    try:
        size = wintypes.DWORD(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        return buf.value if k32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)) else ''
    finally:
        k32.CloseHandle(handle)


def pids_for_image(exe) -> list:
    """PIDs whose executable is exactly exe (case-insensitive full path match)."""
    target = str(Path(exe).resolve()).lower()
    name = Path(target).name
    return [pid for pid, proc in processes()
            if proc == name and image_path(pid).lower() == target]


def terminate(pid: int) -> bool:
    k32 = _kernel32()
    handle = k32.OpenProcess(_PROCESS_TERMINATE, False, pid)
    if not handle:
        return False
    try:
        return bool(k32.TerminateProcess(handle, 1))
    finally:
        k32.CloseHandle(handle)
