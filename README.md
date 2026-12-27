# Local Voice Studio

An offline AI voice cloning and text-to-speech studio for **Linux Mint** (and other Ubuntu-based desktops).

Clone a voice from 5–10 seconds of audio and generate speech in many languages, all on your own computer. Nothing is uploaded: voices, scripts and clips stay in the app's `data` folder.

---

## Requirements

- **Linux Mint 21 or newer** (x86-64). Python **3.10+** is already installed on Mint.
- About **10 GB free disk** for the models you install (VoxCPM2 ~3 GB, Chatterbox ~2 GB, OmniVoice ~4 GB model + ~6 GB Python/PyTorch runtime).
- **For a graphics card (optional):** a working Vulkan driver.
  - NVIDIA: install the proprietary driver from *Driver Manager* (`nvidia-driver-580` or newer).
  - AMD / Intel: `sudo apt install mesa-vulkan-drivers libvulkan1` (usually already present).
  - Check with `vulkaninfo --summary` (install `vulkan-tools` if it is missing).
- No dedicated graphics card? The processor works too, about a minute for 10 seconds of voice.

---

## Quick start

```bash
cd local-voice-studio
./start.sh
```

Or double-click `start.sh` in the file manager and choose **Run in Terminal**. To add it to the application menu once:

```bash
./install-menu-entry.sh
```

The launcher starts a small local server and opens **http://127.0.0.1:7870/** in your browser. Keep the terminal window open while you use it; press `Ctrl+C` to stop.

On first start the app looks at the processor, memory and graphics card and recommends a model. Click **Install** on the Models page: the app downloads the engine and the model into its own `data/` folder, tests each way of running on your PC with a real sentence, and keeps the fastest one that works.

1. Install a model (Models page).
2. Record or upload a 5–10 second voice sample (Voices page). Record in the language and accent you want the clips to keep — the read-aloud prompt is in English (pick **Short**, **Medium** or **Long**), and the model copies your accent, tone and speed from that recording.
3. Write a script in the Studio chat and press the arrow. English is the default script language; other languages the installed model speaks can be picked next to it.

**Chats and clips:** each chat window keeps its own conversation and its own clips, saved in `data/outputs/<chat id>/`. Use **New chat** in the sidebar to start a fresh one; rename a chat from its title, rename a clip from **Rename** under its player, and collapse the sidebar with the button next to the logo. Eight colour themes are available in **Settings → Appearance**.

---

## Updating

Models, voices, clips and settings live in `data/`, which git ignores — updating never removes or overwrites them.

**From the app:** open **Settings → Updates**, press **Check for updates**, then **Update now** and **Restart now** if something new was found. (The app must have been installed with `git clone` for this.)

**From the terminal:**

```bash
./update.sh            # git pull --ff-only, then tells you to start the app
./update.sh --start    # pull, then start the app
```

If you update by hand, run `git pull --ff-only` inside the app folder. Do not run `git clean -fdx`: that would delete `data/` as well.

---

## Use from another device (phone, tablet, another PC)

**LAN access is on by default.** Just start the app (`./start.sh`, or double-click it): the terminal prints the address to open on the other device, e.g. `On your local network:  http://192.168.1.20:7870/`. Open it in that device's browser (same Wi-Fi/router).

- If a firewall is on: `sudo ufw allow 7870/tcp`.
- While it runs, any device on your network can use the app.
- **Turn it off / on** in **Settings → Local network** (the app restarts to apply). The choice is remembered for the next start.
- `./start.sh --lan` turns it on and remembers it; `./start.sh --host 192.168.1.20` listens on one address only.

---

## How it runs

- **Chatterbox and VoxCPM2** run on the audio.cpp engine (`audiocpp_cli`): the **Vulkan** build on any graphics card (NVIDIA, AMD, Intel), or the **CPU** portable build when there is no usable card.
- **OmniVoice** runs on PyTorch inside its own private Python 3.11: CUDA 12.8 or 12.6 on NVIDIA cards, CPU otherwise. The NVIDIA CUDA libraries it loads are pinned wheels as well.
- The launcher `start.sh` uses the system `python3`; folders open with `xdg-open`; hardware is read from `/proc`, `/sys`, `lspci`, `nvidia-smi` and the Vulkan driver files.

**Why Vulkan on NVIDIA too?** The CUDA build of audio.cpp for Linux is a server-only archive without the `audiocpp_cli` command line program, so the app drives the card through Vulkan for Chatterbox and VoxCPM2. OmniVoice still uses CUDA through PyTorch on NVIDIA cards. Because the Vulkan memory figures are higher (VoxCPM2 needs ~6.5 GB), the recommended model for a 6–8 GB card is Chatterbox.

Nothing is installed into the system. Everything the app downloads (engines, models, OmniVoice's Python and packages) lives in `data/`. Deleting `data/` resets the app. To keep the data elsewhere:

```bash
LOCAL_VOICE_STUDIO_DATA=/mnt/bigdrive/voice-studio ./start.sh
```

---

## Hardware guide

| Hardware | Recommended model | Speed (10 s of audio) |
|---|---|---|
| NVIDIA GPU, 8 GB+ VRAM | VoxCPM2 (Vulkan) | ~10 s |
| NVIDIA GPU, 4–6 GB VRAM | Chatterbox (Vulkan) | ~6 s |
| AMD / Intel GPU, 4 GB+ VRAM | Chatterbox (Vulkan) | ~6–9 s |
| Processor only, 16 GB RAM | Chatterbox / VoxCPM2 | ~1 minute |
| Processor only, 8 GB RAM | Chatterbox | ~1 minute |

OmniVoice (optional, third model) runs on PyTorch: on NVIDIA cards through CUDA, otherwise on the processor (slowest of the three, 600+ languages). It is licensed CC-BY-NC (non-commercial) — see `THIRD_PARTY.md`.

---

## Supported languages

- **Chatterbox:** 19 languages
- **VoxCPM2:** 30 languages
- **OmniVoice:** 646 languages (Bengali, Tamil, Telugu, Marathi, Gujarati, Punjabi, Urdu, Kannada, Malayalam and many more)

Pick the script language in the Studio; only the languages the chosen model speaks are offered.

---

## Project structure

```
local-voice-studio/
├── start.sh                     # launcher (uses system python3)
├── update.sh                    # pull the latest code, keeping data/ untouched
├── install-menu-entry.sh        # optional: add to the Mint application menu
├── .github/workflows/tests.yml  # CI: unit tests on Ubuntu, Python 3.10–3.12
├── app/                         # local server, hardware detection, engine & speech logic
│   ├── brand.py                 # app name, version, tagline
│   ├── catalog.py               # pinned downloads: audio.cpp builds, PyTorch wheels, models
│   ├── hardware.py              # CPU/RAM/GPU/Vulkan detection on Linux
│   ├── engines.py               # install, test, run and remove audio.cpp runtimes
│   ├── omni_engine.py           # OmniVoice: private Python + PyTorch setup
│   ├── recommend.py             # which model and runtime suit this PC
│   ├── server.py                # local API server (127.0.0.1 only)
│   ├── speech.py                # script splitting, clip joining
│   ├── voices.py                # voice library
│   ├── nvidia-requirements-*.txt# pinned CUDA wheels for PyTorch (with checksums)
│   └── omni-requirements.txt    # pinned Python packages for OmniVoice (with checksums)
├── web/                         # browser UI (HTML, CSS, JS), no framework
├── tests/                       # unit tests: python3 -m unittest discover -s tests
├── LICENSE                      # MIT
├── THIRD_PARTY.md               # model and engine licences
└── README.md
```

---

## Troubleshooting

| Problem | Fix |
|---|---|
| "No working Vulkan driver was found" | Install your GPU driver (NVIDIA: Driver Manager; AMD/Intel: `sudo apt install mesa-vulkan-drivers libvulkan1`) and restart the app. |
| Browser does not open | Open `http://127.0.0.1:7870/` yourself. If the port is busy the app uses the next free one; the terminal prints the address. |
| Install stops with "download kept failing" | Check the connection and press Install again; downloads resume where they stopped and every file is checked against its SHA-256. |
| "Not enough free disk space" | Free space on the drive that holds the app folder, or point `LOCAL_VOICE_STUDIO_DATA` at another drive. |
| After updating, the old version still shows | Run `./start.sh` (or `./update.sh --start`) again: it stops the older copy still listening on the port and starts the new one. |
| Voice clip takes minutes | You are on the processor. Install a Vulkan driver to use the graphics card. |
| OmniVoice on AMD/Intel | PyTorch here drives only NVIDIA cards; OmniVoice runs on the processor there. |

---

## Tests

```bash
python3 -m unittest discover -s tests
```

---

## Licence and credits

- App code: MIT, see `LICENSE`.
- Engines and models are downloaded from their authors and keep their own licences: audio.cpp (ShugoAI, Apache 2.0), Chatterbox (Resemble AI, MIT), VoxCPM2 (OpenBMB, Apache 2.0), OmniVoice (k2-fsa, CC-BY-NC), Whisper (OpenAI, MIT). Full list in `THIRD_PARTY.md`.
- Clone only your own voice or voices you have permission to use.
