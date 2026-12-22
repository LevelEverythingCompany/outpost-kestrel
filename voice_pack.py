# Outpost Kestrel. Copyright (C) 2026 The Level Everything Company.
# SPDX-License-Identifier: GPL-3.0-or-later  (see LICENSE)
"""The fast voices (Piper) as an optional download: the installer ships only the natural voices (Kokoro),
and a player who wants Piper's voices gets them from the Voices menu. Only on request, with progress; each
file resumes if broken off and is checked against its sha256 before it's used.

The voices come from huggingface.co/rhasspy/piper-voices. Their licences are in voices/models/cards and
THIRD-PARTY-NOTICES.md: all are public domain, CC0 or CC BY 4.0, or under Dioco's own licence.

    python voice_pack.py       -> download them here, printing progress
"""
import hashlib
import os
import shutil
import threading
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODELS = Path(os.environ.get("OUTPOST_PIPER_MODELS") or HERE / "voices" / "models")
BASE = os.environ.get("OUTPOST_PIPER_URL") or "https://huggingface.co/rhasspy/piper-voices/resolve/main"

# (file, size, sha256): the same files the game was built and tested with (checked against Hugging Face 2026-12-11)
FILES = [
    ("en_GB-cori-medium.onnx", 63221984, "2e0a55e140de672aa19b182602b407607bd2e6c35fc6020c0b1516053c02e995"),
    ("en_GB-cori-medium.onnx.json", 6354, "7204f5ead17759278419129290e51ebb414f09f7ac6cd0e567532592956bbbac"),
    ("en_GB-jenny_dioco-medium.onnx", 63221984, "62ba183a504cfcd8816ec1b50ee856ed318ccc9dd22fd0bedd7d839c95dfa20e"),
    ("en_GB-jenny_dioco-medium.onnx.json", 6375, "2d28804145e37cf6b277d17417769a2c84f6e4157273678dfe495240cc6e00e9"),
    ("en_US-bryce-medium.onnx", 63531379, "dc9caa6c313199ffb5ac698b6e542fa6cba388aeaf2731e25262e33b9810aef1"),
    ("en_US-bryce-medium.onnx.json", 4966, "7ceb1bc4af6d4e41b6d1edbb86c67e91e01eaa71f66db4cd0ae92ac704d415be"),
    ("en_US-joe-medium.onnx", 63221984, "abf4b998e34045cbd00eaf050de2de620f81ded6eb8b85a24b022a1c2b3f08d2"),
    ("en_US-joe-medium.onnx.json", 6284, "9b91a652090ffa8a49e36569afa9acc8ead2b3a22a950e8e6ca11914f3e85d56"),
    ("en_US-john-medium.onnx", 63531379, "789c6c875726e627ddee93d51d8727859abe9c091c3d141591f4b83c2072e988"),
    ("en_US-john-medium.onnx.json", 4965, "af60f177b6b550f3d7a302720c0fb89e7f94a82b5dca464775ef63b1c69ba09a"),
    ("en_US-kathleen-medium.onnx", 63221984, "173115e17ff8efb7aa895a4957fb0bccf7c6d9048d82f8c5821902a68f959cc3"),
    ("en_US-kathleen-medium.onnx.json", 6285, "9cb87b28715abfe6d73a70df52283fe29849950ecce74d2c36556db91d93c124"),
    ("en_US-kristin-medium.onnx", 63531379, "5849957f929cbf720c258f8458692d6103fff2f0e3d3b19c8259474bb06a18d4"),
    ("en_US-kristin-medium.onnx.json", 4968, "5681426d4aead22195de70531eeeeddb46493cfaffc5764b2ea3db73428b651c"),
    ("en_US-ljspeech-medium.onnx", 63531379, "6f52a751e2349abe7a76735eb09dc1875298c77ea2342ffd2fef79ff81b87f22"),
    ("en_US-ljspeech-medium.onnx.json", 4972, "141d612cc0a95ed7efc1ca936b845c2364967f2e9217c5dbfcf69fc4d6c65860"),
    ("en_US-mike-medium.onnx", 63221984, "6876866e3dfadc7f044bc5e4fbac16c47b5a1e79eaec04e3bb0c2c6e9da8a857"),
    ("en_US-mike-medium.onnx.json", 6282, "8c6e040667a91624501e4b30c460ef389ad3c995164788c89dd9522151ecbc4c"),
    ("en_US-norman-medium.onnx", 63531379, "b9739443232a80a59c7d18810dd856899bf16a7964725f5ab81ea49b1351cb71"),
    ("en_US-norman-medium.onnx.json", 4968, "6c2db7f558a4a8deb9fe822583c1c5105f6c4e834dd0f9de8ad17a888ee9fe1d"),
]
TOTAL = sum(size for _, size, _ in FILES)
CHUNK = 1024 * 1024
SPARE = 200 * 1024 * 1024

_lock = threading.Lock()
_thread = None
_stop = threading.Event()
_state = {"state": "idle", "got": 0, "text": "", "speed": 0}


def url_for(name):
    base = name.split(".onnx")[0]
    lang, voice, quality = base.split("-")
    return f"{BASE}/{lang.split('_')[0]}/{lang}/{voice}/{quality}/{name}"


def _ok(name, size):
    p = MODELS / name
    return p.is_file() and p.stat().st_size == size


def have():
    return all(_ok(n, s) for n, s, _ in FILES)


def done_bytes():
    return sum(size if _ok(n, size) else ((MODELS / (n + ".part")).stat().st_size
                                         if (MODELS / (n + ".part")).exists() else 0) for n, size, _ in FILES)


def status():
    with _lock:
        s = dict(_state)
    if s["state"] == "idle" and have():
        s["state"] = "done"
    if s["state"] != "downloading":
        s["got"] = done_bytes()
    s.update(total=TOTAL, about=f"{len(FILES) // 2} fast voices (Piper), {TOTAL / 1e6:.0f} MB, from Hugging Face")
    return s


def _set(**kw):
    with _lock:
        _state.update(kw)


def start():
    global _thread
    if have():
        _set(state="done", text="")
        return True
    if _thread and _thread.is_alive():
        return True
    MODELS.mkdir(parents=True, exist_ok=True)
    need = TOTAL - done_bytes() + SPARE
    if shutil.disk_usage(MODELS).free < need:
        _set(state="failed", text=f"Not enough disk space: the fast voices need {need / 1e9:.1f} GB free.")
        return False
    _stop.clear()
    _set(state="downloading", got=done_bytes(), text="", speed=0)
    _thread = threading.Thread(target=_run, daemon=True)
    _thread.start()
    return True


def cancel():
    _stop.set()
    if _thread:
        _thread.join(timeout=10)
    _set(state="idle", text="Paused. It carries on from here next time.")


def _one(name, size, sha, before):
    """Fetch one file into name.part (resuming), check it, then put it in place. Returns False if stopped."""
    part = MODELS / (name + ".part")
    have_bytes = part.stat().st_size if part.exists() else 0
    if have_bytes > size:
        part.unlink()
        have_bytes = 0
    digest = hashlib.sha256()
    if have_bytes:
        with open(part, "rb") as f:
            for block in iter(lambda: f.read(CHUNK), b""):
                digest.update(block)
    req = urllib.request.Request(url_for(name), headers={"User-Agent": "kestrel-game"})
    if have_bytes:
        req.add_header("Range", f"bytes={have_bytes}-")
    if have_bytes < size:
        with urllib.request.urlopen(req, timeout=60) as r:
            if have_bytes and r.status != 206:
                have_bytes, digest, mode = 0, hashlib.sha256(), "wb"
            else:
                mode = "ab"
            got, t0, mark = have_bytes, time.time(), have_bytes
            with open(part, mode) as out:
                while True:
                    if _stop.is_set():
                        return False
                    block = r.read(CHUNK)
                    if not block:
                        break
                    out.write(block)
                    digest.update(block)
                    got += len(block)
                    if time.time() - t0 >= 1:
                        _set(got=before + got, speed=int((got - mark) / (time.time() - t0)))
                        t0, mark = time.time(), got
    if part.stat().st_size != size or digest.hexdigest() != sha:
        part.unlink()
        raise OSError(f"{name} came out damaged")
    part.replace(MODELS / name)
    return True


def _run():
    try:
        before = 0
        for name, size, sha in FILES:
            if not _ok(name, size):
                if not _one(name, size, sha, before):
                    return
            before += size
            _set(got=before)
        _set(state="done", got=TOTAL, text="", speed=0)
    except OSError as e:
        _set(state="failed", text=f"The voice download failed ({e}). Try again: it carries on where it left off.")


if __name__ == "__main__":
    if have():
        print("The fast voices are already here.")
    else:
        start()
        while status()["state"] == "downloading":
            s = status()
            print(f"\r{s['got'] / 1e6:6.0f} of {s['total'] / 1e6:.0f} MB  {s['speed'] / 1e6:5.1f} MB/s ", end="", flush=True)
            time.sleep(1)
        print("\n" + (status()["text"] or "Done."))
