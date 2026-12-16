#!/usr/bin/env python3
"""Issue #94: scrambled tiles before the STAGE LOAD / STAGE 01 menu card.

Root cause. The native card-font loader 00:109E sets LD BC,$0800 for the
word loop at 00:0D3D (two bytes per iteration, one HBlank each), so it
copies 4 KiB from 0E:7800 to 9000 instead of the 2 KiB font.  The second
half reads 8000-87FF (VRAM, past the end of the ROM window) and writes
those sprite-tile bytes over both BG maps 9800-9FFF.  The original hides the
whole load behind BGP=00 (24 frames after the fade-out at 01:7396); CGB
ignores BGP, so DX shows the map turning into a field of garbage glyphs for
~8 frames until 01:7525 / 4B52 writes the card map.  Reached from the title
(with and without a save), e.g. after a Game Over.

Fix.  The two title-to-menu sites 01:7399 and 01:74BE each read
CALL 492B; CALL 109E.  Both become LD A,$30; CALL 0061; NOP, so the
CALL 0061 return lands in bank $30 at 739E / 74C3 (free fill).  The bank-$30
body pushes the bank-1 continuation (739F / 74C4), replays 492B and the
native 10A7 loader (with BC=$0400: the 2 KiB font only) as return chains
through the stock 00F3 re-entry, then runs the remaining 1024 iterations of
the identical 0D3D loop with each LD [DE],A replaced by NOP; NOP (same 8
cycles), so the HBlank-paced load keeps its length and the BG maps are no
longer overwritten.  It returns through 099A with the native exit registers
(A=0, Z, BC=0, DE=9000, HL=7800) and bank 1 mapped.  The attract demo never
executes these sites.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# #91 cave-bonus attribute LUT tip (main 0fa0d631).
PARENT = "dae9f89dd531cc4df84f531e656e196f9902ca5f8dac2ded8055f943ec7bda02"
CANDIDATE: str | None = "83b68f3443eb1db127aeb41f2820d50143cb1dbcd50045069791c5507d6c328c"

BANK = 0x30
SITE_PRE = bytes.fromhex("cd2b49cd9e10")       # CALL 492B; CALL 109E
SITE_NEW = bytes.fromhex("3e30cd610000")       # LD A,$30; CALL 0061; NOP
SITES = (0x7399, 0x74BE)                       # bank-1 file offset == CPU address
NATIVE_LOOP = bytes.fromhex("f3f040e680c499002a12132a1213fb0b79b020ec")
NATIVE_109E = bytes.fromhex("1100902100780100083e0ecd6100e5d5c33d0d")
NATIVE_099A = bytes.fromhex("f53e01cd6100f1c9")
NATIVE_00F3 = bytes.fromhex("3e30cd6100cd0040f1c36100")
ENTRY_A = 0x739E
ENTRY_B = 0x74C3
MID = ENTRY_A + 25


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def update_checksums(rom: bytearray) -> None:
    header = 0
    for value in rom[0x0134:0x014D]:
        header = (header - value - 1) & 0xFF
    rom[0x014D] = header
    rom[0x014E:0x0150] = (
        (sum(rom[:0x014E]) + sum(rom[0x0150:])) & 0xFFFF
    ).to_bytes(2, "big")


def w(v: int) -> bytes:
    return bytes((v & 0xFF, v >> 8))


def entry(org: int, mid: int) -> bytes:
    cont = org + 1                              # bank-1 instruction after the old CALL 109E
    code = bytearray()
    for word in (cont, mid, 0x3000, 0x00F3, 0x492B):
        code += b"\x21" + w(word) + b"\xe5"     # LD HL,word; PUSH HL
    code += bytes.fromhex("3e01c36100")          # LD A,1; JP 0061 -> RET into bank-1 492B
    return bytes(code)


def shared(mid: int) -> bytes:
    code = bytearray()
    mid2 = mid + 4 * 3 + 9 + 3
    for word in (mid2, 0x3000, 0x00F3):
        code += b"\x21" + w(word) + b"\xe5"
    code += bytes.fromhex("110090" "210078" "010004")   # DE=9000 HL=7800 BC=$0400 (font only)
    code += bytes.fromhex("c3a710")                      # JP 10A7 (native: bank 0E, PUSH, JP 0D3D)
    assert mid + len(code) == mid2
    code += bytes.fromhex("210080" "110098" "010004")   # second half: HL=8000 DE=9800 BC=$0400
    loop = bytes.fromhex("f3f040e680c49900" "2a0000132a000013" "fb0b79b0")
    code += loop + bytes((0x20, (-(len(loop) + 2)) & 0xFF))   # JR NZ,loop (same cycles as native)
    code += bytes.fromhex("110090" "210078" "af" "c39a09")    # native exit regs; JP 099A -> bank 1, RET
    return bytes(code)


def payloads() -> list[tuple[int, bytes]]:
    a = entry(ENTRY_A, MID)
    assert len(a) == 25
    b = entry(ENTRY_B, MID)
    s = shared(MID)
    assert MID + len(s) <= ENTRY_B
    return [(ENTRY_A, a + s), (ENTRY_B, b)]


def bank30(cpu: int) -> int:
    return BANK * 0x4000 + (cpu - 0x4000)


def build(parent: bytes, original: bytes | None = None) -> bytes:
    if sha(parent) != PARENT:
        raise ValueError("menu-font-map-guard parent is not the exact cave-bonus attribute LUT candidate")
    if parent[0x109E:0x109E + len(NATIVE_109E)] != NATIVE_109E:
        raise ValueError("00:109E preimage differs")
    if parent[0x0D3D:0x0D3D + len(NATIVE_LOOP)] != NATIVE_LOOP:
        raise ValueError("00:0D3D loop preimage differs")
    if parent[0x099A:0x099A + len(NATIVE_099A)] != NATIVE_099A:
        raise ValueError("00:099A preimage differs")
    if parent[0x00F3:0x00F3 + len(NATIVE_00F3)] != NATIVE_00F3:
        raise ValueError("00:00F3 re-entry preimage differs")
    result = bytearray(parent)
    for site in SITES:
        if result[site:site + 6] != SITE_PRE:
            raise ValueError(f"bank-1 site {site:04X} preimage differs")
        result[site:site + 6] = SITE_NEW
    for cpu, code in payloads():
        off = bank30(cpu)
        if result[off:off + len(code)] != b"\xff" * len(code):
            raise ValueError(f"bank $30 {cpu:04X} is not free fill")
        result[off:off + len(code)] = code
    update_checksums(result)
    out = bytes(result)
    if CANDIDATE is not None and sha(out) != CANDIDATE:
        raise ValueError(f"candidate identity drift: {sha(out)}")
    return out


def changed_spans(_original: bytes | None = None) -> list[tuple[int, int]]:
    spans = [(site, site + 6) for site in SITES]
    spans += [(bank30(cpu), bank30(cpu) + len(code)) for cpu, code in payloads()]
    spans.append((0x014D, 0x0150))
    return sorted(spans)


def verify_installed(rom: bytes, original: bytes | None = None) -> list[str]:
    errors: list[str] = []
    if CANDIDATE is not None and sha(rom) != CANDIDATE:
        errors.append("candidate sha256 differs")
    for site in SITES:
        if rom[site:site + 6] != SITE_NEW:
            errors.append(f"site {site:04X} does not enter bank $30")
    for cpu, code in payloads():
        off = bank30(cpu)
        if rom[off:off + len(code)] != code:
            errors.append(f"bank $30 body {cpu:04X} differs")
    return errors


def reconstruct_parent(rom: bytes, original: bytes | None = None) -> bytes:
    if CANDIDATE is not None and sha(rom) != CANDIDATE:
        raise ValueError("not the exact menu-font-map-guard candidate")
    if verify_installed(rom, original):
        raise ValueError("menu-font-map-guard overlay not installed")
    parent = bytearray(rom)
    for site in SITES:
        parent[site:site + 6] = SITE_PRE
    for cpu, code in payloads():
        off = bank30(cpu)
        parent[off:off + len(code)] = b"\xff" * len(code)
    update_checksums(parent)
    out = bytes(parent)
    if sha(out) != PARENT or build(out, original) != rom:
        raise ValueError("menu-font-map-guard parent reconstruction failed")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("parent", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or (ROOT / "tmp").resolve() not in args.output.resolve().parents:
        parser.error("fresh repository-local tmp output required")
    result = build(args.parent.read_bytes())
    args.output.mkdir(parents=True)
    (args.output / "candidate.gb").write_bytes(result)
    receipt = dict(
        schema="penta-menu-font-map-guard-issue94",
        parent_sha256=PARENT,
        candidate_sha256=sha(result),
        builder_sha256=sha(Path(__file__).read_bytes()),
        static_failures=verify_installed(result),
    )
    (args.output / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, indent=2))
