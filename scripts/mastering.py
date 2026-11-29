"""
Master a WAV to a loudness target as an MP3 (remaster v1.1, 2026-11-28).

A plain gain sets the loudness; a true-peak limiter (alimiter on a 4x oversampled signal) holds the ceiling only where
the gain would clip. Nothing else touches the mix: no compression, no gain riding (single-pass loudnorm rides the gain
through the piece, which is why v1.0 of Godbout undershot). The encoded MP3 is measured and the gain corrected, up to
three passes, so the file itself meets the target.

    python mastering.py IN.wav OUT.mp3 --lufs -16 [--tp -1.5] [--bitrate 160k]
"""
import argparse
import json
import re
import subprocess  # noqa: S404  ffmpeg with fixed argument lists, no shell

import numpy as np
import soundfile as sf

OVERSAMPLE = 4
MP3_MARGIN_DB = 0.5  # the limiter sits this far under the ceiling, for the encoder's overshoot


def measure(path):
    """Integrated loudness (LUFS), true peak (dBTP) and loudness range (LU) by ffmpeg's EBU R128 analysis."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "loudnorm=print_format=json",  # noqa: S603,S607
                        "-f", "null", "-"], capture_output=True, text=True, check=True)
    j = json.loads(re.findall(r"\{[^{}]*\}", r.stderr)[-1])
    return dict(lufs=float(j["input_i"]), tp=float(j["input_tp"]), lra=float(j["input_lra"]))


def limit_stats(wav, gain_db, ceiling_db, block_s=0.01):
    """How hard the limiter works, from sample peaks: the deepest cut (dB) and the share of 10 ms blocks it touches.
    True peaks run higher than sample peaks between samples, so the cut on the 4x signal can be a little deeper."""
    x, sr = sf.read(str(wav), dtype="float32")
    a = np.abs(x).max(axis=1) if x.ndim > 1 else np.abs(x)
    blk = int(sr * block_s)
    pk = a[:len(a) // blk * blk].reshape(-1, blk).max(axis=1) * 10 ** (gain_db / 20)
    over = 20 * np.log10(np.maximum(pk, 1e-9)) - ceiling_db
    return dict(max_cut_db=round(float(max(over.max(), 0.0)), 1), blocks_cut_pct=round(float((over > 0).mean() * 100), 2),
                blocks_cut_3db_pct=round(float((over > 3).mean() * 100), 3))


def _encode(wav, mp3, gain_db, ceiling_db, sr, bitrate):
    lim = 10 ** (ceiling_db / 20)
    af = (f"volume={gain_db:.3f}dB,aresample={sr * OVERSAMPLE},"
          f"alimiter=limit={lim:.5f}:attack=1:release=60:level=false,aresample={sr}")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(wav), "-af", af, "-ar", str(sr),  # noqa: S603,S607
                    "-b:a", bitrate, str(mp3)], check=True)


def master_mp3(wav, mp3, lufs, tp=-1.5, bitrate="160k", sr=44100):
    """Encode wav to mp3 at `lufs` integrated loudness, true peak at or under `tp`. Returns a report dict."""
    src = measure(wav)
    ceiling = tp - MP3_MARGIN_DB
    gain = lufs - src["lufs"]
    for i in range(3):
        _encode(wav, mp3, gain, ceiling, sr, bitrate)
        out = measure(mp3)
        if (abs(out["lufs"] - lufs) <= 0.2 and out["tp"] <= tp) or i == 2:
            break   # after the third pass the report describes the file as encoded, not a fourth pass never made
        gain += lufs - out["lufs"]
        if out["tp"] > tp:
            ceiling -= out["tp"] - tp + 0.1
    return dict(source=src, gain_db=round(gain, 2), limiter=limit_stats(wav, gain, ceiling), result=out,
                target=dict(lufs=lufs, tp=tp))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("wav")
    ap.add_argument("mp3")
    ap.add_argument("--lufs", type=float, required=True)
    ap.add_argument("--tp", type=float, default=-1.5)
    ap.add_argument("--bitrate", default="160k")
    a = ap.parse_args()
    print(json.dumps(master_mp3(a.wav, a.mp3, a.lufs, a.tp, a.bitrate)))
