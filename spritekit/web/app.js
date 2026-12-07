// dw3-sprite-kit's frontend: no framework, no build step. Frames are kept in screen space (x, y of the top-left
// corner from the actor's point, the red cross), as the project and the game keep them; the editor shows a fixed box
// per direction holding every step, so a drawing keeps its place from step to step.
"use strict";

const $ = (id) => document.getElementById(id);
const S = {
  info: null, actions: [], key: null, slot: 0, step: 0, frames: [], refs: [], rev: -1,
  tool: "pencil", color: 1, zoom: 10, box: null, buf: null, undo: {}, redo: {}, playing: true,
};

async function api(name, body, query) {
  const url = "/api/" + name + (query ? "?" + new URLSearchParams(query) : "");
  const r = await fetch(url, body === undefined ? {} : { method: "POST", body: JSON.stringify(body) });
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  if (j && typeof j.rev === "number") S.rev = j.rev;
  return j;
}

function status(text, bad) {
  $("status").textContent = text;
  $("status").style.color = bad ? "var(--bad)" : "";
}

async function guarded(fn) {
  try { return await fn(); } catch (e) { status(e.message, true); dialog("Something went wrong", pre(e.message)); }
}

// ---- frames ----
const hex = (a) => Array.from(a, (v) => "0123456789abcdef"[v & 15]).join("");
const unhex = (s) => Uint8Array.from(s, (c) => parseInt(c, 16));

function boxOf(frames, refs) {
  let x0 = -12, y0 = -36, x1 = 12, y1 = 4; // a standing person's place at least
  for (const f of [...frames, ...refs]) {
    if (!f) continue;
    x0 = Math.min(x0, f.x); y0 = Math.min(y0, f.y); x1 = Math.max(x1, f.x + f.w); y1 = Math.max(y1, f.y + f.h);
  }
  const pad = 8;
  return { x: x0 - pad, y: y0 - pad, w: x1 - x0 + 2 * pad, h: y1 - y0 + 2 * pad };
}

function bufOf(frame) {
  const b = S.box, buf = new Uint8Array(b.w * b.h);
  if (!frame) return buf;
  const px = unhex(frame.px);
  for (let y = 0; y < frame.h; y++)
    for (let x = 0; x < frame.w; x++) {
      const X = frame.x - b.x + x, Y = frame.y - b.y + y;
      if (X >= 0 && Y >= 0 && X < b.w && Y < b.h) buf[Y * b.w + X] = px[y * frame.w + x];
    }
  return buf;
}

function frameOf(buf) {
  if (!buf.some((v) => v)) return null;
  return { x: S.box.x, y: S.box.y, w: S.box.w, h: S.box.h, px: hex(buf) };
}

function bbox(buf, w) {
  let x0 = 1e9, y0 = 1e9, x1 = -1, y1 = -1;
  buf.forEach((v, i) => {
    if (!v) return;
    const x = i % w, y = (i / w) | 0;
    x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y);
  });
  return x1 < 0 ? null : { x0, y0, w: x1 - x0 + 1, h: y1 - y0 + 1 };
}

// ---- loading ----
async function loadInfo() {
  S.info = await api("info");
  S.rev = S.info.rev;
  $("title").textContent = S.info.name;
  document.title = S.info.name + " · dw3-sprite-kit";
  const pal = $("palette");
  pal.innerHTML = "";
  S.info.palette.forEach((c, i) => {
    const d = document.createElement("div");
    d.className = "sw" + (i === 0 ? " t" : "") + (i === S.color ? " sel" : "");
    if (i) d.style.background = `rgb(${c})`;
    d.title = i === 0 ? "0: transparent" : `${i}: rgb(${c})`;
    d.innerHTML = `<span>${i}</span>`;
    d.onclick = () => setColor(i);
    pal.append(d);
  });
}

async function loadActions() {
  S.actions = await api("actions");
  const nav = $("actions");
  nav.innerHTML = "";
  let file = null;
  const all = $("opt-all").checked;
  for (const a of S.actions) {
    // The game's unnamed animations (scenes' poses, mostly) only on demand, unless drawn or open
    if (!all && a.name.includes(" animation ") && !Object.values(a.drawn).some((n) => n) && a.key !== S.key) continue;
    if (a.file_name !== file) {
      file = a.file_name;
      const h = document.createElement("h4");
      h.textContent = S.info.files[a.key.split(":")[0]] || file;
      nav.append(h);
    }
    const row = document.createElement("div");
    row.className = "act" + (a.key === S.key ? " sel" : "");
    row.dataset.key = a.key;
    const dots = [0, 1, 2, 3, 4].map((s) => {
      const n = a.drawn[s], all = a.steps[s];
      return `<span class="dot ${n && n >= all ? "all" : n ? "part" : ""}" title="${dirName(s)}: ${n}/${all}"></span>`;
    }).join("");
    row.innerHTML = `<span class="name">${a.name}</span><span class="dots">${dots}</span>`;
    row.onclick = () => selectAction(a.key);
    nav.append(row);
  }
}

const SHORT = ["S", "SW", "W", "NW", "N"];
const dirName = (s) => (S.info ? S.info.slots[s] : SHORT[s]);
const action = () => S.actions.find((a) => a.key === S.key);

async function selectAction(key, slot) {
  S.key = key;
  S.slot = slot ?? S.slot;
  S.step = 0;
  document.querySelectorAll("nav .act").forEach((r) => r.classList.toggle("sel", r.dataset.key === key));
  await loadDirection();
}

async function loadDirection() {
  const a = action();
  if (!a) return;
  [S.frames, S.refs] = await Promise.all([api("frames", undefined, { key: S.key, slot: S.slot }),
    api("reference", undefined, { key: S.key, slot: S.slot })]);
  S.box = boxOf(S.frames, S.refs);
  S.step = Math.min(S.step, S.refs.length - 1);
  $("action-name").textContent = a.name;
  const dirs = $("dirs");
  dirs.innerHTML = "";
  SHORT.forEach((name, s) => {
    const b = document.createElement("button");
    b.className = s === S.slot ? "on" : "";
    b.innerHTML = `${name}<span class="n">${a.drawn[s]}/${a.steps[s]}</span>`;
    b.title = dirName(s) + (s >= 1 && s <= 3 ? " (the game mirrors it for the east side)" : "");
    b.onclick = () => { S.slot = s; S.step = 0; loadDirection(); };
    dirs.append(b);
  });
  selectStep(S.step);
}

function selectStep(i) {
  S.step = Math.max(0, Math.min(i, S.refs.length - 1));
  S.buf = bufOf(S.frames[S.step]);
  drawStrip();
  drawEditor();
}

// ---- drawing on screen ----
function paint(ctx, f, palette, alpha, ox, oy, scale, mirror) {
  if (!f) return;
  const px = typeof f.px === "string" ? unhex(f.px) : f.px;
  ctx.globalAlpha = alpha;
  for (let y = 0; y < f.h; y++)
    for (let x = 0; x < f.w; x++) {
      const v = px[y * f.w + x];
      if (!v) continue;
      ctx.fillStyle = `rgb(${palette[v]})`;
      const X = mirror ? -(f.x + x) - 1 : f.x + x;
      ctx.fillRect(ox + X * scale, oy + (f.y + y) * scale, scale, scale);
    }
  ctx.globalAlpha = 1;
}

function drawStrip() {
  const strip = $("strip");
  strip.innerHTML = "";
  const sc = 2, b = S.box;
  S.refs.forEach((ref, i) => {
    const cell = document.createElement("div");
    const mine = i === S.step ? frameOf(S.buf) : S.frames[i];
    cell.className = "cell" + (i === S.step ? " sel" : "") + (mine ? "" : " game");
    const c = document.createElement("canvas");
    c.width = b.w * sc; c.height = b.h * sc;
    const ctx = c.getContext("2d");
    if (mine) paint(ctx, mine, S.info.palette, 1, -b.x * sc, -b.y * sc, sc);
    else paint(ctx, ref, ref.palette, 0.55, -b.x * sc, -b.y * sc, sc);
    cell.append(c);
    const lbl = document.createElement("div");
    lbl.className = "lbl";
    lbl.textContent = `${i + 1} · ${ref.time}` + (mine ? "" : " · game");
    lbl.title = `step ${i + 1}, shown ${ref.time} ticks` + (mine ? "" : "; not drawn: the game's frame stays");
    cell.append(lbl);
    cell.onclick = () => selectStep(i);
    strip.append(cell);
  });
}

function drawEditor() {
  const c = $("canvas"), z = S.zoom, b = S.box;
  c.width = b.w * z; c.height = b.h * z;
  const ctx = c.getContext("2d");
  ctx.fillStyle = "#18181c"; ctx.fillRect(0, 0, c.width, c.height);
  const ox = -b.x * z, oy = -b.y * z;
  if ($("opt-ref").checked) paint(ctx, S.refs[S.step], S.refs[S.step].palette, 0.3, ox, oy, z);
  if ($("opt-onion").checked && S.step > 0) paint(ctx, S.frames[S.step - 1], S.info.palette, 0.28, ox, oy, z);
  paint(ctx, { x: b.x, y: b.y, w: b.w, h: b.h, px: S.buf }, S.info.palette, 1, ox, oy, z);
  if ($("opt-grid").checked && z >= 6) {
    ctx.strokeStyle = "#ffffff10"; ctx.lineWidth = 1;
    ctx.beginPath();
    for (let x = 0; x <= b.w; x++) { ctx.moveTo(x * z + 0.5, 0); ctx.lineTo(x * z + 0.5, c.height); }
    for (let y = 0; y <= b.h; y++) { ctx.moveTo(0, y * z + 0.5); ctx.lineTo(c.width, y * z + 0.5); }
    ctx.stroke();
  }
  const bb = bbox(S.buf, b.w);
  if (bb) {
    const big = bb.w > 32 || bb.h > 32;
    ctx.strokeStyle = big ? "#ef7b7b" : "#7fb0ff55";
    ctx.strokeRect(bb.x0 * z + 0.5, bb.y0 * z + 0.5, bb.w * z, bb.h * z);
  }
  ctx.strokeStyle = "#ff5050"; ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(ox - z, oy); ctx.lineTo(ox + z, oy); ctx.moveTo(ox, oy - z); ctx.lineTo(ox, oy + z);
  ctx.stroke();
  const a = action(), ref = S.refs[S.step];
  $("info").textContent = `${a ? a.name : ""} · ${dirName(S.slot)}\nstep ${S.step + 1} of ${S.refs.length}` +
    (bb ? `\ndrawing ${bb.w}×${bb.h}${bb.w > 32 || bb.h > 32 ? " (over 32×32!)" : ""}` +
      `\nat ${b.x + bb.x0}, ${b.y + bb.y0} from the red cross` : "\nnot drawn: the game's frame") +
    `\nthe game's: ${ref.w}×${ref.h} at ${ref.x}, ${ref.y}`;
}

// ---- the animated preview ----
let tick = 0, at = 0, last = 0;
function animate(t) {
  requestAnimationFrame(animate);
  if (!S.refs.length || !S.box) return;
  const c = $("anim"), sc = 3, b = S.box, mirror = $("opt-mirror").checked;
  const cw = 64 * sc;
  if (c.width !== cw || c.height !== b.h * sc) { c.width = cw; c.height = b.h * sc; }
  if (t - last > 1000 / 30) { last = t; tick++; } // the field's scripts count 30 Hz ticks
  if (at >= S.refs.length) at = 0;
  if (tick >= S.refs[at].time) { tick = 0; at = (at + 1) % S.refs.length; }
  const ctx = c.getContext("2d");
  ctx.fillStyle = "#151519"; ctx.fillRect(0, 0, c.width, c.height);
  const mine = at === S.step ? frameOf(S.buf) : S.frames[at];
  const ox = c.width / 2, oy = -b.y * sc;
  if (mine && !$("opt-anim-ref").checked) paint(ctx, mine, S.info.palette, 1, ox, oy, sc, mirror);
  else paint(ctx, S.refs[at], S.refs[at].palette, mine ? 1 : 0.6, ox, oy, sc, mirror);
  ctx.fillStyle = "#ff5050"; ctx.fillRect(ox - sc, oy, sc * 3, 1);
}

// ---- editing ----
function pushUndo() {
  const k = `${S.key}/${S.slot}/${S.step}`;
  (S.undo[k] ||= []).push(hex(S.buf));
  S.redo[k] = [];
}

let saving = Promise.resolve();
function save() {
  const frame = frameOf(S.buf), step = S.step, key = S.key, slot = S.slot;
  S.frames[step] = frame && { ...frame };
  drawStrip();
  saving = saving.then(() => api("frame", { key, slot, step, frame })).then(() => {
    status("saved");
    refreshDots();
  }).catch((e) => status(e.message, true));
}

async function refreshDots() {
  await loadActions();
  const a = action();
  document.querySelectorAll("#dirs button").forEach((btn, s) => {
    btn.querySelector(".n").textContent = `${a.drawn[s]}/${a.steps[s]}`;
  });
}

function cellAt(ev) {
  const r = $("canvas").getBoundingClientRect();
  return [Math.floor((ev.clientX - r.left) / S.zoom), Math.floor((ev.clientY - r.top) / S.zoom)];
}

function setPixel(x, y, v) {
  if (x < 0 || y < 0 || x >= S.box.w || y >= S.box.h) return;
  S.buf[y * S.box.w + x] = v;
}

function line(x0, y0, x1, y1, v) {
  const dx = Math.abs(x1 - x0), dy = -Math.abs(y1 - y0), sx = x0 < x1 ? 1 : -1, sy = y0 < y1 ? 1 : -1;
  let e = dx + dy;
  for (;;) {
    setPixel(x0, y0, v);
    if (x0 === x1 && y0 === y1) break;
    const e2 = 2 * e;
    if (e2 >= dy) { e += dy; x0 += sx; }
    if (e2 <= dx) { e += dx; y0 += sy; }
  }
}

function fill(x, y, v) {
  const w = S.box.w, h = S.box.h, from = S.buf[y * w + x];
  if (from === v) return;
  const stack = [[x, y]];
  while (stack.length) {
    const [px, py] = stack.pop();
    if (px < 0 || py < 0 || px >= w || py >= h || S.buf[py * w + px] !== from) continue;
    S.buf[py * w + px] = v;
    stack.push([px + 1, py], [px - 1, py], [px, py + 1], [px, py - 1]);
  }
}

function shift(dx, dy) {
  const w = S.box.w, h = S.box.h, out = new Uint8Array(w * h);
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      const X = x + dx, Y = y + dy;
      if (S.buf[y * w + x] && X >= 0 && Y >= 0 && X < w && Y < h) out[Y * w + X] = S.buf[y * w + x];
    }
  S.buf = out;
}

let stroke = null;
function onDown(ev) {
  ev.preventDefault();
  const [x, y] = cellAt(ev);
  const tool = ev.button === 2 ? "picker" : S.tool;
  if (tool === "picker") {
    const v = S.buf[y * S.box.w + x];
    if (v !== undefined) setColor(v);
    return;
  }
  pushUndo();
  if (tool === "fill") { fill(x, y, S.color); drawEditor(); save(); return; }
  stroke = { tool, x, y, start: hex(S.buf) };
  if (tool !== "move") { setPixel(x, y, tool === "eraser" ? 0 : S.color); drawEditor(); }
}

function onMove(ev) {
  if (!stroke) return;
  const [x, y] = cellAt(ev);
  if (stroke.tool === "move") {
    if (x !== stroke.x || y !== stroke.y) { shift(x - stroke.x, y - stroke.y); stroke.x = x; stroke.y = y; drawEditor(); }
    return;
  }
  line(stroke.x, stroke.y, x, y, stroke.tool === "eraser" ? 0 : S.color);
  stroke.x = x; stroke.y = y;
  drawEditor();
}

function onUp() {
  if (!stroke) return;
  const changed = hex(S.buf) !== stroke.start;
  stroke = null;
  if (changed) save();
  else S.undo[`${S.key}/${S.slot}/${S.step}`].pop();
}

function undo(redo) {
  const k = `${S.key}/${S.slot}/${S.step}`, from = redo ? S.redo : S.undo, to = redo ? S.undo : S.redo;
  const prev = (from[k] || []).pop();
  if (prev === undefined) return;
  (to[k] ||= []).push(hex(S.buf));
  S.buf = unhex(prev);
  drawEditor();
  save();
}

function setColor(i) {
  S.color = i;
  document.querySelectorAll(".sw").forEach((d, j) => d.classList.toggle("sel", j === i));
  if (i === 0 && S.tool === "pencil") setTool("eraser");
}

function setTool(t) {
  S.tool = t;
  document.querySelectorAll(".tool").forEach((b) => b.classList.toggle("on", b.dataset.tool === t));
}

// ---- dialogs ----
function pre(text) { const p = document.createElement("pre"); p.textContent = text; return p; }

function dialog(title, body, ok) {
  $("dlg-title").textContent = title;
  const b = $("dlg-body");
  b.innerHTML = "";
  if (typeof body === "string") b.innerHTML = body; else b.append(body);
  $("dlg-ok").style.display = ok ? "" : "none";
  const d = $("dlg");
  d.onclose = () => { if (d.returnValue === "ok" && ok) guarded(ok); };
  d.returnValue = "";
  d.showModal();
}

const field = (id, label, value, hint) =>
  `<label>${label}<input type="text" id="${id}" value="${(value ?? "").toString().replace(/"/g, "&quot;")}"` +
  ` placeholder="${hint || ""}"></label>`;

function importDialog() {
  const a = action();
  dialog("Import", `
    <p><b>dw3-sprites export</b>: the export folder (one "NN - name" folder per action).</p>
    ${field("imp-dw3", "Folder", "", "/path/to/export")}
    <p><b>A pack</b> (.dwsp): its drawings back into this project, e.g. the game's built-in pack in port/sprites/.</p>
    ${field("imp-pack", "Pack", "", "/path/to/pack.dwsp")}
    <p><b>Aseprite</b> (File › Export Sprite Sheet, with JSON data): one tag per direction named S, SW, W, NW or N;
    a slice named "anchor" with its pivot between the feet, or the anchor below. Goes into
    <b>${a ? a.name : "the selected animation"}</b>.</p>
    ${field("imp-ase", "Sheet's JSON", "", "/path/to/sheet.json")}
    ${field("imp-anchor", "Anchor x,y in a cel (if there is no slice)", "", "16,30")}`, async () => {
    const dw3 = $("imp-dw3").value.trim(), ase = $("imp-ase").value.trim(), pack = $("imp-pack").value.trim();
    let r;
    if (dw3) r = await api("import_dw3_sprites", { path: dw3 });
    else if (pack) r = await api("import_pack", { path: pack });
    else if (ase) r = await api("import_aseprite", { key: S.key, path: ase, anchor: $("imp-anchor").value.trim() });
    else return;
    await refreshDots();
    await loadDirection();
    dialog("Imported", pre(r.report.join("\n")));
  });
}

async function checkDialog() {
  const r = await api("check");
  const body = document.createElement("div");
  body.innerHTML = r.length ? "" : "<p>Nothing to fix.</p>";
  for (const c of r) {
    const p = document.createElement("div");
    p.className = "lv-" + c.level;
    p.textContent = `${c.level}: ${c.where}: ${c.message}`;
    body.append(p);
  }
  dialog("Check", body);
}

async function buildDialog(what) {
  status("building…");
  const r = await api(what, {});
  status("built");
  const lines = [...r.report, "", `data mod: ${r.dir}`];
  if (r.installed) lines.push(`installed: ${r.installed}`, "", "The launcher's Mods screen switches it on.");
  if (r.started) lines.push(`started: ${r.started}`);
  dialog(what === "build" ? "Pack built" : what === "install" ? "Installed" : "Game started", pre(lines.join("\n")));
}

function settingsDialog() {
  const i = S.info;
  dialog("Settings", `
    ${field("m-name", "Name (the launcher shows it)", i.name)}
    ${field("m-author", "Author (credited in the description)", i.author)}
    <label>Description<textarea id="m-desc" rows="3">${i.description}</textarea></label>
    ${field("m-id", "Mod id (its folder's name)", i.mod_id)}
    ${field("m-game", "The game (for Try in game)", i.game, "/path/to/dw2003")}
    ${field("m-settings", "The game's settings directory (for Install)", i.settings_dir)}`, async () => {
    await api("meta", {
      name: $("m-name").value, author: $("m-author").value, description: $("m-desc").value,
      mod_id: $("m-id").value, game: $("m-game").value, settings_dir: $("m-settings").value,
    });
    await loadInfo();
  });
}

function copyDialog() {
  const a = action();
  const n = a.steps[S.slot];
  const opts = S.actions.flatMap((b) => [0, 1, 2, 3, 4].filter((s) => b.steps[s] === n && !(b.key === a.key && s === S.slot))
    .map((s) => `<option value="${b.key}/${s}">${b.name} · ${dirName(s)}</option>`)).join("");
  dialog("Copy this direction", `<p>${a.name} · ${dirName(S.slot)} (${n} steps) onto another animation's direction
    with as many steps (its drawings are replaced).</p>
    <label>To<select id="cp-to">${opts}</select></label>
    <label><input type="checkbox" id="cp-mirror"> mirrored left-right</label>`, async () => {
    const [to_key, to_slot] = $("cp-to").value.split("/");
    await api("copy", { key: S.key, slot: S.slot, to_key, to_slot: +to_slot, mirror: $("cp-mirror").checked });
    await refreshDots();
    status("copied");
  });
}

// ---- wiring ----
function wire() {
  const c = $("canvas");
  c.addEventListener("pointerdown", onDown);
  window.addEventListener("pointermove", onMove);
  window.addEventListener("pointerup", onUp);
  c.addEventListener("contextmenu", (e) => e.preventDefault());
  document.querySelectorAll(".tool").forEach((b) => (b.onclick = () => setTool(b.dataset.tool)));
  ["opt-ref", "opt-onion", "opt-grid"].forEach((id) => ($(id).onchange = drawEditor));
  $("opt-all").onchange = loadActions;
  $("opt-zoom").oninput = () => { S.zoom = +$("opt-zoom").value; drawEditor(); };
  $("btn-undo").onclick = () => undo(false);
  $("btn-redo").onclick = () => undo(true);
  $("btn-flip").onclick = () => {
    pushUndo();
    const w = S.box.w, h = S.box.h, out = new Uint8Array(w * h), ax = -S.box.x; // around the actor's point
    for (let y = 0; y < h; y++)
      for (let x = 0; x < w; x++) {
        const X = 2 * ax - 1 - x;
        if (S.buf[y * w + x] && X >= 0 && X < w) out[y * w + X] = S.buf[y * w + x];
      }
    S.buf = out; drawEditor(); save();
  };
  $("btn-clear-step").onclick = () => { pushUndo(); S.buf = new Uint8Array(S.box.w * S.box.h); drawEditor(); save(); };
  $("btn-clear-dir").onclick = () => dialog("Clear direction",
    `<p>Clear every step of ${action()?.name} · ${dirName(S.slot)}? The game's frames come back there.</p>`,
    async () => { await api("clear", { key: S.key, slot: S.slot }); await refreshDots(); await loadDirection(); });
  $("btn-copy").onclick = () => S.key && copyDialog();
  $("btn-import").onclick = importDialog;
  $("btn-check").onclick = () => guarded(checkDialog);
  $("btn-build").onclick = () => guarded(() => buildDialog("build"));
  $("btn-install").onclick = () => guarded(() => buildDialog("install"));
  $("btn-play").onclick = () => guarded(() => buildDialog("play"));
  $("btn-settings").onclick = settingsDialog;
  window.addEventListener("keydown", (e) => {
    if (e.target.closest && e.target.closest("dialog, input, textarea, select")) return;
    const k = e.key.toLowerCase();
    if ((e.ctrlKey || e.metaKey) && k === "z") { e.preventDefault(); undo(e.shiftKey); return; }
    if ((e.ctrlKey || e.metaKey) && k === "y") { e.preventDefault(); undo(true); return; }
    const tools = { b: "pencil", e: "eraser", g: "fill", i: "picker", m: "move" };
    if (tools[k]) return setTool(tools[k]);
    if (k === "," || k === "[") return selectStep(S.step - 1);
    if (k === "." || k === "]") return selectStep(S.step + 1);
    const arrows = { arrowleft: [-1, 0], arrowright: [1, 0], arrowup: [0, -1], arrowdown: [0, 1] };
    if (arrows[k] && S.key) {
      e.preventDefault();
      const [dx, dy] = arrows[k];
      if (e.shiftKey) { // the whole direction
        guarded(async () => { await api("nudge", { key: S.key, slot: S.slot, dx, dy }); await loadDirection(); });
      } else { pushUndo(); shift(dx, dy); drawEditor(); save(); }
    }
  });
  // Someone else (the MCP server, another tab) changed the project: show it.
  setInterval(async () => {
    if (stroke) return;
    try {
      const { rev } = await fetch("/api/rev").then((r) => r.json());
      if (rev !== S.rev) {
        S.rev = rev;
        await loadInfo();
        await loadActions();
        if (S.key) await loadDirection();
        status("updated from outside");
      }
    } catch (e) { status("the kit's server is gone", true); }
  }, 1500);
}

(async () => {
  wire();
  await guarded(async () => {
    await loadInfo();
    await loadActions();
    const first = S.actions.find((a) => Object.values(a.drawn).some((n) => n)) || S.actions[0];
    await selectAction(first.key);
  });
  requestAnimationFrame(animate);
})();
