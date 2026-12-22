# Outpost Kestrel: third-party notices

Outpost Kestrel, copyright (C) 2026 The Level Everything Company, is free software under the GNU General Public License, version 3 or (at your option) any later version. The full text is in `LICENSE`. These are the other people's work it ships with or uses, and their licences. The full licence texts are in the `licenses/` folder.

## Python
- **Python 3.14** (the Windows embeddable package, in `python/`), copyright (c) Python Software Foundation. PSF licence: `python/LICENSE.txt` in the installed game. https://www.python.org

## The built-in AI
- **llama.cpp** (`ai/llama`), copyright (c) 2023-2026 The ggml authors. MIT licence: `licenses/llama.cpp-MIT.txt`. https://github.com/ggml-org/llama.cpp
- **LLVM OpenMP runtime** (`libomp.dll`, shipped with llama.cpp). Apache-2.0 with LLVM exceptions: `licenses/LLVM-OpenMP.txt`.
- **Qwen3.5-4B**, by the Qwen team, in GGUF form by lmstudio-community. Apache-2.0: `licenses/Apache-2.0.txt`. https://huggingface.co/Qwen/Qwen3.5-4B

## Natural voices (Kokoro)
- **Kokoro-82M** model and voices, by hexgrad. Apache-2.0. https://huggingface.co/hexgrad/Kokoro-82M
- **kokoro-onnx**, by thewh1teagle. MIT.
- **espeak-ng** (through espeakng-loader). GPL-3.0-or-later: `licenses/GPL-3.0.txt`. https://github.com/espeak-ng/espeak-ng
- **phonemizer-fork**. GPL-3.0-or-later.

## Fast voices (Piper)
- **Piper** 1.9, by the Home Assistant authors. GPL-3.0-or-later. https://github.com/OHF-Voice/piper1-gpl
- Voices, from https://huggingface.co/rhasspy/piper-voices. Each voice's model card is in `voices/models/cards`.
  - ljspeech (Vex), kristin (Juno), john (Okafor), bryce (Rook) and norman (narrator): public domain.
  - joe (Pim), kathleen and mike: CC0.
  - cori (the station): CC BY 4.0. It is based on the Hi-Fi Multi-Speaker English TTS dataset by NVIDIA.
  - jenny_dioco (Sable): the voice "Jenny (Dioco)", from the Jenny dataset by Dioco.

## Libraries
onnxruntime (MIT), numpy (BSD-3-Clause), protobuf and flatbuffers (BSD-3-Clause and Apache-2.0), packaging (Apache-2.0 or BSD), pathvalidate (MIT), regex (Apache-2.0), babel (BSD-3-Clause), rdflib (BSD-3-Clause), csvw and segments (Apache-2.0); attrs, colorlog, dlinfo, jsonschema, jsonschema-specifications, language-tags, pyparsing, referencing, rpds-py and termcolor (MIT); cloudpickle, colorama, isodate, joblib and python-dateutil (BSD); rfc3986 and tzdata (Apache-2.0); uritemplate (BSD-3-Clause or Apache-2.0); typing_extensions (PSF-2.0). Most keep their own licence file in their `*.dist-info` folder under `voices/`.

## The game window
- **pywebview** 6.2.1, by Roman Sirokov and contributors. BSD-3-Clause. https://github.com/r0x0r/pywebview
- **Microsoft WebView2 SDK** files inside pywebview (`lib/webview/lib`), copyright (C) Microsoft Corporation. BSD-style licence: `licenses/WebView2-SDK-BSD.txt`. The web engine itself, the WebView2 Runtime, is part of Windows and isn't shipped.
- pythonnet and clr_loader (MIT), cffi (MIT-0), pycparser (BSD-3-Clause), bottle (MIT), proxy_tools (MIT), typing_extensions (PSF-2.0). Each one's own licence file is kept in its `*.dist-info` folder under `lib/`.

## Not shipped
`voices/backup - original Piper cast` holds voices that aren't cleared for release (lessac, amy, alan, ryan). It must never be included in a public copy.
