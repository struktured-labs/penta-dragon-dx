#!/usr/bin/env python3
"""Issue #52: exact-cycle demo-gated P2 (HL-pointer merge). See docs/audit/vblank_cost_issue52.md.

0:06D5  00 00 00 21D4FF 34  -> 21D4FF 34 2109DD   (36T == 36T; FFD4 still incremented, HL=DD09 after)
0D:769B CALL $76AE -> CALL HELPER (12-byte helper moved verbatim; CALL cost unchanged)
0D:76A8..76C0 (25 bytes: 6-byte pad + old helper + 7-byte pad) -> A1 (8) + CD (14)
0D:76EE..7702 new body (21 bytes): A, B identical; ADD A,(HL)/CP $40/JR NZ,CD; JP F
Path costs vs main (single-speed T): A exact, B exact,
  CD (req $20/$60, or $40 in demo): +28 before helper; tail NOP/JP Z/INC HL,DEC HL,NOP/JR 7703
     Z: 4+16 = 20 = 48-28;  NZ: 4+12+20+12 = 48 = 76-28  -> exact
  F (req $40, DD09==0): LY<$93 -> JP $7703 (helper no-op), else original helper call
"""
import argparse, hashlib, sys
from pathlib import Path
EXPECTED = "83b68f3443eb1db127aeb41f2820d50143cb1dbcd50045069791c5507d6c328c"
def off(bank, addr): return addr if addr < 0x4000 else bank * 0x4000 + addr - 0x4000
def jr(src, dst):
    d = dst - (src + 2); assert -128 <= d <= 127, (hex(src), hex(dst)); return d & 0xFF
HELPER = bytes.fromhex("fafac4b72803" "3e08c9" "3e3fc9")
def build(d, helper_addr, fp_addr, region_bank=13):
    A1, CD = 0x76A8, 0x76B0
    a1 = bytes.fromhex("3e19cd4708c38574")
    cd = bytes.fromhex("3e19cd4708") + b"\x00" + bytes.fromhex("ca1d6f") + bytes.fromhex("232b00") + bytes([0x18, jr(CD + 12, 0x7703)])
    assert len(cd) == 14
    body = bytes.fromhex("fa80d8") + b"\x3d" + bytes([0x28, jr(0x76F2, A1)]) + bytes.fromhex("f0c4e660ca1d6f")
    body += b"\x86" + bytes.fromhex("fe40") + bytes([0x20, jr(0x76FE, CD)])
    body += bytes([0xC3, fp_addr & 0xFF, fp_addr >> 8])
    assert len(body) == 21, len(body)
    fp = bytes.fromhex("f044fe93da0377" "3e19cd4708c38574")
    old_body = bytes.fromhex("fa80d83d2807f0c4e660ca1d6f3e19cd4708c38574")
    edits = [
        (0, 0x06D5, bytes.fromhex("00000021d4ff34"), bytes.fromhex("21d4ff342109dd")),
        (13, 0x769B, bytes.fromhex("cdae76"), bytes([0xCD, helper_addr & 0xFF, helper_addr >> 8])),
        (13, 0x76A8, bytes(6) + HELPER + bytes(7), a1 + cd + bytes(3)),
        (13, 0x76EE, old_body, body),
    ]
    hb = 0 if helper_addr < 0x4000 else 13
    fb = 0 if fp_addr < 0x4000 else 13
    edits.append((hb, helper_addr, bytes(len(HELPER)), HELPER))
    edits.append((fb, fp_addr, bytes(len(fp)), fp))
    for bank, addr, old, new in edits:
        o = off(bank, addr); assert bytes(d[o:o+len(old)]) == old, (hex(addr), d[o:o+len(old)].hex())
        d[o:o+len(new)] = new
    return d
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("rom", type=Path); ap.add_argument("out", type=Path)
    ap.add_argument("--helper", type=lambda s: int(s, 16), required=True)
    ap.add_argument("--fast", type=lambda s: int(s, 16), required=True)
    a = ap.parse_args(); d = bytearray(a.rom.read_bytes())
    if hashlib.sha256(d).hexdigest() != EXPECTED: print("unexpected input ROM", file=sys.stderr); return 2
    build(d, a.helper, a.fast)
    s = (sum(d) - d[0x14E] - d[0x14F]) & 0xFFFF; d[0x14E], d[0x14F] = s >> 8, s & 0xFF
    a.out.parent.mkdir(parents=True, exist_ok=True); a.out.write_bytes(d)
    print(a.out, hashlib.sha256(d).hexdigest()); return 0
if __name__ == "__main__": raise SystemExit(main())
