"""Reject mixed-architecture or machine-specific dependencies before creating a DMG."""
import plistlib
import sys
from pathlib import Path

from macholib import mach_o
from macholib.MachO import MachO
from macholib.util import is_platform_file


def check_binary(path, arch, minimum):
    for header in MachO(str(path)).headers:
        if mach_o.CPU_TYPE_NAMES[header.header.cputype].lower() == arch:
            break
    else:
        raise SystemExit(f'{path} 缺少 {arch} 版本')

    for command, data, _ in header.commands:
        if command.cmd == mach_o.LC_BUILD_VERSION and data.platform == 1:
            version = data.minos
            break
        if command.cmd == mach_o.LC_VERSION_MIN_MACOSX:
            version = data.version
            break
    else:
        raise SystemExit(f'{path} 缺少 macOS 版本信息')
    target = (version >> 16, (version >> 8) & 255, version & 255)
    if target > minimum:
        raise SystemExit(f'{path} 要求 macOS {".".join(map(str, target))}')
    for _, _, dep in header.walkRelocatables():
        if not dep.startswith(('@loader_path/', '@rpath/', '@executable_path/', '/System/Library/', '/usr/lib/')):
            raise SystemExit(f'{path} 依赖外部路径 {dep}')


if __name__ == '__main__':
    contents = Path(sys.argv[1]) / 'Contents'
    cpu = sys.argv[2]
    info = plistlib.loads((contents / 'Info.plist').read_bytes())
    deployment = info['LSMinimumSystemVersion']
    minimum = tuple(map(int, deployment.split('.'))) + (0,)
    count = 0
    for path in contents.rglob('*'):
        if path.is_file() and is_platform_file(path):
            check_binary(path, cpu, minimum)
            count += 1
    if not count:
        raise SystemExit('应用中未找到 Mach-O 文件')
    print(f'{cpu} / macOS {deployment} 兼容性检查通过，共 {count} 个原生文件')
