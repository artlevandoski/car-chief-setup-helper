"use strict";
const root = document.getElementById("app");
let me = null, cars = [], dirty = false;

function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else if (k === "value") el.value = v;
    else if (v === true) el.setAttribute(k, "");
    else el.setAttribute(k, v);
  }
  for (const c of kids.flat(9)) if (c !== null && c !== undefined && c !== false) el.append(c);
  return el;
}
function toast(msg) {
  const t = document.getElementById("toast");
  t.textContent = msg; t.className = "on";
  clearTimeout(toast.t); toast.t = setTimeout(() => (t.className = ""), Math.max(2600, msg.length * 65));
}
async function api(method, path, body) {
  let r;
  try {
    r = await fetch("/api" + path, {method, headers: body ? {"Content-Type": "application/json"} : {}, body: body && JSON.stringify(body)});
  } catch { throw new Error("Can't reach the server. Check that Car Chief is running."); }
  const d = await r.json().catch(() => ({}));
  if (r.ok) return d;
  if (r.status === 401 && me) { me = null; dirty = false; connect(); }
  if (Array.isArray(d.detail)) {
    const e = d.detail[0], f = e.loc[e.loc.length - 1];
    throw new Error(path === "/import" ? "That isn't a Car Chief file, or it's damaged." : `Check the ${String(f).replace("_", " ")} box and try again.`);
  }
  throw new Error(d.detail || "Something went wrong. Try again.");
}
// Runs an action from a button: blocks double taps and shows any error.
const act = fn => async ev => {
  ev.preventDefault();
  const b = ev.submitter || ev.currentTarget;
  if (b.disabled) return;
  b.disabled = true;
  try { await fn(ev); } catch (e) { toast(e.message); } finally { b.disabled = false; }
};
const field = (label, props = {}) => h("label", {}, label, h(props.tag || "input", {autocomplete: "off", ...props, tag: null}));
const when = s => new Date(s * 1000).toLocaleString([], {month: "short", day: "numeric", hour: "numeric", minute: "2-digit"});
const leave = () => !dirty || confirm("Leave without saving your setup changes?");
const car = id => cars.find(c => c.id === id);

function show(...kids) { dirty = false; root.replaceChildren(...kids.flat(9).filter(Boolean)); scrollTo(0, 0); }
function header(here) {
  const link = (name, fn) => h("button", {class: "nav", "aria-current": here === name && "page", onclick: () => leave() && fn()}, name);
  return h("header", {class: "top"},
    h("button", {class: "brand", "aria-label": "Car Chief, go to Garage", onclick: () => leave() && garage()},
      h("img", {src: "/icon.png", alt: "", width: 46, height: 46}), h("img", {class: "word", src: "/wordmark.png", alt: "", width: 159, height: 22})),
    h("nav", {}, link("Garage", garage), link("Setting guide", guide), link("Settings", settings)));
}

// ---------- drawings ----------
const FEEL = {tight: "#6db6ff", ok: "#566070", loose: "#f7b731"}, PHASES = ["entry", "center", "exit"];
const cap = t => t[0].toUpperCase() + t.slice(1);
const svg = markup => document.importNode(new DOMParser().parseFromString(markup, "image/svg+xml").documentElement, true); // fixed drawings only, never user text
function feelWords(r) {
  const off = PHASES.filter(p => r[p] !== "ok");
  if (!off.length) return "Balanced";
  if (off.length === 3 && new Set(off.map(p => r[p])).size === 1) return cap(r.entry) + " all the way through";
  return cap(off.map(p => `${r[p]} ${p}`).join(", "));
}
const arc = (f, dash) => svg(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="40 0 412 152" class="arc" aria-hidden="true"><g fill="none" stroke-width="34">
<path d="M66 6C66 78 100 118 162 130" stroke="${FEEL[f.entry]}"/><path d="M172 131.5C220 137 272 137 320 131.5" stroke="${FEEL[f.center]}"/><path d="M330 130C392 118 426 78 426 6" stroke="${FEEL[f.exit]}"/></g>
${dash ? '<path d="M66 12C66 78 100 118 162 130C215 138 277 138 330 130C392 118 426 78 426 12" fill="none" stroke="#15181e" stroke-width="2" stroke-dasharray="10 12"/>' : ""}</svg>`);
const corner = (f, dash, words) => h("div", {class: "cornerpic"}, arc(f, dash), h("div", {class: "say"}, words || feelWords(f)));
const strip = f => svg(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 156 10" preserveAspectRatio="none" class="strip" aria-hidden="true">${PHASES.map((p, i) => `<rect x="${i * 53}" width="50" height="10" rx="2" fill="${f ? FEEL[f[p]] : "#2f3641"}"/>`).join("")}</svg>`);
function carPic(a) {
  if (!a.corners) return null;
  const on = i => (a.corners[i] ? "#de1f2a" : "#6b7686");
  const pic = svg(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="60 0 112 236" class="carpic" aria-hidden="true"><rect x="80" y="12" width="72" height="212" rx="20" fill="#3b434f"/>
<path d="M90 76Q116 62 142 76L137 98H95ZM95 160H137L141 178Q116 186 91 178Z" fill="#15181e"/>
<rect x="66" y="36" width="16" height="42" rx="4" fill="${on(0)}"/><rect x="150" y="36" width="16" height="42" rx="4" fill="${on(1)}"/><rect x="66" y="158" width="16" height="42" rx="4" fill="${on(2)}"/><rect x="150" y="158" width="16" height="42" rx="4" fill="${on(3)}"/></svg>`);
  const tag = (n, i) => h("div", {class: n.toLowerCase()}, h("span", {class: "dim"}, n), h("b", {}, a.corners[i]));
  return h("div", {class: "where"}, h("div", {class: "caption"}, a.corners_of), tag("LF", 0), tag("LR", 2), pic, tag("RF", 1), tag("RR", 3));
}

// ---------- start and connect ----------
const LOGO = () => h("img", {class: "logo", src: "/logo.png", alt: "Car Chief Setup Helper", width: 276, height: 202});
async function start() {
  try {
    const r = await fetch("/api/me");
    if (r.status === 401) return connect();
    me = await r.json();
    cars = await api("GET", "/cars");
  } catch {
    return show(h("div", {class: "login"}, LOGO(), h("h1", {}, "Can't reach Car Chief"),
      h("p", {}, "Check that the PC is on, Car Chief is running, and this device is on the same Wi-Fi."), h("button", {class: "go", onclick: start}, "Try again")));
  }
  const toSettings = location.hash === "#settings";
  history.replaceState(null, "", "/");
  toSettings ? settings() : garage();
}
function connect() {
  const err = h("p", {class: "err", role: "alert"});
  const installed = navigator.standalone || matchMedia("(display-mode: standalone)").matches;
  show(h("div", {class: "login"}, LOGO(), h("h1", {}, "Connect this device"),
    !installed && /iPad|iPhone|Macintosh/.test(navigator.userAgent) && h("p", {}, "First, tap Share and then Add to Home Screen. Open Car Chief from that new icon and enter the code there."),
    h("p", {class: "dim"}, "On the PC, open Car Chief, choose Settings, and press Show code."),
    h("form", {onsubmit: act(async ev => {
      err.textContent = "";
      try { await api("POST", "/pair", {code: new FormData(ev.target).get("code")}); } catch (e) { err.textContent = e.message; return; }
      await start();
    })}, field("6-digit code", {name: "code", required: true, inputmode: "numeric", maxlength: 8}), err, h("button", {class: "go"}, "Connect"))));
}

// ---------- garage ----------
async function garage() {
  let list;
  try { list = await api("GET", "/setups"); } catch (e) { return toast(e.message); }
  const row = s => h("button", {class: "row", onclick: () => openSetup(s.id)},
    h("span", {}, h("b", {}, s.track), h("span", {class: "dim"}, car(s.car).name), h("span", {class: "dim"}, `${s.name}, ${s.author ? `from ${s.author}, ` : ""}version ${s.rev}`)),
    h("span", {class: "rowfeel"}, strip(s.last), h("span", {}, s.last ? feelWords(s.last) : "No runs yet")),
    h("span", {class: "lap"}, s.best));
  const pick = h("input", {type: "file", accept: ".json,application/json", hidden: true, "aria-label": "Setup file", onchange: async () => {
    const f = pick.files[0]; pick.value = "";
    if (!f) return;
    try {
      if (f.size > 4e6) throw new Error("That file is too big to be a setup.");
      let d; try { d = JSON.parse(await f.text()); } catch { throw new Error("That isn't a Car Chief file, or it's damaged."); }
      const {id} = await api("POST", "/import", d);
      toast("Setup imported"); openSetup(id, "sheet");
    } catch (e) { toast(e.message); }
  }});
  const s = list[0], trying = s && s.last && s.last.tried && !s.last.verdict && car(s.car).actions[s.last.tried];
  show(header("Garage"), h("main", {class: "split garage"},
    h("section", {class: "side"}, LOGO(),
      s ? [h("div", {class: "lead rule"}, "Pick up where you left off"), h("h1", {}, s.track), h("div", {class: "dim"}, `${s.name}, version ${s.rev}`),
        s.last && corner(s.last), trying && h("div", {class: "trying"}, h("div", {class: "dim"}, "You're trying"), h("h2", {}, trying.title)),
        h("button", {class: "go big bottom", onclick: () => openSetup(s.id)}, "Back to the track")]
        : [h("div", {class: "lead rule"}, "Welcome"), h("h1", {}, "Build your first setup"), h("p", {class: "dim"}, "Start with the iRacing baseline for your next track and copy its numbers in, or import a setup from a teammate."),
          h("button", {class: "go big bottom", onclick: newSetup}, "New setup")]),
    h("section", {class: "body"},
      h("div", {class: "bar"}, h("h2", {class: "grow"}, "Your setups"), pick, h("button", {onclick: () => pick.click()}, "Import"), h("button", {class: "light", onclick: newSetup}, "New setup")),
      h("div", {class: "rows"}, list.length ? list.map(row) : h("p", {class: "dim"}, "Nothing here yet.")))));
}
const details = (s, c) => h("div", {class: "grid"},
  field("Track", {name: "track", required: true, maxlength: 80, value: s.track || ""}),
  field("Setup name", {name: "name", required: true, maxlength: 80, value: s.name || ""}),
  h("label", {}, "Track type", h("select", {name: "track_type"}, c.track_types.map(t => h("option", {value: t.id, selected: t.id === s.track_type}, t.name)))));
function newSetup() {
  const pick = h("select", {name: "car"}, cars.map(c => h("option", {value: c.id}, c.name))), found = h("div", {class: "sum"}, h("b", {}, "In the garage right now?"), h("span", {class: "dim"}, "Copies the track and every number from iRacing"));
  let vals = {}, form;
  const fill = act(async () => {
    const g = await api("GET", "/iracing/garage?car=" + pick.value), n = Object.keys(g.vals).length;
    vals = g.vals;
    for (const [k, v] of [["track", g.track], ["name", g.name.replace(/\.sto$/i, "")], ["track_type", g.track_type]]) if (v) form.elements[k].value = v;
    found.replaceChildren(h("b", {}, `${n} settings read from iRacing`), h("span", {class: "dim"}, (g.fixed ? "This is the session's fixed setup. " : "") + "Check the names below, then create it."));
  });
  show(header(), h("main", {class: "page"}, h("h1", {}, "New setup"), cars.length === 1 && h("p", {class: "dim"}, cars[0].name), form = h("form", {class: "panel stack", onsubmit: act(async ev => {
    const {id} = await api("POST", "/setups", {...Object.fromEntries(new FormData(ev.target)), vals});
    if (Object.keys(vals).length) await keepFile(id, "Setup created");
    openSetup(id, "sheet");
  })}, h("div", {class: "bar"}, found, h("button", {type: "button", onclick: fill}, "Start from iRacing")), cars.length > 1 && h("label", {}, "Car", pick), details({track_type: "intermediate"}, cars[0]),
    h("div", {class: "bar"}, h("button", {class: "go"}, "Create setup"), h("button", {type: "button", class: "plain", onclick: garage}, "Cancel")))));
}

// ---------- iRacing's garage ----------
// Keeps the .sto file with the version just saved. The numbers are safe either way, so a problem is only a message.
async function keepFile(id, done) {
  try { await api("POST", `/setups/${id}/file`); toast(done + " with its iRacing file"); } catch (e) { toast(`${done}. ${e.message}`); }
}
const short = (names, k) => names[k].replace(/^Front: /, "").replace(/: ([A-Z])(?=[a-z])/, (m, x) => " " + x.toLowerCase()).replace(": ", " ").replace(" %", "");
const extraNote = g => g.extra.length > 0 && h("p", {class: "dim small"}, `iRacing also lists settings Car Chief doesn't track yet: ${g.extra.join(", ")}.`);
// Shows what's different in iRacing's garage, and offers to save it as the next version.
function garageBox(s, c) {
  const names = fieldNames(c), out = h("div", {class: "garagebox", "aria-live": "polite"});
  const WORDS = {done: "Done", todo: "Not changed yet", wrong: "Moved the wrong way", changed: "Changed", blank: "Blank on your sheet, so it can't be checked"};
  async function check(quiet) {
    const g = await api("GET", `/setups/${s.id}/garage`), edits = g.changes.filter(x => x.from && !x.readout), fresh = g.changes.filter(x => !x.from).length, t = g.trying;
    if (quiet && !g.changes.length) return out.replaceChildren();
    const toe = t && t.steps.some(x => x.key.endsWith(".toe") && x.state === "todo");
    out.replaceChildren(...[
      t && h("ul", {class: "checks"}, t.steps.map(x => h("li", {class: x.state === "done" ? "" : "no"}, `${short(names, x.key)} ${x.up ? "up" : "down"}: ${WORDS[x.state].toLowerCase()}`))),
      toe && h("p", {class: "dim small"}, "iRacing reports toe in whole millimeters, so one small step may not show here."),
      t && t.others.length > 0 && h("p", {class: "l"}, `You also changed ${t.others.map(k => short(names, k)).join(", ")}. Change one thing at a time so you know what helped.`),
      edits.length > 0 && h("table", {}, h("tr", {}, ["In the garage", "Was", "Now", ""].map(x => h("th", {}, x))), edits.map(x => {
        const e = effectOf(c, x.key, x.from, x.to);
        return h("tr", {}, h("td", {}, short(names, x.key)), h("td", {}, x.from), h("td", {}, x.to), h("td", {class: e && e.effect ? (e.effect === "loosen" ? "l" : "t") : ""}, e && e.effect ? (e.effect === "loosen" ? "Looser" : "Tighter") : ""));
      })),
      !g.changes.length ? h("p", {}, `iRacing's garage matches version ${g.rev}.`)
        : [!edits.length && h("p", {}, fresh ? `iRacing has ${fresh} number${fresh === 1 ? "" : "s"} your sheet is missing.` : "Only heights and weights moved. No settings changed."),
          h("button", {type: "button", class: "light", onclick: act(async () => {
            const r = await api("PUT", "/setups/" + s.id, {name: s.name, track: s.track, track_type: s.track_type, notes: s.notes, vals: g.vals, rev: g.rev});
            s.rev = r.rev; s.vals = g.vals;
            const head = document.querySelector(".title .dim"); if (head) head.textContent = `${s.name}, version ${r.rev}`;
            out.replaceChildren(h("p", {}, `Saved as version ${r.rev}.`));
            await keepFile(s.id, `Saved as version ${r.rev}`);
          })}, `Save as version ${g.rev + 1}`)], extraNote(g)].flat(9).filter(Boolean));
  }
  return {out, check};
}

// ---------- one setup ----------
async function openSetup(id, tab = "track", view) {
  let s, advice = null;
  try {
    s = await api("GET", "/setups/" + id);
    if (s.runs[0] && tab === "track") advice = await api("GET", `/runs/${s.runs[0].id}/advice`);
  } catch (e) { return toast(e.message); }
  const c = car(s.car), tabs = [["track", "At the track"], ["pit", "Pit stop"], ["sheet", "Setup sheet"], ["history", "History"]].filter(t => t[0] !== "pit" || (c.pit && s.track_type !== "road"));
  if (!tabs.some(t => t[0] === tab)) return openSetup(id);
  show(header(), h("div", {class: "title"},
    h("div", {}, h("h1", {}, s.track), h("div", {class: "dim"}, `${s.name}, version ${s.rev}${s.author ? ", from " + s.author : ""}`)),
    h("div", {class: "tabs", role: "tablist"}, tabs.map(([k, n]) => h("button", {role: "tab", "aria-selected": String(k === tab), onclick: () => k !== tab && leave() && openSetup(id, k)}, n)))),
    tab === "track" ? trackTab(s, c, advice) : tab === "pit" ? pitTab(s, c) : tab === "sheet" ? sheetTab(s, c, view) : historyTab(s, c));
}

// ---------- what each setting does ----------
const helpFor = (c, k) => c.help.find(e => e.for.includes(k));
const WORD = {loosen: "Loosens the car", tighten: "Tightens the car"};
const SOURCE = {manual: "From the iRacing car manual", general: "Partly general setup practice, not all from the manual"};
const effectTag = (e, phase) => e && h("b", {class: e === "loosen" ? "l" : "t"}, WORD[e] + (phase ? `, mostly on ${phase}` : ""));
const flip = e => e && (e === "loosen" ? "tighten" : "loosen");
// Reads garage values such as 50.2%, -3.5, 10 1/4" or -1/16"
function num(v) {
  const t = (v || "").trim().replace(/^([+-])\s+/, "$1");
  let m = t.match(/^([+-]?)(\d+)\/(\d+)/);
  if (m) return +m[3] ? (m[1] === "-" ? -1 : 1) * m[2] / m[3] : null;
  m = t.match(/^([+-]?)(\d*\.?\d+)(?:[\s-]+(\d+)\/(\d+))?/);
  return m ? (m[1] === "-" ? -1 : 1) * (+m[2] + (+m[4] ? m[3] / m[4] : 0)) : null;
}
// What a change from one number to another should do. Null when there's nothing to compare.
function effectOf(c, k, from, to) {
  const e = helpFor(c, k), a = num(from), b = num(to);
  if (!e || a === null || b === null || a === b) return null;
  const up = b > a;
  return {up, text: up ? e.up : e.down, effect: up ? e.up_effect : flip(e.up_effect), phase: e.phase, tip: e.tip};
}
const fieldNames = c => Object.fromEntries(c.sections.flatMap(x => x.fields.map(([k, l]) => [`${x.id}.${k}`, `${x.name}: ${l}`])));
const explain = e => [h("p", {}, e.what),
  e.up && h("div", {class: "way"}, h("h4", {}, "Higher number"), h("p", {}, e.up, " ", effectTag(e.up_effect, e.phase))),
  e.down && h("div", {class: "way"}, h("h4", {}, "Lower number"), h("p", {}, e.down, " ", effectTag(flip(e.up_effect), e.phase))),
  e.tip && h("p", {}, e.tip), h("p", {class: "src"}, SOURCE[e.source])];
function sheetWarnings(c, vals, trackType) {
  const OPS = {">": (a, b) => a > b, ">=": (a, b) => a >= b, "<": (a, b) => a < b};
  return c.sheet_checks.filter(k => {
    const a = num(vals[k.a]), b = typeof k.b === "number" ? k.b : num(vals[k.b]);
    return k.tracks.includes(trackType) && a !== null && b !== null && OPS[k.op](a, b);
  }).map(k => k.text);
}
function askBox(last) {
  const q = h("textarea", {maxlength: 600, rows: 2, "aria-label": "Question for your AI app", placeholder: "What should I change next, and why?"}), pasteBox = h("div", {});
  const copy = act(async () => {
    const {text} = await api("POST", `/runs/${last.id}/prompt`, {question: q.value});
    const t = h("textarea", {readonly: true, rows: 6, "aria-label": "Question to paste", value: text});
    pasteBox.replaceChildren(h("p", {class: "small dim"}, h("br"), "Paste this into ChatGPT, Claude or Gemini:"), t);
    t.focus(); t.select(); t.setSelectionRange(0, text.length);
    let ok = false; try { ok = document.execCommand("copy"); } catch {}
    toast(ok ? "Copied. Paste it into your AI app." : "Select the text and copy it.");
  });
  return h("details", {}, h("summary", {}, "Ask your own AI app"), h("div", {},
    h("p", {class: "dim"}, "Copies this setup, its runs and your question as text. Nothing is sent from Car Chief."), q, h("p", {}), h("button", {onclick: copy}, "Copy question"),
    h("div", {class: "src gap"}, "Your AI app's own limits or charges may apply."), pasteBox));
}
const SKY = {clear: "Clear", partly: "Partly cloudy", mostly: "Mostly cloudy", overcast: "Overcast"};
const clock = t => { const [H, M] = t.split(":").map(Number); return `${H % 12 || 12}:${String(M).padStart(2, "0")} ${H < 12 ? "AM" : "PM"}`; };
const conditionBits = r => [r.session, r.time_of_day && clock(r.time_of_day), SKY[r.sky], r.track_temp != null && `track ${r.track_temp}°`, r.air_temp != null && `air ${r.air_temp}°`,
  r.wind != null && `wind ${r.wind} mph${r.wind_dir ? " from " + r.wind_dir : ""}`, r.humidity != null && `humidity ${r.humidity}%`, r.rubber && `rubber: ${r.rubber}`, r.fuel != null && `fuel ${r.fuel} gal`].filter(Boolean);

const CORNERS = ["lf", "rf", "lr", "rr"], TIRES = CORNERS.flatMap(k => ["in", "temp", "out", "wear"].map(f => `${k}_${f}`));
function tireBits(r) {
  return CORNERS.flatMap(k => {
    const t = [r[k + "_in"], r[k + "_temp"], r[k + "_out"]], wear = r[k + "_wear"];
    const bits = [t.every(x => x != null) ? t.join("/") + "°" : t[1] != null && t[1] + "°", wear != null && `tread ${wear}%`].filter(Boolean);
    return bits.length ? [`${k.toUpperCase()} ${bits.join(", ")}`] : [];
  });
}
const driverTips = a => a.driver && a.driver.length > 0 && h("div", {class: "tip"}, h("h3", {}, "Try it from the driver's seat first"), a.driver.map(d => h("p", {}, a.driver.length > 1 && h("b", {}, cap(d.phase) + ": "), d.text)));
function trackTab(s, c, savedAdvice) {
  const last = s.runs[0], side = h("section", {class: "side advice", "aria-live": "polite"});
  const feel = {entry: "ok", center: "ok", exit: "ok"};
  const box = garageBox(s, c), runBox = garageBox(s, c); // one beside the change being tried, one beside the run being logged
  let touched = false, form, asked = 0;
  const readRun = () => {
    const f = Object.fromEntries(new FormData(form)), b = {...feel, notes: f.notes, best_lap: f.best_lap.trim()};
    for (const k of ["laps", "track_temp", "air_temp", "humidity", "wind", "fuel", ...TIRES, "valence", "rear_height"]) if (f[k].trim()) b[k] = Number(f[k]);
    for (const k of ["time_of_day", "sky", "wind_dir", "session", "rubber"]) b[k] = f[k].trim();
    return b;
  };
  const saveRun = async () => (await api("POST", `/setups/${s.id}/runs`, readRun())).id;
  // On a run you're still filling in, "I'll try this" saves the run first.
  const choose = a => act(async () => {
    if (touched && !form.reportValidity()) return;
    const id = touched ? await saveRun() : last.id;
    await api("PATCH", "/runs/" + id, {tried: a.id});
    toast(touched ? "Run saved. Make the change, then go drive." : "Make the change, then go drive."); openSetup(s.id);
  });
  const checks = a => a.checks.length > 0 && h("ul", {class: "checks"}, a.checks.map(k => h("li", {class: k.ok ? "" : "no"}, k.text)));
  const change = (a, first) => [h("div", {class: "do"}, h("div", {}, a.note && h("p", {}, a.note), h("p", {}, a.how), h("p", {class: "dim"}, a.watch)), carPic(a)),
    h("div", {class: "bar"}, h("button", {class: first ? "light big" : "light", onclick: choose(a)}, "I'll try this"), h("span", {class: "src"}, a.source === "manual" ? "From the iRacing car manual" : "General setup practice, not in the manual"))];
  function drawAdvice(a, run, lead) {
    const top = a.suggestions[0];
    side.replaceChildren(...[driverTips(a), h("div", {class: "lead"}, lead),
      top ? [h("h2", {class: "huge"}, top.title), change(top, true)]
        : feelWords(run) === "Balanced" ? [h("h2", {class: "huge"}, "Leave it alone"), h("p", {}, "The car felt good all the way through. Save the run so you can come back to these numbers.")]
          : [h("h2", {class: "huge"}, "Pick one part of the corner"), h("p", {}, "No single change fixes that combination cleanly. Work on the part that costs you the most time, and log it by itself.")],
      checks(a),
      a.suggestions.length > 1 && h("div", {class: "more"}, h("div", {class: "lead"}, "If that doesn't do it"), a.suggestions.slice(1).map(x => h("details", {class: "alt"}, h("summary", {}, x.title), change(x, false)))),
      !touched && last && askBox(last)].flat(9).filter(Boolean));
  }
  function drawSide() {
    if (!last) return side.replaceChildren(h("div", {class: "lead"}, "No runs yet"), h("h2", {class: "huge"}, "Go turn some laps"), h("p", {}, "Run five or more laps, then tap how the car felt. Your first change shows up here."));
    if (last.tried) {
      const a = c.actions[last.tried] || {title: last.tried, how: ""};
      const mark = v => act(async () => { await api("PATCH", "/runs/" + last.id, {verdict: v}); openSetup(s.id); });
      return side.replaceChildren(...[h("div", {class: "lead"}, last.verdict ? `You marked this ${last.verdict}` : "You're trying"), h("h2", {class: "huge"}, a.title),
        h("div", {class: "do"}, h("div", {}, h("p", {}, a.how), h("p", {class: "dim"}, last.verdict ? "Log your next run to get the next suggestion." : "Change only this, run five or more laps, then say how it went.")), carPic(a)),
        !last.verdict && [h("div", {class: "bar"}, h("button", {onclick: act(() => box.check())}, "Check iRacing's garage"), h("span", {class: "src"}, "See if the change is in, and save it")), box.out],
        h("div", {class: "verdict"}, ["better", "same", "worse"].map(v => h("button", {class: last.verdict === v ? "light big" : "big", onclick: mark(v)}, cap(v)))),
        h("button", {class: "plain", onclick: act(async () => { await api("PATCH", "/runs/" + last.id, {tried: ""}); openSetup(s.id); })}, "Pick a different change"),
        savedAdvice && checks(savedAdvice), askBox(last)].flat().filter(Boolean));
    }
    drawAdvice(savedAdvice, last, feelWords(last) === "Balanced" ? "From your last run" : `From your last run: ${feelWords(last).toLowerCase()}`);
  }
  async function preview() {
    touched = true;
    const mine = ++asked;
    try { const run = readRun(), a = await api("POST", `/setups/${s.id}/advice`, run); if (mine === asked) drawAdvice(a, run, feelWords(run) === "Balanced" ? "This run" : "Try this first"); } catch { /* keeps the last advice while a number is half typed */ }
  }

  const pic = h("div", {}, corner(feel, true, "Tap how it felt"));
  const column = p => h("div", {class: "phase"}, h("div", {class: "name"}, cap(p)), ["tight", "ok", "loose"].map(v => h("button", {type: "button", class: v, "aria-pressed": String(v === "ok"), "aria-label": `${p} ${v === "ok" ? "good" : v}`,
    onclick: ev => { feel[p] = v; for (const b of ev.currentTarget.parentNode.querySelectorAll("button")) b.setAttribute("aria-pressed", String(b === ev.currentTarget)); pic.replaceChildren(corner(feel, true)); preview(); }}, v === "ok" ? "Good" : cap(v))));
  const num_ = (label, name) => field(label, {name, inputmode: "decimal", pattern: "-?[0-9]*[.]?[0-9]+", title: "A number"});
  const choose_ = (label, name, opts) => h("label", {}, label, h("select", {name}, Object.entries(opts).map(([v, t]) => h("option", {value: v}, t))));
  const sum = h("div", {class: "sum"}, h("b", {}, "Conditions"), h("span", {class: "dim"}, "Time of day, weather, track and fuel"));
  const summarize = where => {
    const f = Object.fromEntries(new FormData(form)), bits = conditionBits(Object.fromEntries(Object.entries(f).map(([k, v]) => [k, v.trim() || (/temp|wind$|humidity|fuel/.test(k) ? null : "")])));
    if (bits.length) sum.replaceChildren(h("b", {}, where || "Conditions"), h("span", {class: "dim"}, bits.join(", ")));
  };
  const cond = h("details", {}, h("summary", {}, "Edit conditions"), h("div", {class: "grid", onchange: () => { summarize(); }},
    field("Time of day in the sim", {name: "time_of_day", type: "time"}), choose_("Sky", "sky", {"": "", ...SKY}),
    num_("Track temp °F", "track_temp"), num_("Air temp °F", "air_temp"), num_("Humidity %", "humidity"),
    num_("Wind, mph", "wind"), choose_("Wind from", "wind_dir", Object.fromEntries(["", "N", "NE", "E", "SE", "S", "SW", "W", "NW"].map(x => [x, x]))),
    field("Track rubber", {name: "rubber", maxlength: 40}), num_("Fuel, gallons", "fuel"), field("Session", {name: "session", maxlength: 30})));
  form = h("form", {class: "body stack", onchange: () => { if (touched) preview(); }, onsubmit: act(async () => { await saveRun(); toast("Run saved"); openSetup(s.id); })},
    h("h2", {}, "How did it feel through the corner?"), pic, h("div", {class: "phases"}, PHASES.map(column)),
    h("div", {class: "bar rule"}, sum, h("button", {type: "button", onclick: act(async () => {
      const {track, values} = await api("GET", "/iracing");
      for (const [k, v] of Object.entries(values)) if (form.elements[k]) form.elements[k].value = v;
      summarize(track ? `Read from iRacing at ${track}` : "Read from iRacing"); if (touched) preview();
      await runBox.check(true).catch(() => {}); // conditions still count when the garage can't be compared
    })}, "Read from iRacing")), runBox.out, cond,
    h("details", {}, h("summary", {}, "Add temps, lap time and notes"), h("div", {class: "grid"},
      field("Best lap", {name: "best_lap", maxlength: 20}), field("Laps", {name: "laps", inputmode: "numeric", pattern: "[0-9]*"}),
      num_("Valence height, inches", "valence"), num_("Rear height at speed, inches", "rear_height")),
      h("div", {class: "tires"}, ["Tires after a run", "Inside °F", "Middle °F", "Outside °F", "Tread %"].map(x => h("span", {class: "dim"}, x)),
        CORNERS.map(k => [k.toUpperCase(), k]).map(([n, k]) => [h("b", {}, n), [["in", "inside temp"], ["temp", "middle temp"], ["out", "outside temp"], ["wear", "tread left"]].map(([f, t]) =>
          h("input", {name: `${k}_${f}`, "aria-label": `${n} ${t}`, inputmode: "decimal", autocomplete: "off", pattern: "[0-9]*[.]?[0-9]+", title: "A number"}))])),
      h("div", {class: "bar gap"}, h("button", {type: "button", onclick: act(async () => {
        const t = await api("GET", "/iracing/tires"), ks = Object.keys(t);
        if (!ks.length) return toast("iRacing hasn't measured these tires yet. It does that when you pit.");
        const seen = s.runs.find(r => ks.some(k => r[k] != null));
        if (seen && ks.every(k => seen[k] == null || seen[k] === t[k])) /* runs from 0.7.1 and earlier have no left side */ return toast("These are the same readings as an earlier run. iRacing takes new ones when you pit.");
        for (const k of ks) form.elements[k].value = t[k];
        const missing = CORNERS.filter(k => t[k + "_wear"] == null);
        if (missing.length) toast(`iRacing hasn't measured ${missing.map(k => k.toUpperCase()).join(", ")} yet.`);
        if (touched) preview();
      })}, "Read tires"), h("span", {class: "src"}, "From your last pit stop. Pit first, or you'll get old numbers.")),
      h("div", {class: "gap"}, field("Notes", {tag: "textarea", name: "notes", maxlength: 2000}))),
    h("button", {class: "go big"}, "Save run"));
  // A closed section would hide a mistyped number from the browser's own message.
  form.addEventListener("invalid", ev => { const d = ev.target.closest("details"); if (d) d.open = true; }, true);
  drawSide();
  return h("main", {class: "split track"}, form, side);
}

// ---------- pit stop ----------
function pitTab(s, c) {
  const last = s.runs[0], tight = last ? PHASES.filter(p => last[p] === "tight").length : 0, loose = last ? PHASES.filter(p => last[p] === "loose").length : 0;
  let way = loose > tight ? "loose" : "tight";
  const out = h("div", {class: "pitrows"}), worked = s.runs.filter(r => r.verdict === "better" || r.verdict === "worse").slice(0, 4);
  const pick = h("div", {class: "pitpick", role: "group", "aria-label": "How the car is"}, ["tight", "loose"].map(v => h("button", {type: "button", class: v, onclick: () => { way = v; draw(); }}, `Car is ${v}`)));
  function draw() {
    [...pick.children].forEach((b, i) => b.setAttribute("aria-pressed", String(["tight", "loose"][i] === way)));
    out.replaceChildren(...c.pit[way].map(r => {
      const past = s.runs.find(x => r.actions.includes(x.tried) && x.verdict);
      return h("section", {}, h("div", {class: "lead"}, `${r.name}. ${r.when}`), h("h2", {class: "huge"}, r.do), h("p", {}, r.how), past && h("p", {class: "l"}, `When you tried this change in the garage, you marked it ${past.verdict}.`));
    }));
  }
  draw();
  return h("main", {class: "page wide pit"}, h("h2", {class: "sr"}, "Pit stop"), pick, out, h("p", {class: "dim"}, "Make one change per stop. ", c.pit.note),
    worked.length > 0 && h("section", {class: "gap"}, h("h2", {}, "What you've learned on this setup"), h("ul", {class: "checks"}, worked.map(r => h("li", {class: r.verdict === "better" ? "" : "no"}, `${(c.actions[r.tried] || {title: r.tried}).title}: ${r.verdict}, when it was ${feelWords(r).toLowerCase()}`)))));
}

// ---------- setup sheet ----------
function sheetTab(s, c, startView) {
  const vals = {...s.vals}, names = fieldNames(c), cells = {}, sections = Object.fromEntries(c.sections.map(x => [x.id, x]));
  const label = k => sections[k.split(".")[0]].fields.find(f => f[0] === k.split(".")[1])[1].replace("Spring perch offset", "Perch offset").replace("Track bar height", "Track bar").replace("Front brake", "Brake").replace(" %", "").replace(" (road)", "");
  const was = k => s.vals[k] || "", now = k => (vals[k] || "").trim(), changed = k => now(k) !== was(k);
  let view = startView || c.views[0].id, sel = null, loaded = null;
  const loadNote = h("div", {class: "sum"}, h("b", {}, "iRacing's garage"), h("span", {class: "dim"}, "Fills in the sheet. Nothing is saved until you press Save setup."));
  const load = act(async () => {
    const g = await api("GET", `/setups/${s.id}/garage`);
    if (g.rev !== s.rev) throw new Error("This setup was changed on another device. Reopen it to see the latest numbers.");
    if (dirty && !confirm("Replace the numbers you've typed with the ones in iRacing?")) return;
    Object.keys(vals).forEach(k => delete vals[k]); Object.assign(vals, g.vals); loaded = {...g.vals}; if (g.changes.length) dirty = true;
    const other = g.track && g.track.trim().toLowerCase() !== s.track.trim().toLowerCase();
    loadNote.replaceChildren(h("b", {}, g.changes.length ? `${g.changes.length} number${g.changes.length === 1 ? "" : "s"} updated from iRacing` : `iRacing matches version ${s.rev}`),
      h("span", {class: "dim"}, [g.name && `Setup in iRacing: ${g.name}${g.fixed ? " (fixed)" : ""}.`, other && `iRacing is at ${g.track}.`, "Lengths can be off by a few hundredths of an inch, because iRacing reports whole millimeters."].filter(Boolean).join(" ")), extraNote(g) || "");
    draw(); pick(sel || c.key_fields[0]); review();
  });
  const grid = h("div", {class: "sheet"}), panel = h("section", {class: "side setting"}), list = h("div", {class: "changes"}), info = {track_type: s.track_type};
  const cell = k => {
    const b = h("button", {type: "button", class: "cell", onclick: () => pick(k, true)}, h("span", {class: "dim"}, label(k)), h("b", {}), h("small", {}));
    (cells[k] = cells[k] || []).push(b); paint(k, b); return b;
  };
  function paint(k, only) {
    for (const b of only ? [only] : cells[k] || []) {
      b.querySelector("b").textContent = now(k) || "–";
      b.querySelector("small").textContent = changed(k) && was(k) ? "was " + was(k) : "";
      b.classList.toggle("changed", changed(k)); b.classList.toggle("empty", !now(k)); b.setAttribute("aria-pressed", String(k === sel));
    }
  }
  const viewKeys = v => v.sections ? v.sections.flatMap(id => sections[id].fields.map(f => `${id}.${f[0]}`))
    : ["lf", "rf", "lr", "rr"].flatMap(id => v.fields.filter(f => sections[id].fields.some(x => x[0] === f)).map(f => `${id}.${f}`));
  function draw() {
    for (const k in cells) delete cells[k];
    const v = c.views.find(x => x.id === view), blocks = v && (v.sections || ["lf", "rf", "lr", "rr"]);
    grid.replaceChildren(h("div", {class: "bar loadbar"}, loadNote, h("button", {type: "button", onclick: load}, "Load from iRacing")), h("div", {class: "keys"}, c.key_fields.map(cell)),
      h("div", {class: "seg", role: "group", "aria-label": "Settings shown"}, [...c.views, {id: "details", name: "Details"}].map(x => h("button", {type: "button", "aria-pressed": String(x.id === view), onclick: () => { view = x.id; draw(); }}, x.name))),
      v ? h("div", {class: v.sections ? "corners one" : "corners"}, blocks.map(id => h("section", {}, h("h2", {}, id === "rear" ? "Rear (sway bar is road courses only)" : sections[id].name), h("div", {class: "cells"}, viewKeys(v).filter(k => k.startsWith(id + ".")).map(cell))))) : detailsView());
  }
  function detailsView() {
    const set = ev => { info[ev.target.name] = ev.target.value; dirty = true; review(); };
    return h("div", {class: "stack detailsview"}, h("div", {oninput: set, onchange: set}, details({...s, ...info}, c), h("div", {class: "gap"}, field("Notes", {tag: "textarea", name: "notes", maxlength: 5000, value: info.notes ?? s.notes}))),
      h("div", {class: "bar rule"},
        h("button", {type: "button", onclick: () => { if (dirty) return toast("Save your changes first."); h("a", {href: `/api/setups/${s.id}/export`, download: ""}).click(); }}, "Export for a teammate"),
        h("button", {type: "button", onclick: act(async () => { if (!leave()) return; const r = await api("POST", `/setups/${s.id}/copy`); toast("Setup duplicated"); openSetup(r.id, "sheet"); })}, "Duplicate"),
        h("button", {type: "button", class: "plain danger", onclick: act(async () => {
          if (!confirm(`Delete "${s.name}" with all its runs and history? This can't be undone.`)) return;
          await api("DELETE", "/setups/" + s.id); toast("Setup deleted"); garage();
        })}, "Delete setup")));
  }
  function set(k, v) { vals[k] = v; dirty = true; paint(k); review(); }
  // Steps a plain number and keeps its unit and decimals. Fractions and words have to be typed.
  function nudge(k, dir) {
    const step = c.steps[k.split(".")[1]], m = now(k).match(/^([+-]?\d*\.?\d+)(?![\d\s]*\/)(.*)$/);
    if (!step || !m) return null;
    const places = Math.max((m[1].split(".")[1] || "").length, (String(step).split(".")[1] || "").length);
    return (Number(m[1]) + dir * step).toFixed(places).replace(/^-(0(\.0+)?)$/, "$1") + m[2];
  }
  function pick(k, tapped) {
    const before = sel; sel = k; if (before) paint(before); paint(k);
    const e = helpFor(c, k), input = h("input", {id: "value", value: vals[k] || "", maxlength: 30, autocomplete: "off", enterkeyhint: "next", "aria-label": names[k],
      oninput: () => { set(k, input.value); steps(); }, onkeydown: ev => { if (ev.key === "Enter") { ev.preventDefault(); next(); } }});
    const bump = (dir, sign, name) => h("button", {type: "button", class: "step", "aria-label": name, onclick: () => { const v = nudge(k, dir); if (v !== null) { input.value = v; set(k, v); } }}, sign);
    const minus = bump(-1, "−", "Lower the number"), plus = bump(1, "+", "Raise the number");
    const steps = () => { minus.disabled = plus.disabled = nudge(k, 1) === null; };
    const next = () => {
      const v = c.views.find(x => x.id === view), keys = v ? viewKeys(v) : c.key_fields, i = keys.indexOf(k);
      if (i >= 0 && i < keys.length - 1) pick(keys[i + 1], true);
      else { const w = c.views[c.views.indexOf(v) + 1]; if (v && w) { view = w.id; draw(); pick(viewKeys(w)[0], true); } else input.blur(); }
    };
    steps();
    panel.replaceChildren(...[h("div", {class: "about"}, h("div", {class: "dim"}, sections[k.split(".")[0]].name), h("h2", {class: "huge small"}, names[k].split(": ")[1]),
      h("div", {class: "stepper"}, minus, input, plus), changed(k) && was(k) && h("div", {class: "dim center"}, "was " + was(k)), e && explain(e)), list].filter(Boolean));
    // Opens the keyboard only when there's nothing to read yet, so it doesn't cover the explanation.
    if (tapped && !now(k)) input.focus();
  }
  function review() {
    const ch = Object.keys(names).filter(changed), warnings = sheetWarnings(c, vals, info.track_type);
    const effects = Object.fromEntries(ch.map(k => [k, effectOf(c, k, was(k), now(k))])), ways = new Set(Object.values(effects).map(e => e && e.effect).filter(Boolean));
    const edited = ch.filter(k => was(k)), fresh = ch.length - edited.length;
    list.replaceChildren(...[warnings.length > 0 && h("ul", {class: "checks"}, warnings.map(t => h("li", {class: "no"}, t))),
      h("h3", {}, edited.length ? (edited.length === 1 ? "1 change" : `${edited.length} changes`) + ` since version ${s.rev}` : fresh ? `${fresh} setting${fresh === 1 ? "" : "s"} filled in` : "No changes yet"),
      edited.map(k => h("button", {type: "button", class: "chg", onclick: () => pick(k)}, h("span", {}, short(names, k), h("b", {}, `${was(k)} to ${now(k) || "blank"}`)),
        h("span", {class: effects[k] && effects[k].effect ? (effects[k].effect === "loosen" ? "l" : "t") : "dim"}, effects[k] && effects[k].effect ? (effects[k].effect === "loosen" ? "Looser" : "Tighter") : ""))),
      ways.size > 1 && h("p", {class: "l"}, "These pull in opposite directions."),
      edited.length > 1 && h("p", {class: "dim"}, "Change one thing at a time so you know what helped."),
      h("button", {type: "button", class: "go big", disabled: !dirty, onclick: act(async () => {
        const m = {name: s.name, track: s.track, track_type: s.track_type, notes: s.notes, ...info};
        if (!m.track.trim() || !m.name.trim()) return toast("The track and setup name can't be blank.");
        await api("PUT", "/setups/" + s.id, {...m, vals, rev: s.rev});
        if (loaded && Object.keys(names).every(k => now(k) === (loaded[k] || "").trim())) await keepFile(s.id, "Setup saved"); else toast("Setup saved");
        openSetup(s.id, "sheet", view);
      })}, "Save setup")].flat().filter(Boolean));
  }
  draw(); review();
  const first = viewKeys(c.views[0])[0];
  pick(Object.keys(s.vals).length ? c.key_fields[0] : first);
  return h("main", {class: "split sheetpage"}, grid, panel);
}

// ---------- history ----------
function historyTab(s, c) {
  const names = fieldNames(c), ICON = {better: "M3 10l4 4 8-10", same: "M3 9h12", worse: "M4 4l10 10M14 4L4 14"}, INK = {better: "#8ed081", same: "#a9b4c2", worse: "#ff9c8f"};
  const best = s.runs.map(r => [lapSeconds(r.best_lap), r.id]).filter(x => x[0]).sort((a, b) => a[0] - b[0])[0];
  const run = r => {
    const t = r.tried && (c.actions[r.tried] || {title: r.tried}).title;
    return h("div", {class: "hrow"},
      h("div", {class: "lap"}, r.best_lap || "–", best && best[1] === r.id && s.runs.length > 1 && h("small", {}, "Fastest")),
      h("div", {}, strip(r), h("b", {class: "gap small"}, feelWords(r))),
      h("div", {}, h("b", {}, t || "No change picked"), h("span", {class: "dim"}, `Version ${r.rev}${r.laps ? `, ${r.laps} laps` : ""}`), r.notes && h("span", {}, r.notes)),
      h("div", {class: "result"}, r.verdict ? [svg(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 18 18" width="18" height="18" aria-hidden="true"><path d="${ICON[r.verdict]}" fill="none" stroke="${INK[r.verdict]}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/></svg>`), cap(r.verdict)] : ""),
      h("div", {class: "soft"}, when(r.at), h("br"), conditionBits(r).join(", "), tireBits(r).map(t => h("div", {}, t))),
      h("button", {class: "plain danger", onclick: act(async () => { if (confirm("Delete this run?")) { await api("DELETE", "/runs/" + r.id); openSetup(s.id, "history"); } })}, "Delete"));
  };
  const fileBar = r => s.files[r.rev] ? h("div", {class: "bar filebar"}, h("button", {onclick: act(async () => {
      const {name} = await api("POST", `/setups/${s.id}/file/${r.rev}/put`);
      toast(`Added. In iRacing's garage, open your setups, then the Car Chief folder, and load ${name}`);
    })}, "Put in iRacing"), h("span", {class: "src"}, `iRacing file: ${s.files[r.rev]}`))
    : r.rev === s.rev && h("div", {class: "bar filebar"}, h("button", {onclick: act(async () => { await api("POST", `/setups/${s.id}/file`); toast("iRacing file kept with this version"); openSetup(s.id, "history"); })}, "Keep iRacing file"), h("span", {class: "src"}, "Load this setup in iRacing first. Then you can put it back any time."));
  const revs = s.revisions.map((r, i) => {
    const old = s.revisions[i + 1];
    if (!old) return h("div", {class: "rev"}, h("h3", {}, `Version ${r.rev}`), h("p", {class: "dim"}, `Starting point, ${when(r.at)}`), fileBar(r));
    const ks = Object.keys(names).filter(k => (r.vals[k] || "") !== (old.vals[k] || "")), edits = ks.filter(k => old.vals[k]), fresh = ks.length - edits.length;
    return h("div", {class: "rev"}, h("h3", {}, `Version ${r.rev}`), h("p", {class: "dim"}, when(r.at) + (fresh ? `, ${fresh} setting${fresh === 1 ? "" : "s"} filled in` : "")),
      edits.length > 0 && h("table", {}, h("tr", {}, h("th", {}, "Changed"), h("th", {}, "From"), h("th", {}, "To"), h("th", {}, "Expected effect")),
        edits.map(k => h("tr", {}, h("td", {}, names[k]), h("td", {}, old.vals[k]), h("td", {}, r.vals[k] || "blank"), h("td", {}, effectTag((effectOf(c, k, old.vals[k], r.vals[k]) || {}).effect) || "")))), fileBar(r));
  });
  return h("main", {class: "page wide"},
    s.runs.length ? [h("div", {class: "hrow head"}, ["Best lap", "How it felt", "What you changed next", "Result", "Conditions", ""].map(t => h("div", {}, t))), s.runs.map(run)] : h("p", {class: "dim"}, "No runs yet. Log one from At the track."),
    h("h2", {class: "gap"}, "Setup changes"), revs);
}
function lapSeconds(t) { const m = (t || "").trim().match(/^(?:(\d{1,2}):)?(\d{1,3}(?:\.\d+)?)$/); return m ? (m[1] || 0) * 60 + Number(m[2]) : 0; }

function guide() {
  const pick = h("select", {"aria-label": "Car", onchange: () => fill()}, cars.map((c, i) => h("option", {value: i}, c.name)));
  const find = h("input", {type: "search", placeholder: "Find a setting, like camber", "aria-label": "Find a setting", oninput: () => fill()}), out = h("div", {}), condOut = h("div", {});
  const fill = () => {
    const c = cars[+pick.value || 0], n = fieldNames(c), q = find.value.trim().toLowerCase();
    const hits = c.help.map(e => [e.for.map(k => n[k]).join(", "), e]).filter(([t, e]) => (t + " " + e.what).toLowerCase().includes(q));
    const cond = (c.conditions || []).filter(e => (e.name + " " + e.text).toLowerCase().includes(q));
    condOut.replaceChildren(...(cond.length ? [h("h2", {}, "Weather and track"), ...cond.map(e => h("div", {class: "run"}, h("h3", {}, e.name), h("p", {}, e.text), h("p", {class: "src"}, e.source === "manual" ? SOURCE.manual : "General racing knowledge, not from the manual")))] : []));
    out.replaceChildren(...(hits.length ? hits.map(([t, e]) => h("div", {class: "run"}, h("h3", {}, t), explain(e))) : cond.length ? [] : [h("p", {class: "dim"}, "Nothing matches that.")]));
  };
  show(header("Setting guide"), h("main", {class: "page"}, h("h1", {}, "Setting guide"), h("p", {class: "dim"}, "Tight means the front won't turn. Loose means the rear wants to come around."), cars.length > 1 && pick, find, h("p", {}), out, condOut));
  fill();
}

// ---------- settings ----------
async function settings() {
  let devs = [];
  try { if (me.local) devs = await api("GET", "/devices"); } catch (e) { return toast(e.message); }
  const out = h("div", {});
  const code = act(async () => {
    const p = await api("POST", "/pairing");
    out.replaceChildren(...(p.urls.length ? [
      h("div", {class: "pair"}, h("img", {src: `/api/qr.svg?t=${Date.now()}`, width: 190, height: 190, alt: "QR code for " + p.urls[0]}),
        h("ol", {}, h("li", {}, "On the iPad, point the camera at this code, or open ", h("b", {}, p.urls[0]), " in Safari."),
          h("li", {}, "Tap Share, then Add to Home Screen, and open it from the new icon."), h("li", {}, "Enter this code:"),
          h("div", {class: "code"}, p.code.slice(0, 3) + " " + p.code.slice(3)))),
      h("p", {class: "dim small"}, `The code works for ${p.minutes} minutes. If the page won't load, allow Car Chief on private networks in Windows Firewall.`),
      p.urls.length > 1 && h("p", {class: "dim small"}, "This PC has more than one address. Also try: " + p.urls.slice(1).join(", "))
    ] : [h("p", {}, "This PC isn't on a network. Connect it to the same network as your iPad and try again.")]).filter(Boolean));
  });
  show(header("Settings"), h("main", {class: "page"}, h("h1", {}, "Settings"),
    h("h2", {}, "Your name"),
    h("form", {class: "panel", onsubmit: act(async ev => {
      me.driver = new FormData(ev.target).get("driver").trim();
      await api("PUT", "/settings", {driver: me.driver}); toast("Name saved");
    })}, field("Goes on setups you export, so teammates know who built them", {name: "driver", maxlength: 40, value: me.driver}), h("p", {}), h("button", {class: "go"}, "Save name")),
    h("h2", {}, "iPad and other devices"),
    me.local ? [h("div", {class: "panel"}, h("p", {}, "Use Car Chief on any device on your home network."), h("button", {class: "go", onclick: code}, "Show code"), out),
      devs.map(d => h("div", {class: "run bar"}, h("div", {}, h("h3", {}, d.name), h("span", {class: "dim small"}, "Connected " + when(d.added))),
        h("button", {class: "plain danger push", onclick: act(async () => { await api("DELETE", "/devices/" + d.id); toast("Device removed"); settings(); })}, "Remove")))]
      : h("p", {class: "dim"}, "Open Settings on the PC to connect or remove devices."),
    h("p", {class: "dim small foot"}, `Version ${me.version}`)));
}
addEventListener("beforeunload", e => { if (dirty) e.preventDefault(); });
start();
