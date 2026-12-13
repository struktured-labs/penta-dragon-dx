#!/usr/bin/env python3
"""Prove YAML-owned Stage-1 palettes are live from a natural cold boot.

Save-state fixtures captured before the first palette publish (the Dec 2026
``orb-item``/``spiral-powerup`` states) read gray BG7 and a default Sara OBJ
palette until the game republishes, which looks like a bug but is a fixture
artifact.  This gate removes the ambiguity: boot cold, walk title -> GAME START
-> Stage 1 with scripted input only (no WRAM writes), sample live CRAM every
frame, and require

* BG7 == YAML ``stage1_hazard_palettes.RotatingSpikeTeeth`` within
  ``--settle`` frames of the first gameplay frame (D880==02, FFC1==01),
* OBJ2 == YAML ``SaraWitch`` at the same moment, and
* neither ever regresses on later gameplay frames (room changes included).
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
LUA = Path(__file__).with_suffix(".lua").with_name("probe_cold_boot_stage1_palettes.lua")
MGBA = ROOT / "scripts/mgba-qt-singleflight"
YAML_PATH = ROOT / "palettes/penta_palettes_v097.yaml"


def words(colors) -> str:
    return " ".join(f"{int(str(c), 16):04X}" for c in colors)


def expected() -> tuple[str, str]:
    data = yaml.safe_load(YAML_PATH.read_text())
    bronze = words(data["stage1_hazard_palettes"]["RotatingSpikeTeeth"]["colors"])
    sara = words(data["obj_palettes"]["SaraWitch"]["colors"])
    return bronze, sara


def run_probe(rom: Path, out: Path, frames: int, shot: Path | None) -> Path:
    work = Path(tempfile.mkdtemp(prefix="cold-pal-", dir=ROOT / "tmp"))
    try:
        (work / "candidate.gb").write_bytes(rom.read_bytes())
        env = dict(os.environ)
        for key in ("DISPLAY", "WAYLAND_DISPLAY"):
            env.pop(key, None)
        env.update(QT_QPA_PLATFORM="offscreen", SDL_AUDIODRIVER="dummy",
                   COLD_PAL_OUT=str(out), COLD_PAL_FRAMES=str(frames))
        if shot:
            env["COLD_PAL_SHOT"] = str(shot)
        subprocess.run([str(MGBA), "--script", str(LUA), "-C",
                        f"savegamePath={work}", str(work / "candidate.gb")],
                       env=env, check=False, timeout=600,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return out


def analyze(trace: Path, bronze: str, sara: str, settle: int) -> list[str]:
    rows = [line.rstrip("\n").split("\t") for line in trace.read_text().splitlines()[1:]]
    failures: list[str] = []
    first = next((int(r[0]) for r in rows if len(r) == 7 and r[1] == "02" and r[2] == "01"), None)
    if first is None:
        return ["never reached Stage-1 gameplay (D880=02, FFC1=01)"]
    settled = next((int(r[0]) for r in rows if len(r) == 7 and int(r[0]) >= first
                    and r[4] == bronze and r[6] == sara), None)
    if settled is None:
        return [f"BG7/OBJ2 never matched YAML after first gameplay frame {first}"]
    if settled - first > settle:
        failures.append(f"palettes took {settled - first} frames after first gameplay "
                        f"frame (limit {settle})")
    # Room swaps drop D880 to 00 while the engine blanks/republishes; only
    # steady gameplay frames (D880=02) must keep the YAML palettes.
    bad = [int(r[0]) for r in rows if len(r) == 7 and int(r[0]) > settled
           and r[1] == "02" and (r[4] != bronze or r[6] != sara)]
    if bad:
        failures.append(f"{len(bad)} later frames lost BG7/OBJ2 (first at {bad[0]})")
    print(f"first gameplay frame {first}; YAML palettes live at {settled} "
          f"(+{settled - first}); frames checked {len(rows)}; regressions {len(bad)}")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=ROOT / "tmp/cold-boot-stage1-palettes.tsv")
    parser.add_argument("--frames", type=int, default=1500)
    parser.add_argument("--settle", type=int, default=12)
    parser.add_argument("--screenshot", type=Path)
    args = parser.parse_args()
    bronze, sara = expected()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    run_probe(args.rom, args.out, args.frames, args.screenshot)
    if not args.out.is_file():
        print("FAIL: probe produced no trace")
        return 1
    failures = analyze(args.out, bronze, sara, args.settle)
    for failure in failures:
        print("FAIL:", failure)
    print("PASS" if not failures else "FAIL")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
