# Outpost Kestrel. Copyright (C) 2026 The Level Everything Company.
# SPDX-License-Identifier: GPL-3.0-or-later  (see LICENSE)
"""Compose the title intro and the menu music, once, into audio/.

    python make_intro.py              -> audio/intro.wav and audio/menu.wav
    python make_intro.py bm_george    -> the same, with another Kokoro voice as the narrator
    python make_intro.py am_fenrir+am_michael out.wav   -> a blend of two voices, to a file of its own

Everything is made here: the narration (Kokoro, on this PC), the music (additive synthesis) and the
effects. Needs the voices folder (numpy, Kokoro)."""
import sys
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE / "voices" / "lib"))
sys.path.append(str(HERE / "voices" / "kokoro_lib"))
import numpy as np  # noqa: E402

SR = 44100
# Each take is read in one go, so the voice keeps its natural flow, then cut at its pause into two halves
# that are placed on the music. (text, speed)
TAKES = (("Welcome, fellow traveler!... To The Level Everything Company's...", 0.94),
         ("Out of this world!... Adventure!", 0.92))
NARRATOR = "bm_george"
MUSIC = 0.9   # music and effects level under the narrator
rng = np.random.default_rng(7)


def t_axis(secs):
    return np.arange(int(secs * SR)) / SR


def env(n, attack, release, curve=2.0):
    """0 -> 1 -> 0 over n samples, with attack and release in seconds."""
    e = np.ones(n)
    a, r = min(n, int(attack * SR)), min(n, int(release * SR))
    if a:
        e[:a] = np.linspace(0, 1, a) ** curve
    if r:
        e[-r:] *= np.linspace(1, 0, r) ** curve
    return e


def lowpass(x, cutoff):
    """One-pole low-pass; cutoff may be a number or an array (a sweep)."""
    cutoff = np.broadcast_to(np.asarray(cutoff, dtype=float), x.shape)
    a = 1 - np.exp(-2 * np.pi * cutoff / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i in range(len(x)):        # a loop, but only over short sounds
        acc += a[i] * (x[i] - acc)
        y[i] = acc
    return y


def pad(freqs, secs, bright=8, detune=0.004, attack=2.5, release=3.0):
    """A wide, slow string-and-brass pad: detuned saw-like stacks."""
    t = t_axis(secs)
    out = np.zeros((len(t), 2))
    for f in freqs:
        for side, d in ((0, -detune), (1, detune), (0, detune * 0.4), (1, -detune * 0.4)):
            ff = f * (1 + d)
            wave_ = sum(np.sin(2 * np.pi * ff * h * t + rng.random() * 6.28) / h ** 1.25 for h in range(1, bright + 1))
            out[:, side] += wave_
    out *= env(len(t), attack, release)[:, None]
    return out / (len(freqs) * 4)


def bell(f, secs=2.5, decay=2.2):
    t = t_axis(secs)
    w = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t * 3) \
        + 0.2 * np.sin(2 * np.pi * f * 5.4 * t) * np.exp(-t * 6)
    return w * np.exp(-t * decay) * env(len(t), 0.004, 0.05, 1)


def boom(secs=4.0, f0=70, f1=28):
    """The big hit: a falling sub, a cracked noise transient and a long tail."""
    t = t_axis(secs)
    freq = f1 + (f0 - f1) * np.exp(-t * 3.5)
    sub = np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-t * 1.1)
    crack = lowpass(rng.standard_normal(len(t)) * np.exp(-t * 9), 1800)
    return (sub * 0.9 + crack * 0.6)


def whoosh(secs, f_from, f_to, vol=0.5):
    n = int(secs * SR)
    sweep = np.geomspace(f_from, f_to, n)
    x = lowpass(rng.standard_normal(n), sweep)
    x -= lowpass(x, sweep * 0.25)          # band-pass: take out the bottom
    return x * env(n, secs * 0.7, secs * 0.3, 1.5) * vol * 6


def reverb(x, secs=3.2, wet=0.35, damp=2.2):
    """A big hall: convolution with decaying stereo noise."""
    n = int(secs * SR)
    t = np.arange(n) / SR
    ir = rng.standard_normal((n, 2)) * np.exp(-t * damp)[:, None]
    ir[:, 0] = lowpass(ir[:, 0], 6000)
    ir[:, 1] = lowpass(ir[:, 1], 5000)
    ir /= np.sqrt((ir ** 2).sum(axis=0))
    size = 1 << int(np.ceil(np.log2(len(x) + n)))
    out = np.zeros((len(x) + n, 2))
    for ch in range(2):
        src = x[:, ch] if x.ndim == 2 else x
        out[:, ch] = np.fft.irfft(np.fft.rfft(src, size) * np.fft.rfft(ir[:, ch], size), size)[:len(x) + n]
    dry = np.zeros_like(out)
    dry[:len(x)] = x if x.ndim == 2 else np.stack([x, x], 1)
    return dry * (1 - wet) + out * wet * 2.2


def place(mix, sound, at, vol=1.0, pan=0.0):
    i = int(at * SR)
    if sound.ndim == 1:
        sound = np.stack([sound * (1 - max(pan, 0)), sound * (1 + min(pan, 0))], 1)
    j = min(len(mix), i + len(sound))
    mix[i:j] += sound[:j - i] * vol


def voice_style(k, voice):
    """A Kokoro voice name, or a blend such as "am_fenrir+am_michael" (an even mix of the two)."""
    names = voice.split("+")
    return sum(k.get_voice_style(n) for n in names) / len(names), names[0]


def clean_voice(x, sr):
    """Studio polish: a proper resample to 44.1 kHz, rumble cut, a little presence and body, and gentle
    leveling so every word comes through at the same strength. No pitch or speed tricks."""
    from fractions import Fraction
    from scipy import signal
    f = Fraction(SR, sr).limit_denominator(1000)
    x = signal.resample_poly(np.asarray(x, dtype=float), f.numerator, f.denominator)
    x = signal.sosfilt(signal.butter(2, 75, "highpass", fs=SR, output="sos"), x)
    presence = signal.sosfilt(signal.butter(2, (2200, 6500), "bandpass", fs=SR, output="sos"), x)
    body = signal.sosfilt(signal.butter(2, (120, 320), "bandpass", fs=SR, output="sos"), x)
    x = x + presence * 0.45 + body * 0.35
    # leveling: a smooth gain that brings quiet syllables up and loud ones down (about 3:1 above the threshold)
    level = signal.sosfiltfilt(signal.butter(1, 12, fs=SR, output="sos"), np.abs(x)) + 1e-6
    thr = 0.25 * level.max()
    gain = np.where(level > thr, (level / thr) ** (1 / 3 - 1), 1.0)
    x = x * gain
    return x / (np.abs(x).max() + 1e-9)


def split_at_pause(x):
    """Cut a take at its longest pause between a quarter and four-fifths of the way through."""
    from scipy import signal
    env_ = signal.sosfiltfilt(signal.butter(1, 30, fs=SR, output="sos"), np.abs(x))
    env_ /= env_.max()
    idx = np.nonzero(env_ > 0.04)[0]
    lo, hi = max(0, idx[0] - 400), idx[-1] + 3000
    x, env_ = x[lo:hi], env_[lo:hi]
    quiet = env_ < 0.12
    best, run_start = (0, 0), None
    for i in range(len(x) // 4, len(x) * 4 // 5):
        if quiet[i] and run_start is None:
            run_start = i
        elif not quiet[i] and run_start is not None:
            if i - run_start > best[1] - best[0]:
                best = (run_start, i)
            run_start = None
    if best[1] - best[0] < 0.08 * SR:
        raise SystemExit("this voice runs the phrases together: no pause to cut at")
    mid = (best[0] + best[1]) // 2
    a = x[:mid].copy()
    fade = np.linspace(1, 0, min(len(a), int(0.04 * SR)))
    a[-len(fade):] *= fade
    b = x[mid:].copy()
    b[:len(fade)] *= fade[::-1]
    return a, b


def narrate(voice):
    """The narration: each take read whole at a natural pace, cleaned up, cut at its pause."""
    import onnxruntime as ort
    from kokoro_onnx import Kokoro
    so = ort.SessionOptions()
    so.intra_op_num_threads = 4
    k = Kokoro.from_session(ort.InferenceSession(str(HERE / "voices/kokoro/kokoro-v1.0.int8.onnx"), so,
                                                 providers=["CPUExecutionProvider"]),
                            str(HERE / "voices/kokoro/voices-v1.0.bin"))
    style, first = voice_style(k, voice)
    parts = []
    for text, speed in TAKES:
        samples, sr = k.create(text, voice=style, speed=speed, lang="en-gb" if first.startswith("b") else "en-us")
        parts += split_at_pause(clean_voice(samples, sr))
    return parts


def chord(names, octave_shift=0):
    notes = {"C": -9, "C#": -8, "D": -7, "Eb": -6, "E": -5, "F": -4, "F#": -3, "G": -2, "Ab": -1, "A": 0, "Bb": 1, "B": 2}
    out = []
    for n in names:
        name, octv = n[:-1], int(n[-1]) + octave_shift
        out.append(440 * 2 ** ((notes[name] + (octv - 4) * 12) / 12))
    return out


HIT = 11.4   # when the title lands


def intro(voice):
    """The intro, and the cue times the page uses to show the words with the voice."""
    parts = narrate(voice)
    starts = [1.5, 5.6, HIT + 0.3]
    adv = round(starts[2] + len(parts[2]) / SR + 0.3, 2)   # "Adventure!" lands with a second hit
    starts.append(adv + 0.03)
    menu_at = round(starts[3] + len(parts[3]) / SR + 1.2, 2)
    secs = max(24, int(menu_at + 6))
    mix = np.zeros((int(secs * SR), 2))
    music = np.zeros_like(mix)

    # 0s: the deep: a sub rumble and distant signal pings, as if a transmission is being found
    t = t_axis(secs)
    rumble = lowpass(rng.standard_normal(len(t)), 90) * 4 + np.sin(2 * np.pi * 36.7 * t) * 0.35
    rumble *= env(len(t), 1.0, 4.0, 1.5)
    place(music, rumble, 0, 0.55)
    for i, at in enumerate((0.05, 0.2, 0.35, 0.9, 1.0)):
        place(mix, bell(1760 if i % 2 else 1318.5, 0.6, 9), at, 0.07, pan=-0.6 if i % 2 else 0.6)
    place(mix, whoosh(1.8, 200, 6000, 0.25), 0.0, 1.0)

    # 2.8s: the pad opens: D minor, B flat, then C pulling up to the title
    progression = [(["D3", "A3", "D4", "F4"], 0.2, 4.4), (["Bb2", "F3", "Bb3", "D4"], 4.6, 3.4),
                   (["C3", "G3", "C4", "E4", "G4"], 8.0, 3.4)]
    for names, at, length in progression:
        place(music, pad(chord(names), length + 2.0, attack=1.4, release=2.0), at, 1.0)
        place(music, pad(chord(names[:1], -1), length + 2.0, bright=4, attack=1.0, release=2.0), at, 0.9)  # the bass
    arp = chord(["D5", "A5", "F5", "A5", "D6", "A5", "F5", "E5"])
    for i in range(36):   # shimmering arpeggio, quickening into the hit
        at = 0.5 + i * 0.29
        if at > HIT - 0.3:
            break
        f = arp[i % len(arp)] * (0.94387 if 4.6 <= at < 8.0 else 1.0595 if at >= 8.0 else 1)
        place(music, bell(f, 1.4, 3.5), at, 0.05 * min(1, i / 8), pan=0.5 if i % 2 else -0.5)
    place(mix, whoosh(2.4, 250, 9000, 0.12), HIT - 2.4, 1.0)     # the rise

    # the title lands: the hit, a huge D major, bright horns, stardust
    place(mix, boom(5.0), HIT, 1.5)
    place(music, pad(chord(["D2", "D3", "A3", "D4", "F#4", "A4", "D5"]), 8.5, bright=11, attack=0.05, release=6), HIT, 1.4)
    for i, f in enumerate(chord(["A4", "D5", "F#5", "A5"])):
        place(music, pad([f], 7.0 - i * 0.3, bright=10, attack=0.15, release=4.5), HIT + 0.25 + i * 0.22, 0.55)
    for i in range(16):
        place(music, bell(chord(["D6", "A6", "F#6", "D7"])[i % 4], 1.6, 4), HIT + 0.4 + i * 0.18, 0.03, pan=(i % 5 - 2) / 3)

    # "Adventure!": a second hit and a held brass chord under the word
    place(mix, boom(4.0, 60, 24), adv, 1.2)
    place(music, pad(chord(["D3", "A3", "D4", "F#4", "A4"]), 6.5, bright=12, attack=0.04, release=5), adv, 0.9)
    place(mix, whoosh(0.9, 400, 7000, 0.08), adv - 0.9, 1.0)

    music = reverb(music, 3.4, wet=0.4)[:len(mix)]
    mix += music
    mix *= MUSIC

    # the narrator: in front, with a hall behind them, music ducked under each phrase
    print("  phrases at " + ", ".join(f"{a:.2f}-{a + len(x) / SR:.2f}s" for a, x in zip(starts, parts)) + f"; menu {menu_at}s")
    voice_track = np.zeros_like(mix)
    for x, at, vol in zip(parts, starts, (0.95, 0.95, 1.0, 1.1)):
        place(voice_track, x, at, vol)
    voice_track = reverb(voice_track, 0.9, wet=0.07, damp=7.0)[:len(mix)]   # a close, dry voice: just a touch of room
    level = lowpass(np.abs(voice_track[:, 0]), 6)
    duck = 1 - 0.55 * np.clip(level / (level.max() + 1e-9) * 3, 0, 1)
    mix *= duck[:, None]
    mix += voice_track * 1.1

    mix *= env(len(mix), 0.01, 4.0, 1.2)[:, None]
    cues = {"narr1": starts[0], "narr2": starts[1], "title": HIT, "adventure": adv, "menu": menu_at}
    return mix, cues


def drum(secs=1.2, f0=120, f1=48, snap=0.5):
    """A big low drum: a falling sine with a short skin slap."""
    t = t_axis(secs)
    freq = f1 + (f0 - f1) * np.exp(-t * 18)
    body = np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-t * 4.5)
    slap = lowpass(rng.standard_normal(len(t)) * np.exp(-t * 40), 2500) * snap
    return body + slap


def place_wrap(mix, sound, at, vol=1.0, pan=0.0):
    """Like place, but anything past the end comes round to the start, so the loop has no seam."""
    if sound.ndim == 1:
        sound = np.stack([sound * (1 - max(0, pan)), sound * (1 + min(0, pan))], 1)
    i = int(at * SR) % len(mix)
    idx = (np.arange(len(sound)) + i) % len(mix)
    np.add.at(mix, idx, sound * vol)


def menu_loop():
    """The menu theme: a 64-second loop in two halves. The first builds (pads, choir, a driving string
    ostinato, distant drums); the second is the full thing, with war drums and a brass melody on top."""
    beat = 0.5                       # 120 beats a minute, a chord every 8 seconds
    chords = [(["D3", "A3", "D4", "F4"], "D"), (["Bb2", "F3", "Bb3", "D4"], "Bb"),
              (["F2", "C3", "F3", "A3"], "F"), (["C3", "G3", "C4", "E4"], "C")]
    roots = {"D": "D2", "Bb": "Bb1", "F": "F2", "C": "C2"}
    secs = 64.0
    mix = np.zeros((int(secs * SR), 2))
    big, small = drum(1.4, 110, 42, 0.6), drum(0.6, 220, 90, 0.9)
    for half in (0, 1):
        for c, (names, root) in enumerate(chords):
            at = half * 32 + c * 8
            # strings and a wordless choir
            place_wrap(mix, pad(chord(names), 9.5, bright=7, attack=1.2, release=2.5), at, 0.9 + 0.3 * half)
            place_wrap(mix, pad(chord(names, 1), 9.0, bright=2, detune=0.007, attack=2.5, release=3.0), at, 0.35 + 0.2 * half)
            place_wrap(mix, pad(chord([roots[root]]), 9.0, bright=5, attack=0.6, release=2.0), at, 1.0)
            # the ostinato: driving eighth notes on the root, octave jumps
            if half or c >= 1:
                low, high = chord([roots[root]], 1)[0], chord([roots[root]], 2)[0]
                for i in range(32):
                    f = high if i % 4 in (2,) else low
                    note = pad([f], 0.26, bright=8, detune=0.002, attack=0.006, release=0.18)
                    place_wrap(mix, note, at + i * beat / 2, (0.55 if i % 4 == 0 else 0.35) * (0.7 + 0.4 * half),
                               pan=-0.25 if i % 2 else 0.25)
            # drums: distant in the build, war drums in the second half
            if half or c >= 2:
                for bar in range(4):
                    t0 = at + bar * 2.0
                    place_wrap(mix, big, t0, 0.9 if half else 0.5)
                    place_wrap(mix, big, t0 + 1.0, 0.55 if half else 0.3)
                    if half:
                        for off, v in ((0.75, 0.35), (1.5, 0.45), (1.75, 0.55)):
                            place_wrap(mix, small, t0 + off, v, pan=0.3 if off == 1.5 else -0.3)
    # the brass melody over the second half: heroic, in D minor
    melody = [("D5", 2), ("A4", 1), ("D5", 1), ("E5", 2), ("F5", 2),
              ("F5", 3), ("E5", 1), ("D5", 2), ("Bb4", 2),
              ("C5", 2), ("F5", 2), ("A5", 3), ("G5", 1),
              ("E5", 4), ("D5", 2), ("E5", 2)]
    at = 32.0
    for name, length in melody:
        dur = length * 2 * beat           # each unit is one second (two beats)
        place_wrap(mix, pad(chord([name]), dur + 0.6, bright=12, detune=0.003, attack=0.09, release=0.7), at, 0.75)
        place_wrap(mix, pad(chord([name], -1), dur + 0.6, bright=10, detune=0.003, attack=0.12, release=0.7), at, 0.4)
        at += dur
    # shimmer on top
    for i in range(40):
        place_wrap(mix, bell(chord(["D6", "A5", "F6", "E6"])[i % 4], 2.0, 2.5), 0.7 + i * 1.6, 0.03, pan=0.4 if i % 2 else -0.4)
    wet = reverb(mix, 3.0, wet=0.35)
    tail = wet[len(mix):]
    wet = wet[:len(mix)]
    wet[:len(tail)] += tail          # wrap the tail round to the start, so the loop has no seam
    return wet


def save(path, x):
    x = x / max(1e-9, np.abs(x).max()) * 0.92
    path.parent.mkdir(exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    print("wrote", path, f"{len(x) / SR:.1f}s")


if __name__ == "__main__":
    import json
    narrator = sys.argv[1] if len(sys.argv) > 1 else NARRATOR
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / "audio" / "intro.wav"
    mix, cues = intro(narrator)
    save(out, mix)
    if len(sys.argv) <= 2:
        (HERE / "audio" / "intro.json").write_text(json.dumps(cues))   # the page times the words from this
        save(HERE / "audio" / "menu.wav", menu_loop())
