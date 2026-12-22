# Outpost Kestrel. Copyright (C) 2026 The Level Everything Company.
# SPDX-License-Identifier: GPL-3.0-or-later  (see LICENSE)
"""The built-in AI: the game runs its own copy of llama.cpp's server, so nobody needs LM Studio.

- The engine lives in ai/llama/ (llama-server.exe) and the model in ai/models/ (any .gguf). For players who
  already have LM Studio, its downloaded qwen3.5-4b file is used too (read only; LM Studio itself is never started).
- It starts when AI voices are on and LM Studio isn't already serving a model, and stops when voices go off,
  when the game stops, or if the game crashes: on Windows it runs inside a job that dies with the game.
- It answers the same chat requests as LM Studio, on 127.0.0.1 only.
"""
import ctypes
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.request

import hardware
from pathlib import Path

HERE = Path(__file__).resolve().parent
AI = HERE / "ai"
SERVER_EXE = AI / "llama" / ("llama-server.exe" if os.name == "nt" else "llama-server")
MODELS = Path(os.environ.get("OUTPOST_AI_MODELS") or AI / "models")   # tests use their own folder
MODEL_ID = "kestrel-builtin"
FIRST_PORT = int(os.environ.get("OUTPOST_ENGINE_PORT", "8781"))
CONTEXT = 8192
LOG = HERE / "engine.log"

_lock = threading.Lock()
_proc = None
_port = None
_status = "off"        # off | starting | ready | failed | missing
_error = ""
_fit = {}               # how the model fits this PC (hardware.plan), set at each start
_job = None
KEY = secrets.token_hex(16)   # only the game knows it, so no web page or other program can use the engine


def model_file():
    """The .gguf to load: ai/models first, else LM Studio's copy of qwen3.5-4b, else None."""
    pick = os.environ.get("OUTPOST_GGUF")
    if pick and Path(pick).is_file():
        return Path(pick)
    if MODELS.is_dir():
        found = sorted(p for p in MODELS.glob("*.gguf") if not p.name.startswith("mmproj"))
        if found:
            return found[0]
    if os.environ.get("OUTPOST_NO_LMSTUDIO_MODEL"):   # to test the first-run download on a PC that has LM Studio
        return None
    lms = Path.home() / ".lmstudio" / "models"
    for p in sorted(lms.glob("*/Qwen3.5-4B-GGUF/Qwen3.5-4B-*.gguf")) if lms.is_dir() else []:
        if not p.name.startswith("mmproj"):
            return p
    return None


def available():
    if os.environ.get("OUTPOST_ENGINE") == "off":   # the tests, and anyone who never wants it
        return False
    return SERVER_EXE.is_file() and model_file() is not None


def url():
    return f"http://127.0.0.1:{_port}" if _port else None


def status():
    """For the page: what the built-in AI is doing."""
    if not SERVER_EXE.is_file():
        return {"state": "missing", "text": "The built-in AI isn't installed (ai/llama is missing)."}
    if model_file() is None:
        return {"state": "missing", "text": "The built-in AI has no model (put a .gguf in ai/models)."}
    m = model_file()
    return {"state": _status, "text": _error, "model": m.stem if m else "",
            "fit": _fit.get("mode", ""), "fit_text": _fit.get("text", "")}


def _free_port():
    for port in range(FIRST_PORT, FIRST_PORT + 40):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise OSError("no free port for the built-in AI")


def _kill_with_game(proc):
    """Windows: put the engine in a job that is closed (and the engine killed) when this process ends, even on a crash."""
    global _job
    if os.name != "nt":
        return
    try:
        k32 = ctypes.windll.kernel32
        k32.CreateJobObjectW.restype = ctypes.c_void_p
        job = k32.CreateJobObjectW(None, None)

        class LIMITS(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", ctypes.c_uint32), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", ctypes.c_uint32),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", ctypes.c_uint32),
                        ("SchedulingClass", ctypes.c_uint32)]

        class IO(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in ("r", "w", "o", "rb", "wb", "ob")]

        class EXTENDED(ctypes.Structure):
            _fields_ = [("Basic", LIMITS), ("Io", IO), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        info = EXTENDED()
        info.Basic.LimitFlags = 0x2000   # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        k32.SetInformationJobObject(ctypes.c_void_p(job), 9, ctypes.byref(info), ctypes.sizeof(info))
        k32.OpenProcess.restype = ctypes.c_void_p
        handle = k32.OpenProcess(0x1F0FFF, False, proc.pid)
        k32.AssignProcessToJobObject(ctypes.c_void_p(job), ctypes.c_void_p(handle))
        k32.CloseHandle(ctypes.c_void_p(handle))
        _job = job   # kept open on purpose: closing it (when the game ends) kills the engine
    except (OSError, AttributeError):
        pass


LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # talks to this PC: never through HTTP_PROXY (a proxy answers 127.0.0.1 with 400)


def _healthy(port, timeout=1.5):
    try:
        with LOCAL.open(f"http://127.0.0.1:{port}/health", timeout=timeout) as r:
            return json.load(r).get("status") == "ok"
    except (OSError, ValueError):
        return False


def start():
    """Start the engine in the background if it isn't running. Returns at once; see status() / wait()."""
    global _proc, _port, _status, _error
    with _lock:
        if _proc is not None and _proc.poll() is None:
            return True
        if not available():
            _status = "missing"
            return False
        gguf = model_file()
        global _fit
        _fit = {} if os.environ.get("OUTPOST_GPU_LAYERS") else hardware.plan(SERVER_EXE, gguf)
        if _fit and not _fit["ok"]:
            _status, _error = "failed", _fit["text"]
            return False
        _port = _free_port()
        args = [str(SERVER_EXE), "-m", str(gguf), "--host", "127.0.0.1", "--port", str(_port),
                "-c", str(CONTEXT), "-ngl", os.environ.get("OUTPOST_GPU_LAYERS") or str(_fit.get("layers", 99)), "--parallel", "1",
                "--jinja", "--reasoning-budget", "0", "--no-webui", "--alias", MODEL_ID, "--api-key", KEY]
        flags = 0x08000000 if os.name == "nt" else 0   # CREATE_NO_WINDOW
        log = open(LOG, "w", encoding="utf-8", errors="replace")
        try:
            _proc = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                     cwd=str(SERVER_EXE.parent), creationflags=flags)
        except OSError as e:
            _status, _error = "failed", f"The built-in AI couldn't start: {e}"
            return False
        _kill_with_game(_proc)
        _status, _error = "starting", ""
    threading.Thread(target=_watch, args=(_proc, _port), daemon=True).start()
    return True


def _watch(proc, port):
    global _status, _error
    started = time.time()
    while proc.poll() is None and time.time() - started < 180:
        if _healthy(port):
            _status = "ready"
            return
        time.sleep(0.5)
    if proc.poll() is not None:
        tail = LOG.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-3:] if LOG.exists() else []
        _status, _error = "failed", "The built-in AI stopped while loading. " + " ".join(tail)[-300:]
    else:
        _status, _error = "failed", "The built-in AI took too long to load."


def wait(seconds=120):
    """Block until the engine is ready (or it fails or times out). True if ready."""
    end = time.time() + seconds
    while time.time() < end:
        if _status == "ready":
            return True
        if _status in ("failed", "missing", "off"):
            return False
        time.sleep(0.25)
    return _status == "ready"


def stop():
    global _proc, _port, _status
    with _lock:
        proc, _proc = _proc, None
        _port, _status = None, "off"
    if proc is not None and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":   # python engine.py: start it, ask one line, stop it
    print("model:", model_file())
    if not start():
        sys.exit(status()["text"])
    print("ready" if wait() else status()["text"])
    if _status == "ready":
        body = {"model": MODEL_ID, "messages": [{"role": "user", "content": "Say hello from Kestrel in five words."}],
                "max_tokens": 40}
        req = urllib.request.Request(url() + "/v1/chat/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json", "Authorization": "Bearer " + KEY})
        t = time.time()
        print(json.load(LOCAL.open(req, timeout=120))["choices"][0]["message"]["content"], f"({time.time() - t:.1f}s)")
    stop()
