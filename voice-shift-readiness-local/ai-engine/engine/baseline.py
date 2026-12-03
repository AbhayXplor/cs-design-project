"""
Personalised baseline construction and reliable-change detection.

Two ideas drive this module, both from clinical measurement rather than from
machine learning:

1. A baseline is not a mean. It is a robust location (median) plus a scale that
   is *never smaller than the measurement's known error*, because a spread of
   zero would make every subsequent reading look like a 3-sigma event.
2. A change is not a z-score. It is a difference that exceeds the minimum
   detectable change (MDC = 1.96 * sqrt(2) * SEM) for that measurement. Below
   that threshold the honest report is "unchanged", not "improved" or "worse".

Sessions can be excluded by the user, and sessions whose recording quality is
below the inclusion threshold never enter the statistics at all — a noisy
morning must not poison the reference for the next twelve.
"""

from __future__ import annotations

import math

import numpy as np

from . import config

FEATURE_KEYS = [
    "f0Median", "f0SemitoneRange", "f0StdSemitones", "jitterPct", "shimmerPct",
    "hnrDb", "cppDb", "cppsDb", "cppsLevelNorm", "centroidHz",
    "speechRateSps", "articulationRateSps", "pauseRatio", "meanPauseMs",
    "energyMeanDb", "energyDynamicRangeDb", "arousal", "valence", "dominance",
    "stressIndex", "ddkRateSps", "ddkRegularityCv", "mptSec",
    "vtcEntropy", "vtcSpread", "stmProsodyRatio", "noiseFloorDb",
]

MIN_SESSIONS = 3
FULL_SESSIONS = 7
MIN_SESSION_QUALITY = 0.55        # below this a session cannot join the baseline


def prior_sem(key: str) -> float:
    """Standard error to assume before enough sessions exist to estimate one.

    Explicit priors cover the measurements with published reliability; anything
    else falls back to a fraction of its own plausible spread, which keeps the
    units honest (a 0.08 Hz SEM on a spectral centroid would flag every
    negligible wobble as a real change).
    """
    val = config.RELIABILITY["prior_sem"].get(key)
    if isinstance(val, (int, float)) and val > 0:
        return float(val)
    spread = (config.MEASUREMENTS.get(key) or {}).get("min_spread")
    if isinstance(spread, (int, float)) and spread > 0:
        return float(spread) * 0.4
    return 0.08


def _robust(values: list[float]) -> dict:
    v = np.asarray([x for x in values if isinstance(x, (int, float)) and math.isfinite(float(x))],
                   dtype=np.float64)
    if v.size == 0:
        return {"median": None, "mad": None, "n": 0}
    med = float(np.median(v))
    mad = float(np.median(np.abs(v - med)))
    return {"median": round(med, 4), "mad": round(mad, 4), "n": int(v.size)}


def _between_session_sem(v: np.ndarray) -> float | None:
    """Between-session SD, used only when no replicate estimate exists.

    This is an *upper bound* on measurement error, not an estimate of it: the
    spread across sessions contains the real day-to-day variation the detector
    is trying to find. Using it as the SEM inflates MDC to 2.77x the total
    spread, which makes genuine changes almost undetectable. It is kept as a
    fallback because it is better than a literature prior, and it is labelled
    so the report can say the error model is still coarse.
    """
    if v.size < config.RELIABILITY["min_sessions_for_empirical"]:
        return None
    sd = float(np.std(v, ddof=1))
    return sd if sd > 0 else None


def _replicate_sem(per_session: list[dict], key: str) -> tuple[float | None, int]:
    """SEM from within-session repeats, aggregated over sessions.

    Each session contributes |first - second| / sqrt(2) for the features it
    measured twice, which is a standardised difference rather than a standard
    error. The median across sessions, scaled by the half-normal constant, is a
    robust SEM estimate that does not assume anything about the microphone.
    """
    vals = [float(s[key]) for s in per_session
            if isinstance(s.get(key), (int, float)) and float(s[key]) > 0]
    if len(vals) < 3:
        return None, len(vals)
    # Each session stores |x1 - x2| / sqrt(2). Under Gaussian measurement error
    # that is a half-normal draw whose median is 0.6745 * SEM, not SEM itself:
    # using it directly made the error term 33 % too small and the MDC with it.
    # 1 / 0.6745 is the median-absolute-deviation consistency constant.
    return float(np.median(vals) * 1.4826), len(vals)


def build_baseline(session_features: list[dict]) -> dict:
    """
    session_features: [{excluded?, quality?, features:{...}}] chronological.
    Returns the baseline vector plus the reliability model used to score it.
    """
    eligible = [s for s in session_features
                if not s.get("excluded") and s.get("features")
                and float(s.get("quality", 1.0)) >= MIN_SESSION_QUALITY]
    rejected_quality = [s for s in session_features
                        if not s.get("excluded") and s.get("features")
                        and float(s.get("quality", 1.0)) < MIN_SESSION_QUALITY]

    per_session_err = [s.get("replicateSem") or {} for s in eligible]

    stats: dict[str, dict] = {}
    for key in FEATURE_KEYS:
        vals = [s["features"].get(key) for s in eligible]
        vals = [v for v in vals if isinstance(v, (int, float))]
        if not vals:
            continue
        s = _robust(vals)
        arr = np.asarray(vals, dtype=np.float64)

        rep, rep_n = _replicate_sem(per_session_err, key)
        between = _between_session_sem(arr)
        if rep is not None:
            # One pair per session is a very small sample: a lucky repeat can make
            # the error look several times smaller than the between-session spread
            # can support. Flooring at a quarter of that spread keeps a single
            # session from collapsing the minimal detectable change.
            if between is not None and rep < 0.25 * between:
                rep = 0.25 * between
            sem, source = rep, "replicate"
        elif between is not None:
            sem, source = between, "between_sessions"
        else:
            sem, source = prior_sem(key), "prior"
        sem = max(float(sem), 1e-6)
        # A robust spread smaller than the measurement error is not believable:
        # it means the driver happened to repeat themselves, not that the
        # instrument became infinitely precise.
        spread = max(1.4826 * float(s["mad"] or 0.0), sem)
        s.update({
            "sem": round(sem, 4),
            "semSource": source,
            "semPairs": rep_n,
            # True when the error term still contains real day-to-day variation.
            "semInflated": bool(source != "replicate"),
            "mdc": round(config.RELIABILITY["mdc_z"] * math.sqrt(2.0) * sem, 4),
            "spread": round(spread, 4),
            "reliability": round(max(0.0, min(1.0, 1.0 - sem / (spread + sem))), 3),
        })
        stats[key] = s

    n = len(eligible)
    calibrated = n >= FULL_SESSIONS

    # Trend: slope of the last up-to-8 sessions in units of that feature's SEM.
    trend: dict[str, dict] = {}
    for key in ("f0Median", "articulationRateSps", "cppsDb", "hnrDb", "pauseRatio"):
        series = [(i, float(s["features"][key])) for i, s in enumerate(eligible)
                  if isinstance(s["features"].get(key), (int, float))]
        if len(series) < 4 or key not in stats:
            continue
        xs = np.asarray([p[0] for p in series], dtype=np.float64)
        ys = np.asarray([p[1] for p in series], dtype=np.float64)
        A = np.vstack([xs, np.ones_like(xs)]).T
        coef, *_ = np.linalg.lstsq(A, ys, rcond=None)
        sem = max(1e-6, float(stats[key]["sem"]))
        trend[key] = {
            "perSession": round(float(coef[0]), 4),
            "perSessionSem": round(float(coef[0]) / sem, 3),
            "sessions": int(len(series)),
        }

    drift = None
    if n >= 4:
        recent = eligible[-1]["features"]
        deltas: dict[str, float] = {}
        for key in ("f0Median", "stressIndex", "hnrDb", "articulationRateSps", "valence"):
            s = stats.get(key)
            if not s or s.get("median") is None or not isinstance(recent.get(key), (int, float)):
                continue
            deltas[key] = round((float(recent[key]) - float(s["median"])) / max(s["sem"], 1e-6), 2)
        drift = deltas

    # Joint (multivariate) model. Fitted here because this is the only place that
    # still has the session-level vectors; only the fitted parameters travel to
    # the browser. See engine/deviation.py for the method and its calibration.
    from . import deviation as deviation_mod

    joint = deviation_mod.build(eligible, stats)

    return {
        "usable": n,
        "sessions": len(session_features),
        "target": FULL_SESSIONS,
        "calibrated": calibrated,
        "minUsable": MIN_SESSIONS,
        "excludedQuality": len(rejected_quality),
        "qualityThreshold": MIN_SESSION_QUALITY,
        "features": stats,
        "trend": trend,
        "drift": drift,
        "deviation": joint,
        "reliabilityModel": {
            "mdcZ": config.RELIABILITY["mdc_z"],
            "empiricalFrom": config.RELIABILITY["min_sessions_for_empirical"],
            "replicateFrom": 3,
            "sources": sorted({str(v.get("semSource")) for v in stats.values()}),
            "note": ("SEM comes from within-session repeats when at least three sessions "
                     "carry them; otherwise it falls back to the between-session SD, which "
                     "is an upper bound and makes change detection conservative."),
        },
    }


def compare(features: dict, baseline: dict | None) -> dict:
    """
    Compare one session's features against the baseline under MDC.

    Returns {key: {value, median, delta, deltaSem, mdc, changed, direction}}
    where `changed` is True only when the difference exceeds measurement error.
    """
    stats = (baseline or {}).get("features") or {}
    out: dict[str, dict] = {}
    for key, value in (features or {}).items():
        s = stats.get(key)
        if not s or s.get("median") is None or not isinstance(value, (int, float)):
            continue
        sem = float(s.get("sem") or prior_sem(key))
        mdc = float(s.get("mdc") or config.RELIABILITY["mdc_z"] * math.sqrt(2) * sem)
        delta = float(value) - float(s["median"])
        out[key] = {
            "value": round(float(value), 4),
            "median": round(float(s["median"]), 4),
            "delta": round(delta, 4),
            "deltaSem": round(delta / max(sem, 1e-9), 2),
            "mdc": round(mdc, 4),
            "changed": bool(abs(delta) > mdc),
            "direction": "up" if delta > 0 else ("down" if delta < 0 else "flat"),
            "n": int(s.get("n") or 0),
            "semSource": s.get("semSource", "prior"),
        }
    return out
