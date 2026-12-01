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
let GD = null, VIEW = null, REV = null;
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
  setTimeout(() => t.remove(), 5000);
}
const monLabel = (m) => (m.nickname && m.nickname !== m.name ? m.nickname : m.name);
const linkOf = (route) => VIEW.links.find((l) => l.route === route);

// A clickable Pokemon tile (party, boxes, graveyard) that opens its link.
function monTile(m, extraClass = "") {
  return h("button", { class: `tile ${extraClass}${m.dead ? " dead" : ""}`,
    title: m.route ? `${m.name} · caught on ${m.route}` : m.name, onclick: () => openLink(m.route) },
    sprite(m.species),
    h("span", { class: "nm", text: monLabel(m) }),
    h("span", { class: "lv", text: m.level ? `Lv ${m.level}` : "" }));
}

// ------------------------------------------------------------------ render
function render() {
  $("#run").textContent = `Run #${VIEW.run}`;
  $("#dead-count").textContent = VIEW.dead_count ? `(${VIEW.dead_count})` : "";
  $("#progress").textContent = `Routes still needing an encounter · ${VIEW.badges} badge${VIEW.badges === 1 ? "" : "s"}`;
  renderPlayers();
  renderBoard();
  renderHistory();
}

function renderPlayers() {
  $("#players").replaceChildren(...VIEW.players.map((p, i) => {
    const sv = p.save;
    const input = h("input", { type: "file", accept: ".sav,.dsv", onchange: (e) => upload(i, e.target.files[0]) });
    const head = h("div", { class: "pcard-head" },
      h("div", {},
        h("div", { class: "pname", text: p.name }),
        h("div", { class: "pmeta", text: sv ? `${sv.trainer} · TID ${sv.tid} · ${sv.playtime} · ${sv.location || "?"}` : "No save uploaded yet" }),
        sv ? h("div", { class: "badges", title: `${sv.badges} badge(s)` },
          Array.from({ length: 8 }, (_, k) => h("span", { class: "badge-dot" + (k < sv.badges ? " on" : "") }))) : null),
      sv ? h("span", { class: "cap", text: p.cap != null ? `Level cap ${p.cap}` : "No level cap" }) : null);
    const up = h("div", { class: "upload" },
      h("label", { class: "btn primary small" }, "⬆ Upload .sav", input),
      h("span", { class: "uploaded", text: p.uploaded ? `saved ${ago(p.uploaded)}` : "" }),
      sv ? h("button", { class: "btn ghost small", text: "Remove save", onclick: () => removeSave(i) }) : null);
    let party;
    if (!sv) party = h("div", { class: "nosave", text: "Save in-game, then upload your .sav (melonDS keeps it next to the ROM)." });
    else {
      const slots = p.party.map((m) => {
        const t = monTile(m, "slot");
        if (p.cap != null && m.level > p.cap) t.classList.add("over");
        return t;
      });
      while (slots.length < 6) slots.push(h("div", { class: "slot empty", text: "—" }));
      party = h("div", { class: "party" }, slots);
    }
    const warns = p.warnings.length ? h("ul", { class: "warnings" }, p.warnings.map((w) => h("li", { class: w.level, text: w.text }))) : null;
    return h("article", { class: "pcard" }, head, up, party, warns);
  }));
}

function cellFor(link, p) {
  const m = link.members[p];
  if (m && m.mon) {
    const mon = m.mon;
    const sub = [mon.nickname && mon.nickname !== mon.name ? mon.name : null, mon.level ? `Lv ${mon.level}` : null, mon.where]
      .filter(Boolean).join(" · ");
    return h("button", { class: "cell" + (mon.dead ? " dead" : ""), onclick: () => openLink(link.route) },
      sprite(mon.species, "sprite sm"),
      h("span", { class: "txt" }, h("span", { class: "t1", text: monLabel(mon) }), h("span", { class: "t2", text: sub })));
  }
  const missed = m && m.missed;
  const cell = h("button", { class: "cell " + (missed ? "missed" : "none"), text: missed ? "✖ missed" : "—" });
  cell.addEventListener("click", (e) => openMenu(e, link, p));
  return cell;
}

function renderBoard() {
  const head = h("tr", {}, h("th", { text: "Route" }), VIEW.players.map((p) => h("th", { text: p.name })), h("th", { text: "Link" }));
  const open = VIEW.links.filter((L) => L.status === "open" || L.status === "partial");
  if (!open.length) {
    $("#board").replaceChildren(h("tbody", {}, h("tr", {}, h("td", { class: "empty-note",
      text: "Every reachable route has its encounters. Get another badge to open more." }))));
    return;
  }
  const rows = open.map((L) => h("tr", { class: L.status },
    h("td", { text: L.route }),
    L.members.map((_, p) => h("td", {}, cellFor(L, p))),
    h("td", {}, h("span", { class: `status ${L.status}`, text: STATUS_LABEL[L.status] || L.status }))));
  $("#board").replaceChildren(h("thead", {}, head), h("tbody", {}, rows));
}

function renderHistory() {
  const hs = VIEW.history || [];
  $("#history-panel").hidden = !hs.length;
  $("#history").replaceChildren(...hs.slice().reverse().map((r) => h("li", {
    text: `Run #${r.run} · ended ${new Date(r.ended * 1000).toLocaleDateString()} · ${r.badges} badges · ` +
      `${r.links_alive} links alive, ${r.links_dead} dead${r.reason ? ` · "${r.reason}"` : ""}` })));
}

// ------------------------------------------------------------------ modals
function modal(title, body, actions = [["Close", "ghost", () => false]], wide = false) {
  return new Promise((resolve) => {
    const close = (v) => { bg.remove(); resolve(v); };
    const bg = h("div", { class: "modal-bg", onclick: (e) => { if (e.target === bg) close(false); } },
      h("div", { class: "modal" + (wide ? " wide" : "") }, h("h2", { text: title }), body,
        h("div", { class: "row" }, actions.map(([label, cls, val]) => h("button", { class: `btn ${cls}`, text: label, onclick: () => close(val()) })))));
    $("#modal-root").append(bg);
    const first = bg.querySelector("input[type=text], input[type=password]"); if (first) first.focus();
  });
}
const closeModals = () => $("#modal-root").replaceChildren();

async function doAction(p, body, reopenRoute) {
  try {
    await post("/api/action", { player: p, ...body });
    await refresh(true);
    if (reopenRoute) { closeModals(); openLink(reopenRoute); }
  } catch (e) { toast(e.message, true); }
}

// Everything linked to one route, side by side for all players.
function openLink(route) {
  const L = route ? linkOf(route) : null;
  if (!L) return toast("This Pokémon isn't linked to a route (e.g. it came from an in-game trade).");
  const cols = VIEW.players.map((p, i) => {
    const m = L.members[i];
    if (m && m.mon) {
      const mon = m.mon;
      const state = mon.gone ? "Released" : mon.dead ? "Dead" : "Alive";
      return h("div", { class: "lcol" + (mon.dead ? " dead" : "") },
        h("div", { class: "lplayer", text: p.name }),
        sprite(mon.species, "sprite lg"),
        h("div", { class: "nm", text: monLabel(mon) }),
        h("div", { class: "pmeta", text: [mon.nickname && mon.nickname !== mon.name ? mon.name : null, mon.level ? `Lv ${mon.level}` : null, mon.where].filter(Boolean).join(" · ") }),
        h("span", { class: `status ${mon.dead ? "dead" : "alive"}`, text: state }),
        (m.candidates || []).filter((c) => c.pid !== mon.pid).map((c) =>
          h("button", { class: "btn small ghost", text: `Count ${monLabel(c)} instead`, onclick: () => doAction(i, { type: "pick", pid: c.pid, route }, route) })));
    }
    return h("div", { class: "lcol empty" },
      h("div", { class: "lplayer", text: p.name }),
      h("div", { class: "pmeta", text: m && m.missed ? "✖ Missed / fled" : p.save ? "No catch here yet" : "No save uploaded" }),
      m && m.missed ? h("button", { class: "btn small", text: "Undo missed", onclick: () => doAction(i, { type: "unmissed", route }, route) })
        : p.save ? h("button", { class: "btn small ghost", text: "Mark missed", onclick: () => doAction(i, { type: "missed", route }, route) }) : null);
  });
  const title = route === "Starter" ? "Starters" : `Caught on ${route}`;
  modal(`${title} · ${STATUS_LABEL[L.status] || L.status}`, h("div", { class: "lcols" }, cols));
}

function openBoxes() {
  let current = 0;
  const body = h("div", {});
  const draw = () => {
    const p = VIEW.players[current];
    const tabs = h("div", { class: "tabs" }, VIEW.players.map((pl, i) =>
      h("button", { class: "btn small" + (i === current ? " primary" : " ghost"), text: pl.name, onclick: () => { current = i; draw(); } })));
    const boxes = !p.save ? [h("div", { class: "empty-note", text: "No save uploaded yet." })]
      : p.boxes.map((b) => h("div", { class: "box" },
        h("div", { class: "box-head" }, h("b", { text: b.name }), b.grave ? h("span", { class: "tag bad", text: "death box" }) : null),
        b.mons.length ? h("div", { class: "box-grid" }, b.mons.map((m) => monTile(m))) : h("div", { class: "empty-note", text: "Empty" })));
    body.replaceChildren(tabs, ...boxes);
  };
  draw();
  modal("PC boxes", body, undefined, true);
}

function openGraveyard() {
  const cols = VIEW.players.map((p) => h("div", { class: "gcol" },
    h("div", { class: "lplayer", text: p.name }),
    h("div", { class: "pmeta", text: p.save ? `Death box: ${p.grave_box}` : "No save uploaded" }),
    p.dead.length ? h("div", { class: "box-grid" }, p.dead.map((m) => monTile(m))) : h("div", { class: "empty-note", text: "No deaths." })));
  modal("Graveyard", h("div", { class: "gcols" }, cols), undefined, true);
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
  const nameList = h("div", { class: "field" }, h("label", { text: "Players (2–8)" }),
    st.players.map((n) => h("input", { type: "text", value: n, maxlength: 24 })));
  const grave = h("input", { type: "text", value: st.graveyard, maxlength: 20 });
  const addBtn = h("button", { class: "btn small", text: "+ Add player", onclick: () => {
    const n = nameList.querySelectorAll("input").length;
    if (n < 8) nameList.append(h("input", { type: "text", value: `Player ${n + 1}`, maxlength: 24 })); } });
  const delBtn = h("button", { class: "btn small", text: "− Remove last", onclick: () => {
    const all = nameList.querySelectorAll("input"); if (all.length > 2) all[all.length - 1].remove(); } });
  const resetBtn = h("button", { class: "btn danger small", text: "↺ Reset tracker",
    onclick: () => { closeModals(); resetTracker(); } });
  const ok = await modal("Settings", h("div", {},
    nameList, h("div", { class: "row", style: "justify-content:flex-start;margin:6px 0 12px" }, addBtn, delBtn),
    h("div", { class: "field" }, h("label", { text: "Death box name" }), grave,
      h("div", { class: "hint", text: "Pokémon in a box with this name are dead. A player without a box of that name uses their LAST PC box as their death box." })),
    h("div", { class: "danger-zone" }, h("label", { text: "Danger zone" }),
      h("div", { class: "row", style: "justify-content:flex-start" }, resetBtn),
      h("div", { class: "hint", text: "Resets the run to #1 and clears all saves, links, deaths and run history (player names and the death-box name stay). Use it to undo test runs." }))),
    [["Cancel", "ghost", () => false], ["Save", "primary", () => true]]);
  if (!ok) return;
  try {
    await post("/api/settings", {
      players: [...nameList.querySelectorAll("input")].map((i) => i.value.trim()),
      graveyard: grave.value.trim(),
    });
    await refresh(true);
    toast("Settings saved.");
  } catch (e) { toast(e.message, true); }
}

async function removeSave(p) {
  const ok = await modal(`Remove ${VIEW.players[p].name}'s save?`, h("div", { class: "field" },
    h("label", { text: "Clears their uploaded save, party and boxes from the tracker. You can upload again any time." })),
    [["Cancel", "ghost", () => false], ["Remove save", "danger", () => true]]);
  if (!ok) return;
  await doAction(p, { type: "clear" });
}

async function resetTracker() {
  const ok = await modal("Reset the tracker?", h("div", { class: "field" },
    h("label", { text: "Sets the run back to #1 and clears everyone's saves, links, deaths and the Past runs history. "
      + "Player names and the death-box name are kept. This can't be undone." })),
    [["Cancel", "ghost", () => false], ["Reset to run #1", "danger", () => true]]);
  if (!ok) return;
  try { await post("/api/reset", {}); await refresh(true); toast("Tracker reset — back to run #1."); }
  catch (e) { toast(e.message, true); }
}

async function newRun() {
  const reason = h("input", { type: "text", placeholder: "e.g. wiped to Burgh", maxlength: 200 });
  const ok = await modal(`End run #${VIEW.run} and start a new one?`, h("div", { class: "field" },
    h("label", { text: "This clears everyone's saves, links and deaths. The run is kept under Past runs." }), reason),
    [["Cancel", "ghost", () => false], ["Start new run", "danger", () => true]]);
  if (!ok) return;
  try { await post("/api/newrun", { reason: reason.value.trim() }); await refresh(true); toast(`Run #${VIEW.run} started. Good luck!`); }
  catch (e) { toast(e.message, true); }
}

// ------------------------------------------------------------------ board cell menu (empty cells)
function openMenu(ev, link, p) {
  ev.stopPropagation();
  const m = link.members[p];
  if (!VIEW.players[p].save) return toast("Upload a save for this player first.");
  const items = [h("div", { class: "label", text: `${VIEW.players[p].name} · ${link.route}` })];
  const act = (label, body) => items.push(h("button", { text: label, onclick: () => { closeMenu(); doAction(p, body); } }));
  if (m && m.missed) act("↩ Undo 'missed'", { type: "unmissed", route: link.route });
  else act("✖ Mark encounter missed / fled / fainted", { type: "missed", route: link.route });
  const menu = $("#menu");
  menu.replaceChildren(...items);
  menu.hidden = false;
  menu.style.left = `${Math.min(ev.clientX, window.innerWidth - 260)}px`;
  menu.style.top = `${Math.min(ev.clientY, window.innerHeight - 90)}px`;
}
function closeMenu() { $("#menu").hidden = true; }
document.addEventListener("click", closeMenu);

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

async function refresh(force = false) {
  const data = await api(`/api/state${force || REV === null ? "" : `?since=${REV}`}`);
  if (data.unchanged) return;
  VIEW = data; REV = data.rev;
  render();
}

async function start() {
  GD = await api("/api/gamedata");
  $("#romcrc").textContent = `ROM ${GD.rom_crc}`;
  await refresh(true);
  setInterval(() => refresh().catch(() => {}), 5000);
}

// Persistent, explain-yourself failure state. A silently empty page (which is
// what a dropped API call used to look like) is the worst outcome, so say what
// broke and the most likely fix for a forwarded link.
function fatal(err) {
  const tunnel = location.protocol === "https:" && location.hostname !== "localhost";
  $("#board").replaceChildren(h("tbody", {}, h("tr", {}, h("td", { class: "empty-note" },
    h("div", {}, h("b", { text: "Can't reach the tracker." })),
    h("div", { text: `The page loaded but the data requests failed: ${err.message}.` }),
    tunnel ? h("div", { style: "margin-top:8px" },
      "Over a forwarded link this usually means the port isn't set to Public, or the tunnel is blocking the app's requests. On the host: set the forwarded port's visibility to Public, then reload this page.")
      : h("div", { style: "margin-top:8px", text: "Is the tracker server still running on the host?" })))));
  toast(`Can't reach the tracker: ${err.message}`, true);
}

// Buttons need the loaded state; before it arrives (or after a failed load) they
// should say so, not throw into the console where nobody sees it.
const guard = (fn) => () => {
  if (!VIEW || !GD) return toast("Still connecting to the tracker — give it a second, or reload.", true);
  fn();
};
$("#btn-boxes").addEventListener("click", guard(openBoxes));
$("#btn-grave").addEventListener("click", guard(openGraveyard));
$("#btn-settings").addEventListener("click", guard(openSettings));
$("#btn-newrun").addEventListener("click", guard(newRun));
start().catch(fatal);
