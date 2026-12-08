// sonify-viz shared player (songbook spec §4.4, 2026-11-28). One transport for every rendered piece.
//
//   import { mount } from "../shared/player.js";
//   const player = mount(el, { tracks: [{ id, title, src, duration, preload }], chapters, next, editions, autoAdvance });
//   player.time()          live currentTime (or a seek still waiting for metadata): read it inside the piece's own drawing loop
//   player.track()         the track playing now
//   player.load(id, {at})  switch track (keeps nothing else); `at` seconds
//   player.on(ev, fn)      ev: play | pause | seek | ended | track | edition
//   player.setEditions(id, {editions, changed})   give a track its editions (from cards.json, spec §4.7)
//   player.audio           the <audio> element, for pieces that need it (Web Audio analysers); do not drive it directly
//   player.setStrings(s)   relabel the controls (a page with a language switch)
//   player.relabel()       refresh the position bar's spoken value (after the page redraws, with opts.valueText)
//
// opts.audio adopts an <audio> element already in the page (its native controls are removed), so a page whose own
// script was written against that element keeps working. opts.strings: { play, pause, playFrom, position, version,
// next, player, sep } in the page's language (sep: ": ", or " : " in French); English by default. opts.valueText(t, d)
// returns the position bar's spoken value, for a page whose own clock is not minutes and seconds (Meridian: a date).
// Editions (M7): a track's `editions` ([{label, src, same_timeline}], latest first) and `changed` (the latest's changelog
// text) show a version menu and a "what changed" fold while that track is loaded; opts.editions applies to every track.
// Where both editions share a timeline the switch keeps the playhead; otherwise it starts at 0:00 and says why.
//
// Wraps a native <audio>, so the browser still decodes, seeks and handles media keys. Space plays and pauses unless
// focus is in a text field or on a button (a button handles Space itself). No animation loop runs while paused.
// With several players on a page, Space goes to the last one played (or the first), and starting one pauses the rest.

const fmt = (s) => {
  s = Math.max(0, Math.floor(s || 0));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), x = String(s % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${x}` : `${m}:${x}`;
};
const spoken = (s) => {
  s = Math.max(0, Math.round(s || 0));
  const m = Math.floor(s / 60), x = s % 60;
  return (m ? `${m} minute${m === 1 ? "" : "s"} ` : "") + `${x} second${x === 1 ? "" : "s"}`;
};
const el = (tag, attrs = {}, text) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (text != null) e.textContent = text;
  return e;
};

const players = [];   // every player on the page; Space goes to the last one played, or else the first
let lastPlayed = null;
// A page swapped out by the mini player (M10) leaves its players behind in this module: only players still in the
// document count, so Space and the media keys never go to one that was swapped away.
const target = () => (lastPlayed && lastPlayed.box.isConnected ? lastPlayed : players.find((p) => p.box.isConnected));

export function mount(root, opts) {
  const tracks = opts.tracks || [];
  if (!tracks.length) throw new Error("sonify player: no tracks");
  const listeners = {};
  const emit = (ev, d) => (listeners[ev] || []).forEach((f) => f(d));
  let cur = tracks[0], raf = 0, dragging = false, fromAt = null, pendingAt = null;   // pendingAt: a seek waiting for metadata   // fromAt: a ?t= start not yet played
  const S = { play: "Play", pause: "Pause", playFrom: "Play from", position: "Position", version: "Version", next: "Next", player: "Player", sep: ": ",
    latest: "latest", changed: "What changed", ownTimeline: "This version has its own timeline, so it starts from the beginning." };
  Object.assign(S, opts.strings || {});

  const audio = opts.audio || el("audio", { preload: "none" });
  audio.removeAttribute("controls");
  const box = el("div", { class: "sv-player", role: "group", "aria-label": opts.label || S.player });
  const play = el("button", { class: "sv-play", type: "button" }, S.play);   // the label changes, so no aria-pressed
  const title = el("span", { class: "sv-title" });
  const scrub = el("input", { class: "sv-scrub", type: "range", min: "0", step: "0.1", value: "0", "aria-label": S.position });
  const ticks = el("div", { class: "sv-ticks", "aria-hidden": "true" });
  const bar = el("div", { class: "sv-bar" });
  const clock = el("span", { class: "sv-time" });
  bar.append(scrub, ticks);
  box.append(play, title, bar, clock, audio);

  const edSel = el("select", { class: "sv-edition", "aria-label": S.version, hidden: "" });
  const fold = el("details", { class: "sv-changed", hidden: "" });
  const foldSum = el("summary", {}, S.changed || "What changed");
  const foldText = el("p");
  fold.append(foldSum, foldText);
  let eds = null, edPrev = 0;
  edSel.addEventListener("change", () => {
    const e = eds[+edSel.value], prev = eds[edPrev];
    const keep = !!(e.same_timeline && prev.same_timeline);
    // a seek or ?t= offer still waiting for metadata counts as the playhead (preload "none" pages)
    const now = pendingAt != null ? pendingAt : (fromAt != null && audio.readyState < 1 ? fromAt : audio.currentTime);
    const at = keep ? now : 0, was = !audio.paused;
    if (!keep && fromAt != null) { fromAt = null; if (!was) play.textContent = S.play; }
    edPrev = +edSel.value;
    pendingAt = null;
    setSrc(e.src, e.preload || cur.preload);
    if (keep && at) { if (audio.preload === "none") audio.preload = "metadata"; seekWhenReady(at); }
    if (was) audio.play().catch(() => {});
    note.textContent = keep ? "" : S.ownTimeline;
    label();
    emit("edition", { track: cur, edition: e, index: edPrev });
  });
  function showEditions() {   // the menu and fold belong to the track loaded now
    eds = (cur.editions && cur.editions.length > 1) ? cur.editions : (opts.editions && opts.editions.length > 1 ? opts.editions : null);
    edPrev = 0;
    edSel.replaceChildren();
    if (eds) eds.forEach((e, i) => edSel.append(el("option", { value: String(i) }, e.label + (i === 0 ? ` (${S.latest})` : ""))));
    edSel.hidden = !eds;
    const changed = eds && (cur.changed || opts.changed);
    fold.hidden = !changed;
    fold.open = false;
    foldText.textContent = changed || "";
    note.textContent = "";
  }
  box.append(edSel);
  const note = el("span", { class: "sv-note", "aria-live": "polite" });
  box.append(note, fold);

  let nextLink = null;
  if (opts.next) {
    nextLink = el("a", { class: "sv-next", href: opts.next.href, target: "_top" }, `${S.next}${S.sep}${opts.next.title} →`);
    box.append(nextLink);
  }
  root.append(box);

  function valueText(t, d) {
    return opts.valueText ? opts.valueText(t, d) : `${spoken(t)} of ${spoken(d)}`;
  }
  function seekTo(t) {   // a seek that also works before anything has loaded (preload "none"): it loads metadata, then seeks
    if (audio.readyState > 0) { audio.currentTime = t; label(); return; }
    const first = pendingAt == null;   // a drag sends many inputs: load once, seek to the last
    pendingAt = t;
    emit("seek", t);
    if (!first) return;
    if (audio.preload === "none") audio.preload = "metadata";
    audio.addEventListener("loadedmetadata", () => { if (pendingAt != null) { audio.currentTime = pendingAt; pendingAt = null; label(); } }, { once: true });
    audio.load();
  }
  function seekWhenReady(at) {   // a new src has no metadata yet; setting currentTime then is ignored by some browsers
    if (!at) return;
    if (audio.readyState > 0) audio.currentTime = at;
    else audio.addEventListener("loadedmetadata", () => { audio.currentTime = at; label(); }, { once: true });
  }
  function setSrc(src, preload) {
    audio.preload = preload || "metadata";
    audio.src = src;
  }
  function label() {
    const d = audio.duration && isFinite(audio.duration) ? audio.duration : cur.duration;
    scrub.max = String(d || 0);
    if (!dragging) scrub.value = String(audio.currentTime);
    clock.textContent = `${fmt(audio.currentTime)} / ${fmt(Math.round(d))}`;
    scrub.setAttribute("aria-valuetext", valueText(audio.currentTime, d));
  }
  function drawTicks() {
    ticks.replaceChildren();
    const ch = cur.chapters || opts.chapters || [];
    const d = cur.duration || 1;
    ch.forEach((c) => {
      const t = el("span", { class: "sv-tick", title: c.label });
      t.style.left = `${(100 * c.t) / d}%`;
      ticks.append(t);
    });
  }
  function load(id, { at = 0, autoplay = false } = {}) {
    const t = tracks.find((x) => x.id === id) || tracks[0];
    cur = t;
    pendingAt = null;
    if (fromAt != null && audio.paused) play.textContent = S.play;   // a ?t= offer belongs to the track it was made for
    fromAt = null;
    setSrc(t.src, t.preload);
    showEditions();
    title.textContent = tracks.length > 1 ? t.title : "";
    if (at && audio.preload === "none") audio.preload = "metadata";
    seekWhenReady(at);
    drawTicks();
    label();
    emit("track", t);
    if (autoplay) audio.play().catch(() => {});
  }
  function loop() {
    if (!dragging) scrub.value = String(audio.currentTime);
    clock.textContent = `${fmt(audio.currentTime)} / ${fmt(Math.round(audio.duration || cur.duration))}`;
    raf = requestAnimationFrame(loop);
  }

  play.addEventListener("click", () => (audio.paused ? audio.play().catch(() => {}) : audio.pause()));
  audio.addEventListener("play", () => {
    play.textContent = S.pause;
    cancelAnimationFrame(raf); raf = requestAnimationFrame(loop);
    emit("play", cur);
  });
  audio.addEventListener("pause", () => {
    play.textContent = S.play;
    cancelAnimationFrame(raf); raf = 0; label();
    emit("pause", cur);
  });
  audio.addEventListener("loadedmetadata", label);
  audio.addEventListener("seeked", () => { label(); emit("seek", audio.currentTime); });
  audio.addEventListener("ended", () => {
    emit("ended", cur);
    if (opts.autoAdvance) {
      const i = tracks.indexOf(cur);
      if (i < tracks.length - 1) load(tracks[i + 1].id, { autoplay: true });
    }
  });
  audio.addEventListener("timeupdate", () => {   // ~4 Hz: enough to keep the spoken position fresh while playing
    if (!raf) return;
    scrub.setAttribute("aria-valuetext", valueText(audio.currentTime, audio.duration || cur.duration));
  });
  scrub.addEventListener("pointerdown", () => { dragging = true; });
  addEventListener("pointerup", () => { dragging = false; });
  scrub.addEventListener("input", () => seekTo(+scrub.value));

  const typing = (e) => e && e !== scrub && (e.isContentEditable || /^(INPUT|TEXTAREA|SELECT|BUTTON|SUMMARY)$/.test(e.tagName) ||
    e.getAttribute("role") === "button");
  const me = { box };
  players.push(me);
  audio.addEventListener("play", () => {   // one sound at a time: starting this player pauses the others
    lastPlayed = me;
    for (const o of players) if (o !== me && o.audio && !o.audio.paused) o.audio.pause();
  });
  document.addEventListener("keydown", (e) => {
    if (e.code !== "Space" || e.repeat || e.ctrlKey || e.metaKey || e.altKey || typing(document.activeElement)) return;
    if (!box.isConnected) return;
    if (!box.contains(document.activeElement) && target() !== me) return;   // focus on a player's own bar picks it
    e.preventDefault();
    play.click();
  });
  window.addEventListener("message", (e) => {   // the wrapper page passes Space on (shared/embed-host.js)
    if (e.source === window.parent && e.origin === location.origin && e.data && e.data.sonify === "toggle" && target() === me) play.click();
  });

  if ("mediaSession" in navigator) {   // the media keys follow the player that last started (or the first on the page)
    const ms = navigator.mediaSession;
    const set = (k, f) => { try { ms.setActionHandler(k, f); } catch (e) { /* an action this browser does not support */ } };
    const claim = () => {
      set("play", () => audio.play());
      set("pause", () => audio.pause());
      const multi = tracks.length > 1 && !!opts.skip;   // only a page that follows the 'track' event (the songbook) offers skip keys
      set("nexttrack", multi ? () => { const i = tracks.indexOf(cur); if (i < tracks.length - 1) load(tracks[i + 1].id, { autoplay: !audio.paused }); } : null);
      set("previoustrack", multi ? () => { const i = tracks.indexOf(cur); if (i > 0) load(tracks[i - 1].id, { autoplay: !audio.paused }); } : null);
      if (window.MediaMetadata) ms.metadata = new MediaMetadata({ title: cur.title, artist: "sonify-viz" });
    };
    const other = [...document.querySelectorAll("audio")].some((a) => a !== audio && !a.paused);   // the mini player, after a page swap
    if (target() === me && !other) claim();
    audio.addEventListener("play", claim);
  }

  me.audio = audio;
  load(cur.id);
  // ?t=SECONDS (or m:ss) opens at that moment, and the player offers to resume there: browsers block autoplay, so it
  // takes one press. "Open at this moment" links from the home page use it (spec §4.5).
  const tq = new URLSearchParams(location.search).get("t");
  if (tq && /^\d{1,5}(:\d\d)?$/.test(tq)) {
    const at = tq.includes(":") ? +tq.split(":")[0] * 60 + +tq.split(":")[1] : +tq;
    if (at > 0 && at < (cur.duration || 1e9)) {
      const t0 = cur;
      const go = () => { if (cur !== t0) return; audio.currentTime = at; label(); };   // not if the track changed first
      audio.readyState > 0 ? go() : audio.addEventListener("loadedmetadata", go, { once: true });
      if (audio.preload === "none") audio.preload = "metadata";
      fromAt = at;
      play.textContent = `${S.playFrom} ${fmt(at)}`;
      audio.addEventListener("play", () => { fromAt = null; play.textContent = S.pause; }, { once: true });
    }
  }
  function setStrings(s) {
    Object.assign(S, s);
    play.textContent = !audio.paused ? S.pause : fromAt != null ? `${S.playFrom} ${fmt(fromAt)}` : S.play;
    box.setAttribute("aria-label", opts.label || S.player);
    scrub.setAttribute("aria-label", S.position);
    edSel.setAttribute("aria-label", S.version);
    foldSum.textContent = S.changed;
    if (eds) eds.forEach((e, i) => { edSel.options[i].textContent = e.label + (i === 0 ? ` (${S.latest})` : ""); });
    if (nextLink) nextLink.textContent = `${S.next}${S.sep}${opts.next.title} →`;
  }
  return {
    audio,
    setStrings,
    relabel: () => label(),   // re-read the position after the page has redrawn (with opts.valueText)
    time: () => (pendingAt != null ? pendingAt : audio.currentTime),   // a seek waiting for metadata already counts
    track: () => cur,
    load,
    setEditions(id, ed) {   // a page that reads cards.json after mounting gives a track its editions this way
      const t = tracks.find((x) => x.id === id);
      if (!t || !ed) return;
      t.editions = ed.editions; t.changed = ed.changed;
      if (t === cur && !edPrev) showEditions();
    },
    play: () => audio.play(),
    pause: () => audio.pause(),
    seek: (t) => seekTo(t),
    on: (ev, fn) => ((listeners[ev] ||= []).push(fn), undefined),
  };
}
