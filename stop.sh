#!/usr/bin/env bash
# Stops only the processes started by start.sh (whole process groups). Uploads, database and Ollama models are untouched.
cd "$(dirname "$0")"
for n in backend frontend; do
  f=data/$n.pid; [ -f $f ] || continue
  pid=$(cat $f); kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null
  for i in 1 2 3 4 5 6 7 8 9 10; do kill -0 "$pid" 2>/dev/null || break; sleep 0.5; done
  if kill -0 "$pid" 2>/dev/null; then echo "$n did not stop; leaving pid file ($pid)"; else rm -f $f; echo "stopped $n"; fi
done
