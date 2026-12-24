"""What somebody in a storyboard looks like, when the director said it in words or not at all.

"nan", "a tired chef with a grey bun", "postman in a red cap": the cast's own fields come first,
then what the words say. What nobody said is made up from the name, so two strangers never turn
out as the same dark-haired person in a T-shirt, and the same stranger always looks the same.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from content_lab_factory.reels import staging

_YOUNG = {"boy", "girl", "kid", "child", "baby", "toddler", "son", "daughter", "schoolboy", "schoolgirl", "pupil", "young-kid"}  # fmt: skip
_OLD = {"old", "elderly", "nan", "nana", "nanna", "gran", "granny", "grandma", "grandmother", "grandad", "granddad", "grandpa", "grandfather", "pensioner", "ancient", "retired"}  # fmt: skip
_SHE = {"woman", "girl", "lady", "mum", "mom", "mother", "nan", "nana", "nanna", "gran", "granny", "grandma", "grandmother", "sister", "daughter", "wife", "bride", "queen", "princess", "aunt", "auntie", "waitress", "actress", "witch", "schoolgirl", "she", "her", "girlfriend"}  # fmt: skip
_HE = {"man", "boy", "guy", "bloke", "dad", "father", "grandad", "granddad", "grandpa", "grandfather", "brother", "son", "husband", "groom", "king", "prince", "uncle", "waiter", "schoolboy", "he", "his", "boyfriend", "postman"}  # fmt: skip

_HAIR = {
    "bald": "bald", "bun": "bun", "topknot": "bun", "ponytail": "ponytail", "pigtails": "braids", "plaits": "braids",
    "braids": "braids", "braided": "braids", "afro": "afro", "curly": "curly", "curls": "curly", "bob": "bob", "fringe": "bob",
    "quiff": "quiff", "messy": "messy", "scruffy": "messy", "wavy": "wavy", "pixie": "pixie", "mohawk": "mohawk",
    "beanie": "beanie", "hijab": "hijab", "headscarf": "hijab", "dreadlocks": "locs", "locs": "locs", "dreads": "locs",
    "buzz": "buzz", "shaved": "buzz", "crewcut": "buzz", "parting": "side-part", "cap": "cap",
}  # fmt: skip
_WORN = {
    "t-shirt": "tee", "tshirt": "tee", "tee": "tee", "hoodie": "hoodie", "jumper": "sweater", "sweater": "sweater",
    "cardigan": "sweater", "sweatshirt": "sweater", "dress": "dress", "skirt": "skirt", "suit": "suit", "apron": "apron",
    "jacket": "jacket", "blazer": "jacket", "coat": "coat", "raincoat": "coat", "trenchcoat": "coat", "pyjamas": "pyjamas",
    "pajamas": "pyjamas", "overalls": "overalls", "dungarees": "overalls", "shirt": "shirt", "blouse": "shirt",
    "robe": "robe", "gown": "gown", "uniform": "uniform", "scrubs": "scrubs", "tuxedo": "tuxedo", "turtleneck": "turtleneck",
    "vest": "vest", "armour": "armour", "armor": "armour", "spacesuit": "spacesuit", "shorts": "shorts", "stripes": "stripes",
    "striped": "stripes", "hi-vis": "hi-vis", "hi-viz": "hi-vis", "kit": "football-kit",
}  # fmt: skip
_ON = {
    "glasses": "glasses", "spectacles": "glasses", "sunglasses": "sunglasses", "shades": "sunglasses", "headphones": "headphones",
    "scarf": "scarf", "earrings": "earrings", "backpack": "backpack", "rucksack": "backpack", "medal": "medal", "crown": "crown",
    "cape": "cape", "cloak": "cape", "helmet": "helmet", "headset": "headset", "headband": "headband", "halo": "halo", "horns": "horns",
}  # fmt: skip
_BEARDS = {"beard": "beard", "bearded": "beard", "stubble": "stubble", "stubbly": "stubble", "moustache": "moustache", "mustache": "moustache", "goatee": "goatee"}  # fmt: skip
_BUILDS = {"tall": "slim", "lanky": "slim", "thin": "slim", "skinny": "slim", "slim": "slim", "big": "broad", "muscular": "broad", "burly": "broad", "stocky": "broad", "broad": "broad", "plump": "broad", "chubby": "broad", "large": "broad"}  # fmt: skip
# What a job wears: outfit, then what goes with it.
_JOBS = {
    "chef": ("chef", "chef-hat"), "cook": ("apron", None), "baker": ("apron", "chef-hat"), "waiter": ("vest", None),
    "waitress": ("apron", None), "barista": ("apron", None), "doctor": ("lab-coat", None), "scientist": ("lab-coat", "glasses"),
    "nurse": ("scrubs", None), "dentist": ("scrubs", None), "surgeon": ("scrubs", None), "vet": ("scrubs", None),
    "builder": ("hi-vis", "hard-hat"), "plumber": ("overalls", None), "mechanic": ("overalls", None), "farmer": ("overalls", "sun-hat"),
    "astronaut": ("spacesuit", None), "detective": ("coat", "detective-hat"), "judge": ("robe", None), "wizard": ("robe", "wizard-hat"),
    "witch": ("dress", "witch-hat"), "king": ("robe", "crown"), "queen": ("gown", "crown"), "knight": ("armour", None),
    "pirate": ("stripes", "pirate-hat"), "cowboy": ("shirt", "cowboy-hat"), "ninja": ("ninja", None), "superhero": ("superhero", "cape"),
    "bride": ("gown", "flower-crown"), "groom": ("tuxedo", None), "boss": ("suit", None), "manager": ("suit", None),
    "businessman": ("suit", None), "businesswoman": ("suit", None), "investor": ("suit", None), "lawyer": ("suit", None),
    "banker": ("suit", None), "politician": ("suit", None), "postman": ("uniform", None), "policeman": ("uniform", None),
    "guard": ("uniform", None), "soldier": ("uniform", None), "pilot": ("uniform", None), "footballer": ("football-kit", None),
    "runner": ("tank", "headband"), "athlete": ("tank", "headband"), "graduate": ("robe", "graduation-cap"), "santa": ("robe", "santa-hat"),
}  # fmt: skip

#: Jobs whose "suit" is their own kind of suit.
_DRESSED = ("superhero", "astronaut", "knight", "ninja")

#: Words that are people, whoever they are.
PEOPLE = (_YOUNG | _OLD | _SHE | _HE | set(_JOBS)) - {"old", "elderly", "ancient", "retired", "she", "her", "he", "his", "guard"}  # fmt: skip

_DRESSED_IN = "|".join(sorted((set(_WORN) | set(_ON)) - {"shorts", "stripes", "striped", "kit"}, key=len, reverse=True))  # fmt: skip
_WITH = "|".join(sorted(set(_ON) | set(_BEARDS) | (set(_HAIR) - {"cap", "bald", "shaved", "bob"}) | {"hair"}, key=len, reverse=True))  # fmt: skip
#: "a woman in a red dress", "a man with a beard": how they look, not where they are or what they hold.
LOOKS = re.compile(rf"\s(?:(?:in|wearing|and)\s+((?:[\w-]+\s+){{0,3}}?(?:{_DRESSED_IN}))|(?:with|and)\s+((?:[\w-]+\s+){{0,3}}?(?:{_WITH})))(?=\s|[,.;]|$)", re.IGNORECASE)  # fmt: skip

#: Common first names. "ben" standing by the door is somebody, not an object nobody has drawn.
NAMES = frozenset(
    [
        "aaron",
        "abdul",
        "abigail",
        "adam",
        "adele",
        "ahmed",
        "aisha",
        "alan",
        "alex",
        "alexa",
        "ali",
        "alice",
        "amara",
        "amelia",
        "amina",
        "amir",
        "amy",
        "ana",
        "andrea",
        "andrew",
        "andy",
        "angela",
        "anita",
        "anna",
        "anne",
        "anthony",
        "anya",
        "arjun",
        "arthur",
        "asha",
        "ava",
        "ayesha",
        "barbara",
        "barry",
        "becky",
        "bella",
        "ben",
        "benji",
        "beth",
        "betty",
        "bob",
        "brenda",
        "brian",
        "bruno",
        "callum",
        "carla",
        "carlos",
        "carmen",
        "carol",
        "caroline",
        "cathy",
        "charles",
        "charlie",
        "charlotte",
        "chen",
        "chloe",
        "chris",
        "claire",
        "clara",
        "colin",
        "connor",
        "craig",
        "dan",
        "daniel",
        "danny",
        "dave",
        "david",
        "dean",
        "deborah",
        "dennis",
        "derek",
        "diana",
        "diego",
        "dina",
        "dom",
        "donna",
        "doris",
        "dorothy",
        "doug",
        "dylan",
        "eddie",
        "edith",
        "edward",
        "eileen",
        "elena",
        "eli",
        "elijah",
        "elise",
        "ella",
        "ellen",
        "ellie",
        "emily",
        "emma",
        "eric",
        "erin",
        "ethan",
        "eva",
        "evan",
        "evelyn",
        "faith",
        "farah",
        "fatima",
        "felix",
        "finn",
        "fiona",
        "fred",
        "freddie",
        "gareth",
        "gary",
        "gavin",
        "gemma",
        "geoff",
        "george",
        "gina",
        "glen",
        "gloria",
        "gordon",
        "graham",
        "greg",
        "gwen",
        "hana",
        "hannah",
        "hans",
        "harold",
        "harriet",
        "harry",
        "hassan",
        "hazel",
        "helen",
        "henry",
        "hugh",
        "ian",
        "ibrahim",
        "imran",
        "ingrid",
        "isaac",
        "isabel",
        "isabella",
        "isla",
        "ivan",
        "jake",
        "james",
        "jamie",
        "jan",
        "jane",
        "janet",
        "jasmine",
        "jason",
        "javier",
        "jay",
        "jean",
        "jeff",
        "jen",
        "jennifer",
        "jenny",
        "jess",
        "jessica",
        "jim",
        "jin",
        "joan",
        "joanna",
        "joe",
        "john",
        "jon",
        "jonas",
        "jordan",
        "jose",
        "joseph",
        "josh",
        "joyce",
        "juan",
        "judith",
        "judy",
        "julia",
        "julie",
        "kai",
        "karen",
        "karim",
        "kate",
        "katie",
        "keith",
        "kelly",
        "ken",
        "kenji",
        "kevin",
        "khalid",
        "kim",
        "kofi",
        "kwame",
        "kyle",
        "lara",
        "laura",
        "lauren",
        "layla",
        "lea",
        "leah",
        "lee",
        "lena",
        "leo",
        "leon",
        "leroy",
        "lewis",
        "liam",
        "lila",
        "lina",
        "linda",
        "lisa",
        "liz",
        "lola",
        "lorna",
        "louis",
        "louise",
        "lucas",
        "lucia",
        "lucy",
        "luis",
        "luke",
        "luna",
        "mabel",
        "maddie",
        "maggie",
        "mahi",
        "malik",
        "marco",
        "margaret",
        "maria",
        "marie",
        "mario",
        "martha",
        "martin",
        "marvin",
        "mary",
        "mason",
        "matt",
        "matteo",
        "matthew",
        "maureen",
        "maya",
        "megan",
        "mei",
        "mia",
        "michael",
        "mick",
        "miguel",
        "mike",
        "mila",
        "milo",
        "mina",
        "miriam",
        "mo",
        "mohamed",
        "mohammed",
        "molly",
        "mona",
        "monica",
        "muhammad",
        "nadia",
        "nancy",
        "naomi",
        "natalie",
        "natasha",
        "nathan",
        "neil",
        "nia",
        "nick",
        "nicola",
        "nigel",
        "nina",
        "noah",
        "noor",
        "nora",
        "norman",
        "nova",
        "oliver",
        "olivia",
        "omar",
        "oscar",
        "otis",
        "owen",
        "pablo",
        "pam",
        "pat",
        "patricia",
        "patrick",
        "paul",
        "paula",
        "pauline",
        "pedro",
        "penny",
        "pete",
        "peter",
        "phil",
        "philip",
        "phoebe",
        "priya",
        "rachel",
        "rahul",
        "raj",
        "ralph",
        "ravi",
        "rebecca",
        "reggie",
        "rekha",
        "rhys",
        "ricardo",
        "richard",
        "rick",
        "rita",
        "roberto",
        "roger",
        "ron",
        "rosa",
        "rosie",
        "ross",
        "roy",
        "rupert",
        "ryan",
        "sabrina",
        "sadie",
        "saira",
        "sally",
        "sam",
        "samir",
        "samuel",
        "sandra",
        "sanjay",
        "sara",
        "sarah",
        "sasha",
        "scott",
        "sean",
        "serena",
        "shane",
        "sharon",
        "sheila",
        "simon",
        "sofia",
        "sophia",
        "sophie",
        "stan",
        "stella",
        "steph",
        "stephen",
        "steve",
        "stuart",
        "sue",
        "sunita",
        "susan",
        "suzy",
        "tara",
        "tariq",
        "ted",
        "terry",
        "tess",
        "theo",
        "thomas",
        "tim",
        "tina",
        "toby",
        "tom",
        "tommy",
        "tony",
        "tracey",
        "tracy",
        "trevor",
        "tyler",
        "uma",
        "vera",
        "vicky",
        "victor",
        "victoria",
        "vijay",
        "vikram",
        "vince",
        "walter",
        "wayne",
        "wendy",
        "wilf",
        "winston",
        "xavier",
        "yara",
        "yasmin",
        "yuki",
        "yusuf",
        "zach",
        "zahra",
        "zain",
        "zara",
        "zoe",
    ]
)

COLOURS = {
    "red": "#d8453b", "orange": "#ee8434", "yellow": "#f3c33c", "mustard": "#d9a02b", "gold": "#e0b040", "green": "#4c9a5b",
    "olive": "#7d8245", "mint": "#9ad9be", "teal": "#2f8f8f", "turquoise": "#43b9b4", "blue": "#3f74c9", "navy": "#2a3764",
    "purple": "#7c56b8", "lilac": "#b9a2dc", "pink": "#ec86ab", "maroon": "#7d2a38", "burgundy": "#7d2a38", "brown": "#7a4f35",
    "beige": "#d8c2a0", "cream": "#f1e6cf", "white": "#f4f2ec", "grey": "#9a9da8", "gray": "#9a9da8", "silver": "#c9ccd6",
    "black": "#2a2a33",
}  # fmt: skip
_HAIR_COLOURS = {"blonde": "#e6c25f", "blond": "#e6c25f", "ginger": "#c9622c", "red": "#b8482a", "grey": "#c3c2cc", "gray": "#c3c2cc", "silver": "#d5d5de", "white": "#eceaf0", "black": "#1d1a20", "brown": "#5a3a28", "dark": "#2b1d14", "auburn": "#7e3b22"}  # fmt: skip

_HERS = ["bun", "bob", "long", "wavy", "ponytail", "braids", "curly", "pixie"]
_HIS = ["short", "quiff", "side-part", "buzz", "curly", "messy", "afro"]
_NATURAL = ["#1d1a20", "#2b1d14", "#5a3a28", "#7e3b22", "#c9622c", "#d9b25a"]
_GREY = ["#c3c2cc", "#d5d5de", "#eceaf0"]
_TOPS = [
    "#e0654a",
    "#4f7fc4",
    "#5f9e7a",
    "#e2ad45",
    "#8b6bb5",
    "#3f9a9a",
    "#c9566f",
    "#f1e6cf",
    "#7a8aa0",
]
_TROUSERS = ["#2f3b57", "#4b6a96", "#5b5148", "#3a3a44", "#8b7a5e"]
_FORMAL = {"suit": "#3b4258", "uniform": "#33507a", "lab-coat": "#f4f2ec", "chef": "#f4f2ec", "scrubs": "#5fb0ae", "tuxedo": "#23242e", "armour": "#a9b0c0", "spacesuit": "#eef0f4", "ninja": "#23242e", "hi-vis": "#f08a2c"}  # fmt: skip
_SUITS_THE_PART = {"king": "#a8323e", "queen": "#8b3a8a", "wizard": "#4a3f94", "witch": "#33284d", "detective": "#c2a477", "judge": "#2a2a33", "santa": "#cc3b36", "bride": "#f8f4ee", "graduate": "#2a2a33", "farmer": "#4b6a96", "superhero": "#d8453b"}  # fmt: skip
_SKIN = ["#f6d3b8", "#edbd97", "#dda27a", "#c68a5e", "#a56c43", "#7d4e30", "#5b3a26"]
_EVERYDAY = ["tee", "hoodie", "sweater", "shirt", "jacket", "stripes"]


def today(wears: str) -> dict[str, Any]:
    """What somebody has on in one scene only: "mum in blue pyjamas"."""

    said = re.findall(r"[a-z][a-z-]*", str(wears or "").lower())
    out: dict[str, Any] = {}
    for at, w in enumerate(said):
        if w in _WORN:
            out["outfit"] = _WORN[w]
            out["top_color"] = next((COLOURS[c] for c in reversed(said[max(0, at - 2) : at]) if c in COLOURS), _FORMAL.get(_WORN[w]))  # fmt: skip
        if w in _ON:
            out["accessory"] = _ON[w]
    return {k: v for k, v in out.items() if v}


def dress(person: dict[str, Any], also: str = "", *, reel_id: str = "") -> dict[str, Any]:
    """The same person with every gap in how they look filled in."""

    p = {k: v for k, v in person.items() if v is not None}
    if p.get("thing") or p.get("svg") or p.get("species"):
        return p
    told = " ".join(str(p.pop("look", "") or "").lower().split())
    said = re.findall(r"[a-z][a-z-]*", f"{told} {also}".lower().replace("crew cut", "crewcut"))
    words = [*said, *staging.key(p.get("id")).split("-")]
    known = set(words)

    def near(at: int, table: dict[str, str]) -> str | None:
        """The colour said just before word `at` ("a long grey bun")."""
        return next((table[w] for w in reversed(said[max(0, at - 2) : at]) if w in table), None)

    def put(field: str, value: Any) -> None:
        if value and not p.get(field):
            p[field] = value

    for w in words:
        if w in _OLD:
            put("age", "old")
        elif w in _YOUNG:
            put("age", "kid")
        put("beard", _BEARDS.get(w))
        put("accessory", _ON.get(w))
        put("build", _BUILDS.get(w))
    for at, w in enumerate(said):
        if w in _BEARDS:
            put("hair_color", near(at, _HAIR_COLOURS))
        if w in _HAIR or w in ("hair", "haired") or w.endswith("-haired"):
            put("hair_color", near(at, _HAIR_COLOURS) or _HAIR_COLOURS.get(w.split("-")[0]))
            put("hair", _HAIR.get(w) or next((h for h in said[max(0, at - 2) : at] if h in ("long", "short")), None))  # fmt: skip
        elif w in _HAIR_COLOURS and w in ("blonde", "blond", "ginger"):
            put("hair_color", _HAIR_COLOURS[w])
        if w in _WORN:
            # A superhero's suit isn't a suit and tie, nor is a diver's or a knight's.
            put(
                "outfit",
                next((_JOBS[j][0] for j in words if j in _DRESSED), None) if w == "suit" else None,
            )
            put("outfit", _WORN[w])
            put("top_color", near(at, COLOURS))
        if w in ("cape", "cloak", "tie", "scarf"):
            put("accent", near(at, COLOURS))
    for w in words:
        if w in _JOBS:
            put("outfit", _JOBS[w][0])
            put("accessory", _JOBS[w][1])
    for field in ("top_color", "bottom_color", "shoe_color", "hair_color"):
        table = _HAIR_COLOURS | COLOURS if field == "hair_color" else COLOURS
        if str(p.get(field)).lower() in table:
            p[field] = table[str(p[field]).lower()]

    # Nobody said: made up from the name, the same all through a reel and new in the next.
    luck = hashlib.sha1(f"{staging.key(p.get('id'))}{reel_id}".encode()).digest()
    old = p.get("age") == "old"
    if not p.get("hair"):
        styles = _HERS if known & _SHE else [*_HIS, "bald"] if old and known & _HE else _HIS if known & _HE else [*_HERS, *_HIS]  # fmt: skip
        if old and known & _SHE:
            styles = ["bun", "bob", "curly", "pixie"]
        p["hair"] = styles[luck[0] % len(styles)]
    fair = {"#d9b25a", "#c9622c", "#e6c25f"} & {p.get("hair_color")}
    put("skin", _SKIN[luck[2] % (3 if fair else len(_SKIN))])
    # Dark skin mostly comes with dark hair.
    shades = _GREY if old else _NATURAL[: 6 if p["skin"] in _SKIN[:3] else 3]
    put("hair_color", shades[luck[1] % len(shades)])
    put("outfit", "sweater" if old else _EVERYDAY[luck[3] % len(_EVERYDAY)])
    part = next((_SUITS_THE_PART[w] for w in words if w in _SUITS_THE_PART), None)
    put("top_color", part or _FORMAL.get(p["outfit"]) or _TOPS[luck[5] % len(_TOPS)])
    if p["outfit"] in ("suit", "tuxedo", "uniform", "scrubs"):
        put("bottom_color", p["top_color"])
    put("bottom_color", _TROUSERS[luck[6] % len(_TROUSERS)])
    if old and luck[4] % 3:
        put("accessory", "glasses")
    return p
