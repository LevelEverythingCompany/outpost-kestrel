# Outpost Kestrel. Copyright (C) 2026 The Level Everything Company.
# SPDX-License-Identifier: GPL-3.0-or-later  (see LICENSE)
import sys, pathlib
from playwright.sync_api import sync_playwright
src = pathlib.Path(sys.argv[1]).as_uri(); out = sys.argv[2]
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    pg = b.new_page(viewport={"width": 960, "height": 540})
    pg.set_content(f'<body style="margin:0;background:#000"><video id=v src="{src}" muted style="width:960px;height:540px"></video></body>')
    print(pg.evaluate("""async () => { const v = document.getElementById('v'); await new Promise(r => v.readyState >= 1 ? r() : v.onloadedmetadata = r);
      return [v.duration, v.videoWidth, v.videoHeight]; }"""))
    for t in sys.argv[3:]:
        pg.evaluate(f"""async () => {{ const v = document.getElementById('v'); v.currentTime = {t}; await new Promise(r => v.onseeked = r); await new Promise(r => setTimeout(r, 150)); }}""")
        pg.screenshot(path=f"{out}/frame{t}.png")
    b.close()
