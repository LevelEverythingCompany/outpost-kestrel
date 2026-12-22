# Outpost Kestrel. Copyright (C) 2026 The Level Everything Company.
# SPDX-License-Identifier: GPL-3.0-or-later  (see LICENSE)
"""Play whole games with the real model, as the player would: talk to win a contact, make every call."""
import sys, random, time, json
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))   # the game folder
import sim
# python tools/live_game.py SEED LOGFILE [MODEL] [HOURS]
MODEL = sys.argv[3] if len(sys.argv) > 3 else "qwen/qwen3.5-4b"
HOURS = int(sys.argv[4]) if len(sys.argv) > 4 else 9 * 24
seed = int(sys.argv[1]); out = open(sys.argv[2], "w", encoding="utf-8")
rng = random.Random(seed)
st = sim.new_state(rng, identity=random.Random(seed).choice(list(sim.story.IDENTITIES)))
st["voices"] = True
seen = 0; t0 = time.time(); mark = None
def dump():
    global seen
    for e in st["feed"][seen:]:
        out.write(f"\n[{e.get('kind')}] D{st['day']} {st['hour']:02d}h  {e.get('title')}\n")
        if e.get("text"): out.write("   " + e["text"] + "\n")
        for who, said in e.get("lines") or []:
            out.write(f"   {who}: {said}\n")
    seen = len(st["feed"]); out.flush()
for h in range(HOURS):
    if st["ending"]: break
    al = sim.alive(st)
    if not st.get("contact") and al and h % 3 == 0:
        mark = mark if mark in al else al[0]
        try:
            r = sim.talk(st, mark, rng.choice(["You there? It's the voice.", "I know what you're hiding.", "Can you hear me? Keep this between us."]), MODEL)
            out.write(f"\n>> YOU to {mark}: talk -> {str(r)[:400]}\n")
        except Exception as ex:
            out.write(f"\n!! talk failed: {ex!r}\n")
    c = st.get("choice")
    if c and not c["picked"]:
        opt = "yes" if c["arc"] == "contact" else rng.choice(c["options"])[0]
        sim.choose(st, c["key"], opt); out.write(f"\n>> YOU chose {opt} on {c['key']}\n")
    if st.get("contact") and rng.random() < 0.08:
        sim.meddle(st, "favor", rng.choice(al), rng.choice(["cover", "secret"]), rng)
    try:
        sim.tick(st, MODEL, rng)
    except Exception as ex:
        out.write(f"\n!! tick failed: {ex!r}\n")
    dump()
    out.write(f"   ({time.time()-t0:.0f}s)\n")
out.write("\n\nENDING: " + json.dumps(st.get("ending"), indent=1)[:3000] + "\n")
out.close()
