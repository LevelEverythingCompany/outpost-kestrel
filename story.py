# Outpost Kestrel. Copyright (C) 2026 The Level Everything Company.
# SPDX-License-Identifier: GPL-3.0-or-later  (see LICENSE)
"""Story threads: things that happen on Kestrel over the days, so the crew have something to live through
besides counting air. sim.py runs them (story_tick); this file is only what happens.

Each game picks a few threads. A thread is a list of stages. A stage happens at a time ("at": day and hour,
or "after": hours since the last stage, or "when": a condition), posts what happened to the feed, puts it on
everyone's mind (so scenes and the intercom know about it), and usually starts a scene about it.

In the text: {x} is the person this thread is about (chosen when the game starts), {clue} that person's clue,
{home} and {past} their life before Kestrel, {boss} the commander, {walker} whoever went on the hull walk.
In a scene, "a" and "b" say who: a name, "x", "boss", "walker", "any" (someone free), or "close" (whoever
likes {x} most). Plans are (0 = a, 1 = b, what they do), like the plans in sim.py.

A stage with "choice" stops and asks the player first: a card in the feed with buttons. The player has
CHOICE_HOURS to pick (it costs signal); after that the commander decides. Options are (key, label), or "crew"
for anyone free. The pick is in {pick} and drives the stage's effect.
"""

# capitalised words the threads bring in, so the line filter doesn't take them for made-up people
NAMES = {"Halcyon"}

# each person's life before Kestrel: what bond scenes and the "home" thread draw on
PAST = {
    "Vex": {"past": "grew up on an ore barge her father ran strictly by the book, and the book didn't save him",
            "home": "a sister she hasn't spoken to in six years",
             "me": "I grew up on an ore barge. My father ran it by the book, and the book didn't save him. I have a sister I haven't spoken to in six years.", "kin": "sister",
             "details": ["keeps her boots lined up square under her bunk, always", "hums the barge's old shift bell without noticing", "drinks her coffee black and cold, because it was always cold on the barge"]},
    "Juno": {"past": "rebuilt her first engine at nine out of a scrapped water pump",
             "home": "the old welder who taught her everything, dying slowly in a care ward",
             "me": "I rebuilt my first engine at nine, out of a scrapped water pump. The old welder who taught me is dying in a care ward, and I'm out here.", "kin": "old teacher",
             "details": ["names every machine she fixes and won't tell anyone the names", "keeps a wrench from her teacher's shop in her belt, the only tool she won't lend", "can tell a pump is failing from three rooms away"]},
    "Pim": {"past": "signed on as the youngest of the crew to pay off his mother's debts",
            "home": "his mother, who still sends him recipes he has no way to cook",
             "me": "I signed on to pay off my mother's debts. She still sends me recipes. I've got no way to cook any of them.", "kin": "mother",
             "details": ["keeps seeds in his pockets, just in case", "copies his mother's recipes into a notebook he'll never cook from", "can't whistle, and keeps trying"]},
    "Okafor": {"past": "spent years on long-haul freighters patching people up between ports",
               "home": "a son who stopped answering his letters two years ago",
             "me": "Years on long-haul freighters, patching people up between ports. I have a son. He stopped answering my letters two years ago.", "kin": "son",
             "details": ["writes letters to his son every week and never sends them", "plays chess against himself in the med bay at night", "learned to stitch wounds on a freighter in a storm"]},
    "Rook": {"past": "has worked eleven stations in nine years and never stayed anywhere long",
             "home": "nobody, he says, though he keeps an old photograph in his boot",
             "me": "Eleven stations in nine years. I don't stay anywhere long. Nobody waiting for me, if that's what you're asking.", "kin": "photograph",
             "details": ["keeps an old photograph in his boot and never shows anyone", "has a story for every scar and none of them are true", "can't sleep without the hum of an engine"]},
    "Sable": {"past": "won't say where they came from, and their accent doesn't match any station",
              "home": "someone they call only 'the one who waited'",
             "me": "Where I'm from doesn't matter. There was someone who waited for me. That's all you get.", "kin": "past",
             "details": ["thanks everyone by name, every time", "eats very slowly, as if food might stop coming", "hums a tune nobody on the station knows"]},
}

# the night walker's trail: what gives each of them away
CLUES = {
    "Vex": ("a command override logged on the bridge door at night", "a command badge clip, dropped in the frost"),
    "Juno": ("grease on the cold-section hatch handle", "a scorched glove from the reactor bay"),
    "Pim": ("soil from the greenhouse on the cold-section floor", "a seed packet, half empty"),
    "Okafor": ("a smell of antiseptic in the dead corridor", "an empty pill bottle with the label scratched off"),
    "Rook": ("a cargo key logged on the cold-section seal", "a ration bar wrapper from the cargo stock"),
}
WHY_THEY_WALK = {
    "Vex": "goes there to sit with the dead crewman's locker and say the things a commander can't say out loud",
    "Juno": "goes there because the signal is clearest in the cold section, and she listens to it alone",
    "Pim": "goes there to cry where nobody can hear him, and to talk to his mother on a dead handset",
    "Okafor": "goes there to read the dead crewman's medical file, again and again, looking for what he missed",
    "Rook": "goes there to sleep, because he hasn't been able to sleep in a room with a door since he came aboard",
}

ARCS = {
    # ---------------------------------------------------------------- a signal that isn't the rescue
    "signal": {"title": "The signal", "stages": [
        {"at": (1, 17), "title": "A signal", "kind": "story",
         "text": "Juno picked up something on the distress band. Not the rescue ship: a short pattern, repeating "
                 "every ninety seconds, from somewhere out in the dark.",
         "mind": "Juno picked up a repeating signal on the distress band, and it isn't the rescue ship.",
         "scene": {"a": "Juno", "b": "any", "topic": "the repeating signal Juno found on the distress band",
                   "tone": "hushed, uneasy, curious", "want": ("someone to hear it with her", "to know what it is"),
                   "plan": [(0, "tells {b} about the signal: how it sounds, how often it repeats"),
                            (1, "asks what could be sending it out here"),
                            (0, "admits the part that frightens her about it")]}},
        {"after": 16, "title": "The signal has a name", "kind": "story",
         "text": "Under the static there's a station ID: Halcyon, an outpost that went dark three years ago with "
                 "nine people aboard.",
         "mind": "The signal is a station ID from Halcyon, an outpost that went dark three years ago with nine aboard.",
         "scene": {"a": "boss", "b": "Juno", "topic": "the Halcyon signal, and whether to tell the others",
                   "tone": "tense and quiet", "want": ("to keep it quiet until they understand it", "the crew to know"),
                   "plan": [(0, "says the Halcyon signal stays between the two of them for now"),
                            (1, "says the others have a right to know"),
                            (0, "gives the real reason for keeping it quiet")]}},
        {"after": 9, "title": "A voice", "kind": "story",
         "text": "The signal cleaned up overnight. It's a woman's voice, calm, saying the same thing over and over: "
                 "\"Do not let them dock. Whatever they promise, do not let them dock.\"",
         "mind": "The Halcyon signal is a woman's voice repeating: do not let them dock, whatever they promise.",
         "scene": {"a": "any", "b": "any", "topic": "the voice on the Halcyon signal, and who 'them' could be",
                   "tone": "eerie and frightened",
                   "want": ("to work out what the warning means", "to believe it means nothing"),
                   "plan": [(0, "repeats what the voice says, and what it did to them to hear it"),
                            (1, "tries to explain it away"),
                            (0, "asks who 'them' is, and doesn't like the answer they come to")]}},
        {"after": 20, "title": "Halcyon is drifting closer", "kind": "story",
         "text": "Long-range shows a hulk drifting into range: Halcyon itself, dark and cold. In a day it'll be close "
                 "enough to reach on a hull walk. It might still have air tanks and food aboard.",
         "mind": "The Halcyon hulk is drifting close enough to reach on a hull walk, maybe with air and food aboard.",
         "scene": {"a": "Rook", "b": "any", "topic": "going over to the Halcyon hulk for its supplies",
                   "tone": "hungry, scared, arguing it out",
                   "want": ("to go over and strip it", "to stay away from the place that sent the warning"),
                   "plan": [(0, "says there could be air tanks over there and they'd be fools not to look"),
                            (1, "reminds them what the voice said"),
                            (0, "says a warning doesn't fill a lung, and asks who'll go")]}},
        {"after": 18, "title": "The hull walk", "kind": "story", "effect": "hull_walk",
         "choice": {"question": "Halcyon is in reach. Who goes over on the tether?", "options": "crew"},
         "text": "{walker} went over to Halcyon on a tether and came back {walk_result}",
         "mind": "{walker} went over to the Halcyon hulk and came back {walk_result}",
         "scene": {"a": "walker", "b": "any", "topic": "what {walker} saw inside Halcyon",
                   "tone": "shaken, quiet, the others hanging on every word",
                   "want": ("to say it once and never again", "to know everything"),
                   "plan": [(0, "describes one thing they saw inside Halcyon that they can't stop seeing"),
                            (1, "asks about the people, the nine"),
                            (0, "tells them what the last log entry said: they opened the door for a stranger")]}},
        {"after": 14, "title": "Halcyon's last log", "kind": "story", "effect": "assessor",
         "text": "Juno pulled Halcyon's last log off {walker}'s helmet camera. Nine days before it went dark, a "
                 "company assessor came aboard in a pod: polite, grateful, asking questions. The assessor decided "
                 "who was worth evacuating. Then the airlocks sealed. {assessor_note}",
         "mind": "Halcyon's last log: a polite stranger from the company came aboard, decided who was worth "
                 "saving, and then the airlocks sealed. {assessor_note}",
         "scene": {"a": "any", "b": "stranger", "topic": "the stranger in Halcyon's last log, and who 'them' was",
                   "tone": "cold suspicion, nobody saying it outright",
                   "want": ("to know if it's happening again", "to be trusted"),
                   "plan": [(0, "describes the stranger in the Halcyon log, watching {b} while saying it"),
                            (1, "answers carefully, or turns it into a question"),
                            (0, "says what they'll do if it turns out to be true")]}},
    ]},

    # ---------------------------------------------------------------- someone walks the cold section at night
    "night": {"title": "The night walker", "pick": "walker_at_night", "stages": [
        {"at": (1, 20), "title": "Footprints in the frost", "kind": "story",
         "text": "Someone walked the cold section last night: boot prints in the frost on the floor, there and back. "
                 "Nobody will say it was them.",
         "mind": "Someone has been walking the cold section at night; there are boot prints in the frost.",
         "scene": {"a": "any", "b": "any", "not": "x", "topic": "the boot prints in the frost, and whose they are",
                   "tone": "suspicious, lowered voices", "want": ("to know who it was", "not to be the one blamed"),
                   "plan": [(0, "says what they saw in the frost"), (1, "names who they think it was, and why"),
                            (0, "isn't so sure")]}},
        {"after": 14, "title": "Something missing", "kind": "story", "effect": "clue1",
         "guess": {"question": "Who is walking the cold section at night?", "pool": "walkers", "answer": "x"},
         "text": "A thermal blanket and two water pouches are gone from the cargo bay. And there's {clue}.",
         "mind": "A blanket and two water pouches went missing, and there was {clue}.",
         "scene": {"a": "Okafor", "b": "any", "not": "x", "topic": "the missing blanket and water, and {clue}",
                   "tone": "careful, detective-like", "want": ("to put the clues together", "to stay out of it"),
                   "plan": [(0, "lays out what went missing and {clue}"), (1, "says who that points to"),
                            (0, "says they want to be sure before anyone says it out loud")]}},
        {"after": 20, "title": "A nest in the cold", "kind": "story", "effect": "clue2", "last_clue": True,
         "text": "Behind a panel in the dead section: the blanket, the pouches, and {clue2}. Someone has been "
                 "spending their nights in there.",
         "mind": "Someone made a nest in the dead section: the missing blanket and pouches, and {clue2}.",
         "scene": {"a": "any", "b": "x", "topic": "the nest in the dead section, and {clue2}",
                   "tone": "cornering, a confession close", "want": ("the truth", "for nobody to know why"),
                   "plan": [(0, "shows {b} what they found: {clue2}"), (1, "denies it, badly"),
                            (0, "says they're not angry, they just want to know why")]}},
        {"after": 12, "title": "Why they walk at night", "kind": "story", "effect": "confess", "reveal": True,
         "text": "{x} admitted it: {x} is the one in the cold section at night, and {x} {why_walk}.",
         "mind": "{x} admitted to the night walks: {x} {why_walk}.",
         "scene": {"a": "x", "b": "close", "topic": "why {x} goes to the cold section at night",
                   "tone": "raw and quiet: the first honest thing in days",
                   "want": ("to be understood", "to understand"),
                   "plan": [(0, "tells {b} the real reason they go to the cold section at night"),
                            (1, "says something kind, or something true"),
                            (0, "asks them not to tell the others, or says they don't care who knows now")]}},
        {"after": 16, "title": "Company in the cold", "kind": "story", "effect": "company",
         "text": "Last night {x} wasn't alone in the cold section. {close} went too, and sat with them till the "
                 "lights came up. Neither of them will say what they talked about.",
         "mind": "{close} sat up with {x} in the cold section last night. Things are different between them now.",
         "scene": {"a": "close", "b": "x", "topic": "the night they sat up together in the cold section",
                   "tone": "warm and a little shy, the station quiet around them",
                   "want": ("to say it meant something", "the same, without saying too much"),
                   "plan": [(0, "brings up last night in the cold section"),
                            (1, "says what it was like not to be alone there"),
                            (0, "offers to come again")]}},
    ]},

    # ---------------------------------------------------------------- something growing on the greenhouse glass
    "bloom": {"title": "The bloom", "stages": [
        {"at": (1, 13), "title": "Something on the glass", "kind": "story",
         "text": "A pale, branching growth has spread across the inside of the greenhouse glass overnight. Pim swears "
                 "he didn't plant it and has never seen anything like it.",
         "mind": "A pale, branching growth spread over the greenhouse glass overnight, and Pim didn't plant it.",
         "scene": {"a": "Pim", "b": "any", "topic": "the pale growth on the greenhouse glass",
                   "tone": "wary, fascinated", "want": ("someone to believe he didn't plant it", "to know if it's dangerous"),
                   "plan": [(0, "shows {b} the growth and how fast it spread"),
                            (1, "asks if it's safe to even be in here"),
                            (0, "says he doesn't know, and that's what frightens him")]}},
        {"after": 22, "title": "It breathes", "kind": "story", "effect": "bloom_air",
         "text": "Okafor tested the growth: it's putting out oxygen. A lot of it. The reserve is up for the first time "
                 "in a week.",
         "mind": "The growth on the greenhouse glass puts out oxygen, and the reserve went up for the first time in a week.",
         "scene": {"a": "Okafor", "b": "Pim", "topic": "the growth making oxygen, and what it might cost",
                   "tone": "hopeful and uneasy at once", "want": ("caution", "to keep it alive"),
                   "plan": [(0, "says the growth is making oxygen, and that he doesn't trust a gift like that"),
                            (1, "says it might be what keeps them alive"),
                            (0, "says what he'll be watching for")]}},
        {"after": 22, "title": "The same dream", "kind": "story", "effect": "bloom_dreams",
         "text": "Spores in the air filters. Two of the crew woke with headaches, and when they compared notes they'd "
                 "had the same dream: a long white corridor, and someone waiting at the end of it.",
         "mind": "Two of the crew had the same dream after the spores got into the filters: a white corridor, someone waiting.",
         "scene": {"a": "dreamer1", "b": "dreamer2", "topic": "the dream they both had: the white corridor",
                   "tone": "unnerved, half laughing it off and failing",
                   "want": ("to hear it was just a dream", "the same"),
                   "plan": [(0, "describes the dream: the white corridor"), (1, "finishes the description, exactly"),
                            (0, "asks who was waiting at the end in theirs")]}},
        {"after": 18, "title": "Burn it or keep it", "kind": "story", "effect": "bloom_choice",
         "choice": {"question": "The growth: it makes air, and it's in everyone's dreams. Keep it, or burn it?",
                    "options": [["keep", "Keep it, and seal the greenhouse at night"], ["burn", "Burn it"]]},
         "text": "{decider} made the call on the growth: {bloom_result}",
         "mind": "{decider} decided about the growth: {bloom_result}",
         "scene": {"a": "boss", "b": "Pim", "topic": "the decision about the growth",
                   "tone": "hard, final, someone losing", "want": ("Pim to accept it", "a different answer"),
                   "plan": [(0, "tells Pim the decision and why"), (1, "takes it badly, or with relief"),
                            (0, "says what happens if they're wrong")]}},
        {"after": 20, "title": "After the bloom", "kind": "story", "effect": "bloom_end",
         "text": "{bloom_end}", "mind": "{bloom_end}",
         "scene": {"a": "Pim", "b": "any", "topic": "{bloom_topic}", "tone": "quiet, the worst of it over",
                   "want": ("to be understood", "to understand"),
                   "plan": [(0, "tells {b} {bloom_tell}"), (1, "reacts honestly"),
                            (0, "says what he hopes now")]}},
    ]},

    # ---------------------------------------------------------------- a message from home gets through
    "home": {"title": "A message from home", "pick": "receiver", "stages": [
        {"when": "radio30", "title": "A message gets through", "kind": "story",
         "text": "The half-fixed radio caught a data packet: personal mail, three weeks old, for {x}. {x} read it alone "
                 "and hasn't said a word since.",
         "mind": "A personal message from home got through for {x}, and {x} hasn't said a word since reading it.",
         "scene": {"a": "close", "b": "x", "topic": "the message {x} got from home",
                   "tone": "gentle, careful", "want": ("to know if they're all right", "to be left alone"),
                   "plan": [(0, "asks {b} what the message said, gently"), (1, "won't say, then says a little"),
                            (0, "says something about their own home, to make it easier")]}},
        {"after": 6, "title": "What the message said", "kind": "story",
         "text": "{x} told someone at last: the message was about {home}.",
         "mind": "{x}'s message from home was about {home}.",
         "scene": {"a": "x", "b": "close", "topic": "the message about {x}'s own {kin}", "tone": "quiet grief, plain words",
                   "want": ("to say it out loud once", "to be there"),
                   "plan": [(0, "tells {b} what the message said about {a}'s own {kin} (\"my {kin}\")"),
                            (1, "asks what they'd say back, if they could"),
                            (0, "says it")]}},
        {"after": 14, "title": "One message out", "kind": "story", "effect": "reply_choice",
         "choice": {"question": "The radio has power for one transmission. {x}'s reply home, or a stronger distress call?",
                    "options": [["reply", "{x}'s reply home"], ["distress", "A stronger distress call"]]},
         "text": "The radio has power for one transmission before the next repair. {decider} chose: {reply_result}",
         "mind": "The radio could send one message: {reply_result}",
         "scene": {"a": "x", "b": "boss", "topic": "the one transmission: {x}'s reply home, or a stronger distress call",
                   "tone": "pleading against duty", "want": ("to send the reply", "the station first"),
                   "plan": [(0, "asks for the one transmission, for their reply"), (1, "explains the decision"),
                            (0, "accepts it, or doesn't")]}},
        {"after": 20, "title": "An answer", "kind": "story", "effect": "answer",
         "text": "{answer}", "mind": "{answer}",
         "scene": {"a": "x", "b": "close", "topic": "{answer_topic}", "tone": "tender, plain, a small light",
                   "want": ("to share it", "to be glad with them"),
                   "plan": [(0, "tells {b} {answer_tell}"), (1, "asks what it means to them"),
                            (0, "says it plainly")]}},
    ]},

    # ---------------------------------------------------------------- the crewman who died before the game began
    "dead": {"title": "The dead crewman", "stages": [
        {"at": (2, 10), "title": "His locker", "kind": "story",
         "text": "Someone finally opened the locker of the hand who died before all this: Mattis, the cargo tech. "
                 "His things are still there, folded, with a sealed letter on top addressed to 'whoever's left'.",
         "mind": "Mattis, the cargo tech who died before all this, left a sealed letter addressed to 'whoever's left'.",
         "scene": {"a": "any", "b": "any", "topic": "Mattis's sealed letter, and whether to open it",
                   "tone": "solemn, a little afraid of it", "want": ("to open it", "to leave it sealed"),
                   "plan": [(0, "says they want to open the letter"), (1, "says it isn't theirs to open"),
                            (0, "says he addressed it to whoever's left, and that's them now")]}},
        {"after": 20, "title": "The letter", "kind": "story", "effect": "letter",
         "guess": {"question": "Who shorted the scrubbers the night Mattis died?", "pool": "culprits", "answer": "culprit"},
         "text": "They opened Mattis's letter. It says he knew the scrubbers were being shorted on purpose, and he "
                 "was going to report it. Two days later he was dead.",
         "mind": "Mattis's letter says he knew the scrubbers were being shorted on purpose, and two days later he was dead.",
         "scene": {"a": "Okafor", "b": "any", "topic": "Mattis's letter, and how Mattis really died",
                   "tone": "cold, the floor dropping away", "want": ("to know how Mattis really died", "for it not to be true"),
                   "plan": [(0, "says what was on Mattis's body that he wrote off at the time"),
                            (1, "asks if he's saying someone killed him"),
                            (0, "says he's saying he's not sure anymore")]}},
        {"after": 14, "title": "The scrubber log", "kind": "story", "effect": "culprit_clue", "last_clue": True,
         "text": "Okafor dug out the scrubber maintenance log. The night the scrubbers were shorted, someone got in "
                 "using {culprit_clue}.",
         "mind": "The scrubber log shows whoever shorted the scrubbers got in using {culprit_clue}.",
         "scene": {"a": "Okafor", "b": "any", "not": "culprit", "topic": "{culprit_clue} in the scrubber log",
                   "tone": "quiet, the net closing", "want": ("to be sure", "for it not to be who it looks like"),
                   "plan": [(0, "shows {b} the log entry: {culprit_clue}"), (1, "says who that points to"),
                            (0, "says they'll ask them to their face")]}},
        {"after": 10, "title": "Who shorted the scrubbers", "kind": "story", "effect": "verdict", "reveal": True,
         "choice": {"question": "It was {culprit}. What happens to them?",
                    "options": [["lock", "Lock {culprit} in quarters"], ["explain", "Let {culprit} explain to everyone"],
                                ["quiet", "Keep it quiet: only Okafor knows"]]},
         "text": "It was {culprit}: {motive}. Mattis found out, and then the scrubbers failed the night he was "
                 "working in the cold section. {verdict_text}",
         "mind": "{culprit} shorted the scrubbers ({motive}), and Mattis died for it. {verdict_text}",
         "scene": {"a": "Okafor", "b": "culprit", "topic": "what {culprit} did to the scrubbers, and Mattis",
                   "tone": "the hardest conversation on the station: no shouting, just the truth",
                   "want": ("to hear {culprit} say it", "to be believed it wasn't meant to kill anyone"),
                   "plan": [(0, "tells {b} what the log shows"), (1, "admits it, and why"),
                            (0, "asks if they knew Mattis was in there"), (1, "answers")]}},
    ]},
}
NAMES.add("Mattis")
CHOICE_HOURS = 3
GUESS_RIGHT = 2      # signal back for a right guess
GUESS_EARLY = 1      # and this much more if you called it before the last clue   # how long the player has to make a story choice before the commander does

# ---------------------------------------------------------------- knocking on the hull, from outside
ARCS["knocking"] = {"title": "The knocking", "stages": [
    {"at": (1, 22), "title": "Knocking", "kind": "story",
     "text": "Three knocks on the outer hull, then nothing. Then three more. Everyone heard it, and everyone says "
             "it's just the hull cooling.",
     "mind": "Something knocked on the outer hull last night, three times and then three more.",
     "scene": {"a": "any", "b": "any", "topic": "the knocking on the hull last night",
               "tone": "uneasy, joking to cover it", "want": ("to hear it was nothing", "to not be the one who's scared"),
               "plan": [(0, "asks {b} if they heard the knocking"), (1, "says it was the hull cooling"),
                        (0, "says hulls don't knock in threes")]}},
    {"after": 20, "title": "Closer", "kind": "story",
     "text": "The knocking moved. Last night it came from right outside the greenhouse wall. Pim didn't sleep.",
     "mind": "The knocking moved: last night it was right outside the greenhouse wall.",
     "scene": {"a": "Pim", "b": "any", "topic": "the knocking right outside the greenhouse wall",
               "tone": "frightened, trying to sound calm", "want": ("someone to sit up with him tonight", "to calm him down"),
               "plan": [(0, "tells {b} exactly where the knocking was and how close"), (1, "tries to explain it away"),
                        (0, "asks {b} to stay with him tonight")]}},
    {"after": 16, "title": "Something on the hull", "kind": "story",
     "text": "Juno stuck a sensor to the hull. Something is out there: small, moving slowly along the outside of the "
             "station, and stopping at every hatch.",
     "mind": "Juno's sensor shows something small crawling along the outside of the hull, stopping at every hatch.",
     "scene": {"a": "Juno", "b": "any", "topic": "the thing moving along the outside of the hull",
               "tone": "low voices, the hatches suddenly very interesting", "want": ("to open a hatch and look", "to weld every one shut"),
               "plan": [(0, "shows {b} what the sensor picked up"), (1, "says what they want to do about it"),
                        (0, "says what she thinks it is")]}},
    {"after": 14, "title": "Open it or weld it", "kind": "story", "effect": "knock_choice",
     "choice": {"question": "Whatever is on the hull has stopped at the cold-section hatch. Open it, or weld every hatch shut?",
                "options": [["open", "Open the hatch and look"], ["weld", "Weld the hatches shut"]]},
     "text": "{decider} decided: {knock_result}",
     "mind": "{decider} decided about the knocking: {knock_result}",
     "scene": {"a": "any", "b": "any", "topic": "what happened at the cold-section hatch",
               "tone": "shaken, relieved or not", "want": ("to talk about it", "to stop thinking about it"),
               "plan": [(0, "says what they saw, or didn't"), (1, "says what they think now"),
                        (0, "says whether they'll sleep tonight")]}},
    {"after": 18, "title": "The last of the knocking", "kind": "story", "effect": "knock_end",
     "text": "{knock_end}", "mind": "{knock_end}",
     "scene": {"a": "any", "b": "any", "topic": "{knock_topic}", "tone": "quiet, a little haunted",
               "want": ("to understand it", "to let it go"),
               "plan": [(0, "brings up {knock_topic}"), (1, "says what it means to them"), (0, "has the last word")]}},
]}

# ---------------------------------------------------------------- a container addressed to someone who isn't here
ARCS["container"] = {"title": "The container", "pick": "holder", "stages": [
    {"at": (1, 15), "title": "A container nobody ordered", "kind": "story",
     "text": "Rook found a sealed container wedged behind the cargo racks, stencilled for 'M. Arden'. Nobody on "
             "Kestrel is called that.",
     "mind": "There's a sealed container in the cargo bay for an 'M. Arden', and nobody aboard has that name.",
     "scene": {"a": "Rook", "b": "any", "topic": "the container stencilled for M. Arden",
               "tone": "curious, a little greedy", "want": ("to open it", "to leave it alone"),
               "plan": [(0, "tells {b} about the container and the name on it"), (1, "asks who Arden could be"),
                        (0, "says what could be inside it, and whether they should look")]}},
    {"after": 18, "title": "Someone tried the seal", "kind": "story", "effect": "holder_clue", "last_clue": True,
     "guess": {"question": "Who is M. Arden?", "pool": "holders", "answer": "holder"},
     "text": "The container's seal logged an attempt to open it last night, using {holder_clue}.",
     "mind": "Someone tried to open the Arden container last night, using {holder_clue}.",
     "scene": {"a": "Okafor", "b": "any", "not": "holder", "topic": "who tried the container's seal with {holder_clue}",
               "tone": "careful, adding it up", "want": ("to know who Arden is", "to stay out of it"),
               "plan": [(0, "tells {b} about {holder_clue} on the seal"), (1, "says who that points to"),
                        (0, "says why someone would hide under another name")]}},
    {"after": 16, "title": "Arden", "kind": "story", "effect": "holder_admits", "reveal": True,
     "text": "{holder} admitted it: M. Arden is the name {holder} went by before Kestrel. The container is theirs.",
     "mind": "{holder} used to be called M. Arden. The sealed container in the cargo bay is theirs.",
     "scene": {"a": "holder", "b": "close", "topic": "why {holder} used to be called Arden",
               "tone": "guarded, then honest", "want": ("to be left with something private", "to understand"),
               "plan": [(0, "tells {b} why they stopped being Arden"), (1, "asks what's in the container"),
                        (0, "won't say, or says a little")]}},
    {"after": 10, "title": "The Arden container", "kind": "story", "effect": "container_choice",
     "choice": {"question": "{holder}'s container is still sealed. Open it in front of everyone, give it back unopened, "
                            "or put it out the airlock?",
                "options": [["open", "Open it in front of everyone"], ["give", "Give it back to {holder} unopened"],
                            ["space", "Out the airlock, unopened"]]},
     "text": "{decider} decided: {container_result}",
     "mind": "The Arden container: {container_result}",
     "scene": {"a": "holder", "b": "any", "topic": "what happened to {holder}'s container",
               "tone": "raw, everyone watching {holder}", "want": ("to be judged fairly", "to know who {holder} really is"),
               "plan": [(0, "says how it felt"), (1, "says what they think of {a} now"), (0, "answers that")]}},
]}

# who the container belongs to: their old seal code, and what was inside
HOLDERS = {
    "Vex": ("the commander's override", "a captain's coat with somebody else's name sewn into the collar"),
    "Juno": ("the engineering key", "copper coil and glass tubing: everything you'd need for a still"),
    "Pim": ("the greenhouse code", "seed packets stamped with quarantine warnings from a world you're not allowed to bring seeds from"),
    "Okafor": ("the med bay code", "a medical licence with his face on it and somebody else's name"),
    "Rook": ("a cargo key", "five ID cards with five different names, every one of them with his face"),
}
NAMES.add("Arden")

# ---------------------------------------------------------------- a birthday nobody was told about
ARCS["birthday"] = {"title": "A birthday on Kestrel", "pick": "receiver", "stages": [
    {"at": (2, 10), "title": "A date in the files", "kind": "story",
     "text": "{finder} found it in the medical files: {x}'s birthday is in two days. {x} hasn't said a word about it.",
     "mind": "{x}'s birthday is in two days, and {x} hasn't told anyone.",
     "scene": {"a": "any", "b": "any", "not": "x", "topic": "{x}'s birthday in two days ({x} isn't here, and it isn't either of theirs)",
               "tone": "conspiratorial, a little giddy for once", "want": ("to do something for {x}", "to not make it awkward"),
               "plan": [(0, "tells {b} about {x}'s birthday, quietly"), (1, "asks what they could even do out here"),
                        (0, "has an idea, a small one")]}},
    {"after": 20, "title": "Saving up", "kind": "story", "effect": "bday_save",
     "text": "Someone has been setting aside a spoonful of sugar from every ration. {trader} traded a spare filter for a candle stub.",
     "mind": "People are secretly saving sugar and found a candle for {x}'s birthday.",
     "scene": {"a": "any", "b": "any", "not": "x", "topic": "the sugar and the candle being saved for {x}'s birthday ({x} isn't here)",
               "tone": "whispering, hiding it badly", "want": ("to keep it a surprise", "to know if {x} suspects"),
               "plan": [(0, "shows {b} what they've saved"), (1, "worries {x} has noticed"), (0, "says it's worth it")]}},
    {"after": 22, "title": "The party", "kind": "story", "effect": "bday_choice",
     "choice": {"question": "It's {x}'s birthday. Spend the good food on a real party, or keep it small: a card everyone signs?",
                "options": [["party", "A real party (food −10)"], ["card", "Just the card"]]},
     "text": "{decider} decided: {bday_result}",
     "mind": "{x}'s birthday: {bday_result}",
     "scene": {"a": "x", "b": "close", "topic": "{x}'s birthday, today",
               "tone": "warm, a little sad underneath", "want": ("to say thank you without crying", "to make {x} feel at home"),
               "plan": [(0, "says what this means to them"), (1, "says something kind about {x}"),
                        (0, "remembers their last birthday back home, with their {kin}")]}},
    {"after": 14, "title": "The day after", "kind": "story", "effect": "bday_end",
     "text": "{bday_end}", "mind": "{bday_end}",
     "scene": {"a": "x", "b": "any", "topic": "{bday_topic}", "tone": "soft, a little lighter than before",
               "want": ("to hold on to the good feeling", "to keep things this way"),
               "plan": [(0, "brings up {bday_topic}"), (1, "says what it meant to them too"), (0, "has the last word")]}},
]}

# ---------------------------------------------------------------- twists: one per game, around day 3, changes the rules
TWISTS = ("sabotage", "storm", "freighter")

# who cut the radio: what they left behind, and why they don't want rescue to come
SABOTEURS = {
    "Vex": ("a command override logged on the radio panel at night",
            "a rescue means an inquiry, and an inquiry means someone asking how she got command"),
    "Juno": ("her own torque wrench, left under the radio console",
             "she needed the radio's parts, and she's not sorry"),
    "Pim": ("potting soil smeared inside the radio housing",
            "a rescue ship takes everyone off, and the greenhouse dies the day they go"),
    "Okafor": ("a med bay glove stuffed inside the panel",
               "a rescue means someone finally checking his credentials"),
    "Rook": ("a cargo strap knotted round the cut cable",
             "the pod key is worth a lot more if nobody else is coming"),
}

ARCS["sabotage"] = {"title": "The cut radio", "pick": "saboteur", "twist": True, "stages": [
    {"at": (3, 11), "title": "The radio was cut", "kind": "story", "effect": "sabotage",
     "guess": {"question": "Who cut the radio?", "pool": "saboteurs", "answer": "saboteur"},
     "text": "{finder} opened the radio console and went white. The main cable is cut clean through: not wear, not a "
             "meteor. Someone on this station doesn't want to be rescued. The repair has lost a fifth.",
     "mind": "Someone cut the radio cable on purpose. Someone here doesn't want rescue to come.",
     "scene": {"a": "any", "b": "any", "topic": "the radio cable someone cut on purpose",
               "tone": "suspicious of everyone, including each other", "want": ("to know who did it", "to not be blamed"),
               "plan": [(0, "says who could even have done this"), (1, "points out it could be anyone, even {a}"),
                        (0, "says what they'll do to whoever it was")]}},
    {"after": 9, "title": "Left behind", "kind": "story", "last_clue": True,
     "text": "Behind the radio console: {saboteur_clue}.",
     "mind": "Whoever cut the radio left something behind: {saboteur_clue}.",
     "scene": {"a": "any", "b": "any", "not": "saboteur", "topic": "{saboteur_clue}, found by the radio",
               "tone": "low voices, adding it up", "want": ("to say the name out loud", "to be sure first"),
               "plan": [(0, "tells {b} what was found behind the console"), (1, "says who that points to"),
                        (0, "says what that means for rescue")]}},
    {"after": 9, "title": "Who cut the radio", "kind": "story", "effect": "saboteur_found", "reveal": True,
     "text": "It was {saboteur}: {saboteur_motive}.",
     "mind": "{saboteur} cut the radio cable, because {saboteur_motive}.",
     "scene": {"a": "boss", "b": "saboteur", "topic": "why {saboteur} cut the radio",
               "tone": "cold, the whole station listening", "want": ("an answer", "to be understood"),
               "plan": [(0, "asks {b} why"), (1, "explains, without much regret"), (0, "says what happens now")]}},
]}

ARCS["storm"] = {"title": "The storm", "twist": True, "stages": [
    {"at": (3, 12), "title": "Radiation storm", "kind": "story", "effect": "storm",
     "text": "A solar storm hit without warning. Everyone was ordered off the bridge and out of the airlock, the panels "
             "are frying, and the station is running on reserves. Nobody can go outside until it passes.",
     "mind": "A radiation storm is battering the station: the panels are frying and nobody can go outside.",
     "scene": {"a": "any", "b": "any", "topic": "the radiation storm outside, and how long it'll last",
               "tone": "cooped up, nerves fraying", "want": ("to hear it'll pass", "to be left alone for five minutes"),
               "plan": [(0, "says how bad it sounds on the hull"), (1, "snaps, then apologises"),
                        (0, "says what scares them about it")]}},
    {"after": 10, "title": "After the storm", "kind": "story", "effect": "storm_end",
     "text": "The storm passed. Two panels are scorched black, so power will be harder to come by, and everyone is "
             "a little greyer. But they all came through it together.",
     "mind": "The storm passed. Two panels are scorched, but everyone came through it together.",
     "scene": {"a": "any", "b": "any", "topic": "coming through the storm",
               "tone": "tired relief", "want": ("to say something kind", "to get some sleep"),
               "plan": [(0, "says they weren't sure they'd make it"), (1, "admits they were scared too"),
                        (0, "says something about the two of them")]}},
]}

ARCS["freighter"] = {"title": "The freighter", "twist": True, "stages": [
    {"at": (3, 11), "title": "A ship in range", "kind": "story", "effect": "freighter_choice",
     "choice": {"question": "A freighter drifting in range is begging for power to restart its engines. Send it a fifth "
                            "of yours (power −20), or stay silent?",
                "options": [["help", "Send them power"], ["silent", "Stay silent"]]},
     "text": "{decider} decided: {freighter_result}",
     "mind": "The freighter in range: {freighter_result}",
     "scene": {"a": "any", "b": "any", "topic": "the freighter, and what was decided about it",
               "tone": "a hard argument about who deserves saving", "want": ("to have done the right thing", "to survive"),
               "plan": [(0, "says what they think of the decision"), (1, "disagrees, or agrees for a different reason"),
                        (0, "says what they'd want if it were them out there")]}},
    {"after": 12, "title": "The freighter's answer", "kind": "story", "effect": "freighter_end",
     "text": "{freighter_end}", "mind": "{freighter_end}",
     "scene": {"a": "any", "b": "any", "topic": "{freighter_topic}", "tone": "quiet, thinking about it",
               "want": ("to make sense of it", "to move on"),
               "plan": [(0, "brings up {freighter_topic}"), (1, "says what it means to them"), (0, "has the last word")]}},
]}

# the dead crewman thread: who shorted the scrubbers (never Okafor, who investigates)
CULPRITS = {
    "Vex": ("the commander's override code", "to make the station look like it needed her running it"),
    "Juno": ("the engineering master key", "to run power to the still she built in the reactor bay"),
    "Pim": ("the greenhouse terminal", "to push more power into the greenhouse lights"),
    "Rook": ("the cargo hand's key", "so a failing scrubber would explain the rations he'd sold"),
}

# a few stand-in lines for story scenes when the model is off
STAND_IN = [("Did you hear about it?", "Everyone has. Nobody knows what it means."),
            ("I keep thinking about it.", "So do I. I can't stop."),
            ("What do we do now?", "We wait. And we watch."),
            ("This changes things.", "It changes everything.")]

# ...and the same, in each person's own voice: who opens says one of theirs, who answers one of theirs,
# so five people never all say the same line (Antigravity's playtest, 2026-12-11)
STAND_IN_VOICED = {
    "Vex": {"open": ["Everyone has heard. I want to know what it means before tonight.",
                     "Report. What do you know about this?",
                     "We do not panic over this. Understood?",
                     "Keep this off the open channel.",
                     "Tell me what you saw. Facts only."],
            "reply": ["Then we deal with it. Back to work.",
                      "Noted. Say nothing to the others yet.",
                      "It changes the plan. It does not change the watch.",
                      "I do not like it. Stay near the radio.",
                      "Enough guessing. Get me something solid."]},
    "Juno": {"open": ["Heard about it. Can't stop turning it over.",
                      "Been thinking. Doesn't add up.",
                      "Know what this means? Because I don't.",
                      "Ran it through twice. Still weird.",
                      "Got a bad feeling about this one."],
             "reply": ["Same. Kept me up half the night.",
                       "Doesn't scare me. Much.",
                       "Not my problem till it breaks something.",
                       "Give it a day. Then worry.",
                       "Told everyone. Nobody listens."]},
    "Pim": {"open": ["Did you hear? I heard it in the galley and I've been thinking about it all morning.",
                     "I can't stop thinking about it and the plants know, I swear they know.",
                     "Okay, so this thing, it's bad, right? It feels bad.",
                     "Is it just me, or is everyone acting strange about it?",
                     "I wrote it down so I wouldn't forget and then I read it ten times."],
            "reply": ["Oh. Oh no. Okay. Okay, I'm fine.",
                      "I don't like it and I don't know why and that's worse.",
                      "Me too. I keep watering the same tray.",
                      "Should we tell someone? We should tell someone.",
                      "Right. Fine. Not thinking about it."]},
    "Okafor": {"open": ["You've heard. You keep rubbing your wrist.",
                        "How are you sitting with it?",
                        "You haven't slept. Is it this?",
                        "What did you feel, when you heard?",
                        "You're quieter than usual. Talk to me."],
               "reply": ["Breathe first. Then tell me what you think it means.",
                         "I've been watching who goes quiet when it comes up.",
                         "And how are you sleeping, with it?",
                         "Then we watch who changes their story.",
                         "Your hands are steady. Good. Keep them that way."]},
    "Rook": {"open": ["Five rations says this gets worse before it gets better.",
                      "So. What's the going rate on this news?",
                      "Heard it before you did. Cost me nothing, for once.",
                      "Bet you a shift somebody already knew.",
                      "Bad week for business. Good week for gossip."],
             "reply": ["I'd take that bet. Wouldn't win, but I'd take it.",
                       "Everything's got a price. This one's just steep.",
                       "Odds just got longer for all of us.",
                       "Keep it to yourself. News is worth more quiet.",
                       "Wouldn't put money on anyone here. Not even me."]},
    "Sable": {"open": ["Forgive me, is this the thing everyone's whispering about?",
                       "Would it be rude to ask what it means for us?",
                       "I'm sorry, I'm new here. Should I be worried?",
                       "Is it always like this on Kestrel?",
                       "Pardon me. Did I hear that right?"],
              "reply": ["How kind of you to tell me. Should I be afraid?",
                        "Oh. And what would you do, in my place?",
                        "I see. Is there anything I can do to help?",
                        "Thank you. Does everyone know, or just us?",
                        "How awful. Who else have you told?"]},
}

# examples of story scenes, shown to the model like the other kinds (names not in this story, no names in lines)
EXAMPLES = [
    "MARA: It came through again at four. Same pattern.\nTULL: Could be an echo. Old buoy, maybe.\n"
    "MARA: Buoys don't change their timing when you answer them.\nTULL: You answered it?",
    "IKE: Whose boots are those? In the frost there.\nDESH: Not mine. Mine have the cracked heel.\n"
    "IKE: These go all the way to the sealed section and back.\nDESH: Then somebody's got a key they shouldn't.",
    "ODA: I read my brother's message.\nKELL: You don't have to tell me.\nODA: He named his daughter after our mother.\n"
    "KELL: That's a good thing. Isn't it?\nODA: She was born the week we lost the antenna.",
]


# ---------------------------------------------------------------- adventures: set pieces that keep the story moving
# One starts most days when the station is quiet. Funny, dangerous, or both, and each one gives the crew something
# real to talk about, so scenes don't drift into arguing about paperwork. x and y are two crew picked at the start.
ADVENTURES = ("dish", "cookoff", "drill", "cat", "pool", "reactor", "gravity", "party")

ARCS.update({
    "dish": {"title": "The dish", "adventure": True, "stages": [
        {"after": 0, "title": "Someone has to go outside", "kind": "story",
         "text": "The big antenna dish has jammed facing the wrong way, and nothing gets heard until somebody "
                 "goes out on the hull and kicks it. {x} said they'd go. {y} said {x} would get themselves killed.",
         "mind": "The antenna dish is jammed. {x} wants to go outside and free it, and {y} thinks it's madness.",
         "scene": {"a": "x", "b": "y", "topic": "who goes out on the hull to free the jammed dish",
                   "tone": "bickering, brave, a bit funny", "want": ("to go out there", "to stop {x}, or go too"),
                   "plan": [(0, "says they're going outside to kick the dish loose"),
                            (1, "lists exactly how {a} would die out there"),
                            (0, "makes a joke of it, then asks {b} to hold the tether")]}},
        {"after": 3, "title": "The tether", "kind": "story", "effect": "dish_choice",
         "choice": {"question": "{x}'s tether just snapped on the hull. {y} can go out after them, or {x} can try to "
                                "jump for the airlock alone.",
                    "options": [["after", "Send {y} out after {x}"], ["jump", "Tell {x} to jump for it"]]},
         "text": "{x} got the dish turning, then the tether snapped. {dish_result}",
         "mind": "{x}'s tether snapped out on the hull. {dish_result}",
         "scene": {"a": "y", "b": "x", "topic": "{dish_topic}", "tone": "breathless, terrified, then giddy",
                   "want": ("to know {x} is alright", "to stop shaking"),
                   "plan": [(0, "{dish_tell}"), (1, "answers, still shaking"),
                            (0, "says something that makes them both laugh")]}},
        {"after": 8, "title": "It's working", "kind": "story", "effect": "dish_end",
         "text": "The dish is pointing home. The radio hisses with something like hope. {x} has a new story, and "
                 "tells it a little bigger every time.",
         "mind": "The dish is fixed. {x} keeps telling the story of the hull, bigger every time.",
         "scene": {"a": "x", "b": "any", "topic": "{x}'s story about the hull, which keeps growing",
                   "tone": "teasing, warm", "want": ("to tell it again, bigger", "to call out the exaggeration"),
                   "plan": [(0, "tells the story of the hull with a new detail that didn't happen"),
                            (1, "points out that wasn't how it went"), (0, "insists it was")]}},
    ]},

    "cookoff": {"title": "The cook-off", "adventure": True, "stages": [
        {"after": 0, "title": "A challenge", "kind": "story",
         "text": "{x} said ration paste can taste like real food if you know what you're doing. {y} laughed. "
                 "Now there's a cook-off tonight, and the whole station is the jury.",
         "mind": "{x} and {y} are having a cook-off with ration paste tonight. Everyone gets a vote.",
         "scene": {"a": "x", "b": "y", "topic": "the cook-off: who can make ration paste taste like real food",
                   "tone": "trash talk, playful", "want": ("to win", "to win more"),
                   "plan": [(0, "brags about their secret recipe"), (1, "mocks it and brags about their own"),
                            (0, "names the stakes for the loser")]}},
        {"after": 5, "title": "The cook-off", "kind": "story", "effect": "cook_choice",
         "choice": {"question": "Judging night. Whose dish wins the cook-off?",
                    "options": [["x", "{x}'s dish"], ["y", "{y}'s dish"]]},
         "text": "Two plates of something on the galley table. {decider} cast the deciding vote: {cook_result}",
         "mind": "The cook-off: {cook_result}",
         "scene": {"a": "winner", "b": "loser", "topic": "who won the cook-off and whether it was fair",
                   "group": 4, "room": "Galley", "stand": "judging",
                   "group_plan": [(0, "gloats about winning"), (1, "says the vote was rigged"),
                                  (2, "gives a brutally honest review of both dishes"),
                                  (3, "admits they voted for the one they liked less, and why"),
                                  (1, "demands a rematch")],
                   "tone": "gloating against sulking, funny", "want": ("to gloat", "a rematch"),
                   "plan": [(0, "gloats about winning the cook-off"), (1, "says the vote was rigged"),
                            (0, "offers a rematch on silly terms")]}},
        {"after": 6, "title": "The morning after", "kind": "story", "effect": "cook_end",
         "text": "{cook_end}", "mind": "{cook_end}",
         "scene": {"a": "loser", "b": "winner", "topic": "{cook_topic}", "tone": "deadpan, funny",
                   "want": ("to say I told you so", "to not admit anything"),
                   "plan": [(0, "brings up what happened after the cook-off"), (1, "denies it was the food"),
                            (0, "has the last word")]}},
    ]},

    "drill": {"title": "The drill", "adventure": True, "stages": [
        {"after": 0, "title": "Surprise drill", "kind": "story", "effect": "drill",
         "text": "{boss} set off every alarm on the station for a surprise emergency drill. {x} came out of the "
                 "shower in a towel and a helmet. Nobody found it funny except {y}.",
         "mind": "{boss} ran a surprise emergency drill. {x} ended up in a towel and a helmet, and {y} won't stop laughing.",
         "scene": {"a": "x", "b": "y", "topic": "the surprise drill, and {x} in a towel and a helmet",
                   "tone": "mortified against delighted", "want": ("for {y} to stop laughing", "to keep laughing"),
                   "plan": [(0, "tells {b} to stop laughing"), (1, "describes how {a} looked, in detail"),
                            (0, "threatens a very specific revenge")]}},
        {"after": 2, "title": "Locked in", "kind": "story", "effect": "drill_choice",
         "choice": {"question": "The drill locked {x} in the airlock for real, and the outer door is cycling. Override "
                                "it with station power, or talk {x} through the manual release?",
                    "options": [["override", "Override it (power -15)"], ["manual", "Talk them through the release"]]},
         "text": "The drill jammed the airlock with {x} inside, and the outer door started cycling. {drill_result}",
         "mind": "The drill locked {x} in the airlock for real. {drill_result}",
         "scene": {"a": "x", "b": "boss", "topic": "{boss}'s drill nearly spacing {x}", "tone": "furious, shaking",
                   "want": ("an apology", "to say drills save lives"),
                   "plan": [(0, "says {b}'s drill nearly killed them"), (1, "defends the drill"),
                            (0, "says what happens next drill")]}},
    ]},

    "cat": {"title": "Something in the vents", "adventure": True, "stages": [
        {"after": 0, "title": "Scratching in the vents", "kind": "story",
         "text": "Something is scratching in the air vents above the galley. It moves. It stops when you listen. "
                 "{y} says it's a leak. {x} says nothing, a little too quickly.",
         "mind": "Something is scratching in the vents above the galley, and it moves.",
         "scene": {"a": "y", "b": "x", "topic": "the scratching in the vents", "tone": "spooked, half joking",
                   "want": ("to find out what it is", "to change the subject"),
                   "plan": [(0, "asks if {b} heard the scratching"), (1, "says it's probably nothing, too quickly"),
                            (0, "notices how fast {b} said it")]}},
        {"after": 5, "title": "It's a cat", "kind": "story", "effect": "cat_choice",
         "choice": {"question": "{x} has been hiding a cat called Bolt in the vents since before the ship was late. "
                                "She eats. Keep the cat?",
                    "options": [["keep", "Keep Bolt"], ["no", "No pets on a dying station"]]},
         "text": "A grey cat dropped out of the vent into the soup. Her name is Bolt, and she's {x}'s. {cat_result}",
         "mind": "{x} has been hiding a cat called Bolt (a grey she-cat: she, her). {cat_result}",
         "scene": {"a": "x", "b": "boss", "topic": "Bolt the cat (she), and whether she stays",
                   "tone": "pleading and absurd", "want": ("to keep Bolt", "to keep order"),
                   "plan": [(0, "defends Bolt"), (1, "says what a cat costs in food and air"),
                            (0, "makes a ridiculous offer for her")]}},
        {"after": 10, "title": "Bolt", "kind": "story", "effect": "cat_end",
         "text": "{cat_end}", "mind": "{cat_end}",
         "scene": {"a": "any", "b": "x", "topic": "{cat_topic}", "tone": "fond, funny",
                   "want": ("to talk about Bolt", "to brag about her"),
                   "plan": [(0, "brings up what Bolt did"), (1, "is very proud"), (0, "admits they like the cat")]}},
    ]},

    "pool": {"title": "The pool", "adventure": True, "stages": [
        {"after": 0, "title": "Place your bets", "kind": "story",
         "text": "Rook has started a betting pool on a scrap of hull plating: when the rescue ship shows, who cries "
                 "first, whether {boss} has ever smiled. Everyone's in. The stakes are dessert rations.",
         "mind": "Rook is running a betting pool. Everyone has dessert rations on it.",
         "scene": {"a": "Rook", "b": "x", "topic": "what {x} is betting on in Rook's pool",
                   "tone": "sly, funny", "want": ("{x}'s dessert ration", "to win something"),
                   "plan": [(0, "pitches a bet to {b}"), (1, "bets on something embarrassing about someone"),
                            (0, "takes the bet and raises it")]}},
        {"after": 6, "title": "The ugly bet", "kind": "story", "effect": "pool_ugly",
         "text": "{y} turned over the hull plate and found a new line on it: odds on who dies first. {y}'s own name "
                 "was at the top.",
         "mind": "Somebody put odds on who dies first in Rook's pool, and {y} is the favourite.",
         "scene": {"a": "y", "b": "Rook", "topic": "the odds on who dies first, with {y}'s name at the top",
                   "tone": "cold fury against fast talk", "want": ("to know who wrote it", "to keep the pool going"),
                   "plan": [(0, "asks Rook who wrote the line about dying"), (1, "swears it wasn't Rook"),
                            (0, "says what happens to the pool now")]}},
        {"after": 8, "title": "Payout", "kind": "story", "effect": "pool_end",
         "text": "{pool_end}", "mind": "{pool_end}",
         "scene": {"a": "x", "b": "Rook", "topic": "{pool_topic}", "tone": "funny, a little petty",
                   "want": ("their winnings", "to keep the winnings"),
                   "plan": [(0, "claims their winnings"), (1, "finds a loophole"), (0, "won't let it go")]}},
    ]},

    "reactor": {"title": "Hot room", "adventure": True, "stages": [
        {"after": 0, "title": "Reactor alarm", "kind": "story", "effect": "reactor_heat",
         "text": "The reactor is running hot and the automatic shutdown is stuck. Somebody has to go into the hot "
                 "room and pull the rods by hand. Every minute in there is a dose.",
         "mind": "The reactor is overheating, and someone has to go into the hot room by hand.",
         "scene": {"a": "x", "b": "y", "topic": "who goes into the hot room to pull the rods",
                   "tone": "scared, urgent", "want": ("not to be the one", "not to be the one either"),
                   "plan": [(0, "says what going in will do to whoever goes"), (1, "says they have more to lose"),
                            (0, "makes an offer: draw for it")]}},
        {"after": 1, "title": "Who goes in", "kind": "story", "effect": "reactor_choice",
         "choice": {"question": "The reactor is minutes from melting down. Who goes into the hot room?",
                    "options": "crew"},
         "text": "{reactor_result}", "mind": "{reactor_result}",
         "scene": {"a": "hero", "b": "any", "topic": "what {hero} did in the hot room",
                   "tone": "shaken, grateful", "want": ("to not make a fuss", "to say thank you properly"),
                   "plan": [(0, "plays down what they did"), (1, "won't let them play it down"),
                            (0, "admits how scared they were")]}},
    ]},

    "gravity": {"title": "Weightless", "adventure": True, "stages": [
        {"after": 0, "title": "The gravity went out", "kind": "story", "effect": "gravity_off",
         "text": "The gravity plates died. Everything that wasn't strapped down is floating: the soup, the cards, "
                 "{x}'s socks, and {y}, upside down, trying very hard to look dignified.",
         "mind": "The gravity is off. Everything is floating, including {y}.",
         "scene": {"a": "x", "b": "y", "topic": "floating around with the gravity off",
                   "tone": "giddy, silly", "want": ("to catch the floating soup", "to get the right way up"),
                   "plan": [(0, "laughs at {b} upside down"), (1, "asks for help, with dignity"),
                            (0, "helps, badly")]}},
        {"after": 2, "title": "The gravity came back", "kind": "story", "effect": "gravity_on",
         "text": "{gravity_result}", "mind": "{gravity_result}",
         "scene": {"a": "x", "b": "y", "topic": "{gravity_topic}", "tone": "the laughing stopped",
                   "want": ("to know they're alright", "to say it's fine"),
                   "plan": [(0, "asks if they're alright"), (1, "says it's fine, and it isn't quite"),
                            (0, "sees through it")]}},
    ]},

    "party": {"title": "Night off", "adventure": True, "stages": [
        {"after": 0, "title": "Music", "kind": "story",
         "text": "{x} found a folder of old dance music on a broken tablet and plugged it into the galley speakers. "
                 "{y} found the still behind the reactor. It's a party now, whether {boss} likes it or not.",
         "mind": "There's a party in the galley: old dance music and something from the still.",
         "scene": {"a": "x", "b": "y", "topic": "the party: the music, the still, and dancing",
                   "group": 4, "room": "Galley", "stand": "party", "warm": 1,
                   "group_plan": [(0, "drags someone to dance"), (1, "refuses, then gives in"),
                                  (2, "makes a toast that goes wrong"), (3, "complains about the drink, and has more"),
                                  (0, "says something honest, a bit drunk")],
                   "tone": "loose, happy, a bit drunk", "want": ("to get {y} dancing", "another cup first"),
                   "plan": [(0, "drags {b} to dance"), (1, "agrees, for one song"), (0, "says something honest, a bit drunk")]}},
        {"after": 3, "title": "Something said at the party", "kind": "story", "effect": "party_slip",
         "text": "Late in the night, {x} said something they'd never say sober: {party_slip}. The music didn't stop, "
                 "but everyone heard.",
         "mind": "At the party {x} said it out loud: {party_slip}.",
         "scene": {"a": "x", "b": "y", "topic": "what {x} said at the party: {party_slip}",
                   "tone": "hungover, awkward, kind", "want": ("to take it back", "to not let them"),
                   "plan": [(0, "asks if they really said that"), (1, "says yes, and that it's alright"),
                            (0, "takes it back, or doesn't")]}},
    ]},
})
PARTY_SLIPS = ("that they're scared all the time", "that they've never been off-planet before this job",
               "that they'd stay on Kestrel even if rescue came", "that they think about the pod every night",
               "that they write letters nobody will ever read")


# ---------------------------------------------------------------- who you are: the voice on the intercom
# Picked in secret at the start of a game. Each has its own order, what happens if the crew catch you and you tell
# the truth, and a line for the very end. {sib} is the crew member whose sibling you are.
IDENTITIES = {
    "mattis": {"title": "Mattis, the cargo tech", "short": "Mattis",
               "pitch": "They think you died before all this. You didn't. You've been sealed in the dead cargo "
                        "section with a relay and a grudge, and nobody came looking.",
               "order": "Make them answer for leaving you: get someone locked up by a station vote.",
               "how": "Turn the crew against someone with whispers and evidence until the evening vote locks them up.",
               "truth": "The voice said its name: Mattis. The cargo tech they wrote off. He's alive, in the sealed "
                        "section, and he heard everything. Nobody can look at each other.",
               "end": "The voice was Mattis, the cargo tech they left for dead, alive in the sealed cargo section the "
                      "whole time."},
    "assessor": {"title": "The owners' assessor", "short": "the assessor",
                 "pitch": "Kestrel's owners want to know if this crew is worth the price of a rescue. You're the one "
                          "listening in, and your report decides it.",
                 "order": "Write a good report: finish with at least four alive and nobody locked up.",
                 "how": "Keep people alive and keep the votes from locking anyone up. Calm feuds; don't start them.",
                 "truth": "The voice admitted it: the owners' assessor, listening in to decide if they're worth "
                          "rescuing. The crew are furious, and suddenly on their very best behaviour.",
                 "end": "The voice was the owners' assessor, deciding whether this crew was worth the price of a "
                        "rescue."},
    "sibling": {"title": "A sibling on a relay ship", "short": "{sib}'s sibling",
                "pitch": "You're on a relay ship three days out, and {sib} is your sibling. You haven't spoken in "
                         "years. You found a way into the intercom, and you never said who you were.",
                "order": "Get {sib} off the station alive: rescued, or on the pod.",
                "how": "Keep {sib} healthy and liked, keep the votes off them, and get them to the pod or the rescue.",
                "truth": "The voice told them: {sib}'s sibling, on a relay ship three days out. {sib} sat down on the "
                         "bridge floor and didn't say anything for a long time.",
                "end": "The voice was {sib}'s sibling, on a relay ship three days out, who hadn't spoken to {sib} in "
                       "years."},
    "relay": {"title": "A bored relay operator", "short": "a relay operator",
              "pitch": "You work the night shift at a relay station three systems away. It's dull. Then you found "
                       "Kestrel's intercom, and it's the best thing you've ever listened to.",
              "order": "Make it a show: a fight, a new couple and a secret out in the open, all in one game.",
              "how": "Whispers start fights, kind words and shared shifts make couples, evidence drags secrets out.",
              "truth": "The voice confessed: a relay operator three systems away, on a night shift, listening for "
                       "fun. Rook laughed until he cried. Nobody else did.",
              "end": "The voice was a bored relay operator three systems away, who treated Kestrel like the best "
                     "show on the air."},
}

# the caught showdown: the crew have traced the voice and are standing on the bridge talking to it
ARCS["caught"] = {"title": "Found", "stages": [
    {"after": 0, "title": "They found the line", "kind": "story", "effect": "caught",
     "text": "{hunter} traced the voice to a relay behind the bridge panels and has the wires in one hand. The whole "
             "crew crowded onto the bridge to talk to it.",
     "mind": "They found the relay the intercom voice comes in through, and they're on the bridge talking to it.",
     "scene": {"a": "hunter", "b": "boss", "topic": "the voice on the intercom, which is listening right now",
               "tone": "tense, angry, a little afraid of it", "want": ("a name", "to make it talk"),
               "group": 4, "room": "Bridge", "stand": "bridge",
               "group_plan": [(0, "says the voice is listening right now, and speaks to it directly as 'you'"),
                              (1, "demands the voice say who it is"), (2, "says maybe it can't answer"),
                              (1, "says it's been talking to all of them, it can"),
                              (3, "tells the voice what happens if it stays quiet")],
               "plan": [(0, "says the voice is listening right now, and speaks to it directly as 'you'"),
                        (1, "demands the voice say who it is, speaking to it as 'you'"),
                        (0, "tells the voice what happens if it stays quiet")]}},
    {"after": 1, "title": "What the voice said", "kind": "story", "effect": "caught_after",
     "choice": {"question": "The whole crew is on the bridge, staring at the speaker. {hunter} has the wires in one "
                            "hand. {boss}: 'Whoever you are. Talk.'",
                "options": [["truth", "Tell them who you are"], ["lie", "Lie: say you're a rescue coordinator"],
                            ['silent', 'Say nothing']],
                "silent": "You didn't answer. The speaker stayed silent, and {hunter} pulled the wires."},
     "text": "{caught_result}", "mind": "{caught_result}",
     "scene": {"a": "hunter", "b": "any", "topic": "{caught_topic}", "tone": "shaken, arguing",
               "want": ("to decide what to do about the voice", "to say what they think it really is"),
               "plan": [(0, "says what they make of what the voice said"), (1, "disagrees"),
                        (0, "says what they're going to do about it")]}},
]}


# ---------------------------------------------------------------- the finale: the radio works, and the last night
ARCS["finale"] = {"title": "The last night", "stages": [
    {"after": 0, "title": "A ship answered", "kind": "story", "effect": "finale_start",
     "text": "The radio's only three-quarters fixed, but it was enough. A salvage hauler heard the call and will be here at first light. Its pilot was clear "
             "about one thing: {seats_text}",
     "mind": "A hauler is coming at first light. {seats_text}",
     "scene": {"a": "boss", "b": "any", "topic": "the hauler coming at first light, and {seats_topic}",
               "tone": "the last night: frightened, funny, honest", "want": ("to keep order", "a seat"),
               "group": 4, "room": "Galley", "stand": "finale",
               "group_plan": [(0, "says what the pilot said about the seats"), (1, "says out loud what everyone is thinking"),
                              (2, "makes a terrible joke that somehow helps"), (3, "says who they think should go"),
                              (0, "says how it will be decided")],
               "plan": [(0, "says what the pilot said"), (1, "asks how it will be decided"), (0, "answers")]}},
    {"after": 2, "title": "Who stays", "kind": "story", "effect": "finale_choice",
     "choice": {"question": "The hauler has {seats} seats. Somebody stays behind on Kestrel. Who?", "options": "stayer"},
     "text": "{finale_result}", "mind": "{finale_result}",
     "scene": {"a": "stayer", "b": "close", "topic": "{stayer} staying behind on Kestrel",
               "tone": "quiet, the last real conversation", "want": ("to make it easier for {close}", "to change it"),
               "plan": [(0, "says they're alright with it, mostly"), (1, "says it isn't fair"),
                        (0, "asks them for one thing")]}},
    {"dawn": True, "title": "First light", "kind": "story", "effect": "finale_end", "final": True,
     "text": "", "mind": ""},
]}

# someone runs for the pod: the player sees it coming and decides
ARCS["runner"] = {"title": "The pod", "stages": [
    {"after": 0, "title": "Someone's at the pod", "kind": "story", "effect": "runner_prep",
     "choice": {"question": "{runner} is in the airlock, quietly prepping the escape pod, with {friend} carrying "
                            "the bags. Nobody else has noticed. Raise the alarm?",
                "options": [['warn', 'Wake the station'], ['let', 'Let them go']],
                "silent": "You didn't raise the alarm. Nobody else had noticed."},
     "text": "{runner_result}", "mind": "{runner_result}",
     "scene": {"a": "runner", "b": "friend", "topic": "{runner_topic}", "tone": "{runner_tone}",
               "want": ("to get out", "to be sure about this"),
               "plan": [(0, "{runner_move}"), (1, "answers"), (0, "has the last word")]}},
    {"after": 1, "title": "The pod", "kind": "story", "effect": "runner_end", "final": True, "text": "", "mind": ""},
]}

# one of them works out the voice is real, and offers to help
ARCS["contact"] = {"title": "Someone knows", "stages": [
    {"after": 0, "title": "Someone knows", "kind": "story", "effect": "contact_choice",
     "choice": {"question": "{insider} has worked out the voice is a real person, and hasn't told anyone. Late on, "
                            "{insider} whispered into the intercom: 'I know you're there. I can help you. Or I can "
                            "tell them.' Answer?",
                "options": [["yes", "Make {insider} your contact"], ["no", "Stay silent"]], "silent": ""},
     "text": "{contact_result}", "mind": "", "hidden": True},
]}
