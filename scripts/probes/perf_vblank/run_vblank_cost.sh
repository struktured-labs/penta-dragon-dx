#!/bin/bash
# Issue #52: run probe_vblank_cost.lua headlessly on one ROM (single emulator, waits for a free slot).
# usage: run_vblank_cost.sh ROM OUT.tsv FRAMES MODE
set -u
cd "$(dirname "$0")/../../.."
rm -f "$2" "$2.done"
unset DISPLAY WAYLAND_DISPLAY
# Busy only if a real emulator process (matched by process name) or a python deterministic suite runs.
# Matching full command text (pgrep -f mgba) also caught shells that merely mention MGBA_BIN.
slot_busy() {
  pgrep -x 'mgba-qt|mgba-headless|mgba' >/dev/null && return 0
  for p in $(pgrep -x 'python3|python'); do
    tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null | grep -q 'run_deterministic_suite\|launch-suite' && return 0
  done
  return 1
}
# Wait for 30 s of continuous quiet: no other emulator or deterministic suite on the host.
quiet=0
while [ $quiet -lt 6 ]; do
  if slot_busy; then quiet=0; else quiet=$((quiet+1)); fi
  sleep 5
done
QT_QPA_PLATFORM=offscreen SDL_AUDIODRIVER=dummy VB_OUT="$2" VB_FRAMES="$3" VB_INPUT="$4" \
 LD_LIBRARY_PATH="/home/struktured/projects/penta-dragon-dx/tmp/mgba-cgb-latches-r454/build" \
 scripts/mgba-qt-singleflight --fastforward --script scripts/probes/perf_vblank/probe_vblank_cost.lua "$1" >"$2.log" 2>&1 &
pid=$!
for i in $(seq 1 2400); do [ -f "$2.done" ] && break; kill -0 $pid 2>/dev/null || break; sleep 0.5; done
kill $pid 2>/dev/null; wait $pid 2>/dev/null; rc=$?
if [ ! -f "$2.done" ] && [ "$rc" = 75 ]; then echo "slot busy (75), retrying" >&2; sleep 60; exec bash "$0" "$@"; fi
kill $pid 2>/dev/null
[ -f "$2.done" ] && echo "ok $2 $(wc -l < "$2")" || { echo "FAILED $2 rc=$rc"; tail -5 "$2.log"; }
