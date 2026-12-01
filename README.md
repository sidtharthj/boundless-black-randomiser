# Boundless Black 2 Randomizer

A randomizer for **Pokémon Boundless Black 2** (the Nintendo DS ROM hack by magickappy). It's
built for Soul Link and Nuzlocke runs with friends.

It randomizes **wild encounters, starters, trainers, abilities and TMs**. It's a small
point-and-click app, and its **share codes** let everyone generate the *exact same*
randomized game.

> Existing randomizers (Universal Pokémon Randomizer / ZX / FVX) can't open Boundless Black 2:
> they crash on its expanded 1,025-Pokémon data. This one is made specifically for it.

---

## 1. Download

**Easiest (Windows, no installs):**
1. Go to the [**Releases page**](https://github.com/sidtharthj/boundless-black-randomiser/releases/latest).
2. Download **`BB2-Randomizer.exe`**.
3. Double-click it.
   - If Windows shows *"Windows protected your PC"*, click **More info → Run anyway**.
     The app isn't code-signed (that costs money), so Windows doesn't recognise it.

**Alternative (any OS with Python):**
1. Install [Python 3.9+](https://www.python.org/downloads/). On Windows, tick **"Add python.exe to PATH"**.
2. On this page click **Code → Download ZIP** and unzip it.
3. Double-click **`Start Randomizer.bat`** (Windows) or run `python BB2-Randomizer.pyw`.

## 2. What you need

- **A Boundless Black 2 ROM, v1.0.8.** This means a Pokémon Black 2 (USA) ROM patched with
  the Boundless Black 2 patch. ROMs are **not** included. Bring your own.
- **An emulator.** [melonDS](https://melonds.kuribo64.net/) is recommended. Keep it on the
  default **DS mode**.

## 3. Randomize your game

1. Open the app.
2. **1. Your Boundless Black 2 ROM → Browse…** and pick your `.nds`.
   It should say **"OK – Boundless Black 2 detected"**.
3. **2. What to randomize:** everything is on by default. Untick anything you don't want.
4. **3. Seed & share code:** leave it, or press **New seed** for a different game.
5. **4. Save randomized ROM as:** the default is next to your ROM. Tick **spoiler log** if
   you want a text file listing every route's Pokémon (it spoils the surprise!).
6. Press **Randomize!** When it finishes, a box shows your share code and ROM fingerprint.
7. Open the new `.nds` in melonDS and **start a new game**.

## 4. Playing a Soul Link together

Everyone needs the **same randomized game**. You don't have to send a 512 MB file around:

1. **One person** randomizes, then clicks **Copy** next to the share code
   (it looks like `BB2R1-123456789-7B-52C01A46`) and sends it in your group chat.
2. **Everyone else** opens the app and picks *their own* Boundless Black 2 ROM. Then they
   paste the code into **Share code**, click **Use pasted code**, and press **Randomize!**
3. **Compare the "ROM fingerprint"** shown at the end. If everyone's matches, you're all
   playing the identical game.
   - If the app warns **"Different base ROM"**, someone has a different Boundless Black 2
     file (wrong version, or a bad patch). Everyone must use the same patched v1.0.8 ROM.

Classic Soul Link rules: each route's first encounter is linked across all players. If one
linked Pokémon faints, its partners are gone too. Wild encounters use the same table in
every season, so a route never changes under you mid-run.

## 5. What gets randomized

| Option | What it does |
|---|---|
| **Wild encounters** | Every grass / cave / doubles / shaking / surf / fishing table gets random Pokémon from all 1,025 real species. Levels and encounter rates stay the same. |
| **Starters** | Three different random starters. By default they're unevolved Pokémon that can evolve, for a proper starter feel. Tick *"Starters can be ANY Pokémon"* for chaos. The pick screen shows the real sprite and plays the real cry. |
| **Trainers** | Every trainer, gym leader and rival Pokémon becomes random, at the same levels with the same held items. They use their new Pokémon's own level-up moves, not leftovers from the old one. |
| **Abilities** | Every Pokémon gets random abilities (a Pokémon with one ability still has one). |
| **TM moves** | Each of the 95 TMs teaches a random move (no duplicates, never Struggle or an HM move). The disc colour matches the new move's type. **HMs are never changed.** |
| **TM compatibility** | Shuffles which Pokémon can learn which TM. Each Pokémon still learns about as many TMs as before. **HM compatibility is untouched**, so you can always Surf, Cut, etc. |

**Not randomized:** level-up movesets, base stats, types, evolutions and items.

## 6. Known quirks

- **TM descriptions in the bag** still describe the original move. The TM's name and the move
  it actually teaches are correct.
- **The starter pick screen's text** still says Snivy / Tepig / Oshawott, but the sprite and
  cry are the real random starters. The spoiler log also says which ball is which:
  left = Grass ball, middle = Fire ball, right = Water ball.
- **Movesets come from the hack itself.** In Boundless Black 2, Gen 1–5 Pokémon use Gen-5-era
  learnsets and Gen 6–9 Pokémon use modern ones.
- Run melonDS in **DS mode** (the default), not DSi mode.

## 7. Troubleshooting

- **"Not Boundless Black 2"**: you picked plain Black 2 or an unpatched ROM. Patch it with
  Boundless Black 2 first.
- **"Different base ROM" warning**: see section 4. Everyone needs the same patched v1.0.8 file.
- **Antivirus flags the .exe**: this is a known false positive with PyInstaller apps. Use the
  Python route in section 1 instead.
- **`Start Randomizer.bat` says Python wasn't found**: install Python and tick "Add to PATH",
  or just use the `.exe`.
- **Game acts strange**: make sure you started a **new game** on the randomized ROM. Don't
  load a save from a different seed.

---

## For developers

### Command line

```
python -m bb2rando.cli "Boundless Black 2.nds" "randomized.nds" --code BB2R1-123456789-7B
python -m bb2rando.cli in.nds out.nds --seed 42 --no-abilities --any-starters --log spoiler.txt
BB2-Randomizer.exe --cli in.nds out.nds --code ...     # the exe works headless too
```

**Share code format:** `BB2R1-<seed>-<flags hex>[-<base ROM CRC32>]`. The flag bits are:
wild=1, starters=2, any-starters=4, trainers=8, abilities=16, tm_moves=32, tm_compat=64.
Each feature uses its own RNG seeded with `"<seed>:<feature>"`. That means the output is
byte-identical for the same base ROM and code, and toggling one feature doesn't change
the others.

### Layout

```
BB2-Randomizer.pyw     GUI entry point (double-click; also the exe entry)
Start Randomizer.bat   Windows launcher for the Python route
bb2rando/
  gui.py               tkinter app
  cli.py               command line
  randomizer.py        settings, share codes, all randomization passes, spoiler log
  rom.py               editable ROM image: in-place edits, file relocation, arm9/overlay handling
  nds.py               NDS header / FNT / FAT reader
  narc.py              NARC archive parse + build
  lz.py                LZ10 / LZ11 / BLZ (backward LZ) decompression
  gen5text.py          Gen 5 text decoder (species / move names)
devtools/
  verify.py            checks a randomized ROM against its base ROM
  spoof_gamecode.py    (historical) gamecode-swap experiment
.github/workflows/release.yml   builds the exe and publishes a Release on tags v*
```

### How it works

Boundless Black 2 keeps vanilla Black 2's file layout and data formats. It just has much
bigger tables: 1,547 Pokémon data entries, 920 moves, 1,272 trainers and 219 wild areas.
Most edits are therefore same-length byte swaps done in place. Anything that grows (the
decompressed arm9 and overlay 316, or the rebuilt starter-graphics archive) goes into the
ROM's free space, and the file table and header are re-pointed at it. The hack itself
relocates its arm9 the same way.

| Data | Location |
|---|---|
| Species / move names | text NARC `a/0/0/2` (found by content) |
| Base stats, abilities (0x18–0x1A), TM/HM bits (0x28, 13 bytes) | `a/0/1/6` |
| Learnsets / evolutions / move data | `a/0/1/8` / `a/0/1/9` / `a/0/2/1` |
| Wild encounters (232-byte season blocks) | `a/1/2/7` |
| Trainers / trainer teams | `a/0/9/1` / `a/0/9/2` |
| Starters (script 854), starter cries (overlay 316), starter sprites | `a/0/5/6`, overlay 316, `a/2/0/2` |
| TM table + TM disc palettes | arm9 (BLZ-compressed in the original) |

Species 650–709 are Pokéstar Studios props, Eggs and placeholders. They are excluded by name.

### Verify a build

```
python devtools/verify.py "base.nds" "randomized.nds" BB2R1-123456789-7B
```

This checks the header CRC, that no files overlap, and that nothing changed except the
intended data. It also checks every pass's invariants: valid species, preserved levels,
untouched HMs, natural trainer movesets and so on.

### Releasing a new exe

```
git tag v1.0.1
git push origin v1.0.1
```

GitHub Actions builds `BB2-Randomizer.exe` and attaches it to the release.

## Credits & license

- **Boundless Black 2** by magickappy.
- File-format knowledge and the Gen 5 text decoder are ported from the
  [Universal Pokémon Randomizer ZX](https://github.com/Ajarmar/universal-pokemon-randomizer-zx)
  (GPL-3.0). BLZ decoding follows CUE's DS compression tools.
- This project is licensed under the **GNU GPL v3.0** (see `LICENSE`).
- Pokémon is © Nintendo / Game Freak / The Pokémon Company. No ROMs or game data are
  distributed here.
