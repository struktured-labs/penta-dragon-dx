#!/usr/bin/env python3
"""#34: lossless Select delivery via a cycle-exact VBlank sampler rewrite.

Root cause. Native gameplay input is two-stage: the VBlank ISR samples JOYP
into FF93 (0D:6F3D..6F62), and the main loop's edge routine 00:00A8 turns
FF93 into FF94 = FF96 & (FF93 & ~FF95) once per main-loop iteration and then
stores FF95 = FF93 (the value that poll saw). A press that is sampled and
released entirely between two polls is overwritten by the next VBlank sample
and lost. DX boss iterations reach 7 frames, so short Select taps are missed
in boss arenas.

Fix. The sampler spends redundant JOYP reads purely as settle delays (one
3-cycle read on the D-pad half, six reads = 18 M-cycles on the button half).
They become an equal-length, equal-time, branch-free computation that keeps
the previous sample's Select bit alive until a poll has seen it:

    D-pad settle (3):   LD HL,FF93
    button settle (18): LD A,[HL+] / INC HL      ; A = previous FF93, HL = FF95
                        OR [HL] / XOR [HL]       ; A = old & ~seen
                        AND 04 / OR B / LD B,A   ; fold Select into the D-pad nibble
                        LD A,[HL] x3             ; pure delay (A is reloaded by JOYP)

The unchanged tail (LDH A,[FF00] / CPL / AND 0F / OR B / LDH [FF93],A) merges
it into the new sample. Both settle delays are unchanged (3 and 18 M-cycles),
the 38-byte block costs exactly 50 M-cycles before and after, and there are
no branches, so every ISR (gameplay, boss arena, menu, title, attract) is
cycle-identical to stock for any input. The only architectural differences
are FF93 bit 2 while a missed press is pending and HL inside the ISR (HL is
restored by POP HL at 0D:6F8C).

Semantics. old & ~seen is non-zero only when the previous sample held Select
and no poll has stored a Select-held FF95 since; the first poll that reads
the stretched sample produces exactly one native edge and stores FF95 bit 2,
so the stretch ends on the next VBlank. Holds keep native edge semantics.
With no Select pressed the computation is 0 and FF93 is bit-identical.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

PARENT = 'db348784914e4470db2878724c41073cd0fe564602e6788598706a3315fdd8af'
CANDIDATE: str | None = '9b6c942d69775939e7fba42a7fd50ccc14128777fbf0b519582125344036d9d2'


def off(bank: int, addr: int) -> int:
    return addr if bank == 0 else bank * 0x4000 + (addr - 0x4000)


SITE = off(0x0D, 0x6F3D)
PRE = bytes.fromhex(
    '3E20 E000 F000 F000 2F E60F CB37 47'
    ' 3E10 E000 F000 F000 F000 F000 F000 F000 F000'
    ' 2F E60F B0 E093')
NEW = bytes.fromhex(
    '3E20 E000 2193FF F000 2F E60F CB37 47'
    ' 3E10 E000 2A 23 B6 AE E604 B0 47 7E 7E 7E F000'
    ' 2F E60F B0 E093')

# M-cycles per opcode used in PRE/NEW (no branches anywhere in the block).
_CYCLES = {0x3E: (2, 2), 0xE0: (2, 3), 0xF0: (2, 3), 0x2F: (1, 1), 0xE6: (2, 2),
           0xCB: (2, 2), 0x47: (1, 1), 0x21: (3, 3), 0x7E: (1, 2), 0x23: (1, 2), 0x2A: (1, 2),
           0xB6: (1, 2), 0xAE: (1, 2), 0xB0: (1, 1)}


def block_cycles(code: bytes) -> int:
    total, index = 0, 0
    while index < len(code):
        length, cycles = _CYCLES[code[index]]
        total += cycles
        index += length
    if index != len(code):
        raise AssertionError('instruction stream overrun')
    return total


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def update_checksums(rom: bytearray) -> None:
    header = 0
    for value in rom[0x0134:0x014D]:
        header = (header - value - 1) & 0xFF
    rom[0x014D] = header
    rom[0x014E:0x0150] = ((sum(rom[:0x014E]) + sum(rom[0x0150:])) & 0xFFFF).to_bytes(2, 'big')


def _self_check() -> None:
    assert len(PRE) == len(NEW) == 38
    assert block_cycles(PRE) == block_cycles(NEW) == 50
    # The final JOYP read and the FF93 store keep their exact positions.
    assert NEW[-8:] == PRE[-8:]


def changed_spans(_original: bytes | None = None) -> list[tuple[int, int]]:
    spans, index = [], 0
    while index < len(NEW):
        if NEW[index] != PRE[index]:
            start = index
            while index < len(NEW) and NEW[index] != PRE[index]:
                index += 1
            spans.append((SITE + start, SITE + index))
        index += 1
    return spans + [(0x014D, 0x0150)]


def build(parent: bytes, original: bytes | None = None) -> bytes:
    _self_check()
    if sha(parent) != PARENT:
        raise ValueError('exact stage1-bronze-spike parent required')
    if parent[SITE:SITE + len(PRE)] != PRE:
        raise ValueError('0D:6F3D VBlank joypad sampler differs')
    result = bytearray(parent)
    result[SITE:SITE + len(NEW)] = NEW
    update_checksums(result)
    out = bytes(result)
    if CANDIDATE is not None and sha(out) != CANDIDATE:
        raise ValueError(f'candidate identity drift: {sha(out)}')
    return out


def reconstruct_parent(rom: bytes, original: bytes | None = None) -> bytes:
    """Invert only this stage (static oracle; never a playback ROM)."""
    if CANDIDATE is not None and sha(rom) != CANDIDATE:
        raise ValueError('not the exact arena-select-latch candidate')
    errors = verify_installed(rom)
    if errors:
        raise ValueError('; '.join(errors))
    parent = bytearray(rom)
    parent[SITE:SITE + len(PRE)] = PRE
    update_checksums(parent)
    out = bytes(parent)
    if sha(out) != PARENT or build(out) != rom:
        raise ValueError('arena-select-latch parent reconstruction failed')
    return out


def verify_installed(rom: bytes) -> list[str]:
    errors = []
    if rom[SITE:SITE + len(NEW)] != NEW:
        errors.append('cycle-exact Select sampler not installed at 0D:6F3D')
    return errors


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('parent', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    if out.exists() or (ROOT / 'tmp').resolve() not in out.parents:
        parser.error('fresh repository tmp directory required')
    result = build(args.parent.read_bytes())
    out.mkdir(parents=True)
    (out / 'candidate.gb').write_bytes(result)
    receipt = dict(issue=34, parent_sha256=PARENT, candidate_sha256=sha(result),
                   builder_sha256=sha(Path(__file__).read_bytes()),
                   spans=[[a, b] for a, b in changed_spans()])
    (out / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps(receipt))
