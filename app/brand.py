"""The name and the tagline. Every screen, banner and page takes them from here."""

NAME = "Local Voice Studio"
VERSION = "2.0.0"
CREDIT = "Offline voice cloning studio for Linux"
TAGLINE = "Runs on this PC. Nothing leaves it."


def banner() -> str:
    line = "=" * 62
    return f"{line}\n  {NAME}  v{VERSION}\n  {CREDIT}\n{line}"
