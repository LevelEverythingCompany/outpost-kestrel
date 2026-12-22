# Outpost Kestrel. Copyright (C) 2026 The Level Everything Company.
# SPDX-License-Identifier: GPL-3.0-or-later  (see LICENSE)
"""Record the in-game trailer to a video file: tab capture for the picture, the page's own audio mixed in."""
import sys, time
from playwright.sync_api import sync_playwright

URL = sys.argv[1]
OUT = sys.argv[2]

SETUP = r"""
async () => {
  const a = ac();
  const dest = a.createMediaStreamDestination();
  window.__dest = dest;
  const orig = AudioNode.prototype.connect;
  AudioNode.prototype.connect = function (target, ...rest) {
    const r = orig.call(this, target, ...rest);
    if (target === a.destination) orig.call(this, dest);
    return r;
  };
  const Real = window.Audio;
  window.Audio = function (src) {
    const el = new Real(src);
    el.crossOrigin = "anonymous";
    a.createMediaElementSource(el).connect(a.destination);
    return el;
  };
  // warm the two sound files so they start on cue
  await Promise.all(["/audio/intro.wav", "/audio/menu.wav"].map(u => fetch(u).then(r => r.arrayBuffer())));
  const css = document.createElement("style");
  css.textContent = ".stale { display:none !important; } body, * { cursor:none !important; }";
  document.head.append(css);
  return "ok";
}
"""

RECORD = r"""
async () => {
  const screen = await navigator.mediaDevices.getDisplayMedia({
    video: { frameRate: 30, width: { ideal: 1920 }, height: { ideal: 1080 }, resizeMode: "crop-and-scale" }, audio: false, preferCurrentTab: true });
  // the tab's size can wobble as capture starts; a fixed canvas keeps the recording at exactly 1920x1080
  const src = document.createElement("video");
  src.srcObject = screen; src.muted = true; await src.play();
  const cv = document.createElement("canvas"); cv.width = 1920; cv.height = 1080;
  const g = cv.getContext("2d");
  let drawing = true;
  const paint = () => { if (!drawing) return; g.fillStyle = "#000"; g.fillRect(0, 0, 1920, 1080);
    if (src.videoWidth) g.drawImage(src, 0, 0, 1920, 1080); requestAnimationFrame(paint); };
  paint();
  const stream = new MediaStream([...cv.captureStream(30).getVideoTracks(), ...window.__dest.stream.getAudioTracks()]);
  const type = ["video/mp4;codecs=avc1.640028,mp4a.40.2", "video/mp4;codecs=avc1,mp4a.40.2", "video/mp4"].find(t => MediaRecorder.isTypeSupported(t));
  if (!type) throw new Error("no mp4 recording here");
  window.__type = type;
  const rec = new MediaRecorder(stream, { mimeType: type, videoBitsPerSecond: 12_000_000, audioBitsPerSecond: 192_000 });
  const parts = [];
  rec.ondataavailable = e => e.data.size && parts.push(e.data);
  const done = new Promise(r => rec.onstop = r);
  console.log("track " + JSON.stringify(screen.getVideoTracks()[0].getSettings()) + " " + type);
  rec.start(1000);
  await new Promise(r => setTimeout(r, 700));
  await new Promise(r => setTimeout(r, 2300));
  beginIntro();
  await new Promise(r => setTimeout(r, 33000));
  rec.stop();
  drawing = false;
  screen.getTracks().forEach(t => t.stop());
  await done;
  const blob = new Blob(parts, { type: "video/mp4" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "title.mp4";
  document.body.append(link);
  window.__size = blob.size;
  link.click();
  return blob.size;
}
"""

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=False, args=[
        "--auto-accept-this-tab-capture", "--autoplay-policy=no-user-gesture-required",
        "--window-size=1300,880", "--window-position=0,0"])
    ctx = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1.5, accept_downloads=True)
    page = ctx.new_page()
    page.on("console", lambda m: print("console:", m.text[:200], flush=True))
    page.on("close", lambda _: print("page closed", flush=True))
    page.on("crash", lambda _: print("page crashed", flush=True))
    page.goto(URL)
    page.wait_for_selector("#front", state="visible", timeout=20000)
    time.sleep(2)
    print("setup:", page.evaluate(SETUP), flush=True)
    with page.expect_download(timeout=200000) as dl:
        size = page.evaluate(RECORD)
    dl.value.save_as(OUT)
    print("saved", OUT, size)
    browser.close()
