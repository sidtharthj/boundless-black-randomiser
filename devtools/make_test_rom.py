"""
Build a test ROM whose three starters are chosen species, so a Pokemon's
in-game data (e.g. its ability) can be checked seconds into a new game:
pick a starter -> open its summary.

Usage:
    python devtools/make_test_rom.py IN.nds OUT.nds [species ...]
Default species: 1072 1073 1084 (Iron Treads, Iron Bundle, Terapagos).
Use a fresh save (new game) with the test ROM; never your real playthrough.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bb2rando import lz                                   # noqa: E402
from bb2rando.rom import Rom                              # noqa: E402
from bb2rando.randomizer import (Randomizer, Settings,    # noqa: E402
                                 PATH_POKEGRA, PATH_STARTER_GFX)


def force_starters(rz, species):
    buf = rz.rom.buf
    offsets = rz._starter_offsets()
    pg = rz.rom.narc(PATH_POKEGRA)
    for sp in species:
        if rz._sprite_base(sp, pg) is None:
            raise SystemExit(f"species {sp} has no sprite set; pick another")
    for sp, offs in zip(species, offsets):
        for o in offs:
            struct.pack_into("<H", buf, o, sp)
    files = rz.rom.narc(PATH_STARTER_GFX).files()
    for k, sp in enumerate(species):
        base = rz._sprite_base(sp, pg)
        files[k * 2] = pg.read(base + 18)
        files[12 + k] = lz.lz_decompress(pg.read(base))
    rz.rom.write_narc(PATH_STARTER_GFX, files)


def main():
    args = sys.argv[1:]
    if len(args) < 2:
        print(__doc__)
        sys.exit(1)
    src, out = args[0], args[1]
    species = [int(a) for a in args[2:]] or [1072, 1073, 1084]
    if len(species) != 3:
        raise SystemExit("give exactly 3 species (one per Poke Ball)")
    rom = Rom(src)
    rz = Randomizer(rom, Settings())
    names = rz.species_names()
    force_starters(rz, species)
    rom.save(out)
    print("Wrote", out)
    print("Starters:", ", ".join(f"{sp} {names[sp].strip()}" for sp in species))


if __name__ == "__main__":
    main()
