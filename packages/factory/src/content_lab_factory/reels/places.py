"""Places nobody drew beforehand: a courtroom, a harbour at dawn, the inside of a whale.

The renderer has some forty places with their own furniture. A script can happen anywhere, so any
other place is written in one line that says what it is made of:

    courtroom: indoors, panelled walls, wooden floor, podium @centre, scales on wall, 3 benches

and drawn from that (toon/Anywhere.tsx). The line comes from the art director; for a bare name it
comes from ``MADE_OF`` below, and for a name nobody knows, from what its words suggest.
"""

from __future__ import annotations

import re
from typing import Any

from content_lab_factory.reels import casting, staging

NAME = "somewhere"  # the renderer's own name for a place that is put together

WALLS = ["plain", "stripes", "panels", "dots", "boards", "brick", "tiles", "stone", "metal", "cave", "curtain", "canvas", "glass", "ice", "flesh"]  # fmt: skip
WINDOWS = ["none", "square", "arched", "stained", "round", "slit", "bars"]
GROUNDS = ["boards", "tiles", "carpet", "stone", "metal", "concrete", "grass", "sand", "snow", "dirt", "mud", "rock", "road", "water", "ice", "lava", "cloud", "leaves", "wheat", "deck", "moss", "flesh"]  # fmt: skip
BEYOND = ["hills", "dunes", "mountains", "volcano", "city", "trees", "pines", "palms", "jungle", "houses", "crowd", "cliffs", "icebergs", "sea", "clouds", "fence", "wall"]  # fmt: skip

_WALL_WORDS = {
    "panelled": "panels", "paneled": "panels", "wood-panelled": "panels", "panel": "panels", "striped": "stripes", "spotted": "dots", "dotted": "dots",
    "wooden": "boards", "wood": "boards", "plank": "boards", "timber": "boards", "log": "boards", "bricks": "brick", "tiled": "tiles", "tile": "tiles",
    "steel": "metal", "iron": "metal", "rusty": "metal", "rock": "cave", "rocky": "cave", "curtained": "curtain", "velvet": "curtain", "tent": "canvas",
    "striped-canvas": "canvas", "windowed": "glass", "icy": "ice", "marble": "stone", "concrete": "plain", "white": "plain", "bare": "plain",
}  # fmt: skip
_GROUND_WORDS = {
    "wooden": "boards", "wood": "boards", "floorboards": "boards", "planks": "deck", "decking": "deck", "tiled": "tiles", "tile": "tiles", "marble": "tiles",
    "checkered": "tiles", "carpeted": "carpet", "rug": "carpet", "steel": "metal", "iron": "metal", "cement": "concrete", "tarmac": "road", "asphalt": "road",
    "street": "road", "grassy": "grass", "lawn": "grass", "sandy": "sand", "snowy": "snow", "earth": "dirt", "soil": "dirt", "muddy": "mud", "swamp": "mud",
    "rocky": "rock", "rocks": "rock", "stones": "stone", "cobbles": "stone", "cobbled": "stone", "paving": "stone", "sea": "water", "river": "water", "lake": "water", "waves": "water",
    "icy": "ice", "frozen": "ice", "clouds": "cloud", "leafy": "leaves", "autumn-leaves": "leaves", "corn": "wheat", "crops": "wheat", "mossy": "moss",
}  # fmt: skip
_BEYOND_WORDS = {
    "hill": "hills", "dune": "dunes", "desert": "dunes", "mountain": "mountains", "peaks": "mountains", "skyline": "city", "buildings": "city", "skyscrapers": "city", "town": "houses",
    "tree": "trees", "woods": "trees", "forest": "pines", "pine-trees": "pines", "palm-trees": "palms", "rainforest": "jungle", "village": "houses", "cottages": "houses",
    "audience": "crowd", "stands": "crowd", "spectators": "crowd", "fans": "crowd", "cliff": "cliffs", "canyon": "cliffs", "mesas": "cliffs", "iceberg": "icebergs", "glaciers": "icebergs",
    "ocean": "sea", "water": "sea", "lake": "sea", "waves": "sea", "cloud": "clouds",
}  # fmt: skip

#: What the places people name are made of, in the words the art director would use.
MADE_OF: dict[str, str] = {
    # indoors
    "courtroom": "indoors, panelled walls, arched windows, wooden floor, podium @centre, justice scales on wall, 3 benches, flag @far-right, gavel",
    "church": "indoors, stone walls, stained windows, stone floor, altar @centre, organ @right, 4 benches, pillar @far-left",
    "museum": "indoors, plain walls, wooden floor, picture on wall @left, statue @right, velvet rope @centre, vase @far-left",
    "castle hall": "indoors, stone walls, slit windows, stone floor, throne @centre, suit of armour @right, flag @left, chandelier",
    "dungeon": "indoors, stone walls, barred windows, stone floor, chain on wall, cage @right, skeleton @left, torch on wall",
    "prison": "indoors, stone #8f97a3 walls, barred windows, concrete floor, bed @left, toilet @right",
    "police station": "indoors, plain #c9d3dc walls, tiled floor, desk @left, monitor, handcuffs, whiteboard on wall @right",
    "bank": "indoors, stone walls, tiled floor, counter @centre, safe @right, pillar @left, cash machine @far-left",
    "vault": "indoors, metal walls, metal floor, safe @centre, gold bar *4, cash",
    "factory": "indoors, metal walls, concrete floor, conveyor belt @centre, robot arm @right, pipes on wall @left, gears on wall @right",
    "laboratory": "indoors, tiled #e3eef2 walls, tiled floor, table @right, microscope, bunsen burner, flask, whiteboard on wall @left",
    "warehouse": "indoors, metal walls, concrete floor, box @left, crate @right, box @far-right, ladder @far-left",
    "attic": "indoors, wooden walls, round windows, wooden floor, treasure chest @right, box @left, rocking horse @far-right, spider web on wall",
    "cellar": "indoors, stone walls, stone floor, barrel *3, wine bottle, shelf on wall",
    "bakery": "indoors, tiled #f7e3c8 walls, tiled floor, counter @right, bread, croissant, cake, shelf on wall @left",
    "hairdresser": "indoors, plain #f3c9d0 walls, tiled floor, mirror on wall @left, mirror on wall @right, chair @left, chair @right, hairdryer",
    "butcher": "indoors, tiled #f4f1ea walls, tiled floor, counter @centre, sausage, steak, knife on wall",
    "pharmacy": "indoors, plain #e4f3ea walls, tiled floor, counter @right, pill bottle, green cross on wall @left, shelf on wall @right",
    "post office": "indoors, plain #f1d9b5 walls, tiled floor, counter @centre, postage stamp, scales, letterbox @far-right",
    "waiting room": "indoors, plain walls, carpet, chair *4, clock on wall, plant @far-right",
    "dentist": "indoors, tiled #dff0f2 walls, tiled floor, armchair @centre, tooth on wall, desk lamp @right",
    "cinema": "indoors, velvet #7a2636 walls, carpet #4a2a3a, chair *5, popcorn, projector @far-right",
    "recording studio": "indoors, panelled #5a4a6a walls, carpet, microphone stand @centre, guitar @left, speaker @right, headphones",
    "art studio": "indoors, brick walls, big windows, wooden floor, easel @right, palette, paintbrush, picture on wall @left",
    "gallery": "indoors, white #f6f4f0 walls, wooden floor, picture on wall @left, picture on wall @centre, picture on wall @right, bench @centre",
    "ballroom": "indoors, panelled #ead9b8 walls, arched windows, tiled floor, chandelier *2, piano @right, pillar @far-left",
    "casino": "indoors, velvet #6b1f3a walls, carpet #3a2352, slot machine @left, slot machine @far-left, roulette wheel @right, chandelier",
    "arcade": "indoors, dotted #2f2a5c walls, carpet #1f2348, arcade machine @left, arcade machine @right, arcade machine @far-right",
    "bowling alley": "indoors, plain #39457a walls, wooden floor, bowling pin *5, bowling ball @far-left",
    "swimming pool": "indoors, tiled #cdeaf2 walls, big windows, water, diving board @right, life ring on wall, rubber duck @left",
    "sauna": "indoors, wooden walls, wooden floor, bench @centre, bucket @right, thermometer on wall",
    "locker room": "indoors, tiled walls, tiled floor, locker *5, bench @centre",
    "stadium": "outdoors, grass, crowd beyond, goal @centre, floodlight @far-right",
    "boxing ring": "indoors, crowd, plain #2a2f4c walls, concrete floor, boxing ring @centre, bell on wall",
    "circus": "indoors, canvas walls, sand floor, crowd, trapeze in air @centre, ball @left, drum @right",
    "theatre dressing room": "indoors, plain #f0c9b8 walls, wooden floor, mirror on wall, coat rack @right, table @left, lipstick",
    "opera house": "indoors, curtained walls, wooden floor, crowd beyond, chandelier, microphone stand @centre, spotlight @right",
    "town hall": "indoors, panelled walls, arched windows, wooden floor, podium @centre, flag @right, 4 chairs, clock on wall",
    "tree house": "indoors, wooden walls, square windows, wooden floor, trees beyond, rug, lantern, telescope @right, box @left, picture on wall",
    "ice rink": "indoors, plain #cfe3f2 walls, ice floor, crowd beyond, traffic cone @left, scoreboard on wall @right",
    "tattoo parlour": "indoors, brick walls, tiled floor, armchair @centre, desk lamp @right, picture on wall @left, picture on wall @right",
    "tube station": "indoors, tiled #f2efe6 walls, concrete floor, train far, bench @right, sign on wall @left, clock on wall",
    "council estate": "outdoors, concrete, city beyond, fence, bench @left, lamp post @right, bin @far-right",
    "power station": "outdoors, concrete, clouds beyond, factory @right, barrel @left, traffic cone",
    "inside a fridge": "indoors, plain #dcebf2 walls, tiled floor, milk @left, cheese, tomato, egg, jar @right, lettuce",
    "inside a phone": "indoors, metal #1f2a4a walls, metal floor, server rack @left, server rack @right, control panel @centre, battery @far-right",
    "lighthouse room": "indoors, glass walls, sea beyond, metal floor, lantern @centre, telescope @right",
    "ship cabin": "indoors, wooden walls, round windows, sea beyond, wooden floor, bed @right, map on wall, lantern",
    "submarine": "indoors, metal #7f9a8f walls, round windows, sea beyond, metal floor, control panel @right, pipes on wall @left, lever @far-left",
    "spaceship": "indoors, metal #c3cede walls, round windows, metal floor, control panel @centre, red button, lever @far-right",
    "control room": "indoors, metal walls, tiled floor, control panel @left, control panel @right, monitor on wall @centre, red button",
    "server room": "indoors, metal #2f3d5a walls, metal floor, server rack *5",
    "lift": "indoors, metal #c9ced6 walls, tiled floor, mirror on wall, light switch on wall",
    "cave": "indoors, cave walls, rock floor, rocks @right, crystal @far-left, campfire @left",
    "mine": "indoors, cave #5f5048 walls, dirt floor, lantern, crate @right, shovel @left, crystal @far-right",
    "ice cave": "indoors, ice walls, ice floor, icicles, crystal #a9e0f5 @right, snowman @left",
    "igloo": "indoors, ice walls, snow floor, rug, campfire @right",
    "whale": "indoors, flesh walls, flesh floor, lantern @left, boat @right",
    "stomach": "indoors, flesh walls, mud floor, burger @right, bone @left",
    "dragon's lair": "indoors, cave #6a4650 walls, rock floor, gold bar *4, treasure chest @right, coins",
    "witch's house": "indoors, wooden #5a4a5c walls, wooden floor, cauldron @centre, broom @right, potion on wall, spider web on wall",
    "wizard's tower": "indoors, stone walls, arched windows, wooden floor, bookshelf @left, crystal ball, potion, globe @right",
    "tent": "indoors, canvas #d98a4a walls, grass, sleeping bag @right, lantern",
    "train carriage": "indoors, panelled #d9c3a0 walls, big windows, carpet, armchair @left, armchair @right, suitcase",
    "train station": "outdoors, concrete, city beyond, train far, departure board on wall, bench @right, suitcase @left",
    "greenhouse": "indoors, glass walls, trees beyond, dirt floor, plant @left, tomato plant @right, cactus @far-right, watering can",
    "stable": "indoors, wooden walls, wheat floor, hay bale @right, bucket @left, lantern",
    "barn": "indoors, wooden #a8483a walls, wheat floor, hay bale @left, hay bale @right, ladder @far-right",
    "gym hall": "indoors, brick walls, wooden floor, basketball hoop on wall, bench @right, ball",
    "nursery": "indoors, dotted #cfe3f5 walls, carpet, cot @right, teddy @left, toy blocks, balloons",
    "playroom": "indoors, dotted #ffe0a8 walls, carpet, toy blocks @left, teddy @right, rocking horse @far-right",
    "laundry": "indoors, tiled #d7e7f0 walls, tiled floor, washing machine *4, laundry basket @far-left",
    "conference": "indoors, plain #33406b walls, carpet, crowd, podium @right, projector, whiteboard on wall",
    "tv studio": "indoors, plain #2f3f7a walls, tiled floor, sofa @centre, spotlight @far-left, video camera @far-right",
    "newsroom": "indoors, plain #24386b walls, tiled floor, desk @centre, monitor on wall @left, globe",
    "maze": "outdoors, grass, wall beyond, bush *6",
    "heaven": "outdoors, cloud, clouds beyond, gate @centre",
    "hell": "outdoors, lava, #a83a2a sky, volcano beyond, flame @left, flame @right",
    # outdoors
    "sea": "outdoors, water, sea beyond, clouds",
    "harbour": "outdoors, deck, sea beyond, houses, boat @right, barrel @left, rope, anchor @far-left",
    "pier": "outdoors, deck, sea beyond, railing, bench @right, street light @left, fishing rod",
    "ship deck": "outdoors, deck, sea beyond, clouds, mast @right, railing, ship's wheel @left, barrel @far-left",
    "raft": "outdoors, water, sea beyond, clouds, barrel @right",
    "lighthouse": "outdoors, grass, sea beyond, lighthouse @right, rocks @left",
    "cliff": "outdoors, rock, sea beyond, clouds, grass",
    "river": "outdoors, grass, trees beyond, hills, water, bridge @right, canoe",
    "lake": "outdoors, grass, sea beyond, pines, mountains, canoe @right",
    "bridge": "outdoors, stone, sea beyond, city, street light @left, street light @right",
    "swamp": "outdoors, mud, trees beyond, mushroom @right, log @left",
    "desert": "outdoors, sand, dunes beyond, desert cactus @right, desert cactus @far-left, skull",
    "oasis": "outdoors, sand, dunes beyond, palm @right, palm @far-left, puddle @centre",
    "canyon": "outdoors, dirt #c9784a, cliffs beyond, desert cactus @right, rocks @left",
    "pyramid": "outdoors, sand, dunes beyond, pyramid far @right, sphinx far @left",
    "volcano": "outdoors, rock #5a4a4c, volcano beyond, flame @far-right, rocks @left",
    "arctic": "outdoors, snow, icebergs beyond, sea, flag @right",
    "iceberg": "outdoors, ice, icebergs beyond, sea",
    "castle": "outdoors, grass, castle far @centre, hills beyond, flag @left",
    "ruins": "outdoors, dirt, hills beyond, rocks @left, rocks @right, brick wall @centre",
    "battlefield": "outdoors, mud, hills beyond, flag @right, shield @left, sword",
    "graveyard": "outdoors, moss, trees beyond, gravestone *5, fence",
    "building site": "outdoors, dirt, city beyond, crane far @right, brick wall @left, ladder @far-left, traffic cone, wheelbarrow @right",
    "car park": "outdoors, road, city beyond, car @right, traffic cone @left",
    "petrol station": "outdoors, road, city beyond, petrol pump @right, petrol pump @far-right, sign @left",
    "motorway": "outdoors, road, hills beyond, car @right, lorry @left, sign",
    "racetrack": "outdoors, road, crowd beyond, flag @right, tyre @left",
    "runway": "outdoors, road, hills beyond, plane far @right, traffic cone",
    "bus stop": "outdoors, concrete, houses beyond, bus stop @right, bin @left, bench",
    "village": "outdoors, grass, houses beyond, hills, church far @right, well @left, fence",
    "vineyard": "outdoors, dirt, hills beyond, grapes *5, barrel @right",
    "orchard": "outdoors, grass, trees beyond, apple tree @right, apple tree @far-left, crate, ladder",
    "allotment": "outdoors, dirt, fence beyond, shed @right, tomato plant *3, watering can",
    "zoo": "outdoors, concrete, trees beyond, fence, sign @left, tree @right",
    "fairground": "outdoors, grass, ferris wheel far @right, carousel @left, balloons @far-right, clouds",
    "festival": "outdoors, grass, crowd beyond, tent @right, tent @left, speaker @far-right, flag",
    "football pitch": "outdoors, grass, crowd beyond, goal @centre, floodlight @far-left",
    "tennis court": "outdoors, concrete #4f8f6a, trees beyond, net @centre, tennis ball",
    "golf course": "outdoors, grass, trees beyond, hills, golf @right, flag",
    "skate park": "outdoors, concrete, city beyond, skateboard @right, stairs @left, bin",
    "ski slope": "outdoors, snow, pines beyond, mountains, flag @right, skis @left",
    "flower market": "outdoors, cobbles ground, houses beyond, flower stall @right, daffodils @left, roses @far-left",
    "garden centre": "indoors, glass walls, trees beyond, concrete floor, flower stall @right, monstera @left, bamboo @far-left, watering can",
    "christmas market": "outdoors, snow, houses beyond, market stall @right, christmas tree @left, gift",
    "cloud": "outdoors, cloud, clouds beyond",
    "sky": "outdoors, cloud, clouds beyond",
    "mars": "outdoors, dirt #c8623a, #e8a27a sky, cliffs beyond, rocks @right, satellite @left",
    "jungle": "outdoors, moss, jungle beyond, palm @right, palm @far-left, mushroom",
    "deserted island": "outdoors, sand, sea beyond, palm @right, treasure chest @left",
    "farmyard": "outdoors, dirt, hills beyond, barn far @right, tractor @left, hay bale @right",
    "bar": "indoors, panelled #6b4a3a walls, wooden floor, counter @right, wine bottle, wine glass, bar stool @left, dartboard on wall @left",
    "pub": "indoors, panelled #7a5a3e walls, wooden floor, fireplace @right, table @left, dartboard on wall @left, bar stool @far-left",
    "games room": "indoors, panelled #4a6b5a walls, wooden floor, pool table @centre, dartboard on wall @left, jukebox @far-right",
    "town square": "outdoors, stone, houses beyond, fountain @right, street light @left, bench",
    "park with a fountain": "outdoors, grass, trees beyond, fountain @right, bench @left",
    "theme park": "outdoors, concrete, roller coaster far, ferris wheel far @left, balloons @right, clouds",
    "waterfall": "outdoors, rock, jungle beyond, waterfall far @right, rocks @left",
    "shopping centre": "indoors, plain #ece6dc walls, tiled floor, escalator @right, mannequin @left, plant @far-left",
    "baggage reclaim": "indoors, plain #dfe4ea walls, tiled floor, baggage carousel @centre, departure board on wall",
    "airport security": "indoors, plain #dfe4ea walls, tiled floor, x-ray machine @right, velvet rope @left",
    "pottery studio": "indoors, brick walls, big windows, wooden floor, potter's wheel @right, vase @left, shelf on wall",
    "forge": "indoors, stone walls, stone floor, furnace @right, anvil @left, hammer",
    "haunted house": "indoors, striped #5a4a6a walls, arched windows, wooden floor, grandfather clock @right, coffin @left, spider web on wall, chandelier",
    "old house": "indoors, striped #c9b48f walls, wooden floor, fireplace @right, armchair @left, picture on wall @left, grandfather clock @far-left",
    "ski lodge": "indoors, wooden walls, big windows, wooden floor, fireplace @right, armchair @left, skis @far-left, rug",
    "alien planet": "outdoors, moss #7a5ab0, #f0a0c8 sky, cliffs beyond, crystal @right, alien @far-left, mushroom",
    "canteen": "indoors, tiled #dfe9dd walls, tiled floor, counter @right, table @left, chair @far-left, menu on wall",
    "hotel lobby": "indoors, panelled #d9c3a0 walls, tiled floor, counter @right, bell, plant @far-left, armchair @left, suitcase, chandelier",
    "hotel": "indoors, striped #d9c3a0 walls, big windows, carpet, bed @right, nightstand @left, lamp, suitcase @far-left",
    "launch pad": "outdoors, concrete, hills beyond, rocket far @right, traffic cone @left",
    "racecourse": "outdoors, grass, crowd beyond, fence, flag @right",
    "chess board": "outdoors, tiles, clouds beyond, chess @right",
    "giant desk": "indoors, plain walls, big windows, wooden floor, pencil x3 @right, mug x3 @left, paperclip x3",
}  # fmt: skip
_SAME = {
    "concert hall": "opera house", "auditorium": "opera house", "subway": "tube station", "metro station": "tube station", "underground": "tube station", "underground station": "tube station", "housing estate": "council estate", "tattoo studio": "tattoo parlour", "tattoo parlor": "tattoo parlour", "treehouse": "tree house", "skating rink": "ice rink", "village hall": "town hall", "community centre": "town hall",
    "fridge": "inside a fridge", "inside the fridge": "inside a fridge", "in the fridge": "inside a fridge", "inside the phone": "inside a phone", "inside a computer": "inside a phone", "inside the computer": "inside a phone",
    "court": "courtroom", "chapel": "church", "cathedral": "church", "wedding": "church", "temple": "church", "throne room": "castle hall", "palace": "castle hall",
    "jail": "prison", "cell": "prison", "prison cell": "prison", "lab": "laboratory", "science lab": "laboratory", "loft": "attic", "basement": "cellar", "wine cellar": "cellar",
    "patisserie": "bakery", "salon": "hairdresser", "hair salon": "hairdresser", "barber": "hairdresser", "barbershop": "hairdresser", "chemist": "pharmacy", "movie theatre": "cinema", 
    "art gallery": "gallery", "pool": "swimming pool", "changing room": "locker room", "big top": "circus", "cabin": "ship cabin", "cockpit": "control room", "rocket": "spaceship", "spacecraft": "spaceship",
    "space station": "spaceship", "data centre": "server room", "elevator": "lift", "cavern": "cave", "coal mine": "mine", "inside a whale": "whale", "belly": "stomach", "lair": "dragon's lair",
    "train": "train carriage", "station": "train station", "platform": "train station", "polytunnel": "greenhouse", "plant shop": "garden centre", "garden center": "garden centre", "plant nursery": "garden centre", "plant market": "flower market", "flower stall": "flower market", "stables": "stable", "launderette": "laundry", "laundromat": "laundry",
    "news studio": "newsroom", "ocean": "sea", "open sea": "sea", "at sea": "sea", "harbor": "harbour", "port": "harbour", "dock": "harbour", "docks": "harbour", "marina": "harbour", "jetty": "pier",
    "boat": "ship deck", "ship": "ship deck", "pirate ship": "ship deck", "yacht": "ship deck", "clifftop": "cliff", "cliff top": "cliff", "cliff edge": "cliff", "riverbank": "river", "stream": "river",
    "pond": "lake", "marsh": "swamp", "bog": "swamp", "sahara": "desert", "wild west": "canyon", "egypt": "pyramid", "pyramids": "pyramid", "north pole": "arctic", "south pole": "arctic", "antarctica": "arctic",
    "cemetery": "graveyard", "construction site": "building site", "parking lot": "car park", "gas station": "petrol station", "highway": "motorway", "race track": "racetrack", "airfield": "runway",
    "funfair": "fairground", "amusement park": "theme park", "roller coaster": "theme park", "piazza": "town square", "plaza": "town square", "square": "town square", "mall": "shopping centre", "shopping mall": "shopping centre", "blacksmith": "forge", "smithy": "forge", "haunted mansion": "haunted house", "mansion": "old house", "manor": "old house", "tavern": "pub", "inn": "pub", "chalet": "ski lodge", "log cabin": "ski lodge", "mid air": "sky", "midair": "sky", "another planet": "alien planet", "falls": "waterfall", "customs": "airport security", "snooker hall": "games room", "pool hall": "games room", "wine bar": "bar", "ranch": "farmyard", "cinema screen": "cinema", "cafeteria": "canteen", "dinner hall": "canteen", "lobby": "hotel lobby", "reception": "hotel lobby", "hotel room": "hotel", "motel room": "hotel", "launchpad": "launch pad", "rocket launch": "launch pad", "carnival": "fairground", "concert": "festival", "football field": "football pitch", "football stadium": "stadium", "arena": "stadium", "golf": "golf course", "rainforest": "jungle",
    "desert island": "deserted island", "red planet": "mars", "sewer": "dungeon", "tunnel": "mine", "ring": "boxing ring",
}  # fmt: skip
#: Things whose name, given as the place, means standing in front of them.
_OUTSIDE = {"castle", "church", "lighthouse", "windmill", "tree", "pine", "palm", "traffic-light", "bus-stop", "house", "building", "market-stall", "shed", "tent", "bridge", "barn", "rocket", "mast", "oil-rig", "ferris-wheel", "carousel", "roller-coaster", "floodlight", "pyramid", "sphinx", "totem-pole", "phone-box", "waterfall", "geyser", "crane", "igloo", "fountain", "well", "volcano", "mountain", "hot-air-balloon", "airship"}  # fmt: skip
_ROOMY = re.compile(r"\b(?:room|hall|shop|store|salon|studio|station|house|office|centre|center|bar|parlou?r|den|chamber|lounge|bunker|inside|indoors?|clinic|school|academy|booth|corridor|suite|club|nightclub|disco|flat|apartment|cabin|cottage|hut|attic|basement|cellar|garage|vault|tent|theatre|cinema|museum|gallery|church|chapel|cell|kitchen|bathroom|bedroom|toilet|loo|lift|elevator)\b")  # fmt: skip


def _flat(name: Any) -> str:
    return re.sub(r"[\s_-]+", " ", str(name or "").strip().lower()).removeprefix("a ").removeprefix("an ").removeprefix("the ").strip()  # fmt: skip


#: Where the place itself ends and what is said about it begins: "a pier | at dawn".
_ABOUT = re.compile(r"\s*(?:[,;(.]|\b(?:at|in|on|of|with|by|near|during|under|beside|behind|above|after|before|where|that|while|as|full|covered|outside|overlooking|from)\b)")  # fmt: skip


def _named(text: str, names: Any) -> str | None:
    """The name nearest the end: "a castle kitchen" is a kitchen."""

    found = [(m.end(), len(n), n) for n in names for m in re.finditer(rf"\b{re.escape(n)}\b", text)]
    return max(found)[2] if found else None


def where(raw: Any) -> tuple[str | None, dict[str, Any] | None]:
    """Which place a scene's ``place`` is: one with its own drawing, or one to put together."""

    name, _, told = str(raw or "").partition(":")
    if not name.strip():
        return None, None
    flat = _flat(name)
    if told.strip() and (put := made(raw)) and {"wall", "ground", "beyond", "set"} & set(put):
        own = staging.place_name(flat)
        if own and own != NAME and not {"wall", "ground", "beyond"} & set(put):
            # "beach: sunset, deckchair @left" is our own beach with a deckchair on it.
            return own, {"undrawn": put["set"] + put.get("undrawn", [])}
        return None, put
    if own := staging.place_name(flat):
        return own, None
    if recipe(flat, exactly=True):
        return None, made(flat)
    drawn = [p.replace("-", " ") for p in (*staging.PLACES, *staging.PLACE_ALSO) if p != NAME]
    for text in (_ABOUT.split(flat)[0], flat):
        if known := _named(text, {*drawn, *MADE_OF, *_SAME}):
            own = staging.place_name(known)
            return (own, None) if own else (None, {**(made(known) or {}), "name": flat[:60]})
    put = made(flat) or {}
    # A name that says nothing about what is there gets a plain backdrop, not a guess.
    return None, put if put.get("set") else None


def of_setting(setting: Any) -> str | None:
    """The place a script's setting is, when it opens with one we would have to put together
    ("a courtroom, late afternoon"). A place only mentioned in passing doesn't count."""

    text = _flat(_ABOUT.split(str(setting or "").strip().lower())[0])
    known = _named(text, {*MADE_OF, *_SAME})
    return known if known and len(known) > 3 and text.endswith(known) else None


def recipe(name: Any, *, exactly: bool = False) -> str | None:
    """What a place people name is made of, when it is one we know."""

    flat = _flat(name)
    if found := MADE_OF.get(flat) or MADE_OF.get(_SAME.get(flat, "")):
        return found
    if exactly:
        return None
    # "an old village church at night": the longest name we know in there.
    known = sorted((k for k in (*MADE_OF, *_SAME) if re.search(rf"\b{re.escape(k)}\b", flat)), key=len)  # fmt: skip
    return recipe(known[-1]) if known and known[-1] != flat else None


def _word(text: str, names: list[str], also: dict[str, str]) -> str | None:
    for w in re.findall(r"[a-z]+(?:-[a-z]+)*", text):
        if w in names:
            return w
        if w in also:
            return also[w]
    return None


_OPEN_AIR = re.compile(r"\b(?:sky|tarmac|roadside|country road|verges?|hedges?|hedgerow|fields|meadow|hills|horizon|open road)\b")
_LIES = {"verge": "grass", "verges": "grass", "field": "grass", "fields": "grass", "track": "dirt", "path": "dirt", "dust": "dirt", "gravel": "dirt", "lane": "road", "lanes": "road", "motorway": "road", "highway": "road"}  # fmt: skip


def _underfoot(low: str) -> tuple[str, str] | None:
    """The ground a phrase describes, and what it says lies around it."""

    what, _, rest = re.sub(r"\b(?:between|through|across|with|under|along|lined|winding|and)\b", "|", low, count=1).partition("|")  # fmt: skip
    last = (re.findall(r"[a-z]+", what) or [""])[-1]
    ground = last if last in GROUNDS else _GROUND_WORDS.get(last) or _LIES.get(last)
    return (ground, rest.strip()) if ground else None


def made(line: Any) -> dict[str, Any] | None:
    """ "courtroom: indoors, panelled walls, podium @centre" as the renderer takes it.

    ``undrawn`` holds what it names that nobody has drawn yet; the scene has them as things of
    its own, so that they get a drawing (propmaker.py)."""

    from content_lab_factory.reels import shorthand

    text = str(line or "").strip()
    name, colon, told = text.partition(":")
    if not name.strip():
        return None
    # What the director leaves out of a cave is what caves have.
    usual = made(name) if colon and told.strip() and recipe(name) else None
    if not colon:
        told = recipe(name) or ""
    out: dict[str, Any] = {"name": _flat(name)[:60]}
    beyond: list[str] = []
    things: list[dict[str, Any]] = []
    others: list[dict[str, Any]] = []
    inside: bool | None = None
    if not re.search(r"\b(?:indoors?|inside|interior|floor|ceiling|windows?)\b", told.lower()) and _OPEN_AIR.search(f"{name} {told}".lower()):  # fmt: skip
        inside = False  # nobody wrote "outdoors", but there is a road through a field
    for part in (p.strip() for p in re.split(r"[,;]", told)):
        low = part.lower()
        if not low or _MOOD.fullmatch(low) or _HAZE.search(low) or _NONE.match(low):
            continue
        tint = m[0] if (m := re.search(r"#[0-9a-f]{6}\b", low)) else _tint(low)
        if re.fullmatch(r"(?:indoors?|inside|interior)", low):
            inside = True
        elif re.fullmatch(r"(?:outdoors?|outside|exterior|open air)", low):
            inside = False
        elif inside is False and re.search(r"\b(?:low|garden|dry|field|crumbling)\b.*\bwalls?\b", low):
            continue  # one to lean on at the roadside, not one with a room behind it
        elif re.search(r"\bwalls?\b", low) and not re.search(r"\b(?:on|brick) (?:the )?wall\b|\bbeyond\b", low):  # fmt: skip
            out["wall"] = _word(low, WALLS, _WALL_WORDS) or "plain"
            out |= {"wall_color": tint} if tint else {}
        elif m := re.fullmatch(r"(?:(.+?)\s+)?(?:glow|glowing|light|lighting|lit)", low):
            out |= {"lamp": tint or _GLOWS.get((m[1] or "").split(" ")[-1])} if tint or m[1] else {}  # fmt: skip
        elif re.search(r"\b(?:windows?|portholes?)\b", low) and "@" not in low:
            out["windows"] = _window(low)
        elif m := re.search(r"\b(?:floor|ground|deck|underfoot)\b", low):
            out["ground"] = _word(low, GROUNDS, _GROUND_WORDS) or ("deck" if m[0] == "deck" else "boards")  # fmt: skip
            out |= {"ground_color": tint} if tint else {}
        elif re.search(r"\bsky\b", low):
            out |= {"sky": tint} if tint else {}
        elif m := re.search(r"^(.*?)\s*\b(?:beyond|behind|in the distance|on the horizon|far away|in the background)\b", low):  # fmt: skip
            beyond.append(_word(m[1], BEYOND, _BEYOND_WORDS) or staging.thing_name(m[1]) or "")
        elif (bare := re.sub(r"\s*#[0-9a-f]{6}\b", "", low)) in GROUNDS and "ground" not in out:
            out["ground"] = bare
            out |= {"ground_color": tint} if tint else {}
        elif low in BEYOND:
            beyond.append(low)
        elif inside is False and "@" not in low and (lies := _underfoot(low)):
            # "grey tarmac between grassy fields" is what is underfoot. As a thing of its own it
            # was drawn as a slab standing at the side of the road.
            under, rest = lies
            if "ground" not in out or under == "road":
                out["ground"] = under
            if rest and (far := _word(rest, BEYOND, _BEYOND_WORDS)):
                beyond.append(far)
        elif low in ("bats", "a bat", "flying bats") and "cave" in _flat(name):
            continue  # not the sort you hit a ball with
        elif item := _item(shorthand.there(part)):
            (things if staging.thing_name(item["thing"]) else others).append(item)
    if inside is None:
        inside = "wall" in out or bool(_ROOMY.search(_flat(name))) or bool(usual and usual["indoor"] and "ground" not in out and not beyond)  # fmt: skip
    out["indoor"] = inside
    if not inside and "ground" not in out and re.search(r"\b(?:road|roadside|motorway|highway|lane|street)\b", _flat(name)):  # fmt: skip
        out["ground"] = "road"
    if usual and usual["indoor"] == inside:
        if "wall" not in out:
            out |= {k: usual[k] for k in ("wall", "wall_color") if k in usual}
        if "ground" not in out:
            out |= {k: usual[k] for k in ("ground", "ground_color") if k in usual}
        out |= {k: usual[k] for k in ("windows", "sky") if k in usual and k not in out}
        beyond = beyond or list(usual.get("beyond") or [])
    if not told and not things and (own := staging.thing_name(name)):
        # Nobody said, but the place is itself something we can draw: a windmill, a wardrobe.
        big = own in _OUTSIDE
        out["indoor"] = inside or not big
        things.append({"thing": own, "at": "right", **({"on": "far"} if big else {})})
    if beyond := [b for b in dict.fromkeys(beyond) if b][:3]:
        out["beyond"] = beyond
    if things:
        out["set"] = things[:9]
    if others:
        out["undrawn"] = others[:3]
    return out


#: How a place feels, which is nothing that stands in it.
#: In the air, not a thing in the room: "dust hanging in the air" was a grey rock up by the ceiling.
_HAZE = re.compile(r"\b(?:dust|motes|haze|mist|fog|smoke|steam|sunlight|light|embers)\b.*\b(?:air|float\w*|drift\w*|hang\w*|settl\w*|swirl\w*)\b|\b(?:float|drift|hang|settl|swirl)\w* (?:dust|motes|haze|mist|fog|smoke)\b")
#: "no furniture" was sent to the painter, who drew a piece of empty room.
_NONE = re.compile(r"(?:no|without|nothing|nobody|not)\b")
_MOOD = re.compile(
    r"(?:(?:very|a bit|slightly|quite|and|dimly|softly|brightly)\s+)*(?:dark|dim|gloomy|bright|cosy|cozy|warm|cold|chilly|empty|quiet|busy|crowded|messy|"
    r"tidy|clean|dirty|dusty|damp|spooky|creepy|eerie|moody|romantic|festive|modern|old|ancient|tiny|small|huge|big|grand|posh|shabby|rundown|"
    r"abandoned|foggy|misty|smoky|lit|night|day|dawn|dusk|sunny|sunset|evening|morning|rainy|stormy|snowing|raining|minimal|minimalist|rustic)+"
)
_GLOWS = {
    "lava": "#ff6a2b", "fire": "#ff8a3c", "torch": "#ffab4f", "candle": "#ffc36b", "neon": "#ff4fd8", "moon": "#a9c4ff",
    "toxic": "#9dff5a", "magic": "#b07bff", "crystal": "#8de8ff", "screen": "#8fb8ff", "blue": "#7fb0ff", "warm": "#ffc36b",
    "lamp": "#ffd38a", "sun": "#ffdc8a", "golden": "#ffcf6b", "monitor": "#8fb8ff", "disco": "#e36bff",
}  # fmt: skip


def _window(low: str) -> str:
    for word, kind in (("stained", "stained"), ("arch", "arched"), ("round", "round"), ("porthole", "round"), ("slit", "slit"), ("narrow", "slit"), ("bar", "bars"), ("no ", "none")):  # fmt: skip
        if word in low:
            return kind
    return "square"


def _tint(low: str) -> str | None:
    """A plain colour word: "pink walls"."""

    for w in re.findall(r"[a-z]+", low):
        if w in casting.COLOURS:
            return casting.COLOURS[w]
    return None


def _item(it: dict[str, Any] | None) -> dict[str, Any] | None:
    if not it:
        return None
    name = str(it.get("name") or "")
    far = re.search(r"\s+far$", name)
    if far:
        name = name[: far.start()]
    count = re.match(r"(\d+|two|three|four|five|six|rows? of|some|several)\s+(.+)$", name)
    many = it.get("many")
    if count:
        name = count[2]
        many = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6}.get(count[1]) or (int(count[1]) if count[1].isdigit() else 4)  # fmt: skip
    thing = staging.thing_name(name) or name
    if not thing:
        return None
    where = staging.key(it.get("where"))
    out: dict[str, Any] = {"thing": thing}
    if it.get("at") is not None:
        out["at"] = it["at"]
    if far or where in ("wall", "ceiling", "air", "floor"):
        out["on"] = "far" if far else where
    if many:
        out["many"] = max(1, min(7, int(many)))
    for key in ("size", "says", "colors"):
        if it.get(key):
            out[key] = it[key]
    return out


def police(raw: Any) -> dict[str, Any]:
    """Only what the renderer knows, however it was written."""

    raw = raw if isinstance(raw, dict) else {}
    out: dict[str, Any] = {
        "name": str(raw.get("name") or "")[:60],
        "indoor": bool(raw.get("indoor")),
    }
    for key, allowed in (("wall", WALLS), ("windows", WINDOWS), ("ground", GROUNDS)):
        if raw.get(key) in allowed:
            out[key] = raw[key]
    for key in ("wall_color", "ground_color", "sky", "lamp"):
        if re.fullmatch(r"#[0-9a-fA-F]{6}", str(raw.get(key) or "")):
            out[key] = raw[key]
    far = [b for b in raw.get("beyond") or [] if b in BEYOND or b in staging.THINGS]
    if far:
        out["beyond"] = far[:3]
    things = []
    for it in raw.get("set") or []:
        if not isinstance(it, dict) or it.get("thing") not in staging.THINGS:
            continue
        keep = {"thing": it["thing"]}
        at = it.get("at")
        if isinstance(at, int | float) and not isinstance(at, bool):
            keep["at"] = max(-100.0, min(1180.0, float(at)))
        elif at:
            keep["at"] = staging.key(at)
        if it.get("on") in ("wall", "ceiling", "air", "floor", "far"):
            keep["on"] = it["on"]
        if it.get("many"):
            keep["many"] = max(1, min(7, int(it["many"])))
        if it.get("size"):
            keep["size"] = max(0.3, min(4.0, float(it["size"])))
        if it.get("says"):
            keep["says"] = str(it["says"])[:40]
        if it.get("colors"):
            keep["colors"] = [c for c in it["colors"] if re.fullmatch(r"#[0-9a-fA-F]{6}", str(c))][
                :4
            ]
        things.append(keep)
    if things:
        out["set"] = things[:9]
    return out
