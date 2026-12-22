# Outpost Kestrel. Copyright (C) 2026 The Level Everything Company.
# SPDX-License-Identifier: GPL-3.0-or-later  (see LICENSE)
"""Run Outpost Kestrel.  python outpost.py          -> opens the page
                        python outpost.py --run 8  -> prints 8 hours in the terminal (no save)
Python standard library only. Listens on this PC only."""
import contextlib
import copy
import json
import random
import os
import sys
import threading
import time
import webbrowser
from urllib.parse import parse_qs, urlsplit
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import download
import voice_pack
import engine
import sim
import tts

HERE = Path(__file__).resolve().parent
SAVE = Path(os.environ.get("OUTPOST_SAVE") or HERE / "save.json")
CAREER = SAVE.with_suffix(".career.json")   # every finished game, kept across new games
RATINGS = SAVE.with_name("ratings.json")     # your 👍/👎 on scenes: how the crew should and shouldn't talk
PORT = int(os.environ.get("OUTPOST_PORT", "8765"))
SPEEDS = (5, 10, 20, 40)      # seconds of real time per game hour
IDLE_LIMIT = int(os.environ.get("OUTPOST_IDLE", "180"))  # with --quit-when-idle
last_seen = time.time()

lock = threading.Lock()       # guards state
turn = threading.Lock()       # one thing changes the world at a time
state = None
running = False
busy = False
model = None
career = None
version = 0        # goes up every time the game changes
ahead = None       # (version it was written from, the next hour already written)
drafting = None    # the version the write-ahead worker is busy with
hold_until = 0.0   # the clock waits while the player is typing or the crew are speaking
acting = 0         # player requests in progress: no drafting while one runs


def load_career():
    try:
        data = json.loads(CAREER.read_text(encoding="utf-8"))
        return {**sim.new_career(), **data}
    except (FileNotFoundError, ValueError, TypeError):
        return sim.new_career()


def load():
    try:
        state = sim.upgrade(json.loads(SAVE.read_text(encoding="utf-8")))
        if "arcs" not in state and not state.get("ending"):   # a game saved before the story threads
            sim.start_arcs(state, random.Random(), late=True)
        return state
    except FileNotFoundError:
        return sim.new_state()
    except (ValueError, KeyError, AttributeError, TypeError):
        SAVE.replace(SAVE.with_suffix(".broken.json"))
        return sim.new_state()


def save():
    tmp = SAVE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state), encoding="utf-8")
    tmp.replace(SAVE)


def commit(new):
    """Make new the game (call with lock held)."""
    global state, version, ahead
    state = new
    version += 1
    ahead = None
    if sim.add_to_career(career, state, time.strftime("%Y-%m-%d %H:%M")):
        tmp = CAREER.with_suffix(".tmp")
        tmp.write_text(json.dumps(career), encoding="utf-8")
        tmp.replace(CAREER)
    save()


def change(fn):
    """Work on a copy so the page stays readable while the model is writing."""
    with turn:
        with lock:
            draft = copy.deepcopy(state)
        result = fn(draft)
        with lock:
            commit(draft)
        return result


@contextlib.contextmanager
def player_first():
    """The player acts: stop writing ahead so their request reaches the model first,
    and don't start a new draft until it is done."""
    global ahead, acting
    with lock:
        ahead = None
        acting += 1
    sim.cancel_background()
    try:
        yield
    finally:
        with lock:
            acting -= 1


def write_ahead():
    """While the player reads this hour, write the next one on a copy. Thrown away if anything changes."""
    global ahead, drafting
    sim._local.background = True
    while True:
        time.sleep(0.25)
        with lock:
            base, ready = version, ahead is not None and ahead[0] == version
            found = model if state["voices"] else None
            snap = None if ready or acting or state["ending"] or not found else copy.deepcopy(state)
            drafting = base if snap else None
            if snap:
                sim._stop.clear()
        if snap is None:
            continue
        try:
            sim.tick(snap, found)
        except Exception as e:  # a draft that fails is just not used
            print("write-ahead failed:", repr(e), flush=True)
            snap = None
        with lock:
            drafting = None
            if snap is not None and version == base:
                ahead = (base, snap)
                # voice the drafted lines now, so they play the moment the hour shows (repeats are cached)
                tts.prepare([l for e in snap["feed"][-4:] for l in e.get("lines", [])])


AI_CHOICES = ("auto", "builtin", "lmstudio")


def voices(wait=False):
    """The model to use right now, or None. With voices off nothing is contacted and the built-in AI is stopped.
    auto: LM Studio if it is already serving a model (so the model is never loaded twice), else the built-in AI."""
    global model
    pick = state.get("ai", "auto")
    if not state["voices"]:
        engine.stop()
        model = None
        return None
    found = sim.find_model() if pick in ("auto", "lmstudio") else None
    if found:
        engine.stop()
        sim.CHAT_URL, sim.CHAT_KEY, model = sim.LM_URL, "", found
        return model
    if pick in ("auto", "builtin") and engine.available():
        engine.start()
        if wait:
            engine.wait(120)
        if engine.status()["state"] == "ready":
            sim.CHAT_URL, sim.CHAT_KEY, model = engine.url(), engine.KEY, engine.MODEL_ID
            return model
    model = None
    return None


def advance():
    global busy, running
    busy = True
    try:
        found = voices(wait=True)
        # the next hour is usually written already; if it's being written right now, wait for it
        for _ in range(240):
            with lock:
                if not (drafting == version and found):
                    break
            time.sleep(0.25)
        with turn:
            with lock:
                ready = ahead is not None and ahead[0] == version
                if ready:
                    commit(ahead[1])
        if not ready:
            change(lambda s: sim.tick(s, found))
        if state["ending"]:
            running = False
    finally:
        busy = False


def clock():
    last = 0.0
    while True:
        time.sleep(1)
        with lock:
            wait = state["speed"]
        if running and time.time() - last >= wait and time.time() >= hold_until:
            try:
                advance()
            except Exception as e:  # keep the clock alive, show the reason in the window
                print("tick failed:", repr(e))
            last = time.time()


# the rules files as they were when this window started: if they change, the page says to restart
WATCHED = ("sim.py", "story.py", "outpost.py", "tts.py", "index.html")
STARTED_WITH = {f: (HERE / f).stat().st_mtime for f in WATCHED if (HERE / f).exists()}


def stale():
    """True when the game's files changed after this window started (an update is waiting for a restart)."""
    for f, t in STARTED_WITH.items():
        try:
            if (HERE / f).stat().st_mtime > t + 1:
                return True
        except OSError:
            pass
    return False


def view():
    global model
    if (state.get("voices") and model is None and state.get("ai", "auto") != "lmstudio"
            and engine.status()["state"] == "ready"):   # the built-in AI just finished loading: say so at once
        sim.CHAT_URL, sim.CHAT_KEY, model = engine.url(), engine.KEY, engine.MODEL_ID
    with lock:
        return {**{k: v for k, v in state.items() if k != "early_feed"}, "running": running, "busy": busy, "model": model, "career": career,
                "scenarios": {k: {"title": v["title"], "blurb": v["blurb"], "level": v["level"],
                                  "locked": bool(v.get("locked")) and v["locked"] not in sim.unlocks(career),
                                  "how": sim.UNLOCKS[v["locked"]][2] if v.get("locked") else ""}
                              for k, v in sim.SCENARIOS.items()},
                "unlocks": sim.unlocks(career),
                "identities": {k: {"title": v["title"], "pitch": v["pitch"]} for k, v in sim.story.IDENTITIES.items()},
                "you_are": {"title": sim.identity_text(state, "title"), "pitch": sim.identity_text(state, "pitch")},
                "unlock_list": {k: list(v[:3]) for k, v in sim.UNLOCKS.items()},
                "achievements": {k: {"name": v[0], "how": v[1]} for k, v in sim.ACHIEVEMENTS.items()},
                "ahead": ahead is not None and ahead[0] == version, "drafting": drafting is not None,
                "piper": {"on": tts.available(), "engines": tts.engines(),
                          "cast": {"piper": {n: c[0] for n, c in tts.CAST.items()}, "kokoro": {n: c[0] for n, c in tts.KCAST.items()}},
                          "choices": {e: tts.choices(e) for e in tts.ENGINES}, "pack": voice_pack.status()},
                "ai": {"pick": state.get("ai", "auto"), "builtin": engine.status(), "download": download.status(),
                       "using": "builtin" if model == engine.MODEL_ID else "lmstudio" if model else ""},
                "costs": sim.COSTS, "signal_max": sim.SIGNAL_MAX, "signal_every": sim.SIGNAL_EVERY,
                "order_help": [sim.order_help(state, m) if not m["status"] else ["", ""] for m in state.get("missions", [])],
                "stale": stale(),
                "cast": {n: {"role": c["role"], "goal": c["goal"], "secret": state["secrets"][n]}
                         for n, c in sim.CREW.items()}}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def local_only(self):
        # refuse other host names, so a web page elsewhere cannot reach this server
        return self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")

    def reply(self, code, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        global last_seen
        if not self.local_only():
            return self.reply(403, {"error": "local only"})
        last_seen = time.time()
        if self.path == "/icon.png" and (HERE / "icon.png").exists():
            return self.reply(200, (HERE / "icon.png").read_bytes(), "image/png")
        if self.path == "/":
            return self.reply(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        if self.path in ("/audio/intro.wav", "/audio/menu.wav") and (HERE / self.path[1:]).exists():
            return self.reply(200, (HERE / self.path[1:]).read_bytes(), "audio/wav")
        if self.path == "/audio/intro.json" and (HERE / "audio" / "intro.json").exists():
            return self.reply(200, (HERE / "audio" / "intro.json").read_bytes(), "application/json")
        if self.path == "/state":
            return self.reply(200, view())
        if self.path == "/early-story":   # the lines that fell off the live log, for "Save the story"
            with lock:
                return self.reply(200, {"early": state.get("early_feed", [])})
        if self.path.startswith("/voice?"):
            q = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}
            try:
                audio = tts.make(q.get("who", ""), q.get("text", ""), q.get("v"), q.get("e"))
            except Exception as e:
                print("voice failed:", repr(e), flush=True)
                audio = None
            if audio:
                return self.reply(200, audio, "audio/wav")
            return self.reply(404, {"error": "no voice"})
        self.reply(404, {"error": "not found"})

    def do_POST(self):
        global running, state, last_seen, hold_until
        if not self.local_only() or self.headers.get("Content-Type") != "application/json":
            return self.reply(403, {"error": "local only"})
        last_seen = time.time()
        try:
            size = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(min(size, 4000)) or b"{}")
            action = body.get("action")
        except (ValueError, AttributeError):
            return self.reply(400, {"error": "bad request"})
        # names, keys and picks are plain text: a list or object here would crash a lookup further in
        if not isinstance(action, str) or any(not isinstance(body.get(k), (str, type(None)))
                                              for k in ("who", "scenario", "identity", "storyteller", "engine", "ai")):
            return self.reply(400, {"error": "bad request"})
        if action in ("play", "pause"):
            running = action == "play"
        elif action == "hold":   # typing, or the crew are still speaking: don't start the next hour yet
            secs = body.get("seconds")
            hold_until = time.time() + (min(float(secs), 30) if isinstance(secs, (int, float)) else 8)
            return self.reply(200, {"ok": True})
        elif action == "rate":   # 👍/👎 on a scene: kept in ratings.json, used in every scene after
            with lock:   # no need to stop the scene being written ahead: this only marks one entry
                ok = sim.rate(state, body.get("id"), body.get("verdict"), str(body.get("reason") or ""))
            if ok:
                sim.save_taste(RATINGS)
            return self.reply(200 if ok else 400, {"ok": bool(ok), "liked": len(sim.TASTE["liked"]),
                                                   "disliked": len(sim.TASTE["disliked"])})
        elif action == "cast":   # the player's own voice picks, used when lines are voiced ahead
            tts.set_cast(body.get("engine"), body.get("picks"))
            return self.reply(200, {"ok": True})
        elif action == "model":   # the player asked for the built-in AI's model (first run), or to pause it
            if body.get("op") == "cancel":
                download.cancel()
            elif body.get("op") == "start":
                download.start()
            return self.reply(200, download.status())
        elif action == "voicepack":   # the player asked for the fast voices (Piper), or to pause them
            if body.get("op") == "cancel":
                voice_pack.cancel()
            elif body.get("op") == "start":
                voice_pack.start()
            return self.reply(200, voice_pack.status())
        elif action == "warm":   # the opening is playing: look for the model now, so the first hour starts writing
            threading.Thread(target=voices, kwargs={"wait": True}, daemon=True).start()
            return self.reply(200, {"ok": True})
        elif action == "step":
            if not busy:
                threading.Thread(target=advance, daemon=True).start()
        elif action == "reset":
            running = False
            with player_first(), turn, lock:
                keep = {k: state[k] for k in ("voices", "storyteller", "speed", "ai") if k in state}
                if body.get("storyteller") in sim.STORYTELLERS:
                    keep["storyteller"] = body["storyteller"]
                scenario = body.get("scenario") if body.get("scenario") in sim.SCENARIOS else "late"
                needs = sim.SCENARIOS[scenario].get("locked")
                if needs and needs not in sim.unlocks(career):
                    scenario = "late"
                before = [a["id"] for a in state.get("arcs", [])]
                who = body.get("identity") if body.get("identity") in sim.story.IDENTITIES else None
                fresh = sim.new_state(scenario=scenario, avoid=before, identity=who)
                if SAVE.exists():
                    SAVE.replace(SAVE.with_suffix(".previous.json"))
                commit({**fresh, **keep})
        elif action == "settings":
            def apply(s):
                if isinstance(body.get("voices"), bool):
                    s["voices"] = body["voices"]
                if body.get("storyteller") in sim.STORYTELLERS:
                    s["storyteller"] = body["storyteller"]
                if type(body.get("speed")) is int and body["speed"] in SPEEDS:
                    s["speed"] = body["speed"]
                if body.get("ai") in AI_CHOICES:
                    s["ai"] = body["ai"]
            with player_first():
                change(apply)
                voices()
        else:
            who, text = body.get("who"), str(body.get("text") or "")
            with player_first():   # your move goes before the crew's next scene
                if action == "talk":
                    found = voices(wait=True)
                    done = change(lambda s: sim.talk(s, who, text, found))
                    if done:
                        call = next((e for e in reversed(state["feed"]) if e["title"].startswith("Intercom to")), None)
                        if call:
                            tts.prepare([l for l in call["lines"] if l[0] != "You"], urgent=True)
                elif action in sim.UNLOCKS and action not in sim.unlocks(career):
                    return self.reply(400, {"error": "Not unlocked yet: " + sim.UNLOCKS[action][2]})
                else:
                    done = change(lambda s: sim.meddle(s, action, who, text))
            if not done:
                if state["ending"]:
                    return self.reply(400, {"error": "The game is over. Start a new one from New game."})
                if action == "favor":
                    return self.reply(400, {"error": "Your contact does one favour a day, and has to be free and "
                                                     "aboard. Planting proof needs a target who isn't them."})
                cost = sim.COSTS.get(action, 0)
                if action != "talk" and state["signal"] < cost:
                    return self.reply(400, {"error": f"Not enough signal: that needs {cost}, you have {state['signal']}."})
                return self.reply(400, {"error": "pick someone alive and type something"})
        self.reply(200, view())


def run_in_terminal(hours):
    s = sim.new_state()
    found = sim.find_model()
    print("model:", found or "none (stand-in lines)")
    for _ in range(hours):
        before = len(s["feed"])
        if s["ending"]:
            break
        started = time.time()
        sim.tick(s, found)
        for e in s["feed"][before:]:
            print(f"\n[day {e['day']} {e['hour']:02}:00] {e['title']} - {e['text']}")
            for who, said in e["lines"]:
                print(f"  {who}: {said}")
        print(f"  ({time.time() - started:.1f}s)", flush=True)


def quit_when_idle():
    """Stop once no window has checked in for a while (the window was closed)."""
    while True:
        time.sleep(5)
        if time.time() - last_seen > IDLE_LIMIT:
            with turn, lock:  # never stop halfway through a save
                print("no window for", IDLE_LIMIT, "seconds: stopping", flush=True)
                engine.stop()
                os._exit(0)


def main():
    global state, model, career
    if len(sys.argv) > 2 and sys.argv[1] == "--run":
        return run_in_terminal(int(sys.argv[2]))
    state = load()
    career = load_career()
    voices()
    sim.load_taste(RATINGS)
    tts.warm()
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    threading.Thread(target=clock, daemon=True).start()
    threading.Thread(target=write_ahead, daemon=True).start()
    if "--quit-when-idle" in sys.argv:
        threading.Thread(target=quit_when_idle, daemon=True).start()
    url = f"http://127.0.0.1:{PORT}/"
    print("Outpost Kestrel is at", url, "(close this window to stop)")
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    server.serve_forever()


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    main()
