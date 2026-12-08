// sonify-viz mini player (songbook M10, SB31, 2026-12-07). The sound keeps going while the visitor reads on.
//
// Included on every Quarto page (_quarto.yml include-after-body). It does three things:
//   1. Follows whatever plays: any <audio> on the page or in a piece's frame (same origin). When something has played,
//      a small player in the navbar shows its title, the time, play or pause, and a stop button. Starting one sound
//      pauses the others, wherever they are.
//   2. Swaps pages instead of loading them: a click on a link to another Quarto page of the site fetches that page and
//      swaps its content in, so the <audio> here never stops. A sound playing in the page being left moves into the
//      mini player first, at the same moment. The address bar and the back button follow.
//   3. Hands off where a swap cannot happen (a reload, a new tab, a shared link, a page that is not a Quarto page):
//      the state goes to sessionStorage on pagehide, and the next page loads the same file at the same time and tries
//      to play. A browser that wants a press first gets a "Resume from 3:12" button.
// The listener's cut runs on in the mini player: when a cut track ends here, the next one starts (cards.json "next").
// No framework, no build step (SB9). Nothing loads before a press.

const BASE = new URL("../", import.meta.url);   // the site root (this file is shared/mini.js)
const KEY = "sv-mini";
const store = (f) => { try { return f(sessionStorage); } catch (e) { return null; } };   // storage can be refused (cookies blocked)
const fmt = (s) => { s = Math.max(0, Math.floor(s || 0)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
const el = (tag, attrs = {}, text) => { const e = document.createElement(tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); if (text != null) e.textContent = text; return e; };

let cards = null;
const cardsReady = fetch(new URL("shared/cards.json", BASE)).then((r) => (r.ok ? r.json() : null)).then((d) => (cards = d)).catch(() => null);
function cardOf(src) {   // the track card for a file, its kept editions included
  if (!cards || !src) return null;
  const clean = new URL(src, location.href).href.split(/[?#]/)[0];
  for (const [id, c] of Object.entries(cards.tracks)) {
    const srcs = [c.src, ...(c.editions || []).map((e) => e.src)].map((s) => new URL(s, BASE).href);
    if (srcs.includes(clean)) return { id, ...c };
  }
  return null;
}

// ---- the player in the navbar ----
const audio = el("audio", { preload: "none" });
const box = el("div", { class: "sv-mini", role: "group", "aria-label": "Now playing" });
const play = el("button", { type: "button", class: "sv-mini-play" }, "Play");
const title = el("a", { class: "sv-mini-title" });
const clock = el("span", { class: "sv-mini-time", "aria-hidden": "true" });
const stop = el("button", { type: "button", class: "sv-mini-stop", "aria-label": "Stop and close the player", title: "Stop and close" }, "×");
const live = el("div", { class: "visually-hidden", "aria-live": "polite" });
box.append(play, title, clock, stop, audio);
box.hidden = true;

let owner = null;     // the <audio> sounding now (or last): the mini player's own, or one on the page or in a frame
let resumeAt = null;  // a hand-off the browser would not start without a press

function frames() { return [...document.querySelectorAll("iframe")].map((f) => { try { return f.contentDocument; } catch (e) { return null; } }).filter(Boolean); }
function allAudio() { return [document, ...frames()].flatMap((d) => [...d.querySelectorAll("audio")]).filter((a) => a !== audio); }
function titleOf(a) {
  const c = cardOf(a.currentSrc || a.src);
  if (c) return c.title;
  try { const md = a.ownerDocument.defaultView.navigator.mediaSession?.metadata; if (md?.title) return md.title; } catch (e) { /* a frame we cannot read */ }
  return a.ownerDocument.title;
}
function show(a) {
  const c = cardOf(a.currentSrc || a.src);
  title.textContent = titleOf(a);
  linkTo(a, c);
  title.title = c ? "Open this piece at this moment" : "";
  box.hidden = false;
  document.body.classList.add("sv-mini-on");
}
function linkTo(a, c = cardOf(a.currentSrc || a.src)) {   // the title opens the piece at this moment
  if (!c) { title.removeAttribute("href"); return; }
  const u = new URL(c.page, BASE), t = Math.floor(a === audio && pendingAt != null ? pendingAt : a.currentTime);
  if (t >= 1) u.searchParams.set("t", String(t));
  if (title.href !== u.href) title.href = u.href;
}
let tick = 0;
let pendingAt = null;   // a time to seek to once the new file's metadata is in (a new src resets readyState at once)
audio.addEventListener("loadedmetadata", () => { if (pendingAt != null) { audio.currentTime = pendingAt; pendingAt = null; draw(); } });
function draw() {
  const a = owner;
  if (!a) return;
  const playing = !a.paused;
  if (resumeAt == null) play.textContent = playing ? "Pause" : "Play";
  play.setAttribute("aria-label", `${resumeAt != null ? play.textContent : playing ? "Pause" : "Play"}: ${title.textContent}`);
  const at = a === audio && pendingAt != null ? pendingAt : a.currentTime;
  clock.textContent = `${fmt(at)} / ${fmt(a.duration || cardOf(a.currentSrc)?.duration)}`;
  linkTo(a);
  clearTimeout(tick);
  if (playing) tick = setTimeout(draw, 500);   // twice a second for a page's or a frame's player (no animation loop)
}
function onPlay(e) {
  const a = e.target;
  if (!a || !/^(AUDIO|VIDEO)$/.test(a.tagName || "")) return;   // not instanceof: a frame's elements have its own constructors
  owner = a;
  resumeAt = null;
  if (a !== audio) pendingAt = null;   // the mini player's pending seek is moot once another sound starts
  for (const o of [audio, ...allAudio()]) if (o !== a && !o.paused) o.pause();   // one sound at a time
  show(a);
  draw();
}
function onStop(e) { if (e.target === owner) draw(); }
function hook(doc) {
  if (!doc || doc.__svMini) return;
  doc.__svMini = true;
  doc.addEventListener("play", onPlay, true);   // media events do not bubble; capture sees them all
  doc.addEventListener("pause", onStop, true);
  doc.addEventListener("ended", onStop, true);
  if (doc !== document) doc.addEventListener("click", (e) => {   // a link in a piece that opens in the top page ("Next: …")
    const a = e.target.closest?.("a[href]");
    if (a && /^_(top|parent)$/.test(a.target) && swappable(a, e)) { e.preventDefault(); go(a.href, true); }
  });
}
function hookFrames() {
  for (const f of document.querySelectorAll("iframe")) {
    const h = () => { try { hook(f.contentDocument); } catch (e) { /* not ours */ } };
    h();
    if (!f.__svMini) { f.__svMini = true; f.addEventListener("load", h); }   // a newly loaded frame has a new document, not yet hooked
  }
}

play.addEventListener("click", () => {
  const a = owner || audio;
  resumeAt = null;
  a.paused ? a.play().catch(() => {}) : a.pause();
});
stop.addEventListener("click", () => {
  for (const a of [audio, ...allAudio()]) if (!a.paused) a.pause();
  audio.removeAttribute("src"); audio.load();
  owner = null; resumeAt = null; pendingAt = null;
  box.hidden = true;
  document.body.classList.remove("sv-mini-on");
  store((s) => s.removeItem(KEY));
  live.textContent = "Player closed";
});
audio.addEventListener("timeupdate", () => { if (owner === audio) draw(); });
function playNext() {   // the cut runs on (SB31)
  const c = cardOf(audio.currentSrc), nx = c && cards?.next?.[c.id];
  if (!nx) return;
  pendingAt = null;
  audio.src = new URL(cards.tracks[nx.id].src, BASE).href;
  audio.play().catch(() => {});
  live.textContent = `Next in the cut: ${cards.tracks[nx.id].title}`;
}
audio.addEventListener("ended", playNext);
if ("mediaSession" in navigator) {   // the lock screen follows the mini player while it plays (SB18)
  audio.addEventListener("play", () => {
    const ms = navigator.mediaSession, set = (k, f) => { try { ms.setActionHandler(k, f); } catch (e) { /* unsupported */ } };
    set("play", () => audio.play());
    set("pause", () => audio.pause());
    const c = cardOf(audio.currentSrc), nx = c && cards?.next?.[c.id];
    set("nexttrack", nx ? playNext : null);
    set("previoustrack", null);
    if (window.MediaMetadata) ms.metadata = new MediaMetadata({ title: title.textContent, artist: "sonify-viz" });
  });
}
// Space plays and pauses the mini player only on a page with no player of its own (the page's player keeps Space).
document.addEventListener("keydown", (e) => {
  if (e.code !== "Space" || e.repeat || e.ctrlKey || e.metaKey || e.altKey || box.hidden) return;
  const t = document.activeElement;
  if (t && t !== document.body && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT|BUTTON|SUMMARY|A)$/.test(t.tagName))) return;
  if (document.querySelector(".sv-player, .sb, iframe[data-sonify]:not([data-sonify='no-space'])")) return;
  e.preventDefault();
  play.click();
});

// ---- the hand-off ----
function carry(a, autoplay) {   // put a page's sound into the mini player at the same moment
  audio.src = a.currentSrc || a.src;
  audio.preload = "metadata";
  pendingAt = a.currentTime;
  owner = audio;
  show(audio);
  if (autoplay) { const o = a; audio.play().then(() => o.pause()).catch(() => {}); }
  else draw();
}
addEventListener("pagehide", () => {
  const a = owner;
  if (!a || !(a.currentSrc || a.src) || (a.paused && a.currentTime < 1 && resumeAt == null)) return;
  store((s) => s.setItem(KEY, JSON.stringify({ src: a.currentSrc || a.src, t: resumeAt ?? a.currentTime, playing: !a.paused || resumeAt != null })));
});
async function resume() {
  let st = null;
  try { st = JSON.parse(store((s) => s.getItem(KEY)) || "null"); } catch (e) { /* ignore */ }
  store((s) => s.removeItem(KEY));
  if (!st?.src) return;
  await cardsReady;
  audio.src = st.src;
  audio.preload = "metadata";
  pendingAt = st.t;
  owner = audio;
  show(audio);
  if (!st.playing) return draw();
  try { await audio.play(); }
  catch (e) {   // this browser wants a press on each page it was not clicked into
    resumeAt = st.t;
    play.textContent = `Resume from ${fmt(st.t)}`;
    draw();
  }
}

// ---- the page swap ----
function swappable(a, e) {
  if (e && (e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey)) return false;
  if (a.hasAttribute("download") || (a.target && !/^_(self|top|parent)$/.test(a.target))) return false;
  const u = new URL(a.href, location.href);
  if (u.origin !== location.origin || !u.pathname.startsWith(BASE.pathname)) return false;
  const rest = u.pathname.slice(BASE.pathname.length);
  if (rest.includes("/") || !/^([\w-]+\.html)?$/.test(rest)) return false;   // Quarto pages sit at the root; the pieces' own folders load whole
  if (u.pathname === location.pathname && u.search === location.search && u.hash) return false;   // a jump within this page
  return true;
}
let swapN = 0, busy = null;
function rerun(script, n) {   // scripts parsed by DOMParser do not run: make them again
  const s = document.createElement("script");
  for (const at of script.attributes) s.setAttribute(at.name, at.value);
  if (script.src && script.type === "module") { const u = new URL(script.src); u.searchParams.set("sv", String(n)); s.src = u.href; }   // a module runs once per URL
  else if (!script.src) s.textContent = script.textContent;
  script.replaceWith(s);
}
function afterBody(doc) {   // Quarto's per-page set-up (anchors, code copy, cross-reference pop-ups) waits for DOMContentLoaded: run it now
  const src = doc.getElementById("quarto-html-after-body")?.textContent || "";
  const open = 'window.document.addEventListener("DOMContentLoaded", function (event) {';
  const body = src.trim();
  if (!body) return;
  if (!body.startsWith(open) || !body.endsWith("});")) { console.warn("mini.js: Quarto's after-body script has a new shape; page set-up skipped"); return; }
  const s = document.createElement("script");
  s.textContent = `(function (event) {${body.slice(open.length, -3)}})(new Event("DOMContentLoaded"));`;
  document.getElementById("quarto-html-after-body")?.replaceWith(Object.assign(s, { id: "quarto-html-after-body" }));
}
async function go(href, push) {
  const u = new URL(href, location.href);
  const mine = (busy = Symbol());
  let doc;
  try {
    const r = await fetch(u.href, { credentials: "same-origin" });
    if (!r.ok || !/text\/html/.test(r.headers.get("content-type") || "")) throw new Error(r.status);
    doc = new DOMParser().parseFromString(await r.text(), "text/html");
  } catch (e) { location.href = u.href; return; }
  if (mine !== busy) return;   // a later click won
  const next = doc.getElementById("quarto-content"), cur = document.getElementById("quarto-content");
  if (!next || !cur) { location.href = u.href; return; }   // not a Quarto page: the hand-off takes over on pagehide
  if (owner && owner !== audio && owner.isConnected !== false && (owner.currentSrc || owner.src)) {
    const was = !owner.paused;
    if (was || owner.currentTime >= 1) carry(owner, was);
    else { owner = null; box.hidden = true; document.body.classList.remove("sv-mini-on"); }   // nothing worth keeping
  }
  for (const a of allAudio()) if (!a.paused) a.pause();   // nothing left playing in the page being swapped out
  if (push) history.pushState({ sv: 1 }, "", u.href);
  here = u.pathname + u.search;
  for (const l of doc.head.querySelectorAll("link[rel=stylesheet]")) {   // a page's own stylesheet, if it has one the others lack
    if (![...document.head.querySelectorAll("link[rel=stylesheet]")].some((m) => m.href === l.href)) document.head.append(document.importNode(l, true));
  }
  document.title = doc.title;
  const keep = ["sv-mini-on"].filter((c) => document.body.classList.contains(c));
  document.body.className = doc.body.className;
  document.body.classList.add(...keep);
  const fresh = document.importNode(next, true);
  cur.replaceWith(fresh);
  swapN += 1;
  for (const s of fresh.querySelectorAll("script")) rerun(s, swapN);
  afterBody(doc);
  for (const l of document.querySelectorAll("#quarto-header .nav-link, #quarto-header .dropdown-item")) {
    const lu = l.href ? new URL(l.href) : null;
    const on = !!lu && lu.origin === u.origin && lu.pathname.replace(/\/$/, "/index.html") === u.pathname.replace(/\/$/, "/index.html");
    l.classList.toggle("active", on);
    on ? l.setAttribute("aria-current", "page") : l.removeAttribute("aria-current");
  }
  document.querySelectorAll("#quarto-header .dropdown-menu.show, #quarto-header .dropdown-toggle.show").forEach((m) => m.classList.remove("show"));
  document.getElementById("navbarCollapse")?.classList.remove("show");
  document.querySelectorAll("#quarto-header [aria-expanded='true']").forEach((t) => t.setAttribute("aria-expanded", "false"));
  const target = u.hash && document.getElementById(decodeURIComponent(u.hash.slice(1)));
  if (target) target.scrollIntoView();
  else if (push) scrollTo(0, 0);
  const h1 = fresh.querySelector("h1");
  if (h1) { h1.tabIndex = -1; h1.focus({ preventScroll: true }); }
  live.textContent = doc.title;
  hookFrames();
}
document.addEventListener("click", (e) => {
  const a = e.target.closest?.("a[href]");
  if (!a || box.contains(a) && a !== title || !swappable(a, e)) return;
  e.preventDefault();
  go(a.href, true);
});
history.scrollRestoration = "manual";
let here = location.pathname + location.search;   // Back over an in-page #link stays native: no refetch
addEventListener("popstate", () => {
  if (location.pathname + location.search === here) return;
  go(location.href, false);
});

// ---- start ----
const nav = document.querySelector("#quarto-header nav .container-fluid") || document.querySelector("#quarto-header nav");
if (nav) { nav.append(box); document.body.append(live); hook(document); hookFrames(); resume(); }
