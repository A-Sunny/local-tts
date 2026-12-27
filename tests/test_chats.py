"""Chat windows and the per-chat clip folders.

    python3 -m unittest discover tests
"""

import os
import shutil
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
os.environ.setdefault("LOCAL_VOICE_STUDIO_DATA", tempfile.mkdtemp(prefix="lvs-test-"))

import chats  # noqa: E402
import engines  # noqa: E402
import hardware  # noqa: E402
import paths  # noqa: E402
import speech  # noqa: E402
import store  # noqa: E402
from jobs import Job  # noqa: E402


def tiny_wav(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(bytes(24000 * 2 // 2))


class Chats(unittest.TestCase):
    def setUp(self):
        paths.ensure()
        for f in (paths.CHATS, paths.HISTORY):
            for g in (f, f.with_suffix(f.suffix + ".bak"), f.with_suffix(f.suffix + ".corrupt")):
                g.unlink(missing_ok=True)
        shutil.rmtree(paths.OUTPUTS, ignore_errors=True)
        paths.OUTPUTS.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, paths.OUTPUTS, True)

    def test_the_first_chat_is_created_and_old_clips_are_adopted(self):
        paths.OUTPUTS.joinpath("20260101-000000-abcdef.wav").write_bytes(b"x")
        store.write(paths.HISTORY, [{"id": "20260101-000000-abcdef", "text": "old", "seconds": 1, "audio": 1}])
        items = chats.all_chats()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], "old")  # named after its first message
        self.assertEqual(speech.history()[0]["chat"], items[0]["id"])
        # the old flat file moved into the chat's own folder
        self.assertFalse(paths.OUTPUTS.joinpath("20260101-000000-abcdef.wav").exists())
        self.assertTrue((paths.OUTPUTS / items[0]["id"] / "20260101-000000-abcdef.wav").exists())

    def test_create_rename_and_delete(self):
        first = chats.all_chats()[0]
        self.assertEqual(first["title"], "")  # a fresh start is one blank "New chat"
        chats.rename(first["id"], "First chat")
        second = chats.create()
        self.assertEqual(second["title"], "")  # untitled until its first message
        chats.rename(second["id"], "  Morning  notes ")
        self.assertEqual(chats.get(second["id"])["title"], "Morning notes")
        chats.delete(second["id"])
        self.assertIsNone(chats.get(second["id"]))
        self.assertIsNotNone(chats.get(first["id"]))

    def test_a_second_new_chat_reuses_the_blank_one(self):
        chat = chats.create()
        self.assertEqual(chat["title"], "")
        self.assertEqual(chats.create()["id"], chat["id"])  # no second blank chat
        chats.auto_title(chat["id"], "First message here")
        self.assertNotEqual(chats.create()["id"], chat["id"])

    def test_an_untitled_chat_is_named_after_its_first_message_once(self):
        chat = chats.create()
        chats.auto_title(chat["id"], "Hello world, this is a test of the first message")
        self.assertEqual(chats.get(chat["id"])["title"], "Hello world, this is a test")
        chats.rename(chat["id"], "My own name")
        chats.auto_title(chat["id"], "Something else entirely")
        self.assertEqual(chats.get(chat["id"])["title"], "My own name")  # a chosen name stays

    def test_a_clip_is_saved_in_its_chats_folder_and_renamed(self):
        chat = chats.all_chats()[0]
        fake = lambda rt, model_id, piece, out, *a, **k: (tiny_wav(out), {"seconds": 0.5, "audio": 0.5})[1]
        with mock.patch.object(engines, "model_ready", lambda m: True), \
             mock.patch.object(engines, "installed", lambda: {"models": {"chatterbox": {"runtime": "vulkan"}}, "tried": {}}), \
             mock.patch.object(engines, "best_ready_runtime", lambda m, rt: rt), \
             mock.patch.object(engines, "speak", fake), \
             mock.patch.object(hardware, "free_ram_gb", lambda: 64.0):  # fmt: skip
            out = speech.generate(Job("speak", "test"), "Hello there.", "", "chatterbox", "en", chat["id"])
        clip = out["clip"]
        self.assertEqual(clip["chat"], chat["id"])
        self.assertEqual(clip["name"], "01. Hello there.")  # number + first few words
        self.assertEqual(clip["file"], "01. Hello there.wav")  # the file on disk has the same name
        saved = paths.OUTPUTS / chat["id"] / "01. Hello there.wav"
        self.assertTrue(saved.exists())
        self.assertEqual(speech.clip_path(clip["id"]), saved)

        speech.rename_clip(clip["id"], "Intro line")
        entry = next(c for c in speech.history() if c["id"] == clip["id"])
        self.assertEqual(entry["name"], "Intro line")
        self.assertEqual(entry["file"], "Intro line.wav")
        self.assertEqual(speech.download_name(entry), "Intro line.wav")
        self.assertFalse(saved.exists())  # the file was renamed with the clip
        saved = paths.OUTPUTS / chat["id"] / "Intro line.wav"
        self.assertTrue(saved.exists())
        self.assertEqual(speech.clip_path(clip["id"]), saved)

        packed = chats.zip_of_chat(chat["id"])
        self.assertIsNotNone(packed)
        body, filename = packed
        self.assertEqual(filename, "chat.zip")  # an untitled chat packs as chat.zip
        import io
        import zipfile

        self.assertEqual(zipfile.ZipFile(io.BytesIO(body)).namelist(), ["Intro line.wav"])

        chats.delete(chat["id"])
        self.assertFalse(saved.exists())
        self.assertEqual(speech.history(), [])


if __name__ == "__main__":
    unittest.main()
