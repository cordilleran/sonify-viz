"""
THE WHEEL, genre B-sides: full takes of The Wheel (arctic_bside.py) rearranged for two idioms. Both read The Wheel's published
state file and keep its process; only the instruments and the groove change. Each run writes a WAV and MP3, a score JSON
(per-bar checks) and an event score (_events.json) that the listening pages draw from.

    python arctic_genre_full.py drumline --prelude roll      The thinning line, v3 (30 Day Map Challenge 2026, Day 25)
    python arctic_genre_full.py meute                        the brass-band version, v3
    options: --seed 2026 (default) --years 1979-2026 (default) --prelude none|short|roll --clip SECONDS (an A/B cut)

KEPT FROM THE WHEEL (read from bside_state.json): 16 s per ice year, 52 weekly pulses with the Wheel's rubato edges, the 8-slot
wheel turning from 1979 in its real phase, slots gated by extent, the open-water octave above 0.45, the register voice every two
months from PIOMAS volume, the floor gated by the 12-month volume mean (14 to 24 thousand km3), the swell with extent, the room
iced by extent, and the six-day October coda.

TEMPO  32 beats in each 16 s bar: 120 bpm, 8 measures of 4/4 per ice year. The beat grid is warped through the bar's rubato
       edges, so the groove presses in freeze-up and drags in melt. The 52 weekly pulses are placed on the nearest of the
       bar's 128 sixteenths (an even 13-in-32 spread), so the wheel locks to the groove.

meute     brass band techno. Marimba on the wheel slots, turning to horn as ice volume falls; a rim click where the ice has
          taken a slot; real trumpet on the open-water octave; concert bass drum on every beat, backbeat snare, ghost notes,
          shaker; a sousaphone (tuba staccato) on the off-beats, gated by volume; trombone (and straight-mute trumpet above its
          range) on the register voice; a snare fill closes each ice year. Harmony: i - VI - III - VII in C minor (CHORDS).
drumline  percussion-led. The eight wheel slots become eight drums, low to high (timpani, tumba, low log drum, conga, quinto,
          high log drum, snare, triangle), so the outer drums drop first as the ice shrinks. Ten more drummers, one per Arctic
          sea (NSIDC regional extent), play a Euclidean cadence whose density is that sea's ice (extent / its own 1979-2026
          maximum), panned by the sea's longitude and placed front (Pacific) or back (Atlantic) by reverb send; a sea's
          drummer falls silent below 15 % of its maximum, so the number of drummers is the number of seas still iced.
          Looseness: each drummer's timing spread grows with its own open water. Floor: concert bass drum, gated by volume.
          Lead: a trumpet whose pitch climbs the wheel's scale with total open water, entering above 0.30 open water; a
          trombone joins above 0.55. Register voice: a warm pad. --prelude roll adds a 28 s roll call from the 1979-88
          average year (the coda's twin); the bars after it are unchanged.

CREDIT  Both idioms are inspired by the brass-and-drums instrumentation and marching energy of the band Meute (the drum line
        borrows its brass lead from the Meute version). They use no samples, recordings or transcriptions of Meute's music,
        and are not affiliated with or endorsed by the band. All instruments are VSCO 2 Community Edition samples (CC0);
        every note comes from the sea-ice data.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sampler as S  # noqa: E402
import synth as Y  # noqa: E402
import arctic_data as A  # noqa: E402
from sampler import Bus, Instrument, OneShots, SR, VSCO, make_ir  # noqa: E402
from dsp_core import HEAVY_OUT, ROOT  # noqa: E402

STATE = ROOT / "arctic-bside/assets/bside_state.json"
OPEN_WATER_FROM, LEAD_FROM, SEA_FLOOR = 0.45, 0.30, 0.15
ICE_ENV_REF = 16.0
BEATS, STEPS = 32, 128
# sea: longitude of the sea's centre (deg E), used for pan (sin) and depth (cos: Pacific front, Atlantic back)
SEAS = {"Beaufort": -140, "Chukchi": -170, "East-Siberian": 160, "Laptev": 125, "Kara": 70, "Barents": 40,
        "Greenland": -10, "Baffin": -65, "CanadianArchipelago": -100, "Central-Arctic": None}
# Meute harmony (v2: a new harmony, so the take repeats The Wheel less). A calendar plan,
# not data: each ice year's 8 measures run i - VI - III - VII in C minor, two measures each. The wheel's slot RANK is kept (slot 0
# lowest ... slot 7 highest, outer slots still drop first); only the pitches each rank takes follow the chord.
CHORDS = [("Cm", 36, [48, 55, 60, 63, 67, 70, 72, 75]), ("Ab", 32, [44, 51, 56, 60, 63, 67, 68, 72]),
          ("Eb", 39, [51, 55, 58, 63, 67, 70, 74, 75]), ("Bb7", 34, [46, 53, 58, 62, 65, 68, 70, 74])]
DEEP_FROM = 0.55        # drumline: the second, deeper brass (trombone) enters above this open water


def chord_at(step):
    return CHORDS[(step // 16 // 2) % 4]


def snap(m, chord):
    pcs = {v % 12 for v in chord[2]}
    return min((m + d for d in (0, -1, 1, -2, 2, -3, 3) if (m + d) % 12 in pcs), key=lambda v: abs(v - m))


SLOT_DRUMS = [("tim", "Timpani1_Hit_v3"), ("p", "Tumba-HitN_v2"), ("p", "LogDrumLo_MedM_v2"), ("p", "Conga-HitN_v2"),
              ("p", "Quinto-HitN_v2"), ("p", "LogDrumHi_MedM_v2"), ("p", "Snare2-taps_v3"), ("p", "Triangle3-HitM_v1")]


def active(nn):
    s = (8 - nn) // 2
    return set(range(s, s + nn))


def euclid(k, n, rot=0):
    return [((i + rot) * k) % n < k for i in range(n)]


def repitch(x, st):
    r = 2 ** (st / 12)
    idx = np.arange(int(len(x) / r)) * r
    return np.stack([np.interp(idx, np.arange(len(x)), x[:, c]) for c in range(2)], axis=1).astype(np.float32)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("idiom", choices=["meute", "drumline"])
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--years", default="1979-2026")
    ap.add_argument("--prelude", choices=["none", "short", "roll"], default="none",
                    help="drumline: an opening that mirrors the coda, from the 1979-88 average year (roll is v3)")
    ap.add_argument("--clip", type=float, default=0.0, help="also write an mp3 cut to prelude + this many seconds")
    ap.add_argument("--stems", default=None, help="also write each bus, dry, as FLAC into this folder (for narration samples)")
    a = ap.parse_args(argv)
    st = json.loads(STATE.read_text())
    wheel, cello_p, bar_s, per = st["wheel"], st["cello_pitches"], float(st["bar_s"]), st["per"]
    y0, y1 = (int(v) for v in a.years.split("-"))
    bars = [b for b in st["bars"] if y0 <= b["y"] <= y1]
    first_i = st["bars"].index(bars[0])
    rng = np.random.default_rng(a.seed)
    coda_s, tail = float(st["coda_s"]), 10.0
    off = {"none": 0.0, "short": 8.0, "roll": 28.0}[a.prelude]   # prelude length; the data start here
    dur = off + len(bars) * bar_s + coda_s
    n = int((dur + tail) * SR)
    meute = a.idiom == "meute"
    K = S.vsco_kit()
    P = K["perc"]
    TIMP = OneShots(VSCO / "Percussion/Timpani")
    brass = {"tpt": Instrument("Brass/Trumpet/stac", octave_offset=1), "tptm": Instrument("Brass/Trumpet/straightM-sus", octave_offset=1),
             "tbn": Instrument("Brass/Tenor Trombone/sus", octave_offset=1), "tuba": Instrument("Brass/Tuba/stac", octave_offset=1),
             "horn": Instrument("Brass/F Horn/stac", octave_offset=1)}
    B = {k: Bus(k, n, gain=g, hp=hp, send=sd) for k, g, hp, sd in (
        ("slots", 1.0, 60, 0.35), ("octave", 1.0, 250, 0.5), ("lead", 1.0, 200, 0.45), ("voice", 1.0, 50, 0.45),
        ("floor", 1.0, 25, 0.08), ("kit", 1.0, 30, 0.15), ("hi", 1.0, 2500, 0.2), ("line", 1.0, 80, 0.25), ("lineback", 1.0, 80, 0.7), ("deep", 1.0, 40, 0.45))}
    if meute:                                         # v2: the marimba sits back (darker, wetter)
        B["slots"].lp, B["slots"].send = 3200, 0.6
    MIX = {"meute": {"slots": 1.5, "octave": 2.5, "voice": 2.7, "floor": 3.3, "kit": 1.0, "hi": 1.6},
           "drumline": {"slots": 4.0, "lead": 1.3, "voice": 0.25, "floor": 0.8, "kit": 0.9, "hi": 6.0, "line": 2.2, "lineback": 1.8, "deep": 2.8}}
    for k, g in MIX[a.idiom].items():
        B[k].gain *= g
    # regional weekly extent per bar, as a fraction of each sea's own maximum (drumline only)
    if not meute:
        D = A.load()
        smax = {s: float(np.nanmax(D["reg"][s])) for s in SEAS}
        def reg_weeks(y):
            days = A.bar_days("ice", y)
            idx = np.clip([(d - D["first"]).days for d in days], 0, D["n"] - 1)
            return {s: np.array([np.nanmean(D["reg"][s][idx][7 * k:7 * k + 7]) for k in range(52)]) / smax[s] for s in SEAS}
        sea_pan = {s: (0.0 if lon is None else 0.85 * np.sin(np.radians(lon))) for s, lon in SEAS.items()}
        sea_front = {s: (True if lon is None else np.cos(np.radians(lon)) < 0) for s, lon in SEAS.items()}
        sea_pitch = dict(zip(SEAS, [-4, -2, 0, 2, 4, 5, -5, -3, 1, -7]))
        sea_rot = dict(zip(SEAS, [0, 3, 6, 9, 12, 2, 5, 8, 11, 14]))
    kicks, rows, tt, ext_t, gate_t = [], [], [], [], []
    EV = []                                           # event score for the visual pages: [t, voice, value, vel]
    ev = lambda t, v, x, g: EV.append([round(float(t), 3), v, x, round(float(g), 2)])
    for bi, b in enumerate(bars):
        i = first_i + bi
        t0 = off + bi * bar_s
        E = np.asarray(b["edges"]) * bar_s
        tp = lambda p: t0 + float(np.interp(p, np.arange(per + 1), E))          # pulse coordinate -> seconds
        gate = float(b["gate"])
        step_t = [tp(per * k / STEPS) for k in range(STEPS + 1)]
        played = dropped = lead_n = 0
        drummers = []
        RW = None if meute else reg_weeks(b["y"])
        for w in range(per):
            tt.append(tp(w + 0.5)); ext_t.append(b["ext"][w]); gate_t.append(gate)
        # ---- the wheel, on the sixteenth grid
        for w in range(per):
            k = int(round(STEPS * w / per))
            ts, d = step_t[k], step_t[min(STEPS, k + 2)] - step_t[k]
            slot = (i * per + st.get("pulse_offset", 0) + w) % 8
            ow, nn = b["ow"][w], b["nn"][w]
            pan = (-0.3, 0.3)[w % 2]
            if slot in active(nn):
                played += 1
                if meute:
                    m = chord_at(k)[2][slot]
                    wm, wh = np.sqrt(gate), np.sqrt(1 - gate)   # v2: as ice volume falls the wood turns to brass (marimba -> horn)
                    if wm > 0.01:
                        B["slots"].add(K["marimba"].note(m, 0.55 + (0.1 if slot == 0 else 0), dur=d * 1.5, release=0.3, rng=rng), ts * SR, gain=wm, pan=pan * 0.6)
                    if wh > 0.01:
                        B["slots"].add(brass["horn"].note(m, 0.6, dur=d * 1.2, release=0.15, rng=rng), ts * SR, gain=wh * 0.8, pan=pan * 0.5)
                    ev(ts, "wheel", m, 0.6); ev(ts, "horn", m, wh)
                    if ow > OPEN_WATER_FROM:
                        g = ((ow - OPEN_WATER_FROM) / (1 - OPEN_WATER_FROM)) ** 1.2 * 0.9
                        B["octave"].add(brass["tpt"].note(m + 12, 0.55, dur=d * 1.2, release=0.15, rng=rng), ts * SR, gain=g, pan=pan)
                        ev(ts, "octave", m + 12, g)
                else:
                    kind, pre = SLOT_DRUMS[slot]
                    x = (TIMP if kind == "tim" else P).hit(pre, 0.8, rng)[: int(1.5 * SR)]
                    jit = rng.normal(0, 0.004 + 0.012 * ow)
                    B["slots"].add(x, (ts + jit) * SR, gain=1.2 if slot in (0, 7) else 1.0, pan=-0.7 + 0.2 * slot)
                    ev(ts + jit, "wheel", slot, 0.8)
            else:
                dropped += 1
                if meute:
                    B["hi"].add(Y.rim(0.5), ts * SR, gain=1.2, pan=-pan * 0.4)
                ev(ts, "drop", slot, 0.5)
        # ---- groove on the warped beat grid
        for k in range(STEPS):
            ts = step_t[k]
            w = min(per - 1, int(per * k / STEPS))
            beat, sub = divmod(k, 4)
            meas_beat = beat % 4
            last_meas = beat >= BEATS - 4
            if meute:
                if sub == 0:
                    B["kit"].add(P.hit("BDrumNewhit_v5", 0.9, rng), ts * SR)
                    B["kit"].add(Y.kick(0.45, f0=50, decay=0.18, click=0.05), ts * SR, gain=0.6)
                    kicks.append(int(ts * SR))
                    if meas_beat in (1, 3):
                        B["kit"].add(P.hit("Snare2-taps_v4", 0.95, rng), ts * SR, gain=1.0, pan=0.1)
                if sub == 2 and gate > 0:                        # sousaphone on the off-beat
                    root = chord_at(k)[1]
                    m = root if (beat // 2) % 4 != 3 else root + 7  # chord root, its fifth on every fourth
                    ev(ts, "floor", m, gate)
                    B["floor"].add(brass["tuba"].note(m, 0.7, dur=(step_t[k + 1] - ts) * 1.6, release=0.08, rng=rng), ts * SR, gain=gate)
                if sub in (1, 3) and rng.random() < 0.3:
                    B["kit"].add(P.hit("Snare2-taps_v1", 0.4, rng), ts * SR, gain=0.45, pan=-0.15)
                if sub in (0, 2):
                    B["hi"].add(P.hit("Tamb1-Shake", 0.4 if sub else 0.25, rng), ts * SR, gain=0.5, pan=0.3)
                if last_meas and meas_beat >= 2:                 # the year's last two beats: a snare fill
                    B["kit"].add(P.hit("Snare2-taps_v3", 0.5 + 0.1 * sub, rng), ts * SR, gain=0.8, pan=0.05)
            else:
                if sub == 0 and gate > 0:
                    B["floor"].add(P.hit("BDrumNewhit_v6", 0.9, rng), ts * SR, gain=gate)
                    kicks.append(int(ts * SR))
                    ev(ts, "floor", 0, gate)
                # ten sea drummers
                for s in SEAS:
                    f = float(RW[s][w])
                    if not np.isfinite(f) or f < SEA_FLOOR:
                        continue
                    if k == 0:
                        drummers.append(s)
                    dens = int(np.clip(round(2 + 7 * f), 2, 9))
                    if euclid(dens, 16, sea_rot[s])[k % 16]:
                        jit = rng.normal(0.006 if not sea_front[s] else 0.0, 0.003 + 0.025 * (1 - f))
                        x = repitch(P.hit("Snare2-taps_v2" if f > 0.6 else "Snare2-taps_v1", 1.0, rng)[: int(0.5 * SR)], sea_pitch[s])
                        bus = "line" if sea_front[s] else "lineback"
                        B[bus].add(x, (ts + jit) * SR, gain=0.25 + 0.5 * f, pan=sea_pan[s])
                        ev(ts + jit, "sea:" + s, k % 16, f)
                # lead: a trumpet borrowed from Meute, pitch from total open water
                ow = b["ow"][w]
                if ow > LEAD_FROM and sub == 0 and (beat % 2 == 0 or ow > 0.6):
                    deg = int(np.clip(round(np.interp(ow, [LEAD_FROM, 0.85], [0, 7])), 0, 7))
                    m = wheel[deg] + 12
                    lead_n += 1
                    x = brass["tpt"].note(m, float(np.interp(ow, [LEAD_FROM, 0.85], [0.35, 0.8])), dur=(step_t[k + 2] - ts) * 0.9, release=0.12, rng=rng)
                    B["lead"].add(x, ts * SR, pan=0.1)
                    ev(ts, "lead", m, ow)
                # v2: a second, deeper brass (trombone) under the lead once the water opens further
                if ow > DEEP_FROM and sub == 0 and meas_beat in (0, 2):
                    deg = int(np.clip(round(np.interp(ow, [LEAD_FROM, 0.85], [0, 7])), 0, 7))
                    m = wheel[max(0, deg - 2)] - 12
                    g = float(np.clip((ow - DEEP_FROM) / 0.3, 0, 1)) ** 0.8
                    x = brass["tbn"].note(m, 0.5 + 0.3 * g, dur=(step_t[min(STEPS, k + 8)] - ts) * 0.95, release=0.25, rng=rng)
                    B["deep"].add(x, ts * SR, gain=g, pan=-0.2)
                    ev(ts, "deep", m, g)
                if sub == 0 and beat % 4 == 2:
                    B["hi"].add(P.hit("Tamb1-Shake", 0.3, rng), ts * SR, gain=0.4, pan=0.4)
        # ---- register voice, one note every two months
        seg = bar_s / 6
        for kk, ci in enumerate(b["cello"]):
            ci = int(ci[0] if isinstance(ci, list) else ci)
            m = cello_p[ci]
            if meute:
                m = snap(m, chord_at(int(kk * STEPS / 6)))
            ev(t0 + kk * seg, "voice", m, 1)
            vel = float(np.interp(b["vol"], [4, 32], [0.45, 0.75]))
            if meute:
                ins = brass["tbn"] if m <= 65 else brass["tptm"]
                x = S.sustain(ins, m, vel, seg * 1.05, rng, seg=3.0, xf=0.8, release=0.6)
            else:
                x = Y.pad_note(m, seg * 1.1, vel, cutoff=900, a=0.9, r=1.6, rng=rng)
            B["voice"].add(x, (t0 + kk * seg) * SR, pan=-0.15)
        state_played = sum((i * per + w) % 8 in active(b["nn"][w]) for w in range(per))
        rows.append({"y": b["y"], "played": played, "state_played": state_played, "dropped": dropped, "gate": gate, "vol": b["vol"],
                     "seas_iced_oct": len(drummers) if not meute else None, "lead_notes": lead_n if not meute else None})
    # ---- prelude: a different version of the outro as the intro, real data chosen to warm up the ear.
    # The coda's twin: a low open fifth where the coda's is high (thick ice), the floor at the 1979-88 mean gate, the full wheel
    # ungrooved, then (roll) the sea drummers join one by one around the pole, each at its own 1979-88 yearly mean ice.
    if off and not meute:
        cyc = [d for d in st["bars"] if 1979 <= d["y"] <= 1988]
        g0 = float(np.mean([d["gate"] for d in cyc]))
        step = bar_s / STEPS
        for m in (43, 50):                                        # G2 and D3: the coda's G4-D5 two octaves down
            B["voice"].add(Y.pad_note(m, off + 2.0, 0.6, cutoff=900, a=2.5, r=2.5, rng=rng), 0, gain=0.9, pan=-0.1)
        for j in range(int(off / (4 * step))):                    # floor: the bass drum on every beat from 2 s
            ts = j * 4 * step
            if ts >= 2.0:
                B["floor"].add(P.hit("BDrumNewhit_v6", 0.9, rng), ts * SR, gain=g0 * min(1.0, (ts - 1.5) / 4.0))
                kicks.append(int(ts * SR)); ev(ts, "floor", 0, g0)
        nwh = 0
        for c in range(int(np.ceil(off / bar_s))):                # the wheel from 4 s: all eight drums, weekly spacing, no groove
            for w in range(per):
                ts = c * bar_s + round(STEPS * w / per) * step
                if 4.0 <= ts < off:
                    slot = nwh % 8; nwh += 1
                    kind, pre = SLOT_DRUMS[slot]
                    B["slots"].add((TIMP if kind == "tim" else P).hit(pre, 0.7, rng)[: int(1.5 * SR)], ts * SR, gain=1.2 if slot in (0, 7) else 1.0, pan=-0.7 + 0.2 * slot)
                    ev(ts, "wheel", slot, 0.7)
        if a.prelude == "roll":
            Dd = A.load()
            fmean = {}
            for s_ in SEAS:
                vals = []
                for d in cyc:
                    days = A.bar_days("ice", d["y"]); idx = np.clip([(x - Dd["first"]).days for x in days], 0, Dd["n"] - 1)
                    vals.append(np.nanmean(Dd["reg"][s_][idx]) / smax[s_])
                fmean[s_] = float(np.nanmean(vals))
            ring = sorted((s_ for s_ in SEAS if SEAS[s_] is not None), key=lambda s_: (SEAS[s_] + 330) % 360)
            for e, s_ in enumerate(["Central-Arctic"] + ring):    # around the pole, as on the page
                f = fmean[s_]; dens = int(np.clip(round(2 + 7 * f), 2, 9)); start = 8.0 + 2.0 * e
                for k in range(int(start / step), int(off / step)):
                    if euclid(dens, 16, sea_rot[s_])[k % 16]:
                        ts = k * step + rng.normal(0.006 if not sea_front[s_] else 0.0, 0.003 + 0.025 * (1 - f))
                        x = repitch(P.hit("Snare2-taps_v2" if f > 0.6 else "Snare2-taps_v1", 1.0, rng)[: int(0.5 * SR)], sea_pitch[s_])
                        B["line" if sea_front[s_] else "lineback"].add(x, ts * SR, gain=0.25 + 0.5 * f, pan=sea_pan[s_])
                        ev(ts, "sea:" + s_, k % 16, f)
                print(f"  prelude: {s_} enters at {start:.0f} s, mean ice {f:.2f}, {dens} of 16")
    # ---- coda: six October days, the wheel restarts thin, a held fifth, no groove
    t0 = off + len(bars) * bar_s
    co = st["coda"]
    pulse_i = (first_i + len(bars)) * per
    for k in range(co["pulses"]):
        slot = (pulse_i + k) % 8
        if slot in active(co["n"]):
            ts = t0 + k * co["pulse_s"]
            if meute:
                B["slots"].add(K["marimba"].note(wheel[slot], 0.5, dur=0.3, release=0.3, rng=rng), ts * SR, pan=(-0.17, 0.17)[k % 2])
            else:
                kind, pre = SLOT_DRUMS[slot]
                B["slots"].add((TIMP if kind == "tim" else P).hit(pre, 0.6, rng)[: int(1.5 * SR)], ts * SR, pan=-0.7 + 0.2 * slot)
    for m in co["cello"]:
        x = S.sustain(brass["tptm"], m, 0.45, coda_s + 3, rng, seg=3.0, xf=0.8) if meute else Y.pad_note(m, coda_s + 3, 0.5, cutoff=900, a=1.2, r=3, rng=rng)
        B["voice"].add(x, t0 * SR, gain=0.8, pan=-0.1)
    # ---- shaping: swell with extent on voice and floor; Meute pumps the brass on the kick
    tt, ext_t, gate_t = np.array(tt), np.array(ext_t), np.array(gate_t)
    ts_all = np.arange(n) / SR
    sw = np.interp(ts_all, tt, np.interp(ext_t, [3.4, 16.5], [0.15, 1.0])).astype(np.float32)
    B["voice"].buf *= (0.45 + 0.55 * sw)[:, None]
    if not meute and len(kicks):
        g = np.interp(ts_all, tt, gate_t).astype(np.float32)
        sub = 0.6 * Y.sub_note(24, dur, 0.8)[:n] + 0.4 * Y.sub_note(36, dur, 0.6)[:n]
        if off:                                                    # prelude: the sub swells in with the bass drum
            g = g * np.clip((ts_all - 1.5) / 4.0, 0, 1).astype(np.float32)
        sub = sub[:n] * g[: len(sub), None] * Y.sidechain(len(sub), kicks, 0.6, 0.15)[:, None]
        B["floor"].add(sub.astype(np.float32), 0, gain=0.7)
    if meute:
        pump = Y.sidechain(n, kicks, 0.2, 0.15).astype(np.float32)
        for k in ("voice", "octave"):
            B[k].buf *= pump[:, None]
    ice = np.interp(ts_all, tt, np.clip(ext_t / ICE_ENV_REF, 0, 1) * 0.8).astype(np.float32)
    irs = {"open": make_ir(3.0 if meute else 4.0, bright=0.5, seed=23), "iced": make_ir(1.2 if meute else 1.6, bright=0.25, seed=31)}
    full = a.years == "1979-2026"
    if meute:
        name = "arctic_genre_meute_full_v3" if a.prelude == "none" and full else f"arctic_genre_meute_prelude_{a.prelude}_{a.years}"
    elif a.prelude == "roll" and full:
        name = "arctic_genre_drumline_full_v3"                    # v3: the 28 s roll-call prelude, then v2 unchanged
    else:
        name = "arctic_genre_drumline_full_v2" if a.prelude == "none" and full else f"arctic_genre_drumline_prelude_{a.prelude}_{a.years}"
    OUT = HEAVY_OUT / "arctic" / "genre"
    OUT.mkdir(parents=True, exist_ok=True)
    if a.stems:                                                   # the room envelope, every 10 ms, so a solo can be given its own reverb
        Path(a.stems).mkdir(parents=True, exist_ok=True)
        np.save(Path(a.stems) / "ice_env.npy", ice[:: SR // 100])
    mix, stems = S.master(list(B.values()), irs, OUT / f"{name}.wav", ir_env={"open": 1 - ice, "iced": ice}, free_buses=True, stems_dtype=np.float32, stems_dir=a.stems)
    S.to_mp3(OUT / f"{name}.wav", OUT / f"{name}.mp3")
    if a.clip:                                                    # A/B listening cut: prelude + a.clip s, 3 s fade
        import subprocess
        L = off + a.clip
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(OUT / f"{name}.wav"), "-t", f"{L:.2f}", "-af", f"afade=t=out:st={L - 3:.2f}:d=3",
                        "-b:a", "192k", str(OUT / f"{name}_clip.mp3")], check=True)
    peak = float(np.abs(mix).max())
    ok = all(r["played"] == r["state_played"] for r in rows) and peak <= 0.9
    score = {"name": name, "idiom": a.idiom, "bars": len(bars), "bar_s": bar_s, "bpm": BEATS * 60 / bar_s, "seed": a.seed,
             "duration_s": n / SR, "prelude_s": off, "peak": round(peak, 3), "checks_ok": ok, "rows": rows, "state": "arctic-bside/assets/bside_state.json",
             "samples": "VSCO 2 Community Edition (CC0), including the brass"}
    (OUT / f"{name}_score.json").write_text(json.dumps(score, indent=1))
    (OUT / f"{name}_events.json").write_text(json.dumps({"name": name, "fields": ["t", "voice", "value", "vel"], "bar_s": bar_s, "prelude_s": off, "years": [b["y"] for b in bars],
        "chords": [c[0] for c in CHORDS] if meute else None, "seas": {s: SEAS[s] for s in SEAS} if not meute else None, "events": EV}, separators=(",", ":")))
    print(f"seeds: {a.seed}")                                        # read by renders.py lock
    print(name, f"{n / SR / 60:.1f} min", "peak", round(peak, 3), "checks", "OK" if ok else "FAIL")
    for r in rows[::6] + [rows[-1]]:
        print(" ", r)
    print("stems dBFS", {k: round(float(20 * np.log10(np.sqrt((v ** 2).mean()) + 1e-12)), 1) for k, v in stems.items()})


if __name__ == "__main__":
    main()
