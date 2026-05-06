"""Категория предмета по short name (первый сегмент до «.», иначе эвристика по строке).

Источник префиксов — фактический набор из items.catalog.json; каждый префикс явно указан ниже."""

from __future__ import annotations

import re


# Slug как на RustClash group=itemlist + group=environment (см. wiki-categories.json).
CATEGORY_DEFINITIONS: list[tuple[str, str, str, int]] = [
    ("weapons", "Weapons", "Оружие", 10),
    ("construction", "Construction", "Постройки", 20),
    ("items", "Items", "Предметы", 30),
    ("resources", "Resources", "Ресурсы", 40),
    ("attire", "Attire", "Одежда", 50),
    ("tools", "Tools", "Инструменты", 60),
    ("medical", "Medical", "Медикаменты", 70),
    ("food", "Food", "Еда", 80),
    ("ammo", "Ammo", "Боеприпасы", 90),
    ("traps", "Traps", "Ловушки", 100),
    ("misc", "Misc", "Разное", 110),
    ("components", "Components", "Компоненты", 120),
    ("electrical", "Electrical", "Электричество", 130),
    ("fun", "Fun", "Развлечение", 140),
    ("animals", "Animals", "Животные", 200),
    ("loot_containers", "Loot Containers", "Контейнеры с добычей", 210),
    ("collectible", "Collectible", "Собираемое", 220),
    ("trees", "Trees", "Деревья", 230),
    ("ores", "Ores", "Руды", 240),
    ("other", "Other", "Разное", 250),
]

CATEGORY_SLUGS = [slug for slug, _, _, _ in CATEGORY_DEFINITIONS]


# Префикс (нижний регистр) → slug категории; покрывает все записи дампа игры (~150 шт.).
_PREFIX_CAT: dict[str, str] = {
    "aiming": "items",
    "ammo": "ammo",
    "apple": "items",
    "arcade": "fun",
    "arrow": "ammo",
    "attire": "attire",
    "axe": "tools",
    "barricade": "traps",
    "battery": "electrical",
    "bearmeat": "food",
    "black": "misc",
    "blue": "misc",
    "bone": "tools",
    "boots": "attire",
    "bottle": "misc",
    "bow": "weapons",
    "box": "construction",
    "bucket": "misc",
    "building": "construction",
    "burlap": "attire",
    "can": "food",
    "car": "items",
    "carvable": "misc",
    "cassette": "misc",
    "cctv": "electrical",
    "chicken": "food",
    "clatter": "misc",
    "clone": "items",
    "coffeecan": "misc",
    "coffin": "fun",
    "connected": "electrical",
    "crude": "tools",
    "cupboard": "construction",
    "deer": "food",
    "deermeat": "food",
    "diving": "attire",
    "door": "construction",
    "easter": "fun",
    "electric": "electrical",
    "electrical": "electrical",
    "explosive": "items",
    "fat": "food",
    "fireplace": "construction",
    "firework": "fun",
    "fish": "food",
    "fishing": "items",
    "fishingrod": "items",
    "fishtrap": "items",
    "flashlight": "items",
    "floor": "construction",
    "fluid": "resources",
    "frankensteins": "fun",
    "fun": "fun",
    "furnace": "construction",
    "gates": "construction",
    "geiger": "electrical",
    "generator": "electrical",
    "green": "misc",
    "grenade": "items",
    "gun": "weapons",
    "halloween": "fun",
    "hammer": "tools",
    "hat": "attire",
    "hazmatsuit": "attire",
    "healingtea": "medical",
    "heavy": "misc",
    "horse": "items",
    "horsemeat": "food",
    "hq": "resources",
    "humanmeat": "food",
    "icepick": "tools",
    "industrial": "resources",
    "jacket": "attire",
    "jackolantern": "fun",
    "jar": "misc",
    "jumpsuit": "attire",
    "knife": "tools",
    "ladder": "construction",
    "lmg": "weapons",
    "lock": "construction",
    "lunar": "fun",
    "mask": "attire",
    "maxhealthtea": "medical",
    "meat": "food",
    "metal": "resources",
    "minihelicopter": "items",
    "mining": "electrical",
    "oretea": "medical",
    "pants": "attire",
    "photoframe": "fun",
    "pistol": "weapons",
    "planter": "items",
    "pookie": "fun",
    "powered": "electrical",
    "radiationremovetea": "medical",
    "radiationresisttea": "medical",
    "red": "misc",
    "research": "construction",
    "rf": "electrical",
    "rifle": "weapons",
    "riot": "attire",
    "roadsign": "attire",
    # В игре боеприпасы ракет — `ammo.rocket.*`; `rocket.launcher` — оружие (раньше ошибочно шло в ammunition).
    "rocket": "weapons",
    "rug": "fun",
    "salvaged": "tools",
    "scarecrow": "fun",
    "scraptea": "medical",
    "scraptransportheli": "items",
    "seed": "items",
    "shirt": "attire",
    "shoes": "attire",
    "shotgun": "weapons",
    "shutter": "construction",
    "sign": "fun",
    "skull": "fun",
    "small": "misc",
    "smart": "electrical",
    "smg": "weapons",
    "sofa": "fun",
    "spear": "tools",
    "speargun": "weapons",
    "spikes": "traps",
    "spinner": "construction",
    "stash": "construction",
    "stocking": "fun",
    "stone": "resources",
    "storage": "construction",
    "submarine": "items",
    "sulfur": "resources",
    "supply": "resources",
    "syringe": "medical",
    # В дампе только tactical.gloves (одежда), не модуль оружия
    "tactical": "attire",
    "target": "traps",
    # targeting.computer — MLRS, не слот обвеса
    "targeting": "items",
    "tool": "tools",
    "trap": "traps",
    "tshirt": "attire",
    "twitch": "fun",
    "vehicle": "items",
    "vending": "construction",
    "wall": "construction",
    "watchtower": "traps",
    "water": "construction",
    "weapon": "items",
    "white": "misc",
    "wolfmeat": "food",
    "wood": "resources",
    "woodtea": "medical",
    "xmas": "fun",
    "yellow": "misc",
}

_allowed = frozenset(CATEGORY_SLUGS)
for _p, _c in list(_PREFIX_CAT.items()):
    if _c not in _allowed:
        raise RuntimeError(f"Bad category {_c!r} for prefix {_p!r}")

_ID_CATEGORY_OVERRIDE: dict[str, str] = {}

# Многосегментные префиксы — до lookup по первому сегменту (`aiming.*` часто прицел, но `aiming.module.*` — MLRS).
_DOTTED_PREFIX_RULES: list[tuple[str, str]] = [
    ("weapon.mod.", "items"),
    ("aiming.module.", "items"),
]

for _slug in _ID_CATEGORY_OVERRIDE.values():
    if _slug not in _allowed:
        raise RuntimeError(f"Bad override category {_slug!r}")

_NODOT_FOOD_MEAT_SUB = re.compile(
    r"meat|berries|blood|worm|egg|corn|potato|mushroom|apple|cactus|bear|deer|wolf|horse|human|grub|cooked|bearmeat",
    re.I,
)
_NODOT_TEA = re.compile(r"tea$|pill|medic|candles?$", re.I)
_NODOT_PARTS = re.compile(
    r"crankshaft|carburetor|piston|sparkplug|valve|semibody|riflebody|smgbody|gearspring|blade|metalpipe|spring",
    re.I,
)
_NODOT_VEHICLE = re.compile(
    r"car|boat|hel(i|ico)|scraptransport|kayak|submarine|horsedung|wagon|snowmobile",
    re.I,
)
_NODOT_ELEC = re.compile(r"pager|cctv|electric|speaker|generator|fuelgen|battery|alarm|computer|wired", re.I)


_NODOT_SPECIAL: dict[str, str] = {
    "wiretool": "electrical",
    "surveycharge": "traps",
    "hosetool": "tools",
    "rock": "tools",
}


def infer_category_slug(short_name: str) -> str:
    sid = short_name.strip()
    if not sid:
        return "misc"
    low = sid.lower()
    if "." in sid:
        ocat = _ID_CATEGORY_OVERRIDE.get(low)
        if ocat:
            return ocat
        for dprefix, dcat in _DOTTED_PREFIX_RULES:
            if low.startswith(dprefix):
                return dcat
        head = low.split(".", 1)[0]
        return _PREFIX_CAT.get(head, "misc")

    hard = _NODOT_SPECIAL.get(low)
    if hard:
        return hard
    if _NODOT_FOOD_MEAT_SUB.search(low) or low in {
        "water",
        "waterjug",
        "smallwaterbottle",
        "granolabar",
        "chocholate",
    }:
        return "food"
    if _NODOT_PARTS.search(low) or low in {
        "gears",
        "metalspring",
        "sheetmetal",
        "techparts",
        "metalblade",
        "metalpipe",
        "sewingkit",
        "paper",
        "researchpaper",
    }:
        return "resources"
    if low in {"gunpowder", "explosives", "lowgradefuel", "diesel_barrel"}:
        return "resources"
    if low.endswith("tea") or _NODOT_TEA.search(low) or low in {"bandage", "antiradpills", "largemedkit", "injector"}:
        return "medical"
    if "fuel" in low and low not in {"torch"}:
        return "resources"
    if low in {
        "ducttape",
        "propanetank",
        "glue",
        "bleach",
        "rope",
        "tarp",
        "sticks",
        "plantfiber",
        "paper",
    }:
        return "resources"
    if low in {"wood", "stones", "sulfur", "scrap", "cloth", "leather", "charcoal"}:
        return "resources"
    if _NODOT_VEHICLE.search(low) or low in {
        "elevator",
        "modularcarlift",
        "sled",
        "innertube",
        "paddle",
        "hitchtroughcombo",
        "wagon",
        "snowmachine",
        "discofloor",
    }:
        return "items"
    if _NODOT_ELEC.search(low) or low.endswith("light") or "light" in low:
        if low in {"torch", "lantern"}:
            return "misc"
        return "electrical"
    if low in {"crossbow", "flamethrower", "snowballgun", "multiplegrenadelauncher"}:
        return "weapons"
    if low in {
        "hammer",
        "hatchet",
        "stonehatchet",
        "pickaxe",
        "chainsaw",
        "jackhammer",
        "pitchfork",
        "machete",
        "longsword",
        "mace",
        "torch",
        "rock",
        "sickle",
    }:
        return "tools"
    if "trap" in low or "turret" in low or low in {"surveycharge", "samsite", "guntrap", "autoturret"}:
        return "traps"
    if "keycard" in low or low in {"door", "locker"}:
        return "misc"
    if "workbench" in low:
        return "construction"
    if low in {"sleepingbag", "bed", "furnace", "campfire", "fridge"}:
        return "construction"
    if low in {"hazmatsuit", "hoodie", "jacket", "pants", "tshirt", "sunglasses", "nightvisiongoggles"}:
        return "attire"
    if low.startswith("scientist") or "suit" in low or low.endswith("goggles"):
        return "attire"
    if any(
        x in low
        for x in (
            "hat",
            "beard",
            "mustache",
            "mask",
            "sheet",
            "ghost",
            "party",
            "santa",
            "spiderweb",
            "doorknocker",
            "lantern",
            "beach",
            "pool",
            "bbq",
            "chair",
            "table",
            "sofa",
            "boombox",
            "piano",
            "gift",
            "wrapped",
            "wrapping",
            "skull_fire_pit",
            "snowman",
            "xmas",
            "wrappedgift",
            "drumkit",
            "megaphone",
            "snowball",
            "paddle",
            "boogieboard",
            "mailbox",
            "elevator",
        )
    ):
        return "fun"
    if low in {"planter"}:
        return "items"
    return "misc"
