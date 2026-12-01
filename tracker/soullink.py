"""
Soul Link Nuzlocke rules engine.

State (persisted as JSON) holds each player's latest parsed save plus manual
overrides. `compute()` turns that into the board everyone sees:

  * each player's encounter per route = the Pokemon they caught there
    (met location from the save); the starter counts as route "Starter"
  * links: one per route, across all players
  * deaths: Pokemon in the player's death box (a box named like the setting,
    otherwise their LAST PC box), Pokemon that vanished from the save
    (released), or marked dead by hand; one dead member kills the whole link
  * only routes reachable at the group's progress (badges) are listed
  * rule checks: level cap, linked partners must share the party, failed routes
"""
import time

from . import gamedata

STATE_VERSION = 2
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
        },
        "players": [new_player() for _ in range(players)],
        "manual": {"dead": {}, "alive": {}, "missed": {}, "pick": {}},
    }


def new_player():
    return {"save": None, "uploaded": None, "filename": None, "seen": {}}


def _key(p, x):
    return f"{p}:{x}"


# ---------------------------------------------------------------- encounters
LINK_TRADE_NPC = 30002   # Gen 5 met location of every NPC in-game trade
TRADE_ROUTE_UNKNOWN = "In-game trade"


def _trade_route(mon, gd):
    """Which in-game trade a traded Pokemon came from: partner's trainer ID, then
    the received species' evolution family (two trades share a trainer ID)."""
    fam = lambda sp: gd["species"].get(str(sp), {}).get("family", sp)
    cands = [t for t in gd.get("trades", []) if t["ot"] == mon.get("tid")]
    if len(cands) > 1:
        cands = [t for t in cands if fam(t["gives"]) == fam(mon["species"])] or cands
    return cands[0]["route"] if cands else TRADE_ROUTE_UNKNOWN


def _route_of(mon, gd):
    if mon["met_location"] == LINK_TRADE_NPC:
        return _trade_route(mon, gd)
    places = gd["places"]
    place = places[mon["met_location"]] if mon["met_location"] < len(places) else f"Location {mon['met_location']}"
    # The starter is received at Lv 5 in the starter town (wild Pokemon there are
    # only via Surf/fishing, at much higher levels).
    if place == gd["starter_place"] and mon["met_level"] <= 5 and not mon.get("egg_location"):
        return STARTER_ROUTE
    return place


def grave_box_index(save, graveyard_name):
    """The box whose name matches the setting, otherwise the last PC box."""
    want = (graveyard_name or "").strip().lower()
    for i, box in enumerate(save["boxes"]):
        if want and box["name"].strip().lower() == want:
            return i
    return len(save["boxes"]) - 1


def _player_mons(save, gd, graveyard):
    """All non-egg Pokemon in a save, party first, each tagged with where it is."""
    grave = grave_box_index(save, graveyard)
    out = []
    for m in save["party"]:
        if not m["is_egg"]:
            out.append(dict(m, where="Party", in_party=True, in_grave=False, box=None))
    for b, box in enumerate(save["boxes"]):
        for m in box["mons"]:
            if not m["is_egg"]:
                out.append(dict(m, where=box["name"], in_party=False, in_grave=(b == grave), box=b))
    for m in out:
        m["route"] = _route_of(m, gd)
    return out


def _cap(settings, badges):
    """Boundless Black 2's level caps are fixed by the hack (Normal mode)."""
    caps = gamedata.DEFAULT_LEVEL_CAPS
    return caps[badges] if badges < len(caps) else None


PUBLIC_MON_FIELDS = ("pid", "species", "name", "nickname", "level", "where", "route",
                     "dead", "fainted", "in_party", "gone", "box")


def _public(m):
    return {k: m.get(k) for k in PUBLIC_MON_FIELDS}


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
        info = {"name": display, "uploaded": pl["uploaded"], "save": None, "cap": None,
                "party": [], "boxes": [], "dead": [], "grave_box": None, "warnings": []}
        if not save:
            players.append(info)
            continue
        mons = _player_mons(save, gd, st["graveyard"])
        present = {m["pid"] for m in mons}
        for pid, old in pl["seen"].items():  # seen before, gone now -> released
            if int(pid) not in present:
                mons.append(dict(old, where="Released", in_party=False, in_grave=False, gone=True, box=None))
        for m in mons:
            k = _key(p, m["pid"])
            m["dead"] = bool((k in manual["dead"] or m.get("in_grave") or m.get("gone")) and k not in manual["alive"])
            m["fainted"] = bool(m.get("in_party") and m.get("hp", 1) == 0 and not m["dead"])
            m["name"] = sname(m["species"])
        gi = grave_box_index(save, st["graveyard"])
        info["save"] = {k: save[k] for k in ("trainer", "tid", "playtime", "badges")}
        info["save"]["location"] = gd["zone_place"].get(str(save["zone"]), "")
        info["cap"] = _cap(st, save["badges"])
        info["grave_box"] = save["boxes"][gi]["name"]
        info["party"] = [_public(m) for m in mons if m.get("in_party")]
        info["dead"] = [_public(m) for m in mons if m["dead"]]
        for b, box in enumerate(save["boxes"]):
            box_mons = [_public(m) for m in mons if m.get("box") == b]
            if box_mons or b == gi:
                info["boxes"].append({"name": box["name"], "grave": b == gi, "mons": box_mons})
        # one encounter per route: manual pick, else party first, then box order
        routes = {}
        for m in mons:
            routes.setdefault(m["route"], []).append(m)
        for route, cands in routes.items():
            pick = manual["pick"].get(_key(p, route))
            chosen = next((c for c in cands if c["pid"] == pick), cands[0])
            by_route.setdefault(route, [None] * n)[p] = {
                "mon": _public(chosen),
                "candidates": [_public(c) for c in cands] if len(cands) > 1 else []}
        for k in manual["missed"]:
            pp, route = k.split(":", 1)
            if int(pp) == p:
                slot = by_route.setdefault(route, [None] * n)
                if slot[p] is None:
                    slot[p] = {"missed": True}
        info["_mons"] = mons
        players.append(info)

    # routes reachable at the group's progress (+ anything already used)
    badges = max((pl["save"]["badges"] for pl in players if pl["save"]), default=0)
    reachable = [STARTER_ROUTE] + [r for r in gd["routes"] if gamedata.route_badges(r) <= badges]
    order = {r: i for i, r in enumerate([STARTER_ROUTE] + gd["routes"])}
    shown = sorted(set(reachable) | set(by_route), key=lambda r: (order.get(r, 10_000), r))

    links = []
    for route in shown:
        members = by_route.get(route, [None] * n)
        caught = [m for m in members if m and "mon" in m]
        if any(m["mon"]["dead"] for m in caught):
            status = "dead"
        elif any(m and m.get("missed") for m in members):
            status = "failed"
        elif len(caught) == n:
            status = "alive"
        elif caught:
            status = "partial"
        else:
            status = "open"
        links.append({"route": route, "status": status, "members": members})
    link_of = {}
    for L in links:
        for p, m in enumerate(L["members"]):
            if m and "mon" in m:
                link_of[(p, m["mon"]["pid"])] = L

    # encounters still to do on reachable routes, plus in-game trades
    uploaded = [p for p, pl in enumerate(players) if pl["save"]]
    left, trades_left = [], []
    for L in links:
        if L["route"] == STARTER_ROUTE or L["route"] not in reachable:
            continue
        need = [p for p in uploaded if L["members"][p] is None]
        if need and L["status"] not in ("dead", "failed"):
            left.append({"route": L["route"], "need": need})
    for t in gd.get("trades", []):
        members = by_route.get(t["route"], [None] * n)
        need = [p for p in uploaded if members[p] is None]
        if need:
            trades_left.append({"route": t["route"], "need": need})

    # rule checks
    for p, info in enumerate(players):
        mons = info.pop("_mons", [])
        if not info["save"]:
            continue
        w = info["warnings"]
        for m in (x for x in mons if x.get("in_party")):
            L = link_of.get((p, m["pid"]))
            label = f"{m['nickname'] or m['name']} ({m['name']})"
            if info["cap"] is not None and m.get("level", 0) > info["cap"]:
                w.append({"level": "bad", "text": f"{label} is Lv {m['level']}, over the level cap of {info['cap']}."})
            if m["fainted"]:
                w.append({"level": "bad", "text": f"{label} had fainted when you saved. If it died, put it in "
                          f"your death box ({info['grave_box']}) or mark it dead."})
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

    return {
        "rev": state["rev"],
        "run": state["run"],
        "settings": st,
        "badges": badges,
        "players": players,
        "links": links,
        "left": left,
        "trades_left": trades_left,
        "dead_count": sum(len(p["dead"]) for p in players),
        "history": state["history"],
    }


# ---------------------------------------------------------------- mutations
def mutate(state, gd, fn):
    fn(state)
    state["rev"] += 1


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
        "links_alive": sum(1 for L in view["links"] if L["status"] == "alive"),
        "links_dead": sum(1 for L in view["links"] if L["status"] == "dead"),
        "badges": view["badges"],
    })
    keep_settings = state["settings"]
    fresh = new_state(len(state["players"]))
    fresh["settings"], fresh["history"], fresh["run"] = keep_settings, state["history"], state["run"] + 1
    fresh["rev"] = state["rev"] + 1
    state.clear()
    state.update(fresh)


def migrate(state):
    """Bring a state file from an older tracker version up to date."""
    st = state.setdefault("settings", {})
    for k in ("type_clause", "dupes_clause", "show_tables", "caps"):
        st.pop(k, None)
    state.pop("events", None)
    state["version"] = STATE_VERSION
    return state
