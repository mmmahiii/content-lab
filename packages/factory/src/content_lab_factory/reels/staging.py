"""Staging: an animation reel shows what its script says happens.

REEL_0040's script asked for raised arms, a handshake and a window at dawn, and the reel
showed one person clapping in the same office five times. REEL_0041's founder pointed at a
blank square instead of peeling a note off the wall. The designer could not draw most of it,
and nothing compared the drawing with the script.

This knows what can be drawn (assets/toon/catalog.json, written by the renderer), reads each
scene's written action, tells the designer in plain words what has to be seen, and
afterwards puts back whatever is missing: the thing, what is done to it, the second person,
the hour, the place. Where people stand, how they get to things and how the camera sees it is
the renderer's job (toon/rehearse.ts, toon/director.ts). A scene that already shows its
action is left as the designer drew it.
"""

from __future__ import annotations

import itertools
import json
import re
from pathlib import Path
from typing import Any

CATALOG = Path(__file__).resolve().parents[5] / ("packages/reel-templates/assets/toon/catalog.json")


def _load() -> dict[str, Any]:
    try:
        return json.loads(CATALOG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


_CATALOG = _load()
THINGS: dict[str, dict[str, Any]] = _CATALOG.get("things") or {}
_ALSO: dict[str, str] = _CATALOG.get("also") or {}
CREATURES: dict[str, dict[str, Any]] = _CATALOG.get("creatures") or {
    "cat": {},
    "dog": {},
    "bird": {},
}
_CREATURE_ALSO: dict[str, str] = _CATALOG.get("creature_also") or {}
CREATURE_ACTIONS: list[str] = _CATALOG.get("creature_actions") or ["idle", "walk", "sit", "sleep"]
PLACES: list[str] = _CATALOG.get("places") or ["kitchen", "bedroom", "office", "street", "room"]
PLACE_ALSO: dict[str, str] = _CATALOG.get("place_also") or {}
ACTIONS: list[str] = _CATALOG.get("actions") or ["idle", "talk", "walk"]
FEELINGS: list[str] = _CATALOG.get("feelings") or ["neutral", "happy", "sad"]
HAIR: list[str] = _CATALOG.get("hair") or ["short", "long", "bun"]
OUTFITS: list[str] = _CATALOG.get("outfits") or ["tee", "hoodie", "dress"]
ACCESSORIES: list[str] = _CATALOG.get("accessories") or ["none", "glasses"]

# Gestures two people make together.
CONTACT = ("handshake", "high-five", "hug")
TIMES = ("day", "dawn", "dusk", "night")
FRONTS = ("none", "desk", "table", "counter")
FEET = 1580.0  # where people stand in a drawn place (px down the frame)
FRONT_Y = 1262.0  # the edge of a desk somebody sits behind
MIN_ACTION = 0.7


#: Moods as people write them, and the face that shows each.
_FELT = {
    "happy": "glad cheerful pleased delighted content joyful smiling grinning relieved calm peaceful hopeful amused grateful thankful friendly warm playful cheeky satisfied beaming laughing chirpy merry jolly fond",
    "sad": "upset unhappy miserable crying tearful heartbroken gloomy lonely hurt disappointed down blue mournful droopy sorry wilted sulky pouting forlorn dejected defeated deflated crushed wistful",
    "surprised": "shocked stunned amazed astonished startled gasping speechless awestruck awed astounded wide-eyed flabbergasted wowed",
    "angry": "furious cross mad annoyed irritated livid raging grumpy fuming outraged jealous bitter resentful frustrated indignant offended glaring stern scowling seething grumbling",
    "smug": "sarcastic sly judging judgmental judgemental superior sassy unimpressed petty mischievous wry deadpan haughty snooty knowing side-eye side-eyeing smirking teasing ironic cunning scheming cocky snobby snarky dry",
    "tired": "sleepy exhausted weary drained yawning drowsy worn-out knackered burnt-out",
    "asleep": "sleepwalking sleeping eyes-shut eyes-closed dozing",
    "love": "loving adoring lovestruck smitten affectionate infatuated enamoured romantic besotted dreamy",
    "scared": "afraid frightened terrified fearful panicked panicking horrified alarmed petrified spooked trembling",
    "proud": "triumphant victorious boastful heroic accomplished",
    "confused": "puzzled baffled curious perplexed bewildered unsure questioning suspicious sceptical skeptical thoughtful thinking doubtful lost wondering quizzical hesitant",
    "bored": "blank indifferent flat uninterested fed-up listless resigned apathetic",
    "excited": "thrilled ecstatic eager enthusiastic overjoyed hyper giddy pumped elated energetic gleeful",
    "worried": "anxious nervous concerned uneasy stressed tense fretful apprehensive pleading desperate pained wincing guilty overwhelmed frantic flustered",
    "determined": "focused serious confident brave concentrating resolute fierce intense steely bold stubborn ready",
    "embarrassed": "shy ashamed blushing sheepish awkward bashful mortified humiliated cringing",
    "neutral": "normal plain okay ok fine",
}
_FACE_FOR = {w: face for face, words in _FELT.items() for w in words.split()}


def feeling(said: Any) -> str | None:
    """The face for a mood in anybody's words: "furious", "a bit jealous"."""

    k = key(said)
    for w in [k, *re.split(r"[^a-z]+", k)]:
        face = w if w in FEELINGS else _FACE_FOR.get(w)
        if face in FEELINGS:
            return face
    return None


def key(name: Any) -> str:
    return re.sub(r"[\s_]+", "-", str(name or "").strip().lower())


def thing_name(name: Any) -> str | None:
    """The library's name for a thing, whatever it was called ("yellow sticky notes")."""

    k = re.sub(r"['’]", "", key(name))
    if _CAR_PART.search(k):
        return None  # a car's door is not a front door
    whole = k
    while k:
        if k != whole or k not in THINGS and k not in _ALSO:
            # "a fern in a clay pot" is a fern, and "a sign with an arrow" a sign: what comes
            # after says where it is or what it has, never what it is.
            what, _, about = k.partition(m[0]) if (m := _ABOUT_IT.search(k)) else (k, "", "")
            if about and what:
                return thing_name(what)
        for form in (k, re.sub(r"s$", "", k), re.sub(r"es$", "", k)):
            if form in THINGS:
                return form
            if form == "card" and _A_SHEET.search(whole):
                return None  # black card to cut up is a sheet of card, not a judge's score card
            if form in _ALSO:
                return _ALSO[form]
        # "old desk lamp": the words at the end say what it is.
        _, _, k = k.partition("-")
    return None


_CAR_PART = re.compile(r"(?:^|-)(?:car|van|bus|lorry|truck|taxi)-(?:door|window|roof|boot|light|lights|horn|mirror)$")
_A_SHEET = re.compile(
    r"^(?:.+-)?(?:black|white|grey|gray|brown|red|orange|yellow|green|blue|purple|pink|stiff|thick|cut|strips?-of|pieces?-of|sheets?-of)-card$"
)
_ABOUT_IT = re.compile(
    r"-(?:in|inside|with|on|for|from|by|at|holding|wearing|under|beside|next-to|leaning|carried|held|full-of|made-of|covered-in)-"
)


def creature_name(name: Any) -> str | None:
    """The drawn animal or creature a name means ("a scruffy golden retriever")."""

    k = key(name)
    while k:
        for form in (k, re.sub(r"s$", "", k), re.sub(r"ies$", "y", k)):
            if form in CREATURES:
                return form
            if form in _CREATURE_ALSO:
                return _CREATURE_ALSO[form]
        _, _, k = k.partition("-")
    return None


# What a designer calls a move, and the move we have that shows it. An action nobody has drawn
# must never quietly become standing still.
_DOES = {
    "idle": "stand wait pose breathe pause stay relax rest be still freeze",
    "talk": "speak say tell explain narrate chat reply answer argue ask announce greet mutter mumble demonstrate teach recite lecture",
    "wave": "hello goodbye hi bye hail fan waft",
    "walk": "go enter leave exit approach arrive follow stroll pace return move wander step cross",
    "walk-sad": "trudge shuffle limp plod mope",
    "sneak": "tiptoe creep stalk spy-on",
    "run": "sprint chase flee rush escape dash charge jog race hurry bolt",
    "jump": "leap hop bounce skip vault",
    "nod": "agree yes",
    "shake-head": "disagree no refuse reject deny",
    "laugh": "giggle chuckle smile grin smirk beam snigger snort",
    "shock": "gasp surprise startle scream panic react jump-back recoil flinch",
    "think": "ponder wonder consider decide remember imagine plan realise realize forget dream-of learn",
    "cry": "sob weep wail bawl",
    "dance": "groove wiggle moonwalk",
    "type": "code program tap-keys work",
    "write": "draw sketch sign scribble note",
    "read": "study browse watch-screen",
    "peer": "inspect examine squint lean-in sniff smell search investigate spy peek check compare measure proofread",
    "scroll": "text swipe",
    "sigh": "slump sulk deflate despair droop lose slouch lean",
    "facepalm": "cringe regret",
    "clap": "applaud",
    "hug": "embrace hold-close",
    "kiss": "smooch peck snog",
    "cuddle": "snuggle nestle lean-on spoon",
    "cheer": "victory win fist-pump raise-arms",
    "sleep": "nap doze snore dream",
    "drink": "sip gulp swig slurp",
    "eat": "bite chew munch lick nibble snack",
    "hold-out": "show offer display hold present-thing help assist model",
    "give": "hand hand-over pass deliver share swap trade sell refund",
    "pick-up": "pick grab collect get gather snatch steal unpack pluck find tidy tidy-up organise organize harvest",
    "take": "receive accept",
    "peel": "tear rip unstick remove take-off undress unwrap untie unzip uncover undo",
    "press": "push-button switch flick tap touch turn-on turn-off click stick poke ring plug-in unplug pay buy order-online delete upload post-online staple",
    "open": "unlock close shut lock",
    "put-down": "place put set lay drop-off pack post arrange stack serve hang pack-up unload plate glue stick-on hang-up",
    "drop": "spill let-go break shatter crack bump",
    "throw": "toss chuck hurl fling pitch serve-ball",
    "carry": "haul bring",
    "lift": "raise hoist weightlift",
    "push": "shove nudge",
    "pull": "drag tug yank",
    "stir": "mix cook fry saute simmer boil",
    "chop": "slice dice carve mince",
    "decorate": "ice frost pipe glaze pipe-icing",
    "spread": "butter smear coat-with",
    "shake": "rattle",
    "knock": "bang",
    "look-around": "scan survey explore",
    "look-up": "gaze stare-up stargaze",
    "look-down": "stare look watch see glance notice observe frown",
    "look-back": "turn turn-around glance-back",
    "shout": "yell roar call-out boo cheer-on order",
    "hide": "duck cower cover dodge peek",
    "shiver": "tremble freeze-cold quiver",
    "flex": "show-off boast",
    "trip": "stumble",
    "collapse": "flop die melt",
    "sit": "sit-down perch",
    "kneel": "crouch bend tie-shoes propose",
    "float": "hover levitate teleport",
    "fall": "tumble plummet",
    "meditate": "breathe-deep yoga",
    "lie": "lie-down sunbathe",
    "pet": "stroke pat tickle brush groom",
    "point": "indicate accuse aim",
    "kick": "boot dribble score",
    "punch": "hit fight box jab thump slap smack attack crash smash",
    "twirl": "spin pirouette",
    "backflip": "somersault flip-over cartwheel",
    "swim": "dive paddle-about snorkel",
    "crawl": "creep-along",
    "push-up": "press-up pressup pushup",
    "star-jump": "jumping-jack",
    "stomp": "stamp tantrum",
    "climb": "scale clamber",
    "faint": "pass-out swoon keel-over",
    "slip": "skid slide",
    "back-away": "retreat back-off recoil-from defend",
    "wink": "flirt",
    "beckon": "flag come-here",
    "stop": "halt block",
    "wipe-sweat": "wipe-forehead wipe-brow mop-brow sweat",
    "count": "tally",
    "bite-nails": "fidget worry",
    "listen": "eavesdrop overhear hear",
    "shush": "hush shh",
    "rub-hands": "scheme plot",
    "rub-belly": "digest",
    "sneeze": "achoo",
    "cough": "choke burp gag swallow vomit",
    "whisk": "grate",
    "knead": "squeeze crumple mould",
    "snap": "snap-fingers snap-his-fingers snap-her-fingers click-fingers finger-snap",
    "raise-hand": "put-hand-up hand-up raise-his-hand raise-her-hand volunteer",
    "squat": "ski",
    "cover-mouth": "blush",
    "crossed-arms": "glare fold-arms scowl",
    "high-five": "fist-bump",
    "bow": "curtsy",
    "hands-on-head": "despair-at",
    "blow": "blow-out puff exhale whistle-at",
    "phone-call": "call phone telephone ring-up",
    "selfie": "take-selfie",
    "photograph": "take-photo take-picture",
    "film": "record vlog",
    "sweep": "mop rake",
    "vacuum": "hoover",
    "dig": "shovel garden plant bury",
    "wipe": "clean scrub polish dust wash rinse dry",
    "hammer": "nail build",
    "fix": "repair mend tighten tinker change replace screw",
    "cut": "snip trim",
    "pour": "fill top-up",
    "sprinkle": "season salt garnish feed scatter",
    "taste": "try sample",
    "brush-teeth": "brush-his-teeth brush-her-teeth",
    "comb-hair": "brush-hair comb",
    "play": "strum perform jam drum game",
    "sing": "croon serenade hum whistle",
    "cast": "cast-spell enchant zap transform",
    "toast": "clink cheers",
    "swing": "bat",
    "work-out": "exercise train",
    "fish": "angle",
    "row": "paddle",
    "light": "ignite",
    "ride": "drive cycle pedal steer sail skate surf ski park reverse",
}
# ... and the rest of what people are said to do, so it is at least acted out.
_NEARLY = {
    "pray": "apologise apologize beg plead wish hope thank worship",
    "clap": "congratulate praise compliment",
    "hug": "comfort soothe calm cling console reassure",
    "cuddle": "huddle",
    "shout": "howl honk protest preach proclaim scare warn holler complain rant",
    "talk": "introduce invite persuade pretend guess-aloud lead-tour confess admit promise whine",
    "hold-out": "present reveal handover connect-with",
    "sigh": "groan moan grumble pout",
    "cry": "mourn grieve whimper",
    "wave": "signal flail flap gesticulate shoo flag-down gesture",
    "point": "direct guide usher wag",
    "shrug": "hesitate guess",
    "hide": "shelter shield take-cover disappear vanish",
    "shiver": "shudder squirm wriggle wobble judder",
    "shock": "grimace wince explode blink discover spot",
    "wink": "tease-with",
    "laugh": "tease",
    "crossed-arms": "guard cross-arms cross-his-arms cross-her-arms cross-their-arms arms-crossed arms-folded folded-arms fold-his-arms fold-her-arms fold-their-arms",
    "look-up": "admire marvel",
    "lie": "lounge",
    "sleep": "snooze",
    "stretch": "wake wake-up yawn-and-stretch rise get-up get-out-of-bed",
    "sit": "slouch-in",
    "kneel": "stoop",
    "walk": "barge circle join wade tour drift trace queue line-up",
    "march": "stride strut",
    "walk-sad": "stagger",
    "run": "scramble zip zoom flee-from",
    "jump": "pounce soar",
    "dance": "boogie sway rock",
    "back-away": "avoid dodge-from surrender",
    "press": "operate start seal connect fold clench steam",
    "pick-up": "fetch load scoop sort rearrange separate",
    "reach": "rummage",
    "put-down": "lower attach balance install bolt-on screw-in mount",
    "drop": "dump fumble",
    "open": "unbox unfold unroll",
    "sew": "stitch darn embroider",
    "knead": "knit weave tie wrap twist curl untangle massage pinch rub scrunch",
    "pour": "empty drain",
    "stir": "dip prepare",
    "shake": "sift",
    "pull": "tow wind struggle",
    "push": "mow strain wheel wrestle",
    "lift": "weigh rescue",
    "punch": "tackle whack",
    "knock": "slam pop",
    "kick": "splash",
    "cut": "prune",
    "catch": "trap",
    "scratch-head": "scratch",
    "wipe": "scrape sharpen",
    "blow": "smoke",
    "rub-hands": "warm",
    "write": "doodle",
    "work-out": "practise practice",
    "make-up": "wear",
}
_ALSO_DOES = {w: act for table in (_NEARLY, _DOES) for act, words in table.items() for w in words.split() if act in ACTIONS}  # fmt: skip
_BEAST_DOES = {
    "push": "knock shove nudge",
    "paw": "swipe bat press open type tap dig",
    "take": "grab pick-up pick snatch steal catch hold bite",
    "fetch": "retrieve bring-back",
    "carry": "bring deliver drag",
    "drop": "put-down release give let-go spit-out",
    "speak": "bark meow quack moo oink neigh woof",
    "roar": "shout scream growl snarl",
    "howl": "sing cry whine",
    "stare": "watch read glare",
    "sniff": "peer smell inspect search",
    "look": "look-up look-down point-up look-around look-back listen",
    "walk": "march walk-sad follow trot waddle enter leave go approach arrive",
    "run": "gallop sprint flee race escape dash",
    "jump": "climb leap bounce",
    "pounce": "attack",
    "cheer": "celebrate laugh clap play smile",
    "wave": "high-five handshake",
    "tilt": "think shrug wonder",
    "scratch": "scratch-head",
    "stretch": "yawn wake-up wake get-out-of-bed",
    "cower": "hide shiver tremble",
    "lie": "kneel sigh purr rest relax",
    "flop": "collapse faint slump play-dead",
    "fly": "float flap soar hover glide",
    "beg": "pray",
    "sit": "hug wait stand-guard guard perch",
    "roll": "spin tumble",
    "eat": "chew nibble munch",
}
# ... and what only animals are said to do, by the nearest move they have.
_BEAST_NEARLY = {
    "speak": "squawk chirp tweet cluck crow hoot squeak ribbit bleat snort gobble yap yelp chatter",
    "hiss": "spit",
    "lick": "groom nuzzle lap drool taste wash bathe clean preen kiss",
    "scratch": "claw",
    "paw": "swat maul wrestle stamp stomp",
    "push": "headbutt ram bump charge tip-over herd",
    "pounce": "ambush swoop nosedive",
    "sneak": "stalk creep slither hunt circle",
    "run": "canter gallop trot bolt stampede",
    "hop": "skip buck",
    "jump": "rear dive",
    "eat": "graze browse gnaw crunch feed slurp",
    "sit": "nest queue pause hesitate freeze pose balance lay-egg",
    "stretch": "puff-up inflate flex",
    "fly": "flutter descend",
    "shake": "splash wriggle squirm sneeze cough hiccup burp vomit pant",
    "sleep": "nap snore meditate",
    "lie": "sunbathe faint die melt fall trip slip",
    "shock": "startle spook gasp surprise",
    "walk": "lead parade strut limp stagger crawl",
    "drop": "share throw",
    "wave": "salute point-out",
}
#: What people do, done by an animal: said of a rat, "salute" or "explain" is no standing still.
_AS_BEASTS = {
    "talk": "talk", "whisper": "talk", "shout": "roar", "sing": "howl", "laugh": "cheer", "cheer": "cheer", "clap": "cheer",
    "cry": "howl", "sigh": "lie", "shock": "shock", "think": "tilt", "shrug": "tilt", "nod": "nod", "bow": "nod", "shake-head": "shake-head",
    "facepalm": "cower", "hide": "cower", "shiver": "cower", "back-away": "cower", "cover-eyes": "cower", "cover-ears": "cower",
    "cover-mouth": "cower", "crossed-arms": "sit", "tap-foot": "paw", "sit": "sit", "kneel": "sit", "lie": "lie", "sleep": "sleep",
    "collapse": "flop", "faint": "flop", "meditate": "sit", "dance": "dance", "twirl": "roll", "backflip": "roll", "floss": "dance", "dab": "dance",
    "walk": "walk", "march": "walk", "walk-sad": "walk", "run": "run", "sneak": "sneak", "crawl": "sneak", "jump": "jump", "climb": "jump",
    "trip": "roll", "slip": "roll", "fall": "roll", "swim": "swim", "fly": "fly", "float": "fly", "wave": "wave", "salute": "wave",
    "beckon": "wave", "stop": "wave", "count": "nod", "point": "wave", "press": "paw", "knock": "push", "type": "paw", "write": "paw", "open": "paw",
    "peel": "take", "pick-up": "take", "take": "take", "catch": "take", "carry": "carry", "lift": "carry", "hold-out": "carry", "give": "drop",
    "put-down": "drop", "drop": "drop", "throw": "drop", "push": "push", "pull": "take", "kick": "push", "punch": "paw", "stomp": "paw",
    "eat": "eat", "taste": "eat", "drink": "drink", "read": "stare", "peer": "sniff", "scroll": "stare", "look-around": "look", "look-up": "look",
    "look-down": "stare", "look-back": "look", "listen": "look", "stretch": "stretch", "yawn": "stretch", "scratch-head": "scratch",
    "sneeze": "shake", "cough": "shake", "shake": "shake", "hug": "sit", "cuddle": "lie", "kiss": "lick", "pet": "lick", "wipe": "lick", "wink": "nod",
    "snap": "shake", "raise-hand": "wave", "hands-on-hips": "sit", "reach": "stretch", "thumbs-up": "nod", "check-watch": "look", "squat": "sit",
    "star-jump": "jump", "blow-kiss": "lick", "wipe-sweat": "shake", "shush": "stare", "rub-hands": "paw", "rub-belly": "roll", "chef-kiss": "lick",
    "air-quotes": "paw", "peace": "wave", "hands-on-head": "cower", "pull-hair": "scratch", "bang-head": "cower", "juggle": "jump", "blow": "sniff",
    "hula": "dance", "brush-teeth": "lick", "comb-hair": "lick", "shave": "lick", "make-up": "lick", "dry-hair": "shake", "toast": "nod",
    "swing": "jump", "work-out": "stretch", "fish": "paw", "row": "paw", "pray": "beg", "flex": "stretch", "high-five": "wave", "handshake": "wave", "ride": "sit", "chop": "paw", "stir": "paw",
}  # fmt: skip
#: Jobs: an animal has a paw in them.
_AT_WORK = {"whisk", "knead", "roll-out", "decorate", "spread", "pour", "sprinkle", "flip", "cut", "hammer", "saw", "drill", "fix", "paint", "wipe", "sweep", "vacuum", "dig", "iron", "spray", "photograph", "selfie", "film", "phone-call", "play", "conduct", "cast", "light", "water"}  # fmt: skip
_BEAST_ALSO_DOES = {
    w: act for table in (_BEAST_NEARLY, _BEAST_DOES) for act, words in table.items() for w in words.split()
}  # fmt: skip


#: What happens to things and people by itself (toon/Happen.tsx), and the words for it.
_HAPPENS = {
    "spark": "short-circuit fizzle glitch crackle electrocute zap-out sparking throw-sparks",
    "smoke": "smoulder fume billow overheat",
    "steam": "boil simmer whistle let-off-steam blow-steam steam-up",
    "burn": "catch-fire blaze flame flame-up erupt set-on-fire go-up-in-flames on-fire",
    "leak": "drip overflow flood gush dribble spurt weep",
    "ring": "buzz vibrate beep ding ping chime notify go-off alarm blare",
    "sparkle": "gleam glisten twinkle glitter glimmer glow shine shimmer",
    "explode": "blow-up detonate combust",
    "stink": "reek pong rot go-off-bad",
    "music": "play-music blast-music play-a-song",
    "hearts": "fall-in-love love-hearts in-love swoon-over",
    "confetti": "celebrate-with-confetti pop-confetti",
    "splash": "splash-water",
    "question": "question-mark question-marks look-puzzled",
    "exclaim": "exclamation exclamation-mark",
    "idea": "have-idea have-an-idea get-idea get-an-idea lightbulb light-bulb eureka",
    "dizzy": "see-stars get-dizzy",
    "crumble": "disintegrate turn-to-dust turn-to-ash turn-into-dust crumble-to-dust dissolve-into-dust fade-to-dust",
}
HAPPENS = list(_HAPPENS)
_ALSO_HAPPENS = {w: h for h, words in _HAPPENS.items() for w in words.split()} | {h: h for h in HAPPENS}  # fmt: skip
#: Said of a thing, these are what happens to it. Of a person they are something they do.
_ONLY_THINGS = {"smoke", "leak", "ring", "music", "splash"}


#: What goes on until somebody does something about it, also in the next picture of the same place.
LASTING = {"burn", "smoke", "leak", "stink"}
_PUTS_OUT = {"spray", "pour", "water", "blow", "extinguish", "put-out", "douse", "smother", "fix", "plug", "clean", "wipe", "unplug", "switch-off", "turn-off", "cover", "stop", "throw-water"}  # fmt: skip


def puts_out(name: Any) -> bool:
    return bool(_PUTS_OUT & set(verb_forms(key(name)))) or action_name(name) in _PUTS_OUT


#: Of a person: not a job of theirs (steaming milk has something to steam) but what comes out of them.
_OUT_OF_THEM = {"steam", "fume", "spark", "burn", "boil", "seethe"}


def happening(name: Any, *, thing: bool = False) -> str | None:
    """ "short-circuits", "catches fire", "has an idea": what the drawing shows for it."""

    word = re.sub(r"^(?:is|gets|has)-", "", key(name))
    word = re.sub(r"^(?:catches|caught)-", "catch-", word)
    word = re.sub(r"^goes-", "go-", word)
    if not thing and set(verb_forms(word)) & _OUT_OF_THEM:
        return next((h for h in ("spark", "burn") if h in verb_forms(word)), "steam")
    for form in verb_forms(word):
        found = _ALSO_HAPPENS.get(form)
        if found and (thing or (found not in _ONLY_THINGS and not (form in ACTIONS or form == "whistle"))):  # fmt: skip
            return found
    return None


def action_name(name: Any, *, animal: bool = False) -> str | None:
    """The drawn move for what somebody is said to do: "grabbing" and "grab-mug" pick it up."""

    known = CREATURE_ACTIONS if animal else ACTIONS
    also = _BEAST_ALSO_DOES if animal else _ALSO_DOES
    word = key(name)
    parts = word.split("-")
    for n in range(len(parts), 0, -1):
        head = "-".join(parts[:n])
        for form in verb_forms(head):
            if form in known:
                return form
            if form in also:
                return also[form]
    if animal and (does := action_name(name)):
        # Half of what a script asks of an animal is what a person would do: it does it its way.
        return _AS_BEASTS.get(does, "paw" if does in _AT_WORK else None)
    return None


def knows_action(name: Any) -> bool:
    """Is this, whole, something people or animals can be asked to do?"""

    return any(
        form in known
        for form in verb_forms(key(name))
        for known in (ACTIONS, CREATURE_ACTIONS, _ALSO_DOES, _BEAST_ALSO_DOES)
    )


def verb_forms(word: str) -> list[str]:
    first, _, rest = word.partition("-")
    stems = [first]
    for end in ("ing", "es", "ed", "s"):
        if first.endswith(end) and len(first) - len(end) >= 2:
            stem = first[: -len(end)]
            stems += [stem, stem + "e"]
            if len(stem) > 2 and stem[-1] == stem[-2]:
                stems.append(stem[:-1])
    return [s + (f"-{rest}" if rest else "") for s in stems]


def place_name(name: Any) -> str | None:
    k = key(name)
    return k if k in PLACES else PLACE_ALSO.get(k)


# ---- reading a written action ------------------------------------------------------------

_GESTURES: list[tuple[str, str]] = [
    ("handshake", r"handshakes?|shak(?:e|es|ing) (?:\w+ ){0,2}hands?"),
    ("high-five", r"high[- ]?fiv(?:e|es|ing)"),
    ("hug", r"hugs?|hugging|embrac(?:e|es|ing)"),
    (
        "cheer",
        (
            r"(?:arms?|fists?|hands?) (?:\w+ )?(?:up|raised|aloft|in the air)"
            r"|(?:rais|throw|lift|pump)(?:es|s|ing) (?:\w+ ){0,2}(?:arms?|fists?)"
            r"|cheer(?:s|ing)?|celebrat(?:es|ing)"
        ),
    ),
    ("sleep", r"asleep|sleeps|sleeping|doz(?:es|ing)|naps|napping"),
    ("type", r"(?:re)?types|(?:re)?typing|deletes (?:a|the|one|that) (?:line|sentence|word)"),
    ("drink", r"(?:sips?|sipping|drinks|drinking)"),
    ("eat", r"(?:eats|eating|bites into|munch(?:es|ing))"),
    ("wave", r"waving|waves (?:at|to|hello|goodbye|back)"),
    ("jump", r"jumps|jumping|leaps"),
    ("dance", r"dances|dancing"),
    ("facepalm", r"facepalms?"),
    ("clap", r"claps|clapping|applauds"),
    ("cry", r"cries|crying|sobs|sobbing"),
    ("laugh", r"laughs|laughing"),
    ("shrug", r"shrugs|shrugging"),
    ("yawn", r"yawns|yawning"),
    ("sigh", r"sighs|sighing"),
    ("stretch", r"stretches (?:out|her|his|their)|stretching"),
    ("whisper", r"whispers|whispering"),
    ("shout", r"shouts|shouting|yells|yelling|screams|screaming"),
    ("salute", r"salutes|saluting"),
    ("bow", r"bows|takes a bow"),
    ("kneel", r"kneels|kneeling|crouches|crouching"),
    ("trip", r"trips over|stumbles"),
    ("collapse", r"collapses|flops (?:down|onto)|slumps"),
    ("hide", r"hides|hiding|ducks (?:behind|under)"),
    ("shiver", r"shivers|shivering"),
    ("think", r"ponders|deep in thought|scratches (?:her|his|their) chin"),
    ("scratch-head", r"scratch(?:es|ing) (?:her|his|their) head"),
    ("hands-on-hips", r"hands? on (?:\w+ )?hips?"),
    ("crossed-arms", r"(?:arms crossed|cross(?:es|ing) (?:\w+ )?arms)"),
    ("check-watch", r"(?:check|look|glanc)(?:e?s|ing) (?:at )?(?:\w+ )?(?:watch|wrist)"),
    ("thumbs-up", r"thumbs?[- ]up"),
    ("sit", r"sits|sitting"),
    ("run", r"sprints?|sprinting|running (?:in|to|after|away|for|towards?|across)"),
    ("walk", r"walks|walking"),
    ("point", r"points at|pointing"),
]
# What people do to things. These only count when a thing we can draw comes right after.
_HANDLING: list[tuple[str, str]] = [
    ("peel", r"peel(?:s|ing)?|(?:tears|tearing|rips|ripping|pulls|pulling)(?= (?:\w+ ){1,5}off)"),
    ("press", r"(?:turn|switch|flick)(?:s|es|ing)?(?= (?:\w+ ){0,5}(?:on|off)\b)|press(?:es|ing)|taps|tapping|slaps"),
    ("open", r"opens|opening|unlocks|unlocking"),
    ("throw", r"throws|throwing|toss(?:es|ing)|chucks|chucking|flings|hurls"),
    ("drop", r"(?:drops|dropping)(?! (?:off|from|out of)\b)"),
    ("put-down", r"(?:puts|putting|sets|setting|lays|laying|places|placing|props|propping|slides|sliding)"),
    ("give", r"(?:gives|giving|hands(?= (?:over|the|a|an|her|his|their|them|him)\b)|handing|passes|passing)"),
    ("knock", r"knocks|knocking"),
    ("push", r"pushes|pushing|shoves|shoving"),
    ("pull", r"pulls|pulling|drags|dragging"),
    ("stir", r"stirs|stirring|whisks|whisking"),
    ("chop", r"chops|chopping|slicing|slices(?= (?:the|a|an|up|open|some|into|her|his)\b)"),
    ("write", r"writes|writing|scribbles|scribbling|jots|crosses out|signs|signing"),
    ("read", r"reads|reading"),
    ("scroll", r"scrolls|scrolling|swipes|swiping"),
    ("carry", r"carries|carrying|lugs|lugging"),
    ("hold-out", r"holds (?:out|up)|holding (?:out|up)|shows"),
    ("pick-up", r"(?:picks|picking|lifts|lifting|grabs|grabbing|takes|taking|collects)"),
]  # fmt: skip
# Any of these on screen counts as the others.
_ALIKE = [
    {"pick-up", "take", "lift", "carry", "catch", "give"},
    {"press", "open"},
    {"throw", "drop", "put-down"},
    {"think", "scratch-head"},
    {"cheer", "celebrate"},
    {"read", "scroll", "look-down"},
    {"walk", "walk-sad", "march", "sneak"},
    {"shout", "talk"},
    {"write", "type"},
]
_DENIED = re.compile(
    r"(?:\b(?:no|not|nobody|no one|never|without|stops?|instead of)|n't)\W+(?:\w+\W+){0,2}$"
)
# Animals whose names mostly mean something else in a script about people.
_NOT_AN_ANIMAL = {"mouse", "bug", "bot", "fly", "python", "spirit", "beast", "creature", "worm", "troll", "seal", "moth", "bull", "ram"}  # fmt: skip
_CREATURE_WORDS = "|".join(
    sorted(
        (
            re.escape(n).replace(r"\-", "[- ]")
            for n in {*CREATURES, *_CREATURE_ALSO, "pet"} - _NOT_AN_ANIMAL
        ),
        key=len,
        reverse=True,
    )
)
_CREATURE = re.compile(
    rf"\b(?:an?|the|this|that|his|her|their|my|your|our|its|one|two|three|some|\w+'s)\s+(?:[a-z-]+\s+){{0,3}}?({_CREATURE_WORDS})s?\b(?!'s? \w)(?! (?:food|bowl|bed|lead|toy|walker|person|lady|hair|flap|video|poster|print))"
)
_NOT_A_PERSON = re.compile(rf"\b(?:{_CREATURE_WORDS}|crowd|audience)s?\W+(?:\w+\W+)?$")
_SOMEONE = r"person|owner|man|woman|boy|girl|kid|child|mum|mom|dad|baby|postman|human|friend|boss"
# What animals do, in the words scripts use for it.
_BEASTLY: list[tuple[str, str]] = [
    ("fetch", r"fetch(?:es)?|retrieves?|brings? back|(?:runs?|goes|races?) to get"),
    ("take", r"steal(?:s)?|stealing|grab(?:s)?|takes?|picks? up|snatch(?:es)?|catch(?:es)?"),
    ("carry", r"carr(?:y|ies|ying)|bring(?:s|ing)?|deliver(?:s|ing)?|drag(?:s|ging)?|holds?|holding"),
    ("drop", r"drops?|puts? down|lets? go of|spits? out"),
    ("push", r"knock(?:s)?|push(?:es)?|swipe(?:s)?|nudge(?:s)?|bat(?:s)?|shove(?:s)?|tip(?:s)?"),
    ("pounce", r"pounce(?:s)?|lunge(?:s)?"),
    ("chase", r"chase(?:s)?|race(?:s)? after|run(?:s)? after"),
    ("run", r"run(?:s)?|sprint(?:s)?|bolt(?:s)?|gallop(?:s)?|race(?:s)?|charge(?:s)?|dash(?:es)?"),
    ("walk", r"walk(?:s)?|trot(?:s)?|wander(?:s)?|stroll(?:s)?|pads|strut(?:s)?|plod(?:s)?|waddle(?:s)?"),
    ("sneak", r"sneak(?:s)?|creep(?:s)?|stalk(?:s)?|tiptoe(?:s)?"),
    ("jump", r"jump(?:s)?|leap(?:s)?|hop(?:s)? (?:up|onto|on)|climb(?:s)?"),
    ("hop", r"hop(?:s)?|bounce(?:s)?"),
    ("sleep", r"sleep(?:s)?|sleeping|asleep|nap(?:s)?|napping|snooze(?:s)?|doze(?:s)?|snore(?:s)?|curled up"),
    ("eat", r"eat(?:s)?|eating|munch(?:es)?|chew(?:s)?|nibble(?:s)?|gobble(?:s)?|wolfs"),
    ("drink", r"drink(?:s)?|laps"),
    ("howl", r"howl(?:s)?|howling"),
    ("roar", r"roar(?:s)?|roaring"),
    ("hiss", r"hisses|growl(?:s)?|snarl(?:s)?"),
    ("speak", r"bark(?:s)?|barking|meow(?:s)?|miaow(?:s)?|chirp(?:s)?|moo(?:s)?|quack(?:s)?|squawk(?:s)?|neigh(?:s)?|bleat(?:s)?|honk(?:s)?|tweets|yaps|squeak(?:s)?"),
    ("talk", r"say(?:s)?|talk(?:s)?|explain(?:s)?|announce(?:s)?|complain(?:s)?"),
    ("stare", r"stare(?:s)?|staring|watches|watching|glare(?:s)?|judge(?:s)?|judging|eyes"),
    ("tilt", r"(?:tilts|cocks) (?:its|his|her) head"),
    ("beg", r"beg(?:s)?|begging"),
    ("sit", r"sit(?:s)?|sitting|perch(?:es)?|perched|wait(?:s)?|waiting"),
    ("lie", r"lie(?:s)?|lying|sprawl(?:s)?|sprawled|flop(?:s)?|loaf(?:s)?|rest(?:s)?"),
    ("lick", r"lick(?:s)?|licking"),
    ("scratch", r"scratch(?:es)?|scratching"),
    ("stretch", r"stretch(?:es)?|stretching"),
    ("wag", r"wag(?:s)?|wagging"),
    ("sniff", r"sniff(?:s)?|sniffing"),
    ("roll", r"roll(?:s)?|rolling"),
    ("fly", r"fl(?:y|ies|ying)|flap(?:s)?|soar(?:s)?|swoop(?:s)?|glide(?:s)?|hover(?:s)?"),
    ("swim", r"swim(?:s)?|swimming"),
    ("dance", r"dance(?:s)?|dancing"),
    ("cower", r"cower(?:s)?|hide(?:s)?|tremble(?:s)?"),
    ("shock", r"freeze(?:s)?|jolt(?:s)?|startled|gasp(?:s)?"),
    ("paw", r"paws|tap(?:s)?|poke(?:s)?|prod(?:s)?"),
    ("look", r"look(?:s)?|turn(?:s)?|glance(?:s)?|peek(?:s)?|peer(?:s)?"),
]  # fmt: skip

# Words that name a thing but in a sentence usually mean something else, or are the place itself.
_NOT_A_THING = {
    "light", "post", "cap", "change", "notes", "board", "home", "house", "office", "screen", "card",
    "page", "list", "bill", "store", "shop", "fire", "water", "switch", "x", "check", "cross", "record",
    "tick", "star", "heart", "sun", "moon", "ring", "cloud", "arrow", "mask", "shield", "tower",
    "register", "stall", "rock", "toy", "building", "mountain", "timer", "award", "brush", "case",
    "present", "picture", "mail", "cup", "pound", "penny", "weights", "medicine", "post-it",
    "sheet", "document", "bag", "watch", "window", "table-light", "chip", "chips", "die", "carpet", "curtain",
    "lead", "horn", "branch", "needle", "cone", "grave", "chest", "message", "world", "disc", "scale", "target",
    "orange", "stick", "fan", "honey", "sweet", "sweets", "candy", "wrap", "block", "blocks", "ruler", "racket", "wool",
    "fiddle", "buggy", "dress", "tie", "scarf", "helmet", "lightning", "ribbon", "bubble", "tape", "ski", "pickle", "jam",
    "tap", "leaves", "goal", "whistle", "wave", "log", "lift", "safe", "trap", "tag", "label", "pin", "nut", "nuts", "gold",
    "file", "date", "steps", "wood", "timber", "tear", "drop", "drip", "signal", "mind", "level", "hub", "string", "tools",
    "throw", "tack", "chain", "stamp", "stamps", "slate", "report", "chart", "graph", "straw", "seed", "shoot", "sprout",
    "ice", "oil", "gear", "gears", "bolt", "eye", "eyes", "brain", "gum", "rubber", "suit", "fleece", "short", "shorts",
    "pants", "flame", "dummy", "speaker", "amp", "heater", "boiler", "peg", "stocking", "tracks", "trunk", "web", "palace",
    "temple", "cabin", "hut", "barn", "stable", "factory", "warehouse", "mat", "snack", "snacks", "sauce", "crystal", "ruby",
    "coat", "jacket", "blazer", "jumper", "sweater", "hoodie", "cardigan", "jeans", "trousers", "boots", "boot", "gloves",
    "slippers", "sandals", "heels", "belt", "sunglasses", "necklace", "bracelet", "pendant", "pyjamas", "pajamas",
    "spinner", "badge", "teeth", "flames", "drops", "olive", "lime", "fig", "binder", "barrier", "machinery",
    "virus", "bacteria", "drawer", "circuit", "processor", "outlet", "socket", "marquee", "birdie", "skates",
}  # fmt: skip
# "The garage door", "a car window": part of what is named before it, not a thing of its own.
_PART_OF = {"door", "window", "drawer", "lid", "bell", "light", "key", "seat"}
_PART_OF_THESE = {
    "garage",
    "oven",
    "cupboard",
    "cell",
    "lift",
    "elevator",
    "shop",
    "cabinet",
    "barn",
    "stable",
}
_KEEP_ANYWAY = {"post-it", "chips", "cup", "bag", "bill", "carpet", "curtain", "sheet", "document"}

_TIME_WORDS: list[tuple[str, str]] = [
    ("dawn", r"dawn|sunrise|first light|daybreak|[56] ?am|window (?:\w+ ){0,2}pale|sun comes up"),
    ("dusk", r"dusk|sunset|golden hour|twilight"),
    ("night", r"night|midnight|(?:12|[1-4]) ?am|1[01] ?pm|after dark|moonlight|moonlit"),
    ("day", r"noon|midday|daylight|daytime|afternoon|morning"),
]
_PLACE_NAMES = {
    "kitchen": r"kitchen",
    "bedroom": r"bedroom|in bed",
    "living-room": r"living room|lounge|sitting room|on the sofa|on the couch",
    "office": r"office|workplace|cubicle",
    "boardroom": r"boardroom|meeting room|conference room",
    "cafe": r"caf[eé]|coffee shop",
    "restaurant": r"restaurant|diner",
    "bathroom": r"bathroom|shower",
    "hallway": r"hallway|corridor",
    "doorstep": r"doorstep|front door|porch",
    "supermarket": r"supermarket|grocery store|(?<!market )aisle",
    "shop": r"shop|boutique|corner store",
    "classroom": r"classroom",
    "library": r"library",
    "hospital": r"hospital|clinic|ward",
    "gym": r"gym",
    "stage": r"on stage|onstage|the stage",
    "studio": r"studio",
    "workshop": r"workshop|shed",
    "garage": r"garage",
    "bus": r"(?:on|inside) (?:the|a) (?:bus|train|tube|metro)",
    "car": r"(?:in|inside) (?:the|a|her|his|their) (?:\w+ )?(?:car|van|taxi)|driver'?s seat",
    "plane": r"(?:on|inside) (?:the|a) plane|plane cabin",
    "airport": r"airport|departure gate",
    "street": r"street|pavement|sidewalk",
    "alley": r"alley|alleyway",
    "rooftop": r"rooftop|on the roof|balcony",
    "park": r"park",
    "garden": r"garden|backyard|back yard",
    "forest": r"forest|woods|jungle",
    "camp": r"campsite|camping|campfire",
    "beach": r"beach|seaside",
    "field": r"field|meadow",
    "mountain": r"mountain|summit|hillside",
    "snow": r"in the snow|snowy|blizzard",
    "playground": r"playground",
    "farm": r"farm|barn",
    "market": r"(?:farmers'?|street|food|fruit|open[- ]air) market|market (?:stall|aisle|lane|square)|(?:at|in) the market",
    "underwater": r"underwater|under the sea|ocean floor",
    "space": r"outer space|in space|spaceship|on the moon",
    "club": r"nightclub|dance floor|at the bar",
}


_SHOWN_WORDS = re.compile(
    r"[“\"][^“”\"]{1,80}[”\"]|(?<![\w'’])['‘][^'‘’]{1,60}['’](?!\w)"
    r"|\b(?:label(?:l)?ed|marked|titled|named|called|reading|reads|saying|says)\s+[A-Z][\w-]*"
    r"|\b(?!TV\b|UFO\b|ATM\b|DJ\b)[A-Z]{2,}(?:\s+[A-Z]{2,})*\b"
)


def unlabelled(text: Any) -> str:
    """The text without the words that are written on things: a button labelled SHIP is a button,
    and drawing the script's ship put an ocean liner behind REEL_0058's crew."""

    text = str(text or "")
    return text if text.isupper() else _SHOWN_WORDS.sub(" ", text)


def _text(spec: dict[str, Any]) -> str:
    return " ".join(
        unlabelled(spec.get(k))
        for k in (("action", "setting") if spec.get("action") else ("picture",))
    ).lower()


def denied(before: str) -> bool:
    """Does the text leading up to a word rule it out ("no rain")?"""

    return bool(_DENIED.search(before))


def gestures(text: str) -> list[str]:
    """The gestures a written action asks a person for, in the order it asks."""

    return [name for _, name, _ in events(text) if name in dict(_GESTURES)]


#: Things whose name is also something people do.
_ALSO_DONE = {"sinks", "ducks", "cranes", "files", "irons", "boxes", "bins", "books", "mugs", "trains", "pens", "keys", "stamps", "sheds", "rings", "drills", "saws", "hammers", "nails", "screws", "plants", "pots", "swings", "slides", "ropes", "chains", "tapes", "phones", "pins", "clips", "hooks", "rolls", "flies", "bats", "rockets", "bowls", "sprays", "mops", "brushes", "combs", "paints", "parks", "tables", "shelves", "towers", "balloons", "crowns", "bolts", "plugs", "forks", "spoons", "knives", "cones"}  # fmt: skip
_AFTER_A_VERB = {"the", "a", "an", "his", "her", "its", "their", "it", "him", "them", "my", "your", "into", "onto", "in", "out", "over", "up", "down", "off", "away", "to", "at", "on", "under", "through", "around", "past", "back", "hard"}  # fmt: skip


_WHATS_DONE_TO = {"the", "a", "an", "his", "her", "its", "their", "it", "him", "them", "my", "your"}


def _is_done(word: str, low: str, at: int) -> bool:
    """ "She sprays the toaster" has no spray in it, "he sinks into the sofa" no sink, and
    where light falls there is no waterfall: that is what they do."""

    before = re.findall(r"[a-z'-]+", low[max(0, at - 40) : at])
    after = re.findall(r"[a-z'-]+", low[at + len(word) : at + len(word) + 24])
    last = before[-1] if before else ""
    if word in ("falls", "fall"):
        return last not in ("the", "water", "victoria", "niagara")
    if last in ("he", "she", "it", "who", "they", "we", "i", "you"):
        return True
    does = bool(action_name(word) or (word.endswith("s") and action_name(word[:-1])))
    follows = not after or after[0] in _AFTER_A_VERB
    if last in ("and", "then", "to"):
        return does and bool(after) and follows
    if f"{word}s" in _ALSO_DONE and after and after[0] in _WHATS_DONE_TO:
        return last not in _WHATS_DONE_TO  # "hands in oven gloves slide the tray in"
    if word not in _ALSO_DONE or not follows:
        return False
    if after and after[0] in _WHATS_DONE_TO:
        return True  # "a gust swings the bridge": whoever does it, there is no swing
    return bool(
        re.fullmatch(_SOMEONE, last) or last in THINGS or last in _ALSO or creature_name(last)
    )


#: Then its buttons are on it, not a big red one on the floor.
_ON_A_SCREEN = re.compile(r"\b(?:apps?|screens?|phones?|laptops?|tablets?|websites?|web ?pages?|logins?|checkout)\b")


def things_in(text: str) -> list[tuple[int, str]]:
    """Every thing a text names that can be drawn, with where it says so."""

    low = text.lower()
    words = [(m.start(), m.group()) for m in re.finditer(r"[a-z][a-z'-]*", low)]
    out: list[tuple[int, str]] = []
    i = 0
    while i < len(words):
        if i + 1 < len(words) and words[i + 1][1] in ("key", "keys") and words[i][1] in THINGS:
            # "car keys" are keys, and no car.
            i += 1
        for n in (3, 2, 1):
            run = words[i : i + n]
            if len(run) < n:
                continue
            said = "-".join(re.sub(r"'s$|'", "", w) for _, w in run)
            forms = {said, re.sub(r"s$", "", said), re.sub(r"es$", "", said)}
            if n == 1 and forms & _NOT_A_THING and not forms & _KEEP_ANYWAY:
                continue
            hit = next((THINGS.get(f) and f or _ALSO.get(f) for f in sorted(forms, key=len, reverse=True) if f in THINGS or f in _ALSO), None)  # fmt: skip
            if hit == "palm" and n == 1 and not re.search(r"\bpalms?\s+(?:trees?|leaves|fronds?)|beach|island|desert|tropic", low):  # fmt: skip
                continue  # "she holds up one palm": a hand, not a tree in the office
            if hit and n == 1 and _is_done(said, low, run[0][0]):
                continue
            if n == 1 and said in ("button", "buttons") and _ON_A_SCREEN.search(low):
                continue
            if n == 1 and forms & _PART_OF and i and said != "keys":
                owner = re.sub(r"[^a-z]", "", words[i - 1][1])
                if owner in THINGS or owner in PLACES or owner in _PART_OF_THESE:
                    continue
            if hit and not _DENIED.search(low[: run[0][0]]):
                out.append((run[0][0], hit))
                i += n - 1
                break
        i += 1
    seen: set[str] = set()
    return [(at, t) for at, t in out if not (t in seen or seen.add(t))]


def events(text: str) -> list[tuple[int, str, str | None]]:
    """What happens, in order: (where in the text, the action, the thing it is done to)."""

    low = text.lower()
    named = things_in(low)
    animals = creatures_in(low)

    def theirs(at: int) -> bool:
        """Said of an animal: "an alien takes the pizza and hugs it"."""
        before = [end for _, end, _ in animals if end <= at]
        if not before:
            return False
        between = low[max(before) : at]
        return not re.search(rf"[.;!?]|\b(?:{_SOMEONE}|he|she|they|who)\b", between)

    found: list[tuple[int, str, str | None]] = []
    for name, words in _GESTURES:
        for m in re.finditer(rf"\b(?:{words})\b", low):
            before = low[: m.start()]
            if _DENIED.search(before) or _NOT_A_PERSON.search(before) or theirs(m.start()):
                continue
            thing = None
            if name in CONTACT:
                # "high-fives the fridge": one person and a thing, not two people.
                near = m.end() + len(re.match(r"(?:\W+\w+){0,3}", low[m.end() :]).group())  # type: ignore[union-attr]
                thing = next((t for at, t in named if m.end() <= at < near), None)
            found.append((m.start(), "press" if thing else name, thing))
            break
    for name, words in _HANDLING:
        for m in re.finditer(rf"\b(?:{words})", low):
            before = low[: m.start()]
            if _DENIED.search(before) or _NOT_A_PERSON.search(before) or theirs(m.start()):
                continue
            rest = low[m.end() :]
            stop = re.search(r"[.;,]| and | then | while | as ", rest)
            limit = m.end() + (stop.start() if stop else len(rest))
            hit = next((t for at, t in named if m.end() <= at < limit), None)
            if hit is None:
                continue
            if any(at == m.start() for at, _, _ in found):
                continue
            found.append((m.start(), name, hit))
            break
    return sorted(found, key=lambda e: e[0])


# Animals that are more often dinner than somebody in the scene, unless they are up to something.
CATCHES = {"fish"}
_IN_WATER = re.compile(
    r"\b(?:underwater|under ?water|under the sea|ocean|the sea|pond|river|lake|tank|aquarium|coral|reef)\b"
)
_ALIVE = re.compile(
    r"^s?\W+(?:\w+\W+){0,3}?(?:swim|say|talk|look|star|blink|jump|leap|flop|float|gasp|watch|escap|wink|sing|danc|shak|nod|think|wait|wave)"
)


def creatures_in(text: str) -> list[tuple[int, int, str]]:
    """Every animal a text puts in the picture: (from, to, which)."""

    out = []
    low = text.lower()
    for m in _CREATURE.finditer(low):
        name = creature_name(m.group(1)) or ("dog" if m.group(1) == "pet" else None)
        if m.group(1) in ("calf", "calves") and re.search(r"\b(?:his|her|their|my|your|its|one)\s+(?:\w+\s+)?$", low[: m.start(1)]):
            continue  # the back of a leg
        if name in CATCHES and not _IN_WATER.search(low) and not _ALIVE.search(low[m.end(1) :]):
            continue  # what the cat walks off with
        if name and not _DENIED.search(text.lower()[: m.start()]):
            out.append((m.start(), m.end(), name))
    return out


def _portable(name: str) -> bool:
    spec = THINGS.get(name) or {}
    return max(spec.get("w", 200), spec.get("h", 200)) <= 420 and not spec.get("holds")


def creature_events(text: str) -> dict[str, list[tuple[str, str | None]]]:
    """What each animal in a written action does, in order, and to what."""

    low = text.lower()
    named = things_in(low)
    found = creatures_in(low)
    out: dict[str, list[tuple[str, str | None]]] = {}
    for n, (_, end, who) in enumerate(found):
        acts = out.setdefault(who, [])
        # Its own part of the sentence: up to a full stop, or the next one to do something.
        stop = re.search(r"[.;!?]|\b(?:while|as) (?:the|a|he|she|they|his|her)\b", low[end:])
        limit = end + stop.start() if stop else len(low)
        other = None
        if n + 1 < len(found) and found[n + 1][0] < limit:
            other, limit = found[n + 1][2], found[n + 1][0]
        part = low[end:limit]
        hits = []
        for name, words in _BEASTLY:
            for m in re.finditer(rf"\b(?:{words})\b", part):
                if re.search(
                    rf"\b(?:{_SOMEONE}|he|she|they|an?|the|his|her)\W+(?:\w+ly\W+)?$",
                    part[: m.start()],
                ):
                    continue  # someone else's doing, or "a sleeping child"
                if not any(m.start() < e and s < m.end() for s, e, _ in hits):
                    hits.append((m.start(), m.end(), name))
        hits.sort()
        for i, (_, e, name) in enumerate(hits):
            to = min(hits[i + 1][0] if i + 1 < len(hits) else len(part), e + 40)
            target = next((t for at, t in named if end + e <= at < end + to), None)
            if re.search(rf"^\W+(?:\w+\W+){{0,4}}?(?:{_SOMEONE}|him|her|them)\b", part[e:to]):
                target = "person"
            elif target is None and other != who and i == len(hits) - 1:
                target = other
            if name in ("fetch", "take", "carry", "drop"):
                # What it has in its mouth, whoever it is for. "Takes the bus" and "brings her
                # joy" leave it with nothing.
                target = next(
                    (t for at, t in named if e + end <= at < end + to and _portable(t)), None
                )
                if target is None:
                    continue
            acts.append((name, target))
    return out


def time_of_day(text: str) -> str | None:
    low = text.lower()
    return next((t for t, words in _TIME_WORDS if re.search(rf"\b(?:{words})\b", low)), None)


def named_place(setting: str) -> str | None:
    """The one drawn place a setting names; None when it names none, or several."""

    low = setting.lower()
    named = [p for p, words in _PLACE_NAMES.items() if re.search(rf"\b(?:{words})\b", low)]
    return named[0] if len(named) == 1 else None


def wanted(spec: dict[str, Any]) -> dict[str, Any]:
    text = _text(spec)
    action = unlabelled(spec.get("action") or spec.get("picture")).lower()
    happens = events(action)
    beasts = creature_events(action)
    from content_lab_factory.reels import places

    setting = str(spec.get("setting") or "")
    # "A courtroom": nobody has drawn one, but it can be put together.
    somewhere = places.of_setting(setting)
    place = None if somewhere else named_place(setting) or named_place(action)
    return {
        "events": happens,
        "creatures": beasts,
        "gestures": [name for _, name, _ in happens],
        "things": [t for _, t in things_in(action) if t not in beasts and t != place][:6],
        "two": any(name in CONTACT for _, name, _ in happens),
        "time": time_of_day(text),
        "place": place,
        "somewhere": somewhere,
    }


def brief(spec: dict[str, Any]) -> str:
    """What a viewer must be able to see in this scene, for the designer's prompt."""

    want = wanted(spec)
    must = []
    if want["events"]:
        must.append(
            "acts " + ", ".join(f"{name} the {t}" if t else name for _, name, t in want["events"])
        )
    if want["things"]:
        must.append("things " + ", ".join(want["things"]))
    for who, acts in want["creatures"].items():
        does = ", ".join(f"{name} the {t}" if t else name for name, t in acts)
        must.append(f"animal {who}" + (f" ({does})" if does else ""))
    if want["two"]:
        must.append("two people, hands meeting")
    if want["time"]:
        must.append(f"time {want['time']}")
    if want["place"]:
        must.append(f"place {want['place']}")
    return "; ".join(must)


# ---- putting back what is missing --------------------------------------------------------


def _num(value: Any, fallback: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return fallback


def _figures(scene: dict[str, Any], kind: str = "character") -> list[dict[str, Any]]:
    return [
        la for la in scene.get("layers") or [] if isinstance(la, dict) and la.get("kind") == kind
    ]


def _acts_of(layer: dict[str, Any]) -> list[dict[str, Any]]:
    return [a for a in layer.get("actions") or [] if isinstance(a, dict) and a.get("action")]


def _alike(a: str) -> set[str]:
    return next((group for group in _ALIKE if a in group), {a})


_FACES = {"sleep": "tired", "type": "neutral", "cry": "sad", "facepalm": "embarrassed", "yawn": "tired", "sigh": "sad", "read": "neutral", "peel": "determined", "throw": "determined", "press": "neutral", "shiver": "scared", "hide": "scared", "collapse": "tired", "think": "confused", "shrug": "confused", "drop": "surprised"}  # fmt: skip


def _timeline(
    happens: list[tuple[int, str, str | None]], spec: dict[str, Any]
) -> list[dict[str, Any]]:
    """Each event at the moment the narrator names it, else spread evenly."""

    seconds = max(0.8, _num(spec.get("seconds"), 3.0))
    happens = happens[: max(1, int(seconds / MIN_ACTION))]
    said = str(spec.get("said") or "").lower()
    even = [seconds * i / len(happens) for i in range(len(happens))]
    patterns = dict([*_GESTURES, *_HANDLING])
    heard = []
    for i, (_, name, _) in enumerate(happens):
        m = re.search(rf"\b(?:{patterns[name]})\b", said) if name in patterns else None
        heard.append(max(0.0, seconds * m.start() / len(said) - 0.2) if m and i else even[i])
    fits = all(b - a >= MIN_ACTION for a, b in itertools.pairwise(heard))
    times = heard if fits and seconds - heard[-1] >= MIN_ACTION else even
    # A hand needs a moment to get to a thing: nobody starts the scene already touching it.
    if happens[0][2] and times[0] < 0.5 and seconds > 1.8:
        times[0] = min(0.7, (times[1] - MIN_ACTION) if len(times) > 1 else 0.7)
        times[0] = max(0.0, times[0])
    return [
        {
            "at": round(at, 2),
            "action": name,
            "expression": _FACES.get(name, "happy"),
            **({"target": thing} if thing else {}),
        }
        for at, (_, name, thing) in zip(times, happens, strict=True)
    ]


def _partner(
    lead: dict[str, Any], cast: list[dict[str, Any]], colours: list[str]
) -> dict[str, Any]:
    """The second person: someone already in the reel, else someone who looks different."""

    def look(la: dict[str, Any]) -> tuple[Any, ...]:
        return la.get("hair"), la.get("top_color")

    other = next((la for la in cast if look(la) != look(lead)), None)
    if other is None:
        dark = str(lead.get("skin") or "").lower() in ("#8d5524", "#5c3a21", "#c68642")
        top = next((c for c in colours[3:] + colours[:3] if c != lead.get("top_color")), "#e8590c")
        other = {
            "id": "friend",
            "hair": "bun" if lead.get("hair") != "bun" else "short",
            "hair_color": "#8d5524" if dark else "#111111",
            "skin": "#f1c27d" if dark else "#8d5524",
            "top_color": top,
            "bottom_color": "#3b3b4f",
            "outfit": "jacket" if lead.get("outfit") != "jacket" else "tee",
        }
    keep = (
        "id", "hair", "hair_color", "skin", "top_color", "bottom_color", "outfit", "build",
        "accessory", "age", "beard", "eye_color", "shoe_color",
    )  # fmt: skip
    return {"kind": "character", **{k: other[k] for k in keep if other.get(k)}}


#: Where somebody stands to be out of even the widest shot, which sees -300 to 1380.
OFF_LEFT, OFF_RIGHT = -500.0, 1580.0


def walks_in(person: dict[str, Any]) -> dict[str, Any] | None:
    """The walk that brings somebody who starts out of the picture into it, if there is one."""

    middle = _num(person.get("x"), 330) + _num(person.get("w"), 420) / 2
    if 0 <= middle <= 1080:
        return None
    for a in person.get("actions") or []:
        if a.get("action") in ("walk", "run") and 0 <= _num(a.get("to"), -999) <= 1080:
            return a  # type: ignore[no-any-return]
    return None


def _meet(lead: dict[str, Any], other: dict[str, Any]) -> None:
    """Two people face to face. The renderer closes the last bit of distance between them."""

    h = min(max(_num(lead.get("h"), 820), 700), 900)
    y = _num(lead.get("y"), 780)
    if (lead.get("facing") or "right") == "left":
        lead, other = other, lead
    for la, x, facing in ((lead, 330.0, "right"), (other, 750.0, "left")):
        coming = walks_in(la)
        if coming:  # still on their way: they stop here, and are not here until they do
            coming["to"] = x
        at = x if not coming else OFF_LEFT if x < 540 else OFF_RIGHT
        la.update(x=at - 210, y=y, w=420.0, h=h, facing=facing)
        # Actions run on each person's own clock: both must start with the scene.
        for timed in ("delay", "until", "exit"):
            la.pop(timed, None)


_UNDER_THE_SKY = {"doorstep", "street", "alley", "rooftop", "park", "garden", "forest", "camp", "beach", "field", "mountain", "snow", "playground", "farm", "outdoors", "underwater", "space"}  # fmt: skip


def outside(bg: Any) -> bool:
    """Under the sky, where nobody has a table to put things on."""

    if not isinstance(bg, dict):
        return False
    if isinstance(bg.get("made"), dict):
        return not bg["made"].get("indoor")
    return place_name(bg.get("world")) in _UNDER_THE_SKY


def add_thing(
    layers: list[dict[str, Any]], name: str, near: float = 760.0, *, table: bool = True
) -> dict[str, Any]:
    """Put a thing into a scene somewhere it makes sense: small things on something."""

    spec = THINGS.get(name) or {}
    layer: dict[str, Any] = {"kind": "object", "id": name, "thing": name, "x": near}
    small = spec.get("w", 200) < 300 and spec.get("h", 200) < 320
    if spec.get("sits") == "wall":
        layer["place"] = "wall"
    elif spec.get("sits") == "float":
        layer["place"] = "air"
    elif small and not spec.get("holds"):
        under = next(
            (
                la
                for la in layers
                if la.get("kind") == "object"
                and (THINGS.get(thing_name(la.get("thing")) or "") or {}).get("holds")
                and thing_name(la.get("thing")) not in ("box", "car", "fridge", "bookshelf")
            ),
            None,
        ) or next((la for la in layers if la.get("being") and (THINGS.get(thing_name(la["being"]) or "") or {}).get("holds")), None)  # fmt: skip
        if under is None and not table:
            # Nobody has a table out on the headland: it stands on the ground.
            layer["place"] = "floor"
            layers.insert(0, layer)
            return layer
        if under is None:
            under = {"kind": "object", "id": "table", "thing": "table", "x": near, "place": "floor"}
            layers.insert(0, under)
        layer["place"] = str(under.get("id") or "table")
        layer["x"] = _num(under.get("x"), near)
    else:
        layer["place"] = "floor"
    layers.insert(0, layer)
    return layer


_AFLOAT = {"boat", "ship", "sailing-ship", "canoe"}


def _same(a: str | None, b: str) -> bool:
    """A desk lamp is a lamp, whichever of the two the script or the drawing says."""

    if not a:
        return False
    if a in _AFLOAT and b in _AFLOAT:
        return True  # the script's ship is the designer's boat
    # ... and a pizza box brings the pizza.
    mine, theirs = a.split("-"), b.split("-")
    return a == b or mine[-1] in theirs or theirs[-1] in mine


def _has_thing(scene: dict[str, Any], name: str) -> bool:
    made = (scene.get("background") or {}).get("made") or {}
    if any(_same(thing_name(t.get("thing")), name) for t in made.get("set") or []):
        return True  # part of the place itself
    for la in scene.get("layers") or []:
        if not isinstance(la, dict):
            continue
        if la.get("kind") == "object" and any(
            _same(n, name)
            for n in (thing_name(la.get("thing")), thing_name(la.get("id")), key(la.get("id")))
        ):
            return True
        if la.get("kind") in ("character", "animal") and _same(thing_name(la.get("prop")), name):
            return True
        if la.get("being") and any(_same(n, name) for n in (thing_name(la["being"]), key(la.get("id")))):  # fmt: skip
            return True
        if (
            la.get("kind") == "svg"
            and name.replace("-", " ") in str(la.get("markup") or "").lower()
        ):
            return True
    return False


def stage(
    raw: list[dict[str, Any]],
    scenes: list[dict[str, Any]],
    palette: list[str],
    notes: list[str],
) -> None:
    """Put back what the script asked for and the design left out. Edits ``raw`` in place."""

    cast = [la for sc in raw for la in _figures(sc)]
    last: tuple[Any, str] | None = None  # (place, time) of the scene before
    for i, sc in enumerate(raw):
        beat = int(_num(sc.get("beat"), i))
        if not 0 <= beat < len(scenes):
            continue
        spec = scenes[beat]
        want = wanted(spec)
        bg = sc.get("background")
        if isinstance(bg, dict) and bg.get("kind") == "world" and place_name(bg.get("world")):
            bg["world"] = place_name(bg["world"])
            if not want["time"] and last and bg.get("time") not in TIMES:
                # The same room stays at the same hour until the script says otherwise.
                want["time"] = last[1] if last[0] == (want["place"] or _place_of(bg)) else None
            _set_place(bg, want, notes, beat)
            last = (_place_of(bg), bg["time"]) if bg.get("time") else None
        _bring_animals(sc, want["creatures"], spec, notes, beat)
        people = _figures(sc)
        if not people:
            _things_for(sc, want["things"], notes, beat)
            continue  # drawn another way (an animal, the designer's own artwork)
        lead = people[0]
        _eyes_shut(people, str(spec.get("action") or ""))
        busy = [a for la in people for a in _acts_of(la) if a["action"] not in _FILLER]
        if len(busy) < 2 or not any(_portable_thing(la) for la in _figures(sc, "object")):
            # A scene the designer staged keeps to what it staged: every noun of the script beside
            # it (a second box of chips, a t-shirt on a table) is one more thing to puzzle over.
            _things_for(sc, want["things"], notes, beat)
        # The designer's "grab" is the script's "picks up".
        shown = {action_name(a["action"]) or a["action"] for la in people for a in _acts_of(la)}
        missing = [e for e in want["events"] if not _alike(e[1]) & shown]
        if missing:
            lead = _doer(people, str(spec.get("action") or ""), missing[0][0])
            meant = shown - _FILLER
            if len(meant) >= 3 or meant & {"sleep", "lie"}:
                missing = []  # enough is going on, and nobody is woken up to do more
            elif len(meant) >= 2:
                missing = _fit_in(lead, missing, want["events"], spec)
            else:
                _act_it_out(lead, want["events"], spec)
        if missing:
            notes.append(
                f"scene {beat}: added {', '.join(name for _, name, _ in missing)} from the script"
            )
        _together(sc, lead, people, cast, palette, notes, beat)
        _seat(sc, people, any(a["action"] in CONTACT for a in _acts_of(lead)))


_EYES_SHUT = re.compile(
    r"\beyes (?:still |tight(?:ly)? |half )?(?:shut|closed)|\bsleep-?walk\w*|\bsleep-?eat\w*|\bin (?:his|her|their) sleep\b|\bfast asleep\b"
)


def _eyes_shut(people: list[dict[str, Any]], text: str) -> None:
    """Eating at 3am with their eyes shut: the joke is lost on a face that is wide awake."""

    if not (m := _EYES_SHUT.search(text.lower())):
        return
    who = _doer(people, text, m.start())
    for a in who.get("actions") or []:
        if isinstance(a, dict):
            a["expression"] = "asleep"
    who["expression"] = "asleep"


def _portable_thing(layer: dict[str, Any]) -> bool:
    """Something the scene is about, and not the table it stands on."""

    kind = thing_name(layer.get("thing"))
    spec = THINGS.get(kind or "") or {}
    return kind is None or not (spec.get("holds") or spec.get("sits") == "wall" or kind in ("chair", "lamp"))


def show_subject(
    sc: dict[str, Any], subject: str, spec: dict[str, Any], notes: list[str]
) -> bool | None:
    """What a reel is about is there in its first picture: roast potatoes, a goose, a plant.
    None when the subject isn't something that can be drawn (rent increases)."""

    things = [name for _, name in things_in(subject)][:1]
    beasts = [name for *_, name in creatures_in(subject)][:1]
    if not things and not beasts:
        return None
    if beasts:
        _bring_animals(sc, {beasts[0]: []}, spec, notes, 0)
    elif not _has_thing(sc, things[0]) and isinstance(sc.get("layers"), list):
        shown = add_thing(sc["layers"], things[0], table=not outside(sc.get("background")))
        shown["size"] = 1.5
        notes.append(f"scene 0: drew the {things[0]} the reel is about")
    return True


def _things_for(sc: dict[str, Any], things: list[str], notes: list[str], beat: int) -> None:
    """The things the script names and the design left out, away from whoever is there."""

    bg = sc.get("background")
    if not (isinstance(bg, dict) and place_name(bg.get("world"))):
        return
    cast = [*_figures(sc), *_figures(sc, "animal")]
    if not cast:
        return
    absent = [t for t in things if not _has_thing(sc, t)][:4]
    at = 760.0 if _num(cast[0].get("x"), 210) < 420 else 320.0
    for t in absent:
        add_thing(sc["layers"], t, at, table=not outside(bg))
    if absent:
        notes.append(f"scene {beat}: drew the {', '.join(absent)} the script names")


def _bring_animals(
    sc: dict[str, Any],
    beasts: dict[str, list[tuple[str, str | None]]],
    spec: dict[str, Any],
    notes: list[str],
    beat: int,
) -> None:
    """The animals a script names are there, and do what it says they do."""

    here = _figures(sc, "animal")
    seconds = max(0.8, _num(spec.get("seconds"), 3.0))
    for who, does in list(beasts.items())[:3]:
        layer = next(
            (la for la in here if creature_name(la.get("species") or la.get("id")) == who), None
        ) or (here[0] if len(here) == 1 and len(beasts) == 1 else None)
        if layer is None:
            if _has_thing(sc, who) or not isinstance(sc.get("layers"), list):
                continue
            people = _figures(sc)
            left = bool(people) and _num(people[0].get("x"), 210) > 420
            layer = {
                "kind": "animal",
                "id": who,
                "species": who,
                "x": (320.0 if left else 760.0) - 190,
                "y": FEET + 10 - 304,
                "w": 380.0,
                "facing": "right" if left else "left",
                "actions": [],
            }
            sc["layers"].append(layer)
            notes.append(f"scene {beat}: drew the {who} the script names")
        if does and not {a["action"] for a in _acts_of(layer)} - {"idle", "look"}:
            lead = next((la.get("id") for la in _figures(sc) if la.get("id")), None)
            step = seconds / len(does)
            if step < MIN_ACTION:
                does = does[: max(1, int(seconds / MIN_ACTION))]
                step = seconds / len(does)
            layer["actions"] = [
                {"at": round(i * step, 2), "action": name, **({"target": t} if t else {})}
                for i, (name, t) in enumerate((n, lead if t == "person" else t) for n, t in does)
            ]


# What a designer writes when nothing in particular happens.
_FILLER = {
    "idle",
    "talk",
    "nod",
    "think",
    "look-up",
    "look-down",
    "shrug",
    "point",
    "hands-on-hips",
}


def _act_it_out(
    lead: dict[str, Any], events: list[tuple[int, str, str | None]], spec: dict[str, Any]
) -> None:
    """The scene had nothing much going on: the lead does what the script says happens."""

    wants = {name for _, name, _ in events}
    timed = _timeline(events, spec)
    seconds = _num(spec.get("seconds"), 3.0)
    for a in _acts_of(lead):
        # What they did besides stays where it still has room.
        t = _num(a.get("at"), 0)
        if (
            a["action"] not in wants
            and a["action"] not in ("idle", "talk")
            and t <= seconds - MIN_ACTION
            and all(abs(t - b["at"]) >= MIN_ACTION for b in timed)
        ):
            timed.append(a)
    lead["actions"] = sorted(timed, key=lambda a: _num(a.get("at"), 0))


def _doer(people: list[dict[str, Any]], text: str, at: int) -> dict[str, Any]:
    """Who the script means: whoever it named last, a person where it says she or he."""

    said = re.split(r"[.;!?]", text.lower()[:at])[-1]
    named = [(said.rfind(w), la) for la in people for w in str(la.get("id") or "").lower().split("-") if len(w) > 2 and w in said]  # fmt: skip
    human = next((la for la in people if not la.get("being")), None)
    if human is not None:
        named += [(m.start(), human) for m in re.finditer(rf"\b(?:{_SOMEONE}|he|she|they|who|i)\b", said)][-1:]  # fmt: skip
    being = next((la for la in people if la.get("being")), None)
    if being is not None:
        named += [(m.start(), being) for m in re.finditer(r"\bit\b", said)][-1:]
    return max(named, key=lambda n: n[0])[1] if named else human or people[0]


def _fit_in(
    lead: dict[str, Any],
    missing: list[tuple[int, str, str | None]],
    events: list[tuple[int, str, str | None]],
    spec: dict[str, Any],
) -> list[tuple[int, str, str | None]]:
    """A scene the designer directed keeps its acts. What it left out goes where nothing
    much happens; returns what found a place."""

    when = {(a["action"], a.get("target")): a for a in _timeline(events, spec)}
    acts = _acts_of(lead)
    fitted = []
    for event in missing:
        new = when.get((event[1], event[2]))
        if new is None:
            continue
        near = [a for a in acts if abs(_num(a.get("at"), 0) - new["at"]) < MIN_ACTION]
        if any(a["action"] not in _FILLER for a in near):
            continue
        acts = [a for a in acts if a not in near] + [new]
        fitted.append(event)
    lead["actions"] = sorted(acts, key=lambda a: _num(a.get("at"), 0))
    return fitted


def _together(
    sc: dict[str, Any],
    lead: dict[str, Any],
    people: list[dict[str, Any]],
    cast: list[dict[str, Any]],
    palette: list[str],
    notes: list[str],
    beat: int,
) -> None:
    # Hugging a phone takes one person.
    things = {
        key(la.get(k)) for la in sc["layers"] if la.get("kind") == "object" for k in ("id", "thing") if la.get(k)
    }

    def contacts(la: dict[str, Any]) -> list[dict[str, Any]]:
        return [a for a in _acts_of(la) if a["action"] in CONTACT and key(a.get("target")) not in things]

    together = contacts(lead)
    if not together:
        for la in people[1:]:
            together = contacts(la)
            if together:
                lead, people = la, [la, *(p for p in people if p is not la)]
                break
    if not together:
        return
    if len(people) == 1:
        other = _partner(lead, cast, palette)
        sc["layers"].insert(sc["layers"].index(lead) + 1, other)
        notes.append(f"scene {beat}: added the second person")
    else:
        met = {key(a.get("target")) for a in together}
        other = next((p for p in people[1:] if key(p.get("id")) in met), people[1])
    # The other person makes the same gesture at the same moment, or no hands meet.
    back = {"target": lead["id"]} if lead.get("id") else {}
    same = [
        {**a, **(back if a["action"] in CONTACT and a.get("target") else {})}
        for a in _acts_of(lead)
        if a["action"] in (*CONTACT, "cheer", "clap", "laugh", "jump")
    ]
    own = [dict(a) for a in _acts_of(other) if a["action"] not in CONTACT]
    if any(a["action"] != "idle" for a in own):
        # They have things of their own to do: walk in first, then hug.
        when = [_num(a.get("at"), 0) for a in same if a["action"] in CONTACT]
        own = [a for a in own if all(abs(_num(a.get("at"), 0) - t) > 0.3 for t in when)]
        mine = own + [a for a in same if a["action"] in CONTACT]
    else:
        mine = same + [
            {"at": a.get("at", 0), "action": "nod", "expression": "happy"}
            for a in _acts_of(lead)
            if a["action"] not in (*CONTACT, "cheer", "clap", "laugh", "jump")
        ]
    other["actions"] = sorted(mine, key=lambda a: _num(a.get("at"), 0))
    for la in (lead, other):
        la["prop"] = "none"
    _meet(lead, other)


def _place_of(bg: dict[str, Any]) -> str:
    return str((bg.get("made") or {}).get("name") or bg.get("world"))


def _set_place(bg: dict[str, Any], want: dict[str, Any], notes: list[str], beat: int) -> None:
    # A place the art director put together says more than the one word we recognised in it
    # ("car park" is not a park).
    if want["place"] and want["place"] != bg["world"] and not bg.get("made"):
        notes.append(f"scene {beat}: moved from the {bg['world']} to the {want['place']}")
        bg["world"] = want["place"]
    elif want.get("somewhere") and not bg.get("made"):
        from content_lab_factory.reels import places

        notes.append(f"scene {beat}: moved from the {bg['world']} to the {want['somewhere']}")
        bg.update(world=places.NAME, made=places.police(places.made(want["somewhere"])))
    time = want["time"] or (bg.get("time") if bg.get("time") in TIMES else None)
    if time:
        bg["time"] = time


def _seat(sc: dict[str, Any], people: list[dict[str, Any]], together: bool) -> None:
    """Someone typing or asleep indoors sits behind a desk instead of standing in a room."""

    bg = sc.get("background")
    if not isinstance(bg, dict):
        return
    if together:
        bg.pop("front", None)
        return
    first = _acts_of(people[0])
    seated = bool(first) and first[0]["action"] in ("type", "sleep")
    indoors = bg.get("world") in ("office", "bedroom", "classroom", "kitchen", "cafe", "library")
    lying = any(
        thing_name(la.get("thing")) in ("bed", "sofa", "desk", "table")
        for la in _figures(sc, "object")
    )
    if seated and indoors and not lying and bg.get("front") not in FRONTS[1:]:
        bg["front"] = "table" if bg["world"] in ("kitchen", "cafe") else "desk"
    if bg.get("front") in FRONTS[1:] and people[0].get("prop") == "laptop":
        people[0]["prop"] = "none"  # it is on the desk


def front_line(layers: list[dict[str, Any]]) -> tuple[float, float] | None:
    """(top of the desk, x of the person at it) for the scene's first figure."""

    who = next((la for la in layers if la.get("kind") == "character"), None)
    if who is None:
        return None
    return FRONT_Y, round(float(who["x"]) + float(who["w"]) / 2, 1)
