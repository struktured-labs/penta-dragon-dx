"""Offline controls for the cold-boot Stage-1 palette gate (no emulator)."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/diagnostics")]

import verify_cold_boot_stage1_palettes as gate

BRONZE, SARA = gate.expected()
WHITE = "7FFF 7FFF 7FFF 7FFF"


def trace(rows):
    head = "frame\td880\tffc1\tlcdc\tbg7\tobj1\tobj2\n"
    body = "".join(f"{f}\t{d}\t01\t8B\t{bg}\t{WHITE}\t{ob}\n" for f, d, bg, ob in rows)
    path = Path(tempfile.mkstemp(suffix=".tsv")[1])
    path.write_text(head + body)
    return path


class ColdBootPaletteGateTests(unittest.TestCase):
    def test_expected_values_come_from_yaml(self):
        self.assertEqual(BRONZE, "7FFF 7E94 19B2 3D4A")
        self.assertEqual(SARA, "0000 2EBE 511F 0842")

    def test_good_trace_passes_with_blank_fade_in_frames(self):
        rows = [(1, "02", WHITE, WHITE)] * 1 + [(i, "02", WHITE, WHITE) for i in range(2, 7)]
        rows += [(i, "02", BRONZE, SARA) for i in range(7, 40)]
        rows += [(i, "00", WHITE, WHITE) for i in range(40, 43)]  # room swap, not gameplay
        rows += [(i, "02", BRONZE, SARA) for i in range(43, 80)]
        self.assertEqual(gate.analyze(trace(rows), BRONZE, SARA, 12), [])

    def test_slow_install_fails(self):
        rows = [(i, "02", WHITE, WHITE) for i in range(1, 30)]
        rows += [(i, "02", BRONZE, SARA) for i in range(30, 60)]
        self.assertTrue(any("took" in f for f in gate.analyze(trace(rows), BRONZE, SARA, 12)))

    def test_regression_after_install_fails(self):
        rows = [(i, "02", BRONZE, SARA) for i in range(1, 20)]
        rows += [(20, "02", "7FFF 5294 2108 0000", SARA)]
        self.assertTrue(any("lost" in f for f in gate.analyze(trace(rows), BRONZE, SARA, 12)))

    def test_wrong_rom_never_matches(self):
        rows = [(i, "02", "7FFF 7E94 03FF 3D4A", SARA) for i in range(1, 50)]
        self.assertTrue(any("never matched" in f for f in gate.analyze(trace(rows), BRONZE, SARA, 12)))


if __name__ == "__main__":
    unittest.main()
