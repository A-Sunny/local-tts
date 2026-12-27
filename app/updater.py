"""Updating the app in place from its git remote.

The app is a git clone. "Check" asks the remote whether there is something
newer; "Update" pulls it, fast-forward only, so local edits are never thrown
away. Models, voices, clips and settings live in data/, which git ignores:
updating never touches them.

Every git call is passed `safe.directory` for this folder, so a repository
that belongs to another user (a drive mounted with different permissions)
still works without changing the user's git settings.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import paths

TIMEOUT = 90


def _git(root: Path, *args: str, timeout: float = TIMEOUT) -> tuple[int, str, str]:
    cmd = ["git", "-C", str(root), "-c", f"safe.directory={root}", "-c", "core.pager=cat", *args]
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
    except FileNotFoundError:
        return 127, "", "git is not installed"
    except subprocess.TimeoutExpired:
        return 124, "", "git took too long to answer"
    return done.returncode, done.stdout.strip(), done.stderr.strip()


def is_repo(root: Path | None = None) -> bool:
    return (Path(root or paths.ROOT) / ".git").exists()


def status(root: Path | None = None) -> dict:
    """What this copy is, from local information only (no network)."""
    root = Path(root or paths.ROOT)
    found = {"git": False, "commit": "", "branch": "", "dirty": False, "behind": 0, "ahead": 0, "upstream": "", "checked": False, "error": ""}
    if not is_repo(root):
        return found
    found["git"] = True
    code, out, _ = _git(root, "rev-parse", "--short", "HEAD")
    if code == 0:
        found["commit"] = out
    code, out, _ = _git(root, "rev-parse", "--abbrev-ref", "HEAD")
    if code == 0:
        found["branch"] = out
    code, out, _ = _git(root, "status", "--porcelain", "--untracked-files=no")
    found["dirty"] = code == 0 and bool(out)
    code, up, _ = _git(root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if code == 0 and up:
        found["upstream"] = up
        code, out, _ = _git(root, "rev-list", "--count", f"HEAD..{up}")
        if code == 0 and out.isdigit():
            found["behind"] = int(out)
        code, out, _ = _git(root, "rev-list", "--count", f"{up}..HEAD")
        if code == 0 and out.isdigit():
            found["ahead"] = int(out)
    return found


def check(root: Path | None = None) -> dict:
    """Ask the remote for news, then say how far behind this copy is."""
    root = Path(root or paths.ROOT)
    found = status(root)
    if not found["git"]:
        found["error"] = "This copy was not installed with git, so it cannot update itself."
        return found
    if not found["upstream"]:
        found["error"] = "This clone has no upstream branch set, so there is nothing to compare with."
        return found
    remote = found["upstream"].split("/", 1)[0]
    code, _, err = _git(root, "fetch", "--quiet", remote)
    if code != 0:
        last = err.splitlines()[-1][:140] if err else ""
        found["error"] = "Could not reach the update server. Check the internet connection." + (f" ({last})" if last else "")
        return found
    found = status(root)
    found["checked"] = True
    return found


def apply(root: Path | None = None) -> dict:
    """Fetch and fast-forward to the newest commit. Never touches data/ or local edits."""
    root = Path(root or paths.ROOT)
    before = status(root)
    if not before["git"]:
        return {"ok": False, "updated": False, "before": "", "after": "", "message": "This copy was not installed with git, so it cannot update itself."}
    if before["dirty"]:
        return {"ok": False, "updated": False, "before": before["commit"], "after": before["commit"],
                "message": "This copy has local changes, so it was left alone. Commit or undo them first."}  # fmt: skip
    found = check(root)
    if found["error"]:
        return {"ok": False, "updated": False, "before": before["commit"], "after": before["commit"], "message": found["error"]}
    if found["behind"] == 0:
        return {"ok": True, "updated": False, "before": before["commit"], "after": before["commit"], "message": "Already up to date."}
    code, out, err = _git(root, "merge", "--ff-only", found["upstream"])
    after = status(root)
    if code != 0:
        last = (err or out or "The update could not be applied.").splitlines()[-1][:200]
        return {"ok": False, "updated": False, "before": before["commit"], "after": after["commit"], "message": last}
    return {"ok": True, "updated": after["commit"] != before["commit"], "before": before["commit"], "after": after["commit"],
            "message": f"Updated {before['commit']} → {after['commit']}." if after["commit"] != before["commit"] else "Already up to date."}  # fmt: skip
