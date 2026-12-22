# Outpost Kestrel. Copyright (C) 2026 The Level Everything Company.
# SPDX-License-Identifier: GPL-3.0-or-later  (see LICENSE)
"""Crew voices made on this PC: Kokoro (natural) or Piper (fast).

Kokoro (voices/kokoro, voices/kokoro_lib) sounds close to a real person and takes about as long to make
a sentence as to say it. Piper (voices/models, voices/lib) sounds more synthetic but takes about 0.15s.
Lines are split into sentences and made ahead (while the next hour is being written), so the first
sentence plays at once and the rest are ready by the time it ends. Missing engines are skipped; with
none, the page uses the browser's voices."""
import os
import collections
import hashlib
import io
import re
import sys
import threading
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
VOICES = HERE / "voices"
LIB = VOICES / "lib"                 # Piper, onnxruntime, numpy
KLIB = VOICES / "kokoro_lib"         # Kokoro and its phonemizer
MODELS = Path(os.environ.get("OUTPOST_PIPER_MODELS") or VOICES / "models")   # Piper voices (tests can point elsewhere)
KOKORO = VOICES / "kokoro"           # Kokoro model and voice pack
KOKORO_MODEL = KOKORO / "kokoro-v1.0.int8.onnx"
KOKORO_VOICES = KOKORO / "voices-v1.0.bin"
KOKORO_THREADS = 4                   # measured: more threads made it slower

# who -> (Piper voice file, speed: >1 is slower, voice variation, rhythm variation)
# Piper's own defaults are 0.667 and 0.8; lower sounds flat and robotic, so the crew sit at or above them.
# Every voice here is cleared for release (see LICENCE CHECK.md). The cast before the 2026-12-10 recast
# (alan, amy, lessac, ryan) couldn't be shipped; its backup folder was removed on 2026-12-12.
CAST = {
    "Vex":     ("en_US-ljspeech-medium", 1.05, 0.4, 0.6),   # the commander: clear, controlled (low variation: no cracks)
    "Juno":    ("en_US-kristin-medium", 0.96, 0.75, 0.95),  # the engineer: blunt, tired
    "Pim":     ("en_US-joe-medium", 0.9, 0.8, 1.05),        # the botanist: quick and scared
    "Okafor":  ("en_US-john-medium", 1.04, 0.7, 0.9),       # the medic: soft, careful
    "Rook":    ("en_US-bryce-medium", 0.97, 0.78, 1.0),     # the cargo hand: loose until he isn't
    "Sable":   ("en_GB-jenny_dioco-medium", 1.1, 0.62, 0.75),  # the stranger: too calm
    "Kestrel": ("en_GB-cori-medium", 1.0, 0.45, 0.5),       # the station computer: flat on purpose
    "Narrator": ("en_US-norman-medium", 1.08, 0.6, 0.8),    # reads the story's big moments
}
# who -> (Kokoro voice, speed: >1 is faster)
KCAST = {
    "Vex":     ("af_heart", 1.0),      # clear, steady, the best-rated voice
    "Juno":    ("af_kore", 1.05),      # lower, blunt
    "Pim":     ("am_puck", 1.08),      # young, quick
    "Okafor":  ("bm_lewis", 0.95),     # older, British, careful (George is the narrator's)
    "Rook":    ("am_michael", 1.0),    # smooth, easy
    "Sable":   ("bf_emma", 0.9),       # British, too calm
    "Kestrel": ("bf_isabella", 0.95),  # the station computer
    "Narrator": ("bm_george", 0.9),    # the title screen's voice, reading the story's big moments
}
ENGINES = ("kokoro", "piper")

_piper_voices = {}
_kokoro = None
_load = threading.Lock()
_make = {"piper": threading.Lock(), "kokoro": threading.Lock()}
_cache = collections.OrderedDict()
CACHE_MAX = 600
_errors = {}
_lib = None

# the jobs waiting to be voiced: intercom replies go first, a new draft replaces an older one
_jobs = []
_jobs_lock = threading.Condition()
_worker = None
engine_now = None    # the engine the page uses; set by the page
picks_now = {}       # the player's own casting for that engine


def _paths():
    for p in (LIB, KLIB):
        if p.exists() and str(p) not in sys.path:
            sys.path.append(str(p))   # after the game's own files, so nothing there is shadowed


def choices(engine="piper"):
    """Voices on this PC for an engine."""
    if engine == "kokoro":
        if not (KOKORO_MODEL.exists() and KOKORO_VOICES.exists()):
            return []
        return sorted(v for v, _ in KCAST.values()) + sorted(EXTRA_KOKORO - {v for v, _ in KCAST.values()})
    return sorted(p.stem for p in MODELS.glob("*.onnx")) if MODELS.exists() else []


# good English Kokoro voices that aren't cast by default, offered in Cast
EXTRA_KOKORO = {"af_bella", "af_nicole", "af_sarah", "af_aoede", "af_nova", "am_fenrir", "am_onyx",
                "am_echo", "am_liam", "bm_fable", "bm_lewis", "bm_daniel", "bf_alice", "bf_lily"}


def available(engine=None):
    if engine is None:
        return any(available(e) for e in ENGINES)
    if engine == "kokoro":
        return KLIB.exists() and LIB.exists() and bool(choices("kokoro")) and "kokoro" not in _errors
    return LIB.exists() and bool(choices("piper")) and "piper" not in _errors


def engines():
    return [e for e in ENGINES if available(e)]


def default_engine():
    found = engines()
    return found[0] if found else None


# names the voices get wrong, spelled the way they're said (espeak, under both Kokoro and Piper, says
# "Okafor" as AH-ka-fer; the Igbo name is oh-KAH-for). Only what is spoken changes, never the text on screen.
SAY_AS = {"Okafor": "Oh-kahfor"}


def clean(text):
    """What is said out loud: no stage directions or emoji (the page does the same)."""
    text = re.sub(r"\([^)]*\)|\*[^*]*\*", "", str(text))
    for name, said in SAY_AS.items():
        text = re.sub(rf"\b{name}\b", said, text)
    text = re.sub(r"[^\w\s.,!?'’\"“”:;\-–—…]", "", text)
    return re.sub(r"\s+", " ", text).strip()[:600]


def chunks(text):
    """Sentences, so a long line starts playing after its first one. The page splits the same way."""
    parts = [p for p in re.split(r"(?<=[.!?…])\s+", str(text).strip()) if p.strip()]
    out = []
    for p in parts:   # very short bits ride along with the sentence before
        if out and len(p) < 12:
            out[-1] += " " + p
        else:
            out.append(p)
    return out


def pick(who, voice=None, engine="piper"):
    if engine == "kokoro":
        base = KCAST.get(who, KCAST["Kestrel"])
        if voice and voice in choices("kokoro"):
            return ("kokoro", voice, base[1])
        return ("kokoro",) + base if choices("kokoro") else None
    base = CAST.get(who, CAST["Kestrel"])
    if voice and voice in choices("piper"):
        return ("piper", voice) + base[1:]
    if base[0] not in choices("piper"):
        return None
    return ("piper",) + base


def key(who, text, voice=None, engine="piper"):
    p = pick(who, voice, engine)
    if not p:
        return None
    return hashlib.sha1(f"{p}|{clean(text)}".encode()).hexdigest()[:20]


def _piper():
    global _lib
    if _lib or "piper" in _errors:
        return _lib
    _paths()
    try:
        from piper_tts import PiperVoice, SynthesisConfig
        _lib = (PiperVoice, SynthesisConfig)
    except Exception as e:  # missing or broken install
        _errors["piper"] = repr(e)
    return _lib


def _piper_voice(name):
    with _load:
        if name not in _piper_voices:
            found = _piper()
            if not found:
                return None
            _piper_voices[name] = found[0].load(str(MODELS / f"{name}.onnx"))
        return _piper_voices[name]


def _kokoro_engine():
    global _kokoro
    with _load:
        if _kokoro is None and "kokoro" not in _errors:
            _paths()
            try:
                import onnxruntime as ort
                from kokoro_onnx import Kokoro
                so = ort.SessionOptions()
                so.intra_op_num_threads = KOKORO_THREADS
                session = ort.InferenceSession(str(KOKORO_MODEL), so, providers=["CPUExecutionProvider"])
                _kokoro = Kokoro.from_session(session, str(KOKORO_VOICES))
            except Exception as e:
                _errors["kokoro"] = repr(e)
                print("Kokoro unavailable:", repr(e), flush=True)
        return _kokoro


def _wav(samples, rate):
    import numpy as np
    pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def make(who, text, voice=None, engine=None):
    """WAV bytes for this line (or sentence), or None."""
    engine = engine if engine in ENGINES else default_engine()
    if not engine or not available(engine):
        return None
    p, said = pick(who, voice, engine), clean(text)
    if not p or not said:
        return None
    k = key(who, text, voice, engine)
    with _make[engine]:
        if k in _cache:
            _cache.move_to_end(k)
            return _cache[k]
        if engine == "kokoro":
            kk = _kokoro_engine()
            if kk is None:
                return None
            samples, rate = kk.create(said, voice=p[1], speed=p[2], lang="en-gb" if p[1].startswith("b") else "en-us")
            data = _wav(samples, rate)
        else:
            v = _piper_voice(p[1])
            if v is None:
                return None
            cfg = _piper()[1](length_scale=p[2], noise_scale=p[3], noise_w_scale=p[4], sentence_silence=0.22)
            buf = io.BytesIO()
            with wave.open(buf, "wb") as w:
                v.synthesize_wav(said, w, syn_config=cfg)
            data = buf.getvalue()
        _cache[k] = data
        while len(_cache) > CACHE_MAX:
            _cache.popitem(last=False)
        return data


def _work():
    while True:
        with _jobs_lock:
            while not _jobs:
                _jobs_lock.wait()
            who, text, voice, engine, _urgent = _jobs.pop(0)
        try:
            make(who, text, voice, engine)
        except Exception as e:
            print("voice failed:", repr(e), flush=True)


def prepare(lines, urgent=False):
    """Voice these [who, text] lines in the background, sentence by sentence, with the page's engine and casting.
    urgent (an intercom reply) goes first; otherwise this batch replaces whatever draft was still waiting."""
    global _worker
    engine = engine_now if engine_now in engines() else default_engine()
    if not engine:
        return
    jobs = [(who, part, picks_now.get(who), engine, urgent)
            for who, text in lines if who in CAST for part in chunks(text)]
    with _jobs_lock:
        if urgent:
            _jobs[:0] = jobs
        else:
            _jobs[:] = [j for j in _jobs if j[4]] + jobs
        _jobs_lock.notify()
    if _worker is None:
        _worker = threading.Thread(target=_work, daemon=True)
        _worker.start()


def set_cast(engine, picks):
    """The page tells us which engine and voices it uses, so lines made ahead match."""
    global engine_now
    if engine in ENGINES:
        engine_now = engine
    picks_now.clear()
    if isinstance(picks, dict) and engine in ENGINES:
        picks_now.update({k: v for k, v in picks.items() if k in CAST and v in choices(engine)})


def warm():
    """Load the voices once, in the background, so the first line isn't slow."""
    def go():
        if available("kokoro"):
            k = _kokoro_engine()
            if k is not None:
                try:
                    k.create("Ready.", voice="af_heart", lang="en-us")
                except Exception as e:
                    print("Kokoro warm-up failed:", repr(e), flush=True)
        if available("piper"):
            for p in {c[0] for c in CAST.values()}:
                if p in choices("piper"):
                    try:
                        _piper_voice(p)
                    except Exception as e:
                        print("voice load failed:", p, repr(e), flush=True)
    if available():
        threading.Thread(target=go, daemon=True).start()
