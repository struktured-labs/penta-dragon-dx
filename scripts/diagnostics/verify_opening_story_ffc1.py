#!/usr/bin/env python3
"""Regression gate: post-attract OPENING START loads per-picture CGB story palettes.

Button-input-only replay on candidate and exact parent (negative control).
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
import build_opening_story_ffc1 as stage  # noqa: E402

MGBA = ROOT / "scripts/mgba-qt-singleflight"
PROBE = ROOT / "scripts/diagnostics/probe_opening_story_ffc1.lua"


def run(rom: Path, out: Path, timeout: float) -> dict[int, dict[str, object]]:
    env = os.environ.copy()
    env.update(
        QT_QPA_PLATFORM="offscreen",
        SDL_AUDIODRIVER="dummy",
        OPENING_STORY_FFC1_OUT=str(out),
    )
    env.pop("DISPLAY", None)
    env.pop("WAYLAND_DISPLAY", None)
    try:
        result = subprocess.run(
            [str(MGBA), "--fastforward", "--script", str(PROBE), str(rom)],
            cwd=ROOT, env=env, capture_output=True, timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired:
        raise SystemExit(f"FAIL: opening-story-ffc1 probe timed out: {rom.name}")
    if result.returncode == 75:
        raise SystemExit(75)
    done = Path(str(out) + ".done")
    if not out.is_file() or not done.is_file() or done.read_text().strip() != "OK":
        raise SystemExit(f"FAIL: opening-story-ffc1 probe incomplete: {rom.name}")
    rows: dict[int, dict[str, object]] = {}
    for line in out.read_text().splitlines()[1:]:
        art, frame, scene, ffc1, df49, df4a, nz98, uniq = line.split("\t")
        rows[int(art)] = {
            "frame": int(frame),
            "scene": scene,
            "ffc1": ffc1,
            "df49": df49,
            "df4a": df4a,
            "nz98": int(nz98),
            "unique_rgb": int(uniq),
        }
    return rows


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("rom", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--timeout", type=float, default=180.0)
    a = p.parse_args()
    out = a.output.resolve()
    if out.exists() or (ROOT / "tmp").resolve() not in out.parents:
        p.error("fresh repository tmp output required")
    rom = a.rom.read_bytes()
    import build_stage01_story_exit as stage01
    if hashlib.sha256(rom).hexdigest() == stage01.CANDIDATE:
        rom = stage01.reconstruct_parent(rom)
    errors = stage.verify_installed(rom)
    if errors:
        print("FAIL: " + "; ".join(errors))
        return 1
    parent = stage.reconstruct_parent(rom)
    out.mkdir(parents=True)
    (out / "candidate.gb").write_bytes(rom)
    (out / "parent.gb").write_bytes(parent)
    cand = run(out / "candidate.gb", out / "candidate.tsv", a.timeout)
    ctrl = run(out / "parent.gb", out / "parent.tsv", a.timeout)
    expected_df49 = {1: "99", 2: "9a", 3: "9b"}
    checks = {
        "candidate_all_three_arts_captured": sorted(cand) == [1, 2, 3],
        "candidate_ffc1_cleared": all(cand[i]["ffc1"] == "00" for i in (1, 2, 3)),
        "candidate_story_attr_ids_loaded": all(
            cand[i]["df49"] == expected_df49[i] and cand[i]["df4a"] == "12"
            for i in (1, 2, 3)
        ),
        "candidate_story_attrs_written": all(cand[i]["nz98"] >= 150 for i in (1, 2, 3)),
        "candidate_full_cgb_colors": all(cand[i]["unique_rgb"] > 4 for i in (1, 2, 3)),
        "control_all_three_arts_captured": sorted(ctrl) == [1, 2, 3],
        "control_reproduces_stale_ffc1": all(ctrl[i]["ffc1"] == "01" for i in (1, 2, 3)),
        "control_reproduces_cyan_story": all(
            ctrl[i]["df49"] == "00" and ctrl[i]["df4a"] == "ff"
            and ctrl[i]["nz98"] == 0 and ctrl[i]["unique_rgb"] <= 4
            for i in (1, 2, 3)
        ),
    }
    report = {
        "passed": all(checks.values()),
        "checks": checks,
        "candidate": cand,
        "control": ctrl,
        "candidate_sha256": hashlib.sha256(rom).hexdigest(),
        "parent_sha256": hashlib.sha256(parent).hexdigest(),
    }
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(("PASS" if report["passed"] else "FAIL") + " opening-story-ffc1 " + json.dumps(checks))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
