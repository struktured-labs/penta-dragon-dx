#!/usr/bin/env python3
"""Regression gate: correct first title frame, black title exit, unchanged banner.

Cold-boots the candidate and its exact parent (negative control), without input
or memory writes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/diagnostics"))
import build_title_exit_palettes as stage  # noqa: E402

MGBA = ROOT / "scripts/mgba-qt-singleflight"
PROBE = ROOT / "scripts/diagnostics/probe_title_exit_palettes.lua"


def run(rom: Path, out: Path, timeout: float) -> dict[int, list[str]]:
    env = os.environ.copy()
    env.update(QT_QPA_PLATFORM="offscreen", SDL_AUDIODRIVER="dummy", TITLE_EXIT_OUT=str(out))
    env.pop("DISPLAY", None)
    env.pop("WAYLAND_DISPLAY", None)
    try:
        result = subprocess.run([str(MGBA), "--fastforward", "--script", str(PROBE), str(rom)],
                                cwd=ROOT, env=env, capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        raise SystemExit(f"FAIL: title-exit probe timed out: {rom.name}")
    if result.returncode == 75:
        raise SystemExit(75)
    if not out.is_file() or not Path(str(out) + ".done").is_file():
        raise SystemExit(f"FAIL: title-exit probe produced no complete report: {rom.name}")
    rows = {}
    for line in out.read_text().splitlines()[1:]:
        fields = line.split("\t")
        rows[int(fields[0])] = fields[1:]
    return rows


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("rom", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--timeout", type=float, default=120.0)
    a = p.parse_args()
    out = a.output.resolve()
    if out.exists() or (ROOT / "tmp").resolve() not in out.parents:
        p.error("fresh repository tmp output required")
    rom = a.rom.read_bytes()
    import build_opening_story_ffc1 as opening_story
    title_rom = rom
    import build_stage01_story_exit as stage01
    if hashlib.sha256(title_rom).hexdigest() == stage01.CANDIDATE:
        title_rom = stage01.reconstruct_parent(title_rom)
    if hashlib.sha256(title_rom).hexdigest() == opening_story.CANDIDATE:
        title_rom = opening_story.reconstruct_parent(title_rom)
    errors = stage.verify_installed(title_rom)
    if errors:
        print("FAIL: " + "; ".join(errors))
        return 1
    parent = stage.reconstruct_parent(title_rom)
    out.mkdir(parents=True)
    (out / "candidate.gb").write_bytes(rom)
    (out / "parent.gb").write_bytes(parent)
    cand = run(out / "candidate.gb", out / "candidate.tsv", a.timeout)
    ctrl = run(out / "parent.gb", out / "parent.tsv", a.timeout)
    expected = list(range(1, 1042))
    if sorted(cand) != expected or sorted(ctrl) != expected:
        print("FAIL: incomplete title-exit frame trace")
        return 1
    exit_frames = range(971, 1026)
    cand_diff35 = int(cand[36][3])
    ctrl_diff35 = int(ctrl[36][3])
    checks = {
        "first_title_frame_has_period_not_digit9": 0 <= cand_diff35 <= 4 and int(cand[35][2]) > 0,
        "stable_title_unchanged": cand[36][:3] == ctrl[36][:3],
        "title_exit_black": all(cand[n][2] == "0" for n in exit_frames),
        "banner_appears_unchanged": all(
            cand[n][:3] == ctrl[n][:3] and ctrl[n][0] == "1c" and int(cand[n][2]) > 0
            for n in (1026, 1041)),
        "scene_sequence_unchanged": all(cand[n][0] == ctrl[n][0] for n in expected)
            and cand[35][0] == "01" and cand[970][0] == "00",
        "control_shows_wrong_first_frame": ctrl_diff35 >= 20,
        "control_shows_visible_exit": sum(int(ctrl[n][2]) > 0 for n in exit_frames) > 0,
    }
    report = dict(passed=all(checks.values()), checks=checks,
                  cand_diff35_pixels=cand_diff35, ctrl_diff35_pixels=ctrl_diff35,
                  candidate_sha256=hashlib.sha256(rom).hexdigest(),
                  parent_sha256=hashlib.sha256(parent).hexdigest())
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(("PASS" if report["passed"] else "FAIL") + " title-exit-palettes " + json.dumps(checks))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
