"""
Game data the tracker needs, read once from the (randomized) ROM and cached.

Everyone in a Soul Link plays the identical ROM, so the host's copy describes
everyone's game: species names/types/families, every encounter location with
its possible Pokemon, zone -> location names, and the starters.
"""
import json
import os
import struct
import sys
import unicodedata
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from bb2rando.rom import Rom                                           # noqa: E402
from bb2rando.randomizer import (                                       # noqa: E402
    Randomizer, Settings, PATH_PERSONAL, PATH_WILD, WILD_SEASON_LEN,
    WILD_SLOT_AMOUNTS, WILD_TYPE_NAMES, TYPE_NAMES)

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
CACHE_VERSION = 5

# Level caps (Normal difficulty) by number of Unova badges; no cap after 8.
DEFAULT_LEVEL_CAPS = [15, 21, 28, 34, 38, 45, 53, 58, 74]

# Rough Black 2 progression order for the route board; unknown places go last.
PROGRESSION = [
    "Aspertia City", "Route 19", "Floccesy Ranch", "Route 20", "Virbank City",
    "Virbank Complex", "Castelia City", "Castelia Sewers", "Relic Passage", "Route 4",
    "Desert Resort", "Relic Castle", "Nimbasa City", "Route 16", "Lostlorn Forest",
    "Route 5", "Driftveil Drawbridge", "Route 6", "Clay Tunnel", "Mistralton Cave",
    "Guidance Chamber", "Chargestone Cave", "Route 7", "Celestial Tower",
    "Mistralton City", "Twist Mountain", "Reversal Mountain", "Strange House",
    "Undella Town", "Undella Bay", "Route 13", "Lacunosa Town", "Route 12",
    "Village Bridge", "Route 11", "Opelucid City", "Route 9", "Route 21", "Route 22",
    "Humilau City", "Seaside Cave", "Route 23", "Giant Chasm", "Victory Road",
    "Route 8", "Moor of Icirrus", "Icirrus City", "Dragonspiral Tower", "Route 1",
    "Route 2", "Route 3", "Wellspring Cave", "Pinwheel Forest", "Dreamyard",
    "Striaton City", "Accumula Town", "Nuvema Town", "Route 14", "Abundant Shrine",
    "Route 15", "Marvelous Bridge", "Route 17", "Route 18", "P2 Laboratory",
    "Route 10", "Underground Ruins", "Rock Peak Chamber", "Iceberg Chamber",
    "Iron Chamber", "Nature Preserve", "Pledge Grove", "Flower Paradise",
]


# Badges you'll have when a route becomes reachable in Black 2's story. Routes
# not listed (postgame areas) open at 8 badges. Used to hide routes you can't
# reach yet; any route someone has already used is always shown.
ROUTE_BADGES = {
    "Aspertia City": 0, "Route 19": 0, "Floccesy Ranch": 0, "Route 20": 0,
    "Virbank City": 1, "Virbank Complex": 1,
    "Castelia City": 2, "Castelia Sewers": 2, "Relic Passage": 2, "Route 4": 2,
    "Desert Resort": 2, "Relic Castle": 2,
    "Nimbasa City": 3, "Route 16": 3, "Lostlorn Forest": 3,
    "Route 5": 4, "Driftveil Drawbridge": 4,
    "Route 6": 5, "Chargestone Cave": 5, "Clay Tunnel": 5, "Mistralton City": 5,
    "Mistralton Cave": 5, "Guidance Chamber": 5, "Route 7": 5, "Celestial Tower": 5,
    "Twist Mountain": 6, "Reversal Mountain": 6, "Strange House": 6, "Undella Town": 6,
    "Undella Bay": 6, "Route 13": 6, "Lacunosa Town": 6, "Route 12": 6,
    "Village Bridge": 6, "Route 11": 6, "Opelucid City": 6,
    "Route 9": 7, "Route 21": 7, "Route 22": 7, "Humilau City": 7, "Seaside Cave": 7,
    "Giant Chasm": 8, "Route 23": 8, "Victory Road": 8,
}
POSTGAME_BADGES = 8


def route_badges(route):
    return ROUTE_BADGES.get(route, POSTGAME_BADGES)


def _norm(s):
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s.lower() if c.isalnum() and ord(c) < 128)


def _subseq(short, long):
    it = iter(long)
    return all(c in it for c in short)


def build(rom_path):
    from .savefile import fix_glyphs
    rom = Rom(rom_path)
    r = Randomizer(rom, Settings())
    buf = rom.buf
    names = [fix_glyphs(n) for n in r.species_names()]
    valid = r.valid_species()
    pers = rom.narc(PATH_PERSONAL)

    # National Dex numbers (for sprite images): BB2 keeps Gen 1-5 at their Dex
    # numbers; Gen 6-9 are matched by (sometimes abbreviated) name.
    with open(os.path.join(DATA_DIR, "natdex.json"), encoding="utf-8") as f:
        natdex = {int(k): v for k, v in json.load(f).items()}
    later = {n: _norm(v) for n, v in natdex.items() if n >= 650}
    by_norm = {v: n for n, v in later.items()}
    taken = set()

    def dex_of(sp):
        if sp <= 649:
            return sp
        n = _norm(names[sp])
        if n in by_norm and by_norm[n] not in taken:
            taken.add(by_norm[n])
            return by_norm[n]
        for dn, full in later.items():
            if dn not in taken and len(n) >= 8 and full[:3] == n[:3] and _subseq(n, full):
                taken.add(dn)
                return dn
        return None

    targets = r.evolution_targets()
    pre = {}
    for a in valid:
        for t in targets.get(a, []):
            pre.setdefault(t, a)

    def family(sp):
        seen = set()
        while sp in pre and sp not in seen:
            seen.add(sp)
            sp = pre[sp]
        return sp

    species = {}
    for sp in valid:
        s, _ = pers.abs_range(sp)
        types = [TYPE_NAMES[t] if t < len(TYPE_NAMES) else "?" for t in (buf[s + 6], buf[s + 7])]
        species[sp] = {
            "name": names[sp],
            "types": list(dict.fromkeys(types)),
            "bst": sum(buf[s:s + 6]),
            "growth": buf[s + 0x15],
            "dex": dex_of(sp),
            "family": None,
        }
    for sp in species:
        species[sp]["family"] = family(sp)

    # locations: map headers link zones -> place name and wild-encounter area
    places = [fix_glyphs(p) for p in
              r._find_bank(lambda n: len(n) > 100 and "Aspertia City" in n and "Route 19" in n)]
    headers = rom.narc("/a/0/1/2").read(0)
    zone_place, area_places = {}, {}
    for z in range(len(headers) // 48):
        nm = places[headers[z * 48 + 26]] if headers[z * 48 + 26] < len(places) else ""
        zone_place[z] = nm
        ws = headers[z * 48 + 20]
        if ws != 255:
            area_places.setdefault(ws, set()).add(nm)

    wild = rom.narc(PATH_WILD)
    encounters = {}
    for area, pls in area_places.items():
        if area >= wild.count() or wild.size(area) < WILD_SEASON_LEN:
            continue
        base, _ = wild.abs_range(area)
        o = base + 8
        table = {}
        for ti, amt in enumerate(WILD_SLOT_AMOUNTS):
            if buf[base + ti]:
                mons = table.setdefault(WILD_TYPE_NAMES[ti], [])
                for k in range(amt):
                    sp = struct.unpack_from("<H", buf, o + k * 4)[0] & 0x7FF
                    if sp in species and sp not in mons:
                        mons.append(sp)
            o += amt * 4
        for pl in pls:
            if not pl or "－" in pl or pl == "Mystery Zone":
                continue
            dest = encounters.setdefault(pl, {})
            for meth, mons in table.items():
                lst = dest.setdefault(meth, [])
                lst.extend(m for m in mons if m not in lst)
    order = {p: i for i, p in enumerate(PROGRESSION)}
    routes = sorted(encounters, key=lambda p: (order.get(p, 10_000), p))

    # In-game NPC trades. Skip the Xtransceiver phone trades (dozens of entries
    # that all request the same Pokemon) and the White 2 half of version pairs.
    trades = []
    tr = rom.narc("/a/1/6/3")
    rows = []
    for i in range(tr.count()):
        b = tr.read(i)
        if len(b) >= 0x60:
            rows.append((i, struct.unpack_from("<I", b, 4)[0], struct.unpack_from("<I", b, 0x5C)[0],
                         struct.unpack_from("<H", b, 0x34)[0]))
    wanted = {}
    for _, _, w, _ in rows:
        wanted[w] = wanted.get(w, 0) + 1
    seen_pairs = set()
    for i, gives, wants, ot in rows:
        if wanted[wants] >= 5 or (wants, gives) in seen_pairs:
            continue
        seen_pairs.add((gives, wants))
        if str(wants) in {str(k) for k in species} and str(gives) in {str(k) for k in species}:
            trades.append({"id": i, "gives": gives, "wants": wants, "ot": ot,
                           "route": f"Trade: wants {species[wants]['name']}"})

    starters, starter_place = [], "Aspertia City"
    try:
        starters = [struct.unpack_from("<H", buf, offs[0])[0] for offs in r._starter_offsets()]
    except Exception:
        pass

    return {
        "cache_version": CACHE_VERSION,
        "rom_crc": f"{rom.input_crc32:08X}",
        "species": {str(k): v for k, v in species.items()},
        "places": places,
        "zone_place": {str(k): v for k, v in zone_place.items()},
        "routes": routes,
        "encounters": {p: {m: v for m, v in t.items()} for p, t in encounters.items()},
        "starters": starters,
        "trades": trades,
        "starter_place": starter_place,
        "type_names": TYPE_NAMES,
    }


def load(rom_path):
    """Build game data from the ROM, reusing a cache keyed by the ROM's CRC."""
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(rom_path, "rb") as f:
        crc = f"{zlib.crc32(f.read()) & 0xFFFFFFFF:08X}"
    cache = os.path.join(DATA_DIR, f"gamedata_{crc}.json")
    if os.path.exists(cache):
        with open(cache, encoding="utf-8") as f:
            gd = json.load(f)
        if gd.get("cache_version") == CACHE_VERSION:
            return gd
    gd = build(rom_path)
    with open(cache, "w", encoding="utf-8") as f:
        json.dump(gd, f, ensure_ascii=False)
    return gd
