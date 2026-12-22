# Outpost Kestrel: developer notes

The player's guide is `README.md`. This file is the full build diary: how to run the game from source, how each part works, and every change in order, newest sections near the end.

Five crew are stranded on a failing space outpost, each hiding a secret. The station runs itself, hour by hour. You are a voice on the intercom that nobody can place. Nudge them, meddle, and try to complete your three secret orders before it all ends.

## Start

- Double-click **Outpost Kestrel** on the Desktop or in the Start menu. The game opens in its own window and stops a few minutes after you close it.
- No shortcut yet? Run **Install Outpost Kestrel.bat** once. Run it again if you move this folder.
- You only need Python. Nothing else gets installed.

## The title screen

Every time the game opens you get an incoming transmission. Click it (or press any key) for the intro: "Welcome, fellow traveler, to The Level Everything Company's Out of This World Adventure." It ends on the main menu: Continue, New game, How to play, Voices & sound, Exit.

- Skip the intro with **Skip**, Space, Enter or Esc. **☰ Menu** in the game's header brings the menu back; Esc returns to the game.
- The intro and menu music are permanent files: `audio/intro.wav` and `audio/menu.wav`, plus `audio/intro.json` (when each line is said, so the words on screen match the voice). They were composed by `make_intro.py`: the narration is Kokoro's bm_george voice, read at a natural pace and studio-cleaned, and the music and effects are synthesized in the script. The menu theme is a 64-second loop: a build (strings, choir, a driving ostinato, distant drums), then the full theme with war drums and a brass melody.
  - Other narrators are in `voice samples/intro takes` to compare. To use one: `python make_intro.py am_fenrir` (a blend works too: `python make_intro.py am_fenrir+am_michael`).

## Play

- The how-to-play guide opens the first time. Press **H** or the **?** button to see it again.
- Pick a scenario under **New game**:
  - The late ship (Normal)
  - Thin air (Hard)
  - Quarantine (Hard)
  - Powder keg (Wild)
- Keys:
  - **Space**: play or pause
  - **N**: next hour
  - **M**: memory
  - **H**: guide
  - **Esc**: close a panel
- Under the intercom are a few things you could say. Click one to fill the box.
- While you're typing, the next hour waits for you.
- At the end, **Save the story** saves the whole game as a text file.
- A game lasts about 4 to 6 in-game days. At **Normal** speed that's roughly 30 to 45 minutes. Set the speed in the header.

## What your moves do

- **The intercom**: ask real questions and you get real answers: the air, the food, who's hurt, who they trust, where they were. What you learned shows under their reply as **PICKED UP**. Check it against what they say: people lie.
  - Someone who has turned on a person whose secret they know may sell that secret to you.
- **Meddle** starts emergencies the crew have to deal with:
  - **Meteor**: someone near the hit is hurt, and air vents every hour until someone seals the breach. Patches can fail.
  - **Blackout**: the station goes dark, someone steals rations in it, and the crew blame someone (not always the right person).
  - **Crate**: everyone fights over the share.
  - **Rumor** about someone: the listener goes and confronts them. **Evidence**: whoever finds it goes after the target.
- The emergency shows on the map (🚨) and becomes the next scene.
- **Grudges**: every accusation, exposed secret, fight, vote and push from you makes someone gun harder for someone else. They go looking for that person, and it climbs: having it out, then a final warning, then a fist fight (both get hurt and the station turns on whoever started it), and once enough people are against someone, they drag them into quarters by force. Grudges cool a little each night unless something feeds them.

## Teaching the crew how to talk

- Every scene the model wrote has **👍 / 👎** under it in the feed (they brighten when you point at the scene).
  - **👍**: the scene becomes an example of how this crew sounds. Later scenes of the same kind are shown it (never to copy, just the feel).
  - **👎** asks why: *Didn't make sense*, *Cringy*, *Off topic* or *Out of character*. Those lines, and anything close to them, are never said again. A line marked *Out of character* is shown to the model as how that person must not sound.
  - Click a lit button again to take the rating back.
- Ratings are kept in `ratings.json` next to the save, across every game.
- **Two drafts**: the model writes a scene, the game checks it (does each line answer the last, made-up people, clock times, the same old threats, too short), and if anything reads wrong it writes a second draft and keeps the better one. A clean first draft is used as is.
- After a fight, the commander comes down on whoever started it, the hurt person's closest friend goes to them, and the medic patches them up. The fight is news, so the next scenes talk about it.
- Built in: three example scenes of every kind (written with people who aren't in the story), a filter for made-up people (a captain, a dead crewmate called Jinx), and a second try when a scene comes back too short.
- **The weirdness checker**: `python calibrate.py` (LM Studio running) writes 39 scenes, scores each for problems (doesn't answer, off topic, repeats, made-up people, wrong titles, poetic, too short) and writes `calibration report.md`, with a table of every run so changes can be compared.

## AI voices (optional)

- **AI voices off** (the switch in the header): the crew use written lines.
  - The whole game still works, including confessions and every order.
  - Nothing heavy runs, so it's fine while you game.
- **AI voices on**: the crew's lines are written by an AI running on this PC (qwen3.5-4b), and they answer the intercom in their own words. Pick which AI in the header under **AI**:
  - **Auto** (the default): LM Studio if it's already open with a model loaded, otherwise the game's own **built-in AI**. The model is never loaded twice.
  - **Built-in**: the game runs its own copy of llama.cpp (in `ai/llama`). No LM Studio needed. It starts when AI voices go on (about 10 seconds the first time), and stops when they go off or the game closes, even if the game crashes. It uses the graphics card (any NVIDIA, AMD or Intel card, through Vulkan), and only the game can talk to it.
  - **LM Studio**: only LM Studio. Open it and load the model yourself: the game never starts LM Studio. Keep its "max concurrent predictions" at 1.
- **Speech**: the crew read their lines out loud. Turn on **Speech** in the header, and pick the voices in **Cast**.
  - **Natural voices** (Kokoro, the default): much closer to real people, made on this PC.
    - A sentence takes about as long to make as to say, so lines are split into sentences and made while the hour before is still playing. The first line after starting can take 2 to 4 seconds.
    - The cast: Vex is Heart, Juno is Kore, Pim is Puck, Okafor is George, Rook is Michael, Sable is Emma, the station is Isabella. Other voices to choose from are in Cast; samples of the candidates are in `voice samples/kokoro candidates`.
  - **Fast voices** (Piper): instant, more synthetic. each person has their own voice, made by Piper on this PC. Nothing is sent anywhere.
    - Each voice loads once when the game starts (about half a second each). After that a line takes about 0.15 seconds to make.
    - Lines are voiced while the next hour is being written, so they play as soon as the hour shows.
    - The station computer ("Kestrel") calls out alarms: blackouts, hull hits, low air.
    - The cast: Vex is Linda (the LJ Speech voice), Juno is Kristin, Pim is Joe, Okafor is John, Rook is Bryce, Sable is Jenny (Dioco), the station is Cori, and Norman narrates. Kathleen and Mike are spares. Change any of them in **Cast**. Every one is cleared for an open-source release (see `LICENCE CHECK.md`).
  - **Browser voices**: the Windows/Edge voices, picked in **Cast**. The natural-sounding Edge voices are sent to Microsoft to be spoken. Tick "Only voices on this PC" to keep it local.
  - **Helmet radio sound** (in Cast, on by default): runs the voices through a radio filter, which makes them sound less synthetic. Turn it off for the plain voice.
  - `voice samples` has each crew voice before and after the latest tuning, to compare.
- **Sound** (header switch): the hum of the station (it sags as power drops), footsteps, doors, sparks, venting air, a heartbeat when someone is close to death, and static while someone answers the intercom.

## Files

- `audio/`: the intro and the menu music.
- `voices/`: the voice engines (about 850 MB).
  - `voices/kokoro` and `voices/kokoro_lib`: Kokoro (kokoro-onnx 0.4.7, its int8 model and voice pack from the kokoro-onnx project on GitHub).
  - `voices/lib` is Piper 1.9 and its parts, kept inside the game folder rather than in your Python.
  - `voices/models` holds the voice files from the Piper voice library (rhasspy/piper-voices on Hugging Face), medium quality.
  - Delete the `voices` folder and the game uses browser voices instead. Delete only `voices/kokoro` and it uses Piper.

- `save.json`: the game in progress. Starting a new game moves the old one to `save.previous.json`.
- `save.career.json`: your record and achievements across games.
- `outpost.log`: what the game printed, if something goes wrong.

To start completely fresh, close the game and delete those three files.

## If something goes wrong

- **"The game couldn't start"**: Python failed. Details are in `outpost.log`.
  - If another program is using the game's port (8765), the game moves to the next free one (8766, and so on) by itself.
  - On a new port, the game window forgets its own settings, such as the voice picks and "guide seen". Your saves are kept.
- **"Not connected" in the header**: the game stopped. Close the window and open it again.
- **"No AI found · stand-in lines"**: AI voices are on, but neither the built-in AI nor LM Studio can run. Point at the pill to see why. The built-in AI needs `ai/llama` and a model file (in `ai/models`, or LM Studio's qwen3.5-4b download).
- **"Built-in AI failed"**: the last lines of `engine.log` say why. Usually the graphics card is short of memory: close other games, or set `OUTPOST_GPU_LAYERS=0` to run it on the processor (slower).
- **"LM Studio not running · stand-in lines"**: AI is set to LM Studio, but it's closed. Open it, pick Auto, or turn AI voices off.
- **A broken save** is set aside as `save.broken.json`, and a new game starts.

## For developers

- `python -B test_outpost.py` runs every check with a fake model. It never contacts LM Studio.
- `python outpost.py --run 8` prints 8 hours to the terminal.
- Files:
  - `sim.py`: the rules
  - `outpost.py`: the local server, which only listens on this PC
  - `index.html`: the page
  - `tts.py`: Kokoro and Piper voices (made on this PC, kept in memory)
  - `engine.py`: the built-in AI (llama.cpp in `ai/llama`, models in `ai/models`)
  - `make_intro.py`: composes `audio/intro.wav` and `audio/menu.wav`
  - `calibrate.py`: the weirdness checker (see Teaching the crew how to talk)


## Story threads

Every game runs three story threads alongside the survival, so the crew have more to talk about than the air and who's against whom. They show in the feed as purple **STORY** entries (there's a Story filter too).

- **A mystery** (one of): *the night walker*, where someone is sneaking into the frozen dead section at night and the clues point to one of the crew; or *the dead crewman*, where the cargo tech who died before the game began left a sealed letter "to whoever's left".
- **Something strange** (one of): *the signal*, a repeating pattern on the distress band from an outpost that went dark three years ago, ending in a hull walk over to the drifting wreck; or *the bloom*, a pale growth on the greenhouse glass that makes oxygen and gives the crew the same dream, until the commander decides whether to burn it.
- **A message from home**: once the radio is a third fixed, personal mail gets through for one of the crew.

Each turn of a thread lands every half day or so, starts a scene about it, stays on everyone's mind for a day (scenes bring it up, and you can ask about it on the intercom: "anything new?"), and some change the station: air and food from the wreck, a grudge if the commander burns Pim's growth. Everyone also has a life before Kestrel now. Quiet scenes between two people often turn to it, and they'll tell you if you ask on the intercom.

The threads are written in `story.py`, so adding a new one is just writing it there.


### Your calls, and how the threads end

- **Your call:** when a thread reaches a big decision, a gold **YOUR CALL** card appears in the feed with buttons. Some examples: who goes over to Halcyon, burn or keep the growth, Pim's reply home or a stronger distress call, what happens to whoever shorted the scrubbers. A choice costs 1 signal. You have 3 hours; after that the commander decides.
- **Every thread has an ending now:**
  - The scrubber mystery names who did it and why.
  - Halcyon's last log turns the warning into suspicion of a polite stranger.
  - The bloom ends one way or the other.
  - Someone keeps the night walker company.
  - The message home gets an answer.
  - The ending screen says how each thread turned out.

### Orders you can actually work on

- Each order says how to do it and how far along you are (for example "Closest: Juno, Pim +2, Juno +1; both need +6", or "2 of 5 would vote Rook tonight").
- Two gentler actions under Meddle, with a **with** picker:
  - **🤝 Shift** puts two people in the same room for a while, and they look for each other.
  - **💬 Kind word** tells the target that the second person spoke up for them.
  - Each costs 1 signal.

### Smaller things

- Each person has a way of talking that shows in their lines: Vex never uses contractions, Juno calls the machines "she", Pim rambles about the plants, Okafor points out physical tells, Rook makes everything a trade, Sable answers questions with questions.
- Lines that get the facts wrong are dropped: someone alive called dead, or someone locked in quarters said to be somewhere else.
- If the game's files change while it's running, a yellow notice says to restart.


## Tuning how the crew talk

The crew run on a small model, and it takes every description literally and leans on whatever it was told. Three things you can use while you play:

1. **banned words.txt** (in the game folder). Any line the crew write that contains a word or phrase on this list is thrown out. It starts with the paperwork words the model keeps reaching for (warrant, logbook, mission log, ledger, access code...). Add whatever bugs you, one per line. It applies from the next scene, with no restart.
2. **👍 / 👎 on scenes.** A 👍 scene becomes an example the crew copy the feel of. 👎 with "Out of character" tells that person's next scenes what to avoid.
3. **Worn-out words are found for you.** Any word in 3 of the last 10 scenes, or 2 of someone's last 6 lines, goes on a "say it another way" list the model sees, and a draft that leans on those words loses out to the second draft.

Also: nobody gets more than their share of scenes. Someone who has been in most of the recent scenes steps back, unless someone is deliberately coming to find them.


### More threads, a narrator, and tips

- **Two new threads:**
  - *The knocking:* something taps on the outer hull at night and moves closer. You decide whether to open the hatch or weld it shut.
  - *The container:* a sealed crate addressed to "M. Arden", a name nobody aboard has. You decide whether to open it in front of everyone, give it back, or put it out the airlock.
- **Variety:** every game now picks one of three mysteries and one of three strange things, plus the message from home, and a new game avoids the last game's threads.
- **Narrator:** with Speech on, the title screen's narrator (bm_george) reads out each turn of the story and each YOUR CALL question, before the crew talk about it. Okafor now uses bm_lewis so the two don't sound alike. Both can be changed under Cast.
- **First-game tips:** short cards at the bottom left explain things the first time they matter: orders, rating scenes, signal, the intercom, the story, your calls. "No more tips" turns them off. The How to Play guide (H) covers the story and the new actions.


### Look and layout (December 9, 2026)

- **Layout:** the page is two columns that don't stretch to match each other, so there's no empty gap under the map. The crew cards now sit in a grid under the station log, which makes the page about half as long. On a narrow window the order is map, controls, log, relationships, crew.
- **Day strip:** under the clock, a bar shows the day: night is shaded, 19:00 is marked "vote", and a marker moves with the hour.
- **Your call, pinned:** an open YOUR CALL question also shows in gold under the map, with the hours left (it blinks in the last hour), so it can't get lost in the log.
- **Map art:**
  - Outside: a planet in the corner, slow nebula glow, a shooting star now and then, and running lights on the hull (red, green and a white strobe).
  - Inside: a galley table and counter, bunks with pillows and reading lamps, a med bay bed and monitor, a greenhouse planter, a bridge console, reactor rings and power lines, and an airlock door with hazard stripes.

- **Faces show moods:** portraits on the map and the crew cards change with each person's mood.
  - cheerful: a smile
  - bitter: a crooked mouth
  - furious: angled brows and red cheeks
  - grieving: sad brows and a falling tear
  - scared: wide eyes, an open mouth and a bead of sweat
  - quiet: lowered eyes
- **Faces in the log:** each spoken line in the station log has a small portrait of the speaker.
- **Things arrive from outside:**
  - A meteor streaks in and hits the hull before the shake and sparks.
  - A supply crate tumbles in over the top of the station to the airlock.
  - A docking pod flies down the hull with its thruster lit.


### Time of day, sounds, a birthday, and the archive (December 10, 2026)

- **The crew know the station's time:**
  - Each scene says the part of day "by the station clock", and what that feels like: groggy early morning, the busy work shift, a tired afternoon, winding down in the evening, low voices late at night.
  - The intercom gets the same, never a clock time.
  - Lines that get the time wrong are dropped, such as "good morning" at midnight or "can't sleep" at noon. Stand-in lines are checked too.
- **Lighting by the hour:**
  - Dawn (6:00–9:00) is rosy and evening (17:00–21:00) is amber. Night (21:00–6:00) is blue, and only rooms with someone in them stay lit, in warm light.
  - The windows along the hull light up in the evening.
  - The day strip under the clock shows the same colours.
- **New sounds:**
  - a meteor whistles in, then hits
  - crates and pods clank onto the airlock, then the airlock hisses
  - a thruster rumble as the pod comes in
  - three-and-three knocks for the knocking thread
  - a sting for YOUR CALL and a low swell for story news
  - a bell when the day shift starts at 08:00, and a falling tone for lights out at 21:00
- **New thread, A birthday on Kestrel:** someone's birthday turns up in the medical files, and the crew secretly save sugar and find a candle. Then it's your call: a real party (costs food, everyone cheers up) or just a card everyone signs. Each game now has one of two personal threads (the message from home or the birthday), and a new game avoids the last one.
- **Past games:** a new main-menu item (also linked from New game). Every finished game is kept, newest first:
  - who made it, shown with their faces: rescued, escaped, left behind, dead
  - the ending, and how each story thread turned out
  - the calls you made, and your orders
  - Games finished before this update show their basic record only.


### Game design round (December 10, 2026)

- **Solve it:** the night walker, the dead crewman, the container and the cut radio each ask you who did it once the first clue is out (a purple SOLVE IT card under the map, with faces).
  - One free guess per mystery.
  - Right: +2 signal, +1 more if you called it before the last clue.
  - Guesses are kept in Past games, and three right guesses earn the Detective achievement.
- **Suspicion:** a bar under Signal.
  - Every move adds some (a whisper 8, evidence 12, a broadcast 30, an intercom call 3). It cools 1 an hour, or 2 an hour after four quiet hours.
  - At 70 someone, usually Juno, starts tracing the voice. Go quiet and it cools 4 an hour; under 55 they lose the trail.
  - Keep meddling for 7 hours and they find the line: no talking, whispers, kind words or broadcasts for a day.
  - In testing, spreading moves out never triggered a hunt, while bursts usually did.
- **Because of you:** log entries that came from your moves say so ("↳ because of your whisper to Juno"). The ending and Past games list your fingerprints.
- **Mid-game twists:** one each game around day 3, and a new game avoids the last one.
  - The cut radio: sabotage, with its own SOLVE IT.
  - A radiation storm.
  - A freighter asking for power: a YOUR CALL.
- **Story orders:** one of your three orders is always about this game's threads (open the container, open the hatch, burn the bloom, send the reply home, throw the party, lock up the scrubber killer, save the freighter, solve a mystery).
- **Unlocks:** finished games unlock the Calming broadcast (finish a game with a rescue), the Fake distress call (finish three games) and the Deep winter scenario (reach "A voice they listen to"). Locked ones show how to get them. New game lists them all.


### Opening, bigger events and adventures (December 10, 2026)

- **The opening:** the first Play of a new game runs a short opening while LM Studio loads the model.
  - A starfield jump, the title, then the situation read by the narrator.
  - The crew appear one by one, then "And you: a voice on the intercom".
  - Meanwhile the first hour is being written, which is what wakes the model. The bar says "Waking the crew…" until it's ready, then the game starts by itself. Skip (or Esc) starts at once.
- **The stranger is an event now:** a pod on approach begging to dock, with the crew at the airlock arguing whether to open it.
  - Then Sable climbs out and everyone crowds into the galley to meet them, in scenes where Sable is one of the speakers.
  - Then "Settling in", and two crew argue about trusting Sable.
- **A hull breach lasts:** first a patch from inside (air keeps venting every hour until then), then someone has to go out on the hull and weld it.
  - That takes at least two tries, and the patch can blow.
  - The welder and whoever held their line talk about it afterwards.
  - Every stage gets a station announcement and a sound.
- **Adventures:** eight set pieces, about two a game, started on quiet afternoons:
  - the jammed dish (a spacewalk and a snapped tether, YOUR CALL)
  - the ration-paste cook-off (you cast the deciding vote)
  - the commander's surprise drill that locks someone in the airlock (YOUR CALL)
  - the cat in the vents (keep her?)
  - Rook's betting pool and its ugly line
  - the overheating reactor (you pick who goes into the hot room)
  - the gravity failing
  - a party where someone says too much
- **Staying on the plot:** almost half of ordinary scenes are now about the newest thing on everyone's mind (a story turn, an adventure, the aftermath of an emergency), each one carrying at most three scenes.
  - Pairs with a live grudge still get their feud.
- **Tone:** the writer brief used to say "nobody teases, nobody quips, no jokes". It now asks for an adventure that is life-and-death and also funny, with gallows humour from character.
  - It also tells the model never to drift into squabbling about logs, reports, records or protocol.


### Game design, round 2 (December 10, 2026)

- **Who you are:** New game has a "Who are you?" row, or Surprise me. The orders panel shows a YOU ARE box, and your own order is marked in purple. The ending says who the voice was, and whether they found out; Past games keeps it.
  - Mattis, the cargo tech they left for dead: get someone locked up by a vote.
  - The owners' assessor: finish with four alive and nobody locked up.
  - A crew member's sibling on a relay ship: get them off alive.
  - A bored relay operator: a fight, a new couple and a secret out, in one game.
- **Getting caught:** the first time they trace you, the crew gather on the bridge with the wires in hand and talk to you in a group scene. Your answer is a YOUR CALL:
  - **The truth** depends on who you are. Mattis frightens everyone; the assessor makes them behave and cools every feud; the sibling breaks their sibling's heart; the relay operator gets cut off for half a day.
  - **A lie** works half the time.
  - **Silence** gets the wires pulled for a day.
  - Later traces just cut the line.
- **Group scenes:** three or four voices in one conversation, each with stand-in lines for when the model is off. They play when:
  - the stranger is welcomed
  - you're caught on the bridge
  - the party and the cook-off judging happen
  - a vote locks someone up
  - there's a memorial
  - it's the last night
- **The finale:** fixing the radio no longer ends the game on the spot.
  - A hauler answers, with one seat too few.
  - The last night is a group scene, and you pick who stays behind.
  - At first light it leaves. If the one left behind holds the pod key, they don't stay.
- **The runner:** when the key holder makes for the pod, you see it first: wake the station (they're locked up and lose the key) or let them go.
- **Death:**
  - A memorial in the galley a few hours later.
  - The person closest to them grieves for a day and a half (their face stays grieving).
  - If it was a fight, they go after the killer.
  - The empty seat comes up in scenes.
- **Your contact:**
  - Talk to the same person three times and they whisper back that they know you're there.
  - Take them on, and once a day they'll cover for you (suspicion -30), dig up a secret, or plant proof on someone, with no signal and no suspicion.
  - Ignore them and suspicion jumps 20.
  - Aim whispers or evidence at them and they betray you and start tracing you.
- **Fights:** grudges now turn physical one step sooner (heat 7, not 8), since the new scenes take some of the hours.

### Trailer (December 10, 2026)

Main menu → **Trailer**, or open the game with `#trailer` on the address (for example `http://127.0.0.1:8765/#trailer`). It runs about a minute and a half and uses the game's own map, crew faces, alarm sounds and narrator voice, with a synth score that is made on the fly. To record it, press Play the trailer and capture the window with the Windows Game Bar (Win+Alt+R). Esc closes it.

### Playtest without the model (December 10, 2026)

`python playtest.py` plays 100 whole games with the model off, in five player styles (quiet, chatty, schemer, contact, chaos), and checks every hour that nothing breaks: dead people in scenes or story turns, cards offering the dead, the showdown and the last night overlapping, deaths with no memorial, unfilled text, numbers out of range, games that never end. It also reports how often each part of the game turns up. `python playtest.py 300 -v` plays more and lists every problem. The test suite runs ten of these games.

What the first run fixed:
- Story threads now end quietly when someone they're about dies (no more cook-off verdicts for the dead, or a dead runner at the pod).
- Someone who dies is taken off any open YOUR CALL card.
- Deaths close together share one memorial, and two people are enough to hold one.
- The bridge showdown and the last night can't overlap: a trace during the last night just cuts the wires, and a ship waits for the showdown to finish.
- **A ship answers once the radio is 75% repaired, not 100%.** At 100% the finale turned up in 2 games out of 100; now it's about 13 in 100 with no help from you (rescues went from 2% to 10%).
- **The station is a bit less deadly.** Each supply now loses 0–2 an hour (1.33 on average) instead of 0–3 (1.5). With no help from you, the classic scenario went from about two games in three lost to roughly 40% lost, with the rest split between pod and rescue, and about 1.7 deaths a game. Deep winter went from almost always lost (98%) to about 76% lost, with real pod escapes. Thin air is unchanged (about half lost with no player). Memorials don't interrupt the last night; it has its own goodbyes.

### Bug crawl fixes (December 10, 2026)

- When a story thread ends the game (first light after the last night, or the pod runner), the hour stops there, so no stray scene appears under the ending. A fight that kills the last people is told before the ending, not after it.
- Choices only you were asked (the contact's whisper, what you say on the bridge, the runner at the pod) no longer say "the commander decided" when you stay silent. Each has its own line instead.
- The server turns away requests whose name or pick fields aren't plain text (a clean "bad request" instead of a dropped connection), and a reset only moves your save aside once the new game is ready.
- The last person to die is kept in the record of deaths.
- `playtest.py` now also checks for posts after the ending, missing death records and the commander deciding a private choice. The server test sends the malformed requests.

### The ending screen (December 10, 2026)

When a game ends, the page opens a full ending screen instead of the old text box:
- **A header in the ending's colour:** dawn for a rescue, deep blue for the pod, dark red for a lost station. It shows the title, what happened, the scenario, the day and the commander, with a short sound sting if sound is on.
- **The crew:** a face card for each of them (greyed out if they died) with their fate (rescued, escaped, stayed behind, left behind, locked up, dead) and one or two lines on how it ended for them. That covers how and when they died, staying behind at first light, being your contact (and whether they kept your secret), tracing you to the bridge, who they got out with, who they were grieving, who they never forgave. Each card also shows what they were hiding, marked "You knew" if you'd found it out.
- **Who you were**, and whether they ever found out, beside your orders and rank. Then the calls you made, what you set in motion, a strip of numbers (days, deaths, fights, couples, secrets you learned) and any achievements. The hour-by-hour story is folded away at the bottom.

The epilogue lines are written by the game when it ends (`sim.epilogue`), kept with the game in Past games, and included in "Save the story".

### Live model check (December 10, 2026)

Two full games played with qwen3.5-4b in LM Studio, plus direct scene and intercom tests. Fixes from what they showed:
- **Station meetings** read as sentences: "Vex, Juno and Rook voted to lock up Okafor, all knowing what Okafor is hiding. It takes 4 hands out of 6, so nobody was locked up."
- **Group scenes** give everyone in the room a turn: anyone the scene's plan leaves out gets a line, and the game keeps the draft where everyone speaks (one extra try for group scenes).
- **Pair scenes** reject a draft that's one person talking to themself.
- **News scenes** say "Rook and Vex kept coming back to it." followed by the news, without the raw event text or supply numbers.
- **The intercom:** your contact talks to you as a secret ally; nobody reads out a status report; a reply that copies an earlier answer is asked for again.
- **The ending:** the recap no longer says the last night "never finished" when the hauler came. Someone meant to stay behind who took the pod gets their own line on the ending screen.

### Tools (December 10, 2026)

`tools/` keeps the scripts used to make and check the game, which used to live only in a temporary folder:
- `tools/recording/`: how the trailer and title-screen videos and the MP3s in `trailer/` were made. `record_trailer.py` and `record_title.py` use Playwright with Chrome. `defrag_mp4.py` makes the recording seekable. `to_mp3.ps1` converts audio with Windows' own transcoder.
- `tools/live_game.py SEED OUT.txt`: plays a whole game with the real model and logs every scene (LM Studio must be running).
- `tools/crawl.py`: a bug crawl over many model-off games.

### The built-in AI (December 10, 2026)

The first step toward a standalone release: the game no longer needs LM Studio.
- `engine.py` runs llama.cpp's server (build b13146, the Windows Vulkan build, 38.8 MB download, checksum checked against GitHub; unpacked it's 106 MB in `ai/llama`) with the model from `ai/models`, or LM Studio's qwen3.5-4b file if that's where it is.
- It only listens on 127.0.0.1, with a random key made each time it starts, so no web page or other program can use it (tested: a request without the key is refused).
- It runs inside a Windows job tied to the game: force-killing the game kills it too (tested).
- Speed on the GTX 1660: about 10 seconds to load, then 3 to 7 seconds an hour of game, about as fast as LM Studio or faster. Scenes read the same, since it's the same model file.
- `python engine.py` starts it, asks one line and stops it. `OUTPOST_ENGINE=off` turns it off completely (the tests do this). `OUTPOST_GGUF` picks another model file, `OUTPOST_GPU_LAYERS` how much goes on the graphics card.
- Still to do for a release: download the model on first run (with the player's OK), and a licence check of everything shipped.

### Licence check (December 10, 2026)

`LICENCE CHECK.md` goes through every part the game would ship. In short:
- It can be released open source, under **GPL-3.0**, because the speech engines use espeak-ng, Piper and phonemizer, which are GPL-3.0.
- llama.cpp (MIT), the Qwen3.5-4B model (Apache-2.0) and Kokoro (Apache-2.0) are all fine to ship, with their notices.
- 4 of the 8 Piper voices can't be shipped as they are: alan, lessac and ryan are non-commercial or research-only, and amy's licence is unclear.

### Fast voices recast for release (December 10, 2026)

The four Piper voices that couldn't be shipped (lessac, amy, alan, ryan) were replaced with public-domain and CC0 voices from Piper's voice library: ljspeech for Vex, kristin for Juno, john for Okafor, bryce for Rook, plus kathleen and mike as spares. That was a 380 MB download, approved by the developer, and every file matched Piper's checksums. Each new voice's model card is in `voices/models/cards`. Samples of every candidate are in `voice samples/licence recast`.

**To go back to the old cast:** `voices/backup - original Piper cast` has the four old voice files, `cast.json` (who had which voice, and the settings) and the old `tts.py`. Copy the voice files back into `voices/models` and put the old names back in `CAST` in `tts.py`. These old voices are for this PC only: don't ship them.

### Characters sound more like themselves (December 11, 2026)

- **Each scene step carries its speaker's way of talking.** For example: "Juno: Juno answers (Juno's way: clipped, drops the 'I'…)". This is `TELL` and `step_line` in `sim.py`. A small model keeps a habit line by line much better than from a description at the top of the prompt.
- **Drafts that sound more like their people win.** A draft that comes out clean but mostly out of voice gets one more try.
- **Results.** Measured with `calibrate.py 4`, 52 scenes with the built-in AI:
  - Lines that sound like their speaker went from 39% to 69%.
  - Clean scenes went from 63% to 71%.
  - By person: Vex 88%, Rook 80%, Pim 76%, Okafor 69%, and Juno 38%, who is still the weakest.
- **`calibrate.py` changes.** It now uses the built-in AI when LM Studio is closed, and it scores each person separately.
- **Fix.** When someone dies, nobody's plan still points at them, so you no longer see "going after (dead person)".
- **Backup.** The code and saves from before these changes are in `backups/2026-12-11 before character voice work`.

### Fixes from Antigravity's playtest (December 11, 2026)

- **Boxes close properly.** Esc now closes How to play, New game, Past games, Voices & sound and the ending, on the title screen too. Each box has a × in its corner, and its buttons stay in view at the bottom.
- **Pop-ups don't bury the controls.** At most two notices show at once, they are shorter, and a click dismisses one. Everything they say is in the station log as well.
- **Tips sit under the map.** They no longer float over Med Bay or the crew cards, and never show on the title screen.
- **The map.** The speech bubble follows the person speaking if they move during the hour. Names stay visible on narrow screens, in a smaller size.
- **Wording.** A private choice (like "Someone knows") says "then the moment passes", not "then Vex decides". Radio 50% and 75% have their own lines. Past games say "The rest never played out" for a story cut short.
- **Commander.** When the commander dies, command passes to whoever the others trust most, with a log entry.
- **Stand-in lines (AI off).** Story scenes use lines in each person's own voice (`STAND_IN_VOICED` in story.py), so five people no longer say "It changes everything". Four more grudge lines.
- **Power.** Your Supply crate now also brings power +15 (the station's own crates don't). Twice a game, when power drops to 6% or less, someone strips cells out of something else for a little power ("Emergency cells").
  - In 300 games with nobody playing: power deaths went from 585 to 338, and games where 3 or more froze in the same hour from 52 to 32.
- **Backup.** The code and saves from before these changes are in `backups/2026-12-11 before Antigravity fixes`.

### First launch and spoilers (December 11, 2026, the developer's choices)

- **The first Begin goes through "Choose your outpost".** On a first launch (no finished games, and a game that hasn't started), Begin opens the New game box, with Who are you?, before you're on the station. This happens once: `kestrel-chose-outpost` in the browser's storage remembers it. See `firstGame()` in index.html.
- **The guide no longer opens by itself.** It's still under How to play on the menu, the ? button, and H. The first tip says so.
- **No spoilers.** Sable isn't listed in Voices & sound until her pod docks. A crew card's secret shows only once you know it, once you've broadcast it, or when the game is over. The trailer still shows her face, as before.
- **Backup.** The code and saves from before these changes are in `backups/2026-12-11 before onboarding and spoilers`.

### Evening votes that go somewhere (December 11, 2026: "vary the votes")

- **A second show of hands.** When no one has a majority, anyone who is cool on the leading name can join in. The more nights in a row have come to nothing, the less it takes. Nobody votes against their partner. A tie goes against whoever the room likes least. The log says who changed their mind.
- **Different words each night.** The reasons ("out of bad blood", "knowing what Vex is hiding") and the "nobody was locked up" endings rotate through several phrasings. The first vote of a game reads exactly as before, and a failed vote still starts with "The evening vote came to nothing." See `HATE_WORDS`, `KNOW_WORDS`, `NO_VOTE_TAILS` and `SWING_WORDS` in sim.py.
- **Results, 300 games with nobody playing:**
  - Failed votes went from 785 to 571, and lockups from 198 to 425. Mutinies went from 19 to 37.
  - Games with 4 or more failed votes in a row went from 78 to 28.
  - The most-repeated meeting text went from 90 times to 53.
  - Endings stayed about the same: lost 111, pod 91 to 95, rescue 94 to 98.
- **Backup.** The code and saves from before these changes are in `backups/2026-12-11 before vote changes`.

### The last of Antigravity's playtest notes (December 11, 2026)

- **Title screen.** A dark halo sits behind the title, so warp streaks pass behind the words instead of through them. "— OUTPOST KESTREL —" is a little brighter. The size is unchanged, as the developer asked. "↑ ↓ to choose · Enter to select", the music button and Skip sit on dark pills, so the planet's glow can't wash them out. Below 860px tall (1280×800 and 1366×768 included), the menu uses its compact size, so it no longer covers "— OUTPOST KESTREL —".
- **Seeing more at once (wider than 1000px).** The right-hand column (orders, life support, intercom, meddle, who likes whom) scrolls by itself and stays beside the map. You can type on the intercom while you watch the map. The map's height is capped to the window, so it fits under the header. On 1280×800 the station log still starts at the bottom edge: scroll the page to read it.
- **After everyone dies.** The Meddle and Intercom lists say "nobody left" instead of going blank, and Who likes whom says "Nobody is left".
- **Intercom with the AI off.**
  - A question they have nothing on gets an honest "I don't know" in their own voice, plus any news they've heard, instead of an unrelated fact.
  - Mention someone, and they tell you what they think of that person: warm, plain or cold, depending on how they feel. See `NO_IDEA`, `ABOUT` and `about()` in sim.py. `what_they_know()` now also says whether its best fact matched the question.
- **Not changed.** Okafor's token past the Galley wall in one of Antigravity's screenshots: it was most likely caught mid-walk, and it couldn't be reproduced.
- **Backup.** The code and saves from before these changes are in `backups/2026-12-11 before last Antigravity items`.

## Licence

Outpost Kestrel, copyright (C) 2026 The Level Everything Company, is free software under the **GNU GPL, version 3 or later** (decided December 11, 2026). The full text is in `LICENSE`.
- Anyone may play, share and change the game. Anyone who shares a changed version must share its code under the same licence.
- Each of the game's own files starts with a short licence line.
- `THIRD-PARTY-NOTICES.md` lists everything else the game ships with, and the `licenses/` folder holds their licence texts.
- `LICENCE CHECK.md` explains how each part was checked.

### The AI downloads itself on first run (December 11, 2026)

- **The download.** On a PC without the model, the status pill says **"No AI yet · click to get the built-in AI"**. A click asks first, naming the model, its size (2.7 GB) and its source (Hugging Face). It then downloads Qwen3.5-4B Q4_K_M into `ai/models`, with progress in the pill.
- **Pause and resume.** Click the pill again to pause. A stopped or broken download carries on where it left off.
- **Checks.** Every byte is checked against Hugging Face's published sha256, and a damaged file is thrown away. It checks for enough disk space before it starts.
- **Where it lives.** The code is in `download.py`, which also runs on its own with `python download.py`. The server action is `{"action":"model","op":"start"|"cancel"}`.
- **Testing on this PC.** These settings let a test run the first-run download here: `OUTPOST_NO_LMSTUDIO_MODEL=1` hides LM Studio's copy, `OUTPOST_AI_MODELS` sets a separate models folder, and `OUTPOST_MODEL_URL` / `_SIZE` / `_SHA256` / `_NAME` point at a test file.
- **Checked.** In a scratch game on port 8792, with a slow fake 40 MB file, I tested the click-to-confirm, progress, pause, resume and checksum.

### Windows installer (December 11, 2026)

`python tools/build_release.py <python-3.14.x-embed-amd64.zip> "<path to ISCC.exe>"` builds:
- `release/Outpost Kestrel`: a folder that runs without Python installed (about 480 MB; the Piper voices download separately).
- `release/Outpost Kestrel Setup 1.0.0.exe`: a one-click installer (about 190 MB).

What the installer does:
- It installs for the current user only, with no admin prompt, into `%LocalAppData%\Programs\Outpost Kestrel`. That way the game can write its saves and download its AI there.
- It adds a Start-menu shortcut, with a Desktop shortcut as an option. It shows the GPL licence and offers to play when it's done.
- Uninstalling removes the game and the downloaded AI model. Saves are left in place.

What it leaves out: saves, ratings, career, logs, backups, the old Piper voices, voice samples, tests and dev tools, and the AI model (which downloads on first run).

How it was built:
- Python 3.14.11 embeddable from python.org. Its files carry valid Python Software Foundation signatures.
- Inno Setup 7.1.1, installed for this user with the developer's OK. Its installer carries a valid Pyrsys B.V. signature.
- The installer script is `tools/installer.iss`.

How it was checked: a silent install into a scratch folder, then:
- The bundled Python loaded the game.
- Kokoro and Piper both spoke.
- `Outpost Kestrel.pyw --check` started and stopped the game.
- A silent uninstall removed everything, including the uninstall entry.

Not done yet: the installer isn't code-signed, so Windows SmartScreen will warn "unknown publisher".

## Building from source

The repository holds the game's own code, page, sounds and licences. The big parts come from their own sources, with the versions this game was built and tested with:

| Folder | What | Where from |
|---|---|---|
| `ai/llama/` | llama.cpp build b13146, Windows Vulkan x64 | github.com/ggml-org/llama.cpp, releases, `llama-b13146-bin-win-vulkan-x64.zip` |
| `ai/models/` | Qwen3.5-4B Q4_K_M | Downloaded by the game on first run (`download.py`) |
| `voices/lib/` | piper-tts 1.9.0 and its libraries, for Python 3.14 | `pip install --target voices/lib piper-tts==1.9.0` |
| `voices/kokoro_lib/` | kokoro-onnx 0.4.7 and its libraries, for Python 3.14 | `pip install --target voices/kokoro_lib kokoro-onnx==0.4.7` |
| `voices/kokoro/` | `kokoro-v1.0.int8.onnx`, `voices-v1.0.bin` | github.com/thewh1teagle/kokoro-onnx, releases, model-files-v1.0 |
| `voices/models/` | Piper voices: ljspeech, kristin, joe, john, bryce, jenny_dioco, cori, norman, kathleen and mike (all `-medium`) | huggingface.co/rhasspy/piper-voices. Their model cards are in `voices/models/cards`. |

Then run the game with `python outpost.py`, or build the installer with `tools/build_release.py`.

### Better memory and more connections (December 11, 2026, from a day-4 playtest on qwen3.5-9b)

The playtest notes: "talked a lot about hands shaking", and wanted "more connections, maybe better memory so they are not always stuck on one topic".

- **Tics rest crew-wide.** `TICS` in sim.py covers shaking hands, a pulse or heartbeat, and "if I die, tell my sister". Once anyone says one, the next 4 scenes are told to leave it alone, and drafts that use it lose. Okafor now notices where people have been and what they avoid, not their hands. (Earlier today's in-voice change had been rewarding him for hands; that's undone.)
- **Life memories.** When someone says something about their own life ("my sister", "back home", "I used to"), it's kept (`note_life`). Their later scenes include it, so it can come back: Rook's sister stays Rook's sister.
- **Callbacks.** When two people have history, the scene asks the speaker, half the time, to bring something back from before ("You said...").
- **Ties.** Every scene now says who each speaker is bound to: partner, closest friend, the person they can't stand, and who they miss (`ties`). The crew can bring up people who aren't in the room.
- **Less dying, more living in quiet scenes.** Bond scenes now pick from:
  - life before Kestrel
  - what they'll do first if they get out
  - something small that's still good
  - the dumbest thing they've done out here
  - a person they both have feelings about
  - how it's going with their partner

  The "get a message home if I die" plan is gone.
- **The story takes fewer hours.** Ordinary scenes turn to the latest story news 30% of the time (was 45%), and each piece of news carries at most 2 such scenes (was 3).
- **Ending fixes.**
  - "Never stopped setting out X's cup" now appears only for someone who lived at least 12 hours after X died.
  - Couples are remembered after a death (`past_couples`), so the ending says "In love with Pim" instead of "Would have followed Pim anywhere".

### Antigravity's Dec 13 findings, high and medium (December 14, 2026)

From a playtest on December 13 (one 9B game to Day 3, plus the installer).

- **Proxies:** the launcher's "is the game up?" check, the built-in engine's health check and the LM Studio model list now skip `HTTP_PROXY` for 127.0.0.1. A proxy answered with 400, so the launcher killed a healthy game on PCs with a VPN or work proxy.
- **Intercom roll calls:** `roll_call` also catches "I am in the Galley, Juno and Rook with me. Pim is in Hydroponics." The prompt names Kestrel's only rooms, and `fix_rooms` turns made-up ones (Hydroponics, Engineering, sickbay, mess hall) into real ones.
- **Tics on the intercom:** `tics_lately` now counts the crew's intercom answers (not the player's words), and a resting tic is left out of intercom answers.
- **Save the story:** lines that fall off the live 200-entry log go to `early_feed`, served once by `/early-story`, so a long game's saved story starts at Day 1.
- **Birthday:** the thread's scenes say whose birthday it is, and "Happy early" said to the listener, when the birthday person isn't there, is dropped.
- **Vex:** written stand-in lines for her spell contractions out ("will not").
- **Voices box:** the Done bar is solid with a line on top, so the Narrator row no longer shows half-faded behind it.
- Checked: `check_findings_dec13` (with a fake proxy), all checks pass, `playtest.py 100` reports "Problems: none". The Voices box was checked at 1280×800 on a scratch copy.
- Not done (low): Okafor's pronunciation, Bolt called "he", Rook repeating his father line, Edge before Chrome.

### Antigravity's low findings (December 16, 2026)

- **Okafor's name:** espeak (behind both Kokoro and Piper) said AH-ka-fer. `tts.SAY_AS` respells it "Oh-kahfor" for the voices only (oh-KAH-fer in both US and UK rules, checked with the phonemizer). The browser voices do the same. The text on screen never changes.
- **Bolt is a she:** the cat thread's summaries and topics now say so ("a grey she-cat: she, her"); before, only the first story card did, and the crew drifted to "him".
- **Life details in new words:** `life_of` tells the model to come back to a life detail from a new angle, never in the same phrasing (Rook's "before I sell the story about my father" twice). A repeat filter was tried and rejected: it also dropped good callbacks like "I owe you a story about my father if we live".
- Checked: the test suite (the server's voice check timed out once on a busy PC and passed when rerun on its own), `playtest.py 100`: "Problems: none". Not yet heard by ear, and not yet tried with the 9B model.

### Chrome first (December 16, 2026, the developer's choice)

- The launcher looks for Chrome before Edge, and uses Edge only when there's no Chrome.
- Chrome gets its own window profile (`%LocalAppData%\OutpostKestrel\window-chrome`); Edge keeps `window`. A Chromium browser can't safely open a profile the other one made. The page's own settings (voice picks, "guide seen") start fresh once in the Chrome window.
- Checked: `Outpost Kestrel.pyw --check` reports `window browser: ...\Google\Chrome\Application\chrome.exe` and starts and stops the game.

### Save image and Past games cards (December 17, 2026)

- **Save image** on the ending screen draws the ending as a PNG (`saveImage`): the headline, a card per crew member with face, fate and epilogue lines, and the numbers. Secrets are left off so it can be shared without spoilers.
- **Past games** show the same epilogue cards as the ending screen (`epCard`), for games saved with an epilogue; older games keep the small face row.

### The game's own window (December 17, 2026, for the GitHub release)

- The launcher opens the game in its own window through **pywebview** on **WebView2**, the web engine built into Windows 10 and 11. No browser, tabs or address bar, the game's icon and title, and closing it stops the game.
- Chrome, then Edge, are only a fallback: when pywebview, .NET or the WebView2 Runtime is missing. pywebview would otherwise fall back to Internet Explorer's engine, so the launcher checks `winforms.renderer == "edgechromium"` first.
- The window keeps its settings between runs in `%LocalAppData%\OutpostKestrel\game-window` (pywebview's private mode is off). Downloads ("Save the story", "Save image") open a Save As box in Downloads.
- The release build pip-installs `pywebview==6.2.1` into `lib/`; the launcher adds `lib/` to its path. For development, `pip install pywebview==6.2.1`.
- Licences: pywebview BSD-3-Clause; Microsoft's WebView2 SDK files inside it are BSD-style (`licenses/WebView2-SDK-BSD.txt`). See THIRD-PARTY-NOTICES.md and LICENCE CHECK.md.
- Checked: the installed copy opened a 1440×920 window titled Outpost Kestrel, and closing it stopped the game and left no WebView2 processes; settings kept across two runs; Save image saved a PNG through the Save As box; uninstall left nothing.
