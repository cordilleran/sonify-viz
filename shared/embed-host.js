// sonify-viz embed contract, wrapper side (songbook spec §4.4, 2026-11-28). One script for every Quarto wrapper:
//   <iframe class="companion" data-sonify src="piece/index.html?embed" ...></iframe>
//   <script type="module" src="shared/embed-host.js"></script>
// It (1) sets the frame's height from the piece's own message, only from that frame; (2) forwards the wrapper's query
// string (?t=, ?piece=, ?year=) into the frame; (3) passes Space to the frame's player when focus is on the page
// itself rather than a link, button or field, so Space plays wherever the listener is.
for (const f of document.querySelectorAll("iframe[data-sonify]")) {
  const q = new URLSearchParams(location.search);
  if ([...q.keys()].length) {
    const [base, query = ""] = f.getAttribute("src").split("?");
    const p = new URLSearchParams(query);
    for (const [k, v] of q) if (/^[a-z]{1,12}$/.test(k) && /^[\w.:-]{0,64}$/.test(v)) p.set(k, v);
    p.set("embed", "");
    f.src = `${base}?${p.toString().replace(/(^|&)embed=(?=&|$)/, "$1embed")}`;
  }
  addEventListener("message", (e) => {
    if (e.source !== f.contentWindow || !e.data) return;
    const h = e.data.sonifyHeight ?? e.data.wyrHeight;
    if (typeof h === "number" && h > 0 && h < 40000) f.style.height = `${h + 8}px`;
  });
  document.addEventListener("keydown", (e) => {
    if (e.code !== "Space" || e.repeat || e.ctrlKey || e.metaKey || e.altKey) return;
    const a = document.activeElement;
    if (a && a !== document.body && a !== document.documentElement) return;   // a link, button, field or the frame has focus
    e.preventDefault();
    f.contentWindow.postMessage({ sonify: "toggle" }, "*");
  });
}
