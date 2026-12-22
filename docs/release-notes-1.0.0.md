# Outpost Kestrel 1.0.0

*A stranded space crew with secrets, written live by an AI that runs on your own PC.*

Five people are stuck on a failing outpost, the supply ship is late, and every one of them is hiding something. You're the voice on their intercom. An AI on your PC writes every scene as it happens, so no two games are the same.

## Download

- **`Outpost.Kestrel.Setup.1.0.0.exe`** (about 190 MB): the game, its natural voices and the built-in AI's engine. Installs just for you, no admin rights needed.
- The AI model (Qwen3.5-4B, 2.7 GB) downloads from inside the game the first time you click **"No AI yet · click to get the built-in AI"**. You can play with stand-in lines while it downloads.
- Optional: the fast Piper voices (634 MB) download from **Voices → Choose each person's voice**.

**Windows may say "Windows protected your PC"** because the installer isn't code-signed. Click **More info → Run anyway**.

To check your download, run this in PowerShell and compare the result:

```powershell
Get-FileHash ".\Outpost.Kestrel.Setup.1.0.0.exe"
```

SHA-256: `45332dbbf69b7ef67f3b43a348b84e4e6a78bfbacc1dd1144650b01d1cb7af07` (190,417,200 bytes)

## Needs

- Windows 10 or 11, 64-bit
- 8 GB of memory and 4 GB of disk space
- About 4 GB free on the graphics card for the best speed (it also runs on the processor, just slower)
- Already use LM Studio? Pick **AI → LM Studio** and the crew use whatever model you have loaded.

## In this version

- Four scenarios: The late ship (Normal), Thin air (Hard), Quarantine (Hard) and Powder keg (Wild). A game lasts 4 to 6 days on the station, about 30 to 45 minutes.
- Talk to the crew over the intercom, meddle in their lives, follow your secret orders and solve the mysteries before the last clue.
- Endings by rescue, escape pod or silence, with an epilogue card for every crew member.
- **Save the story** (the whole game as text) and **Save image** (a spoiler-free picture of the ending, to share).
- **Past games**: every ending you've reached, with the crew's faces and fates.
- Voiced crew, on your PC: Kokoro natural voices, or Piper fast voices.
- The game opens in its own window and runs entirely on your PC. It only goes online to download the AI model or the fast voices.

## Licence

Free software under the GNU General Public License, version 3 or later. Made by The Level Everything Company. Third-party parts and their licences are listed in [`THIRD-PARTY-NOTICES.md`](https://github.com/LevelEverythingCompany/outpost-kestrel/blob/main/THIRD-PARTY-NOTICES.md).

## Source code

- The game: https://github.com/LevelEverythingCompany/outpost-kestrel
- The GPL-3.0 parts in the installer: [espeak-ng](https://github.com/espeak-ng/espeak-ng) (with [espeakng-loader](https://github.com/thewh1teagle/espeakng-loader) 0.2.4), [Piper](https://github.com/OHF-Voice/piper1-gpl) 1.9.0 and [phonemizer-fork](https://pypi.org/project/phonemizer-fork/3.3.1/) 3.3.1
