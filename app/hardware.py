"""What this PC has: processor, memory, graphics cards.

Read once at start and again when the user asks. Nothing here loads a model
or touches the graphics card; it only reads what Linux reports in /proc and
/sys, and asks lspci, nvidia-smi and Vulkan's own files.
"""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

_VIRTUAL = ("microsoft basic", "microsoft remote", "parsec", "virtual", "citrix", "vmware", "qxl", "virtio", "bochs", "cirrus",
            "displaylink", "spacedesk", "llvmpipe", "simpledrm", "aspeed", "matrox", "parallels", "vbox")  # fmt: skip
_PCI_CLASS = {"0300": "vga", "0302": "3d", "0380": "display"}
_VENDOR_NAMES = {"10de": "NVIDIA Corporation", "1002": "AMD/ATI", "8086": "Intel Corporation", "102b": "Matrox", "1a03": "ASPEED"}
_PCI_LINE = re.compile(
    r"^([0-9a-f]{4}:[\da-f]{2}:[\da-f]{2}\.\d)\s+"
    r"(?:VGA compatible controller|3D controller|Display controller)\s*(?:\[([0-9a-f]{4})\])?:\s*"
    r"(.+?)\s*\[([0-9a-f]{4}):([0-9a-f]{4})\]",
    re.IGNORECASE,
)


def _cpu_name() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace").splitlines():
            if line.lower().startswith("model name"):
                return " ".join(line.split(":", 1)[1].split())
    except OSError:
        pass
    return platform.processor() or platform.machine() or "Unknown processor"


def _cpu_flags() -> set[str]:
    try:
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace").splitlines():
            if line.lower().startswith("flags"):
                return set(line.split(":", 1)[1].split())
    except OSError:
        pass
    return set()


def _meminfo(field: str) -> int:
    """A field of /proc/meminfo in bytes; 0 when it cannot be read."""
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith(field + ":"):
                return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    return 0


def _ram_gb(free: bool = False) -> float:
    """The PC's memory in GB; with free=True, how much of it nothing is using right now."""
    size = _meminfo("MemAvailable" if free else "MemTotal")
    return round(size / 1024**3, 1) if size else 0.0


def free_ram_gb() -> float:
    """Memory nothing is using right now, in GB. 0.0 when it cannot be read."""
    return _ram_gb(free=True)


def _run(cmd: list[str], timeout: float = 20) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _lspci_gpus() -> list[dict]:
    """The graphics adapters on the PCI bus, by slot and name. Uses lspci when it is installed."""
    found: list[dict] = []
    out = _run(["lspci", "-Dnn"])
    for line in out.splitlines():
        m = _PCI_LINE.match(line.strip())
        if not m:
            continue
        slot, cls, name, vendor_id, device_id = m.groups()
        if cls and cls.lower() not in _PCI_CLASS:
            continue
        found.append({"slot": slot, "name": name.strip(), "vendor_id": vendor_id.lower(), "device_id": device_id.lower()})
    if found or out:
        return found
    # No lspci: read the same facts from sysfs. Names are then only the vendor's.
    for dev in sorted(Path("/sys/bus/pci/devices").glob("*")):
        try:
            cls = (dev / "class").read_text().strip().lower().replace("0x", "")[:4]
            vendor_id = (dev / "vendor").read_text().strip().lower().replace("0x", "")
            device_id = (dev / "device").read_text().strip().lower().replace("0x", "")
        except OSError:
            continue
        if cls not in _PCI_CLASS:
            continue
        name = _VENDOR_NAMES.get(vendor_id, "Unknown graphics adapter")
        found.append({"slot": dev.name, "name": name, "vendor_id": vendor_id, "device_id": device_id})
    return found


def _bar_vram_gb(slot: str) -> float:
    """The largest prefetchable memory window of a card, in GB. A fallback for
    cards whose own driver does not report memory (Intel Arc, for one)."""
    best = 0.0
    for line in _run(["lspci", "-v", "-s", slot]).splitlines():
        if "prefetchable" not in line or "Memory at" not in line:
            continue
        m = re.search(r"\[size=(\d+)([KMGT])\]", line)
        if not m:
            continue
        scale = {"K": 1 / 1024**2, "M": 1 / 1024, "G": 1.0, "T": 1024.0}[m.group(2)]
        best = max(best, int(m.group(1)) * scale)
    return round(best, 1)


def _amd_vram_gb() -> dict[str, float]:
    """Dedicated graphics memory by PCI slot, from the amdgpu driver."""
    found: dict[str, float] = {}
    for card in Path("/sys/class/drm").glob("card[0-9]*"):
        if "-" in card.name:  # card0-DP-1 and the like are connectors, not cards
            continue
        try:
            size = int((card / "device" / "mem_info_vram_total").read_text().strip())
            slot = (card / "device").resolve().name
        except (OSError, ValueError):
            continue
        if size > 0:
            found[slot] = round(size / 1024**3, 1)
    return found


def _module_version(module: str) -> str:
    try:
        return Path(f"/sys/module/{module}/version").read_text().strip()
    except OSError:
        return platform.release()  # built into the kernel: the kernel's version is the driver's


def _nvidia() -> list[dict]:
    out = _run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"], timeout=20)
    cards = []
    for line in out.strip().splitlines():
        try:
            name, mem, driver = (x.strip() for x in line.split(","))
            cards.append({"name": name, "vram_gb": round(int(mem) / 1024, 1), "driver": driver})
        except ValueError:
            continue
    return cards


def vulkan_available() -> bool:
    """Is there a Vulkan loader and at least one installed driver (ICD)?"""
    loader = False
    for folder in ("/usr/lib/x86_64-linux-gnu", "/usr/lib64", "/usr/lib", "/lib/x86_64-linux-gnu"):
        if any(Path(folder).glob("libvulkan.so*")):
            loader = True
            break
    if not loader:
        return False
    for folder in ("/usr/share/vulkan/icd.d", "/etc/vulkan/icd.d", "/usr/local/share/vulkan/icd.d"):
        if any(Path(folder).glob("*.json")):
            return True
    return False


def vendor_of(name: str) -> str:
    n = name.lower()
    if any(w in n for w in ("nvidia", "geforce", "quadro", " rtx", " gtx", "tesla")) or n.startswith(("rtx", "gtx")):
        return "nvidia"
    if any(w in n for w in ("radeon", "amd", "advanced micro devices", "firepro")):
        return "amd"
    if any(w in n for w in ("intel", "iris", "arc(", "arc ")):
        return "intel"
    return "other"


def is_integrated(name: str) -> bool:
    """Graphics built into the processor: it shares the PC's RAM and is slow."""
    n = name.lower()
    if vendor_of(name) == "intel":
        return "arc" not in n or "arc graphics" in n  # "Arc A770" is a card, "Arc Graphics" sits in the CPU
    if vendor_of(name) == "amd":
        if "radeon(tm) graphics" in n or "vega" in n:
            return True
        if re.search(r"radeon\s+(?:graphics|\d{3}m)\b", n):  # "Radeon Graphics", "Radeon 680M", "Radeon 780M"
            return True
        # Processor code names whose graphics are built in, as lspci prints them.
        return any(w in n for w in ("renoir", "cezanne", "rembrandt", "raphael", "phoenix", "lucienne", "barcelo", "mendocino",
                                    "picasso", "dali", "stoney", "kabini", "kaveri", "carrizo", "wani"))  # fmt: skip
    return False


def _os_name() -> str:
    try:
        for line in Path("/etc/os-release").read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("PRETTY_NAME="):
                return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return f"{platform.system()} {platform.release()}"


def detect() -> dict:
    smi = _nvidia()
    amd_vram = _amd_vram_gb()
    gpus: list[dict] = []
    for card in _lspci_gpus():
        name = card["name"]
        if not name or any(v in name.lower() for v in _VIRTUAL):
            continue
        vendor = vendor_of(name)
        vram, driver = 0.0, ""
        if vendor == "nvidia":
            match = next((c for c in smi if c["name"].lower() in name.lower() or name.lower() in c["name"].lower()), None)
            if match:
                vram, driver = match["vram_gb"], match["driver"]
            elif len(smi) == 1 and len(gpus) == 0:
                vram, driver = smi[0]["vram_gb"], smi[0]["driver"]
        elif vendor == "amd":
            vram = amd_vram.get(card["slot"], 0.0)
            driver = _module_version("amdgpu")
        elif vendor == "intel":
            driver = _module_version("i915") or _module_version("xe")
        if vram <= 0:
            vram = _bar_vram_gb(card["slot"])
        gpus.append({"name": name, "vendor": vendor, "vram_gb": vram, "driver": driver, "integrated": is_integrated(name)})
    if not gpus and smi:  # the PCI listing failed; nvidia-smi alone still knows the NVIDIA cards
        gpus = [{"name": c["name"], "vendor": "nvidia", "vram_gb": c["vram_gb"], "driver": c["driver"], "integrated": False} for c in smi]
    gpus.sort(key=lambda g: (g["integrated"], -g["vram_gb"]))
    threads = os.cpu_count() or 1
    flags = _cpu_flags()
    try:
        free = round(shutil.disk_usage(Path(__file__).resolve().parents[1]).free / 1024**3, 1)
    except OSError:
        free = 0.0
    return {
        "os": _os_name(),
        "linux": True,
        "vulkan": vulkan_available(),
        "cpu": {"name": _cpu_name(), "threads": threads, "avx2": "avx2" in flags, "avx512": any(f.startswith("avx512") for f in flags)},
        "ram_gb": _ram_gb(),
        "gpus": gpus,
        "disk_free_gb": free,
    }


if __name__ == "__main__":
    json.dump(detect(), sys.stdout, indent=2)
