"""
Command-line interface.

  python -m bb2rando.cli <in.nds> <out.nds> [--code BB2R1-...] [--seed N]
                         [--no-wild] [--no-starters] [--any-starters]
                         [--no-trainers] [--no-abilities] [--no-tm-moves]
                         [--no-tm-compat] [--power off|strict|lenient]
                         [--log spoiler.txt]
"""
import argparse
import sys

from .randomizer import Settings, new_seed, randomize_file, __version__


def main(argv=None):
    ap = argparse.ArgumentParser(prog="bb2rando",
                                 description="Boundless Black 2 randomizer")
    ap.add_argument("input", help="your Boundless Black 2 .nds")
    ap.add_argument("output", help="where to write the randomized .nds")
    ap.add_argument("--code", help="share code (overrides seed/options)")
    ap.add_argument("--seed", type=int)
    for name in ("wild", "starters", "trainers", "abilities", "tm-moves", "tm-compat"):
        ap.add_argument(f"--no-{name}", action="store_true")
    ap.add_argument("--any-starters", action="store_true",
                    help="starters can be any Pokemon (default: unevolved ones that evolve)")
    ap.add_argument("--rival-starter", action="store_true",
                    help="rival keeps & evolves a starter (lines of your random starters)")
    ap.add_argument("--power", choices=["off", "strict", "lenient"], default="off",
                    help="power scaling: strict = same base stat total, lenient = +/-10; "
                         "Legendary/Mythical only roll into their own class")
    ap.add_argument("--log", help="write a spoiler log to this path")
    ap.add_argument("--version", action="version", version=__version__)
    a = ap.parse_args(argv)

    if a.code:
        s, _ = Settings.from_code(a.code)
    else:
        s = Settings(seed=a.seed if a.seed is not None else new_seed(),
                     wild=not a.no_wild, starters=not a.no_starters,
                     starters_any=a.any_starters, trainers=not a.no_trainers,
                     abilities=not a.no_abilities, tm_moves=not a.no_tm_moves,
                     tm_compat=not a.no_tm_compat,
                     power={"off": 0, "strict": 1, "lenient": 2}[a.power],
                     rival_starter=a.rival_starter)
    res = randomize_file(a.input, a.output, s, a.log, progress=lambda m: print(m, flush=True))
    print(f"Done: {a.output}")
    print(f"Share code:         {res['code']}")
    print(f"Output fingerprint: {res['output_crc']:08X}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
