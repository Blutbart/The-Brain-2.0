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

if pgrep -x TheBrain >/dev/null 2>&1; then
  echo "The Brain läuft schon, Prüfung des Beendens wird übersprungen."
else
  echo "App beenden wie ⌘Q: Rückgabewert 0, Kern weg"
  BIN="$APP/Contents/MacOS/TheBrain"
  defaults delete io.github.blutbart.thebrain lastDeliberateQuit >/dev/null 2>&1 || true
  core_running() { pgrep -f "$APP/Contents/Resources/python/bin/python3 -I -B -m thebrain serve" >/dev/null 2>&1; }
  wait_core() {
    i=0
    while ! core_running && [ $i -lt 150 ]; do sleep 0.1; i=$((i + 1)); done
    core_running
  }
  "$BIN" > "$WORK/app.txt" 2>&1 &
  APID=$!
  wait_core || { echo "Kern startet aus der App nicht." >&2; kill -9 "$APID" 2>/dev/null; exit 1; }
  # SIGTERM läuft in der App über denselben Weg wie ⌘Q (NSApp.terminate)
  kill -TERM "$APID"
  ( sleep 20; kill -9 "$APID" 2>/dev/null ) &
  WATCH=$!
  set +e
  wait "$APID"
  RC=$?
  set -e
  kill "$WATCH" 2>/dev/null || true
  if [ "$RC" != 0 ]; then echo "App endet mit $RC statt 0 (launchd würde ein Anmeldeobjekt neu starten)." >&2; exit 1; fi
  sleep 1
  if core_running; then echo "Kern läuft nach dem Beenden weiter." >&2; exit 1; fi
  echo "App mit 0 beendet, Kern weg."

  echo "Neustart ohne Öffnen-Ereignis kurz nach ⌘Q bleibt aus"
  "$BIN" > "$WORK/app2.txt" 2>&1 &
  APID=$!
  ( sleep 20; kill -9 "$APID" 2>/dev/null ) &
  WATCH=$!
  set +e
  wait "$APID"
  RC=$?
  set -e
  kill "$WATCH" 2>/dev/null || true
  if [ "$RC" != 0 ]; then echo "App blieb nach ⌘Q-Schutz nicht aus (Rückgabewert $RC)." >&2; exit 1; fi
  if core_running; then echo "Kern wurde trotz Schutz gestartet." >&2; pkill -f "$APP/Contents/MacOS/TheBrain"; exit 1; fi
  echo "Ungewollter Neustart beendet sich still."

  echo "Öffnen durch den Menschen kurz nach ⌘Q klappt"
  open "$APP"
  wait_core || { echo "App startet nach ⌘Q über „open“ nicht." >&2; exit 1; }
  APID=$(pgrep -f "$BIN" | head -n 1)
  kill -TERM "$APID"
  i=0
  while kill -0 "$APID" 2>/dev/null && [ $i -lt 150 ]; do sleep 0.1; i=$((i + 1)); done
  if kill -0 "$APID" 2>/dev/null; then echo "App lässt sich nicht beenden." >&2; kill -9 "$APID"; exit 1; fi
  defaults delete io.github.blutbart.thebrain lastDeliberateQuit >/dev/null 2>&1 || true
  echo "Öffnen über Finder/Dock bleibt möglich."
fi

echo "Tests mit eingebautem Python"
cd "$REPO"
"$PY" -I -B -m unittest discover -s tests -t .
