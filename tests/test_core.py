"""Tests for Voice Notes storage and helpers. Uses a private temporary folder."""
import os
import sys
import tempfile
import unittest
import wave

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TMP = tempfile.mkdtemp(prefix="vn-test-")
os.environ["VOICE_NOTES_DIR"] = os.path.join(TMP, "notes")
os.environ["XDG_DATA_HOME"] = os.path.join(TMP, "data")
os.environ["XDG_CONFIG_HOME"] = os.path.join(TMP, "config")
os.environ["VOICE_NOTES_QUIET"] = "1"
import notes_core as core  # noqa: E402


def silent_wav(path, secs):
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes(b"\0\0" * int(16000 * secs))


class Core(unittest.TestCase):
    def test_add_list_search_delete_restore(self):
        a = core.add_note("Buy milk\nand eggs\n")
        b = core.add_note("Game idea: a talking garden\n")
        os.utime(a, (1, 1))
        notes = core.list_notes()
        self.assertEqual([n.path for n in notes][:2], [b, a])
        self.assertEqual(notes[0].title, "Game idea: a talking garden")
        self.assertEqual([n.path for n in core.list_notes("EGGS milk")], [a])
        self.assertEqual(core.list_notes("nothing here"), [])
        silent_wav(a[:-4] + ".wav", 0.5)
        gone = core.delete_note(a)
        self.assertTrue(os.path.exists(gone) and os.path.exists(gone[:-4] + ".wav"))
        self.assertNotIn(a, [n.path for n in core.list_notes()])
        back = core.restore_note(gone)
        self.assertTrue(os.path.exists(back[:-4] + ".wav"))

    def test_unique_paths(self):
        p1 = core.add_note("one")
        p2 = core.add_note("two")
        self.assertNotEqual(p1, p2)

    def test_title(self):
        self.assertEqual(core.title_of("\n\n  Hello  \nworld"), "Hello")
        self.assertEqual(core.title_of("   "), "Empty note")
        self.assertTrue(core.title_of("x" * 100).endswith("..."))

    def test_join_text(self):
        self.assertEqual(core.join_text("", 0, " hello "), ("hello", 5))
        self.assertEqual(core.join_text("Hi", 2, "there"), ("Hi there", 8))
        self.assertEqual(core.join_text("ab", 1, "X"), ("a X b", 3))
        self.assertEqual(core.join_text("Hi\n", 3, "x"), ("Hi\nx", 4))
        self.assertEqual(core.join_text("Hi", 2, "  "), ("Hi", 2))

    def test_clean_transcript(self):
        raw = " [BLANK_AUDIO]\n Hello there.\n (music playing)\n  How are you? \n"
        self.assertEqual(core.clean_transcript(raw), "Hello there. How are you?")

    def test_append_wav(self):
        a, b = os.path.join(TMP, "a.wav"), os.path.join(TMP, "b.wav")
        silent_wav(b, 1.0)
        core.append_wav(a, b)
        core.append_wav(a, b)
        self.assertAlmostEqual(core.wav_seconds(a), 2.0, places=2)

    def test_settings(self):
        s = core.load_settings()
        self.assertEqual(s["model"], "base.en")
        s["model"] = "small.en"; s["junk"] = 1
        core.save_settings(s)
        again = core.load_settings()
        self.assertEqual(again["model"], "small.en")
        self.assertNotIn("junk", again)

    def test_tone_is_24bit_48k(self):
        with wave.open(core.tone_path("start")) as w:
            self.assertEqual((w.getsampwidth(), w.getframerate()), (3, 48000))

    def test_friendly_time(self):
        import time
        now = time.time()
        self.assertTrue(core.friendly_time(now, now).startswith("today"))
        self.assertTrue(core.friendly_time(now - 86400, now).startswith("yesterday"))

    def test_sentences(self):
        self.assertEqual(core.sentences("Buy milk. Call Carol!\n\nFix the sink"),
                         ["Buy milk.", "Call Carol!", "Fix the sink"])
        self.assertEqual(core.sentences("   \n"), [])
        long = " ".join(["word"] * 200)
        self.assertTrue(all(len(p) <= 305 for p in core.sentences(long)))

    def test_library_shelves_and_restore(self):
        import time
        a = core.add_note("Banana bread recipe\nflour sugar eggs bananas")
        time.sleep(0.01)
        b = core.add_note("Apple list")
        with open(b[:-4] + ".wav", "wb") as f:
            f.write(b"")
        names = lambda shelf, sort="newest": [n.title for n in core.library(shelf, sort)]
        self.assertEqual(names("all")[:2], ["Apple list", "Banana bread recipe"])
        self.assertEqual(names("all", "oldest")[-2:], ["Banana bread recipe", "Apple list"])
        self.assertIn("Apple list", names("recordings"))
        self.assertNotIn("Banana bread recipe", names("recordings"))
        self.assertEqual(core.library("all", "longest")[0].title, "Banana bread recipe")
        self.assertEqual([n.title for n in core.library("all", query="flour")],
                         ["Banana bread recipe"])
        gone = core.delete_note(a)
        self.assertIn("Banana bread recipe", names("deleted"))
        self.assertNotIn("Banana bread recipe", names("all"))
        back = core.restore_note(gone)
        self.assertTrue(os.path.exists(back))
        self.assertIn("Banana bread recipe", names("all"))
        self.assertNotIn("Banana bread recipe", names("deleted"))


    def test_saved_notes_log(self):
        if os.path.exists(core.log_path()):
            os.remove(core.log_path())
        old = core.add_note("Older note from before\n")
        entries = core.read_log()
        self.assertIn(old, [e.path for e in entries if e.action == "found"])
        os.remove(core.log_path())
        first = core.add_note("First one logged\n")
        core.log_event("new", first)
        self.assertEqual([e.action for e in core.read_log() if e.path == first], ["new"])
        a = core.add_note("Garden plan\nplant beans\n")
        core.log_event("new", a, stamp=10_000_000_000)
        core.save_note(a, "Garden plan\nplant beans and peas\n")
        core.log_event("saved", a, stamp=10_000_000_100)
        newest = core.read_log()[0]
        self.assertEqual((newest.action, newest.title, newest.words),
                         ("saved", "Garden plan", 6))
        self.assertTrue(newest.can_open)
        self.assertEqual(newest.label().split(":")[0], "Saved")
        gone = core.delete_note(a)
        core.log_event("deleted", gone, stamp=10_000_000_200)
        top = core.read_log()[0]
        self.assertEqual(top.what(), "Deleted")
        self.assertTrue(top.note_exists)
        self.assertFalse(top.can_open)
        back = core.restore_note(gone)
        core.log_event("restored", back, stamp=10_000_000_300)
        self.assertEqual(core.read_log()[0].action, "restored")
        self.assertEqual({e.action for e in core.read_log("garden plan")},
                         {"new", "saved", "deleted", "restored"})
        self.assertEqual(core.read_log("no such words here"), [])
        with open(core.log_path(), "a") as f:
            f.write("not json\n")
        self.assertEqual(core.read_log()[0].action, "restored")
        core.clear_log()
        self.assertEqual(core.read_log(), [])
        self.assertTrue(os.path.exists(back))

    def test_log_is_trimmed(self):
        core.clear_log()
        p = core.add_note("Trim me\n")
        limit, core.LOG_LIMIT = core.LOG_LIMIT, 5
        try:
            for i in range(8):
                core.log_event("saved", p, stamp=float(i + 1))
            self.assertEqual(len(core.read_log()), 5)
            self.assertEqual(core.read_log()[0].stamp, 8.0)
        finally:
            core.LOG_LIMIT = limit

    def test_ask_setting_default(self):
        self.assertTrue(core.load_settings()["ask_save_delete"])

if __name__ == "__main__":
    unittest.main(verbosity=1)
