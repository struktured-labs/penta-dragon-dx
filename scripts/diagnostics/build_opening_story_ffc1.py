"""Clear FFC1 when entering OPENING START (D880=$15) so story palettes load on every path.

Cold boot enters the title screen with FFC1=$00, so selecting OPENING START runs
D880=$15 with FFC1=$00 and loads the per-illustration CGB story palettes and VRAM
bank-1 attributes at 0D:7E40. After the attract gameplay demo runs (00:0A20 sets
FFC1=$01) and returns to the repeated title screen, FFC1 remains $01. Selecting
OPENING START then enters D880=$15 with FFC1=$01, causing 0D:7E40 (and the VBlank
guards 0D:76E5 / 0D:6B48) to skip story colorization and leave the book, Sara W,
and dragon mother rendered in the title screen's cyan BG0 palette.

00:3B4A is the sole writer of D880=$15 in both JP and EN. The original 12-byte
sequence (push af; ld a,$15; ld [$D880],a; pop af; ld a,$00; ld [$DCE7],a)
immediately overwrites A (with $00 then $01) and calls 00:3CAB which does not
read CPU flags. Replacing it in-place with (ld a,$15; ld [$D880],a; xor a;
ldh [$FFC1],a; ld [$DCE7],a; nop) clears FFC1=$00 on every OPENING START entry
without touching any code path executed during the 9000-frame idle attract loop.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PARENT = "703a499402bcb3f1e14eb6a83421d0e4881e8230a06d8cff5b040f27ab63d9e5"
CANDIDATE = "71cdb29358077d4f277f1d047ed81631b2ea4c6c63d968c13d6868f72ddd0917"
ENGLISH_CANDIDATE = "d28fe78936899dddec62c8947ae4e99111469ec8cebbbc46d80f05f2832ebca3"

SITE = 0x3B4A
OLD = bytes.fromhex("f5 3e 15 ea 80 d8 f1 3e 00 ea e7 dc")
NEW = bytes.fromhex("3e 15 ea 80 d8 af e0 c1 ea e7 dc 00")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def update_checksums(rom: bytearray) -> None:
    rom[0x014E:0x0150] = (
        (sum(rom[:0x014E]) + sum(rom[0x0150:])) & 0xFFFF
    ).to_bytes(2, "big")


def build(parent: bytes, stock: bytes | None = None, *, check_parent: bool = True) -> bytes:
    if check_parent and sha(parent) != PARENT:
        raise ValueError(f"parent sha256 mismatch: {sha(parent)}")
    rom = bytearray(parent)
    if rom[SITE:SITE + len(OLD)] != OLD:
        raise ValueError(f"00:{SITE:04X} mismatch: {rom[SITE:SITE + len(OLD)].hex()}")
    rom[SITE:SITE + len(NEW)] = NEW
    update_checksums(rom)
    result = bytes(rom)
    if check_parent and sha(result) != CANDIDATE:
        raise ValueError(f"candidate sha256 mismatch: {sha(result)}")
    return result


def reconstruct_parent(rom: bytes, stock: bytes | None = None) -> bytes:
    if sha(rom) != CANDIDATE:
        raise ValueError(f"unexpected opening-story-ffc1 candidate: {sha(rom)}")
    out = bytearray(rom)
    if out[SITE:SITE + len(NEW)] != NEW:
        raise ValueError(f"00:{SITE:04X} does not hold opening-story-ffc1 patch")
    out[SITE:SITE + len(OLD)] = OLD
    update_checksums(out)
    parent = bytes(out)
    if sha(parent) != PARENT:
        raise ValueError(f"reconstructed parent sha256 mismatch: {sha(parent)}")
    return parent


def verify_installed(rom: bytes, stock: bytes | None = None) -> list[str]:
    errors: list[str] = []
    if sha(rom) != CANDIDATE:
        errors.append(f"sha256 {sha(rom)} != {CANDIDATE}")
    if rom[SITE:SITE + len(NEW)] != NEW:
        errors.append(f"00:{SITE:04X} does not match expected patch")
    if not errors:
        try:
            reconstruct_parent(rom, stock)
        except ValueError as exc:
            errors.append(str(exc))
    return errors


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("parent", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    result = build(a.parent.read_bytes())
    a.output.write_bytes(result)
    print(json.dumps({"parent_sha256": PARENT, "candidate_sha256": sha(result)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
