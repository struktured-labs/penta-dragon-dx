"""Offline controls for the release-lock stream source suite profile (no emulator)."""
from __future__ import annotations

from contextlib import redirect_stderr
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/diagnostics"), str(ROOT / "scripts")]

import build_stream_source_candidate as builder
import run_deterministic_suite as runner
import stream_source_profile as profile
import suite_contract


class StreamSourceProfileTests(unittest.TestCase):
    def test_cli_rejects_ambiguous_legacy_resume_and_nonfresh_outputs(self):
        cases = (["--resume"], ["--expanded-ted"], ["--menu-icon-colors"],
                 ["--restart-source"], ["--r536-source"], ["--r534-source"],
                 ["--output", str(ROOT)], ["--output", str(ROOT / "tmp")])
        for options in cases:
            with self.subTest(options=options), \
                 patch.object(sys, "argv", ["suite", "--stream-source", *options]), \
                 patch.object(runner.subprocess, "run", side_effect=AssertionError("process check")), \
                 redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    runner.main()
                self.assertEqual(error.exception.code, 2)

    def test_profile_and_contract_pins(self):
        self.assertEqual(profile.PROFILE["name"], "stream-release-lock-original-source-v11")
        self.assertTrue(profile.PROFILE["expanded_ted"])
        self.assertEqual(builder.CONTRACT["candidate_sha256"],
                         "71cdb29358077d4f277f1d047ed81631b2ea4c6c63d968c13d6868f72ddd0917")
        self.assertEqual(builder.CONTRACT['construction_order'][-25:], [
            'clean-stage-headers', 'score-oam-publish', 'score-attribute-clear',
            'enemy-projectile-palette', 'boss-prelude-rearm',
            'later-lowhealth-dispatch', 'later-lowhealth-timer-yield',
            'stage7-lowhealth-fastpath', 'stage7-lowhealth-camera',
            'title-glyph-retry-window', 'native-stage-records',
            'soft-reset-cold-init', 'transition-palette-blanking',
            'menu-open-map-hold', 'death-fade-white', 'menu-frame-reinstall',
            'stage1-bronze-spike', 'arena-select-latch', 'cave-bonus-attribute-lut',
            'menu-font-map-guard', 'boss-card-blanking', 'vblank-demo-gate',
            'menu-close-attr', 'title-exit-palettes', 'opening-story-ffc1'])
        for flag in ('clean_stage_headers', 'score_card_cleanup',
                     'separate_enemy_projectiles', 'boss_prelude_rearm',
                     'later_lowhealth_timer', 'later_lowhealth_camera',
                     'title_glyph_retry_window', 'native_stage_records',
                     'soft_reset_cold_init', 'transition_palette_blanking',
                     'menu_open_map_hold', 'death_fade_white',
                     'menu_frame_reinstall', 'stage1_bronze_spike',
                     'arena_select_latch', 'cave_bonus_attribute_lut',
                     'menu_font_map_guard', 'boss_card_blanking', 'vblank_demo_gate',
                     'menu_close_attr', 'title_exit_palettes', 'opening_story_ffc1', 'stage01_story_exit'):
            self.assertIs(builder.FLAGS[flag], True)
        self.assertTrue(builder.CONTRACT["chain_flags"]["release_lock"])
        self.assertEqual(builder.CONTRACT["deferred_issues"], [])
        self.assertNotIn("select-buffer", builder.CONTRACT["construction_order"])
        self.assertEqual(builder.CONTRACT["source_parent_sha256"][:8], "c693eafb")
        self.assertFalse(builder.CONTRACT["chain_flags"]["experimental_late_return_fade"])
        self.assertFalse(builder.CONTRACT["release_qualification"])

    def test_construction_sources_are_fingerprinted(self):
        inputs = {path.relative_to(ROOT).as_posix() for path in suite_contract.source_paths()}
        for relative in ("scripts/build_stream_regression_candidate.py",
                         "scripts/build_restart_candidate.py",
                         "scripts/diagnostics/build_stream_source_candidate.py",
                         "scripts/stage_card_palette_handoff.py",
                         "scripts/arena_semantic_key.py",
                         "scripts/stage1_hazard_semantic_row.py"):
            self.assertIn(relative, inputs)

    def test_binding_rejects_field_inventory_and_tamper(self):
        with self.assertRaises(ValueError):
            profile.verify_binding({"receipt": "x"}, b"", builder.DEFAULT_PALETTE)
        with self.assertRaises(ValueError):
            profile.verify_binding({"receipt": "", "receipt_sha256": "a", "source_fingerprint": "b"},
                                   b"", builder.DEFAULT_PALETTE)

    def test_verify_rejects_wrong_rom_and_palette(self):
        receipt = ROOT / "tmp/nonexistent-stream/build-receipt.json"
        with self.assertRaises(ValueError):
            builder.verify_receipt(receipt, b"", ROOT / "palettes/penta_palettes_restart_parent.yaml")
        with self.assertRaises(ValueError):
            builder.build(ROOT / "tmp", builder.DEFAULT_PALETTE)


if __name__ == "__main__":
    unittest.main()
