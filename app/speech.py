"""From a script to one clip: cut the text into pieces, speak each, join them."""

from __future__ import annotations

import re
import secrets
import shutil
import time
import unicodedata
import wave
from pathlib import Path

import engines
import languages
import paths
import store
import voices
from catalog import MODELS, PIECE_CHARS, RUNTIMES
from jobs import UserError

# Sentence enders and softer breaks, in every script the models speak (written
# as code points so this file stays plain ASCII): the danda and double danda,
# the Chinese and Japanese full stop, question and exclamation marks, the
# Arabic question mark, the Urdu full stop, and the Burmese, Khmer, Ethiopic
# and Armenian full stops.
_ENDERS = ".!?" + "".join(chr(c) for c in (0x0964, 0x0965, 0x3002, 0xFF01, 0xFF1F, 0x061F, 0x06D4, 0x104B, 0x17D4, 0x1362, 0x0589))
_SOFT = ",;:" + "".join(chr(c) for c in (0x2014, 0x060C, 0x061B, 0x3001, 0xFF0C, 0xFF1B, 0xFF1A))
# In a script without spaces 250 characters would be a minute of speech in one
# go, four times what the models were measured with.
DENSE_PIECE_CHARS = 70
GAP_SECONDS = 0.25
MAX_SCRIPT = 20000
HISTORY_KEEP = 500


def split_script(text: str, limit: int = PIECE_CHARS) -> list[str]:
    """Pieces of at most `limit` characters, cut at sentence ends where possible.

    A new line always ends a sentence. A single sentence longer than the
    limit is cut at a comma, and only as a last resort between two words.
    """
    sentences: list[str] = []
    for line in text.replace("\r", "\n").split("\n"):
        line = " ".join(line.split())
        current = ""
        for ch in line:
            current += ch
            if ch in _ENDERS:
                sentences.append(current.strip())
                current = ""
        if current.strip():
            sentences.append(current.strip())

    def cut_long(s: str) -> list[str]:
        out = []
        while len(s) > limit:
            window = s[:limit]
            at = max(window.rfind(c) for c in _SOFT)
            if at < limit // 3:
                at = window.rfind(" ")
            if at < limit // 3:
                at = limit - 1
            out.append(s[: at + 1].strip())
            s = s[at + 1 :].strip()
        if s:
            out.append(s)
        return out

    pieces, buf = [], ""
    for s in (part for sentence in sentences for part in cut_long(sentence)):
        if not re.search(r"\w", s):
            continue  # nothing to say in a row of dots
        if buf and len(buf) + 1 + len(s) > limit:
            pieces.append(buf)
            buf = s
        else:
            buf = (buf + " " + s).strip()
    if buf:
        pieces.append(buf)
    return pieces


def piece_chars(language: str) -> int:
    """How long a piece of text may be, so that it is about 15 seconds when spoken."""
    return DENSE_PIECE_CHARS if language in languages.DENSE else PIECE_CHARS


def join_wavs(parts: list[Path], out: Path, gap: float = GAP_SECONDS) -> float:
    """Join clips of the same format with a short pause between. Returns the length in seconds."""
    with wave.open(str(parts[0]), "rb") as first:
        params = first.getparams()
    silence = bytes(int(params.framerate * gap) * params.nchannels * params.sampwidth)
    frames = 0
    with wave.open(str(out), "wb") as w:
        w.setnchannels(params.nchannels)
        w.setsampwidth(params.sampwidth)
        w.setframerate(params.framerate)
        for n, part in enumerate(parts):
            with wave.open(str(part), "rb") as r:
                if (r.getnchannels(), r.getsampwidth(), r.getframerate()) != (params.nchannels, params.sampwidth, params.framerate):
                    raise UserError("The engine changed its audio format between pieces; the clip could not be joined.")
                data = r.readframes(r.getnframes())
            if n:
                w.writeframes(silence)
                frames += len(silence) // (params.nchannels * params.sampwidth)
            w.writeframes(data)
            frames += len(data) // (params.nchannels * params.sampwidth)
    return frames / float(params.framerate)


def history() -> list[dict]:
    return store.read(paths.HISTORY, [])


def _clip_entry(clip_id: str) -> dict | None:
    return next((c for c in history() if c["id"] == clip_id), None)


def clip_path(clip_id: str) -> Path | None:
    """Where a clip's WAV is: in its chat's own folder, or in outputs/ for clips
    made before chat folders existed."""
    if not re.fullmatch(r"[0-9a-z-]{8,40}", clip_id):
        return None
    entry = _clip_entry(clip_id)
    candidates = []
    if entry and entry.get("chat") and re.fullmatch(r"[0-9a-f]{8}", entry["chat"]):
        folder = paths.OUTPUTS / entry["chat"]
        if entry.get("file"):
            candidates.append(folder / entry["file"])
        candidates.append(folder / f"{clip_id}.wav")
    candidates.append(paths.OUTPUTS / f"{clip_id}.wav")
    return next((p for p in candidates if p.exists()), None)


def delete_clip(clip_id: str) -> None:
    entry = _clip_entry(clip_id)
    p = clip_path(clip_id)
    if p:
        p.unlink(missing_ok=True)
        try:
            p.parent.rmdir()  # the chat folder goes with its last clip
        except OSError:
            pass
    store.update(paths.HISTORY, [], lambda items: [c for c in items if c["id"] != clip_id])


def _file_safe(text: str) -> str:
    """A name that is safe as a file name on Linux, macOS and Windows, without its extension."""
    safe = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", text or "")
    return " ".join(safe.split())[:80].strip(" .") or "clip"


def _free_file(folder: Path, stem: str, keep: Path | None = None) -> str:
    """A file name in `folder` that nothing else is using (`keep` may keep its own name)."""
    name, n = stem + ".wav", 2
    while (folder / name).exists() and (keep is None or (folder / name) != keep):
        name = f"{stem} ({n}).wav"
        n += 1
    return name


def rename_clip(clip_id: str, name: str) -> None:
    clean = " ".join(re.sub(r"[\x00-\x1f<>]", "", name or "").split())[:60]
    entry = _clip_entry(clip_id)
    if entry is None:
        raise UserError("That clip was not found.")
    new_file = entry.get("file", "")
    if entry.get("chat") and entry.get("file") and re.fullmatch(r"[0-9a-f]{8}", entry["chat"]):
        folder = paths.OUTPUTS / entry["chat"]
        old = folder / entry["file"]
        if old.exists():
            wanted = _free_file(folder, _file_safe(clean), keep=old)
            if wanted != entry["file"]:
                old.replace(folder / wanted)
            new_file = wanted

    def change(items: list) -> list:
        for c in items:
            if c["id"] == clip_id:
                c["name"] = clean
                if new_file:
                    c["file"] = new_file
        return items

    store.update(paths.HISTORY, [], change)


def clip_label(number: int, text: str, words: int = 4) -> str:
    """The default name of a clip: its number in the chat and the first few words, e.g. "01. this is a test"."""
    parts = re.sub(r"[\x00-\x1f<>]", " ", text or "").split()
    tail = " ".join(parts[:words])[:44].strip()
    return f"{number:02d}. {tail}" if tail else f"{number:02d}. clip"


def download_name(clip: dict) -> str:
    """The clip's name as a file name ("01. this is a test.wav"), or for clips
    without one, the first words of the script. Letters, digits and combining
    marks are kept: dropping the marks would strip the vowel signs out of the
    words."""
    if clip.get("file"):
        return clip["file"]
    name = (clip.get("name") or "").strip()
    if name:
        return f"{_file_safe(name)}.wav"
    kept = "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in clip.get("text", ""))
    slug = "-".join(kept.split()[:6])[:48] or "voice"
    return f"{slug}-{clip['id'][-6:]}.wav"


def generate(job, text: str, voice_id: str, model_id: str, language: str, chat_id: str = "") -> dict:
    text = text.strip()
    if not text:
        raise UserError("Write something to say first.")
    if len(text) > MAX_SCRIPT:
        raise UserError(f"This script is {len(text):,} characters long. Make it shorter than {MAX_SCRIPT:,}, or do it in two parts.")
    if model_id not in MODELS or not engines.model_ready(model_id):
        raise UserError("That model is not installed. Install it on the Models page.")
    voice = voices.path_of(voice_id) if voice_id else None
    if voice_id and voice is None:
        raise UserError("That voice was not found. Pick another voice.")
    entry = engines.installed()["models"][model_id]
    rt = engines.best_ready_runtime(model_id, entry["runtime"])
    if rt != entry.get("runtime"):
        def update_entry(data: dict) -> dict:
            data.setdefault("models", {}).setdefault(model_id, {})["runtime"] = rt
            return data
        store.update(paths.INSTALLED, {}, update_entry)
    pieces = split_script(text, piece_chars(language))
    if not pieces:
        raise UserError("There are no words in this script.")

    clip_id = time.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(3)
    work = paths.DOWNLOADS / f"job-{clip_id}"
    work.mkdir(parents=True, exist_ok=True)
    started, parts, worked = time.time(), [], 0.0
    try:
        for n, piece in enumerate(pieces):
            words = f"Speaking part {n + 1} of {len(pieces)}" if len(pieces) > 1 else "Speaking"
            job.report(n / len(pieces), words)
            part = work / f"{n:04d}.wav"
            made = engines.speak(rt, model_id, piece, part, voice, language, job.cancelled, status=lambda say, words=words: job.report(detail=say or words))
            # "work" leaves out a model's one-time start, where the engine reports it.
            worked += made.get("work") or made["seconds"]
            parts.append(part)
        job.report(0.99, "Joining the parts" if len(parts) > 1 else "Saving")
        folder = paths.OUTPUTS / chat_id if chat_id else paths.OUTPUTS
        folder.mkdir(parents=True, exist_ok=True)
        label = clip_label(sum(1 for c in history() if c.get("chat", "") == (chat_id or "")) + 1, text)
        filename = _free_file(folder, _file_safe(label))
        out = folder / filename
        if len(parts) == 1:
            shutil.copyfile(parts[0], out)
            audio = engines.wav_seconds(out)
        else:
            audio = join_wavs(parts, out)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    took = time.time() - started
    clip = {
        "id": clip_id,
        "text": text,
        "voice_id": voice_id or "",
        "voice": voices.name_of(voice_id) if voice_id else "No voice (model's own)",
        "model": model_id,
        "model_name": MODELS[model_id]["name"],
        "runtime": rt,
        "device": RUNTIMES[rt]["backend"],
        "language": language,
        "language_name": languages.name(language),
        "seconds": round(took, 1),
        "audio": round(audio, 1),
        "pieces": len(pieces),
        "created": time.strftime("%Y-%m-%d %H:%M"),
        "chat": chat_id or "",
        "name": label,
        "file": filename if chat_id else "",
    }

    def add(items: list) -> list:
        items.insert(0, clip)
        for old in items[HISTORY_KEEP:]:
            (paths.OUTPUTS / f"{old['id']}.wav").unlink(missing_ok=True)
        return items[:HISTORY_KEEP]

    store.update(paths.HISTORY, [], add)
    # What this PC really does, for the Models page: a running average of recent clips.
    if audio >= 2:
        def note(data: dict) -> dict:
            m = data.setdefault("models", {}).get(model_id)
            if m:
                now = worked / audio * 10
                m["per10"] = round(now if not m.get("per10") else m["per10"] * 0.6 + now * 0.4, 1)
            return data

        store.update(paths.INSTALLED, {}, note)
    return {"clip": clip}
