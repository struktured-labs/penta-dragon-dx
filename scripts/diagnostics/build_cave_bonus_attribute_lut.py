#!/usr/bin/env python3
"""Issue #91: cave bonus (FFBA=8) shooter -> miniboss transition attributes.

The DX attribute translator is installed into WRAM bank 3 at D400 by
15:4900.  That installer loaded the tile->attribute LUT page into B with
LD B,$C6 (15:4918) and then immediately overwrote it with LD BC,$D400
(15:491A), the return address pushed for the translator.  The first
CALL D400 in a bonus stage therefore ran the translator with B=$D4, so it
indexed the translator's own opcode bytes (1A 13 4F 0A 22 ...) as the
attribute LUT.  In the Stage-2 cave bonus that first call happens during
the miniboss warning, and the garbage attributes are HDMA'd to the 9C00
attribute map: five scrambled frames on white just before scene 0A.

Fix: swap the two loads.  LD BC,$D400; PUSH BC; LD B,$C6 keeps the same
size and the same cycle count (12+16+8) and leaves B=$C6 (the zero LUT
page for the cave) when the translator starts.  Later calls already used
B=$C6 from bank 1E.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# #34 arena-select-latch tip (main 5c5161bd).
PARENT = "9b6c942d69775939e7fba42a7fd50ccc14128777fbf0b519582125344036d9d2"
CANDIDATE: str | None = "dae9f89dd531cc4df84f531e656e196f9902ca5f8dac2ded8055f943ec7bda02"

# 15:4918 in the ROM file.
SITE = 0x15 * 0x4000 + (0x4918 - 0x4000)

# Exact parent/candidate delta. Invertible; used only to reconstruct the
# v10 parent for unchanged-component contracts.
DELTA = (
    (SITE, "06c60100d4c5", "0100d4c506c6"),
)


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


def build(parent: bytes, original: bytes | None = None) -> bytes:
    if sha(parent) != PARENT:
        raise ValueError("cave-bonus attribute LUT parent is not the exact arena-select-latch candidate")
    result = bytearray(parent)
    for offset, before_hex, after_hex in DELTA:
        before, after = bytes.fromhex(before_hex), bytes.fromhex(after_hex)
        if result[offset:offset + len(before)] != before:
            raise ValueError(f"parent bytes differ at 0x{offset:06X}")
        result[offset:offset + len(after)] = after
    update_checksums(result)
    out = bytes(result)
    if CANDIDATE is not None and sha(out) != CANDIDATE:
        raise ValueError(f"candidate identity drift: {sha(out)}")
    return out


def verify_installed(rom: bytes, original: bytes | None = None) -> list[str]:
    errors: list[str] = []
    if CANDIDATE is not None and sha(rom) != CANDIDATE:
        errors.append("candidate sha256 differs")
    for offset, _before_hex, after_hex in DELTA:
        after = bytes.fromhex(after_hex)
        if rom[offset:offset + len(after)] != after:
            errors.append(f"cave-bonus attribute LUT fix missing at 0x{offset:06X}")
    return errors


def changed_spans(_original: bytes | None = None) -> list[tuple[int, int]]:
    """Owned spans, including checksums."""
    spans: list[tuple[int, int]] = []
    for offset, before_hex, after_hex in DELTA:
        before, after = bytes.fromhex(before_hex), bytes.fromhex(after_hex)
        if len(before) != len(after):
            raise ValueError("cave-bonus delta length mismatch")
        start, end = offset, offset + len(after)
        if spans and start <= spans[-1][1]:
            spans[-1] = (spans[-1][0], max(spans[-1][1], end))
        else:
            spans.append((start, end))
    return spans


def reconstruct_parent(rom: bytes, original: bytes | None = None) -> bytes:
    """Invert the #91 overlay to the exact arena-select-latch parent."""
    if CANDIDATE is not None and sha(rom) != CANDIDATE:
        raise ValueError("not the exact cave-bonus attribute LUT candidate")
    parent = bytearray(rom)
    previous_end = 0
    for offset, before_hex, after_hex in DELTA:
        before, after = bytes.fromhex(before_hex), bytes.fromhex(after_hex)
        if len(before) != len(after) or offset < previous_end:
            raise ValueError("invalid cave-bonus delta table")
        if parent[offset:offset + len(after)] != after:
            raise ValueError(f"cave-bonus delta differs at 0x{offset:06X}")
        parent[offset:offset + len(before)] = before
        previous_end = offset + len(after)
    out = bytes(parent)
    if sha(out) != PARENT or build(out, original) != rom:
        raise ValueError("cave-bonus parent reconstruction failed")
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
        schema="penta-cave-bonus-attribute-lut-issue91",
        parent_sha256=PARENT,
        candidate_sha256=sha(result),
        builder_sha256=sha(Path(__file__).read_bytes()),
        static_failures=verify_installed(result),
    )
    (args.output / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, indent=2))
