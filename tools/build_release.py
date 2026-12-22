# Outpost Kestrel. Copyright (C) 2026 The Level Everything Company.
# SPDX-License-Identifier: GPL-3.0-or-later  (see LICENSE)
"""Build the Windows release: a folder that runs on a PC without Python, then (with Inno Setup) one setup.exe.

    python tools/build_release.py PYTHON_EMBED_ZIP [ISCC.exe]

PYTHON_EMBED_ZIP is python.org's "Windows embeddable package (64-bit)" for Python 3.14: the voice libraries in
voices/ are built for 3.14 (cp314), so it must be 3.14.x. ISCC.exe is Inno Setup's compiler; without it you
get the folder only (release/Outpost Kestrel), which also works copied anywhere.

What goes in: the game, its page, sounds, licences, the built-in AI's engine (ai/llama) and the voices. What
never goes in: saves, ratings, career, logs, backups (including the old Piper voices that can't be shipped),
voice samples, tests and dev tools, and the AI model itself (the game downloads it on first run).
"""
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "release"
APP = OUT / "Outpost Kestrel"

FILES = ["outpost.py", "sim.py", "story.py", "tts.py", "engine.py", "download.py", "voice_pack.py", "hardware.py", "Outpost Kestrel.pyw",
         "index.html", "icon.png", "icon.ico", "banned words.txt", "LICENSE", "THIRD-PARTY-NOTICES.md",
         "README.md", "LICENCE CHECK.md"]
FOLDERS = ["audio", "licenses", "ai/llama", "voices"]
NEVER = {"backup - original Piper cast", "__pycache__", "models.part"}   # folder names left out anywhere
NEVER_FILES = (".log", ".part", ".pyc")
WINDOW = ["pywebview==6.2.1"]   # the game's own window (WebView2); pip puts it and its helpers in lib/


def copy_tree(src, dst):
    for p in src.rglob("*"):
        if p.parent.name == "models" and p.name.endswith((".onnx", ".onnx.json")):
            continue   # Piper's voices are an optional download (voice_pack.py); their model cards still ship
        rel = p.relative_to(src)
        if any(part in NEVER for part in rel.parts) or p.name.endswith(NEVER_FILES):
            continue
        if p.is_file():
            (dst / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dst / rel)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    embed = Path(sys.argv[1])
    with zipfile.ZipFile(embed) as z:
        if not any(n.startswith("python314") for n in z.namelist()):
            sys.exit("That isn't the Python 3.14 embeddable package: the voices need 3.14.")
    if APP.exists():
        shutil.rmtree(APP)
    APP.mkdir(parents=True)
    for f in FILES:
        shutil.copy2(HERE / f, APP / f)
    for d in FOLDERS:
        copy_tree(HERE / d, APP / d)
    (APP / "ai" / "models").mkdir(parents=True, exist_ok=True)   # empty: filled on first run
    py = APP / "python"
    with zipfile.ZipFile(embed) as z:
        z.extractall(py)
    # the embeddable Python only looks where its ._pth file says: its own files, plus the game folder
    pth = next(py.glob("python3*._pth"))
    pth.write_text("python314.zip\n.\n..\n", encoding="ascii")
    # pywebview, for the game window. Installed by this (3.14) Python, so its compiled parts match the bundle's
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--no-compile", "--target", str(APP / "lib"), *WINDOW],
                   check=True)
    for junk in (APP / "lib").rglob("__pycache__"):
        shutil.rmtree(junk, ignore_errors=True)
    # pip's command-line helpers (bin/): the game never runs them, and each one has this PC's Python path,
    # with the builder's Windows user name, written inside it
    for lib in (APP / "lib", APP / "voices" / "lib", APP / "voices" / "kokoro_lib"):
        shutil.rmtree(lib / "bin", ignore_errors=True)
    check = subprocess.run([str(py / "python.exe"), "-c", "import outpost, sim, tts, engine, download, sys; sys.path.insert(0, 'lib'); import webview; print('ok')"],
                           cwd=APP, capture_output=True, text=True, timeout=120)
    if check.stdout.strip() != "ok":
        sys.exit("The bundled Python can't load the game:\n" + check.stderr)
    size = sum(p.stat().st_size for p in APP.rglob("*") if p.is_file())
    print(f"Folder ready: {APP} ({size / 1e6:.0f} MB). The bundled Python loads the game.")
    if len(sys.argv) > 2:
        iss = HERE / "tools" / "installer.iss"
        subprocess.run([sys.argv[2], f"/DSRC={APP}", f"/DOUT={OUT}", str(iss)], check=True)
        print("Installer:", next(OUT.glob("Outpost Kestrel Setup*.exe")))


if __name__ == "__main__":
    main()
