#!/usr/bin/env python3
"""Build the combined playtest candidate (12686128) as a release source profile.

Wraps scripts/build_stream_regression_candidate.py with the full stream chain
(presentation, arena alias, completion-safe, secret sound alias, return fade
trial16) in release-lock mode: the #34 select buffer is deferred (the old #14
doorway helper stays out; #14 is fixed by the final cycle-identical
sara-overhang-priority stage) and every remaining stage is re-pinned with a
byte-identical change set (docs/audit/release-lock-20261001-repin.md). The
result is bound to the suite source fingerprint. The chain starts from the
original-source restart build; no retained candidate ROM is an input. #35
(title local guard) remains in the chain with its accepted footer timing. A final
title-glyph-window stage confines the v3.01 footer glyph GDMA to mode 0/1.
Construction evidence only: not hardware approval and not audience approval.

Version2 additionally relocates native stage headers, clears score-card OAM
and attributes, separates enemy bullets, and rearms boss scene setup. These
changes remain subject to the full runtime matrix; construction is not approval.

Version3 adds later-dungeon low-health scene dispatch, bounded Timer service,
camera fast-path admission, and the returned-title blocked-read retry.

Version4 (#54) appends native-stage-records: the bank-1 stage-record table and
its native loader are restored to the exact cartridge bytes, the bank-63 mirror
is retired, and the two helpers that collided with records 7/8 move to fixed
bank-0 fill with cycle-identical entry jumps.

Version5 appends soft-reset-cold-init: the post-ending soft reset (01:5556)
clears DF00-DFEF through a fixed-bank stub so the DX cold-boot init reruns
(opening-story freeze after the ending). Never executed on power-on/attract.

Version6 appends transition-palette-blanking (#55, #83): the stage fade-in
installs the stage deck before the screen appears, and the secret entry blacks
out CGB palette RAM until the STAGE ?? card flips in one VBlank. Gameplay-only
sites; attract never executes them.

Version7 appends menu-open-map-hold (#81): the Select window-enable hook
clears FFC4 so a pending packed-map commit cannot swap LCDC.3/.6 while the
menu is up. Gameplay-only; the attract-shared VBlank ISR is unchanged.

Version8 appends death-fade-white (#74): the gameplay death / Game Over
title-return fade-outs (01:4A5C, 01:4AC8, 01:745A) far-call the existing
00F0 trampoline so that when BGP hits 00, all 16 CGB palettes are written
white in vblank. 00:0F33 and the attract-shared ISR are unchanged.

Version10 appends stage1-bronze-spike: the Stage-1 rotating-spike body,
connectors and caps move from BG5 (shared with power pickups) onto the
Stage-1-only BG7 weathered-bronze row already used by the teeth. Data-only.

Version11 appends arena-select-latch (#34): the boss-arena-only VBlank
branch 0D:711A rendezvous-calls bank 25h to latch Select rising edges, and
the dead stock bytes at 00:0A63 deliver a latched edge that fell between
two gameplay polls. Neither site executes in attract, so attract timing is
unchanged; the old select buffer stays out and #34 is no longer deferred.

Version9 appends menu-frame-reinstall (#73): a gameplay-only 00F0-style
trampoline at 00:1F60 maps bank $14, memcpy's the stock 00:212E chrome into
C4E0, then runs the original 1F60 body. Attract never calls 1F60; 00F0,
00:0F33 and the attract-shared ISR are unchanged.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/diagnostics"), str(ROOT / "scripts")]

import build_restart_candidate as restart
import build_stream_regression_candidate as stream
from suite_contract import source_snapshot


DEFAULT_PALETTE = ROOT / "palettes/penta_palettes_v097.yaml"
LEGACY_PALETTE = ROOT / "palettes/penta_palettes_restart_parent.yaml"
FLAGS = {
    "presentation": True,
    "arena_alias": True,
    "arena_completion_safe": True,
    "secret_sound_alias": True,
    "return_fade": True,
    "experimental_late_return_fade": False,
    "release_lock": True,
    "clean_stage_headers": True,
    "score_card_cleanup": True,
    "separate_enemy_projectiles": True,
    "boss_prelude_rearm": True,
    "later_lowhealth_timer": True,
    "later_lowhealth_camera": True,
    "title_glyph_retry_window": True,
    "native_stage_records": True,
    "soft_reset_cold_init": True,
    "transition_palette_blanking": True,
    "menu_open_map_hold": True,
    "death_fade_white": True,
    "menu_frame_reinstall": True,
    "stage1_bronze_spike": True,
    "arena_select_latch": True,
    "cave_bonus_attribute_lut": True,
    "menu_font_map_guard": True,
    "boss_card_blanking": True,
    "vblank_demo_gate": True,
    "menu_close_attr": True,
    "title_exit_palettes": True,
    "opening_story_ffc1": True,
    "stage01_story_exit": True,
}
CONTRACT = {
    "schema": "penta-stream-release-lock-original-source-build-v11",
    "status": "source-build-pass",
    "source_parent_profile": restart.CONTRACT["schema"],
    "source_parent_sha256": restart.CONTRACT["candidate_sha256"],
    "chain_flags": FLAGS,
    "construction_order": [
        "sara-atomic", "secret-stock-graphics", "secret-palette-source",
        "gameover-accent", "native-projectile-templates",
        "continue-input-after-visuals", "presentation-composition",
        "palette-window", "handheld-palette",
        "title-local-guard", "ted-menu-reinstall", "five-point-star",
        "arena-sound-alias", "arena-graphics-owner", "arena-alias-fastpath",
        "arena-completion-safe", "secret-sound-alias-fast",
        "secret-alias-chunks", "return-initial-map", "return-cgb-fade",
        "return-card-deadline", "return-card-compact", "title-glyph-window",
        "continue-miniboss-reload", "sara-overhang-priority",
        "clean-stage-headers", "score-oam-publish", "score-attribute-clear",
        "enemy-projectile-palette", "boss-prelude-rearm",
        "later-lowhealth-dispatch", "later-lowhealth-timer-yield",
        "stage7-lowhealth-fastpath", "stage7-lowhealth-camera",
        "title-glyph-retry-window", "native-stage-records",
        "soft-reset-cold-init", "transition-palette-blanking",
        "menu-open-map-hold", "death-fade-white", "menu-frame-reinstall",
        "stage1-bronze-spike", "arena-select-latch",
        "cave-bonus-attribute-lut", "menu-font-map-guard", "boss-card-blanking",
        "vblank-demo-gate", "menu-close-attr", "title-exit-palettes",
        "opening-story-ffc1",
        "stage01-story-exit",
    ],
    "historical_evidence_consumed": False,
    "retained_candidate_roms_read": False,
    "fresh_live_qualification": False,
    "audience_approval_recorded": False,
    "release_qualification": False,
    "deferred_issues": [],
    "candidate_sha256": (
        "c2bc4f89caa7ad50caeafd018e31dcebc89a049095a4fe1c774b6be949aff8f7"
    ),
}
RECEIPT_KEYS = set(CONTRACT) | {
    "source_fingerprint", "source_files", "stream_receipt", "stages",
}
STREAM_BINDING_KEYS = {"receipt", "receipt_sha256"}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _check_output(output: Path) -> None:
    if output == ROOT / "tmp" or not output.is_relative_to(ROOT / "tmp"):
        raise ValueError("use a repository-local tmp output directory")


def build(output: Path, palette: Path = DEFAULT_PALETTE) -> dict:
    output, palette = output.resolve(), palette.resolve()
    _check_output(output)
    if output.exists():
        raise ValueError("use a fresh repository-local tmp output directory")
    if palette != DEFAULT_PALETTE.resolve():
        raise ValueError("stream source profile is bound to the release palette yaml")
    snapshot = source_snapshot()
    output.mkdir(parents=True)
    stream_output = output / "stream-source"
    nested = stream.build(stream_output, **FLAGS)
    candidate = (stream_output / "candidate.gb").read_bytes()
    if digest(candidate) != CONTRACT["candidate_sha256"]:
        raise ValueError("original-source stream chain did not reproduce the exact release-lock candidate")
    if [stage["name"] for stage in nested["stages"]] != CONTRACT["construction_order"]:
        raise ValueError("stream construction order differs from contract")
    if snapshot != source_snapshot():
        raise ValueError("source identity changed during stream construction")
    stream_path = stream_output / "build-receipt.json"
    receipt = {
        **CONTRACT,
        "source_fingerprint": snapshot[0],
        "source_files": snapshot[1],
        "stream_receipt": {
            "receipt": str(stream_path.resolve()),
            "receipt_sha256": digest(stream_path.read_bytes()),
        },
        "stages": nested["stages"],
    }
    (output / "candidate.gb").write_bytes(candidate)
    (output / "build-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    return receipt


def verify_receipt(path: Path, expected_rom: bytes, palette: Path = DEFAULT_PALETTE) -> dict:
    """Authenticate the construction without re-running the 36 s chain.

    Verifies the nested original-source restart proof (which reconstructs its
    own overlays), the exact stage hash linkage from c693eafb to ffc29f4e, the
    current bytes of every builder and every transitively loaded project
    Python source, and the suite source fingerprint.
    """
    path, palette = path.resolve(), palette.resolve()
    if palette != DEFAULT_PALETTE.resolve():
        raise ValueError("stream source profile is bound to the release palette yaml")
    receipt = json.loads(path.read_text())
    if not isinstance(receipt, dict) or set(receipt) != RECEIPT_KEYS:
        raise ValueError("stream source receipt field inventory differs")
    for name, expected in CONTRACT.items():
        actual = receipt.get(name)
        if actual != expected or type(actual) is not type(expected):
            raise ValueError(f"stream source receipt {name} differs")
    if digest(expected_rom) != CONTRACT["candidate_sha256"]:
        raise ValueError("verification requires the exact pinned release-lock ROM")
    output = path.parent
    _check_output(output)
    if (output / "candidate.gb").read_bytes() != expected_rom:
        raise ValueError("stream source candidate bytes differ")
    snapshot = source_snapshot()
    if snapshot != (receipt["source_fingerprint"], receipt["source_files"]):
        raise ValueError("stream source receipt source snapshot is stale")

    binding = receipt["stream_receipt"]
    if not isinstance(binding, dict) or set(binding) != STREAM_BINDING_KEYS:
        raise ValueError("stream receipt binding field inventory differs")
    stream_path = output / "stream-source/build-receipt.json"
    if binding["receipt"] != str(stream_path.resolve()):
        raise ValueError("stream receipt path differs")
    if digest(stream_path.read_bytes()) != binding["receipt_sha256"]:
        raise ValueError("stream receipt hash differs")
    nested = json.loads(stream_path.read_text())
    if nested.get("schema") != "penta-stream-regressions-source-v1":
        raise ValueError("stream receipt schema differs")
    if nested.get("candidate_sha256") != CONTRACT["candidate_sha256"]:
        raise ValueError("stream receipt candidate differs")
    if (stream_path.parent / "candidate.gb").read_bytes() != expected_rom:
        raise ValueError("stream receipt candidate bytes differ")
    if nested.get("retained_candidate_inputs") is not False:
        raise ValueError("stream receipt consumed retained candidates")
    for key, value in FLAGS.items():
        if key in {"clean_stage_headers", "score_card_cleanup",
                   "separate_enemy_projectiles", "boss_prelude_rearm",
                   "later_lowhealth_timer", "later_lowhealth_camera",
                   "title_glyph_retry_window"}:
            name = "experimental_" + key
        elif key == "release_lock":
            name = "release_lock_chain"
        elif key in ("native_stage_records", "soft_reset_cold_init", "transition_palette_blanking",
                    "menu_open_map_hold", "death_fade_white", "menu_frame_reinstall",
                    "stage1_bronze_spike", "arena_select_latch",
                    "cave_bonus_attribute_lut", "menu_font_map_guard", "boss_card_blanking",
                    "vblank_demo_gate", "menu_close_attr", "title_exit_palettes", "opening_story_ffc1", "stage01_story_exit"):
            name = key
        else:
            name = key if key.startswith("experimental_") else "experimental_" + key
            name += "_chain"
        if nested.get(name) is not value:
            raise ValueError(f"stream receipt {name} differs")
    if nested.get("entrypoint_sha256") != digest(Path(stream.__file__).read_bytes()):
        raise ValueError("stream entrypoint bytes changed since construction")
    if nested.get("palette_sha256") != digest(DEFAULT_PALETTE.read_bytes()):
        raise ValueError("stream palette source bytes differ")
    if nested.get("derived_parent_palette_sha256") != digest(LEGACY_PALETTE.read_bytes()):
        raise ValueError("stream derived parent palette bytes differ")
    for relative, value in nested.get("loaded_project_python_sources", {}).items():
        if relative.startswith(".venv/"):
            continue
        if digest((ROOT / relative).read_bytes()) != value:
            raise ValueError(f"stream construction source changed: {relative}")
    stages = nested.get("stages")
    if stages != receipt["stages"]:
        raise ValueError("stream stage evidence differs from wrapper receipt")
    if [stage["name"] for stage in stages] != CONTRACT["construction_order"]:
        raise ValueError("stream stage order differs from contract")
    current = CONTRACT["source_parent_sha256"]
    for stage in stages:
        if stage["parent_sha256"] != current:
            raise ValueError(f"stream stage {stage['name']} parent linkage differs")
        # Presentation sub-stages record no builder; their modules are covered
        # by the loaded_project_python_sources check above.
        if "builder" in stage and digest(Path(stage["builder"]).read_bytes()) != stage["builder_sha256"]:
            raise ValueError(f"stream stage {stage['name']} builder bytes changed")
        current = stage["candidate_sha256"]
    if current != CONTRACT["candidate_sha256"]:
        raise ValueError("stream stage linkage does not end at the release-lock candidate")

    restart_path = stream_path.parent / "restart-source/build-receipt.json"
    if digest(restart_path.read_bytes()) != nested.get("restart_receipt_sha256"):
        raise ValueError("nested restart receipt hash differs")
    restart_rom = (restart_path.parent / "candidate.gb").read_bytes()
    restart.verify_receipt(restart_path, restart_rom, LEGACY_PALETTE)
    if snapshot != source_snapshot():
        raise ValueError("source identity changed during stream verification")
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--palette-yaml", type=Path, default=DEFAULT_PALETTE)
    args = parser.parse_args()
    receipt = build(args.out_dir, args.palette_yaml)
    output = args.out_dir.resolve()
    verify_receipt(output / "build-receipt.json", (output / "candidate.gb").read_bytes(),
                   args.palette_yaml)
    print(json.dumps({
        "candidate_sha256": receipt["candidate_sha256"],
        "source_parent_profile": receipt["source_parent_profile"],
        "construction_order": receipt["construction_order"],
        "historical_evidence_consumed": False,
        "status": receipt["status"],
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
