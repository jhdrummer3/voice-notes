#!/usr/bin/env python3
"""Voice Notes: jot down or dictate notes and ideas.

Type a note, or press Control+D and speak. Speech is turned into text on this
computer (whisper), so nothing you say is sent anywhere. Notes are plain text
files in ~/Documents/Voice Notes. Built for Sona and screen readers.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import notes_core as core  # noqa: E402

HELP_CLI = """Voice Notes {version}

  voice-notes                  open the window
  voice-notes --dictate-now    open the window and start dictating right away
  voice-notes --add "TEXT"     save TEXT as a new note
  voice-notes --dictate        dictate a note in the terminal (Enter stops)
  voice-notes --list           list your notes, newest first
  voice-notes --transcribe F   print the words spoken in the WAV file F
  voice-notes --help           show this help

Notes live in: {folder}
"""

HELP_TEXT = """Voice Notes help

Voice Notes keeps your notes and ideas. Type them, or speak them.
Everything you say is turned into text on this computer. Nothing is sent
to the internet. Notes are saved by themselves as you go.

Saving and reviewing your notes
  Every note is saved by itself as you type or dictate. Press Control S
  or the Save button to save now and hear the note's name.
  Control L goes to the list of your notes, newest first. Use the arrow
  keys to move through them; each one opens as you reach it. Press Enter
  to go to its text.
  From anywhere, Control Page Down goes to the next (older) note and
  Control Page Up to the previous (newer) one. Each says its name and date.
  Control R reads the open note aloud. Press Control R again to stop
  after the sentence being read.
  Control F searches all your notes for words.

The Note Library
  Press Control Shift L, or the Note Library button, to browse all your
  notes in one place, like books on shelves.
  Shelf (Alt H): All notes, Notes with recordings, or Deleted notes.
  Sort (Alt T): newest first, oldest first, by name, or longest first.
  Find (Alt F): show only notes with these words.
  The list (Alt N) shows each note's name, date, number of words, and
  whether it has a recording. The Preview (Alt P) shows the whole note.
  Enter or Open note (Alt O) opens the note to read or change it.
  Read aloud (Alt R or Control R) reads the chosen note; again stops.
  Delete note (Alt D, or the Delete key in the list) moves a note to the
  Deleted notes shelf.
  On the Deleted notes shelf, Restore note (Alt E) brings a note back.
  Escape or Close leaves the Library.

Save or delete
  When you finish a note you changed, by starting a new note or closing
  Voice Notes, you are asked: Save, Delete, or Keep writing.
  Save (Alt S or Enter) keeps the note. Delete (Alt D) moves it to the
  Deleted notes shelf, so you can still get it back. Keep writing (Alt K
  or Escape) goes back to the note.
  You can turn this question off in Settings.

The Saved Notes Log
  Press Control Shift V, or the Saved log button (Alt V), to see every
  note you saved, deleted or restored, in one place, newest first.
  Each line says what happened, the note's name, when, and its words.
  The first time, the log begins with all the notes you already have.
  Find (Alt F) shows only lines with these words.
  The Preview (Alt P) shows the exact date and time and the whole note.
  Enter or Open note (Alt O) opens the note.
  Clear log (Alt L) empties the log. Your notes are not deleted.

Dictating
  Press Control D (or F5). You hear a rising beep. Speak.
  Press Control D again to stop. You hear a falling beep.
  A moment later the words are added where your cursor is, and read out.
  Press Escape while recording to throw the recording away.
  If no note is open, dictating makes a new note.

Keys
  Control N        new note
  Control D or F5  start or stop dictating
  Escape           cancel dictating
  Control P        play or stop the note's recording
  Control S        save now (notes also save by themselves)
  Control R        read the note aloud, or stop reading
  Control Shift L  open the Note Library
  Control Shift V  open the Saved Notes Log
  Control Page Down  next (older) note
  Control Page Up    previous (newer) note
  Control F        search notes
  Control L        go to the list of notes
  Control E        go to the note text
  Delete           in the list: delete the selected note
  Control Shift C  copy the whole note
  Control comma    settings
  F1               this help
  Control Q        close Voice Notes

Where things are kept
  Notes: one text file per note in your Documents folder, in Voice Notes.
  Recordings: a WAV file next to the note, if Keep recordings is on.
  Deleted notes go to the Deleted folder inside, so you can get them back.

Better recognition
  In Settings, add names and unusual words to Words to know, separated by
  commas. For example: Carol, Sona, Linda.
  You can also pick a bigger speech model for better accuracy.

From a terminal
  voice-notes --dictate-now opens the window and starts listening at once.
  On Sona, Super V does this from anywhere, if the shortcut is set up
  (see the read-me). Press Super V again to stop.
  voice-notes --add "buy milk" saves a quick note without a window.
"""


# ---------------------------------------------------------------- terminal mode

def ensure_model_terminal(settings: dict) -> str:
    name = settings["model"]
    if not core.model_ready(name):
        size = core.MODELS[name][1]
        print(f"Downloading the speech model ({size} MB, only once)...", flush=True)
        core.download_model(name, lambda p: print(f"  {p} percent", flush=True))
    return name


def cli_dictate() -> int:
    settings = core.load_settings()
    model = ensure_model_terminal(settings)
    wav = core.new_note_path()[:-4] + ".wav"
    rec = core.Recorder()
    core.play_tone("start", wait=True)
    rec.start(wav)
    print("Recording. Speak now, then press Enter to stop.", flush=True)
    try:
        sys.stdin.readline()
    finally:
        rec.stop()
        core.play_tone("stop")
    print("Turning speech into text...", flush=True)
    text = core.transcribe(wav, model, settings["words_to_know"])
    if not text:
        os.remove(wav)
        print("I did not hear any words. Nothing was saved.")
        return 1
    path = wav[:-4] + ".txt"
    core.save_note(path, text + "\n")
    core.log_event("added", path)
    if not settings["keep_recordings"]:
        os.remove(wav)
    print(text)
    print(f"Saved to {path}")
    return 0


def cli(argv: list[str]) -> int | None:
    if not argv:
        return None
    arg = argv[0]
    if arg in ("-h", "--help"):
        print(HELP_CLI.format(version=core.VERSION, folder=core.notes_dir()))
        return 0
    if arg == "--version":
        print(f"Voice Notes {core.VERSION}")
        return 0
    if arg == "--add":
        text = " ".join(argv[1:]).strip() or sys.stdin.read().strip()
        if not text:
            print("Nothing to save.", file=sys.stderr)
            return 1
        path = core.add_note(text + "\n")
        core.log_event("added", path)
        print("Saved to " + path)
        return 0
    if arg == "--list":
        notes = core.list_notes(" ".join(argv[1:]))
        for note in notes:
            print(note.label())
        print(f"{len(notes)} notes.")
        return 0
    if arg == "--transcribe" and len(argv) > 1:
        settings = core.load_settings()
        print(core.transcribe(argv[1], ensure_model_terminal(settings),
                              settings["words_to_know"]))
        return 0
    if arg == "--dictate":
        return cli_dictate()
    if arg == "--dictate-now":
        return None
    print(f"Unknown option {arg}. Try voice-notes --help", file=sys.stderr)
    return 2


# ---------------------------------------------------------------- window

def run_window(dictate_now: bool) -> int:
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, GLib, Gtk

    class SettingsDialog(Gtk.Dialog):
        def __init__(self, parent, settings):
            super().__init__(title="Voice Notes settings", transient_for=parent, modal=True)
            self.add_button("_Cancel", Gtk.ResponseType.CANCEL)
            ok = self.add_button("_Save", Gtk.ResponseType.OK)
            ok.grab_default()
            self.set_default_response(Gtk.ResponseType.OK)
            box = self.get_content_area()
            box.set_spacing(8)
            box.set_border_width(12)

            label = Gtk.Label(label="Speech _model:", use_underline=True, xalign=0)
            self.model = Gtk.ComboBoxText()
            for name, (desc, size) in core.MODELS.items():
                ready = "downloaded" if core.model_ready(name) else f"{size} MB download"
                self.model.append(name, f"{desc}, {ready}")
            self.model.set_active_id(settings["model"])
            label.set_mnemonic_widget(self.model)
            box.add(label)
            box.add(self.model)

            label = Gtk.Label(label="_Words to know, separated by commas:",
                              use_underline=True, xalign=0)
            self.words = Gtk.Entry(text=settings["words_to_know"], activates_default=True)
            label.set_mnemonic_widget(self.words)
            box.add(label)
            box.add(self.words)

            self.keep = Gtk.CheckButton.new_with_mnemonic("_Keep recordings with notes")
            self.keep.set_active(settings["keep_recordings"])
            self.speak = Gtk.CheckButton.new_with_mnemonic(
                "_Read out what was heard, and other messages")
            self.speak.set_active(settings["speak_messages"])
            self.tones = Gtk.CheckButton.new_with_mnemonic("Play _beeps when recording starts and stops")
            self.tones.set_active(settings["play_tones"])
            self.ask = Gtk.CheckButton.new_with_mnemonic(
                "_Ask to save or delete when I finish a note")
            self.ask.set_active(settings["ask_save_delete"])
            for w in (self.keep, self.speak, self.tones, self.ask):
                box.add(w)

            folder = Gtk.Button.new_with_mnemonic("_Open notes folder")
            folder.connect("clicked", lambda *_: subprocess.Popen(
                ["xdg-open", core.notes_dir()], stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL))
            box.add(Gtk.Label(label="Notes are kept in " + core.notes_dir(), xalign=0,
                              selectable=True, wrap=True))
            box.add(folder)
            self.show_all()

        def values(self, settings):
            out = dict(settings)
            out["model"] = self.model.get_active_id() or core.DEFAULT_MODEL
            out["words_to_know"] = self.words.get_text().strip()
            out["keep_recordings"] = self.keep.get_active()
            out["speak_messages"] = self.speak.get_active()
            out["play_tones"] = self.tones.get_active()
            out["ask_save_delete"] = self.ask.get_active()
            return out

    OPEN = 1

    class LibraryDialog(Gtk.Dialog):
        """The Note Library: every note on shelves, with a preview."""

        def __init__(self, parent):
            super().__init__(title="Note Library", transient_for=parent, modal=True)
            self.set_default_size(900, 600)
            self.reading = False
            self.chosen: str | None = None
            self.open_btn = self.add_button("_Open note", OPEN)
            self.read_btn = Gtk.Button.new_with_mnemonic("_Read aloud")
            self.read_btn.connect("clicked", lambda *_: self.toggle_reading())
            self.get_action_area().pack_start(self.read_btn, False, False, 0)
            self.restore_btn = Gtk.Button.new_with_mnemonic("R_estore note")
            self.restore_btn.connect("clicked", lambda *_: self.restore())
            self.get_action_area().pack_start(self.restore_btn, False, False, 0)
            self.delete_btn = Gtk.Button.new_with_mnemonic("_Delete note")
            self.delete_btn.connect("clicked", lambda *_: self.delete())
            self.get_action_area().pack_start(self.delete_btn, False, False, 0)
            self.add_button("_Close", Gtk.ResponseType.CLOSE)

            box = self.get_content_area()
            box.set_spacing(6)
            box.set_border_width(10)

            row = Gtk.Box(spacing=6)
            box.pack_start(row, False, False, 0)

            def labelled(text, widget):
                label = Gtk.Label(label=text, use_underline=True)
                label.set_mnemonic_widget(widget)
                row.pack_start(label, False, False, 0)
                row.pack_start(widget, False, False, 0)

            self.shelf = Gtk.ComboBoxText()
            for key, name in core.SHELVES.items():
                self.shelf.append(key, name)
            self.shelf.set_active_id("all")
            labelled("S_helf:", self.shelf)
            self.sort = Gtk.ComboBoxText()
            for key, name in core.SORTS.items():
                self.sort.append(key, name)
            self.sort.set_active_id("newest")
            labelled("Sor_t:", self.sort)
            self.find = Gtk.SearchEntry()
            labelled("_Find:", self.find)
            self.shelf.connect("changed", lambda *_: self.fill(say=True))
            self.sort.connect("changed", lambda *_: self.fill(say=True))
            self.find.connect("search-changed", lambda *_: self.fill())

            paned = Gtk.Paned()
            box.pack_start(paned, True, True, 0)

            left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            notes_label = Gtk.Label(label="_Notes on this shelf", use_underline=True, xalign=0)
            left.pack_start(notes_label, False, False, 0)
            # Name, date, words, recording, path
            self.store = Gtk.ListStore(str, str, str, str, str)
            self.view = Gtk.TreeView(model=self.store)
            for i, title in enumerate(("Name", "Date", "Words", "Recording")):
                self.view.append_column(Gtk.TreeViewColumn(title, Gtk.CellRendererText(), text=i))
            self.view.set_search_column(0)
            notes_label.set_mnemonic_widget(self.view)
            self.view.get_accessible().set_name("Notes on this shelf")
            self.view.get_selection().connect("changed", self.on_select)
            self.view.connect("row-activated", lambda *_: self.open_chosen())
            scroll = Gtk.ScrolledWindow()
            scroll.set_size_request(480, -1)
            scroll.add(self.view)
            left.pack_start(scroll, True, True, 0)
            paned.pack1(left, True, False)

            right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            preview_label = Gtk.Label(label="_Preview", use_underline=True, xalign=0)
            right.pack_start(preview_label, False, False, 0)
            self.preview = Gtk.TextView(editable=False, cursor_visible=True,
                                        wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                        left_margin=6, right_margin=6)
            preview_label.set_mnemonic_widget(self.preview)
            self.preview.get_accessible().set_name("Preview")
            scroll = Gtk.ScrolledWindow()
            scroll.add(self.preview)
            right.pack_start(scroll, True, True, 0)
            paned.pack2(right, True, False)

            self.status = Gtk.Label(xalign=0, selectable=True)
            self.status.get_accessible().set_role(_status_role())
            box.pack_start(self.status, False, False, 0)

            self.connect("key-press-event", self.on_key)
            self.connect("response", self.on_response)
            self.fill()
            self.show_all()
            self.view.grab_focus()
            core.speak(self.status.get_text()) if parent.settings["speak_messages"] else None

        def path(self):
            model, it = self.view.get_selection().get_selected()
            return model[it][4] if it is not None else None

        def deleted_shelf(self):
            return self.shelf.get_active_id() == "deleted"

        def fill(self, say=False):
            self.reading = False
            notes = core.library(self.shelf.get_active_id(), self.sort.get_active_id(),
                                 self.find.get_text())
            self.store.clear()
            for n in notes:
                self.store.append([n.title, n.when(), str(n.words),
                                   "yes" if n.has_audio else "no", n.path])
            shelf = core.SHELVES[self.shelf.get_active_id()]
            count = len(notes)
            what = f"{count} note{'' if count == 1 else 's'}" if count else "No notes"
            hint = (" Enter opens a note. Delete removes it."
                    if count and not self.deleted_shelf() else "")
            if count and self.deleted_shelf():
                hint = " Alt E restores a note."
            self.status.set_text(f"{shelf}: {what}.{hint}")
            if count:
                self.view.get_selection().select_iter(self.store.get_iter_first())
            else:
                self.preview.get_buffer().set_text("")
            self.update_buttons()
            if say:
                core.speak(self.status.get_text())

        def update_buttons(self):
            chosen = self.path() is not None
            self.open_btn.set_sensitive(chosen and not self.deleted_shelf())
            self.restore_btn.set_visible(self.deleted_shelf())
            self.restore_btn.set_sensitive(chosen)
            self.delete_btn.set_visible(not self.deleted_shelf())
            self.delete_btn.set_sensitive(chosen)
            self.read_btn.set_sensitive(chosen or self.reading)
            self.read_btn.set_label("Stop _reading" if self.reading else "_Read aloud")

        def on_select(self, *_):
            self.reading = False
            path = self.path()
            self.preview.get_buffer().set_text(core.read_note(path) if path else "")
            self.update_buttons()

        def open_chosen(self):
            if self.path() and not self.deleted_shelf():
                self.response(OPEN)

        def on_response(self, _d, response):
            self.reading = False
            if response == OPEN:
                self.chosen = self.path()

        def toggle_reading(self):
            if self.reading:
                self.reading = False
                self.update_buttons()
                return
            path = self.path()
            pieces = core.sentences(core.read_note(path)) if path else []
            if not pieces:
                core.speak("This note is empty.")
                return
            self.reading = True
            self.update_buttons()

            def work():
                for piece in pieces:
                    if not self.reading:
                        break
                    core.speak_and_wait(piece)
                GLib.idle_add(self.reading_done)

            threading.Thread(target=work, daemon=True).start()

        def reading_done(self):
            self.reading = False
            self.update_buttons()
            return False

        def restore(self):
            path = self.path()
            if not path:
                return
            title = core.title_of(core.read_note(path))
            core.log_event("restored", core.restore_note(path))
            self.fill()
            message = f"Restored {title}. It is back in All notes."
            self.status.set_text(message)
            core.speak(message)

        def delete(self):
            """Moves the chosen note to the Deleted shelf. It can be restored."""
            path = self.path()
            if not path or self.deleted_shelf():
                return
            self.reading = False
            model, it = self.view.get_selection().get_selected()
            index = model.get_path(it).get_indices()[0]
            title = core.title_of(core.read_note(path))
            core.log_event("deleted", core.delete_note(path))
            self.fill()
            if len(self.store):
                index = min(index, len(self.store) - 1)
                self.view.get_selection().select_iter(self.store.get_iter((index,)))
            self.view.grab_focus()
            message = f"Deleted {title}. It is on the Deleted notes shelf."
            self.status.set_text(message)
            core.speak(message)

        def on_key(self, _w, event):
            ctrl = bool(event.state & Gdk.ModifierType.CONTROL_MASK)
            key = Gdk.keyval_to_lower(event.keyval)
            if key == Gdk.KEY_Delete and self.view.has_focus():
                self.delete()
            elif ctrl and key == Gdk.KEY_r:
                self.toggle_reading()
            elif ctrl and key == Gdk.KEY_f:
                self.find.grab_focus()
            else:
                return False
            return True

    class LogDialog(Gtk.Dialog):
        """The Saved Notes Log: every note saved, deleted or restored, newest first."""

        def __init__(self, parent):
            super().__init__(title="Saved Notes Log", transient_for=parent, modal=True)
            self.set_default_size(900, 600)
            self.chosen: str | None = None
            self.speak_on = parent.settings["speak_messages"]
            self.open_btn = self.add_button("_Open note", OPEN)
            self.clear_btn = Gtk.Button.new_with_mnemonic("C_lear log")
            self.clear_btn.connect("clicked", lambda *_: self.clear())
            self.get_action_area().pack_start(self.clear_btn, False, False, 0)
            self.add_button("_Close", Gtk.ResponseType.CLOSE)

            box = self.get_content_area()
            box.set_spacing(6)
            box.set_border_width(10)
            row = Gtk.Box(spacing=6)
            box.pack_start(row, False, False, 0)
            label = Gtk.Label(label="_Find:", use_underline=True)
            self.find = Gtk.SearchEntry()
            label.set_mnemonic_widget(self.find)
            row.pack_start(label, False, False, 0)
            row.pack_start(self.find, False, False, 0)
            self.find.connect("search-changed", lambda *_: self.fill())

            paned = Gtk.Paned()
            box.pack_start(paned, True, True, 0)
            left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            list_label = Gtk.Label(label="_Log, newest first", use_underline=True, xalign=0)
            left.pack_start(list_label, False, False, 0)
            # What happened, note, when, words, path, exact time
            self.store = Gtk.ListStore(str, str, str, str, str, str)
            self.view = Gtk.TreeView(model=self.store)
            for i, title in enumerate(("What happened", "Note", "When", "Words")):
                self.view.append_column(Gtk.TreeViewColumn(title, Gtk.CellRendererText(), text=i))
            self.view.set_search_column(1)
            list_label.set_mnemonic_widget(self.view)
            self.view.get_accessible().set_name("Saved Notes Log")
            self.view.get_selection().connect("changed", self.on_select)
            self.view.connect("row-activated", lambda *_: self.open_chosen())
            scroll = Gtk.ScrolledWindow()
            scroll.set_size_request(520, -1)
            scroll.add(self.view)
            left.pack_start(scroll, True, True, 0)
            paned.pack1(left, True, False)

            right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            preview_label = Gtk.Label(label="_Preview", use_underline=True, xalign=0)
            right.pack_start(preview_label, False, False, 0)
            self.preview = Gtk.TextView(editable=False, cursor_visible=True,
                                        wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                        left_margin=6, right_margin=6)
            preview_label.set_mnemonic_widget(self.preview)
            self.preview.get_accessible().set_name("Preview")
            scroll = Gtk.ScrolledWindow()
            scroll.add(self.preview)
            right.pack_start(scroll, True, True, 0)
            paned.pack2(right, True, False)

            self.status = Gtk.Label(xalign=0, selectable=True)
            self.status.get_accessible().set_role(_status_role())
            box.pack_start(self.status, False, False, 0)

            self.connect("key-press-event", self.on_key)
            self.connect("response", self.on_response)
            self.fill()
            self.show_all()
            self.view.grab_focus()
            if self.speak_on:
                core.speak(self.status.get_text())

        def chosen_row(self):
            model, it = self.view.get_selection().get_selected()
            return model[it] if it is not None else None

        def fill(self):
            entries = core.read_log(self.find.get_text())
            self.store.clear()
            for e in entries:
                self.store.append([e.what(), e.title, e.when(), str(e.words), e.path,
                                   e.exact_time()])
            count = len(entries)
            saved = len({e.path for e in entries if e.action in ("new", "saved", "found", "added")})
            if count:
                self.status.set_text(
                    f"Saved Notes Log: {count} entr{'y' if count == 1 else 'ies'}, "
                    f"{saved} note{'' if saved == 1 else 's'} saved. "
                    "Enter opens a note.")
                self.view.get_selection().select_iter(self.store.get_iter_first())
            else:
                self.status.set_text("Saved Notes Log: nothing yet. Every note you save, "
                                     "delete or restore is written here.")
                self.preview.get_buffer().set_text("")
            self.update_buttons()

        def can_open(self, path):
            return bool(path) and os.path.isfile(path) and \
                os.path.dirname(path) == core.notes_dir()

        def update_buttons(self):
            row = self.chosen_row()
            self.open_btn.set_sensitive(row is not None and self.can_open(row[4]))
            self.clear_btn.set_sensitive(len(self.store) > 0)

        def on_select(self, *_):
            row = self.chosen_row()
            if row is None:
                return
            path = row[4]
            if os.path.isfile(path):
                where = "" if self.can_open(path) else \
                    "This note is on the Deleted notes shelf.\n\n"
                body = where + core.read_note(path)
            else:
                body = "This note is no longer in your notes folder."
            self.preview.get_buffer().set_text(f"{row[0]}: {row[1]}\n{row[5]}\n\n{body}")
            self.update_buttons()

        def open_chosen(self):
            row = self.chosen_row()
            if row is None:
                return
            if self.can_open(row[4]):
                self.response(OPEN)
            else:
                message = "That note was deleted or moved. Restore it in the Note Library."
                self.status.set_text(message)
                core.speak(message)

        def on_response(self, _d, response):
            if response == OPEN:
                row = self.chosen_row()
                self.chosen = row[4] if row is not None else None

        def clear(self):
            dialog = Gtk.MessageDialog(transient_for=self, modal=True,
                                       message_type=Gtk.MessageType.QUESTION,
                                       buttons=Gtk.ButtonsType.YES_NO,
                                       text="Clear the Saved Notes Log?")
            dialog.format_secondary_text("Only the log is emptied. Your notes are "
                                         "not deleted.")
            answer = dialog.run()
            dialog.destroy()
            if answer != Gtk.ResponseType.YES:
                return
            core.clear_log()
            self.fill()
            message = "The log is cleared. Your notes are still there."
            self.status.set_text(message)
            core.speak(message)

        def on_key(self, _w, event):
            ctrl = bool(event.state & Gdk.ModifierType.CONTROL_MASK)
            if ctrl and Gdk.keyval_to_lower(event.keyval) == Gdk.KEY_f:
                self.find.grab_focus()
                return True
            return False

    class Window(Gtk.ApplicationWindow):
        def __init__(self, app):
            super().__init__(application=app, title="Voice Notes")
            self.set_default_size(900, 560)
            self.settings = core.load_settings()
            self.recorder = core.Recorder()
            self.player: subprocess.Popen | None = None
            self.current: str | None = None      # path of the open note, None if new and unsaved
            self.dictating_into: str | None = None
            self.busy = False
            self.save_timer = 0
            self.loading = False
            self.reading = False
            self.changed = False   # the open note was changed since it was opened
            self.unlogged = False  # changes not yet written in the Saved Notes Log
            self.made_here = False  # the open note was first saved during this visit

            outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, border_width=8)
            self.add(outer)

            bar = Gtk.Box(spacing=6)
            outer.pack_start(bar, False, False, 0)

            def button(text, handler, tip):
                b = Gtk.Button.new_with_mnemonic(text)
                b.set_tooltip_text(tip)
                b.connect("clicked", lambda *_: handler())
                bar.pack_start(b, False, False, 0)
                return b

            button("_New note", self.new_note, "New note (Control N)")
            button("_Save", lambda: self.save_now(announce=True), "Save now (Control S)")
            button("Note L_ibrary", self.open_library,
                   "Browse all your notes (Control Shift L)")
            button("Sa_ved log", self.open_log,
                   "Saved Notes Log: every note saved, deleted or restored (Control Shift V)")
            self.dictate_btn = button("_Dictate", self.toggle_dictation,
                                      "Start or stop dictating (Control D)")
            self.play_btn = button("_Play recording", self.toggle_play,
                                   "Play the note's recording (Control P)")
            self.read_btn = button("_Read aloud", self.toggle_reading,
                                   "Read the note aloud, or stop (Control R)")
            button("De_lete note", self.delete_note, "Delete the note (Delete key in the list)")
            button("Se_ttings", self.open_settings, "Settings (Control comma)")
            button("_Help", self.show_help, "Help (F1)")

            search_label = Gtk.Label(label="_Search:", use_underline=True)
            self.search = Gtk.SearchEntry()
            search_label.set_mnemonic_widget(self.search)
            self.search.connect("search-changed", lambda *_: self.reload(keep=self.current))
            bar.pack_end(self.search, False, False, 0)
            bar.pack_end(search_label, False, False, 0)

            paned = Gtk.Paned()
            outer.pack_start(paned, True, True, 0)

            left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            notes_label = Gtk.Label(label="N_otes", use_underline=True, xalign=0)
            left.pack_start(notes_label, False, False, 0)
            self.store = Gtk.ListStore(str, str)
            self.view = Gtk.TreeView(model=self.store, headers_visible=False)
            self.view.append_column(Gtk.TreeViewColumn("Note", Gtk.CellRendererText(), text=0))
            self.view.set_search_column(0)
            notes_label.set_mnemonic_widget(self.view)
            self.view.get_accessible().set_name("Notes")
            self.view.get_selection().connect("changed", self.on_select)
            self.view.connect("key-press-event", self.on_list_key)
            scroll = Gtk.ScrolledWindow()
            scroll.set_size_request(280, -1)
            scroll.add(self.view)
            left.pack_start(scroll, True, True, 0)
            paned.pack1(left, False, False)

            right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            text_label = Gtk.Label(label="Note t_ext", use_underline=True, xalign=0)
            right.pack_start(text_label, False, False, 0)
            self.text = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                     left_margin=6, right_margin=6)
            text_label.set_mnemonic_widget(self.text)
            self.text.get_accessible().set_name("Note text")
            self.buffer = self.text.get_buffer()
            self.buffer.connect("changed", self.on_text_changed)
            scroll = Gtk.ScrolledWindow()
            scroll.add(self.text)
            right.pack_start(scroll, True, True, 0)
            paned.pack2(right, True, False)

            self.status = Gtk.Label(xalign=0, selectable=True)
            self.status.get_accessible().set_role(_status_role())
            outer.pack_start(self.status, False, False, 0)

            self.connect("key-press-event", self.on_key)
            self.connect("delete-event", self.on_close)

            self.reload()
            self.new_note(announce=False)
            count = len(core.list_notes())
            if count:
                self.set_status(f"New note. You have {count} saved "
                                f"note{'' if count == 1 else 's'}. Control L for the list, "
                                "Control D to dictate. F1 for help.")
            else:
                self.set_status("New note. Type, or press Control D to dictate. "
                                "Notes save by themselves. F1 for help.")
            self.show_all()
            self.update_buttons()
            if dictate_now:
                GLib.timeout_add(400, lambda: (self.toggle_dictation(), False)[1])

        # ------------------------------------------------ helpers
        def set_status(self, message, say=False):
            self.status.set_text(message)
            if say and self.settings["speak_messages"]:
                core.speak(message)

        def tone(self, kind, wait=False):
            if self.settings["play_tones"]:
                core.play_tone(kind, wait)

        def note_text(self):
            start, end = self.buffer.get_bounds()
            return self.buffer.get_text(start, end, True)

        def set_text(self, text):
            self.loading = True
            self.buffer.set_text(text)
            self.buffer.place_cursor(self.buffer.get_end_iter())
            self.loading = False

        def update_buttons(self):
            if self.recorder.recording:
                self.dictate_btn.set_label("Stop _dictating")
            else:
                self.dictate_btn.set_label("_Dictate")
            self.dictate_btn.set_sensitive(not self.busy)
            has_audio = bool(self.current and os.path.exists(self.current[:-4] + ".wav"))
            playing = self.player is not None and self.player.poll() is None
            self.play_btn.set_label("Stop _playing" if playing else "_Play recording")
            self.play_btn.set_sensitive(has_audio or playing)

        def reload(self, keep=None):
            sel = self.view.get_selection()
            self.loading = True
            self.store.clear()
            for note in core.list_notes(self.search.get_text()):
                self.store.append([note.label(), note.path])
            self.loading = False
            if keep:
                for row in self.store:
                    if row[1] == keep:
                        self.loading = True
                        sel.select_iter(row.iter)
                        self.view.scroll_to_cell(row.path, None, False, 0, 0)
                        self.loading = False
                        break

        def update_row(self, path):
            for row in self.store:
                if row[1] == path:
                    text = core.read_note(path)
                    note = core.Note(path, core.title_of(text), os.path.getmtime(path))
                    row[0] = note.label()
                    return
            self.reload(keep=path)

        # ------------------------------------------------ saving
        def on_text_changed(self, *_):
            if self.loading:
                return
            self.changed = True
            self.unlogged = True
            if self.save_timer:
                GLib.source_remove(self.save_timer)
            self.save_timer = GLib.timeout_add(800, self.save_now)

        def save_now(self, announce=False):
            if self.save_timer:
                GLib.source_remove(self.save_timer)
                self.save_timer = 0
            text = self.note_text()
            if self.current is None:
                if not text.strip():
                    return False
                self.current = core.new_note_path()
                self.made_here = True
                core.save_note(self.current, text)
                self.reload(keep=self.current)
            else:
                core.save_note(self.current, text)
                self.update_row(self.current)
            if announce:
                self.write_log(force=True)
                self.changed = False
                if self.current is None:
                    self.set_status("Nothing to save yet. This note is empty.", say=True)
                else:
                    count = len(core.list_notes())
                    self.set_status(f"Saved: {core.title_of(text)}. You have {count} "
                                    f"saved note{'' if count == 1 else 's'}.", say=True)
            return False

        def write_log(self, force=False):
            """Writes the open note in the Saved Notes Log, if it changed (or force)."""
            if self.current is None or not os.path.exists(self.current):
                return
            if not (force or self.unlogged):
                return
            core.log_event("new" if self.made_here else "saved", self.current,
                           self.note_text())
            self.made_here = False
            self.unlogged = False

        def leave_note(self):
            """Saves the open note and logs it, before another note is opened."""
            self.save_now()
            self.write_log()
            self.changed = False
            self.made_here = False

        def ask_save_or_delete(self):
            """When a changed note is finished: Save, Delete or Keep writing.
            Returns "save", "delete" or "keep". Without changes it returns "save"."""
            text = self.note_text()
            if not self.settings["ask_save_delete"] or not self.changed:
                return "save"
            if self.current is None and not text.strip():
                return "save"
            title = core.title_of(text)
            dialog = Gtk.MessageDialog(transient_for=self, modal=True,
                                       title="Save or delete?",
                                       message_type=Gtk.MessageType.QUESTION,
                                       text=f"Save or delete the note {title}?")
            dialog.format_secondary_text(
                "Save keeps it in your notes and in the Saved Notes Log. "
                "Delete moves it to the Deleted notes shelf, so you can get it back. "
                "Keep writing goes back to the note. "
                "You can turn off this question in Settings.")
            dialog.add_button("_Keep writing", Gtk.ResponseType.CANCEL)
            dialog.add_button("_Delete", Gtk.ResponseType.NO)
            save = dialog.add_button("_Save", Gtk.ResponseType.YES)
            dialog.set_default_response(Gtk.ResponseType.YES)
            save.grab_focus()
            answer = dialog.run()
            dialog.destroy()
            if answer == Gtk.ResponseType.YES:
                self.save_now()
                self.write_log(force=True)
                self.set_status(f"Saved: {title}.", say=True)
                return "save"
            if answer == Gtk.ResponseType.NO:
                self.remove_open_note(title)
                return "delete"
            self.text.grab_focus()
            self.set_status("Keep writing.", say=True)
            return "keep"

        def remove_open_note(self, title):
            """Moves the open note to the Deleted shelf, without asking again."""
            if self.save_timer:
                GLib.source_remove(self.save_timer)
                self.save_timer = 0
            self.stop_play()
            if self.current and os.path.exists(self.current):
                gone = core.delete_note(self.current)
                core.log_event("deleted", gone)
            self.current = None
            self.changed = self.unlogged = self.made_here = False
            self.set_text("")
            self.reload()
            self.set_status(f"Deleted {title}. It is on the Deleted notes shelf "
                            "in the Note Library.", say=True)

        def open_log(self):
            self.save_now()
            self.write_log()
            self.reading = False
            dialog = LogDialog(self)
            dialog.run()
            chosen = dialog.chosen
            dialog.destroy()
            if chosen and os.path.exists(chosen):
                self.leave_note()
                self.open_path(chosen)
            else:
                self.set_status("Closed the Saved Notes Log.")

        # ------------------------------------------------ reviewing
        def open_library(self):
            self.save_now()
            self.write_log()
            self.reading = False
            dialog = LibraryDialog(self)
            dialog.run()
            chosen = dialog.chosen
            dialog.destroy()
            if self.current and not os.path.exists(self.current):
                # The open note was deleted in the Library.
                self.stop_play()
                self.current = None
                self.changed = self.unlogged = self.made_here = False
                self.set_text("")
            # Restored notes come back to the list.
            self.reload(keep=self.current)
            if chosen:
                self.open_path(chosen)
            else:
                self.set_status("Closed the Note Library.")

        def open_path(self, path):
            if self.search.get_text():
                self.search.set_text("")
            self.reload()
            for row in self.store:
                if row[1] == path:
                    self.view.get_selection().select_iter(row.iter)
                    self.view.scroll_to_cell(row.path, None, False, 0, 0)
                    break
            self.text.grab_focus()
            self.set_status(f"Opened {core.title_of(self.note_text())}.", say=True)

        def step_note(self, direction):
            """Opens the next (1, older) or previous (-1, newer) note in the list."""
            self.save_now()
            paths = [row[1] for row in self.store]
            if not paths:
                self.set_status("You have no saved notes yet.", say=True)
                return
            if self.current in paths:
                index = paths.index(self.current) + direction
            else:
                index = 0 if direction > 0 else len(paths) - 1
            if not 0 <= index < len(paths):
                self.set_status("That was the last note." if direction > 0
                                else "That was the first note.", say=True)
                return
            row = self.store[index]
            self.view.get_selection().select_iter(row.iter)
            self.view.scroll_to_cell(row.path, None, False, 0, 0)
            self.set_status(f"Note {index + 1} of {len(paths)}: {row[0]}.", say=True)

        def toggle_reading(self):
            if self.reading:
                self.reading = False
                self.set_status("Reading stops after this sentence.")
                return
            pieces = core.sentences(self.note_text())
            if not pieces:
                self.set_status("This note is empty. Nothing to read.", say=True)
                return
            self.reading = True
            self.read_btn.set_label("Stop _reading")
            self.set_status("Reading the note. Control R stops.")

            def work():
                for piece in pieces:
                    if not self.reading:
                        break
                    core.speak_and_wait(piece)
                GLib.idle_add(self.reading_done)

            threading.Thread(target=work, daemon=True).start()

        def reading_done(self):
            self.reading = False
            self.read_btn.set_label("_Read aloud")
            return False

        # ------------------------------------------------ actions
        def new_note(self, announce=True):
            if announce:
                answer = self.ask_save_or_delete()
                if answer == "keep":
                    return
                if answer == "delete":
                    self.text.grab_focus()
                    return
            self.leave_note()
            self.stop_play()
            self.reading = False
            self.current = None
            self.view.get_selection().unselect_all()
            self.set_text("")
            self.text.grab_focus()
            self.update_buttons()
            if announce:
                self.set_status("New note.")

        def on_select(self, selection):
            if self.loading:
                return
            model, it = selection.get_selected()
            if it is None:
                return
            path = model[it][1]
            if path == self.current:
                return
            self.leave_note()
            self.stop_play()
            self.reading = False
            self.current = path
            self.set_text(core.read_note(path))
            self.update_buttons()

        def on_list_key(self, _view, event):
            if event.keyval == Gdk.KEY_Delete:
                self.delete_note()
                return True
            if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
                self.text.grab_focus()
                return True
            return False

        def delete_note(self):
            if self.current is None:
                self.set_text("")
                self.set_status("Nothing to delete. This note was not saved yet.")
                return
            title = core.title_of(self.note_text())
            dialog = Gtk.MessageDialog(transient_for=self, modal=True,
                                       message_type=Gtk.MessageType.QUESTION,
                                       buttons=Gtk.ButtonsType.YES_NO,
                                       text=f"Delete the note {title}?")
            dialog.format_secondary_text("It goes to the Deleted folder inside your "
                                         "Voice Notes folder, so you can get it back.")
            answer = dialog.run()
            dialog.destroy()
            if answer != Gtk.ResponseType.YES:
                return
            self.save_now()
            self.stop_play()
            core.log_event("deleted", core.delete_note(self.current))
            self.current = None
            self.changed = self.unlogged = self.made_here = False
            self.reload()
            if len(self.store):
                self.view.get_selection().select_iter(self.store.get_iter_first())
                self.view.grab_focus()
            else:
                self.set_text("")
                self.text.grab_focus()
            self.set_status(f"Deleted {title}.", say=True)

        def copy_note(self):
            Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(self.note_text(), -1)
            self.set_status("Note copied.", say=True)

        # ------------------------------------------------ recordings
        def toggle_play(self):
            if self.player is not None and self.player.poll() is None:
                self.stop_play()
                self.set_status("Stopped playing.")
                return
            if not self.current or not os.path.exists(self.current[:-4] + ".wav"):
                self.set_status("This note has no recording.", say=True)
                return
            player = shutil.which("pw-play") or shutil.which("paplay") or shutil.which("aplay")
            if not player:
                self.set_status("No sound player found.", say=True)
                return
            self.player = subprocess.Popen([player, self.current[:-4] + ".wav"],
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            secs = core.wav_seconds(self.current[:-4] + ".wav")
            self.set_status(f"Playing recording, {int(secs)} seconds. Control P stops.")
            GLib.timeout_add(500, self.watch_player)
            self.update_buttons()

        def watch_player(self):
            if self.player is not None and self.player.poll() is None:
                return True
            self.update_buttons()
            return False

        def stop_play(self):
            proc, self.player = self.player, None
            if proc is not None and proc.poll() is None:
                proc.terminate()   # only the player this window started
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
            self.update_buttons()

        # ------------------------------------------------ dictation
        def toggle_dictation(self):
            if self.busy:
                self.set_status("Still turning your last recording into text. One moment.",
                                say=True)
                return
            if self.recorder.recording:
                self.finish_dictation()
            else:
                self.start_dictation()

        def start_dictation(self):
            if not core.whisper_program():
                self.set_status("Speech recognition is not installed. "
                                "Please reinstall Voice Notes.", say=True)
                return
            model = self.settings["model"]
            if not core.model_ready(model):
                self.offer_download(model, then_dictate=True)
                return
            self.stop_play()
            self.save_now()
            if self.current is None:
                self.current = core.new_note_path()
                self.made_here = True
                core.save_note(self.current, self.note_text())
                self.reload(keep=self.current)
            self.dictating_into = self.current
            wav = os.path.join(core.data_dir(), f"recording-{os.getpid()}.wav")
            self.tone("start", wait=True)
            try:
                self.recorder.start(wav)
            except RuntimeError as err:
                self.tone("error")
                self.set_status(str(err), say=True)
                return
            self.set_status("Recording. Speak now. Control D stops, Escape cancels.")
            self.update_buttons()
            GLib.timeout_add_seconds(1, self.tick)

        def tick(self):
            if not self.recorder.recording:
                return False
            secs = int(time.time() - self.recorder.started)
            self.set_status(f"Recording, {secs} seconds. Control D stops, Escape cancels.")
            return True

        def cancel_dictation(self):
            wav = self.recorder.stop()
            self.tone("stop")
            if wav and os.path.exists(wav):
                os.remove(wav)
            self.update_buttons()
            self.set_status("Recording thrown away.", say=True)

        def finish_dictation(self):
            wav = self.recorder.stop()
            self.tone("stop")
            if core.wav_seconds(wav) < 0.3:
                if os.path.exists(wav):
                    os.remove(wav)
                self.set_status("The recording was too short. Nothing added.", say=True)
                self.update_buttons()
                return
            self.busy = True
            self.update_buttons()
            self.set_status("Turning speech into text...")
            target = self.dictating_into
            settings = dict(self.settings)

            def work():
                try:
                    text = core.transcribe(wav, settings["model"], settings["words_to_know"])
                    err = None
                except Exception as e:  # report every failure to the person
                    text, err = "", str(e)
                GLib.idle_add(self.dictation_done, target, wav, text, err)

            threading.Thread(target=work, daemon=True).start()

        def dictation_done(self, target, wav, text, err):
            self.busy = False
            if err or not text:
                self.tone("error")
                if os.path.exists(wav):
                    os.remove(wav)
                self.set_status(err or "I did not hear any words. Nothing added.", say=True)
                self.update_buttons()
                return False
            if target == self.current:
                cursor = self.buffer.get_iter_at_mark(self.buffer.get_insert()).get_offset()
                new_text, new_cursor = core.join_text(self.note_text(), cursor, text)
                self.loading = True
                self.buffer.set_text(new_text)
                self.buffer.place_cursor(self.buffer.get_iter_at_offset(new_cursor))
                self.loading = False
                self.changed = self.unlogged = True
                self.save_now()
            elif target and os.path.exists(target):
                old = core.read_note(target)
                core.save_note(target, core.join_text(old, len(old), text)[0])
                core.log_event("saved", target)
                self.update_row(target)
            if self.settings["keep_recordings"] and target and os.path.exists(target):
                core.append_wav(target[:-4] + ".wav", wav)
                self.update_row(target)
            if os.path.exists(wav):
                os.remove(wav)
            self.status.set_text("Added: " + text)
            if self.settings["speak_messages"]:
                core.speak("Added. " + (text if len(text) < 300 else text[:300] + "..."))
            self.update_buttons()
            return False

        def offer_download(self, model, then_dictate=False):
            size = core.MODELS[model][1]
            dialog = Gtk.MessageDialog(
                transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION,
                buttons=Gtk.ButtonsType.YES_NO,
                text=f"Download the speech model now? It is {size} megabytes.")
            dialog.format_secondary_text(
                "Dictation needs it. It is downloaded only once. After that, "
                "speech is turned into text on this computer without the internet.")
            answer = dialog.run()
            dialog.destroy()
            if answer != Gtk.ResponseType.YES:
                self.set_status("Download skipped. You can still type notes.")
                return
            self.busy = True
            self.update_buttons()
            self.set_status("Downloading the speech model, 0 percent.", say=True)

            def progress(percent):
                GLib.idle_add(self.set_status,
                              f"Downloading the speech model, {percent} percent.",
                              percent in (50, 100))

            def work():
                try:
                    core.download_model(model, progress)
                    err = None
                except Exception as e:
                    err = str(e)
                GLib.idle_add(self.download_done, err, then_dictate)

            threading.Thread(target=work, daemon=True).start()

        def download_done(self, err, then_dictate):
            self.busy = False
            self.update_buttons()
            if err:
                self.tone("error")
                self.set_status("The download did not work: " + err, say=True)
            else:
                self.set_status("Speech model ready.", say=True)
                if then_dictate:
                    self.start_dictation()
            return False

        # ------------------------------------------------ dialogs
        def open_settings(self):
            dialog = SettingsDialog(self, self.settings)
            if dialog.run() == Gtk.ResponseType.OK:
                self.settings = dialog.values(self.settings)
                core.save_settings(self.settings)
                self.set_status("Settings saved.")
            dialog.destroy()

        def show_help(self):
            dialog = Gtk.Dialog(title="Voice Notes help", transient_for=self, modal=True)
            dialog.add_button("_Close", Gtk.ResponseType.CLOSE)
            dialog.set_default_size(620, 520)
            view = Gtk.TextView(editable=False, cursor_visible=True,
                                wrap_mode=Gtk.WrapMode.WORD)
            view.get_buffer().set_text(HELP_TEXT)
            view.get_accessible().set_name("Help")
            scroll = Gtk.ScrolledWindow()
            scroll.add(view)
            dialog.get_content_area().pack_start(scroll, True, True, 0)
            dialog.show_all()
            view.grab_focus()
            dialog.run()
            dialog.destroy()

        # ------------------------------------------------ keys and closing
        def on_key(self, _w, event):
            ctrl = bool(event.state & Gdk.ModifierType.CONTROL_MASK)
            shift = bool(event.state & Gdk.ModifierType.SHIFT_MASK)
            key = Gdk.keyval_to_lower(event.keyval)
            if key == Gdk.KEY_F5 or (ctrl and key == Gdk.KEY_d):
                self.toggle_dictation()
            elif key == Gdk.KEY_Escape and self.recorder.recording:
                self.cancel_dictation()
            elif key == Gdk.KEY_F1:
                self.show_help()
            elif ctrl and shift and key == Gdk.KEY_c:
                self.copy_note()
            elif ctrl and shift and key == Gdk.KEY_l:
                self.open_library()
            elif ctrl and shift and key == Gdk.KEY_v:
                self.open_log()
            elif not ctrl:
                return False
            elif key == Gdk.KEY_n:
                self.new_note()
            elif key == Gdk.KEY_p:
                self.toggle_play()
            elif key == Gdk.KEY_s:
                self.save_now(announce=True)
            elif key == Gdk.KEY_r:
                self.toggle_reading()
            elif key in (Gdk.KEY_Page_Down, Gdk.KEY_KP_Page_Down):
                self.step_note(1)
            elif key in (Gdk.KEY_Page_Up, Gdk.KEY_KP_Page_Up):
                self.step_note(-1)
            elif key == Gdk.KEY_f:
                self.search.grab_focus()
            elif key == Gdk.KEY_l:
                self.view.grab_focus()
            elif key == Gdk.KEY_e:
                self.text.grab_focus()
            elif key == Gdk.KEY_comma:
                self.open_settings()
            elif key == Gdk.KEY_q:
                self.close()
            else:
                return False
            return True

        def on_close(self, *_):
            if self.recorder.recording:
                self.finish_on_close()
            if self.busy:
                self.save_now()
            elif self.ask_save_or_delete() == "keep":
                return True
            self.leave_note()
            self.stop_play()
            self.reading = False
            return False

        def finish_on_close(self):
            # Closing while recording: keep the audio so nothing is lost.
            wav = self.recorder.stop()
            target = self.dictating_into
            if target and os.path.exists(wav) and core.wav_seconds(wav) >= 0.3:
                core.append_wav(target[:-4] + ".wav", wav)
            if os.path.exists(wav):
                os.remove(wav)

    def _status_role():
        from gi.repository import Atk
        return getattr(Atk.Role, "STATUSBAR", Atk.Role.LABEL)

    from gi.repository import Gio
    app = Gtk.Application(application_id="org.sona.VoiceNotes")

    def dictate_action(*_):
        windows = app.get_windows()
        if windows:
            windows[0].present()
            windows[0].toggle_dictation()

    action = Gio.SimpleAction.new("dictate", None)
    action.connect("activate", dictate_action)
    app.add_action(action)

    def activate(application):
        windows = application.get_windows()
        if windows:
            windows[0].present()
            return
        Window(application).present()

    app.connect("activate", activate)
    app.register(None)
    if app.get_is_remote():
        # Voice Notes is already open: bring it forward (and start dictating).
        app.activate_action("dictate", None) if dictate_now else app.activate()
        return 0
    return app.run([sys.argv[0]])


def main() -> int:
    argv = sys.argv[1:]
    result = cli(argv)
    if result is not None:
        return result
    return run_window(dictate_now="--dictate-now" in argv)


if __name__ == "__main__":
    sys.exit(main())
