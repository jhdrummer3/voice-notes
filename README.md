# Voice Notes

Jot down or dictate notes and ideas. Made for Sona and screen readers.

Type a note, or press Control D and speak. Your speech is turned into text
on your own computer with whisper, so nothing you say is sent to the
internet. The speech model (148 megabytes) is downloaded once, the first
time you dictate.

Primary owners: Joshua Hildebrand (jhdrummer3) and Carol Weeks (carol-weeks).

## Install on Sona or NixOS

    git clone https://github.com/jhdrummer3/voice-notes
    cd voice-notes
    ./install-local.sh

Then open Voice Notes from the Accessories menu. No administrator password
is needed.

## How to use it

- Control N: new note.
- Control S or the Save button: save now and hear the note's name. Notes
  also save by themselves as you type.
- Control R or Read aloud: hear the open note. Control R again stops after
  the sentence being read.
- Control Shift L or the Note Library button: browse all your notes in one
  place, like books on shelves. Choose a shelf (all notes, notes with
  recordings, or deleted notes), sort them (newest, oldest, by name or
  longest), find words, and see each note's date, length and whether it has
  a recording, with a preview of the whole note. Enter opens a note, Control
  R reads it aloud, and on the Deleted notes shelf you can restore a note.
- Delete note in the Note Library (Alt D, or the Delete key) moves a note
  to the Deleted notes shelf.
- Save or delete: when you finish a note you changed (new note or closing),
  Voice Notes asks: Save, Delete, or Keep writing. Delete moves it to the
  Deleted notes shelf, so you can get it back. You can turn this off in
  Settings.
- Control Shift V or the Saved log button: the Saved Notes Log. Every note
  you save, delete or restore is written here, with the date and time, in
  one place, newest first. The first time, it begins with all the notes you
  already have. Enter opens a note; Clear log empties the log but never
  deletes notes.
- Control Page Down and Control Page Up: go to the next (older) or previous
  (newer) saved note. Each says its name and date.
- Control D or F5: start dictating. You hear a rising beep. Speak.
  Press Control D again to stop. The words are added where your cursor is
  and read out to you.
- Escape while recording: throw the recording away.
- Control P: play the recording kept with a note.
- Control F: search. Control L: list of notes. Control E: note text.
- Delete in the list: delete a note. It goes to the Deleted folder, so you
  can get it back.
- Control Shift C: copy the whole note.
- Control comma: settings. F1: help.

Notes save by themselves. Each note is a plain text file in
Documents/Voice Notes, so any editor can open them. Recordings are WAV files
next to the notes (you can turn this off in Settings).

## Better recognition

In Settings, put names and unusual words in "Words to know", for example
"Carol, Sona, Linda". You can also choose a bigger, more accurate speech
model (small.en, 488 megabytes) or a faster one (tiny.en).

## From a terminal

    voice-notes --dictate-now    open the window and start listening at once
    voice-notes --add "TEXT"     save a quick note
    voice-notes --dictate        dictate in the terminal, Enter stops
    voice-notes --list           list notes, newest first

`voice-notes --dictate-now` is good for a keyboard shortcut. If Voice Notes
is already open it starts dictating in that window, and pressed again it
stops.

## A shortcut key on Sona

To start dictating from anywhere with Super+V, run these two lines once:

    dconf write /org/mate/marco/keybinding-commands/command-12 "'$HOME/.local/share/voice-notes/app/bin/voice-notes --dictate-now'"
    dconf write /org/mate/marco/global-keybindings/run-command-12 "'<Mod4>v'"

Press Super+V to start, and Super+V again to stop. You can change the key
in MATE's Keyboard Shortcuts.

## Tests

    python3 tests/test_core.py
    REAL_MODELS=~/.local/share/voice-notes/models tests/window_check.sh \
        result/bin/voice-notes SAMPLE.wav

The window test uses a hidden screen, its own D-Bus session and folders,
and stand-ins for the microphone and speech. It never touches your desktop.

## License

GNU Affero General Public License, version 3 or later. See LICENSE.
