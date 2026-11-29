"""
Water-year v2 voices (2026-11-28; review redesign-wy-v2/261128-water-year-v2-review-reconciled.md).

Replacements for the v1 layers GW heard as harsh (Granby ice, Okanagan frost and heat), plus the helpers the v2
arrangement uses to replace two-bar steps with daily envelopes. glass(), ping() and drop() are copied from
icecover.py (Superior Ice Year) so the suite shares one ice vocabulary while that piece's lock stays independent.

Every voice returns float32 at SR, mono (n,) unless it says stereo (n, 2), and takes an explicit rng.
"""
import numpy as np
from scipy.signal import butter, sosfilt

import synth as Y
from sampler import SR


def lowpass(x, hz, order=2):
    return sosfilt(butter(order, min(hz, SR * 0.45), "lowpass", fs=SR, output="sos"), x, axis=0).astype(np.float32)


# ------------------------------------------------------------ envelopes ----
def daily_env(values, day_s, n, start_day=0):
    """A daily series -> a per-sample envelope over n samples (linear between day centres), so a layer's level follows
    the record day by day instead of stepping every two bars."""
    t_day = np.arange(n) / SR / day_s + start_day
    return np.interp(t_day, np.arange(len(values)) + 0.5, np.asarray(values, dtype=float)).astype(np.float32)


def ramp(x, lo, width):
    """0 below lo, 1 above lo + width, linear between: a threshold that fades rather than switches."""
    return float(np.clip((x - lo) / width, 0.0, 1.0))


def episode_runs(mask):
    """Contiguous True runs of a boolean array -> list of (start, end_exclusive)."""
    m = np.concatenate([[False], np.asarray(mask, bool), [False]])
    d = np.diff(m.astype(int))
    return list(zip(np.where(d == 1)[0], np.where(d == -1)[0]))


# -------------------------------------------------------- ice: textures ----
def ice_tick(rng, intensity, midi=None):
    """Crackle and frost, v2 'ticks': one soft brittle event, 4 to 12 ms, band-limited to 0.9-4 kHz and levelled by
    RMS (v1: sub-millisecond clicks, high-passed at 6.5 kHz, each peak-normalised to 1). With `midi`, a faint damped
    sine on that chord tone rings under the burst, like a tiny glass. Level grows with intensity (0..1)."""
    dur = rng.uniform(0.004, 0.012)
    n = int((dur + (0.18 if midi is not None else 0.02)) * SR)
    t = np.arange(n) / SR
    burst = rng.standard_normal(n) * np.exp(-t / (dur / 3))
    burst[: int(0.0015 * SR)] *= np.linspace(0, 1, int(0.0015 * SR))
    x = Y.bandpass(burst, 900, 4000, order=4)
    x /= np.sqrt((x[: int(dur * SR)] ** 2).mean()) + 1e-9
    if midi is not None:
        f = float(Y.midi_hz(midi))
        x = x + 1.4 * np.sin(2 * np.pi * f * t) * np.exp(-t / 0.06) * (1 - np.exp(-t / 0.002))
    return (x * 0.05 * (0.15 + 0.85 * intensity)).astype(np.float32)


def glass(midi, n, level, rng):
    """Superior Ice Year's ice voice (icecover.py): a bowed-glass tone, two sines beating slowly plus the glass's
    inharmonic 2.756 partial, with a slow random glint."""
    t = np.arange(n) / SR
    f = float(Y.midi_hz(midi))
    beat = rng.uniform(0.25, 0.6)
    x = (np.sin(2 * np.pi * f * t + rng.uniform(0, 6.28)) + 0.6 * np.sin(2 * np.pi * (f + beat) * t)
         + 0.18 * np.sin(2 * np.pi * 2.756 * f * t + rng.uniform(0, 6.28)))
    k = np.cumsum(rng.standard_normal(int(n / SR * 2) + 2))
    k = (k - k.min()) / (np.ptp(k) + 1e-9)
    glint = 0.35 + 0.65 * np.interp(t, np.arange(len(k)) / 2, k) ** 2
    return (x / 2.2 * level * glint).astype(np.float32)


def shimmer(rng, n, level, lo=900, hi=2600):
    """Frost, v2 'shimmer': slow narrowband air swells (150-350 ms attack), low crest: dry cold air, not clicks."""
    x = Y.bandpass(rng.standard_normal(n), lo, hi, order=4)
    k = np.cumsum(rng.standard_normal(int(n / SR * 3) + 2))
    k = (k - k.min()) / (np.ptp(k) + 1e-9)
    sw = np.interp(np.arange(n) / SR, np.arange(len(k)) / 3, k) ** 2
    x = lowpass(x * sw, 4500, order=4)
    a = min(n, int(rng.uniform(0.15, 0.35) * SR))
    x[:a] *= np.linspace(0, 1, a)
    x[-a:] *= np.linspace(1, 0, a)
    return (x / (np.sqrt((x ** 2).mean()) + 1e-9) * 0.02 * level).astype(np.float32)


# --------------------------------------------------------- ice: gestures ----
def ping(midi, vel, rng, dur=1.2):
    """Freeze (icecover.py): a brief brittle glass ping (a sine plus the 2.756 partial, ~0.35 s decay) and a 30 ms
    filtered-noise tick."""
    t = np.arange(int(dur * SR)) / SR
    f = float(Y.midi_hz(midi))
    x = (np.sin(2 * np.pi * f * t) * np.exp(-t / 0.35) + 0.3 * np.sin(2 * np.pi * 2.756 * f * t) * np.exp(-t / 0.12))
    tick = Y.bandpass(rng.standard_normal(len(t)), 3000, 6500) * np.exp(-t / 0.012) * 0.18
    x[:48] *= np.linspace(0, 1, 48)
    return ((x + tick) * vel * 0.5).astype(np.float32)


def drop(midi, vel, rng, dur=2.2):
    """Breakup (icecover.py): a low sub drop (sine with a fast pitch fall) and a short band-limited crack."""
    t = np.arange(int(dur * SR)) / SR
    f = float(Y.midi_hz(midi))
    x = np.sin(2 * np.pi * (f * (1 + 0.6 * np.exp(-t / 0.06))) * t) * np.exp(-t / 0.55)
    crack = Y.bandpass(rng.standard_normal(len(t)), 400, 1400) * np.exp(-t / 0.08) * 0.2
    x[:48] *= np.linspace(0, 1, 48)
    return ((x + crack) * vel).astype(np.float32)


def sing_ping(vel, rng, dur=0.9):
    """Singing ice, v2 'ping': a fast dispersive glide from 1,400 to 220 Hz (under 60 ms above 1.2 kHz), two soft
    inharmonic partials, a 200 Hz thump, a 30 ms attack and a 3.2 kHz low-pass (v1: a pure sine from 2,750 Hz with
    a 17 ms attack, heard as an alarm)."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = 1180 * np.exp(-t * 5.0) + 220
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = (np.sin(ph) + 0.32 * np.sin(1.47 * ph) + 0.16 * np.sin(2.18 * ph)) * np.exp(-t / 0.22)
    x += 0.5 * np.sin(2 * np.pi * 200 * t) * np.exp(-t / 0.08)
    x *= 1 - np.exp(-t / 0.01)
    x[-int(0.1 * SR):] *= np.linspace(1, 0, int(0.1 * SR))
    return (lowpass(x, 3200) * vel * 0.3).astype(np.float32)


def chill_ping(vel, rng, dur=1.6):
    """Singing ice, v2 'chill' (GW 11-28: the ping, but more chill): a slower, lower glide (900 to 180 Hz), a 60 ms
    attack, a long soft decay and a 2.2 kHz low-pass, at about half the ping's level."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = 720 * np.exp(-t * 2.6) + 180
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = (np.sin(ph) + 0.22 * np.sin(1.47 * ph) + 0.08 * np.sin(2.18 * ph)) * np.exp(-t / 0.45)
    x += 0.3 * np.sin(2 * np.pi * 160 * t) * np.exp(-t / 0.12)
    x *= 1 - np.exp(-t / 0.02)
    x[-int(0.3 * SR):] *= np.linspace(1, 0, int(0.3 * SR))
    return (lowpass(x, 2200) * vel * 0.16).astype(np.float32)


def boom(vel, rng, dur=2.0):
    """Singing ice, v2 'boom': lake and river ice booming as it contracts in the cold, a low thump falling from 180 to
    60 Hz, a band-limited rumble and a short dark dispersive tail."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = 120 * np.exp(-t * 6.0) + 60
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.35)
    x += 0.35 * Y.bandpass(rng.standard_normal(n), 80, 400) * np.exp(-t / 0.25)
    tail_f = 700 * np.exp(-t * 4.0) + 150
    x += 0.15 * np.sin(2 * np.pi * np.cumsum(tail_f) / SR) * np.exp(-t / 0.5) * (1 - np.exp(-t / 0.05))
    x *= 1 - np.exp(-t / 0.004)
    return (lowpass(x, 1800) * vel * 0.6).astype(np.float32)
