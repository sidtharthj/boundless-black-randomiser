"""
Boundless Black 2 randomizer — settings, share codes and randomization passes.

Determinism: every feature draws from its own RNG seeded with "<seed>:<feature>",
so the same base ROM + same share code always produces a byte-identical ROM,
regardless of which other features are switched on. That lets soullink
partners each generate the same ROM instead of passing a 512 MB file around.
"""
import random
import re
import struct
from dataclasses import dataclass, fields

from . import gen5text, lz
from .rom import Rom, RomError

__version__ = "1.7.0"
GAMECODE = "IMWE"  # Boundless Black 2

# ---------------- data locations (BW2 layout, verified on BB2 v1.0.8) --------
PATH_TEXT = "/a/0/0/2"        # text banks (species / move names)
PATH_POKEGRA = "/a/0/0/4"     # Pokemon sprites
PATH_PERSONAL = "/a/0/1/6"    # base stats, abilities, TM compatibility
PATH_MOVESETS = "/a/0/1/8"    # level-up learnsets
PATH_EVOS = "/a/0/1/9"        # evolutions
PATH_MOVEDATA = "/a/0/2/1"    # move data (byte 0 = type)
PATH_SCRIPTS = "/a/0/5/6"     # field scripts (starter gift)
PATH_TRAINERS = "/a/0/9/1"    # trainer data (20 bytes each)
PATH_TRPARTY = "/a/0/9/2"     # trainer teams
PATH_WILD = "/a/1/2/7"        # wild encounters (a/1/2/6 is MapFiles in BW2)
PATH_STARTER_GFX = "/a/2/0/2" # starter-selection screen graphics
PATH_GROTTOS = "/a/2/7/3"     # Hidden Grottos (2 versions x 3 rarities x 4 groups)
PATH_TRADES = "/a/1/6/3"      # in-game trades (given species at 0x04)

# Field-script commands (verified against UPR's static list on vanilla BW2:
# the battle pattern with level >= 2 matches its 28 static battles exactly).
SCRIPT_BATTLE = re.compile(rb"\x74\x01(..)(..)", re.S)              # wild battle: species, level
SCRIPT_GIFT = re.compile(rb"\x0e\x01(.)\x80(..)(..)(..)", re.S)      # give Pokemon: var, species, forme, level
SCRIPT_CRY = b"\xab\x00"                                             # play cry: species, 0
GROTTO_VERSION_LEN, GROTTO_RARITY_LEN = 78, 26

# Evolution methods (Gen 5, confirmed on this hack: Happiny 19/Oval Stone,
# Gligar 20/Razor Fang, Mantyke 22/Remoraid).
EVO_LEVEL, EVO_TRADE, EVO_TRADE_ITEM, EVO_TRADE_SPECIES = 4, 5, 6, 7
EVO_HOLD_ITEM_DAY, EVO_HOLD_ITEM_NIGHT = 19, 20
TRADE_EVO_LEVEL = 37

CATCH_MINIMUMS = [0, 75, 150, 255]            # off / easier / much easier / max
CATCH_LABELS = ["Off", "Easier (at least 75)", "Much easier (at least 150)", "Maximum (255)"]
TRAINER_LEVEL_PCTS = [0, 10, 20, 30, 50]
TRAINER_LEVEL_LABELS = ["Normal", "+10%", "+20%", "+30%", "+50%"]
FORCE_EVOLVE_LEVELS = [0, 30, 35, 40, 45, 50]
FORCE_EVOLVE_LABELS = ["Off", "Lv 30+", "Lv 35+", "Lv 40+", "Lv 45+", "Lv 50+"]

OFF_ABILITIES = (0x18, 0x19, 0x1A)   # personal: ability 1, ability 2, hidden (low byte)
# Boundless Black 2 has 400+ abilities, so they're 16-bit. The hack's own code
# (an ITCM hook on the personal-data getter, 0x01FFA36C) reads each ability as
# the low byte above plus a high byte from the unused tail of the TM/HM field,
# but only when the entry carries its "B2\x01" marker. Writing just the low byte
# keeps a stale high byte: Iron Treads' Quark Drive (282 = 0x11A) became
# 138 + 256 = 394, an unnamed ability that shows as "--" in game.
OFF_ABILITY_HI = (0x35, 0x36, 0x37)
OFF_ABILITY_MARK = 0x39
ABILITY_MARK = b"B2\x01"
OFF_TM_COMPAT = 0x28                 # personal: 13-byte TM/HM bitfield
TM_COUNT, HM_COUNT, TM_BLOCK1 = 95, 6, 92
TM_TABLE_PREFIX = bytes.fromhex("87038803")
ITEM_PAL_PREFIX = bytes.fromhex("FD03FE03020003000400050006000700")
TM_ITEM_IDS = list(range(328, 420)) + [618, 619, 620]   # TM01-92, TM93-95
HM_ITEM_IDS = list(range(420, 426))
STRUGGLE = 165
TYPE_FAIRY, TYPE_PSYCHIC, TYPE_NORMAL = 17, 13, 0
STARTER_CRY_OVERLAY = 316
STARTER_CRY_PREFIX = bytes.fromhex("080A070000080000")
STARTER_SCRIPT = 854
STARTER_PATTERN = re.compile(rb"\x25\x80(..)\x57\x00\x01\1\x57\x00\x02\1", re.S)
STARTER_SLOTS = ["Grass ball (left)", "Fire ball (middle)", "Water ball (right)"]

WILD_SEASON_LEN = 232
WILD_SLOT_AMOUNTS = [12, 12, 12, 5, 5, 5, 5]
WILD_TYPE_NAMES = ["Grass/Cave", "Doubles Grass", "Shaking Spots", "Surfing",
                   "Surfing Spots", "Fishing", "Fishing Spots"]
TYPE_NAMES = ["Normal", "Fighting", "Flying", "Poison", "Ground", "Rock", "Bug",
              "Ghost", "Steel", "Fire", "Water", "Grass", "Electric", "Psychic",
              "Ice", "Dragon", "Dark", "Fairy"]

# Species 650-709 are Pokestar Studios props / Eggs / empty placeholders.
_PROP_NAMES = {
    "egg", "bad egg", "ufo", "ufo 2", "brycen-man", "mt", "mt2", "transport",
    "humanoid", "monster", "f-00", "f-002", "spirit", "white door",
    "black door", "black belt", "smeargle 2",
}


# Official Legendary and Mythical Pokemon (Gen 1-9). Matched to the ROM by name,
# because this hack doesn't store Gen 6-9 in National Dex order and shortens
# long names to 10 characters (e.g. "IronValint"). With power scaling on, each
# class only rolls into itself: regular->regular, Legendary->Legendary,
# Mythical->Mythical.
LEGENDARY_NAMES = [
    "Articuno", "Zapdos", "Moltres", "Mewtwo", "Raikou", "Entei", "Suicune", "Lugia",
    "Ho-Oh", "Regirock", "Regice", "Registeel", "Latias", "Latios", "Kyogre", "Groudon",
    "Rayquaza", "Uxie", "Mesprit", "Azelf", "Dialga", "Palkia", "Heatran", "Regigigas",
    "Giratina", "Cresselia", "Cobalion", "Terrakion", "Virizion", "Tornadus", "Thundurus",
    "Reshiram", "Zekrom", "Landorus", "Kyurem", "Xerneas", "Yveltal", "Zygarde",
    "Type: Null", "Silvally", "Tapu Koko", "Tapu Lele", "Tapu Bulu", "Tapu Fini", "Cosmog",
    "Cosmoem", "Solgaleo", "Lunala", "Necrozma", "Zacian", "Zamazenta", "Eternatus",
    "Kubfu", "Urshifu", "Regieleki", "Regidrago", "Glastrier", "Spectrier", "Calyrex",
    "Enamorus", "Wo-Chien", "Chien-Pao", "Ting-Lu", "Chi-Yu", "Koraidon", "Miraidon",
    "Okidogi", "Munkidori", "Fezandipiti", "Ogerpon", "Terapagos",
]
MYTHICAL_NAMES = [
    "Mew", "Celebi", "Jirachi", "Deoxys", "Phione", "Manaphy", "Darkrai", "Shaymin",
    "Arceus", "Victini", "Keldeo", "Meloetta", "Genesect", "Diancie", "Hoopa", "Volcanion",
    "Magearna", "Marshadow", "Zeraora", "Meltan", "Melmetal", "Zarude", "Pecharunt",
]
# Abilities never handed out by the randomizer: Wonder Guard (makes a random
# Pokemon nearly unbeatable) and species-locked form-change abilities that
# misbehave or crash on other Pokemon.
BANNED_ABILITY_NAMES = [
    "Wonder Guard", "Multitype", "Stance Change", "Schooling", "Disguise",
    "Battle Bond", "Power Construct", "Shields Down", "RKS System", "Zen Mode",
    "Forecast", "Flower Gift", "Gulp Missile", "Ice Face", "Hunger Switch",
    "Zero to Hero", "Commander", "Tera Shift", "Tera Shell", "Teraform Zero",
    "Embody Aspect", "Power of Alchemy", "Receiver",
]

# Pokemon that keep their OWN abilities because the signature ability is what
# makes them work. Only their entries (species or forms) that actually carry a
# signature ability are kept; e.g. a Greninja entry with a normal ability is
# still randomized, only the Battle Bond ones keep it.
KEEP_ABILITY_SPECIES = ["Shedinja", "Aegislash", "Wishiwashi", "Minior",
                        "Cherrim", "Greninja", "Zygarde"]

CLASS_REGULAR, CLASS_LEGENDARY, CLASS_MYTHICAL = 0, 1, 2
CLASS_NAMES = {CLASS_REGULAR: "regular", CLASS_LEGENDARY: "Legendary", CLASS_MYTHICAL: "Mythical"}
POWER_OFF, POWER_STRICT, POWER_LENIENT = 0, 1, 2
POWER_TOLERANCE = {POWER_STRICT: 0, POWER_LENIENT: 10}   # base stat total points
POWER_LABELS = {POWER_OFF: "Off", POWER_STRICT: "Strict (same base stat total)",
                POWER_LENIENT: "Lenient (base stat total +/-10)"}


def _norm(s):
    return "".join(c for c in s.lower() if c.isalnum())


def get_abilities(buf, s):
    """The 3 abilities of the personal entry at buf[s], as the game reads them."""
    marked = bytes(buf[s + OFF_ABILITY_MARK:s + OFF_ABILITY_MARK + 3]) == ABILITY_MARK
    return [buf[s + lo] | (buf[s + hi] << 8 if marked else 0)
            for lo, hi in zip(OFF_ABILITIES, OFF_ABILITY_HI)]


def set_abilities(buf, s, vals):
    """Write 3 abilities (0-65535) in the hack's format, adding its marker when a
    value needs a high byte. The marker bytes and high bytes are otherwise-unused
    bits of the type-tutor and TM/HM fields."""
    mark = slice(s + OFF_ABILITY_MARK, s + OFF_ABILITY_MARK + 3)
    marked = bytes(buf[mark]) == ABILITY_MARK
    if not marked and any(v > 0xFF for v in vals):
        buf[mark] = ABILITY_MARK
        marked = True
    for lo, hi, v in zip(OFF_ABILITIES, OFF_ABILITY_HI, vals):
        buf[s + lo] = v & 0xFF
        if marked:
            buf[s + hi] = v >> 8


def _is_subsequence(short, long):
    it = iter(long)
    return all(c in it for c in short)


def _is_real_species_name(nm: str) -> bool:
    nm = nm.strip()
    if not nm:
        return False
    low = nm.lower()
    # 'prop ...' / 'giant ...' prefixes cover the rest of the Pokestar block.
    # Digits/glyphs are NOT filtered: real names use them (Porygon2, Nidoran).
    return not (low in _PROP_NAMES or low.startswith("prop ") or low.startswith("giant "))


# ---------------- settings & share codes ----------------
@dataclass
class Settings:
    seed: int = 1
    wild: bool = True
    starters: bool = True
    starters_any: bool = False   # False: unevolved Pokemon that can evolve
    trainers: bool = True
    abilities: bool = True
    tm_moves: bool = True
    tm_compat: bool = True
    power: int = POWER_OFF       # 0 off, 1 strict (same BST), 2 lenient (BST +/-10)
    rival_starter: bool = False  # rival (and anyone with a Unova starter) uses your random starters' lines
    grottos: bool = False        # randomize Hidden Grotto Pokemon
    statics: bool = False        # randomize static encounters, gifts and in-game trades
    catch_min: int = 0           # index into CATCH_MINIMUMS
    trainer_level: int = 0       # index into TRAINER_LEVEL_PCTS
    force_evolve: int = 0        # index into FORCE_EVOLVE_LEVELS
    trade_evos: bool = False     # trade evolutions happen without trading

    _FLAG_ORDER = ("wild", "starters", "starters_any", "trainers",
                   "abilities", "tm_moves", "tm_compat")

    def flags(self) -> int:
        bits = sum(1 << i for i, n in enumerate(self._FLAG_ORDER) if getattr(self, n))
        return (bits | (self.power << 7) | (int(self.rival_starter) << 9)
                | (int(self.grottos) << 10) | (int(self.statics) << 11)
                | (self.catch_min << 12) | (self.trainer_level << 14) | (self.force_evolve << 17)
                | (int(self.trade_evos) << 20))

    def to_code(self, rom_crc=None) -> str:
        # The prefix is bumped whenever the code format or output changes
        # (BB2R7 = v1.7.0, 16-bit abilities). Older app versions reject it
        # instead of silently building a different game.
        code = f"BB2R7-{self.seed}-{self.flags():02X}"
        if rom_crc is not None:
            code += f"-{rom_crc:08X}"
        return code

    @classmethod
    def from_code(cls, code: str):
        """Parse a share code (BB2R1/R2 from older versions are read with today's
        fixes applied). Returns (Settings, rom_crc_or_None)."""
        m = re.fullmatch(r"\s*BB2R([1-7])-(\d+)-([0-9A-Fa-f]+)(?:-([0-9A-Fa-f]{8}))?\s*", code)
        if not m:
            raise ValueError("That doesn't look like a BB2 randomizer share code.")
        s = cls(seed=int(m.group(2)))
        fl = int(m.group(3), 16)
        for i, n in enumerate(cls._FLAG_ORDER):
            setattr(s, n, bool(fl & (1 << i)))
        ver = int(m.group(1))
        s.power = (fl >> 7) & 3 if ver >= 2 else POWER_OFF
        s.rival_starter = bool(fl & (1 << 9)) if ver >= 3 else False
        if ver >= 4:
            s.grottos = bool(fl & (1 << 10))
            s.statics = bool(fl & (1 << 11))
            s.catch_min = (fl >> 12) & 3
            s.trainer_level = (fl >> 14) & 7
            s.force_evolve = (fl >> 17) & 7
            if s.trainer_level >= len(TRAINER_LEVEL_PCTS) or s.force_evolve >= len(FORCE_EVOLVE_LEVELS):
                raise ValueError("Share code has an unknown difficulty setting.")
        if ver >= 5:
            s.trade_evos = bool(fl & (1 << 20))
        if s.power not in (POWER_OFF, POWER_STRICT, POWER_LENIENT):
            raise ValueError("Share code has an unknown power-scaling setting.")
        crc = int(m.group(4), 16) if m.group(4) else None
        return s, crc


def new_seed() -> int:
    return random.SystemRandom().randrange(1, 10**9)


# ---------------- randomizer ----------------
class Randomizer:
    def __init__(self, rom: Rom, settings: Settings, starter_sprites=True):
        self.rom = rom
        self.s = settings
        self.starter_sprites = starter_sprites  # dev switch for diagnostics
        self.summary = {}
        self._names = self._moves = self._valid = None
        self._learn = {}
        self._bst = self._classes = None
        self._similar_cache = {}
        self.unmatched_special = []

    def rng(self, feature):
        return random.Random(f"{self.s.seed}:{feature}")

    # ---- text lookups ----
    def _text_banks(self):
        if getattr(self, "_banks", None) is None:
            text = self.rom.narc(PATH_TEXT)
            self._banks = []
            for f in range(text.count()):
                try:
                    self._banks.append(gen5text.read_texts(text.read(f)))
                except Exception:
                    self._banks.append([])
        return self._banks

    def _find_bank(self, test):
        best = None
        for names in self._text_banks():
            if test(names) and (best is None or len(names) > len(best)):
                best = names
        if best is None:
            raise RomError("could not locate a text bank")
        return best

    def species_names(self):
        if self._names is None:
            self._names = self._find_bank(
                lambda n: len(n) > 700 and n[1].strip().lower() == "bulbasaur"
                and n[4].strip().lower() == "charmander")
        return self._names

    def move_names(self):
        if self._moves is None:
            self._moves = self._find_bank(
                lambda n: len(n) > 500 and "Tackle" in n and "Thunderbolt" in n)
        return self._moves

    def valid_species(self):
        if self._valid is None:
            names = self.species_names()
            self._valid = [i for i in range(1, len(names)) if _is_real_species_name(names[i])]
        return self._valid

    def sname(self, sp):
        n = self.species_names()
        return n[sp] if 0 <= sp < len(n) else f"#{sp}"

    def mname(self, mv):
        n = self.move_names()
        return n[mv] if 0 <= mv < len(n) else f"#{mv}"

    # ---- power scaling ----
    def bst(self, sp):
        """Base stat total (HP+Atk+Def+Spe+SpA+SpD = personal bytes 0..5)."""
        if self._bst is None:
            pers = self.rom.narc(PATH_PERSONAL)
            buf = self.rom.buf
            self._bst = [sum(buf[pers.abs_range(i)[0]:pers.abs_range(i)[0] + 6])
                         for i in range(pers.count())]
        return self._bst[sp] if 0 <= sp < len(self._bst) else 0

    def species_class(self, sp):
        """CLASS_REGULAR / CLASS_LEGENDARY / CLASS_MYTHICAL, matched by name."""
        if self._classes is None:
            names = self.species_names()
            valid = self.valid_species()
            norm = {sp_: _norm(names[sp_]) for sp_ in valid}
            self._classes = {}
            for cls, wanted in ((CLASS_LEGENDARY, LEGENDARY_NAMES), (CLASS_MYTHICAL, MYTHICAL_NAMES)):
                for full in wanted:
                    n = _norm(full)
                    hits = [x for x in valid if norm[x] == n]
                    if not hits:  # names over 10 chars are abbreviated in this hack
                        hits = [x for x in valid if len(norm[x]) >= 8 and norm[x][:4] == n[:4]
                                and _is_subsequence(norm[x], n)]
                    if len(hits) == 1:
                        self._classes[hits[0]] = cls
                    else:
                        self.unmatched_special.append((full, [names[h] for h in hits]))
        return self._classes.get(sp, CLASS_REGULAR)

    def similar(self, sp, pool, exclude=()):
        """Candidates from `pool` for replacing `sp` under power scaling: same class
        (regular/Legendary/Mythical) and a base stat total within the tolerance.
        Never returns `sp` itself if anything else qualifies; if nothing is in
        range, the window widens in steps of 5 until the closest totals are found."""
        key = (sp, id(pool), frozenset(exclude))
        if key in self._similar_cache:
            return self._similar_cache[key]
        cls = self.species_class(sp)
        cands = [c for c in pool if self.species_class(c) == cls and c not in exclude]
        if not cands:
            cands = [c for c in pool if c not in exclude]
        alts = [c for c in cands if c != sp] or cands
        target, tol = self.bst(sp), POWER_TOLERANCE[self.s.power]
        while True:
            sel = [c for c in alts if abs(self.bst(c) - target) <= tol]
            if sel or not alts:
                break
            tol += 5
        self._similar_cache[key] = sel
        return sel

    def pick(self, rng, original, pool, exclude=()):
        """One replacement for `original` honouring the power-scaling setting."""
        if self.s.power == POWER_OFF:
            return rng.choice(pool)
        return rng.choice(self.similar(original, pool, exclude))

    # ---- learnsets / evolutions ----
    def learnset(self, sp):
        if sp not in self._learn:
            ms = self.rom.narc(PATH_MOVESETS)
            pairs = []
            if sp < ms.count():
                b = ms.read(sp)
                for o in range(0, len(b) - 3, 4):
                    mv, lv = struct.unpack_from("<HH", b, o)
                    if mv == 0xFFFF:
                        break
                    pairs.append((lv, mv))
            self._learn[sp] = pairs
        return self._learn[sp]

    def moveset_at_level(self, sp, level):
        learned = [mv for lv, mv in self.learnset(sp) if lv <= level]
        return (learned[-4:] + [0, 0, 0, 0])[:4]

    def evolution_targets(self):
        if getattr(self, "_evo_targets", None) is None:
            evo = self.rom.narc(PATH_EVOS)
            self._evo_targets = {}
            for sp in range(1, evo.count()):
                b = evo.read(sp)
                self._evo_targets[sp] = [struct.unpack_from("<HHH", b, k * 6)[2]
                                         for k in range(len(b) // 6)
                                         if struct.unpack_from("<H", b, k * 6)[0]]
        return self._evo_targets

    def evolution_chain(self, sp, rng=None):
        """[sp, next stage, final stage...]. Branches (e.g. Eevee) are picked with
        `rng` if given, else the first listed evolution."""
        targets, valid = self.evolution_targets(), set(self.valid_species())
        chain = [sp]
        while True:
            nxt = [t for t in targets.get(chain[-1], []) if t in valid and t not in chain]
            if not nxt:
                return chain
            chain.append(nxt[0] if rng is None or len(nxt) == 1 else rng.choice(nxt))

    # ---- passes ----
    def ability_names(self):
        return self._find_bank(lambda n: len(n) > 150 and "Overgrow" in n
                               and "Blaze" in n and "Torrent" in n)

    def ability_pool(self):
        """Abilities that real Pokemon in this ROM actually have (so they're
        implemented), minus the banned list. Must be called before abilities
        are randomized."""
        pers = self.rom.narc(PATH_PERSONAL)
        buf = self.rom.buf
        pool = set()
        for sp in self.valid_species():
            s, _ = pers.abs_range(sp)
            pool.update(a for a in get_abilities(buf, s) if a)
        names = self.ability_names()
        banned_norm = {_norm(b) for b in BANNED_ABILITY_NAMES}
        banned = {i for i, n in enumerate(names) if _norm(n) in banned_norm}
        # Never hand out an ability with no name: on a ROM whose table has blank
        # ("--") placeholder slots, assigning one shows an empty "--" ability in
        # game. The supported v1.0.8 has none in the pool, so this is a no-op
        # there and a safety net for any other build.
        unnamed = {i for i in pool if i >= len(names) or names[i].strip() in ("", "-", "--")}
        return sorted(pool - banned - unnamed)

    def form_owner(self):
        """Personal entry index of each alternate form -> its base species
        (personal +0x1C = first form entry, +0x20 = form count)."""
        if getattr(self, "_form_owner", None) is None:
            pers = self.rom.narc(PATH_PERSONAL)
            buf = self.rom.buf
            self._form_owner = {}
            for sp in self.valid_species():
                s, _ = pers.abs_range(sp)
                first, cnt = struct.unpack_from("<H", buf, s + 0x1C)[0], buf[s + 0x20]
                if first and cnt > 1:
                    for k in range(cnt - 1):
                        self._form_owner.setdefault(first + k, sp)
        return self._form_owner

    def signature_ability_entries(self):
        """Personal entries that keep their own abilities: entries of a species in
        KEEP_ABILITY_SPECIES (or one of its forms) that carry a signature ability,
        e.g. Aegislash's Stance Change, Shedinja's Wonder Guard, Battle Bond Greninja."""
        pers = self.rom.narc(PATH_PERSONAL)
        buf = self.rom.buf
        names = self.ability_names()
        banned_norm = {_norm(b) for b in BANNED_ABILITY_NAMES}
        banned = {i for i, n in enumerate(names) if _norm(n) in banned_norm}
        keep_norm = {_norm(n) for n in KEEP_ABILITY_SPECIES}
        owner, valid = self.form_owner(), set(self.valid_species())
        keep = set()
        for i in range(1, pers.count()):
            base = i if i in valid else owner.get(i)
            if base is None or _norm(self.sname(base)) not in keep_norm:
                continue
            s, _ = pers.abs_range(i)
            if any(a in banned for a in get_abilities(buf, s) if a):
                keep.add(i)
        return keep

    def randomize_abilities(self):
        """Random ability in every slot that had one (empty slots stay empty).
        Pokemon whose signature ability is what makes them work keep theirs."""
        rng = self.rng("abilities")
        pers = self.rom.narc(PATH_PERSONAL)
        buf = self.rom.buf
        pool = self.ability_pool()
        pool_8bit = [a for a in pool if a <= 0xFF]
        keep = self.signature_ability_entries()
        self.summary["kept_abilities"] = sorted(keep)
        for i in range(1, pers.count()):
            if i in keep:
                continue
            s, _ = pers.abs_range(i)
            # A 16-bit ability needs the marker; only add one where those bytes are
            # genuinely unused (all zero), so no real data is ever overwritten.
            spare = list(OFF_ABILITY_HI) + [OFF_ABILITY_MARK + k for k in range(3)]
            can_mark = (bytes(buf[s + OFF_ABILITY_MARK:s + OFF_ABILITY_MARK + 3]) == ABILITY_MARK
                        or not any(buf[s + o] for o in spare))
            choices = pool if can_mark else pool_8bit
            new = [rng.choice(choices) if a else 0 for a in get_abilities(buf, s)]  # empty stays empty
            # An empty 2nd slot means "same as slot 1". Fill it explicitly, the
            # way the hack does for its newer Pokemon, so no Pokemon can ever end
            # up with a blank ability.
            if new[0] and not new[1]:
                new[1] = new[0]
            set_abilities(buf, s, new)

    def randomize_tm_compat(self):
        """Shuffle which TMs each Pokemon can learn, keeping how many it learns.
        HM compatibility is untouched so story progression stays safe."""
        rng = self.rng("tm_compat")
        pers = self.rom.narc(PATH_PERSONAL)
        buf = self.rom.buf
        tm_mask = (1 << TM_COUNT) - 1
        for i in range(1, pers.count()):
            s, _ = pers.abs_range(i)
            o = s + OFF_TM_COMPAT
            bits = int.from_bytes(buf[o:o + 13], "little")
            k = bin(bits & tm_mask).count("1")
            new = sum(1 << b for b in rng.sample(range(TM_COUNT), k))
            buf[o:o + 13] = ((bits & ~tm_mask) | new).to_bytes(13, "little")

    def _tm_table_offset(self, arm9):
        t = arm9.find(TM_TABLE_PREFIX)
        if t < 0:
            raise RomError("TM table not found in arm9")
        return t + len(TM_TABLE_PREFIX)

    def read_tms(self):
        arm9 = self.rom.arm9()
        t = self._tm_table_offset(arm9)
        w = lambda k: struct.unpack_from("<H", arm9, t + k * 2)[0]
        tms = [w(k) for k in range(TM_BLOCK1)] + [w(TM_BLOCK1 + HM_COUNT + k)
                                                 for k in range(TM_COUNT - TM_BLOCK1)]
        hms = [w(TM_BLOCK1 + k) for k in range(HM_COUNT)]
        return tms, hms

    def randomize_tm_moves(self):
        rng = self.rng("tm_moves")
        arm9 = self.rom.arm9()
        t = self._tm_table_offset(arm9)
        old_tms, hms = self.read_tms()
        names = self.move_names()
        pool = [m for m in range(1, len(names))
                if names[m].strip() not in ("", "-----") and m != STRUGGLE and m not in hms]
        new_tms = rng.sample(pool, TM_COUNT)
        for k, mv in enumerate(new_tms):
            slot = k if k < TM_BLOCK1 else k + HM_COUNT  # TM93-95 sit after the HMs
            struct.pack_into("<H", arm9, t + slot * 2, mv)
        # TM disc colours: derive type -> palette from the ROM's original TMs/HMs
        md = self.rom.narc(PATH_MOVEDATA)
        mtype = lambda mv: md.read(mv)[0] if mv < md.count() else TYPE_NORMAL
        p = arm9.find(ITEM_PAL_PREFIX)
        if p >= 0:
            pal_of = lambda item: struct.unpack_from("<H", arm9, p + item * 4 + 2)[0]
            type_pal = {}
            for item, mv in list(zip(TM_ITEM_IDS[:TM_BLOCK1], old_tms)) + list(zip(HM_ITEM_IDS, hms)):
                type_pal.setdefault(mtype(mv), pal_of(item))
            fallback = type_pal.get(TYPE_NORMAL)
            type_pal.setdefault(TYPE_FAIRY, type_pal.get(TYPE_PSYCHIC, fallback))
            for item, mv in zip(TM_ITEM_IDS, new_tms):
                struct.pack_into("<H", arm9, p + item * 4 + 2, type_pal.get(mtype(mv), fallback))
        self.rom.mark_arm9_dirty()

    def randomize_wild(self):
        rng = self.rng("wild")
        enc = self.rom.narc(PATH_WILD)
        buf = self.rom.buf
        pool = self.valid_species()
        for i in range(enc.count()):
            base, _ = enc.abs_range(i)
            nblocks = enc.size(i) // WILD_SEASON_LEN
            if not nblocks:
                continue
            o = base + 8
            for ti, amt in enumerate(WILD_SLOT_AMOUNTS):
                if buf[base + ti]:  # encounter type in use
                    for k in range(amt):
                        orig = struct.unpack_from("<H", buf, o + k * 4)[0] & 0x7FF
                        struct.pack_into("<H", buf, o + k * 4, self.pick(rng, orig, pool))  # forme 0
                o += amt * 4
            # same table in every season: a route never changes under you
            for b in range(1, nblocks):
                d = base + b * WILD_SEASON_LEN
                buf[d:d + WILD_SEASON_LEN] = buf[base:base + WILD_SEASON_LEN]

    def _starter_offsets(self):
        sc = self.rom.narc(PATH_SCRIPTS)
        files = [STARTER_SCRIPT] + [f for f in range(sc.count()) if f != STARTER_SCRIPT]
        for f in files:
            b = sc.read(f)
            hits = list(STARTER_PATTERN.finditer(b))
            if len(hits) == 3:
                s, _ = sc.abs_range(f)
                return [[s + m.start() + 2 + d for d in (0, 5, 10)] for m in hits]
        raise RomError("starter script not found")

    def _sprite_base(self, sp, pg):
        """First file of a species' 20-file sprite set (hack appends Gen 6-9 after
        vanilla's 15065 files)."""
        if sp <= 649:
            base = sp * 20
        elif 710 <= sp <= 1085:
            base = 15065 + (sp - 710) * 20
        else:
            return None
        if base + 18 >= pg.count() or pg.read(base + 18)[:4] != b"RLCN" or pg.read(base)[:1] not in (b"\x10", b"\x11"):
            return None
        return base

    def randomize_starters(self):
        rng = self.rng("starters")
        valid = self.valid_species()
        if self.s.starters_any:
            pool = valid
        else:
            targets = self.evolution_targets()
            vset = set(valid)
            evolved = {t for sp in valid for t in targets.get(sp, [])}
            pool = [sp for sp in valid if sp not in evolved
                    and any(t in vset for t in targets.get(sp, []))]
        pg = self.rom.narc(PATH_POKEGRA)
        pool = [sp for sp in pool if self._sprite_base(sp, pg) is not None]
        buf = self.rom.buf
        offsets = self._starter_offsets()
        self.summary["orig_starters"] = [struct.unpack_from("<H", buf, offs[0])[0] for offs in offsets]
        if self.s.power == POWER_OFF:
            new = rng.sample(pool, 3)
        else:  # each ball gets something as strong as the starter it replaces
            new = []
            for offs in offsets:
                orig = struct.unpack_from("<H", buf, offs[0])[0]
                new.append(self.pick(rng, orig, pool, exclude=frozenset(new)))
        for sp, offs in zip(new, offsets):
            for o in offs:
                struct.pack_into("<H", buf, o, sp)
        # NOTE: starter cries live in overlay 316 (the starter-selection code).
        # Rewriting that overlay uncompressed black-screened the selection
        # cutscene in v1.1.0, so the cries are deliberately left vanilla.
        # sprites on the selection screen
        if self.starter_sprites:
            files = self.rom.narc(PATH_STARTER_GFX).files()
            for k, sp in enumerate(new):
                base = self._sprite_base(sp, pg)
                files[k * 2] = pg.read(base + 18)
                files[12 + k] = lz.lz_decompress(pg.read(base))
            self.rom.write_narc(PATH_STARTER_GFX, files)
        self.summary["starters"] = new

    def randomize_trainers(self):
        """Random species for every trainer Pokemon; levels/IVs/items kept.
        Trainers with scripted moves get the new species' natural moveset."""
        rng = self.rng("trainers")
        tdata = self.rom.narc(PATH_TRAINERS)
        tpoke = self.rom.narc(PATH_TRPARTY)
        buf = self.rom.buf
        pool = self.valid_species()
        for i in range(1, tdata.count()):
            td = tdata.read(i)
            if len(td) < 4:
                continue
            flags, num = td[0], td[3]
            has_items, has_moves = bool(flags & 0x02), bool(flags & 0x01)
            entry = 8 + (2 if has_items else 0) + (8 if has_moves else 0)
            off, pend = tpoke.abs_range(i)
            for _ in range(num):
                if off + entry > pend:
                    break
                orig = struct.unpack_from("<H", buf, off + 4)[0] & 0x7FF
                sp = self.pick(rng, orig, pool)
                struct.pack_into("<HH", buf, off + 4, sp, 0)  # species, forme 0
                if has_moves:
                    level = struct.unpack_from("<H", buf, off + 2)[0]
                    mo = off + 8 + (2 if has_items else 0)
                    struct.pack_into("<4H", buf, mo, *self.moveset_at_level(sp, level))
                off += entry

    def remove_trade_evolutions(self):
        """Trade -> level 37; trade holding an item -> level up holding that item
        (day AND night); Karrablast/Shelmet-style trades -> level 37."""
        evo = self.rom.narc(PATH_EVOS)
        buf = self.rom.buf
        changed = []
        for sp in range(1, evo.count()):
            s, e = evo.abs_range(sp)
            n = (e - s) // 6
            slots = [list(struct.unpack_from("<HHH", buf, s + k * 6)) for k in range(n)]
            dirty = False
            for k, (m, p, t) in enumerate(slots):
                if m in (EVO_TRADE, EVO_TRADE_SPECIES):
                    slots[k] = [EVO_LEVEL, TRADE_EVO_LEVEL, t]
                    dirty = True
                    changed.append((sp, t, f"Lv {TRADE_EVO_LEVEL}"))
                elif m == EVO_TRADE_ITEM:
                    slots[k] = [EVO_HOLD_ITEM_DAY, p, t]
                    free = next((j for j, x in enumerate(slots) if x[0] == 0), None)
                    if free is not None:
                        slots[free] = [EVO_HOLD_ITEM_NIGHT, p, t]
                    dirty = True
                    changed.append((sp, t, f"level up holding item {p}"))
            if dirty:
                for k, x in enumerate(slots):
                    struct.pack_into("<HHH", buf, s + k * 6, *x)
        self.summary["trade_evos"] = changed

    # ---- grottos / statics / catch rate / trainer difficulty ----
    def randomize_grottos(self):
        """Every Hidden Grotto Pokemon (both game-version blocks, all rarities)
        becomes random; levels and gender ratios are kept, forme reset."""
        rng = self.rng("grottos")
        hh = self.rom.narc(PATH_GROTTOS)
        buf, pool = self.rom.buf, self.valid_species()
        for i in range(hh.count()):
            base, end = hh.abs_range(i)
            for ver in range(2):
                for rs in range(3):
                    o = base + ver * GROTTO_VERSION_LEN + rs * GROTTO_RARITY_LEN
                    if o + 24 > end:
                        continue
                    for g in range(4):
                        orig = struct.unpack_from("<H", buf, o + g * 2)[0]
                        if orig:
                            struct.pack_into("<H", buf, o + g * 2, self.pick(rng, orig, pool))
                            buf[o + 20 + g] = 0  # forme

    def find_static_encounters(self):
        """(file, abs offset, species, kind) for every literal static battle and
        gift Pokemon in the field scripts. kind is 'battle' or 'gift'."""
        sc = self.rom.narc(PATH_SCRIPTS)
        valid = set(self.valid_species())
        hits = []
        for f in range(sc.count()):
            s, _ = sc.abs_range(f)
            b = sc.read(f)
            for m in SCRIPT_BATTLE.finditer(b):
                sp, lv = struct.unpack("<HH", m.group(1) + m.group(2))
                if sp in valid and 2 <= lv <= 100:
                    hits.append((f, s + m.start() + 2, sp, "battle"))
            for m in SCRIPT_GIFT.finditer(b):
                sp, fm, lv = struct.unpack("<HHH", m.group(2) + m.group(3) + m.group(4))
                if sp in valid and fm < 32 and 1 <= lv <= 100:
                    hits.append((f, s + m.start() + 4, sp, "gift"))
        return hits

    def randomize_statics(self):
        """Static battles (legendaries etc.), gift Pokemon and in-game trades.
        Each original species maps to one new species (no two statics share a
        replacement), so repeat encounters stay consistent; their cries in the
        same scripts are updated too."""
        rng = self.rng("statics")
        buf, pool = self.rom.buf, self.valid_species()
        hits = self.find_static_encounters()
        mapping, used = {}, set()
        for sp in sorted({h[2] for h in hits}):
            if self.s.power == POWER_OFF:
                free = [p for p in pool if p not in used] or pool
                new = rng.choice(free)
            else:
                new = self.pick(rng, sp, pool, exclude=frozenset(used))
            mapping[sp] = new
            used.add(new)
        sc = self.rom.narc(PATH_SCRIPTS)
        for f, o, sp, kind in hits:
            struct.pack_into("<H", buf, o, mapping[sp])
            if kind == "gift":
                struct.pack_into("<H", buf, o + 2, 0)  # forme
        for f in sorted({h[0] for h in hits}):  # cries in the same scripts
            s, e = sc.abs_range(f)
            for sp in {h[2] for h in hits if h[0] == f}:
                needle = SCRIPT_CRY + struct.pack("<H", sp) + b"\x00\x00"
                p = buf.find(needle, s, e)
                while p != -1:
                    struct.pack_into("<H", buf, p + 2, mapping[sp])
                    p = buf.find(needle, p + 6, e)
        self.summary["statics"] = sorted(mapping.items())
        # in-game trades: the Pokemon they give you
        trng = self.rng("trades")
        tr = self.rom.narc(PATH_TRADES)
        for i in range(tr.count()):
            s, e = tr.abs_range(i)
            if e - s < 0x60:
                continue
            orig = struct.unpack_from("<I", buf, s + 4)[0]
            if orig in set(pool):
                struct.pack_into("<I", buf, s + 4, self.pick(trng, orig, pool))
                struct.pack_into("<I", buf, s + 8, 0)  # forme

    def apply_catch_rate(self):
        minimum = CATCH_MINIMUMS[self.s.catch_min]
        pers = self.rom.narc(PATH_PERSONAL)
        buf = self.rom.buf
        for i in range(1, pers.count()):
            s, _ = pers.abs_range(i)
            buf[s + 0x08] = max(buf[s + 0x08], minimum)

    def trainer_difficulty(self):
        """Level boost (%) and 'fully evolved from level N' for every trainer
        Pokemon. Pokemon whose species changed (from any option) get their
        natural moveset at their final level; untouched ones keep scripted moves."""
        rng = self.rng("trainer_difficulty")
        pct = TRAINER_LEVEL_PCTS[self.s.trainer_level]
        evo_lv = FORCE_EVOLVE_LEVELS[self.s.force_evolve]
        tdata = self.rom.narc(PATH_TRAINERS)
        tpoke = self.rom.narc(PATH_TRPARTY)
        buf, orig_party = self.rom.buf, self._orig_trparty
        final_of = {}
        for i in range(1, tdata.count()):
            td = tdata.read(i)
            if len(td) < 4:
                continue
            flags, num = td[0], td[3]
            has_items, has_moves = bool(flags & 0x02), bool(flags & 0x01)
            entry = 8 + (2 if has_items else 0) + (8 if has_moves else 0)
            base, pend = tpoke.abs_range(i)
            ob = orig_party[i]
            for k in range(num):
                off = base + k * entry
                if off + entry > pend or k * entry + 8 > len(ob):
                    break
                level = struct.unpack_from("<H", buf, off + 2)[0]
                if pct and level <= 100:
                    level = min(100, round(level * (100 + pct) / 100))
                    struct.pack_into("<H", buf, off + 2, level)
                sp = struct.unpack_from("<H", buf, off + 4)[0]
                if evo_lv and level >= evo_lv:
                    if sp not in final_of:
                        final_of[sp] = self.evolution_chain(sp, rng)[-1]
                    if final_of[sp] != sp:
                        sp = final_of[sp]
                        struct.pack_into("<HH", buf, off + 4, sp, 0)
                orig = struct.unpack_from("<H", ob, k * entry + 4)[0]
                if has_moves and (self.s.trainers or sp != orig):
                    mo = off + 8 + (2 if has_items else 0)
                    struct.pack_into("<4H", buf, mo, *self.moveset_at_level(sp, level))

    def rival_carries_starter(self):
        """Every trainer Pokemon that was originally from one of the three Unova
        starter lines becomes the matching random starter's line, at the same
        evolution stage. The rival battles exist in 3 versions (one per player
        choice), so the rival always has one of the starters you didn't pick and
        evolves it on the original schedule. Runs last; other passes are unaffected."""
        if "starters" not in self.summary:
            return
        rng = self.rng("rival_starter")
        stage_of = {}  # original species -> (starter slot, stage)
        new_chains = []
        for slot, (orig, new) in enumerate(zip(self.summary["orig_starters"], self.summary["starters"])):
            for stage, sp in enumerate(self.evolution_chain(orig)):
                stage_of[sp] = (slot, stage)
            new_chains.append(self.evolution_chain(new, rng))
        self.summary["rival_chains"] = new_chains
        tdata = self.rom.narc(PATH_TRAINERS)
        tpoke = self.rom.narc(PATH_TRPARTY)
        orig_party = self._orig_trparty
        buf = self.rom.buf
        changed = 0
        for i in range(1, tdata.count()):
            td = tdata.read(i)
            if len(td) < 4:
                continue
            flags, num = td[0], td[3]
            has_items, has_moves = bool(flags & 0x02), bool(flags & 0x01)
            entry = 8 + (2 if has_items else 0) + (8 if has_moves else 0)
            base, pend = tpoke.abs_range(i)
            ob = orig_party[i]
            for k in range(num):
                off = base + k * entry
                if off + entry > pend or k * entry + 8 > len(ob):
                    break
                orig = struct.unpack_from("<H", ob, k * entry + 4)[0] & 0x7FF
                if orig not in stage_of:
                    continue
                slot, stage = stage_of[orig]
                chain = new_chains[slot]
                sp = chain[min(stage, len(chain) - 1)]
                struct.pack_into("<HH", buf, off + 4, sp, 0)
                if has_moves:
                    level = struct.unpack_from("<H", buf, off + 2)[0]
                    mo = off + 8 + (2 if has_items else 0)
                    struct.pack_into("<4H", buf, mo, *self.moveset_at_level(sp, level))
                changed += 1
        self.summary["rival_changed"] = changed

    # ---- driver ----
    def run(self, progress=lambda msg: None):
        s = self.s
        difficulty = bool(s.trainer_level or s.force_evolve)
        if s.rival_starter or difficulty:  # remember original teams first
            self._orig_trparty = self.rom.narc(PATH_TRPARTY).files()
        steps = [
            (s.abilities, "Randomizing abilities", self.randomize_abilities),
            (bool(s.catch_min), "Raising catch rates", self.apply_catch_rate),
            (s.trade_evos, "Removing trade evolutions", self.remove_trade_evolutions),
            (s.tm_compat, "Randomizing TM compatibility", self.randomize_tm_compat),
            (s.tm_moves, "Randomizing TM moves", self.randomize_tm_moves),
            (s.wild, "Randomizing wild encounters", self.randomize_wild),
            (s.grottos, "Randomizing Hidden Grottos", self.randomize_grottos),
            (s.statics, "Randomizing static, gift & trade Pokemon", self.randomize_statics),
            (s.starters, "Randomizing starters", self.randomize_starters),
            (s.trainers, "Randomizing trainers", self.randomize_trainers),
            (s.rival_starter and s.starters, "Giving the rival your starters' lines",
             self.rival_carries_starter),
            (difficulty, "Applying trainer difficulty", self.trainer_difficulty),
        ]
        for enabled, msg, fn in steps:
            if enabled:
                progress(msg + "...")
                fn()

    # ---- spoiler log ----
    def spoiler_log(self, code, out_crc=None) -> str:
        L = [f"Boundless Black 2 Randomizer v{__version__} - spoiler log",
             f"Share code: {code}",
             f"Power scaling: {POWER_LABELS[self.s.power]}",
             f"Min catch rate: {CATCH_LABELS[self.s.catch_min]} | Trainer levels: "
             f"{TRAINER_LEVEL_LABELS[self.s.trainer_level]} | Fully evolved trainers: "
             f"{FORCE_EVOLVE_LABELS[self.s.force_evolve]}",
             f"Base ROM fingerprint: {self.rom.input_crc32:08X}"]
        if out_crc is not None:
            L.append(f"Output ROM fingerprint: {out_crc:08X}")
        L.append("")
        if "starters" in self.summary:
            L.append("== Starters ==")
            for slot, sp in zip(STARTER_SLOTS, self.summary["starters"]):
                L.append(f"  {slot}: {self.sname(sp)}")
            L.append("")
        if self.summary.get("trade_evos"):
            items = self._find_bank(lambda n: len(n) > 600 and "Master Ball" in n and "Potion" in n)
            L.append("== Trade evolutions (no trade needed) ==")
            for sp, t, how in self.summary["trade_evos"]:
                if how.startswith("level up holding item"):
                    it = int(how.rsplit(" ", 1)[1])
                    how = f"level up holding {items[it] if it < len(items) else it}"
                L.append(f"  {self.sname(sp)} -> {self.sname(t)}: {how}")
            L.append("")
        if "statics" in self.summary:
            L.append("== Static encounters & gifts (original -> new) ==")
            for a, b in self.summary["statics"]:
                L.append(f"  {self.sname(a)} -> {self.sname(b)}")
            L.append("")
        if "rival_chains" in self.summary:
            L.append("== Rival carries starter (trainers that had a Unova starter use these lines) ==")
            for slot, chain in zip(STARTER_SLOTS, self.summary["rival_chains"]):
                L.append(f"  {slot} line: " + " -> ".join(self.sname(x) for x in chain))
            L.append(f"  ({self.summary.get('rival_changed', 0)} trainer Pokemon updated)")
            L.append("")
        if self.s.tm_moves:
            md = self.rom.narc(PATH_MOVEDATA)
            tms, _ = self.read_tms()
            L.append("== TMs ==")
            for k, mv in enumerate(tms):
                typ = md.read(mv)[0] if mv < md.count() else 0
                tname = TYPE_NAMES[typ] if typ < len(TYPE_NAMES) else str(typ)
                L.append(f"  TM{k + 1:02d}: {self.mname(mv)} ({tname})")
            L.append("")
        L.append("== Wild encounters (by area file) ==")
        enc = self.rom.narc(PATH_WILD)
        buf = self.rom.buf
        for i in range(enc.count()):
            base, _ = enc.abs_range(i)
            if enc.size(i) < WILD_SEASON_LEN:
                continue
            block, o = [], base + 8
            for ti, amt in enumerate(WILD_SLOT_AMOUNTS):
                if buf[base + ti]:
                    seen = {}
                    for k in range(amt):
                        so = o + k * 4
                        sp = struct.unpack_from("<H", buf, so)[0] & 0x7FF
                        seen[(sp, buf[so + 2], buf[so + 3])] = None
                    mons = ", ".join(f"{self.sname(sp)} L{lo}" + (f"-{hi}" if hi != lo else "")
                                     for sp, lo, hi in seen)
                    block.append(f"    {WILD_TYPE_NAMES[ti]}: {mons}")
                o += amt * 4
            if block:
                L.append(f"  Area #{i}")
                L.extend(block)
        return "\n".join(L) + "\n"


def randomize_file(in_path, out_path, settings: Settings, log_path=None,
                   progress=lambda msg: None):
    """Full pipeline used by both the GUI and the CLI. Returns a result dict."""
    progress("Loading ROM...")
    rom = Rom(in_path)
    if rom.gamecode != GAMECODE:
        raise RomError(f"This is not Boundless Black 2 (game code {rom.gamecode!r}, "
                       f"expected {GAMECODE!r}). Use your patched Boundless Black 2 ROM.")
    r = Randomizer(rom, settings)
    r.run(progress)
    code = settings.to_code(rom.input_crc32)
    progress("Saving ROM...")
    out_crc = rom.save(out_path)
    if log_path:
        progress("Writing spoiler log...")
        with open(log_path, "w", encoding="utf-8") as f:
            f.write(r.spoiler_log(code, out_crc))
    return {"code": code, "input_crc": rom.input_crc32, "output_crc": out_crc,
            "starters": [r.sname(sp) for sp in r.summary.get("starters", [])]}
