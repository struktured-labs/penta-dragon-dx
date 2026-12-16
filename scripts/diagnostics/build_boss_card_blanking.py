#!/usr/bin/env python3
"""Issue #97: scrambled font/tile garbage before the bonus-exit BOSS ?? card.

Root cause.  When the Stage 6 bonus shooter (scene 09, FFBA 7) ends, the boss
dispatcher 00:1A2B calls the bank-1 boss card routine 01:759B:
CALL 492B; CALL 0A16; CALL 109E; CALL 75FF; flip to the 9800 map; CALL 4B52;
D880 = 18; fade in (0F47).  The original hides the whole load behind
00:0A16, which sets BGP = OBP0 = OBP1 = FF (all black).  CGB ignores the DMG
palette registers and nothing touches palette RAM, so DX keeps showing the
shooter while 00:109E streams the card font into 9000-97FF (shooter tiles turn
into glyphs) and its second 2 KiB (BC=$0800 word iterations, see #94) copies
VRAM 8000-87FF over both BG maps 9800-9FFF: ~18 frames of garbage until 4B52
writes the card map.  The original shows black there.

Fix.  Mirror 0A16's black DMG palettes in CGB palette RAM, the same treatment
#83 gave the STAGE ?? card (transition-palette-blanking, 00:159F):
* 01:759B  CALL 492B; CALL 0A16  ->  LD A,$31; CALL 0061; NOP.  The CALL 0061
  return lands in bank $31 at 75A0 (free fill), which far-jumps to the
  bank-$30 body at 7F00.
* Body: only when D880 == 09 (the bonus shooter is still on screen).  Any other
  scene replays CALL 492B; CALL 0A16 as a return chain and resumes stock code at
  1:75A1, so the regular boss cards keep their native flow.
* Bonus exit: run 492B, black out BG0-7 and OBJ0-7 (where the original sets
  BGP/OBP = FF), run 0A16 / 109E / 75FF as return chains through the stock
  00F3 re-entry, do the card map flip (75A7-75B0) and the card map copy
  (75B2 CALL 4B52) while palette RAM is still black, then from the top of the
  next frame restore BG0-7 and OBJ0-7 with the #83 card restore (same deck
  rows and paced writer) and resume stock code at 1:75B5 (D880 = 18, fade in).
  VRAM ends up exactly as in the original; only the garbage frames are black.
* No CRAM shadow, WRAM, ISR or attract-demo code changes.  The attract demo
  never runs 01:759B.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_transition_palette_blanking as tpb  # noqa: E402

# #94 menu-font-map-guard tip (main 46ec5d90).
PARENT = "83b68f3443eb1db127aeb41f2820d50143cb1dbcd50045069791c5507d6c328c"
CANDIDATE: str | None = "5adaabb485ef21c7e6a95d7db06d156712189af4453ee5ae6ce78adcee783870"

SITE = 0x759B                                   # bank 1: file offset == CPU address
SITE_PRE = bytes.fromhex("cd2b49cd160a")        # CALL 492B; CALL 0A16
SITE_NEW = bytes.fromhex("3e31cd610000")        # LD A,$31; CALL 0061; NOP
TAIL_PRE = bytes.fromhex("cd9e10cdff75af e043e042f040cb9fe040cd524bf53e18ea80d8f1cd470f".replace(" ", ""))
HOP_BANK = 0x31
HOP = 0x75A0                                    # SITE + 5, CALL 0061 return in bank $31
BANK = 0x30
ORG = 0x7F00
SCENE_SHOOTER = 0x09


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def update_checksums(rom: bytearray) -> None:
    header = 0
    for value in rom[0x0134:0x014D]:
        header = (header - value - 1) & 0xFF
    rom[0x014D] = header
    rom[0x014E:0x0150] = ((sum(rom[:0x014E]) + sum(rom[0x0150:])) & 0xFFFF).to_bytes(2, "big")


def off(bank: int, cpu: int) -> int:
    return bank * 0x4000 + (cpu - 0x4000)


def tpb_labels(rom: bytes) -> dict[str, int]:
    """Label addresses of the installed #83 body (paced writer, deck rows)."""
    labels: dict[str, int] = {}
    finish = tpb.Asm.finish

    def capture(self):
        labels.update(self.labels)
        return finish(self)

    tpb.Asm.finish = capture
    try:
        code = tpb.body(rom[tpb.DECK:tpb.DECK + 0x100])
    finally:
        tpb.Asm.finish = finish
    base = tpb.BANK * 0x4000
    if rom[base:base + len(code)] != code:
        raise ValueError("transition-palette-blanking body is not installed as expected")
    return labels


def hop() -> bytes:
    # LD HL,ORG; PUSH HL; LD A,$30; JP 0061 -> RET into the bank-$30 body
    return bytes([0x21, ORG & 0xFF, ORG >> 8, 0xE5, 0x3E, BANK, 0xC3, 0x61, 0x00])


def body(L: dict[str, int]) -> bytes:
    a = tpb.Asm(ORG)
    W = lambda op, v: a.db(op, v & 0xFF, v >> 8)  # noqa: E731

    def chain(cont: str, *native: int) -> None:
        # Return chain: native routines (first listed runs first), then back to
        # cont in bank $30 through the stock 00F3 re-entry (AF slot = $3000).
        a.ld16(0x21, cont); a.db(0xE5)
        for word in (0x3000, 0x00F3) + tuple(reversed(native)):
            W(0x21, word); a.db(0xE5)
        a.db(0x3E, 0x01, 0xC3, 0x61, 0x00)        # LD A,1; JP 0061 -> RET into native[0]

    a.db(0xFA, 0x80, 0xD8, 0xFE, SCENE_SHOOTER)   # LD A,[D880]; CP $09
    a.jr(0x28, "fix")
    # Not the bonus exit: stock CALL 492B; CALL 0A16, resume at 1:75A1.
    for word in (0x75A1, 0x0A16, 0x492B):
        W(0x21, word); a.db(0xE5)
    a.db(0x3E, 0x01, 0xC3, 0x61, 0x00)
    a.label("fix")
    chain("blank", 0x492B)
    a.label("blank")                              # 0A16's BGP = OBP = FF, in CRAM
    a.db(0x3E, 0x80, 0xE0, 0x68); W(0x21, L["black"]); a.db(0x0E, 0x69, 0x06, 16); W(0xCD, L["write"])
    a.db(0x3E, 0x80, 0xE0, 0x6A); W(0x21, L["black"]); a.db(0x0E, 0x6B, 0x06, 16); W(0xCD, L["write"])
    a.db(0xFB)
    chain("flip", 0x0A16, 0x109E, 0x75FF)
    a.label("flip")                               # 75A7-75B0, CRAM still black
    a.db(0xAF, 0xE0, 0x43, 0xE0, 0x42)
    a.db(0xF0, 0x40, 0xCB, 0x9F, 0xE0, 0x40)
    chain("lit", 0x4B52)                          # 75B2 card map copy
    a.label("lit")
    a.db(0xF0, 0x40, 0xCB, 0x7F)                  # LCD off -> restore immediately
    a.jr(0x28, "restore")
    a.label("vb")
    a.db(0xF0, 0x44, 0xFE, 0x90)
    a.jr(0x38, "vb")
    a.label("top")
    a.db(0xF0, 0x44, 0xFE, 0x90)
    a.jr(0x30, "top")
    a.label("restore")                            # #83 card restore: BG0-7, OBJ0-7
    a.db(0x3E, 0x80, 0xE0, 0x68); W(0x21, L["bg0_row"]); a.db(0x0E, 0x69, 0x06, 16); W(0xCD, L["write"])
    W(0xCD, L["load_obj"])
    a.db(0xFB)
    W(0x21, 0x75B5); a.db(0xE5)                   # resume 1:75B5 (D880 = 18; fade 0F47)
    a.db(0x3E, 0x01, 0xC3, 0x61, 0x00)
    return a.finish()


def payloads(rom: bytes) -> list[tuple[int, bytes]]:
    return [(off(HOP_BANK, HOP), hop()), (off(BANK, ORG), body(tpb_labels(rom)))]


def build(parent: bytes, original: bytes | None = None, *, check_parent: bool = True) -> bytes:
    if check_parent and sha(parent) != PARENT:
        raise ValueError("boss-card-blanking parent is not the exact menu-font-map-guard candidate")
    if parent[SITE:SITE + 6] != SITE_PRE:
        raise ValueError("01:759B preimage differs")
    if parent[SITE + 6:SITE + 6 + len(TAIL_PRE)] != TAIL_PRE:
        raise ValueError("01:75A1 boss card tail preimage differs")
    result = bytearray(parent)
    result[SITE:SITE + 6] = SITE_NEW
    for o, code in payloads(parent):
        if result[o:o + len(code)] != b"\xff" * len(code):
            raise ValueError(f"payload at file {o:06X} is not free fill")
        result[o:o + len(code)] = code
    update_checksums(result)
    out = bytes(result)
    if check_parent and CANDIDATE is not None and sha(out) != CANDIDATE:
        raise ValueError(f"candidate identity drift: {sha(out)}")
    return out


def changed_spans(rom: bytes, _original: bytes | None = None) -> list[tuple[int, int]]:
    spans = [(SITE, SITE + 6), (0x014D, 0x0150)]
    spans += [(o, o + len(code)) for o, code in payloads(rom)]
    return sorted(spans)


def verify_installed(rom: bytes, original: bytes | None = None) -> list[str]:
    errors: list[str] = []
    if CANDIDATE is not None and sha(rom) != CANDIDATE:
        errors.append("candidate sha256 differs")
    if rom[SITE:SITE + 6] != SITE_NEW:
        errors.append("01:759B does not enter the boss card blanking")
    for o, code in payloads(rom):
        if rom[o:o + len(code)] != code:
            errors.append(f"payload at file {o:06X} differs")
    return errors


def reconstruct_parent(rom: bytes, original: bytes | None = None) -> bytes:
    if verify_installed(rom, original):
        raise ValueError("boss-card-blanking overlay not installed")
    parent = bytearray(rom)
    parent[SITE:SITE + 6] = SITE_PRE
    for o, code in payloads(rom):
        parent[o:o + len(code)] = b"\xff" * len(code)
    update_checksums(parent)
    out = bytes(parent)
    if sha(out) != PARENT or build(out, original) != rom:
        raise ValueError("boss-card-blanking parent reconstruction failed")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("parent", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--any-parent", action="store_true", help="diagnostic: skip the parent identity pin")
    args = parser.parse_args()
    if args.output.exists() or (ROOT / "tmp").resolve() not in args.output.resolve().parents:
        parser.error("fresh repository-local tmp output required")
    result = build(args.parent.read_bytes(), check_parent=not args.any_parent)
    args.output.mkdir(parents=True)
    (args.output / "candidate.gb").write_bytes(result)
    receipt = dict(
        schema="penta-boss-card-blanking-issue97",
        parent_sha256=sha(args.parent.read_bytes()),
        candidate_sha256=sha(result),
        builder_sha256=sha(Path(__file__).read_bytes()),
        static_failures=[] if args.any_parent else verify_installed(result),
    )
    (args.output / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, indent=2))
