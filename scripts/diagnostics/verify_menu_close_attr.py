#!/usr/bin/env python3
"""Track B regression gate: no stale menu attributes on screen after the item menu closes.

Runs scripts/diagnostics/probe_menu_close_attr.lua on the candidate and on its exact
menu-close-attr parent (negative control, rebuilt with build_menu_close_attr.reconstruct_parent)
from the stage-2 repro (playtest-boss-handoff candidate-lowhealth-transition/frame-3660)
using button-only Select input to open/close the item menu (no memory writes; #37/#41).
After the common menu exit 01:7798 the
probe counts rows 0-5 / columns 0-19 of the clobbered page that differ from the scene attribute
image (WRAM3 D000) while that page is the displayed BG map.

PASS: candidate exits the menu, shows 0 stale cells in every frame of the window and its
clobbered page already equals D000 on the first frame after the exit; the parent control
exits on the same frame and shows stale cells on screen (the bug is detectable).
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
import build_menu_close_attr as stage  # noqa: E402

MGBA = ROOT / "scripts/mgba-qt-singleflight"
PROBE = ROOT / "scripts/diagnostics/probe_menu_close_attr.lua"


def run(rom: Path, state: Path, out: Path, timeout: float) -> dict[str, str]:
    env = os.environ.copy()
    env.update(QT_QPA_PLATFORM="offscreen", SDL_AUDIODRIVER="dummy",
               MCA_OUT=str(out), MCA_STATE=str(state))
    env.pop("DISPLAY", None); env.pop("WAYLAND_DISPLAY", None)
    try:
        subprocess.run([str(MGBA), "--fastforward", "--script", str(PROBE), str(rom)],
                       cwd=ROOT, env=env, capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        pass
    if not out.is_file():
        return {"status": "no-report"}
    return dict(line.split("=", 1) for line in out.read_text().splitlines() if "=" in line)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("rom", type=Path)
    p.add_argument("--state", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--timeout", type=float, default=120.0)
    a = p.parse_args()
    out = a.output.resolve()
    if out.exists() or (ROOT / "tmp").resolve() not in out.parents:
        p.error("fresh repository tmp output required")
    rom = a.rom.read_bytes()
    import build_title_exit_palettes as title_exit
    # The title-exit descendant inherits the menu repair; test that actual ROM
    # against the same menu-close control.
    import build_opening_story_ffc1 as opening_story
    menu_rom = rom
    import build_stage01_story_exit as stage01
    if hashlib.sha256(menu_rom).hexdigest() == stage01.CANDIDATE:
        menu_rom = stage01.reconstruct_parent(menu_rom)
    if hashlib.sha256(menu_rom).hexdigest() == opening_story.CANDIDATE:
        menu_rom = opening_story.reconstruct_parent(menu_rom)
    if hashlib.sha256(menu_rom).hexdigest() == title_exit.CANDIDATE:
        menu_rom = title_exit.reconstruct_parent(menu_rom)
    errors = stage.verify_installed(menu_rom)
    if errors:
        print("FAIL: " + "; ".join(errors)); return 1
    out.mkdir(parents=True)
    parent = stage.reconstruct_parent(menu_rom)
    (out / "candidate.gb").write_bytes(rom)
    (out / "parent.gb").write_bytes(parent)
    cand = run(out / "candidate.gb", a.state, out / "candidate.txt", a.timeout)
    ctrl = run(out / "parent.gb", a.state, out / "parent.txt", a.timeout)
    checks = {
        "candidate_exit_seen": cand.get("exit_seen") == "true",
        "candidate_no_visible_stale": cand.get("max_visible_stale") == "0" and cand.get("visible_stale_frames") == "0",
        "candidate_clobbered_page_repaired": cand.get("clobbered_stale_frames") == "0",
        "control_exit_same_frame": ctrl.get("exit_seen") == "true" and ctrl.get("exit_frame") == cand.get("exit_frame"),
        "control_shows_stale": int(ctrl.get("max_visible_stale", "0")) > 0,
    }
    report = dict(passed=all(checks.values()), checks=checks, candidate=cand, control=ctrl,
                  candidate_sha256=hashlib.sha256(rom).hexdigest(),
                  parent_sha256=hashlib.sha256(parent).hexdigest(),
                  state=str(a.state), state_sha256=hashlib.sha256(a.state.read_bytes()).hexdigest())
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(("PASS" if report["passed"] else "FAIL") + " menu-close-attr " + json.dumps(checks))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
