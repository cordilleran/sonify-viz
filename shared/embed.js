// sonify-viz embed contract, piece side (songbook spec §4.4, 2026-11-28).
// With ?embed the page gets the class .embedded (the wrapper supplies title, intro and footer) and posts its height to
// the parent: the bottom of its content, not scrollHeight, which never shrinks below the frame (MapChallenge lesson
// 1168). The old key wyrHeight is sent too, for one release, so wrappers not yet on embed-host.js keep working.
const embedded = new URLSearchParams(location.search).has("embed") && window.parent !== window;
if (embedded) {
  document.documentElement.classList.add("embedded");
  const bottom = () => {
    let b = 0;
    for (const e of document.body.children) {
      if (e.tagName === "SCRIPT" || e.tagName === "STYLE") continue;
      const cs = getComputedStyle(e);
      if (cs.display === "none" || cs.position === "fixed") continue;
      b = Math.max(b, e.getBoundingClientRect().bottom + window.scrollY + parseFloat(cs.marginBottom || 0));
    }
    return Math.ceil(b + parseFloat(getComputedStyle(document.body).paddingBottom || 0));
  };
  let last = 0, pending = 0;
  const post = () => {
    pending = 0;
    const h = bottom();
    if (Math.abs(h - last) < 2) return;
    last = h;
    window.parent.postMessage({ sonifyHeight: h, wyrHeight: h }, "*");
  };
  const soon = () => { if (!pending) pending = requestAnimationFrame(post); };
  addEventListener("load", soon);
  addEventListener("resize", soon);
  document.addEventListener("toggle", soon, true);   // <details> folds
  if ("ResizeObserver" in window) new ResizeObserver(soon).observe(document.body);
  soon();
}
export { embedded };
