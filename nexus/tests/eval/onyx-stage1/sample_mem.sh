#!/usr/bin/env bash
# Sample container memory of one compose project every 5 s into a CSV until the stop file appears.
# Usage: sample_mem.sh <project> <out.csv> <stopfile>
P="$1"; OUT="$2"; STOP="$3"
rm -f "$STOP"
while [ ! -e "$STOP" ]; do
  ts=$(date +%s)
  docker stats --no-stream --format '{{.Name}},{{.MemUsage}}' | grep "^$P-" | sed "s/^/$ts,/" >> "$OUT"
  sleep 5
done
