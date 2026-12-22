# Outpost Kestrel

*A stranded space crew with secrets, written live by an AI that runs on your own PC.*

Five people are stuck on a failing outpost. The supply ship is late. The air, the food and the power are running out, and every one of them is hiding something. You're a voice on their intercom, and nobody knows who you are.

Every scene is written as it happens, by an AI on your PC. The crew remember what was said and who hurt whom. They fall in love, hold grudges, vote each other into lockup, and sometimes don't make it. No two games are the same. It plays like a show you can steer.

![The station, mid-game: the crew on the map, a live scene, your secret orders and life support](docs/screenshots/station.jpg)

| | |
|---|---|
| ![The title menu](docs/screenshots/title.jpg) | ![An ending, saved with the "Save image" button](docs/screenshots/ending.jpg) |

## What you do

- **Talk to them** over the intercom. Win someone's trust, and they may become your secret contact.
- **Meddle:** start rumours, plant evidence, cut the lights, send a supply crate. But the more you meddle, the more the crew suspect someone is pulling the strings.
- **Follow your orders.** Each game you secretly play someone with a reason to be listening. Who you are is revealed at the end.
- **Solve the mysteries** before the last clue, and watch it end in rescue, an escape pod, or silence.

## Install (Windows)

1. Download `Outpost.Kestrel.Setup.1.0.0.exe` (about 190 MB) from the [Releases page](https://github.com/LevelEverythingCompany/outpost-kestrel/releases) and run it. It installs just for you, with no admin rights needed.
2. Start **Outpost Kestrel** from the Start menu.
3. The first time, click **"No AI yet · click to get the built-in AI"**. This downloads the AI model once (Qwen3.5-4B, 2.7 GB). You can play with stand-in lines while it downloads.

**Your PC needs:**
- Windows 10 or 11, 64-bit.
- About 4 GB free on the graphics card for the best speed. The game also runs on the processor, just slower.
- 8 GB of memory.
- 4 GB of disk space.

Windows may warn about an "unknown publisher", because the installer isn't code-signed yet. Click **More info → Run anyway**.

**Optional extras:**
- **Fast voices.** The crew speak with natural voices out of the box. Under **Voices → Choose each person's voice** you can also download the fast Piper voices (634 MB).
- **Your own model.** If you already use LM Studio, the game uses whatever model it has loaded. Pick **AI → LM Studio**.

## How to play

- **Space** plays or pauses, **N** jumps to the next hour, **H** opens the guide (also under **How to play** on the menu, and the **?** button), **Esc** closes a panel.
- Pick a scenario under **New game**: The late ship (Normal), Thin air (Hard), Quarantine (Hard) or Powder keg (Wild).
- A game lasts 4 to 6 days on the station, about 30 to 45 minutes at Normal speed.
- Rate scenes with **👍 / 👎** to teach the crew how to talk. A 👎 line is never said again.
- At the end, **Save the story** keeps the whole game as a text file, and **Save image** makes a spoiler-free picture of how it ended, to share.
- **Past games** on the main menu keeps every ending, with the crew's faces and fates.

## If something goes wrong

- **"Built-in AI failed"**: usually the graphics card is short of memory. Close other games and try again. `engine.log` in the game folder says why.
- **"No AI found · stand-in lines"**: the AI model isn't downloaded yet, or couldn't start. Point at the pill to see why.
- **"Not connected"** in the header: the game stopped. Close the window and open it again.
- **"The game couldn't start"**: the details are in `outpost.log` in the game folder.
- The game folder is `%LocalAppData%\Programs\Outpost Kestrel`. Your saves live there too.
- Uninstalling removes the game and the downloaded AI model, and leaves your saves.

## Privacy

Everything runs on your PC: the AI, the voices and your saves. The game only goes online when you ask it to download the AI model or the fast voices.

## Credits

Made by **The Level Everything Company**, © 2026.

Built on:
- [llama.cpp](https://github.com/ggml-org/llama.cpp)
- [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B) by the Qwen team
- [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) and [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx)
- [espeak-ng](https://github.com/espeak-ng/espeak-ng)
- [pywebview](https://github.com/r0x0r/pywebview), for the game's window
- [Piper](https://github.com/OHF-Voice/piper1-gpl), with voices from the [Piper voice library](https://huggingface.co/rhasspy/piper-voices), including the voice "Jenny (Dioco)"

Full details are in `THIRD-PARTY-NOTICES.md`.

## Licence

Outpost Kestrel is free software under the **GNU General Public License, version 3 or later** (see `LICENSE`). You may play it, share it and change it. If you share a changed version, share its source code too, under the same licence.

## Building from source

See "Building from source" in `DEVELOPMENT.md`: the full developer notes, including how the AI, the voices and the installer are put together.
