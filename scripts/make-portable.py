#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
from pathlib import Path
import argparse
import hashlib
import json
import os
import shutil
import subprocess

parser = argparse.ArgumentParser(description='Copy a macOS TriCore toolchain and bundle non-system host dylibs.')
parser.add_argument('toolchain', type=Path)
parser.add_argument('output', type=Path)
parser.add_argument('--aurix', action='store_true', help='Bundle the auxiliary USB, OpenOCD and GDB tools')
parser.add_argument('--max-minos', help='Reject host binaries requiring a newer macOS version')
args = parser.parse_args()
SOURCE = args.toolchain.resolve()
DEST = args.output.resolve()
required = ['bin/aurix-usb', 'direct/bin/openocd', 'bin/tricore-elf-gdb'] if args.aurix else ['bin/tricore-elf-gcc']
for name in required:
    if not (SOURCE / name).is_file():
        raise SystemExit('Missing input: ' + name)
SYSTEM_PREFIXES = ('/usr/lib/', '/System/Library/')
MAGICS = {b'\xcf\xfa\xed\xfe', b'\xce\xfa\xed\xfe', b'\xfe\xed\xfa\xcf',
          b'\xfe\xed\xfa\xce', b'\xca\xfe\xba\xbe', b'\xbe\xba\xfe\xca'}

def run(*args):
    return subprocess.check_output(args, text=True, stderr=subprocess.STDOUT)

def macho_files(root):
    for path in root.rglob('*'):
        if path.is_file():
            with path.open('rb') as stream:
                if stream.read(4) in MAGICS:
                    yield path

def dependencies(path):
    return [line.strip().split(' (')[0]
            for line in run('otool', '-L', str(path)).splitlines()[1:]]

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

if DEST.exists():
    raise SystemExit(f'Staging directory already exists: {DEST}')
DEST.parent.mkdir(parents=True, exist_ok=True)
shutil.copytree(SOURCE, DEST)
hosts = list(macho_files(DEST))
external = {}
queue = hosts[:]
seen = set()
while queue:
    path = queue.pop(0)
    if path in seen:
        continue
    seen.add(path)
    for dep in dependencies(path):
        if dep.startswith(SYSTEM_PREFIXES):
            continue
        if dep.startswith('@loader_path/'):
            resolved = (path.parent / dep.removeprefix('@loader_path/')).resolve()
            if not resolved.is_relative_to(DEST) or not resolved.is_file():
                raise RuntimeError(f'Invalid existing bundled dependency: {dep}')
            continue
        if not dep.startswith('/'):
            raise RuntimeError(f'Unexpected dependency {dep} in {path}')
        original = Path(dep)
        if original == path:
            continue
        if not original.is_file():
            raise RuntimeError(f'Missing dependency: {dep}')
        external[dep] = original
        queue.append(original)

runtime = DEST / 'lib' / 'host'
runtime.mkdir(parents=True, exist_ok=True)
names = [p.name for p in external.values()]
if len(set(names)) != len(names):
    raise RuntimeError('Duplicate library basenames')
libraries = []
for original in external.values():
    target = runtime / original.name
    shutil.copy2(original, target)
    libraries.append(target)

changed = []
for path in hosts + libraries:
    deps = dependencies(path)
    edits = ['install_name_tool']
    if path in libraries:
        edits.extend(['-id', '@loader_path/' + path.name])
    for dep in deps:
        if dep in external:
            # A dylib's own LC_ID_DYLIB is handled by -id.
            if path in libraries and Path(dep).name == path.name:
                continue
            relative = os.path.relpath(runtime / Path(dep).name, path.parent)
            edits.extend(['-change', dep, '@loader_path/' + relative])
    if len(edits) > 1:
        edits.append(str(path))
        run(*edits)
        run('codesign', '--force', '--sign', '-', str(path))
        run('codesign', '--verify', '--strict', str(path))
        changed.append(str(path.relative_to(DEST)))

audited = []
minimum_versions = {}
for path in macho_files(DEST):
    deps = dependencies(path)
    for dep in deps:
        if dep.startswith(SYSTEM_PREFIXES):
            continue
        if not dep.startswith('@loader_path/'):
            raise RuntimeError(f'Nonportable dependency: {path}: {dep}')
        resolved = (path.parent / dep.removeprefix('@loader_path/')).resolve()
        if not resolved.is_relative_to(DEST.resolve()) or not resolved.is_file():
            raise RuntimeError(f'Invalid bundled dependency: {dep}')
    build = run('otool', '-l', str(path)).splitlines()
    versions = [line.strip() for line in build
                if line.strip().startswith(('minos ', 'version '))]
    minimum_versions[str(path.relative_to(DEST))] = versions
    if args.max_minos:
        minos = [v.split()[1] for v in versions if v.startswith('minos ')]
        if not minos or any(tuple(map(int, v.split('.')[:2])) > tuple(map(int, args.max_minos.split('.'))) for v in minos):
            raise RuntimeError(f'Unexpected deployment target for {path}: {minos}')
        if run('lipo', '-archs', str(path)).strip() != 'arm64':
            raise RuntimeError(f'Expected an arm64 host binary: {path}')
        run('codesign', '--verify', '--strict', str(path))
    audited.append({'path': str(path.relative_to(DEST)), 'sha256': sha(path),
                    'dependencies': deps})

licenses = DEST / 'share' / 'licenses' / 'host-libraries'
licenses.mkdir(parents=True, exist_ok=True)
for dep, original in external.items():
    resolved_orig = original.resolve()
    package = resolved_orig.parent.parent
    package_name = resolved_orig.parent.parent.parent.name
    if package.is_dir():
        license_dir = licenses / package_name
        license_dir.mkdir(exist_ok=True)
        for candidate in package.iterdir():
            if candidate.is_file() and (candidate.name.upper().startswith(
                    ('COPYING', 'LICENSE', 'AUTHORS', 'NOTICE'))):
                shutil.copy2(candidate, license_dir / candidate.name)

REPO_ROOT = Path(__file__).resolve().parent.parent
if args.aurix:
    if not audited:
        raise RuntimeError('No macOS host binaries found')
    (DEST / 'HOST-MANIFEST.json').write_text(json.dumps({
        'macho_files': audited, 'minimum_macos_load_commands': minimum_versions
    }, indent=2) + '\n')
    raise SystemExit(0)
for rel_src, rel_dst in [
    ('scripts/env.sh', 'env.sh'),
    ('scripts/verify-portable.py', 'verify-portable.py'),
    ('LICENSE', 'LICENSE'),
    ('THIRD_PARTY_NOTICES.md', 'THIRD_PARTY_NOTICES.md'),
]:
    src_file = REPO_ROOT / rel_src
    if src_file.is_file():
        shutil.copy2(src_file, DEST / rel_dst)

repo_licenses = REPO_ROOT / 'licenses'
if repo_licenses.is_dir():
    shutil.copytree(repo_licenses, DEST / 'licenses', dirs_exist_ok=True)

macos_version = run('sw_vers', '-productVersion').strip()
minos_values = sorted({
    v.split(' ', 1)[1]
    for versions in minimum_versions.values()
    for v in versions
    if v.startswith('minos ')
})
minos_summary = ', '.join(minos_values) if minos_values else 'unknown'
host_lib_names = sorted(p.name for p in runtime.glob('*.dylib'))

(DEST / 'README-PORTABLE.md').write_text(
    f'''# TriCore GCC 便携工具链（macOS Apple Silicon）

这份工具链包含 TriCore GCC/G++ 13.4.1、binutils、目标头文件和运行库，
以及编译程序所需的宿主动态库（{', '.join(host_lib_names)}）。

## 使用要求

- Apple Silicon（arm64）Mac。
- 构建环境：macOS {macos_version}；Mach-O 最低系统版本标记（`minos`）：{minos_summary}。
- 使用编译器不需要安装 Homebrew，也不需要重新构建 GCC。
- 本工具链不包含具体板卡工程、iLLD、烧录器或调试器。

## 直接使用

```bash
source "/你的路径/tricore/env.sh"
tricore-elf-gcc --version
tricore-elf-gcc -mcpu=tc26xx -O2 -c main.c -o main.o
```

## 验证

```bash
python3 "/你的路径/tricore/verify-portable.py" "/你的路径/tricore"
```
''',
    encoding='utf-8',
)

previous_manifest = DEST / 'PORTABLE-MANIFEST.json'
previous = json.loads(previous_manifest.read_text()) if previous_manifest.exists() else {}
manifest = {
    'format': 1, 'host': 'macOS arm64', 'macos_build_version': macos_version,
    'minimum_macos_versions': minos_values, 'gcc_version': '13.4.1',
    'target': 'tricore-elf', 'changed_host_tools': changed or previous.get('changed_host_tools', []),
    'bundled_sources': [{'original': p.name, 'real_path': p.resolve().name,
                         'original_sha256': sha(p)} for p in external.values()] or previous.get('bundled_sources', []),
    'minimum_macos_load_commands': minimum_versions,
    'macho_files': audited,
}
(DEST / 'PORTABLE-MANIFEST.json').write_text(
    json.dumps(manifest, indent=2, ensure_ascii=False) + '\n')
print(json.dumps({'staging': str(DEST), 'bundled_libraries': names,
                  'changed_files': changed, 'macho_count': len(audited),
                  'minimum_versions': {k: v for k, v in minimum_versions.items()
                                       if k in changed}}, indent=2))
