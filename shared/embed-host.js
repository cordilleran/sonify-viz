// sonify-viz embed contract, wrapper side (songbook spec §4.4, 2026-11-28). One script for every Quarto wrapper:
//   <iframe class="companion" data-sonify src="piece/index.html?embed" ...></iframe>
//   <script type="module" src="shared/embed-host.js"></script>
// It (1) sets the frame's height from the piece's own message, only from that frame; (2) forwards the wrapper's query
// string (?t=, ?piece=, ?year=, ?mode=, ?focus=) into the frame; (3) passes Space to the frame's player when focus is on the page
// itself rather than a link, button or field, so Space plays wherever the listener is.
const frames = [...document.querySelectorAll("iframe[data-sonify]")];
const PASS = ["t", "piece", "year", "mode", "focus"];   // the deep-link keys a piece understands (Superior: mode, focus); anything else stays on the wrapper
for (const f of frames) {
  const q = new URLSearchParams(location.search);
  const [base, query = ""] = f.getAttribute("src").split("?");
  const p = new URLSearchParams(query);
  let changed = false;
  for (const k of PASS) {
    const v = q.get(k);
    if (v != null && /^[\w.:-]{1,64}$/.test(v)) { p.set(k, v); changed = true; }
  }
  if (changed) {
    p.set("embed", "");
    f.src = `${base}?${p.toString().replace(/(^|&)embed=(?=&|$)/, "$1embed")}`;
  }
  addEventListener("message", (e) => {
    if (e.source !== f.contentWindow || e.origin !== location.origin || !e.data) return;
    const h = e.data.sonifyHeight ?? e.data.wyrHeight;
    if (typeof h === "number" && h > 0 && h < 40000) f.style.height = `${h + 8}px`;
  });
}
// One listener for the page. Space goes to the first frame only, so two players never start together. A frame marked
// data-sonify="no-space" (a tool with its own keys, such as the Brewer or Lightning) gets its height only: Space
// then scrolls the wrapper page as usual.
const spaceTo = frames.find((f) => f.dataset.sonify !== "no-space");
if (spaceTo) document.addEventListener("keydown", (e) => {
  if (e.code !== "Space" || e.repeat || e.ctrlKey || e.metaKey || e.altKey) return;
  if (!spaceTo.isConnected) return;   // this page was swapped out by the mini player (M10): its frame is gone
  const a = document.activeElement;
  if (a && a !== document.body && a !== document.documentElement) return;   // a link, button, field or the frame has focus
  e.preventDefault();
  spaceTo.contentWindow.postMessage({ sonify: "toggle" }, location.origin);
});
