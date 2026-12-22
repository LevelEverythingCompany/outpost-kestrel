# Outpost Kestrel. Copyright (C) 2026 The Level Everything Company.
# SPDX-License-Identifier: GPL-3.0-or-later  (see LICENSE)
"""The weirdness checker: writes scenes of every kind with the real model and scores how they read.

    python calibrate.py              -> 3 scenes of each kind (about 3 minutes), report in "calibration report.md"
    python calibrate.py 6            -> 6 of each kind
    python calibrate.py 3 "label"    -> the same, with a label in the report so runs can be compared

Uses LM Studio if it's already running with a model loaded (this never starts it), otherwise the game's own
built-in AI (engine.py), which it starts and stops itself. Nothing here changes the game or
its saves: scenes are written into a throwaway station.
"""
import random
import re
import sys
import time
from collections import Counter
from pathlib import Path

import sim

HERE = Path(__file__).resolve().parent
REPORT = HERE / "calibration report.md"

facts_wrong = Counter()
_real_wrong_facts = sim.wrong_facts


def _counted_wrong_facts(state, said):
    why = _real_wrong_facts(state, said)
    if why:
        facts_wrong[why] += 1
    return why


sim.wrong_facts = _counted_wrong_facts


def problems(state, lines, a, b, planned, topic, heard, has_topic=True):
    """What reads wrong in one scene: the game's own checks (sim.weak_spots), plus two only worth a report."""
    before = {**state, "feed": [e for e in state["feed"] if e["lines"] is not lines]}   # not against itself
    found = sim.weak_spots(before, lines, a, b, topic, planned, heard, has_topic)
    recent = " ".join(heard[-8:]).lower()   # this run's last few scenes stand in for the game's feed
    if any(w in said.lower() and w in recent for _, said in lines for w in sim.STOCK):
        found.append("same old")
    for who, said in lines:
        for name in sim.CREW:
            if name not in (a, b) and re.search(rf"(,\s*{name}[.!?]|^{name},)", said):
                found.append("wrong name")
        if re.search(rf"\b(I|I'm)\b.*\b{who}\b", said) and not re.search(rf"\bI am \w* ?{who}\b", said):
            found.append("names self")
    return found


def setup(state, beat, a, b, rng):
    """Give the station what each kind of scene needs: a rumor, a grudge, a crisis, a known secret."""
    me = state["crew"][a]
    me["plan"] = {"text": "x", "room": None, "target": b, "intent": None}
    if beat in ("rumor", "accuse"):
        who = b if beat == "accuse" else next(n for n in sim.alive(state) if n not in (a, b))
        rumor = rng.choice([f"{who} has been draining the oxygen reserve into a private tank",
                            f"{who} was in the ration locker at three in the morning",
                            f"{who} wants the pod seat and doesn't care who stays"])
        me["rumors"] = [rumor]
        me["plan"].update(intent="accuse" if beat == "accuse" else "gossip", rumor=rumor)
    if beat == "exposed" and b not in me["knows"]:
        me["knows"].append(b)
    if beat in ("grudge", "threat", "fight", "seize"):
        sim.grudge(state, a, b, {"grudge": 3, "threat": 6, "fight": 8, "seize": 10}[beat],
                   rng.choice([f"{b} took the last medkit", f"{b} voted to lock {a} up",
                               f"{b} told everyone {a} was hoarding food"]))
        me["plan"]["intent"] = "feud"
        if beat == "seize":
            third = next(n for n in sim.alive(state) if n not in (a, b))
            state["crew"][third]["feelings"][b] = -5
    if beat == "crisis":
        sim.start_crisis(state, rng.choice(["meteor", "blackout", "crate"]), rng)


def main():
    each = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    label = sys.argv[2] if len(sys.argv) > 2 else time.strftime("%Y-%m-%d %H:%M")
    model = sim.find_model()
    if not model:
        import atexit
        import engine
        if not (engine.start() and engine.wait()):
            sys.exit("No AI: LM Studio isn't serving a model and the built-in AI can't start. " + engine.status()["text"])
        atexit.register(engine.stop)
        sim.CHAT_URL, sim.CHAT_KEY, model = engine.url(), engine.KEY, engine.MODEL_ID
    rng = random.Random(11)
    beats = ["bond", "argue", "probe", "slip", "exposed", "scheme", "rumor", "accuse", "crisis",
             "grudge", "threat", "fight", "seize"]
    names = [n for n in sim.CREW if n != "Sable"]
    rows, tally, per_beat, heard, stock, voiced, spoken = [], Counter(), Counter(), [], 0, 0, 0
    who_voiced, who_spoke = Counter(), Counter()
    facts_wrong.clear()
    started = time.time()
    for beat in beats:
        for k in range(each):
            state = sim.new_state(random.Random(rng.random()))
            state["hour"] = rng.choice([9, 13, 16, 21])
            state["supplies"].update(oxygen=rng.randint(25, 60), food=rng.randint(20, 60), power=rng.randint(30, 70))
            a, b = rng.sample(names, 2)
            setup(state, beat, a, b, rng)
            room = (state.get("crisis") or {}).get("room") or state["crew"][a]["room"]
            sim.scene(state, room, a, b, model, rng, beat=beat)
            e = next(e for e in reversed(state["feed"]) if e["lines"] and e["title"].startswith(room))
            lines = e["lines"]
            topic = e.get("topic", "")
            planned = 3
            found = problems(state, lines, a, b, planned, topic, heard, beat not in sim.GENERAL)
            stock += any(w in said.lower() for _, said in lines for w in sim.STOCK)
            voiced += sum(sim.in_voice(who, said) for who, said in lines)
            for who, said in lines:
                who_spoke[who] += 1
                who_voiced[who] += sim.in_voice(who, said)
            spoken += len(lines)
            heard += [s for _, s in lines]
            tally.update(set(found))
            per_beat[beat] += bool(found)
            rows.append((len(found), beat, a, b, lines, found))
            print(f"{beat:8} {a}/{b}: {', '.join(found) or 'clean'}", flush=True)
    clean = sum(1 for r in rows if not r[0])
    out = [f"# Calibration report: {label}", "",
           f"{len(rows)} scenes ({each} of each kind) in {time.time() - started:.0f}s with {model}.", "",
           f"**Clean scenes: {clean} of {len(rows)} ({100 * clean // len(rows)}%)**", "",
           f"Scenes leaning on a stock threat (the vote, the pod seat, quarters, rations): {stock} of {len(rows)}", "",
           f"Lines that sound like their speaker (their habit shows): {voiced} of {spoken}"
           f" ({100 * voiced // max(1, spoken)}%)", "",
           "By person: " + ", ".join(f"{n} {who_voiced[n]}/{who_spoke[n]}" for n in sorted(who_spoke)), "",
           f"Lines dropped for getting facts wrong (living called dead, locked-up person elsewhere): "
           f"{sum(facts_wrong.values())}" + (f" ({', '.join(f'{k} {v}' for k, v in facts_wrong.items())})" if facts_wrong else ""), "",
           "## Problems", ""]
    for tag, n in tally.most_common():
        out.append(f"- {tag}: {n} scenes")
    out += ["", "## Scenes with a problem, by kind", ""]
    out += [f"- {beat}: {per_beat[beat]} of {each}" for beat in beats]
    out += ["", "## The worst scenes", ""]
    for n, beat, a, b, lines, found in sorted(rows, key=lambda r: -r[0])[:10]:
        if not n:
            break
        out.append(f"**{beat}, {a} & {b}**: {', '.join(found)}")
        out += [f"> {who}: {said}  " for who, said in lines] + [""]
    out += ["## Every scene", ""]
    for n, beat, a, b, lines, found in rows:
        out.append(f"**{beat}, {a} & {b}** ({', '.join(found) or 'clean'})")
        out += [f"> {who}: {said}  " for who, said in lines] + [""]
    text = "\n".join(out)
    old = REPORT.read_text(encoding="utf-8") if REPORT.exists() else ""
    summary = (f"| {label} | {clean}/{len(rows)} | " + ", ".join(f"{t} {n}" for t, n in tally.most_common())
               + f"; stock threats in {stock}; in voice {100 * voiced // max(1, spoken)}% ("
               + ", ".join(f"{n[:3]} {100 * who_voiced[n] // max(1, who_spoke[n])}" for n in sorted(who_spoke)) + ") |")
    history = [l for l in old.splitlines() if l.startswith("| ") and not l.startswith("| Run")] + [summary]
    REPORT.write_text("# Runs so far\n\n| Run | Clean | Problems |\n|---|---|---|\n" + "\n".join(history[-20:])
                      + "\n\n" + text + "\n", encoding="utf-8")
    print(f"\nClean: {clean}/{len(rows)}. Report: {REPORT}")


if __name__ == "__main__":
    main()
