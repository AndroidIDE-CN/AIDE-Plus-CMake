"""Inspect every ELF and resolve its imports against the API 26 NDK stubs."""
from functools import cache
import re
import subprocess

ALLOWED = {'libc.so', 'libm.so', 'libdl.so', 'libz.so', 'liblog.so'}
TOOLS = {'cmake', 'ninja', 'cpack', 'ctest'}


def readelf(path, *args):
    return subprocess.check_output(['readelf', '-W', *args, path], text=True)


def symbols(text, imported):
    found = set()
    for line in text.splitlines():
        fields = line.split()
        if len(fields) < 8 or fields[4] not in ('WEAK', 'GLOBAL') or (fields[6] == 'UND') != imported:
            continue
        name = fields[7].replace('@@', '@')
        # Bundled zstd optionally calls user-provided profiling hooks, not libc.
        if fields[4] == 'WEAK' and re.fullmatch('ZSTD_trace_(de)?compress_(begin|end)', name):
            continue
        found.add(name)
        if not imported:
            found.add(name.split('@')[0])
    return found


@cache
def exports(stub):
    return symbols(readelf(stub, '--dyn-syms'), False)


def dependencies(text):
    needed = set(re.findall(r'\(NEEDED\).*?\[([^]]+)\]', text))
    if (not re.search(r'Type:\s+DYN\b', text) or 'AArch64' not in text or 'ELF64' not in text
            or '[Requesting program interpreter: /system/bin/linker64]' not in text
            or not re.search(r'\(FLAGS_1\).*\bPIE\b', text) or 'DYNAMIC' not in text
            or not {'libc.so'} <= needed <= ALLOWED or 'RUNPATH' in text or 'RPATH' in text):
        raise ValueError(f'Expected Android AArch64 dynamic PIE, NEEDED={needed}')
    return needed


def check_tree(root, ndk):
    stubs = ndk / 'toolchains/llvm/prebuilt/linux-x86_64/sysroot/usr/lib/aarch64-linux-android/26'
    expected = {root/'bin'/tool for tool in TOOLS}
    seen = set()
    for path in sorted(root.rglob('*')):
        if path.is_symlink():
            raise ValueError(f'Unexpected link: {path}')
        if not path.is_file():
            continue
        with path.open('rb') as f:
            if f.read(4) != b'\x7fELF':
                if path.suffix == '.so' or path.parent == root/'bin':
                    raise ValueError(f'Non-ELF binary: {path}')
                continue
        needed = dependencies(readelf(path, '-hld'))
        missing = symbols(readelf(path, '--dyn-syms'), True) - set().union(*(exports(stubs / n) for n in needed))
        if missing:
            raise ValueError(f'{path}: unavailable on API 26: {sorted(missing)}')
        seen.add(path)
        print(f'{path.name}: AArch64 PIE /system/bin/linker64 API 26 {sorted(needed)}')
    if seen != expected:
        raise ValueError(f'Unexpected ELF layout: {seen ^ expected}')
