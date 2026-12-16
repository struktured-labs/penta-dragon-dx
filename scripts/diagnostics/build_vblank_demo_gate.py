#!/usr/bin/env python3
"""Issue #52: exact-cycle demo-gated P2 (HL-pointer merge) as a release-chain stage.

See docs/audit/vblank_cost_issue52.md. The VBlank bank-13 dispatch calls the
bank-19 helper for every $40 request. In real gameplay the demo flag DD09 is 0
outside the 42 stage-intro frames, so the helper's result is only needed on the
LY window; the gated fast path skips the bank-19 round trip there. During the
attract demo DD09 is 1 and every path costs exactly the same cycles as before,
so attract timing stays byte-identical.

Edits (all in bank 0 / bank 13; the two moved blocks sit in bank-13 zero spans
that the bank-aware coverage probe cov7 never saw executed or read from bank 13
in attract or scripted gameplay):
  0:06D5   000000 21D4FF 34 -> 21D4FF 34 2109DD   (36T == 36T; HL = DD09 after)
  0D:769B  CALL 76AE -> CALL 74B4                (helper moved verbatim)
  0D:74B4  helper (12 bytes, dead 0D:7400 slot)
  0D:74C0  CDX (13 bytes) + 0D:74CD CDT (14 bytes), dead 0D:7400 slot: exact-cycle
           helper entry at 19:6C8E for the non-fast requests, and the matching tail
  0D:76A8  pad + old helper + pad -> A1 (8) + CD (14)
  0D:76EE  new 21-byte body
  0D:74DC  fast block (22 bytes, 74DC-74F1) in the dead 0D:7400 arena-LUT
           slot (17:6E00 redirects H=$74 to bank 23), so the cameo LUT at
           0D:7500 stays byte-identical.

Exact LY decision (fix for the gameplay_movement_stress route divergence):
the bank-19 helper decides NZ (flip now, 7703) vs Z (defer, 6F1D) from the LY
it reads at 19:6C8E, 220T after 0D:76FB. The fast block reads LY 40T after
76FB, i.e. 180T early, and the first version compared that early read with
$94. When the early read was $93 and LY reached $94 inside those 180T, the
gated ROM flipped the BG/window page a frame earlier than main (and than the
original game logic), pushed the 6F1D chain later, and the stage-7 patrol
routes diverged. Now: early LY <= $92 -> NZ (LY cannot gain two lines in 180T),
early LY >= $94 -> Z, early LY == $93 -> wait exactly to the helper's read cycle
(220T after 76FB), re-read LY and decide on it (XOR 1 maps $93->$92 = NZ and
$94->$95 = Z through the same compare). Every decision now equals the
helper's; only the cycles after the decision are saved.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# #97 boss-card-blanking tip (main 42b1ee4c).
PARENT = "5adaabb485ef21c7e6a95d7db06d156712189af4453ee5ae6ce78adcee783870"
CANDIDATE: str | None = "2a49dcb31a37cf7b1b39e9254b24e134cb3a9f32c60e6a84e68dacdfd9050370"

HELPER_ADDR = 0x74B4
# 74B4-74BF: dead 0D:7400 arena-LUT slot (17:6E00 always serves H=$74 from bank 23).
# 0D:65D4-65DF is NOT free: the 0:0D12/0D3D tile copier reads it in the Crystal Dragon arena.
HELPER_PREIMAGE = bytes(6) + b"\x04" + bytes(5)
FAST_ADDR = 0x74DC
HELPER = bytes.fromhex("fafac4b72803" "3e08c9" "3e3fc9")
FAST = (bytes.fromhex("f044")        # 74DC LDH A,(44)  first read, 40T after 76FB
        + bytes.fromhex("fe93")      # 74DE CP $93
        + bytes.fromhex("da0377")    # 74E0 JP C,7703   LY<=$92 -> helper would read <=$93 -> NZ
        + bytes.fromhex("c21d6f")    # 74E3 JP NZ,6F1D  LY>=$94 -> helper would read >=$94 -> Z
        + bytes.fromhex("3e08")      # 74E6 LD A,8      LY==$93: wait for the helper's read cycle
        + bytes.fromhex("3d")        # 74E8 DEC A
        + bytes([0x20, 0xFD])        # 74E9 JR NZ,74E8
        + bytes.fromhex("00")        # 74EB NOP
        + bytes.fromhex("f044")      # 74EC LDH A,(44)  second read, exactly 220T after 76FB
        + bytes.fromhex("ee01")      # 74EE XOR 1       $93->$92 (NZ), $94->$95 (Z)
        + bytes([0x18, 0xEC]))       # 74F0 JR 74DE
# Parent bytes 74DC-74F1 (dead 0D:7400 arena-LUT slot; 74DC-74E4 also proven free by cov7).
FAST_PREIMAGE = bytes.fromhex("00000000000000000004000404040404040404040000")
assert len(FAST) == len(FAST_PREIMAGE) == 22
# T-states from 0D:76FB (ADD A,(HL)) to each LDH A,(44): first 8+8+8+16 = 40;
# second 40 + 12+8+12+12+8 + 7*16+12 + 4 = 220, the cycle of 19:6C8E on main.
assert 40 + 12 + 8 + 12 + 12 + 8 + 7 * 16 + 12 + 4 == 220
A1_ADDR, CD_ADDR = 0x76A8, 0x76B0
CDX_ADDR = 0x74C0
CDX = (bytes.fromhex("214d08e5")     # 74C0 LD HL,084D; PUSH HL  (helper RET -> JP 0061 with A=0D)
       + bytes.fromhex("218e6ce5")   # 74C4 LD HL,6C8E; PUSH HL  (0061's RET -> helper LY read)
       + bytes.fromhex("3e19")       # 74C8 LD A,19
       + bytes.fromhex("c36100"))    # 74CA JP 0061
CDX_PREIMAGE = bytes.fromhex("00040404000000040404040400")
assert len(CDX) == len(CDX_PREIMAGE) == 13
assert 28 + 3 * 4 + 24 + 12 + 16 + 12 + 16 + 8 + 16 + 76 == 220
CDT_ADDR = 0x74CD
CDT = (bytes.fromhex("2109dd")       # 74CD LD HL,DD09
       + b"\x00"                     # 74D0 NOP
       + bytes.fromhex("ca1d6f")     # 74D1 JP Z,6F1D
       + bytes(4)                    # 74D4 NOP x4
       + bytes.fromhex("c30377"))    # 74D8 JP 7703
CDT_PREIMAGE = bytes.fromhex("0000000004040400040404040404")
assert len(CDT) == len(CDT_PREIMAGE) == 14
# From the helper RET: 084D JP 0061 (16) + switch (76) = 92, then JP CDT 16, LD HL 12, NOP 4.
assert 92 + 16 + 12 + 4 + 16 == 16 + 76 + 16 + 16 + 16 == 140                  # Z
assert 92 + 16 + 12 + 4 + 12 + 16 + 16 == 16 + 76 + 16 + 16 + 12 + 16 + 16 == 168  # NZ
A1 = bytes.fromhex("3e19cd4708c38574")
OLD_BODY = bytes.fromhex("fa80d83d2807f0c4e660ca1d6f3e19cd4708c38574")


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


def jr(src: int, dst: int) -> int:
    d = dst - (src + 2)
    assert -128 <= d <= 127, (hex(src), hex(dst))
    return d & 0xFF


def cd_block() -> bytes:
    """0D:76B0, every request other than ($40 with DD09 == 0).

    The previous CD block re-ran main's LD A,19 / CALL 0847 sequence after the
    28T dispatch (ADD A,(HL); CP 40; JR NZ), so the helper's LY read at 19:6C8E
    landed 28T late and a $20 attribute request with LY $93 -> $94 inside that
    gap could skip a GDMA main performs. This path is only reached with D880 != 1
    (76F2) and the LCD on (LY was $90-$93 at 7464), so the helper's LCDC/D880
    pre-checks (6C80-6C8D, 64T) are known to fall through; CDX enters the helper
    at 6C8E through the existing bank-0 switch 0061 with a return chain
    [76B6][084D][6C8E] (084D is the stock "JP 0061" tail that restores bank 0D
    with the helper's A=0D, flags untouched). Pad so the read is exactly main's:
    28 + 3*4 + 24 (CALL) + 12+16+12+16+8+16 + 76 (0061/09BE switch) = 220T.
    After the helper returns, CDT restores HL = DD09 and pads so both outcomes
    cost exactly what main (and gate96) spent from the helper RET to 6F1D/7703:
    Z 140T, NZ 168T, keeping attract (DD09 = 1) cycle-identical to main.
    """
    cd = (b"\x00\x00\x00" + bytes([0xCD, CDX_ADDR & 0xFF, CDX_ADDR >> 8])
          + bytes([0xC3, CDT_ADDR & 0xFF, CDT_ADDR >> 8]) + bytes(5))
    assert len(cd) == 14
    return cd


def new_body() -> bytes:
    body = bytes.fromhex("fa80d8") + b"\x3d" + bytes([0x28, jr(0x76F2, A1_ADDR)]) + bytes.fromhex("f0c4e660ca1d6f")
    body += b"\x86" + bytes.fromhex("fe40") + bytes([0x20, jr(0x76FE, CD_ADDR)])
    body += bytes([0xC3, FAST_ADDR & 0xFF, FAST_ADDR >> 8])
    assert len(body) == 21
    return body


def edits() -> list[tuple[int, int, bytes, bytes]]:
    """(bank, cpu address, parent bytes, stage bytes)."""
    return [
        (0, 0x06D5, bytes.fromhex("00000021d4ff34"), bytes.fromhex("21d4ff342109dd")),
        (13, 0x769B, bytes.fromhex("cdae76"), bytes([0xCD, HELPER_ADDR & 0xFF, HELPER_ADDR >> 8])),
        (13, 0x76A8, bytes(6) + HELPER + bytes(7), A1 + cd_block() + bytes(3)),
        (13, 0x76EE, OLD_BODY, new_body()),
        (13, HELPER_ADDR, HELPER_PREIMAGE, HELPER),
        (13, FAST_ADDR, FAST_PREIMAGE, FAST),
        (13, CDX_ADDR, CDX_PREIMAGE, CDX),
        (13, CDT_ADDR, CDT_PREIMAGE, CDT),
    ]


def build(parent: bytes, original: bytes | None = None) -> bytes:
    if sha(parent) != PARENT:
        raise ValueError("vblank-demo-gate parent is not the exact expected release-chain tip")
    result = bytearray(parent)
    for bank, addr, old, new in edits():
        o = off(bank, addr)
        if bytes(result[o:o + len(old)]) != old:
            raise ValueError(f"{bank:02X}:{addr:04X} preimage differs")
        result[o:o + len(new)] = new
    update_checksums(result)
    out = bytes(result)
    if CANDIDATE is not None and sha(out) != CANDIDATE:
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
        raise ValueError("not the exact vblank-demo-gate candidate")
    if verify_installed(rom, original):
        raise ValueError("vblank-demo-gate overlay not installed")
    parent = bytearray(rom)
    for bank, addr, old, new in edits():
        o = off(bank, addr)
        parent[o:o + len(old)] = old
    update_checksums(parent)
    out = bytes(parent)
    if sha(out) != PARENT or build(out, original) != rom:
        raise ValueError("vblank-demo-gate parent reconstruction failed")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("parent", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or (ROOT / "tmp").resolve() not in args.output.resolve().parents:
        parser.error("fresh repository-local tmp output required")
    result = build(args.parent.read_bytes())
    args.output.mkdir(parents=True)
    (args.output / "candidate.gb").write_bytes(result)
    receipt = dict(
        schema="penta-vblank-demo-gate-issue52",
        parent_sha256=PARENT,
        candidate_sha256=sha(result),
        builder_sha256=sha(Path(__file__).read_bytes()),
        static_failures=verify_installed(result),
    )
    (args.output / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, indent=2))
