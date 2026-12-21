#!/usr/bin/env python3
"""Offline checks. Never initialize a probe, reset a target or download code."""
import os
from pathlib import Path
import re
import subprocess

root = Path(__file__).resolve().parents[1]
host = root / 'tools/aurix/bin'
cross = Path(os.environ.get('TRICORE_TOOLCHAIN_ROOT', root / 'tools/tricore')) / 'bin'
elf = root / 'build/blink/blink.elf'


def run(*args):
    result = subprocess.run(args, cwd=root, text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=30)
    if result.returncode:
        raise SystemExit(f'{args[0]} failed ({result.returncode})\n{result.stdout}')
    return result.stdout


def require(output, *patterns):
    for pattern in patterns:
        if not re.search(pattern, output, re.I | re.M):
            raise SystemExit(f'Missing {pattern!r} in output\n{output}')


for name in ['openocd', 'tricore-elf-gdb', 'aurix-usb']:
    require(run('file', host / name), 'Mach-O.*arm64')
print(run(host / 'aurix-usb').strip())
ocd = host / 'openocd'
require(run(ocd, '-c', 'echo [adapter list]; shutdown'),
        r'^ftdi\s', r'^cmsis-dap\s', r'^tas_client\s+\{.*ifxdap')
boards = host.parent / 'share/openocd/scripts/board/infineon'
for board, cpu in [('tc264', 'tc26x'), ('appkit_tc277_tft', 'tc27x'),
                   ('kit_aurix_tc297_trb', 'tc29x')]:
    output = run(ocd, '-f', boards / f'{board}.cfg', '-c',
                 'tas-client host localhost 24817; echo [target names]; shutdown')
    require(output, rf'{cpu}\.cpu0', rf'{cpu}\.cpu1')
print('OpenOCD adapters and TC2xx board configuration OK')

direct = host.parent / 'direct/bin/openocd'
require(run('file', direct), 'Mach-O.*arm64')
require(run(direct, '-c', 'echo [adapter list]; shutdown'), r'^miniwiggler\s+\{.*ifxdap')
require(run(direct, '-f', 'board/infineon/tc264.cfg', '-c',
            'echo [adapter name]; echo [target names]; shutdown'),
        r'^miniwiggler$', r'tc26x\.cpu0', r'tc26x\.cpu1')
require(run(direct, '-f', 'board/infineon/tc264-pflash.cfg', '-c', 'flash banks', '-c', 'shutdown'),
        r'pf0 .*0x80000000, size 0x00100000', r'pf1 .*0x80100000, size 0x00180000',
        r'pf0_nc .*0xa0000000', r'pf1_nc .*0xa0100000')
print('Direct miniWiggler IFX DAP and TC264 PFlash configuration OK')

symbols = run(cross / 'tricore-elf-nm', '-g', '--defined-only', elf.parent / 'libilld.a')
for driver in ['Asclin_Asc', 'I2c_I2c', 'Multican_Can', 'Qspi_SpiMaster', 'Vadc_Adc']:
    require(symbols, rf' T Ifx{driver}_initModule$')
print('iLLD UART, I2C, CAN, SPI and ADC driver symbols OK')

headers = run(cross / 'tricore-elf-readelf', '-h', '-l', elf)
require(headers, r'TC1\.6\.1', r'Entry point address:\s+0x70100000')
segments = [line.split() for line in headers.splitlines() if line.strip().startswith('LOAD ')]
if len(segments) != 2:
    raise SystemExit(headers)
for segment in segments:
    addr, physical, size, memory = (int(v, 16) for v in segment[2:6])
    limit = {0x70100000: 16384, 0x70000000: 73728}.get(addr, 0)
    if addr != physical or not 0 < size <= memory <= limit:
        raise SystemExit(f'Unexpected RAM layout: {segment}')
if run(cross / 'tricore-elf-nm', '-u', elf).strip():
    raise SystemExit('Unresolved symbols in blink.elf')
debug = run(host / 'tricore-elf-gdb', '-nx', '-batch', elf,
            '-ex', 'show architecture', '-ex', 'info line blink', '-ex', 'x/4i _start',
            '-ex', 'print delay_ticks')
require(debug, r'architecture.*tricore', r'main\.c', r'\bdisable\b', r'5000000')
print(debug.strip())
print('TC264 RAM ELF and native TriCore GDB OK')
