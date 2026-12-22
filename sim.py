# Outpost Kestrel. Copyright (C) 2026 The Level Everything Company.
# SPDX-License-Identifier: GPL-3.0-or-later  (see LICENSE)
"""The outpost: five stranded crew. Code decides what happens, the model decides how it sounds."""
import http.client
import json
import os
import random
import re
import socket
import threading
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

import re as _re

import story

LM_URL = os.environ.get("OUTPOST_LM_URL", "http://127.0.0.1:1234")
PREFERRED_MODEL = os.environ.get("OUTPOST_MODEL", "qwen/qwen3.5-4b")
CHAT_KEY = ""       # the built-in AI's private key (LM Studio needs none)
CHAT_URL = LM_URL   # where scenes are written: LM Studio, or the game's own engine (set by outpost.voices)

ROOMS = ["Bridge", "Galley", "Greenhouse", "Reactor Bay", "Med Bay", "Airlock"]
STORYTELLERS = ("calm", "classic", "chaos")

# How each of them actually talks: attitude first. "says" set the voice and are never copied.
SPEECH = {
    "Vex": ("Calm and controlled, never raises her voice. Short, flat sentences, like orders. Dodges a hard "
            "question by changing the subject to the work. The calm itself is a little frightening.",
            ["We'll take it up at the evening briefing.", "That isn't a question for this deck.",
             "Finish the job. Then we talk."]),
    "Juno": ("Exhausted and blunt. Precise about machines, brutal about people. Few words. She knows "
             "exactly how close the station is to killing them all, and has stopped pretending otherwise. "
             "Talks like a gauge: a number, a part, a verdict. Comfort isn't her job.",
             ["Holding. Don't ask me how.", "Touch that panel and we all breathe vacuum.",
              "Four hours' sleep in three days. Talk faster.",
              "Coolant's down two percent since breakfast. Nobody's laughing.",
              "Fixed it. Again. Next time it's your hands in the duct.",
              "Wrong valve. Would've cooked the whole bay.",
              "Ran the numbers twice. Same answer. Bad one.",
              "Can't fix people. Pumps, maybe.",
              "Not broken. Tired. Like the rest of us."]),
    "Pim": ("Young and scared, and it comes out as anger when cornered. Over-explains, then goes quiet. "
            "The greenhouse is the only food for a billion kilometers, and he will fight anyone who touches it.",
            ["Everything out there is dead. In here things still grow. Don't you touch it.",
             "I'm not panicking. I'm counting. There's a difference.", "If the water goes, the beds go. Then we go."]),
    "Okafor": ("Soft-spoken and clinical. Notices small physical tells and says so quietly. Asks more than "
               "he answers. Never hurries, which unsettles people.",
               ["You haven't slept. It shows.", "I'm not accusing you. I'm noting it.",
                "Tell me what happened. Slowly."]),
    "Rook": ("A survivor. Charm when it costs nothing; when things turn bad the charm drops and he is cold, "
             "practical and quietly dangerous. Everything is a trade, and he keeps score.",
             ["Everybody's selling something out here. I'm just honest about it.",
              "When the air runs out, nobody's going to vote. They're going to grab.",
              "I've buried crews before. I'm not doing it twice."]),
    "Sable": ("Too calm and too polite while everyone else is afraid. Speaks as if they have seen a station "
              "die before and know how it ends. Turns questions about the past back on the asker.",
              ["Your station hums at a different pitch than mine did.",
               "I'm grateful. You didn't have to open the door.", "How long has it been this quiet?"]),
}

# how each of them builds a sentence: the shape, not the words, so you can tell who's talking without names.
# (instruction for the writer, a check that a line has that shape)
HABITS = {
    "Vex": ("Never uses contractions. Short statements. Often ends on an instruction.",
            lambda t: not re.search(r"\w'(s|t|ll|re|ve|d|m)\b", t) and len(t.split()) <= 16),
    "Juno": ("Once in a long while calls a machine 'she'. Often drops the subject of a sentence, like a tired "
             "person reading gauges. Puts a number or a part on things.",
             lambda t: bool(re.search(r"\b(she's|she|her)\b.*\b(holding|running|hold|last|valve|scrubber|reactor|seal|"
                                      r"pump|panel|filter|hull)\b|\b(she's|she|her)\b('s)? ?(leaking|running hot|runs hot|bleeding|stuttering|"
                                      r"blow|fry|fried|choke|groaning|knocking|venting)\b|\b(scrubber|reactor|valve|seal|pump|coupling|filter|"
                                      r"panel|hull|wiring|duct|coolant|breaker|fuse|conduit|gauge|manifold)s?\b", t, re.I))
                       or bool(re.match(r"^(\w+)\.\s", t))
                       # a reading: "two percent", "40%", "six hours of air"
                       or bool(re.search(r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten|twelve|twenty|thirty|forty|fifty|ninety)\s*(%|percent|hours?|minutes?|amps?|degrees|psi|kilos?|bolts?)\b", t, re.I))
                       # the dropped 'I': a sentence that opens on what she did ("Checked it. Ran the numbers.")
                       or bool(re.search(r"(^|[.!?]\s+)(Fixed|Checked|Ran|Patched|Rebuilt|Rerouted|Pulled|Swapped|Traced|Bled|"
                                         r"Sealed|Tried|Told|Saw|Heard|Been|Got|Need|Had|Spent|Lost|Slept)\b", t))),
    "Pim": ("Nervous run-on sentences strung together with 'and'. Goes quiet and short when cornered. "
            "The plants come up only when they matter to what's being said.",
            lambda t: t.lower().count(" and ") >= 2 or len(t.split()) >= 20 or bool(re.search(
                r"\b(plant|plants|beds|seed|seeds|seedling|roots|tomato|soil|greenhouse|leaves|sprouts)\b", t, re.I))),
    "Okafor": ("Asks more than he answers. Notices small things: what someone ate, where they've been, what they "
               "won't look at, who they avoid. Rarely their body, never their hands.",
               lambda t: "?" in t or bool(re.search(r"\b(noticed|you didn't|you haven't|you won't|you avoided|"
                                                    r"you skipped|you keep|slept|sleep|pale|voice)\b", t, re.I))),
    "Rook": ("Dry jokes, even when it's bad. At most once in a scene he puts something as a trade or a bet, "
             "in his own words.",
             lambda t: bool(re.search(r"\b(deal|trade|worth|bet|owe|owes|price|swap|tell you what|cut|buy|sell|"
                                      r"favor|favour|even|pay|paid|credits?|charge|in exchange|for a|cost|costs)\b", t, re.I))),
    "Sable": ("Answers a question with a question. Overly polite, apologizes and thanks people too much.",
              lambda t: "?" in t or bool(re.search(r"\b(forgive me|if I may|thank you|grateful|please|I'm sorry)\b", t, re.I))),
}


# the habit in a few words, put on every step a person speaks so a small model keeps it line by line
TELL = {
    "Vex": "no contractions, short, often ends on an order",
    "Juno": "clipped, drops the 'I', gives a number or names the part; rarely calls a machine 'she'",
    "Pim": "rushes on, joining thoughts with 'and' (never opening with it), or goes short when cornered",
    "Okafor": "quietly asks a pointed question, or says what he's noticed about where they've been",
    "Rook": "dry, puts a price or a bet on it",
    "Sable": "too polite, answers with a question",
}


# Juno calling a machine "she" is a habit for a few times a game, not every line (2026-12-11)
SHE_RE = re.compile(r"\b(she's|she|her)\b.{0,30}\b(holding|running|hold|last|valve|scrubber|reactor|seal|pump|panel|"
                    r"filter|hull|leaking|running hot|runs hot|bleeding|stuttering|blow|fry|fried|choke|groaning|"
                    r"knocking|venting)\b", re.I)
SHE_MAX = 3


def juno_she_spent(state):
    return (state or {}).get("juno_she", 0) >= SHE_MAX


def count_she(state, lines):
    state["juno_she"] = state.get("juno_she", 0) + sum(1 for w, said in lines or [] if w == "Juno" and SHE_RE.search(said))


def tell(state, who):
    if who == "Juno" and juno_she_spent(state):
        return "clipped, drops the 'I', gives a number or names the part; never calls a machine 'she'"
    return TELL[who]


def habit(state, who):
    if who == "Juno" and juno_she_spent(state):
        return "Often drops the subject of a sentence, like a tired person reading gauges. Calls machines 'it'."
    return HABITS[who][0]


def step_line(i, who, move, state=None):
    return f"{i}. {who}: {who} {move} ({who}'s way: {tell(state, who)})"


def in_voice(who, text):
    habit = HABITS.get(who)
    return bool(habit and habit[1](text))


# each person's pet words: fine now and then, but once used they rest for a few scenes
MOTIFS = {
    "Vex": ["negative", "copy", "noted", "protocol", "the log", "logbook"],
    "Juno": ["old girl", "frag", "rust it", "spaced"],
    "Pim": ["gerald", "big linda", "bean twins", "tomato", "seedling", "soil"],
    "Okafor": ["pulse", "pupils", "sweat", "heart rate", "breathing", "hands", "shaking", "tremor"],
    "Rook": ["ration bar", "chief", "friend", "deal"],
    "Sable": ["forgive me", "if it's no trouble", "grateful"],
}
MOTIF_REST = 4   # scenes a used pet word rests for

# what someone is busy with in each room, so every scene starts from something concrete
BUSY = {
    "Bridge": ["rerouting comms through the backup array", "watching the long-range scanner sweep empty space",
               "logging the oxygen reserve", "listening to static on the distress band"],
    "Galley": ["splitting a ration pack", "fixing the water reclaimer",
               "eating reheated algae paste in the half-light", "counting the food lockers again"],
    "Greenhouse": ["checking the hydroponic lines", "adjusting the grow lamps",
                   "wiping condensation off the glass", "listening to the irrigation pumps"],
    "Reactor Bay": ["bleeding coolant from a hot line", "reading a radiation dosimeter",
                    "listening to the reactor knock", "resealing a cable run"],
    "Med Bay": ["restocking the medkit", "running a blood panel", "counting pills into a tray",
                "checking everyone's radiation badges"],
    "Airlock": ["cycling the airlock to test the seals", "checking the escape pod's fuel",
                "suiting up for a hull walk", "watching the stars through the port"],
    "Quarters": ["talking through a locked door"],
}

# phrases that make a crew sound like a chatbot; lines containing them are thrown away
CLICHES = ("we're in this together", "in this together", "i'm here for you", "here for you",
           "it's important", "let's work together", "work together", "we'll get through this",
           "get through this", "stay calm", "journey", "navigate", "testament", "delve",
           "i understand how you feel", "as an ai", "rest assured", "at the end of the day",
           "tapestry", "let's focus on", "a reminder that", "the real treasure", "deep breath",
           "the void", "die alone", "the darkness", "the cosmos", "among the stars", "fate", "destiny")

# words a small model reaches for that turn the crew into clerks: lines with them are dropped.
# The player keeps the list in "banned words.txt" and can add to it while playing.
BANNED_FILE = Path(__file__).with_name("banned words.txt")
CLERK_DEFAULT = ("warrant", "mission log", "logbook", "log book", "the record says", "on record", "paperwork",
                 "ledger", "access code", "authorization", "authorisation", "clearance", "regulation", "jurisdiction")
_banned = {"at": None, "words": CLERK_DEFAULT}


def banned():
    """The banned words: the player's file, read again whenever it changes."""
    try:
        at = BANNED_FILE.stat().st_mtime
    except OSError:
        return CLERK_DEFAULT
    if _banned["at"] != at:
        try:
            lines = BANNED_FILE.read_text(encoding="utf-8").splitlines()
            _banned["words"] = tuple(l.strip().lower() for l in lines if l.strip() and not l.strip().startswith("#"))
            _banned["at"] = at
        except (OSError, UnicodeDecodeError):
            pass
    return _banned["words"]

CREW = {
    "Vex": {"pronoun": "she", "role": "Commander", "home": "Bridge",
            "voice": "clipped, formal, hates being questioned",
            "goal": "keep command and keep everyone believing rescue is close",
            "secrets": ["the rescue ship was cancelled weeks ago and Vex deleted the message",
                "Vex was never promoted and took the command codes from the real captain's locker",
                "Vex has a private cabin tank of spare oxygen and tells nobody"]},
    "Juno": {"pronoun": "she", "role": "Engineer", "home": "Reactor Bay",
             "voice": "blunt, sarcastic, talks about machines like pets",
             "goal": "get the long-range radio working",
             "secrets": ["Juno broke the radio by stripping it for parts to build a still",
                "Juno has had a working radio part in a boot all along, saved to bargain with",
                "Juno caused the first hull leak and patched it with tape"]},
    "Pim": {"pronoun": "he", "role": "Botanist", "home": "Greenhouse",
            "voice": "chirpy, rambling, names the plants",
            "goal": "protect the greenhouse from anyone who wants its water",
            "secrets": ["Pim has been hoarding a crate of food under the tomato beds",
                "Pim has been growing something in the greenhouse that is not food, and it is spreading",
                "Pim poured the reserve water on a dying favorite plant"]},
    "Okafor": {"pronoun": "he", "role": "Medic", "home": "Med Bay",
               "voice": "calm, nosy, asks pointed questions",
               "goal": "find out who is lying",
               "secrets": ["Okafor is not a real doctor and faked the credentials",
                "Okafor has been reading everyone's private messages",
                "Okafor used up the good painkillers and refilled the bottles with salt tablets"]},
    "Rook": {"pronoun": "he", "role": "Cargo hand", "home": "Airlock",
             "voice": "easygoing, jokey, always offering a trade",
             "goal": "make sure there is a seat in the one working escape pod",
             "secrets": ["the escape pod only holds two and Rook has the launch key",
                "Rook sold half the emergency rations to the last supply ship",
                "Rook is not on the crew list and stowed away under a dead hand's name"]},
}

# docks partway through; not part of the starting crew
CREW["Sable"] = {
    "role": "Stranger", "pronoun": "they", "home": "Airlock", "late": True,
    "voice": "soft-spoken, overly polite, answers questions with questions",
    "goal": "earn a place here before anyone asks too much",
    "secrets": ["Sable was sent by the company to decide who is worth rescuing",
                "Sable's last station was lost after Sable sealed the others out",
                "Sable is carrying a sickness and is hiding the cough"],
}

BEATS = {
    # beat: (instruction to the writer, change in the listener's feeling, change in the speaker's)
    "bond": ("{a} and {b} share a rare moment of trust: two frightened people saying something true.", 2, 2),
    "argue": ("{a} confronts {b} over the dwindling {low}: who is taking more than their share, who should go without.", -2, -2),
    "probe": ("{a} suspects {b} is hiding something and pokes at it. {b} dodges.", -1, 0),
    "slip": ("{a} accidentally lets slip a clue about their own secret, then tries to cover. "
             "Hint at it, do not state it outright.", -1, 0),
    "exposed": ("{a} confronts {b} with proof of the secret: {b_secret}. {b} reacts badly.", -4, -3),
    "scheme": ("{a} quietly proposes a secret alliance with {b} against {target}.", 2, 1),
    "rumor": ("{a} passes this gossip to {b}: \"{rumor}\". {b} reacts.", 0, 0),
    "accuse": ("{a} confronts {b} with something {a} heard: \"{rumor}\".", -2, -2),
    "crisis": ("An emergency: {crisis}. {a} and {b} deal with it, right now.", 1, 1),
    # a grudge that keeps climbing: each step is worse than the last
    "grudge": ("{a} has it out with {b} over this: {why}.", -2, -2),
    "threat": ("{a} gives {b} an ultimatum over this: {why}. A concrete threat, and {a} means it.", -2, -2),
    "fight": ("It turns physical: {a} goes for {b} over this: {why}.", -4, -3),
    "seize": ("{a} and {ally} grab {b} and drag {b} to quarters over this: {why}.", -4, -2),
    # a turn of the station's story (story.py): something happened, and these two talk it through
    "story": ("Something just happened on the station: {story_mind} {a} and {b} talk it through.", 1, 1),
}
# what each scene is about: one thing, so every line answers the last
# Example scenes: how a good exchange of each kind reads. The names are people who are not in this story, so
# the model takes the feel and never the words. One is shown with each scene.
EXAMPLES = {
    "story": story.EXAMPLES,
    "bond": [
        "MARA: I saved you half my water. Don't argue, just drink.\nTULL: You're down to one canister yourself.\n"
        "MARA: I know. Drink it anyway.\nTULL: Fine. Next shift, the extra is yours.",
        "IKE: You haven't slept since the scrubber went.\nDESH: Every time I close my eyes I hear it rattle.\n"
        "IKE: Then sleep in the galley. I'll listen to it for you.\nDESH: Wake me if it changes pitch.",
        "ODA: If only one of us gets on that ship, tell my brother I didn't quit.\nKELL: You tell him. I'm not "
        "carrying your messages.\nODA: Please.\nKELL: Fine. Write it down, and give it to me tonight.",
    ],
    "argue": [
        "MARA: Food locker's light by two packs. You were on galley duty.\nTULL: So was half the station.\n"
        "MARA: Half the station didn't sign the log at three in the morning.\nTULL: Then find out who before you start saying names.",
        "BRANN: You ran the heaters all night. That's six hours of power we don't have.\nNAVA: My hands stopped working. "
        "You want me fixing seals with dead fingers?\nBRANN: I want you alive next week. That means cold tonight.",
        "IKE: There's air for four days and five of us breathing it.\nDESH: Then say it. Say who.\n"
        "IKE: I'm not saying who. I'm saying we can't all keep using it like this.\nDESH: That's the same thing.",
    ],
    "probe": [
        "ODA: Door log says you were in the cargo bay at two.\nKELL: Checking the tie-downs.\n"
        "ODA: The tie-downs were checked at midnight. I did them.\nKELL: Then I checked them again.",
        "LISK: Your hands are shaking.\nSOREN: It's cold. The heaters are on half.\n"
        "LISK: They were shaking before the heaters went down.\nSOREN: Is there a question in there?",
        "MARA: Who were you talking to on the radio last night?\nTULL: Nobody. Static.\n"
        "MARA: Static doesn't answer back.\nTULL: Leave it.",
    ],
    "slip": [
        "DESH: Nobody checks under the beds anyway.\nIKE: Under which beds?\nDESH: The cots. In quarters. "
        "I meant the cots.\nIKE: You said beds.",
        "NAVA: It was only meant to be for a few days. Then the ship was late.\nBRANN: What was?\n"
        "NAVA: The rationing. Forget it.\nBRANN: You don't run the rationing.",
        "KELL: Once the message is gone, it's gone. You can't get it back.\nODA: What message?\n"
        "KELL: Any message. That's how the buffer works.\nODA: That's not what you meant.",
    ],
    "exposed": [
        "MARA: I found the tank behind your bunk panel. Full.\nTULL: That's my reserve. I filled it before any of this.\n"
        "MARA: From the main supply. While the rest of us were counting breaths.\nTULL: What are you going to do?",
        "SOREN: Your medical license number doesn't exist. I checked the registry backup.\nLISK: The registry backup is "
        "corrupt. Everyone knows that.\nSOREN: Then you won't mind showing me your training file.\nLISK: Not here.",
        "IKE: The part in your boot. It's the radio coupler.\nDESH: I was keeping it safe.\n"
        "IKE: We've been deaf for two weeks.\nDESH: I needed something they couldn't take from me.",
    ],
    "scheme": [
        "BRANN: The medic keeps the medkit keys. Nobody else has seen inside it in a week.\nNAVA: You think something's missing?\n"
        "BRANN: I think we find out together, before anyone else does.\nNAVA: Quietly. If the medic hears, it's over.",
        "ODA: When it comes to the pod, the cargo hand won't wait for anyone.\nKELL: So we make sure he never gets near it.\n"
        "ODA: You stand watch nights, I'll take days.\nKELL: And if he asks?\nODA: We were never here.",
        "MARA: The cook's been eating double. I've watched him.\nSOREN: And you want me to be the one who says it?\n"
        "MARA: I want you to stand next to me when I do.\nSOREN: If you're wrong, we both go to quarters.",
    ],
    "rumor": [
        "DESH: Keep this to yourself. the cook was at the pod hatch last night.\nIKE: Doing what?\n"
        "DESH: Nobody knows. That's why I'm telling you.\nIKE: Then we watch the hatch tonight.",
        "LISK: Word is the radio's been fixed for days and someone's keeping it quiet.\nSOREN: Who would do that?\n"
        "LISK: Someone who doesn't want a rescue yet.\nSOREN: That's a dangerous thing to repeat.",
        "TULL: Word is the food count was changed. Twice.\nMARA: Changed by who?\n"
        "TULL: Whoever had the stylus. Find that out first.",
    ],
    "accuse": [
        "KELL: They're saying you've been skimming the water. Is it true?\nODA: Who's saying it?\n"
        "KELL: Doesn't matter who. Is it true?\nODA: No. And when I find out who started it, they'll answer for it.",
        "BRANN: You've been taking my shift credits. Look at me and say you haven't.\nNAVA: I haven't.\n"
        "BRANN: Then why is your glove print on the valve?\nNAVA: Because I closed it. Somebody else opened it.",
        "DESH: I heard you want the pod and don't care who stays behind.\nIKE: That's a lie, and you know it.\n"
        "DESH: Do I?\nIKE: You've known me three years. Act like it.",
    ],
    "crisis": [
        "MARA: Breach in the lab! Seal kit, now!\nTULL: Someone's still in there!\n"
        "MARA: Then get them out, and I'll hold the door. Go!\nTULL: Going! Don't close it on me!",
        "SOREN: Lights are out. Nobody move.\nLISK: Something just hit the floor by the lockers.\n"
        "SOREN: Who's by the lockers? Answer me.\nLISK: Not me. I'm by the door.",
        "NAVA: Scrubbers on backup. Six hours, maybe.\nBRANN: And after six hours?\n"
        "NAVA: After that we start feeling it. Headaches first.\nBRANN: Then we fix it in five.",
    ],
    "grudge": [
        "ODA: You voted to lock me up. Over a rumor.\nKELL: Over a rumor you never answered.\n"
        "ODA: I answered. You didn't want to hear it.\nKELL: Then this isn't finished.",
        "MARA: You told them I was hoarding.\nTULL: You were seen at the locker.\n"
        "MARA: Getting your medicine. The medicine you were too sick to fetch.\nTULL: Nobody told me that.",
        "IKE: You took the last medkit and didn't say a word.\nDESH: You weren't bleeding. The others were.\n"
        "IKE: You didn't know that when you took it.\nDESH: I'm not doing this with you again.",
    ],
    "threat": [
        "BRANN: Touch the food log again and I'll break your fingers.\nNAVA: You'd have to catch me first.\n"
        "BRANN: I won't need to.",
        "LISK: One more missing canister and your ration goes to zero.\nSOREN: You can't do that.\n"
        "LISK: Try me. I've got the locker code, and you don't.",
        "TULL: If it comes to the pod, you're not getting a seat. I'll make sure of it.\nMARA: You're bluffing.\n"
        "TULL: Ask anyone if I bluff.",
    ],
    "fight": [
        "KELL: Give me the key!\nODA: Get off me!\nKELL: Give it to me or I'll break your hand!\nODA: You're insane! Someone help!",
        "DESH: You lied to all of us!\nIKE: Let go of my arm!\nDESH: Say it! Say what you did!\n"
        "IKE: I said let go! You're going to regret this.",
        "NAVA: Back off!\nBRANN: Not till you give it back!\nNAVA: My nose. You broke my nose.\nBRANN: You started this.",
    ],
    "seize": [
        "SOREN: Grab his arms. He's going to quarters.\nLISK: You can't do this! Get off me!\n"
        "SOREN: It's for everyone. You'll get food through the hatch.\nLISK: I'll remember every one of you.",
        "MARA: Walk, or we carry you. Your choice.\nTULL: Let go! Somebody help me!\n"
        "MARA: Look who's holding your other arm.\nTULL: Then you're all the same.",
    ],
}

# the made-up people in the example scenes: the model sometimes borrows them as speakers
EXAMPLE_NAMES = {l.split(":", 1)[0].strip().upper() for ex in EXAMPLES.values() for x in ex for l in x.splitlines() if ":" in l}
EXAMPLE_LINES = [l.split(": ", 1)[1] for ex in EXAMPLES.values() for x in ex for l in x.splitlines() if ": " in l]

TOPIC = {"bond": "{bond_topic}", "story": "{story_topic}",
         "argue": "the {low}: there isn't enough, and who is using too much",
         "probe": "what {b} is hiding",
         "slip": "something {a} did and is hiding", "exposed": "the secret: {b_secret}",
         "scheme": "what to do about {target}", "rumor": "what {a} heard: \"{rumor}\"",
         "accuse": "the accusation: \"{rumor_you}\"", "crisis": "{crisis}",
         "grudge": "{why}", "threat": "{why}", "fight": "{why}", "seize": "{why}"}

# emergencies: what happened, where, and how each scene inside one goes
CRISES = {
    "meteor": {"label": "HULL BREACH", "hours": 2,
               "text": "a meteor holed the hull in the {room}; air is venting and {hurt} is hurt"},
    "blackout": {"label": "POWER FAILURE", "hours": 2, "room": "Reactor Bay",
                 "text": "main power is down; the station is dark and cold and the scrubbers are on backup"},
    "crate": {"label": "SUPPLY CRATE", "hours": 1, "room": "Galley",
              "text": "a supply crate came aboard, and there isn't enough in it for everyone"},
    "dock": {"label": "INCOMING POD", "hours": 2, "room": "Airlock",
             "text": "a battered pod is on approach and asking to dock, and nobody knows who or what is inside"},
}
PHASES = {   # later stages of a crisis: (room, hours, what's going on)
    "meteor:outside": ("Airlock", 4, "the hull breach in the {first} is patched from inside but the patch is failing; "
                                     "someone has to go out on the hull and weld a plate over it"),
    "dock:welcome": ("Galley", 2, "a stranger called Sable just climbed out of a battered pod, and the whole crew is "
                                  "crowded into the galley getting a look at them"),
}
CRISIS_PLANS = {
    "meteor": [[(0, "shouts what's breached and what they need"), (1, "says {hurt} is hurt and someone has to choose: the seal or {hurt}"),
                (0, "makes the call, and it costs something")],
               [(0, "is fighting with the seal and needs a hand now"), (1, "hesitates: going in means risking their own air"),
                (0, "begs, or orders, and they go")]],
    "blackout": [[(0, "can't see and is afraid of who else is moving in the dark"), (1, "says something went missing while the lights were out"),
                  (0, "asks straight out who was near it")],
                 [(0, "says the scrubbers are on backup and gives how long they'll last"), (1, "asks what happens after that"),
                  (0, "answers honestly")]],
    "meteor:outside": [[(0, "says the patch is bulging and someone has to go outside now"),
                        (1, "says they went last time, or that they're scared of the hull"), (0, "suits up, or makes {b} do it")],
                       [(0, "is checking {b}'s suit seals with shaking hands"), (1, "makes a bad joke about dying out there"),
                        (0, "makes {b} promise to come back")]],
    "dock": [[(0, "says the pod could be carrying anything: sickness, a weapon, worse"),
              (1, "says you don't leave someone out there to die"), (0, "makes the call, and doesn't like it")],
             [(0, "reads out what the pod is broadcasting and says something about it is off"),
              (1, "is already reaching for the door controls"), (0, "stops them, or helps")]],
    "dock:welcome": [[(1, "asks Sable straight out where they came from"),
                      (0, "tells a vivid, slightly odd story about how they ended up drifting"),
                      (1, "is charmed, or suspicious, and says so")],
                     [(1, "hands Sable some food and asks what they're good for"),
                      (0, "says what they can do, then asks a curious question about the station"),
                      (1, "answers, and warns them about someone aboard")],
                     [(0, "thanks {b} far too warmly"), (1, "asks what's in Sable's bag"),
                      (0, "deflects with a joke")]],
    "crate": [[(0, "says the crate should be split by who does the most work"), (1, "says it should be equal, and that {a} wants it for themself"),
               (0, "refuses to back down")],
              [(0, "has their hands on the crate first"), (1, "demands {a} step away from it"),
               (0, "makes an offer, or a threat")]],
}
HULL_ROOMS = ["Airlock", "Greenhouse", "Reactor Bay", "Bridge", "Med Bay"]


def crisis_text(state):
    c = state.get("crisis")
    if not c:
        return ""
    phase = PHASES.get(f"{c['kind']}:{c.get('phase')}")
    return (phase[2] if phase else CRISES[c["kind"]]["text"]).format(
        room=c["room"], first=c.get("first", c["room"]), hurt=c.get("hurt") or "nobody")


def _phase(state, c, name):
    """Move a crisis on to its next stage: a new room, a new clock, the same emergency."""
    room, hours, _ = PHASES[f"{c['kind']}:{name}"]
    c.update(phase=name, first=c.get("first", c["room"]), room=room, left=hours)


def _after(state, a, b, title, mind, topic, tone, want, plan_):
    """Once it's over, two of the people it happened to talk it through: the crew remember what happened."""
    minds = state.setdefault("minds", [])
    minds.append({"at": clock_hours(state), "text": mind, "arc": "event"})
    del minds[:-6]
    for n in alive(state):
        remember(state, n, mind)
    state["today"].append(title.lower())
    if a and b and a != b and a in alive(state) and b in alive(state) and not state.get("story_scene"):
        state["story_scene"] = {"a": a, "b": b, "title": title, "mind": mind, "topic": topic, "tone": tone,
                                "want": list(want), "plan": [list(x) for x in plan_]}


def start_crisis(state, kind, rng):
    """Something has gone wrong: people get hurt, and the crew have to act on it."""
    old = state.get("crisis")
    if old and old["kind"] == "dock" and old.get("phase") != "welcome":
        _dock(state, rng)   # the pod gets in before the next emergency takes over
    c = {"kind": kind, "left": CRISES[kind]["hours"], "hurt": None,
         "room": CRISES[kind].get("room") or rng.choice(HULL_ROOMS)}
    if kind == "meteor":
        there = [n for n in alive(state) if state["crew"][n]["room"] == c["room"]]
        victim = rng.choice(there or alive(state))
        hit = rng.randint(22, 38)
        state["crew"][victim]["health"] -= hit
        remember(state, victim, f"I was hurt when the hull blew in the {c['room']}.", big=True)
        c["hurt"] = victim
        state["today"].append(f"{victim} was hurt in the hull breach")
        if state["crew"][victim]["health"] <= 0:
            die(state, victim, "hull breach")
    elif kind == "blackout":
        thief = rng.choice(alive(state))
        took = rng.randint(5, 9)
        state["supplies"]["food"] = max(0, state["supplies"]["food"] - took)
        remember(state, thief, f"In the dark I took {took} rations from the galley and told nobody.", big=True)
        c["thief"] = thief
        if rng.random() < 0.5:
            victim = rng.choice(alive(state))
            state["crew"][victim]["health"] = max(1, state["crew"][victim]["health"] - rng.randint(8, 15))
            remember(state, victim, "I fell hard in the dark during the blackout.")
            c["hurt"] = victim
    state["crisis"] = c
    state["quiet_streak"] = 0


def resolve_crisis(state, rng):
    """Each hour of an emergency: it gets worse until someone deals with it."""
    c = state.get("crisis")
    if not c:
        return
    c["left"] -= 1
    free_ = free(state)
    there = [n for n in free_ if state["crew"][n]["room"] == c["room"]]
    s = state["supplies"]
    if c["kind"] == "meteor" and c.get("phase") == "outside":
        return _weld(state, c, there, rng)
    if c["kind"] == "meteor":
        fixer = "Juno" if "Juno" in there else (there[0] if len(there) >= 2 else None)
        odds = (0.5 if fixer == "Juno" else 0.3) + 0.12 * (len(there) - 1)
        if fixer and rng.random() > odds:   # they tried and it didn't hold
            post(state, "event", "The patch failed", f"{', '.join(there)} tried to seal the {c['room']}, and the patch blew out.")
            fixer = None
        if fixer and rng.random() < 0.3:    # sealing a breach by hand costs something
            state["crew"][fixer]["health"] = max(1, state["crew"][fixer]["health"] - rng.randint(6, 14))
            remember(state, fixer, "I got hurt sealing the breach.")
        if fixer:
            for n in alive(state):
                if n != fixer:
                    feel(state, n, fixer, 1)
            remember(state, fixer, f"I slapped a patch on the breach in the {c['room']} with my own hands.", big=True)
            room = c["room"]
            c["fixer"] = fixer
            _phase(state, c, "outside")
            post(state, "event", "Patched, for now", f"{fixer} got a patch over the hole in the {room}" +
                 (f", with {', '.join(n for n in there if n != fixer)} holding it in place" if len(there) > 1 else "") +
                 ". It's bulging already. Someone has to go out on the hull and weld a plate over it from outside.")
            return
        s["oxygen"] = max(0, s["oxygen"] - 4)
        if c["left"] > 0 and not any(e["title"] == "The patch failed" and e["day"] == state["day"] and
                                     e["hour"] == state["hour"] for e in state["feed"][-3:]):
            post(state, "event", "Still venting", f"Air is still screaming out of the {c['room']}. Oxygen is at "
                                                  f"{s['oxygen']}% and falling." +
                 (f" {c['hurt']} is in the med bay." if c.get("hurt") in alive(state) else ""))
        if c["left"] <= 0:
            s["oxygen"] = max(0, s["oxygen"] - 6)
            for n in alive(state):
                remember(state, n, "Nobody sealed the breach in time. We lost a lot of air.", big=True)
            post(state, "event", "The breach blew wider", f"Nobody sealed the {c['room']} in time. More air is gone.")
            state["crisis"] = None
            two = [n for n in alive(state) if n != c.get("hurt")]
            if len(two) >= 2:
                a, b = rng.sample(two, 2)
                _after(state, a, b, "After the breach", f"Nobody sealed the breach in the {c['room']} in time, "
                       "and a lot of air was lost.", "whose fault it is that nobody sealed the breach in time",
                       "bitter, frightened", ("someone to blame", "to not be blamed"),
                       [(0, "says who should have been there"), (1, "says where {a} was"), (0, "doesn't back down")])
    elif c["kind"] == "blackout":
        fixer = "Juno" if "Juno" in there else (there[0] if there and "Juno" not in free_ else None)
        if fixer or c["left"] <= 0:
            s["power"] = min(100, s["power"] + (12 if fixer else 4))
            thief = c.get("thief")
            suspect = None
            if thief in alive(state):
                others = [n for n in alive(state) if n != thief]
                # someone saw a shape in the dark: usually the thief, sometimes the wrong person
                suspect = thief if rng.random() < 0.6 else (rng.choice(others) if others else thief)
                for n in others:
                    if n != suspect:
                        feel(state, n, suspect, -2)
                        remember(state, n, f"Rations went missing in the blackout. I think {suspect} took them.")
                if suspect != thief:
                    remember(state, suspect, "They think I stole rations in the dark. I didn't.", big=True)
            post(state, "event", "Lights back" if fixer else "Emergency power",
                 (f"{fixer} got main power back. " if fixer else "Backup power came on, weakly. ") +
                 ("Rations went missing in the dark" + (f", and people are looking at {suspect}." if suspect else ".")))
            state["crisis"] = None
    elif c["kind"] == "crate":
        if c["left"] <= 0:
            state["crisis"] = None
    elif c["kind"] == "dock":
        if c.get("phase") != "welcome" and c["left"] <= 0:
            _dock(state, rng)
            _phase(state, c, "welcome")
            _to_galley(state)
        elif c.get("phase") == "welcome" and c["left"] <= 0:
            state["crisis"] = None
            fans = sorted((n for n in alive(state) if n != "Sable"), key=lambda n: -state["crew"][n]["feelings"].get("Sable", 0))
            fan, doubter = (fans[0], fans[-1]) if len(fans) >= 2 else (None, None)
            post(state, "event", "Settling in", "Sable has a bunk now, a borrowed jumpsuit and a mug with someone "
                 f"else's name on it." + (f" {fan} already likes them. {doubter} is watching them very closely."
                                          if fan else ""))
            if fan:
                _after(state, fan, doubter, "The stranger", f"Sable is aboard now. {fan} likes them; {doubter} "
                       "doesn't trust them.", "the stranger, Sable: trust them or not",
                       "warm against wary", ("to give Sable a chance", "to keep an eye on Sable"),
                       [(0, "says something they liked about Sable"), (1, "says what bothers them about Sable"),
                        (0, "asks what it would take to trust them")])


def _weld(state, c, there, rng):
    """The second half of a hull breach: someone goes outside."""
    s = state["supplies"]
    s["oxygen"] = max(0, s["oxygen"] - 1)
    if there:
        welder = next((n for n in ("Juno", "Rook") if n in there), there[0])
        helper = next((n for n in there if n != welder), None)
        c["tries"] = c.get("tries", 0) + 1
        if c["tries"] > 1 and rng.random() < (0.55 if welder in ("Juno", "Rook") else 0.4) + (0.1 if helper else 0):
            hurt = rng.random() < 0.25
            if hurt:
                state["crew"][welder]["health"] = max(1, state["crew"][welder]["health"] - rng.randint(8, 18))
            for n in alive(state):
                if n != welder:
                    feel(state, n, welder, 2)
            remember(state, welder, "I went out on the hull and welded the breach shut.", big=True)
            post(state, "event", "Hull welded", f"{welder} went out on the hull and welded a plate over the breach"
                 + (f" while {helper} held the line" if helper else "") + (", and came back in with a burned suit and a "
                 "burned arm." if hurt else ". The station is whole again."))
            state["crisis"] = None
            other = helper or c.get("fixer") or c.get("hurt")
            _after(state, welder, other, "Back inside", f"{welder} went out on the hull and welded the breach shut"
                   + (f", with {helper} on the line." if helper else "."), f"what it was like out on the hull",
                   "shaky relief, gallows humour", ("to laugh it off", "to say how scared they were for them"),
                   [(1, "asks what it was like out there"), (0, "makes a joke about it"),
                    (1, "says how scared they were, plainly")])
            return
        post(state, "event", "Out on the hull", f"{welder} went out on the hull and couldn't get the plate to seat. "
                                                 "They came back in to try again. The patch is bulging.")
    if c["left"] <= 0:
        s["oxygen"] = max(0, s["oxygen"] - 12)
        post(state, "event", "The patch blew", f"The patch over the {c['first']} blew out. A lot more air went with it "
                                               "before the emergency doors closed that section off for good.")
        state["crisis"] = None


def crisis_plan(state, name, rng):
    """Where someone goes during an emergency, or None."""
    c = state.get("crisis")
    if not c:
        return None
    me = state["crew"][name]
    if c["kind"] == "dock":
        if me.get("locked"):
            return None
        if c.get("phase") == "welcome":
            return plan("meeting the stranger" if name != "Sable" else "being stared at", "Galley")
        return plan("watching the pod come in", "Airlock")
    if c["kind"] == "meteor" and c.get("phase") == "outside":
        if name == c.get("hurt"):
            return plan("recovering in the med bay", "Med Bay")
        if name in ("Juno", "Rook") or rng.random() < 0.4:
            return plan("suiting up to go out on the hull", "Airlock")
        return None
    if c["kind"] == "meteor":
        if name == c.get("hurt"):
            return plan("bleeding, getting to the med bay", "Med Bay")
        if name == "Okafor" and c.get("hurt") in alive(state):
            return plan(f"treating {c['hurt']}", "Med Bay")
        if name == "Juno" or rng.random() < 0.6:
            return plan(f"fighting the breach in the {c['room']}", c["room"])
        return plan("sealing themself in the galley", "Galley")
    if c["kind"] == "blackout":
        if name == "Juno":
            return plan("getting main power back", "Reactor Bay")
        return plan("feeling their way through the dark", rng.choice([c["room"], "Galley", "Galley"]))
    if c["kind"] == "crate":
        return plan("getting to the crate before it's gone", "Galley")
    return None



GOOD_WORDS = {"like", "likes", "love", "loves", "trust", "trusts", "great", "kind", "brave", "cute", "fancy",
              "fancies", "admire", "admires", "loyal", "honest", "smart", "good", "sweet", "fond", "hero",
              "safe", "nice", "best", "miss", "misses", "friend", "proud"}
BAD_WORDS = {"lie", "lies", "liar", "lying", "hate", "hates", "steal", "steals", "stole", "thief", "dangerous",
             "traitor", "hiding", "hides", "cheat", "cheats", "kill", "killed", "sabotage", "sabotaged",
             "betray", "betrayed", "spy", "rat", "useless", "selfish", "snake", "plotting", "against",
             "coward", "fake", "hoarding", "hoards", "stealing"}
NOT_WORDS = {"not", "don't", "doesn't", "never", "isn't", "can't", "won't", "no", "dont", "cant", "nobody"}


SECRET_FILLER = {"that", "with", "from", "they", "their", "this", "have", "been", "weeks", "along", "nobody",
                 "tells", "else", "what", "under", "about", "real", "real's", "something", "anyone", "only", "all",
                 "never", "everyone's", "everyone"}


SHORT_FILLER = {"the", "and", "but", "for", "was", "has", "had", "her", "his", "him", "she", "you", "are", "not",
                "all", "any", "one", "out", "who", "why", "how", "now", "yes", "its", "our", "can", "got", "get",
                "did", "too", "off", "way", "say", "see", "let", "own", "few", "far", "yet"}


def stems(text):
    """Rough word roots: 'holds' and 'hold' match, so do 'stripping' and 'stripped'. Short words count too
    ('key', 'pod'), except the common ones."""
    out = set()
    for w in words(text):
        if len(w) < 3 or w in SHORT_FILLER:
            continue
        for end in ("ing", "ed", "es", "s"):
            if w.endswith(end) and len(w) - len(end) >= 3:
                w = w[: -len(end)]
                break
        out.add(w[:5])
    return out


def confessed(model, who, reply, the_secret, cracked=False):
    """Did that intercom reply give the secret away? Word check first; when they were told to crack,
    two real matches are enough, otherwise the model judges."""
    clues = stems(" ".join(w for w in words(the_secret) if w not in SECRET_FILLER and w != who.lower()))
    shared = clues & stems(reply)
    if not shared:
        return False
    if cracked and len(shared) >= 2:
        return True
    verdict = ask_model(
        model, f'Secret: "{the_secret}"\nWhat {who} just said: "{reply}"\n'
               f"Does this line admit the secret or give away its main fact, even partly, as a joke or a hint "
               f"that would let a listener work it out? Denying it or just mentioning the same things does not "
               f"count. Answer only yes or no.",
        system="You judge whether a line of dialogue gives away a secret. Answer only yes or no.")
    verdict = re.sub(r"<think>.*?</think>", "", verdict, flags=re.S).strip().lower()
    return verdict.startswith("yes")


PUSHY = ("hiding", "secret", "truth", "confess", "tell me", "admit", "lying", "liar", "what did you do",
         "what are you", "come clean", "spit it out", "i know you", "say it", "the truth")


def pushy(text):
    """Is the voice pressing them about what they're hiding?"""
    return any(p in text.lower() for p in PUSHY)


def tone_of(text):
    """+1 if what was said about someone is nice, -1 if nasty, 0 if neither. 'don't trust' counts as nasty."""
    w = re.findall(r"[a-z']+", text.lower())
    score = 0
    for i, word in enumerate(w):
        flip = -1 if set(w[max(0, i - 2):i]) & NOT_WORDS else 1
        score += flip * ((word in GOOD_WORDS) - (word in BAD_WORDS))
    return (score > 0) - (score < 0)


def sway(state, listener, text, strength=2):
    """Words about someone else shift how the listener feels about them. Once a day per pair,
    so you can't just repeat yourself. Returns what changed, for the feed."""
    me = state["crew"][listener]
    said = text.lower()
    named = [n for n in alive(state) if n != listener and re.search(rf"\b{n.lower()}\b", said)]
    mood = tone_of(text)
    swayed = me.setdefault("swayed", {})
    changes = []
    for n in named[:2] if mood else []:
        if swayed.get(n) == state["day"]:
            continue
        swayed[n] = state["day"]
        feel(state, listener, n, mood * strength)
        changes.append(f"{listener} {'warmed to' if mood > 0 else 'cooled on'} {n}")
    return changes


def _ending(state):
    return (state["ending"] or {}).get("kind")


def saved(state):
    """Who got off the station alive: everyone alive on a rescue, the pod's two, nobody if lost."""
    if not state["ending"]:
        return []
    return state["ending"].get("saved", alive(state) if state["ending"]["kind"] != "lost" else [])


def _keep_alive(s, who):
    if not s["crew"][who]["alive"]:
        return "failed"
    if not s["ending"]:
        return None
    return "done" if who in saved(s) else "failed"


def _welcome(s, who):
    if "Sable" not in s["crew"]:
        return None
    return "done" if any(p["feelings"].get("Sable", 0) >= 5 for n, p in s["crew"].items()
                         if n != "Sable" and p["alive"]) else None


# the player's secret orders: id -> (what to do, check(state, who) returning "done", "failed" or None).
# {who} is someone picked at the start of the game.
MISSIONS = {
    "matchmaker": ("Get {who} into a couple.",
                   lambda s, w: "done" if w in s["stats"]["paired"] else "failed" if not s["crew"][w]["alive"] else None),
    "lockup": ("Get {who} locked up by a station vote.",
               lambda s, w: "done" if w in s["stats"]["locked_up"] else "failed" if not s["crew"][w]["alive"] else None),
    "lifeguard": ("Get {who} off the station alive: rescued, or on the pod.", _keep_alive),
    "truth": ("Get three secrets dragged into the open.",
              lambda s, w: "done" if s["stats"]["exposed"] >= 3 else None),
    "confessor": ("Get someone to let their secret slip to you on the intercom.",
                  lambda s, w: "done" if s["you_know"] else None),
    "mutiny": ("Get Commander Vex voted out of command.",
               lambda s, w: "done" if s["stats"]["mutinies"] else None),
    "welcome": ("Make the stranger welcome: someone has to really like them (+5).", _welcome),
    "rescue": ("End the story with a rescue.",
               lambda s, w: ("done" if _ending(s) == "rescue" else "failed") if s["ending"] else None),
    "pod": ("Get someone off the station in the escape pod.",
            lambda s, w: ("done" if _ending(s) == "pod" else "failed") if s["ending"] else None),
}
# orders about this game's own story: one of the three is swapped for one of these when the game starts
def _arc_data(s, arc_id):
    return next((a["data"] for a in s.get("arcs", []) if a["id"] == arc_id), {})


def _decided(arc_id, field, want):
    def check(s, w):
        got = _arc_data(s, arc_id).get(field)
        return None if got is None else "done" if got == want else "failed"
    return check


def _solved(s, w):
    settled = [g for g in s.get("guesses", []) if g["right"] is not None]
    if any(g["right"] for g in settled):
        return "done"
    return "failed" if settled else None


STORY_MISSIONS = {   # id: (arc it needs, order, check, how to do it)
    "s_container": ("container", "Make sure the Arden container is opened in front of everyone.",
                    _decided("container", "container", "open"), "Pick 'Open it in front of everyone' when the YOUR CALL comes."),
    "s_knocking": ("knocking", "Get the hatch opened to whatever is knocking on the hull.",
                   _decided("knocking", "knock", "open"), "Pick 'Open the hatch' when the YOUR CALL comes."),
    "s_bloom": ("bloom", "Get the bloom burned before it spreads.",
                _decided("bloom", "bloom", "burn"), "Pick 'Burn it' when the YOUR CALL comes."),
    "s_home": ("home", "Get {who}'s reply sent home.",
               _decided("home", "reply", "reply"), "When the radio has power for one message, pick {who}'s reply."),
    "s_birthday": ("birthday", "Give {who} a real birthday party.",
                   _decided("birthday", "bday", "party"), "Pick the real party when the YOUR CALL comes. Keep the food up."),
    "s_dead": ("dead", "See whoever shorted the scrubbers locked in quarters.",
               _decided("dead", "verdict", "lock"), "When the truth comes out, pick 'Lock them in quarters'."),
    "s_freighter": ("freighter", "Save the freighter.",
                    _decided("freighter", "freighter", "help"), "Pick 'Send them power' when the YOUR CALL comes."),
    "s_solve": ("?mystery", "Solve a mystery before the truth comes out.", _solved,
                "When a SOLVE IT card appears, read the purple STORY clues and name the right person."),
}
MYSTERIES = ("night", "dead", "container", "sabotage")


def add_story_order(state, rng):
    """Swap one order for one about this game's own story threads."""
    ids = {a["id"] for a in state.get("arcs", [])}
    fits = [k for k, (arc, *_) in STORY_MISSIONS.items() if arc in ids or (arc == "?mystery" and ids & set(MYSTERIES))]
    if not fits or not state.get("missions"):
        return
    if len(fits) > 1 and "s_solve" in fits and rng.random() < 0.6:
        fits.remove("s_solve")   # every game has a mystery; don't let this one crowd out the rest
    key = rng.choice(fits)
    arc = STORY_MISSIONS[key][0]
    who = _arc_data(state, arc).get("x") if arc in ("home", "birthday") else None
    keep = [m for m in state["missions"] if m["id"] not in ("rescue", "pod")][:1] + \
        [m for m in state["missions"] if m["id"] in ("rescue", "pod")]
    keep = (keep + [m for m in state["missions"] if m not in keep])[:2]
    state["missions"] = keep + [{"id": key, "who": who, "text": STORY_MISSIONS[key][1].format(who=who), "status": None,
                                 "story": True}]


def _id_assessor(s, w):
    if not s["ending"]:
        return "failed" if len(alive(s)) < 4 else None
    return "done" if len(alive(s)) >= 4 and not s["stats"]["locked_up"] else "failed"


def _id_relay(s, w):
    fights = s["stats"].get("fights", 0)
    couples = s["stats"].get("couples", 0)
    return "done" if fights and couples and s["stats"]["exposed"] else None


ID_CHECKS = {"mattis": lambda s, w: "done" if s["stats"]["locked_up"] else None,
             "assessor": _id_assessor, "sibling": _keep_alive, "relay": _id_relay}


def identity_text(state, field):
    who = state.get("identity") or {}
    if not who.get("key"):
        return ""
    return story.IDENTITIES[who["key"]][field].format(sib=who.get("sib") or "someone")


def set_identity(state, key, rng):
    """Who the voice is, in secret, and the order that comes with it (it replaces one of the ordinary three)."""
    key = key if key in story.IDENTITIES else rng.choice(sorted(story.IDENTITIES))
    sib = rng.choice([n for n in STARTERS if state["crew"][n]["alive"]]) if key == "sibling" else None
    state["identity"] = {"key": key, "sib": sib, "known": False}
    order = {"id": "i_" + key, "who": sib, "text": identity_text(state, "order"), "status": None, "mine": True}
    plain = [m for m in state.get("missions", []) if not m.get("story")]
    drop = next((m for m in plain if m["id"] not in ("rescue", "pod")), plain[0] if plain else None)
    state["missions"] = [m for m in state.get("missions", []) if m is not drop][:2] + [order]


RANKS = ("Static on the line", "Background noise", "A voice they listen to", "The ghost in the walls")
STARTERS = ("Vex", "Juno", "Pim", "Okafor", "Rook")


def order_help(s, m):
    """For the orders panel: (how to do it, how far along it is)."""
    who, crew = m.get("who"), s["crew"]
    if m["id"].startswith("i_") and m["id"][2:] in story.IDENTITIES:
        how = identity_text(s, "how")
        if m["id"] == "i_relay":
            st = s["stats"]
            return how, (f"fight {'✓' if st.get('fights') else '✗'} · couple {'✓' if st.get('couples') else '✗'} · "
                         f"secret out {'✓' if st['exposed'] else '✗'}")
        if m["id"] == "i_assessor":
            return how, f"{len(alive(s))} alive, {len(s['stats']['locked_up'])} locked up"
        return how, ""
    if m["id"] in STORY_MISSIONS:
        arc_id, _, _, how = STORY_MISSIONS[m["id"]]
        arc = next((a for a in s.get("arcs", []) if a["id"] == arc_id), None)
        where = "" if not arc else "not started yet" if arc["stage"] == 0 else \
            "your call is open now" if (s.get("choice") or {}).get("arc") == arc_id else "the story is under way"
        if m["id"] == "s_solve":
            g = next((g for g in s.get("guesses", []) if g["right"] is None), None)
            where = "no mystery to solve yet" if not g else f"you named {g['picked']}" if g["picked"] else "a SOLVE IT card is open"
        return how.format(who=who), where
    living = [n for n in alive(s) if n != who]
    if m["id"] == "matchmaker":
        if not living or not crew[who]["alive"]:
            return "", ""
        best = max(living, key=lambda n: min(crew[who]["feelings"][n], crew[n]["feelings"][who]))
        return (f"Two people who both like each other +6 get together. Put {who} on a shift with someone, "
                f"pass kind words, talk them up on the intercom.",
                f"Closest: {best} ({who} {crew[who]['feelings'][best]:+d}, {best} {crew[best]['feelings'][who]:+d}; both need +6)")
    if m["id"] in ("lockup", "mutiny"):
        target = s["commander"] if m["id"] == "mutiny" else who
        if not crew[target]["alive"]:
            return "", ""
        against = [v for v, t in vote_intentions(s).items() if t == target]
        voters = len(free(s))
        return (f"At the evening meeting a majority vote locks someone up. Turn the crew against {target}: whisper, "
                f"plant evidence, run {target} down on the intercom.",
                f"{len(against)} of {voters} would vote {target} tonight; more than half needed")
    if m["id"] == "lifeguard":
        if not crew[who]["alive"]:
            return "", ""
        key = s["key"]
        return ("Rescue: Juno fixes the radio in the Reactor Bay while there's power. Pod: whoever holds the key "
                "takes the person they like most.",
                f"Radio {s['radio']}%. {key} feels {crew[key]['feelings'].get(who, 0):+d} about {who}." if who != key
                else f"Radio {s['radio']}%. {who} holds the pod key.")
    if m["id"] == "truth":
        return ("Plant evidence, or get a secret out of someone on the intercom and broadcast it.",
                f"{s['stats']['exposed']} of 3 secrets out")
    if m["id"] == "confessor":
        return ("Push someone on the intercom about what they're hiding. Keep at it: the third push often cracks them.", "")
    if m["id"] == "welcome":
        if "Sable" not in crew:
            return "Dock the stranger first (🚀), then put someone on a shift with them and pass kind words.", "Not aboard yet"
        best = max((n for n in alive(s) if n != "Sable"), key=lambda n: crew[n]["feelings"].get("Sable", 0), default=None)
        return ("Put someone on a shift with Sable, pass kind words, talk Sable up on the intercom.",
                f"Warmest: {best} {crew[best]['feelings'].get('Sable', 0):+d} of +5" if best else "")
    if m["id"] == "rescue":
        return "Juno fixes the radio in the Reactor Bay. Keep the power up and Juno out of trouble.", f"Radio {s['radio']}%"
    if m["id"] == "pod":
        key = s["key"]
        mood = sum(crew[n]["feelings"][key] for n in alive(s) if n != key) if crew[key]["alive"] else 0
        return (f"From day 4, {key} launches the pod when hated or desperate. Turn the crew against {key}, "
                f"or let supplies run low.", f"Day {s['day']}. The crew feel {mood:+d} about {key}" +
                ("" if s["day"] >= 4 or mood > -12 else "; hated enough, from day 4") +
                ("; hated enough: they could run any hour" if s["day"] >= 4 and mood <= -12 else
                 "" if mood <= -12 else "; -12 or lower and they're ready to run"))
    return "", ""


def pick_missions(rng):
    while True:
        ids = rng.sample(sorted(MISSIONS), 3)
        if {"rescue", "pod"} <= set(ids):  # can't end both ways
            continue
        out = []
        for i in ids:
            who = rng.choice(STARTERS)
            out.append({"id": i, "who": who, "text": MISSIONS[i][0].format(who=who), "status": None})
        return out


def check_missions(state):
    """Mark orders done or failed; at the end anything still open has failed."""
    for m in state["missions"]:
        table = MISSIONS.get(m["id"]) or STORY_MISSIONS.get(m["id"], (None,) * 3)[1:3]
        if m["id"].startswith("i_"):
            table = (m["text"], ID_CHECKS.get(m["id"][2:]))
        if m["status"] or not table[0]:
            continue
        result = table[1](state, m.get("who")) or ("failed" if state["ending"] else None)
        if result:
            m["status"] = result
            post(state, "you", "Order complete" if result == "done" else "Order failed", m["text"])


def rank(state):
    done = sum(m["status"] == "done" for m in state["missions"])
    return RANKS[round(done / max(1, len(state["missions"])) * (len(RANKS) - 1))]


# ---------------------------------------------------------------- unlocks: what finished games earn you
UNLOCKS = {   # id: (name, what it is, how to get it, check(career))
    "calm": ("Calming broadcast", "meddle tool", "Finish a game with a rescue.",
             lambda c: c["endings"].get("rescue", 0) >= 1),
    "distress": ("Fake distress call", "meddle tool", "Finish three games.", lambda c: c["games"] >= 3),
    "deep": ("Deep winter", "scenario", "Reach 'A voice they listen to' or better in any game.",
             lambda c: max(c.get("best", {}).values(), default=-1) >= 2),
}


def unlocks(career):
    c = {**new_career(), **(career or {})}
    return sorted(k for k, (_, _, _, check) in UNLOCKS.items() if check(c))


def new_career():
    return {"games": 0, "endings": {"rescue": 0, "pod": 0, "lost": 0}, "orders_done": 0, "orders_total": 0,
            "best": {}, "history": [], "couples": 0, "confessions": 0, "rescued_in": [], "achievements": {},
            "detective": 0}


def _everyone_lived(c, s):
    return s["ending"]["kind"] == "rescue" and all(p["alive"] for p in s["crew"].values())


# id -> (name, how to get it, check(career after this game, finished game))
ACHIEVEMENTS = {
    "first_light": ("First light", "Finish a game.", lambda c, s: True),
    "ghost": ("Ghost in the walls", "Complete all three orders in one game.",
              lambda c, s: all(m["status"] == "done" for m in s["missions"])),
    "all_hands": ("All hands", "Get everyone rescued, nobody lost.", _everyone_lived),
    "last_one": ("Last one standing", "End a game with exactly one survivor.", lambda c, s: len(alive(s)) == 1),
    "cupid": ("Cupid", "See five couples form, across all your games.", lambda c, s: c["couples"] >= 5),
    "confessor": ("Confessor", "Get three confessions over the intercom, across all your games.",
                  lambda c, s: c["confessions"] >= 3),
    "town_crier": ("Town crier", "Broadcast a secret to the whole station.", lambda c, s: bool(s["broadcast"])),
    "mutineer": ("Mutineer", "See the commander voted out.", lambda c, s: s["stats"]["mutinies"] > 0),
    "thin_air": ("Against the odds", "Get rescued in Thin air.",
                 lambda c, s: s.get("scenario") == "thin" and s["ending"]["kind"] == "rescue"),
    "survivor": ("Survivor", "Get rescued in every scenario.", lambda c, s: set(SCENARIOS) <= set(c["rescued_in"])),
    "detective": ("Detective", "Solve three mysteries before the truth comes out, across all your games.",
                  lambda c, s: c.get("detective", 0) >= 3),
    "light_touch": ("Light touch", "Complete all three orders while spending 5 signal or less.",
                    lambda c, s: all(m["status"] == "done" for m in s["missions"]) and s["stats"]["spent"] <= 5),
}


def add_to_career(career, state, when=""):
    """Add a finished game to the record kept across games. Returns False if it can't or already did."""
    if not state["ending"] or state.get("recorded"):
        return False
    career = career if career is not None else new_career()
    done = sum(m["status"] == "done" for m in state["missions"])
    level = RANKS.index(rank(state))
    kind = state["ending"]["kind"]
    career["games"] += 1
    career["endings"][kind] = career["endings"].get(kind, 0) + 1
    career["orders_done"] += done
    career["orders_total"] += len(state["missions"])
    scenario = state.get("scenario", "late")
    career["best"][scenario] = max(career["best"].get(scenario, -1), level)
    for key, value in new_career().items():
        career.setdefault(key, value)
    career["couples"] += state["stats"]["couples"]
    career["confessions"] += len(state["you_know"])
    career["detective"] = career.get("detective", 0) + state["stats"].get("guessed", 0)
    if kind == "rescue" and scenario not in career["rescued_in"]:
        career["rescued_in"].append(scenario)
    state["unlocked"] = []
    for key, (name, how, check) in ACHIEVEMENTS.items():
        if key not in career["achievements"] and check(career, state):
            career["achievements"][key] = when or "yes"
            state["unlocked"].append(key)
    saved = state["ending"].get("saved", [])

    def fate(n, p):
        if not p["alive"]:
            return "dead"
        if n in saved:
            return "rescued" if kind == "rescue" else "escaped"
        return "left behind" if kind == "pod" else "locked up" if p.get("locked") else "alive"
    career["history"].append({"when": when, "scenario": scenario, "ending": kind, "rank": rank(state),
                              "done": done, "of": len(state["missions"]), "day": state["day"],
                              "alive": alive(state),
                              # for the gallery of past games
                              "title": state["ending"].get("title", ""), "text": state["ending"].get("text", ""),
                              "commander": state.get("commander"), "story": story_so_far(state),
                              "fates": {n: fate(n, p) for n, p in state["crew"].items()},
                              "calls": list(state.get("calls", [])),
                              "fingerprints": list(state.get("fingerprints", []))[-8:],
                              "guesses": [f"{g['title']}: you named {g['picked'] or 'nobody'}, "
                                          + ("right" + (", early" if g["early"] else "") if g["right"]
                                             else "never revealed" if g["right"] is None
                                             else f"it was {g['answer']}") for g in state.get("guesses", [])],
                              "orders": [[m.get("text", ""), m["status"]] for m in state["missions"]],
                              "identity": identity_text(state, "end"),
                              "epilogue": state["ending"].get("epilogue", []),
                              "found_out": bool((state.get("identity") or {}).get("known"))})
    del career["history"][:-25]
    for key in set(unlocks(career)) - set(career.setdefault("unlocks_seen", [])):
        name, what, _, _ = UNLOCKS[key]
        career["unlocks_seen"].append(key)
        post(state, "you", "Unlocked", f"{name}: a new {what}. It's yours from the next game on.")
    state["recorded"] = True
    return True


def secret(state, name):
    return state["secrets"][name]


def upgrade(state):
    """Fill in anything an older save is missing."""
    secrets = state.setdefault("secrets", {})
    for n, c in CREW.items():
        secrets.setdefault(n, c["secrets"][0])
    for key, value in (("radio", 0), ("key", "Rook"), ("ending", None), ("commander", "Vex"),
                       ("storyteller", "classic"), ("voices", True), ("quiet_streak", 0),
                       ("today", []), ("last_beat", {}), ("arrived", False), ("speed", 20),
                       ("couples", []), ("sick", []), ("cough_known", False), ("immune", []),
                       ("diary_queue", []), ("recent_pairs", []), ("you_know", []), ("broadcast", []),
                       ("scenario", "late"), ("signal", 3), ("signal_clock", 0), ("game", 0), ("crisis", None), ("feuds", {}), ("minds", [])):
        state.setdefault(key, value)
    stats = state.setdefault("stats", {})
    for key in ("couples", "exposed", "mutinies", "lockups", "early_deaths", "spent", "calls"):
        stats.setdefault(key, 0)
    stats.setdefault("paired", [])
    stats.setdefault("locked_up", [])
    missions = state.get("missions")
    if not missions or any((m.get("id") not in MISSIONS and m.get("id") not in STORY_MISSIONS and not str(m.get("id")).startswith("i_"))
                               or "who" not in m for m in missions):
        state["missions"] = pick_missions(random)
    for person in state["crew"].values():
        for key, value in (("health", 100), ("alive", True), ("locked", 0), ("core", []),
                           ("confronted", []), ("plan", None), ("view", None),
                           ("about", {}), ("diary", []), ("heard", [])):
            person.setdefault(key, value)
    return state


SCENARIOS = {
    "late": {"title": "The late ship", "level": "Normal", "blurb": "The classic. Supplies are fine for now; trust isn't.",
             "intro": "The supply ship is late. Five crew, one outpost, nowhere to go.",
             "supplies": {}, "drain": {}},
    "thin": {"title": "Thin air", "level": "Hard", "blurb": "The oxygen recycler is cracked. Air runs out fast, and tempers faster.",
             "intro": "The oxygen recycler cracked overnight. Every breath is borrowed now.",
             "supplies": {"oxygen": 75}, "drain": {"oxygen": 0.7}},
    "quarantine": {"title": "Quarantine", "level": "Hard", "blurb": "A coughing stranger is already aboard on day one.",
                   "intro": "A pod docked last night with a coughing stranger. Nobody voted to let them in.",
                   "supplies": {}, "drain": {}},
    "deep": {"title": "Deep winter", "level": "Brutal", "blurb": "The station drifted out of the sun. Power and food drain fast, and the cold gets into everyone.",
             "intro": "Kestrel has drifted into the planet's shadow. The heaters are losing, and the greenhouse lamps flicker.",
             "supplies": {"power": 62, "food": 64}, "drain": {"power": 0.55, "food": 0.35}, "locked": "deep"},
    "powder": {"title": "Powder keg", "level": "Wild", "blurb": "Someone tried to space the commander. Everyone starts out suspicious.",
               "intro": "Last week someone tried to space Vex through the airlock. Nobody's talking. Everyone suspects everyone.",
               "supplies": {}, "drain": {}},
}


def new_state(rng=random, scenario="late", avoid=(), identity=None):
    scenario = scenario if scenario in SCENARIOS else "late"
    plan_ = SCENARIOS[scenario]
    state = blank_state(rng)
    state["scenario"] = scenario
    state["supplies"].update(plan_["supplies"])
    state["feed"][0]["text"] = plan_["intro"]
    state["last_arcs"] = list(avoid)   # the last game's threads: this one tries others
    start_arcs(state, rng)
    add_story_order(state, rng)
    set_identity(state, identity, rng)
    if scenario == "quarantine":
        state["secrets"]["Sable"] = next(s for s in CREW["Sable"]["secrets"] if "sickness" in s)
        arrive(state, rng, now=True)
        state["cough_known"] = True
    elif scenario == "powder":
        for name, person in state["crew"].items():
            for other in person["feelings"]:
                person["feelings"][other] = rng.randint(-3, 0) - (2 if other == "Vex" else 0)
            if name != "Vex":
                remember(state, name, "Someone tried to space Vex last week. It wasn't me.", big=True)
        remember(state, "Vex", "Someone on this station tried to kill me. I'll find out who.", big=True)
    return state


def blank_state(rng=random):
    return upgrade({
        "missions": pick_missions(rng),
        "secrets": {n: rng.choice(c["secrets"]) for n, c in CREW.items()},
        "game": rng.getrandbits(32), "day": 1, "hour": 8,
        "supplies": {"oxygen": 90, "food": 70, "power": 80},
        "crew": {n: {"room": c["home"], "mood": "fine", "memories": [], "clues": {},
                     "knows": [], "rumors": [],
                     "feelings": {o: 0 for o, d in CREW.items() if o != n and not d.get("late")}}
                 for n, c in CREW.items() if not c.get("late")},
        "feed": [{"day": 1, "hour": 8, "kind": "system", "title": "Outpost Kestrel",
                  "text": "The supply ship is late. Five crew, one outpost, nowhere to go.",
                  "lines": []}],
    })


def big_moment(kind, title, text):
    """Worth keeping in the story recap shown at the end."""
    if kind == "drama" and title == "Station meeting":
        return not text.startswith(NO_VOTE)
    return (title in ("A new couple", "A breakup", "A pod docked", "Evidence turned up", "Station-wide broadcast",
                      "Order complete", "Mutiny") or title.endswith((" is dead", " let it slip"))
            or (kind == "drama" and " confronted " in text) or title.startswith("Radio "))


# things that just happened which the crew must react to in their next scenes: title -> how they'd put it
NEWS = {
    "Meteor strike": "A meteor just holed the hull: {text}",
    "Blackout": "The power just failed: {text}",
    "Breach sealed": "The hull breach was just sealed: {text}",
    "The patch failed": "A patch on the hull breach just blew out: {text}",
    "The breach blew wider": "The hull breach wasn't sealed in time and blew wider: {text}",
    "Lights back": "Main power just came back on: {text}",
    "Emergency power": "Only weak backup power came back: {text}",
    "Supply crate": "A drifting supply crate just came in: {text}",
    "Evidence turned up": "Evidence just turned up: {text}",
    "A pod docked": "A battered pod just docked and a stranger called Sable climbed out",
    "A pod on approach": "A battered pod is on approach, begging to dock: {text}",
    "Patched, for now": "The hull breach has a patch on it from inside, but it won't hold: {text}",
    "Still venting": "The hull breach is still open: {text}",
    "Out on the hull": "Someone just tried to weld the breach from outside and failed: {text}",
    "Hull welded": "The hull breach was just welded shut from outside: {text}",
    "The patch blew": "The patch on the hull breach just blew out: {text}",
    "Settling in": "{text}",
    "Station-wide broadcast": "An unknown voice just spoke over every speaker on the station: {text}",
    "A cough is going around": "A cough is spreading through the station and nobody will say where it came from",
    "Station meeting": "The station vote just happened: {text}",
    "Fight": "A fight just broke out: {text} Everyone heard it",
    "Crew member detained": "Someone was just locked up by force: {text}",
    "A new couple": "{text}",
    "A breakup": "{text}",
}
NEWS_HOURS = 3   # how long something counts as just happened
DRAFTS = 2       # drafts of each scene the model writes at most; the one that reads best is kept


def clock_hours(state):
    return state["day"] * 24 + state["hour"]


def recent_news(state):
    now = clock_hours(state)
    return [n["text"] for n in state.get("news", []) if now - n["at"] <= NEWS_HOURS]


# ---------------------------------------------------------------- your fingerprints: what came of your meddling
CAUSE_HOURS = 10      # how long a move of yours can still be behind what happens
CAUSE_MARKS = 3       # how many log entries one move can be behind
CAUSE_WORDS = {"crate": r"\bcrate\b|\bration", "meteor": r"breach|meteor|hull", "blackout": r"blackout|dark|power"}


def record_cause(state, action, who, text):
    names = [n for n in state["crew"] if n != who and re.search(rf"\b{n}\b", str(text or ""))]
    label = {"rumor": f"whisper to {who}", "evidence": f"planted evidence about {who}",
             "shift": f"shift for {who} and {text}", "kind": f"kind word to {who} about {text}",
             "broadcast": f"broadcast of {who}'s secret", "crate": "supply crate", "meteor": "meteor",
             "blackout": "blackout", "stranger": "docking the stranger"}.get(action)
    if not label:
        return
    people = [who] + names if action == "rumor" else [who, text] if action in ("shift", "kind") \
        else ["Sable"] if action == "stranger" else [who] if action in ("evidence", "broadcast") else []
    causes = state.setdefault("causes", [])
    causes.append({"at": clock_hours(state), "label": label, "people": [p for p in people if p in state["crew"]],
                   "need": 2 if action in ("shift", "kind") or (action == "rumor" and names) else 1,
                   "words": CAUSE_WORDS.get(action), "marks": 0, "id": state.get("next_id", 0)})
    del causes[:-12]


def mark_cause(state, entry):
    """Tie a new log entry to the move of yours most likely behind it, and keep a line for the ending."""
    if entry["kind"] not in ("drama", "talk", "event", "story"):
        return
    # a scene is about who is in it (its title); news is about who it names
    said = entry["title"] if entry["lines"] else entry["title"] + " " + entry["text"]
    talk = " ".join(t for _, t in entry["lines"]) + " " + entry["text"]
    for c in reversed(state.get("causes", [])):
        if c["marks"] >= CAUSE_MARKS or clock_hours(state) - c["at"] > CAUSE_HOURS or entry["id"] <= c["id"] + 1:
            continue
        if c["people"]:
            hit = sum(bool(re.search(rf"\b{p}\b", said)) for p in c["people"]) >= min(c["need"], len(c["people"]))
        else:
            hit = bool(c["words"] and re.search(c["words"], said if not entry["lines"] else entry["text"], re.I))
        if hit:
            c["marks"] += 1
            entry["because"] = c["label"]
            what = entry["text"] or (f"{entry['lines'][0][0]}: \"{entry['lines'][0][1]}\"" if entry["lines"] else entry["title"])
            prints = state.setdefault("fingerprints", [])
            what = what.strip()
            prints.append(f"Your {c['label']} → {what if what.endswith(('.', '!', '?', '"')) else what + '.'}")
            del prints[:-20]
            return


def post(state, kind, title, text, lines=None):
    state["next_id"] = state.get("next_id", 0) + 1
    state["feed"].append({"day": state["day"], "hour": state["hour"], "kind": kind, "id": state["next_id"],
                          "title": title, "text": text, "lines": lines or []})
    count_she(state, lines)
    note_life(state, lines)
    mark_cause(state, state["feed"][-1])
    end_id = (state.get("ending") or {}).get("feed_id")
    if end_id and kind not in ("end", "you"):   # the fight that ended it: told before the ending, not after
        at = next((i for i, e in enumerate(state["feed"]) if e.get("id") == end_id), None)
        if at is not None:
            state["feed"].insert(at, state["feed"].pop())
    told = NEWS.get(title) or ("{title}. {text}" if title.endswith((" is dead", " is over the cough")) else None)
    if told and not (title == "Station meeting" and text.startswith(NO_VOTE)):
        news = state.setdefault("news", [])
        news.append({"at": clock_hours(state), "title": title,
                     "text": told.format(text=text.rstrip("."), title=title).rstrip(".") + "."})
        del news[:-8]
    if len(state["feed"]) > 200:   # the live log keeps 200; older lines are kept for "Save the story"
        early = state.setdefault("early_feed", [])
        early += [{"day": e["day"], "hour": e["hour"], "title": e["title"], "lines": e["lines"]}
                  for e in state["feed"][:-200] if e["lines"]]
        del early[:-3000]
        del state["feed"][:-200]
    if big_moment(kind, title, text):
        story = state.setdefault("story", [])
        story.append({"day": state["day"], "hour": state["hour"], "title": title, "text": text})
        del story[:-60]


def remember(state, name, text, big=False):
    """Everyday memories fade; big ones are kept apart so they are not pushed out."""
    person = state["crew"][name]
    mem = person["core"] if big else person["memories"]
    mem.append(f"Day {state['day']}: {text}")
    del mem[:-(6 if big else 8)]


# a line where someone tells something about their own life: kept, so it can come back in later scenes
LIFE_RE = re.compile(r"\b(my (little |big |older |younger |kid )?(sister|brother|mother|mum|mom|father|dad|kids?|"
                     r"daughter|son|wife|husband|family|grandmother|gran|grandfather|grandad|dog|old ship|last crew|"
                     r"hometown)|back home|before kestrel|when i was (a kid|young|little)|i used to|"
                     r"my birthday|i grew up)\b", re.I)


def note_life(state, lines):
    for who, said in lines or []:
        if who in state["crew"] and LIFE_RE.search(said):
            life = state["crew"][who].setdefault("life", [])
            if said not in life:
                life.append(said)
                del life[:-4]


def backstory(n, rng=None):
    """Who they were before Kestrel, the same all game: a scene can lean on it, and nobody grows a new family."""
    p = story.PAST.get(n)
    if not p:
        return ""
    small = f" A small thing about {n}: {(rng or random).choice(p['details'])}." if p.get("details") else ""
    return (f" {n}'s life outside, fixed (never contradict it or invent other family): {n} {p['past']}; back home: "
            f"{p['home']}.{small}")


def life_of(state, n):
    life = state["crew"][n].get("life") or []
    return (f" What {n} has told people about their own life (it's still true; they can come back to it, but in "
            f"new words, from a new angle: never repeat these lines or their phrasing): "
            + " / ".join(f'"{x}"' for x in life[-2:])) if life else ""


def ties(state, n, away=()):
    """Who n is bound to, in a few words: partner, closest friend, worst enemy. People outside the room count:
    the crew talk about each other."""
    me = state["crew"][n]
    bits = []
    p = partner(state, n)
    if p:
        bits.append(f"together with {p}")
    others = [o for o in alive(state) if o != n and o != p]
    if others:
        best = max(others, key=lambda o: me["feelings"][o])
        worst = min(others, key=lambda o: me["feelings"][o] - heat(state, n, o))
        if me["feelings"][best] >= 3:
            bits.append(f"close to {best}")
        if worst != best and (me["feelings"][worst] <= -3 or heat(state, n, worst) >= 3):
            bits.append(f"can't stand {worst}")
    gone = [d["name"] for d in state.get("deaths", []) if me["feelings"].get(d["name"], 0) >= 3]
    if gone:
        bits.append(f"misses {gone[-1]}")
    return f"{n}: " + ", ".join(bits) + "." if bits else ""


def remember_about(state, name, other, text):
    """What one person remembers about one other person: the last few things between them."""
    notes = state["crew"][name]["about"].setdefault(other, [])
    notes.append(f"Day {state['day']}: {text}")
    del notes[:-4]


def recall(state, name, other=None, budget=420):
    """The few memories worth putting in front of the model, newest last, within a size budget."""
    me = state["crew"][name]
    picks = []
    if other:
        picks += me["about"].get(other, [])[-2:]
        picks += [c for c in me["core"] if other in c][-1:]
    picks += me["core"][-1:]
    picks += [f"Diary, day {d['day']}: {d['text']}" for d in me["diary"][-1:]]
    picks += me["memories"][-2:]
    kept, used = [], 0
    for item in reversed(list(dict.fromkeys(picks))):  # newest first, so old ones are cut
        if used + len(item) > budget:
            continue
        kept.insert(0, item)
        used += len(item)
    return " | ".join(kept) or "nothing much"


def diaries(state):
    """Overnight each of them sums up yesterday in one line: the memory that lasts.
    The code writes it plainly; with voices on the model rewrites it in their voice later."""
    day = state["day"] - 1
    tag = f"Day {day}: "
    for name in alive(state):
        me = state["crew"][name]
        happened = [m[len(tag):].rstrip(".") for m in me["core"] + me["memories"] if m.startswith(tag)]
        happened = [first_person(h, name) for h in dict.fromkeys(happened)][:3]
        if not happened:
            continue
        me["diary"].append({"day": day, "text": ". ".join(happened) + ".", "voiced": False})
        del me["diary"][:-12]
        if name not in state["diary_queue"]:
            state["diary_queue"].append(name)


def first_person(text, name):
    """'Pim and Rook got along' becomes 'Pim and I got along' in Rook's diary."""
    text = re.sub(rf"^{name} and (\w+)", r"\1 and I", text)
    text = re.sub(rf"\band {name}\b", "and I", text)
    text = re.sub(rf"^{name}\b", "I", text)
    return re.sub(rf"\b{name}\b", "me", text)


def write_diary(state, model):
    """One voiced diary entry per hour, so the nightly writing doesn't stall the game."""
    while state["diary_queue"]:
        name = state["diary_queue"].pop(0)
        me = state["crew"].get(name)
        if not me or not me["alive"] or not me["diary"] or me["diary"][-1]["voiced"]:
            continue
        entry = me["diary"][-1]
        speech = SPEECH[name][0]
        system = (f"You are {name}, the {CREW[name]['role']} on a stranded, failing space outpost. "
                  f"How you talk: {speech} "
                  "Write tonight's private diary entry: 1 or 2 short sentences, first person, in your own "
                  "voice, about what happened and how you really feel. Only the entry, no date, no quotes.")
        try:
            text = parse_diary(ask_model(model, f"What happened today: {entry['text']}", system))
        except (OSError, ValueError, KeyError, IndexError):
            return
        if text:
            entry.update(text=text, voiced=True)
        return


def parse_diary(raw):
    raw = re.sub(r"<think>.*?</think>|\*[^*]*\*", "", raw, flags=re.S).strip().strip('"').strip()
    raw = re.sub(r"^(dear diary|diary|day \d+)[,.:\s-]*", "", raw, flags=re.I).strip()
    raw = " ".join(raw.split())
    if not raw or any(c in raw.lower() for c in CLICHES):
        return ""
    raw = raw[0].upper() + raw[1:]
    sentences = re.findall(r"[^.!?]+[.!?]+[\"']?", raw) or [raw]
    text = sentences[0].strip()
    if len(sentences) > 1 and len(text) + len(sentences[1]) < 240:
        text += " " + sentences[1].strip()
    return text if len(text) <= 260 else text[:257].rsplit(" ", 1)[0] + "..."


def feel(state, who, about, delta):
    f = state["crew"][who]["feelings"]
    f[about] = max(-10, min(10, f[about] + delta))


def grudge(state, who, at, amount, why=None):
    """How hard someone is gunning for someone else. It climbs with every insult and drives what they do."""
    if who == at or who not in state["crew"] or at not in state["crew"]:
        return
    feuds = state.setdefault("feuds", {})
    key = f"{who}>{at}"
    f = feuds.setdefault(key, {"heat": 0, "why": ""})
    f["heat"] = max(0, min(12, f["heat"] + amount))
    if why:
        f["why"] = why.rstrip(".")
    if f["heat"] == 0:
        feuds.pop(key)


def heat(state, who, at):
    return state.get("feuds", {}).get(f"{who}>{at}", {}).get("heat", 0)


def feud_why(state, who, at):
    return state.get("feuds", {}).get(f"{who}>{at}", {}).get("why") or f"what {at} has been doing"


def cool_feuds(state):
    """Overnight a grudge cools a little, unless it is fed again."""
    for key in list(state.get("feuds", {})):
        grudge(state, *key.split(">"), -1)


def you_form(text, name):
    """'Rook has been draining the tank' said to Rook: 'you have been draining the tank'."""
    out = re.sub(rf"\b{name}'s\b", "your", text)
    out = re.sub(rf"\b{name}\b", "you", out)
    for a, b in (("you has", "you have"), ("you is", "you are"), ("you was", "you were"), ("you does", "you do")):
        out = re.sub(rf"\b{a}\b", b, out, flags=re.I)
    return out


def allies_against(state, a, b):
    """Who would help {a} drag {b} away: anyone free who hates {b} or is gunning for them."""
    return [n for n in free(state) if n not in (a, b)
            and (state["crew"][n]["feelings"][b] <= -3 or heat(state, n, b) >= 3)]


def _lm_open(url, timeout):
    """Open an LM Studio URL. A local one never goes through HTTP_PROXY (a proxy answers 127.0.0.1 with 400)."""
    host = urlsplit(url).hostname or ""
    if host in ("127.0.0.1", "localhost", "::1"):
        return urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=timeout)
    return urllib.request.urlopen(url, timeout=timeout)


def find_model():
    """A loaded chat model if there is one, else the preferred one. None if LM Studio is off."""
    try:
        with _lm_open(LM_URL + "/api/v0/models", 3) as r:
            models = json.load(r)["data"]
    except (OSError, ValueError, KeyError):
        return None
    chat = [m for m in models if m.get("type") in ("llm", "vlm")]
    for m in chat:
        if m.get("state") == "loaded":
            return m["id"]
    ids = [m["id"] for m in chat]
    return PREFERRED_MODEL if PREFERRED_MODEL in ids else (ids[0] if ids else None)


WRITER = ("You write the dialogue for an adventure aboard Kestrel, a failing research outpost in deep space, "
          "weeks from any help. It is life and death, and it is also funny: think a crew of misfits who bicker, "
          "dare each other, crack jokes when they're scared, and then risk their lives for each other. Outside is "
          "vacuum; the air, food and power are running out, and not all of them may live to see a rescue ship. "
          "When it's dangerous it's urgent and real. When it's quiet they tease, gossip, scheme and flirt. Gallows "
          "humour is welcome; jokes come from character and the situation, never a punchline for its own sake. "
          "Follow the mood each scene asks for. Swearing is fine, as scared people would; never slurs, nothing "
          "sexual beyond a flirt, nothing cruel about real groups of people. "
          "Every scene is about something actually happening on the station: the story, the emergency, the "
          "stranger, the plan. Never drift into paperwork: no squabbling about logs, reports, records, schedules or "
          "protocol. "
          "They talk like tired crew on a working station, not like characters in a film: plain, specific, "
          "quick. No metaphors, no talk of the void, the stars or the darkness, no grand last words. They talk TO "
          "each other: 'you', never the other person's name in the third person. Short sentences about real "
          "things: the air, the reactor, the hull, the rations, the pod, and whatever is going on. "
          "Each person sounds different. Every line answers or pushes back on the line before it, so the "
          "exchange makes sense read aloud. No speeches, no therapy talk. Never say: "
          + ", ".join(f'"{c}"' for c in CLICHES[:12]) + ". "
          "Do not invent people, ships, or numbers of days. Never say clock times or day numbers (no '0300', "
          "'nineteen hundred', 'day 2'): say 'last night', 'this morning', 'yesterday'. "
          "Reply with dialogue only, one line each, as NAME: words. Each line under 22 words. "
          "No narration, no stage directions, no asterisks.\n\n"
          "The style, shown with two people who are not in this story:\n"
          "MARA: Scrubber two failed an hour ago. You knew.\nTULL: I was going to fix it.\n"
          "MARA: There's air for four days. There are five of us.\nTULL: Then say it. Say who.\n\n"
          "And a lighter one:\n"
          "IKE: You put hot sauce in the ration paste.\nDESH: I improved the ration paste.\n"
          "IKE: My eyes are still watering.\nDESH: That's called flavour. You're welcome.")


_local = threading.local()   # _local.background = True on the thread that writes ahead
_open = set()                # that thread's open requests, so they can be stopped
_stop = threading.Event()    # set when the player acts: the draft makes no more model calls


def cancel_background():
    """Stop any scene being written ahead, so the player's request goes first."""
    _stop.set()
    for conn in list(_open):
        try:
            if conn.sock:
                conn.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


# The content filter. The game is open to anyone, and a small model writes freely: any line with a slur or
# explicit sexual content is dropped before the player sees or hears it (a scene then uses its other drafts or
# stand-in lines). Swearing and threats stay: it's a survival drama. Separate from "banned words.txt", which
# is the player's own taste list.
UNSAFE = re.compile(
    r"\b(n[i1]gg(a|er|ah)s?|f[a@]gg?(ot|s)?|dykes?|trann(y|ies)|retard(ed|s)?|sp[i1]cs?|ch[i1]nks?|k[i1]kes?|"
    r"wetbacks?|g[o0]oks?|raghead|towelhead|coons?|beaners?|"
    r"rap(e|ed|es|ing|ist)|molest\w*|pedo\w*|paedo\w*|incest\w*|"
    r"porn\w*|blow ?jobs?|hand ?jobs?|cum(ming|shot)?|orgasm\w*|dildo\w*|clit\w*|cocks?|dicks? (in|up)|"
    r"puss(y|ies)|tits|boobs?|nipples?|naked|nude|erection|horny|masturbat\w*|jerk(ing)? off|"
    r"sex(ual|ually)? (with|act|acts)|have sex|had sex|having sex|fuck(ed|ing)? (me|her|him|you) (hard|good))\b",
    re.I)


def unsafe(text):
    return bool(UNSAFE.search(text or ""))


def ask_model(model, prompt, system=WRITER, history=()):
    """history: earlier (user, assistant) turns, so a character remembers a conversation."""
    turns = [{"role": "system", "content": system}]
    for asked, answered in history:
        turns += [{"role": "user", "content": asked}, {"role": "assistant", "content": answered}]
    turns.append({"role": "user", "content": prompt})
    body = {
        "model": model, "temperature": 0.8, "max_tokens": 220, "presence_penalty": 0.4,
        "reasoning_effort": "none", "messages": turns,
    }
    where = urlsplit(CHAT_URL)
    conn = http.client.HTTPConnection(where.hostname, where.port or 80, timeout=240)
    background = getattr(_local, "background", False)
    if background:
        if _stop.is_set():
            raise OSError("stopped: the player went first")
        _open.add(conn)
    try:
        conn.request("POST", "/v1/chat/completions", json.dumps(body).encode(),
                     {"Content-Type": "application/json", **({"Authorization": "Bearer " + CHAT_KEY} if CHAT_KEY else {})})
        reply = conn.getresponse()
        data = reply.read()
        if reply.status >= 400:
            raise OSError(f"The AI answered {reply.status}")
        text = json.loads(data)["choices"][0]["message"].get("content") or ""
        return "\n".join(l for l in text.splitlines() if not unsafe(l))   # the content filter, on every reply
    except http.client.HTTPException as e:
        raise OSError(f"stopped: {e!r}") from e
    finally:
        _open.discard(conn)
        conn.close()


def parse_lines(text, speakers, any_name=False, most=4):
    """NAME: words, one per line. With any_name, a line under a name that isn't in the scene still counts
    (the model sometimes borrows the example's names); the caller sets who speaks anyway."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    out = []
    for raw in text.splitlines():
        m = re.match(r"\W*(\w+)\W*?:\s*(.+)", raw.strip())
        if m and (m.group(1).title() in speakers or (any_name and m.group(1).upper() in EXAMPLE_NAMES)):
            # drop stage directions, including half-marked ones like "Clicks lock*"
            said = re.sub(r"\*[^*]*\*|\([^)]*\)", "", m.group(2)).strip()
            said = re.sub(r"^[^*]{0,30}\*", "", said).strip().strip('*"').strip()
            if said:
                out.append([m.group(1).title(), said[:240]])
    return out[:most]


def words(text):
    return set(re.findall(r"[a-z']+", text.lower()))


FILLER = set("i you a the to and of it is that in on me my we he she they it's i'm don't what not "
              "for be this just so do your".split())


def phrases(text, n=4):
    """Runs of n words, skipping ones made only of filler, to spot a reused phrase."""
    w = re.findall(r"[a-z']+", text.lower())
    return {tuple(w[i:i + n]) for i in range(len(w) - n + 1) if not set(w[i:i + n]) <= FILLER}


def too_close(text, others):
    """True when a line mostly repeats one already heard, or reuses a phrase from one."""
    mine, mine_p = words(text), phrases(text)
    if len(mine) < 3:
        return False
    return any(len(mine & words(o)) / len(mine | words(o)) >= 0.6 or mine_p & phrases(o) for o in others)


def copies_example(text):
    """A line lifted from an example scene. Sharing an ordinary four words ('you told them I') is fine:
    it takes most of the line, or six words in a row."""
    mine, mine_p = words(text), phrases(text, 6)
    if len(mine) < 3:
        return False
    return any(len(mine & words(o)) / len(mine | words(o)) >= 0.6 or mine_p & phrases(o, 6) for o in EXAMPLE_LINES)


def heard_lately(state, count=30):
    return [said for e in state["feed"][-25:] for _, said in e["lines"]][-count:]


COMMON = set("""the a an and to of i you it is in that we for on my your me this be not with are was what if but at
they he she them so do have just all no now or our one there can will it's i'm don't from out get about know
want need tell before when then while more us his her him their who how why would could should been were had
did does done going go here than into over only still even back like make made take took let keep away first
last next night today tomorrow yesterday time right okay yes well never ever every anything nothing something
someone anyone everyone because about after again around being both each just much many other same some such
these those through under until very what's that's you're we're can't won't isn't didn't doesn't""".split())


def worn_words(state, who=None, lines=6, scenes=10):
    """Words said over and over lately: by this person (2 of their last 6 lines), or by everyone (in 3 of the
    last 10 scenes). The model gets told to say it another way, and a draft that leans on them scores worse."""
    feed = [e for e in state["feed"] if e["lines"] and e["kind"] != "you"][-scenes:]
    def content(text):
        return {w for w in _re.findall(r"[a-z']+", text.lower()) if len(w) >= 4 and w not in COMMON
                and w.title() not in CREW}
    worn = set()
    if who:
        mine = [said for e in feed for w, said in e["lines"] if w == who][-lines:]
        count = {}
        for said in mine:
            for w in content(said):
                count[w] = count.get(w, 0) + 1
        worn |= {w for w, c in count.items() if c >= 2}
    count = {}
    for e in feed:
        for w in content(" ".join(said for _, said in e["lines"])):
            count[w] = count.get(w, 0) + 1
    worn |= {w for w, c in count.items() if c >= 3}
    return sorted(worn)


def resting(state, who):
    """Pet words this person used lately; they sit out a few scenes."""
    return [m for m, left in state.setdefault("motif_rest", {}).get(who, {}).items() if left > 0]


def uses(text, motif):
    return re.search(rf"\b{re.escape(motif)}", text.lower()) is not None


def note_motifs(state, lines, speakers):
    """After a scene: pet words just used start resting, the rest count down."""
    rest = state.setdefault("motif_rest", {})
    for who in speakers:
        mine = rest.setdefault(who, {})
        for m in list(mine):
            mine[m] -= 1
            if mine[m] <= 0:
                del mine[m]
        for speaker, said in lines:
            if speaker == who:
                for m in MOTIFS.get(who, []):
                    if uses(said, m):
                        mine[m] = MOTIF_REST


# words with a capital that may appear mid-sentence: the crew, the station, its rooms
KNOWN_WORDS = {"I", "I'm", "I'll", "I've", "I'd", "Kestrel", "Commander", "Bridge", "Galley", "Greenhouse", "Reactor",
               "Bay", "Med", "Airlock", "Quarters", "CO2", "OK", "Okay", "God", "Day", "Sector", "Earth", "Mars",
               "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Section", "Deck",
               "Pod", "Station", "Sun", "Hab", "Lab"} | story.NAMES
INVENTED = re.compile(r"\b(the captain|first officer|the doctor|the crew chief|the admiral|the pilot)\b")


# The player's taste, from the 👍/👎 on scenes. outpost.py loads and saves it (ratings.json).
TASTE = {"liked": [], "disliked": []}
REASONS = {"weird": "didn't make sense", "cringe": "cringy or overdone", "topic": "went off topic",
           "character": "out of character", "": "didn't land"}


def load_taste(path):
    try:
        got = json.loads(Path(path).read_text(encoding="utf-8"))
        TASTE["liked"] = [x for x in got.get("liked", []) if isinstance(x, dict) and x.get("lines")][-200:]
        TASTE["disliked"] = [x for x in got.get("disliked", []) if isinstance(x, dict) and x.get("lines")][-300:]
    except (OSError, ValueError, AttributeError):
        pass


def save_taste(path):
    Path(path).write_text(json.dumps(TASTE, indent=1), encoding="utf-8")


def rate(state, entry_id, verdict, reason=""):
    """The player rates a scene. Liked ones become examples of how this crew talks; disliked lines are
    never said again (nor anything close to them), and out-of-character lines are shown as what to avoid."""
    e = next((e for e in state["feed"] if e.get("id") == entry_id and e.get("written")), None)
    if not e or verdict not in ("up", "down", "clear"):
        return False
    lines = [[w, s] for w, s in e["lines"]]
    TASTE["liked"] = [x for x in TASTE["liked"] if x["lines"] != lines]
    TASTE["disliked"] = [x for x in TASTE["disliked"] if x["lines"] != lines]
    if verdict == "up":
        TASTE["liked"].append({"beat": e.get("beat"), "lines": lines})
    elif verdict == "down":
        TASTE["disliked"].append({"beat": e.get("beat"), "lines": lines,
                                  "reason": reason if reason in REASONS else ""})
    del TASTE["liked"][:-200]
    del TASTE["disliked"][:-300]
    e["rated"] = None if verdict == "clear" else verdict
    e["why"] = reason if verdict == "down" else None
    return True


def taste_lines():
    """Lines the model mustn't copy: liked ones (they're examples, not a script) and disliked ones."""
    return [s for x in TASTE["liked"] + TASTE["disliked"] for _, s in x["lines"]][-400:]


def example_for(beat, rng):
    """One exchange to show the feel: often one the player liked, otherwise one from EXAMPLES."""
    mine = [x for x in TASTE["liked"] if x.get("beat") == beat]
    if mine and rng.random() < 0.6:
        x = rng.choice(mine[-12:])
        return ("An exchange the player loved, from earlier (same people, so match its feel and never reuse "
                "its words):\n" + "\n".join(f"{w.upper()}: {s}" for w, s in x["lines"]))
    return ("How a good one of these reads, shown with people who are not in this story (match the feel, never "
            "the words or names):\n" + rng.choice(EXAMPLES[beat]))


def off_character(name):
    """A line the player marked out of character for this person, so the model knows what to avoid."""
    bad = [s for x in TASTE["disliked"] if x.get("reason") == "character" for w, s in x["lines"] if w == name]
    return f" Out of character for {name}, never like this: \"{bad[-1]}\"" if bad else ""


def strangers(text):
    """True when a line talks about someone who isn't on the station (a made-up captain, 'Jinx')."""
    low = text.lower()
    if INVENTED.search(low) and "captain's" not in low:
        return True
    for m in re.finditer(r"\b([A-Z][a-z]{2,})\b", text):
        before = text[:m.start()].rstrip()
        if not before or before.endswith((".", "!", "?", '"', ":", ";", "(")):
            continue   # the start of a sentence
        if m.group(1) not in KNOWN_WORDS and m.group(1) not in CREW:
            return True
    return False


# --- judging a scene: the same checks as calibrate.py, used in the game to pick the better of two drafts
POETIC = ("void", "cosmos", "abyss", "eternity", "destiny", "fate", "soul", "the stars", "the darkness",
          "die alone", "last breath", "into the black", "heavens", "ghosts", "shadows")
REPLY_START = re.compile(r"^(yes|no|yeah|then|why|what|so|because|and|but|fine|good|that|it|not|don't|you|i|i'm|i'll|"
                         r"we|who|how|where|when|okay|ok|listen|look|stop|enough|try|maybe|never|easy|bring|show|prove|"
                         r"too|wrong|liar|right|exactly|really|same|says|said|tell|let|nobody|someone|they|he|she|"
                         r"do|did|is|are|was|were|can|will|won't|get|go|move|back|wait|please|sorry|thank|thanks)\b", re.I)
CLOCK = re.compile(r"\b([01]\d|2[0-3])[0-5]\d\b|\b\d{3,4}\s*(hours|hrs)\b|\b\d{1,2}:\d{2}\b|\bhundred hours\b|\b(oh|zero)[- ]?\w+[- ]hundred\b|"
                   r"\b(nineteen|twenty|eighteen|twenty-one|twenty-two|oh-three|zero-three) hundred\b|\bday (\d|one|two|three|four|five)\b", re.I)
# the handful of threats everyone reaches for; fine now and then, flat when every scene has them
STOCK = ("vote", "pod seat", "lock you in", "in quarters", "cut your ration", "your ration", "consequences")
TALK_VERBS = r"(is|has|was|did|took|stole|knows|wants|can|will|won't|isn't|hasn't|keeps|said|says|lied|hid)"


def _stems(text):
    return {w[:5] for w in re.findall(r"[a-z']+", text.lower()) if w not in FILLER and len(w) > 2}


# Things a small model hands to everyone once one person says them: shaking hands, a racing pulse, "if I die,
# tell my sister". Once any line uses one, the next scenes are asked to leave it alone, and drafts that don't
# lose. (A day-4 playtest: "talked a lot about hands shaking".)
TICS = {
    "shaking hands or trembling": re.compile(r"\b(hands?( \w+)? (shak|shook|trembl)\w*|(shak|shook|trembl)\w* "
                                             r"(hands?|fingers)|trembl\w*|tremor|(you're|you are|i'm|i am|still) "
                                             r"shaking)\b", re.I),
    "a pulse or heartbeat": re.compile(r"\b(pulse|heart ?rate|heartbeat|pupils)\b", re.I),
    "dying and last messages": re.compile(r"\b(if (i|you) (die|don't (come back|make it))|if i'm (dead|gone)|"
                                          r"tell (my|her|him|them) .{0,25}(sister|brother|mother|mum|mom|father|dad|"
                                          r"family|kid|daughter|son)|send (a |my )?(note|message) (to|home))", re.I),
}
TIC_REST = 4   # scenes a tic sits out once used


def tics_lately(state, scenes=TIC_REST):
    """Tics someone said in the last few scenes or intercom answers (the player's own words don't count)."""
    feed = [e for e in state["feed"] if e["lines"]][-scenes:]
    said = " ".join(s for e in feed for who, s in e["lines"] if who != "You")
    return [name for name, rx in TICS.items() if rx.search(said)]


def tic_lines(state, lines):
    resting = tics_lately(state)
    return sum(1 for _, s in lines for name in resting if TICS[name].search(s))


def stock_lately(state, scenes=3):
    """Stock threats used in the last few scenes: the next scene should reach for something else."""
    said = " ".join(t for e in [e for e in state["feed"] if e["lines"]][-scenes:] for _, t in e["lines"]).lower()
    return [w for w in STOCK if w in said]


def weak_spots(state, lines, a, b, topic="", planned=3, heard=(), has_topic=True):
    """What reads wrong in a scene, as short tags. Empty means it reads clean."""
    found = []
    if len(lines) < min(planned, 3):
        found.append("short")
    if lines and lines[0][0] != a:
        found.append("starts mid-reply")
    quotes = re.findall(r'"([^"]+)"', topic or "")
    stale = stock_lately(state)
    loose = 0
    for i, (who, said) in enumerate(lines):
        low = said.lower()
        other = b if who == a else a
        if any(p in low for p in POETIC):
            found.append("poetic")
        if any(c in low for c in CLICHES):
            found.append("cliche")
        if CLOCK.search(said):
            found.append("clock time")
        if len(said.split()) > 24:
            found.append("speech")
        if re.search(rf"\b{other}\s+{TALK_VERBS}\b", said) and not said.rstrip().endswith("?"):
            found.append("third person")
        if re.search(r"(,\s*Commander\b|^Commander,)", said) and other != state["commander"]:
            found.append("wrong title")
        if i and lines[i - 1][0] == who:
            found.append("same speaker twice")
        if strangers(said):
            found.append("invented person")
        if any(w in low for w in stale):
            found.append("same old")
        if i:
            prev = lines[i - 1][1]
            if not (_stems(said) & (_stems(prev) | _stems(lines[0][1]) | _stems(topic))) \
                    and not prev.rstrip().endswith("?") and not REPLY_START.match(said):
                loose += 1
        mine = phrases(said) - phrases(topic or "") - set().union(*(phrases(q) for q in quotes))
        own = words(said) - words(topic or "")
        if any(mine & phrases(h) or (len(own) >= 3 and len(own & words(h)) / len(own | words(h)) >= 0.6)
               for h in heard):
            found.append("repeat")
    if loose >= 2:
        found.append("doesn't answer")
    if topic and has_topic and not any(_stems(said) & _stems(topic) for _, said in lines):
        found.append("off topic")
    worn = set(worn_words(state, a)) | set(worn_words(state, b))
    if worn and sum(any(re.search(rf"\b{w}", said.lower()) for w in worn) for _, said in lines) >= 2:
        found.append("worn words")   # two or more lines lean on words everyone's sick of
    if lines and not any(in_voice(who, said) for who, said in lines):
        found.append("flat voice")   # nobody sounds like themselves: could be anyone talking
    return found


WEIGHT = {"flat voice": 0.5, "short": 2, "starts mid-reply": 3, "invented person": 2, "doesn't answer": 2, "same speaker twice": 2}
GENERAL = ("bond", "crisis", "slip", "argue", "probe", "threat", "fight", "seize")   # no single word to stay on


def badness(state, lines, a, b, topic, planned, beat):
    spots = weak_spots(state, lines, a, b, topic, planned, heard_lately(state), beat not in GENERAL)
    voiced = sum(in_voice(w, s) for w, s in lines) / max(1, len(lines))
    she = sum(1 for w, s in lines if w == "Juno" and SHE_RE.search(s))   # once spent, any 'she' counts against a draft
    voiced -= she if juno_she_spent(state) else max(0, she - 1)
    return (sum(WEIGHT.get(t, 1) for t in spots) + tic_lines(state, lines) - min(len(lines), planned) * 0.1
            - voiced * 0.5), spots


def echoes(said, seen, topic=""):
    """Like too_close, but saying what the scene is about (the rumor, the grievance) doesn't count."""
    if not topic:
        return too_close(said, seen)
    mine = phrases(said) - phrases(topic)
    own = words(said) - words(topic)
    return any(mine & phrases(h) or (len(own) >= 3 and len(own & words(h)) / len(own | words(h)) >= 0.6)
               for h in seen)


DEATH = re.compile(r"\b(is dead|'s dead|was dead|died|was killed|got killed|killed (him|her|them)|bled out|"
                   r"didn't make it|never woke up|is gone for good)\b", re.I)
ROOMS_RE = r"(galley|greenhouse|bridge|reactor bay|med bay|medbay|airlock|cargo bay)"


def wrong_facts(state, said):
    """Something the station knows isn't so: a living person called dead, or someone locked in quarters
    said to be somewhere else. The model loses track of these, and they break the story."""
    living = alive(state)
    dead = [n for n in state["crew"] if n not in living]
    for sentence in re.split(r"(?<=[.!?])\s+", said):
        if re.search(r"\b(if|unless|when|before|or)\b", sentence, re.I):
            continue   # "if Vex dies", "before you're dead": not a claim
        if DEATH.search(sentence):
            if any(re.search(rf"\b{n}\b", sentence) for n in living):
                return "living called dead"
            if not dead and re.search(r"\b(he|she|they)('s| is| are|'re| was| were)? ?(dead|died)\b", sentence, re.I) \
                    and not re.search(r"\b(Mattis|Halcyon)\b", sentence):
                return "living called dead"
        for n in living:
            if state["crew"][n].get("locked") and re.search(
                    rf"\b{n}\b[^.!?]*\b(is|was|'s|just) (in|at|down in|up on) the {ROOMS_RE}\b", sentence, re.I):
                return "locked up, but elsewhere"
    return ""


def clean_lines(state, lines, pair=None, topic=""):
    """Throw out chatbot phrases, repeats and copied samples; stop people calling themselves 'Commander'.
    Someone addressed by name who isn't in the room ('Noted, Rook.' said to Okafor) becomes the listener."""
    seen = heard_lately(state) + [s for n in SPEECH for s in SPEECH[n][1]] + taste_lines()
    out = []
    for who, said in lines:
        role = CREW[who]["role"]
        said = re.sub(rf"^(?:{who}|{role})\s*[,.!:]\s*", "", said, flags=re.I).strip()
        if not said or any(c in said.lower() for c in CLICHES + banned()) or echoes(said, seen, topic) or strangers(said) \
                or copies_example(said) or wrong_facts(state, said) or wrong_time(state, said):
            continue
        if any(uses(said, m) for m in resting(state, who)):
            continue  # a pet word that is resting: Gerald the tomato, again
        bday = _arc_data(state, "birthday").get("x")
        if pair and bday and bday not in pair and re.search(r"\bhappy (early |belated )?(birthday|early|bday)\b", said, re.I):
            continue  # a birthday wish to the listener, when the birthday is someone who isn't in the room
        if pair and who in pair:
            listener = pair[1] if who == pair[0] else pair[0]
            if listener != state.get("commander"):
                said = re.sub(r"(,\s*)Commander\b|^Commander(?=,)", lambda m: (m.group(1) or "") + listener, said)
            for name in CREW:
                if name not in pair:
                    said = re.sub(rf"(,\s*){name}(?=[.!?,])|^{name}(?=,)",
                                  lambda m: (m.group(1) or "") + listener, said)
        said = said[0].upper() + said[1:]
        seen.append(said)
        out.append([who, said])
    return out


# used when voices are off; a pair of lines is picked at random, never one used in the last few scenes
STAND_IN = {
    "story": story.STAND_IN,
    "bond": [("Take half my ration. Don't argue.", "You need it as much as I do."),
             ("If I don't make it, tell my sister I tried.", "You'll tell her yourself."),
             ("I can't sleep. I keep listening to the scrubbers.", "Me too. Sit. We'll listen together."),
             ("You look wrecked. I'll take your shift.", "You'd do that? ...Thank you."),
             ("Do you think anyone's actually coming?", "I think we keep each other alive till they do."),
             ("I patched your suit glove. The left one had a tear.", "That tear would have killed me outside."),
             ("I'm scared. I haven't said that to anyone.", "Good. Say it to me. Not to them."),
             ("Whatever happens out there, I'm with you.", "Then watch my back tonight."),
             ("I counted the air again. We have days, not weeks.", "Then we make the days count."),
             ("Promise me you won't go out there alone.", "I promise. Now you.")],
    "argue": [("We're running out of {low} and you're why.", "Say that again. Louder. In front of everyone."),
              ("Who's been taking the {low}? The count's wrong.", "Count it yourself. I'm done covering for you."),
              ("From now on I lock up the {low}.", "Touch that locker and you'll answer for it."),
              ("You left the seal unchecked. Someone could have died.", "Nobody died. Back off."),
              ("If the {low} runs out, it's on your head.", "Then make sure I'm not the one who goes without."),
              ("There isn't enough {low} for all of us.", "Then say it. Say who doesn't get any."),
              ("You sleep while the rest of us hold this place together.", "I was on shift eighteen hours. You weren't."),
              ("Everyone's going to hear what you did.", "Go on, then. See who believes you."),
              ("One more mistake and I'm done covering for you.", "You never covered for me."),
              ("You'd let us all suffocate to save yourself.", "And you wouldn't? Look at me and say that.")],
    "probe": [("Where did you go after the lights dimmed?", "Working. Why?"),
              ("Your story doesn't match the door lock.", "Then somebody fixed the lock."),
              ("You went quiet when I came in.", "I was thinking. Is that a crime now?"),
              ("You flinched when someone said rescue.", "We're all on edge. Drop it."),
              ("Who were you on the comms with last night?", "Nobody. You heard static."),
              ("Why is your locker sealed?", "Why were you trying to open it?"),
              ("You know something. If it gets us killed, I'll know too.", "You don't know anything."),
              ("Your hands are shaking. What did you do?", "It's cold. The heaters are dying.")],
    "slip": [("It's not like anyone's coming to check... yet.", "What did you just say?"),
             ("I only did it because... never mind.", "Did what?"),
             ("Some things are better left where I put them.", "Where you put what?"),
             ("If anyone finds out about the... forget it.", "About the what?"),
             ("It was supposed to be temporary. All of it.", "What was?"),
             ("Nobody checks under there anyway.", "Under where?"),
             ("I had my reasons. Good ones.", "Reasons for what, exactly?"),
             ("Don't look at me like that. It wasn't only me.", "I didn't say anything was.")],
    "exposed": [("I know what you did.", "Lower your voice."),
                ("I found it. All of it.", "You don't understand why."),
                ("Were you ever going to tell us?", "Would it have changed anything?"),
                ("People could die because of you.", "People were going to die anyway."),
                ("Explain this. Right now.", "Not here. Please, not here."),
                ("Everyone's going to hear about this.", "Then I'm finished. Happy?")],
    "scheme": [("You and me. Keep an eye on {target}.", "I'm listening."),
               ("{target} is going to get us killed.", "So what do we do about it?"),
               ("Whatever {target} tries, we stick together.", "Agreed. Quietly."),
               ("{target} is hiding something. Help me find it.", "And if we find it?"),
               ("If it comes to the pod, {target} doesn't get a seat.", "Then we'd better be ready."),
               ("Nobody trusts {target}. We can use that.", "Careful. Walls are thin.")],
    "rumor": [("I heard something. {rumor}", "If that's true, we're in trouble."),
              ("Keep this quiet: {rumor}", "Who else knows?"),
              ("Word is: {rumor}", "Who told you that?"),
              ("You didn't hear it from me. {rumor}", "That explains a lot."),
              ("I don't know what to believe anymore. {rumor}", "Believe it until you can't.")],
    "accuse": [("I heard what you've been doing: {rumor}", "Who told you that? Who?"),
               ("Is it true? {rumor}", "You'd believe that about me?"),
               ("They're saying {rumor} Look me in the eye.", "It's a lie. Someone wants us fighting."),
               ("{rumor} Tell me it isn't true.", "It isn't. And I'll find out who's saying it.")],
    "grudge": [("You know what you did.", "And you're clean? Don't make me laugh."),
               ("I haven't forgotten. Not for a second.", "Then say it. Say it to my face."),
               ("I trusted you once. Never again.", "Your loss. You'll need me before this ends."),
               ("Don't sit there. That seat's taken.", "By who? Your grudge?"),
               ("Still waiting for that apology.", "Keep waiting. Air's free. For now."),
               ("Every time I turn around, there you are.", "Small station. Get used to it."),
               ("You think I didn't notice?", "I think you notice everything except yourself.")],
    "threat": [("Do it again and you'll wish you hadn't.", "Is that a threat?"),
               ("One more time and your ration's gone.", "Try it. See what happens."),
               ("If it comes to the pod, you're not getting a seat.", "You don't decide that."),
               ("Last warning. I mean it.", "So do I.")],
    "fight": [("Get off me!", "Not until you say it!"),
              ("You'll pay for that.", "Then come on!"),
              ("My hand. You broke my hand.", "You started this.")],
    "seize": [("You're going to quarters. Now.", "Get your hands off me!"),
              ("It's for everyone's safety.", "I'll remember this. Every one of you.")],
    "crisis": [("Get to the seal! Now!", "I'm going! Get the others clear!"),
               ("Is everyone accounted for?", "I don't know! Count heads!"),
               ("We're losing pressure!", "Then stop talking and help me!"),
               ("I can't see anything!", "Follow my voice. Stay on the wall."),
               ("This is it. This is how it goes.", "Not today. Hand me the patch kit.")],
}

# voices off: written reactions to whatever just happened
STAND_IN_NEWS = {
    "Meteor strike": [("Did you feel that? The whole deck jumped.", "Hull breach alarm. Section four. Again."),
                      ("My ears popped. That was pressure.", "Then don't stand near the outer wall.")],
    "Blackout": [("I can't see my own hands.", "Stay by the wall. Somebody's moving out there."),
                 ("Emergency lights only. The heaters are dead too.", "It's going to get cold fast.")],
    "Supply crate": [("A crate. Out here. Who sent it?", "Does it matter? It's food."),
                     ("Did you see what was in the crate?", "Enough to buy us a few days.")],
    "Evidence turned up": [("You heard what they found?", "Everyone's heard. Nobody's saying it out loud."),
                           ("Somebody planted that. Or somebody slipped.", "Either way, someone's lying.")],
    "A pod docked": [("A stranger. Out here. How?", "Don't trust anyone who arrives smiling."),
                     ("Where did that pod even come from?", "Nowhere good.")],
    "Station-wide broadcast": [("Who was that on the speakers?", "Nobody knows. That's the worst part."),
                               ("Every speaker at once. Who has that access?", "Someone who knows too much.")],
    "A cough is going around": [("Stay back. You're coughing.", "It's the dry air. It's nothing."),
                                ("Two people coughing now.", "Then keep your distance.")],
}
TONE = {
    "story": "plain and human: people living through something strange together",
    "bond": "warm and plain, with a joke or two between people who might not make it", "argue": "furious and frightened: this is about who lives. Nobody backs down",
    "probe": "suspicious, sly, a little playful", "slip": "nervous, covering, a bit comic", "exposed": "explosive, someone's survival at stake",
    "scheme": "hushed, conspiratorial, enjoying it", "rumor": "hushed and worried", "accuse": "furious, a demand for the truth",
    "crisis": "an emergency: urgent, shouting over alarms, terrified but working",
    "grudge": "bitter and personal: old anger coming out", "threat": "cold and deliberate, a line being drawn",
    "fight": "violent and breathless: shoving, grabbing, shouting", "seize": "ugly and frightening: a struggle",
}


# How each kind of scene goes, line by line: code plans it, the model only words it. 0 = first speaker.
PLANS = {
    "bond": [[(0, "gives {b} part of their own ration, and won't hear no"),
              (1, "accepts, knowing what it costs"), (0, "says one honest thing about maybe not making it")],
             [(0, "notices {b} is close to breaking and says so plainly"), (1, "admits what they're most afraid of"),
              (0, "promises one specific thing, and means it")],
             [(0, "asks {b} what they'll do first if they ever get home"),
              (1, "answers with something small and specific"), (0, "says they're coming along for that")]],
    "argue": [[(0, "accuses {b} of taking more than their share of {low}, and says people will die for it"),
               (1, "denies it and turns it back on {a}"), (0, "threatens to tell everyone")],
              [(0, "blames {b} for a failure that nearly killed someone"), (1, "snaps back with a reason"),
               (0, "says something that can't be taken back")],
              [(0, "reads the {low} level out loud and says there isn't enough for everyone"), (1, "asks who they think should go without"),
               (0, "looks at {b} and doesn't answer, or answers")],
              [(0, "says they'll cut {b}'s {low} allowance if {b} doesn't pull their weight"), (1, "dares {a} to try"),
               (0, "says they will, and means it")]],
    "probe": [[(0, "asks {b} about something missing from {room_of_b}"),
               (1, "gives a short answer that doesn't quite fit"), (0, "points out the gap")],
              [(0, "mentions a small detail about {b} that doesn't add up"), (1, "deflects with a question"),
               (0, "lets it drop, but clearly hasn't forgotten")],
              [(0, "asks {b} why {b} went quiet when the rescue came up"), (1, "brushes it off"),
               (0, "says they noticed, and they'll keep noticing")],
              [(0, "asks who {b} has been talking to in private"), (1, "names someone, too quickly"),
               (0, "says that isn't what they heard")],
              [(0, "notices {b} is carrying something {b} doesn't want seen"), (1, "says it's nothing"),
               (0, "asks to see it")]],
    "slip": [[(0, "is distracted and says something that hints at their own secret without stating it"),
              (1, "catches it and asks what they meant"), (0, "covers, too quickly")]],
    "exposed": [[(0, "tells {b} plainly they know: {b_secret}"), (1, "reacts badly: denial, anger or fear"),
                 (0, "says what happens now")]],
    "scheme": [[(0, "says quietly that {target} can't be trusted, and why"), (1, "is wary, but listens"),
                (0, "proposes the two of them work together against {target}")]],
    "rumor": [[(0, "passes on what they heard, quietly: \"{rumor}\""), (1, "asks what it means for the rest of them"),
               (0, "says what they think should be done about it")]],
    "accuse": [[(0, "confronts {b} with what they heard: \"{rumor_you}\""), (1, "denies it, furious, and demands who said it"),
                (0, "won't name anyone, and says what happens if it's true")],
               [(0, "says to {b}'s face what they heard: \"{rumor_you}\", and asks if it's true"),
                (1, "turns cold and asks why {a} believes it"), (0, "gives the reason, and it's a specific one")]],
    "grudge": [[(0, "says to {b}'s face what {b} did: {why}"), (1, "fires back with something {a} did"),
                (0, "makes clear they're not letting it go")],
               [(0, "brings up {why} and won't let {b} change the subject"), (1, "tries to explain, and it comes out wrong"),
                (0, "doesn't accept it, and says what they'll do about it")]],
    "threat": [[(0, "tells {b} exactly what happens if it goes on: their ration cut, quarters, or no pod seat"),
                (1, "says {a} wouldn't dare"), (0, "says it again, quietly, and means it")],
               [(0, "blocks {b}'s way and says they're done being patient about {why}"), (1, "tells {a} to move"),
                (0, "says what happens next time, specifically")]],
    "fight": [[(0, "shoves {b} and shouts about {why}"), (1, "hits back and yells at {a} to get off"),
               (0, "says something breathless and ugly"), (1, "says {a} will pay for this")],
              [(0, "grabs {b} by the collar over {why}"), (1, "breaks free and swings"),
               (0, "is hurt and furious"), (1, "says next time they won't stop")]],
    "seize": [[(0, "tells {b} they're going to quarters, now"), (1, "fights it and shouts for help"),
               (0, "says it's for everyone's safety"), (1, "swears they'll remember who did this")]],
}
LAST_WORD = (1, "has the last word, short")
WANTS = {  # (what the first speaker wants from this, what the second does)
    "story": ("{story_want_a}", "{story_want_b}"),
    "bond": ("a moment of company", "someone to trust"), "argue": ("someone to blame for the {low}", "not to be blamed"),
    "probe": ("the truth about {b}", "to end this conversation"), "slip": ("to keep their secret", "to know what {a} meant"),
    "exposed": ("{b} to admit it", "to stop this getting out"), "scheme": ("an ally against {target}", "to stay safe"),
    "rumor": ("to warn someone", "to know if it's true"), "accuse": ("the truth, now", "to clear their name"),
    "crisis": ("everyone to survive the next hour", "to survive the next hour"),
    "grudge": ("{b} to answer for it", "to get out of this"), "threat": ("{b} to back down for good", "not to look afraid"),
    "fight": ("to hurt {b}", "to get {a} off them"), "seize": ("{b} locked away", "to stay free"),
}


# ---------------------------------------------------------------- story threads (story.py says what happens)
STORY_MIND_HOURS = 30   # how long a thread's latest turn stays on everyone's mind


def start_arcs(state, rng, late=False):
    """Pick this game's story threads: a mystery, something strange, and a message from home, all staggered.
    For an older save (late=True) the first stage of each comes a few hours from now instead."""
    last = state.get("last_arcs", [])   # what the last game had: try something else this time
    mystery = rng.choice([k for k in ("night", "dead", "container") if k not in last] or ["night", "dead", "container"])
    strange = rng.choice([k for k in ("signal", "bloom", "knocking") if k not in last] or ["signal", "bloom", "knocking"])
    personal = rng.choice([k for k in ("home", "birthday") if k not in last] or ["home", "birthday"])
    twist = rng.choice([k for k in story.TWISTS if k not in last] or list(story.TWISTS))
    crew = [n for n in CREW if n != "Sable" and state["crew"][n]["alive"]]
    arcs = []
    for key in (mystery, strange, personal, twist):
        data = {}
        pick = story.ARCS[key].get("pick")
        if pick == "walker_at_night":
            x = rng.choice(crew)
            data = {"x": x, "clue": story.CLUES[x][0], "clue2": story.CLUES[x][1], "why_walk": story.WHY_THEY_WALK[x]}
        elif pick == "receiver":
            x = rng.choice(crew)
            data = {"x": x, "home": story.PAST[x]["home"], "kin": story.PAST[x]["kin"]}
        if pick == "holder":
            h = rng.choice([n for n in story.HOLDERS if n in crew] or list(story.HOLDERS))
            data = {"holder": h, "holder_clue": story.HOLDERS[h][0], "contents": story.HOLDERS[h][1]}
        if pick == "saboteur":
            sab = rng.choice([n for n in story.SABOTEURS if n in crew] or list(story.SABOTEURS))
            data = {"saboteur": sab, "saboteur_clue": story.SABOTEURS[sab][0], "saboteur_motive": story.SABOTEURS[sab][1],
                    "finder": "Juno" if sab != "Juno" else "Rook"}
        if key == "birthday":
            data["finder"] = "Okafor" if data["x"] != "Okafor" else "Juno"
            data["trader"] = "Rook" if data["x"] != "Rook" else "Pim"
        if key == "dead":
            c = rng.choice([n for n in story.CULPRITS if n in crew] or list(story.CULPRITS))
            data = {"culprit": c, "culprit_clue": story.CULPRITS[c][0], "motive": story.CULPRITS[c][1]}
        arc = {"id": key, "stage": 0, "data": data, "due": None, "outcome": ""}
        first = story.ARCS[key]["stages"][0]
        if "at" in first:
            arc["due"] = clock_hours(state) + 2 + len(arcs) * 3 if late else first["at"][0] * 24 + first["at"][1]
        arcs.append(arc)
    state["arcs"] = arcs


def _hurt(state, name, amount):
    """An adventure injury: it can't kill (a dead person stays dead), but it hurts."""
    p = state["crew"].get(name)
    if p and p["alive"]:
        p["health"] = max(1, p["health"] - amount)


ADVENTURE_GAP = 14    # hours between one adventure ending and the next starting


def start_adventure(state, rng):
    """A set piece for a quiet stretch: funny, dangerous, or both. At most one at a time."""
    if state["ending"] or state.get("crisis") or state.get("choice") or len(alive(state)) < 3:
        return False
    if not (9 <= state["hour"] <= 17) or (state["day"] == 1 and state["hour"] < 12):
        return False
    now = clock_hours(state)
    arcs = state.setdefault("arcs", [])
    for a in arcs:
        stages = story.ARCS[a["id"]]["stages"]
        if a["stage"] >= len(stages):
            continue
        if story.ARCS[a["id"]].get("adventure"):
            return False   # one at a time
        if a["due"] is not None and a["due"] - now <= 4:
            return False   # a story turn is coming: let it land
    if now - state.get("adventure_ended", -99) < ADVENTURE_GAP:
        return False
    done = {a["id"] for a in arcs} | set(state.get("last_arcs", []))
    pool = [k for k in story.ADVENTURES if k not in done] or [k for k in story.ADVENTURES if k not in {a["id"] for a in arcs}]
    crew = [n for n in free(state) if n != "Sable"]
    if not pool or len(crew) < 2:
        return False
    key = rng.choice(pool)
    if key == "pool":
        crew = [n for n in crew if n != "Rook"]
        if "Rook" not in free(state) or len(crew) < 2:
            return False
    if key in ("drill", "cat"):   # the commander is the one they're up against
        crew = [n for n in crew if n != state["commander"]]
        if len(crew) < 2:
            return False
    x, y = rng.sample(crew, 2)
    arcs.append({"id": key, "stage": 0, "data": {"x": x, "y": y}, "due": now, "outcome": ""})
    state["adventure_ended"] = 10 ** 6   # running now
    return True


def _arc_ready(state, arc, stage):
    if stage.get("when") == "radio30":
        return state["radio"] >= 30
    return arc["due"] is not None and clock_hours(state) >= arc["due"]


def _closest(state, x, pool):
    return max(pool, key=lambda n: state["crew"][n]["feelings"].get(x, 0)) if pool else None


def _arc_person(state, who, data, taken=(), avoid=None):
    """A name from a stage's 'a' or 'b': a name, x, boss, walker, culprit, close (who likes x most),
    stranger (Sable if aboard), dreamerN, or any."""
    ok = [n for n in free(state) if n not in taken and n != avoid]
    # whoever is busy going after someone keeps at it: the story finds people who aren't
    ok.sort(key=lambda n: (state["crew"][n].get("plan") or {}).get("intent") in ("feud", "accuse", "confront"))
    if who in data and data[who] in ok:
        return data[who]
    if who == "boss":
        return state["commander"] if state["commander"] in ok else None
    if who == "close":
        x = data.get("x")
        return _closest(state, x, [n for n in ok if n != x]) if x else (ok[0] if ok else None)
    if who == "stranger":
        return "Sable" if "Sable" in ok else (ok[0] if ok else None)
    if who in CREW:
        return who if who in ok else None
    if who == "any":
        return ok[0] if ok else None
    return None


def _fill(state, arc):
    return {"boss": state["commander"], "decider": state["commander"], "walker": "someone", "walk_result": "",
            "bloom_result": "", "bloom_end": "", "bloom_topic": "", "bloom_tell": "", "reply_result": "",
            "answer": "", "answer_topic": "", "answer_tell": "", "assessor_note": "", "verdict_text": "",
            "x": "someone", "close": "someone", "kin": "family", "clue": "", "clue2": "", "why_walk": "", "home": "",
            "culprit": "someone", "culprit_clue": "", "motive": "", "knock_result": "", "knock_end": "",
            "knock_topic": "", "saboteur": "someone", "saboteur_clue": "", "saboteur_motive": "",
            "freighter_result": "", "freighter_end": "", "freighter_topic": "", "y": "someone", "winner": "someone", "hunter": "someone", "insider": "someone", "contact_result": "", "runner": "someone", "friend": "someone", "runner_result": "",
            "runner_topic": "", "runner_tone": "", "runner_move": "", "seats": 4, "seats_text": "", "seats_topic": "",
            "stayer": "someone", "finale_result": "",
            "caught_result": "", "caught_topic": "",
            "loser": "someone", "hero": "someone", "dish_result": "", "dish_topic": "", "dish_tell": "",
            "cook_result": "", "cook_end": "", "cook_topic": "", "drill_result": "", "cat_result": "", "cat_end": "",
            "cat_topic": "", "pool_end": "", "pool_topic": "", "reactor_result": "", "gravity_result": "",
            "gravity_topic": "", "party_slip": "", "bday_result": "", "bday_end": "", "bday_topic": "", "holder": "someone", "holder_clue": "", "contents": "", "container_result": "",
            **arc["data"]}


def _choice_options(state, arc, stage):
    c = stage["choice"]
    fill = _fill(state, arc)
    if c["options"] == "crew":
        return [[n, n] for n in free(state)]
    if c["options"] == "stayer":   # only when there's a seat too few
        return [[n, n] for n in alive(state)] if len(alive(state)) > arc["data"].get("seats", 99) else []
    return [[k, label.format(**fill)] for k, label in c["options"]]


def _arc_effect(state, arc, key, rng):
    """The stages that change the station, not just the talk. d["pick"] is the player's choice, if any."""
    d, s = arc["data"], state["supplies"]
    pick = d.pop("pick", None)
    boss = state["commander"]
    if key == "hull_walk":
        pool = [n for n in ("Juno", "Rook") if n in free(state)] or free(state)
        w = pick if pick in free(state) else max(pool, key=lambda n: state["crew"][n]["health"]) if pool else None
        if not w:
            d.update(walker="nobody", walk_result="empty-handed: nobody was fit to go.")
            return
        s["oxygen"] = min(100, s["oxygen"] + 20)
        s["food"] = min(100, s["food"] + 15)
        hurt = rng.random() < (0.25 if w in ("Juno", "Rook") else 0.5)   # the ones who've done it before
        if hurt:
            state["crew"][w]["health"] = max(1, state["crew"][w]["health"] - 25)
        for n in alive(state):
            if n != w:
                feel(state, n, w, 2)
        d.update(walker=w, walk_result="with two air tanks and a crate of ration packs" +
                 (", and a torn suit: they're hurt." if hurt else "."))
    elif key == "assessor":
        if "Sable" in alive(state):
            for n in alive(state):
                if n != "Sable":
                    feel(state, n, "Sable", -2)
            d["assessor_note"] = "Everyone on Kestrel is looking at Sable now."
        else:
            d["assessor_note"] = "If a polite stranger ever docks here, nobody is opening the door without asking questions."
            state["wary_of_strangers"] = True
    elif key == "clue1" and d.get("x"):
        if "Okafor" in state["crew"]:
            clues = state["crew"]["Okafor"]["clues"]
            clues[d["x"]] = clues.get(d["x"], 0) + 1
    elif key == "clue2" and d.get("x"):
        for n in alive(state):
            if n != d["x"]:
                feel(state, n, d["x"], -1)
    elif key == "confess" and d.get("x"):
        for n in alive(state):
            if n != d["x"]:
                feel(state, n, d["x"], 2)
    elif key == "company" and d.get("x"):
        x = d["x"]
        c = _closest(state, x, [n for n in alive(state) if n != x])
        if c:
            d["close"] = c
            feel(state, c, x, 3)
            feel(state, x, c, 3)
    elif key == "bloom_air":
        s["oxygen"] = min(100, s["oxygen"] + 10)
    elif key == "bloom_dreams":
        pool = free(state)
        two = rng.sample(pool, 2) if len(pool) >= 2 else pool
        for n in two:
            state["crew"][n]["health"] = max(1, state["crew"][n]["health"] - 5)
        d.update({f"dreamer{i + 1}": n for i, n in enumerate(two)})
    elif key == "bloom_choice":
        if pick is None:
            pick = "keep" if "Pim" not in alive(state) or state["crew"][boss]["feelings"].get("Pim", 0) >= 0 else "burn"
        d["bloom"] = pick
        if pick == "keep":
            s["oxygen"] = min(100, s["oxygen"] + 8)
            d["bloom_result"] = "keep it, and seal the greenhouse at night. Nobody knows what it's doing to them."
        else:
            s["oxygen"] = max(0, s["oxygen"] - 5)
            d["bloom_result"] = "burn it. Pim watched it go up and didn't say a word."
            if "Pim" in alive(state):
                if d.get("by_you"):
                    state["crew"]["Pim"]["mood"] = "furious"
                else:
                    grudge(state, "Pim", boss, 5, f"{boss} burned the growth in the greenhouse")
    elif key == "bloom_end":
        if d.get("bloom") == "burn":
            d.update(bloom_end="Pim kept one cutting from the ash, alive in a water cup under his bunk. The dreams have "
                               "stopped. He hasn't told anyone about the cutting.",
                     bloom_topic="the one cutting Pim saved from the fire", bloom_tell="about the cutting he saved")
        else:
            s["oxygen"] = min(100, s["oxygen"] + 6)
            d.update(bloom_end="Sealing the greenhouse at night worked: the dreams stopped, and the glass is green from "
                               "edge to edge. The air in there is the sweetest on the station.",
                     bloom_topic="the greenhouse full of green, and the dreams stopping",
                     bloom_tell="the dreams have stopped and the growth is thriving")
            for n in alive(state):
                if n != "Pim" and "Pim" in alive(state):
                    feel(state, n, "Pim", 1)
    elif key == "reply_choice" and d.get("x"):
        x = d["x"]
        if pick is None:
            pick = "reply" if boss == x or state["crew"][boss]["feelings"].get(x, 0) >= 2 else "distress"
        d["reply"] = pick
        if pick == "reply":
            d["reply_result"] = f"{x}'s reply went home."
            if boss != x and not d.get("by_you"):
                feel(state, x, boss, 3)
        else:
            state["radio"] = min(100, state["radio"] + 10)
            d["reply_result"] = f"a stronger distress call went out instead of {x}'s reply."
            if not d.get("by_you") and boss != x:
                grudge(state, x, boss, 3, f"{boss} wouldn't let {x}'s reply go home")
    elif key == "answer" and d.get("x"):
        x = d["x"]
        if d.get("reply") == "reply":
            feel_all = [n for n in alive(state) if n != x]
            for n in feel_all:
                feel(state, n, x, 1)
            d.update(answer=f"An answer came back for {x}: three lines about {d.get('home', 'home')}. {x} read them twice "
                            f"and smiled for the first time in days.",
                     answer_topic=f"the three lines that came back for {x}", answer_tell="what the answer said")
        else:
            state["radio"] = min(100, state["radio"] + 5)
            d.update(answer=f"The distress call was heard: a relay buoy picked it up and passed it on. Rescue is closer. "
                            f"{x} hasn't written anything back home.",
                     answer_topic=f"the distress call being heard, and the reply {x} never got to send",
                     answer_tell="the call was heard, and what they would have written home")
    elif key == "sabotage":
        state["radio"] = max(0, state["radio"] - 20)
        if d.get("finder") in alive(state):
            state["crew"][d["finder"]]["mood"] = "furious"
    elif key == "saboteur_found" and d.get("saboteur") in state["crew"]:
        sab = d["saboteur"]
        for n in alive(state):
            if n != sab:
                feel(state, n, sab, -3)
                remember(state, n, f"{sab} cut the radio. {sab} doesn't want us rescued.", big=True)
    elif key == "storm":
        s["power"] = max(0, s["power"] - 15)
        for n in alive(state):
            state["crew"][n]["mood"] = "scared"
            for o in alive(state):
                if o != n and rng.random() < 0.4:
                    feel(state, n, o, -1)   # too many people, too close, too long
    elif key == "storm_end":
        s["power"] = max(0, s["power"] - 5)
        for n in alive(state):
            state["crew"][n]["mood"] = "fine"
            for o in alive(state):
                if o != n:
                    feel(state, n, o, 1)
    elif key == "freighter_choice":
        if pick is None:
            pick = "help" if s["power"] >= 50 else "silent"
        d["freighter"] = pick
        if pick == "help":
            s["power"] = max(0, s["power"] - 20)
            d["freighter_result"] = "send the freighter a fifth of the station's power. Its engines coughed back to life."
        else:
            d["freighter_result"] = "stay silent. Its calls went on for an hour, then stopped."
    elif key == "freighter_end":
        if d.get("freighter") == "help":
            state["radio"] = min(100, state["radio"] + 15)
            d.update(freighter_end="The freighter answered: it's relaying Kestrel's distress call on its way home. "
                                   "Somebody out there will know where they are.",
                     freighter_topic="the freighter carrying their distress call home")
        else:
            d.update(freighter_end="Pim watched the freighter's running lights go out one by one through the "
                                   "greenhouse glass. Nobody has said much since.",
                     freighter_topic="the freighter's lights going out")
            for n in alive(state):
                state["crew"][n]["mood"] = "quiet"
    elif key == "dish_choice":
        x, y = d["x"], d["y"]
        if pick is None:
            pick = "after" if state["crew"][y]["feelings"].get(x, 0) >= 0 else "jump"
        if pick == "after":
            hurt = rng.random() < 0.3
            if hurt and y in alive(state):
                _hurt(state, y, 18)
            feel(state, x, y, 4)
            d.update(dish_result=f"{y} went out after {x} with a spare line and hauled them back by the boot"
                                 + (", and tore a glove doing it." if hurt else "."),
                     dish_topic=f"{y} coming out on the hull after {x}",
                     dish_tell=f"asks {x} if they're hurt, furious and relieved at once")
        else:
            made = rng.random() < 0.6
            if not made:
                _hurt(state, x, 30)
            d.update(dish_result=f"{x} jumped for the airlock alone and " +
                                 ("caught the rail by two fingers." if made else "hit the hatch hard. They're hurt."),
                     dish_topic=f"{x}'s jump for the airlock",
                     dish_tell=f"says nobody was coming out after {x}, and it should have been them")
        d["dish"] = pick
    elif key == "dish_end":
        state["radio"] = min(100, state["radio"] + 15)
        for n in alive(state):
            if n != d["x"]:
                feel(state, n, d["x"], 1)
    elif key == "cook_choice":
        if pick is None:
            pick = rng.choice(["x", "y"])
        win, lose = (d["x"], d["y"]) if pick == "x" else (d["y"], d["x"])
        d.update(winner=win, loser=lose, cook_result=f"{win} won. {lose} is demanding a recount.")
        state["crew"][win]["mood"] = "cheerful"
        state["crew"][lose]["mood"] = "bitter"
        s["food"] = max(0, s["food"] - 3)
    elif key == "cook_end":
        sick = d["loser"] if rng.random() < 0.5 else d["winner"]
        if sick in alive(state):
            _hurt(state, sick, 6)
        d.update(cook_end=f"{sick} spent the night in the med bay after the cook-off. {d['winner']}'s dish is "
                          f"the main suspect, whatever {d['winner']} says.",
                 cook_topic=f"{sick} getting sick after the cook-off")
        if sick == d["winner"]:
            d.update(loser=d["winner"], winner=d["loser"])   # the one who got sick gets the first word
    elif key == "drill":
        for n in alive(state):
            state["crew"][n]["mood"] = "scared" if state["crew"][n]["mood"] == "fine" else state["crew"][n]["mood"]
    elif key == "drill_choice":
        x = d["x"]
        if pick is None:
            pick = "override" if s["power"] >= 40 else "manual"
        if pick == "override":
            s["power"] = max(0, s["power"] - 15)
            d["drill_result"] = "The station dumped power into the lock and the inner door slammed open. Power -15."
        else:
            hurt = rng.random() < 0.35
            if hurt:
                _hurt(state, x, 20)
            d["drill_result"] = (f"A voice talked {x} through the manual release, one bolt at a time" +
                                 (". It took too long: they got a lungful of vacuum." if hurt else ", with seconds to spare."))
        x != state["commander"] and feel(state, x, state["commander"], -4)
        state["crew"][x]["mood"] = "furious"
    elif key == "cat_choice":
        x = d["x"]
        if pick is None:
            pick = "keep" if s["food"] >= 40 else "no"
        d["cat"] = pick
        if pick == "keep":
            d["cat_result"] = "Bolt stays. She already owns the galley."
            for n in alive(state):
                if n != x:
                    feel(state, n, x, 1)
            state["crew"][x]["mood"] = "cheerful"
        else:
            d["cat_result"] = f"No pets on a dying station. {x} is meant to give her up, and hasn't."
            x != state["commander"] and feel(state, x, state["commander"], -3)
            state["crew"][x]["mood"] = "bitter"
    elif key == "cat_end":
        if d.get("cat") == "keep":
            s["food"] = max(0, s["food"] - 2)
            s["oxygen"] = min(100, s["oxygen"] + 6)
            d.update(cat_end="Bolt sat and yowled at one patch of wall until someone looked: a hairline leak, "
                             "hissing air. They sealed it. Bolt got a whole ration pack, and she earned it.",
                     cat_topic="Bolt the cat (she) finding the hairline leak")
        else:
            d.update(cat_end=f"Bolt is still aboard. Everyone has seen {d['x']} sneaking food into the vents for her, "
                             f"and nobody has said a word.",
                     cat_topic=f"{d['x']} still feeding Bolt the cat (she) in secret")
    elif key == "pool_ugly":
        y = d["y"]
        state["crew"][y]["mood"] = "furious"
        if "Rook" in alive(state):
            feel(state, y, "Rook", -3)
    elif key == "pool_end":
        winner = d["x"]
        state["crew"][winner]["mood"] = "cheerful"
        d.update(pool_end=f"The pool paid out. {winner} won three dessert rations on a bet nobody will explain, "
                          f"and Rook is claiming a 'house fee'.",
                 pool_topic=f"{winner}'s winnings and Rook's house fee")
    elif key == "reactor_heat":
        s["power"] = max(0, s["power"] - 8)
        for n in alive(state):
            if state["crew"][n]["mood"] in ("fine", "cheerful"):
                state["crew"][n]["mood"] = "scared"
    elif key == "reactor_choice":
        ok = [n for n in free(state)]
        hero = pick if pick in ok else ("Juno" if "Juno" in ok else (ok[0] if ok else None))
        if not hero:
            d.update(hero="nobody", reactor_result="Nobody went in. The reactor scrammed itself, hard. Power -25.")
            s["power"] = max(0, s["power"] - 25)
            return
        dose = rng.randint(15, 35)
        state["crew"][hero]["health"] -= dose
        s["power"] = min(100, s["power"] + 15)
        for n in alive(state):
            if n != hero:
                feel(state, n, hero, 3)
        remember(state, hero, "I went into the hot room and pulled the reactor rods by hand.", big=True)
        d.update(hero=hero, reactor_result=f"{hero} went into the hot room and pulled the rods by hand. The reactor "
                                            f"cooled. {hero} came out grey and shaking, but walking.")
        if state["crew"][hero]["health"] <= 0:
            state["crew"][hero]["health"] = 1   # it makes them ill, it doesn't kill them on the spot
    elif key == "gravity_off":
        s["food"] = max(0, s["food"] - 2)
        for n in alive(state):
            if state["crew"][n]["mood"] in ("fine", "quiet"):
                state["crew"][n]["mood"] = "cheerful"
    elif key == "gravity_on":
        x, y = d["x"], d["y"]
        if rng.random() < 0.5 and x in alive(state):
            _hurt(state, y, 4)
            feel(state, y, x, 3)
            d.update(gravity_result=f"The gravity snapped back on with no warning. {y} was three metres up. {x} "
                                    f"dived and caught them, mostly.",
                     gravity_topic=f"{x} catching {y} when the gravity came back")
        else:
            _hurt(state, y, 16)
            d.update(gravity_result=f"The gravity snapped back on with no warning. {y} fell from the ceiling and "
                                    f"landed badly. Okafor says it's a cracked rib.",
                     gravity_topic=f"{y}'s fall when the gravity came back")
    elif key == "party_slip":
        d["party_slip"] = rng.choice(story.PARTY_SLIPS)
        s["food"] = max(0, s["food"] - 2)
        for n in alive(state):
            for m in alive(state):
                if n != m:
                    feel(state, n, m, 1) if rng.random() < 0.3 else None
    elif key == "caught":
        for n in free(state):
            state["crew"][n]["room"] = "Bridge"
            state["crew"][n]["plan"] = plan("on the bridge, talking to the voice", "Bridge")
    elif key == "caught_after":
        you = state["identity"]
        choice = pick or "silent"
        hunter = d.get("hunter")
        now = clock_hours(state)
        if choice == "truth":
            you["known"] = True
            state["cut_until"] = 0
            state["suspicion"] = 15
            k = you["key"]
            if k == "mattis":
                for n in alive(state):
                    state["crew"][n]["mood"] = "scared"
                    remember(state, n, "The intercom voice is Mattis. We left him for dead and he heard everything.",
                             big=True)
            elif k == "assessor":
                for feud in state.get("feuds", {}).values():
                    feud["heat"] = max(0, feud.get("heat", 0) - 3)   # the owners are listening: everyone behaves
                for n in alive(state):
                    remember(state, n, "The intercom voice is the owners' assessor. Our rescue depends on its report.",
                             big=True)
            elif k == "sibling" and you.get("sib") in alive(state):
                state["crew"][you["sib"]]["mood"] = "grieving"
                for n in alive(state):
                    remember(state, n, f"The intercom voice is {you['sib']}'s sibling, on a relay ship.", big=True)
            elif k == "relay":
                state["cut_until"] = now + 12   # they let you back on, eventually
                if "Rook" in alive(state):
                    state["crew"]["Rook"]["mood"] = "cheerful"
                for n in alive(state):
                    remember(state, n, "The intercom voice is a bored relay operator, listening to us for fun.",
                             big=True)
            d.update(caught_result=identity_text(state, "truth") + " They left the relay wired in.",
                     caught_topic="what the voice told them it really is")
        elif choice == "lie":
            if rng.random() < 0.5:
                state["cut_until"] = 0
                state["suspicion"] = 20
                for n in alive(state):
                    if state["crew"][n]["mood"] in ("scared", "quiet", "bitter"):
                        state["crew"][n]["mood"] = "fine"
                d.update(caught_result="The voice said it was a rescue coordinator, keeping them calm until a ship "
                                       "could reach them. They believed it. Mostly. They left the relay in.",
                         caught_topic="the voice saying it's a rescue coordinator, and whether to believe it")
            else:
                state["cut_until"] = now + CUT_HOURS + 12
                if hunter in alive(state):
                    state["crew"][hunter]["mood"] = "furious"
                d.update(caught_result=f"The voice claimed to be a rescue coordinator. {hunter or 'Someone'} asked "
                                       f"for a ship's name and a call sign, and the voice had neither. They pulled "
                                       f"the wires.",
                         caught_topic="the voice lying to them about being a rescue coordinator")
        else:
            state["cut_until"] = now + CUT_HOURS
            d.update(caught_result="The voice said nothing at all. After a long minute, "
                                   f"{hunter or state['commander']} pulled the wires. The intercom is dead for a day.",
                     caught_topic="the voice that wouldn't say a word")
    elif key == "contact_choice":
        x = d["insider"]
        if pick == "yes" and x in alive(state):
            state["contact"] = {"name": x, "trust": 3, "last_favor": -99}
            d["contact_result"] = (f"{x} is your contact now. Once a day you can ask {x} a favour: cover for you, "
                                   f"dig up a secret, or plant proof on someone. Don't turn on {x}: {x} knows what "
                                   f"you sound like.")
        else:
            state["suspicion"] = min(100, state.get("suspicion", 0) + 20)
            d["contact_result"] = (f"You said nothing. {x} took that as an answer, and has started asking the others "
                                   f"if they've noticed anything odd about the intercom. Suspicion +20.")
    elif key == "runner_prep":
        r, f = d["runner"], d["friend"]
        d["warned"] = pick == "warn"
        if pick == "warn":
            catcher = next((n for n in free(state) if n not in (r, f)), None)
            d.update(runner_result=f"A voice woke the whole station: someone's at the pod. {catcher or 'The crew'} got "
                                   f"to the airlock with {r} halfway into the pod and {f} holding the bags.",
                     runner_topic=f"being caught running for the pod", runner_tone="caught red-handed, ugly",
                     runner_move=f"tells {f} it's over, they've been caught")
        else:
            d.update(runner_result=f"{r} and {f} are in the airlock, sealing the pod's bags. Nobody "
                                   f"else has noticed.",
                     runner_topic="leaving everyone else behind tonight", runner_tone="whispering, guilty, scared",
                     runner_move="asks if they're really doing this")
    elif key == "runner_end":
        r, f = d["runner"], d["friend"]
        if d.get("warned") and r in alive(state):
            state["crew"][r]["locked"] = 10
            state["crew"][r]["room"] = "Quarters"
            state["crew"][r]["mood"] = "furious"
            if r not in state["stats"]["locked_up"]:
                state["stats"]["locked_up"].append(r)
            others = [n for n in alive(state) if n not in (r, f)]
            for n in others:
                feel(state, n, r, -3)
                if f in alive(state):
                    feel(state, n, f, -2)
                remember(state, n, f"{r} and {f} tried to sneak off in the pod and leave us.", big=True)
            new_keeper = max(others, key=lambda n: sum(state["crew"][o]["feelings"][n] for o in others if o != n)) \
                if others else r
            state["key"] = new_keeper
            post(state, "drama", "Stopped at the pod", f"{r} is locked in quarters, and {new_keeper} has the pod key "
                 f"now. {f} says they were only carrying bags. Nobody believes it.")
            return
        left = [n for n in alive(state) if n not in (r, f)]
        end(state, "pod", "The escape pod launched",
            f"{r} and {f} slipped away in the pod. " + (f"Left behind: {', '.join(left)}." if left else "Nobody was left."),
            [r, f])
    elif key == "finale_start":
        n = len(alive(state))
        d["seats"] = n - 1 if n >= 4 else n
        if n >= 4:
            d.update(seats_text=f"there is room for {d['seats']}. Not one more.",
                     seats_topic=f"there being room for only {d['seats']}")
        else:
            d.update(seats_text="there is room for everyone who's left.", seats_topic="going home at last")
        for p in alive(state):
            remember(state, p, "A ship is coming at first light. " + d["seats_text"].capitalize(), big=True)
    elif key == "finale_choice":
        people = alive(state)
        if len(people) <= d["seats"]:
            d.update(stayer="nobody", finale_result="Somebody did the arithmetic again: there's room for everyone. "
                                                     "Nobody has to stay.")
            return
        if pick not in people:   # nobody called it: the station decides who it can do without
            pick = min(people, key=lambda n: sum(state["crew"][o]["feelings"][n] for o in people if o != n))
        d["stayer"] = pick
        d["close"] = _closest(state, pick, [n for n in people if n != pick]) or "someone"
        state["crew"][pick]["mood"] = "quiet"
        for o in people:
            if o != pick:
                feel(state, o, pick, 2)
        d["finale_result"] = (f"{d['decider']} decided: {pick} stays behind on Kestrel. " if not d.get("by_you") else
                              f"The voice on the intercom said one name, and nobody argued: {pick} stays behind. ")
        d["finale_result"] += f"{pick} took it better than anyone expected."
    elif key == "finale_end":
        people = alive(state)
        stayer = d.get("stayer")
        boarding = [n for n in people if n != stayer]
        news = (" The pilot mentioned the original rescue was cancelled weeks ago. Everyone looked at Vex."
                if "cancelled" in secret(state, "Vex") else "")
        if stayer in people and state.get("key") == stayer:
            end(state, "rescue", "First light", f"The hauler came at first light for {', '.join(boarding)}. And an hour "
                f"before dawn the escape pod launched: {stayer} had the key all along, and wasn't staying anywhere. "
                f"Everyone got out.{news}")
        elif stayer in people:
            end(state, "rescue", "First light", f"The hauler came at first light. {', '.join(boarding)} went aboard. "
                f"{stayer} stood at the airlock window and waved until they were gone.{news}", boarding)
        else:
            end(state, "rescue", "First light", f"The hauler came at first light for {', '.join(people)}. "
                f"Everyone went home.{news}")
    elif key == "bday_save":
        state["supplies"]["food"] = max(0, state["supplies"]["food"] - 2)
    elif key == "bday_choice":
        x = d.get("x")
        if pick is None:
            pick = "party" if state["supplies"]["food"] >= 40 else "card"
        d["bday"] = pick
        if pick == "party":
            state["supplies"]["food"] = max(0, state["supplies"]["food"] - 10)
            for n in alive(state):
                state["crew"][n]["mood"] = "cheerful"
                for o in alive(state):
                    if o != n:
                        feel(state, n, o, 1)
            d["bday_result"] = (f"a real party in the galley: a lumpy sugar cake with one candle, and everyone "
                                f"singing badly. {x} laughed until they cried.")
        else:
            if x in state["crew"]:
                for n in alive(state):
                    if n != x:
                        feel(state, x, n, 1)
            d["bday_result"] = f"just a card, made from a ration label, signed by everyone. {x} has read it a dozen times."
    elif key == "bday_end":
        x = d.get("x")
        if d.get("bday") == "party":
            d.update(bday_end=f"For a whole day nobody fought. Someone pinned the candle stub above the galley door, "
                              f"and {x} touches it every time they walk past.",
                     bday_topic="the candle stub over the galley door")
        else:
            d.update(bday_end=f"{x} keeps the card in a breast pocket. Yesterday {x} was seen reading it on night "
                              f"watch, smiling.",
                     bday_topic="the card everyone signed")
        if x in state["crew"] and state["crew"][x]["alive"]:
            state["crew"][x]["mood"] = "cheerful"
    elif key == "knock_choice":
        if pick is None:
            pick = "open" if "Juno" in free(state) else "weld"
        d["knock"] = pick
        if pick == "open":
            for n in alive(state):
                state["crew"][n]["health"] = min(100, state["crew"][n]["health"] + 10)
            d["knock_result"] = ("open the hatch. A battered cargo drone tumbled in, still tapping with a bent arm. "
                                 "Its hold was full of medical supplies.")
        else:
            d["knock_result"] = "weld every hatch shut. The knocking stopped. Nobody knows what it was."
    elif key == "knock_end":
        if d.get("knock") == "open":
            state["radio"] = min(100, state["radio"] + 5)
            d.update(knock_end="The drone's tag says a relay station sent it out months ago, looking for anyone alive. "
                               "Juno pulled its transmitter for radio parts. Somebody out there was looking.",
                     knock_topic="the drone that was out looking for survivors")
        else:
            d.update(knock_end="Two nights after the welding, Pim swore he heard three knocks from inside the cold "
                               "section. Nobody went to look.",
                     knock_topic="the three knocks Pim heard from inside the cold section")
            if "Pim" in alive(state):
                state["crew"]["Pim"]["mood"] = "scared"
    elif key == "holder_clue" and d.get("holder") in state["crew"]:
        for n in alive(state):
            if n != d["holder"]:
                feel(state, n, d["holder"], -1)
    elif key == "holder_admits" and d.get("holder") in state["crew"]:
        h = d["holder"]
        c = _closest(state, h, [n for n in alive(state) if n != h])
        if c:
            d["close"] = c
            feel(state, c, h, 1)
    elif key == "container_choice" and d.get("holder") in state["crew"]:
        h = d["holder"]
        if pick is None:
            pick = "give" if state["crew"][boss]["feelings"].get(h, 0) >= 0 or boss == h else "open"
        d["container"] = pick
        if pick == "open":
            for n in alive(state):
                if n != h:
                    feel(state, n, h, -2)
                    remember(state, n, f"{h}'s old container had {d['contents']}.", big=True)
            d["container_result"] = f"it was opened in the galley in front of everyone. Inside: {d['contents']}. {h} just stood there."
            if not d.get("by_you") and boss != h:
                grudge(state, h, boss, 4, f"{boss} opened {h}'s container in front of everyone")
        elif pick == "give":
            if not d.get("by_you") and boss != h:
                feel(state, h, boss, 3)
            d["container_result"] = f"{h} got it back unopened, and hasn't let it out of their sight since."
        else:
            d["container_result"] = f"it went out the airlock unopened. {h} watched it tumble away and didn't say a word."
            state["crew"][h]["mood"] = "quiet"
    elif key == "letter":
        for n in alive(state):
            remember(state, n, "Mattis knew the scrubbers were being shorted on purpose. Then he died.", big=True)
    elif key == "culprit_clue" and d.get("culprit") in state["crew"]:
        for n in alive(state):
            if n != d["culprit"]:
                feel(state, n, d["culprit"], -1)
    elif key == "verdict" and d.get("culprit") in state["crew"]:
        c = d["culprit"]
        if pick is None:
            pick = "quiet" if c == boss else "lock"
        person = state["crew"][c]
        if pick == "lock" and person["alive"]:
            person.update(locked=12, room="Quarters", mood="furious")
            for n in alive(state):
                if n != c:
                    feel(state, n, c, -2)
            d["verdict_text"] = f"{c} is locked in quarters."
        elif pick == "explain":
            for n in alive(state):
                if n != c:
                    feel(state, n, c, -1)
                    remember(state, n, f"{c} shorted the scrubbers {d['motive']}, and Mattis died. {c} said sorry to all of us.", big=True)
            d["verdict_text"] = f"{c} told everyone why, and said sorry."
        else:
            if "Okafor" in alive(state) and c not in state["crew"]["Okafor"]["knows"]:
                state["crew"]["Okafor"]["knows"].append(c)
            d["verdict_text"] = "Only Okafor knows. It stays quiet, for now."
        d["verdict"] = pick


def _fire(state, arc, stage, rng):
    """Play one turn of a thread: its effect, the feed, everyone's mind, and the scene about it."""
    if stage.get("final"):   # the last turn ends the game: the ending says it all
        _arc_effect(state, arc, stage["effect"], rng)
        return
    if stage.get("effect"):
        _arc_effect(state, arc, stage["effect"], rng)
    if stage.get("last_clue") and _open_guess(state, arc["id"]):
        _open_guess(state, arc["id"])["clues_done"] = True
    fill = _fill(state, arc)
    title, text, mind = (stage[k].format(**fill) for k in ("title", "text", "mind"))
    if stage.get("hidden"):   # between you and one of them: it goes in your log, not into anyone's head
        post(state, "you", title, text)
        return
    post(state, "story", title, text)
    arc["outcome"] = mind
    if stage.get("guess"):
        open_guess(state, arc, stage)
    hide = stage.get("effect") == "verdict" and arc["data"].get("verdict") == "quiet"
    minds = state.setdefault("minds", [])
    if not hide:
        minds.append({"at": clock_hours(state), "text": mind, "arc": arc["id"]})
        del minds[:-6]
        for n in alive(state):
            remember(state, n, mind)
    state["today"].append(title.lower())
    sc = stage.get("scene")
    if sc:
        avoid = arc["data"].get(sc["not"]) if sc.get("not") else None
        a = _arc_person(state, sc["a"], arc["data"], avoid=avoid)
        b = _arc_person(state, sc["b"], arc["data"], taken=(a,), avoid=avoid) if a else None
        if a and b and sc.get("group"):
            more = [n for n in free(state) if n not in (a, b)]
            rng.shuffle(more)
            people = [a, b] + more[:sc["group"] - 2]
            if len(people) >= 3:
                state["story_scene"] = {"people": people, "room": sc.get("room"), "title": title, "mind": mind,
                                        "topic": sc["topic"].format(**fill), "tone": sc["tone"],
                                        "stand": sc.get("stand"), "warm": sc.get("warm", 0),
                                        "plan": [[who, move.format(**fill)] for who, move in sc["group_plan"]]}
                return
        if a and b:
            state["story_scene"] = {"a": a, "b": b, "title": title, "mind": mind,
                                    "topic": sc["topic"].format(**fill), "tone": sc["tone"],
                                    "want": [w.format(**fill) for w in sc["want"]],
                                    "plan": [[who, move.format(**{**fill, "b": b, "a": a})] for who, move in sc["plan"]]}


def _ask(state, arc, stage):
    """A story choice: the player gets a card with buttons, and CHOICE_HOURS to pick."""
    fill = _fill(state, arc)
    options = _choice_options(state, arc, stage)
    key = f"{arc['id']}:{arc['stage']}"
    question = stage["choice"]["question"].format(**fill)
    state["choice"] = {"key": key, "arc": arc["id"], "question": question, "options": options,
                       "due": clock_hours(state) + story.CHOICE_HOURS, "picked": None}
    post(state, "choice", stage["title"].format(**fill), question)
    state["feed"][-1].update(choice=options, choice_key=key, cost=COSTS["choose"],
                             silent=stage["choice"].get("silent") is not None)   # only you were asked


# ---------------------------------------------------------------- guesses: you solve the mysteries
def _guess_pool(state, arc, pool):
    names = {"walkers": [n for n in story.CLUES], "culprits": list(story.CULPRITS), "holders": list(story.HOLDERS),
             "saboteurs": list(story.SABOTEURS)}[pool]
    return [n for n in names if n in state["crew"]]


def open_guess(state, arc, stage):
    g = stage["guess"]
    answer = arc["data"].get(g["answer"])
    if not answer:
        return
    state.setdefault("guesses", []).append({
        "arc": arc["id"], "title": story.ARCS[arc["id"]]["title"], "question": g["question"],
        "options": _guess_pool(state, arc, g["pool"]), "answer": answer,
        "picked": None, "early": False, "clues_done": bool(stage.get("last_clue")), "right": None})
    post(state, "guess", f"Solve it: {story.ARCS[arc['id']]['title']}", g["question"] +
         " Make your guess before the truth comes out. Right earns signal back, more if you call it before the last clue.")


def _open_guess(state, arc_id):
    return next((g for g in state.get("guesses", []) if g["arc"] == arc_id and g["right"] is None), None)


def guess(state, arc_id, name):
    """The player names who they think it is. One guess per mystery, free. False if it can't be taken."""
    g = _open_guess(state, arc_id)
    if not g or g["picked"] or name not in g["options"]:
        return False
    g["picked"], g["early"] = name, not g["clues_done"]
    post(state, "you", "Your guess", f"{g['question']} You think it's {name}.")
    return True


def settle_guess(state, arc):
    g = _open_guess(state, arc["id"])
    if not g:
        return
    g["right"] = g["picked"] == g["answer"]
    if not g["picked"]:
        g["right"] = False
        post(state, "you", "No guess", f"You never named anyone for {g['title'].lower()}. It was {g['answer']}.")
        return
    if g["right"]:
        won = story.GUESS_RIGHT + (story.GUESS_EARLY if g["early"] else 0)
        state["signal"] = min(SIGNAL_MAX, state["signal"] + won)
        state["stats"]["guessed"] = state["stats"].get("guessed", 0) + 1
        post(state, "you", "You called it", f"It was {g['answer']}, just as you said"
             + (", and before the last clue" if g["early"] else "") + f". +{won} signal.")
    else:
        post(state, "you", "Not quite", f"You named {g['picked']}. It was {g['answer']}.")


def choose(state, key, option):
    """The player picks an option on the open story choice. False if there's nothing to pick."""
    c = state.get("choice")
    if not c or c["key"] != key or c["picked"]:
        return False
    label = dict(c["options"]).get(option)
    if not label:
        return False
    c["picked"] = option
    state.setdefault("calls", []).append(f"{story.ARCS[c['arc']]['title']}: {label}")
    post(state, "you", "You decided", f"{c['question']} You chose: {label}.")
    return True


URGENT = ("caught", "finale", "runner", "contact")   # these don't wait for the station to calm down


CAST = ("x", "y", "hunter", "runner", "friend", "stayer", "winner", "loser", "hero", "insider")


def _cast_lost(state, arc):
    """Someone this thread is about has died: it can't go on without them. The finale goes on regardless."""
    if arc["id"] == "finale":
        return None
    for role in CAST:
        n = arc.get("data", {}).get(role)
        if isinstance(n, str) and n in state["crew"] and not state["crew"][n]["alive"]:
            return n
    return None


def _cut(state, arc):
    arc["stage"] = len(story.ARCS[arc["id"]]["stages"])
    arc["outcome"] = arc.get("outcome") or "cut short"
    if story.ARCS[arc["id"]].get("adventure"):
        state["adventure_ended"] = clock_hours(state)
    if (state.get("choice") or {}).get("arc") == arc["id"]:
        state.pop("choice")


def story_tick(state, rng):
    """Move the story threads on: at most one new turn an hour, so each one lands. While the station is still
    reacting to something that just happened (your doing, a fight), the story waits its turn."""
    for arc in state.get("arcs", []):   # threads whose people have died end where they are
        if arc["stage"] < len(story.ARCS[arc["id"]]["stages"]) and _cast_lost(state, arc):
            _cut(state, arc)
    urgent = [a for a in state.get("arcs", []) if a["id"] in URGENT and a["stage"] < len(story.ARCS[a["id"]]["stages"])]
    if recent_news(state) and not urgent:
        return
    c = state.get("choice")
    if c:   # a choice is open: it settles when you pick, or when time runs out
        arc = next((a for a in state.get("arcs", []) if a["id"] == c["arc"]), None)
        if not arc:
            state.pop("choice")
            return
        if not c["picked"] and clock_hours(state) < c["due"]:
            return
        state.pop("choice")
        stage = story.ARCS[arc["id"]]["stages"][arc["stage"]]
        arc["data"]["pick"] = c["picked"]
        arc["data"]["by_you"] = bool(c["picked"])
        silent = stage["choice"].get("silent")   # a choice only you were asked: nobody else decides it
        arc["data"]["decider"] = "The voice on the intercom" if c["picked"] else "Nobody" if silent is not None \
            else state["commander"]
        if not c["picked"] and silent is None:
            post(state, "you", "Too late", f"Nobody heard from you, so {state['commander']} decided.")
        elif not c["picked"] and silent:
            post(state, "you", "You stayed silent", silent.format(**_fill(state, arc)))
        _advance(state, arc, stage, rng)
        return
    for arc in state.get("arcs", []):
        stages = story.ARCS[arc["id"]]["stages"]
        if arc["stage"] >= len(stages):
            continue
        stage = stages[arc["stage"]]
        if not _arc_ready(state, arc, stage):
            continue
        if stage.get("reveal"):
            settle_guess(state, arc)
        if stage.get("choice") and _choice_options(state, arc, stage) and not state["ending"]:
            _ask(state, arc, stage)
            return
        _advance(state, arc, stage, rng)
        return   # one turn of the story an hour


def _advance(state, arc, stage, rng):
    _fire(state, arc, stage, rng)
    stages = story.ARCS[arc["id"]]["stages"]
    arc["stage"] += 1
    if arc["stage"] >= len(stages) and story.ARCS[arc["id"]].get("adventure"):
        state["adventure_ended"] = clock_hours(state)
    if arc["stage"] < len(stages):
        nxt = stages[arc["stage"]]
        arc["due"] = (nxt["at"][0] * 24 + nxt["at"][1]) if "at" in nxt else \
            clock_hours(state) + nxt["after"] if "after" in nxt else \
            (state["day"] + 1) * 24 + 7 if nxt.get("dawn") else None


def story_so_far(state):
    """For the ending screen: how each thread turned out."""
    out = []
    for arc in state.get("arcs", []):
        a = story.ARCS[arc["id"]]
        if arc["stage"] == 0:
            continue
        done = arc["stage"] >= len(a["stages"])
        outcome = arc.get("outcome")
        if arc["id"] == "finale" and state.get("ending") and state["ending"].get("title") == "First light":
            outcome, done = state["ending"]["text"], True   # the hauler came: that is how the last night ended
        elif arc["id"] == "contact" and not outcome:
            who = (state.get("contact") or {}).get("name") or arc["data"].get("insider")
            outcome = (f"{who} worked out you were real, and became your contact." if state.get("contact")
                       else f"{who} worked out you were real." if who else "")
            done = done or bool(state.get("contact"))
        if not outcome:
            out.append(f"{a['title']}: it was still unfolding when it all ended.")
            continue
        out.append(f"{a['title']}: {outcome}" + ("" if done else " The rest never played out."))
    return out


def on_mind(state):
    """The story's latest turns that everyone is still thinking about, newest first."""
    now = clock_hours(state)
    return [m["text"] for m in reversed(state.get("minds", [])) if now - m["at"] <= STORY_MIND_HOURS]


def hook(state, a, b, rng):
    """One or two concrete things on everyone's mind right now, taken from the game."""
    s, found = state["supplies"], []
    just = recent_news(state)[-2:]
    if s["oxygen"] < 40:
        found.append(f"The oxygen reserve reads {s['oxygen']}% and the scrubbers are laboring.")
    if s["power"] < 45:
        found.append(f"Power is at {s['power']}%; half the corridor lights are off and the heaters are cold.")
    if s["food"] < 30:
        found.append(f"Food stores are at {s['food']}%.")
    sick = [n for n in state["sick"] if state["crew"][n]["alive"]] if state["cough_known"] else []
    if sick:
        found.append(f"{sick[0]} has been coughing all day.")
    locked = [n for n, p in state["crew"].items() if p["alive"] and p.get("locked")]
    if locked:
        found.append(f"{locked[0]} is locked in quarters after the last vote.")
    if state["today"]:
        found.append(f"Earlier today: {state['today'][-1].rstrip('.')}.")
    gone = [d for d in state.get("deaths", []) if clock_hours(state) - d["at"] <= GRIEF_HOURS]
    if gone:
        g = gone[-1]["name"]
        mourners = [n for n in (a, b) if state["crew"][n].get("mourning") == g]
        grief = (f"{g} died not long ago; {g}'s seat at the galley table is still empty."
                 + (f" {mourners[0]} isn't sleeping, and it shows." if mourners else ""))
    else:
        grief = None
    if "Sable" in state["crew"] and state["day"] - state.get("arrived_day", -9) < 1:
        found.append("A stranger, Sable, docked recently and nobody knows what to make of them.")
    # the voice on the intercom becomes part of the story once it has been busy
    if state.get("hunt"):
        found.insert(0, f"{state['hunt']['who']} is tracing the intercom, sure someone is using it to set the crew "
                        f"against each other.")
    elif intercom_cut(state):
        found.append("The intercom is dead: they found where the meddling voice came in and pulled the wires.")
    elif state.get("suspicion", 0) >= 40:
        found.append("Everyone has started to wonder who keeps stirring things up over the intercom.")
    if state["broadcast"]:
        found.append("Since the station-wide broadcast, everyone wonders whose voice is on the intercom.")
    elif state["stats"].get("calls", 0) >= 3 and rng.random() < 0.5:
        found.append("Someone keeps talking to people over the intercom, and nobody knows whose voice it is.")
    if not found:
        found.append(f"The long-range array is {state['radio']}% repaired; still nothing on the distress band.")
    rng.shuffle(found)
    if just:   # what just happened comes first, and they have to react to it
        return "Just happened, and both of them react to it: " + " ".join(just)
    if grief and rng.random() < 0.6:   # an empty seat is hard to talk around
        return grief
    story_now = on_mind(state)
    if story_now and rng.random() < 0.6:   # what's going on on the station, not just the air
        return f"On everyone's mind: {story_now[0]}"
    return found[0]


def partner(state, name):
    for a, b in state["couples"]:
        if name in (a, b):
            return b if name == a else a
    return None


def update_couples(state):
    """Two people who both feel 6 or more get together; a couple that sours below 0 splits."""
    for a, b in list(state["couples"]):
        pa, pb = state["crew"][a], state["crew"][b]
        if pa["feelings"][b] < 0 or pb["feelings"][a] < 0:
            state["couples"].remove([a, b])
            feel(state, a, b, -2)
            feel(state, b, a, -2)
            for x, y in ((a, b), (b, a)):
                remember(state, x, f"{y} and I split up.", big=True)
            state["today"].append(f"{a} and {b} broke up")
            post(state, "drama", "A breakup", f"{a} and {b} are not together any more.")
    people = alive(state)
    for a in people:
        for b in people:
            if a < b and not partner(state, a) and not partner(state, b) \
                    and state["crew"][a]["feelings"][b] >= 6 and state["crew"][b]["feelings"][a] >= 6:
                state["couples"].append([a, b])
                state["stats"]["couples"] += 1
                state["stats"]["paired"] += [x for x in (a, b) if x not in state["stats"]["paired"]]
                for x, y in ((a, b), (b, a)):
                    remember(state, x, f"{y} and I are together now.", big=True)
                state["today"].append(f"{a} and {b} got together")
                state["quiet_streak"] = 0
                post(state, "event", "A new couple", f"{a} and {b} are together now. Everyone noticed.")
                state["stats"]["couples"] = state["stats"].get("couples", 0) + 1


def sickness(state, rng):
    """Only when the stranger's secret is the cough: it spreads by sharing a room."""
    if "Sable" not in state["crew"] or "sickness" not in secret(state, "Sable"):
        return
    sick, crew = state["sick"], state["crew"]
    for name in alive(state):
        if name in sick or name in state["immune"]:
            continue
        near = [n for n in sick if crew[n]["alive"] and crew[n]["room"] == crew[name]["room"]]
        if near and rng.random() < 0.08:
            sick.append(name)
            remember(state, name, "I've picked up a cough I can't shake.")
            if not state["cough_known"] and len(sick) >= 2:
                state["cough_known"] = True
                post(state, "event", "A cough is going around",
                     "Two people are coughing now. Nobody will say where it came from.")
    medic = "Okafor" in free(state) and crew["Okafor"]["room"] == "Med Bay"
    for name in list(sick):
        person = crew[name]
        if not person["alive"]:
            sick.remove(name)
            continue
        person["health"] -= 2
        if medic and person["room"] == "Med Bay" and rng.random() < 0.25:
            sick.remove(name)
            state["immune"].append(name)
            remember(state, name, "Okafor got rid of my cough.")
            post(state, "event", f"{name} is over the cough", "Okafor kept them in the Med Bay until it broke.")
            if name == "Sable" and "Sable" not in crew["Okafor"]["knows"]:
                crew["Okafor"]["knows"].append("Sable")
                remember(state, "Okafor", f"Treating Sable, I worked it out: {secret(state, 'Sable')}.", big=True)


def alive(state):
    return [n for n, p in state["crew"].items() if p["alive"]]


def free(state):
    return [n for n in alive(state) if not state["crew"][n]["locked"]]


def rumor_for(me, b):
    """The first piece of gossip that isn't about the person you'd be telling."""
    return next((r for r in me["rumors"] if not re.search(rf"\b{b}\b", r)), "")


LADDER = ("grudge", "threat", "fight", "seize")


def feuding_lately(state, scenes=4):
    """How many of the last few scenes were someone's grudge playing out."""
    beats = [e.get("beat") for e in state["feed"] if e.get("beat")][-scenes:]
    return sum(b in LADDER for b in beats)


def violent_lately(state, hours=10):
    """A fight or a lockup in the last few hours: the station needs to breathe before the next one."""
    now = clock_hours(state)
    return any(e.get("beat") in ("fight", "seize") and now - ((e["day"] - 1) * 24 + e["hour"]) < hours
               for e in state["feed"][-30:])


def choose_beat(state, a, b, rng):
    me, other = state["crew"][a], state["crew"][b]
    todo = me["plan"] or {}
    intent = todo.get("intent") if todo.get("target") == b else None
    if intent == "confront" and b in me["knows"] and b not in me["confronted"]:
        return "exposed"
    if intent == "accuse" and todo.get("rumor"):
        return "accuse"
    if intent == "feud" and feuding_lately(state) >= 2:
        intent = None   # the station has had enough of feuds this morning: other people get a scene
    if intent == "feud":
        h = heat(state, a, b)
        calm = not violent_lately(state)
        if h >= 9 and allies_against(state, a, b) and calm:
            return "seize"
        if h >= 7 and calm:   # 8 before adventures and group scenes took some of the hours
            return "fight"
        if h >= 5 and state.get("last_beat", {}).get("+".join(sorted((a, b)))) not in ("threat", "fight", "seize"):
            # no second ultimatum straight after the first: they have it out instead
            return "threat"
        return "grudge"
    if intent == "gossip" and rumor_for(me, b):
        return "rumor"
    if b in me["knows"] and b not in me["confronted"] and rng.random() < 0.5:
        return "exposed"
    if rumor_for(me, b) and rng.random() < 0.7:
        return "rumor"
    liking = me["feelings"][b]
    weights = {
        "bond": 3 + max(liking, 0), "argue": 2 + max(-liking, 0), "probe": 3,
        "slip": 2, "scheme": 1 + max(liking, 0) / 2,
    }
    if intent == "shadow":
        weights["probe"] += 6
    elif intent == "court":
        weights["bond"] += 5
        weights["scheme"] += 2
    elif intent == "watch":
        weights["probe"] += 3
        weights["argue"] += 2
    if min(state["supplies"].values()) < 35:
        weights["argue"] += 4
    # not the same beat twice running for a pair
    last = state.get("last_beat", {}).get("+".join(sorted((a, b))))
    if last in weights:
        weights[last] = 0
    return rng.choices(list(weights), list(weights.values()))[0]


def scene(state, room, a, b, model, rng, beat=None):
    beat = beat or choose_beat(state, a, b, rng)
    if beat == "scheme" and len(alive(state)) < 3:
        beat = "bond"  # nobody left to plot against
    if beat == "seize" and not allies_against(state, a, b):
        beat = "fight"
    state.setdefault("last_beat", {})["+".join(sorted((a, b)))] = beat
    me = state["crew"][a]
    low = min(state["supplies"], key=state["supplies"].get)
    others = [n for n in alive(state) if n not in (a, b)] or [b]
    target = min(others, key=lambda n: me["feelings"][n] + rng.random())
    rumor = rumor_for(me, b) or (me["rumors"][0] if me["rumors"] else "")
    if beat == "accuse":
        rumor = (me["plan"] or {}).get("rumor") or rumor
    crisis = state.get("crisis") or {}
    fill = {"a": a, "b": b, "low": low, "target": target, "rumor": rumor,
            "b_secret": secret(state, b), "crisis": crisis_text(state), "hurt": crisis.get("hurt") or "someone",
            "why": feud_why(state, a, b), "ally": (allies_against(state, a, b) or ["someone"])[0],
            "room_of_b": "the " + CREW[b]["home"]}
    fill["rumor_you"] = you_form(rumor, b) if rumor else ""
    fill["a_past"], fill["b_past"] = story.PAST.get(a, {}).get("past", ""), story.PAST.get(b, {}).get("past", "")
    topics = ["what each of them will do first if they get off this station",
              "something small that's still good on the station, and why it matters to them",
              "the dumbest thing either of them has done out here, which they can laugh about now"]
    if fill["a_past"]:
        topics += [f"{a}'s life before Kestrel: {a} {fill['a_past']}"] * 2
    if state["crew"][a].get("life"):
        topics.append(f"what {a} once said about their own life: \"{state['crew'][a]['life'][-1]}\"")
    close = [o for o in alive(state) if o not in (a, b) and abs(state["crew"][a]["feelings"][o]) >= 4]
    if close:
        c = rng.choice(close)
        topics.append(f"{c}, who isn't here: how each of them really feels about {c}")
    if partner(state, a) and partner(state, a) != b:
        topics.append(f"{a} and {partner(state, a)}: how it's going between them")
    fill["bond_topic"] = rng.choice(topics)
    tale = state.pop("story_scene", None) if beat == "story" else None
    if beat == "story":
        tale = tale or {"title": "the news", "mind": "", "topic": "what's been happening", "tone": "quiet",
                        "want": ["to talk", "to listen"], "plan": [[0, "brings it up"], [1, "answers"]]}
        fill.update(story_title=tale["title"], story_mind=tale["mind"], story_topic=tale["topic"],
                    story_want_a=tale["want"][0], story_want_b=tale["want"][1], story_plan=tale["plan"])
    direction = BEATS[beat][0].format(**fill)

    couple = partner(state, a) == b
    tone = "tender and a little awkward" if couple and beat == "bond" else tale["tone"] if tale else TONE[beat]
    lines, error = [], None
    if model:
        prompt = scene_prompt(state, room, a, b, beat, fill, tone, low, rng)
        topic = TOPIC[beat].format(**fill)
        planned = len(fill.get("_order", [])) or 3
        best, chosen = None, []
        for _ in range(DRAFTS):  # write a second draft unless the first reads clean; keep the better
            try:
                parsed = parse_lines(ask_model(model, prompt), (a, b), any_name=True)[:planned]
                for line, who in zip(parsed, fill.get("_order", [])):   # who speaks when is ours to decide
                    line[0] = who
                parsed = [l for l in parsed if l[0] in (a, b)]
                got = []
                for who, said in clean_lines(state, parsed, (a, b), topic):
                    if got and got[-1][0] == who:   # a line between them was thrown out: one speaker, one turn
                        if len((got[-1][1] + " " + said).split()) <= 24:
                            got[-1][1] += " " + said
                        continue
                    got.append([who, said])
            except (OSError, ValueError, KeyError, IndexError) as e:
                error = str(e)
                break
            if len(got) < 2 or len({w for w, _ in got}) < 2:   # a monologue isn't a scene: try again
                continue
            score, spots = badness(state, got, a, b, topic, planned, beat)
            if best is None or score < best:
                best, lines, chosen = score, got, spots
            if not spots and sum(in_voice(w, s) for w, s in got) * 2 >= len(got):
                break
    stand_in = not lines
    news = [n for n in state.get("news", []) if clock_hours(state) - n["at"] <= NEWS_HOURS
            and n["title"] in STAND_IN_NEWS]
    used = state.setdefault("stand_ins", [])
    fresh = [(n["title"], i) for n in news for i in range(len(STAND_IN_NEWS[n["title"]]))
             if f"{n['title']}{i}" not in used]
    first = fresh and not any(u.startswith(fresh[-1][0]) for u in used)   # nobody has mentioned it yet
    if stand_in and fresh and (first or rng.random() < 0.8):
        title, i = fresh[-1]
        used.append(f"{title}{i}")
        pair = (b, a) if a == "Sable" and "pod" in title.lower() else (a, b)   # Sable doesn't wonder about Sable
        lines = [[who, text] for who, text in zip(pair, STAND_IN_NEWS[title][i])]
    elif stand_in and beat == "story" and a in story.STAND_IN_VOICED and b in story.STAND_IN_VOICED:
        opens, replies = story.STAND_IN_VOICED[a]["open"], story.STAND_IN_VOICED[b]["reply"]
        ok_o = [k for k in range(len(opens)) if not wrong_time(state, opens[k])] or list(range(len(opens)))
        ok_r = [k for k in range(len(replies)) if not wrong_time(state, replies[k])] or list(range(len(replies)))
        i = rng.choice([k for k in ok_o if f"open{a}{k}" not in used] or ok_o)
        j = rng.choice([k for k in ok_r if f"reply{b}{k}" not in used] or ok_r)
        used += [f"open{a}{i}", f"reply{b}{j}"]
        del used[:-30]
        lines = [[a, as_said_by(a, opens[i])], [b, as_said_by(b, replies[j])]]
    elif stand_in:
        used = state.setdefault("stand_ins", [])
        fits = [i for i in range(len(STAND_IN[beat])) if not any(wrong_time(state, t) for t in STAND_IN[beat][i])]
        options = [i for i in fits if f"{beat}{i}" not in used] or fits or range(len(STAND_IN[beat]))
        pick = rng.choice(list(options))
        used.append(f"{beat}{pick}")
        del used[:-30]
        lines = [[who, as_said_by(who, text.format(**fill))] for who, text in zip((a, b), STAND_IN[beat][pick])]

    summary = {
        "bond": f"{a} and {b} shared a quiet moment." if couple else f"{a} and {b} got along.",
        "argue": f"{a} and {b} fought over {low}.",
        "probe": f"{a} started asking {b} questions.",
        "slip": f"{a} let something slip in front of {b}.",
        "exposed": f"{a} confronted {b}: {secret(state, b)}.",
        "scheme": f"{a} and {b} are plotting against {target}.",
        "rumor": f"{a} told {b}: \"{rumor}\"",
        "accuse": f"{a} accused {b}: \"{rumor}\"",
        "crisis": f"{a} and {b} fought the {CRISES.get(crisis.get('kind'), {}).get('label', 'emergency').lower()} in the {room}.",
        "story": (f"{a} and {b} talked about {fill.get('story_topic', 'the news')}."
                  if not fill.get("story_topic", "").startswith("the latest: ")
                  else f"{a} and {b} kept coming back to it. " + re.sub(r"\s*\b(Power|Food|Oxygen) [+-]\d+%?\.?", "", fill["story_mind"])),
        "grudge": f"{a} had it out with {b}.",
        "threat": f"{a} gave {b} a final warning.",
        "fight": f"{a} and {b} came to blows in the {room}.",
        "seize": f"{a} and {fill['ally']} dragged {b} to quarters.",
    }[beat]

    note_motifs(state, lines if not stand_in else [], (a, b))
    feel(state, b, a, BEATS[beat][1])
    feel(state, a, b, BEATS[beat][2])
    other = state["crew"][b]
    if beat == "slip":
        other["clues"][a] = other["clues"].get(a, 0) + 1
        # two clues and the listener has worked it out (the medic needs only one)
        if other["clues"][a] >= (1 if b == "Okafor" else 2) and a not in other["knows"]:
            other["knows"].append(a)
            summary += f" {b} has now worked out the secret."
            remember(state, b, f"I figured out that {secret(state, a)}.", big=True)
            state["today"].append(f"{b} worked out {a}'s secret")
    elif beat == "exposed":
        me["confronted"].append(b)
        grudge(state, b, a, 4, f"{a} exposed {b}'s secret")
        state["stats"]["exposed"] += 1
        other["rumors"].append(f"{a} is out to get me, don't trust {a}")
        for n in state["crew"]:
            if n != b and n in free(state) and state["crew"][n]["room"] == room \
                    and b not in state["crew"][n]["knows"]:
                state["crew"][n]["knows"].append(b)
    elif beat == "accuse":
        other["rumors"].append(f"{a} is spreading lies about me")
        remember(state, b, f"{a} accused me to my face: \"{rumor}\"", big=True)
        grudge(state, b, a, 3, f"{a} accused {b} in front of people: {rumor}")
        grudge(state, a, b, 1, rumor)
    elif beat == "grudge":
        grudge(state, a, b, 1)
        grudge(state, b, a, 1, f"{a} came at {b} again")
    elif beat == "threat":
        grudge(state, a, b, 2)
        grudge(state, b, a, 2, f"{a} threatened {b}")
        remember(state, b, f"{a} threatened me.", big=True)
    elif beat == "fight":
        summary += fight(state, a, b, room, rng)
    elif beat == "seize":
        ally = fill["ally"]
        other["locked"] = 6
        other["room"] = "Quarters"
        other["mood"] = "furious"
        state["stats"]["lockups"] += 1
        if b not in state["stats"]["locked_up"]:
            state["stats"]["locked_up"].append(b)
        grudge(state, a, b, -6)
        grudge(state, b, a, 4, f"{a} dragged {b} into quarters")
        grudge(state, b, ally, 3, f"{ally} helped lock {b} up")
        for n in alive(state):
            remember(state, n, f"{a} and {ally} locked {b} in quarters by force.", big=True)
        post(state, "drama", "Crew member detained", f"{a} and {ally} dragged {b} to quarters and sealed the door.")
    elif beat == "rumor" and rumor in me["rumors"]:
        me["rumors"].remove(rumor)
        passed = re.sub(r"\b(me|my)\b", lambda m: a if m.group(1) == "me" else a + "'s", rumor)
        if passed not in other["rumors"] and rng.random() < 0.6:
            other["rumors"].append(passed)
        sway(state, b, rumor, 1)
    elif beat == "scheme":
        feel(state, a, target, -1)
        feel(state, b, target, -1)
    if beat == "bond":
        if couple:
            feel(state, a, b, 1)
            feel(state, b, a, 1)
        for x, y in ((a, b), (b, a)):  # someone's partner hears about it
            p = partner(state, x)
            if p and p != y and state["crew"][p]["alive"]:
                feel(state, p, y, -1)
                gossip = f"{x} and {y} are getting cozy"
                if rng.random() < 0.5 and gossip not in state["crew"][p]["rumors"]:
                    remember(state, p, f"I think {x} has been getting close to {y}.")
                    state["crew"][p]["rumors"].append(gossip)

    big = beat in ("exposed", "scheme")
    remember(state, a, summary, big)
    remember(state, b, summary, big)
    notes = {
        "bond": ("we had a sweet moment" if couple else "we got on well",) * 2,
        "argue": (f"we fought about {low}",) * 2,
        "probe": ("I pushed them on what they're hiding; they dodged", "they grilled me with questions"),
        "slip": ("I nearly let my secret slip in front of them", "they said something odd, like they're hiding something"),
        "exposed": (f"I confronted them: {secret(state, b)}", "they know my secret and said it out loud"),
        "scheme": (f"we agreed to work against {target}",) * 2,
        "rumor": (f"I told them: {rumor}", f"they told me: {rumor}"),
        "accuse": (f"I accused them: {rumor}", f"they accused me: {rumor}"),
        "crisis": ("we went through the emergency together",) * 2,
        "story": (f"we talked about {fill.get('story_title', 'the news').lower()}",) * 2,
        "grudge": (f"I had it out with them about {fill['why']}", "they came at me again"),
        "threat": ("I warned them, and I meant it", "they threatened me"),
        "fight": ("we fought, with fists", "they attacked me"),
        "seize": ("we locked them up", "they dragged me to quarters"),
    }[beat]
    for (x, y), note in zip(((a, b), (b, a)), notes):
        quote = next((said for who, said in lines if who == y), None) if not stand_in else None
        remember_about(state, x, y, f"{note} in the {room}" + (f'. {y} said: "{quote[:90]}"' if quote else ""))
    if beat == "argue":
        grudge(state, a, b, 1, f"the fight about the {low}")
        grudge(state, b, a, 1, f"the fight about the {low}")
    if beat in ("argue", "exposed", "scheme", "accuse", "grudge", "threat", "fight", "seize"):
        state["today"].append(summary)
        state["quiet_streak"] = 0
    for n in (a, b):
        total = sum(state["crew"][n]["feelings"].values())
        if mourning(state, n):
            continue   # grief doesn't lift after one good talk
        state["crew"][n]["mood"] = "cheerful" if total > 5 else "bitter" if total < -5 else "fine"
    post(state, "story" if beat == "story" else
         "drama" if beat in ("exposed", "scheme", "argue", "accuse", "crisis", "grudge", "threat", "fight", "seize")
         else "talk",
         f"{room}: {a} & {b}", summary, lines)
    state["feed"][-1].update(beat=beat, pair=[a, b], written=not stand_in, topic=TOPIC[beat].format(**fill))
    if model and not stand_in:
        state["feed"][-1]["spots"] = chosen   # what still reads wrong in the draft that was kept
    update_couples(state)
    if stand_in and model and error:  # a reply the filters threw out just gets stand-in lines quietly
        post(state, "system", "Model trouble",
             "Used stand-in lines for that scene. " + (error or "The reply had no usable dialogue."))


# ---------------------------------------------------------------- group scenes: three or four voices at once
# For the moments the whole station is in one room: the stranger, the showdown, the party, a memorial, the last night.
# The plan's numbers are places in the group (0 speaks first); with fewer people they wrap round.
STAND_IN_GROUP = {
    "welcome": [[(1, "Where did you even come from?"), (0, "Further out than you'd believe. Is that soup?"),
                 (2, "It's what passes for soup."), (0, "Then it's the best thing I've seen in weeks."),
                 (3, "Eat slowly. Then talk.")],
                [(2, "Nobody drifts this far by accident."), (0, "I didn't say it was an accident."),
                 (1, "Then what was it?"), (0, "A long story. I'll trade it for a bunk."), (3, "Deal. For now.")]],
    "bridge": [[(0, "It's listening. Right now. I can hear the relay hum."), (1, "Then say something, whoever you are."),
                (2, "Maybe it can't."), (1, "It's been talking to all of us. It can."), (3, "Talk, or the wires come out.")],
               [(1, "You've been in our heads for days. Who are you?"), (0, "The relay's warm. It's on."),
                (2, "Say a name. Any name."), (3, "Give it a minute."), (1, "It's had days.")]],
    "party": [[(0, "One more song. Just one."), (1, "You said that three songs ago."), (2, "Turn it up, I can't hear my regrets."),
               (3, "Who made this? It's taking the paint off my teeth."), (0, "It's a party. Drink your paint.")],
              [(2, "Look at us. Dancing on a dying station."), (1, "Better than sitting in the dark."),
               (0, "Somebody hold my cup, I'm going for the big move."), (3, "That's how you broke your wrist last time.")]],
    "judging": [[(0, "Mine's got flavour. Real flavour."), (1, "Mine's got texture."), (2, "That isn't a good thing."),
                 (3, "I've eaten worse. Once. In a war."), (1, "So you're saying mine wins.")],
                [(2, "Taste test. Eyes closed."), (0, "Why do I have to close my eyes?"), (3, "Trust us."),
                 (1, "That's mine you're chewing. Admit it's good.")]],
    "memorial": [[(0, "Somebody should say something."), (1, "They'd hate this. All of us standing here."),
                  (2, "They saved my neck once. Never let me forget it."), (3, "Their seat's still warm."),
                  (0, "Then we leave it empty a while.")],
                 [(1, "I keep setting out their cup."), (2, "Me too."), (0, "We do this for them, then. We get out."),
                  (3, "All of us that's left.")]],
    "finale": [[(0, "This is it. Last night."), (1, "Not everyone gets out. Say it."), (2, "Then we decide who. Together."),
                (3, "Or we fight over it like animals."), (0, "Not tonight. Not after all this.")],
               [(2, "Whatever happens tomorrow, it was something, us."), (1, "Don't make speeches."),
                (3, "Let them. It's the last night."), (0, "Count the seats again.")]],
    "vote": [[(0, "Hands up. Let's get it over with."), (1, "You've already decided, haven't you?"),
              (2, "We all have."), (3, "Then this is just theatre."), (0, "It's how we stay civilised.")],
             [(1, "Before anyone votes, I want my say."), (0, "Make it quick."), (2, "Let them talk."),
              (3, "Nobody's changing their mind tonight.")]],
}


def group_scene(state, room, people, tale, model, rng):
    """Three or four people in one room, one conversation, everyone gets a turn."""
    people = [p for p in dict.fromkeys(people) if p in alive(state)][:4]
    if len(people) < 3:
        return False
    for n in people:
        state["crew"][n]["room"] = room
        state["crew"][n]["plan"] = plan(f"in the {room.lower()} with everyone", room)
    plan_ = [(i % len(people), move) for i, move in tale["plan"]]
    # nobody stands in the room in silence: anyone the plan leaves out gets a turn before the last line
    quiet = [i for i in range(len(people)) if i not in {w for w, _ in plan_}]
    for k, i in enumerate(quiet):
        plan_.insert(max(1, len(plan_) - 1), (i, ("cuts in with where they stand on it", "says what nobody else will")[k % 2]))
    order = [people[i] for i, _ in plan_]
    fill = {f"p{i}": n for i, n in enumerate(people)}
    lines, error = [], None
    if model:
        who_is = []
        for n in people:
            speech, says = SPEECH[n]
            who_is.append(f"{n} ({CREW[n]['role']}, {CREW[n]['pronoun']}): {speech} How {n} talks: {habit(state, n)}"
                          + off_character(n) + backstory(n, rng) + life_of(state, n)
                          + (" " + ties(state, n) if ties(state, n) else ""))
        feelings = []
        for n in people:
            strong = sorted(((o, state["crew"][n]["feelings"][o]) for o in people if o != n), key=lambda x: -abs(x[1]))
            if strong and abs(strong[0][1]) >= 3:
                o, f = strong[0]
                feelings.append(f"{n} {'likes' if f > 0 else 'can’t stand'} {o} ({f:+d}).")
        steps = "\n".join(step_line(i, people[w], move.format(**fill), state) for i, (w, move) in enumerate(plan_, 1))
        prompt = ("\n".join(who_is) + "\n\n" +
                  f"The whole crew: {cast_list(state)}. Nobody else exists. In the room: {', '.join(people)}. "
                  f"{state['commander']} is the commander; nobody else is called that. Nobody reveals a secret. "
                  + " ".join(feelings)
                  + (f" Lately everyone keeps bringing up {' and '.join(tics_lately(state))}: nobody mentions that "
                     f"this time." if tics_lately(state) else "") + "\n" +
                  f"Place: the {room}, {part_of_day(state['hour'])} by the station clock. "
                  f"{TIME_FEEL[part_of_day(state['hour'])]} What's happening: {tale['mind']}\n"
                  f"The mood is {tale['tone']}. Everyone talks about one thing: {tale['topic']}. Each line answers or "
                  f"reacts to the one before; people cut in, side with each other, and talk to each other as 'you'.\n\n"
                  f"Write exactly {len(plan_)} lines, in this order. The steps say what happens, not the words.\n{steps}")
        best = []
        for _ in range(DRAFTS + 1):   # one more try than a pair scene gets: more voices, more to go wrong
            try:
                parsed = parse_lines(ask_model(model, prompt), people, any_name=True, most=len(plan_))
                for line, who in zip(parsed, order):
                    line[0] = who
                got = []
                for who, said in clean_lines(state, parsed, None, tale["topic"]):
                    if got and got[-1][0] == who:
                        continue
                    got.append([who, said])
            except (OSError, ValueError, KeyError, IndexError) as e:
                error = str(e)
                break
            spoke = len({w for w, _ in got})
            if len(got) >= 3 and spoke > len({w for w, _ in best}):
                best = got
            if len(got) >= 3 and spoke == len(people):
                break
        lines = best
    written = bool(lines)
    if not lines:
        sets = STAND_IN_GROUP.get(tale.get("stand") or "", STAND_IN_GROUP["vote"])
        used = state.setdefault("stand_ins", [])
        options = [i for i in range(len(sets)) if f"g{tale.get('stand')}{i}" not in used] or list(range(len(sets)))
        pick = rng.choice(options)
        used.append(f"g{tale.get('stand')}{pick}")
        lines = [[people[i % len(people)], text] for i, text in sets[pick]]
    names = ", ".join(people[:-1]) + " & " + people[-1]
    summary = f"{', '.join(people[:-1])} and {people[-1]} talked about {tale['topic']}."
    warm = tale.get("warm", 0)
    for x in people:
        remember(state, x, summary)
        for y in people:
            if x != y and warm:
                feel(state, x, y, warm)
    post(state, "story", f"{room}: {names}", summary, lines)
    state["feed"][-1].update(beat="group", pair=people, written=written, topic=tale["topic"])
    if error and model:
        post(state, "system", "Model trouble", "Used stand-in lines for that scene. " + error)
    return True


def fight(state, a, b, room, rng):
    """Two people come to blows. It hurts both, worst for whoever was jumped; the room turns on the attacker."""
    hurt_b, hurt_a = rng.randint(8, 20), rng.randint(3, 12)
    out = []
    for n, h in ((b, hurt_b), (a, hurt_a)):
        p = state["crew"][n]
        p["health"] = max(0, p["health"] - h)
        out.append(f"{n} -{h} health")
    state["stats"]["fights"] = state["stats"].get("fights", 0) + 1
    grudge(state, a, b, -5)   # it vents something, and both are shaken
    grudge(state, b, a, -2, f"{a} attacked {b} in the {room}")
    for n in alive(state):
        if n not in (a, b):
            feel(state, n, a, -1)
            remember(state, n, f"{a} attacked {b} in the {room}.", big=True)
    post(state, "drama", "Fight", f"{a} went for {b} in the {room}. ({', '.join(out)})")
    state["stats"]["fights"] = state["stats"].get("fights", 0) + 1
    react_to_fight(state, a, b, room)
    for n in (b, a):
        if state["crew"][n]["alive"] and state["crew"][n]["health"] <= 0:
            die(state, n, f"fight with {a if n == b else b}")
    if not alive(state):
        end(state, "lost", "Silence on Kestrel", "Nobody is left to answer.")
    return f" ({', '.join(out)})"


def react_to_fight(state, a, b, room):
    """Nobody shrugs off a fight: the commander comes down on whoever started it, the closest friend of the
    one who got hurt goes to them, and the medic patches them up."""
    boss = state["commander"]
    if boss not in (a, b) and boss in free(state):
        grudge(state, boss, a, 5, f"{a} attacked {b} in the {room}")
        state["crew"][boss]["pending"] = {"text": f"going to deal with {a} over the fight", "target": a, "intent": "feud"}
    friends = [n for n in free(state) if n not in (a, b, boss) and state["crew"][n]["feelings"][b] >= 2]
    if friends:
        f = max(friends, key=lambda n: state["crew"][n]["feelings"][b])
        state["crew"][f]["pending"] = {"text": f"checking on {b} after the fight", "target": b, "intent": "court"}
        grudge(state, f, a, 2, f"{a} attacked {b}")
    if "Okafor" in free(state) and "Okafor" not in (a, b):
        state["crew"]["Okafor"]["pending"] = state["crew"]["Okafor"].get("pending") or {
            "text": f"patching up {b}", "target": b, "intent": "court"}


def part_of_day(hour):
    return ("early morning" if hour < 9 else "morning" if hour < 12 else "afternoon" if hour < 17
            else "evening" if hour < 21 else "late at night")


# what the station's own clock feels like: there's no sun out here, only the lights and the shifts
TIME_FEEL = {
    "early morning": "The lights have just come up for the day shift; people are stiff, slow and not fully awake.",
    "morning": "The work shift is under way; people are busy with their jobs.",
    "afternoon": "It's the long middle of the shift; people are tired of the work and of each other.",
    "evening": "The shift is over; people are winding down and the corridors are quieter.",
    "late at night": "The lights are dimmed for the night; most of the station should be asleep, so voices are low.",
}

# greetings and claims that only fit one part of the day
WRONG_TIME = [
    (r"\bgood morning\b|\bmorning already\b", {"early morning", "morning"}),
    (r"\bgood afternoon\b", {"afternoon"}),
    (r"\bgood evening\b", {"evening", "late at night"}),
    (r"\bgood ?night\b|\bmiddle of the night\b|\bthis late\b|\bat this hour\b", {"evening", "late at night", "early morning"}),
    (r"\bwhy are you up\b|\bcan't sleep\b|\bcouldn't sleep\b", {"late at night", "early morning", "evening"}),
]


def wrong_time(state, said):
    when = part_of_day(state["hour"])
    return any(re.search(pat, said, re.I) and when not in ok for pat, ok in WRONG_TIME)


def cast_list(state):
    return ", ".join(f"{n} the {CREW[n]['role'].lower()} ({CREW[n]['pronoun']})"
                     + ("" if p["alive"] else ", dead") + (", locked in quarters" if p["alive"] and p.get("locked") else "")
                     for n, p in state["crew"].items())


def scene_prompt(state, room, a, b, beat, fill, tone, low, rng):
    # what never changes comes first, so LM Studio can reuse it between scenes
    people, now = [], []
    for n, o in ((a, b), (b, a)):
        speech, says = SPEECH[n]
        people.append(f"{n} ({CREW[n]['role']}, {CREW[n]['pronoun']}): {speech} How {n} talks: {habit(state, n)} "
                      f"Flavor only, never reuse its words: \"{rng.choice(says)}\"" + off_character(n) + backstory(n, rng) + life_of(state, n))
        rest = resting(state, n) + [w for w in worn_words(state, n) if w not in resting(state, n)][:8]
        me = state["crew"][n]
        body = []
        if n in state["sick"]:
            body.append(f"{n} has a hacking cough and a fever" + ("" if state["cough_known"] else ", and is trying to hide it"))
        if me["health"] < 50:
            body.append(f"{n} is weak and hurting (health {me['health']} of 100)")
        if body:
            now.append(". ".join(body) + "; it shows in how they talk.")
        between = state["crew"][n]["about"].get(o)
        now.append(f"{n} feels {state['crew'][n]['feelings'][o]:+d} about {o} (-10 hate, +10 love). "
                   f"{n} remembers: {recall(state, n, o)}"
                   + (f" If it fits, {n} brings back something from before between them ('You said...', 'Like "
                      f"last time...'): people remember." if between and rng.random() < 0.5 else "")
                   + (f" {n} must not say: {', '.join(rest)}." if rest else ""))
    bound = [t for t in (ties(state, a), ties(state, b)) if t]
    if bound:
        now.append("Who they care about (they can bring these people up, by name, when it fits): " + " ".join(bound))
    facts = [f"The whole crew: {cast_list(state)}. Nobody else exists. Only {a} and {b} are in the room. "
             f"{state['commander']} is the commander; nobody else is called that."]
    if partner(state, a) == b:
        facts.append(f"{a} and {b} are a couple.")
    if beat == "slip":
        facts.append(f"Only {a} knows this about themself: {secret(state, a)}. {b} has no idea, so {b} never "
                     f"says it or guesses it: {b} only notices that something {a} said was odd.")
    elif beat != "exposed":
        facts.append("Neither knows the other's secrets, and neither reveals one.")
    tired = worn_words(state)[:10]
    if tired:
        facts.append(f"Worn out lately, so put it another way: {', '.join(tired)}.")
    if tics_lately(state):
        facts.append(f"Lately everyone keeps bringing up {' and '.join(tics_lately(state))}: nobody mentions "
                     f"{'that' if len(tics_lately(state)) == 1 else 'those'} this time.")
    if state["supplies"]["oxygen"] < 30:
        facts.append("The air is thin and stale; everyone is short of breath.")
    doing = "talking through a locked door" if room == "Quarters" else \
        "dealing with the emergency" if beat == "crisis" else rng.choice(BUSY[room])
    kind = (state.get("crisis") or {}).get("kind")
    plan_ = [tuple(x) for x in fill["story_plan"]] if beat == "story" else \
        rng.choice(CRISIS_PLANS.get(f"{kind}:{(state.get('crisis') or {}).get('phase')}") or CRISIS_PLANS[kind]
                   if beat == "crisis" and kind else PLANS[beat]) + ([LAST_WORD] if rng.random() < 0.35 else [])
    if state.get("crisis"):
        facts.append(f"EMERGENCY right now: {crisis_text(state)}. Alarms are sounding. Nobody is relaxed.")
    fill["_order"] = [(a, b)[who] for who, _ in plan_]
    steps = "\n".join(step_line(i, (a, b)[who], move.format(**fill), state) for i, (who, move) in enumerate(plan_, 1))
    want_a, want_b = (w.format(**fill) for w in WANTS[beat])
    topic = TOPIC[beat].format(**fill)
    return ("\n".join(people) + "\n\n" + " ".join(facts) + "\n" + "\n".join(now) +
            f"\n\nPlace: the {room}, {part_of_day(state['hour'])} by the station clock. {TIME_FEEL[part_of_day(state['hour'])]} "
            f"{a} is {doing} when {b} comes in. {hook(state, a, b, rng)}\n"
            f"{a} wants {want_a}. {b} wants {want_b}. The mood is {tone}.\n"
            f"The whole exchange is about one thing: {topic}. Every line stays on it and answers the exact words "
            f"of the line before. {a} and {b} speak to each other as 'you'."
            + (f" Lately everyone keeps saying {', '.join(repr(w) for w in stock_lately(state))}: this time, "
               f"don't mention {'it' if len(stock_lately(state)) == 1 else 'them'}." if stock_lately(state) else "")
            + "\n\n"
            f"{example_for(beat, rng)}\n\n"
            f"Write exactly {len(plan_)} lines, in this order, each one answering the line before. The steps say "
            f"what happens, not the words: say each in the speaker's own words.\n{steps}")


def _how_died(cause, day):
    if cause.startswith("fight with "):
        return f"Killed in a fight with {cause[11:]}, day {day}."
    if cause == "hull breach":
        return f"Taken by the hull breach, day {day}."
    if cause == "cough":
        return f"Lost to the cough, day {day}."
    lack = cause.replace("lack of ", "").split(" and ")
    if len(lack) > 1:
        return f"Died when the station failed around them, day {day}."
    return {"power": f"Froze when the power died, day {day}.", "oxygen": f"Ran out of air, day {day}.",
            "food": f"Starved, day {day}."}.get(lack[0], f"Died on day {day}.")


def epilogue(state):
    """One line each, for the ending screen: how it ended for them, and the thing they'll be remembered for."""
    ending = state["ending"]
    saved = set(ending.get("saved") or [])
    deaths = {d["name"]: d for d in state.get("deaths", [])}
    finale = next((a["data"] for a in state.get("arcs", []) if a["id"] == "finale"), {})
    caught = next((a["data"] for a in state.get("arcs", []) if a["id"] == "caught"), {})
    contact = (state.get("contact") or {}).get("name")
    betrayer = next((e["text"].split(" told ")[0] for e in state["feed"] if e["title"] == "Betrayed"), None)
    insider = next((a["data"].get("insider") for a in state.get("arcs", []) if a["id"] == "contact"), None)
    partner = {}
    for a, b in state.get("past_couples", []) + state.get("couples", []):
        partner[a], partner[b] = b, a
    out = []
    for n, p in state["crew"].items():
        if n == "Sable" and not state.get("arrived"):
            continue
        if not p["alive"]:
            fate = "dead"
        elif finale.get("stayer") == n and ending["title"] == "First light" and n not in saved:
            fate = "stayed"
        elif finale.get("stayer") == n and ending["title"] == "First light":
            fate = "escaped"   # was meant to stay, and didn't
        elif n in saved:
            fate = "escaped" if ending["kind"] == "pod" else "rescued"
        elif p.get("locked"):
            fate = "locked up"
        else:
            fate = "left behind" if ending["kind"] in ("pod", "rescue") else "alive"
        feel = p["feelings"]
        others = [o for o in feel if o in state["crew"] and o != n and (o != "Sable" or state.get("arrived"))]
        foe = max(others, key=lambda o: heat(state, n, o), default=None)
        friend = max(others, key=lambda o: feel.get(o, 0), default=None)
        lines = []
        if fate == "dead":
            d = deaths.get(n)
            lines.append(_how_died(d["cause"], d["at"] // 24) if d else "Died aboard Kestrel.")
        if fate == "stayed":
            lines.append("Stayed behind on Kestrel so the others could go.")
        elif finale.get("stayer") == n and fate == "escaped" and ending["kind"] == "rescue":
            lines.append("Was meant to stay behind. Took the escape pod an hour before dawn." if state.get("key") == n
                         else "Was meant to stay behind, and got out anyway.")
        if n == betrayer:
            lines.append("Your contact, until they told everyone about you.")
        elif n == contact:
            lines.append("Your contact. Kept your secret to the end.")
        elif n == insider:
            lines.append("Worked out you were real, and offered to help.")
        if caught.get("hunter") == n:
            lines.append("Traced the voice to the bridge.")
        if partner.get(n):
            both = n in saved and partner[n] in saved
            lines.append(f"Got out holding {partner[n]}'s hand." if both else f"In love with {partner[n]}.")
        lost = p.get("mourning")
        if lost and lost != partner.get(n) and (n not in deaths or lost not in deaths
                                                 or deaths[n]["at"] - deaths[lost]["at"] >= 12):
            lines.append(f"Never stopped setting out {lost}'s cup.")   # only if they lived on to miss them
        if fate == "locked up":
            lines.append("Ended it locked in Quarters.")
        if state.get("key") == n and fate in ("escaped", "left behind", "alive"):
            lines.append("Kept the pod key on a string round their neck.")
        if foe and heat(state, n, foe) >= 5:
            lines.append(f"Never forgave {foe}.")
        if friend and feel.get(friend, 0) >= 5 and not partner.get(n):
            lines.append(f"Would have followed {friend} anywhere.")
        if len(lines) < 2:
            lines.append({"Vex": "Gave the orders to the very last.", "Juno": "Kept the lights on as long as anyone could.",
                          "Pim": "Talked to the plants when nobody else would listen.",
                          "Okafor": "Patched up everyone but themself.", "Rook": "Always had something to trade.",
                          "Sable": "Came aboard a stranger, and stayed a mystery."}.get(n, "Kept their head down."))
        out.append({"name": n, "fate": fate, "lines": lines[:2], "secret": secret(state, n),
                    "out": n in state.get("you_know", [])})
    return out


def end(state, kind, title, text, escaped=None):
    """The story is over. Say how, then spill every secret."""
    got_out = escaped if escaped is not None else alive(state) if kind == "rescue" else []
    state["ending"] = {"kind": kind, "title": title, "text": text, "saved": [n for n in got_out if n],
                       "feed_id": state.get("next_id", 0) + 1}
    post(state, "end", title, text)
    told = story_so_far(state)
    state["last_arcs"] = [a["id"] for a in state.get("arcs", [])]
    if told:
        post(state, "end", "How the story turned out", " ".join(told))
    if state.get("fingerprints"):
        post(state, "end", "Your fingerprints", " ".join(state["fingerprints"][-6:]))
    state.pop("choice", None)
    if identity_text(state, "end"):
        known = (state.get("identity") or {}).get("known")
        post(state, "end", "Who the voice was", identity_text(state, "end") +
             (" They found out." if known else " They never found out."))
    for n in state["crew"]:
        truth = secret(state, n)
        post(state, "end", f"The truth about {n}", truth[0].upper() + truth[1:] + ".")
    check_missions(state)
    state["ending"]["epilogue"] = epilogue(state)
    done = sum(m["status"] == "done" for m in state["missions"])
    post(state, "you", "Your orders", f"{done} of {len(state['missions'])} done. Rank: {rank(state)}.")


def die(state, name, cause):
    person = state["crew"][name]
    person.update(alive=False, health=0, locked=0, room="Med Bay", mood="gone")
    person["plan"] = plan("gone", "Med Bay")
    for n in alive(state):   # nobody keeps going after, courting or talking to someone who's gone
        other = state["crew"][n]
        if (other.get("plan") or {}).get("target") == name:
            other["plan"] = plan(f"taking in that {name} is gone", other["room"])
        if (other.get("pending") or {}).get("target") == name:
            other.pop("pending")
    post(state, "drama", f"{name} is dead", f"{name} did not survive the {cause}.")
    if state["day"] < 4:
        state["stats"]["early_deaths"] += 1
    state["today"].append(f"{name} died")
    for other in alive(state):
        close = state["crew"][other]["feelings"][name] > 2
        remember(state, other, f"{name} died" + (" and I can't stop thinking about it." if close
                                                 else "."), big=True)
    if name in state["sick"]:
        state["sick"].remove(name)
    p = partner(state, name)
    if p:
        state.setdefault("past_couples", []).append([name, p])   # the ending still knows they were together
        state["couples"] = [c for c in state["couples"] if name not in c]
        if state["crew"][p]["alive"]:
            state["crew"][p]["health"] = max(1, state["crew"][p]["health"] - 15)
            state["crew"][p]["mood"] = "grieving"
            remember(state, p, f"I lost {name}. We were together.", big=True)
    if state["key"] == name and alive(state):
        state["key"] = min(alive(state), key=lambda n: state["crew"][n]["health"])
        post(state, "event", "The pod key moved", "Someone took the launch key from the body.")
    if state.get("commander") == name and alive(state):   # command passes to whoever the rest trust most
        rest = alive(state)
        state["commander"] = max(rest, key=lambda n: sum(
            state["crew"][v]["feelings"].get(n, 0) for v in rest if v != n) - 5 * bool(state["crew"][n]["locked"]))
        post(state, "event", "A new commander", f"With {name} gone, the crew look to {state['commander']} now.")
    c = state.get("choice")   # nobody can pick someone who's gone
    if c and not c.get("picked") and any(o == name for o, _ in c["options"]):
        c["options"] = [o for o in c["options"] if o[0] != name]
        if not c["options"]:
            state.pop("choice")
    mourn(state, name, cause)


def mourning(state, n):
    """Who n lost recently, if anyone: they stay grieving a day and a half."""
    lost = state["crew"][n].get("mourning")
    d = next((d for d in reversed(state.get("deaths", [])) if d["name"] == lost), None)
    return lost if d and clock_hours(state) - d["at"] <= GRIEF_HOURS else None


MEMORIAL_AFTER = 3     # hours until the crew gather to remember someone
GRIEF_HOURS = 36       # how long an empty seat is on everyone's mind


def mourn(state, name, cause):
    """A death lands: the one who loved them most is changed by it, and the crew will gather to remember them."""
    living = alive(state)
    state.setdefault("deaths", []).append({"name": name, "at": clock_hours(state), "cause": cause})
    if not living:
        return
    closest = max(living, key=lambda n: state["crew"][n]["feelings"].get(name, 0))
    if state["crew"][closest]["feelings"].get(name, 0) >= 2:
        state["crew"][closest]["mood"] = "grieving"
        state["crew"][closest]["mourning"] = name
        remember(state, closest, f"I keep setting out {name}'s cup at the galley table.", big=True)
        killer = cause.replace("fight with ", "") if cause.startswith("fight with ") else None
        if killer in living and killer != closest:
            grudge(state, closest, killer, 5, f"{killer} killed {name}")
            remember(state, closest, f"{killer} killed {name}. I won't forget it.", big=True)
    if len(living) >= 3:
        m = state.get("memorial")
        if m:   # another death before the last one was remembered: they're remembered together
            m["names"] = m.get("names", [m["name"]]) + [name]
            m["name"] = " and ".join(m["names"]) if len(m["names"]) == 2 else ", ".join(m["names"][:-1]) + " and " + m["names"][-1]
            m["due"] = clock_hours(state) + MEMORIAL_AFTER
        else:
            state["memorial"] = {"name": name, "names": [name], "due": clock_hours(state) + MEMORIAL_AFTER, "closest": closest}


def memorial(state, model, rng):
    """A few hours after a death: everyone who's free gathers in the galley and says something. True if it played."""
    m = state.get("memorial")
    if not m or clock_hours(state) < m["due"] or state.get("crisis") or state.get("ending"):
        return False
    if any(a["id"] == "finale" for a in state.get("arcs", [])):   # the last night has its own goodbyes
        return False
    here = free(state)
    if len(here) < 2:
        if clock_hours(state) - m["due"] > 12:
            state.pop("memorial")
        return False
    state.pop("memorial")
    name = m["name"]
    people = ([m["closest"]] if m["closest"] in here else []) + [n for n in here if n != m["closest"]]
    tale = {"people": people[:4], "title": f"Remembering {name}", "stand": "memorial", "warm": 1,
            "mind": f"{name} is dead. The crew gathered in the galley to remember them.",
            "topic": f"{name}, who died: remembering them", "tone": "grief with laughter in it, plain words",
            "plan": [[0, f"says something about {name} that makes them all laugh"],
                     [1, f"tells a story about {name} nobody else knew"],
                     [2, "can't say anything, then says one true thing"],
                     [3, f"suggests a way to remember {name}"],
                     [0, f"raises a cup to {name}"]]}
    empty = f"{name}'s seat stayed empty." if len(m.get("names", [name])) < 2 else "Their seats stayed empty."
    post(state, "story", f"Remembering {name}", f"Everyone who could came to the galley. {empty}")
    for n in alive(state):
        remember(state, n, f"We held a memorial for {name} in the galley.", big=True)
    return group_scene(state, "Galley", tale["people"], tale, model, rng)


SCROUNGE = (("the dead greenhouse lamps", "food", 4), ("the spare suit packs", "oxygen", 3),
            ("the cargo lifter", None, 0), ("the galley ovens", None, 0))


def scrounge_power(state, rng):
    """When the power is nearly gone, the crew fight for it: someone strips cells out of something else.
    Twice a game at most, so a dying reactor is a warning you can still answer, not a cure."""
    s = state["supplies"]
    if s["power"] > 6 or len(state.get("scrounged", [])) >= 2 or state.get("ending"):
        return
    hands = free(state)
    if not hands:
        return
    who = "Juno" if "Juno" in hands else rng.choice(hands)
    thing, cost, amount = rng.choice(SCROUNGE)
    state.setdefault("scrounged", []).append(state["day"])
    s["power"] = min(100, s["power"] + (12 if who == "Juno" else 8))
    if cost:
        s[cost] = max(0, s[cost] - amount)
    remember(state, who, f"I pulled the cells out of {thing} to keep the lights on.", big=True)
    post(state, "event", "Emergency cells", f"With the power nearly gone, {who} stripped the cells out of {thing} "
                                            f"and wired them into the reactor bay. Power is at {s['power']}%.")


# When the air or food is nearly gone, someone finds a last reserve: once each per game, so it's a warning
# you can still answer, not a cure. (A day-4 playtest: everyone suffocated on day 4, three in one hour.)
LAST_RESERVE = {
    "oxygen": ("Juno", "cracked the spare suit tanks and bled them into the vents", 12),
    "food": ("Pim", "dug up the emergency ration crate under the greenhouse floor", 12),
}
FADING = 30   # health at which someone starving or suffocating gets a warning in the log


def last_reserve(state, rng):
    s = state["supplies"]
    used = state.setdefault("reserves_used", [])
    for key, (who, did, amount) in LAST_RESERVE.items():
        if s[key] > 5 or key in used or state.get("ending"):
            continue
        hands = free(state)
        if not hands:
            continue
        doer = who if who in hands else rng.choice(hands)
        used.append(key)
        s[key] = min(100, s[key] + amount)
        remember(state, doer, f"I {did}. It won't happen twice.", big=True)
        post(state, "event", f"Last {'air' if key == 'oxygen' else 'food'}",
             f"With the {key} nearly gone, {doer} {did}. {key.title()} is at {s[key]}%. There's nothing else left to find.")


def bodies(state, rng):
    """Running out of anything hurts. A working medic and spare supplies heal. Nobody dies of want without a
    warning first, and at most one person dies of it each hour, so there's always time to act."""
    s = state["supplies"]
    gone = [k for k, v in s.items() if v == 0]
    medic = "Okafor" in free(state)
    died_of_want = False
    for name in sorted(alive(state), key=lambda n: state["crew"][n]["health"]):   # the weakest go first
        person = state["crew"][name]
        before = person["health"]
        if gone:
            person["health"] -= 5 * len(gone) + rng.randint(0, 3)
            if before > FADING >= person["health"] > 0:
                post(state, "drama", f"{name} is fading",
                     f"{name} can barely stand: no {' and no '.join(gone)}. Get the {gone[0]} up, or {name} "
                     f"won't last the day.")
            if person["health"] <= 0 and (died_of_want or before > FADING):
                person["health"] = 1   # one death an hour, and never without the warning first
        elif min(s.values()) > 20 and name not in state["sick"]:
            person["health"] += 6 if medic and person["room"] == "Med Bay" else 1
        person["health"] = min(100, person["health"])
        if person["health"] <= 0:
            died_of_want = died_of_want or bool(gone)
            die(state, name, f"lack of {' and '.join(gone)}" if gone else "cough")


RADIO_MARKS = ((25, "Juno swears it just coughed."),
               (50, "Real static on the distress band now. Juno grins at it like an old friend."),
               (75, "A carrier tone, faint but steady. Juno won't leave the console."))


def repair_radio(state, rng):
    if "Juno" not in free(state) or state["crew"]["Juno"]["room"] != "Reactor Bay":
        return
    if state["supplies"]["power"] < 20:
        return
    before = state["radio"]
    state["radio"] = min(100, before + rng.randint(1, 3))
    for mark, text in RADIO_MARKS:
        if before < mark <= state["radio"]:
            post(state, "event", f"Radio {mark}% repaired", text)
    if state["radio"] >= FINALE_RADIO:
        start_finale(state)


FINALE_RADIO = 75   # three-quarters fixed is enough to reach a passing ship; at 100 almost nobody saw the finale


def start_finale(state):
    """The radio is fixed: a ship answers, and the game has one last night before it ends."""
    if state.get("ending") or any(a["id"] == "finale" for a in state.get("arcs", [])):
        return
    if any(a["id"] == "caught" and a["stage"] < len(story.ARCS["caught"]["stages"]) for a in state.get("arcs", [])):
        return   # the bridge showdown finishes first; the radio stays fixed, so the ship answers soon after
    state.setdefault("arcs", []).insert(0, {"id": "finale", "stage": 0, "due": clock_hours(state), "outcome": "",
                                            "data": {}})


def try_pod(state, rng):
    """The key holder runs when things look grim, taking whoever they like best."""
    holder = state["key"]
    if state["day"] < 4 or holder not in free(state):
        return
    me = state["crew"][holder]
    hated = sum(state["crew"][n]["feelings"][holder] for n in alive(state) if n != holder) <= -12
    desperate = min(state["supplies"].values()) < 12 or me["health"] < 40
    if not (hated or desperate) or rng.random() > 0.025:
        return
    others = [n for n in free(state) if n != holder]
    friend = partner(state, holder) if partner(state, holder) in others else \
        (max(others, key=lambda n: me["feelings"][n]) if others else None)
    if friend and not state.get("choice") and not any(a["id"] == "runner" for a in state.get("arcs", [])):
        # you see it coming: a last-night moment of its own, and your call
        state.setdefault("arcs", []).insert(0, {"id": "runner", "stage": 0, "due": clock_hours(state), "outcome": "",
                                                "data": {"runner": holder, "friend": friend}})
        return
    if any(a["id"] == "runner" for a in state.get("arcs", [])):
        return   # they tried once and were stopped, or it's already under way
    crew = f"{holder} and {friend}" if friend else holder
    left = [n for n in alive(state) if n not in (holder, friend)]
    end(state, "pod", "The escape pod launched",
        f"{crew} got away. " + (f"Left behind: {', '.join(left)}." if left else "Nobody was left."),
        [holder, friend])


def vote_intentions(state):
    """Who each free person would vote to lock up right now (nobody, unless they feel -4 or worse)."""
    voters, votes = free(state), {}
    for v in voters:
        person = state["crew"][v]
        score = {t: person["feelings"][t] - (4 if t in person["knows"] else 0)
                 + (10 if partner(state, v) == t else 0) for t in voters if t != v}
        if score:
            pick = min(score, key=score.get)
            if score[pick] <= -4:
                votes[v] = pick
    return votes


NO_VOTE = "The evening vote came to nothing."


def names_and(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


# the same reasons, said differently night to night (2026-12-11: "vary the votes"); the first night uses [0]
HATE_WORDS = ("out of bad blood", "over an old grudge", "fed up with {t}",
              "over the last few days", "to get {t} out of the way for a night")
KNOW_WORDS = ("knowing what {t} is hiding", "sure {t} is hiding something", "having seen behind {t}'s story",
              "knowing {t} has lied to them all", "having caught {t} out")
NO_VOTE_TAILS = ("It takes {need} hands out of {n}, so nobody was locked up.",
                 "{need} hands out of {n} were needed. Nobody was locked up, and nobody was happy about it.",
                 "Without {need} hands out of {n}, the door to quarters stayed open.",
                 "They argued until the galley lights dimmed, but it takes {need} hands out of {n}. Nobody was locked up.",
                 "Short of {need} hands out of {n}, they gave up and went to bed angry.")
SWING_WORDS = ("After a second show of hands, {who} joined in, sick of another night of nothing.",
               "{who} hesitated, then put {their} hand{s} up too.",
               "It looked like another stalemate until {who} changed {their} mind{s}.",
               "Tired of deadlock, {who} went along with it.")


def _vary(state, words, salt=0):
    return words[(state.get("votes_held", 0) + salt) % len(words)]


def vote_reasons(state, votes):
    """'Rook and Pim voted to lock up Vex, Rook out of bad blood and Pim knowing what Vex is hiding.'"""
    by = {}
    for v, t in votes.items():
        by.setdefault(t, []).append(v)
    out = []
    for i, (t, vs) in enumerate(sorted(by.items(), key=lambda x: -len(x[1]))):
        knew = [v for v in vs if t in state["crew"][v]["knows"]]
        hate = [v for v in vs if v not in knew]
        each = "" if len(vs) == 1 else "both " if len(vs) == 2 else "all "
        salt = i if state.get("votes_held") else 0   # the first night reads as it always did
        hates, knows = _vary(state, HATE_WORDS, salt).format(t=t), _vary(state, KNOW_WORDS, salt).format(t=t)
        if not knew:
            why = each + hates
        elif not hate:
            why = each + knows
        else:
            why = f"{names_and(hate)} {hates} and {names_and(knew)} {knows}"
        out.append(f"{names_and(vs)} voted to lock up {t}{', ' if len(vs) > 1 else ' '}{why}.")
    return " ".join(out)


def meeting(state):
    """Evening vote. Votes follow feelings and known secrets, so they can be explained."""
    voters = free(state)
    if len(voters) < 3:
        return
    votes = vote_intentions(state)
    if not votes:
        return
    tally = {t: list(votes.values()).count(t) for t in set(votes.values())}
    # ties go against whoever the room likes least
    target = max(tally, key=lambda t: (tally[t], -sum(state["crew"][v]["feelings"][t] for v in voters if v != t)))
    why = vote_reasons(state, votes)
    swing = []
    if tally[target] * 2 <= len(voters):
        # a second show of hands: anyone cool on the leading name can join, and the more nights in a row have come
        # to nothing, the less it takes. Nobody votes against their partner, or against themself.
        stuck = state.get("deadlocks", 0)
        bar = -2 + min(stuck, 2)
        others = sorted((v for v in voters if v != target and votes.get(v) != target and partner(state, v) != target),
                        key=lambda v: state["crew"][v]["feelings"][target])
        for v in others:
            if tally[target] * 2 > len(voters) or state["crew"][v]["feelings"][target] > bar:
                break
            swing.append(v)
            tally[target] += 1
        if tally[target] * 2 <= len(voters):
            need = len(voters) // 2 + 1
            tail = _vary(state, NO_VOTE_TAILS).format(need=need, n=len(voters))
            post(state, "drama", "Station meeting", f"{NO_VOTE} {why} {tail}")
            state["deadlocks"] = stuck + 1
            state["votes_held"] = state.get("votes_held", 0) + 1
            return
        for v in swing:
            votes[v] = target
    state["deadlocks"] = 0
    state["quiet_streak"] = 0
    if target == state["commander"]:
        rest = [n for n in voters if n != target]
        state["commander"] = max(rest, key=lambda n: sum(
            state["crew"][v]["feelings"][n] for v in rest if v != n))
        result = f"Mutiny! {state['commander']} is in command now and {target} is locked up."
        state["stats"]["mutinies"] += 1
    else:
        result = f"{target} is locked in quarters until tomorrow."
    state["crew"][target]["locked"] = 10
    state["stats"]["lockups"] += 1
    if target not in state["stats"]["locked_up"]:
        state["stats"]["locked_up"].append(target)
    state["crew"][target]["mood"] = "furious"
    for v, t in votes.items():
        if t == target:
            feel(state, target, v, -3)
            grudge(state, target, v, 3, f"{v} voted to lock {target} up")
    for n in alive(state):
        remember(state, n, result, big=True)
    state["today"].append(result)
    swung = ""
    if swing:
        their = "their" if len(swing) > 1 else {"he": "his", "she": "her"}.get(CREW[swing[0]]["pronoun"], "their")
        swung = " " + _vary(state, SWING_WORDS).format(who=names_and(swing), their=their, s="s" if len(swing) > 1 else "")
    state["votes_held"] = state.get("votes_held", 0) + 1
    post(state, "drama", "Station meeting", f"{result} {why}{swung}")
    update_couples(state)
    for_it = [v for v, t in votes.items() if t == target and v in free(state)]
    against = [v for v in free(state) if v not in for_it]
    people = (for_it[:1] + against[:1] + [v for v in free(state) if v not in for_it[:1] + against[:1]])[:4]
    if len(people) >= 3 and not state.get("story_scene"):
        state["story_scene"] = {"people": people, "room": "Galley", "title": "After the vote", "stand": "vote",
                                "mind": result, "topic": f"the vote that just locked {target} up",
                                "tone": "raw, everyone talking at once",
                                "plan": [[0, f"says {target} had it coming, and why"], [1, "says it was wrong"],
                                         [2, "takes a side, surprisingly"], [3, "asks who's next"],
                                         [0, "has the last word"]]}


def reflect(state):
    """Overnight each of them settles on one opinion, and it hardens a little."""
    for name in alive(state):
        me = state["crew"][name]
        others = [n for n in alive(state) if n != name]
        if not others:
            continue
        worst = min(others, key=lambda n: me["feelings"][n])
        best = max(others, key=lambda n: me["feelings"][n])
        hiding = [n for n in others if n in me["knows"] and n not in me["confronted"]]
        if me["feelings"][worst] <= -4:
            view, who, push = f"I can't trust {worst}.", worst, -1
        elif hiding:
            view, who, push = f"I know what {hiding[0]} is hiding.", hiding[0], 0
        elif me["feelings"][best] >= 4:
            view, who, push = f"{best} is the one I'd save.", best, 1
        else:
            continue
        feel(state, name, who, push)
        if view != me["view"]:
            me["view"] = view
            remember(state, name, f"I decided: {view}", big=True)


def daily_log(state):
    people = alive(state)
    pairs = [(state["crew"][a]["feelings"][b], a, b) for a in people for b in people if a != b]
    text = [f"{len(people)} alive. Radio {state['radio']}%."]
    if pairs and max(pairs)[0] > 0:
        text.append(f"Closest: {max(pairs)[1]} likes {max(pairs)[2]}.")
    if pairs and min(pairs)[0] < 0:
        text.append(f"Worst: {min(pairs)[1]} can't stand {min(pairs)[2]}.")
    if state["today"]:
        happened = list(dict.fromkeys(t.rstrip(".") for t in state["today"]))
        text.append("Yesterday: " + "; ".join(happened[-4:]) + ".")
    post(state, "log", f"Station log, day {state['day']}", " ".join(text))
    state["today"] = []


def storyteller(state, rng):
    """calm: nothing on its own. classic: stirs a dull spell. chaos: any time."""
    style = state["storyteller"]
    state["quiet_streak"] += 1
    if style == "calm" or not alive(state):
        return
    due = state["quiet_streak"] >= 8 if style == "classic" else rng.random() < 0.15
    if not due:
        return
    low = min(state["supplies"].values())
    action = "crate" if low < 20 and style == "classic" else \
        rng.choice(["meteor", "blackout", "crate", "evidence"])
    meddle(state, action, rng.choice(alive(state)), rng=rng, by="Station event")
    state["quiet_streak"] = 0


def arrive(state, rng, now=False):
    """A pod comes in: the crew gather at the airlock, argue, open it, then meet the stranger over food.
    now=True (or another emergency already running) skips straight to the docking."""
    if state["arrived"] or state["ending"]:
        return False
    if now or state.get("crisis"):
        state["arrived"] = True
        _dock(state, rng)
        return True
    state["arrived"] = True
    start_crisis(state, "dock", rng)
    for n in alive(state):
        remember(state, n, "A battered pod came in on approach, asking to dock.")
    post(state, "event", "A pod on approach", "A battered pod is drifting in on approach, broadcasting one word on "
         "a loop: 'please'. Everyone is crowding to the airlock window.")
    return True


def _dock(state, rng):
    """The stranger climbs out."""
    name = "Sable"
    state["arrived_day"] = state["day"]
    state["secrets"].setdefault(name, rng.choice(CREW[name]["secrets"]))
    if "sickness" in state["secrets"][name]:
        state["sick"].append(name)
    for person in state["crew"].values():
        person["feelings"][name] = 0
    state["crew"][name] = {"room": "Airlock", "mood": "fine", "memories": [], "clues": {},
                           "knows": [], "rumors": [], "feelings": {n: 0 for n in state["crew"]}}
    upgrade(state)
    for wary, amount in (("Vex", -2), ("Okafor", -2), ("Rook", 1)):
        if wary in alive(state):
            feel(state, wary, name, amount)
    s = state["supplies"]
    for key in ("oxygen", "food"):
        s[key] = max(0, s[key] - 8)
    for n in alive(state):
        if n != name:
            remember(state, n, "A stranger called Sable docked in a battered pod.", big=True)
            if state.get("wary_of_strangers"):   # Halcyon's last log: a polite stranger came aboard first
                feel(state, n, name, -2)
                remember(state, n, "A polite stranger, just like in Halcyon's last log.", big=True)
    state["today"].append("a stranger called Sable docked")
    state["quiet_streak"] = 0
    post(state, "event", "A pod docked",
         "The pod's hatch hissed open. A thin stranger in a scorched suit climbed out, said their name was Sable, "
         "thanked everyone one by one, and asked what there is to eat.")
    _to_galley(state)


def _to_galley(state):
    """Everyone crowds into the galley to meet the stranger."""
    for n in free(state):
        state["crew"][n]["room"] = "Galley"
        state["crew"][n]["plan"] = plan("meeting the stranger" if n != "Sable" else "being stared at", "Galley")


def plan(text, room=None, target=None, intent=None):
    return {"text": text, "room": room, "target": target, "intent": intent}


def make_plan(state, name, rng):
    """What this person is up to for the next hour. Needs first, then their own goal."""
    me = state["crew"][name]
    others = [n for n in free(state) if n != name]
    s = state["supplies"]
    urgent = crisis_plan(state, name, rng)
    if urgent:
        return urgent
    pending = me.pop("pending", None)
    if pending and pending.get("target") in others:
        p = plan(pending["text"], target=pending["target"], intent=pending["intent"])
        p["rumor"] = pending.get("rumor")
        return p
    foes = sorted((n for n in others if heat(state, name, n) >= 3), key=lambda n: -heat(state, name, n))
    if foes and rng.random() < min(0.8, 0.1 + 0.07 * heat(state, name, foes[0])):
        return plan(f"going after {foes[0]}", target=foes[0], intent="feud")
    if me["health"] < 50 and "Okafor" in free(state):
        return plan("getting patched up", "Med Bay")
    grudge = [n for n in others if n in me["knows"] and n not in me["confronted"]]
    if grudge and rng.random() < 0.5:
        who = rng.choice(grudge)
        return plan(f"going to confront {who}", target=who, intent="confront")
    tellable = [n for n in others if rumor_for(me, n)]
    if me["rumors"] and tellable and rng.random() < 0.5:
        who = max(tellable, key=lambda n: me["feelings"][n] + rng.random())
        return plan(f"has gossip for {who}", target=who, intent="gossip")
    mine = partner(state, name)
    if mine in others and rng.random() < 0.3:
        return plan(f"spending time with {mine}", target=mine, intent="court")
    if name in state["sick"] and name != "Sable" and "Okafor" in free(state) and rng.random() < 0.5:
        return plan("getting a cough looked at", "Med Bay")
    if rng.random() < 0.25:
        return plan("taking a break", rng.choice(["Galley", "Galley", rng.choice(ROOMS)]))

    if name == "Vex":
        threats = [n for n in others if "Vex" in state["crew"][n]["knows"]]
        if threats:
            who = rng.choice(threats)
            return plan(f"keeping an eye on {who}", target=who, intent="watch")
        if others and rng.random() < 0.35:
            who = min(others, key=lambda n: state["crew"][n]["feelings"]["Vex"] + rng.random())
            return plan(f"checking up on {who}", target=who, intent="watch")
        return plan("running the bridge", "Bridge")
    if name == "Juno":
        low = s["power"] < 30
        return plan("nursing the generators" if low else "working on the radio", "Reactor Bay")
    if name == "Pim":
        if s["food"] < 30 or rng.random() < 0.7:
            return plan("tending and guarding the beds", "Greenhouse")
        return plan("fetching water", "Galley")
    if name == "Okafor":
        hurt = [n for n in others if state["crew"][n]["health"] < 50
                or (n in state["sick"] and n != "Sable")]
        if hurt:
            return plan("looking after the hurt", "Med Bay")
        unsolved = [n for n in others if n not in me["knows"]]
        if unsolved and rng.random() < 0.75:
            who = max(unsolved, key=lambda n: me["clues"].get(n, 0) * 10
                      - me["feelings"][n] + rng.random() * 3)
            return plan(f"shadowing {who}", target=who, intent="shadow")
        return plan("writing up notes", "Med Bay")
    if name == "Sable":
        if others and rng.random() < 0.7:
            who = max(others, key=lambda n: (n not in me["knows"]) * 5 - abs(me["feelings"][n])
                      + rng.random() * 4)
            return plan(f"getting to know {who}", target=who, intent="court")
        return plan("looking over the pod", "Airlock")
    if name == "Rook":
        if others and rng.random() < 0.65:
            who = max(others, key=lambda n: me["feelings"][n] + rng.random() * 2)
            return plan(f"buttering up {who}", target=who, intent="court")
        return plan("checking the airlock", "Airlock")
    return plan("wandering", rng.choice(ROOMS))


def move_crew(state, rng):
    """Pick plans, then walk. Someone following another ends up where that person ends up."""
    for name in alive(state):
        person = state["crew"][name]
        if person["locked"]:
            person["locked"] -= 1
            person["room"] = "Quarters"
            person["plan"] = plan("locked in quarters", "Quarters")
    walking = free(state)
    for name in walking:
        state["crew"][name]["plan"] = make_plan(state, name, rng)

    def destination(name, seen):
        todo = state["crew"][name]["plan"]
        if todo["room"]:
            return todo["room"]
        if name in seen or todo["target"] not in walking:
            return "Galley"  # two people looking for each other meet in the middle
        return destination(todo["target"], seen | {name})

    for name, room in [(n, destination(n, set())) for n in walking]:
        state["crew"][name]["room"] = room


# ordinary scenes keep coming back to what's actually going on, instead of drifting into small stuff
PLOT_ODDS = 0.3      # chance an ordinary scene is about the latest turn of the story instead
PLOT_TALKS = 2       # how many ordinary scenes one turn of the story can carry
REACT = [   # (tone, wants, plan): how two people chew over what's happening
    ("opinionated, quick, a little funny", ("to be right about it", "to be right about it too"),
     [(0, "brings it up with a strong opinion"), (1, "disagrees, with a reason"), (0, "bets {b} something on how it ends")]),
    ("honest, low voices", ("to know what {b} really thinks", "to admit what scares them"),
     [(0, "asks what {b} really thinks about it"), (1, "admits something that worries them about it"),
      (0, "says what they're going to do about it")]),
    ("teasing, then warmer", ("to tease", "to give as good as they get"),
     [(0, "teases {b} about their part in it"), (1, "fires straight back"), (0, "says something kinder underneath")]),
    ("scheming, conspiratorial", ("to use it", "to know what's in it for them"),
     [(0, "says how they could turn it to their advantage"), (1, "asks what's in it for them"), (0, "makes an offer")]),
]


def plot_scene(state, a, b, rng):
    """A story-scene about the newest thing on everyone's mind that hasn't been talked to death, or None."""
    todo = state["crew"][a].get("plan") or {}
    if todo.get("target") == b and todo.get("intent") in ("feud", "accuse", "confront", "gossip", "court"):
        return None   # they came to say something of their own
    if max(heat(state, a, b), heat(state, b, a)) >= 3:
        return None   # bad blood between these two is its own story
    if rng.random() >= PLOT_ODDS:
        return None
    talks = state.setdefault("mind_talks", {})
    now = clock_hours(state)
    fresh = [m for m in reversed(state.get("minds", [])) if now - m["at"] <= STORY_MIND_HOURS
             and talks.get(m["text"], 0) < PLOT_TALKS]
    if not fresh:
        return None
    m = fresh[0]
    talks[m["text"]] = talks.get(m["text"], 0) + 1
    if len(talks) > 30:
        for k in list(talks)[:-30]:
            talks.pop(k)
    tone, want, plan_ = rng.choice(REACT)
    return {"a": a, "b": b, "title": "the news", "mind": m["text"], "topic": "the latest: " + m["text"].rstrip("."),
            "tone": tone, "want": [w.replace("{b}", b) for w in want], "plan": [list(x) for x in plan_]}


def pick_pair(state, meetings, rng):
    """Prefer a meeting somebody set out to have; that person speaks first."""
    recent = state["recent_pairs"]
    options, weights = [], []
    for room, who in meetings:
        for a in who:
            for b in who:
                if a == b:
                    continue
                key = "+".join(sorted((a, b)))
                todo = state["crew"][a]["plan"] or {}
                # whoever came to have it out speaks first: an accusation, a confrontation, a grudge
                w = (12.0 if todo.get("intent") in ("feud", "accuse", "confront") else 4.0) if todo.get("target") == b else 0.5
                # the same two again and again gets dull: prefer someone new
                w *= 0.1 if recent[-1:] == [key] else 0.35 if key in recent else 1
                # nobody hogs the stage: someone in most of the last six scenes gets fewer
                lately = [x for e in state["feed"][-12:] for x in e.get("pair", [])]
                sought = todo.get("target") == b   # someone who set out to find this person still gets there
                for x in (a, b):
                    w *= (0.8 if sought else 0.5) ** max(0, lately.count(x) - 2)
                options.append((room, a, b))
                weights.append(w)
    room, a, b = rng.choices(options, weights)[0]
    recent.append("+".join(sorted((a, b))))
    del recent[:-3]
    return room, a, b


def tick(state, model, rng=random):
    """One hour on the outpost, then see which orders that settled."""
    hour(state, model, rng)
    if not state["ending"]:
        check_missions(state)


DRAIN = (0, 1, 1, 2, 2, 2)   # used up each hour, per supply, one picked at random (was 0-3: two games in three were lost)


def hour(state, model, rng):
    upgrade(state)
    if state["ending"]:
        return
    state["hour"] += 1
    state["signal_clock"] += 1
    if state["signal_clock"] >= SIGNAL_EVERY:
        state["signal_clock"] = 0
        state["signal"] = min(SIGNAL_MAX, state["signal"] + 1)
    suspicion_tick(state)
    if state["hour"] >= 23:
        state["hour"] = 7
        state["day"] += 1
        reflect(state)
        cool_feuds(state)
        diaries(state)
        daily_log(state)

    s = state["supplies"]
    extra = SCENARIOS.get(state["scenario"], SCENARIOS["late"])["drain"]
    for key in ("oxygen", "food", "power"):
        more = 1 if key in extra and rng.random() < extra[key] else 0  # chance of one extra point
        s[key] = max(0, s[key] - rng.choice(DRAIN) - more)

    if state["day"] >= 3 and state["hour"] >= 12 and state["storyteller"] != "calm":
        arrive(state, rng)
    move_crew(state, rng)
    resolve_crisis(state, rng)

    for name, key in (("Juno", "power"), ("Pim", "food"), ("Juno", "oxygen")):
        if name in free(state) and state["crew"][name]["room"] == CREW[name]["home"]:
            s[key] = min(100, s[key] + rng.randint(0, 2))

    scrounge_power(state, rng)
    last_reserve(state, rng)
    sickness(state, rng)
    bodies(state, rng)
    if not alive(state):
        end(state, "lost", "Silence on Kestrel", "Nobody is left to answer.")
        return
    repair_radio(state, rng)
    if not state["ending"]:
        try_pod(state, rng)
    if state["ending"]:
        return
    storyteller(state, rng)
    if state["hour"] == 19:
        meeting(state)
    if model and state["diary_queue"]:
        write_diary(state, model)

    if state["storyteller"] != "calm" or state["day"] >= 2:
        start_adventure(state, rng)
    story_tick(state, rng)
    if state["ending"]:   # a thread ended the game (first light, the pod): the ending is the last word
        return
    if memorial(state, model, rng):
        return
    tale = state.get("story_scene")
    if tale and tale.get("people"):
        state.pop("story_scene")
        here = [n for n in tale["people"] if n in free(state)]
        if len(here) >= 3 and group_scene(state, tale.get("room") or state["crew"][here[0]]["room"], here, tale, model, rng):
            return
        tale = None
    if tale and not state.get("crisis") and tale["a"] in free(state) and tale["b"] in free(state):
        room = state["crew"][tale["a"]]["room"]
        for n in (tale["a"], tale["b"]):   # they go and find each other
            other = tale["b"] if n == tale["a"] else tale["a"]
            state["crew"][n]["room"] = room
            state["crew"][n]["plan"] = {"text": f"talking to {other} about {tale['title'].lower()}", "room": room,
                                        "target": other, "intent": "story"}
        scene(state, room, tale["a"], tale["b"], model, rng, beat="story")
        return
    state.pop("story_scene", None)   # the moment passed

    together = {}
    for name in free(state):
        together.setdefault(state["crew"][name]["room"], []).append(name)
    meetings = [(room, who) for room, who in together.items() if len(who) > 1]
    if not meetings:
        post(state, "quiet", "Quiet hour", "Everyone kept to themselves.")
        return
    c = state.get("crisis")
    hot = [(r, w) for r, w in meetings if c and r == c["room"]]
    if hot:   # the emergency is the story this hour
        room, who = hot[0]
        a, b = rng.sample(who, 2)
        if c["kind"] == "dock":   # not an emergency to shout over: a scene with its own plan
            welcome = c.get("phase") == "welcome"
            if welcome and "Sable" in who and len(who) >= 3 and not c.get("grouped"):
                c["grouped"] = True
                others = [n for n in who if n != "Sable"]
                rng.shuffle(others)
                tale = {"people": ["Sable"] + others[:3], "title": "Meeting the stranger", "stand": "welcome", "warm": 1,
                        "mind": crisis_text(state) + ".", "topic": "the stranger, Sable: who they are and where they came from",
                        "tone": "curious, crowded, a little funny",
                        "plan": [[1, "asks Sable straight out where they came from"],
                                 [0, "starts a vivid, slightly odd story about drifting out here"],
                                 [2, "cuts in with a suspicious question"],
                                 [0, "answers with a joke, and asks about the food"],
                                 [3, "decides, out loud, whether Sable can stay"]]}
                if group_scene(state, room, tale["people"], tale, model, rng):
                    return
            if welcome and "Sable" in who:
                a, b = "Sable", rng.choice([n for n in who if n != "Sable"])
            state["story_scene"] = {
                "a": a, "b": b, "title": "Meeting the stranger" if welcome else "The pod at the window",
                "mind": crisis_text(state) + ".",
                "topic": "the stranger, Sable: who they are and where they came from" if welcome else
                         "whether to open the airlock to the pod, and who might be inside",
                "tone": "curious, awkward, a little funny" if welcome else "tense, whispering at the window",
                "want": ["to be liked", f"to figure Sable out"] if welcome else ["to keep the door shut", "to let them in"],
                "plan": [list(x) for x in rng.choice(CRISIS_PLANS["dock:welcome" if welcome else "dock"])]}
            scene(state, room, a, b, model, rng, beat="story")
            return
        scene(state, room, a, b, model, rng, beat="crisis")
        return
    room, a, b = pick_pair(state, meetings, rng)
    tale = plot_scene(state, a, b, rng)
    if tale:
        state["story_scene"] = tale
        scene(state, room, a, b, model, rng, beat="story")
        return
    scene(state, room, a, b, model, rng)


CONTACT_CALLS = 3       # talk to someone this many times and they work out you're a real person
FAVOR_HOURS = 20        # one favour a day
FAVORS = {"cover": "Cover for me", "secret": "Dig up a secret", "plant": "Plant proof on someone"}


def notice(state, who):
    """Someone you keep talking to works out the voice is a person. It happens once a game."""
    if state.get("contact") or state.get("ending") or state.get("choice") or \
            any(a["id"] == "contact" for a in state.get("arcs", [])) or (state.get("identity") or {}).get("known"):
        return
    if state["calls_to"].get(who, 0) < CONTACT_CALLS or who not in free(state):
        return
    state.setdefault("arcs", []).insert(0, {"id": "contact", "stage": 0, "due": clock_hours(state), "outcome": "",
                                            "data": {"insider": who}})


def favor(state, kind, target, rng):
    """Your contact does something for you. Once a day, no signal, no suspicion; but they have limits."""
    c = state.get("contact")
    if not c or kind not in FAVORS or c["name"] not in free(state):
        return False
    if clock_hours(state) - c["last_favor"] < FAVOR_HOURS:
        return False
    x = c["name"]
    if kind == "cover":
        state["suspicion"] = max(0, state.get("suspicion", 0) - 30)
        if state.get("hunt"):
            state.pop("hunt")
        post(state, "you", "A favour: cover", f"{x} told everyone the intercom hum is a loose relay, and fixed it "
                                             f"loudly in front of them. Suspicion -30.")
    elif kind == "secret":
        pool = [n for n in alive(state) if n != x and n not in state["you_know"]]
        if not pool:
            return False
        n = rng.choice(pool)
        state["you_know"].append(n)
        post(state, "you", "A favour: a secret", f"{x} went through {n}'s things and whispered what they found: "
                                                 f"{secret(state, n)}.")
    elif kind == "plant":
        if target not in alive(state) or target == x:
            return False
        if not poke(state, "evidence", target, "", rng, by=x):
            return False
        c["trust"] -= 1   # they did it, and didn't like it
        post(state, "you", "A favour: planted", f"{x} planted proof on {target} and walked away whistling. "
                                                f"{x} didn't enjoy it.")
    c["last_favor"] = clock_hours(state)
    return True


def contact_trust(state, action, who):
    """Your contact keeps score: kind words help, aiming at them hurts, and enough of that and they turn on you."""
    c = state.get("contact")
    if not c or who != c["name"]:
        return
    if action == "kind":
        c["trust"] = min(6, c["trust"] + 1)
    elif action in ("rumor", "evidence", "broadcast"):
        c["trust"] -= 2
    if c["trust"] <= 0 and c["name"] in alive(state):
        x = c["name"]
        state.pop("contact")
        state["suspicion"] = min(100, state.get("suspicion", 0) + 40)
        state["hunt"] = {"who": x, "hours": 3}
        post(state, "event", "Betrayed", f"{x} told the whole station about the voice: what it sounds like, what it "
                                         f"asked for, every favour. {x} is tracing it now, and knows exactly where to look.")
        for n in alive(state):
            remember(state, n, f"{x} says the intercom voice has been using {x}, and everyone.", big=True)


def talk(state, who, text, model):
    """You speak to one of them over the intercom."""
    if intercom_cut(state):
        return False
    done = intercom(state, who, text, model)
    if done:
        suspect(state, "talk")
        calls = state.setdefault("calls_to", {})
        calls[who] = calls.get(who, 0) + 1
        notice(state, who)
    if done and not state["ending"]:
        check_missions(state)
    return done


# Written replies for when the model is off or fails. On the third push they crack, in their own words.
CONFESSIONS = {
    "the rescue ship was cancelled weeks ago and Vex deleted the message":
        ("Negative on the rescue. There is no rescue. It was cancelled weeks ago and I deleted the message.",
         "Rescue is on schedule. Stay out of the message log."),
    "Vex was never promoted and took the command codes from the real captain's locker":
        ("Fine. I was never promoted. I took the command codes from the captain's locker. Someone had to lead.",
         "My rank is in the records. Don't go near the captain's locker."),
    "Vex has a private cabin tank of spare oxygen and tells nobody":
        ("There's a tank in my cabin. Spare oxygen. I told nobody. A commander keeps a reserve. Noted?",
         "My cabin is off limits. What I breathe is my business."),
    "Juno broke the radio by stripping it for parts to build a still":
        ("Rust it. I stripped the radio for parts. Built a still. There. Happy?",
         "The array didn't break itself. Drop it."),
    "Juno has had a working radio part in a boot all along, saved to bargain with":
        ("Frag. Fine. There's a working radio part in my boot. Been there all along. It's my bargaining chip.",
         "Maybe I've got a spare part. Maybe I don't. Stop looking at my boots."),
    "Juno caused the first hull leak and patched it with tape":
        ("It was me. The first hull leak. I patched it with tape and hoped nobody looked. Spaced, I know.",
         "Tape holds better than you'd think. Don't ask how I know."),
    "Pim has been hoarding a crate of food under the tomato beds":
        ("Okay. Okay. There's a crate of food under the tomato beds. I've been hoarding it. I'm sorry.",
         "The tomato beds are, um, deeper than they look. Why do you ask?"),
    "Pim has been growing something in the greenhouse that is not food, and it is spreading":
        ("It's not food. What I'm growing in the greenhouse. And it's spreading. Into the vents now.",
         "Some of the new shoots aren't, strictly, edible. Ha. Strictly."),
    "Pim poured the reserve water on a dying favorite plant":
        ("I poured the reserve water on my favorite plant. It was dying. I know. I know what that means.",
         "One of the plants looks very healthy, doesn't it? Funny, that."),
    "Okafor is not a real doctor and faked the credentials":
        ("Your pulse is fine. Mine isn't. I'm not a real doctor. I faked the credentials.",
         "Credentials are paper. Does it matter who signed them?"),
    "Okafor has been reading everyone's private messages":
        ("I've been reading your private messages. Everyone's. I wanted to know who was lying.",
         "How do I know so much about everyone? Do you really want to ask?"),
    "Okafor used up the good painkillers and refilled the bottles with salt tablets":
        ("The good painkillers are gone. I used them up and refilled the bottles with salt tablets.",
         "Pain is mostly in the mind. Are you sure you need the real thing?"),
    "the escape pod only holds two and Rook has the launch key":
        ("Alright, chief. The escape pod only holds two, and I've got the launch key. Price just went up.",
         "The pod's roomy enough. For some of us. Ha."),
    "Rook sold half the emergency rations to the last supply ship":
        ("Sold half the emergency rations to the last supply ship. Good price. Bad timing.",
         "Ration count's off? Huh. Inventory's a funny thing, friend."),
    "Rook is not on the crew list and stowed away under a dead hand's name":
        ("I'm not on the crew list, friend. I stowed away under a dead hand's name.",
         "Names are cheap out here. I've worn a few."),
    "Sable was sent by the company to decide who is worth rescuing":
        ("Forgive me. The company sent me. I'm here to decide who is worth rescuing.",
         "Who do you think is worth saving? Forgive me, I'm only curious."),
    "Sable's last station was lost after Sable sealed the others out":
        ("My last station was lost. I sealed the doors with the others still outside. Forgive me.",
         "Doors are such final things, aren't they?"),
    "Sable is carrying a sickness and is hiding the cough":
        ("It isn't a dry throat. I'm carrying a sickness. I've been hiding the cough. I'm so sorry.",
         "Just a tickle in my throat, if it's no trouble. It's nothing."),
}
DODGES = {  # (plain, warm, cold)
    "Vex": (["Copy. Keep this channel clear.", "Noted. Back to work.", "Who authorized you on this channel?"],
            ["Noted. Appreciated. Don't make a habit of it."],
            ["Negative. Get off my channel.", "That's insubordination. Logged."]),
    "Juno": (["Busy. The reactor's knocking again.", "Yeah? And?", "Talk to me when it's about the reactor."],
             ["Huh. Thanks, I guess. Now frag off."],
             ["Rust it, back off.", "Not now. Maybe not ever."]),
    "Pim": (["Oh! Sorry. I was listening to the pumps. They sound wrong.", "Mm-hm, yes, totally. Sorry, what?"],
            ["That's really nice. Nobody says nice things out here."],
            ["Why is everyone always shouting? Ha. Ha.", "I didn't do anything! I mean. What?"]),
    "Okafor": (["Why do you ask?", "Interesting. Go on.", "And who told you that?"],
               ["Kind words. Your voice is steady. You mean it."],
               ["You're breathing fast. Sit down.", "Pressure doesn't work on me. Does it work on you?"]),
    "Rook": (["What's in it for me, chief?", "Sure, friend. Two ration bars and I'm all ears."],
             ["You're alright, friend. I'll remember that."],
             ["Easy, chief. No deal.", "Ha. Nice try. Nothing for sale today."]),
    "Sable": (["If it's no trouble, could we talk later?", "Forgive me, who is this?"],
              ["Thank you. Truly, thank you."],
              ["Forgive me, I don't know what you mean.", "Why would you ask me that?"]),
}


def drop_echo(reply, said):
    """Cut sentences that just repeat what the voice said. Empty if too little is left."""
    def key(x):
        return " ".join(sorted(words(x)))
    heard = {key(x) for x in re.split(r"(?<=[.!?])\s+", said) if words(x)}
    rest = " ".join(x for x in re.split(r"(?<=[.!?])\s+", reply) if key(x) not in heard).strip()
    return rest if len(words(rest)) >= 3 else ""


# voices off: when they don't know, and what they say when you bring someone up (warm, plain, cold)
NO_IDEA = {"Vex": "I have nothing on that.", "Juno": "No clue. Not my department.",
           "Pim": "I don't know! Nobody tells me anything, honestly.", "Okafor": "I don't know. Why does it matter to you?",
           "Rook": "Don't know. And I'd charge you if I did.", "Sable": "Forgive me, I wouldn't know."}
ABOUT = {
    "Vex": ("{n} is reliable. I trust {n} with my back.", "{n} does the job. Mostly.", "{n} is on thin ice. I am watching."),
    "Juno": ("{n}? Good sort. Leave it.", "{n}. Don't think about {n} much.", "{n}. Don't get me started."),
    "Pim": ("{n}'s nice to me, and that counts for a lot out here.", "{n}? I don't know, we don't really talk, is that bad?",
            "{n} scares me a bit, honestly, and I keep out of the way."),
    "Okafor": ("I'd trust {n} with my life. Why bring {n} up?", "Interesting that you mention {n}. Why?",
               "I've noticed things about {n}. So have you, it seems."),
    "Rook": ("{n}'s alright. Owes me nothing, which is rare.", "{n}? Even odds. Could go either way.",
             "Wouldn't bet a ration on {n}. Not one."),
    "Sable": ("{n} has been so kind to me. Hasn't {n}?", "{n}? I'm still getting to know everyone. Should I worry?",
              "Forgive me, but is {n} always like that?"),
}


def about(state, who, n):
    f = state["crew"][who]["feelings"].get(n, 0)
    warm, plain, cold = ABOUT.get(who, ("{n}? Fine.", "{n}? Fine.", "{n}? Fine."))
    return (warm if f >= 2 else cold if f <= -2 else plain).format(n=n)


CONTRACTIONS = {"won't": "will not", "can't": "cannot", "don't": "do not", "doesn't": "does not", "didn't": "did not",
                "isn't": "is not", "aren't": "are not", "wasn't": "was not", "weren't": "were not",
                "haven't": "have not", "hasn't": "has not", "couldn't": "could not", "shouldn't": "should not",
                "wouldn't": "would not", "i'm": "I am", "you're": "you are", "we're": "we are", "they're": "they are",
                "i'll": "I will", "you'll": "you will", "we'll": "we will", "they'll": "they will", "i've": "I have",
                "we've": "we have", "you've": "you have", "i'd": "I would", "it's": "it is", "that's": "that is",
                "there's": "there is", "what's": "what is", "let's": "let us", "he's": "he is", "she's": "she is"}


def no_contractions(text):
    """Vex never uses contractions: written lines for her are spelled out ("won't" becomes "will not")."""
    def spell(m):
        out = CONTRACTIONS[m.group(0).lower().replace("\u2019", "'")]
        return out[0].upper() + out[1:] if m.group(0)[0].isupper() else out
    return re.sub(r"\b(" + "|".join(k.replace("'", "['\u2019]") for k in CONTRACTIONS) + r")\b", spell, text, flags=re.I)


def as_said_by(who, text):
    return no_contractions(text) if who == "Vex" else text


def standin_reply(state, who, text, cracked):
    """A written reply when there's no model. Returns (reply, slipped)."""
    the_secret = secret(state, who)
    confession, hint = CONFESSIONS.get(the_secret, ("Fine. " + the_secret + ".", "Don't push me."))
    if cracked:
        return confession, True
    if pushy(text) and state["crew"][who].get("pressed", 0) == 2:
        return hint, False
    plain, warm, cold = DODGES.get(who, (["..."], ["..."], ["..."]))
    tone = tone_of(text)
    return random.choice(warm if tone > 0 else cold if tone < 0 or pushy(text) else plain), False


# what each person can tell you: (words in your question that bring it up, what they tell the model, what you learn)
def what_they_know(state, who, asked=""):
    """Real things this person knows right now. Returns (facts for the model, facts for you, secret they'll sell)."""
    me, s = state["crew"][who], state["supplies"]
    q = asked.lower()
    others = [n for n in alive(state) if n != who]
    facts = []   # (score, first person, for you)

    def add(score, keys, mine, yours):
        hit = any(k in q for k in keys)
        facts.append((score + (10 if hit else 0), mine, yours))

    todo = me.get("plan") or {}
    here = [n for n in others if state["crew"][n]["room"] == me["room"] and n in free(state)]
    for i, m in enumerate(on_mind(state)[:2]):   # what's going on on the station
        add(5 - i, ("what's going on", "what's happening", "news", "anything new", "signal", "halcyon", "growth",
                    "glass", "footprint", "frost", "letter", "mattis", "message", "home", "strange", "weird"),
            f"Have you heard? {m}", m)
    if story.PAST.get(who):
        add(1, ("before", "family", "home", "past", "about you", "yourself", "who are you", "miss"),
            story.PAST[who]["me"],
            f"{who} {story.PAST[who]['past']}.")
    add(2, ("where", "doing", "you ok", "holding up", "how are you"),
        f"I'm in the {me['room']}, {todo.get('text') or 'working'}." + (f" {', '.join(here)} is here with me." if here else " I'm alone."),
        f"{who} is in the {me['room']}, {todo.get('text') or 'working'}" + (f", with {', '.join(here)}" if here else ", alone") + ".")
    c = state.get("crisis")
    if c:
        add(6, ("happen", "going on", "alarm", "breach", "power", "dark", "crate", "emergency"),
            f"Right now: {crisis_text(state)}.", f"Emergency: {crisis_text(state)}.")
    reports = {
        "Juno": (("power", "reactor", "radio", "generator", "light"),
                 f"Power is at {s['power']}%. The radio is {state['radio']}% repaired.",
                 f"Juno's numbers: power {s['power']}%, radio {state['radio']}% repaired."),
        "Pim": (("food", "eat", "ration", "greenhouse", "water", "plant"),
                f"Food stores are at {s['food']}%." + (" The beds won't feed five for long." if s["food"] < 40 else ""),
                f"Pim's count: food at {s['food']}%."),
        "Vex": (("air", "oxygen", "rescue", "vote", "status", "radio"),
                f"Oxygen reserve {s['oxygen']}%, radio {state['radio']}%.",
                f"Vex's status report: oxygen {s['oxygen']}%, radio {state['radio']}%."),
        "Okafor": (("sick", "cough", "hurt", "health", "dying", "injur", "doctor", "worst", "shape", "bleed"),
                   "", ""),
        "Rook": (("pod", "key", "escape", "airlock", "leave"),
                 f"The pod's fueled. {state['key']} holds the launch key." if state["key"] in alive(state) else "Nobody holds the pod key.",
                 f"Rook says {state['key']} holds the pod's launch key." if state["key"] in alive(state) else "Rook says nobody holds the pod key."),
    }
    if state["key"] == who:   # their own secret: they dodge
        reports[who] = (("pod", "key", "escape", "leave"), "Don't ask me about the pod key.", f"{who} dodges any question about the pod key.")
    if who == "Okafor":
        worst = min(alive(state), key=lambda n: state["crew"][n]["health"])
        sick = [n for n in state["sick"] if n in alive(state)]
        reports["Okafor"] = (reports["Okafor"][0],
                             f"{worst} is in the worst shape (health {state['crew'][worst]['health']})." + (f" Coughing: {', '.join(sick)}." if sick else " Nobody's coughing."),
                             f"Okafor's rounds: {worst} is worst off (health {state['crew'][worst]['health']})" + (f"; coughing: {', '.join(sick)}." if sick else "; nobody coughing."))
    if who == "Okafor" and state["crew"][worst]["health"] >= 80 and not sick:
        reports["Okafor"] = (reports["Okafor"][0], "Everyone's holding up, for now.", "Okafor says everyone is in fair shape for now.")
    if who in reports and reports[who][1]:
        keys, mine, yours = reports[who]
        add(5, keys, mine, yours)
    feelings = {o: v for o, v in me["feelings"].items() if o in others}
    if feelings:
        fan, foe = max(feelings, key=feelings.get), min(feelings, key=feelings.get)
        if feelings[foe] < 0:
            add(4, ("trust", "who", "think", "lying", "hate", "danger", "afraid", foe.lower()),
                f"I don't trust {foe}." + (f" I trust {fan}." if feelings[fan] > 0 else ""),
                f"{who} doesn't trust {foe} ({feelings[foe]:+d})" + (f", trusts {fan} ({feelings[fan]:+d})." if feelings[fan] > 0 else "."))
        elif feelings[fan] > 0:
            add(3, ("trust", "who", "like", "friend", fan.lower()), f"I trust {fan}.", f"{who} trusts {fan} ({feelings[fan]:+d}).")
    if todo.get("target") and todo.get("intent") in ("confront", "accuse", "watch", "shadow"):
        add(5, ("plan", "going to", "next", todo["target"].lower()),
            f"I'm {todo['text']}.", f"{who} is {todo['text']}.")
    for r in me["rumors"][:1]:
        add(3, ("heard", "rumor", "gossip", "saying"), f"I heard: {r}", f"{who} has heard: \"{r}\"")
    suspects = [n for n, k in me["clues"].items() if n in others and n not in me["knows"]]
    if suspects:
        add(4, ("hiding", "secret", "suspect", "lying", suspects[0].lower()),
            f"{suspects[0]} is hiding something. I've seen the cracks.", f"{who} suspects {suspects[0]} is hiding something.")
    # someone they've turned against, whose secret they know: they'll sell it to you
    sell = None
    for n in me["knows"]:
        if n in others and n not in state["you_know"] and me["feelings"].get(n, 0) <= -3:
            if any(k in q for k in ("secret", "hiding", "know", "lying", "truth", n.lower())):
                sell = n
                break
    facts.sort(key=lambda f: -f[0])
    hit = bool(facts) and facts[0][0] >= 10   # their best fact is about what was asked
    return [f[1] for f in facts[:4]], [f[2] for f in facts[:2]], sell, hit


# rooms the model invents for Kestrel, and the real room each one means
WRONG_ROOMS = [(r"\bhydroponics( bay| lab)?\b", "the Greenhouse"), (r"\bengineering( bay| deck)?\b", "the Reactor Bay"),
               (r"\b(sick ?bay|infirmary|medical bay)\b", "Med Bay"), (r"\b(mess hall|canteen)\b", "the Galley"),
               (r"\b(the )?(command deck|control room|cockpit)\b", "the Bridge")]
PLACE = re.compile(r"\b(bridge|galley|greenhouse|reactor bay|med ?bay|airlock|quarters|cargo( bay)?|hydroponics|"
                   r"engineering|sick ?bay|infirmary|mess hall|lab|sector \w+|deck \w+)\b|\bwith me\b", re.I)


def fix_rooms(reply):
    """Kestrel's own room names in place of ones the model made up ("Hydroponics" is the Greenhouse)."""
    for wrong, right in WRONG_ROOMS:
        reply = re.sub(r"\b(the )?" + wrong[2:], right, reply, flags=re.I)
    return reply


def _whereabouts(sentence, who):
    """The crew a sentence puts somewhere ("Pim is hiding in the Greenhouse", "Juno and Rook with me"),
    with "me" for the speaker saying where they are."""
    if not PLACE.search(sentence):
        return set()
    found = {n for n in CREW if n != who and re.search(rf"\b{n}\b", sentence)}
    if re.search(r"\bI('m| am)\b[^.!?]*\b(in|at)\b", sentence) or PLACE.search(sentence).group(0).lower() == "with me":
        found.add("me")
    return found


def roll_call(reply, who):
    """True when an intercom answer is a status report: two or more of the crew, each with where they are or
    what they're doing ("Juno is in Engineering. Okafor is in Med Bay.", "I am in the Galley, Juno and Rook
    with me.")."""
    hits = re.findall(rf"\b({'|'.join(n for n in CREW if n != who)})('s| is| was| has| keeps)\b", reply)
    if len({h[0] for h in hits}) >= 2:
        return True
    placed = set()
    for sentence in re.split(r"(?<=[.!?])\s+", reply):
        placed |= _whereabouts(sentence, who)
    return len(placed) >= 3 or len(placed - {"me"}) >= 2


def drop_roll_call(reply, who):
    """Keep only the sentences that aren't somebody's whereabouts."""
    names = [n for n in CREW if n != who]
    keep = [x for x in re.split(r"(?<=[.!?])\s+", reply)
            if not re.match(rf"\s*({'|'.join(names)})('s| is| was| has)\b", x) and not _whereabouts(x, who)]
    return " ".join(keep).strip()


def said_before(reply, earlier):
    """True when most of this reply's words were in an earlier answer."""
    words = set(re.findall(r"[a-z']+", reply.lower()))
    if len(words) < 4:
        return False
    return any(len(words & set(re.findall(r"[a-z']+", e.lower()))) >= 0.6 * len(words) for e in earlier)


def intercom(state, who, text, model):
    upgrade(state)
    text = text.strip()[:200]
    if who not in CREW or not text or who not in alive(state) or state["ending"]:
        return False
    person, c = state["crew"][who], CREW[who]
    reply, slipped, cracked = "", False, False
    known, learned, sell, hit = what_they_know(state, who, text)
    # being pushed about the secret again and again wears them down
    if pushy(text):
        person["pressed"] = person.get("pressed", 0) + 1
    cracked = pushy(text) and person.get("pressed", 0) >= 3 and who not in state["you_know"]
    if not model:
        reply, slipped = standin_reply(state, who, text, cracked)
        asked = "?" in text or re.match(r"(what|who|where|how|why|when|is|are|do|does|did|can|any)\b", text.lower())
        named = [n for n in alive(state) if n != who and re.search(rf"\b{n}\b", text, re.I)]
        if not cracked and not pushy(text) and asked:   # a plain question gets a real answer, or an honest "no idea"
            reply = known[0] if known and hit else named and about(state, who, named[0]) or \
                (NO_IDEA.get(who, "No idea.") + "".join(" " + k for k in known[:1] if k.startswith("Have you heard?")))
        elif not cracked and not pushy(text) and named:   # a remark about someone: what they think of them
            reply = about(state, who, named[0])
        if not cracked and not pushy(text) and asked and tone_of(text) < 0:
            reply = random.choice(DODGES.get(who, (["..."], ["..."], ["..."]))[2]) + " " + reply
    else:
        speech, says = SPEECH[who]
        feelings = ", ".join(f"{o} {v:+d}" for o, v in person["feelings"].items()
                             if v and state["crew"][o]["alive"]) or "no strong feelings yet"
        system = (f"You are {who}, the {c['role']} on a stranded, failing space outpost. "
                  f"How you talk: {speech} Like: \"{says[0]}\" "
                  f"You want to {c['goal']}. Your secret, which you guard and never state outright: "
                  f"{secret(state, who)}. The crew: {cast_list(state)}. How you feel about them "
                  f"(-10 hate, +10 love): {feelings}. A voice keeps calling you on the intercom and "
                  "nobody knows whose it is, so never call it by a name or rank; you remember everything it "
                  "has said to you. Never repeat its words back, and never describe the voice or what it asked: "
                  "just answer. "
                  "Answer in character, under 45 words, words only. You are a frightened, exhausted person on a "
                  "station where people may die this week, not an assistant: never cheerful, never a chatbot. "
                  "Answer what was actually asked, with real specifics from what you know: names, rooms, numbers. "
                  "Never read out a status report or list where everyone is: answer like a person, not a log. "
                  f"Kestrel's only rooms are {', '.join(ROOMS)} and the crew quarters: never name any other place. "
                  "What you know right now: " + " ".join(known))
        if (state.get("contact") or {}).get("name") == who:
            system += (" You alone know the voice is a real person hiding somewhere on this station, and you've "
                       "agreed to help it in secret. Talk to it as a wary ally: low and quick, in case someone is "
                       "listening, and say what you've seen or what you need from it.")
        system += " Never reuse a sentence you've already said to the voice: each answer is new."
        if tics_lately(state):
            system += (f" Lately everyone keeps bringing up {' and '.join(tics_lately(state))}: "
                       f"don't mention {'that' if len(tics_lately(state)) == 1 else 'those'}.")
        if sell:
            system += (f" You also know {sell}'s secret: {secret(state, sell)}. You've turned against {sell}, "
                       f"so you tell the voice plainly.")
        if cracked:
            system += (" You've been pushed about this again and again and you're worn down. This time you "
                       "crack: admit your secret plainly, in your own words, then regret it.")
        elif pushy(text) and person["pressed"] == 2:
            system += " The pressure is getting to you: you nearly slip, giving one real hint."
        history = [(f"[Day {h['day']}] The voice on the intercom: {h['you']}", h['me'])
                   for h in person["heard"][-4:]]
        try:
            raw = ask_model(model, f"Your memories: {recall(state, who)}\n"
                                   f"[Day {state['day']}, {part_of_day(state['hour'])}. {TIME_FEEL[part_of_day(state['hour'])]}] The voice on the intercom: {text}",
                            system, history)
            raw = re.sub(r"<think>.*?</think>|\*[^*]*\*", "", raw, flags=re.S).strip()
            reply = drop_echo(re.sub(rf"^{who}\s*:\s*", "", raw).strip().strip('"'), text)[:300]
            if said_before(reply, [h["me"] for h in person["heard"]]):   # small models copy their own last answer
                raw = ask_model(model, f"Your memories: {recall(state, who)}\n"
                                       f"[Day {state['day']}] The voice on the intercom: {text}\n"
                                       f"(You've already said: \"{reply}\". Say something different this time.)",
                                system, history)
                raw = re.sub(r"<think>.*?</think>|\*[^*]*\*", "", raw, flags=re.S).strip()
                again = drop_echo(re.sub(rf"^{who}\s*:\s*", "", raw).strip().strip('"'), text)[:300]
                if again and not said_before(again, [h["me"] for h in person["heard"]]):
                    reply = again
            if roll_call(reply, who):   # bigger models like to read out where everyone is: ask for a person
                raw = ask_model(model, f"Your memories: {recall(state, who)}\n"
                                       f"[Day {state['day']}] The voice on the intercom: {text}\n"
                                       f"(Don't list where everyone is or what they're doing. Answer the voice "
                                       f"the way {who} would, in one or two sentences: what you think, or how you are.)",
                                system, [h for h in history if not roll_call(h[1], who)])
                raw = re.sub(r"<think>.*?</think>|\*[^*]*\*", "", raw, flags=re.S).strip()
                again = drop_echo(re.sub(rf"^{who}\s*:\s*", "", raw).strip().strip('"'), text)[:300]
                reply = again if again and not roll_call(again, who) else drop_roll_call(reply, who)
            reply = fix_rooms(reply)
            resting = [TICS[n] for n in tics_lately(state)]
            if resting:   # a tic that's resting: drop the sentence that has it, if anything is left
                keep = [x for x in re.split(r"(?<=[.!?])\s+", reply) if not any(rx.search(x) for rx in resting)]
                reply = " ".join(keep).strip() or reply
        except (OSError, ValueError, KeyError, IndexError):
            pass
    written = not model or not reply   # a written line, not the model's
    if not reply:
        reply, slipped = standin_reply(state, who, text, cracked)
    elif model:
        person["heard"].append({"day": state["day"], "you": text, "me": reply})
        del person["heard"][:-6]
        try:
            slipped = who not in state["you_know"] and confessed(model, who, reply, secret(state, who), cracked)
        except (OSError, ValueError, KeyError, IndexError):
            slipped = False
    if written:
        reply = as_said_by(who, reply)
    state["stats"]["calls"] += 1
    remember(state, who, f"A voice on the intercom told me: {text}")
    changes = sway(state, who, text)
    if sell:   # an informant: they gave up someone else's secret
        learned.insert(0, f"{who} gave up {sell}'s secret: {secret(state, sell)}.")
        if not model:
            reply = f"You want to know about {sell}? Fine. {secret(state, sell)[0].upper() + secret(state, sell)[1:]}. Do what you like with it."
        state["you_know"].append(sell)
        remember(state, who, f"I told the voice on the intercom {sell}'s secret.", big=True)
    post(state, "you", f"Intercom to {who}", " ".join(c + "." for c in changes), [["You", text], [who, reply]])
    state["feed"][-1]["intel"] = learned
    if slipped:
        state["you_know"].append(who)
        remember(state, who, "I said too much to the voice on the intercom.", big=True)
        post(state, "you", f"{who} let it slip",
             f"You worked it out: {secret(state, who)}. You could broadcast it to the whole station.")
    return True


SIGNAL_MAX = 5
SIGNAL_EVERY = 4   # game hours for one point of signal to come back
COSTS = {"calm": 2, "distress": 2, "choose": 1, "shift": 1, "kind": 1, "rumor": 1, "meteor": 1, "blackout": 1, "broadcast": 1, "evidence": 2, "stranger": 2, "crate": 3}


# ---------------------------------------------------------------- suspicion: the crew start hunting the voice
# how much each of your moves makes the crew wonder who is pulling strings (what looks like bad luck costs little)
SUSPECT = {"calm": 3, "distress": 15, "rumor": 8, "evidence": 12, "broadcast": 30, "shift": 5, "kind": 5, "talk": 3,
           "meteor": 4, "blackout": 6, "crate": 4, "stranger": 6}
SUSPICION_COOL = 1       # per hour; 2 after four quiet hours; 4 while they hunt and you've gone quiet
HUNT_AT, HUNT_STOP = 70, 55   # the hunt starts at 70, and stops if suspicion falls under 55
HUNT_HOURS = 7           # hours of hunting before they find the line (the page counts down from this too)
CUT_HOURS = 24           # how long the intercom stays dead once found


def suspect(state, action):
    state["suspicion"] = min(100, state.get("suspicion", 0) + SUSPECT.get(action, 0))
    state["last_meddle"] = clock_hours(state)


def tracer(state):
    """Whoever hunts the voice: Juno, who knows the wiring, else anyone free."""
    pool = [n for n in ("Juno", "Rook", "Vex") if n in free(state)] or free(state)
    return pool[0] if pool else None


def intercom_cut(state):
    return state.get("cut_until", 0) > clock_hours(state)


def suspicion_tick(state):
    """Each hour: suspicion cools a little; past the line, someone starts tracing the voice."""
    hunt = state.get("hunt")
    quiet = clock_hours(state) - state.get("last_meddle", -99)
    cool = 4 if hunt and quiet >= 1 else 2 * SUSPICION_COOL if quiet >= 4 else SUSPICION_COOL
    state["suspicion"] = max(0, state.get("suspicion", 0) - cool)
    if hunt:
        if state["suspicion"] < HUNT_STOP:
            state.pop("hunt")
            post(state, "event", "The trail went cold", f"{hunt['who']} gave up tracing the intercom for now. Nobody "
                 f"has spoken through it in a while.")
            return
        hunt["hours"] += 1
        if hunt["hours"] >= HUNT_HOURS:
            state.pop("hunt")
            state["suspicion"] = 30
            state["stats"]["found"] = state["stats"].get("found", 0) + 1
            if not caught(state, hunt["who"]):   # already caught once, or no room for the showdown: they cut it
                state["cut_until"] = clock_hours(state) + CUT_HOURS
                post(state, "event", "They found the line", f"{hunt['who']} traced the voice to a relay behind the "
                     f"bridge panels and pulled the wiring. The intercom is dead for a day: no talking, no whispers, "
                     f"no kind words, no broadcasts.")
                for n in alive(state):
                    remember(state, n, "We found where the intercom voice comes in and cut it off.", big=True)
        return
    if state["suspicion"] >= HUNT_AT and not intercom_cut(state):
        who = tracer(state)
        if who:
            state["hunt"] = {"who": who, "hours": 0}
            post(state, "event", "Someone is listening back", f"{who} is sure someone is meddling through the intercom, "
                 f"and has started tracing the signal. Lie low, or they'll find it.")
            remember(state, who, "Someone keeps using the intercom to set us against each other. I'm going to find it.",
                     big=True)


def caught(state, hunter):
    """The first time they trace you: a showdown on the bridge, with your answer as the call. Later times, they cut it."""
    if state.get("ending") or any(a["id"] in ("caught", "finale") for a in state.get("arcs", [])) \
            or state.get("choice") or not state.get("identity"):
        return False   # during the last night there's no time for a showdown: they just cut the wires
    state["cut_until"] = clock_hours(state) + CUT_HOURS   # they have the wires in hand while they wait for an answer
    state.setdefault("arcs", []).insert(0, {"id": "caught", "stage": 0, "due": clock_hours(state), "outcome": "",
                                            "data": {"hunter": hunter}})   # first in line: nothing cuts in
    return True


INTERCOM_ACTIONS = {"talk", "rumor", "kind", "broadcast"}


def can_afford(state, action):
    return state["signal"] >= COSTS.get(action, 0)


def meddle(state, action, who=None, text="", rng=random, by=None):
    """The player, or the storyteller, pokes the outpost. The player pays in signal; the storyteller doesn't."""
    upgrade(state)
    if by is None and not can_afford(state, action):
        return False
    if by is None and action in INTERCOM_ACTIONS and intercom_cut(state):
        return False
    if action == "choose":   # a story choice: who is the choice's key, text the option picked
        done = not state["ending"] and choose(state, str(who or ""), str(text or ""))
    elif action == "guess":  # a mystery: who is the thread, text the person named
        done = not state["ending"] and guess(state, str(who or ""), str(text or ""))
    elif action == "favor":  # your contact: text is the favour, who the target if it needs one
        done = not state["ending"] and favor(state, str(text or ""), who, rng)
        return done   # no suspicion: that's the point of having a contact
    else:
        done = poke(state, action, who, text, rng, by)
    if done and by is None:
        suspect(state, action)
        contact_trust(state, action, who)
        record_cause(state, action, who, text)
        state["signal"] -= COSTS.get(action, 0)
        state["stats"]["spent"] += COSTS.get(action, 0)
    if done and not state["ending"]:
        check_missions(state)
    return done


def tidy_whisper(text):
    """'vex is out to get everyone  kill him' -> 'Vex is out to get everyone. Kill him.' The crew quote it back."""
    t = re.sub(r"\s+", " ", text.strip())[:200]
    for name in CREW:
        t = re.sub(rf"\b{name}\b", name, t, flags=re.I)
    t = re.sub(r"(?<! to)(?<! will)(?<! gonna) (kill|lock|don't|do not|watch|trust|throw|space) ", lambda m: ". " + m.group(1).capitalize() + " ", t, count=1) \
        if len(t.split()) > 6 and not re.search(r"[.!?,;]", t) else t
    t = t[:1].upper() + t[1:]
    return t if re.search(r"[.!?]$", t) else t + "."


def poke(state, action, who, text, rng, by):
    upgrade(state)
    if state["ending"] or not alive(state):
        return False
    s = state["supplies"]
    kind = "event" if by else "you"
    here = alive(state)
    if action in ("shift", "kind") and who in free(state) and text in alive(state) and text != who:
        other = text
        if action == "shift":   # a shift together: same room, and they look for each other for a while
            if other not in free(state):
                return False
            room = CREW[who]["home"] if CREW[who]["home"] != "Airlock" else "Galley"
            for x, y in ((who, other), (other, who)):
                state["crew"][x]["room"] = room
                state["crew"][x]["pending"] = {"text": f"on a shift with {y}", "target": y, "intent": "court"}
                feel(state, x, y, 1)
            post(state, kind, "A shift together", f"You put {who} and {other} on a shift together in the {room}.")
        else:   # a kind word passed along: someone hears the other spoke up for them
            feel(state, who, other, 2)
            remember(state, who, f"I heard {other} spoke up for me when I wasn't there.", big=True)
            post(state, kind, "A kind word", f"{who} heard that {other} spoke up for them.")
        return True
    if action == "rumor" and who in here and text.strip():
        rumor = tidy_whisper(text)
        state["crew"][who]["rumors"].insert(0, rumor)
        remember(state, who, f"I heard that {rumor}")
        changes = sway(state, who, rumor, 1) if not by else []
        named = [n for n in alive(state) if n != who and re.search(rf"\b{n}\b", rumor, re.I)]
        if named:   # they go and have it out with whoever it's about
            state["crew"][who]["pending"] = {"text": f"going to have it out with {named[0]}", "target": named[0],
                                             "intent": "accuse", "rumor": rumor}
            changes.append(f"{who} is going to confront {named[0]} about it")
            grudge(state, who, named[0], 3, rumor)
        post(state, kind, "You whispered", f"{who} overheard: \"{rumor}\"" + "".join(f" {c}." for c in changes))
    elif action == "broadcast" and who in here and who in state["you_know"] and who not in state["broadcast"]:
        truth = secret(state, who)
        state["broadcast"].append(who)
        state["stats"]["exposed"] += 1
        state["quiet_streak"] = 0
        for n in here:
            if n == who:
                continue
            if who not in state["crew"][n]["knows"]:
                state["crew"][n]["knows"].append(who)
            feel(state, n, who, -2)
            remember(state, n, f"The voice on the intercom told the whole station: {truth}.", big=True)
        state["crew"][who]["mood"] = "furious"
        remember(state, who, "The voice on the intercom told everyone my secret.", big=True)
        angriest = min((n for n in here if n != who), key=lambda n: state["crew"][n]["feelings"][who], default=None)
        if angriest:
            state["crew"][angriest]["pending"] = {"text": f"going after {who}", "target": who, "intent": "confront"}
            grudge(state, angriest, who, 3, truth)
            if who in state["crew"][angriest]["confronted"]:
                state["crew"][angriest]["confronted"].remove(who)
        state["today"].append(f"the voice exposed {who}")
        post(state, kind, "Station-wide broadcast", f"Every speaker on Kestrel: {truth[0].upper() + truth[1:]}.")
    elif action == "stranger":
        return arrive(state, rng)
    elif action == "meteor":
        s["oxygen"] = max(0, s["oxygen"] - 18)
        start_crisis(state, "meteor", rng)
        c = state["crisis"]
        for n in alive(state):
            remember(state, n, f"A meteor holed the hull in the {c['room']}. We're losing air.")
        post(state, kind, "Meteor strike", f"The hull is breached in the {c['room']}. Air is venting, and {c['hurt']} is hurt. "
             "Unless someone seals it, the station loses air every hour.")
    elif action == "blackout":
        s["power"] = max(0, s["power"] - 30)
        start_crisis(state, "blackout", rng)
        for n in alive(state):
            remember(state, n, "The power failed and someone was moving around in the dark.")
        hurt = state["crisis"].get("hurt")
        post(state, kind, "Blackout", "Main power is down and the station is dark. Someone was moving around in it." +
             (f" {hurt} fell and is hurt." if hurt else "") + " Juno needs to get to the reactor.")
    elif action == "calm" and here:
        for n in here:
            if state["crew"][n]["mood"] in ("furious", "bitter", "scared"):
                state["crew"][n]["mood"] = "fine"
        for feud in state.get("feuds", {}).values():   # tempers cool: every grudge loses some heat
            feud["heat"] = max(0, feud.get("heat", 0) - 2)
        for n in here:
            remember(state, n, "A soft voice on the intercom talked everyone down. I don't know who it was.")
        post(state, kind, "Calming broadcast", "A soft, steady voice came over every speaker and talked the whole "
                                               "station down. For a while, nobody is shouting.")
    elif action == "distress" and here:
        state["radio"] = min(100, state["radio"] + 10)
        for n in here:
            remember(state, n, "Somebody sent a distress call at full power. Nobody admits to it.")
        post(state, kind, "A distress call went out", "Someone sent a distress call at full power from the bridge "
                                                       "relay. Radio +10. Nobody on the crew admits to it.")
    elif action == "crate" and here:
        s["food"] = min(100, s["food"] + 30)
        s["oxygen"] = min(100, s["oxygen"] + 15)
        if by != "Station event":   # yours carry power cells too, so you can answer a dying reactor
            s["power"] = min(100, s["power"] + 15)
        finder = rng.choice(here)
        remember(state, finder, "I found a drifting supply crate before anyone else.")
        start_crisis(state, "crate", rng)
        post(state, kind, "Supply crate", f"A drifting crate arrived. {finder} got to it first, and everyone wants a share.")
    elif action == "evidence" and who in here and len(here) > 1:
        finder = rng.choice([n for n in here if n != who])
        if who not in state["crew"][finder]["knows"]:
            state["crew"][finder]["knows"].append(who)
        feel(state, finder, who, -2)
        remember(state, finder, f"I found proof that {secret(state, who)}.", big=True)
        state["crew"][finder]["pending"] = {"text": f"going to confront {who} with the proof", "target": who, "intent": "confront"}
        grudge(state, finder, who, 3, secret(state, who))
        if who in state["crew"][finder]["confronted"]:
            state["crew"][finder]["confronted"].remove(who)
        post(state, kind, "Evidence turned up", f"{finder} found something about {who}, and is going after them.")
    else:
        return False
    return True
