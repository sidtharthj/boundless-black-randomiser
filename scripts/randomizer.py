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

# --- BW2 data file paths ---
PATH_PERSONAL = "/a/0/1/6"
PATH_MOVESETS = "/a/0/1/8"
PATH_EVOS     = "/a/0/1/9"
PATH_MOVEDATA = "/a/0/2/1"
PATH_TRAINERS = "/a/0/9/1"
PATH_TRPARTY  = "/a/0/9/2"
PATH_WILD     = "/a/1/2/7"   # BW2 WildPokemon (a/1/2/6 is MapFiles in BW2!)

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

    # ---- wild encounters ----
    def randomize_wild_encounters(self, stable_seasons=True):
        """Randomize every active encounter slot to a random species (1..1025),
        preserving levels and encounter rates. With stable_seasons, all 4 seasons
        of an area become identical (nuzlocke-friendly: a route always has the
        same table regardless of in-game season)."""
        enc = self.rom.narc(PATH_WILD)
        buf = self.rom.buf
        pool = list(range(1, NATIONAL_DEX_MAX + 1))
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
                         f"(seasons {'unified' if stable_seasons else 'independent'}).")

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

    rom.save(args.out)
    print(f"Seed: {seed}")
    for line in r.log:
        print("  " + line)
    print(f"Wrote {args.out} ({len(rom.buf)} bytes)")


if __name__ == "__main__":
    main()
