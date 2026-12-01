"""
Boundless Black 2 randomizer — core + randomization passes.

Design principle: every edit is the SAME length as what it replaces (a species
id, an ability byte, a compat bit), so we patch the ROM *in place* — no NARC
rebuild, no NDS filesystem repack, no offset recalculation. Minimal corruption
risk.

Usage:
  python randomizer.py <in.nds> <out.nds> [--seed N] [--abilities]
"""
import sys, struct, random, argparse, importlib.util, os

def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

_here = os.path.dirname(os.path.abspath(__file__))
nds = _load("nds", os.path.join(_here, "nds.py"))
narc = _load("narc", os.path.join(_here, "narc.py"))
gen5text = _load("gen5text", os.path.join(_here, "gen5text.py"))

# --- BW2 data file paths ---
PATH_PERSONAL = "/a/0/1/6"
PATH_MOVESETS = "/a/0/1/8"
PATH_EVOS     = "/a/0/1/9"
PATH_MOVEDATA = "/a/0/2/1"
PATH_TRAINERS = "/a/0/9/1"
PATH_TRPARTY  = "/a/0/9/2"
PATH_WILD     = "/a/1/2/7"   # BW2 WildPokemon (a/1/2/6 is MapFiles in BW2!)
PATH_TEXT     = "/a/0/0/2"   # TextStrings NARC (holds the species-name bank)

# Species indices 650..709 in this hack are Pokestar Studios opponents/props,
# Eggs, and empty placeholders — NOT real Pokemon. We exclude them by NAME so
# the filter stays correct even if a future hack version shifts the indices.
_PROP_NAMES = {
    "egg", "bad egg", "ufo", "ufo 2", "brycen-man", "mt", "mt2", "transport",
    "giant ?", "giant ? 2", "humanoid", "monster", "f-00", "f-002", "spirit",
    "white door", "black door", "black belt", "smeargle 2",
}

def _is_real_species_name(nm: str) -> bool:
    nm = nm.strip()
    if not nm:
        return False
    low = nm.lower()
    # 'prop ...' and 'giant ...' prefixes cover the remaining Pokestar entries
    # (incl. 'Giant <glyph>'). We deliberately do NOT filter on digits or glyph
    # ranges: real names use both (Porygon2; Nidoran's gender symbols decode
    # into Gen5's enclosed-glyph font block).
    if low in _PROP_NAMES or low.startswith("prop ") or low.startswith("giant "):
        return False
    return True

# BW2 wild-encounter layout: a season block is 232 bytes:
#   [0..6] encounter rate per type, [7] pad, then 56 slots x 4 bytes.
# A slot is {u16 (species = low 11 bits, forme = high 5), u8 minLv, u8 maxLv}.
# Files are 232 bytes (1 season) or 928 bytes (4 seasons at 0/232/464/696).
WILD_SEASON_LEN = 232
WILD_SLOT_AMOUNTS = [12, 12, 12, 5, 5, 5, 5]  # per encounter type

# --- BW2 personal entry (0x4C bytes) offsets, validated on this ROM ---
OFF_ABILITY1 = 0x18
OFF_ABILITY2 = 0x19
OFF_ABILITY_HIDDEN = 0x1A

NATIONAL_DEX_MAX = 1025  # real species; indices above this are alternate forms


class Rom:
    def __init__(self, path):
        self.path = path
        with open(path, "rb") as f:
            self.buf = bytearray(f.read())
        # reuse the NDS reader for FNT/FAT path resolution
        self._nds = nds.NDS(path)
        self.gamecode = self._nds.gamecode
        self.title = self._nds.title

    def narc_base(self, path):
        fid = self._nds.paths[path]
        s, _ = self._nds.fat[fid]
        return s

    def narc(self, path):
        return narc.Narc(bytes(self.buf), self.narc_base(path))

    def save(self, out):
        with open(out, "wb") as f:
            f.write(self.buf)


class Randomizer:
    def __init__(self, rom: Rom, rng: random.Random):
        self.rom = rom
        self.rng = rng
        self.log = []
        self._names = None
        self._valid = None

    # ---- species name table / valid-species list ----
    def species_names(self):
        """Locate and decode the full species-name bank in the TextStrings NARC.
        Found by content (anchor names at fixed indices) so it survives the
        hack's bank-index shifts."""
        if self._names is not None:
            return self._names
        text = self.rom.narc(PATH_TEXT)
        best = None
        for f in range(text.count()):
            try:
                names = gen5text.read_texts(text.read(f))
            except Exception:
                continue
            if (len(names) > 700
                    and names[1].strip().lower() == "bulbasaur"
                    and names[4].strip().lower() == "charmander"):
                if best is None or len(names) > len(best):
                    best = names
        if best is None:
            raise RuntimeError("could not locate species-name bank")
        self._names = best
        return best

    def valid_species(self):
        """List of species indices that are real, catchable Pokemon (excludes
        Pokestar props, Eggs, and empty placeholders)."""
        if self._valid is not None:
            return self._valid
        names = self.species_names()
        self._valid = [i for i in range(1, len(names))
                       if _is_real_species_name(names[i])]
        return self._valid

    # ---- abilities ----
    def randomize_abilities(self):
        pers = self.rom.narc(PATH_PERSONAL)
        n = pers.count()
        # Build a pool of ability ids the game actually uses (guarantees valid picks).
        pool = set()
        for i in range(1, n):
            s, _ = pers.abs_range(i)
            for off in (OFF_ABILITY1, OFF_ABILITY2, OFF_ABILITY_HIDDEN):
                a = self.rom.buf[s + off]
                if a != 0:
                    pool.add(a)
        pool = sorted(pool)
        if not pool:
            raise RuntimeError("no abilities found in personal data")
        changed = 0
        for i in range(1, n):
            s, _ = pers.abs_range(i)
            for off in (OFF_ABILITY1, OFF_ABILITY2, OFF_ABILITY_HIDDEN):
                if self.rom.buf[s + off] != 0:  # only replace slots that had an ability
                    self.rom.buf[s + off] = self.rng.choice(pool)
                    changed += 1
        self.log.append(f"Abilities: {n-1} species, pool of {len(pool)} abilities, "
                         f"{changed} ability slots randomized.")

    # ---- trainers ----
    def randomize_trainers(self):
        """Randomize every trainer Pokemon's species in place (offset +4 of each
        team entry), zeroing its forme. Levels, IVs, ability slot, held items and
        custom moves are preserved; trainers without custom moves get the new
        species' natural level-up moves automatically."""
        tdata = self.rom.narc(PATH_TRAINERS)   # /a/0/9/1, 20 bytes each
        tpoke = self.rom.narc(PATH_TRPARTY)    # /a/0/9/2, variable
        buf = self.rom.buf
        pool = self.valid_species()
        trainers = changed = 0
        for i in range(1, tdata.count()):
            td = tdata.read(i)
            if len(td) < 4:
                continue
            flags = td[0]
            num = td[3]
            entry = 8 + (2 if (flags & 0x02) else 0) + (8 if (flags & 0x01) else 0)
            pbase, pend = tpoke.abs_range(i)
            off = pbase
            for _ in range(num):
                if off + 8 > pend:
                    break  # safety: malformed/short entry
                sp = self.rng.choice(pool)
                buf[off + 4] = sp & 0xFF
                buf[off + 5] = (sp >> 8) & 0xFF
                buf[off + 6] = 0  # forme low
                buf[off + 7] = 0  # forme high
                changed += 1
                off += entry
            trainers += 1
        self.log.append(f"Trainers: {trainers} trainers, {changed} team members "
                        f"randomized from {len(pool)} species.")

    # ---- wild encounters ----
    def randomize_wild_encounters(self, stable_seasons=True):
        """Randomize every active encounter slot to a random species (1..1025),
        preserving levels and encounter rates. With stable_seasons, all 4 seasons
        of an area become identical (nuzlocke-friendly: a route always has the
        same table regardless of in-game season)."""
        enc = self.rom.narc(PATH_WILD)
        buf = self.rom.buf
        pool = self.valid_species()   # real species only (no Pokestar props)
        areas = slots_done = 0
        for i in range(enc.count()):
            base, _ = enc.abs_range(i)
            size = enc.size(i)
            nblocks = size // WILD_SEASON_LEN  # 1 or 4
            if nblocks == 0:
                continue
            # randomize season block 0
            self._randomize_wild_block(buf, base, pool)
            slots_done += 1
            if stable_seasons and nblocks == 4:
                for b in range(1, 4):
                    off = base + b * WILD_SEASON_LEN
                    buf[off:off + WILD_SEASON_LEN] = buf[base:base + WILD_SEASON_LEN]
            elif nblocks == 4:
                for b in range(1, 4):
                    self._randomize_wild_block(buf, base + b * WILD_SEASON_LEN, pool)
            areas += 1
        self.log.append(f"Wild encounters: {areas} area files randomized "
                         f"from {len(pool)} real species "
                         f"(seasons {'unified' if stable_seasons else 'independent'}).")

    WILD_TYPE_NAMES = ["Grass/Cave", "Doubles Grass", "Shaking Spots", "Surfing",
                       "Surfing Spots", "Fishing", "Fishing Spots"]

    def write_wild_log(self, path):
        """Dump the (current) wild encounter tables to a readable spoiler file,
        one block per area (season 0), species shown by name."""
        enc = self.rom.narc(PATH_WILD)
        buf = self.rom.buf
        names = self.species_names()
        def nm(sp):
            return names[sp] if 0 <= sp < len(names) and names[sp].strip() else f"#{sp}"
        lines = ["Boundless Black 2 - wild encounter tables (randomized)\n"]
        for i in range(enc.count()):
            base, _ = enc.abs_range(i)
            if enc.size(i) < WILD_SEASON_LEN:
                continue
            block = []
            o = base + 8
            for ti, amt in enumerate(WILD_SLOT_AMOUNTS):
                rate = buf[base + ti]
                if rate != 0:
                    seen = {}
                    for s in range(amt):
                        so = o + s * 4
                        sp = struct.unpack_from("<H", buf, so)[0] & 0x7FF
                        lo, hi = buf[so + 2], buf[so + 3]
                        key = (sp, lo, hi)
                        seen[key] = None
                    mons = ", ".join(f"{nm(sp)} L{lo}-{hi}" if lo != hi else f"{nm(sp)} L{lo}"
                                     for (sp, lo, hi) in seen)
                    block.append(f"    {self.WILD_TYPE_NAMES[ti]} (rate {rate}): {mons}")
                o += amt * 4
            if block:
                lines.append(f"Area file #{i}")
                lines.extend(block)
                lines.append("")
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        self.log.append(f"Wrote encounter spoiler log: {path}")

    def _randomize_wild_block(self, buf, boff, pool):
        o = boff + 8
        for ti, amt in enumerate(WILD_SLOT_AMOUNTS):
            if buf[boff + ti] != 0:  # only types that are actually used (rate > 0)
                for s in range(amt):
                    so = o + s * 4
                    sp = self.rng.choice(pool)   # forme bits (high 5) left at 0
                    buf[so] = sp & 0xFF
                    buf[so + 1] = (sp >> 8) & 0xFF
            o += amt * 4


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inp"); ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--abilities", action="store_true")
    ap.add_argument("--wild", action="store_true")
    ap.add_argument("--trainers", action="store_true")
    ap.add_argument("--log", metavar="PATH", default=None,
                    help="write a readable wild-encounter spoiler log")
    args = ap.parse_args()

    seed = args.seed if args.seed is not None else random.randrange(2**31)
    rng = random.Random(seed)

    rom = Rom(args.inp)
    print(f"Loaded {os.path.basename(args.inp)}  title={rom.title!r} gamecode={rom.gamecode!r}")
    r = Randomizer(rom, rng)

    if args.abilities:
        r.randomize_abilities()
    if args.wild:
        r.randomize_wild_encounters()
    if args.trainers:
        r.randomize_trainers()
    if args.log:
        r.write_wild_log(args.log)

    rom.save(args.out)
    print(f"Seed: {seed}")
    for line in r.log:
        print("  " + line)
    print(f"Wrote {args.out} ({len(rom.buf)} bytes)")


if __name__ == "__main__":
    main()
