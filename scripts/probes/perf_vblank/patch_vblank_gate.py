#!/usr/bin/env python3
"""Issue #52: demo-gated P2 (pending-LCDC $40 fast path) with exact attract-path cycles.

0:06D5  NOP x3        -> LD DE,$DD09           (12T == 12T)
0D:746D JP $76EE      -> JP $79BB              (16T == 16T; old 76EE body left intact)
0D:79BB new 76EE body (bank-13 free run, 70 bytes). Paths, single-speed T vs main:
  A  D880==1          identical instructions                         exact
  B  C4&$60==0        identical instructions                         exact
  C  req $20/$60      +20 (CP/JR) then inlined 7485->7400 tail, pads 12/16: Z -20, NZ -20   exact
  D  req $40, DD09!=0 +40 then inlined tail, pad 8: NZ -40 exact; Z (helper LY/LCDC-off return) -32 => +8
  F  req $40, DD09==0 P2 fast path: LY<$93 -> JP $7703 (helper is a no-op returning NZ there)
"""
import argparse, hashlib, sys
from pathlib import Path
EXPECTED = "83b68f3443eb1db127aeb41f2820d50143cb1dbcd50045069791c5507d6c328c"
def off(bank, addr): return addr if addr < 0x4000 else bank * 0x4000 + addr - 0x4000
def jr(src, dst):
    d = dst - (src + 2); assert -128 <= d <= 127; return d & 0xFF
def body(base=0x79BB):
    lab = {}; out = []
    def emit(addr_label=None, code=b""):
        pass
    # two-pass assembly
    for p in range(2):
        code = bytearray(); a = base
        def put(b):
            nonlocal a; code.extend(b); a += len(b)
        def mark(n): lab[n] = a
        def J(op, n):
            put(bytes([op, jr(a, lab.get(n, a + 2))]))
        put(bytes.fromhex("fa80d8")); put(b"\x3d"); J(0x28, "A1")
        put(bytes.fromhex("f0c4e660")); put(bytes.fromhex("ca1d6f"))
        put(bytes.fromhex("fe40")); J(0x20, "C1")
        put(b"\x1a\xb7"); J(0x20, "D1")
        mark("F"); put(bytes.fromhex("f044fe93da0377"))
        mark("A1"); put(bytes.fromhex("3e19cd4708c38574"))
        mark("C1"); put(bytes.fromhex("3e19cd4708") + bytes(3) + bytes.fromhex("ca1d6f") + bytes(4) + bytes.fromhex("c30377"))
        mark("D1"); put(bytes.fromhex("3e19cd4708") + bytes.fromhex("ca1d6f") + bytes(2) + bytes.fromhex("c30377"))
    return bytes(code), lab
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("rom", type=Path); ap.add_argument("out", type=Path)
    a = ap.parse_args(); d = bytearray(a.rom.read_bytes())
    if hashlib.sha256(d).hexdigest() != EXPECTED: print("unexpected input ROM", file=sys.stderr); return 2
    code, lab = body()
    assert len(code) <= 70, len(code)
    edits = [(0, 0x06D5, bytes(3), bytes.fromhex("1109dd")),
             (13, 0x746D, bytes.fromhex("c3ee76"), bytes.fromhex("c3bb79")),
             (13, 0x79BB, bytes(70), code + bytes(70 - len(code)))]
    for bank, addr, old, new in edits:
        o = off(bank, addr); assert bytes(d[o:o+len(old)]) == old, (hex(addr), d[o:o+len(old)].hex()); d[o:o+len(new)] = new
    s = (sum(d) - d[0x14E] - d[0x14F]) & 0xFFFF; d[0x14E], d[0x14F] = s >> 8, s & 0xFF
    a.out.parent.mkdir(parents=True, exist_ok=True); a.out.write_bytes(d)
    print(a.out, hashlib.sha256(d).hexdigest(), len(code), {k: hex(v) for k, v in lab.items()})
    return 0
if __name__ == "__main__": raise SystemExit(main())
