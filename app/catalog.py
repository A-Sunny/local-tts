"""Everything the app can download, pinned to an exact file and checksum.

Nothing here is made by this project. The engine is audio.cpp (ShugoAI,
Apache 2.0); the voice models are Chatterbox (Resemble AI, MIT) and VoxCPM2
(OpenBMB, Apache 2.0), in the GGUF packages published for audio.cpp. They are
fetched from their own official pages at install time and checked against the
hashes below, so a broken or swapped download is refused instead of run.

Linux note: audio.cpp's Linux release ships `audiocpp_cli` for Vulkan and for
the processor (the "portable" builds carry per-processor CPU variants, so they
start on any x86-64 machine). The CUDA build of audio.cpp for Linux is a
server-only archive without the command line program, so on Linux an NVIDIA
card is driven through Vulkan for Chatterbox and VoxCPM2; CUDA is used by
PyTorch for OmniVoice.

OmniVoice (k2-fsa) is the optional third model. There is no good audio.cpp
build of it, so it runs the way its authors ship it: in Python, on PyTorch.
The app sets that up in a folder of its own (see omni_engine.py); nothing is
installed into the system and a Python the user already has is never touched.

The numbers in NEEDS and SPEED were measured on one PC (Ryzen 5 5600, RTX 5060
Ti 16 GB, 32 GB RAM) on 2026-10-08, with text fed in pieces of 250 characters
the way this app feeds it. They are a guide for the recommendation, and the
app replaces them with what it measures on the user's own PC after install.
"""

from __future__ import annotations

AUDIOCPP_VERSION = "v0.9.1"
_REL = f"https://github.com/0xShug0/audio.cpp/releases/download/{AUDIOCPP_VERSION}"
_GGUF = "https://huggingface.co/audio-cpp/audio.cpp-gguf/resolve/9c78726d0d2cf7ee8511e68ef003490c1251062f"
_TORCH = "https://download.pytorch.org/whl"
_OMNI = "https://huggingface.co/k2-fsa/OmniVoice/resolve/c5fdb5ccb189668d56333f77ba2629f4cd7535f4"
_WHISPER = "https://huggingface.co/openai/whisper-large-v3-turbo/resolve/41f01f3fe87f28c78e2fbf8b568835947dd65ed9"

FILES: dict[str, dict] = {
    # The portable Linux builds carry one shared library per processor kind and
    # pick the right one at start, so they run on every x86-64 CPU. They are
    # tar.gz archives with the program, its libraries and model_specs/ at the
    # top level.
    "vulkan-bin": {
        "url": f"{_REL}/audio-{AUDIOCPP_VERSION}-bin-ubuntu-x64-vulkan-portable.tar.gz",
        "size": 71553729,
        "sha256": "1aae59b03d10c0fa289fe11f4529ef8325bec4dad5c003652b99c23f3d9f5e32",
    },
    "cpu-bin": {
        "url": f"{_REL}/audio-{AUDIOCPP_VERSION}-bin-ubuntu-x64-cpu-portable.tar.gz",
        "size": 57791282,
        "sha256": "a73fed5d83b9d411b7b2aac1556396b81fcba57efcb4f03bc3d690ab0db8bfef",
    },
    # OmniVoice's own Python (python-build-standalone 3.11.15, the version it
    # was tested on) and PyTorch 2.8.0 in three builds. On Linux the CUDA
    # libraries are separate wheels (see TORCH_LIBS below).
    "python311": {
        "url": "https://github.com/astral-sh/python-build-standalone/releases/download/20260310/cpython-3.11.15%2B20260310-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz",
        "size": 31213618,
        "sha256": "4fd68840c9f35afb263d3d13ed0d03bcf3e010ec294c9b3b65ab20f3836445d8",
    },
    "torch-cu128": {
        "url": f"{_TORCH}/cu128/torch-2.8.0%2Bcu128-cp311-cp311-manylinux_2_28_x86_64.whl",
        "unpacked": 6086000000,  # PyTorch itself plus the NVIDIA libraries below, on disk
        "size": 889185760,
        "sha256": "039b9dcdd6bdbaa10a8a5cd6be22c4cb3e3589a341e5f904cbb571ca28f55bed",
    },
    "torchaudio-cu128": {
        "url": f"{_TORCH}/cu128/torchaudio-2.8.0%2Bcu128-cp311-cp311-manylinux_2_28_x86_64.whl",
        "size": 3939057,
        "sha256": "f4409df567d0723a7a3a89d32c7552a17e0ff6f137ea26a0d268c665259b2995",
    },
    "torch-cu126": {
        "url": f"{_TORCH}/cu126/torch-2.8.0%2Bcu126-cp311-cp311-manylinux_2_28_x86_64.whl",
        "unpacked": 5240000000,  # PyTorch itself plus the NVIDIA libraries below, on disk
        "size": 821911765,
        "sha256": "542cdbf042aaf5d6ddbed43cb8cd8c4df1e586bebb1338f5dcba14fa52830d3c",
    },
    "torchaudio-cu126": {
        "url": f"{_TORCH}/cu126/torchaudio-2.8.0%2Bcu126-cp311-cp311-manylinux_2_28_x86_64.whl",
        "size": 3520841,
        "sha256": "77859ec6c6a92ca3b666a3f02363a5631e9676c027fb4dce99a461a089c9962c",
    },
    "torch-cpu": {
        "url": f"{_TORCH}/cpu/torch-2.8.0%2Bcpu-cp311-cp311-manylinux_2_28_x86_64.whl",
        "unpacked": 687000000,  # on disk
        "size": 184053363,
        "sha256": "cb06175284673a581dd91fb1965662ae4ecaba6e5c357aa0ea7bb8b84b6b7eeb",
    },
    "torchaudio-cpu": {
        "url": f"{_TORCH}/cpu/torchaudio-2.8.0%2Bcpu-cp311-cp311-manylinux_2_28_x86_64.whl",
        "size": 1827212,
        "sha256": "e54bd7fc9472019308097d99102df9acee22aa2451ae808d27840bc874320292",
    },
}

# On Linux the CUDA libraries PyTorch needs are separate wheels, pinned one by
# one with their checksums in these files (like omni-requirements.txt). `bytes`
# is what they download; their unpacked size is already counted in FILES'
# "unpacked" figure above.
TORCH_LIBS: dict[str, dict] = {
    "torch-cu128": {"requirements": "nvidia-requirements-cu128.txt", "bytes": 2862911294},
    "torch-cu126": {"requirements": "nvidia-requirements-cu126.txt", "bytes": 2395188813},
}

# One runtime per way of running the engine.
RUNTIMES: dict[str, dict] = {
    "vulkan": {"label": "Graphics card through Vulkan", "on": "the graphics card, through Vulkan", "backend": "vulkan", "bin": "vulkan-bin"},
    "cpu": {"label": "Processor only (no graphics card)", "on": "the processor", "backend": "cpu", "bin": "cpu-bin"},
    # OmniVoice's Python with PyTorch. PyTorch has to match the card: the
    # newest NVIDIA build drives the 50 series but not the GTX 900 and 1000
    # series, and the build before it is the other way round. There is no
    # PyTorch for AMD or Intel cards here, so those PCs use the processor.
    "torch-cu128": {"kind": "torch", "label": "NVIDIA graphics card (PyTorch)", "on": "the NVIDIA graphics card", "backend": "cuda",
                    "torch": "torch-cu128", "torchaudio": "torchaudio-cu128"},
    "torch-cu126": {"kind": "torch", "label": "NVIDIA graphics card, older kind (PyTorch)", "on": "the NVIDIA graphics card", "backend": "cuda",
                    "torch": "torch-cu126", "torchaudio": "torchaudio-cu126"},
    "torch-cpu": {"kind": "torch", "label": "Processor only (PyTorch)", "on": "the processor", "backend": "cpu",
                  "torch": "torch-cpu", "torchaudio": "torchaudio-cpu"},
}  # fmt: skip

# The other Python packages OmniVoice needs are listed, each with its
# checksums, in omni-requirements.txt next to this file. About this much is
# downloaded for them.
TORCH_PACKAGES_BYTES = 200 * 1024**2


def _omni(path: str, size: int, sha256: str) -> dict:
    return {"path": path, "url": f"{_OMNI}/{path}", "size": size, "sha256": sha256}


def _whisper(path: str, size: int, sha256: str) -> dict:
    return {"path": f"whisper/{path}", "url": f"{_WHISPER}/{path}", "size": size, "sha256": sha256}


# OmniVoice copies a voice from the recording plus the words spoken in it.
# Whisper (OpenAI, MIT) writes those words down, once per saved voice, so the
# user is never asked to type them.
_OMNI_FILES = [
    _omni("model.safetensors", 2450344112, "730839316de585f4c8298ec0e1712efc10fb19c6fa4e36eb741cb8d51ebcf6aa"),
    _omni("audio_tokenizer/model.safetensors", 805665628, "fe7c5e8785e0a05833e1bfc3e002ec7f55af21e306b2e7154a448c1f54ccfb0d"),
    _omni("tokenizer.json", 11423986, "408f669b7e2b045fdf54201d815bd364e6667dbd845115da81239c40bc6dcfd1"),
    _omni("config.json", 2238, "5e359117e13b420c5e0c925d4aba650d624767131f1d1746928f8b850d5dc372"),
    _omni("tokenizer_config.json", 533, "49f78845596a82bf15c83673794bdf9f76f812b11f60ab6a2239d9be65b00676"),
    _omni("chat_template.jinja", 4168, "a55ee1b1660128b7098723e0abcd92caa0788061051c62d51cbe87d9cf1974d8"),
    _omni("audio_tokenizer/config.json", 2531, "eefb20806f7104e77c9a5277c9df0f9bb8826b08eb1d4e8ab2b9829b6ef9fac1"),
    _omni("audio_tokenizer/preprocessor_config.json", 206, "ae61eea88558608ee2fa86d2aec9fce8d99a5ff75d09cb7651ccce21ae1d9084"),
    _whisper("model.safetensors", 1617824864, "542566a422ae4f3fd23f1ba11add198fca01bbf82e66e6a2857b3f608b1eb9d1"),
    _whisper("tokenizer.json", 2710337, "297b13372ac43916285644fb9687add3cc62ee2a1adb60da3dc25cc94c1871fd"),
    _whisper("vocab.json", 1036558, "e2aa043ef015641d363d8288e7c241c85e36a5c761fb303598e0710233344387"),
    _whisper("merges.txt", 493869, "2df2990a395e35e8dfbc7511e08c12d56018d8d04691e0133e5d63b21e154dc6"),
    _whisper("tokenizer_config.json", 282843, "844b642c73a91359722f47b35705f7174686df33d252695d8572cf9ac03a6389"),
    _whisper("normalizer.json", 52666, "bf1c507dc8724ca9cf9903640dacfb69dae2f00edee4f21ceba106a7392f26dd"),
    _whisper("added_tokens.json", 34648, "3c51f66c4c21f9e126970078f11ae77a78c74aee8df606ee9daba86e467108e0"),
    _whisper("generation_config.json", 3772, "cce11bfe3aaa6ae9e072ea2637caaec8795e68d9b67e655a5af16ee509681a4c"),
    _whisper("special_tokens_map.json", 2186, "baea4ea09372eb4fca86b4e4346139fd73cb807d5087e9de0948e971739c3e74"),
    _whisper("config.json", 1256, "c5b526b3e3cd64cd8940dabb45e8ba726629e22d8ed389c29b552f9140daf04a"),
    _whisper("preprocessor_config.json", 340, "7ccc62c6f2765af1f3b46c00c9b5894426835a05021c8b9c01eecb6dfb542711"),
]

MODELS: dict[str, dict] = {
    "chatterbox": {
        "name": "Chatterbox",
        "by": "Resemble AI",
        "license": "MIT",
        "home": "https://github.com/resemble-ai/chatterbox",
        "family": "chatterbox",
        "task": "clon",
        "folder": "Chatterbox-GGUF",
        "file": "chatterbox-q8_0.gguf",
        "url": f"{_GGUF}/Chatterbox-GGUF/chatterbox-q8_0.gguf",
        "size": 2088393668,
        "sha256": "d586dd1aa59613cab8046176fb7ca5ba191c02a9b10ffa5b0d892ed22b470656",
        "needs_voice": True,
        "summary": "Light on memory. Clear and steady.",
        "detail": "Speaks 19 languages. The lightest of the three, so it fits older cards and 8 GB PCs.",
    },
    "voxcpm2": {
        "name": "VoxCPM2",
        "by": "OpenBMB",
        "license": "Apache 2.0",
        "home": "https://github.com/OpenBMB/VoxCPM",
        "family": "voxcpm2",
        "task": "tts",
        "folder": "VoxCPM2-GGUF",
        "file": "voxcpm2-q8_0.gguf",
        "url": f"{_GGUF}/VoxCPM2-GGUF/voxcpm2-q8_0.gguf",
        "size": 2955000480,
        "sha256": "c8e01ab4416011e12a28f24ede298a1aa5ce64b43f8e8aaad53b1e2fe7c96432",
        "needs_voice": False,
        "summary": "Studio-quality sound, needs more memory.",
        "detail": "48 kHz output. Speaks 30 languages. Needs more graphics memory than Chatterbox.",
    },
    "omnivoice": {
        "name": "OmniVoice",
        "by": "k2-fsa",
        "license": "CC-BY-NC (non-commercial)",
        "home": "https://github.com/k2-fsa/OmniVoice",
        "engine": "omnivoice",
        "optional": True,
        "folder": "OmniVoice",
        "files": _OMNI_FILES,
        "size": sum(f["size"] for f in _OMNI_FILES),
        "needs_voice": True,
        "summary": "The fastest on an NVIDIA card, and the lightest on graphics memory.",
        "detail": "A bigger setup than the other two: it brings its own Python and PyTorch, which the app installs into its own folder. "
                  "On a processor it is the slowest of the three. Speaks 646 languages, with Bengali, Tamil, Telugu, Marathi, "
                  "Gujarati, Punjabi, Urdu, Kannada and Malayalam among them.",
    },
}  # fmt: skip

# Memory each model needs for one piece of text, in GB. vram = graphics
# memory, ram = PC memory.
NEEDS: dict[str, dict] = {
    "chatterbox": {"cuda": {"vram": 3.5, "ram": 1.4}, "vulkan": {"vram": 3.5, "ram": 1.6}, "cpu": {"ram": 3.2}},
    "voxcpm2": {"cuda": {"vram": 5.0, "ram": 4.1}, "vulkan": {"vram": 6.5, "ram": 6.8}, "cpu": {"ram": 9.1}},
    # No "vulkan": on an AMD or Intel card OmniVoice runs on the processor.
    # Measured through this app: 2.3 to 2.6 GB of graphics memory while
    # speaking, and on a processor 5.8 GB of RAM at its fullest (Whisper and
    # the model one after the other, never both at once).
    "omnivoice": {"cuda": {"vram": 3.0, "ram": 4.2}, "cpu": {"ram": 5.8}},
}

# Seconds of work for 10 seconds of voice on the test PC.
SPEED: dict[str, dict] = {
    "chatterbox": {"cuda": 4.9, "vulkan": 6.4, "cpu": 55},
    "voxcpm2": {"cuda": 4.8, "vulkan": 8.6, "cpu": 59},
    "omnivoice": {"cuda": 2.6, "cpu": 91},
}
# OmniVoice builds a clip in steps. 32 is its own default; 16 is twice as
# fast and loses a few words on longer text (English 88% of words right
# against 99% in our test), which is a fair trade on a processor only.
OMNI_STEPS = {"cuda": 32, "cpu": 16}
TEST_PC = "Ryzen 5 5600, RTX 5060 Ti 16 GB"

# A script is cut into pieces of at most this many characters and the engine
# is started once per piece. Graphics memory grows with the length of what
# the engine is given in one go: VoxCPM2 took 4.7 GB for one line and 10 GB
# for a 967-character page. The engine's own chunking option was tried and
# is not used: it kept VoxCPM2 to 6.2 GB but raised Chatterbox from 4.4 GB
# to 6.1 GB. One start per piece keeps both at their one-line figure, and
# lets the app show progress and stop between pieces.
PIECE_CHARS = 250
