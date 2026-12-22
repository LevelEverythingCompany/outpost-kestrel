# Outpost Kestrel. Copyright (C) 2026 The Level Everything Company.
# SPDX-License-Identifier: GPL-3.0-or-later  (see LICENSE)
"""python -B test_outpost.py   Never contacts LM Studio: a fake model stands in."""
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

asked = []
bodies = []


class FakeLM(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, body):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        asked.append("models")
        self.send({"data": [{"id": "fake", "type": "llm", "state": "loaded"}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        prompt = body["messages"][-1]["content"]
        asked.append(prompt)
        bodies.append(body)
        if prompt.startswith("Secret:"):
            text = "Yes." if "deleted the message" in prompt else "No."
        elif "intercom" in prompt and "confess" in prompt.lower():
            text = "Vex: Fine. I deleted the message. The rescue was cancelled weeks ago."
        elif "intercom" in prompt:
            text = "<think>hm</think> Vex: *sighs* Who is asking?"
        elif prompt.startswith("What happened today"):
            text = "Dear diary, long shift. The old girl coughed twice and nobody noticed. Third sentence goes."
        else:
            a = re.search(r"\n1\. (\w+):", prompt).group(1)   # the first line of the planned scene
            second = re.search(r"\n2\. (\w+):", prompt)
            text = f"{a}: *taps console* Testing one two." + (f"\n{second.group(1)}: Loud and clear." if second else "")
        self.send({"choices": [{"message": {"content": text}}]})


fake = ThreadingHTTPServer(("127.0.0.1", 0), FakeLM)
threading.Thread(target=fake.serve_forever, daemon=True).start()
os.environ["OUTPOST_LM_URL"] = f"http://127.0.0.1:{fake.server_port}"
os.environ["OUTPOST_ENGINE"] = "off"   # never start the real built-in AI in tests
import sim  # noqa: E402  (must read the fake address)


def check_model_path():
    assert sim.find_model() == "fake"
    state, rng = sim.new_state(), random.Random(3)
    while not any(e["lines"] for e in state["feed"]):
        sim.tick(state, "fake", rng)
    scene = [e for e in state["feed"] if e["lines"]][0]
    assert scene["lines"][0][1] == "Testing one two.", scene
    assert sim.talk(state, "Vex", "Are you lying?", "fake")
    assert state["feed"][-1]["lines"] == [["You", "Are you lying?"], ["Vex", "Who is asking?"]]
    assert not sim.talk(state, "Vex", "   ", "fake")
    # what you just did reaches the next scenes: the writer is told to react to it
    assert sim.meddle(state, "blackout")
    bodies.clear()
    while not any("Just happened" in b["messages"][-1]["content"] for b in bodies):
        sim.tick(state, "fake", rng)
        assert sim.clock_hours(state) - state["news"][-1]["at"] <= sim.NEWS_HOURS, "no scene reacted in time"
    assert any("The power just failed" in b["messages"][-1]["content"] for b in bodies)
    # voices off: the written lines react too
    off = sim.new_state(random.Random(8))
    sim.meddle(off, "meteor")
    reacted = False
    for _ in range(sim.NEWS_HOURS):
        n = len(off["feed"])
        sim.tick(off, None, rng)
        said = [t for e in off["feed"][n:] for _, t in e["lines"]]
        reacted |= any(t in [x for pair in sim.STAND_IN_NEWS["Meteor strike"] for x in pair] for t in said)
    assert reacted or not any(e["lines"] for e in off["feed"][-sim.NEWS_HOURS:]),         [(e["hour"], e["kind"], e.get("beat"), e["title"], e["lines"]) for e in off["feed"][-sim.NEWS_HOURS - 3:]]


def check_memory():
    state, rng = sim.new_state(random.Random(5)), random.Random(5)
    while state["day"] < 3 and not state["ending"]:
        sim.tick(state, "fake", rng)
    people = state["crew"].values()
    voiced = [d for p in people for d in p["diary"] if d["voiced"]]
    assert voiced and voiced[0]["text"] == "Long shift. The old girl coughed twice and nobody noticed.", voiced[:1]
    assert not state["diary_queue"] or len(state["diary_queue"]) <= len(state["crew"])
    assert any(p["about"] for p in people)
    assert all(len(notes) <= 4 for p in people for notes in p["about"].values())
    for n in sim.alive(state):
        assert len(sim.recall(state, n)) <= 420 + 3 * 10, n

    # the intercom remembers earlier calls and replays them as a conversation
    who = sim.alive(state)[0]
    sim.talk(state, who, "First call.", "fake")
    sim.talk(state, who, "Second call.", "fake")
    turns = bodies[-1]["messages"]
    assert any("First call." in t["content"] for t in turns if t["role"] == "user"), turns
    assert any(t["role"] == "assistant" and t["content"] == "Who is asking?" for t in turns)
    assert [h["you"] for h in state["crew"][who]["heard"][-2:]] == ["First call.", "Second call."]

    # chatbot phrases, repeats and self-address are cleaned out
    lines = sim.clean_lines(state, [["Vex", "We're in this together, people."], ["Juno", "Frag it, the coupling's cooked."],
                                    ["Vex", "Commander, get the scrubbers going."], ["Rook", "Frag it, the coupling's cooked!"]])
    assert lines == [["Juno", "Frag it, the coupling's cooked."], ["Vex", "Get the scrubbers going."]], lines
    assert sim.first_person("Pim and Rook got along", "Rook") == "Pim and I got along"
    assert sim.first_person("Rook and Vex fought over food", "Rook") == "Vex and I fought over food"
    assert sim.first_person("Okafor confronted Rook: a thing", "Rook") == "Okafor confronted me: a thing"

    # without voices nothing is asked and the queue stays small
    quiet = sim.new_state(random.Random(6))
    before = len(asked)
    for _ in range(60):
        sim.tick(quiet, None, rng)
    assert len(asked) == before and len(quiet["diary_queue"]) <= len(quiet["crew"])
    print(f"  {len(voiced)} voiced diary entries, intercom history replayed, filters work")


def check_orders_and_confessions():
    state = sim.new_state(random.Random(8))
    assert len(state["missions"]) == 3 and all(m["text"] and "{" not in m["text"] for m in state["missions"])
    assert not {"rescue", "pod"} <= {m["id"] for m in state["missions"]}

    # words on the intercom shift feelings, once a day per pair
    before = state["crew"]["Pim"]["feelings"]["Rook"]
    sim.talk(state, "Pim", "Rook is a liar, don't trust him.", None)
    sim.talk(state, "Pim", "Rook is a liar, don't trust him.", None)
    assert state["crew"]["Pim"]["feelings"]["Rook"] == before - 2
    assert [e["text"] for e in state["feed"][-2:]] == ["Pim cooled on Rook.", ""]
    assert sim.tone_of("Juno doesn't trust you") == -1 and sim.tone_of("Juno likes you") == 1
    assert sim.tone_of("Juno is not a liar") == 1 and sim.tone_of("the radio is broken") == 0

    # a confession on the intercom is noticed, then can be broadcast
    state["secrets"]["Vex"] = "the rescue ship was cancelled weeks ago and Vex deleted the message"
    sim.talk(state, "Vex", "Where were you?", "fake")
    assert "Vex" not in state["you_know"]
    sim.talk(state, "Vex", "Confess. Now.", "fake")
    assert state["you_know"] == ["Vex"] and state["feed"][-1]["title"] == "Vex let it slip"
    for m in state["missions"]:
        if m["id"] == "confessor":
            assert m["status"] == "done"
    assert sim.pushy("What are you hiding?") and not sim.pushy("How's the radio?")
    rook = "Rook sold half the emergency rations to the last supply ship"
    assert sim.confessed(None, "Rook", "I sold half the rations, chief.", rook, cracked=True)
    assert not sim.confessed(None, "Rook", "Nice weather in the void.", rook, cracked=True)
    assert not sim.meddle(state, "broadcast", "Juno")  # you don't know Juno's secret
    assert sim.meddle(state, "broadcast", "Vex")
    assert all("Vex" in state["crew"][n]["knows"] for n in sim.alive(state) if n != "Vex")
    assert not sim.meddle(state, "broadcast", "Vex")    # only once

    # orders settle, and the ending gives a rank
    state["missions"] = [{"id": "lifeguard", "who": "Juno", "text": "Keep Juno alive to the end.", "status": None},
                         {"id": "pod", "who": "Vex", "text": "Pod.", "status": None},
                         {"id": "truth", "who": "Pim", "text": "Truth.", "status": None}]
    sim.end(state, "rescue", "Saved", "Help came.")
    assert [m["status"] for m in state["missions"]] == ["done", "failed", "failed"]
    assert state["feed"][-1]["text"] == "1 of 3 done. Rank: Background noise."
    assert sorted(sim.saved(state)) == sorted(sim.alive(state))
    # on a pod ending only the two aboard got out: anyone left behind fails "get them off alive"
    pod = sim.new_state(random.Random(4))
    pod["missions"] = [{"id": "lifeguard", "who": "Juno", "text": "x", "status": None},
                       {"id": "lifeguard", "who": "Rook", "text": "x", "status": None}]
    sim.end(pod, "pod", "Pod", "x", ["Rook", "Pim"])
    assert [m["status"] for m in pod["missions"]] == ["failed", "done"] and sim.saved(pod) == ["Rook", "Pim"]
    assert not sim.ACHIEVEMENTS["all_hands"][2](sim.new_career(), pod)
    old_end = sim.new_state(random.Random(4))
    old_end["ending"] = {"kind": "rescue", "title": "", "text": ""}     # saved before "saved" existed
    assert sim.saved(old_end) == sim.alive(old_end)

    # an old save with the first kind of orders gets new ones
    old = sim.new_state(random.Random(9))
    old["missions"] = [{"id": "radio", "text": "Get the radio past 75%.", "status": None}]
    assert all(m["id"] in sim.MISSIONS and m["who"] for m in sim.upgrade(old)["missions"])
    print("  orders settle, intercom shifts feelings once a day, confession noticed and broadcast")
    # with voices off they still answer in their own words, and crack on the third push
    for c in sim.CREW.values():
        for x in c["secrets"]:
            confession, hint = sim.CONFESSIONS[x]   # every secret has a written confession and hint
            assert confession != hint and len(confession) < 140
    state = sim.new_state(random.Random(3))
    sim.talk(state, "Rook", "hey there", None)
    assert state["feed"][-1]["lines"][1][1] in sum(sim.DODGES["Rook"], [])
    replies = []
    for _ in range(3):
        sim.talk(state, "Rook", "What are you hiding? Tell me the truth.", None)
        replies.append(state["feed"][-1]["lines"][1][1] if state["feed"][-1]["title"].startswith("Intercom")
                       else state["feed"][-2]["lines"][1][1])
    assert replies[1] == sim.CONFESSIONS[state["secrets"]["Rook"]][1]      # second push: a hint
    assert replies[2] == sim.CONFESSIONS[state["secrets"]["Rook"]][0]      # third: they crack
    assert state["you_know"] == ["Rook"] and state["feed"][-1]["title"] == "Rook let it slip"
    assert sim.meddle(state, "broadcast", "Rook")
    print("  voices off: written replies, a hint on the second push, a confession on the third")
    # a reply that only repeats what you said is dropped; word roots match across endings and short words
    assert sim.drop_echo("I know your secret. Confess. Who told you that?", "I know your secret. Confess.") == "Who told you that?"
    assert sim.drop_echo("Say it. Now.", "Say it.") == ""
    assert {"hold", "key", "pod"} <= sim.stems("He holds the key to the pod") and "the" not in sim.stems("the")
    assert sim.stems("stripping") == sim.stems("strips")
    # calling someone by the name of a person who isn't in the room gets the listener's name instead
    fixed = sim.clean_lines(sim.new_state(random.Random(1)), [["Vex", "Negative, Rook. Not now."],
                                                              ["Okafor", "Juno, sit. Rook told me."]], ("Vex", "Okafor"))
    assert fixed == [["Vex", "Negative, Okafor. Not now."], ["Okafor", "Vex, sit. Rook told me."]], fixed


def check_scenarios():
    for key in sim.SCENARIOS:
        state = sim.new_state(random.Random(4), key)
        assert state["scenario"] == key and state["feed"][0]["text"] == sim.SCENARIOS[key]["intro"]
        rng = random.Random(4)
        for _ in range(40):
            sim.tick(state, None, rng)
    q = sim.new_state(random.Random(1), "quarantine")
    assert "Sable" in q["crew"] and q["sick"] == ["Sable"] and "sickness" in q["secrets"]["Sable"]
    p = sim.new_state(random.Random(1), "powder")
    assert all(f <= 0 for n, c in p["crew"].items() for f in c["feelings"].values())
    assert sum(c["feelings"]["Vex"] for n, c in p["crew"].items() if n != "Vex") < -8
    t = sim.new_state(random.Random(1), "thin")
    assert t["supplies"]["oxygen"] == 75
    assert sim.new_state(random.Random(1), "nonsense")["scenario"] == "late"
    print("  4 scenarios start right and run 40 hours")


def check_signal():
    state, rng = sim.new_state(random.Random(2)), random.Random(2)
    assert state["signal"] == 3
    assert sim.meddle(state, "crate", "Vex") and state["signal"] == 0
    assert not sim.meddle(state, "meteor", "Vex"), "no signal, no meteor"
    sim.meddle(state, "meteor", "Vex", rng=rng, by="Station event")   # the storyteller doesn't pay
    assert state["signal"] == 0
    assert not sim.meddle(state, "rumor", "Vex", "") and state["signal"] == 0, "a failed action is free"
    for _ in range(sim.SIGNAL_EVERY * 10):
        sim.tick(state, None, rng)
        if state["ending"]:
            break
    assert 1 <= state["signal"] <= sim.SIGNAL_MAX
    print(f"  signal spends, refuses, refills to at most {sim.SIGNAL_MAX}")


def check_career_and_story():
    career = sim.new_career()
    for seed, scenario in ((1, "late"), (2, "thin"), (3, "late")):
        state, rng = sim.new_state(random.Random(seed), scenario), random.Random(seed)
        assert not sim.add_to_career(career, state)          # not finished yet
        while not state["ending"]:
            sim.tick(state, None, rng)
        assert sim.add_to_career(career, state, "now")
        assert not sim.add_to_career(career, state)          # never twice
        assert state["story"] and all(m["title"] for m in state["story"])
        assert any(m["title"].endswith(" is dead") or m["title"] == "Station meeting" or m["title"].startswith("Radio")
                   or m["title"] == "Order complete" or " confronted " in m["text"] for m in state["story"])
    assert career["games"] == 3 and sum(career["endings"].values()) == 3
    assert career["orders_total"] == 9 and 0 <= career["orders_done"] <= 9
    assert set(career["best"]) == {"late", "thin"} and len(career["history"]) == 3
    assert not any(m["text"].startswith(sim.NO_VOTE) for m in state["story"])
    print(f"  3 games recorded: {career['endings']}, orders {career['orders_done']}/9, {len(state['story'])} story moments in the last")
    assert "first_light" in career["achievements"] and career["achievements"]["first_light"] == "now"
    # achievements unlock once, and only when earned
    career = sim.new_career()
    state = sim.new_state(random.Random(5), "thin")
    state["ending"] = {"kind": "rescue", "title": "x", "text": "x"}
    for m in state["missions"]:
        m["status"] = "done"
    state["stats"]["spent"] = 9
    state["broadcast"] = ["Vex"]
    assert sim.add_to_career(career, state, "t")
    got = set(state["unlocked"])
    assert {"first_light", "ghost", "all_hands", "thin_air", "town_crier"} <= got, got
    assert not {"light_touch", "cupid", "survivor", "last_one", "mutineer"} & got, got
    again = sim.new_state(random.Random(6), "late")
    again["ending"] = {"kind": "lost", "title": "x", "text": "x"}
    for m in again["missions"]:
        m["status"] = "done"
    assert sim.add_to_career(career, again, "t2")
    assert "light_touch" in again["unlocked"] and "first_light" not in again["unlocked"]
    old = {"games": 2, "endings": {"rescue": 1}, "orders_done": 1, "orders_total": 6, "best": {}, "history": []}
    assert sim.add_to_career(old, sim.new_state(random.Random(7)) | {"ending": {"kind": "lost", "title": "", "text": ""}})
    assert old["games"] == 3 and "first_light" in old["achievements"]   # old career files still work
    print(f"  achievements: {len(sim.ACHIEVEMENTS)} defined, unlock once and only when earned")


def check_rules():
    endings, days, votes = Counter(), [], 0
    for seed in range(600):
        rng, state = random.Random(seed), sim.new_state()
        state["storyteller"] = sim.STORYTELLERS[seed % 3]
        for _ in range(600):
            sim.tick(state, None, rng)
            assert all(0 <= v <= 100 for v in state["supplies"].values())
            for person in state["crew"].values():
                assert 0 <= person["health"] <= 100
                assert person["alive"] == (person["health"] > 0)
                assert all(-10 <= f <= 10 for f in person["feelings"].values())
            votes += any(e["title"] == "Station meeting" and (e["day"], e["hour"]) ==
                         (state["day"], state["hour"]) for e in state["feed"][-6:])
            if state["ending"]:
                break
        assert state["ending"], f"game {seed} never ended"
        endings[state["ending"]["kind"]] += 1
        days.append(state["day"])
        before = json.dumps(state)
        sim.tick(state, None, rng)
        assert not sim.meddle(state, "meteor") and json.dumps(state) == before
    assert set(endings) >= {"rescue", "pod", "lost"}, endings
    days.sort()
    print(f"  600 games: {dict(endings)}, days to end: shortest {days[0]}, "
          f"middle {days[300]}, longest {days[-1]}, meetings seen {votes}")


def check_plans():
    followed = total = 0
    for seed in range(100):
        rng, state = random.Random(seed), sim.new_state()
        while not state["ending"]:
            sim.tick(state, None, rng)
            if state["ending"]:
                break
            for name in sim.free(state):
                person = state["crew"][name]
                todo = person["plan"]
                assert todo and todo["text"] and todo["target"] != name, (name, todo)
                if todo["room"]:
                    assert person["room"] == todo["room"]
                elif todo["target"] in sim.free(state):
                    total += 1
                    followed += person["room"] == state["crew"][todo["target"]]["room"]
    # a meeting can lock someone up after the walk, so allow a little slack
    assert followed / total > 0.9, (followed, total)
    print(f"  followers reached their person {followed / total:.0%} of the time")


def check_secrets_and_views():
    seen = {n: set() for n in sim.CREW}
    thoughts = 0
    for seed in range(80):
        rng = random.Random(seed)
        state = sim.new_state(rng)
        mine = dict(state["secrets"])
        for name, text in mine.items():
            seen[name].add(text)
        while not state["ending"]:
            sim.tick(state, None, rng)
        thoughts += sum(bool(p["view"]) for p in state["crew"].values())
        truths = [e["text"].lower() for e in state["feed"] if e["title"].startswith("The truth")]
        assert truths == [mine[n].lower() + "." for n in state["crew"]]
    assert all(len(seen[n]) == 3 for n in sim.CREW if n != "Sable"), seen
    assert thoughts > 0
    print(f"  all 15 secrets came up; {thoughts} opinions formed in 80 games")


def check_stranger():
    state, rng = sim.new_state(), random.Random(2)
    assert "Sable" not in state["crew"]
    assert sim.meddle(state, "stranger", rng=rng) and not sim.meddle(state, "stranger", rng=rng)
    # the pod is an event now: the crew gather at the airlock, then Sable climbs out and is met in the galley
    assert "Sable" not in state["crew"] and state["crisis"]["kind"] == "dock"
    titles = []
    for _ in range(6):
        before = len(state["feed"])
        sim.tick(state, None, rng)
        titles += [e["title"] for e in state["feed"][before:]]
    assert "A pod docked" in titles and "Settling in" in titles and not state["crisis"], titles
    assert sum(t.startswith(("Airlock:", "Galley:")) for t in titles) >= 2, titles
    assert len(state["crew"]) == 6 and len(state["crew"]["Sable"]["feelings"]) == 5
    assert all("Sable" in p["feelings"] for n, p in state["crew"].items() if n != "Sable")
    came = {"classic": 0, "calm": 0}
    for style in came:
        for seed in range(100):
            rng = random.Random(seed)
            state = sim.new_state(rng)
            state["storyteller"] = style
            while not state["ending"]:
                sim.tick(state, None, rng)
            came[style] += "Sable" in state["crew"]
    assert came["calm"] == 0 and came["classic"] > 80, came
    print(f"  stranger arrived in {came['classic']} of 100 classic games, never in calm")


def check_romance_and_sickness():
    couples = breakups = spread = cured = deaths = 0
    for seed in range(300):
        rng = random.Random(seed)
        state = sim.new_state(rng)
        state["secrets"]["Sable"] = sim.CREW["Sable"]["secrets"][2]   # the cough
        while not state["ending"]:
            before = len(state["feed"])
            sim.tick(state, None, rng)
            for e in state["feed"][before:]:
                couples += e["title"] == "A new couple"
                breakups += e["title"] == "A breakup"
                cured += e["title"].endswith("is over the cough")
                deaths += e["title"].endswith("is dead") and "cough" in e["text"]
            seen = [n for c in state["couples"] for n in c]
            assert len(seen) == len(set(seen)), state["couples"]
            assert all(state["crew"][n]["alive"] for n in seen), state["couples"]
            for a, b in state["couples"]:
                assert state["crew"][a]["feelings"][b] >= 0 and state["crew"][b]["feelings"][a] >= 0
            assert all(state["crew"][n]["alive"] for n in state["sick"])
        spread += len([n for n in state["crew"] if n != "Sable"
                       and any(m.endswith("cough I can't shake.") for m in state["crew"][n]["memories"])])
    assert couples and breakups and cured, (couples, breakups, cured)
    print(f"  300 coughing games: {couples} couples, {breakups} breakups, "
          f"{spread} caught it, {cured} cured, {deaths} died of it")


def check_old_save():
    state = sim.new_state()
    for key in ("radio", "key", "ending", "commander", "storyteller", "voices", "today", "secrets", "couples", "sick",
                "diary_queue", "recent_pairs"):
        del state[key]
    for person in state["crew"].values():
        for key in ("health", "alive", "locked", "core", "plan", "view", "about", "diary", "heard"):
            del person[key]
    sim.tick(state, None, random.Random(1))
    assert state["hour"] == 9 and state["crew"]["Vex"]["alive"]


def check_server():
    here = Path(__file__).resolve().parent
    port = 8798
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "OUTPOST_PORT": str(port), "OUTPOST_SAVE": f"{tmp}/save.json"}
        run = subprocess.Popen([sys.executable, "-B", str(here / "outpost.py"), "--no-browser"],
                               env=env, stdout=subprocess.DEVNULL)
        base = f"http://127.0.0.1:{port}"

        def act(**body):
            req = urllib.request.Request(base + "/act", json.dumps(body).encode(),
                                         {"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)

        try:
            for _ in range(50):
                try:
                    urllib.request.urlopen(base + "/state", timeout=2).close()
                    break
                except OSError:
                    time.sleep(0.2)
            assert act(action="settings", voices=False, storyteller="chaos")["model"] is None
            time.sleep(1)   # a draft started before voices went off may still be landing
            asked.clear()
            act(action="step")
            start = act(action="settings")["signal"]
            assert start == 3
            act(action="evidence", who="Rook")
            assert act(action="meteor", who="Vex")["signal"] == 0
            try:
                act(action="crate", who="Vex")
                raise AssertionError("a crate with no signal was accepted")
            except urllib.error.HTTPError as e:
                assert "Not enough signal" in json.load(e)["error"]
            act(action="reset")
            act(action="rumor", who="Pim", text="the soup is poisoned")
            act(action="stranger", who="Vex")
            state = act(action="talk", who="Juno", text="hello")
            assert state["feed"][-1]["lines"][1][1] in sim.DODGES["Juno"][0]
            assert not asked, "voices off must not contact the model"
            state = act(action="reset")
            assert state["storyteller"] == "chaos" and state["voices"] is False
            assert act(action="settings", speed=5)["speed"] == 5
            assert act(action="settings", speed=7)["speed"] == 5, "only listed speeds"
            assert act(action="settings", speed=True)["speed"] == 5, "true is not a speed"
            assert act(action="reset")["speed"] == 5, "speed survives a new game"
            assert act(action="settings", voices=True)["model"] == "fake"
            for bad in ({"action": "talk", "who": "Nobody", "text": "hi"}, {"action": "nope"}):
                try:
                    act(**bad)
                    raise AssertionError(f"accepted {bad}")
                except urllib.error.HTTPError as e:
                    assert e.code == 400
            try:
                urllib.request.urlopen(urllib.request.Request(
                    base + "/state", headers={"Host": "elsewhere.example"}), timeout=5)
                raise AssertionError("accepted a foreign host name")
            except urllib.error.HTTPError as e:
                assert e.code == 403

            # with a model, the next hour is written ahead: stepping uses it at once, and the player
            # acting throws the draft away so their request goes first
            def wait_for(test, secs=20):
                end = time.time() + secs
                while time.time() < end:
                    s = json.load(urllib.request.urlopen(base + "/state", timeout=5))
                    if test(s):
                        return s
                    time.sleep(0.1)
                raise AssertionError("timed out")
            before = wait_for(lambda s: s["ahead"])
            started = time.time()
            act(action="step")
            after = wait_for(lambda s: (s["day"], s["hour"]) != (before["day"], before["hour"]))
            assert time.time() - started < 2, "a written-ahead hour should arrive at once"
            wait_for(lambda s: s["ahead"])
            assert not act(action="talk", who=sim.alive(after)[0], text="hello there")["ahead"]
            hold = act(action="hold", seconds=5)
            assert hold == {"ok": True}

            # malformed requests: a clean 400, the server keeps going, and a bad reset keeps the save
            saved = Path(tmp) / "save.json"
            act(action="step")
            for _ in range(50):
                if saved.exists():
                    break
                time.sleep(0.1)
            for bad in ({"action": "talk", "who": ["Vex"], "text": "hi"}, {"action": "talk", "who": {"a": 1}},
                        {"action": "reset", "scenario": ["deep"]}, {"action": "reset", "identity": {"x": 1}},
                        {"action": ["play"]}, {"action": "favor", "who": [1], "text": "plant"}):
                try:
                    act(**bad)
                    raise AssertionError(f"accepted {bad}")
                except urllib.error.HTTPError as e:
                    assert e.code == 400, (bad, e.code)
            assert saved.exists(), "a rejected reset moved the save aside"
            assert act(action="settings")["day"] >= 1

            # the title screen's intro and menu music
            for name in ("intro", "menu"):
                if (here / "audio" / f"{name}.wav").exists():
                    with urllib.request.urlopen(f"{base}/audio/{name}.wav", timeout=10) as r:
                        assert r.read(4) == b"RIFF"
            try:
                urllib.request.urlopen(f"{base}/audio/../save.json", timeout=5)
                raise AssertionError("served a file outside the audio list")
            except urllib.error.HTTPError as e:
                assert e.code == 404

            # Piper: the page gets a WAV for a crew line (or a clean 404 when Piper isn't installed)
            import tts
            q = urllib.parse.urlencode({"who": "Vex", "text": "Seal the airlock. (sighs) Now."})
            if tts.available():
                with urllib.request.urlopen(f"{base}/voice?{q}", timeout=30) as r:
                    assert r.headers["Content-Type"] == "audio/wav" and r.read(4) == b"RIFF"
                assert act(action="cast", engine="piper", picks={"Vex": "en_US-ryan-medium", "Pim": "nope.exe"}) == {"ok": True}
            try:
                urllib.request.urlopen(f"{base}/voice?who=Nobody&text=", timeout=10)
                raise AssertionError("voiced an empty line")
            except urllib.error.HTTPError as e:
                assert e.code == 404
        finally:
            run.terminate()
            run.wait(timeout=10)


def check_ratings():
    """Your thumbs teach the crew: liked scenes become examples, disliked lines never come back."""
    import tempfile
    keep = {k: list(v) for k, v in sim.TASTE.items()}
    try:
        sim.TASTE.update(liked=[], disliked=[])
        rng, state = random.Random(3), sim.new_state()
        sim.scene(state, "Galley", "Pim", "Rook", None, rng, beat="argue")
        e = state["feed"][-1]
        assert e["id"] and e["beat"] == "argue" and e["written"] is False
        e["written"] = True   # as if the model wrote it
        e["lines"] = [["Pim", "You took the last of the soy paste and lied about it."],
                      ["Rook", "I traded for it fair, ask anyone on the night shift."]]
        assert sim.rate(state, e["id"], "up")
        assert sim.TASTE["liked"][-1]["beat"] == "argue" and e["rated"] == "up"
        assert "player loved" in "".join(sim.example_for("argue", random.Random(n)) for n in range(10))
        assert sim.rate(state, e["id"], "down", "character")
        assert not sim.TASTE["liked"] and sim.TASTE["disliked"][-1]["reason"] == "character"
        assert "Out of character for Pim" in sim.off_character("Pim")
        # a disliked line, or one close to it, is thrown out
        out = sim.clean_lines(state, [["Pim", "You took the last of the soy paste and lied about it."],
                                      ["Rook", "Where were you at the third bell?"]], ("Pim", "Rook"))
        assert [w for w, _ in out] == ["Rook"], out
        assert sim.rate(state, e["id"], "clear") and not sim.TASTE["disliked"]
        assert not sim.rate(state, 99999, "up") and not sim.rate(state, e["id"], "sideways")
        # made-up people are thrown out; station words are fine
        assert sim.strangers("That leak killed Jinx last week.") and sim.strangers("Ask the captain.")
        assert not sim.strangers("Meet me in the Med Bay. Rook has the key.")
        assert not sim.strangers("The captain's locker was open.")
        # saved and loaded
        sim.rate(state, e["id"], "up")
        path = Path(tempfile.mkdtemp()) / "ratings.json"
        sim.save_taste(path)
        sim.TASTE.update(liked=[], disliked=[])
        sim.load_taste(path)
        assert sim.TASTE["liked"] and sim.TASTE["liked"][0]["lines"][0][0] == "Pim"
        sim.load_taste(path.with_name("missing.json"))   # no file: keeps what it has, no error
        for beat in sim.BEATS:
            assert sim.EXAMPLES.get(beat), beat
    finally:
        sim.TASTE.update(keep)


def check_review_fixes():
    """From a played game: fights get a reaction, gossip isn't told to its subject, and the better draft wins."""
    rng, state = random.Random(2), sim.new_state()
    boss = state["commander"]
    a, b = [n for n in sim.alive(state) if n != boss][:2]
    state["crew"]["Pim" if "Pim" not in (a, b) else "Juno"]["feelings"][b] = 5
    sim.fight(state, a, b, "Galley", rng)
    assert state["crew"][boss]["pending"]["target"] == a and sim.heat(state, boss, a) >= 5
    assert any(n["title"] == "Fight" for n in state["news"]) and "fight just broke out" in sim.hook(state, boss, a, rng)
    # gossip about Rook is never passed to Rook
    me = state["crew"]["Vex"]
    me["rumors"] = ["Rook is out to get me, don't trust Rook"]
    assert sim.rumor_for(me, "Rook") == "" and sim.rumor_for(me, "Pim")
    for seed in range(30):
        assert sim.choose_beat(state, "Vex", "Rook", random.Random(seed)) != "rumor"
    # clock times and day numbers count against a scene
    spots = sim.weak_spots(state, [["Vex", "Where were you at 1400 hours?"], ["Pim", "Greenhouse."],
                                   ["Vex", "Not on day two you weren't."]], "Vex", "Pim")
    assert "clock time" in spots, spots
    # two drafts: the clean one is kept, and a clean first draft means no second call
    drafts = iter(["\n".join(["VEX: Where were you at 0300?", "PIM: Nowhere.", "VEX: Liar."]),
                   "\n".join(["VEX: Your boots are wet. The greenhouse floor is dry.", "PIM: I hosed the beds down.",
                              "VEX: You hosed them yesterday. I watched you."]),
                   "VEX: should never be asked for"])
    calls = []
    real = sim.ask_model
    sim.ask_model = lambda *args, **kw: calls.append(1) or next(drafts)
    try:
        st = sim.new_state()
        st["crew"]["Vex"]["plan"] = {"text": "x", "room": None, "target": "Pim", "intent": "shadow"}
        sim.scene(st, "Galley", "Vex", "Pim", "fake", random.Random(4), beat="probe")
        e = st["feed"][-1]
        assert len(calls) == 2, calls
        assert "boots" in e["lines"][0][1] and not any("0300" in t for _, t in e["lines"]), e["lines"]
    finally:
        sim.ask_model = real


def check_story():
    """Each game runs three story threads, they move on over the days, and the crew talk about them."""
    seen = set()
    for seed in range(40):
        rng = random.Random(seed)
        state = sim.new_state(rng)
        assert len(state["arcs"]) == 4 and state["arcs"][2]["id"] in ("home", "birthday") and state["arcs"][3]["id"] in sim.story.TWISTS
        while not state["ending"] and sim.clock_hours(state) < 24 * 4:
            sim.tick(state, None, rng)
        seen |= {a["id"] for a in state["arcs"]}   # adventures join along the way
        done = [a for a in state["arcs"] if a["stage"] > 0]
        assert done, "no story thread started in four days"
        assert any(e["kind"] == "story" and e["lines"] for e in state["feed"]), "nobody talked about the story"
    assert seen >= set(sim.story.ARCS) - {"caught", "finale", "runner", "contact"}, seen   # these come from what you do
    # an old save gets threads, starting soon
    rng = random.Random(1)
    old = sim.new_state(rng)
    del old["arcs"]
    sim.start_arcs(old, rng, late=True)
    assert all(a["due"] is None or a["due"] > sim.clock_hours(old) for a in old["arcs"])
    # the station's story reaches the intercom, and nobody brings up the vote out of nowhere
    while not sim.on_mind(old):
        sim.tick(old, None, rng)
    facts = sim.what_they_know(old, "Juno", "anything new?")[0]
    assert any("Have you heard" in f for f in facts[:2]), facts
    assert not any("vote" in f.lower() for f in facts)


def check_choices_and_orders():
    """Story choices are yours if you're quick, threads end, orders say how, and wrong facts are dropped."""
    picked = expired = 0
    for seed in range(60):
        rng = random.Random(seed)
        state = sim.new_state(rng)
        state["signal"] = 5
        answered = False
        while not state["ending"]:
            sim.tick(state, None, rng)
            c = state.get("choice")
            if c and not c["picked"] and not answered:
                assert any(e["kind"] == "choice" and e.get("choice_key") == c["key"] for e in state["feed"])
                assert not sim.meddle(state, "choose", "wrong:key", c["options"][0][0])
                signal = state["signal"]
                assert sim.meddle(state, "choose", c["key"], c["options"][-1][0])
                assert state["signal"] == signal - sim.COSTS["choose"]
                assert not sim.meddle(state, "choose", c["key"], c["options"][0][0]), "picked twice"
                answered, picked = True, picked + 1
        expired += sum(e["title"] == "Too late" for e in state["feed"])
        told = [e for e in state["feed"] if e["title"] == "How the story turned out"]
        assert told and told[0]["text"], "the ending says how the story turned out"
        assert not state.get("choice"), "no choice left open after the end"
        dead = next((a for a in state["arcs"] if a["id"] == "dead"), None)
        if dead and dead["stage"] >= 4:
            assert dead["data"].get("verdict") in ("lock", "explain", "quiet"), dead["data"]
    assert picked > 30 and expired > 10, (picked, expired)
    # the gentle actions
    state = sim.new_state(random.Random(2))
    state["signal"] = 5
    before = state["crew"]["Pim"]["feelings"]["Juno"]
    assert sim.meddle(state, "shift", "Pim", "Juno") and state["crew"]["Pim"]["room"] == state["crew"]["Juno"]["room"]
    assert state["crew"]["Pim"]["feelings"]["Juno"] == before + 1 and state["crew"]["Juno"]["pending"]["target"] == "Pim"
    assert sim.meddle(state, "kind", "Pim", "Juno") and state["crew"]["Pim"]["feelings"]["Juno"] == before + 3
    assert not sim.meddle(state, "kind", "Pim", "Pim")
    for m in sim.MISSIONS:
        how, far = sim.order_help(state, {"id": m, "who": "Juno"})
        assert how, m
    # facts the station knows
    state["crew"]["Rook"]["locked"] = 4
    assert sim.wrong_facts(state, "Juno is dead. We have to go on.")
    assert sim.wrong_facts(state, "Rook is in the galley right now.")
    assert not sim.wrong_facts(state, "If Juno dies, we all do.")
    assert not sim.wrong_facts(state, "Mattis died in the cold section.")
    # voices: each person's habit shows in a line in their style, and not in a flat one
    assert sim.in_voice("Rook", "Tell you what. Half my water for your silence. Deal?")
    assert sim.in_voice("Vex", "Report to the bridge. Now.") and not sim.in_voice("Vex", "I'm not sure what you're on about, mate.")
    assert "flat voice" in sim.weak_spots(state, [["Vex", "I'm fine, it's whatever."], ["Pim", "Okay."]], "Vex", "Pim")


def check_tics():
    """What a played game showed: clerk talk, worn-out words, and one person hogging the scenes."""
    state = sim.new_state(random.Random(3))
    out = sim.clean_lines(state, [["Vex", "We can't touch the code without a warrant."], ["Pim", "Then I'll take the valve."]])
    assert [w for w, _ in out] == ["Pim"], out
    assert "warrant" in sim.banned() and "logbook" in sim.banned()
    # words said in three scenes running are worn out, and a draft leaning on them scores worse
    for i in range(3):
        sim.post(state, "talk", "Galley: Vex & Pim", "x", [["Vex", f"The plants again, number {i}."], ["Pim", "Leave the plants alone."]])
        state["feed"][-1]["pair"] = ["Vex", "Pim"]
    assert "plants" in sim.worn_words(state), sim.worn_words(state)
    spots = sim.weak_spots(state, [["Vex", "The plants are dying."], ["Pim", "The plants are fine."], ["Vex", "Look at them."]], "Vex", "Pim")
    assert "worn words" in spots, spots
    # nobody hogs the stage
    share = {}
    for seed in range(30):
        rng = random.Random(seed)
        st = sim.new_state(rng)
        while not st["ending"]:
            sim.tick(st, None, rng)
        for e in st["feed"]:
            for n in e.get("pair", []):
                share[n] = share.get(n, 0) + 1
    top = max(v for k, v in share.items() if k != "Sable")
    low = min(v for k, v in share.items() if k != "Sable")
    assert top < low * 1.8, share


def check_feuds():
    """A push doesn't fizzle: the people it hits go after each other, and it climbs past words."""
    beats_seen, fights, hunts = set(), 0, 0
    for seed in range(80):
        rng, state = random.Random(seed), sim.new_state(random.Random(seed + 999))   # fixed games: no luck of the draw
        state["hour"] = 9
        sim.meddle(state, "rumor", "Pim", "Rook has been draining the oxygen reserve into his own tank", rng=rng, by="test")
        assert sim.heat(state, "Pim", "Rook") >= 3
        for _ in range(14):
            before = len(state["feed"])
            sim.tick(state, None, rng)
            for e in state["feed"][before:]:
                t = e["text"]
                beats_seen.update(k for k, w in (("grudge", "had it out"), ("threat", "final warning"),
                                                  ("fight", "came to blows"), ("accuse", "accused")) if w in t)
                fights += e["title"] == "Fight"
            hunts += sum(1 for p in state["crew"].values() if p["alive"] and (p["plan"] or {}).get("intent") == "feud")
            if state["ending"]:
                break
        for key, f in state["feuds"].items():
            assert 0 < f["heat"] <= 12 and f["why"], (key, f)
        for p in state["crew"].values():
            assert 0 <= p["health"] <= 100
    assert hunts > 80, hunts
    assert {"accuse", "grudge", "threat"} <= beats_seen, beats_seen
    assert fights >= 5, fights   # about 8 in these 80 games
    print(f"  80 games after one rumor: {hunts} hunts, {fights} fights, beats {sorted(beats_seen)}")
    # talking to someone's face: 'you', and only the commander is called Commander
    assert sim.you_form("Rook has been draining Rook's tank", "Rook") == "you have been draining your tank"
    state = sim.new_state()
    out = sim.clean_lines(state, [["Rook", "Fine, Commander. Your call."]], ("Rook", "Juno"))
    assert out and "Commander" not in out[0][1] and "Juno" in out[0][1], out


def check_emergencies_and_intel():
    """Meddling has consequences the crew act on, and the intercom always tells you something."""
    sealed = blew = 0
    for seed in range(60):
        rng, state = random.Random(seed), sim.new_state()
        assert sim.meddle(state, "meteor", "Vex", rng=rng, by="test")
        c = state["crisis"]
        assert c and c["kind"] == "meteor" and c["hurt"]
        assert state["crew"][c["hurt"]]["health"] < 80
        scenes = []
        for _ in range(8):   # a patch from inside, then a weld from outside: a few hours, not one move
            before = len(state["feed"])
            sim.tick(state, None, rng)
            scenes += [e["title"] for e in state["feed"][before:]]
            if not state["crisis"]:
                break
        assert not state["crisis"], "a breach ends within its hours"
        assert len([t for t in scenes if not t.startswith(("Quiet", "Station log"))]) >= 3, scenes
        sealed += "Hull welded" in scenes
        blew += "The breach blew wider" in scenes or "The patch blew" in scenes
    assert sealed > 20, (sealed, blew)
    print(f"  60 breaches: {sealed} welded shut, {blew} blew")

    rng, state = random.Random(1), sim.new_state()
    sim.meddle(state, "blackout", rng=rng, by="test")
    assert state["crisis"]["kind"] == "blackout" and state["crisis"]["thief"]
    for _ in range(3):
        sim.tick(state, None, rng)
    assert not state["crisis"]

    # a rumor about someone sends the listener to have it out with them
    rng, state = random.Random(2), sim.new_state()
    sim.meddle(state, "rumor", "Pim", "Rook has been stealing the oxygen candles", rng=rng)
    assert state["crew"]["Pim"]["pending"]["target"] == "Rook"
    sim.move_crew(state, rng)
    todo = state["crew"]["Pim"]["plan"]
    assert todo["intent"] == "accuse" and todo["target"] == "Rook" and "candles" in todo["rumor"]
    assert sim.choose_beat(state, "Pim", "Rook", rng) == "accuse"

    # the intercom: every call tells you something real
    state = sim.new_state()
    assert sim.talk(state, "Juno", "How's the power holding?", None)
    intel = state["feed"][-1]["intel"]
    assert intel and any("power" in t for t in intel), intel
    # someone who has turned against a person whose secret they know sells it to you
    state["crew"]["Pim"]["knows"].append("Vex")
    state["crew"]["Pim"]["feelings"]["Vex"] = -5
    assert sim.talk(state, "Pim", "What is Vex hiding?", None)
    call = [e for e in state["feed"] if e["title"] == "Intercom to Pim"][-1]
    assert "Vex" in state["you_know"] and "gave up" in call["intel"][0]
    assert sim.secret(state, "Vex")[:20].lower() in call["lines"][1][1].lower()


def check_voices():
    """Voices made on this PC: what is said out loud, sentence splits, and both engines."""
    import tts
    assert tts.clean("Fine. (coughs) *looks away* Go 🚀 now.") == "Fine. Go now."
    assert tts.chunks("Seal it. Now! Who has the key? Go.") == ["Seal it. Now!", "Who has the key? Go."]
    assert tts.key("Vex", "Hi (smiles)") == tts.key("Vex", "Hi")
    if tts.choices("piper"):   # the Piper voice files are a separate download, so a fresh copy has none
        assert tts.key("Vex", "Hi") != tts.key("Rook", "Hi")
        assert tts.key("Vex", "Hi", engine="kokoro") != tts.key("Vex", "Hi", engine="piper")
        assert tts.pick("Vex", "../../evil")[1] == tts.CAST["Vex"][0], "only voice files in voices/models"
    else:
        print("  no Piper voice files: their picks not checked")
    assert tts.pick("Vex", "../../evil", "kokoro") in (None, ("kokoro",) + tts.KCAST["Vex"])
    if not tts.available():
        print("  no voice engine installed: voices not checked")
        return
    for engine in tts.engines():
        for who in tts.CAST:
            assert tts.pick(who, engine=engine), f"{who} has no {engine} voice"
        started = time.time()
        wav = tts.make("Pim", "Is the reactor supposed to make that noise?", engine=engine)
        assert wav[:4] == b"RIFF" and len(wav) > 20000
        again = time.time()
        assert tts.make("Pim", "Is the reactor supposed to make that noise?", engine=engine) is wav, "made once, then kept"
        assert time.time() - again < 0.01
        print(f"  {engine}: first sentence with loading {again - started:.2f}s")


def check_page_script():
    """The page's script must parse, or the whole game window stays on 'connecting…'."""
    import shutil
    node = shutil.which("node")
    if not node:
        print("  node not installed: page script not checked")
        return
    page = (Path(__file__).resolve().parent / "index.html").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        js = Path(tmp) / "page.js"
        js.write_text(page[page.rindex("<script>") + 8:page.rindex("</script>")], encoding="utf-8")
        result = subprocess.run([node, "--check", str(js)], capture_output=True, text=True)
        assert result.returncode == 0, result.stderr[:500]


def check_guesses():
    """Each mystery asks you who it is; one free guess; right pays signal (more if early); it's kept in the record."""
    import random
    right = wrong = 0
    for seed in range(30):
        rng = random.Random(seed)
        st = sim.new_state(rng)
        while not st["ending"]:
            for g in st.get("guesses", []):
                if g["picked"] is None and g["right"] is None:
                    name = g["answer"] if seed % 2 else next(n for n in g["options"] if n != g["answer"])
                    assert not sim.meddle(st, "guess", g["arc"], "Nobody")
                    before = st["signal"]
                    assert sim.meddle(st, "guess", g["arc"], name) and st["signal"] == before   # free
                    assert not sim.meddle(st, "guess", g["arc"], name)                         # only one
            sim.tick(st, None, rng)
        for g in st.get("guesses", []):
            right += g["right"] is True
            wrong += g["right"] is False
        if st.get("guesses"):
            career = sim.new_career()
            sim.add_to_career(career, st, "now")
            assert career["history"][-1]["guesses"], career["history"][-1]
    assert right >= 5 and wrong >= 5, (right, wrong)
    assert all(k in sim.story.ARCS for k in ("night", "dead", "container"))
    for k in ("night", "dead", "container"):
        stages = sim.story.ARCS[k]["stages"]
        opened = [i for i, x in enumerate(stages) if x.get("guess")]
        shown = [i for i, x in enumerate(stages) if x.get("reveal")]
        assert len(opened) == 1 and len(shown) == 1 and opened[0] < shown[0], k


def check_suspicion():
    """Bursts of meddling start a hunt for the voice; going quiet escapes it; getting found cuts the intercom."""
    import random
    rng = random.Random(4)
    st = sim.new_state(rng)
    st["signal"] = 5
    for _ in range(5):
        assert sim.meddle(st, "rumor", "Juno", "Vex lies.", rng)
    st["suspicion"] = 75
    sim.tick(st, None, rng)
    assert st.get("hunt"), st.get("suspicion")
    for _ in range(6):   # quiet: they lose the trail
        sim.tick(st, None, rng)
    assert not st.get("hunt") and any(e["title"] == "The trail went cold" for e in st["feed"])
    st["suspicion"], st["signal"] = 95, 5
    sim.tick(st, None, rng)
    while st.get("hunt"):   # keep talking through the hunt: they find you
        sim.talk(st, "Pim", "How are you?", None)
        st["suspicion"] = max(st["suspicion"], 90)
        sim.tick(st, None, rng)
    assert sim.intercom_cut(st) and st["stats"]["found"] == 1
    assert not sim.talk(st, "Pim", "Hello?", None) and not sim.meddle(st, "rumor", "Pim", "x", rng)
    assert sim.meddle(st, "crate", None, "", rng) or st["signal"] < 3   # the rest still works


def check_design_round():
    """Fingerprints, the mid-game twist, story orders and unlocks."""
    import random
    rng = random.Random(5)
    st = sim.new_state(rng)
    st["signal"] = 5
    sim.tick(st, None, rng)
    assert sim.meddle(st, "rumor", "Juno", "Vex is hiding food.", rng) and sim.meddle(st, "shift", "Pim", "Okafor", rng)
    for _ in range(12):
        sim.tick(st, None, rng)
    marked = [e for e in st["feed"] if e.get("because")]
    assert marked and st["fingerprints"] and all("→" in f for f in st["fingerprints"])
    twists, orders = set(), set()
    for seed in range(40):
        g = sim.new_state(random.Random(seed))
        twists |= {a["id"] for a in g["arcs"] if a["id"] in sim.story.TWISTS}
        story_orders = [m for m in g["missions"] if m.get("story")]
        assert len(g["missions"]) == 3 and len(story_orders) == 1
        orders.add(story_orders[0]["id"])
        sim.upgrade(g)
        assert any(m.get("story") for m in g["missions"]), "upgrade dropped the story order"
    assert twists == set(sim.story.TWISTS) and len(orders) >= 5, (twists, orders)
    career = sim.new_career()
    assert sim.unlocks(career) == []
    career["endings"]["rescue"], career["games"], career["best"] = 1, 3, {"late": 2}
    assert sim.unlocks(career) == ["calm", "deep", "distress"]
    deep = sim.new_state(random.Random(2), scenario="deep")
    assert deep["supplies"]["power"] == 62 and sim.SCENARIOS["deep"]["locked"] == "deep"
    deep["signal"] = 5
    assert sim.meddle(deep, "distress", None, "", rng) and deep["radio"] == 10 and deep["suspicion"] >= 15


def check_identity_and_caught():
    """You are someone, with your own order; when they trace you, they talk to you on the bridge."""
    import random
    for key in sim.story.IDENTITIES:
        st = sim.new_state(random.Random(4), identity=key)
        mine = [m for m in st["missions"] if m.get("mine")]
        assert len(st["missions"]) == 3 and len(mine) == 1 and mine[0]["id"] == "i_" + key, st["missions"]
        assert sim.identity_text(st, "title") and "{" not in sim.identity_text(st, "order")
        sim.upgrade(st)
        assert any(m.get("mine") for m in st["missions"]), "upgrade dropped your own order"
    results = {}
    for answer in ("truth", "lie", "silent"):
        rng = random.Random(3)
        st = sim.new_state(rng, identity="sibling")
        sim.tick(st, None, rng)
        st["suspicion"] = 90
        for _ in range(16):
            st["last_meddle"] = sim.clock_hours(st)
            sim.tick(st, None, rng)
            c = st.get("choice")
            if c and c["arc"] == "caught" and not c["picked"]:
                assert sim.intercom_cut(st), "the wires are in their hand while they wait"
                sim.choose(st, c["key"], answer)
        titles = [e["title"] for e in st["feed"]]
        assert "They found the line" in titles and "What the voice said" in titles, titles[-20:]
        assert any(t.startswith("Bridge:") for t in titles), "nobody talked to the voice on the bridge"
        results[answer] = (st["identity"]["known"], sim.intercom_cut(st))
    assert results["truth"] == (True, False) and results["silent"] == (False, True), results
    rng = random.Random(1)
    st = sim.new_state(rng, identity="relay")
    while not st["ending"]:
        sim.tick(st, None, rng)
    assert any(e["title"] == "Who the voice was" for e in st["feed"])


def check_finale():
    """Fixing the radio starts a last night: the ship, who stays, first light. Someone running for the pod can be stopped."""
    import random
    rng = random.Random(6)
    st = sim.new_state(rng)
    st["day"], st["hour"] = 4, 11
    sim.start_finale(st)
    picked = None
    for _ in range(40):
        c = st.get("choice")
        if c and c["arc"] == "finale" and not c["picked"]:
            picked = c["options"][-1][0]
            sim.choose(st, c["key"], picked)
        sim.tick(st, None, rng)
        if st["ending"]:
            break
    titles = [e["title"] for e in st["feed"]]
    assert "A ship answered" in titles and st["ending"] and st["ending"]["title"] in ("First light", "The escape pod launched"), titles[-12:]
    assert any(e.get("beat") == "group" for e in st["feed"]), "the last night has everyone in one room"
    if st["ending"]["title"] == "First light" and picked and st.get("key") != picked:
        assert picked not in st["ending"]["saved"], (picked, st["ending"])
    # the pod: raise the alarm and the runner is locked up, and the game goes on
    rng = random.Random(2)
    st = sim.new_state(rng)
    holder = st["key"]
    friend = next(n for n in sim.free(st) if n != holder)
    st["arcs"].insert(0, {"id": "runner", "stage": 0, "due": sim.clock_hours(st), "outcome": "",
                          "data": {"runner": holder, "friend": friend}})
    for _ in range(6):
        c = st.get("choice")
        if c and c["arc"] == "runner" and not c["picked"]:
            sim.choose(st, c["key"], "warn")
        sim.tick(st, None, rng)
    assert not st["ending"] and st["key"] != holder and holder in st["stats"]["locked_up"]


def check_death_and_contact():
    """A death brings a memorial and grief; talk to someone enough and they become your contact."""
    import random
    rng = random.Random(5)
    st = sim.new_state(rng)
    sim.tick(st, None, rng)
    st["crew"]["Pim"]["feelings"]["Juno"] = 6
    sim.die(st, "Juno", "fight with Rook")
    for _ in range(6):
        sim.tick(st, None, rng)
    assert any(e["title"] == "Remembering Juno" for e in st["feed"])
    assert any(e.get("beat") == "group" and "Juno" in e["topic"] for e in st["feed"])
    assert st["crew"]["Pim"]["mood"] == "grieving"
    assert any(set(e.get("pair") or []) == {"Pim", "Rook"} for e in st["feed"]), "Pim goes after Juno's killer"
    rng = random.Random(5)
    st = sim.new_state(rng)
    sim.tick(st, None, rng)
    for i in range(3):
        assert sim.talk(st, "Juno", f"How are you holding up {i}?", None)
    for _ in range(3):
        c = st.get("choice")
        if c and c["arc"] == "contact":
            sim.choose(st, c["key"], "yes")
        sim.tick(st, None, rng)
    assert st["contact"]["name"] == "Juno"
    st["suspicion"] = 60
    assert sim.meddle(st, "favor", "", "cover", rng) and st["suspicion"] == 30
    assert not sim.meddle(st, "favor", "", "secret", rng), "one favour a day"
    for _ in range(2):
        st["signal"] = 5
        sim.meddle(st, "evidence", "Juno", "", rng)
    assert "contact" not in st and st["hunt"]["who"] == "Juno", "aim at your contact and they turn on you"


def check_playtest():
    """A handful of whole games in every player style: nothing collides (playtest.py runs the long version)."""
    import playtest
    for i in range(10):
        playtest.play(1000 + i, playtest.STYLES[i % len(playtest.STYLES)])
    found = {rule: ex[:2] for rule, ex in playtest.problems.items()}
    playtest.sim.post, playtest.sim._fire, playtest.sim.scene, playtest.sim.group_scene = \
        playtest._post, playtest._fire, playtest._scene, playtest._group
    assert not found, found


def check_epilogue():
    """Every ending says how it went for each of them, in a line or two, with their secret."""
    import random
    kinds = set()
    for seed in range(40):
        rng = random.Random(seed)
        st = sim.new_state(rng, identity="sibling")
        for _ in range(14 * 24):
            if st["ending"]:
                break
            sim.tick(st, None, rng)
        ep = st["ending"]["epilogue"]
        kinds.add(st["ending"]["title"])
        names = [e["name"] for e in ep]
        assert names == [n for n in st["crew"] if n != "Sable" or st["arrived"]], names
        for e in ep:
            p = st["crew"][e["name"]]
            assert e["fate"] in ("dead", "rescued", "escaped", "stayed", "left behind", "locked up", "alive"), e
            assert (e["fate"] == "dead") == (not p["alive"]), e
            assert 1 <= len(e["lines"]) <= 2 and all(l.endswith(".") and "{" not in l for l in e["lines"]), e
            assert e["secret"]
            if e["fate"] == "dead":
                assert "day" in e["lines"][0], e
        if st["ending"]["title"] == "First light":
            stay = next(a["data"].get("stayer") for a in st["arcs"] if a["id"] == "finale")
            if stay in st["crew"] and st["crew"][stay]["alive"] and stay not in st["ending"]["saved"]:
                assert any(e["name"] == stay and e["fate"] == "stayed" for e in ep)
    assert len(kinds) >= 2, kinds


def check_meeting_words():
    """The vote reads as plain sentences, and a group scene gives everyone in the room a turn."""
    st = sim.new_state(random.Random(2))
    st["crew"]["Pim"]["knows"].append("Vex")
    said = sim.vote_reasons(st, {"Rook": "Vex", "Pim": "Vex", "Okafor": "Rook"})
    assert said == ("Rook and Pim voted to lock up Vex, Rook out of bad blood and Pim knowing what Vex is hiding. "
                    "Okafor voted to lock up Rook out of bad blood."), said
    tale = {"title": "t", "stand": "vote", "mind": "m.", "topic": "the vote", "tone": "raw",
            "plan": [[0, "speaks"], [1, "answers"], [0, "ends it"]]}
    assert sim.group_scene(st, "Galley", ["Vex", "Juno", "Pim", "Okafor"], tale, None, random.Random(1))
    assert {w for w, _ in st["feed"][-1]["lines"]} == {"Vex", "Juno", "Pim", "Okafor"}


def check_engine():
    """The built-in AI: off in tests, and when it can't run the game says why instead of failing."""
    import engine
    assert not engine.available()            # OUTPOST_ENGINE=off: the tests never start the real one
    st = engine.status()
    assert st["state"] in ("off", "missing") and "text" in st
    assert engine.KEY and len(engine.KEY) == 32
    assert engine.start() is False           # refuses to start while switched off
    engine.stop()                            # stopping when nothing runs is harmless


def check_model_download():
    """The first-run download: only on request, refuses without disk space, and knows a finished file."""
    import download
    old_models, old_free = download.MODELS, download.free_space
    download.MODELS = Path(tempfile.mkdtemp())
    try:
        assert download.MODEL["sha256"] and download.MODEL["size"] > 10**9 and "huggingface.co" in download.MODEL["url"]
        assert download.status()["state"] == "idle" and not download.have()
        download.free_space = lambda: 10
        assert download.start() is False and "disk space" in download.status()["text"]
        download._state.update(state="idle", text="")
        download.MODELS.mkdir(exist_ok=True)
        with open(download.target(), "wb") as f:
            f.truncate(download.MODEL["size"])     # sparse: the right size, so it counts as there
        assert download.have() and download.status()["state"] == "done"
    finally:
        download.MODELS, download.free_space = old_models, old_free
    print("passed: the model download asks first, checks disk space and knows when it's done")


def check_safety_and_fit():
    """The content filter drops slurs and explicit lines but keeps a survival drama's swearing and threats;
    the hardware plan picks the graphics card, a split, or the processor, and says so."""
    assert sim.unsafe("Shut up, you retard.") and sim.unsafe("She is naked under that suit.")
    for ok in ("Get off me before I cut your throat clean.", "The scrubber is a piece of shit.",
               "Grape juice in the galley.", "Cocktail hour on the bridge.", "Therapist? Drape the cable."):
        assert not sim.unsafe(ok), ok
    import hardware
    G = 1024 ** 3
    real = hardware.gpus, hardware.ram
    try:
        for cards, mem, mode, ok in [([("Card", 12 * G, 11 * G)], (32 * G, 20 * G), "gpu", True),
                                     ([("Card", 6 * G, int(2.5 * G))], (16 * G, 8 * G), "split", True),
                                     ([], (16 * G, 9 * G), "cpu", True), ([], (3 * G, G), "cpu", False)]:
            hardware.gpus, hardware.ram = (lambda exe, c=cards: c), (lambda m=mem: m)
            p = hardware.plan("none", None)
            assert p["mode"] == mode and p["ok"] == ok and p["text"], p
    finally:
        hardware.gpus, hardware.ram = real
    print("passed: the content filter, and fitting the AI to the PC")


def check_memory_and_ties():
    """Day-4 game fixes: a tic rests crew-wide once used; life facts are kept; ties name partners, friends and
    enemies; the ending only mourns when someone lived on, and remembers couples after a death."""
    state = sim.new_state(random.Random(9))
    a, b, c = sim.alive(state)[:3]
    sim.post(state, "talk", "Galley", "", [[a, "Your hands are shaking again."], [b, "It's cold in here."]])
    assert "shaking hands or trembling" in sim.tics_lately(state)
    assert sim.tic_lines(state, [[a, "You're still shaking."]]) == 1 and sim.tic_lines(state, [[a, "Pass the wrench."]]) == 0
    sim.post(state, "talk", "Galley", "", [[a, "My sister used to fix pumps like this."], [b, "Did she?"]])
    assert state["crew"][a]["life"] and "My sister" in sim.life_of(state, a)
    state["crew"][a]["feelings"][c] = 6
    assert f"close to {c}" in sim.ties(state, a)
    state["couples"] = [[a, b]]
    sim.die(state, b, "lack of oxygen")
    assert [a, b] in state["past_couples"] or [b, a] in state["past_couples"]
    r = ("Yes, I hear you. Juno is down in Engineering. Pim is watering the crops. Okafor is in Med Bay. "
         "We keep working.")
    assert sim.roll_call(r, "Vex") and not sim.roll_call("Juno is angry with me. I don't blame her.", "Vex")
    assert sim.drop_roll_call(r, "Vex") == "Yes, I hear you. We keep working."
    print("passed: tics rest crew-wide, life facts are kept, ties name who people care about, no roll calls")


def check_fair_deaths():
    """No air: a last reserve once, a warning before anyone dies of it, and at most one such death an hour."""
    state = sim.new_state(random.Random(12))
    rng = random.Random(1)
    state["supplies"]["oxygen"] = 3
    sim.last_reserve(state, rng)
    assert state["supplies"]["oxygen"] > 3 and any(e["title"] == "Last air" for e in state["feed"])
    state["supplies"]["oxygen"] = 3
    sim.last_reserve(state, rng)
    assert state["supplies"]["oxygen"] == 3                    # only once a game
    state["supplies"]["oxygen"] = 0
    for n in sim.alive(state):
        state["crew"][n]["health"] = 34                          # one bad hour from fading, nowhere near dead
    sim.bodies(state, rng)
    assert len(sim.alive(state)) == len(state["crew"])          # nobody dies without a warning first
    assert any(e["title"].endswith("is fading") for e in state["feed"])
    for n in sim.alive(state):
        state["crew"][n]["health"] = 2
    before = len(sim.alive(state))
    sim.bodies(state, rng)
    assert before - len(sim.alive(state)) == 1                  # one an hour
    print("passed: running out of air warns first, finds a last reserve once, and kills one at a time")


def check_voice_pack():
    """The fast voices are an optional download: pinned files, Hugging Face paths, and 'done' when they're here."""
    import tts
    import voice_pack
    assert len(voice_pack.FILES) == 20 and all(len(sha) == 64 for _, _, sha in voice_pack.FILES)
    assert voice_pack.url_for("en_GB-cori-medium.onnx").endswith("/en/en_GB/cori/medium/en_GB-cori-medium.onnx")
    assert {n.split(".onnx")[0] for n, _, _ in voice_pack.FILES} >= {c[0] for c in tts.CAST.values()}
    print("passed: the fast voices download covers the whole Piper cast")


def check_no_plans_on_the_dead():
    state = sim.new_state(random.Random(4))
    a, b, c = sim.alive(state)[:3]
    state["crew"][a]["plan"] = sim.plan(f"going after {b}", target=b, intent="feud")
    state["crew"][c]["pending"] = {"text": f"buttering up {b}", "target": b, "intent": "court"}
    sim.die(state, b, "hull breach")
    assert state["crew"][a]["plan"]["target"] is None and b in state["crew"][a]["plan"]["text"]
    assert "pending" not in state["crew"][c]
    print("passed: nobody's plan points at someone who died")


def check_voice_steps():
    for who in sim.HABITS:
        assert sim.step_line(1, who, "says hello").startswith(f"1. {who}: {who} says hello (")
    assert sim.parse_lines("Juno: Holding. For now.", ("Juno", "Pim")) == [["Juno", "Holding. For now."]]
    state = sim.new_state(random.Random(5))
    assert "'she'" in sim.step_line(1, "Juno", "answers", state) and not sim.juno_she_spent(state)
    for _ in range(sim.SHE_MAX):
        sim.post(state, "talk", "Reactor Bay", "", [["Juno", "She's leaking coolant again."], ["Pim", "Fix her."]])
    assert sim.juno_she_spent(state) and "never calls a machine 'she'" in sim.step_line(1, "Juno", "answers", state)
    assert "'it'" in sim.habit(state, "Juno")
    assert sim.in_voice("Juno", "We have forty percent oxygen left.") and sim.in_voice("Juno", "Checked it twice. Same answer.")
    assert not sim.in_voice("Juno", "You go to quarters. Do it now.")
    print("passed: every step carries its speaker's way of talking; Juno's 'she' runs out after a few")


def check_time_of_day():
    """The crew only know the station's clock: no 'good morning' at midnight, and the prompt says the part of day."""
    import random
    night, noon = {"hour": 23}, {"hour": 13}
    assert sim.wrong_time(night, "Good morning, Juno.") and not sim.wrong_time(noon, "Why are you up?") is False
    assert not sim.wrong_time(night, "Can't sleep either?") and sim.wrong_time(noon, "Can't sleep either?")
    assert not sim.wrong_time(noon, "We fix the scrubber after lunch.")
    st = sim.new_state(random.Random(1))
    st["hour"] = 22
    seen, real = [], sim.ask_model
    sim.ask_model = lambda model, prompt, *a, **k: seen.append(str(prompt)) or ""
    try:
        sim.tick(st, "test-model", random.Random(1))
    finally:
        sim.ask_model = real
    scene = [p for p in seen if "Place: the" in p]
    import re
    assert scene and all("by the station clock" in p and not re.search(r"\b\d\d:00\b", p) for p in scene), seen[:1]


def check_findings_dec13():
    """Antigravity's 2026-12-13 playtest: local calls skip HTTP_PROXY, intercom roll calls and made-up rooms,
    intercom tics rest, Save the story keeps Day 1, birthday wishes go to the right person, Vex spells it out."""
    class Up(BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps({"data": []}).encode()
            self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers()
            self.wfile.write(body)
        def log_message(self, *a):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Up)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    old = {k: os.environ.get(k) for k in ("HTTP_PROXY", "http_proxy", "NO_PROXY", "no_proxy")}
    try:
        for k in old:
            os.environ.pop(k, None)
        os.environ["HTTP_PROXY"] = os.environ["http_proxy"] = "http://127.0.0.1:9"   # nothing listens there
        with sim._lm_open(f"http://127.0.0.1:{srv.server_address[1]}/api/v0/models", 3) as r:
            assert json.load(r) == {"data": []}
    finally:
        srv.shutdown()
        for k, v in old.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v
    okafor = ("I am in the Galley, Juno and Rook with me. Pim is likely hiding in Hydroponics. "
              "Why do you care if we keep our voices down?")
    assert sim.roll_call(okafor, "Okafor") and sim.drop_roll_call(okafor, "Okafor") == "Why do you care if we keep our voices down?"
    assert not sim.roll_call("I am in the Galley. Leave me alone.", "Vex")
    assert not sim.roll_call("Pim is in the Greenhouse again. Talk to her.", "Vex")
    assert sim.fix_rooms("She's hiding in Hydroponics.") == "She's hiding in the Greenhouse."
    state = sim.new_state()
    sim.post(state, "you", "Intercom to Okafor", "", [["You", "Is anyone shaking?"], ["Okafor", "Fine. Rook's heart rate spikes."]])
    assert sim.tics_lately(state) == ["a pulse or heartbeat"]
    state = sim.new_state()
    sim.post(state, "you", "Intercom to Okafor", "", [["You", "Your hands are shaking."], ["Okafor", "Fine."]])
    assert sim.tics_lately(state) == []   # the player's own words don't count
    state = sim.new_state()
    for i in range(230):
        sim.post(state, "talk", f"Scene {i}", "", [["Vex", f"Line {i}."]])
    assert len(state["feed"]) == 200 and state["early_feed"][0]["title"] == "Scene 0"
    state = sim.new_state()
    state["arcs"] = [a for a in state.get("arcs", []) if a["id"] != "birthday"] + [{"id": "birthday", "data": {"x": "Vex"}}]
    assert sim.clean_lines(state, [["Juno", "The seal on your boot is fresh. Happy early."]], ("Juno", "Okafor")) == []
    assert sim.clean_lines(state, [["Juno", "Happy birthday, Vex."]], ("Juno", "Vex")) == [["Juno", "Happy birthday, Vex."]]
    assert sim.no_contractions("Promise me you won't go. Don't argue. Vex's call.") == \
        "Promise me you will not go. Do not argue. Vex's call."
    assert sim.as_said_by("Rook", "I won't.") == "I won't."
    # the low findings (2026-12-16): Okafor said oh-KAH-for, Bolt is a she, life details come back in new words
    import tts
    assert tts.clean("Ask Okafor. Okafor's kit.") == "Ask Oh-kahfor. Oh-kahfor's kit." and tts.clean("Vex") == "Vex"
    cat = next(st for st in sim.story.ARCS["cat"]["stages"] if st.get("effect") == "cat_choice") \
        if "cat" in sim.story.ARCS else None
    assert cat is None or "she" in cat["mind"]
    state = sim.new_state()
    state["crew"]["Rook"]["life"] = ["My father sold stories."]
    assert "new words" in sim.life_of(state, "Rook")
    print("passed: proxies skipped for local calls, no roll calls or made-up rooms, intercom tics rest, "
          "Save the story keeps Day 1, birthday wishes, Vex spells it out")


if __name__ == "__main__":
    for check in (check_page_script, check_model_path, check_memory, check_orders_and_confessions, check_scenarios, check_signal, check_career_and_story, check_rules, check_plans, check_secrets_and_views, check_stranger, check_romance_and_sickness, check_old_save, check_emergencies_and_intel, check_feuds, check_ratings, check_review_fixes, check_story, check_choices_and_orders, check_tics, check_time_of_day, check_guesses, check_suspicion, check_design_round, check_identity_and_caught, check_finale, check_death_and_contact, check_playtest, check_epilogue, check_meeting_words, check_engine, check_model_download, check_safety_and_fit, check_memory_and_ties, check_fair_deaths, check_voice_pack, check_no_plans_on_the_dead, check_voice_steps, check_findings_dec13, check_voices, check_server):
        check()
        print("passed:", check.__name__)
