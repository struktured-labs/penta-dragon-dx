"""Show the title-screen period from the first frame and hide the title-to-banner transition.

The title footer loads the digit-9 pattern into VRAM 97F0 before replacing it with
the period in "DX V3.01". Both copies of that initial pattern now contain the period
(at row 7 so VRAM 97FC remains 00 on frame 35 and the native frame-36 GDMA runs at
the exact same cycle on both JP and EN). The native later restore of digit 9 is left
unchanged to preserve attract timing.

The palette refresh at 14:6900 reads D880 directly. The title screen (D880=01),
including the repeated title with FFC1=01, uses the normal title palette copied to
14:6D80; 14:6C20 remains unchanged. Only the title exit (D880=00) refreshes from
black at 14:6D00. B cannot select the palette because 0D:6A60 decrements it to zero
on the repeated title.

Both callers supply HL=6838, so the new refresh reconstructs the returned HL=6840
instead of saving HL. That saving and combining the BC initialization offset the
scene read, preserving cycles before the LCD wait; the end padding preserves total
cycles, returned registers and flags. Only the automatic title exit (00:39FE) and
the manual opening-story exit (01:409D) call the bank-2F restore helper; the shared
routine at 01:41E4 and its other callers remain unchanged. The helper writes palette
colors at the beginning of HBlank (or with the LCD off), restores the actual bank
and both bank trackers, and returns A=E4 like the original routine. The
opening-story text page is unchanged.

"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PARENT = "89ce5a8239448797e2ebe135f4c31c5a4457afe00316b2b3cf721043c51150eb"
CANDIDATE: str | None = "703a499402bcb3f1e14eb6a83421d0e4881e8230a06d8cff5b040f27ab63d9e5"
ENGLISH_CANDIDATE: str | None = "a8a03c9354b8c9726b7a7d640acdc05de61c20ffd685b307528db579cf505daa"

PALETTE = bytes.fromhex("ff7fe07f803d0000")
HELPER = bytes.fromhex(
    "3ec4e0483e00e0493ee4e047c5d5e5f068f5168021a0510602f0ff5fafe0ff"
    "f040cb7f280ef041e603fe0320f8f041e60320fa7ae0682ae0692ae0692ae0"
    "692ae0697be0ff7ac604570520cd7afec0280416b818bff1e068e1d1c1f1ea"
    "09dce5f80336e4e13e01f5c33a21"
)


REFRESH = bytes.fromhex("c5d5f0ff57afe0fffa80d80f6f266d016902f040cb7f2820f041e603fe01200af044fe903804fe98380ef041e603fe0320f8f041e60320fa2ae22ae22ae22ae20520cf7a214068c34a69c34d69c35069c35369d1c10e00f53e0dc3596a")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def off(bank: int, addr: int) -> int:
    return addr if addr < 0x4000 else bank * 0x4000 + addr - 0x4000


def update_checksums(rom: bytearray) -> None:
    rom[0x014E:0x0150] = ((sum(rom[:0x014E]) + sum(rom[0x0150:])) & 0xFFFF).to_bytes(2, "big")


def edits(font_addr: int = 0x5C39) -> list[tuple[int, int, bytes, bytes]]:
    digit9 = bytes.fromhex("7cc6c67e06c67c00")
    period = bytes.fromhex("0000000000000018" if font_addr == 0x5C38 else "0000000000001800")
    entry = bytes.fromhex("f5fa09dcf53e2fcd6100")
    leave = bytes.fromhex("f1cd6100f1c9")
    return [
        (0x0E, font_addr, digit9, period),
        (0x13, font_addr, digit9, period),
        (0x14, 0x6A5C, bytes.fromhex("c3806b"), bytes.fromhex("c30069")),
        (0x14, 0x6900, b"\xff" * len(REFRESH), REFRESH),
        (0x14, 0x6D00, b"\xff" * 8, bytes(8)),
        (0x14, 0x6D80, b"\xff" * 8, PALETTE),
        (0x00, 0x39FE, bytes.fromhex("cde441"), bytes.fromhex("cdef50")),
        (0x01, 0x409D, bytes.fromhex("c3e441"), bytes.fromhex("c3ef50")),
        (0x01, 0x50EF, bytes(len(entry)), entry),
        (0x00, 0x213A, bytes(len(leave)), leave),
        (0x2F, 0x50F9, b"\xff" * len(HELPER), HELPER),
        (0x2F, 0x51A0, b"\xff" * len(PALETTE), PALETTE),
    ]


def build(parent: bytes, original: bytes | None = None, *, check_parent: bool = True) -> bytes:
    if check_parent and sha(parent) != PARENT:
        raise ValueError("title-exit-palettes parent is not the exact expected release-chain tip")
    font_addr = 0x5C39
    if not check_parent:
        digit9 = bytes.fromhex("7cc6c67e06c67c00")
        if all(parent[off(b, 0x5C38):off(b, 0x5C38) + 8] == digit9 for b in (0x0E, 0x13)):
            font_addr = 0x5C38
    result = bytearray(parent)
    for bank, addr, old, new in edits(font_addr):
        o = off(bank, addr)
        if bytes(result[o:o + len(old)]) != old or len(old) != len(new):
            raise ValueError(f"{bank:02X}:{addr:04X} preimage differs")
        result[o:o + len(new)] = new
    update_checksums(result)
    out = bytes(result)
    if check_parent and CANDIDATE is not None and sha(out) != CANDIDATE:
        raise ValueError(f"candidate identity drift: {sha(out)}")
    return out


def changed_spans(_original: bytes | None = None) -> list[tuple[int, int]]:
    spans = [(off(b, a), off(b, a) + len(old)) for b, a, old, _ in edits()]
    spans.append((0x014E, 0x0150))
    return sorted(spans)


def verify_installed(rom: bytes, original: bytes | None = None) -> list[str]:
    errors: list[str] = []
    if CANDIDATE is not None and sha(rom) != CANDIDATE:
        errors.append("candidate sha256 differs")
    for bank, addr, _old, new in edits():
        o = off(bank, addr)
        if bytes(rom[o:o + len(new)]) != new:
            errors.append(f"{bank:02X}:{addr:04X} stage bytes differ")
    return errors


def reconstruct_parent(rom: bytes, original: bytes | None = None) -> bytes:
    if CANDIDATE is not None and sha(rom) != CANDIDATE:
        raise ValueError("not the exact title-exit-palettes candidate")
    if verify_installed(rom, original):
        raise ValueError("title-exit-palettes overlay not installed")
    parent = bytearray(rom)
    for bank, addr, old, _new in edits():
        o = off(bank, addr)
        parent[o:o + len(old)] = old
    update_checksums(parent)
    out = bytes(parent)
    if sha(out) != PARENT or build(out, original) != rom:
        raise ValueError("title-exit-palettes parent reconstruction failed")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("parent", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or (ROOT / "tmp").resolve() not in args.output.resolve().parents:
        parser.error("fresh repository-local tmp output required")
    result = build(args.parent.read_bytes())
    args.output.mkdir(parents=True)
    (args.output / "candidate.gb").write_bytes(result)
    print(json.dumps(dict(parent_sha256=sha(args.parent.read_bytes()), candidate_sha256=sha(result)), indent=2))


if __name__ == "__main__":
    main()
