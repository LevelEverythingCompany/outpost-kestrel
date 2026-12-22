# Outpost Kestrel. Copyright (C) 2026 The Level Everything Company.
# SPDX-License-Identifier: GPL-3.0-or-later  (see LICENSE)
"""Get the built-in AI's model the first time the game runs: only when the player asks, with progress,
resuming a broken download, and checking every byte against the published checksum.

The model is Qwen3.5-4B (Apache-2.0, by the Qwen team), as a GGUF file from lmstudio-community on
Hugging Face. It goes to ai/models, where engine.py looks first.

    python download.py          -> download it here, printing progress (the game does the same from its menu)
"""
import hashlib
import os
import shutil
import threading
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODELS = Path(os.environ.get("OUTPOST_AI_MODELS") or HERE / "ai" / "models")   # tests use their own folder

# The one model the game offers. Size and sha256 are Hugging Face's own published values (checked 2026-12-11).
MODEL = {
    "name": "Qwen3.5-4B-Q4_K_M.gguf",
    "url": "https://huggingface.co/lmstudio-community/Qwen3.5-4B-GGUF/resolve/main/Qwen3.5-4B-Q4_K_M.gguf",
    "size": 2707513696,
    "sha256": "25082a7dd3776cc3c741c6347d3bd04523f05796607b3fbc32fa3a25dfa1418c",
    "about": "Qwen3.5-4B by the Qwen team (Apache-2.0), 2.7 GB, from Hugging Face",
}
for k in ("url", "size", "sha256", "name"):   # tests point this at a small local file
    v = os.environ.get(f"OUTPOST_MODEL_{k.upper()}")
    if v:
        MODEL[k] = int(v) if k == "size" else v

SPARE = 300 * 1024 * 1024   # leave this much disk free after the download
CHUNK = 1024 * 1024

_lock = threading.Lock()
_thread = None
_stop = threading.Event()
_state = {"state": "idle", "got": 0, "total": MODEL["size"], "text": "", "speed": 0}


def target():
    return MODELS / MODEL["name"]


def part():
    return MODELS / (MODEL["name"] + ".part")


def have():
    """True when the model is already in ai/models."""
    t = target()
    return t.is_file() and t.stat().st_size == MODEL["size"]


def status():
    with _lock:
        s = dict(_state)
    if s["state"] == "idle" and have():
        s.update(state="done", got=MODEL["size"])
    s.update(total=MODEL["size"], about=MODEL["about"])
    return s


def _set(**kw):
    with _lock:
        _state.update(kw)


def free_space():
    MODELS.mkdir(parents=True, exist_ok=True)
    return shutil.disk_usage(MODELS).free


def start():
    """Begin (or resume) in the background. Returns False with a reason in status() if it can't."""
    global _thread
    if have():
        _set(state="done", got=MODEL["size"], text="")
        return True
    if _thread and _thread.is_alive():
        return True
    already = part().stat().st_size if part().exists() else 0
    need = MODEL["size"] - already + SPARE
    if free_space() < need:
        _set(state="failed", text=f"Not enough disk space: it needs {need / 1e9:.1f} GB free on this drive.")
        return False
    _stop.clear()
    _set(state="downloading", got=already, text="", speed=0)
    _thread = threading.Thread(target=_run, daemon=True)
    _thread.start()
    return True


def cancel():
    """Stop now; the part already downloaded is kept, so the next start resumes from it."""
    _stop.set()
    if _thread:
        _thread.join(timeout=10)
    _set(state="idle", text="Paused. It carries on from here next time.")


def _run():
    try:
        MODELS.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        have_bytes = part().stat().st_size if part().exists() else 0
        if have_bytes > MODEL["size"]:
            part().unlink()
            have_bytes = 0
        if have_bytes:   # the checksum has to cover the bytes already on disk too
            _set(state="verifying", text="Checking what was already downloaded…")
            with open(part(), "rb") as f:
                for block in iter(lambda: f.read(CHUNK), b""):
                    digest.update(block)
                    if _stop.is_set():
                        return
            _set(state="downloading", text="")
        if have_bytes < MODEL["size"]:
            req = urllib.request.Request(MODEL["url"], headers={"User-Agent": "kestrel-game"})
            if have_bytes:
                req.add_header("Range", f"bytes={have_bytes}-")
            with urllib.request.urlopen(req, timeout=60) as r:
                if have_bytes and r.status != 206:   # the server ignored the resume: start over
                    have_bytes, digest = 0, hashlib.sha256()
                    mode = "wb"
                else:
                    mode = "ab"
                got, t0, mark = have_bytes, time.time(), have_bytes
                with open(part(), mode) as out:
                    while True:
                        if _stop.is_set():
                            return
                        block = r.read(CHUNK)
                        if not block:
                            break
                        out.write(block)
                        digest.update(block)
                        got += len(block)
                        dt = time.time() - t0
                        if dt >= 1:
                            _set(got=got, speed=int((got - mark) / dt))
                            t0, mark = time.time(), got
                _set(got=got)
        if part().stat().st_size != MODEL["size"]:
            _set(state="failed", text="The download stopped early. Try again: it carries on where it left off.")
            return
        if digest.hexdigest() != MODEL["sha256"]:
            part().unlink()
            _set(state="failed", text="The download came out damaged, so it was thrown away. Please try again.")
            return
        part().replace(target())
        _set(state="done", got=MODEL["size"], text="", speed=0)
    except OSError as e:
        _set(state="failed", text=f"The download failed ({type(e).__name__}). Check the internet connection and "
                                  f"try again: it carries on where it left off.")


if __name__ == "__main__":
    if have():
        print("Already downloaded:", target())
    else:
        print("Downloading", MODEL["about"], "to", target())
        start()
        while status()["state"] in ("downloading", "verifying"):
            s = status()
            print(f"\r{s['got'] / 1e9:5.2f} of {s['total'] / 1e9:.2f} GB  {s['speed'] / 1e6:5.1f} MB/s ", end="",
                  flush=True)
            time.sleep(1)
        print("\n" + (status()["text"] or "Done."))
