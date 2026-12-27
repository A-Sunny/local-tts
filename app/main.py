"""Local Voice Studio: start the local server and open the page.

    python3 app/main.py [--port 7870] [--no-browser]

Started for the user by ./start.sh.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

# The script's own folder has to be on the import path when it is started by
# its file name rather than as a module.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import brand  # noqa: E402
import omni_engine  # noqa: E402
import paths  # noqa: E402
import server  # noqa: E402
import store  # noqa: E402
import updater  # noqa: E402

FIRST_PORT = 7870


def _ping(port: int) -> dict | None:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=2) as r:
            info = json.loads(r.read().decode("utf-8"))
        return info if isinstance(info, dict) and info.get("app") == brand.NAME else None
    except (OSError, ValueError):
        return None


def _stop_other(port: int) -> bool:
    """Stop an older copy of the app listening on `port`, so this one can take its place."""
    info = _ping(port) or {}
    pid = info.get("pid")
    if not pid:
        # a copy from before pings carried a pid: find it by its command line
        for proc in Path("/proc").iterdir():
            if not proc.name.isdigit() or int(proc.name) == os.getpid():
                continue
            try:
                cmd = (proc / "cmdline").read_bytes().decode("utf-8", "replace")
            except OSError:
                continue
            if "app/main.py" in cmd:
                pid = int(proc.name)
                break
    if not pid or int(pid) == os.getpid():
        return False
    try:
        os.kill(int(pid), signal.SIGTERM)
    except OSError:
        return False
    for _ in range(40):
        time.sleep(0.1)
        if not _ping(port):
            return True
    return False


def _firewall_blocks(port: int) -> str:
    """A hint when a firewall is on and may be blocking the port; empty when none is."""
    try:
        if "ENABLED=yes" in Path("/etc/ufw/ufw.conf").read_text(encoding="utf-8", errors="replace"):
            return f"  A firewall (ufw) is on. If other devices cannot connect:  sudo ufw allow {port}/tcp"
    except OSError:
        pass
    if Path("/run/firewalld").exists():
        return f"  A firewall (firewalld) is on. If other devices cannot connect:  sudo firewall-cmd --add-port={port}/tcp"
    return ""


def main() -> int:
    ap = argparse.ArgumentParser(description=f"{brand.NAME}. {brand.CREDIT}.")
    ap.add_argument("--port", type=int, default=FIRST_PORT)
    ap.add_argument("--host", default=None, help="address to listen on (default: from Settings, LAN on)")
    ap.add_argument("--lan", action="store_true", help="let phones and other devices on your network use the app (and remember it)")
    ap.add_argument("--no-browser", action="store_true", help="do not open the page")
    args = ap.parse_args()

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    print(brand.banner())
    paths.ensure()

    # The short commit (or the version) this process runs. An older copy still
    # listening on the port is stopped and replaced, so a new version is never
    # left half-loaded behind an old server.
    build = updater.status(paths.ROOT).get("commit") or brand.VERSION
    server.BUILD = build
    if args.host:
        host = args.host
    elif args.lan:
        host = "0.0.0.0"
        store.update(paths.CONFIG, {}, lambda c: {**c, "lan": True})  # remembered: Settings shows it on
    else:
        host = "0.0.0.0" if server.config().get("lan", True) else "127.0.0.1"  # LAN on by default
    server.LAN = host not in ("127.0.0.1", "localhost", "::1")
    server.HOST = host

    httpd = None
    for port in range(args.port, args.port + 20):
        running = _ping(port)
        if running:
            same_build = running.get("build") == build
            same_mode = bool(running.get("lan")) == server.LAN and running.get("host", "127.0.0.1") == host
            if same_build and same_mode:
                print(f"\n  Already running. Opening http://127.0.0.1:{port}/")
                if not args.no_browser:
                    webbrowser.open(f"http://127.0.0.1:{port}/")
                return 0
            why = "new build" if not same_build else ("now shared on the network" if server.LAN else "no longer shared on the network")
            if not _stop_other(port):
                continue  # something else is holding this port
            print(f"\n  Restarting the running copy ({why}).")
        try:
            httpd = server.make_server(port, host)
            break
        except OSError:
            continue
    if httpd is None:
        print("\n  Could not find a free port to listen on. Close other local servers and start again.")
        return 1

    def _restart() -> None:
        """Replace this process with a fresh copy of the app, after an update."""
        try:
            httpd.server_close()
        except OSError:
            pass
        omni_engine.stop()
        for stream in (sys.stdout, sys.stderr):
            try:
                stream.flush()
            except (OSError, ValueError):
                pass
        try:
            os.execv(sys.executable, [sys.executable, *sys.argv])
        except OSError as e:  # cannot happen in practice; say so plainly if it does
            print(f"\n  Could not restart automatically ({e}). Close this window and run ./start.sh again.\n")
            os._exit(1)

    server.RESTART = _restart

    threading.Thread(target=server.scan_hardware, daemon=True, name="hardware").start()
    url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    print(f"\n  The app is open at  {url}")
    if server.LAN:
        port = httpd.server_address[1]
        addresses = server.lan_addresses()
        for address in addresses:
            print(f"  On your local network:  http://{address}:{port}/")
        if not addresses:
            print("  No network address was found; is this PC connected to Wi-Fi or a router?")
        print("  While it runs, any device on the same network can open the app.")
        hint = _firewall_blocks(port)
        if hint:
            print(hint)
    print("  Keep this window open while you use it. Press Ctrl+C or close it to stop the app.\n")
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        omni_engine.stop()
    return 0


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)  # leave at once: a download thread must not keep the window open
