#!/usr/bin/env bash
# Private window test: hidden Xvfb screen, own D-Bus session, own folders,
# stand-in microphone and speech. Never touches the real desktop or sound.
# Usage: tests/window_check.sh PATH_TO_voice-notes SAMPLE.wav
# With REAL_MODELS=folder the real speech model is used (read-only);
# without it, a stand-in recognizer "hears" the words "Buy milk."
set -u
APP=$1; SAMPLE=$2
HERE=$(cd "$(dirname "$0")" && pwd)
T=$(mktemp -d /tmp/vnw.XXXX)
mkdir -p "$T/run" "$T/home" && chmod 700 "$T/run"
export XDG_RUNTIME_DIR=$T/run
export HOME=$T/home
export XDG_CONFIG_HOME=$T/home/.config
export XDG_DATA_HOME=$T/home/.local/share
export VOICE_NOTES_DIR=$T/notes
export VN_SAMPLE=$SAMPLE VN_SPEECH_LOG=$T/speech.log NO_AT_BRIDGE=1
export PATH="$HERE/stubs:$PATH"
unset WAYLAND_DISPLAY DBUS_SESSION_BUS_ADDRESS DISPLAY
case "$XDG_RUNTIME_DIR$HOME$XDG_DATA_HOME$VOICE_NOTES_DIR" in
  *"/home/carol"*) echo "test folders are not private"; exit 1;;
esac
[ "$(command -v spd-say)" = "$HERE/stubs/spd-say" ] || { echo "stub spd-say not first"; exit 1; }
[ "$(command -v pw-record)" = "$HERE/stubs/pw-record" ] || { echo "stub pw-record not first"; exit 1; }
[ "$(command -v pw-play)" = "$HERE/stubs/pw-play" ] || { echo "stub pw-play not first"; exit 1; }
mkdir -p "$XDG_DATA_HOME/voice-notes"
if [ -n "${REAL_MODELS:-}" ]; then
  ln -s "$REAL_MODELS" "$XDG_DATA_HOME/voice-notes/models"
else
  export VOICE_NOTES_WHISPER=$HERE/stubs/whisper-cli
  mkdir -p "$XDG_DATA_HOME/voice-notes/models"
  truncate -s 20M "$XDG_DATA_HOME/voice-notes/models/ggml-base.en.bin"
fi
Xvfb :87 -screen 0 1280x800x24 -nolisten tcp >/dev/null 2>&1 & XPID=$!
export DISPLAY=:87
sleep 1
fail=0
dbus-run-session -- bash -c '
  focus() { local w; w=$(xdotool search --name "$1" | head -1); [ -n "$w" ] && xdotool windowfocus --sync $w; }
  "$0" & APID=$!
  sleep 3
  W=$(xdotool search --name "^Voice Notes$" | head -1)
  [ -n "$W" ] || { echo "window did not open"; kill $APID; exit 1; }
  xdotool windowfocus --sync $W
  xdotool type --delay 20 "Shopping list"; xdotool key Return
  xdotool key ctrl+d; sleep 2; xdotool key ctrl+d; sleep 6
  # New note: asked to save or delete the changed note. Enter saves.
  xdotool key ctrl+n; sleep 1; focus "^Save or delete\?$"; xdotool key Return; sleep 1
  focus "^Voice Notes$"
  xdotool type --delay 20 "Second idea"; sleep 2
  xdotool key ctrl+s; sleep 1
  xdotool key ctrl+Page_Down; sleep 1
  xdotool key ctrl+Page_Up; sleep 1
  xdotool key ctrl+r; sleep 2
  xdotool key ctrl+shift+l; sleep 2
  focus "^Note Library$"
  xdotool key Down; sleep 1
  xdotool key Return; sleep 2
  focus "^Voice Notes$"
  # A note thrown away with Delete in the question.
  xdotool key ctrl+n; sleep 1
  xdotool type --delay 20 "Throw away"; sleep 2
  xdotool key ctrl+n; sleep 1; focus "^Save or delete\?$"; xdotool key alt+d; sleep 1
  focus "^Voice Notes$"
  # The Saved Notes Log.
  xdotool key ctrl+shift+v; sleep 2
  focus "^Saved Notes Log$"; xdotool key Escape; sleep 1
  focus "^Voice Notes$"
  # Delete in the Note Library.
  xdotool key ctrl+shift+l; sleep 2
  focus "^Note Library$"; xdotool key Delete; sleep 1; xdotool key Escape; sleep 1
  focus "^Voice Notes$"
  # Closing with a changed note: Enter saves, then the window closes.
  xdotool type --delay 20 "Last words"; sleep 2
  xdotool key ctrl+q; sleep 1; focus "^Save or delete\?$"; xdotool key Return; sleep 2
  if kill -0 $APID 2>/dev/null; then echo "window did not close"; kill $APID; exit 1; fi
  wait $APID 2>/dev/null; exit 0
' "$APP" || fail=1
kill $XPID; wait $XPID 2>/dev/null
echo "--- notes"; for f in "$T"/notes/*.txt; do echo "[$f]"; cat "$f"; echo; done
ls -R "$T"/notes
echo "--- speech log"; cat "$T/speech.log" 2>/dev/null
LOG=$XDG_DATA_HOME/voice-notes/saved-notes-log.jsonl
echo "--- saved notes log"; cat "$LOG" 2>/dev/null
check() { if eval "$2"; then echo "ok: $1"; else echo "FAILED: $1"; fail=1; fi; }
check "dictation added words" 'grep -q "Shopping list" "$T"/notes/*.txt "$T"/notes/Deleted/*.txt && grep -qi "milk" "$T"/notes/*.txt "$T"/notes/Deleted/*.txt'
check "recording kept" 'ls "$T"/notes/*.wav "$T"/notes/Deleted/*.wav 2>/dev/null | grep -q .'
check "save announced" 'grep -q "Saved" "$T/speech.log"'
check "next note" 'grep -q "Note 2 of 2" "$T/speech.log"'
check "previous note" 'grep -q "Note 1 of 2" "$T/speech.log"'
check "read aloud" 'grep -q "^-w -- Second idea" "$T/speech.log"'
check "library opened" 'grep -q "All notes: 2 notes" "$T/speech.log"'
check "library opens a note" 'grep -q "Opened Shopping list" "$T/speech.log"'
check "question saved the note" 'grep -q "Saved: Shopping list" "$T/speech.log"'
check "question deleted the note" 'grep -q "Throw away" "$T"/notes/Deleted/*.txt && grep -q "Deleted Throw away" "$T/speech.log"'
check "log window opened" 'grep -q "Saved Notes Log: .* entries" "$T/speech.log"'
check "library delete" 'grep -q "It is on the Deleted notes shelf\.$" "$T/speech.log" && [ $(ls "$T"/notes/Deleted/*.txt | wc -l) = 2 ]'
check "closing saved the last note" 'grep -q "Last words" "$T"/notes/*.txt'
check "log has new note" 'grep -q "\"action\": \"new\", \"title\": \"Shopping list" "$LOG"'
check "log has deleted note" 'grep -q "\"action\": \"deleted\", \"title\": \"Throw away" "$LOG"'
check "log has last note" 'grep -q "\"title\": \"Last words" "$LOG"'
[ $fail = 0 ] && echo "WINDOW TEST PASSED" || echo "WINDOW TEST FAILED"
rm -rf "$T"
exit $fail
