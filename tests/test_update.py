"""Updating in place from a git remote, on real (temporary) git repositories.

    python3 -m unittest discover tests
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
os.environ.setdefault("LOCAL_VOICE_STUDIO_DATA", tempfile.mkdtemp(prefix="lvs-test-"))

import updater  # noqa: E402


def git(cwd: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(cwd), "-c", "user.name=Test", "-c", "user.email=test@example.com", *args],
        capture_output=True, text=True,
    )
    if done.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {done.stderr}")
    return done.stdout.strip()


class Update(unittest.TestCase):
    def setUp(self):
        self.box = Path(tempfile.mkdtemp(prefix="lvs-update-"))
        self.addCleanup(shutil.rmtree, self.box, True)
        self.origin = self.box / "origin.git"
        git(self.box, "init", "--bare", "-b", "main", str(self.origin))
        self.seed = self.box / "seed"
        git(self.box, "clone", str(self.origin), str(self.seed))
        (self.seed / "app.txt").write_text("one\n", encoding="utf-8")
        git(self.seed, "add", "-A")
        git(self.seed, "commit", "-m", "first")
        git(self.seed, "push", "-u", "origin", "main")
        self.app = self.box / "app"
        git(self.box, "clone", str(self.origin), str(self.app))

    def new_commit(self, text: str) -> None:
        (self.seed / "app.txt").write_text(text, encoding="utf-8")
        git(self.seed, "add", "-A")
        git(self.seed, "commit", "-m", "second")
        git(self.seed, "push", "origin", "main")

    def test_a_fresh_clone_is_up_to_date(self):
        s = updater.status(self.app)
        self.assertTrue(s["git"])
        self.assertEqual((s["behind"], s["dirty"]), (0, False))
        self.assertTrue(s["commit"])
        c = updater.check(self.app)
        self.assertEqual((c["behind"], c["error"], c["checked"]), (0, "", True))
        r = updater.apply(self.app)
        self.assertTrue(r["ok"])
        self.assertFalse(r["updated"])
        self.assertIn("up to date", r["message"])

    def test_a_new_commit_on_the_remote_is_seen_and_pulled(self):
        self.new_commit("two\n")
        c = updater.check(self.app)
        self.assertEqual((c["behind"], c["error"]), (1, ""))
        r = updater.apply(self.app)
        self.assertTrue(r["ok"] and r["updated"])
        self.assertNotEqual(r["before"], r["after"])
        self.assertEqual((self.app / "app.txt").read_text(encoding="utf-8"), "two\n")
        self.assertFalse(updater.apply(self.app)["updated"])

    def test_local_changes_are_not_thrown_away(self):
        self.new_commit("two\n")
        (self.app / "app.txt").write_text("my edit\n", encoding="utf-8")
        self.assertTrue(updater.status(self.app)["dirty"])
        r = updater.apply(self.app)
        self.assertFalse(r["ok"])
        self.assertIn("local changes", r["message"])
        self.assertEqual((self.app / "app.txt").read_text(encoding="utf-8"), "my edit\n")

    def test_data_folder_is_never_touched(self):
        self.new_commit("two\n")
        data = self.app / "data"
        (data / "models").mkdir(parents=True)
        (data / "models" / "model.bin").write_bytes(b"model")
        r = updater.apply(self.app)
        self.assertTrue(r["updated"])
        self.assertEqual((data / "models" / "model.bin").read_bytes(), b"model")

    def test_a_folder_that_is_not_a_git_clone_says_so(self):
        plain = self.box / "plain"
        plain.mkdir()
        self.assertFalse(updater.status(plain)["git"])
        r = updater.apply(plain)
        self.assertFalse(r["ok"])
        self.assertIn("not installed with git", r["message"])

    def test_a_remote_that_cannot_be_reached_is_reported_not_raised(self):
        git(self.app, "remote", "set-url", "origin", str(self.box / "missing.git"))
        c = updater.check(self.app)
        self.assertIn("Could not reach", c["error"])
        r = updater.apply(self.app)
        self.assertFalse(r["ok"])
        self.assertIn("Could not reach", r["message"])


if __name__ == "__main__":
    unittest.main()
