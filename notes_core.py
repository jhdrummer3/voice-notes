"""Voice Notes core: storing notes, recording the microphone and turning
speech into text. No windows here, so it can be tested on its own.

Notes are plain text files in ~/Documents/Voice Notes (one file per note).
A note may also have a recording with the same name ending in .wav.
Deleted notes go to the "Deleted" folder inside, so nothing is lost by mistake.
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import signal
import struct
import subprocess
import time
import urllib.request
import wave
from dataclasses import dataclass
from datetime import datetime

APP_NAME = "Voice Notes"
VERSION = "1.3.0"

# Speech models, smallest first. All work offline once downloaded.
MODELS = {
    "tiny.en": ("Fastest, less accurate", 78),
    "base.en": ("Good balance (recommended)", 148),
    "small.en": ("Most accurate, slower", 488),
}
DEFAULT_MODEL = "base.en"
MODEL_URL = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-{name}.bin"

DEFAULT_SETTINGS = {
    "model": DEFAULT_MODEL,
    "keep_recordings": True,
    "speak_messages": True,
    "play_tones": True,
    # When you finish a note (new note or closing), ask: save, delete or keep writing.
    "ask_save_delete": True,
    # Names and unusual words whisper should expect, for example "Carol, Sona, Linda".
    "words_to_know": "Carol, Josh, Sona, Linda",
}


def _xdg(var: str, fallback: str) -> str:
    return os.environ.get(var) or os.path.join(os.path.expanduser("~"), fallback)


def notes_dir() -> str:
    path = os.environ.get("VOICE_NOTES_DIR") or os.path.join(
        os.path.expanduser("~"), "Documents", "Voice Notes")
    os.makedirs(path, exist_ok=True)
    return path


def data_dir() -> str:
    path = os.path.join(_xdg("XDG_DATA_HOME", ".local/share"), "voice-notes")
    os.makedirs(path, exist_ok=True)
    return path


def settings_path() -> str:
    return os.path.join(_xdg("XDG_CONFIG_HOME", ".config"), "voice-notes", "settings.json")


def load_settings() -> dict:
    settings = dict(DEFAULT_SETTINGS)
    try:
        with open(settings_path(), encoding="utf-8") as f:
            saved = json.load(f)
        if isinstance(saved, dict):
            settings.update({k: v for k, v in saved.items() if k in DEFAULT_SETTINGS})
    except (OSError, ValueError):
        pass
    if settings["model"] not in MODELS:
        settings["model"] = DEFAULT_MODEL
    return settings


def save_settings(settings: dict) -> None:
    path = settings_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2)
    os.replace(tmp, path)


# ---------------------------------------------------------------- notes

@dataclass
class Note:
    path: str
    title: str
    modified: float
    words: int = 0

    @property
    def audio_path(self) -> str:
        return os.path.splitext(self.path)[0] + ".wav"

    @property
    def has_audio(self) -> bool:
        return os.path.exists(self.audio_path)

    def when(self) -> str:
        return friendly_time(self.modified)

    def label(self) -> str:
        extra = ", has recording" if self.has_audio else ""
        return f"{self.title}, {self.when()}{extra}"


def friendly_time(stamp: float, now: float | None = None) -> str:
    then = datetime.fromtimestamp(stamp)
    today = datetime.fromtimestamp(now if now is not None else time.time()).date()
    clock = then.strftime("%I:%M %p").lstrip("0")
    days = (today - then.date()).days
    if days == 0:
        return f"today {clock}"
    if days == 1:
        return f"yesterday {clock}"
    if 1 < days < 7:
        return f"{then.strftime('%A')} {clock}"
    return f"{then.strftime('%B')} {then.day}, {then.year}"


def title_of(text: str) -> str:
    for line in text.splitlines():
        line = line.strip()
        if line:
            return line if len(line) <= 60 else line[:57].rstrip() + "..."
    return "Empty note"


def read_note(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def list_notes(query: str = "") -> list[Note]:
    notes = _notes_in(notes_dir(), query)
    notes.sort(key=lambda n: n.modified, reverse=True)
    return notes


def _notes_in(folder: str, query: str = "") -> list[Note]:
    words = query.lower().split()
    notes = []
    if not os.path.isdir(folder):
        return notes
    for name in os.listdir(folder):
        if not name.endswith(".txt"):
            continue
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            continue
        text = read_note(path)
        if words and not all(w in text.lower() for w in words):
            continue
        notes.append(Note(path, title_of(text), os.path.getmtime(path), len(text.split())))
    return notes


# ---------------------------------------------------------------- the Note Library

SHELVES = {
    "all": "All notes",
    "recordings": "Notes with recordings",
    "deleted": "Deleted notes",
}
SORTS = {
    "newest": "Newest first",
    "oldest": "Oldest first",
    "name": "By name, A to Z",
    "longest": "Longest first",
}


def deleted_dir() -> str:
    return os.path.join(notes_dir(), "Deleted")


def library(shelf: str = "all", sort: str = "newest", query: str = "") -> list[Note]:
    """The notes on one shelf of the Note Library, in the order asked for."""
    folder = deleted_dir() if shelf == "deleted" else notes_dir()
    notes = _notes_in(folder, query)
    if shelf == "recordings":
        notes = [n for n in notes if n.has_audio]
    if sort == "name":
        notes.sort(key=lambda n: n.title.lower())
    elif sort == "longest":
        notes.sort(key=lambda n: n.words, reverse=True)
    else:
        notes.sort(key=lambda n: n.modified, reverse=(sort != "oldest"))
    return notes


def restore_note(path: str) -> str:
    """Moves a deleted note (and its recording) back. Returns its new path."""
    target = os.path.join(notes_dir(), os.path.basename(path))
    stem, n = os.path.splitext(target)[0], 2
    while os.path.exists(target) or os.path.exists(os.path.splitext(target)[0] + ".wav"):
        target = f"{stem} ({n}).txt"
        n += 1
    audio = os.path.splitext(path)[0] + ".wav"
    shutil.move(path, target)
    if os.path.exists(audio):
        shutil.move(audio, os.path.splitext(target)[0] + ".wav")
    return target


def new_note_path() -> str:
    folder = notes_dir()
    base = datetime.now().strftime("%Y-%m-%d %H%M%S")
    path = os.path.join(folder, base + ".txt")
    n = 2
    while os.path.exists(path) or os.path.exists(path[:-4] + ".wav"):
        path = os.path.join(folder, f"{base} {n}.txt")
        n += 1
    return path


def save_note(path: str, text: str) -> None:
    tmp = path + ".saving"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def add_note(text: str) -> str:
    path = new_note_path()
    save_note(path, text)
    return path


def delete_note(path: str) -> str:
    """Move a note (and its recording) to the Deleted folder. Returns new path."""
    deleted = os.path.join(notes_dir(), "Deleted")
    os.makedirs(deleted, exist_ok=True)
    target = os.path.join(deleted, os.path.basename(path))
    stem, n = os.path.splitext(target)[0], 2
    while os.path.exists(target):
        target = f"{stem} ({n}).txt"
        n += 1
    shutil.move(path, target)
    audio = os.path.splitext(path)[0] + ".wav"
    if os.path.exists(audio):
        shutil.move(audio, os.path.splitext(target)[0] + ".wav")
    return target


def restore_note(deleted_path: str) -> str:
    base = os.path.basename(deleted_path)
    target = os.path.join(notes_dir(), base)
    if os.path.exists(target):
        target = new_note_path()
    shutil.move(deleted_path, target)
    audio = os.path.splitext(deleted_path)[0] + ".wav"
    if os.path.exists(audio):
        shutil.move(audio, os.path.splitext(target)[0] + ".wav")
    return target


# ---------------------------------------------------------------- the Saved Notes Log

LOG_ACTIONS = {
    "new": "Saved new note",
    "saved": "Saved",
    "deleted": "Deleted",
    "restored": "Restored",
    "added": "Added from the terminal",
    "found": "Saved before the log began",
}
LOG_LIMIT = 5000


@dataclass
class LogEntry:
    stamp: float
    action: str
    title: str
    path: str
    words: int = 0

    def when(self) -> str:
        return friendly_time(self.stamp)

    def what(self) -> str:
        return LOG_ACTIONS.get(self.action, self.action.capitalize())

    def exact_time(self) -> str:
        then = datetime.fromtimestamp(self.stamp)
        return f"{then.strftime('%A, %B')} {then.day}, {then.year}, " + \
            then.strftime("%I:%M %p").lstrip("0")

    def label(self) -> str:
        return f"{self.what()}: {self.title}, {self.when()}"

    @property
    def note_exists(self) -> bool:
        return os.path.isfile(self.path)

    @property
    def can_open(self) -> bool:
        return self.note_exists and os.path.dirname(self.path) == notes_dir()


def log_path() -> str:
    return os.path.join(data_dir(), "saved-notes-log.jsonl")


def _start_log(skip: str = "") -> None:
    """The first time, the log begins with every note you already have
    (except skip, the note being written in the log right now)."""
    path = log_path()
    if os.path.exists(path):
        return
    notes = sorted(_notes_in(notes_dir()), key=lambda n: n.modified)
    with open(path, "w", encoding="utf-8") as f:
        for n in notes:
            if n.path == skip:
                continue
            f.write(json.dumps({"stamp": n.modified, "action": "found", "title": n.title,
                                "path": n.path, "words": n.words}) + "\n")


def log_event(action: str, path: str, text: str | None = None,
              stamp: float | None = None) -> LogEntry:
    """Writes one line in the Saved Notes Log: what happened to which note, and when."""
    _start_log(skip=path)
    if text is None:
        text = read_note(path)
    entry = LogEntry(stamp if stamp is not None else time.time(), action,
                     title_of(text), path, len(text.split()))
    with open(log_path(), "a", encoding="utf-8") as f:
        f.write(json.dumps(entry.__dict__) + "\n")
    _trim_log()
    return entry


def _trim_log() -> None:
    path = log_path()
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.readlines()
    except OSError:
        return
    if len(lines) > LOG_LIMIT:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.writelines(lines[-LOG_LIMIT:])
        os.replace(tmp, path)


def read_log(query: str = "") -> list[LogEntry]:
    """Every entry in the Saved Notes Log, newest first."""
    _start_log()
    words = query.lower().split()
    entries = []
    try:
        with open(log_path(), encoding="utf-8") as f:
            for line in f:
                try:
                    d = json.loads(line)
                    e = LogEntry(float(d["stamp"]), str(d["action"]), str(d["title"]),
                                 str(d["path"]), int(d.get("words", 0)))
                except (ValueError, KeyError, TypeError):
                    continue
                hay = f"{e.what()} {e.title} {e.when()}".lower()
                if all(w in hay for w in words):
                    entries.append(e)
    except OSError:
        pass
    entries.reverse()
    return entries


def clear_log() -> None:
    """Empties the log. The notes themselves are not touched."""
    with open(log_path(), "w", encoding="utf-8"):
        pass


def join_text(existing: str, cursor: int, new: str) -> tuple[str, int]:
    """Insert dictated text at cursor with sensible spacing. Returns (text, new cursor)."""
    new = new.strip()
    if not new:
        return existing, cursor
    before, after = existing[:cursor], existing[cursor:]
    if before and not before[-1].isspace():
        new = " " + new
    end = cursor + len(new)
    if after and not after[0].isspace():
        new = new + " "
    return before + new + after, end


# ---------------------------------------------------------------- speech

def whisper_program() -> str | None:
    env = os.environ.get("VOICE_NOTES_WHISPER")
    if env:
        return env
    return shutil.which("whisper-cli")


def model_path(name: str) -> str:
    return os.path.join(data_dir(), "models", f"ggml-{name}.bin")


def model_ready(name: str) -> bool:
    path = model_path(name)
    return os.path.exists(path) and os.path.getsize(path) > 10_000_000


def download_model(name: str, progress=None, url: str | None = None) -> str:
    """Download a speech model. progress(percent) is called every 10 percent."""
    path = model_path(name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    part = path + ".part"
    req = urllib.request.Request(url or MODEL_URL.format(name=name),
                                 headers={"User-Agent": "voice-notes"})
    with urllib.request.urlopen(req, timeout=60) as resp, open(part, "wb") as out:
        total = int(resp.headers.get("Content-Length") or 0)
        done, last = 0, -1
        while True:
            chunk = resp.read(1 << 16)
            if not chunk:
                break
            out.write(chunk)
            done += len(chunk)
            if total and progress:
                step = done * 10 // total
                if step != last:
                    last = step
                    progress(step * 10)
    if total and os.path.getsize(part) != total:
        os.remove(part)
        raise OSError("The download was cut short. Please try again.")
    os.replace(part, path)
    return path


_TAG = re.compile(r"\[[^\]]*\]|\([^)]*(music|blank|silence|noise|inaudible)[^)]*\)", re.I)


def clean_transcript(raw: str) -> str:
    lines = []
    for line in raw.splitlines():
        line = _TAG.sub("", line).strip()
        if line:
            lines.append(line)
    text = " ".join(lines)
    return re.sub(r"\s+", " ", text).strip()


def transcribe(wav: str, model: str, words_to_know: str = "") -> str:
    program = whisper_program()
    if not program:
        raise RuntimeError("Speech recognition (whisper-cli) is not installed.")
    if not model_ready(model):
        raise RuntimeError("The speech model is not downloaded yet.")
    threads = str(max(1, min(8, (os.cpu_count() or 2) - 1)))
    cmd = [program, "-m", model_path(model), "-f", wav, "-nt", "-np",
           "-l", "en", "-t", threads]
    if words_to_know.strip():
        cmd += ["--prompt", words_to_know.strip()]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    if result.returncode != 0:
        tail = (result.stderr or "").strip().splitlines()[-1:] or ["unknown error"]
        raise RuntimeError("Speech recognition failed: " + tail[0])
    return clean_transcript(result.stdout)


def wav_seconds(path: str) -> float:
    try:
        with wave.open(path) as w:
            return w.getnframes() / float(w.getframerate() or 1)
    except (OSError, wave.Error, EOFError):
        return 0.0


def append_wav(target: str, extra: str) -> None:
    """Add the sound in extra to the end of target (creating target if needed)."""
    if not os.path.exists(target):
        shutil.copyfile(extra, target)
        return
    with wave.open(target) as a, wave.open(extra) as b:
        if a.getparams()[:3] != b.getparams()[:3]:
            raise ValueError("The recordings have different formats.")
        params = a.getparams()
        data = a.readframes(a.getnframes()) + b.readframes(b.getnframes())
    tmp = target + ".joining"
    with wave.open(tmp, "wb") as out:
        out.setparams(params)
        out.writeframes(data)
    os.replace(tmp, target)


class Recorder:
    """Records the default microphone to a 16 kHz mono WAV file.

    Only ever stops the one process it started itself.
    """

    def __init__(self):
        self.proc: subprocess.Popen | None = None
        self.path = ""
        self.started = 0.0

    @staticmethod
    def command(path: str) -> list[str]:
        if shutil.which("pw-record"):
            return ["pw-record", "--rate", "16000", "--channels", "1",
                    "--format", "s16", path]
        if shutil.which("parecord"):
            return ["parecord", "--rate=16000", "--channels=1",
                    "--format=s16le", "--file-format=wav", path]
        if shutil.which("arecord"):
            return ["arecord", "-q", "-f", "S16_LE", "-r", "16000", "-c", "1", path]
        raise RuntimeError("No recording program found (pw-record, parecord or arecord).")

    @property
    def recording(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self, path: str) -> None:
        if self.recording:
            return
        self.path = path
        self.proc = subprocess.Popen(self.command(path), stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.started = time.time()
        time.sleep(0.15)
        if self.proc.poll() is not None:
            err = (self.proc.stderr.read() or b"").decode(errors="replace").strip()
            self.proc = None
            raise RuntimeError("Could not start the microphone. " + err[-200:])

    def stop(self) -> str:
        proc, self.proc = self.proc, None
        if proc is None:
            return self.path
        if proc.poll() is None:
            proc.send_signal(signal.SIGINT)
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait(timeout=5)
        return self.path


# ---------------------------------------------------------------- sounds and speech

def make_tone(path: str, notes: list[tuple[float, float]], volume: float = 0.25) -> str:
    """Write a short WAV of (frequency, seconds) notes. Uncompressed, 48 kHz 24-bit."""
    rate = 48000
    frames = bytearray()
    for freq, secs in notes:
        count = int(rate * secs)
        fade = max(1, int(rate * 0.01))
        for i in range(count):
            env = min(1.0, i / fade, (count - i) / fade)
            value = int(volume * env * 8388607 * math.sin(2 * math.pi * freq * i / rate))
            frames += struct.pack("<i", value)[:3]
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(3)
        w.setframerate(rate)
        w.writeframes(bytes(frames))
    return path


TONES = {
    "start": [(660, 0.08), (990, 0.12)],
    "stop": [(990, 0.08), (660, 0.12)],
    "error": [(300, 0.25)],
}


def tone_path(kind: str) -> str:
    folder = os.path.join(data_dir(), "sounds")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{kind}.wav")
    if not os.path.exists(path):
        make_tone(path, TONES[kind])
    return path


def play_tone(kind: str, wait: bool = False) -> None:
    if os.environ.get("VOICE_NOTES_QUIET"):
        return
    player = shutil.which("pw-play") or shutil.which("paplay") or shutil.which("aplay")
    if not player:
        return
    proc = subprocess.Popen([player, tone_path(kind)], stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
    if wait:
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            pass


def speak(message: str) -> None:
    """Say a short message through speech-dispatcher, like Sona's own alerts."""
    if os.environ.get("VOICE_NOTES_QUIET"):
        return
    if shutil.which("spd-say"):
        subprocess.Popen(["spd-say", "--", message], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)


def sentences(text: str, longest: int = 300) -> list[str]:
    """Splits a note into short pieces to read aloud one after another, so
    reading can stop between them without cutting off anyone else's speech."""
    pieces = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        current = ""
        for word in line.split():
            current = f"{current} {word}" if current else word
            if word[-1] in ".!?" or len(current) >= longest:
                pieces.append(current)
                current = ""
        if current:
            pieces.append(current)
    return pieces


def speak_and_wait(message: str) -> None:
    """Says one piece and returns when it has been said."""
    if os.environ.get("VOICE_NOTES_QUIET") or not shutil.which("spd-say"):
        return
    subprocess.run(["spd-say", "-w", "--", message], stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL)
