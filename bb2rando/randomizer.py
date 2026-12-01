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

__version__ = "1.0.0"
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

OFF_ABILITIES = (0x18, 0x19, 0x1A)   # personal: ability 1, ability 2, hidden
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

    _FLAG_ORDER = ("wild", "starters", "starters_any", "trainers",
                   "abilities", "tm_moves", "tm_compat")

    def flags(self) -> int:
        return sum(1 << i for i, n in enumerate(self._FLAG_ORDER) if getattr(self, n))

    def to_code(self, rom_crc=None) -> str:
        code = f"BB2R1-{self.seed}-{self.flags():02X}"
        if rom_crc is not None:
            code += f"-{rom_crc:08X}"
        return code

    @classmethod
    def from_code(cls, code: str):
        """Parse a share code. Returns (Settings, rom_crc_or_None)."""
        m = re.fullmatch(r"\s*BB2R1-(\d+)-([0-9A-Fa-f]+)(?:-([0-9A-Fa-f]{8}))?\s*", code)
        if not m:
            raise ValueError("That doesn't look like a BB2 randomizer share code.")
        s = cls(seed=int(m.group(1)))
        fl = int(m.group(2), 16)
        for i, n in enumerate(cls._FLAG_ORDER):
            setattr(s, n, bool(fl & (1 << i)))
        crc = int(m.group(3), 16) if m.group(3) else None
        return s, crc


def new_seed() -> int:
    return random.SystemRandom().randrange(1, 10**9)


# ---------------- randomizer ----------------
class Randomizer:
    def __init__(self, rom: Rom, settings: Settings):
        self.rom = rom
        self.s = settings
        self.summary = {}
        self._names = self._moves = self._valid = None
        self._learn = {}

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
        evo = self.rom.narc(PATH_EVOS)
        targets = {}
        for sp in range(1, evo.count()):
            b = evo.read(sp)
            targets[sp] = [struct.unpack_from("<HHH", b, k * 6)[2]
                           for k in range(len(b) // 6)
                           if struct.unpack_from("<H", b, k * 6)[0]]
        return targets

    # ---- passes ----
    def randomize_abilities(self):
        rng = self.rng("abilities")
        pers = self.rom.narc(PATH_PERSONAL)
        buf = self.rom.buf
        pool = set()
        for i in range(1, pers.count()):
            s, _ = pers.abs_range(i)
            pool.update(buf[s + o] for o in OFF_ABILITIES if buf[s + o])
        pool = sorted(pool)
        for i in range(1, pers.count()):
            s, _ = pers.abs_range(i)
            for o in OFF_ABILITIES:
                if buf[s + o]:  # keep empty slots empty
                    buf[s + o] = rng.choice(pool)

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
                        struct.pack_into("<H", buf, o + k * 4, rng.choice(pool))  # forme 0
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
        new = rng.sample(pool, 3)
        buf = self.rom.buf
        for sp, offs in zip(new, self._starter_offsets()):
            for o in offs:
                struct.pack_into("<H", buf, o, sp)
        # cries on the selection screen
        ov = self.rom.overlay(STARTER_CRY_OVERLAY)
        p = ov.find(STARTER_CRY_PREFIX)
        if p >= 0:
            for k, sp in enumerate(new):
                struct.pack_into("<H", ov, p + len(STARTER_CRY_PREFIX) + k * 2, sp)
        # sprites on the selection screen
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
                sp = rng.choice(pool)
                struct.pack_into("<HH", buf, off + 4, sp, 0)  # species, forme 0
                if has_moves:
                    level = struct.unpack_from("<H", buf, off + 2)[0]
                    mo = off + 8 + (2 if has_items else 0)
                    struct.pack_into("<4H", buf, mo, *self.moveset_at_level(sp, level))
                off += entry

    # ---- driver ----
    def run(self, progress=lambda msg: None):
        s = self.s
        steps = [
            (s.abilities, "Randomizing abilities", self.randomize_abilities),
            (s.tm_compat, "Randomizing TM compatibility", self.randomize_tm_compat),
            (s.tm_moves, "Randomizing TM moves", self.randomize_tm_moves),
            (s.wild, "Randomizing wild encounters", self.randomize_wild),
            (s.starters, "Randomizing starters", self.randomize_starters),
            (s.trainers, "Randomizing trainers", self.randomize_trainers),
        ]
        for enabled, msg, fn in steps:
            if enabled:
                progress(msg + "...")
                fn()

    # ---- spoiler log ----
    def spoiler_log(self, code, out_crc=None) -> str:
        L = [f"Boundless Black 2 Randomizer v{__version__} - spoiler log",
             f"Share code: {code}",
             f"Base ROM fingerprint: {self.rom.input_crc32:08X}"]
        if out_crc is not None:
            L.append(f"Output ROM fingerprint: {out_crc:08X}")
        L.append("")
        if "starters" in self.summary:
            L.append("== Starters ==")
            for slot, sp in zip(STARTER_SLOTS, self.summary["starters"]):
                L.append(f"  {slot}: {self.sname(sp)}")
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
