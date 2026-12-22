# Outpost Kestrel. Copyright (C) 2026 The Level Everything Company.
# SPDX-License-Identifier: GPL-3.0-or-later  (see LICENSE)
"""Outpost Kestrel: opens the game in its own window.

Double-click this file, or use the shortcut that "Install Outpost Kestrel.bat" makes.
Starts the game quietly in the background, opens the game's own window (WebView2, the web
engine built into Windows, through pywebview), and stops the game when the window closes.
Without WebView2 or pywebview it falls back to an app window in Chrome, then Edge. It never starts LM Studio: open LM Studio yourself to hear voices.
    pythonw "Outpost Kestrel.pyw" --check   starts and stops the game without a window
"""
import ctypes
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "lib"))   # the release keeps pywebview and its helpers here
FIRST_PORT = int(os.environ.get("OUTPOST_PORT", "8765"))
PORT = FIRST_PORT   # moved to a free one if another program has this port
URL = f"http://127.0.0.1:{PORT}/"
LOG = HERE / "outpost.log"
WINDOW_PROFILE = Path(os.environ.get("LOCALAPPDATA", HERE)) / "OutpostKestrel" / "window"
GAME_WINDOW_DATA = WINDOW_PROFILE.with_name("game-window")   # the game window's settings (voices, volume) between runs
BROWSERS = (   # the fallback: Chrome first (2026-12-16), Edge when there's no Chrome
    r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
    r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
    r"%LocalAppData%\Google\Chrome\Application\chrome.exe",
    r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
    r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
    r"%LocalAppData%\Microsoft\Edge\Application\msedge.exe",
)


def alert(text):
    ctypes.windll.user32.MessageBoxW(None, text, "Outpost Kestrel", 0x10)


LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # talks to this PC: never through HTTP_PROXY (a proxy answers 127.0.0.1 with 400)


def game_is_up(port=None):
    try:
        with LOCAL.open(f"http://127.0.0.1:{port or PORT}/state", timeout=1) as r:
            return "crew" in json.load(r)
    except Exception:
        return False


def pick_port():
    """The port the game is already running on, else the first one no other program is using."""
    global PORT, URL
    for port in range(FIRST_PORT, FIRST_PORT + 20):
        if game_is_up(port):
            break
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                break
            except OSError:
                continue  # another program (not the game) has it
    PORT, URL = port, f"http://127.0.0.1:{port}/"


def find_browser():
    for path in BROWSERS:
        path = os.path.expandvars(path)
        if os.path.exists(path):
            return path
    return None


def game_window():
    """pywebview on WebView2, or None when this PC can't: no pywebview, no .NET, or no WebView2
    (pywebview would then use Internet Explorer's engine, which can't run the game)."""
    try:
        import webview
        from webview.platforms import winforms
        if winforms.renderer != "edgechromium":
            return None
        return webview
    except Exception:
        return None


def window_size():
    sw, sh = ctypes.windll.user32.GetSystemMetrics(0), ctypes.windll.user32.GetSystemMetrics(1)
    return min(1440, max(800, sw - 80)), min(920, max(600, sh - 100))


def open_game_window(webview, shown):
    """The game in its own window; returns when the window closes. Appends to shown once it's on screen."""
    try:   # its own taskbar button and icon, not Python's
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("TheLevelEverythingCompany.OutpostKestrel")
    except Exception:
        pass
    webview.settings["ALLOW_DOWNLOADS"] = True            # "Save the story" and "Save image"
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    webview.settings["SHOW_DEFAULT_MENUS"] = False         # no Back / Reload / Inspect on right-click
    width, height = window_size()
    window = webview.create_window("Outpost Kestrel", URL, width=width, height=height, min_size=(800, 600),
                                   background_color="#060911")
    window.events.shown += lambda: shown.append(True)
    GAME_WINDOW_DATA.mkdir(parents=True, exist_ok=True)
    webview.start(gui="edgechromium", private_mode=False, storage_path=str(GAME_WINDOW_DATA),
                  icon=str(HERE / "icon.ico"))


def start_game():
    """Start the game server hidden. It also stops itself if nothing has looked at it for a while."""
    python = Path(sys.executable)
    console_python = python.with_name("python.exe")
    log = open(LOG, "a", encoding="utf-8")
    log.write(f"\n--- started {time.ctime()} ---\n")
    log.flush()
    server = subprocess.Popen(
        [str(console_python if console_python.exists() else python), "-B", str(HERE / "outpost.py"),
         "--no-browser", "--quit-when-idle"],
        cwd=HERE, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW,
        env={**os.environ, "OUTPOST_PORT": str(PORT)})
    for _ in range(60):
        if game_is_up():
            return server
        if server.poll() is not None:
            break
        time.sleep(0.25)
    server.kill()
    return None


def main():
    check = "--check" in sys.argv
    server = None
    pick_port()
    if not game_is_up():
        server = start_game()
        if not server:
            if check:
                print("game couldn't start on port", PORT, "- see", LOG)
                return 1
            alert(f"The game couldn't start on port {PORT}, or something went wrong.\n\n"
                  f"Details are in:\n{LOG}")
            return 1
    webview = game_window()
    browser = find_browser()
    if check:
        print("game running:", game_is_up(), "on port", PORT, "| window:",
              "game window (WebView2)" if webview else "browser: " + (browser or "none, would use default"))
        if server:
            server.terminate()
            server.wait(timeout=10)
        print("game stopped:", not game_is_up())
        return 0
    if webview:
        shown = []
        try:
            open_game_window(webview, shown)
        except Exception:
            if not shown:
                webview = None   # the window never opened: use a browser window instead
        if webview:
            if server:
                server.terminate()
            return 0
    if not browser:
        os.startfile(URL)  # a normal tab; the game stops a few minutes after the tab closes
        return 0
    # each browser keeps its own window profile: Chrome can't safely open one Edge made, or the other way round
    profile = WINDOW_PROFILE if "msedge" in browser.lower() else WINDOW_PROFILE.with_name("window-chrome")
    profile.mkdir(parents=True, exist_ok=True)
    window = subprocess.Popen([
        browser, f"--app={URL}", f"--user-data-dir={profile}", "--window-size=1440,920",
        "--no-first-run", "--no-default-browser-check", "--disable-sync"])
    opened = time.time()
    window.wait()
    # A window that closes within seconds handed off to one already open: leave the game
    # running for it. Either way the game stops by itself once no window is watching.
    if server and time.time() - opened > 5:
        server.terminate()
    return 0


if __name__ == "__main__":
    sys.exit(main())
