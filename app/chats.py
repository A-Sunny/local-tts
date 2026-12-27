"""Chat windows.

Each chat window has a title and its own clips: the WAV files of a chat are
kept in their own folder, data/outputs/<chat id>/. Deleting a chat deletes
its clips and its folder. Clips made before chat windows existed are put into
one chat the first time the list is read.
"""

from __future__ import annotations

import re
import secrets
import shutil
import time

import paths
import speech
import store
from jobs import UserError

MAX_TITLE = 60
_ID = re.compile(r"[0-9a-f]{8}")


def _clean(text: str, fallback: str = "") -> str:
    cleaned = " ".join(re.sub(r"[\x00-\x1f<>]", "", text or "").split())[:MAX_TITLE]
    return cleaned or fallback


def first_words(text: str, words: int = 6, chars: int = 48) -> str:
    """A chat title from the first few words of its first message."""
    parts = re.sub(r"[\x00-\x1f<>]", " ", text or "").split()
    return " ".join(parts[:words])[:chars].strip()


def all_chats() -> list[dict]:
    """Every chat window, oldest first. Creates the first one on a fresh start."""
    items = store.read(paths.CHATS, [])
    if items:
        return items
    history = speech.history()
    title = first_words(history[-1].get("text", "")) if history else ""  # oldest clip = first message
    chat = {"id": secrets.token_hex(4), "title": title, "created": time.strftime("%Y-%m-%d %H:%M")}
    if history:  # clips from before chat windows: give them a home
        folder = paths.OUTPUTS / chat["id"]
        folder.mkdir(parents=True, exist_ok=True)
        for clip in speech.history():
            if clip.get("chat"):
                continue
            flat = paths.OUTPUTS / f"{clip['id']}.wav"
            if flat.exists():
                flat.replace(folder / flat.name)  # the file moves into the chat's own folder

        def assign(entries: list) -> list:
            for clip in entries:
                if not clip.get("chat"):
                    clip["chat"] = chat["id"]
            return entries

        store.update(paths.HISTORY, [], assign)
    store.write(paths.CHATS, [chat])
    return [chat]


def get(chat_id: str) -> dict | None:
    return next((c for c in all_chats() if c["id"] == chat_id), None)


def create(title: str | None = None) -> dict:
    """A new chat. Without a title it stays untitled until its first message
    names it. An untitled chat with no clips is the one already waiting for a
    message, so it is handed back instead of opening a second blank chat."""
    items = all_chats()
    used = {clip.get("chat") for clip in speech.history()}
    for existing in items:
        if not existing.get("title") and existing["id"] not in used:
            return existing
    chat = {"id": secrets.token_hex(4), "title": _clean(title or ""), "created": time.strftime("%Y-%m-%d %H:%M")}
    store.update(paths.CHATS, [], lambda xs: xs + [chat])
    return chat


def auto_title(chat_id: str, text: str) -> None:
    """Name a chat after its first message, unless the user already gave it a name."""
    chat = get(chat_id)
    title = first_words(text)
    if not chat or chat.get("title") or not title:
        return
    rename(chat_id, title)


def rename(chat_id: str, title: str) -> None:
    if not get(chat_id):
        raise UserError("That chat was not found.")
    clean = _clean(title)
    if not clean:
        raise UserError("Write a name for this chat first.")

    def change(items: list) -> list:
        for c in items:
            if c["id"] == chat_id:
                c["title"] = clean
        return items

    store.update(paths.CHATS, [], change)


def delete(chat_id: str) -> None:
    if not get(chat_id):
        raise UserError("That chat was not found.")
    for clip in [c for c in speech.history() if c.get("chat") == chat_id]:
        speech.delete_clip(clip["id"])
    if _ID.fullmatch(chat_id):
        shutil.rmtree(paths.OUTPUTS / chat_id, ignore_errors=True)
    store.update(paths.CHATS, [], lambda items: [c for c in items if c["id"] != chat_id])


def zip_of_chat(chat_id: str) -> tuple[bytes, str] | None:
    """Every clip of a chat as one zip file, named after the clips. None when the chat has no clips."""
    chat = get(chat_id)
    if not chat:
        return None
    clips = [c for c in speech.history() if c.get("chat") == chat_id]
    if not clips:
        return None
    import io
    import zipfile

    buf = io.BytesIO()
    seen: dict[str, int] = {}
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as zf:
        for clip in clips:
            path = speech.clip_path(clip["id"])
            if not path:
                continue
            name = speech.download_name(clip)
            if name in seen:
                seen[name] += 1
                name = name[:-4] + f"-{seen[name]}.wav"
            else:
                seen[name] = 1
            zf.write(path, name)
    if not seen:
        return None
    safe = "".join(ch if ch.isalnum() or ch in " -_" else " " for ch in chat["title"]).strip() or "chat"
    return buf.getvalue(), f"{safe}.zip"
