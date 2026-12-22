# Outpost Kestrel: licence check

Done December 10, 2026, for the open-source release. It reads each part's own licence file, package metadata or model card, as published on that day. **This is a careful reading, not legal advice.** If the game is ever sold or used commercially, have someone qualified check it.

## The short answer

- **The game can be released open source.** Almost everything it uses allows that.
- **The game will need to be GPL-3.0.** The speech engines depend on espeak-ng, which is GPL-3.0, and so are Piper and phonemizer. Anything shipped together with them has to be GPL-3.0-compatible. GPL-3.0 is a normal, well-known open-source licence: anyone can play, share and change the game, and anyone who shares a changed copy must share their changes too.
- **4 of the 8 Piper voices can't safely be shipped.** Three forbid commercial use or are research-only, and one has no clear licence. Kokoro (the default voices), the AI model and llama.cpp are all fine.

## Part by part

### The AI

| Part | Licence | OK to ship? | What a release must do |
|---|---|---|---|
| llama.cpp (`ai/llama`, build b13146) | MIT | Yes | Include its MIT notice |
| LLVM OpenMP (`libomp.dll`, inside llama.cpp) | Apache-2.0 with LLVM exception (its `LICENSE-LLVM-OpenMP` is in the zip) | Yes | Keep that file |
| Qwen3.5-4B model (Qwen; GGUF by lmstudio-community) | Apache-2.0 | Yes | Include the Apache licence; say it's Qwen3.5-4B by the Qwen team |

### Voices: Kokoro (the default "natural voices")

| Part | Licence | OK? |
|---|---|---|
| Kokoro-82M model and voice pack (`voices/kokoro`) | Apache-2.0 | Yes |
| kokoro-onnx 0.4.7 | MIT | Yes |
| espeakng-loader 0.2.4, which carries `espeak-ng.dll` and its data | espeak-ng is GPL-3.0-or-later (the loader's metadata gives no licence) | Yes, but GPL |
| phonemizer-fork 3.3.1 | GPL-3.0-or-later | Yes, but GPL |
| The other helper libraries (onnxruntime, numpy, regex, babel, rdflib, csvw, segments and so on) | MIT, BSD, Apache-2.0 or PSF | Yes |

The intro narration and menu music were made by this game's own scripts with Kokoro, so they are the game's own.

### Voices: Piper (the "fast voices")

| Part | Licence | OK? |
|---|---|---|
| Piper 1.9 (piper-tts, `voices/lib`) | GPL-3.0-or-later | Yes, but GPL |
| onnxruntime, numpy, protobuf, flatbuffers, pathvalidate, packaging | MIT, BSD or Apache-2.0 | Yes |

Each Piper voice is trained on someone's recordings, and those recordings set the terms:

| Voice | Who it plays now | Recordings' licence | OK to ship? |
|---|---|---|---|
| joe | Pim | CC0 (no conditions) | **Yes** |
| norman | spare | Public domain (LibriVox) | **Yes** |
| cori | the station | CC BY 4.0 | **Yes**, with credit: Hi-Fi TTS dataset, NVIDIA |
| jenny_dioco | Sable | Dioco's own licence: commercial use allowed | **Yes**, the voice must be called "Jenny (Dioco)" where practical |
| amy | Juno | The model card only says "see URL"; it was fine-tuned from a CC BY 4.0 voice | **Unclear**: leave it out |
| alan | Okafor | "All rights reserved… Not licensed for commercial use" (Mycroft AI) | **No** |
| lessac | Vex | Blizzard 2013 / Voice Factory research licence: the recordings are their property | **No** |
| ryan | Rook | CC BY-NC-SA 4.0 (non-commercial) | **No**: non-commercial terms don't fit an open-source release |

### The game itself

- **The code** (`sim.py`, `story.py`, `outpost.py`, `index.html`, `engine.py`, `tts.py` and the scripts) was written for this project. Its licence is yours to choose: GPL-3.0 to match the voices.
- **Art, sounds, music, trailer, icon:**
  - The portraits, the map art and every sound effect are drawn or synthesized by the game's own code.
  - The icon came from a script made for the game.
  - The trailer is recorded from the game itself.
  - There are no downloaded fonts, pictures or sound files: the page uses the PC's own fonts.
- **Text:**
  - The story, dialogue examples and stand-in lines were written for the game.
  - The trailer and game text name no shows, films or games.

## Update: recast done (December 10, 2026)

The Piper cast now uses only safe voices: ljspeech (Vex, public domain), kristin (Juno, public domain), joe (Pim, CC0), john (Okafor, public domain), bryce (Rook, public domain), jenny_dioco (Sable, credit "Jenny (Dioco)"), cori (station, CC BY 4.0), norman (narrator, public domain). The spares are kathleen (CC0) and mike (CC0). The four unsafe voices were moved to `voices/backup - original Piper cast`, which must not be shipped.

## Update: the game window (December 17, 2026)

The launcher now opens the game in its own window through **pywebview** (BSD-3-Clause), which ships Microsoft's **WebView2 SDK** files. Their licence on nuget.org is a 3-clause BSD text (copyright Microsoft Corporation): redistribution in binary form is allowed if the notice and disclaimer ship too, which `licenses/WebView2-SDK-BSD.txt` does, and Microsoft's name can't be used to promote the game. pywebview's other helpers are MIT, MIT-0, BSD-3-Clause and PSF-2.0. All are GPL-3.0-compatible. The WebView2 Runtime is part of Windows and isn't shipped.

## Recommendations

1. **License the game GPL-3.0-or-later.** It matches the voices, keeps every copy open, and lets anyone have the adventure for free.
   - The other route is to put the game under MIT and offer speech as a separate optional download. That's more work for players, for little gain.
2. **Recast the Piper voices to safe ones** before release, or drop Piper and keep only Kokoro, which is better anyway and fully clear.
   - For Piper, the safe voices are joe, norman, cori and jenny_dioco.
   - The rhasspy/piper-voices collection has more English voices to check, one by one, the same way.
3. **Add a `THIRD-PARTY-NOTICES` file and a `licenses/` folder** to the release. It holds the MIT notice for llama.cpp, the Apache-2.0 text for Qwen and Kokoro, the GPL-3.0 text, and the credits for cori and Jenny (Dioco).
4. **Show credits in the game:** the Qwen team, llama.cpp, Kokoro, espeak-ng, Piper, and Jenny (Dioco) if that voice ships.
5. **Things to decide that aren't licences:**
   - The intro line credits The Level Everything Company.
   - Check the name "Outpost Kestrel" before release.
   - Keep `save*.json`, `ratings.json`, `outpost.log` and `engine.log` out of the public copy.

## Sources (read December 10, 2026)

- llama.cpp licence: github.com/ggml-org/llama.cpp, file `LICENSE`.
- Qwen3.5-4B: huggingface.co/Qwen/Qwen3.5-4B (apache-2.0). lmstudio-community/Qwen3.5-4B-GGUF (apache-2.0).
- Kokoro-82M: huggingface.co/hexgrad/Kokoro-82M (apache-2.0). kokoro-onnx: its package metadata.
- Python libraries: each one's `METADATA` in `voices/lib` and `voices/kokoro_lib`.
- Piper voices: each `MODEL_CARD` in huggingface.co/rhasspy/piper-voices.
- The Jenny dataset: github.com/dioco-group/jenny-tts-dataset, README.
- Lessac: cstr.ed.ac.uk, Blizzard 2013 Lessac licence page.
