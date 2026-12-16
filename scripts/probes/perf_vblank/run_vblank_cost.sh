#!/bin/bash
# Issue #52: run probe_vblank_cost.lua headlessly on one ROM (single emulator, waits for a free slot).
# usage: run_vblank_cost.sh ROM OUT.tsv FRAMES MODE
set -u
cd "$(dirname "$0")/../../.."
rm -f "$2" "$2.done"
unset DISPLAY WAYLAND_DISPLAY
# Wait for 30 s of continuous quiet: no other emulator or deterministic suite on the host.
quiet=0
while [ $quiet -lt 6 ]; do
  if pgrep -f 'mgba|run_deterministic_suite|launch-suite' >/dev/null; then quiet=0; else quiet=$((quiet+1)); fi
  sleep 5
done
QT_QPA_PLATFORM=offscreen SDL_AUDIODRIVER=dummy VB_OUT="$2" VB_FRAMES="$3" VB_INPUT="$4" \
 LD_LIBRARY_PATH="/home/struktured/projects/penta-dragon-dx/tmp/mgba-cgb-latches-r454/build" \
 scripts/mgba-qt-singleflight --fastforward --script scripts/probes/perf_vblank/probe_vblank_cost.lua "$1" >"$2.log" 2>&1 &
pid=$!
for i in $(seq 1 2400); do [ -f "$2.done" ] && break; kill -0 $pid 2>/dev/null || break; sleep 0.5; done
kill $pid 2>/dev/null; wait $pid 2>/dev/null
[ -f "$2.done" ] && echo "ok $2 $(wc -l < "$2")" || { echo "FAILED $2"; tail -5 "$2.log"; }
