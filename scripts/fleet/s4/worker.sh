#!/usr/bin/env bash
# S4 run worker: claims and executes queued runs until queue empty or breaker.
set -u
cd /home/hj/projects/rka-fleet-s4
PY=/home/hj/projects/repair-knowledge-assistant/.venv/bin/python
WORKER="${S4_WORKER_NAME:-w0}"
while true; do
  out=$("$PY" scripts/fleet/s4/s4_harness.py run 2>&1 | tail -1)
  echo "$(date +%m-%dT%H:%M:%S) [$WORKER] ${out:0:400}"
  if printf '%s' "$out" | grep -q "no runnable runs\|global breaker"; then
    echo "[$WORKER] exiting: $out"
    break
  fi
done
