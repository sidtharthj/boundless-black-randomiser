"""
Soul Link Nuzlocke rules engine.

State (persisted as JSON) holds each player's latest parsed save plus manual
overrides. `compute()` turns that into the board everyone sees:

  * each player's encounter per route = the Pokemon they caught there
    (met location from the save); the ROM's starters count as route "Starter"
  * links: one per route, across all players
  * deaths: Pokemon in the graveyard box, Pokemon that vanished from the save
    (released), or marked dead by hand; one dead member kills the whole link
  * rule checks: level cap, linked partners must share the party, failed
    routes, optional type clause and dupes clause
"""
import time

from . import gamedata

STATE_VERSION = 1
STARTER_ROUTE = "Starter"


def new_state(players=3):
    return {
        "version": STATE_VERSION,
        "run": 1,
        "rev": 1,
        "history": [],
        "settings": {
            "players": [f"Player {i + 1}" for i in range(players)],
            "graveyard": "GRAVE",
            "caps": list(gamedata.DEFAULT_LEVEL_CAPS),
            "type_clause": False,
            "dupes_clause": True,
            "show_tables": False,
        },
        "players": [new_player() for _ in range(players)],
        "manual": {"dead": {}, "alive": {}, "missed": {}, "pick": {}},
        "events": [],
    }


def new_player():
    return {"save": None, "uploaded": None, "filename": None, "seen": {}}


def _key(p, x):
    return f"{p}:{x}"


# ---------------------------------------------------------------- encounters
def _route_of(mon, gd):
    places = gd["places"]
    place = places[mon["met_location"]] if mon["met_location"] < len(places) else f"Location {mon['met_location']}"
    # The starter is received at Lv 5 in the starter town (wild Pokemon there are
    # only via Surf/fishing, at much higher levels).
    if place == gd["starter_place"] and mon["met_level"] <= 5 and not mon.get("egg_location"):
        return STARTER_ROUTE
    return place


def _player_mons(save, gd, graveyard):
    """All non-egg Pokemon in a save, party first, each tagged with where it is."""
    out = []
    for m in save["party"]:
        if not m["is_egg"]:
            out.append(dict(m, where="Party", in_party=True, in_grave=False))
    for b, box in enumerate(save["boxes"]):
        grave = bool(graveyard) and box["name"].strip().lower() == graveyard.strip().lower()
        for m in box["mons"]:
            if not m["is_egg"]:
                out.append(dict(m, where=box["name"], in_party=False, in_grave=grave))
    for m in out:
        m["route"] = _route_of(m, gd)
    return out


def _cap(settings, badges):
    caps = settings["caps"]
    return caps[badges] if badges < len(caps) else None


def compute(state, gd):
    st = state["settings"]
    n = len(state["players"])
    manual = state["manual"]
    species = gd["species"]
    sname = lambda sp: species.get(str(sp), {}).get("name", f"#{sp}")

    players, by_route = [], {}
    for p, pl in enumerate(state["players"]):
        save = pl["save"]
        display = st["players"][p]
        if save and display == f"Player {p + 1}" and save.get("trainer"):
            display = save["trainer"]  # default name -> show the in-game trainer name
        info = {"name": display, "uploaded": pl["uploaded"], "filename": pl["filename"],
                "save": None, "cap": None, "party": [], "warnings": [], "deaths": 0}
        if not save:
            players.append(info)
            continue
        mons = _player_mons(save, gd, st["graveyard"])
        present = {m["pid"] for m in mons}
        # Pokemon that were seen before but are gone now were released -> dead
        for pid, old in pl["seen"].items():
            if int(pid) not in present:
                gone = dict(old, where="Released / gone", in_party=False, in_grave=False, gone=True)
                mons.append(gone)
        for m in mons:
            k = _key(p, m["pid"])
            m["dead"] = (k in manual["dead"] or m.get("in_grave") or m.get("gone", False)) and k not in manual["alive"]
            m["fainted"] = m.get("in_party") and m.get("hp", 1) == 0 and not m["dead"]
            m["name"] = sname(m["species"])
        info["save"] = {k: save[k] for k in ("trainer", "tid", "playtime", "badges", "zone")}
        info["save"]["location"] = gd["zone_place"].get(str(save["zone"]), "")
        info["cap"] = _cap(st, save["badges"])
        # one encounter per route: manual pick, else party first, then box order
        routes = {}
        for m in mons:
            routes.setdefault(m["route"], []).append(m)
        for route, cands in routes.items():
            pick = manual["pick"].get(_key(p, route))
            chosen = next((c for c in cands if c["pid"] == pick), cands[0])
            by_route.setdefault(route, [None] * n)[p] = {
                "mon": chosen, "others": len(cands) - 1,
                "candidates": [{"pid": c["pid"], "name": c["name"], "nickname": c["nickname"],
                                "where": c["where"]} for c in cands] if len(cands) > 1 else []}
        for k in manual["missed"]:
            pp, route = k.split(":", 1)
            if int(pp) == p:
                slot = by_route.setdefault(route, [None] * n)
                if slot[p] is None:
                    slot[p] = {"missed": True}
        info["party"] = [m for m in mons if m.get("in_party")]
        info["deaths"] = sum(1 for m in mons if m["dead"])
        players.append(info)

    # links
    order = {r: i for i, r in enumerate([STARTER_ROUTE] + gd["routes"])}
    links = []
    for route in sorted(by_route, key=lambda r: (order.get(r, 10_000), r)):
        members = by_route[route]
        caught = [m for m in members if m and "mon" in m]
        missed = [m for m in members if m and m.get("missed")]
        if any(m["mon"]["dead"] for m in caught):
            status = "dead"
        elif missed:
            status = "failed"
        elif len(caught) == n:
            status = "alive"
        else:
            status = "partial"
        links.append({"route": route, "status": status, "members": members,
                      "manual_missed": [bool(manual["missed"].get(_key(p, route))) for p in range(n)]})
    link_of = {}
    for L in links:
        for p, m in enumerate(L["members"]):
            if m and "mon" in m:
                link_of[(p, m["mon"]["pid"])] = L

    # rule checks
    families_seen = [set() for _ in range(n)]
    for L in links:
        for p, m in enumerate(L["members"]):
            if m and "mon" in m:
                fam = species.get(str(m["mon"]["species"]), {}).get("family")
                m["dupe"] = st["dupes_clause"] and fam in families_seen[p]
                families_seen[p].add(fam)
    for p, info in enumerate(players):
        if not info["save"]:
            continue
        w = info["warnings"]
        for m in info["party"]:
            L = link_of.get((p, m["pid"]))
            label = f"{m['nickname'] or m['name']} ({m['name']})"
            if info["cap"] is not None and m.get("level", 0) > info["cap"]:
                w.append({"level": "bad", "text": f"{label} is Lv {m['level']}, over the level cap of {info['cap']}."})
            if m["fainted"]:
                w.append({"level": "bad", "text": f"{label} has fainted. If it died, move it to the "
                          f"'{st['graveyard']}' box or mark it dead."})
            if L is None:
                continue
            if L["status"] == "dead" and not m["dead"]:
                w.append({"level": "bad", "text": f"{label}'s link from {L['route']} is dead. Release it or box it for good."})
            elif L["status"] == "failed":
                w.append({"level": "bad", "text": f"{L['route']} failed for someone. {label} must go too."})
            elif L["status"] == "alive":
                for q, other in enumerate(L["members"]):
                    if q != p and other and "mon" in other and players[q]["save"] and not other["mon"].get("in_party"):
                        w.append({"level": "warn", "text": f"{label} is in your party, but its partner "
                                  f"{other['mon']['nickname'] or other['mon']['name']} isn't in "
                                  f"{players[q]['name']}'s party."})
        if st["type_clause"]:
            seen_types = {}
            for m in info["party"]:
                t = species.get(str(m["species"]), {}).get("types", ["?"])[0]
                if t in seen_types:
                    w.append({"level": "warn", "text": f"Type clause: {m['name']} and {seen_types[t]} share the {t} type."})
                seen_types.setdefault(t, m["name"])

    alive = sum(1 for L in links if L["status"] == "alive")
    dead = sum(1 for L in links if L["status"] == "dead")
    return {
        "rev": state["rev"],
        "run": state["run"],
        "settings": st,
        "players": players,
        "links": links,
        "stats": {"alive": alive, "dead": dead, "failed": sum(1 for L in links if L["status"] == "failed"),
                  "routes_used": len(links), "routes_total": len(gd["routes"]) + 1},
        "events": state["events"][-60:],
        "history": state["history"],
    }


# ---------------------------------------------------------------- mutations
def _event(state, text, level="info"):
    state["events"].append({"ts": time.time(), "text": text, "level": level, "rev": state["rev"]})
    state["events"] = state["events"][-300:]


def _diff_events(state, before, after):
    """Turn changes between two computed boards into human-readable events."""
    old = {L["route"]: L for L in before["links"]}
    for L in after["links"]:
        o = old.get(L["route"])
        if L["status"] == "dead" and (o is None or o["status"] != "dead"):
            who = [f"{after['players'][p]['name']}'s {m['mon']['name']}" for p, m in enumerate(L["members"])
                   if m and "mon" in m and m["mon"]["dead"]]
            _event(state, f"💀 The {L['route']} link died ({', '.join(who)}). Its partners must go too.", "death")
        elif L["status"] == "failed" and (o is None or o["status"] != "failed"):
            _event(state, f"✖ {L['route']} failed. Everyone's catch from there must be released.", "death")
        for p, m in enumerate(L["members"]):
            om = o["members"][p] if o and p < len(o["members"]) else None
            if m and "mon" in m and not (om and "mon" in om):
                _event(state, f"{after['players'][p]['name']} caught {m['mon']['name']} on {L['route']}.")
    for p, (a, b) in enumerate(zip(before["players"], after["players"])):
        if a["save"] and b["save"] and b["save"]["badges"] > a["save"]["badges"]:
            _event(state, f"🏅 {b['name']} earned badge #{b['save']['badges']}. "
                          f"New level cap: {b['cap'] if b['cap'] is not None else 'none'}.", "badge")


def mutate(state, gd, fn):
    """Apply fn(state), bump the revision and log what changed on the board."""
    before = compute(state, gd)
    fn(state)
    state["rev"] += 1
    _diff_events(state, before, compute(state, gd))


def upload(state, gd, player, parsed, filename):
    def apply(s):
        pl = s["players"][player]
        pl["save"], pl["uploaded"], pl["filename"] = parsed, time.time(), filename
        for m in _player_mons(parsed, gd, s["settings"]["graveyard"]):
            pl["seen"][str(m["pid"])] = {k: m[k] for k in
                                          ("pid", "species", "nickname", "level", "met_location",
                                           "met_level", "route") if k in m}
    mutate(state, gd, apply)


def new_run(state, gd, reason):
    view = compute(state, gd)
    state["history"].append({
        "run": state["run"], "ended": time.time(), "reason": reason or "",
        "links_alive": view["stats"]["alive"], "links_dead": view["stats"]["dead"],
        "badges": max((p["save"]["badges"] for p in view["players"] if p["save"]), default=0),
    })
    keep_settings = state["settings"]
    fresh = new_state(len(state["players"]))
    fresh["settings"], fresh["history"], fresh["run"] = keep_settings, state["history"], state["run"] + 1
    fresh["rev"] = state["rev"] + 1
    state.clear()
    state.update(fresh)
    _event(state, f"🔁 Run #{state['run']} started.", "badge")
