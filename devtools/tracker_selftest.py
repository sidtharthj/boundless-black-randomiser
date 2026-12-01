"""
Scenario test for the Soul Link rules engine.

  python devtools/tracker_selftest.py <randomized.nds> <a real .sav>

Builds three players from one real save (as a template) and walks through a
mini run: starters, a linked route, deaths via the death box (named or the
last PC box), released Pokemon, level caps, progress-gated routes, in-game
trades, and a new run.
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
    loc = {p: i for i, p in enumerate(gd["places"])}
    base = parse_save(open(sav, "rb").read())
    template = base["party"][0]

    def mon(pid, name, route, level, starter=False, **kw):
        m = copy.deepcopy(template)
        m.update(pid=pid, species=sp[name], nickname=name, level=level, hp=20, hp_max=20,
                 met_location=loc[gd["starter_place"] if starter else route], met_level=5 if starter else 3)
        m.update(kw)
        return m

    def save(party, boxes=(), badges=0, name="T"):
        s = copy.deepcopy(base)
        bx = [{"name": f"BOX {i + 1}", "mons": []} for i in range(24)]
        for name_, mons in boxes:
            idx = next((i for i, b in enumerate(bx) if b["name"] == name_), None)
            if idx is None:
                idx = 1
                bx[idx]["name"] = name_
            bx[idx]["mons"] = list(mons)
        s.update(trainer=name, badges=badges, party=party, boxes=bx)
        return s

    st0 = [gd["species"][str(x)]["name"] for x in gd["starters"]]
    state = soullink.new_state(3)
    P1 = save([mon(1, st0[0], None, 10, True), mon(2, "Venipede", "Route 19", 12)], name="Ash")
    P2 = save([mon(3, st0[1], None, 10, True), mon(4, "Lillipup", "Route 19", 12)], name="Misty")
    P3 = save([mon(5, st0[2], None, 10, True)], [("BOX 1", [mon(6, "Wimpod", "Route 19", 12)])], name="Brock")
    for p, s in enumerate((P1, P2, P3)):
        soullink.upload(state, gd, p, s, f"p{p}.sav")
    v = soullink.compute(state, gd)
    links = {L["route"]: L for L in v["links"]}
    print("[linking + progress]")
    check(links["Starter"]["status"] == "alive", "the three starters form one alive link")
    check(links["Route 19"]["status"] == "alive", "Route 19 catches are linked across all players")
    check(any("isn't in Brock's party" in w["text"] for w in v["players"][0]["warnings"]),
          "warns when a partner is boxed while yours is in the party")
    check("Victory Road" not in links and "Floccesy Ranch" in links,
          "with 0 badges the board shows early routes, not Victory Road")
    check(v["players"][0]["cap"] == 15, "level cap 15 with 0 badges")

    print("[death box]")
    P2b = save([mon(3, st0[1], None, 10, True)], [("GRAVE", [mon(4, "Lillipup", "Route 19", 12)])], name="Misty")
    soullink.upload(state, gd, 1, P2b, "p1.sav")
    v = soullink.compute(state, gd)
    check({L["route"]: L for L in v["links"]}["Route 19"]["status"] == "dead", "a Pokemon in the GRAVE box kills its link")
    check(any("is dead" in w["text"] for w in v["players"][0]["warnings"]), "partners are told to release theirs")
    check(v["players"][1]["grave_box"] == "GRAVE", "a box named GRAVE is the death box")
    P3b = save([mon(5, st0[2], None, 10, True)], [("BOX 24", [mon(6, "Wimpod", "Route 19", 12)])], name="Brock")
    soullink.upload(state, gd, 2, P3b, "p2.sav")
    v = soullink.compute(state, gd)
    check(v["players"][2]["grave_box"] == "BOX 24" and any(m["pid"] == 6 for m in v["players"][2]["dead"]),
          "without a GRAVE box, the LAST PC box is the death box")

    print("[level cap + released + trades]")
    trade = gd["trades"][0]
    traded = mon(7, gd["species"][str(trade["gives"])]["name"], "Route 19", 20,
                 met_location=soullink.LINK_TRADE_NPC, tid=trade["ot"])
    P1b = save([mon(1, st0[0], None, 24, True), traded], badges=1, name="Ash")   # Venipede released
    soullink.upload(state, gd, 0, P1b, "p0.sav")
    v = soullink.compute(state, gd)
    links = {L["route"]: L for L in v["links"]}
    check(v["players"][0]["cap"] == 21 and any("over the level cap" in w["text"] for w in v["players"][0]["warnings"]),
          "1 badge -> cap 21, Lv 24 flagged")
    check(links["Route 19"]["members"][0]["mon"]["gone"], "a Pokemon that disappeared from the save counts as released/dead")
    check(trade["route"] in links and links[trade["route"]]["members"][0]["mon"]["pid"] == 7,
          f"a traded Pokemon is detected as its own encounter ('{trade['route']}')")
    check(not any(t["route"] == trade["route"] and 0 in t["need"] for t in v["trades_left"]),
          "a finished trade leaves the 'possible encounters' list for that player")
    check("Virbank City" in links, "1 badge opens Virbank City on the board")

    print("[missed + new run]")
    soullink.mutate(state, gd, lambda s: s["manual"]["missed"].__setitem__("2:Route 20", True))
    v = soullink.compute(state, gd)
    check(next(L for L in v["links"] if L["route"] == "Route 20")["status"] == "failed", "marking a route missed fails it")
    soullink.new_run(state, gd, "wiped at Burgh")
    v = soullink.compute(state, gd)
    check(v["run"] == 2 and all(L["status"] == "open" for L in v["links"]) and v["history"][-1]["reason"] == "wiped at Burgh",
          "new run increments the counter, clears the board, keeps history")
    print()
    print("ALL CHECKS PASSED" if not fails else f"{len(fails)} CHECK(S) FAILED")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
