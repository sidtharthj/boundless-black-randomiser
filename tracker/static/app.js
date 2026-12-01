"use strict";
// Soul Link tracker front-end. All save-derived text goes in via textContent.

const $ = (s) => document.querySelector(s);
function h(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v == null) continue;
    if (k === "class") e.className = v;
    else if (k === "text") e.textContent = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat(Infinity)) {
    if (c == null || c === false) continue;
    e.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return e;
}

let KEY = localStorage.getItem("soullink-key") || "";
let GD = null, VIEW = null, REV = null, SEEN_EVENT_REV = null;
const STATUS_LABEL = { alive: "Linked ✓", partial: "Waiting", dead: "Dead", failed: "Failed", open: "Open" };

// ------------------------------------------------------------------ api
async function api(path, opts = {}) {
  const r = await fetch(path, { ...opts, headers: { ...(opts.headers || {}), "X-Room-Key": KEY } });
  if (r.status === 401) { await askPassword(); return api(path, opts); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || r.statusText);
  return data;
}
const post = (path, body) => api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

// ------------------------------------------------------------------ helpers
const spName = (sp) => (GD.species[sp] || {}).name || `#${sp}`;
function sprite(sp, cls = "sprite") {
  const img = h("img", { class: cls, alt: "", loading: "lazy" });
  const dex = (GD.species[sp] || {}).dex;
  if (dex) img.src = `https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/${dex}.png`;
  img.onerror = () => { img.style.visibility = "hidden"; };
  return img;
}
function ago(ts) {
  if (!ts) return "never";
  const s = Math.max(0, Date.now() / 1000 - ts);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return `${Math.floor(s / 86400)} d ago`;
}
function toast(text, bad = false) {
  const t = h("div", { class: "toast" + (bad ? " bad" : ""), text });
  $("#toasts").append(t);
  setTimeout(() => t.remove(), 6000);
}
const monLabel = (m) => (m.nickname && m.nickname !== m.name ? m.nickname : m.name);

// ------------------------------------------------------------------ render
function render() {
  renderChips();
  renderPlayers();
  renderBoard();
  renderGraveyard();
  renderEvents();
  renderHistory();
}

function renderChips() {
  const s = VIEW.stats;
  $("#chips").replaceChildren(
    h("span", { class: "chip run" }, "Run ", h("b", { text: `#${VIEW.run}` })),
    h("span", { class: "chip good" }, "Links alive ", h("b", { text: s.alive })),
    h("span", { class: "chip bad" }, "Dead ", h("b", { text: s.dead })),
    h("span", { class: "chip warn" }, "Failed ", h("b", { text: s.failed })),
    h("span", { class: "chip" }, "Routes used ", h("b", { text: `${s.routes_used}/${s.routes_total}` })),
  );
}

function renderPlayers() {
  const root = $("#players");
  root.replaceChildren(...VIEW.players.map((p, i) => {
    const sv = p.save;
    const input = h("input", { type: "file", accept: ".sav,.dsv", onchange: (e) => upload(i, e.target.files[0]) });
    const head = h("div", { class: "pcard-head" },
      h("div", {},
        h("div", { class: "pname", text: p.name }),
        h("div", { class: "pmeta", text: sv ? `${sv.trainer} · TID ${sv.tid} · ${sv.playtime} · ${sv.location || "?"}` : "No save uploaded yet" }),
        sv ? h("div", { class: "badges", title: `${sv.badges} badge(s)` },
          ...Array.from({ length: 8 }, (_, k) => h("span", { class: "badge-dot" + (k < sv.badges ? " on" : "") }))) : null,
      ),
      sv ? h("span", { class: "cap", text: p.cap != null ? `Level cap ${p.cap}` : "No level cap" }) : null,
    );
    const up = h("div", { class: "upload" },
      h("label", { class: "btn primary small" }, "⬆ Upload .sav", input),
      h("span", { class: "uploaded", text: p.uploaded ? `updated ${ago(p.uploaded)}` : "" }));
    let party;
    if (!sv) party = h("div", { class: "nosave", text: "Upload this player's .sav (melonDS saves it next to the ROM)." });
    else {
      const slots = p.party.map((m) => {
        const over = p.cap != null && m.level > p.cap;
        const pct = m.hp_max ? Math.round((100 * m.hp) / m.hp_max) : 0;
        return h("div", { class: "slot" + (over ? " over" : "") + (m.dead ? " dead" : ""), title: `${m.name} · met ${m.route}` },
          sprite(m.species),
          h("div", { class: "nm", text: monLabel(m) }),
          h("div", { class: "lv", text: `Lv ${m.level}${m.fainted ? " · fainted" : ""}` }),
          h("div", { class: "hp" }, h("i", { style: `width:${pct}%;${pct < 25 ? "background:var(--bad)" : pct < 50 ? "background:var(--warn)" : ""}` })));
      });
      while (slots.length < 6) slots.push(h("div", { class: "slot empty", text: "—" }));
      party = h("div", { class: "party" }, slots);
    }
    const warns = p.warnings.length ? h("ul", { class: "warnings" },
      p.warnings.map((w) => h("li", { class: w.level, text: w.text }))) : null;
    return h("article", { class: "pcard" }, head, up, party, warns);
  }));
}

function cellFor(link, p) {
  const m = link.members[p];
  let cell;
  if (m && m.mon) {
    const mon = m.mon;
    const sub = [mon.nickname && mon.nickname !== mon.name ? mon.name : null, mon.level ? `Lv ${mon.level}` : null, mon.where]
      .filter(Boolean).join(" · ");
    cell = h("div", { class: "cell" + (mon.dead ? " dead" : "") },
      sprite(mon.species, "sprite sm"),
      h("div", { class: "txt" }, h("span", { class: "t1", text: monLabel(mon) }), h("span", { class: "t2", text: sub }),
        m.mon.dupe || m.dupe ? h("span", { class: "dupe", text: "dupe (dupes clause)" }) : null,
        m.others ? h("span", { class: "t2", text: `+${m.others} more caught here` }) : null));
  } else if (m && m.missed) {
    cell = h("div", { class: "cell missed", text: "✖ missed" });
  } else {
    cell = h("div", { class: "cell none", text: "—" });
  }
  cell.addEventListener("click", (e) => openMenu(e, link, p));
  return cell;
}

function renderBoard() {
  const showAll = $("#show-all").checked;
  let links = VIEW.links.slice();
  if (showAll) {
    const used = new Set(links.map((l) => l.route));
    const n = VIEW.players.length;
    for (const r of GD.routes) if (!used.has(r))
      links.push({ route: r, status: "open", members: Array(n).fill(null), manual_missed: Array(n).fill(false) });
    const order = new Map(GD.routes.map((r, i) => [r, i]));
    links.sort((a, b) => (order.get(a.route) ?? 1e4) - (order.get(b.route) ?? 1e4));
  }
  const head = h("tr", {}, h("th", { text: "Route" }), VIEW.players.map((p) => h("th", { text: p.name })), h("th", { text: "Link" }));
  const rows = links.map((L) => {
    const pool = VIEW.settings.show_tables && GD.encounters[L.route] ? h("div", { class: "pool" },
      Object.entries(GD.encounters[L.route]).map(([meth, mons]) =>
        [h("span", { class: "m", text: meth }), mons.map((sp) => { const i = sprite(sp); i.title = spName(sp); return i; })])) : null;
    return h("tr", { class: L.status },
      h("td", {}, L.route, pool),
      L.members.map((_, p) => h("td", {}, cellFor(L, p))),
      h("td", {}, h("span", { class: `status ${L.status}`, text: STATUS_LABEL[L.status] || L.status })));
  });
  $("#board").replaceChildren(h("thead", {}, head), h("tbody", {}, rows));
}

function renderGraveyard() {
  const dead = VIEW.links.filter((l) => l.status === "dead" || l.status === "failed");
  if (!dead.length) return $("#graveyard").replaceChildren(h("div", { class: "empty-note", text: "No losses yet. Keep it that way." }));
  $("#graveyard").replaceChildren(...dead.map((L) => h("div", { class: "grave" },
    h("span", { class: "route", text: L.route }),
    h("span", { class: `status ${L.status}`, text: STATUS_LABEL[L.status] }),
    h("div", { class: "mons" }, L.members.map((m) => (m && m.mon ? sprite(m.mon.species, "sprite sm") : null))),
    h("span", { class: "pmeta", text: L.members.map((m, p) => (m && m.mon ? `${VIEW.players[p].name}: ${monLabel(m.mon)}` : null)).filter(Boolean).join(" · ") }))));
}

function renderEvents() {
  const evs = VIEW.events.slice().reverse();
  $("#events").replaceChildren(...(evs.length ? evs.map((e) => h("li", { class: e.level },
    h("time", { text: new Date(e.ts * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) }), e.text))
    : [h("li", { text: "Nothing yet. Upload a save to start." })]));
}

function renderHistory() {
  const hs = VIEW.history || [];
  $("#history-panel").hidden = !hs.length;
  $("#history").replaceChildren(...hs.slice().reverse().map((r) => h("li", {
    text: `Run #${r.run} · ended ${new Date(r.ended * 1000).toLocaleDateString()} · ${r.badges} badges · ` +
      `${r.links_alive} links alive, ${r.links_dead} dead${r.reason ? ` · "${r.reason}"` : ""}` })));
}

// ------------------------------------------------------------------ cell menu
function openMenu(ev, link, p) {
  ev.stopPropagation();
  const m = link.members[p];
  const items = [h("div", { class: "label", text: `${VIEW.players[p].name} · ${link.route}` })];
  const act = (label, body) => items.push(h("button", { text: label, onclick: async () => {
    closeMenu();
    try { await post("/api/action", { player: p, ...body }); await refresh(true); } catch (e) { toast(e.message, true); }
  } }));
  if (m && m.mon) {
    if (m.mon.dead) act("✓ Mark alive (undo death)", { type: "alive", pid: m.mon.pid });
    else act("✝ Mark dead", { type: "dead", pid: m.mon.pid });
    for (const c of m.candidates || []) if (c.pid !== m.mon.pid)
      act(`↺ Count ${c.nickname || c.name} (${c.where}) as this route's catch`, { type: "pick", pid: c.pid, route: link.route });
  } else if (m && m.missed) {
    act("↩ Undo 'missed'", { type: "unmissed", route: link.route });
  } else {
    act("✖ Mark encounter missed / fled / fainted", { type: "missed", route: link.route });
  }
  const menu = $("#menu");
  menu.replaceChildren(...items);
  menu.hidden = false;
  const x = Math.min(ev.clientX, window.innerWidth - 260), y = Math.min(ev.clientY, window.innerHeight - 40 * items.length);
  menu.style.left = `${x}px`; menu.style.top = `${y}px`;
}
function closeMenu() { $("#menu").hidden = true; }
document.addEventListener("click", closeMenu);

// ------------------------------------------------------------------ modals
function modal(title, body, actions) {
  return new Promise((resolve) => {
    const close = (v) => { bg.remove(); resolve(v); };
    const bg = h("div", { class: "modal-bg" },
      h("div", { class: "modal" }, h("h2", { text: title }), body,
        h("div", { class: "row" }, actions.map(([label, cls, val]) => h("button", { class: `btn ${cls}`, text: label, onclick: () => close(val()) })))));
    $("#modal-root").append(bg);
    const first = bg.querySelector("input"); if (first) first.focus();
  });
}

let PW_PROMPT = null;  // one shared prompt, however many requests hit 401 at once
function askPassword() {
  if (!PW_PROMPT) {
    PW_PROMPT = (async () => {
      const inp = h("input", { type: "password", placeholder: "Room password" });
      await modal("This room is password-protected", h("div", { class: "field" },
        h("label", { text: "Ask the host for the room password." }), inp), [["Enter", "primary", () => true]]);
      KEY = inp.value;
      localStorage.setItem("soullink-key", KEY);
    })().finally(() => { PW_PROMPT = null; });
  }
  return PW_PROMPT;
}

async function openSettings() {
  const st = VIEW.settings;
  const names = st.players.map((n) => h("input", { type: "text", value: n, maxlength: 24 }));
  const grave = h("input", { type: "text", value: st.graveyard, maxlength: 20 });
  const caps = h("input", { type: "text", value: st.caps.join(", ") });
  const box = (k, label) => { const c = h("input", { type: "checkbox" }); c.checked = !!st[k]; return [c, h("label", { class: "check" }, c, label)]; };
  const [tc, tcL] = box("type_clause", "Type clause: warn when two Pokémon in a party share a primary type");
  const [dc, dcL] = box("dupes_clause", "Dupes clause: flag catches whose evolution family you already have");
  const [sh, shL] = box("show_tables", "Show each route's possible encounters on the board (spoilers!)");
  const nameList = h("div", { class: "field" }, h("label", { text: "Players (2–8). Changing the count clears the removed players' saves." }), names);
  const addBtn = h("button", { class: "btn small", text: "+ Add player", onclick: () => {
    if (nameList.querySelectorAll("input").length < 8) nameList.append(h("input", { type: "text", value: `Player ${nameList.querySelectorAll("input").length + 1}`, maxlength: 24 })); } });
  const delBtn = h("button", { class: "btn small", text: "− Remove last", onclick: () => {
    const all = nameList.querySelectorAll("input"); if (all.length > 2) all[all.length - 1].remove(); } });
  const ok = await modal("Settings", h("div", {},
    nameList, h("div", { class: "row", style: "justify-content:flex-start;margin:6px 0 12px" }, addBtn, delBtn),
    h("div", { class: "field" }, h("label", { text: "Graveyard box name" }), grave,
      h("div", { class: "hint", text: "Any Pokémon in a box with this name counts as dead." })),
    h("div", { class: "field" }, h("label", { text: "Level caps by number of badges (0, 1, 2, …)" }), caps,
      h("div", { class: "hint", text: "Default is Boundless Black 2 Normal mode. Adjust for Easy/Challenge." })),
    h("div", { class: "field" }, tcL, dcL, shL)),
    [["Cancel", "ghost", () => false], ["Save", "primary", () => true]]);
  if (!ok) return;
  try {
    await post("/api/settings", {
      players: [...nameList.querySelectorAll("input")].map((i) => i.value.trim()),
      graveyard: grave.value.trim() || "GRAVE",
      caps: caps.value.split(/[ ,]+/).filter(Boolean).map(Number).filter((n) => n > 0),
      type_clause: tc.checked, dupes_clause: dc.checked, show_tables: sh.checked,
    });
    await refresh(true);
    toast("Settings saved.");
  } catch (e) { toast(e.message, true); }
}

async function newRun() {
  const reason = h("input", { type: "text", placeholder: "e.g. wiped to Burgh", maxlength: 200 });
  const ok = await modal(`End run #${VIEW.run} and start a new one?`, h("div", { class: "field" },
    h("label", { text: "This clears everyone's saves, links and deaths. The run is kept in Past runs." }), reason),
    [["Cancel", "ghost", () => false], ["Start new run", "danger", () => true]]);
  if (!ok) return;
  try { await post("/api/newrun", { reason: reason.value.trim() }); await refresh(true); toast(`Run #${VIEW.run} started. Good luck!`); }
  catch (e) { toast(e.message, true); }
}

// ------------------------------------------------------------------ upload / refresh
async function upload(p, file) {
  if (!file) return;
  try {
    const buf = await file.arrayBuffer();
    const res = await api(`/api/upload?player=${p}&name=${encodeURIComponent(file.name)}`,
      { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: buf });
    toast(`Save uploaded for ${VIEW.players[p].name} (${res.trainer}).`);
    await refresh(true);
  } catch (e) { toast(`Upload failed: ${e.message}`, true); }
}

function notifyNewEvents() {
  const evs = VIEW.events || [];
  const maxRev = evs.reduce((m, e) => Math.max(m, e.rev || 0), 0);
  if (SEEN_EVENT_REV === null) { SEEN_EVENT_REV = maxRev; return; }
  for (const e of evs) if ((e.rev || 0) > SEEN_EVENT_REV && (e.level === "death" || e.level === "badge")) {
    toast(e.text, e.level === "death");
    if (e.level === "death" && "Notification" in window && Notification.permission === "granted")
      new Notification("Soul Link", { body: e.text, icon: "/icon.png" });
  }
  SEEN_EVENT_REV = Math.max(SEEN_EVENT_REV, maxRev);
}

async function refresh(force = false) {
  const data = await api(`/api/state${force || REV === null ? "" : `?since=${REV}`}`);
  if (data.unchanged) return;
  VIEW = data; REV = data.rev;
  notifyNewEvents();
  render();
}

async function start() {
  GD = await api("/api/gamedata");
  $("#romcrc").textContent = `ROM ${GD.rom_crc}`;
  await refresh(true);
  setInterval(() => refresh().catch(() => {}), 4000);
}

$("#btn-settings").addEventListener("click", openSettings);
$("#btn-newrun").addEventListener("click", newRun);
$("#show-all").addEventListener("change", () => VIEW && renderBoard());
$("#btn-notify").addEventListener("click", async () => {
  if (!("Notification" in window)) return toast("This browser doesn't support notifications.", true);
  const p = await Notification.requestPermission();
  toast(p === "granted" ? "You'll get a notification when a linked Pokémon dies." : "Notifications are blocked in this browser.");
});
start().catch((e) => toast(`Can't reach the tracker: ${e.message}`, true));
