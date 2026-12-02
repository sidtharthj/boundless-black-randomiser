"""
Structural verification of a randomized ROM against its base ROM.

  python devtools/verify.py <base.nds> <randomized.nds> <share-code>

Checks header, filesystem integrity, and that every pass changed exactly what
it should (and nothing else). Exits non-zero on any failure.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from bb2rando import lz                                      # noqa: E402
from bb2rando.rom import Rom, crc16                         # noqa: E402
from bb2rando.randomizer import (                            # noqa: E402
    Randomizer, Settings, PATH_PERSONAL, PATH_WILD, PATH_TRAINERS, PATH_TRPARTY,
    PATH_SCRIPTS, PATH_STARTER_GFX, PATH_MOVEDATA, OFF_ABILITIES, OFF_TM_COMPAT,
    OFF_ABILITY_HI, OFF_ABILITY_MARK, get_abilities,
    TM_COUNT, WILD_SEASON_LEN, WILD_SLOT_AMOUNTS, STARTER_CRY_OVERLAY,
    STARTER_CRY_PREFIX, TM_ITEM_IDS, HM_ITEM_IDS, ITEM_PAL_PREFIX, GAMECODE,
    POWER_TOLERANCE, CLASS_NAMES, PATH_GROTTOS, PATH_TRADES, CATCH_MINIMUMS,
    TRAINER_LEVEL_PCTS, FORCE_EVOLVE_LEVELS, GROTTO_VERSION_LEN, GROTTO_RARITY_LEN,
    PATH_EVOS, EVO_TRADE, EVO_TRADE_ITEM, EVO_TRADE_SPECIES, EVO_HOLD_ITEM_DAY, EVO_HOLD_ITEM_NIGHT)

fails = []
_min_d = {}


def power_ok(r, s, orig, new, pool):
    """Independent check of a power-scaled pick: same class, never the original
    itself (if alternatives exist), and BST within tolerance - or, when nothing
    is within tolerance, within the closest available band (5-point steps)."""
    if r.species_class(new) != r.species_class(orig):
        return False
    key = (orig, id(pool))
    if key not in _min_d:
        alts = [c for c in pool if c != orig and r.species_class(c) == r.species_class(orig)]
        _min_d[key] = min((abs(r.bst(c) - r.bst(orig)) for c in alts), default=None)
    md = _min_d[key]
    if md is None:
        return True
    tol = POWER_TOLERANCE[s.power]
    limit = tol if md <= tol else tol + 5 * -(-(md - tol) // 5)
    return new != orig and abs(r.bst(new) - r.bst(orig)) <= limit


def check(cond, msg):
    print(("  PASS  " if cond else "  FAIL  ") + msg)
    if not cond:
        fails.append(msg)


def main(base_p, out_p, code):
    s, _ = Settings.from_code(code)
    base, out = Rom(base_p), Rom(out_p)
    rb, ro = Randomizer(base, s), Randomizer(out, s)
    valid = set(rb.valid_species())
    B, O = base.buf, out.buf

    print("[header / filesystem]")
    check(out.gamecode == GAMECODE, "game code is IMWE")
    check(struct.unpack_from("<H", O, 0x15E)[0] == crc16(O[:0x15E]), "header CRC16 valid")
    check(len(O) == len(B), "ROM image size unchanged")
    ranges = sorted((st, en, fid) for fid, (st, en) in enumerate(out.fat) if en > st)
    check(all(en <= len(O) for _, en, _ in ranges), "all files inside the ROM")
    overlaps = [(a, b) for a, b in zip(ranges, ranges[1:]) if b[0] < a[1]]
    check(not overlaps, f"no overlapping files ({len(overlaps)} overlaps)")
    a9o, _, _, a9s = struct.unpack_from("<IIII", O, 0x20)
    check(all(not (st < a9o + a9s and a9o < en) for st, en, _ in ranges), "arm9 doesn't overlap any file")

    expected_changed = {base.paths[p] for p in (PATH_PERSONAL, PATH_WILD, PATH_TRPARTY,
                                                PATH_SCRIPTS, PATH_STARTER_GFX, PATH_GROTTOS,
                                                PATH_TRADES, PATH_EVOS)}
    tbl, size = struct.unpack_from("<II", O, 0x50)
    check(bytes(O[tbl:tbl + size]) == bytes(B[tbl:tbl + size]),
          "overlay table untouched (starter-selection overlay 316 left vanilla)")
    unexpected = [fid for fid in range(len(base.fat))
                  if fid not in expected_changed and base.read_file(fid) != out.read_file(fid)]
    check(not unexpected, f"no unexpected files modified ({unexpected[:5]})")

    pb, po = base.narc(PATH_PERSONAL), out.narc(PATH_PERSONAL)
    if s.abilities or s.tm_compat or s.catch_min:
        print("[personal data]")
        pool = set(rb.ability_pool())
        names = rb.ability_names()
        check(not any(names[x].strip() in ("Wonder Guard", "Power of Alchemy", "Multitype", "Zen Mode")
                      for x in pool), "banned/unimplemented abilities excluded from the pool")
        bad_other = bad_abil = bad_tm = bad_catch = bad_keep = unnamed = wide = 0
        tm_mask = (1 << TM_COUNT) - 1
        cmin = CATCH_MINIMUMS[s.catch_min]
        keep = rb.signature_ability_entries()
        ability_bytes = list(OFF_ABILITIES) + list(OFF_ABILITY_HI) + [OFF_ABILITY_MARK + k for k in range(3)]
        for i in range(1, pb.count()):
            sb, eb = pb.abs_range(i)
            so, eo = po.abs_range(i)
            a, b = bytearray(B[sb:eb]), bytearray(O[so:eo])
            # abilities exactly as the game reads them (16-bit, hack's B2 marker)
            ga, gb = get_abilities(a, 0), get_abilities(b, 0)
            for v in gb:
                if v and (v >= len(names) or names[v].strip() in ("", "-", "--")):
                    unnamed += 1   # would show "--" or blank in game
                wide += v > 0xFF
            if s.abilities and i in keep:
                if ga != gb:
                    bad_keep += 1
            elif s.abilities:
                for k in range(3):
                    filled_slot2 = (k == 1 and ga[k] == 0 and gb[k] == gb[0] != 0)
                    if ((ga[k] == 0) != (gb[k] == 0) and not filled_slot2) or (gb[k] and gb[k] not in pool):
                        bad_abil += 1
                if ga[0] and not gb[1]:
                    bad_abil += 1  # slot 2 must never be left blank
            if s.abilities:
                for o in ability_bytes:   # ability bytes are checked above, not as "other"
                    a[o] = b[o] = 0
            if s.tm_compat:
                ta = int.from_bytes(a[OFF_TM_COMPAT:OFF_TM_COMPAT + 13], "little")
                tb = int.from_bytes(b[OFF_TM_COMPAT:OFF_TM_COMPAT + 13], "little")
                if (ta & ~tm_mask) != (tb & ~tm_mask) or bin(ta & tm_mask).count("1") != bin(tb & tm_mask).count("1"):
                    bad_tm += 1
                a[OFF_TM_COMPAT:OFF_TM_COMPAT + 13] = b[OFF_TM_COMPAT:OFF_TM_COMPAT + 13] = bytes(13)
            if s.catch_min:
                if b[0x08] != max(a[0x08], cmin):
                    bad_catch += 1
                a[0x08] = b[0x08] = 0
            if a != b:
                bad_other += 1
        if s.abilities:
            check(bad_abil == 0, f"abilities valid, empty slots kept ({bad_abil} bad)")
            check(unnamed == 0, f"every ability the game will show has a name, i.e. no '--' ({unnamed} unnamed)")
            check(wide > 0, f"16-bit (Gen 8-9) abilities are handed out ({wide} slots)")
            owner = rb.form_owner()
            kept_names = sorted({rb.sname(i if i < len(rb.species_names()) else owner.get(i, i)) for i in keep})
            check(bad_keep == 0 and len(keep) > 5,
                  f"{len(keep)} signature-ability entries kept theirs ({bad_keep} bad): {', '.join(kept_names)}")
        if s.tm_compat:
            check(bad_tm == 0, f"HM bits kept + TM counts preserved ({bad_tm} bad)")
        if s.catch_min:
            check(bad_catch == 0, f"catch rates raised to at least {cmin} ({bad_catch} bad)")
        check(bad_other == 0, f"stats/types/etc untouched ({bad_other} entries differ)")

    if s.tm_moves:
        print("[TMs]")
        tms_b, hms_b = rb.read_tms()
        tms, hms = ro.read_tms()
        names = ro.move_names()
        check(hms == hms_b, "HMs unchanged")
        check(len(set(tms)) == TM_COUNT, "95 distinct TM moves")
        check(all(names[m].strip() not in ("", "-----") for m in tms), "all TM moves are real moves")
        check(not set(tms) & set(hms), "no TM duplicates an HM")
        arm9 = out.arm9()
        mp = arm9.find(bytes.fromhex("2106C0DE")) - 0x1C
        check(struct.unpack_from("<I", arm9, mp + 0x14)[0] == 0, "arm9 marked uncompressed")
        p0, p1 = base.arm9().find(ITEM_PAL_PREFIX), arm9.find(ITEM_PAL_PREFIX)
        pals = {struct.unpack_from("<H", base.arm9(), p0 + it * 4 + 2)[0] for it in TM_ITEM_IDS + HM_ITEM_IDS}
        check(all(struct.unpack_from("<H", arm9, p1 + it * 4 + 2)[0] in pals for it in TM_ITEM_IDS),
              "TM disc palettes are valid palettes")

    valid_list = rb.valid_species()
    if s.wild:
        print("[wild]")
        eb, eo = base.narc(PATH_WILD), out.narc(PATH_WILD)
        bad = lvl = rate = seasons = total = pbad = 0
        for i in range(eb.count()):
            sb, _ = eb.abs_range(i)
            so, _ = eo.abs_range(i)
            if B[sb:sb + 7] != O[so:so + 7]:
                rate += 1
            o = 8
            for ti, amt in enumerate(WILD_SLOT_AMOUNTS):
                if O[so + ti]:
                    for k in range(amt):
                        x = o + k * 4
                        total += 1
                        new = struct.unpack_from("<H", O, so + x)[0] & 0x7FF
                        if new not in valid:
                            bad += 1
                        if s.power and not power_ok(rb, s, struct.unpack_from("<H", B, sb + x)[0] & 0x7FF,
                                                    new, valid_list):
                            pbad += 1
                        if B[sb + x + 2:sb + x + 4] != O[so + x + 2:so + x + 4]:
                            lvl += 1
                o += amt * 4
            n = eo.size(i) // WILD_SEASON_LEN
            if any(O[so:so + WILD_SEASON_LEN] != O[so + k * WILD_SEASON_LEN:so + (k + 1) * WILD_SEASON_LEN]
                   for k in range(1, n)):
                seasons += 1
        check(total > 5000 and bad == 0, f"{total} active slots (season 1), all real species ({bad} bad)")
        check(lvl == 0 and rate == 0, f"levels & rates kept ({lvl} level, {rate} rate diffs)")
        check(seasons == 0, "seasons unified")
        if s.power:
            check(pbad == 0, f"power scaling: class kept + base stat total in range ({pbad} bad)")

    if s.starters:
        print("[starters]")
        offs = ro._starter_offsets()
        words = [[struct.unpack_from("<H", O, x)[0] for x in g] for g in offs]
        st = [g[0] for g in words]
        check(all(len(set(g)) == 1 for g in words), "each starter written consistently (3 places each)")
        check(len(set(st)) == 3 and all(x in valid for x in st), f"3 distinct real starters: {[ro.sname(x) for x in st]}")
        if s.power:
            orig = [struct.unpack_from("<H", B, g[0])[0] for g in rb._starter_offsets()]
            check(all(rb.species_class(a) == rb.species_class(b) for a, b in zip(orig, st)),
                  "power scaling: starters keep their class; BSTs " +
                  ", ".join(f"{rb.sname(a)} {rb.bst(a)} -> {ro.sname(b)} {rb.bst(b)}" for a, b in zip(orig, st)))
        g = out.narc(PATH_STARTER_GFX)
        check(g.count() == base.narc(PATH_STARTER_GFX).count(), "starter graphics archive intact")
        check(all(g.read(k * 2)[:4] == b"RLCN" and len(g.read(12 + k)) == 4656 for k in range(3)),
              "starter sprites/palettes in place")

    eb_n, eo_n = base.narc(PATH_EVOS), out.narc(PATH_EVOS)
    if s.trade_evos:
        print("[trade evolutions]")
        left = conv = bad = lost = 0
        for sp in range(1, eo_n.count()):
            ob, nb = eb_n.read(sp), eo_n.read(sp)
            old = [struct.unpack_from("<HHH", ob, k * 6) for k in range(len(ob) // 6)]
            new = [struct.unpack_from("<HHH", nb, k * 6) for k in range(len(nb) // 6)]
            left += sum(m in (EVO_TRADE, EVO_TRADE_ITEM, EVO_TRADE_SPECIES) for m, _, _ in new)
            for (m, p, t) in old:
                if m == EVO_TRADE_ITEM:
                    conv += 1
                    if not ((EVO_HOLD_ITEM_DAY, p, t) in new and (EVO_HOLD_ITEM_NIGHT, p, t) in new):
                        bad += 1
                elif m in (EVO_TRADE, EVO_TRADE_SPECIES):
                    conv += 1
            # every non-trade evolution must still be there, unchanged
            lost += sum(1 for x in old if x[0] not in (EVO_TRADE, EVO_TRADE_ITEM, EVO_TRADE_SPECIES, 0)
                        and x not in new)
        check(left == 0 and conv >= 26, f"{conv} trade evolutions converted, {left} trade methods left")
        check(lost == 0, f"all other evolutions unchanged ({lost} lost)")
        check(bad == 0, f"held-item trades evolve day AND night ({bad} bad)")
    else:
        check(all(eb_n.read(sp) == eo_n.read(sp) for sp in range(1, eo_n.count())), "evolutions untouched")

    pct = TRAINER_LEVEL_PCTS[s.trainer_level]
    evo_lv = FORCE_EVOLVE_LEVELS[s.force_evolve]
    targets = rb.evolution_targets()
    is_final = lambda sp: not [t for t in targets.get(sp, []) if t in valid]
    exp_level = lambda lv: min(100, round(lv * (100 + pct) / 100)) if pct and lv <= 100 else lv
    if s.trainers or pct or evo_lv:
        print("[trainers]")
        tdb, tpb, tpo = base.narc(PATH_TRAINERS), base.narc(PATH_TRPARTY), out.narc(PATH_TRPARTY)
        bad = other = moves = total = pbad = lvbad = evbad = 0
        starter_lines = set()
        if s.rival_starter and s.starters:  # those follow your starters instead (checked below)
            for g in rb._starter_offsets():
                starter_lines.update(rb.evolution_chain(struct.unpack_from("<H", B, g[0])[0]))
        for i in range(1, tdb.count()):
            td = tdb.read(i)
            if len(td) < 4:
                continue
            fl, num = td[0], td[3]
            it, mv = bool(fl & 2), bool(fl & 1)
            entry = 8 + (2 if it else 0) + (8 if mv else 0)
            sb, eb_ = tpb.abs_range(i)
            so, _ = tpo.abs_range(i)
            for k in range(num):
                x = k * entry
                if x + entry > eb_ - sb:
                    break
                total += 1
                sp = struct.unpack_from("<H", O, so + x + 4)[0]
                o_sp = struct.unpack_from("<H", B, sb + x + 4)[0] & 0x7FF
                lv_o = struct.unpack_from("<H", B, sb + x + 2)[0]
                lv = struct.unpack_from("<H", O, so + x + 2)[0]
                if lv != exp_level(lv_o):
                    lvbad += 1
                evolved = bool(evo_lv and lv >= evo_lv)
                if evolved and not is_final(sp):
                    evbad += 1
                if s.trainers and sp not in valid:
                    bad += 1
                if not s.trainers and not evolved and o_sp not in starter_lines and sp != o_sp:
                    bad += 1  # species must be untouched when trainers aren't randomized
                if (s.power and s.trainers and not evolved and o_sp not in starter_lines
                        and not power_ok(rb, s, o_sp, sp, valid_list)):
                    pbad += 1
                a, b = bytearray(B[sb + x:sb + x + entry]), bytearray(O[so + x:so + x + entry])
                a[2:8] = b[2:8] = bytes(6)
                if mv:
                    mo = 8 + (2 if it else 0)
                    natural = s.trainers or sp != o_sp
                    want = ro.moveset_at_level(sp, lv) if natural else list(struct.unpack_from("<4H", a, mo))
                    if list(struct.unpack_from("<4H", b, mo)) != want:
                        moves += 1
                    a[mo:mo + 8] = b[mo:mo + 8] = bytes(8)
                if a != b:
                    other += 1
        check(total > 3000 and bad == 0, f"{total} trainer Pokemon, species valid ({bad} bad)")
        check(moves == 0, f"changed Pokemon get natural movesets, others keep scripted ones ({moves} bad)")
        check(other == 0, f"IVs/items/abilities kept ({other} bad)")
        check(lvbad == 0, f"trainer levels = original {'+' + str(pct) + '%' if pct else ''} ({lvbad} bad)")
        if evo_lv:
            check(evbad == 0, f"everything Lv {evo_lv}+ is fully evolved ({evbad} bad)")
        if s.power and s.trainers:
            check(pbad == 0, f"power scaling: class kept + base stat total in range ({pbad} bad)")

    if s.grottos:
        print("[hidden grottos]")
        hb, ho = base.narc(PATH_GROTTOS), out.narc(PATH_GROTTOS)
        bad = kept = n = pbad = 0
        for i in range(hb.count()):
            sb, eb_ = hb.abs_range(i)
            so, _ = ho.abs_range(i)
            for ver in range(2):
                for rs in range(3):
                    o = ver * GROTTO_VERSION_LEN + rs * GROTTO_RARITY_LEN
                    if o + 24 > eb_ - sb:
                        continue
                    for g in range(4):
                        a_sp = struct.unpack_from("<H", B, sb + o + g * 2)[0]
                        b_sp = struct.unpack_from("<H", O, so + o + g * 2)[0]
                        if not a_sp:
                            continue
                        n += 1
                        if b_sp not in valid:
                            bad += 1
                        if s.power and not power_ok(rb, s, a_sp, b_sp, valid_list):
                            pbad += 1
                        for f_ in (8, 12, 16):  # max level, level, gender
                            if B[sb + o + f_ + g] != O[so + o + f_ + g]:
                                kept += 1
        check(n > 100 and bad == 0, f"{n} grotto slots, all real species ({bad} bad)")
        check(kept == 0, f"grotto levels & gender ratios kept ({kept} bad)")
        if s.power:
            check(pbad == 0, f"power scaling in grottos ({pbad} bad)")

    if s.statics:
        print("[static, gift & trade Pokemon]")
        hits = rb.find_static_encounters()   # offsets found in the BASE scripts
        mapping, bad = {}, 0
        for f, o, sp, kind in hits:
            new = struct.unpack_from("<H", O, o)[0]
            if new not in valid:
                bad += 1
            mapping.setdefault(sp, set()).add(new)
            if kind == "gift" and struct.unpack_from("<H", O, o + 2)[0] != 0:
                bad += 1
            if kind == "battle" and B[o + 2:o + 4] != O[o + 2:o + 4]:
                bad += 1  # level kept
        check(len(hits) > 100 and bad == 0, f"{len(hits)} static battles/gifts, valid species & levels kept ({bad} bad)")
        check(all(len(v) == 1 for v in mapping.values()), "each original static maps to one replacement everywhere")
        news = [next(iter(v)) for v in mapping.values()]
        check(len(set(news)) == len(news), "no two statics share a replacement")
        if s.power:
            pairs = [(a, next(iter(v))) for a, v in mapping.items()]
            check(all(rb.species_class(a) == rb.species_class(b) for a, b in pairs),
                  "power scaling: statics keep class (regular/Legendary/Mythical)")
            tol = POWER_TOLERANCE[s.power]
            off = [(a, b) for a, b in pairs if abs(rb.bst(a) - rb.bst(b)) > tol]
            print(f"        {len(pairs) - len(off)}/{len(pairs)} statics within +/-{tol} BST; "
                  f"{len(off)} used the closest unused total (statics never share a replacement)")
        tb_, to_ = base.narc(PATH_TRADES), out.narc(PATH_TRADES)
        tbad = 0
        for i in range(tb_.count()):
            sb, eb_ = tb_.abs_range(i)
            so, _ = to_.abs_range(i)
            if eb_ - sb >= 0x60:
                if struct.unpack_from("<I", O, so + 4)[0] not in valid:
                    tbad += 1
                if B[sb + 0x0C:eb_] != O[so + 0x0C:so + (eb_ - sb)]:
                    tbad += 1  # only species/forme may change
        check(tbad == 0, f"in-game trades give real species, rest untouched ({tbad} bad)")

    if s.rival_starter and s.starters:
        print("[rival carries starter]")
        offs = rb._starter_offsets()
        orig_st = [struct.unpack_from("<H", B, g[0])[0] for g in offs]
        new_st = [struct.unpack_from("<H", O, g[0])[0] for g in offs]
        stage_of = {sp: (k, stg) for k, o in enumerate(orig_st)
                    for stg, sp in enumerate(rb.evolution_chain(o))}
        def reach(start, d):  # species reachable in exactly d evolution steps
            cur = {start}
            for _ in range(d):
                cur = {t for c in cur for t in targets.get(c, []) if t in valid}
            return cur
        tdb, tpb, tpo = base.narc(PATH_TRAINERS), base.narc(PATH_TRPARTY), out.narc(PATH_TRPARTY)
        seen, bad, n = {}, 0, 0
        for i in range(1, tdb.count()):
            td = tdb.read(i)
            if len(td) < 4:
                continue
            fl, num = td[0], td[3]
            entry = 8 + (2 if fl & 2 else 0) + (8 if fl & 1 else 0)
            sb, eb_ = tpb.abs_range(i)
            so, _ = tpo.abs_range(i)
            for k in range(num):
                x = k * entry
                if x + entry > eb_ - sb:
                    break
                o_sp = struct.unpack_from("<H", B, sb + x + 4)[0] & 0x7FF
                if o_sp not in stage_of:
                    continue
                n += 1
                slot, stg = stage_of[o_sp]
                new = struct.unpack_from("<H", O, so + x + 4)[0]
                lv = struct.unpack_from("<H", O, so + x + 2)[0]
                evolved = bool(evo_lv and lv >= evo_lv)
                if evolved:  # forced to its final form
                    ok = is_final(new) and any(new in reach(new_st[slot], d) for d in range(4))
                else:
                    depth = min(stg, len(rb.evolution_chain(new_st[slot])) - 1)
                    ok = new in reach(new_st[slot], depth)
                if not ok:
                    bad += 1
                seen.setdefault((slot, stg, evolved), set()).add(new)
        check(n >= 40 and bad == 0, f"{n} starter-line trainer Pokemon follow your starters' lines ({bad} bad)")
        check(all(len(v) == 1 for v in seen.values()), "same Pokemon at each stage in every battle")
        print("        lines:", {f"ball{k} stage{stg}{' (forced)' if ev else ''}": ro.sname(next(iter(v)))
                                 for (k, stg, ev), v in sorted(seen.items())})

    print()
    print("ALL CHECKS PASSED" if not fails else f"{len(fails)} CHECK(S) FAILED")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
