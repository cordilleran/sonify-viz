"""
PILOT A - Granby River, water year 2023-24 (Oct 1 2023 - Sep 30 2024).
Any other year the records cover: `pilot_granby_wy2024.py wy2019` (WY2011-WY2024;
the arrangement was tuned on WY2024, and the phase thresholds assume a water year).
Key of D, 72 bpm, 1 bar = 3 days, ~7 minutes.

A warm El Nino winter: the Granby gauge flagged only 28 ice days, in broken
episodes, and the freshet came early and small (peak 147 m3/s vs 465 in the
2010-24 record). The piece should sound like a year that never fully
committed to winter.

LAYER             DATA (R = retrieved, D = derived, S = simulated)       SOUND
piano ostinato    Granby flow, in-year level (R)                        density: half notes -> 8ths
harmony / mode    day length (D) + Granby flow vs 15-yr normal (R)      mode brightness, 1 step per 8 bars
progression       hydrologic phase from Granby flow (D)                 which 4-chord loop plays
bass / cello      Granby flow (R)                                       contrabass root; cello 5th above at high flow
string pad        MODIS GPP, Granby valley (R) [GDD fallback (D)]       violins swell with plant productivity
ice               WSC "Ice Conditions" flag (R) + Billings temp (R)     freeze: glock + bowed cymbal; crackle + singing-ice
                                                                        chirps while frozen; breakup: cymbal swell + harp
rain / snow       Billings TOTAL_RAIN / TOTAL_SNOW (R)                  rain = harp drops, snow = glockenspiel flakes
reverb space      Billings snow on ground (R)                           snow cover = dark, short room (snow absorbs sound)
hand percussion   Burrell Creek flow + flashiness (R)                   tumba/conga/shaker, tresillo 3-3-2 at peak
redband trout     spawning window from temp proxy + season (S)          flute: short rising figure
whitefish         fall spawning window from temp proxy (S)              cello pizzicato: falling figure
birds             typical phenology windows (S timing, R recordings)     dipper (winter), thrush + bank swallow (summer)
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sampler as S
from sampler import Bus, bird_phrases, bird_phrases_v2, make_ir, SR
import seasonal as W
import variants as V
from timegrid import per_bar, smooth, norm01
from dsp_core import ice_crinkle_grain
import water_voices as WV

# Named parameters: variants/granby.yaml and remixes override these (variants.py)
DEFAULTS = {
    "year": "wy2024",
    "bpm": 72,
    "tonic": 50,            # MIDI; D3
    "mode": None,           # a mode name (e.g. "Dorian") freezes the harmony's mood
    "mode_range": [1, 4],   # Aeolian..Ionian, the ladder's span for season + anomaly
    "mute": [],             # layers left out of the mix
    "gains": {},            # layer -> gain, replacing the defaults below
    "seed": 2024,
    # v2 design choices (2026-11-28, redesign-wy-v2): every default is "v1", the locked render; variants/granby.yaml v2 sets them
    "engine": "v1",         # v2: sustain() equal-power crossfades, glue() hop fix, reverbs scaled by length, power crossfade
    "smooth": "v1",         # v2: daily envelopes and ramps instead of two-bar steps and hard thresholds (pad, drums, cello,
                            #     piano density, fish)
    "mix": "v1",            # v2: event buses low-passed and rebalanced, snow glockenspiel down a sixth
    "ice_texture": "v1",    # frozen days: v1 crackle | ticks (soft tuned ticks) | glass (Superior's bowed-glass tone)
    "ice_sing": "v1",       # cold frozen days: v1 sine chirp | ping (dispersive, low) | chill (slower, lower, softer) | boom | off
    "ice_gesture": "v1",    # freeze and breakup: v1 | v2 (glass ping + soft glockenspiel; breakup drop + harp; by episode length)
    "birds": "v1",          # v1 | v2 (whole phrases, soft fades, one place per species, seasonal fade at the window edges)
    "relief": False,        # one thinned bar at the end of each chord loop in the freshet peak
    "muffle": False,        # snow on the ground also darkens the upper layers (snow absorbs highs)
    "pad_thick": False,     # (smooth v2) a cello an octave under the pad
}


def main():
    OUT = W.LIGHT_OUT / "pilots"
    OUT.mkdir(parents=True, exist_ok=True)
    HEAVY = W.HEAVY_OUT / "pilots"  # WAV + stems (large) live in runtime
    HEAVY.mkdir(parents=True, exist_ok=True)
    P, Y, NAME, META = V.setup("granby", DEFAULTS)
    DAYS, N_DAYS, N_BARS = Y.days, Y.n_days, Y.n_bars
    rng = np.random.default_rng(P["seed"])
    np.random.seed(P["seed"])  # the ice grain helper uses the global RNG; seed it so renders repeat exactly

    TONIC = P["tonic"]
    BPM = P["bpm"]
    g = W.Grid(BPM, Y.n_bars)
    print(f"{N_BARS} bars, {g.dur / 60:.1f} min")

    # --------------------------------------------------------------- features --
    q_all, q_sym = W.wsc_series("granby_08NN002_2010_2024.json")
    b_all, _ = W.wsc_series("burrell_08NN023_2010_2024.json")
    clim = "billings_1100_climate_2010_2024.json"
    clim_T = W.climate_series(clim, "MEAN_TEMPERATURE")
    W.check_coverage({"Granby flow": q_all, "Burrell flow": b_all, "Billings temperature": clim_T}, Y)
    q = W.in_year(q_all, year=Y)
    qn = norm01(np.log(q))                                   # in-year level 0..1
    qpct = W.doy_percentile(q_all, year=Y)                   # vs. 15-yr normal
    ice = np.array([q_sym.get(str(d)) == "Ice Conditions" for d in DAYS])
    bq = W.in_year(b_all, year=Y)
    bn = norm01(np.log(bq))
    bflash = norm01(np.abs(np.diff(np.log(bq), prepend=np.log(bq[0]))))
    T = W.in_year(clim_T, year=Y)
    rain = W.in_year(W.climate_series(clim, "TOTAL_RAIN"), fill="zero", year=Y)
    snow = W.in_year(W.climate_series(clim, "TOTAL_SNOW"), fill="zero", year=Y)
    sog = W.in_year(W.climate_series(clim, "SNOW_ON_GROUND"), fill="zero", year=Y)
    DL = Y.daylength(49.03)
    gpp, gppn = W.modis_gpp_daily("granby_valley", Y)
    GPP_SOURCE = "MODIS MOD17A2HGF (retrieved)"
    if gpp is None:
        gdd = W.growing_degree_days(T)
        gppn = np.clip(smooth(np.maximum(0, T - 5), 21) / 12, 0, 1) * (gdd > 60)
        GPP_SOURCE = "growing-degree proxy from Billings temperature (derived; MODIS pull unavailable)"
    doy = np.array([d.timetuple().tm_yday for d in DAYS])
    Tproxy = smooth(T, 14)  # stand-in for water temperature (no Granby stream temp on record)

    # ---------------------------------------------------------------- harmony --
    bright = per_bar(0.7 * norm01(DL, 0, 100) + 0.3 * norm01(smooth(T, 15)))
    anom = per_bar(smooth(qpct, 15)) - 0.5
    modes = W.mode_track(bright, anom, lo=P["mode_range"][0], hi=P["mode_range"][1])
    if P["mode"]:
        modes = np.full(len(modes), [m[0] for m in W.MODES].index(P["mode"]))

    # phase uses LINEAR flow share of the year's peak (log flow, used for the
    # piano, would call a 20 m3/s February bump a "peak")
    qlin = smooth(q / q.max(), 9)
    dq = np.gradient(qlin)
    phase_day = np.where(ice | ((qlin < 0.1) & ((doy > 300) | (doy < 60))), "dormant",
                 np.where(qlin > 0.5, "peak",
                 np.where((dq > 0.004) & (qlin > 0.1), "rising",
                 np.where((dq < -0.003) & (qlin > 0.15), "recession", "low"))))
    PROG = {  # scale degrees (0 = tonic). Each loop is 4 chords x 2 bars.
        "dormant":   [0, 5, 0, 3],   # i  VI  i  iv   - still, circling home
        "rising":    [0, 3, 4, 5],   # i  iv  v  VI   - climbs, doesn't resolve
        "peak":      [5, 3, 0, 4],   # VI iv  i  v    - wide, 'anthemic'
        "recession": [0, 6, 5, 3],   # i  VII VI iv   - bass steps down: letting go
        "low":       [0, 3, 0, 5],   # i  iv  i  VI   - sparse, late-summer
    }
    bar_phase = W.phase_bars(phase_day, min_run=6)
    chords = W.chord_track(bar_phase, PROG, bars_per_chord=2)

    # ------------------------------------------------------------ instruments --
    K = S.vsco_kit()
    piano, bass, cello, cpizz, vln = K["piano"], K["bass"], K["cello"], K["cpizz"], K["vln"]
    flute, harp, glock, perc = K["flute"], K["harp"], K["glock"], K["perc"]

    n = g.n
    V2E, V2S, V2M = P["engine"] == "v2", P["smooth"] == "v2", P["mix"] == "v2"
    sus = (lambda ins, m, vel, dur, rng, **k: W.sustain(ins, m, vel, dur, rng, xfade="power", **k)) if V2E else \
        (lambda ins, m, vel, dur, rng, **k: W.sustain(ins, m, vel, dur, rng))
    BUSES = {
        "piano":  dict(gain=1.0, hp=70, send=0.35),
        "bass":   dict(gain=0.55, lp=900, send=0.12),
        "pad":    dict(gain=0.28, hp=220, send=0.6),
        "ice":    dict(gain=1.5, hp=500, send=0.5),
        "precip": dict(gain=1.05, hp=250, send=0.55),
        "perc":   dict(gain=2.0, hp=60, send=0.15),
        "fish":   dict(gain=0.24, hp=150, send=0.5),
        "birds":  dict(gain=0.2, hp=900, send=0.35),
    }
    if V2M:  # 2-5 kHz left to one voice at a time: event buses low-passed, the body and the quiet layers lifted
        BUSES.update(piano=dict(gain=0.85, hp=70, send=0.35), pad=dict(gain=0.35, hp=220, lp=3800, send=0.6),
                     ice=dict(gain=1.0, hp=150, lp=5000, send=0.45), precip=dict(gain=1.3, hp=200, lp=6000, send=0.55),
                     perc=dict(gain=2.0, hp=110, send=0.15), birds=dict(gain=0.16, lp=6500, send=0.45))
    if P["ice_gesture"] == "v2":
        BUSES["gesture"] = dict(gain=0.85, hp=180, lp=5500, send=0.55)
    B = {k: Bus(k, n, **kw) for k, kw in V.bus_settings(BUSES, P).items()}
    GB = "gesture" if "gesture" in B else "ice"

    def Y_st(x, width=0.0):
        """mono voice -> (n, 2), optionally widened (synth.stereo)."""
        import synth
        return synth.stereo(x, width=width)
    events = []  # (seconds, label) -> listening guide


    def mark(sec, text):
        events.append((round(sec, 1), text))


    def tones(b, lo, hi, prev=None, ext=(0, 2, 4, 8)):
        return W.voice_lead(prev, W.chord(chords[b], modes[b], TONIC, ext), lo, hi)


    # ---------------------------------------------------------- piano + bass --
    # relief (design candidate, remaster plan 4): the last bar of each 8-bar chord loop in the freshet peak is thinned
    relief = np.zeros(N_BARS, bool)
    if P["relief"]:
        run = 0
        for b in range(N_BARS):
            run = run + 1 if bar_phase[b] == "peak" else 0
            relief[b] = run > 0 and run % 8 == 0
    PATTERN = [0, 2, 3, 2, 1, 2, 3, 2]  # indexes into the 4-note voicing, low->high
    DENSITY = {0: [0, 4], 1: [0, 2, 4, 6], 2: list(range(8)), 3: list(range(8))}
    qn_bar, dl_bar = per_bar(qn), per_bar(norm01(DL, 0, 100))
    prev = None
    for b in range(N_BARS):
        v = tones(b, 55, 77, prev)
        prev = v
        lvl = int(np.sqrt(qn_bar[b]) * 3.99)
        base_vel = 0.28 + 0.3 * dl_bar[b] + 0.15 * qn_bar[b]
        if V2S:  # continuous: each subdivision fades in over its own flow range (v1: four hard steps)
            fade = {0: 1.0, 4: 1.0, 2: WV.ramp(qn_bar[b], 0.04, 0.12), 6: WV.ramp(qn_bar[b], 0.04, 0.12),
                    3: WV.ramp(qn_bar[b], 0.20, 0.18), 7: WV.ramp(qn_bar[b], 0.20, 0.18),
                    1: WV.ramp(qn_bar[b], 0.34, 0.20), 5: WV.ramp(qn_bar[b], 0.34, 0.20)}
            if relief[b]:
                fade = {k: (v if k in (0, 4) else 0.0) for k, v in fade.items()}
            steps_ = [k for k in range(8) if fade[k] >= 0.15]
            lvl = 3 if WV.ramp(qn_bar[b], 0.55, 0.23) > 0.15 and not relief[b] else min(lvl, 2)
        else:
            fade, steps_ = None, DENSITY[lvl]
        for step in steps_:
            vel = np.clip(base_vel + (0.1 if step in (0, 4) else 0) + rng.normal(0, 0.03), 0.1, 0.95)
            if fade is not None:
                vel = float(np.clip(vel * (0.45 + 0.55 * fade[step]), 0.1, 0.95))
            B["piano"].add(piano.note(v[PATTERN[step]], vel, dur=g.beat * 1.3, release=0.9, rng=rng),
                           g.s(b, step * 0.5, jitter_ms=7, rng=rng), pan=-0.1 + 0.05 * (PATTERN[step] - 1.5))
            if lvl == 3 and step in (3, 7):  # a soft upper-octave echo at full flow
                B["piano"].add(piano.note(v[PATTERN[step]] + 12, vel * 0.5, dur=g.beat, release=0.8, rng=rng),
                               g.s(b, step * 0.5 + 0.25, jitter_ms=5, rng=rng), pan=0.25)
        # left hand: low root each bar (the 'ground' under the ostinato)
        root_lo = W.voice_lead(None, [W.degree_to_midi(chords[b], modes[b], TONIC)], 38, 50)[0]
        B["piano"].add(piano.note(root_lo, 0.35 + 0.2 * qn_bar[b], dur=g.bar * 0.9, release=1.2, rng=rng),
                       g.s(b, 0, jitter_ms=4, rng=rng), pan=-0.2)
        if b % 2 == 0:  # chord change -> sustained strings
            vel = 0.3 + 0.5 * qn_bar[b]
            B["bass"].add(sus(bass, root_lo - 12 if root_lo > 45 else root_lo, vel, g.bar * 2, rng),
                          g.s(b), gain=0.9)
            if V2S:  # the cello fifth rises and recedes with flow instead of switching at 0.5
                cg = 0.5 * WV.ramp(qn_bar[b:b + 2].mean(), 0.45, 0.2)
                if cg > 0.02:
                    B["bass"].add(sus(cello, root_lo + 7, vel * 0.8, g.bar * 2, rng, attack=0.6), g.s(b), gain=cg, pan=0.2)
            elif qn_bar[b] > 0.5:
                B["bass"].add(W.sustain(cello, root_lo + 7, vel * 0.8, g.bar * 2, rng), g.s(b), gain=0.5, pan=0.2)

    # ------------------------------------------------------ plant productivity --
    gpp_bar = per_bar(gppn)
    prev = None
    if V2S:  # one continuous envelope from daily GPP: the pad fades in with green-up and breathes (v1: 2-bar steps)
        for b in range(0, N_BARS, 2):
            if gpp_bar[b:b + 2].max() < 0.03:
                prev = None
                continue
            v = tones(b, 64, 86, prev, ext=(2, 4, 8))
            prev = v
            gv = 0.25 + 0.55 * float(gpp_bar[b:b + 2].mean())
            for i, m in enumerate(v):
                B["pad"].add(sus(vln, m, gv, g.bar * 2, rng, attack=0.8), g.s(b), pan=(-0.5, 0.1, 0.5)[i])
            if P["pad_thick"]:  # GW 11-28: a little thicker - a cello an octave under the pad's lowest note
                B["pad"].add(sus(cello, min(v) - 12, gv * 0.9, g.bar * 2, rng, attack=1.0), g.s(b), gain=0.55, pan=-0.15)
        genv = np.clip((smooth(gppn, 9) - 0.05) / 0.95, 0, 1) ** 1.2
        B["pad"].buf *= WV.daily_env(genv, g.day_to_time(1), n)[:, None]
    else:
        for b in range(0, N_BARS, 2):
            if gpp_bar[b] < 0.08:
                prev = None
                continue
            v = tones(b, 64, 86, prev, ext=(2, 4, 8))
            prev = v
            for i, m in enumerate(v):
                B["pad"].add(W.sustain(vln, m, 0.2 + 0.6 * gpp_bar[b], g.bar * 2, rng), g.s(b), gain=gpp_bar[b] ** 1.2,
                             pan=(-0.5, 0.1, 0.5)[i])
    first_green = next((b for b in range(N_BARS) if gpp_bar[b] >= 0.08 and b > 40), None)  # spring, not the October tail

    # ------------------------------------------------------------------- ice --
    runs, _ = W.events_from_flag(ice, min_gap=3)
    if (P["ice_texture"], P["ice_sing"], P["ice_gesture"]) == ("v1", "v1", "v1"):
        for on, off in runs:
            b = on // 3
            top = tones(b, 79, 96)[::-1]
            for i, m in enumerate(top[:3]):  # descending glock: the surface closing
                B["ice"].add(glock.note(m, 0.45, dur=1.5, release=2.0, rng=rng), g.s(b, i * 0.5), gain=0.7, pan=0.3 - 0.3 * i)
            B["ice"].add(perc.hit("susCymb1-bow", 0.5, rng), g.s(b), gain=0.6)
            mark(g.day_to_time(on), f"Ice forms on the Granby ({DAYS[on]:%b %d}) - glockenspiel + bowed cymbal")
            for d in range(on, off + 1):
                cold = np.clip(-T[d] / 15, 0.1, 1)
                t0 = g.day_to_time(d)
                for _ in range(int(3 + 10 * cold)):
                    grain = ice_crinkle_grain(SR, dur=0.03, intensity=cold)[:, None].repeat(2, 1)
                    B["ice"].add(grain * 0.25, (t0 + rng.uniform(0, g.day_to_time(1))) * SR, pan=rng.uniform(-0.8, 0.8))
                if T[d] < -4 and rng.random() < 0.45:  # 'singing ice': dispersive descending chirp
                    L = 1.6
                    tt = np.arange(int(L * SR)) / SR
                    f = 2400 * np.exp(-tt * 1.6) + 350
                    chirp = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 2.2) * (1 - np.exp(-tt * 60))
                    B["ice"].add(chirp[:, None].repeat(2, 1) * 0.18, (t0 + rng.uniform(0, 1)) * SR, pan=rng.uniform(-0.6, 0.6))
            bo = min(off + 1, N_DAYS - 1)
            swell = perc.hit("susCymb1-cresc-Median", 0.6, rng)
            t_break = g.day_to_time(bo)
            t_freeze = g.day_to_time(on) + 1.0
            B["ice"].add(swell, max(t_freeze * SR, t_break * SR - len(swell) * 0.8), gain=0.6 if off - on >= 3 else 0.3)
            arp = tones(bo // 3, 57, 91)
            arp = sorted(set(arp + [m + 12 for m in arp]))
            for i, m in enumerate(arp):  # rising harp: the river opening
                B["ice"].add(harp.note(m, 0.5, rng=rng), t_break * SR + i * 0.09 * SR, gain=0.6, pan=-0.4 + 0.1 * i)
            mark(t_break, f"Ice breaks up ({DAYS[bo]:%b %d}) - cymbal swell + rising harp")

    else:  # v2 (redesign-wy-v2): Superior's ice vocabulary, gestures scaled by episode length, no alarms
        day_s = g.day_to_time(1)
        for on, off in runs:
            L = off - on + 1
            big = L >= 4  # a real freeze, not skim ice: the El Nino year's broken episodes stay small
            b = on // 3
            t_on = g.day_to_time(on)
            if P["ice_gesture"] == "v2":
                top = tones(b, 76, 88)
                B[GB].add(Y_st(WV.ping(top[-1], 0.32 + 0.15 * big, rng)), t_on * SR, gain=0.9, pan=0.15)
                if big:
                    for i, m in enumerate(sorted(tones(b, 67, 84))[::-1][:2]):  # two soft glockenspiel notes, falling
                        B[GB].add(glock.note(m, 0.25, dur=1.2, release=2.0, rng=rng), (t_on + 0.4 + i * g.beat * 0.5) * SR,
                                  gain=0.5, pan=0.1 - 0.2 * i)
                mark(t_on, f"Ice forms on the Granby ({DAYS[on]:%b %d}) - a glass ping" + (" and soft glockenspiel" if big else ""))
            else:
                top = tones(b, 79, 96)[::-1]
                for i, m in enumerate(top[:3]):
                    B[GB].add(glock.note(m, 0.45, dur=1.5, release=2.0, rng=rng), g.s(b, i * 0.5), gain=0.7, pan=0.3 - 0.3 * i)
                B[GB].add(perc.hit("susCymb1-bow", 0.5, rng), g.s(b), gain=0.6)
                mark(g.day_to_time(on), f"Ice forms on the Granby ({DAYS[on]:%b %d}) - glockenspiel + bowed cymbal")
            cold_d = np.clip(-T[on:off + 1] / 15, 0.1, 1)
            if P["ice_texture"] == "glass":  # one bowed-glass tone for the whole episode, louder as it gets colder
                m = sorted(tones(b, 72, 86))[1]
                nn = int((L * day_s + 1.5) * SR)
                env = WV.daily_env(cold_d, day_s, nn)
                x = WV.glass(m, nn, 0.22, rng) * env
                fa = min(nn // 3, int(1.5 * SR))
                x[:fa] *= np.linspace(0, 1, fa)
                x[-fa:] *= np.linspace(1, 0, fa)
                B["ice"].add(Y_st(x, 0.4), t_on * SR, pan=-0.2)
            acc = 0.0
            for d in range(on, off + 1):
                cold = np.clip(-T[d] / 15, 0.1, 1)
                t0 = g.day_to_time(d)
                if P["ice_texture"] == "v1":
                    for _ in range(int(3 + 10 * cold)):
                        grain = ice_crinkle_grain(SR, dur=0.03, intensity=cold)[:, None].repeat(2, 1)
                        B["ice"].add(grain * 0.25, (t0 + rng.uniform(0, day_s)) * SR, pan=rng.uniform(-0.8, 0.8))
                elif P["ice_texture"] == "ticks":  # soft tuned ticks, held near the river's place in the field
                    pool = tones(min(d // 3, N_BARS - 1), 76, 91)
                    for _ in range(int(2 + 6 * cold)):
                        m = int(rng.choice(pool)) if rng.random() < 0.5 else None
                        B["ice"].add(Y_st(WV.ice_tick(rng, cold, midi=m)), (t0 + rng.uniform(0, day_s)) * SR,
                                     pan=float(np.clip(-0.2 + rng.normal(0, 0.2), -0.55, 0.55)))
                if T[d] < -4:
                    sev = float(np.clip((-T[d] - 4) / 10, 0, 1))
                    if P["ice_sing"] == "v1":
                        if rng.random() < 0.45:
                            Lc = 1.6
                            tt = np.arange(int(Lc * SR)) / SR
                            f = 2400 * np.exp(-tt * 1.6) + 350
                            chirp = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 2.2) * (1 - np.exp(-tt * 60))
                            B["ice"].add(chirp[:, None].repeat(2, 1) * 0.18, (t0 + rng.uniform(0, 1)) * SR, pan=rng.uniform(-0.6, 0.6))
                    elif P["ice_sing"] in ("ping", "chill", "boom"):  # by cold severity, not a coin toss: colder spells sound more often
                        acc += (0.25 + 0.45 * sev) if P["ice_sing"] == "chill" else (0.35 + 0.65 * sev)
                        if acc >= 1.0:
                            acc -= 1.0
                            x = {"ping": WV.sing_ping, "chill": WV.chill_ping, "boom": WV.boom}[P["ice_sing"]](0.5 + 0.4 * sev, rng)
                            B["ice"].add(Y_st(x, 0.3), (t0 + rng.uniform(0, day_s * 0.8)) * SR, pan=float(rng.uniform(-0.35, 0.15)))
            bo = min(off + 1, N_DAYS - 1)
            t_break = g.day_to_time(bo)
            if P["ice_gesture"] == "v2":
                if big:  # Superior's breakup: a low drop and crack
                    root = W.voice_lead(None, [W.degree_to_midi(chords[bo // 3], modes[bo // 3], TONIC)], 38, 50)[0]
                    B[GB].add(Y_st(WV.drop(root, 0.35, rng)), t_break * SR, gain=0.8, pan=-0.1)
                arp = sorted(set(m for m in tones(bo // 3, 57, 86) + [m + 12 for m in tones(bo // 3, 57, 74)] if m <= 86))
                if not big:
                    arp = arp[:3]
                for i, m in enumerate(arp):  # rising harp: the river opening
                    B[GB].add(harp.note(m, 0.42, rng=rng), (t_break + 0.15 + i * 0.11) * SR, gain=0.6, pan=-0.4 + 0.1 * i)
                mark(t_break, f"Ice breaks up ({DAYS[bo]:%b %d}) - " + ("a low drop + rising harp" if big else "a short rising harp"))
            else:
                swell = perc.hit("susCymb1-cresc-Median", 0.6, rng)
                t_freeze = g.day_to_time(on) + 1.0
                B[GB].add(swell, max(t_freeze * SR, t_break * SR - len(swell) * 0.8), gain=0.6 if off - on >= 3 else 0.3)
                arp = tones(bo // 3, 57, 91)
                arp = sorted(set(arp + [m + 12 for m in arp]))
                for i, m in enumerate(arp):
                    B[GB].add(harp.note(m, 0.5, rng=rng), t_break * SR + i * 0.09 * SR, gain=0.6, pan=-0.4 + 0.1 * i)
                mark(t_break, f"Ice breaks up ({DAYS[bo]:%b %d}) - cymbal swell + rising harp")

    # -------------------------------------------------------------- rain/snow --
    for d in range(N_DAYS):
        b = min(d // 3, N_BARS - 1)
        t0 = g.day_to_time(d)
        if rain[d] > 0.2:
            pool = tones(b, 67, 91)
            for _ in range(min(9, int(round(1.6 * np.sqrt(rain[d]))))):
                B["precip"].add(harp.note(int(rng.choice(pool)), rng.uniform(0.25, 0.55), rng=rng),
                                (t0 + rng.uniform(0, g.day_to_time(1))) * SR, pan=rng.uniform(-0.7, 0.7))
        if snow[d] > 0.2:
            pool = tones(b, 72, 89) if V2M else tones(b, 81, 98)  # v2: flakes down a ninth, out of the 2-5 kHz crowd
            for _ in range(min(7, int(round(1.3 * np.sqrt(snow[d]))))):
                B["precip"].add(glock.note(int(rng.choice(pool)), 0.22, dur=1.0, release=2.5, rng=rng),
                                (t0 + rng.uniform(0, g.day_to_time(1))) * SR, gain=0.6, pan=rng.uniform(-0.8, 0.8))
    big_rain = int(np.argmax(rain))
    mark(g.day_to_time(big_rain), f"Wettest day, {rain[big_rain]:.0f} mm rain ({DAYS[big_rain]:%b %d}) - harp shower")
    big_snow = int(np.argmax(snow))
    mark(g.day_to_time(big_snow), f"Biggest snowfall, {snow[big_snow]:.0f} cm ({DAYS[big_snow]:%b %d}) - glockenspiel flurry")

    # ------------------------------------------------------- hand percussion --
    active = np.clip((smooth(qn, 7) - 0.25) / 0.2, 0, 1)
    drive = np.sqrt(np.clip(0.6 * bn + 0.4 * bflash, 0, 1)) * active
    drive_bar = per_bar(drive)
    SW = 0.12  # swing: offbeat 8ths land a little late
    for b in range(N_BARS):
        lv = drive_bar[b]
        if V2S:  # every voice fades in above its own threshold (v1: switched on at full velocity)
            th = dict(tumba=0.08, conga=0.28, tamb=0.42, quinto=0.47, tres=0.72)
            rm = {k: WV.ramp(lv, v, 0.15) for k, v in th.items()}
            if relief[b]:
                rm = {k: (v if k == "tumba" else 0.0) for k, v in rm.items()}
            if rm["tumba"] <= 0:
                continue
            for step in range(8):
                beat = step * 0.5 + (SW * 0.5 if step % 2 else 0)
                at = lambda: g.s(b, beat, jitter_ms=6, rng=rng)
                if step in (0, 5):
                    B["perc"].add(perc.hit("Tumba-HitN", (0.5 + 0.4 * lv) * rm["tumba"], rng), at(), pan=-0.3)
                if rm["conga"] > 0 and (step in (2, 6) or (lv > 0.6 and step == 3)):
                    B["perc"].add(perc.hit("Conga-HitN", (0.4 + 0.4 * lv) * rm["conga"], rng), at(), pan=0.25)
                if rm["tamb"] > 0 and step % 2:
                    B["perc"].add(perc.hit("Tamb1-Shake", (0.15 + 0.25 * lv) * rm["tamb"], rng), at(), pan=0.45)
                if rm["quinto"] > 0 and step == 7:
                    B["perc"].add(perc.hit("Quinto-Tap1", 0.3 * rm["quinto"], rng), at(), pan=0.5)
                if rm["tres"] > 0 and step in (0, 3, 6):
                    B["perc"].add(perc.hit("LogDrumLo", 0.55 * rm["tres"], rng), at(), pan=-0.5)
            continue
        if lv < 0.12:
            continue
        for step in range(8):
            beat = step * 0.5 + (SW * 0.5 if step % 2 else 0)
            at = lambda: g.s(b, beat, jitter_ms=6, rng=rng)
            if step in (0, 5):
                B["perc"].add(perc.hit("Tumba-HitN", 0.5 + 0.4 * lv, rng), at(), pan=-0.3)
            if lv > 0.3 and (step in (2, 6) or (lv > 0.6 and step == 3)):
                B["perc"].add(perc.hit("Conga-HitN", 0.4 + 0.4 * lv, rng), at(), pan=0.25)
            if lv > 0.45 and step % 2:
                B["perc"].add(perc.hit("Tamb1-Shake", 0.15 + 0.25 * lv, rng), at(), pan=0.45)
            if lv > 0.5 and step == 7:
                B["perc"].add(perc.hit("Quinto-Tap1", 0.3, rng), at(), pan=0.5)
            if lv > 0.78 and step in (0, 3, 6):  # tresillo 3-3-2 against the 4/4
                B["perc"].add(perc.hit("LogDrumLo", 0.55, rng), at(), pan=-0.5)
    peak_d = int(np.argmax(q))
    mark(g.day_to_time(peak_d), f"Freshet peak, {q[peak_d]:.0f} m3/s ({DAYS[peak_d]:%b %d}) - full ostinato + tresillo drums")
    first_perc = next((b for b in range(N_BARS) if drive_bar[b] >= (0.1 if V2S else 0.12)), None)
    if first_perc is not None:
        mark(g.t(first_perc), f"Burrell Creek wakes ({DAYS[first_perc * 3]:%b %d}) - hand drums enter")

    # ------------------------------------------------------------------- fish --
    in_window = lambda a, b_: ((doy >= a) & (doy <= b_)).astype(float)
    trout = np.exp(-((Tproxy - 8) / 2.5) ** 2) * in_window(91, 181) * (np.clip((qn - 0.25) / 0.15, 0, 1) if V2S else (qn > 0.3))
    whitefish = np.exp(-((Tproxy - 4.5) / 2.0) ** 2) * in_window(288, 344)
    tr_bar, wf_bar = per_bar(trout), per_bar(whitefish)
    first_t = first_w = None
    tr_fire, wf_fire = W.fire_bars(tr_bar, 0.6), W.fire_bars(wf_bar, 0.75)
    for b in range(N_BARS):
        if b in tr_fire:
            v = tones(b, 72, 90, ext=(4, 7, 8))  # 5th -> octave -> 9th, rising
            for i, m in enumerate(sorted(v)):
                if V2S:  # velocity follows the window's strength; shorter first notes, so the line rises cleanly
                    B["fish"].add(flute.note(m, 0.32 + 0.28 * min(1.0, tr_bar[b]), dur=(0.35 if i < 2 else 1.4) * g.beat,
                                             release=0.25 if i < 2 else 0.6, rng=rng), g.s(b, 1 + i * 0.5, jitter_ms=5, rng=rng), pan=0.35)
                else:
                    B["fish"].add(flute.note(m, 0.5, dur=(0.45 if i < 2 else 1.6) * g.beat * 2, release=0.6, rng=rng),
                                  g.s(b, 1 + i * 0.5, jitter_ms=5, rng=rng), pan=0.35)
            first_t = first_t if first_t is not None else b
        if b in wf_fire:
            v = sorted(tones(b, 50, 64, ext=(0, 2, 4)), reverse=True)
            for i, m in enumerate(v):
                B["fish"].add(cpizz.note(m, 0.35 + 0.25 * min(1.0, wf_bar[b]) if V2S else 0.55, rng=rng),
                              g.s(b, 2 + i * 0.5, jitter_ms=5, rng=rng), pan=-0.35)
            first_w = first_w if first_w is not None else b
    if first_t is not None:
        mark(g.t(first_t), f"Redband trout spawning window opens ({DAYS[first_t * 3]:%b %d}, simulated) - flute figure")
    if first_w is not None:
        mark(g.t(first_w), f"Mountain whitefish spawning ({DAYS[first_w * 3]:%b %d}, simulated) - cello pizzicato")

    # ------------------------------------------------------------------ birds --
    BIRDS = [  # (recording, day-of-year window, max prob per bar, gain) - typical timing, not observations
        ("american_dipper", (335, 366), 0.2, 0.7), ("american_dipper", (1, 75), 0.2, 0.7),
        ("swainsons_thrush_a", (140, 205), 0.35, 0.9), ("swainsons_thrush_b", (140, 205), 0.2, 0.9),
        ("bank_swallow", (125, 215), 0.18, 0.5),
    ]
    if P["birds"] == "v2":  # whole phrases, a place per species, arriving and leaving with the season, never two at once
        PLACE = {"american_dipper": (-0.45, 0.0), "swainsons_thrush_a": (0.5, 0.2), "swainsons_thrush_b": (0.5, 0.2),
                 "bank_swallow": (-0.1, 0.5)}  # (pan, distance 0 near .. 1 far)
        busy = []
        for name, (a, z), p, gain in BIRDS:
            phr = bird_phrases_v2(name, hp=900)
            win = in_window(a, z)
            taper = np.convolve(win, np.hanning(25) / np.hanning(25).sum(), mode="same")  # ~12-day ramps at each edge
            fire = W.fire_bars(per_bar(taper), p, phase=rng.uniform(0.3, 0.9))
            pan, dist = PLACE[name]
            for b in range(N_BARS):
                if b in fire:
                    x = phr[rng.integers(len(phr))]
                    t0 = g.t(b) + rng.uniform(0, 3) * g.beat
                    if any(abs(t0 - u) < 2.5 for u in busy):
                        continue
                    busy.append(t0)
                    near = float(np.clip(per_bar(taper)[b], 0, 1))  # at the window edges the bird is farther off
                    u = float(np.clip(dist + 0.5 * (1 - near), 0, 1))
                    x = WV.lowpass(x, 7000 - 3500 * u)
                    B["birds"].add(x * gain * (1 - 0.5 * u), t0 * SR, pan=pan + rng.uniform(-0.08, 0.08))
    else:
        for name, (a, z), p, gain in BIRDS:
            phr = bird_phrases(name)
            fire = W.fire_bars(per_bar(in_window(a, z)), p, phase=rng.uniform(0.3, 0.9))
            for b in range(N_BARS):
                if b in fire:
                    x = phr[rng.integers(len(phr))]
                    B["birds"].add(x * gain, g.s(b, rng.uniform(0, 3)), pan=rng.uniform(-0.7, 0.7))
    mark(g.day_to_time(Y.doy_index(140)), "Swainson's thrush arrives (typical ~May 20)")

    # ---------------------------------------------------------------- master --
    snowcov = np.clip(smooth(sog, 5) / 25, 0, 1)
    t_day = np.arange(n) / SR / g.day_to_time(1)
    snow_env = np.interp(t_day, np.arange(N_DAYS), snowcov)
    if P["muffle"]:  # snow absorbs highs: the upper layers darken with snow cover (a crossfade to a low-passed copy)
        for k in ("precip", "birds", "ice", "pad", "gesture"):
            if k in B:
                e = (0.7 * snow_env)[:, None].astype(np.float32)
                B[k].buf = B[k].buf * (1 - e) + WV.lowpass(B[k].buf, 2500) * e
    irv = 2 if V2E else 1
    irs = {"open": make_ir(3.4, bright=0.65, v=irv), "snow": make_ir(1.4, bright=0.1, seed=11, v=irv)}
    mix, stems = S.master([b for k, b in B.items() if k not in P["mute"]], irs, HEAVY / f"{NAME}.wav", stems_dir=HEAVY / f"{NAME}_stems",
                          ir_env={"open": 1 - snow_env, "snow": snow_env}, **(dict(ir_xfade="power", glue_fix=True) if V2E else {}))
    S.to_mp3(HEAVY / f"{NAME}.wav", OUT / f"{NAME}.mp3")

    # ------------------------------------------------------ score + guide ----
    for b in range(0, N_BARS, 8):
        if b == 0 or modes[b] != modes[b - 8]:
            mark(g.t(b), f"Mode -> {W.MODES[modes[b]][0]} ({DAYS[b * 3]:%b %d})")
    for b in range(1, N_BARS):
        if bar_phase[b] != bar_phase[b - 1]:
            mark(g.t(b), f"Phase -> {bar_phase[b]} ({DAYS[b * 3]:%b %d})")
    if first_green is not None:
        mark(g.t(first_green), f"Green-up: string pad enters ({DAYS[first_green * 3]:%b %d}; {GPP_SOURCE.split(' (')[0]})")
    events.sort()
    level = {k: float(20 * np.log10(np.sqrt((v ** 2).mean()) + 1e-12)) for k, v in stems.items()}
    score = {
        "name": NAME, "bpm": BPM, "tonic": "D", "bar_seconds": g.bar, "days_per_bar": 3,
        "duration_s": g.dur, "gpp_source": GPP_SOURCE,
        "days": [{"date": str(d), "t": round(g.day_to_time(i), 2), "flow": round(float(q[i]), 2),
                  "flow_pct_normal": round(float(qpct[i]), 3), "burrell": round(float(bq[i]), 3),
                  "ice": bool(ice[i]), "temp": round(float(T[i]), 1), "rain": float(rain[i]), "snow": float(snow[i]),
                  "snow_on_ground": float(sog[i]), "daylength": round(float(DL[i]), 2), "gpp_norm": round(float(gppn[i]), 3),
                  "trout_sim": round(float(trout[i]), 3), "whitefish_sim": round(float(whitefish[i]), 3)}
                 for i, d in enumerate(DAYS)],
        "bars": [{"bar": b, "t": round(g.t(b), 2), "mode": W.MODES[modes[b]][0], "degree": int(chords[b]),
                  "phase": bar_phase[b], "piano_density": int(np.sqrt(qn_bar[b]) * 3.99),
                  "perc_drive": round(float(drive_bar[b]), 3)} for b in range(N_BARS)],
        "events": events, "stem_rms_db": level,
    }
    if META:  # variants and remixes say what they changed; the published render has no such key
        score["variant"] = META
    with open(OUT / f"{NAME}_score.json", "w") as fh:
        json.dump(score, fh, indent=1)
    print("\n".join(f"{W.fmt_time(t)}  {e}" for t, e in events))
    print("stem RMS dBFS:", {k: round(v, 1) for k, v in level.items()})


if __name__ == "__main__":
    main()
