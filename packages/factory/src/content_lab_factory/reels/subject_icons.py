"""Match concrete visual cues, with a path-only drawing for subjects outside the kit."""

import re

ICONS = {
    "carrot": "vegetable veggie",
    "laptop": "computer coding programming software keyboard developer",
    "wallet": "budget budgeting savings spending finance payment payday",
    "dumbbell": "weights weightlifting gym workout exercise fitness lifting",
    "paw": "dog cat kitten puppy puppies pet vet pawprint",
    "suitcase": "travel luggage packing holiday vacation baggage",
    "house": "home property mortgage apartment housing cottage",
    "lipstick": "beauty cosmetics makeup lip",
    "gamepad": "gaming controller console videogame joystick gamer",
    "comic": "comics manga dialogue speech cartoon",
    "clapper": "cinema movie filmmaking director clapperboard",
    "bottle": "shampoo lotion serum moisturiser skincare hydration",
    "plant": "houseplant gardening seedling fern herb",
    "plane": "flight airport flying airplane aeroplane jet",
}


def fallback(subject, visuals, path):
    tokens = re.findall(r"[a-z]+", " ".join([subject, *(visuals or [])]).lower())
    for token in tokens:
        for name, aliases in ICONS.items():
            if token in aliases.split() or token.removesuffix("s") in aliases.split():
                return name
    # Only path coordinates, never model-authored XML, CSS or executable markup.
    if (
        isinstance(path, str)
        and re.fullmatch(r"[Mm][0-9 ,.MmLlHhVvQqCcSsTtAaZz+-]{5,900}", path.strip())
        and len(re.findall(r"-?\d+(?:\.\d+)?", path)) >= 4
        and re.search("[LlHhVvQqCcAa]", path)
    ):
        return "outline:" + path.strip()
    return None
