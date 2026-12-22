# Outpost Kestrel. Copyright (C) 2026 The Level Everything Company.
# SPDX-License-Identifier: GPL-3.0-or-later  (see LICENSE)
"""Fit the built-in AI to this PC: how much of the model goes on the graphics card, and a plain warning when
the PC is too small for it to run well.

    python hardware.py      -> what this PC has, and what the game would do
"""
import ctypes
import os
import re
import subprocess
from pathlib import Path

GB = 1024 ** 3
LAYERS = 33          # Qwen3.5-4B's layers (plus output); llama.cpp caps -ngl at the real count anyway
OVERHEAD = 0.9 * GB  # what the engine needs on the card besides the weights: the 8k context, buffers


def ram():
    """Total and free memory in bytes (Windows), or (0, 0) if unknown."""
    if os.name != "nt":
        return 0, 0

    class MEM(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    m = MEM()
    m.dwLength = ctypes.sizeof(MEM)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        return 0, 0
    return m.ullTotalPhys, m.ullAvailPhys


def gpus(server_exe):
    """The graphics cards llama.cpp can use: [(name, total bytes, free bytes)], best first."""
    try:
        out = subprocess.run([str(server_exe), "--list-devices"], capture_output=True, text=True, timeout=30,
                             creationflags=0x08000000 if os.name == "nt" else 0).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    found = [(m.group(2).strip(), int(m.group(3)) * 1024 ** 2, int(m.group(4)) * 1024 ** 2)
             for m in re.finditer(r"^\s*(\w+\d+):\s*(.+?)\s*\((\d+) MiB,\s*(\d+) MiB free\)", out, re.M)]
    return sorted(found, key=lambda g: -g[2])


def plan(server_exe, model_file):
    """How to run the model here: {"layers", "mode": gpu|split|cpu, "text": what the player is told, "ok"}."""
    model = Path(model_file).stat().st_size if model_file and Path(model_file).is_file() else int(2.7e9)
    total, free = ram()
    cards = gpus(server_exe)
    best = cards[0] if cards else None
    if best and best[2] >= model + OVERHEAD:
        p = {"layers": 99, "mode": "gpu", "text": f"Running on {best[0]}."}
    elif best and best[2] >= 1.5 * GB:
        layers = max(1, int(LAYERS * (best[2] - OVERHEAD) / model))
        p = {"layers": layers, "mode": "split",
             "text": f"{best[0]} is short of free memory, so part of the AI runs on the processor: scenes take "
                     f"a little longer."}
    else:
        p = {"layers": 0, "mode": "cpu",
             "text": "No graphics card the AI can use, so it runs on the processor: scenes will be slow "
                     "(about a minute each)."}
    if total and total < 8 * GB and p["mode"] != "gpu":
        p["text"] += f" This PC has {total / GB:.0f} GB of memory; the AI needs about 8 GB to run smoothly."
    p["ok"] = not (total and total + (best[2] if best else 0) < model + 2 * GB)   # not enough memory at all
    if not p["ok"]:
        p["text"] = (f"This PC doesn't have enough memory for the built-in AI ({total / GB:.0f} GB). The game "
                     f"plays with stand-in lines, or use LM Studio with a smaller model.")
    p.update(gpus=[g[0] for g in cards], ram_gb=round(total / GB, 1))
    return p


if __name__ == "__main__":
    import engine
    print("Memory:", f"{ram()[0] / GB:.1f} GB")
    for name, t, f in gpus(engine.SERVER_EXE):
        print(f"Card: {name}: {t / GB:.1f} GB, {f / GB:.1f} GB free")
    print(plan(engine.SERVER_EXE, engine.model_file()))
