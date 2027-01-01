"""Clear leftover story attributes on the real-story exit before STAGE 01.

The STAGE 01 splash is shared with the attract demo. The leftover bank-1
attributes and story palettes exist only after the real opening story, whose
exit jumps from 00:3B6F to 00:0162. Attract reaches the splash from 00:01A7
and never executes 00:3B6F. Redirect that story-only jump through a helper in
free bank 2F that clears VRAM bank-1 attributes, restores the attract splash
palettes, waits for the delayed story attribute upload to finish, and clears
again before the splash is displayed.
"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PARENT = "71cdb29358077d4f277f1d047ed81631b2ea4c6c63d968c13d6868f72ddd0917"
CANDIDATE = "c2bc4f89caa7ad50caeafd018e31dcebc89a049095a4fe1c774b6be949aff8f7"
ENGLISH_CANDIDATE = "8498ef0fa68af676f5f03680eec9e0f4b2d7c3d86f0d5a4da40cb5d25c98af12"

PATCHES = [
    # Story exit 00:3B6F jp 0162 -> call 01:50EF, the existing bank-1 trampoline
    # into bank 2F. Bank-1 stage records stay untouched.
    (0x03B6F, bytes.fromhex("c36201"), bytes.fromhex("cdef50")),
    # 2F:50F9 title-helper entry -> checker at 2F:5420.
    (0xBD0F9, bytes.fromhex("3ec4e0"), bytes.fromhex("c32054")),
    # Checker: if the trampoline return address is 3B72, this is the story exit.
    (0xBD420, bytes.fromhex("ff" * 28), bytes.fromhex(
        "e5f5f8082afe72200a2afe3b2005f1e1c34054"
        "f1e13ec4e048c3fc50"
    )),
    # Story path enters the existing cleanup at 2F:5400.
    (0xBD440, bytes.fromhex("ffffff"), bytes.fromhex("c30054")),
    # After cleanup, replace the saved return address with 0162 and restore
    # the saved bank and AF through 00:213A.
    (0xBD460, bytes.fromhex("ff" * 18), bytes.fromhex(
        "f13e01c1d1116201d5c5f5c33a21"
    )),
    (0xBD214, bytes.fromhex("ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff"), bytes.fromhex("f5c5d5e5f04ff53e01e04f210098010004f040cb7f2808f041e603fe0328f8af220b78b120ebf1e04ff068f5168021d8520610f040cb7f280ef041e603fe0320f8f041e60320fa7ae0682ae0692ae0692ae0692ae0697ac604570520d6f1e068e1d1c1f1c32053")),
    (0xBD2D9, bytes.fromhex("ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff"), bytes.fromhex("7fe07f803d000083308330833083308330987f987f987f8330df5bdf5bdf5b8330926a926a926a8330")),
    (0xBD303, bytes.fromhex("ff"), bytes.fromhex("03")),
    (0xBD305, bytes.fromhex("ff"), bytes.fromhex("03")),
    (0xBD307, bytes.fromhex("ffffffffffffffffff"), bytes.fromhex("0383307f0b7f0b7f0b")),
    (0xBD311, bytes.fromhex("ffffffffffffff"), bytes.fromhex("7fe07f803d0000")),
    (0xBD320, bytes.fromhex("ffffffffffffffffffffffffffffffffffffffff"), bytes.fromhex("0606f044fe9038faf044fe9030fa0520f1c34053")),
    (0xBD340, bytes.fromhex("ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff"), bytes.fromhex("f5c5d5e5f04ff53e01e04f210098010004f040cb7f2808f041e603fe0328f8af220b78b120ebf1e04ff068f5168021d8520610f040cb7f280ef041e603fe0320f8f041e60320fa7ae0682ae0692ae0692ae0692ae0697ac604570520d6f1e068e1d1c1f1c36054")),
    (0xBD400, bytes.fromhex("ffffffffffffffffffffffffffffffffffffffffffffffffffffff"), bytes.fromhex("e5c5f5f306a02100c0cda20906a02100c1cda209fbf1c1e1c31452")),
]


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
    for offset, old, new in PATCHES:
        if rom[offset:offset + len(old)] != old:
            raise ValueError(f"site 0x{offset:05X} mismatch: {rom[offset:offset + len(old)].hex()}")
        rom[offset:offset + len(new)] = new
    update_checksums(rom)
    result = bytes(rom)
    if check_parent and sha(result) != CANDIDATE:
        raise ValueError(f"candidate sha256 mismatch: {sha(result)}")
    return result


def reconstruct_parent(rom: bytes, stock: bytes | None = None) -> bytes:
    identity = sha(rom)
    if identity not in (CANDIDATE, ENGLISH_CANDIDATE):
        raise ValueError(f"unexpected stage01 story-exit candidate: {identity}")
    out = bytearray(rom)
    for offset, old, new in PATCHES:
        if out[offset:offset + len(new)] != new:
            raise ValueError(f"site 0x{offset:05X} does not hold stage01 story-exit patch")
        out[offset:offset + len(old)] = old
    update_checksums(out)
    parent = bytes(out)
    if identity == CANDIDATE and sha(parent) != PARENT:
        raise ValueError(f"reconstructed parent sha256 mismatch: {sha(parent)}")
    return parent


def verify_installed(rom: bytes, stock: bytes | None = None) -> list[str]:
    errors: list[str] = []
    identity = sha(rom)
    if identity not in (CANDIDATE, ENGLISH_CANDIDATE):
        errors.append(f"sha256 {identity} is not a stage01 story-exit candidate")
    for offset, old, new in PATCHES:
        if rom[offset:offset + len(new)] != new:
            errors.append(f"site 0x{offset:05X} does not match expected patch")
    return errors
