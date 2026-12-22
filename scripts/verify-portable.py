#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Audit and smoke-test a relocated macOS arm64 TriCore toolchain."""
from pathlib import Path
import argparse
import json
import os
import re
import subprocess
import tempfile

parser = argparse.ArgumentParser(
    description='Audit and smoke-test a relocated macOS arm64 TriCore toolchain.'
)
parser.add_argument('toolchain', type=Path)
parser.add_argument('--report', type=Path)
parser.add_argument('--deny-path', action='append', default=[])
args = parser.parse_args()
root = args.toolchain.resolve()
manifest = json.loads((root / 'PORTABLE-MANIFEST.json').read_text())
report = {
    'toolchain': str(root),
    'checks': [],
    'loaded_host_libraries': [],
    'denied_paths': args.deny_path,
}
loaded = set()


def run(command, cwd=None, traced=False, isolated=False):
    env = {
        'PATH': '/usr/bin:/bin:/usr/sbin:/sbin',
        'LC_ALL': 'C',
        'TMPDIR': os.environ.get('TMPDIR', '/tmp'),
    }
    if isolated and args.deny_path:
        rules = ' '.join(
            '(subpath ' + json.dumps(p, ensure_ascii=False) + ')'
            for p in args.deny_path
        )
        profile = '(version 1) (allow default) (deny file-read* ' + rules + ')'
        # Trace only the toolchain. Some CI hosts also trace sandbox-exec itself
        # if DYLD_PRINT_LIBRARIES is exported to the launcher process.
        if traced:
            command = ['/usr/bin/env', 'DYLD_PRINT_LIBRARIES=1', *command]
        command = ['/usr/bin/sandbox-exec', '-p', profile, *command]
    elif traced:
        env['DYLD_PRINT_LIBRARIES'] = '1'
    proc = subprocess.run(command, env=env, cwd=cwd, text=True, capture_output=True)
    if proc.returncode:
        raise RuntimeError('Command failed: ' + repr(command) + '\n' + proc.stderr)
    for line in proc.stderr.splitlines():
        if line.startswith('dyld['):
            match = re.search(r' (/.*)$', line)
            if match:
                path = match.group(1)
                loaded.add(path)
                if not path.startswith(('/usr/lib/', '/System/Library/', str(root) + '/')):
                    raise RuntimeError('Unexpected runtime dependency: ' + path)
    return proc.stdout, proc.stderr


for entry in manifest['macho_files']:
    path = root / entry['path']
    output, _ = run(['/usr/bin/otool', '-L', str(path)])
    for line in output.splitlines()[1:]:
        dependency = line.strip().split(' (')[0]
        if dependency.startswith(('/usr/lib/', '/System/Library/')):
            continue
        if not dependency.startswith('@loader_path/'):
            raise RuntimeError('Nonportable dependency: ' + dependency)
        resolved = (path.parent / dependency.removeprefix('@loader_path/')).resolve()
        if not resolved.is_relative_to(root) or not resolved.is_file():
            raise RuntimeError('Missing bundled dependency: ' + dependency)
report['checks'].append(
    f'All {len(manifest["macho_files"])} Mach-O files use only bundled or system dependencies'
)

for relative in manifest['changed_host_tools']:
    run(['/usr/bin/codesign', '--verify', '--strict', str(root / relative)])
report['checks'].append('All modified Mach-O signatures verified')

with tempfile.TemporaryDirectory(prefix='tricore-portable-') as name:
    scratch = Path(name)
    (scratch / 'probe.c').write_text('''#include <stdint.h>
#include <string.h>
#include <math.h>
volatile double input=0.5;
volatile double result;
char buffer[16];
void probe_entry(void) {
 memcpy(buffer, "TriCore", 8); result=sin(input); for (;;) {}
}
''')
    (scratch / 'probe.cpp').write_text('''#include <array>
#include <algorithm>
#include <cstdint>
volatile std::uint32_t cpp_result;
extern "C" void cpp_entry() {
 std::array<std::uint32_t,4> a{4,1,3,2};
 std::sort(a.begin(),a.end()); cpp_result=a[0]; for (;;) {}
}
''')
    (scratch / 'probe.ld').write_text('''ENTRY(probe_entry)
MEMORY { ROM (rx) : ORIGIN = 0x80000000, LENGTH = 1M
         RAM (rw) : ORIGIN = 0x70000000, LENGTH = 64K }
SECTIONS {
 .text : { *(.text*) *(.rodata*) *(.sdata2*) *(.zdata2*) } > ROM
 .data : { *(.data*) *(.sdata*) *(.zdata*) } > RAM
 .bss (NOLOAD) : { *(.bss*) *(.sbss*) *(.zbss*) *(COMMON) } > RAM
}
''')

    def tc(tool, *flags):
        return run(
            [str(root / 'bin' / ('tricore-elf-' + tool)), *flags],
            cwd=scratch,
            traced=True,
            isolated=True,
        )

    tc('gcc', '-mcpu=tc26xx', '-O2', '-fno-builtin', '-c', 'probe.c', '-o', 'probe.o')
    report['checks'].append('C compile, libc/math headers and assembler')
    tc('gcc', '-mcpu=tc26xx', '-nostartfiles', '-T', 'probe.ld', 'probe.o', '-lm', '-o', 'probe.elf')
    report['checks'].append('C link with libc, libm and libgcc')
    tc('g++', '-mcpu=tc26xx', '-std=c++17', '-O2', '-fno-exceptions', '-fno-rtti',
       '-c', 'probe.cpp', '-o', 'probe-cpp.o')
    tc('g++', '-mcpu=tc26xx', '-nostartfiles', '-T', 'probe.ld', '-Wl,-e,cpp_entry',
       'probe-cpp.o', '-o', 'probe-cpp.elf')
    report['checks'].append('C++17 standard headers, compile and minimal link')
    tc('ar', 'rcs', 'libprobe.a', 'probe.o')
    tc('objcopy', '-O', 'ihex', 'probe.elf', 'probe.hex')
    tc('objcopy', '-O', 'binary', 'probe.elf', 'probe.bin')
    header, _ = tc('readelf', '-h', 'probe.elf')
    assert 'Infineon Tricore' in header and 'TC1.6.1' in header
    undefined, _ = tc('nm', '-u', 'probe.elf')
    assert not undefined.strip(), undefined
    report['checks'].append('Archive, HEX/BIN export, TC1.6.1 ELF with no unresolved symbols')
    tc('gcc', '-mcpu=tc26xx', '-O2', '-fno-builtin', '-flto', '-nostartfiles',
       '-T', 'probe.ld', 'probe.c', '-lm', '-o', 'probe-lto.elf')
    tc('lto-dump', '--version')
    report['checks'].append('LTO compile and link, lto-dump startup')
    for library in ('libgcc.a', 'libc.a', 'libm.a', 'libstdc++.a'):
        located, _ = tc('gcc', '-mcpu=tc26xx', '-print-file-name=' + library)
        assert Path(located.strip()).resolve().is_relative_to(root), located
    report['checks'].append('All TC26xx target library search paths resolve inside the relocated toolchain')

bundled_host_libs = sorted(
    p.name for p in (root / 'lib' / 'host').glob('*.dylib')
) if (root / 'lib' / 'host').is_dir() else []
for prefix in ('libisl.', 'libmpc.', 'libmpfr.', 'libgmp.'):
    assert any(
        Path(p).name.startswith(prefix) and '/lib/host/' in p for p in loaded
    ), f'Expected bundled host library matching {prefix}* to be loaded; loaded={sorted(loaded)}'
for library in bundled_host_libs:
    assert any(p.endswith('/lib/host/' + library) for p in loaded), library
report['loaded_host_libraries'] = sorted(p for p in loaded if p.startswith(str(root)))
report['checks'].append(
    f'dyld trace confirms all {len(bundled_host_libs)} bundled host libraries were actually loaded'
)
report['status'] = 'passed'
text = json.dumps(report, indent=2, ensure_ascii=False) + '\n'
if args.report:
    args.report.write_text(text)
print(text)
