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
   Pick a **Power scaling** setting if you want replacements to be about as strong as
   the Pokémon they replace (see section 5).
4. **3. Seed & share code:** leave it, or press **New seed** for a different game.
5. **4. Save randomized ROM as:** the default is next to your ROM. Tick **spoiler log** if
   you want a text file listing every route's Pokémon (it spoils the surprise!).
6. Press **Randomize!** When it finishes, a box shows your share code and ROM fingerprint.
7. Open the new `.nds` in melonDS and **start a new game**.

## 4. Playing a Soul Link together

### What the seed and share code actually do

- **Seed:** the number that drives all the randomness. The same seed with the same
  options and the same base ROM always makes the exact same game.
- **Share code** (e.g. `BB2R7-123456789-100E7B-52C01A46`): your seed, the options you ticked
  and your base ROM's fingerprint, packed into one line. Pasting someone's code copies
  their exact setup. In the app, the **"What does this mean?"** button explains this too.

| ✅ The SAME for everyone using the code | 🎲 DIFFERENT for each player (rolled by the game while you play) |
|---|---|
| The 3 starters (same Pokémon in the same ball) | Which Pokémon you actually run into first on a route |
| Which Pokémon *can* appear on each route, and their levels | Natures, IVs, gender, shininess |
| Every trainer's, gym leader's and rival's team and moves | Which of its abilities a wild Pokémon has |
| Every species' abilities | Everything else decided during battles |
| The move each TM teaches, and who can learn which TM | |
| Grotto, static, gift and trade Pokémon, catch rates, trainer levels | |

So if Tepig's ball becomes Jumpluff, it's Jumpluff for all of you. On a route, though,
you all share the same *list* of possible Pokémon, and who you meet first is luck. That's
normal for a Soul Link, because you link catches by **route**, not by species.

### Generating the same game

You don't have to send a 512 MB file around:

1. **One person** randomizes, then clicks **Copy** next to the share code and sends it in
   your group chat.
2. **Everyone else** opens the app and picks *their own* Boundless Black 2 ROM. Then they
   paste the code into **Share code**, click **Use pasted code**, and press **Randomize!**
3. **Compare the "ROM fingerprint"** shown at the end. If everyone's matches, you're all
   playing the identical game.
   - If the app warns **"Different base ROM"**, someone has a different Boundless Black 2
     file (wrong version, or a bad patch). Everyone must use the same patched v1.0.8 ROM.
   - Everyone should use the **same version of this app**. Codes starting with `BB2R7`
     need v1.7.0 or newer, and older versions refuse them rather than making a different game.

Classic Soul Link rules: each route's first encounter is linked across all players. If one
linked Pokémon faints, its partners are gone too. Wild encounters use the same table in
every season, so a route never changes under you mid-run.

### Soul Link tracker (one person hosts, everyone uses a link)

A shared web page for your run. It's **spoiler-free**: it never shows which Pokémon a route
can give you. Everything is read from the `.sav` files you upload:

- **Everyone's party**, with a red warning when a Pokémon is **over the level cap**. The
  caps follow Boundless Black 2's **Challenge mode** (15 → 21 → 29 → 35 → 40 → 47 → 57 → 61
  → 78, no cap after the Champion): each one is the next Gym Leader's strongest Pokémon,
  picked from your badge count.
- **The route board** lists the routes you can **reach at your current progress** (by
  badge count) that **still need an encounter** from someone. Once everyone has caught
  something on a route, or the route has failed, it leaves the board.
- **Click any Pokémon**, in a party or a box, to see **where it was caught** and what it's
  linked to in everyone else's game.
- **📦 Boxes**: everyone's PC boxes.
- **✝ Graveyard**: all players' dead Pokémon side by side. A Pokémon is dead if it's in
  your **death box** or you released it. The death box is a box named **GRAVE** (the name
  can be changed in Settings). If you don't have one, **your last PC box** is the death
  box. When one Pokémon in a link dies, the whole link dies and its partners get flagged:
  *"Its link from Route 19 is dead. Release it or box it for good."*
- **Rule checks**: linked partners must be in the party together, and a route that
  someone failed fails for everyone.
- **Run number** in the top right, next to **⚙ Settings** and **↻ New run**, with a
  *Past runs* history.
- **Reset** (**⚙ Settings → Danger zone**) puts the run back to #1 and clears every save,
  link, death and the *Past runs* history, keeping only the player names and death-box
  name. It's the way back from a test run, since **New run** only ever counts up.

In-game trades don't count as encounters. A traded Pokémon shows in your party but isn't
linked to anything.

**Hosting it (the host needs Python 3):**

1. Double-click **`Start Tracker.bat`** in the project folder (the tracker's code is in
   the `tracker` folder next to it). The first time, it asks you to pick the
   **randomized ROM everyone is playing** and a **room password**, then remembers both.
   It prints `Soul Link tracker running: http://localhost:8765`.
2. Make a public link to port **8765**. Any one of these works:
   - **Antigravity or VS Code:** open any folder, open the **Ports** tab in the bottom
     panel (or run *Ports: Focus on Ports View* from the command palette), click
     **Forward a Port** and enter **8765**. Sign in with GitHub if asked. Right-click the
     port, choose **Port Visibility → Public**, and copy the **Forwarded Address**.
   - **No Ports tab, or the link won't open for friends:** install Cloudflare's free
     tunnel (`winget install Cloudflare.cloudflared`), then run
     `cloudflared tunnel --url http://localhost:8765` and copy the
     `https://….trycloudflare.com` link it prints. No account needed.
3. Send that link and the room password to your friends. They just open it in a browser.
   A VS Code/Antigravity link shows a "developer tunnel" notice first; they click
   *Continue*.
4. Keep your PC and the tracker running while you play. The link may change between
   sessions, so resend it if it does.

**Playing with it:** save in-game, then click **⬆ Upload .sav** on your card. melonDS keeps
the `.sav` next to the ROM, with the same name. Upload after each session, or after
anything important happens. **Remove save** on a card clears that player's upload if you
need to start theirs over.

- If your first encounter on a route **ran away, fainted or was missed**, click your
  empty cell on that route and choose *Mark encounter missed*. That fails the route for
  everyone, as Soul Link rules require. It's the only thing a save can't show.
- If you caught two Pokémon on one route (e.g. a gift), click it to choose which one counts.

The tracker reads only what's in your save. It sees what you **caught** and where, but not
what fled, so missed encounters need that one click.

## 5. What gets randomized

| Option | What it does |
|---|---|
| **Wild encounters** | Every grass / cave / doubles / shaking / surf / fishing table gets random Pokémon from all 1,025 real species. Levels and encounter rates stay the same. |
| **Starters** | Three different random starters. By default they're unevolved Pokémon that can evolve, for a proper starter feel. Tick *"Starters can be ANY Pokémon"* for chaos. The pick screen shows the real sprite. |
| **Trainers** | Every trainer, gym leader and rival Pokémon becomes random, at the same levels with the same held items. They use their new Pokémon's own level-up moves, not leftovers from the old one. |
| **Rival keeps & evolves his starter** *(on by default)* | Your rival Hugh always has one of the two random starters **you didn't pick**, and evolves it exactly when his original would have (e.g. Popplio → Brionne → Primarina). This also applies to anyone else in this hack who used a Unova starter (Bianca, Cheren, Nate/Rosa). The rest of his team stays random. Works with or without power scaling. If a starter has fewer evolutions, he keeps its final form. Needs **Starters** turned on. |
| **Abilities** | Every Pokémon gets random abilities (a Pokémon with one ability still has one), including the hack's Gen 6-9 Pokémon. The pool is every ability a real Pokémon in this hack has, Gen 8-9 ones like Quark Drive and Sword of Ruin included, so only implemented abilities are used. **Wonder Guard** and species-locked form abilities (Zen Mode, Multitype, Stance Change, Disguise…) are never handed out to other Pokémon. Pokémon that *need* theirs to work **keep their own abilities**: Shedinja (Wonder Guard), Aegislash (Stance Change), Wishiwashi (Schooling), Minior (Shields Down), Cherrim (Flower Gift), Zygarde (Power Construct) and Battle Bond Greninja (Greninja with a normal ability is randomized). Everyone else, including Darmanitan, Mimikyu, Arceus and Silvally, gets random abilities. |
| **No trade evolutions** *(on by default)* | You never need to trade. Trade evolvers (Kadabra, Haunter, Machoke, Graveler, Boldore, Gurdurr, Karrablast, Shelmet, Pumpkaboo, Phantump) evolve at **Lv 37**. "Trade holding an item" evolvers evolve by **levelling up while holding that item**, day or night: Onix/Scyther + Metal Coat, Seadra + Dragon Scale, Porygon + Up-Grade, Feebas + Prism Scale, Poliwhirl/Slowpoke + King's Rock and so on. The spoiler log lists them all. |
| **TM moves** | Each of the 95 TMs teaches a random move (no duplicates, never Struggle or an HM move). The disc colour matches the new move's type. **HMs are never changed.** |
| **TM compatibility** | Shuffles which Pokémon can learn which TM. Each Pokémon still learns about as many TMs as before. **HM compatibility is untouched**, so you can always Surf, Cut, etc. |
| **Hidden Grottos** | Every Hidden Grotto Pokémon (all rarities) becomes random. Levels and gender ratios are kept. |
| **Static & gift Pokémon** | Stationary encounters (the hack's ~100 Legendaries, plus the Electrode/Golem/Weezing traps, Snorlax, Lapras…), gift Pokémon (Deerling, Eevee, Gible, Dratini) and in-game trades become random. Repeat encounters of the same Pokémon all become the same new one, no two statics share a replacement, and the encounter's cry is updated too. With power scaling on, Legendaries stay Legendary and Mythicals stay Mythical. |
| **Power scaling** *(Off / Strict / Lenient)* | Applies to wild encounters, trainers and starters. **Strict:** each replacement has the *exact same* base stat total (BST) as the Pokémon it replaces. **Lenient:** BST within ±10. **Legendaries only become Legendaries, and Mythicals only become Mythicals**; regular Pokémon never turn into either. A Pokémon is never replaced by itself. If nothing else has a close enough BST (e.g. Arceus's 720), the closest available totals are used. |

**Not randomized:** level-up movesets, base stats, types, evolution targets and items.

### Difficulty

| Setting | What it does |
|---|---|
| **Minimum catch rate** *(Off / at least 75 / at least 150 / 255)* | Raises every Pokémon's catch rate to at least this value. In a Nuzlocke you get one shot per route, so this stops a 3-catch-rate Legendary from eating all your balls. Pokémon that are already easier to catch are unchanged. |
| **Trainer levels** *(Normal / +10% / +20% / +30% / +50%)* | Every trainer Pokémon's level goes up by this much, capped at 100. The hack's Lv 101+ bosses are left alone. |
| **Trainers use fully evolved Pokémon from** *(Off / Lv 30–50)* | Any trainer Pokémon at or above this level is replaced by its final evolution, e.g. a Lv 42 Pidgeotto becomes Pidgeot. The rival's starter follows this too. |

When a trainer Pokémon changes species, it gets its natural moveset for its final level. A
Pokémon that isn't randomized or evolved keeps the hack's hand-picked moves.

## 6. Known quirks

- **TM descriptions in the bag** still describe the original move. The TM's name and the move
  it actually teaches are correct.
- **The starter pick screen's text and cries** are still Snivy / Tepig / Oshawott's, but the
  sprite is the real random starter. (Changing the cries means editing the starter-selection
  code, which black-screened the game in v1.1.0, so they're deliberately left alone.) The spoiler log also says which ball is which:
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
- **Tracker page loads but stays empty and the buttons do nothing**: the forwarded port is
  **Private**, so the page opens but its data requests are blocked. In the **Ports** tab,
  set port **8765** to **Port Visibility → Public**, then reload the link.

---

## For developers

### Command line

```
python -m bb2rando.cli "Boundless Black 2.nds" "randomized.nds" --code BB2R7-123456789-100E7B
python -m bb2rando.cli in.nds out.nds --seed 42 --power strict --rival-starter --grottos --statics \
    --catch easier --trainer-levels 20 --fully-evolved 40 --no-trade-evos --log spoiler.txt
BB2-Randomizer.exe --cli in.nds out.nds --code ...     # the exe works headless too
```

**Share code format:** `BB2R3-<seed>-<flags hex>[-<base ROM CRC32>]`. The flag bits are:
wild=1, starters=2, any-starters=4, trainers=8, abilities=16, tm_moves=32, tm_compat=64.
Bits 7–8 hold power scaling (0 off, 1 strict, 2 lenient), bit 9 is rival-keeps-starter,
bit 10 grottos, bit 11 statics, bits 12–13 the catch-rate level, bits 14–16 the trainer-level
boost, bits 17–19 the fully-evolved level (all as indexes into the GUI's choices) and bit 20
no-trade-evolutions.
The prefix is bumped whenever the same settings would produce a different ROM, so an
older app refuses a newer code. Older `BB2R1`/`BB2R2` codes are still accepted, but they
build with today's fixes applied.
Each feature uses its own RNG seeded with `"<seed>:<feature>"`. That means the output is
byte-identical for the same base ROM and code, and toggling one feature doesn't change
the others.

### Layout

```
BB2-Randomizer.pyw     GUI entry point (double-click; also the exe entry)
Start Randomizer.bat   Windows launcher for the Python route
Start Tracker.bat      starts the Soul Link tracker (host)
bb2rando/
  gui.py               tkinter app
  cli.py               command line
  randomizer.py        settings, share codes, all randomization passes, spoiler log
  rom.py               editable ROM image: in-place edits, file relocation, arm9/overlay handling
  nds.py               NDS header / FNT / FAT reader
  narc.py              NARC archive parse + build
  lz.py                LZ10 / LZ11 / BLZ (backward LZ) decompression
  gen5text.py          Gen 5 text decoder (species / move names)
tracker/               Soul Link tracker (Python standard library only)
  server.py            HTTP server + JSON API, optional room password
  soullink.py          rules engine: encounters per route, links, deaths, checks, runs
  savefile.py          Black 2 / BB2 save reader (decrypts party + boxes, badges, location)
  gamedata.py          species / routes / encounter tables read from the randomized ROM
  static/              the web page (HTML/CSS/JS, no build step)
  data/natdex.json     National Dex names, used for sprite images
devtools/
  verify.py            checks a randomized ROM against its base ROM
  tracker_selftest.py  scenario test for the Soul Link rules engine
  spoof_gamecode.py    (historical) gamecode-swap experiment
.github/workflows/release.yml   builds the exe and publishes a Release on tags v*
```

### How it works

Boundless Black 2 keeps vanilla Black 2's file layout and data formats. It just has much
bigger tables: 1,547 Pokémon data entries, 920 moves, 1,272 trainers and 219 wild areas.
Most edits are therefore same-length byte swaps done in place. Anything that grows (the
decompressed arm9, or the rebuilt starter-graphics archive) goes into the
ROM's free space, and the file table and header are re-pointed at it. The hack itself
relocates its arm9 the same way.

| Data | Location |
|---|---|
| Species / move names | text NARC `a/0/0/2` (found by content) |
| Base stats, abilities (0x18–0x1A), TM/HM bits (0x28, 13 bytes) | `a/0/1/6` |
| Ability high bytes (0x35–0x37), valid when the entry has the hack's `B2 01` marker at 0x39–0x3B | `a/0/1/6` |
| Learnsets / evolutions / move data | `a/0/1/8` / `a/0/1/9` / `a/0/2/1` |
| Wild encounters (232-byte season blocks) | `a/1/2/7` |
| Trainers / trainer teams | `a/0/9/1` / `a/0/9/2` |
| Starters (script 854), starter sprites | `a/0/5/6`, `a/2/0/2` (overlay 316, which holds the cries, is left untouched) |
| TM table + TM disc palettes | arm9 (BLZ-compressed in the original) |
| Hidden Grottos / in-game trades | `a/2/7/3` / `a/1/6/3` |
| Static battles / gifts / cries | script commands `74 01` (species, level), `0E 01` (var, species, forme, level), `AB 00` (cry), found by pattern across all scripts |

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

This project was created with the help of Claude.
