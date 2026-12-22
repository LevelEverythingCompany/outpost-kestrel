# Outpost Kestrel. Copyright (C) 2026 The Level Everything Company.
# SPDX-License-Identifier: GPL-3.0-or-later  (see LICENSE)
"""Read-only bug crawl: reuses playtest.py's players and checks, adds more, on fresh seeds. Changes no project files."""
import collections, json, random, sys, traceback
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))   # the game folder
import sim, story, playtest as pt

extra = collections.defaultdict(list)
def bad(rule, d):
    extra[rule].append(d)

ROOMS = set(sim.ROOMS) if hasattr(sim, "ROOMS") else None
start, n = int(sys.argv[1]), int(sys.argv[2])
feed_max = 0
for i in range(n):
    seed = start + i
    style = pt.STYLES[i % len(pt.STYLES)]
    rng = random.Random(seed)
    sc = rng.choice(list(sim.SCENARIOS))
    idt = rng.choice(list(story.IDENTITIES) + [None])
    label = f"#{seed} {style}/{sc}/{idt}"
    pt.CTX["label"] = label
    pt.per_game = {"posts": [], "fired": [], "groups": 0}
    st = sim.new_state(rng, scenario=sc, identity=idt)
    pt.CTX["st"] = st
    memo = {}
    ended_at = None
    try:
        for h in range(pt.MAX_HOURS):
            if st["ending"]:
                break
            pt.act(style, st, rng, memo)
            before = len(st["feed"])
            sim.tick(st, None, rng)
            pt.check(st, None)
            # clock
            if not (7 <= st["hour"] <= 22):
                bad("hour out of the waking day", f"{label} hour={st['hour']}")
            # rooms and plans
            for name, c in st["crew"].items():
                if ROOMS and c.get("room") not in ROOMS:
                    bad("someone in an unknown room", f"{label} {name}: {c.get('room')}")
                plan = c.get("plan") or {}
                tgt = plan.get("target")
                if c["alive"] and tgt in st["crew"] and not st["crew"][tgt]["alive"] and plan.get("intent") not in ("story",):
                    bad("a plan aimed at someone dead", f"{label} d{st['day']}h{st['hour']} {name} -> {tgt} ({plan.get('intent')})")
            # posts after the ending
            if st["ending"]:
                kinds = [e["kind"] for e in st["feed"][before:]]
                if "end" in kinds:
                    last_end = max(j for j, k in enumerate(kinds) if k == "end")
                    after = [st["feed"][before + j] for j in range(last_end + 1, len(kinds)) if kinds[j] not in ("you", "end")]
                    for e in after:
                        bad("posted after the ending", f"{label}: {e['kind']} {e['title']}")
            # save round-trip every 24 hours
            if h % 24 == 0:
                try:
                    json.loads(json.dumps(st))
                except Exception as ex:
                    bad("save doesn't round-trip", f"{label}: {ex}")
            feed_max = max(feed_max, len(st["feed"]))
    except Exception:
        bad("crash", f"{label}\n{traceback.format_exc(limit=5)}")
        pt.per_game = None
        continue
    dead = [nm for nm, c in st["crew"].items() if not c["alive"]]
    recorded = {d["name"] for d in st.get("deaths", [])}
    for nm in dead:
        if nm not in recorded and nm != "Sable" or (nm == "Sable" and st.get("arrived") and nm not in recorded):
            bad("a death missing from the records", f"{label}: {nm}")
    if st["ending"] and st["ending"]["kind"] == "rescue" and not any(c["alive"] for c in st["crew"].values()):
        bad("rescued with nobody alive", label)
    if st["ending"]:
        try:
            json.loads(json.dumps(st))
        except Exception as ex:
            bad("finished save doesn't round-trip", f"{label}: {ex}")
    pt.per_game = None
    print(f"\r{i + 1}/{n}", end="", flush=True)

print()
print("playtest checks:", {k: len(v) for k, v in pt.problems.items()} or "none")
for k, v in pt.problems.items():
    for e in v[:3]:
        print("   ", k, "|", e[:300])
print("extra checks:", {k: len(v) for k, v in extra.items()} or "none")
for k, v in extra.items():
    for e in v[:4]:
        print("   ", k, "|", e[:400])
print("largest feed:", feed_max)
