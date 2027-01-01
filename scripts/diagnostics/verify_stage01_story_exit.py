#!/usr/bin/env python3
"""Regression gate: STAGE 01 digit stays cyan after the real opening story.

Button-input-only replay of cold OPENING START and post-attract OPENING START.
The exact parent is the negative control and still shows the green digit.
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
import build_stage01_story_exit as stage  # noqa: E402

MGBA = ROOT / "scripts/mgba-qt-singleflight"
PROBE = ROOT / "scripts/diagnostics/probe_stage01_story_exit.lua"


def run(rom: Path, out: Path, mode: str, timeout: float) -> list[dict[str, object]]:
    env = os.environ.copy()
    env.update(
        QT_QPA_PLATFORM="offscreen",
        SDL_AUDIODRIVER="dummy",
        STAGE01_STORY_EXIT_OUT=str(out),
        STAGE01_STORY_EXIT_MODE=mode,
    )
    env.pop("DISPLAY", None)
    env.pop("WAYLAND_DISPLAY", None)
    try:
        result = subprocess.run(
            [str(MGBA), "--fastforward", "--script", str(PROBE), str(rom)],
            cwd=ROOT, env=env, capture_output=True, timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired:
        raise SystemExit(f"FAIL: stage01-story-exit probe timed out: {rom.name} {mode}")
    if result.returncode == 75:
        raise SystemExit(75)
    done = Path(str(out) + ".done")
    if not out.is_file() or not done.is_file() or done.read_text().strip() != "OK":
        raise SystemExit(f"FAIL: stage01-story-exit probe incomplete: {rom.name} {mode}")
    rows = []
    for line in out.read_text().splitlines()[1:]:
        mode_s, offset, frame, scene, green, yellow, cyan = line.split("\t")
        rows.append({
            "mode": mode_s,
            "offset": int(offset),
            "frame": int(frame),
            "scene": scene,
            "green": int(green),
            "yellow": int(yellow),
            "cyan": int(cyan),
        })
    return rows


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("rom", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--timeout", type=float, default=240.0)
    a = p.parse_args()
    out = a.output.resolve()
    if out.exists() or (ROOT / "tmp").resolve() not in out.parents:
        p.error("fresh repository tmp output required")
    rom = a.rom.read_bytes()
    errors = stage.verify_installed(rom)
    if errors:
        print("FAIL: " + "; ".join(errors))
        return 1
    parent = stage.reconstruct_parent(rom)
    out.mkdir(parents=True)
    (out / "candidate.gb").write_bytes(rom)
    (out / "parent.gb").write_bytes(parent)
    cand = {}
    ctrl = {}
    for mode in ("cold", "post"):
        cand[mode] = run(out / "candidate.gb", out / f"candidate-{mode}.tsv", mode, a.timeout)
        ctrl[mode] = run(out / "parent.gb", out / f"parent-{mode}.tsv", mode, a.timeout)
    checks = {}
    for mode in ("cold", "post"):
        checks[f"candidate_{mode}_seven_frames"] = len(cand[mode]) == 7
        checks[f"candidate_{mode}_no_green_digit"] = all(r["green"] == 0 for r in cand[mode])
        checks[f"candidate_{mode}_no_yellow_artifact"] = all(r["yellow"] == 0 for r in cand[mode])
        checks[f"candidate_{mode}_cyan_digit"] = all(r["cyan"] > 0 for r in cand[mode])
        checks[f"control_{mode}_seven_frames"] = len(ctrl[mode]) == 7
        checks[f"control_{mode}_green_digit"] = all(r["green"] > 0 for r in ctrl[mode])
    report = {
        "passed": all(checks.values()),
        "checks": checks,
        "candidate": cand,
        "control": ctrl,
        "candidate_sha256": hashlib.sha256(rom).hexdigest(),
        "parent_sha256": hashlib.sha256(parent).hexdigest(),
    }
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(("PASS" if report["passed"] else "FAIL") + " stage01-story-exit " + json.dumps(checks))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
