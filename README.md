# Boundless Black Randomiser

A custom randomizer for the **Pokémon Boundless Black 2** ROM hack (NDS), built because
existing tools (Universal Pokémon Randomizer / ZX / FVX) cannot load it.

> **Bring your own ROM.** No copyrighted ROMs, patches, or extracted game data are included
> in this repository. You must supply your own legally-obtained `Boundless Black 2` ROM.

## Why existing randomizers fail

Boundless Black 2 is a heavily expanded hack of **Pokémon Black 2 (USA)**. It changes the
ROM's internal gamecode from `IREO` to `IMWE`, so the Universal Pokémon Randomizer refuses to
even load it. Spoofing the gamecode back to `IREO` gets it past the gate, but the randomizer
then **crashes**, because the hack expands every data table well beyond the vanilla limits
(the UPR hard-codes 649 Pokémon / 559 moves).

## Key finding: the hack is structurally vanilla Black 2

Unpacking both ROMs shows the per-entry data **formats are identical to vanilla BW2** — only
the entry *counts* grew:

| Data | Archive | Hack entries | Vanilla entries |
|---|---|---|---|
| Pokémon stats/abilities | `/a/0/1/6` | 1547 | 710 |
| Movesets | `/a/0/1/8` | 1547 | 709 |
| Evolutions | `/a/0/1/9` | 1547 | 709 |
| Move data | `/a/0/2/1` | 920 | 560 |
| Trainer data | `/a/0/9/1` | 1272 | 814 |
| Trainer teams | `/a/0/9/2` | 1325 | 814 |
| Wild encounters | `/a/1/2/6` | 881 | 616 |

Because randomizing a species ID / ability / TM-compat bit is always a **same-length** edit,
the randomizer patches bytes **in place** — no archive rebuilding, no ROM-filesystem
repacking, no offset recalculation. This keeps corruption risk minimal.

## Scope

Randomizes (planned):

- **Wild encounters** — each area gets random species (core of a nuzlocke/soullink)
- **Starters**
- **Trainers** — gym leaders and trainers get randomized teams
- **Abilities**
- **TMs** — which move each TM teaches + TM/HM compatibility

Deliberately **not** randomized: level-up movesets.

## Build roadmap

- **M1** — core in-place NARC editor + wild encounters + abilities + TM compatibility
- **M2** — trainers (variable-length team format)
- **M3** — starters + which-move-each-TM-teaches (live in the compressed arm9 binary)

## Phase 2 (later)

A 3-player **soullink tracker** (in the spirit of linkcable.app): shared, real-time party /
encounter / death sync so three people can run the same randomized seed together.

## Layout

```
scripts/        the randomizer and ROM tooling (Python 3)
  nds.py        NDS filesystem reader (header -> FNT -> FAT)
  spoof_gamecode.py   gamecode-swap experiment (IMWE <-> IREO)
```

(ROMs, emulators, downloaded tools, and extracted game data are git-ignored.)
