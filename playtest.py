# Outpost Kestrel. Copyright (C) 2026 The Level Everything Company.
# SPDX-License-Identifier: GPL-3.0-or-later  (see LICENSE)
"""Model-off playtest: plays many full games in different player styles and checks the station never breaks.

    python playtest.py            # 100 games (20 per style), a short report
    python playtest.py 300 -v     # more games, and every problem listed

Every hour of every game is checked against rules that should always hold. A broken rule is a problem;
the report also shows how often each part of the game actually turns up."""
import collections, random, re, sys, traceback

import sim
import story

STYLES = ("quiet", "chatty", "schemer", "contact", "chaos")
MAX_HOURS = 14 * 24
PEOPLE_ROLES = ("x", "y", "hunter", "runner", "friend", "stayer", "winner", "loser", "hero", "insider")

problems = collections.defaultdict(list)   # rule -> examples
seen = collections.Counter()               # what turned up, in how many games
endings = collections.Counter()
days = []
per_game = None
CTX = {}


def problem(rule, detail):
    problems[rule].append(f"{CTX.get('label', '?')} d{CTX['st']['day']}h{CTX['st']['hour']}: {detail}"
                          if CTX.get("st") else detail)


# ---------------------------------------------------------------- watch the game from the inside
_post, _fire, _scene, _group = sim.post, sim._fire, sim.scene, sim.group_scene


def post(state, kind, title, text, lines=None):
    out = _post(state, kind, title, text, lines)
    if per_game is not None:
        per_game["posts"].append((sim.clock_hours(state), kind, title))
        for s in (title, text):
            if re.search(r"\{[a-z_]+\}", s or ""):
                problem("unfilled {placeholder} in the feed", f"{title}: {text[:90]}")
        dead = [n for n, c in state["crew"].items() if not c["alive"]]
        died_now = {d["name"] for d in state.get("deaths", []) if d["at"] == sim.clock_hours(state)}
        if kind in ("story", "drama", "talk") and title and ":" in title and not title.startswith(("Intercom", "Remembering")):
            who = re.split(r",\s*|\s*&\s*", title.split(":", 1)[1].strip())
            for n in who:
                if n in dead and n not in died_now:   # the fight they died in is posted after the death
                    problem("a dead person speaks in a scene", title)
    return out


def fire(state, arc, stage, rng):
    if per_game is not None:
        per_game["fired"].append((sim.clock_hours(state), arc["id"], stage.get("title")))
        for role in PEOPLE_ROLES:
            n = arc.get("data", {}).get(role)
            if isinstance(n, str) and n in state["crew"] and not state["crew"][n]["alive"] \
                    and not stage.get("final") and arc["id"] not in ("dead",):
                problem("a story turn stars someone dead", f"{arc['id']} '{stage.get('title')}' {role}={n}")
        open_ids = [a["id"] for a in state.get("arcs", []) if a["stage"] < len(story.ARCS[a["id"]]["stages"])]
        if arc["id"] == "finale" and "caught" in open_ids and arc["stage"] == 0:
            problem("the finale starts during the bridge showdown", "")
        if arc["id"] == "caught" and any(a == "finale" for a in open_ids):
            problem("the showdown starts during the finale", "")
    return _fire(state, arc, stage, rng)


def scene(state, room, a, b, model, rng, beat=None):
    if per_game is not None:
        if a == b:
            problem("someone talks to themself", f"{room}: {a}")
        for n in (a, b):
            if n in state["crew"] and not state["crew"][n]["alive"]:
                problem("a dead person is put in a scene", f"{room}: {a} & {b}")
    return _scene(state, room, a, b, model, rng, beat)


def group(state, room, people, tale, model, rng):
    if per_game is not None:
        per_game["groups"] += 1
        if len(set(people)) != len(people):
            problem("someone is in a group scene twice", f"{room}: {people}")
        for n in people:
            if n in state["crew"] and not state["crew"][n]["alive"]:
                problem("a dead person is in a group scene", f"{room}: {people}")
        if len(people) < 2:
            problem("a group scene with one person", f"{room}: {people}")
    return _group(state, room, people, tale, model, rng)


sim.post, sim._fire, sim.scene, sim.group_scene = post, fire, scene, group


# ---------------------------------------------------------------- the rules checked every hour
def check(st, prev_ids):
    alive = [n for n, c in st["crew"].items() if c["alive"]]
    for n, c in st["crew"].items():
        if c["alive"] and c.get("health", 1) <= 0:
            problem("alive with no health", n)
        if not c["alive"] and c.get("health", 0) > 0:
            problem("dead with health left", n)
    for k, v in st["supplies"].items():
        if not (0 <= v <= 100):
            problem("a supply out of range", f"{k}={v}")
    if not (0 <= st.get("suspicion", 0) <= 100):
        problem("suspicion out of range", st.get("suspicion"))
    if not (0 <= st["signal"] <= sim.SIGNAL_MAX):
        problem("signal out of range", st["signal"])
    c = st.get("choice")
    if c and not c.get("picked"):
        if c["arc"] not in {a["id"] for a in st.get("arcs", [])}:
            problem("an open choice for a thread that isn't running", c["arc"])
        for opt, label in c["options"]:
            if re.search(r"\{[a-z_]+\}", label):
                problem("unfilled {placeholder} in a choice", label)
            if opt in st["crew"] and not st["crew"][opt]["alive"]:
                problem("a choice offers someone dead", f"{c['arc']}: {opt}")
        if not c["options"]:
            problem("a choice with no options", c["arc"])
    ids = [a["id"] for a in st.get("arcs", [])]
    for i in set(ids):
        if ids.count(i) > 1:
            problem("the same thread runs twice at once", i)
    k = st.get("contact")
    if k and k["name"] not in st["crew"]:
        problem("a contact who isn't aboard", k["name"])
    m = st.get("memorial")
    if m and m.get("name") in alive:
        problem("a memorial for someone alive", m.get("name"))
    if st.get("ending") is None and not alive:
        problem("everyone is dead but the game hasn't ended", "")
    for a in st.get("arcs", []):
        if a["id"] not in story.ARCS:
            problem("an arc the story doesn't know", a["id"])
    if st["feed"] and len(st["feed"]) > 2 and st["feed"][-1]["kind"] != "quiet" and st["feed"][-1]["title"] == st["feed"][-2]["title"] == st["feed"][-3]["title"] \
            and st["feed"][-1]["text"] == st["feed"][-2]["text"]:
        problem("the same post three times running", st["feed"][-1]["title"])


# ---------------------------------------------------------------- how each kind of player plays
def act(style, st, rng, memo):
    alive = [n for n, c in st["crew"].items() if c["alive"]]
    if not alive:
        return
    c = st.get("choice")
    if c and not c.get("picked") and style != "quiet" and rng.random() < 0.7:
        sim.choose(st, c["key"], rng.choice(c["options"])[0])
    g = next((g for g in st.get("guesses", []) if not g.get("picked") and not g.get("right") is not None), None) \
        if isinstance(st.get("guesses"), list) else None
    if style == "quiet":
        return
    if style == "chatty":
        if rng.random() < 0.5:
            sim.talk(st, rng.choice(alive), rng.choice(["How are you holding up?", "Is the radio fixed yet?",
                                                         "You can trust me.", "Don't trust Vex.", "Hey."]), None)
        if rng.random() < 0.15 and len(alive) > 1:
            a, b = rng.sample(alive, 2)
            sim.meddle(st, "kind", a, b, rng)
    elif style == "schemer":
        if st["signal"] >= 1 and rng.random() < 0.5:
            t = rng.choice(alive)
            action = rng.choice(["rumor", "rumor", "evidence", "broadcast", "shift", "kind", "blackout", "meteor"])
            other = rng.choice([n for n in alive if n != t] or [t])
            text = {"rumor": f"{other} is stealing food.", "shift": other, "kind": other}.get(action, "")
            sim.meddle(st, action, t, text, rng)
    elif style == "contact":
        k = st.get("contact")
        if not k:
            memo.setdefault("mark", rng.choice(alive))
            if memo["mark"] in alive and rng.random() < 0.6:
                sim.talk(st, memo["mark"], "I need a friend in there.", None)
        else:
            memo["have"] = True
            kind = rng.choice(["cover", "secret", "plant"])
            tgt = rng.choice([n for n in alive if n != k["name"]] or alive)
            if sim.meddle(st, "favor", tgt, kind, rng):
                memo["favors"] = memo.get("favors", 0) + 1
            if memo.get("favors", 0) >= 3 and st["signal"] >= 2 and k["name"] in alive:
                sim.meddle(st, "evidence", k["name"], "", rng)   # turn on them
    elif style == "chaos":
        if rng.random() < 0.5:
            action = rng.choice(list(sim.COSTS) + ["talk", "favor"])
            t = rng.choice(alive + [None, "Nobody"])
            text = rng.choice(alive + ["", "cover", "secret", "plant", "x" * 300])
            try:
                if action == "talk":
                    sim.talk(st, t or alive[0], text or "?", None)
                else:
                    sim.meddle(st, action, t, text, rng)
            except Exception:
                problem("an action crashed", f"{action}({t!r}, {text[:20]!r})\n{traceback.format_exc(limit=3)}")


# ---------------------------------------------------------------- one game
def play(seed, style):
    global per_game
    rng = random.Random(seed)
    scenario = rng.choice([s for s in sim.SCENARIOS])
    identity = rng.choice(list(story.IDENTITIES) + [None])
    CTX["label"] = f"#{seed} {style}/{scenario}/{identity or 'random'}"
    per_game = {"posts": [], "fired": [], "groups": 0}
    st = sim.new_state(rng, scenario=scenario, identity=identity)
    CTX["st"] = st
    memo = {}
    for h in range(MAX_HOURS):
        if st["ending"]:
            break
        try:
            act(style, st, rng, memo)
            sim.tick(st, None, rng)
        except Exception:
            problem("the game crashed", f"{CTX['label']} hour {h}\n{traceback.format_exc(limit=6)}")
            return
        check(st, None)
    if not st["ending"]:
        problem("no ending after 14 days", CTX["label"])
        endings["(none)"] += 1
    else:
        endings[st["ending"]["kind"]] += 1
        days.append(st["day"])
    # the ending is the last word: nothing but your orders after it
    if st["ending"]:
        last_end = max(i for i, e in enumerate(st["feed"]) if e["kind"] == "end")
        for e in st["feed"][last_end + 1:]:
            if e["kind"] not in ("you", "end"):
                problem("posted after the ending", f"{CTX['label']}: {e['kind']} {e['title']}")
    recorded = {d["name"] for d in st.get("deaths", [])}
    for nm, c in st["crew"].items():
        if not c["alive"] and nm not in recorded:
            problem("a death missing from the records", f"{CTX['label']}: {nm}")
    # a choice only you were asked never says the commander decided it
    private = {a for a, arc in story.ARCS.items() for s in arc["stages"] if (s.get("choice") or {}).get("silent") is not None}
    asked = [p for p in per_game["posts"] if p[1] == "choice"]
    for i, p in enumerate(per_game["posts"]):
        if p[2] == "Too late":
            q = next((c for c in reversed(per_game["posts"][:i]) if c[1] == "choice"), None)
            if q and any(story.ARCS[a]["stages"][k].get("choice") and q[2] == story.ARCS[a]["stages"][k]["title"]
                         for a in private for k in range(len(story.ARCS[a]["stages"]))):
                problem("'Too late, the commander decided' on a private choice", f"{CTX['label']}: {q[2]}")
    fired = {f[1] for f in per_game["fired"]}
    titles = [p[2] for p in per_game["posts"]]
    for a in fired:
        seen["thread: " + a] += 1
    for name, hit in [("group scene", per_game["groups"] > 0),
                      ("a death", any(t.endswith(" is dead") for t in titles)),
                      ("memorial", any(t.startswith("Remembering") for t in titles)),
                      ("caught on the bridge", "caught" in fired),
                      ("finale (last night)", "finale" in fired),
                      ("pod runner", "runner" in fired),
                      ("contact offered", "contact" in fired),
                      ("contact taken", any(t.startswith("A favour") for t in titles) or memo.get("have")),
                      ("betrayed by contact", "Betrayed" in titles),
                      ("identity order done", any(m.get("mine") and m.get("done") for m in st["missions"])),
                      ("stranger docked", "A pod docked" in titles),
                      ("hull welded", "Hull welded" in titles),
                      ("fight", st["stats"].get("fights", 0) > 0)]:
        if hit:
            seen[name] += 1
    # deaths and memorials should match: every death gets remembered unless the game ended first
    deaths = [p for p in per_game["posts"] if p[2].endswith(" is dead")]
    mems = [p for p in per_game["posts"] if p[2].startswith("Remembering")]
    end_at = per_game["posts"][-1][0] if per_game["posts"] else 0
    fin_start = next((f[0] for f in per_game["fired"] if f[1] == "finale"), None)
    for d in deaths:
        n = d[2][:-len(" is dead")]
        if fin_start is not None and d[0] >= fin_start - sim.MEMORIAL_AFTER:
            continue   # the last night has its own goodbyes
        if end_at - d[0] > sim.MEMORIAL_AFTER + 12 and not any(n in m[2] for m in mems) \
                and sum(c["alive"] for c in st["crew"].values()) >= 3:
            problem("a death with no memorial", f"{CTX['label']}: {n}")
    # a memorial in the middle of the last night
    fin = [f for f in per_game["fired"] if f[1] == "finale"]
    if fin:
        start, stop = fin[0][0], fin[-1][0]
        for m in mems:
            if start < m[0] < stop:
                problem("a memorial during the last night", f"{CTX['label']}: {m[2]}")
    # choices that waited for an answer while another was open: count how many story turns fired per hour
    per_hour = collections.Counter(f[0] for f in per_game["fired"])
    if per_hour and max(per_hour.values()) > 2:
        problem("more than two story turns in one hour", f"{CTX['label']}: {max(per_hour.values())}")
    per_game = None


def main():
    n = int(next((a for a in sys.argv[1:] if a.isdigit()), 100))
    verbose = "-v" in sys.argv
    for i in range(n):
        play(1000 + i, STYLES[i % len(STYLES)])
        print(f"\r{i + 1}/{n} games", end="", flush=True)
    print()
    print(f"\nEndings: {dict(endings)}   average day reached: {sum(days) / max(1, len(days)):.1f}")
    print("\nHow often things turned up (games out of %d):" % n)
    for k, v in sorted(seen.items(), key=lambda kv: (kv[0].startswith("thread"), -kv[1])):
        print(f"  {v:4d}  {k}")
    missing = [a for a in story.ARCS if seen["thread: " + a] == 0]
    if missing:
        print("  never seen:", ", ".join(missing))
    print("\nProblems:" if problems else "\nProblems: none")
    for rule, ex in sorted(problems.items(), key=lambda kv: -len(kv[1])):
        print(f"  {len(ex):4d}  {rule}")
        for e in ex[: (10 if verbose else 2)]:
            print("        " + e.replace("\n", "\n        ")[:900])
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
