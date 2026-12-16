"""Detect and switch off WeChat 4.2+ native Channels (LiteApp) takeover that hides the page from wx_channel.

WeChat 4.2 renders 视频号 natively when engineConfig.json has featureSwitch.handleFinder=true, so the
channels.weixin.qq.com page never loads and wx_channel cannot inject. Setting it to false restores the web page.
"""
import ctypes
import json
import os
import re
import shutil
import sys
import time
from ctypes import wintypes
from pathlib import Path

BACKUP_SUFFIX = '.wx-channel.bak'
_CONFIG_GLOB = '*/xworker/liteapp/local/packages/*/engineConfig/*/dist/engineConfig.json'
_SWITCH_ON = re.compile(r'("handleFinder"\s*:\s*)true\b')
_CACHE_TTL = 5.0
_cache = {'at': 0.0, 'root': None, 'value': None}

WECHAT_RUNNING_MESSAGE = ('电脑微信仍在运行。请在屏幕右下角托盘右键微信图标选择「退出微信」'
                          '（只关闭窗口不算退出），然后再点「一键修复视频号」。')


class WeChatRunning(RuntimeError):
    pass


def config_root():
    appdata = os.environ.get('APPDATA')
    return Path(appdata) / 'Tencent' / 'xwechat' / 'radium' / 'users' if appdata else None


def find_configs(root=None) -> list:
    root = root or config_root()
    if not root or not Path(root).is_dir():
        return []
    return sorted(Path(root).glob(_CONFIG_GLOB))


def _load(path: Path):
    raw = path.read_bytes()
    text = raw.decode('utf-8-sig')
    return text, json.loads(text), raw.startswith(b'\xef\xbb\xbf')


def handle_finder(path: Path):
    """Return featureSwitch.handleFinder as bool, or None when absent or unreadable."""
    try:
        _, data, _ = _load(Path(path))
    except (OSError, ValueError):
        return None
    switches = data.get('featureSwitch') if isinstance(data, dict) else None
    value = switches.get('handleFinder') if isinstance(switches, dict) else None
    return value if isinstance(value, bool) else None


def finder_status(root=None, *, use_cache: bool = True) -> dict:
    """mode: native (some account renders Channels natively), web (all switched off) or unknown (no config)."""
    now = time.monotonic()
    cached = _cache['value']
    if use_cache and cached is not None and _cache['root'] == root and now - _cache['at'] < _CACHE_TTL:
        return {**cached, 'native_configs': list(cached['native_configs'])}
    configs = find_configs(root)
    native = [str(p) for p in configs if handle_finder(p) is True]
    value = {
        'mode': 'native' if native else ('web' if configs else 'unknown'),
        'configs': len(configs),
        'native_configs': native,
    }
    _cache.update(at=now, root=root, value=value)
    return {**value, 'native_configs': list(native)}


def _kernel32():
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    k32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    k32.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                               ctypes.POINTER(wintypes.DWORD))
    k32.Process32FirstW.argtypes = (wintypes.HANDLE, ctypes.POINTER(_ProcessEntry))
    k32.Process32NextW.argtypes = (wintypes.HANDLE, ctypes.POINTER(_ProcessEntry))
    k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    return k32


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


def _processes(k32) -> list:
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


def _image_path(k32, pid: int) -> str:
    handle = k32.OpenProcess(0x1000, False, pid)
    if not handle:
        return ''
    try:
        size = wintypes.DWORD(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        return buf.value if k32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)) else ''
    finally:
        k32.CloseHandle(handle)


def personal_wechat_running():
    """True while personal WeChat or its WeChatAppEx children run; WeCom (企业微信) WeChatAppEx is ignored."""
    if not sys.platform.startswith('win'):
        return None
    try:
        k32 = _kernel32()
        for pid, name in _processes(k32):
            if name in ('weixin.exe', 'wechat.exe'):
                return True
            if name == 'wechatappex.exe':
                path = _image_path(k32, pid).lower()
                if not path or '\\wxwork\\' not in path:
                    return True
        return False
    except Exception:
        return None


def _switch_file(path: Path):
    text, data, bom = _load(path)
    patched_text, count = _SWITCH_ON.subn(r'\1false', text)
    if count != 1:
        raise ValueError('未找到唯一的 handleFinder 开关，已跳过')
    data['featureSwitch']['handleFinder'] = False
    if json.loads(patched_text) != data:
        raise ValueError('配置结构与预期不符，已跳过')
    backup = path.with_name(path.name + BACKUP_SUFFIX)
    if not backup.exists():
        shutil.copy2(path, backup)
    tmp = path.with_name(path.name + '.videohot-tmp')
    tmp.write_bytes((b'\xef\xbb\xbf' if bom else b'') + patched_text.encode('utf-8'))
    os.replace(tmp, path)


def switch_to_web(root=None, *, wechat_running=None) -> dict:
    """Back up and set handleFinder=false in every account config; refuses while personal WeChat runs."""
    running = personal_wechat_running() if wechat_running is None else wechat_running
    if running is not False:
        raise WeChatRunning(WECHAT_RUNNING_MESSAGE)
    changed, failed = [], []
    for path in find_configs(root):
        if handle_finder(path) is not True:
            continue
        try:
            _switch_file(path)
            changed.append(str(path))
        except (OSError, ValueError) as e:
            failed.append({'path': str(path), 'error': str(e)})
    _cache['value'] = None
    return {**finder_status(root, use_cache=False), 'changed': changed, 'failed': failed}
