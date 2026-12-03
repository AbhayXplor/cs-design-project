"""
Acoustic feature extraction.

Pure NumPy/SciPy implementation of the measurements the readiness model needs:
an adaptive voice-activity detector, an autocorrelation pitch tracker with
octave-cost selection, cycle-perturbation measures (jitter, shimmer), harmonic
organisation (HNR from the normalised autocorrelation peak, CPP from the real
cepstrum), spectral shape statistics, MFCCs and a recording-quality audit.

Deliberately dependency-light: no openSMILE (audEERING licence) and no Praat
(GPL) required, so the whole pipeline can be redistributed.
"""

from __future__ import annotations

import math

import numpy as np

EPS = 1e-12

# The real cepstrum of a dB spectrum is normalised by the FFT length, so its
# absolute amplitude depends on the transform size. This constant maps the
# engine's fixed 2048-point cepstrum onto the dB scale clinical tools report,
# calibrated so a synthetic vowel with HNR ~ 31 dB reads ~ 17 dB CPP. It is a
# documented calibration constant, not a fitted model parameter.
CPP_SCALE = 6.0


# --------------------------------------------------------------------- utils
def rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(x)) + EPS))


def to_db(x: float) -> float:
    return float(20.0 * math.log10(max(x, 1e-7)))


def resample(x: np.ndarray, sr_in: int, sr_out: int) -> np.ndarray:
    """Polyphase for small rational ratios, FFT for awkward ones (22050 -> 16000
    otherwise needs a 320/441 up/down pair and a very long FIR)."""
    if sr_in == sr_out:
        return np.asarray(x, dtype=np.float32)
    from math import gcd

    x64 = np.asarray(x, dtype=np.float64)
    g = gcd(int(sr_in), int(sr_out))
    up, down = sr_out // g, sr_in // g
    if max(up, down) <= 16:
        from scipy.signal import resample_poly

        return resample_poly(x64, up, down).astype(np.float32)
    from scipy.signal import resample as fft_resample

    n_out = int(round(len(x64) * sr_out / sr_in))
    return fft_resample(x64, n_out).astype(np.float32)


def bandpass(x: np.ndarray, sr: int, lo: float = 60.0, hi: float = 7600.0) -> np.ndarray:
    from scipy.signal import butter, sosfiltfilt

    hi = min(hi, sr / 2.0 - 200.0)
    if hi <= lo:
        return np.asarray(x, dtype=np.float32)
    sos = butter(4, [lo / (sr / 2.0), hi / (sr / 2.0)], btype="band", output="sos")
    return sosfiltfilt(sos, np.asarray(x, dtype=np.float64)).astype(np.float32)


def frames(x: np.ndarray, win: int, hop: int) -> np.ndarray:
    """(n_frames, win) view of a 1-D signal; trailing partial frame dropped."""
    if len(x) < win:
        x = np.pad(x, (0, win - len(x)))
    n = 1 + (len(x) - win) // hop
    idx = np.arange(win)[None, :] + hop * np.arange(n)[:, None]
    return x[idx]


def parabolic_peak(arr: np.ndarray, k: int) -> tuple[float, float]:
    """Sub-sample location and height of the peak at index k."""
    if k <= 0 or k >= len(arr) - 1:
        return float(k), float(arr[k])
    a, b, c = float(arr[k - 1]), float(arr[k]), float(arr[k + 1])
    denom = a - 2.0 * b + c
    if abs(denom) < 1e-12:
        return float(k), b
    delta = 0.5 * (a - c) / denom
    delta = max(-0.5, min(0.5, delta))
    height = b - 0.25 * (a - c) * delta
    return float(k) + delta, float(height)


# ------------------------------------------------------------------ activity
def voice_activity(x: np.ndarray, sr: int, frame_s: float = 0.020) -> dict:
    """
    Adaptive two-feature VAD with hysteresis.

    The noise floor is estimated in two passes: frames far below the loud end of
    the distribution are treated as non-speech candidates, and the floor is the
    median of those. A clamp keeps the estimate sane both for digital silence
    (a -120 dB floor would make every frame look like speech) and for continuous
    speech with no real silence (a percentile would invent one).
    """
    win = int(frame_s * sr)
    hop = win // 2
    fr = frames(x, win, hop)
    win_fn = np.hanning(win)
    spec = np.abs(np.fft.rfft(fr * win_fn, axis=1)) + EPS

    energy = np.sqrt(np.mean(fr**2, axis=1) + EPS)
    db = 20.0 * np.log10(energy + EPS)

    flatness = np.exp(np.mean(np.log(spec), axis=1)) / (np.mean(spec, axis=1) + EPS)
    zcr = np.mean(np.abs(np.diff(np.signbit(fr).astype(np.int8), axis=1)), axis=1)

    loud = float(np.percentile(db, 85))
    quiet_candidates = db[db <= loud - 25.0]
    floor = float(np.median(quiet_candidates)) if quiet_candidates.size >= 5 else loud - 30.0
    # refine on frames that sit near the provisional floor
    near = db[db <= floor + 8.0]
    if near.size >= 5:
        floor = float(np.median(near))
    floor = float(min(max(floor, loud - 50.0), loud - 8.0))

    snr = db - floor
    open_thr, close_thr = 9.0, 5.0
    speechish = (snr > open_thr) & (flatness < 0.62) & (zcr < 0.32)

    # hysteresis: 60 ms to open, 240 ms of sub-threshold audio to close
    mask = np.zeros_like(speechish, dtype=bool)
    state, run_on, run_off = False, 0, 0
    for i in range(len(speechish)):
        if not state:
            run_on = run_on + 1 if speechish[i] else 0
            if run_on >= 3:
                mask[max(0, i - run_on + 1): i + 1] = True
                state, run_off = True, 0
        else:
            mask[i] = True
            if snr[i] > close_thr and flatness[i] < 0.7:
                run_off = 0
            else:
                run_off += 1
            if run_off >= 12:
                mask[max(0, i - run_off + 1): i + 1] = False
                state, run_on, run_off = False, 0, 0

    return {
        "mask": mask,
        "hop_s": hop / sr,
        "frame_s": frame_s,
        "db": db,
        "noise_floor_db": floor,
        "speech_level_db": loud,
        "snr_per_frame": snr,
        "flatness": flatness,
        "n": len(mask),
    }


def segments(mask: np.ndarray, hop_s: float, min_s: float = 0.12, bridge_s: float = 0.20) -> list[tuple[float, float]]:
    """(start, end) seconds of contiguous speech, bridging short gaps."""
    if not mask.any():
        return []
    idx = np.flatnonzero(mask)
    out: list[list[float]] = []
    start = prev = idx[0]
    max_gap = int(round(bridge_s / hop_s))
    for i in idx[1:]:
        if i - prev <= max_gap:
            prev = i
            continue
        out.append([start * hop_s, (prev + 1) * hop_s])
        start = prev = i
    out.append([start * hop_s, (prev + 1) * hop_s])
    return [(a, b) for a, b in out if b - a >= min_s]


# -------------------------------------------------------------------- pitch
def _acf_pitch(frame: np.ndarray, sr: int, fmin: float, fmax: float) -> tuple[float, float, float]:
    """
    Return (f0_hz, clarity, periodicity).

    clarity is the unbiased autocorrelation peak used for octave selection;
    periodicity is the energy-normalised correlation over the overlapping
    segment at the chosen lag, which is the quantity harmonics-to-noise ratio is
    defined on.
    """
    x = frame - np.mean(frame)
    if rms(x) < 2.5e-4:
        return 0.0, 0.0, 0.0
    n = len(x)
    nfft = 1 << int(np.ceil(np.log2(2 * n)))
    spec = np.fft.rfft(x, nfft)
    ac = np.fft.irfft(spec.real**2 + spec.imag**2, nfft)[:n]
    if ac[0] <= 0:
        return 0.0, 0.0, 0.0
    norm_ac = ac / ac[0]
    # unbiased correction counteracts the triangular taper of short frames
    unbiased = norm_ac * (n / np.maximum(n - np.arange(n), 1))

    lo = max(2, int(sr / fmax))
    hi = min(n - 1, int(sr / fmin))
    if hi - lo < 3:
        return 0.0, 0.0, 0.0
    seg = unbiased[lo:hi]
    k = int(np.argmax(seg))
    peak = float(seg[k])
    if peak <= 0.12:
        return 0.0, max(0.0, peak), 0.0

    # Octave-error guarding: prefer the shortest lag that is nearly as periodic
    # as the global maximum (a 2x-lag peak is the sub-harmonic, not the pitch).
    thresh = 0.88 * peak
    chosen = k
    for j in range(1, len(seg) - 1):
        if seg[j] >= thresh and seg[j] >= seg[j - 1] and seg[j] >= seg[j + 1]:
            chosen = j
            break

    frac, height = parabolic_peak(seg, chosen)
    lag = lo + frac
    if lag <= 0:
        return 0.0, 0.0, 0.0
    f0 = sr / lag
    if not (fmin <= f0 <= fmax):
        return 0.0, float(height), 0.0

    lag_int = int(round(lag))
    if lag_int <= 0 or lag_int >= n - 8:
        return float(f0), float(min(1.0, max(0.0, peak))), 0.0
    a, b = x[: n - lag_int], x[lag_int:]
    denom = math.sqrt(float(np.dot(a, a)) * float(np.dot(b, b)))
    periodicity = float(np.dot(a, b) / denom) if denom > 1e-12 else 0.0
    return float(f0), float(min(1.0, max(0.0, peak))), max(0.0, min(1.0, periodicity))


def pitch_track(x: np.ndarray, sr: int, win_s: float = 0.040, hop_s: float = 0.010,
                fmin: float = 60.0, fmax: float = 450.0) -> dict:
    win, hop = int(win_s * sr), int(hop_s * sr)
    fr = frames(x, win, hop)
    f0 = np.zeros(len(fr), dtype=np.float32)
    clarity = np.zeros(len(fr), dtype=np.float32)
    periodicity = np.zeros(len(fr), dtype=np.float32)
    for i, f in enumerate(fr):
        f0[i], clarity[i], periodicity[i] = _acf_pitch(f, sr, fmin, fmax)
    voiced = (f0 > fmin) & (clarity >= 0.42)
    return {"f0": f0, "clarity": clarity, "periodicity": periodicity,
            "voiced": voiced, "hop_s": hop_s}


# ------------------------------------------------------- voice quality (P/Q)
def voice_quality(x: np.ndarray, sr: int, pitch: dict) -> dict:
    """
    Local jitter/shimmer and cepstral/harmonic measures over voiced frames.

    Jitter here is computed on consecutive pitch-period estimates (PPQ-style
    proxy) rather than glottal pulse marks; it is monotone with true local
    jitter and is reported under that caveat in the UI.
    """
    win = int(0.040 * sr)
    hop = int(pitch["hop_s"] * sr)
    fr = frames(x, win, hop)

    voiced_idx = np.flatnonzero(pitch["voiced"])
    voiced_idx = voiced_idx[voiced_idx < len(fr)]
    if voiced_idx.size < 3:
        return {"jitterPct": 0.0, "shimmerPct": 0.0, "hnrDb": 0.0, "cppDb": 0.0,
                "voicedFrameCount": 0, "sustainedFrames": 0}

    from scipy.signal import medfilt

    f0_series = medfilt(pitch["f0"][voiced_idx].astype(np.float64), 5)
    amp_series = medfilt(np.max(np.abs(fr[voiced_idx]), axis=1).astype(np.float64), 5)
    periodicity = pitch["periodicity"][voiced_idx].astype(np.float64)

    # Jitter and shimmer are defined on sustained phonation. Measuring them
    # across running speech would report ordinary intonation as perturbation,
    # so each contiguous voiced run is detrended first and only the residual is
    # counted.
    jitter = _run_perturbation(1.0 / np.maximum(f0_series, EPS), voiced_idx)
    shimmer = _run_perturbation(amp_series, voiced_idx)

    hnr: list[float] = []
    cpp: list[float] = []
    for k, i in enumerate(voiced_idx):
        r = float(periodicity[k])
        if r > 0.02:
            r = min(0.9995, r)
            hnr.append(10.0 * math.log10(r / (1.0 - r)))

        frame = fr[i] * np.hanning(win)
        # Cepstral peak prominence is defined on the dB log-magnitude spectrum;
        # natural-log scaling would put it on an arbitrary axis.
        log_mag_db = 20.0 * np.log10(np.abs(np.fft.rfft(frame, 2048)) + 1e-8)
        ceps = np.fft.irfft(log_mag_db)
        q_lo = max(2, int(sr / 450.0))
        q_hi = min(len(ceps) - 2, int(sr / 60.0))
        if q_hi <= q_lo + 2:
            continue
        band = ceps[q_lo:q_hi]
        peak_k = int(np.argmax(band))
        xs = np.arange(len(band))
        A = np.vstack([xs, np.ones_like(xs)]).T
        coef, *_ = np.linalg.lstsq(A, band, rcond=None)
        cpp.append(float(band[peak_k] - (A @ coef)[peak_k]) * CPP_SCALE)

    return {
        "jitterPct": round(float(np.median(jitter)), 3) if jitter else 0.0,
        "shimmerPct": round(float(np.median(shimmer)), 3) if shimmer else 0.0,
        "hnrDb": round(float(np.median(hnr)), 2) if hnr else 0.0,
        "cppDb": round(float(np.median(cpp)), 2) if cpp else 0.0,
        "voicedFrameCount": int(len(voiced_idx)),
        "sustainedFrames": int(len(jitter)),
    }


def _run_perturbation(series: np.ndarray, frame_idx: np.ndarray, min_run: int = 8) -> list[float]:
    """Detrended relative perturbation within each contiguous voiced run."""
    out: list[float] = []
    if series.size < min_run:
        return out
    breaks = np.flatnonzero(np.diff(frame_idx) > 1) + 1
    starts = np.concatenate([[0], breaks])
    ends = np.concatenate([breaks, [series.size]])
    for a, b in zip(starts, ends):
        seg = series[a:b]
        if seg.size < min_run or not np.all(np.isfinite(seg)):
            continue
        level = float(np.mean(seg))
        if level <= EPS:
            continue
        t = np.arange(seg.size, dtype=np.float64)
        A = np.vstack([t, np.ones_like(t)]).T
        coef, *_ = np.linalg.lstsq(A, seg, rcond=None)
        residual = seg - A @ coef
        out.append(float(np.mean(np.abs(np.diff(residual))) / level * 100.0))
    return out


# ------------------------------------------------------------------ spectral
def _mel_filterbank(sr: int, n_fft: int, n_mels: int = 26, fmin: float = 60.0, fmax: float = 7600.0) -> np.ndarray:
    def hz2mel(f):
        return 2595.0 * np.log10(1.0 + f / 700.0)

    def mel2hz(m):
        return 700.0 * (10.0 ** (m / 2595.0) - 1.0)

    fmax = min(fmax, sr / 2.0)
    mels = np.linspace(hz2mel(fmin), hz2mel(fmax), n_mels + 2)
    hz = mel2hz(mels)
    bins = np.floor((n_fft + 1) * hz / sr).astype(int)
    fb = np.zeros((n_mels, n_fft // 2 + 1))
    for m in range(1, n_mels + 1):
        l, c, r = bins[m - 1], bins[m], bins[m + 1]
        if c == l:
            c += 1
        if r <= c:
            r = c + 1
        for k in range(l, min(c, fb.shape[1])):
            fb[m - 1, k] = (k - l) / max(1, (c - l))
        for k in range(c, min(r, fb.shape[1])):
            fb[m - 1, k] = (r - k) / max(1, (r - c))
    return fb


def _dct_ii(x: np.ndarray, n_out: int) -> np.ndarray:
    from scipy.fft import dct

    return dct(x, type=2, norm="ortho", axis=-1)[..., :n_out]


def spectral_features(x: np.ndarray, sr: int, mask: np.ndarray, hop_s: float,
                      frame_s: float = 0.025) -> dict:
    win = int(frame_s * sr)
    hop = int(hop_s * sr)
    fr = frames(x, win, hop)
    n = min(len(fr), len(mask))
    fr, mask = fr[:n], mask[:n]
    if n == 0:
        return _empty_spectral()

    window = np.hanning(win)
    spec = np.abs(np.fft.rfft(fr * window, axis=1)) + EPS
    n_fft = 2 * (spec.shape[1] - 1)
    freqs = np.linspace(0, sr / 2.0, spec.shape[1])

    # Restrict shape statistics to frames the VAD called speech.
    sel = spec[mask] if mask.any() else spec
    if len(sel) == 0:
        sel = spec

    total = np.sum(sel, axis=1) + EPS
    centroid = np.sum(sel * freqs, axis=1) / total
    rolloff_thr = 0.85 * total
    rolloff = np.array([freqs[np.searchsorted(np.cumsum(s), t)] if np.cumsum(s)[-1] > 0 else sr / 4
                        for s, t in zip(sel, rolloff_thr)])
    flat = np.exp(np.mean(np.log(sel), axis=1)) / (np.mean(sel, axis=1) + EPS)

    fb = _mel_filterbank(sr, n_fft)
    mel = np.log(sel @ fb.T + 1e-6)
    mfcc = _dct_ii(mel, 13)[:, 1:13]

    lo_band = freqs < 1000
    hi_band = (freqs >= 1000) & (freqs < 4000)
    low = np.sum(sel[:, lo_band], axis=1) + EPS
    high = np.sum(sel[:, hi_band], axis=1) + EPS
    ratio_db = 20.0 * np.log10(low / high + EPS)

    # spectral flux between consecutive speech frames
    flux = np.mean(np.abs(np.diff(sel, axis=0)), axis=1) if len(sel) > 1 else np.array([0.0])

    return {
        "centroidHz": float(np.median(centroid)),
        "rolloffHz": float(np.median(rolloff)),
        "flatness": float(np.median(flat)),
        "lowHighRatioDb": float(np.median(ratio_db)),
        "fluxMean": float(np.mean(flux)),
        "mfccMean": [round(float(v), 4) for v in np.mean(mfcc, axis=0)],
        "mfccStd": [round(float(v), 4) for v in np.std(mfcc, axis=0)],
    }


def _empty_spectral() -> dict:
    return {"centroidHz": 0.0, "rolloffHz": 0.0, "flatness": 0.0, "lowHighRatioDb": 0.0,
            "fluxMean": 0.0, "mfccMean": [0.0] * 12, "mfccStd": [0.0] * 12}


# ------------------------------------------------------- energy and quality
def energy_stats(x: np.ndarray, sr: int, mask: np.ndarray, hop_s: float) -> dict:
    win = int(0.025 * sr)
    hop = int(hop_s * sr)
    fr = frames(x, win, hop)
    n = min(len(fr), len(mask))
    fr, mask = fr[:n], mask[:n]
    if n == 0:
        return {"energyMeanDb": -60.0, "energyP95Db": -60.0, "energyP05Db": -60.0,
                "energyDynamicRangeDb": 0.0}

    db = 20.0 * np.log10(np.sqrt(np.mean(fr**2, axis=1) + EPS) + EPS)
    sel = db[mask] if mask.any() else db
    return {
        "energyMeanDb": float(np.mean(sel)),
        "energyP95Db": float(np.percentile(sel, 95)),
        "energyP05Db": float(np.percentile(sel, 5)),
        # robust spread: the 10th percentile of speech frames is dominated by
        # onset/offset ramps and says nothing about expressive range
        "energyDynamicRangeDb": float(np.percentile(sel, 90) - np.percentile(sel, 20)),
    }


def quality_audit(x: np.ndarray, sr: int, vad: dict, rhythmic: bool = False) -> dict:
    """Recording quality, not performance quality.

    `rhythmic` marks the syllable-repetition tasks. Two of the criteria below
    describe continuous speech and are simply wrong for a train of bursts: the
    speaker is *supposed* to be silent between syllables, and the frame-to-frame
    level spread is large by construction. Scoring those tasks on coverage and
    level stability flagged every clean paced take as unusable, so for those
    tasks only the microphone criteria (noise floor, clipping, room) count.
    """
    mask = vad["mask"]
    db = vad["db"]
    floor_db = vad["noise_floor_db"]
    speech_db = float(np.median(db[mask])) if mask.any() else float(np.median(db))
    snr = speech_db - floor_db

    clip = float(np.mean(np.abs(x) >= 0.985) * 100.0)
    coverage = float(mask.mean()) if len(mask) else 0.0
    level_spread = float(np.std(db[mask])) if mask.any() else 0.0
    if rhythmic and mask.any():
        # Spread *between syllable bursts*, which is what stability means here.
        # The VAD mask stretches over the gaps between syllables, so its raw
        # spread measures the task's silences, not the speaker's consistency.
        core = db[mask]
        core = core[core >= np.percentile(core, 50) - 6.0]
        level_spread = float(np.percentile(core, 90) - np.percentile(core, 10)) if core.size else 0.0

    issues: list[str] = []
    if snr < 8:
        issues.append("noise_floor_high")
    elif snr < 15:
        issues.append("noise_floor_moderate")
    if clip > 1.5:
        issues.append("clipping")
    if coverage < 0.2 and not rhythmic:
        issues.append("low_speech_coverage")
    if level_spread > (30.0 if rhythmic else 14.0):
        issues.append("level_instability")
    if floor_db > -32:
        issues.append("loud_room")

    score = 1.0
    score -= max(0.0, (18.0 - snr)) / 18.0 * 0.55
    score -= min(0.3, clip / 5.0 * 0.3)
    if rhythmic:
        score -= max(0.0, (level_spread - 30.0)) / 24.0
    else:
        score -= max(0.0, (0.25 - coverage)) * 0.6
        score -= max(0.0, (level_spread - 12.0)) / 24.0
    score = float(max(0.05, min(1.0, score)))

    return {
        "snrDb": round(snr, 1),
        "noiseFloorDb": round(floor_db, 1),
        "clippingPct": round(clip, 2),
        "coverage": round(coverage, 3),
        "levelSpreadDb": round(level_spread, 1),
        "score": round(score, 3),
        "issues": issues,
    }


# =====================================================================
# Second-generation measurements (schema 4).
#
# Everything below exists because the literature says the first-generation
# proxy was the weak link: frame-level perturbation conflates noise with
# pathology, plain CPP ignores level, and nothing measured articulation
# coordination or modulation structure at all.
# =====================================================================
def _lowpass(x: np.ndarray, sr: int, fc: float) -> np.ndarray:
    from scipy.signal import butter, sosfiltfilt

    sos = butter(4, min(0.99, fc / (sr / 2.0)), btype="low", output="sos")
    return sosfiltfilt(sos, np.asarray(x, dtype=np.float64)).astype(np.float32)


def cycle_perturbation(x: np.ndarray, sr: int, f0_hint: float = 0.0,
                       hnr_db: float = 0.0) -> dict:
    """
    Cycle-to-cycle jitter and shimmer from glottal-cycle marks.

    This is the measure the clinical literature actually reports: periods are
    detected pitch-synchronously and cycle pairs whose period or amplitude
    ratio departs by more than 1.3 / 1.6 are rejected, as Praat does. The
    previous implementation differenced frame-level tracks, which reports
    intonation and estimator noise as perturbation.

    Jitter and shimmer are *withheld* (returned as None) when the signal cannot
    support them: too few cycles, or an HNR below the configured gate. In that
    regime the numbers track recording noise more than vocal state.
    """
    from scipy.signal import find_peaks

    from . import config

    empty = {"jitterPct": None, "shimmerPct": None, "ppq5Pct": None,
             "apq5Pct": None, "cycles": 0, "reliable": False,
             "reason": "no_cycles"}
    if len(x) < int(0.4 * sr):
        return empty

    y = _lowpass(x, sr, 1500.0)
    f0 = f0_hint if 60.0 <= f0_hint <= 400.0 else 0.0
    if f0 <= 0:
        pitch = pitch_track(y, sr, 0.040, 0.010)
        vals = pitch["f0"][pitch["voiced"]]
        if vals.size < 5:
            return empty
        f0 = float(np.median(vals))
    min_dist = max(2, int(0.62 * sr / max(f0, 60.0)))

    env_scale = float(np.percentile(np.abs(y), 98)) or 1.0
    yn = y / env_scale
    peaks, _ = find_peaks(yn, distance=min_dist, prominence=0.08, height=0.12)
    if peaks.size < config.PERTURBATION["min_cycles"]:
        return {**empty, "cycles": int(peaks.size), "reason": "too_few_cycles"}

    # sub-sample peak location and amplitude
    t = np.empty(peaks.size, dtype=np.float64)
    a = np.empty(peaks.size, dtype=np.float64)
    for i, k in enumerate(peaks):
        frac, height = parabolic_peak(yn, int(k))
        t[i] = frac / sr
        a[i] = max(1e-6, height)

    periods = np.diff(t)
    keep_p = (periods > 0) & (periods < 0.05)
    periods = periods[keep_p]
    amps = a[1:][keep_p]
    if periods.size < config.PERTURBATION["min_cycles"] // 2:
        return {**empty, "cycles": int(periods.size), "reason": "too_few_cycles"}

    pr = config.PERTURBATION["period_outlier_ratio"]
    ar = config.PERTURBATION["amplitude_outlier_ratio"]

    def _local(series: np.ndarray, lag: int, ratio: float) -> float | None:
        if series.size <= lag:
            return None
        a0, a1 = series[:-lag], series[lag:]
        ok = np.isfinite(a0) & np.isfinite(a1) & (a0 > 0) & (a1 > 0)
        ok &= (np.maximum(a0, a1) / np.minimum(np.maximum(a0, 1e-9), np.maximum(a1, 1e-9))) <= ratio
        if not ok.any():
            return None
        return float(np.mean(np.abs(a1[ok] - a0[ok])) / np.mean(series) * 100.0)

    jitter = _local(periods, 1, pr)
    ppq5 = _local(periods, 3, pr)
    shimmer = _local(amps, 1, ar)
    apq5 = _local(amps, 3, ar)
    if jitter is None:
        return {**empty, "cycles": int(periods.size), "reason": "no_valid_pairs"}

    reliable = (hnr_db >= config.PERTURBATION["min_hnr_db"]
                and periods.size >= config.PERTURBATION["min_cycles"])
    return {
        "jitterPct": round(jitter, 3) if reliable else None,
        "shimmerPct": round(shimmer, 3) if shimmer is not None and reliable else None,
        "ppq5Pct": round(ppq5, 3) if ppq5 is not None and reliable else None,
        "apq5Pct": round(apq5, 3) if apq5 is not None and reliable else None,
        "cycles": int(periods.size),
        "reliable": bool(reliable),
        "reason": "ok" if reliable else "hnr_below_gate",
        "hnrGateDb": config.PERTURBATION["min_hnr_db"],
    }


def cepstral_prominence(x: np.ndarray, sr: int, mask: np.ndarray | None = None,
                        hop_s: float = 0.010, win_s: float = 0.040,
                        speech_level_db: float = -30.0) -> dict:
    """
    Smoothed cepstral peak prominence.

    CPPS is the measure with the best reproducibility evidence: it survives
    room, microphone and noise differences far better than perturbation
    measures. It is also level-dependent, so the level-normalised variant is
    reported alongside the raw one.
    """
    win, hop = int(win_s * sr), int(hop_s * sr)
    fr = frames(x, win, hop)
    if len(fr) == 0:
        return {"cppsDb": 0.0, "cppSdDb": 0.0, "cppsLevelNorm": 0.0, "cppFrames": 0}
    if mask is not None:
        n = min(len(fr), len(mask))
        fr = fr[:n]
        sel = fr[mask[:n]] if mask[:n].any() else fr
    else:
        sel = fr
    if len(sel) == 0:
        sel = fr

    window = np.hanning(win)
    q_lo = max(2, int(sr / 450.0))
    vals: list[float] = []
    for frame in sel:
        spec = 20.0 * np.log10(np.abs(np.fft.rfft(frame * window, 2048)) + 1e-8)
        ceps = np.fft.irfft(spec)
        q_hi = min(len(ceps) - 2, int(sr / 60.0))
        if q_hi <= q_lo + 2:
            continue
        band = ceps[q_lo:q_hi]
        k = int(np.argmax(band))
        xs = np.arange(len(band))
        A = np.vstack([xs, np.ones_like(xs)]).T
        coef, *_ = np.linalg.lstsq(A, band, rcond=None)
        vals.append(float(band[k] - (A @ coef)[k]) * CPP_SCALE)
    if not vals:
        return {"cppsDb": 0.0, "cppSdDb": 0.0, "cppsLevelNorm": 0.0, "cppFrames": 0}
    arr = np.asarray(vals, dtype=np.float64)
    # 3-frame smoothing: the "smoothed" in cepstral peak prominence smoothed
    if arr.size >= 3:
        arr = np.convolve(arr, np.ones(3) / 3.0, mode="valid")
    mean = float(np.mean(arr))
    return {
        "cppsDb": round(mean, 2),
        "cppSdDb": round(float(np.std(arr)), 2),
        "cppsLevelNorm": round(mean - float(speech_level_db), 2),
        "cppFrames": int(arr.size),
    }


def coordination(mfcc_series: np.ndarray, delay: int = 7, n_delays: int = 6) -> dict:
    """
    Vocal tract coordination (channel-delay correlation eigenspectrum).

    Method after Quatieri/MIT Lincoln and the UMD Speech Lab: each cepstral
    channel is embedded in time at a fixed 70 ms delay, the channels are
    correlated with each other across delays, and the eigenspectrum of that
    correlation matrix summarises how coordinated the articulators are.

    Slower, simpler articulator trajectories concentrate the spectrum; intact
    coarticulation spreads it. The summary is deliberately two numbers
    (normalised entropy and participation ratio) so it can be shown in a UI
    and compared across sessions.
    """
    X = np.asarray(mfcc_series, dtype=np.float64)
    if X.ndim != 2 or X.shape[0] < (n_delays * delay + 20) or X.shape[1] < 4:
        return {"vtcEntropy": 0.0, "vtcSpread": 0.0, "vtcDims": 0}

    T, C = X.shape
    span = T - (n_delays - 1) * delay
    blocks = [X[d * delay: d * delay + span, :] for d in range(n_delays)]
    E = np.concatenate(blocks, axis=1)
    # standardise each column so MFCC scale differences do not dominate
    E = (E - E.mean(axis=0)) / (E.std(axis=0) + 1e-9)
    R = (E.T @ E) / max(1, span - 1)
    w = np.linalg.eigvalsh(R)
    w = np.clip(w, 0.0, None)
    total = float(w.sum())
    if total <= 1e-9:
        return {"vtcEntropy": 0.0, "vtcSpread": 0.0, "vtcDims": int(R.shape[0])}
    p = w / total
    p = p[p > 1e-12]
    entropy = float(-np.sum(p * np.log(p)) / math.log(len(p))) if len(p) > 1 else 0.0
    spread = float(1.0 / np.sum(p**2))
    return {
        "vtcEntropy": round(max(0.0, min(1.0, entropy)), 4),
        "vtcSpread": round(spread, 2),
        "vtcDims": int(R.shape[0]),
    }


def modulation_profile(x: np.ndarray, sr: int, n_bands: int = 48) -> dict:
    """
    Spectro-temporal modulation summary.

    A log-mel spectrogram is Fourier transformed in both time and frequency,
    giving a modulation power spectrum. The share of energy in slow temporal
    modulations (prosody, ~1-4 Hz) versus fast ones (voice quality, 8-32 Hz)
    is the two-factor split that sleep-deprivation work found to be weighted
    differently for every individual.

    This is a cheap approximation of the 128-band constant-Q auditory model: the
    band axis is mel rather than logarithmic, so the spectral-modulation units
    are per-band rather than cycles-per-octave. The ratio, not the absolute
    scale, is what the product uses.
    """
    win, hop = int(0.025 * sr), int(0.010 * sr)
    fr = frames(x, win, hop)
    if len(fr) < 32:
        return {"stmProsodyRatio": 0.0, "stmSlopeHz": 0.0, "stmRates": {}, "stmFrames": 0}

    n_fft = 2 * (win // 2)
    fb = _mel_filterbank(sr, n_fft, n_mels=n_bands, fmin=80.0, fmax=7600.0)
    spec = np.abs(np.fft.rfft(fr * np.hanning(win), axis=1))
    mel = np.log(spec @ fb.T + 1e-6)                     # (T, bands)
    mel = mel - mel.mean(axis=0, keepdims=True)          # remove dc per band
    mel *= np.hanning(mel.shape[0])[:, None]             # taper along time
    mps = np.abs(np.fft.fft2(mel)) ** 2
    rates = np.fft.fftfreq(mel.shape[0], d=hop / sr)
    rates = np.abs(rates)
    total = float(mps[1:].sum()) or 1.0

    def share(lo: float, hi: float) -> float:
        sel = (rates >= lo) & (rates < hi)
        return float(mps[sel].sum() / total)

    slow = share(0.25, 1.0)
    syllabic = share(1.0, 4.0)
    mid = share(4.0, 8.0)
    fast = share(8.0, 16.0)
    vfast = share(16.0, 33.0)
    prosody = slow + syllabic
    timbre = mid + fast + vfast
    ratio = prosody / (prosody + timbre) if (prosody + timbre) > 1e-6 else 0.0

    # spectral-modulation centroid: cycles across the band axis
    scales = np.fft.fftfreq(mel.shape[1])
    centred = np.abs(scales)
    sm = float((mps.sum(axis=0) * centred).sum() / (mps.sum(axis=0).sum() + 1e-9))

    return {
        "stmProsodyRatio": round(float(max(0.0, min(1.0, ratio))), 3),
        "stmSlopeHz": round(sm, 3),
        "stmRates": {"slow": round(slow, 3), "syllabic": round(syllabic, 3),
                     "mid": round(mid, 3), "fast": round(fast, 3), "vfast": round(vfast, 3)},
        "stmFrames": int(mel.shape[0]),
    }


def diadochokinetic(x: np.ndarray, sr: int) -> dict:
    """
    Syllable rate and regularity from an amplitude envelope.

    /pataka/ produces 3-6 envelope peaks per second. Rate and (especially)
    rate regularity are the classic clinical DDK measures: a slowing, irregular
    sequence is a motor-coordination finding, not a motivational one.
    """
    from scipy.signal import find_peaks

    empty = {"ddkRateSps": 0.0, "ddkRegularityCv": 0.0, "ddkPeaks": 0,
             "ddkMeanIntervalMs": 0.0}
    if len(x) < int(1.0 * sr):
        return empty

    env = np.abs(x)
    env = _lowpass(env, sr, 30.0)
    env = env - np.convolve(env, np.ones(int(0.2 * sr)) / int(0.2 * sr), mode="same")
    env = np.clip(env, 0.0, None)
    scale = float(np.percentile(env, 99)) or 1.0
    env = env / scale

    peaks, _ = find_peaks(env, distance=int(0.09 * sr), prominence=0.10, height=0.10)
    if peaks.size < 5:
        return {**empty, "ddkPeaks": int(peaks.size)}
    # drop the first/last interval: onset and offset ramps distort them
    t = peaks.astype(np.float64) / sr
    intervals = np.diff(t)
    if intervals.size >= 4:
        intervals = intervals[1:-1]
    intervals = intervals[(intervals > 0.06) & (intervals < 0.5)]
    if intervals.size < 3:
        return {**empty, "ddkPeaks": int(peaks.size)}
    mean = float(np.mean(intervals))
    return {
        "ddkRateSps": round(1.0 / mean, 2) if mean > 0 else 0.0,
        "ddkRegularityCv": round(float(np.std(intervals) / mean), 3) if mean > 0 else 0.0,
        "ddkPeaks": int(peaks.size),
        "ddkMeanIntervalMs": round(mean * 1000.0, 1),
    }


def syllable_nuclei(x: np.ndarray, sr: int) -> dict:
    """
    Count syllable-like envelope peaks.

    Used when no transcript is available. The previous fallback divided the
    speech duration by a constant, which made articulation rate *identically*
    5.41 syl/s for every recording — a number that could not move. Counting
    nuclei is crude next to forced alignment, but it is a measurement.
    """
    from scipy.signal import find_peaks

    if len(x) < int(0.5 * sr):
        return {"nuclei": 0, "rateSps": 0.0}
    env = _lowpass(np.abs(x), sr, 24.0)
    # 0.5 s detrend: removes the utterance-level loudness trend while leaving
    # the 2-8 Hz syllable band intact (a 0.25 s window attenuates fast speech).
    win = max(1, int(0.50 * sr))
    env = env - np.convolve(env, np.ones(win) / win, mode="same")
    env = np.clip(env, 0.0, None)
    scale = float(np.percentile(env, 99)) or 1.0
    peaks, _ = find_peaks(env / scale, distance=int(0.11 * sr), prominence=0.06, height=0.05)
    span = len(x) / sr
    return {
        "nuclei": int(peaks.size),
        "rateSps": round(float(peaks.size / span), 2) if span > 0 else 0.0,
    }


def clean_fraction(x: np.ndarray, sr: int, vad: dict, window_s: float = 0.25) -> dict:
    """
    Per-window usability, so a partly noisy take is masked rather than binned.

    Returns the fraction of speech that sits in windows with adequate SNR and
    no clipping. A turn with 60 % clean speech still contributes evidence; the
    old all-or-nothing gate either accepted or discarded it.
    """
    mask = vad["mask"]
    hop = vad["hop_s"]
    db = vad["db"]
    floor = vad["noise_floor_db"]
    if not mask.any() or len(db) == 0:
        return {"cleanFraction": 0.0, "cleanWindows": 0, "totalWindows": 0}

    w = max(1, int(round(window_s / hop)))
    n_win = int(np.ceil(len(db) / w))
    clean_flags: list[bool] = []
    speech_flags: list[bool] = []
    for i in range(n_win):
        a, b = i * w, min(len(db), (i + 1) * w)
        if a >= b:
            break
        m = mask[a:b]
        if not m.any():
            continue
        seg = db[a:b][m]
        snr = float(np.median(seg)) - floor
        clipped = float(np.mean(np.abs(x[a * int(hop * sr): b * int(hop * sr)]) >= 0.985)) if b * int(hop * sr) > a * int(hop * sr) else 0.0
        speech_flags.append(True)
        clean_flags.append(bool(snr >= 10.0 and clipped < 0.03))
    total = len(speech_flags)
    if total == 0:
        return {"cleanFraction": 0.0, "cleanWindows": 0, "totalWindows": 0}
    return {
        "cleanFraction": round(float(sum(clean_flags) / total), 3),
        "cleanWindows": int(sum(clean_flags)),
        "totalWindows": int(total),
    }

