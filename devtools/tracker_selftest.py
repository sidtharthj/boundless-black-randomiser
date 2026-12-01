"""
Scenario test for the Soul Link rules engine.

  python devtools/tracker_selftest.py <randomized.nds> <a real .sav>

Builds three players from one real save (as a template) and walks through a
mini run: starters, a linked route, a box death, a level-cap breach, a
partner-not-in-party warning, and a released Pokemon.
"""
import copy
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from tracker import gamedata, soullink          # noqa: E402
from tracker.savefile import parse_save         # noqa: E402

fails = []


def check(cond, msg):
    print(("  PASS  " if cond else "  FAIL  ") + msg)
    if not cond:
        fails.append(msg)


def main(rom, sav):
    gd = gamedata.load(rom)
    sp = {v["name"]: int(k) for k, v in gd["species"].items()}
    places = gd["places"]
    loc = {p: i for i, p in enumerate(places)}
    base = parse_save(open(sav, "rb").read())
    starter = base["party"][0]

    def mon(pid, name, route, level, hp=20, starter_mon=False):
        m = copy.deepcopy(starter)
        m.update(pid=pid, species=sp[name], nickname=name, level=level, hp=hp, hp_max=20,
                 met_location=loc[gd["starter_place"] if starter_mon else route], met_level=5 if starter_mon else 3)
        return m

    def save(party, boxes=(), badges=0, name="T"):
        s = copy.deepcopy(base)
        s.update(trainer=name, badges=badges, party=party,
                 boxes=[{"name": n, "mons": list(ms)} for n, ms in boxes] or [{"name": "BOX 1", "mons": []}])
        return s

    st0 = [gd["species"][str(x)]["name"] for x in gd["starters"]]
    state = soullink.new_state(3)
    P1 = save([mon(1, st0[0], None, 10, starter_mon=True), mon(2, "Venipede", "Route 19", 12)], name="Ash")
    P2 = save([mon(3, st0[1], None, 10, starter_mon=True), mon(4, "Lillipup", "Route 19", 12)], name="Misty")
    P3 = save([mon(5, st0[2], None, 10, starter_mon=True)], [("BOX 1", [mon(6, "Wimpod", "Route 19", 12)])], name="Brock")
    for p, s in enumerate((P1, P2, P3)):
        soullink.upload(state, gd, p, s, f"p{p}.sav")
    v = soullink.compute(state, gd)
    links = {L["route"]: L for L in v["links"]}
    print("[linking]")
    check(links["Starter"]["status"] == "alive", "the three starters form one alive link")
    check(links["Route 19"]["status"] == "alive", "Route 19 catches are linked across all players")
    check(any("isn't in Brock's party" in w["text"] for w in v["players"][0]["warnings"]),
          "warns when a partner is boxed while yours is in the party")
    check(v["players"][0]["cap"] == 15, "level cap 15 with 0 badges")

    print("[death via graveyard box]")
    P2b = save([mon(3, st0[1], None, 10, starter_mon=True)], [("GRAVE", [mon(4, "Lillipup", "Route 19", 12, hp=0)])], name="Misty")
    soullink.upload(state, gd, 1, P2b, "p1.sav")
    v = soullink.compute(state, gd)
    links = {L["route"]: L for L in v["links"]}
    check(links["Route 19"]["status"] == "dead", "moving a Pokemon to GRAVE kills its whole link")
    check(any("link died" in e["text"] for e in v["events"]), "a link-death event is logged (for notifications)")
    check(any("is dead" in w["text"] and "Route 19" in w["text"] for w in v["players"][0]["warnings"]),
          "partners still in the party are told to release/box theirs")

    print("[level cap + badges]")
    P1b = save([mon(1, st0[0], None, 24, starter_mon=True), mon(2, "Venipede", "Route 19", 12)], badges=1, name="Ash")
    soullink.upload(state, gd, 0, P1b, "p0.sav")
    v = soullink.compute(state, gd)
    check(v["players"][0]["cap"] == 21, "1 badge -> cap 21")
    check(any("over the level cap" in w["text"] for w in v["players"][0]["warnings"]), "Lv 24 flagged over cap 21")
    check(any("earned badge #1" in e["text"] for e in v["events"]), "badge event logged")

    print("[released Pokemon + manual fixes]")
    P1c = save([mon(1, st0[0], None, 20, starter_mon=True)], badges=1, name="Ash")   # Venipede released
    soullink.upload(state, gd, 0, P1c, "p0.sav")
    v = soullink.compute(state, gd)
    ven = next(m for m in v["links"] if m["route"] == "Route 19")["members"][0]["mon"]
    check(ven.get("gone") and ven["dead"], "a Pokemon that disappeared from the save counts as released/dead")
    soullink.mutate(state, gd, lambda s: s["manual"]["missed"].__setitem__("2:Route 20", True))
    v = soullink.compute(state, gd)
    check(next(L for L in v["links"] if L["route"] == "Route 20")["status"] == "failed", "marking a route missed fails it")
    soullink.mutate(state, gd, lambda s: s["manual"]["alive"].__setitem__("1:4", True))
    v = soullink.compute(state, gd)
    lil = next(L for L in v["links"] if L["route"] == "Route 19")["members"][1]["mon"]
    check(not lil["dead"], "manual 'alive' overrides the graveyard (mistake fixes)")

    print("[new run]")
    soullink.new_run(state, gd, "wiped at Burgh")
    v = soullink.compute(state, gd)
    check(v["run"] == 2 and not v["links"] and v["history"][-1]["reason"] == "wiped at Burgh",
          "new run increments the counter, clears the board, keeps history")
    print()
    print("ALL CHECKS PASSED" if not fails else f"{len(fails)} CHECK(S) FAILED")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
