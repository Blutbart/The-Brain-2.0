#!/bin/sh
# Rauchtest für die gebaute App (läuft im Mac-Job der CI und lokal).
# Aufruf: sh mac/smoke.sh
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/.." && pwd)
APP="$HOME/Library/Caches/thebrain-build/The Brain 2.0.app"
PY="$APP/Contents/Resources/python/bin/python3"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

echo "Signatur"
codesign --verify --deep --strict "$APP"

echo "Kern startet mit eingebautem Python"
THEBRAIN_HOME="$WORK/home" THEBRAIN_TOKEN=rauchtest "$PY" -I -B -m thebrain serve --port 0 > "$WORK/out.txt" 2> "$WORK/err.txt" &
PID=$!
i=0
while [ $i -lt 150 ]; do
  if grep -q "^THEBRAIN_READY port=[0-9][0-9]*$" "$WORK/out.txt" 2>/dev/null; then break; fi
  sleep 0.1
  i=$((i + 1))
done
if ! grep -q "^THEBRAIN_READY port=" "$WORK/out.txt"; then
  echo "Keine Bereitmeldung." >&2
  cat "$WORK/err.txt" >&2
  kill "$PID" 2>/dev/null || true
  exit 1
fi
head -n 1 "$WORK/out.txt"
kill -TERM "$PID"
wait "$PID"
echo "Kern sauber beendet."

echo "Kern beendet sich ohne App"
# THEBRAIN_PARENT_PID=999999 ist nicht der echte Elternprozess: wie nach hartem Beenden der App
THEBRAIN_HOME="$WORK/home" THEBRAIN_TOKEN=rauchtest THEBRAIN_PARENT_PID=999999 "$PY" -I -B -m thebrain serve --port 0 > "$WORK/out2.txt" 2>> "$WORK/err.txt" &
PID=$!
i=0
while kill -0 "$PID" 2>/dev/null && [ $i -lt 150 ]; do
  sleep 0.1
  i=$((i + 1))
done
if kill -0 "$PID" 2>/dev/null; then
  echo "Kern läuft ohne App weiter." >&2
  kill "$PID" 2>/dev/null || true
  exit 1
fi
echo "Kern hat sich selbst beendet."

echo "Tests mit eingebautem Python"
cd "$REPO"
"$PY" -I -B -m unittest discover -s tests -t .
