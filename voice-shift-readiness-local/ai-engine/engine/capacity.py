"""
Vocal capacity under demand: rate tolerance, fatigability, timing decomposition.

What this module measures, and what it deliberately does not
------------------------------------------------------------
The check-in asks the driver to repeat a syllable sequence at four increasing
metronome rates, then as fast as possible, then to keep the same pace without
the metronome. That yields three different quantities:

1. **Rate tolerance** (`r*`) -- the demand level at which the driver stops
   keeping up. Estimated by logistic regression over the ladder steps, i.e. the
   50 % point of a tolerance curve. It is a *behavioural* threshold, NOT a
   critical power: critical power is a metabolic asymptote with a different
   physiology and a different protocol (Vanhatalo et al. 2007 needs >=150 s of
   all-out work to plateau). Calling this "critical" anything would be wrong.
2. **Reserve ratio** -- all-out peak rate divided by the tolerated ladder rate.
   Both terms are measured directly, so no hyperbolic model is fitted and no
   finite-work parameter (W') is claimed. W' is unreliable even in cycling
   (CV 13-14 %), and it is unidentifiable from 9-second steps.
3. **Clock/motor decomposition** -- Wing & Kristofferson (1973) splits
   inter-response-interval variance into central timing noise and motor
   execution noise. This is applied ONLY to the unpaced continuation phase,
   because phase correction to a metronome contaminates the lag-1 covariance
   (Torre & Delignieres 2009). Applying it to paced data is the fastest way to
   produce a confidently wrong number.

Reliability status: maximum repetition rate has the best evidence base of any
brief speech-motor measure (automated vs manual r = .98; 3-day retest r = .95 in
healthy speakers, Wav2DDK 2023). Asynchrony SD and the Wing-Kristofferson
components have NO published speech reliability study - the tapping literature
reports ICC > .75 but that is a different effector. Everything derived from
them is therefore reported with an explicit `evidence` tag and never used to
gate the readiness score.

Every threshold below is a *task definition* chosen so the task is scoreable,
not a validated clinical cut-off. They live in config.CAPACITY and are visible
in the report.
"""

from __future__ import annotations

import math
from typing import Iterable

import numpy as np

from . import config


# --------------------------------------------------------------------- onsets
def _envelope_band(x: np.ndarray, sr: int) -> np.ndarray:
    """Low-pass the signal used for onset envelopes (butter, zero phase)."""
    try:
        from scipy.signal import butter, sosfiltfilt

        sos = butter(4, 1000.0, btype="lowpass", fs=sr, output="sos")
        return sosfiltfilt(sos, x)
    except Exception:  # noqa: BLE001 - scipy is optional at runtime
        return x


def onset_times(x: np.ndarray, sr: int, min_gap_s: float | None = None,
                band_limit: bool = True) -> dict:
    """
    Detect syllable bursts in a repeated-syllable recording.

    /pataka/ is a sequence of stop bursts, so the useful event is a sharp rise
    in short-term energy rather than a pitch period. We smooth the envelope,
    take its positive derivative, and accept peaks that clear both an absolute
    rise and a noise-floor margin, with a refractory gap that makes it
    impossible to count one burst twice.

    Returns onset times in seconds relative to the start of `x`.
    """
    cfg = config.CAPACITY
    min_gap = float(min_gap_s if min_gap_s is not None else cfg["onset_min_gap_s"])

    x = np.asarray(x, dtype=np.float64).reshape(-1)
    if x.size < sr // 10:
        return {"onsets": np.zeros(0), "envelopeDb": np.zeros(0), "hop": 0.005}

    # The metronome leaves through the speakers and comes back through the
    # microphone. A click lands exactly on the beat, so counting it as a syllable
    # would score perfect synchrony for a driver who said nothing - the worst
    # possible bias for the measure that exists to detect falling behind.
    # Rather than trying to recognise the beep (a real syllable can sit on top of
    # it), the envelope is band-limited below the click: the beep is placed at
    # config.CAPACITY["click_hz"], well above this cut, so bleed is attenuated
    # before it can produce a rise.
    #
    # Only tasks that actually have a metronome pay this price. At the fastest
    # all-out rates the high-frequency burst is what separates one syllable from
    # the next, so the unpaced tasks are analysed at full bandwidth.
    if band_limit:
        x = _envelope_band(x, sr)

    hop = int(0.005 * sr)
    win = int(0.010 * sr)
    if x.size < win:
        return {"onsets": np.zeros(0), "envelopeDb": np.zeros(0), "hop": hop / sr}

    n = 1 + (x.size - win) // hop
    idx = np.arange(win)[None, :] + hop * np.arange(n)[:, None]
    frames = x[idx]
    rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)
    env_db = 20.0 * np.log10(rms + 1e-9)

    # 3-frame (15 ms) centred smoothing keeps single-sample clicks out of it.
    kernel = np.ones(3) / 3.0
    smooth = np.convolve(env_db, kernel, mode="same")
    rise = np.diff(smooth, prepend=smooth[0])

    floor = float(np.percentile(smooth, 20))
    peak = float(np.percentile(smooth, 99))
    refractory = max(1, int(min_gap / (hop / sr)))

    def detect(rise_db: float, gate_db: float) -> list[float]:
        found: list[float] = []
        last = -refractory
        for i in range(1, len(rise) - 1):
            if i - last < refractory:
                continue
            if rise[i] < rise_db or smooth[i] < gate_db:
                continue
            if rise[i] < rise[i - 1] or rise[i] < rise[i + 1]:
                continue
            found.append(i * hop / sr)
            last = i
        return found

    onsets = detect(cfg["onset_rise_db"],
                    max(floor + cfg["onset_floor_margin_db"], floor + 0.35 * (peak - floor)))
    mode = "strict"

    # At five syllables a second and above, the dip between syllables is shallow:
    # the previous syllable has not decayed before the next burst starts. The
    # strict 6 dB rise then misses most of a perfectly regular train. A second
    # pass with a lower rise but the same refractory gap and noise-floor margin
    # recovers those runs without inventing bursts in silence.
    if len(onsets) < 6 and x.size / sr >= 1.0:
        relaxed = detect(2.5, max(floor + 3.0, floor + 0.22 * (peak - floor)))
        if len(relaxed) > len(onsets):
            onsets = relaxed
            mode = "relaxed"

    return {"onsets": np.asarray(onsets, dtype=np.float64),
            "envelopeDb": smooth, "hop": hop / sr, "floorDb": floor, "mode": mode}


def _interval_stats(onsets: np.ndarray) -> dict:
    if len(onsets) < 3:
        return {"n": int(len(onsets)), "intervals": np.zeros(0), "meanS": None,
                "sdMs": None, "cv": None, "rate": None}
    iv = np.diff(onsets)
    iv = iv[(iv > 0.04) & (iv < 1.2)]
    if iv.size < 2:
        return {"n": int(len(onsets)), "intervals": iv, "meanS": None,
                "sdMs": None, "cv": None, "rate": None}
    return {
        "n": int(len(onsets)),
        "intervals": iv,
        "meanS": float(np.mean(iv)),
        "sdMs": float(np.std(iv, ddof=1) * 1000.0),
        "cv": float(np.std(iv, ddof=1) / max(1e-9, np.mean(iv))),
        "rate": float(1.0 / max(1e-9, np.mean(iv))),
    }


# ------------------------------------------------------------------- metronome
def clicks_from_spec(spec: dict | None) -> np.ndarray:
    """Expand {firstSec, intervalSec, count} into absolute click times."""
    if not spec:
        return np.zeros(0)
    try:
        first = float(spec.get("firstSec"))
        interval = float(spec.get("intervalSec"))
        count = int(spec.get("count") or 0)
    except (TypeError, ValueError):
        return np.zeros(0)
    if interval <= 0 or count <= 0:
        return np.zeros(0)
    return first + interval * np.arange(count, dtype=np.float64)


def synchrony(onsets: np.ndarray, clicks: np.ndarray) -> dict:
    """
    Match detected syllables to the beat they were meant to land on.

    Asynchrony is signed (positive = late). Mean asynchrony carries a constant
    offset from audio-output latency and cannot be interpreted in absolute
    terms without a loopback calibration; the SD and the drift do not, which is
    why the tolerance decision uses those.
    """
    if len(onsets) < 3 or len(clicks) < 2:
        return {"matched": 0, "meanAsynchronyMs": None, "sdAsynchronyMs": None,
                "driftMsPerS": None, "lateFraction": None, "coverage": 0.0}

    interval = float(np.median(np.diff(clicks))) if len(clicks) > 1 else 0.0
    if interval <= 0:
        return {"matched": 0, "meanAsynchronyMs": None, "sdAsynchronyMs": None,
                "driftMsPerS": None, "lateFraction": None, "coverage": 0.0}

    # Sequential matching, not nearest-click matching. A driver who falls a full
    # beat behind must read as "late by a beat", not as "early for the next
    # beat" - nearest-click assignment aliases exactly the failure the ladder is
    # trying to find. Each onset is therefore assigned to the next beat in order,
    # and beats with no syllable are counted as dropped.
    k = int(np.clip(round((float(onsets[0]) - float(clicks[0])) / interval), 0, len(clicks) - 1))
    asynch: list[float] = []
    times: list[float] = []
    dropped = 0
    for t in onsets[1:]:
        k += 1
        if k >= len(clicks):
            dropped += len(clicks) - k
            break
        d = float(t - clicks[k])
        while d > 0.55 * interval and k + 1 < len(clicks):
            k += 1
            dropped += 1
            d = float(t - clicks[k])
        asynch.append(d)
        times.append(float(t))

    used = len(asynch)
    vals = np.asarray(asynch, dtype=np.float64)
    if vals.size < 3:
        return {"matched": int(vals.size), "meanAsynchronyMs": None, "sdAsynchronyMs": None,
                "driftMsPerS": None, "lateFraction": None, "dropped": int(dropped),
                "coverage": float(used / max(1, len(clicks)))}

    used_t = np.asarray(times, dtype=np.float64)
    drift = 0.0
    if used_t.size >= 4:
        A = np.vstack([used_t, np.ones_like(used_t)]).T
        coef, *_ = np.linalg.lstsq(A, vals, rcond=None)
        drift = float(coef[0] * 1000.0)  # ms per second

    return {
        "matched": int(vals.size),
        "meanAsynchronyMs": round(float(np.mean(vals)) * 1000.0, 1),
        "sdAsynchronyMs": round(float(np.std(vals, ddof=1)) * 1000.0, 1),
        "driftMsPerS": round(drift, 1),
        "lateFraction": round(float(np.mean(vals > 0)), 3),
        "dropped": int(dropped),
        "coverage": round(float(used / max(1, len(clicks))), 3),
    }


# -------------------------------------------------------------------- tolerance
def _logit(p: float) -> float:
    p = min(1.0 - 1e-6, max(1e-6, p))
    return math.log(p / (1.0 - p))


def tolerance(steps: list[dict], cfg: dict | None = None) -> dict:
    """
    Logistic tolerance curve over the demand ladder.

    steps: [{rate, success(bool), keptUpFraction}]. With four steps the slope is
    barely identified, so the fit is ridge-stabilised and the interval is
    reported honestly; when the design matrix cannot support a slope (all
    successes or all failures) we fall back to a censored breakpoint and say so.
    """
    cfg = cfg or config.CAPACITY
    rows = [s for s in steps if isinstance(s.get("rate"), (int, float))]
    if len(rows) < 2:
        return {"status": "unavailable", "rStar": None, "ci": None, "method": "none",
                "censored": None, "note": "The ladder needs at least two completed steps."}

    rates = np.asarray([float(s["rate"]) for s in rows], dtype=np.float64)
    y = np.asarray([1.0 if s.get("success") else 0.0 for s in rows], dtype=np.float64)
    centre = float(np.mean(rates))
    X = np.vstack([np.ones_like(rates), rates - centre]).T

    n_success = int(y.sum())
    if n_success == 0 or n_success == len(y):
        # No transition observed: the threshold lies outside the tested range.
        censored = "high" if n_success == len(y) else "low"
        edge = float(np.max(rates)) if censored == "high" else float(np.min(rates))
        half = 0.5 * float(np.median(np.diff(np.sort(rates)))) if len(rates) > 1 else 0.4
        r_star = edge + half if censored == "high" else max(0.5, edge - half)
        return {
            "status": "censored", "rStar": round(r_star, 2),
            "ci": [round(max(0.5, r_star - 2 * half), 2), round(r_star + 2 * half, 2)],
            "method": "censored breakpoint", "censored": censored,
            "note": ("Every step was held, so the threshold is above the ladder and is reported "
                     "as a lower bound." if censored == "high" else
                     "No step was held, so the threshold is below the ladder and is reported "
                     "as an upper bound."),
        }

    # Ridge-stabilised logistic fit (Newton steps on a 2-parameter model).
    beta = np.array([_logit(float(np.mean(y))), 0.0], dtype=np.float64)
    ridge = np.diag([1e-3, float(cfg["tolerance_ridge"])])
    for _ in range(40):
        eta = X @ beta
        p = 1.0 / (1.0 + np.exp(-eta))
        W = np.clip(p * (1.0 - p), 1e-6, None)
        grad = X.T @ (y - p) - ridge @ beta
        H = (X.T * W) @ X + ridge
        try:
            step = np.linalg.solve(H, grad)
        except np.linalg.LinAlgError:
            break
        beta = beta + step
        if float(np.max(np.abs(step))) < 1e-8:
            break

    alpha, slope = float(beta[0]), float(beta[1])
    # Success must FALL as demand rises, so a usable slope is negative.
    if slope >= -1e-6:
        # Flat or inverted curve: the data do not locate a threshold.
        failed = rates[y == 0]
        edge = float(np.min(failed)) if failed.size else float(np.max(rates))
        half = 0.5 * float(np.median(np.diff(np.sort(rates)))) if len(rates) > 1 else 0.4
        return {
            "status": "unresolved", "rStar": round(edge - half, 2), "ci": None,
            "method": "breakpoint fallback", "censored": None,
            "note": "The ladder did not produce a usable transition; treated as unresolved.",
        }

    r_star = centre - alpha / slope

    # Delta-method interval for the 50 % point.
    try:
        H = (X.T * np.clip((1 / (1 + np.exp(-(X @ beta)))) *
                           (1 - 1 / (1 + np.exp(-(X @ beta)))), 1e-6, None)) @ X + ridge
        cov = np.linalg.inv(H) * float(cfg["tolerance_interval_scale"])
        g = np.array([-1.0 / slope, alpha / (slope ** 2)])
        se = float(math.sqrt(max(0.0, float(g @ cov @ g))))
    except np.linalg.LinAlgError:
        se = float("nan")

    lo_star = max(0.5, r_star - 1.96 * se) if math.isfinite(se) else max(0.5, r_star - 0.5)
    hi_star = r_star + 1.96 * se if math.isfinite(se) else r_star + 0.5
    step_gap = float(np.median(np.diff(np.sort(rates))))
    # Resolution is bounded by the ladder itself: a 4-step design cannot resolve
    # a threshold finer than its step spacing, whatever the model says.
    resolved = math.isfinite(se) and (hi_star - lo_star) <= 1.6 * step_gap

    return {
        "status": "ok" if resolved else "coarse",
        "rStar": round(float(r_star), 2),
        "ci": [round(float(lo_star), 2), round(float(hi_star), 2)],
        "method": "logistic tolerance curve (50 % point)",
        "censored": None,
        "stepGap": round(step_gap, 2),
        "note": ("The interval is narrower than the step spacing." if resolved else
                 "The interval is wider than the ladder spacing: treat the threshold as ordinal."),
    }


# ------------------------------------------------------------------ fatigability
def fatigue_slope(series: list[dict]) -> dict:
    """
    Theil-Sen slope of achieved rate against cumulative syllables produced.

    Declared exploratory. No published within-session decline slope exists for
    repeated speech, and the one three-trial study found none, so this is a
    quantity to test rather than to trust. It is only ever computed inside a
    single constant-demand bout: negative means slowing.
    """
    pts = [(float(s["syllables"]), float(s["rate"])) for s in series
           if isinstance(s.get("syllables"), (int, float)) and isinstance(s.get("rate"), (int, float))
           and s["syllables"] > 0]
    if len(pts) < 3:
        return {"status": "unavailable", "slopePer100": None, "n": len(pts),
                "note": "Drift needs at least three quarters of one steady bout."}

    x = np.asarray([p[0] for p in pts], dtype=np.float64)
    y = np.asarray([p[1] for p in pts], dtype=np.float64)
    slopes = []
    for i in range(len(x)):
        for j in range(i + 1, len(x)):
            dx = x[j] - x[i]
            if dx > 0:
                slopes.append((y[j] - y[i]) / dx)
    if not slopes:
        return {"status": "unavailable", "slopePer100": None, "n": len(pts),
                "note": "Cumulative syllable counts did not increase."}
    slope = float(np.median(slopes)) * 100.0

    return {
        "status": "exploratory",
        "slopePer100": round(slope, 3),
        "n": len(pts),
        "note": ("Syllables/s per 100 syllables within one steady bout; negative means "
                 "slowing. No published speech fatigability slope exists, so this is a "
                 "hypothesis, not a finding."),
    }


# ------------------------------------------------------- timing decomposition
def wing_kristofferson(intervals: np.ndarray) -> dict:
    """
    Two-process timing decomposition (Wing & Kristofferson 1973).

        Var(I) = sigma_T^2 + 2 sigma_M^2,  Cov(I_n, I_n-1) = -sigma_M^2

    Valid for SELF-PACED responding only. Under metronome pacing the phase
    correction term makes the lag-1 covariance uninterpretable, so this is
    applied to the continuation phase and refused otherwise.
    """
    iv = np.asarray(intervals, dtype=np.float64)
    iv = iv[(iv > 0.05) & (iv < 1.5)]
    if iv.size < 20:
        return {"status": "unavailable", "sigmaTMs": None, "sigmaMMs": None,
                "rho1": None, "clockShare": None,
                "note": "Needs about 20 or more self-paced intervals."}

    g0 = float(np.var(iv, ddof=1))
    g1 = float(np.cov(iv[:-1], iv[1:], ddof=1)[0, 1])
    rho1 = g1 / g0 if g0 > 0 else 0.0
    sigma_m2 = -g1
    sigma_t2 = g0 + 2.0 * g1

    if rho1 > 0.05:
        return {"status": "model_rejected", "sigmaTMs": None, "sigmaMMs": None,
                "rho1": round(rho1, 3), "clockShare": None,
                "note": ("Lag-1 covariance is positive, which the two-process model "
                         "forbids. No decomposition is reported for this session.")}
    if sigma_t2 < 0:
        return {"status": "model_rejected", "sigmaTMs": None, "sigmaMMs": round(math.sqrt(max(sigma_m2, 0)) * 1000, 1),
                "rho1": round(rho1, 3), "clockShare": None,
                "note": "The decomposition produced a negative clock variance; not reported."}

    total = sigma_t2 + 2.0 * max(sigma_m2, 0.0)
    return {
        "status": "ok",
        "sigmaTMs": round(math.sqrt(sigma_t2) * 1000.0, 1),
        "sigmaMMs": round(math.sqrt(max(sigma_m2, 0.0)) * 1000.0, 1),
        "rho1": round(rho1, 3),
        "clockShare": round(sigma_t2 / total, 3) if total > 0 else None,
        "n": int(iv.size),
        "note": "Central timing noise (sigma_T) and motor execution noise (sigma_M).",
    }


# --------------------------------------------------------------- channel probe
def channel_probe(anchor: dict, loud: dict) -> dict:
    """
    Loudness-response check.

    A "twice as loud" instruction reliably produces about +9 dB in adults
    (79 -> 88 dB, n=30). The absolute value depends on the device, so only the
    plausibility band is used: far too little gain means the microphone or the
    input chain changed, far too much means the speaker did not follow the
    instruction. This is an instrument check, not a capacity measure.
    """
    cfg = config.CAPACITY
    a = anchor.get("energyMeanDb")
    b = loud.get("energyMeanDb")
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        return {"status": "unavailable", "gainDb": None,
                "note": "The loud repetition was not captured."}

    gain = float(b) - float(a)
    a_f0 = anchor.get("f0Median")
    b_f0 = loud.get("f0Median")
    f0_st = None
    if isinstance(a_f0, (int, float)) and isinstance(b_f0, (int, float)) and a_f0 > 0 and b_f0 > 0:
        f0_st = 12.0 * math.log2(b_f0 / a_f0)

    lo, hi = cfg["effort_gain_band_db"]
    in_band = lo <= gain <= hi
    status = "ok" if in_band else ("weak" if gain < lo else "excess")
    note = {
        "ok": "The loudness response is within the expected range; the input chain behaved.",
        "weak": ("The voice barely rose when asked to double. Either the microphone is "
                 "limiting, or the instruction was not followed."),
        "excess": ("The voice rose far more than a doubling usually produces. Check for "
                   "clipping or a change in distance."),
    }[status]

    return {"status": status, "gainDb": round(gain, 1),
            "f0ShiftSt": round(f0_st, 2) if f0_st is not None else None,
            "band": [lo, hi], "note": note}


# ------------------------------------------------------------------- assembly
def _task_map(tasks: Iterable[dict]) -> dict:
    out: dict[str, dict] = {}
    for t in tasks:
        profile = t.get("profile") or {}
        out[t.get("taskId") or ""] = {"profile": profile, "record": t}
    return out


def build(tasks: list[dict]) -> dict:
    """
    Assemble the capacity block from completed task profiles.

    Returns primitives, never a composite index: with no validation data there
    is no defensible way to weight a threshold, a slope and a variance split
    into one number, and hiding their disagreement would be the opposite of
    useful.
    """
    cfg = config.CAPACITY
    by_id = _task_map(tasks)

    steps: list[dict] = []
    for i, spec in enumerate(cfg["ladder"]):
        rec = by_id.get(f"ramp-{i + 1}")
        if not rec:
            continue
        rhythm = (rec["profile"].get("acoustic") or {}).get("rhythm") or {}
        onsets = np.asarray(rhythm.get("onsets") or [], dtype=np.float64)
        clicks = clicks_from_spec(rec["record"].get("clicks"))
        target = float(spec["rate"])

        if onsets.size < 3 or clicks.size < 2:
            steps.append({"index": i + 1, "rate": target, "success": False,
                          "status": "no_rhythm", "achievedRate": None,
                          "keptUpFraction": 0.0, "syllables": int(onsets.size)})
            continue

        iv = _interval_stats(onsets)
        sync = synchrony(onsets, clicks)
        achieved = float(rhythm.get("rate") or 0.0) or float(iv.get("rate") or 0.0)
        expected = clicks.size
        kept = float(min(1.0, onsets.size / max(1, expected)))
        sd = sync.get("sdAsynchronyMs")
        late = sync.get("lateFraction") or 0.0
        drift = sync.get("driftMsPerS") or 0.0

        success = bool(
            achieved >= target * (1.0 - cfg["tolerance_rate_shortfall"])
            and kept >= cfg["tolerance_min_kept"]
            and (sd is None or sd <= cfg["tolerance_max_asynchrony_sd_ms"])
            and drift >= -cfg["tolerance_max_drift_ms_per_s"]
        )

        steps.append({
            "index": i + 1,
            "rate": target,
            "achievedRate": round(achieved, 2),
            "ratio": round(achieved / max(target, 1e-6), 3),
            "keptUpFraction": round(kept, 3),
            "asynchronyMs": sync.get("meanAsynchronyMs"),
            "asynchronySdMs": sd,
            "driftMsPerS": drift,
            "lateFraction": round(late, 3),
            "syllables": int(onsets.size),
            "success": success,
            "status": "ok",
        })

    tol = tolerance(steps) if steps else {"status": "unavailable", "rStar": None}

    # ---- all-out peak
    peak_rec = by_id.get("allout")
    peak_rate = None
    peak_sd = None
    peak_accuracy = None
    peak_syllables = 0
    if peak_rec:
        rhythm = (peak_rec["profile"].get("acoustic") or {}).get("rhythm") or {}
        onsets = np.asarray(rhythm.get("onsets") or [], dtype=np.float64)
        iv = _interval_stats(onsets)
        peak_rate = float(rhythm.get("rate") or 0.0) or float(iv.get("rate") or 0.0) or None
        peak_sd = iv.get("sdMs")
        peak_syllables = int(onsets.size)
        # Fallback for a run whose peaks are too shallow for the burst detector:
        # the DDK peak-picker in the acoustic layer counts envelope maxima instead
        # of energy rises, and agrees closely with manual counts at these rates.
        if not peak_rate or peak_syllables < 6:
            feats = peak_rec["profile"].get("features") or {}
            ddk = float(feats.get("ddkRateSps") or 0.0)
            if ddk > 0:
                peak_rate = ddk
                peak_sd = peak_sd if peak_sd else None
                peak_syllables = max(peak_syllables, int(round(ddk * float(peak_rec["profile"].get("speechSec") or 0.0))))
        # Accuracy proxy: share of intervals inside the robust central band.
        if iv.get("intervals") is not None and len(iv["intervals"]) >= 6:
            arr = np.asarray(iv["intervals"], dtype=np.float64)
            med = np.median(arr)
            mad = np.median(np.abs(arr - med))
            band = max(0.030, 2.5 * 1.4826 * mad)
            peak_accuracy = round(float(np.mean(np.abs(arr - med) <= band)), 3)

    reserve = None
    if peak_rate and tol.get("rStar"):
        reserve = round(float(peak_rate) / max(1e-6, float(tol["rStar"])), 2)

    # ---- continuation decomposition
    cont_rec = by_id.get("continuation")
    wk = {"status": "unavailable", "note": "The continuation phase was not captured."}
    cont_rate = None
    if cont_rec:
        rhythm = (cont_rec["profile"].get("acoustic") or {}).get("rhythm") or {}
        onsets = np.asarray(rhythm.get("onsets") or [], dtype=np.float64)
        iv = _interval_stats(onsets)
        cont_rate = float(rhythm.get("rate") or 0.0) or float(iv.get("rate") or 0.0) or None
        intervals = iv.get("intervals")
        if not isinstance(intervals, np.ndarray):
            intervals = np.zeros(0)
        wk = wing_kristofferson(intervals)

    # ---- load response and channel probe
    anchor = (by_id.get("passage") or {}).get("profile", {}).get("features") or {}
    post = (by_id.get("post") or {}).get("profile", {}).get("features") or {}
    loud = (by_id.get("loud") or {}).get("profile", {}).get("features") or {}

    load_response = None
    if isinstance(anchor.get("cppsDb"), (int, float)) and isinstance(post.get("cppsDb"), (int, float)):
        load_response = round(float(post["cppsDb"]) - float(anchor["cppsDb"]), 2)

    channel = channel_probe(anchor, loud) if anchor and loud else {
        "status": "unavailable", "gainDb": None, "note": "The loud repetition was not captured."}

    # ---- within-bout drift (exploratory)
    # The ladder ascends by design, so a slope taken across it would measure the
    # protocol and not the driver: a faster fourth step would read as "speeding
    # up under fatigue". Drift is therefore only read inside one constant-demand
    # bout, split into quarters. Negative slope = slowing within the bout.
    series: list[dict] = []
    cont_rec = by_id.get("continuation")
    if cont_rec:
        onsets = np.asarray(
            ((cont_rec["profile"].get("acoustic") or {}).get("rhythm") or {}).get("onsets") or [],
            dtype=np.float64)
        if len(onsets) >= 16:
            bounds = np.linspace(0, len(onsets), 5).astype(int)
            cum = 0.0
            for i in range(4):
                seg = onsets[bounds[i]:bounds[i + 1]]
                iv = np.diff(seg)
                iv = iv[(iv > 0.04) & (iv < 1.2)]
                if iv.size < 2:
                    continue
                cum += float(len(seg))
                series.append({"syllables": cum, "rate": float(1.0 / np.mean(iv))})
    fatigue = fatigue_slope(series)

    resolved = sum(1 for s in steps if s.get("status") == "ok")
    if resolved == 0:
        status = "unavailable"
        summary = ("No usable rhythm was captured on the paced steps, so capacity was not "
                   "measured this session.")
    elif resolved < len(steps) or tol.get("status") == "unavailable":
        status = "partial"
        summary = (f"Capacity measured on {resolved} of {len(steps)} paced steps. "
                   f"Tolerance threshold {tol.get('rStar')} syllables/s.")
    else:
        status = "ok"
        summary = (f"Tolerated {tol.get('rStar')} syllables/s "
                   f"({'censored' if tol.get('censored') else 'curve fit'})"
                   + (f", all-out peak {peak_rate:.1f} syllables/s" if peak_rate else "")
                   + (f", reserve ratio {reserve}" if reserve else "") + ".")

    return {
        "status": status,
        "summary": summary,
        "steps": steps,
        "tolerance": tol,
        "peak": {"rateSps": round(peak_rate, 2) if peak_rate else None,
                 "sdMs": round(peak_sd, 1) if peak_sd else None,
                 "accuracyIndex": peak_accuracy,
                 "syllables": peak_syllables},
        "reserve": {"ratio": reserve} if reserve else {"ratio": None},
        "fatigue": fatigue,
        "continuation": {"rateSps": round(cont_rate, 2) if cont_rate else None, **wk},
        "load": {"cppsDeltaDb": load_response},
        "channel": channel,
        "evidence": {
            "rateTolerance": "task-defined threshold; no validated speech cut-off",
            "peakRate": "maximum repetition rate has published automated-vs-manual and retest evidence",
            "asynchrony": "no published speech-to-metronome reliability study",
            "clockMotor": "model-based; assumes self-paced responding; unvalidated for speech",
            "fatigue": "exploratory; within-bout slope only, no published reference",
        },
        "elapsedSpeechSec": round(sum(float((t.get("profile") or {}).get("speechSec") or 0)
                                      for t in tasks), 1),
    }
