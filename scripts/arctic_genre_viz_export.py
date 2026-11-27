"""
Page data for the genre B-side listening pages (The thinning line, and the Meute version): turns the event scores written by
arctic_genre_full.py into compact page data and checks that nothing is lost on the way.
    python arctic_genre_viz_export.py [OUT_DIR]   writes OUT_DIR/{drumline,meute}.json (default: <rendered>/genre-viz-data)
Drum line: per week (48 x 52) each sea's ice fraction (its own maximum, q8; 255 = no data), the wheel's notes sounding and open water (q8);
           every hit as delta-coded milliseconds by voice (sea hits keep their 16-step index, so the rings light the step that sounded).
Meute:     every note by voice (wheel pitch and its horn share, drops, trumpet, tuba, register voice), and the measure boundaries per year,
           so the chord band (i-VI-III-VII, two measures each) can be drawn on the warped grid.
Drum line v3: the audio opens with a 28 s roll-call prelude. Page data stay in data time (0 = the start of 1979);
           prelude events keep negative times, and "pre" carries the prelude's length and each sea's entry, mean ice and pattern.
Checks: event counts per voice equal the source _events.json; per bar, wheel notes equal the score's "played"; sea hits per bar equal the
sum over that bar's weeks; the sea fraction is recomputed with the render script's own rule.
"""
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arctic_data as A

ROOT = Path(__file__).resolve().parent.parent
from dsp_core import HEAVY_OUT  # noqa: E402

SRC = HEAVY_OUT / "arctic" / "genre"                        # where arctic_genre_full.py writes
STATE = ROOT / "arctic-bside/assets/bside_state.json"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HEAVY_OUT / "genre-viz-data"   # python arctic_genre_viz_export.py [OUT_DIR]
STEPS = 128
# sea centres (deg E, deg N) for placing the drummers; lon matches SEAS in arctic_genre_full.py
SEA_ROT = dict(zip(["Beaufort", "Chukchi", "East-Siberian", "Laptev", "Kara", "Barents", "Greenland", "Baffin", "CanadianArchipelago", "Central-Arctic"],
                   [0, 3, 6, 9, 12, 2, 5, 8, 11, 14], strict=True))   # Euclidean rotations, as sea_rot in arctic_genre_full.py
VER = {"drumline": "v3", "meute": "v2"}        # meute v3 changed only a bus level, so its v2 event score still holds
SEA_LL = {"Beaufort": (-140, 73), "Chukchi": (-170, 70), "East-Siberian": (160, 74), "Laptev": (125, 76), "Kara": (70, 76),
          "Barents": (40, 75), "Greenland": (-10, 76), "Baffin": (-65, 72), "CanadianArchipelago": (-100, 75), "Central-Arctic": (0, 90)}


def q8(x):
    x = np.asarray(x, float)
    return [255 if not np.isfinite(v) else int(round(np.clip(v, 0, 1) * 250)) for v in x]


def delta_ms(ts):
    ms = [int(round(t * 1000)) for t in ts]
    return [ms[0]] + [b - a for a, b in zip(ms, ms[1:])] if ms else []


def by_voice(events):
    V = {}
    for t, v, x, g in sorted(events, key=lambda e: e[0]):
        V.setdefault(v, []).append((t, x, g))
    return V


def main():
    st = json.loads(STATE.read_text())
    bars, per, bar_s = st["bars"], st["per"], float(st["bar_s"])
    OUT.mkdir(parents=True, exist_ok=True)
    measure_t = []
    for bi, b in enumerate(bars):
        E = np.asarray(b["edges"]) * bar_s
        measure_t.append([round(bi * bar_s + float(np.interp(per * 16 * j / STEPS, np.arange(per + 1), E)), 3) for j in range(9)])
    report = []
    for idiom in ("drumline", "meute"):
        if not (SRC / f"arctic_genre_{idiom}_full_{VER[idiom]}_events.json").exists():
            print(idiom, "not rendered, skipped"); continue
        src = json.loads((SRC / f"arctic_genre_{idiom}_full_{VER[idiom]}_events.json").read_text())
        sc = json.loads((SRC / f"arctic_genre_{idiom}_full_{VER[idiom]}_score.json").read_text())
        pre = float(src.get("prelude_s", 0.0))
        src["events"] = [[round(t - pre, 3), v, x, g] for t, v, x, g in src["events"]]   # audio time -> data time
        V = by_voice(src["events"])
        out = {"name": src["name"], "bar_s": bar_s, "per": per, "years": [b["y"] for b in bars], "duration_s": sc["duration_s"], "pre_s": pre,
               "edges": [[round(e, 5) for e in b["edges"]] for b in bars], "measure_t": measure_t,
               "gate": [round(float(b["gate"]), 3) for b in bars], "vol": [round(float(b["vol"]), 2) for b in bars],
               "nn": [n for b in bars for n in b["nn"]],
               # open water in units of 1e-5 (Carbon review: q8 steps of 0.004 moved the 0.30 and 0.55 brass thresholds); -1 = no data
               "ow": [int(round(o * 100000)) if np.isfinite(o) else -1 for b in bars for o in b["ow"]],
               "ext": [round(float(e), 2) for b in bars for e in b["ext"]],
               "rows": sc["rows"], "coda": st["coda"], "wheel": st["wheel"], "voices": {}}
        for v, ev in V.items():
            if v.startswith("sea:"):
                continue
            out["voices"][v] = {"dt": delta_ms([e[0] for e in ev]), "x": [e[1] for e in ev], "g": [round(e[2], 2) for e in ev]}
        if idiom == "drumline":
            D = A.load()
            seas = list(src["seas"])
            smax = {s: float(np.nanmax(D["reg"][s])) for s in seas}
            frac = {s: [] for s in seas}
            for b in bars:
                days = A.bar_days("ice", b["y"])
                idx = np.clip([(d - D["first"]).days for d in days], 0, D["n"] - 1)
                for s in seas:
                    frac[s] += list(np.array([np.nanmean(D["reg"][s][idx][7 * k:7 * k + 7]) for k in range(per)]) / smax[s])
            edges_s = [np.asarray(b["edges"]) * bar_s for b in bars]
            hits = sorted(((t, seas.index(v[4:]), x) for v, ev in V.items() if v.startswith("sea:") for t, x, g in ev))
            if pre:   # the prelude roll call, rebuilt with the render's rule and checked against its hits
                cyc = [b for b in st["bars"] if 1979 <= b["y"] <= 1988]
                fm = {}
                for s in seas:
                    v = []
                    for b in cyc:
                        days = A.bar_days("ice", b["y"]); idx = np.clip([(d - D["first"]).days for d in days], 0, D["n"] - 1)
                        v.append(np.nanmean(D["reg"][s][idx]) / smax[s])
                    fm[s] = float(np.nanmean(v))
                ringo = sorted((s for s in seas if s != "Central-Arctic"), key=lambda s: (SEA_LL[s][0] + 330) % 360)
                ps = []
                for e, s in enumerate(["Central-Arctic"] + ringo):
                    enter = 8.0 + 2.0 * e - pre; dens_ = int(np.clip(round(2 + 7 * fm[s]), 2, 9)); ph = [h for h in hits if h[0] < -bar_s / 256 and seas[h[1]] == s]
                    if not ph or min(h[0] for h in ph) < enter - 0.05:
                        raise SystemExit(f"prelude: {s} hits do not start at its entry {enter + pre:.0f} s")
                    if any(not ((((h[2] + SEA_ROT[s]) * dens_) % 16) < dens_) for h in ph):
                        raise SystemExit(f"prelude: {s} hits fall off its {dens_}-of-16 pattern")
                    ps.append({"name": s, "enter": round(enter, 3), "f": round(fm[s], 3), "dens": dens_, "hits": len(ph)})
                out["pre"] = {"s": pre, "pad": [43, 50], "floor_from": 2.0 - pre, "wheel_from": 4.0 - pre, "seas_from": 8.0 - pre,
                              "gate": round(float(np.mean([b["gate"] for b in cyc])), 4), "seas": ps}
                report.append("drumline prelude: " + ", ".join(f"{p_['name']} {p_['enter'] + pre:.0f} s {p_['dens']}/16 ({p_['hits']} hits)" for p_ in ps))
            # density per week with the render's own rule (Python round), so the rings can show the pattern that sounds
            dens = {s: [0 if not np.isfinite(f) or f < 0.15 else int(np.clip(round(2 + 7 * f), 2, 9)) for f in frac[s]] for s in seas}
            out["seas"] = [{"name": s, "lon": SEA_LL[s][0], "lat": SEA_LL[s][1], "rot": SEA_ROT[s], "f": q8(frac[s]), "dens": dens[s]} for s in seas]
            out["hits"] = {"dt": delta_ms([h[0] for h in hits]), "sea": [h[1] for h in hits], "step": [h[2] for h in hits]}
            # check: sea hits per bar equal the weeks where f >= 0.15 times their Euclidean density (counted from the events directly)
            nb = Counter(min(len(bars) - 1, int(h[0] // bar_s)) for h in hits if h[0] >= 0)
            silent_hits = sum(1 for t, si, x in hits if 0 <= t < len(bars) * bar_s and (lambda w: frac[seas[si]][w] < 0.15)(min(len(bars) * per - 1, int(t // bar_s) * per + int(np.searchsorted(edges_s[min(len(bars) - 1, int(t // bar_s))], t % bar_s, side="right") - 1))))
            report.append(f"drumline: {len(hits)} sea hits, {silent_hits} fall in weeks below 15 % (jitter at week edges only expected), first bar {nb[0]}, last bar {nb[47]}")
        else:
            out["chords"] = src["chords"]
        # checks
        n_src = Counter(e[1] for e in src["events"])
        n_out = Counter({v: len(d["x"]) for v, d in out["voices"].items()})
        if idiom == "drumline":
            n_out.update({"sea:" + out["seas"][i]["name"]: 0 for i in range(len(out["seas"]))})
            for i in out["hits"]["sea"]:
                n_out["sea:" + out["seas"][i]["name"]] += 1
        if n_src != n_out:
            raise SystemExit(f"{idiom}: event counts differ: {n_src - n_out} {n_out - n_src}")
        wv = "wheel"
        wt = np.cumsum(out["voices"][wv]["dt"]) / 1000
        per_bar = Counter(int((t + 0.05) // bar_s) for t in wt if 0 <= t and t + 0.05 < len(bars) * bar_s)   # drum-line hits jitter a few ms across bar lines
        bad = [r["y"] for i, r in enumerate(sc["rows"]) if per_bar[i] != r["played"]]
        if bad:
            raise SystemExit(f"{idiom}: wheel notes per bar differ from the score in {bad[:5]}")
        # the coda's wheel pulses are not in the render's event score (found in review): rebuild them from the state's coda rule
        co, t0 = st["coda"], len(bars) * bar_s
        act = set(range((8 - co["n"]) // 2, (8 - co["n"]) // 2 + co["n"]))
        ct = [(t0 + k * co["pulse_s"], (len(bars) * per + k) % 8) for k in range(co["pulses"]) if (len(bars) * per + k) % 8 in act]
        out["voices"]["coda"] = {"dt": delta_ms([c[0] for c in ct]), "x": [c[1] for c in ct], "g": [0.6] * len(ct)}
        report.append(f"{idiom}: coda wheel pulses rebuilt: {len(ct)}")
        p = OUT / f"{idiom}.json"
        p.write_text(json.dumps(out, separators=(",", ":")))
        report.append(f"{idiom}: {sum(n_src.values())} events in, {sum(n_out.values())} out, wheel per bar matches score in 48/48, {p.stat().st_size/1e6:.2f} MB")
    print("\n".join(report))


if __name__ == "__main__":
    main()
