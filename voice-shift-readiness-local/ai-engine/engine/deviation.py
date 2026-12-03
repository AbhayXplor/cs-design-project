"""
Multivariate personal-deviation model — the "voice state ellipsoid".

Why this module exists
----------------------
`fusion.py` scores every measurement on its own axis: each feature is compared
with the driver's median and turned into a ratio. That design is auditable but it
has two blind spots that no amount of extra features fixes:

1. **It cannot see a pattern.** Five measurements that each move 0.6 of their
   own spread in the same direction are individually unremarkable and jointly
   unlikely. Independent scoring calls that "no change".
2. **It double-counts.** Articulation rate, speech rate and pause ratio are three
   views of one pacing process. Independent scoring treats three correlated
   numbers as three independent pieces of evidence, so a single pacing shift can
   move the verdict further than the evidence justifies.

This module adds a *joint* view on top of the existing marginal one. It never
replaces the per-measurement table; it answers a different question:

    "Is the configuration of measurements unusual for this driver, even when
     every individual measurement is inside its own normal range?"

What is computed
----------------
For a session we take the driver's own robust z-scores (from `baseline.py`'s
median and spread) and aggregate them into the five readiness dimensions
(pacing, activation, stability, prosody, affect). Five numbers, not sixteen,
because a robust covariance cannot be estimated from seven sessions in sixteen
dimensions — that is the central small-n constraint here.

Three statistics are then computed:

* **D² — personal Mahalanobis distance.** ``D² = gᵀ R⁻¹ g`` where ``R`` is the
  driver's *shrunk* inter-dimension correlation matrix. ``R`` is shrunk toward
  the identity by a fixed, declared amount (never fitted) so it is invertible and
  stable when sessions are few. Because the diagonal of ``R`` is 1 by
  construction, D² reduces to ``Σ g²`` when the dimensions are independent, which
  makes "D² exceeds Σg²" a meaningful statement about *joint* structure.

* **Subspace split.** The eigenvectors of ``R`` define the directions in which
  this driver's voice actually moves. The part of D² carried by the leading modes
  is *expected* variation — the shape a real state shift takes for this person.
  The remainder is **off-manifold**: a combination the driver has never produced.
  That is the "unusual combination of otherwise normal measurements" detector, and
  it is also a reliability signal — a session that lands off-manifold is more
  likely to be a moved microphone or a partly noisy take than a physiological
  change.

* **Conjunction (coherence).** Within a dimension, count the measurements that
  move past a small threshold (0.5 spread). If most of them move the *same way*,
  that is weak-but-agreeing evidence, which is exactly the case independent
  scoring discards. The direction test is a sign statistic, so it needs no
  covariance estimate and works from the third session onward.

Calibration, and what is deliberately not claimed
-------------------------------------------------
Thresholds come from **leave-one-out scoring of the driver's own sessions**, not
from a chi-square table. With fewer than ten sessions the empirical 95th
percentile does not exist in any useful sense, so the threshold is set to the
largest deviation the driver has ever produced and the reported resolution is
1/(n+1). That is a deliberately conservative, honest statement: with seven
sessions this test can say "never seen before", it cannot say "p < 0.05".

The chi-square reference value is returned alongside for comparison and is
labelled as model-based, because a shrunk correlation matrix estimated from a
handful of sessions does not have a chi-square null distribution.

This is a monitoring statistic. It is not a diagnosis, and it is not used to set
the readiness score — the score remains the auditable weighted fusion in
`fusion.py`. The deviation model contributes findings, flags and a retest decision.
"""

from __future__ import annotations

import math

import numpy as np

from . import config

# Dimensions are the aggregation level. Aggregating before estimating covariance
# is the only defensible route with ~7 sessions: 5x5 with shrinkage is estimable,
# 16x16 is not.
GROUP_ORDER: tuple[str, ...] = tuple(config.DIMENSION_MEASUREMENTS.keys())

FEATURE_GROUPS: dict[str, tuple[str, ...]] = {
    key: tuple(weights.keys()) for key, weights in config.DIMENSION_MEASUREMENTS.items()
}

COHERENCE_TAU = 0.5      # a "weak" move: half of the driver's own spread
CONTEST_HIGH = 2.58      # a convincing move ...
CONTEST_LOW = -2.0       # ... contradicted by a clear move the other way
FLAG_TAU = 1.96          # the conventional two-sided 5 % marginal threshold
MAX_MODES = 2            # leading modes treated as "expected" variation
DISTRIBUTED_T = 2.58     # dimension-level contrast threshold, family-wise across five
DISPLACED_T = 1.96       # a dimension counts as displaced at the 5 % level
MIN_SESSIONS = 4         # below this there is nothing to estimate


def _spread(stat: dict | None) -> float | None:
    if not stat:
        return None
    s = stat.get("spread")
    if isinstance(s, (int, float)) and s > 0:
        return float(s)
    mad = stat.get("mad")
    if isinstance(mad, (int, float)) and mad > 0:
        return float(1.4826 * mad)
    return None


def _readiness_z(key: str, z: float) -> float:
    """Orient a z-score so that negative always means "worse for readiness".

    Without this the dimension average would be meaningless: articulation rate
    falling is a slowdown, pause ratio rising is also a slowdown, and a plain
    mean of the two raw z-scores cancels one against the other. Pitch level has
    no preferred direction, so its departure becomes negative by magnitude.
    """
    better = (config.MEASUREMENTS.get(key) or {}).get("better", "+")
    if better == "-":
        return -z
    if better == "0":
        return -abs(z)
    return z


def group_z(features: dict, stats: dict) -> tuple[np.ndarray, dict]:
    """
    Readiness-oriented z per feature, averaged inside each dimension.

    Returns the 5-vector (NaN where a dimension had no usable measurement) and
    the per-feature detail the UI needs to explain it. Averaging z (rather than
    averaging raw units) keeps a dimension from being dominated by whichever of
    its measurements happens to have the largest unit; orienting z first keeps
    the average from cancelling opposing but equally unhealthy movements.
    """
    g = np.full(len(GROUP_ORDER), np.nan)
    detail: dict[str, dict] = {}
    for i, group in enumerate(GROUP_ORDER):
        zs: list[float] = []
        directional: list[float] = []
        per: list[dict] = []
        for key in FEATURE_GROUPS[group]:
            stat = stats.get(key) or {}
            med = stat.get("median")
            spread = _spread(stat)
            value = features.get(key)
            if med is None or spread is None or not isinstance(value, (int, float)):
                continue
            z = (float(value) - float(med)) / max(spread, 1e-9)
            oriented = _readiness_z(key, z)
            zs.append(oriented)
            if (config.MEASUREMENTS.get(key) or {}).get("better") in ("+", "-"):
                # A departure-type measurement (pitch level) has no preferred
                # direction, so it cannot contradict anything.
                directional.append(oriented)
            per.append({"key": key, "z": round(float(z), 2),
                        "readinessZ": round(float(oriented), 2)})
        if not zs:
            continue
        arr = np.asarray(zs, dtype=np.float64)
        moved = [z for z in zs if abs(z) >= COHERENCE_TAU]
        signs = [math.copysign(1.0, z) for z in moved]
        g[i] = float(np.mean(arr))
        detail[group] = {
            "key": group,
            "z": round(float(g[i]), 2),
            "measurements": len(zs),
            "moved": len(moved),
            "agreement": round(abs(sum(signs)) / len(signs), 2) if signs else 0.0,
            "direction": "better" if g[i] > 0.1 else ("worse" if g[i] < -0.1 else "flat"),
            "contested": bool(directional
                              and max(directional) >= CONTEST_HIGH
                              and min(directional) <= CONTEST_LOW),
            "features": per,
        }
    return g, detail


def _shrunk_corr(matrix: np.ndarray, present: np.ndarray) -> np.ndarray:
    """Correlation with a fixed shrinkage toward the identity.

    Missing dimensions are filled with 0 (their median in z units) before the
    correlation is computed. The diagonal is forced to 1 afterwards, which keeps
    D² interpretable as "distance in units of the driver's own spread".
    """
    x = np.where(present, matrix, 0.0)
    k = x.shape[1]
    if k <= 1:
        return np.ones((k, k))
    with np.errstate(invalid="ignore", divide="ignore"):
        r = np.corrcoef(x, rowvar=False)
    r = np.nan_to_num(np.atleast_2d(r), nan=0.0, posinf=0.0, neginf=0.0)
    np.fill_diagonal(r, 1.0)
    r = np.clip(r, -0.95, 0.95)
    np.fill_diagonal(r, 1.0)
    # Fixed, declared shrinkage. The k/(k+n) form is the usual "shrink more when
    # the sample is small relative to the dimension" rule; the 0.15 floor keeps
    # the matrix invertible even when the driver's sessions happen to agree.
    lam = max(0.15, k / (k + max(1, x.shape[0])))
    return (1.0 - lam) * r + lam * np.eye(k)


def _ordered_eig(r: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Eigenvalues descending, eigenvectors as ROWS (so `v @ x` projects)."""
    w, v = np.linalg.eigh(r)
    order = np.argsort(w)[::-1]
    return np.clip(w[order], 1e-6, None), v[:, order].T


def _d2(x: np.ndarray, r: np.ndarray) -> float:
    return float(x @ np.linalg.pinv(r) @ x)


def _off_manifold(x: np.ndarray, w: np.ndarray, v: np.ndarray, modes: int) -> float:
    proj = v @ x
    return float(sum((proj[j] ** 2) / max(w[j], 1e-6) for j in range(modes, len(w))))


def build(sessions: list[dict], stats: dict) -> dict:
    """Fit the deviation model from the driver's eligible sessions.

    Called from `baseline.build_baseline`, which owns the session list and the
    quality gate. Everything returned here is JSON-serialisable, because the
    browser sends the baseline back to the engine on every assessment.
    """
    n = len(sessions)
    if n < MIN_SESSIONS:
        return {
            "status": "insufficient",
            "sessions": n,
            "minSessions": MIN_SESSIONS,
            "summary": f"A joint pattern model needs {MIN_SESSIONS} sessions; {n} available.",
        }

    matrix = np.full((n, len(GROUP_ORDER)), np.nan)
    for i, session in enumerate(sessions):
        g, _ = group_z(session.get("features") or {}, stats)
        matrix[i] = g
    present = np.isfinite(matrix)

    active = [i for i in range(len(GROUP_ORDER))
              if present[:, i].sum() >= max(3, int(round(0.5 * n)))]
    if len(active) < 2:
        return {
            "status": "insufficient",
            "sessions": n,
            "minSessions": MIN_SESSIONS,
            "summary": "Too few dimensions were measured often enough to model their joint behaviour.",
        }

    m = matrix[:, active]
    p = present[:, active]
    groups = [GROUP_ORDER[i] for i in active]
    k = len(groups)

    r = _shrunk_corr(m, p)
    w, v = _ordered_eig(r)
    # The leading modes are treated as the directions in which this driver's
    # voice normally moves. The count is a declared constant (at most 2, leaving
    # at least one dimension to be "off-manifold"), not a Kaiser eigenvalue rule:
    # with a dozen sessions an eigenvalue cut-off is itself a noisy estimate.
    modes = int(min(MAX_MODES, max(1, k - 1)))

    loo_d2: list[float] = []
    loo_off: list[float] = []
    for i in range(n):
        keep = [j for j in range(n) if j != i]
        r_i = _shrunk_corr(m[keep], p[keep])
        w_i, v_i = _ordered_eig(r_i)
        x = np.where(p[i], m[i], 0.0)
        loo_d2.append(_d2(x, r_i))
        loo_off.append(_off_manifold(x, w_i, v_i, modes))

    # With n sessions there are n leave-one-out null observations. Below ten
    # sessions the empirical 95th percentile is not estimable in any useful
    # sense, so the threshold is the largest value ever observed and the
    # achievable resolution is stated as 1/(n+1).
    if n >= 10:
        thr_d2 = float(np.percentile(loo_d2, 95))
        thr_off = float(np.percentile(loo_off, 95))
        threshold_kind = "empirical 95th percentile (leave-one-out)"
    else:
        thr_d2 = float(max(loo_d2))
        thr_off = float(max(loo_off))
        threshold_kind = "largest leave-one-out value (too few sessions for a percentile)"

    from scipy.stats import chi2

    return {
        "status": "ok",
        "sessions": n,
        "groups": groups,
        "labels": {g: next((d["label"] for d in config.DIMENSIONS if d["key"] == g), g)
                   for g in groups},
        "correlation": [[round(float(x), 4) for x in row] for row in r],
        "eigenvalues": [round(float(x), 4) for x in w],
        "eigenvectors": [[round(float(x), 5) for x in row] for row in v],
        "modes": modes,
        # Between-session SD of each dimension's mean z. This is the null scale a
        # dimension-level contrast is tested against, and it absorbs both how
        # many measurements the dimension has and how correlated they are.
        "groupSd": [round(max(1.4826 * float(np.median(np.abs(
            m[p[:, j], j] - np.median(m[p[:, j], j])))), 0.25), 4)
            if p[:, j].sum() >= 2 else 1.0 for j in range(k)],
        "shrinkage": round(max(0.15, k / (k + max(1, n))), 3),
        "thresholds": {
            "d2": round(thr_d2, 3),
            "d2Loo": [round(float(x), 3) for x in sorted(loo_d2)],
            "off": round(thr_off, 4),
            "offLoo": [round(float(x), 4) for x in sorted(loo_off)],
            "kind": threshold_kind,
            "resolution": round(1.0 / (n + 1), 3),
            "chi2Reference": round(float(chi2.ppf(0.95, k)), 3),
        },
        "summary": (
            f"Joint model over {k} dimensions from {n} sessions; "
            f"threshold D²={thr_d2:.2f} ({threshold_kind})."
        ),
    }


def score(features: dict, baseline: dict | None, quality: float = 1.0) -> dict:
    """Score one session against the driver's fitted deviation model."""
    model = (baseline or {}).get("deviation") or {}
    if model.get("status") != "ok":
        return {
            "status": model.get("status", "unavailable"),
            "summary": model.get("summary")
            or "A joint pattern model is not available for this driver yet.",
            "pattern": "unavailable",
        }

    stats = (baseline or {}).get("features") or {}
    g_full, detail = group_z(features, stats)
    groups = list(model["groups"])
    index = [GROUP_ORDER.index(key) for key in groups]
    g = g_full[index]

    present = [i for i, value in enumerate(g) if np.isfinite(value)]
    if len(present) < 2:
        return {
            "status": "insufficient_dimensions",
            "groups": [detail[key] for key in groups if key in detail],
            "summary": "Fewer than two dimensions had usable measurements, so no joint pattern can be tested.",
            "pattern": "unavailable",
        }

    r_full = np.asarray(model["correlation"], dtype=np.float64)
    sub = np.ix_(present, present)
    r = r_full[sub]
    x = np.asarray([g[i] for i in present], dtype=np.float64)
    d2 = _d2(x, r)
    df = len(present)

    from scipy.stats import chi2

    p_chi2 = float(chi2.sf(d2, df))

    loo = np.asarray(model["thresholds"].get("d2Loo") or [], dtype=np.float64)
    p_emp = float((loo >= d2).mean()) if loo.size else None
    threshold = float(model["thresholds"]["d2"])
    exceed = bool(d2 > threshold)

    w = np.asarray(model["eigenvalues"], dtype=np.float64)
    v = np.asarray(model["eigenvectors"], dtype=np.float64)
    modes = int(model["modes"])
    x_pad = np.where(np.isfinite(g), g, 0.0)
    off = _off_manifold(x_pad, w, v, modes)
    along = max(0.0, float(x_pad @ np.linalg.pinv(r_full) @ x_pad) - off)
    off_share = off / max(along + off, 1e-9)
    off_exceed = bool(off > float(model["thresholds"]["off"]))

    contributions: list[dict] = []
    r_inv = np.linalg.pinv(r)
    for slot, i in enumerate(present):
        c = float(x[slot] * (r_inv @ x)[slot])
        contributions.append({
            "key": groups[i],
            "label": model.get("labels", {}).get(groups[i], groups[i]),
            "contribution": round(c, 3),
            "share": round(c / max(d2, 1e-9), 3),
            "z": round(float(x[slot]), 2),
        })
    contributions.sort(key=lambda d: d["contribution"], reverse=True)

    max_abs_z = max((abs(f["z"]) for d in detail.values() for f in d["features"]), default=0.0)
    contested = [key for key, d in detail.items() if d.get("contested")]
    # Dimension-level contrast: the mean readiness z of a dimension divided by
    # that dimension's own between-session SD. This is the honest way to ask
    # whether several weak measurements add up: averaging k correlated
    # measurements shrinks the noise by at most sqrt(k), and the empirical group
    # SD already contains that shrinkage, so the test cannot invent sensitivity.
    # The 2.58 threshold is the two-sided 1 % point, chosen because five
    # dimensions are tested at once (family-wise ~5 %).
    group_sd = {g: float(s) for g, s in zip(groups, model.get("groupSd") or [1.0] * len(groups))}
    contrasts: list[dict] = []
    for i, key in enumerate(groups):
        if key not in detail:
            continue
        d = detail[key]
        t = float(g[i]) / max(group_sd.get(key, 1.0), 1e-6)
        contrasts.append({
            "key": key,
            "label": model.get("labels", {}).get(key, key),
            "t": round(t, 2),
            "z": round(float(g[i]), 2),
            "sd": round(group_sd.get(key, 1.0), 3),
            "moved": d["moved"],
            "measurements": d["measurements"],
            "movedFraction": round(d["moved"] / max(1, d["measurements"]), 2),
            "agreement": d["agreement"],
            "direction": d["direction"],
            "contested": d["contested"],
        })
    conjunctions = [c for c in contrasts
                   if abs(c["t"]) >= DISTRIBUTED_T and c["moved"] >= 2]

    sub_threshold = bool(max_abs_z < FLAG_TAU)
    displaced = [c["key"] for c in contrasts if abs(c["t"]) >= DISPLACED_T]
    top_share = contributions[0]["share"] if contributions else 0.0

    if contested:
        # Two measurements in the same dimension that moved in opposite
        # readiness directions, both beyond the marginal threshold. A state
        # change rarely does that; a moved microphone or a noisy take does.
        pattern = "discordant"
        summary = (
            "Measurements inside one dimension disagree about direction "
            f"({', '.join(model.get('labels', {}).get(k, k) for k in contested)}). "
            "That usually means the recording, not the driver, changed."
        )
    elif not exceed:
        if conjunctions and sub_threshold:
            pattern = "distributed_shift"
            summary = (
                f"The {', '.join(c['label'].lower() for c in conjunctions)} dimension moved as a "
                "whole although no single measurement in it passed its own detectable-change "
                "threshold. The average of several agreeing measurements is more precise than "
                "any one of them."
            )
        else:
            pattern = "within_range"
            summary = "The combination of measurements sits inside this driver's normal joint range."
    elif (off_exceed and len(displaced) >= 2
          and len({math.copysign(1.0, c["t"]) for c in contrasts if c["key"] in displaced}) >= 2):
        # Novelty is a *combination*, so it needs at least two displaced
        # dimensions moving in different directions: a driver who is worse on
        # everything is having a bad morning, not producing an unheard-of pattern.
        # A combination of shifts, in directions this driver's voice does not
        # normally use. This is the "unusual combination of normal-ish
        # measurements" case, and the one worth a human look.
        pattern = "off_manifold"
        summary = (
            f"This combination of measurements has not appeared in your history: "
            f"D²={d2:.2f} against a personal threshold of {threshold:.2f}, with "
            f"{int(round(off_share * 100))}% of the distance in directions your voice "
            f"does not normally use."
        )
    elif max_abs_z >= FLAG_TAU:
        pattern = "joint_shift"
        summary = (
            f"The joint pattern is outside your normal range (D²={d2:.2f} vs "
            f"{threshold:.2f}); at least one measurement moved individually as well."
        )
    else:
        pattern = "subthreshold_joint"
        summary = (
            "No single measurement moved past its own detectable-change threshold, but "
            f"together they form a pattern outside your normal range (D²={d2:.2f} vs "
            f"{threshold:.2f})."
        )

    return {
        "status": "ok",
        "pattern": pattern,
        "summary": summary,
        "d2": round(d2, 3),
        "df": df,
        "threshold": round(threshold, 3),
        "exceed": exceed,
        "chi2Reference": model["thresholds"].get("chi2Reference"),
        "chi2ReferenceExceed": bool(d2 > float(model["thresholds"].get("chi2Reference") or 1e9)),
        "pChi2": round(p_chi2, 4),
        "pEmpirical": p_emp,
        "resolution": model["thresholds"].get("resolution"),
        "thresholdKind": model["thresholds"].get("kind"),
        "calibrated": bool(len(model["thresholds"].get("d2Loo") or []) >= 10),
        "sessions": model.get("sessions"),
        "offManifold": round(off, 3),
        "offShare": round(off_share, 3),
        "offExceed": off_exceed,
        "modes": modes,
        "maxAbsZ": round(float(max_abs_z), 2),
        "subThreshold": sub_threshold,
        "quality": round(float(quality), 3),
        "contributions": contributions,
        "contrasts": contrasts,
        "conjunctions": conjunctions,
        "contested": contested,
        "groups": [{**detail[key], "label": model.get("labels", {}).get(key, key)}
                   for key in groups if key in detail],
    }
