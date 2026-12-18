#!/usr/bin/env python3
"""Track B: repair the window attribute rows clobbered by the item menu, at menu close.

Every menu pass, bank-14 4031-407B writes the HUD attributes (table 14:4100) into
rows 0-5, columns 0-19 of the window page (VRAM bank 1, page = LCDC.6 ? 9C00 : 9800).
The common menu exit 01:7798 only clears C07C-7F/C17C-7F and calls 0013, so the
clobbered cells stay until the scene's native full-attribute GDMA (17:6C9E, D000 bank 3
-> page) next targets that page; in the stage-2 low-health auto-menu
(candidate-lowhealth-transition/frame-3660) that is 25 frames later and the stale
menu attributes are visible on screen.

Option C (Carmelo's fallback; the bank-0 WRAM survey found no proven-free 192-byte
span): at 01:7798 copy D000-D0BF (rows 0-5 of the scene attribute image, WRAM bank 3)
to the clobbered page with one 192-byte DMA, synchronously, with IE=0, VBK=1, SVBK=3,
and every register restored before the native exit work. The stack (DFxx) is in banked
WRAM, so VBK/SVBK are held in D/E and no stack access happens while SVBK=3. The streamer-driven secret
autoscroll scene (D880 == 09) never runs 17:6C9E and is left to the game's own redraw.
The attract demo never reaches 01:7798, so attract is byte/cycle identical.

DMA mode by LCD state and LY at entry:
  LCD off            -> GDMA (immediate)
  LY 0-131           -> HBlank DMA, 12 blocks, poll FF55 until done (ends by LY 143)
  LY 132-143         -> wait for LY 144, then GDMA
  LY 144-151         -> GDMA (completes inside VBlank)
  LY 152-153         -> HBlank DMA (blocks start at line 0)

Edits:
  01:7798-77A7  native LD HL/B + CALL 09A2 x2 -> save DC09, far-call bank $2E,
                restore DC09 (the clears move into the bank-$2E body)
  2E:4000       body;  2E:779E CALL 0061 (return to bank 1);  2E:77A1 JP 4000
Bank $2E is 0xFF-filled in the JP and EN parents and is never mapped by them.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# #52 vblank-demo-gate tip (main b7797c8f).
PARENT = "2a49dcb31a37cf7b1b39e9254b24e134cb3a9f32c60e6a84e68dacdfd9050370"
CANDIDATE: str | None = "89ce5a8239448797e2ebe135f4c31c5a4457afe00316b2b3cf721043c51150eb"

BANK = 0x2E
BODY_ADDR = 0x4000
EXIT_PREIMAGE = bytes.fromhex("217cc00604cda209217cc10604cda209")
EXIT = (bytes.fromhex("fa09dc")          # 7798 LD A,(DC09)
        + b"\xf5"                        # 779B PUSH AF
        + bytes([0x3E, BANK])            # 779C LD A,$2E
        + bytes.fromhex("cd6100")        # 779E CALL 0061 -> bank $2E at 77A1
        + b"\xf1"                        # 77A1 POP AF   (back in bank 1)
        + bytes.fromhex("ea09dc")        # 77A2 LD (DC09),A
        + bytes(3))                      # 77A5 NOP x3; 77A8 CALL 0013 (native)
assert len(EXIT) == len(EXIT_PREIMAGE) == 16


def jr(src: int, dst: int) -> int:
    d = dst - (src + 2)
    assert -128 <= d <= 127, (hex(src), hex(dst))
    return d & 0xFF


def body() -> bytes:
    code = bytearray()
    labels: dict[str, int] = {}
    fix: list[tuple[int, str, str]] = []

    def emit(h: str) -> None:
        code.extend(bytes.fromhex(h))

    def here() -> int:
        return BODY_ADDR + len(code)

    def label(name: str) -> None:
        labels[name] = here()

    def jr_to(op: int, name: str) -> None:
        code.append(op); fix.append((len(code), name, "jr")); code.append(0)

    def jp_to(op: int, name: str) -> None:
        code.append(op); fix.append((len(code), name, "jp")); code.extend(b"\0\0")

    emit("c5d5")                 # PUSH BC; PUSH DE
    emit("fa80d8fe09")           # LD A,(D880); CP 09
    jp_to(0xCA, "clear")         # JP Z: streamer secret scene, leave to the game
    emit("f04047")               # LDH A,(40); LD B,A
    emit("f0fff5afe0ff")         # save IE (stack, SVBK still 1); IE=0
    emit("f04f57")               # D = VBK  (the stack lives in banked WRAM D000-DFFF,
    emit("f0705f")               # E = SVBK  so nothing touches it while SVBK=3)
    emit("3e03e070")             # SVBK=3 (D000 = scene attribute image)
    emit("3e01e04f")             # VBK=1 (attribute map)
    emit("3ed0e051afe052")       # source D000
    emit("3e98cb70")             # LD A,98; BIT 6,B
    jr_to(0x28, "dsthi")
    emit("3e9c")
    label("dsthi")
    emit("e053afe054")           # destination page row 0
    emit("cb78")                 # BIT 7,B (LCD on?)
    jr_to(0x28, "gdma")
    emit("f044fe84")             # LY < 132 -> HBlank DMA
    jr_to(0x38, "hdma")
    emit("fe98")                 # LY >= 152 -> HBlank DMA from line 0
    jr_to(0x30, "hdma")
    emit("fe90")                 # LY 144-151 -> GDMA now
    jr_to(0x30, "gdma")
    label("wait")                # LY 132-143 -> wait for VBlank
    emit("f044fe90")
    jr_to(0x38, "wait")
    label("gdma")
    emit("3e0be055")             # GDMA 12 blocks
    jr_to(0x18, "done")
    label("hdma")
    emit("3e8be055")             # HBlank DMA 12 blocks
    label("poll")
    emit("f05587")               # LDH A,(55); ADD A,A (bit 7 -> carry)
    jr_to(0x30, "poll")
    label("done")
    emit("7be0707ae04f")         # restore SVBK, VBK from E, D
    emit("f1e0ff")               # restore IE (stack readable again)
    label("clear")
    emit("217cc00604cda209217cc10604cda209")   # native clears (moved from 01:7798)
    emit("d1c1")                 # POP DE; POP BC
    emit("3e01c39e77")           # LD A,1; JP 779E (CALL 0061 -> bank 1 at 77A1)
    for pos, name, kind in fix:
        if kind == "jr":
            code[pos] = jr(BODY_ADDR + pos - 1, labels[name])
        else:
            code[pos:pos + 2] = labels[name].to_bytes(2, "little")
    return bytes(code)


TRAMP_ADDR = 0x779E
TRAMP = bytes.fromhex("cd6100") + bytes([0xC3, BODY_ADDR & 0xFF, BODY_ADDR >> 8])


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def update_checksums(rom: bytearray) -> None:
    header = 0
    for value in rom[0x0134:0x014D]:
        header = (header - value - 1) & 0xFF
    rom[0x014D] = header
    rom[0x014E:0x0150] = ((sum(rom[:0x014E]) + sum(rom[0x0150:])) & 0xFFFF).to_bytes(2, "big")


def off(bank: int, addr: int) -> int:
    return addr if addr < 0x4000 else bank * 0x4000 + addr - 0x4000


def edits() -> list[tuple[int, int, bytes, bytes]]:
    b = body()
    return [
        (1, 0x7798, EXIT_PREIMAGE, EXIT),
        (BANK, BODY_ADDR, b"\xff" * len(b), b),
        (BANK, TRAMP_ADDR, b"\xff" * len(TRAMP), TRAMP),
    ]


def build(parent: bytes, original: bytes | None = None, *, check_parent: bool = True) -> bytes:
    if check_parent and sha(parent) != PARENT:
        raise ValueError("menu-close-attr parent is not the exact expected release-chain tip")
    if bytes(parent[BANK * 0x4000:(BANK + 1) * 0x4000]) != b"\xff" * 0x4000:
        raise ValueError("bank $2E is not free in the parent")
    result = bytearray(parent)
    for bank, addr, old, new in edits():
        o = off(bank, addr)
        if bytes(result[o:o + len(old)]) != old:
            raise ValueError(f"{bank:02X}:{addr:04X} preimage differs")
        result[o:o + len(new)] = new
    update_checksums(result)
    out = bytes(result)
    if check_parent and CANDIDATE is not None and sha(out) != CANDIDATE:
        raise ValueError(f"candidate identity drift: {sha(out)}")
    return out


def changed_spans(_original: bytes | None = None) -> list[tuple[int, int]]:
    spans = [(off(b, a), off(b, a) + len(old)) for b, a, old, _ in edits()]
    spans.append((0x014D, 0x0150))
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
        raise ValueError("not the exact menu-close-attr candidate")
    if verify_installed(rom, original):
        raise ValueError("menu-close-attr overlay not installed")
    parent = bytearray(rom)
    for bank, addr, old, new in edits():
        o = off(bank, addr)
        parent[o:o + len(old)] = old
    update_checksums(parent)
    out = bytes(parent)
    if sha(out) != PARENT or build(out, original) != rom:
        raise ValueError("menu-close-attr parent reconstruction failed")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("parent", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--any-parent", action="store_true", help="diagnostic: patch a non-chain parent (e.g. EN)")
    args = parser.parse_args()
    if args.output.exists() or (ROOT / "tmp").resolve() not in args.output.resolve().parents:
        parser.error("fresh repository-local tmp output required")
    result = build(args.parent.read_bytes(), check_parent=not args.any_parent)
    args.output.mkdir(parents=True)
    (args.output / "candidate.gb").write_bytes(result)
    receipt = dict(
        schema="penta-menu-close-attr-trackB",
        parent_sha256=sha(args.parent.read_bytes()),
        candidate_sha256=sha(result),
        builder_sha256=sha(Path(__file__).read_bytes()),
        static_failures=verify_installed(result),
    )
    (args.output / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, indent=2))
