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
PATH_WILD     = "/a/1/2/6"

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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inp"); ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--abilities", action="store_true")
    args = ap.parse_args()

    seed = args.seed if args.seed is not None else random.randrange(2**31)
    rng = random.Random(seed)

    rom = Rom(args.inp)
    print(f"Loaded {os.path.basename(args.inp)}  title={rom.title!r} gamecode={rom.gamecode!r}")
    r = Randomizer(rom, rng)

    if args.abilities:
        r.randomize_abilities()

    rom.save(args.out)
    print(f"Seed: {seed}")
    for line in r.log:
        print("  " + line)
    print(f"Wrote {args.out} ({len(rom.buf)} bytes)")


if __name__ == "__main__":
    main()
