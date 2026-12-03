"""
Evidence-directed protocol planning.

The protocol in `config.TASKS` is fixed: three vowels, /pataka/, a sentence, then
the same sentence again. That is a sensible default for a fleet, and it is what
makes repeated measures comparable across drivers. It is not, however, what you
would do if the goal were *this driver, this morning, with the least recording*.

This module chooses the next task by how much it is expected to change the
**decision**, not by how much data it adds. Two consequences follow, and they are
the reason the method is worth having:

* A task that measures a dimension already pinned down is worth almost nothing,
  however many features it produces. A task that separates "advisory" from
  "cleared" is worth a lot even if it produces fewer features.
* Recording stops when the expected value of the next task falls below a stated
  threshold, or when the tier decision is already stable. The stopping rule is
  therefore a *decision* rule, not a count of turns.

The criterion
-------------
We hold a Gaussian belief about the readiness score S with mean S₀ (the score
the current evidence produces) and variance

    Var(S) ≈ Σ_j (∂S/∂z_j)² v_j

where z_j is the driver-relative standardised value of feature j, v_j its
posterior variance in those units, and ∂S/∂z_j is obtained **numerically** from
the real fusion function — a one-spread perturbation, re-scored. No analytic
approximation of the scoring curve is needed, so the planner stays correct if the
weights or reference bands in `config.py` change.

A task t that measures feature j with measurement noise r_tj leaves

    v_j' = v_j r_tj / (v_j + r_tj)          (conjugate Gaussian update)

and therefore a posterior score variance Var(S | t). The *decision* is the tier,
so the objective is the entropy of the tier distribution:

    H(t) = −Σ_c p_c log p_c ,   p_c = ∫_{band c} N(S₀, Var(S|t)) dS

plus an "abstain" outcome whose probability comes from the evidence-coverage gate
in `config.SESSION_GATE`. The utility of a task is the expected entropy reduction
per second of recording:

    U(t) = max(0, H₀ − H(t)) / cost_t

and the chosen task is argmax U. This is the standard expected-information-gain /
Bayesian-optimal experimental design criterion, applied here to *which exercise to
run next* rather than to which questionnaire item to ask. To our knowledge that
transfer has not been published for voice-based fitness assessment; it is a
method, not a claim of proven benefit, and `bench/adaptive_check.py` measures what
it actually buys on synthetic drivers.

What this module does not do
----------------------------
It does not invent a protocol. `plan()` only ranks tasks that exist in
`config.TASKS`, never proposes a task no one has validated, and returns the fixed
protocol order as a fallback whenever the model is unavailable. The estimand is
also narrow: entropy of a three-way tier decision under a Gaussian approximation.
Consequential decisions still belong to the fixed protocol plus human review.
"""

from __future__ import annotations

import math

import numpy as np

from . import config, fusion

# Which measurements each task kind can produce. Derived from the analysis
# pipeline's task gating (`analysis.analyze`): a vowel yields cycle perturbation
# and phonation time, /pataka/ yields diacadochokinetic timing, read speech
# yields pacing, modulation and the affect model.
TASK_FEATURES: dict[str, tuple[str, ...]] = {
    "vowel": ("f0Median", "f0SemitoneRange", "f0StdSemitones", "hnrDb", "cppDb",
              "cppsDb", "cppsLevelNorm", "jitterPct", "shimmerPct", "mptSec",
              "energyMeanDb", "energyDynamicRangeDb", "vtcEntropy"),
    "pataka": ("ddkRateSps", "ddkRegularityCv", "energyMeanDb"),
    "passage": ("f0Median", "f0SemitoneRange", "f0StdSemitones", "hnrDb", "cppDb",
                "cppsDb", "cppsLevelNorm", "energyMeanDb", "energyDynamicRangeDb",
                "speechRateSps", "articulationRateSps", "pauseRatio", "meanPauseMs",
                "arousal", "valence", "dominance", "stressIndex", "vtcEntropy",
                "stmProsodyRatio"),
    "repeat": ("f0Median", "f0SemitoneRange", "f0StdSemitones", "hnrDb", "cppDb",
               "cppsDb", "cppsLevelNorm", "energyMeanDb", "energyDynamicRangeDb",
               "speechRateSps", "articulationRateSps", "pauseRatio", "meanPauseMs",
               "arousal", "valence", "dominance", "stressIndex", "vtcEntropy",
               "stmProsodyRatio"),
    # The loud repetition measures the same features as a reading, but its real
    # job is the level response, which is an instrument check rather than a
    # readiness dimension.
    "loud": ("f0Median", "f0SemitoneRange", "f0StdSemitones", "hnrDb", "cppDb",
             "cppsDb", "cppsLevelNorm", "energyMeanDb", "energyDynamicRangeDb",
             "speechRateSps", "articulationRateSps", "pauseRatio",
             "arousal", "valence", "dominance", "stressIndex"),
    # Paced and maximal bursts are timing measures: they inform pacing, not
    # voice quality, and they are the only tasks that survive a change of room.
    "ramp": ("burstRateSps", "energyMeanDb", "f0Median", "hnrDb", "cppsDb"),
    "continuation": ("burstRateSps", "energyMeanDb", "hnrDb"),
}

# Wall-clock cost including the instruction. Used only as a denominator, so the
# ordering is what matters, not the exact seconds.
TASK_COST_S: dict[str, float] = {
    "vowel": 9.0, "pataka": 12.0, "passage": 13.0, "repeat": 12.0,
    "loud": 12.0, "ramp": 12.0, "continuation": 16.0,
}

# Task-specific noise multiplier on the feature's own standard error. A held
# vowel is the cleanest estimate of voice quality; connected speech is noisier
# for every measure because content varies.
TASK_NOISE: dict[str, float] = {
    "vowel": 0.8, "pataka": 1.1, "passage": 1.0, "repeat": 1.0,
    "loud": 1.05, "ramp": 1.2, "continuation": 1.3,
}

TARGET_ENTROPY = 0.35      # nats; below this the tier decision is effectively settled
MIN_UTILITY = 0.004        # nats per second; below this, extra recording is not worth it


def _fuse(dimensions: list[dict]) -> float | None:
    """Same weighted fusion as `assessment._fuse` (kept local to avoid a cycle)."""
    num = den = 0.0
    for d in dimensions:
        if d.get("score") is None:
            continue
        w = float(d.get("weight") or 0.0) * max(0.05, float(d.get("coverage") or 0.0))
        num += w * float(d["score"])
        den += w
    return (num / den) if den > 0 else None


def _coverage(available: set[str]) -> float:
    """Evidence coverage is a function of *which* features are present."""
    num = den = 0.0
    for dim in config.DIMENSIONS:
        weights = config.DIMENSION_MEASUREMENTS[dim["key"]]
        total = sum(weights.values())
        have = sum(w for key, w in weights.items() if key in available)
        num += dim["weight"] * (have / total if total else 0.0)
        den += dim["weight"]
    return num / den if den else 0.0


def _tier_bands() -> list[tuple[str, float, float]]:
    ordered = sorted(config.TIERS, key=lambda t: t["min"])
    bands: list[tuple[str, float, float]] = []
    for i, t in enumerate(ordered):
        lo = float(t["min"])
        hi = float(ordered[i + 1]["min"]) if i + 1 < len(ordered) else 100.0
        bands.append((t["tier"], lo, hi))
    return bands


def _tier_probabilities(mean: float, sd: float, abstain: float) -> dict[str, float]:
    """Gaussian tier masses with the abstain outcome absorbing the remainder."""
    from scipy.stats import norm

    keep = max(0.0, 1.0 - abstain)
    out: dict[str, float] = {}
    for tier, lo, hi in _tier_bands():
        p = float(norm.cdf((hi - mean) / max(sd, 1e-6)) - norm.cdf((lo - mean) / max(sd, 1e-6)))
        out[tier] = p * keep
    out["abstain"] = abstain
    return out


def _entropy(p: dict[str, float]) -> float:
    return float(-sum(v * math.log(v) for v in p.values() if v > 1e-12))


def _abstain_probability(coverage: float) -> float:
    """Soft version of the hard coverage gate in `config.SESSION_GATE`.

    The gate is a threshold, but near it the decision is genuinely uncertain, so
    a logistic ramp is used instead of a step. Width is 0.06 of coverage, which
    is roughly the change one short task produces.
    """
    gate = float(config.SESSION_GATE["min_coverage"])
    return float(1.0 / (1.0 + math.exp((coverage - gate) / 0.06)))


def _score_of(features: dict, baseline: dict | None, quality: float) -> float | None:
    return _fuse(fusion.score_dimensions(features, baseline, quality))


def _gradients(features: dict, baseline: dict, quality: float) -> dict[str, float]:
    """d(score)/d(z) per feature, by one-spread perturbation of the real fusion.

    A feature's own spread is exactly one z unit, so this is points-per-z.
    """
    stats = (baseline or {}).get("features") or {}
    base = _score_of(features, baseline, quality)
    if base is None:
        return {}
    out: dict[str, float] = {}
    for key, value in features.items():
        stat = stats.get(key) or {}
        spread = stat.get("spread")
        if not isinstance(value, (int, float)) or not spread:
            continue
        probe = dict(features)
        probe[key] = float(value) + float(spread)
        shifted = _score_of(probe, baseline, quality)
        if shifted is not None:
            out[key] = float(shifted - base)
    return out


def plan(features: dict, baseline: dict | None, quality: float = 1.0,
         completed: list[str] | None = None, steps: int = 3) -> dict:
    """Rank the uncompleted tasks and recommend the next recording.

    `steps` controls how many greedy selections are rolled out, so the caller can
    show "next three tasks and why" rather than a single opaque choice.
    """
    completed = list(completed or [])
    stats = (baseline or {}).get("features") or {}
    personal = (baseline or {}).get("usable", 0) >= 2

    remaining = [t for t in config.TASKS if t["id"] not in completed]
    # The post-effort reading of the fixed sentence is only interpretable after
    # the first: it is the same content, measured after the load.
    if "passage" not in completed:
        # Both the post-effort reading and the loud probe are comparisons against
        # the first reading, so neither can run before it exists.
        remaining = [t for t in remaining if t["id"] not in ("post", "loud")]
    if not remaining:
        return {"status": "complete", "stop": True, "entropy": 0.0,
                "summary": "Every protocol task has been recorded.", "candidates": []}

    if not personal:
        # Without a personal baseline the fusion falls back to population bands
        # and the score's uncertainty is not the quantity the planner models.
        fallback = remaining[0]
        return {
            "status": "population_fallback",
            "stop": False,
            "entropy": None,
            "next": {"taskId": fallback["id"], "kind": fallback["kind"],
                     "title": fallback["title"], "utility": None},
            "summary": ("No personal baseline yet, so the fixed protocol order is used; "
                        "adaptive selection needs the driver's own covariance structure."),
            "candidates": [],
            "plan": [],
        }

    available = {k for k, v in features.items() if isinstance(v, (int, float))}
    coverage = _coverage(available)
    mean = _score_of(features, baseline, quality)
    if mean is None:
        fallback = remaining[0]
        return {
            "status": "no_score",
            "stop": False,
            "entropy": None,
            "next": {"taskId": fallback["id"], "kind": fallback["kind"],
                     "title": fallback["title"], "utility": None},
            "summary": "The current evidence does not produce a score, so the fixed order continues.",
            "candidates": [],
            "plan": [],
        }

    grads = _gradients(features, baseline, quality)
    variances: dict[str, float] = {}
    for key in available:
        stat = stats.get(key) or {}
        spread = stat.get("spread")
        sem = stat.get("sem")
        if spread and sem:
            variances[key] = (float(sem) / float(spread)) ** 2
        else:
            variances[key] = 1.0

    def score_variance(var_map: dict[str, float]) -> float:
        return float(sum((grads[k] ** 2) * v for k, v in var_map.items() if k in grads))

    h0 = _entropy(_tier_probabilities(mean, math.sqrt(max(score_variance(variances), 1e-6)),
                                      _abstain_probability(coverage)))

    by_kind: dict[str, list[dict]] = {}
    for task in remaining:
        by_kind.setdefault(task["kind"], []).append(task)

    candidates: list[dict] = []
    for kind, tasks in by_kind.items():
        task = tasks[0]
        posterior = dict(variances)
        gained: list[str] = []
        for key in TASK_FEATURES.get(kind, ()):
            if key not in config.MEASUREMENTS:
                continue
            stat = stats.get(key) or {}
            spread = stat.get("spread")
            sem = stat.get("sem")
            if not spread or not sem:
                continue
            r = ((float(sem) / float(spread)) * TASK_NOISE.get(kind, 1.0)) ** 2
            if kind == "repeat":
                # Same content, same microphone: the second read re-measures the
                # first with correlated error, so its independent information is
                # about half. It is a reliability check, not a second sample.
                r *= 2.0
            prior = posterior.get(key, 1.0)
            posterior[key] = prior * r / (prior + r)
            if key not in available:
                gained.append(key)
        new_coverage = _coverage(available | set(TASK_FEATURES.get(kind, ())))
        h = _entropy(_tier_probabilities(mean, math.sqrt(max(score_variance(posterior), 1e-6)),
                                        _abstain_probability(new_coverage)))
        cost = TASK_COST_S.get(kind, 10.0)
        utility = max(0.0, h0 - h) / cost
        candidates.append({
            "taskId": task["id"],
            "kind": kind,
            "title": task["title"],
            "costSeconds": cost,
            "entropyAfter": round(h, 4),
            "entropyReduction": round(max(0.0, h0 - h), 4),
            "utility": round(utility, 5),
            "coverageAfter": round(new_coverage, 3),
            "newMeasurements": sorted(gained)[:8],
        })

    candidates.sort(key=lambda c: c["utility"], reverse=True)
    best = candidates[0]

    # Greedy rollout: pretend the chosen task succeeded, then replan.
    rollout: list[dict] = []
    sim_features = dict(features)
    sim_available = set(available)
    sim_var = dict(variances)
    sim_entropy = h0
    for _ in range(min(steps, len(remaining))):
        pick = None
        pick_h = sim_entropy
        pick_cov = _coverage(sim_available)
        pick_post = dict(sim_var)
        for cand in candidates:
            kind = cand["kind"]
            if any(r["taskId"] == cand["taskId"] for r in rollout):
                continue
            post = dict(sim_var)
            for key in TASK_FEATURES.get(kind, ()):
                stat = stats.get(key) or {}
                spread, sem = stat.get("spread"), stat.get("sem")
                if not spread or not sem:
                    continue
                r = ((float(sem) / float(spread)) * TASK_NOISE.get(kind, 1.0)) ** 2
                if kind == "repeat":
                    r *= 2.0
                prior = post.get(key, 1.0)
                post[key] = prior * r / (prior + r)
            cov = _coverage(sim_available | set(TASK_FEATURES.get(kind, ())))
            h = _entropy(_tier_probabilities(mean, math.sqrt(max(score_variance(post), 1e-6)),
                                            _abstain_probability(cov)))
            if pick is None or h < pick_h:
                pick, pick_h, pick_cov, pick_post = cand, h, cov, post
        if pick is None:
            break
        rollout.append({"taskId": pick["taskId"], "kind": pick["kind"], "title": pick["title"],
                        "entropyAfter": round(pick_h, 4),
                        "coverageAfter": round(pick_cov, 3)})
        sim_entropy = pick_h
        sim_var = pick_post
        sim_available |= set(TASK_FEATURES.get(pick["kind"], ()))
        if sim_entropy < TARGET_ENTROPY:
            break

    stop = bool(best["utility"] < MIN_UTILITY or h0 < TARGET_ENTROPY)
    if stop:
        summary = (
            f"Tier decision entropy is {h0:.2f} nats and the best remaining task would "
            f"reduce it by {best['entropyReduction']:.2f} at a utility of "
            f"{best['utility']:.4f} nats/s, below the {MIN_UTILITY} stop threshold."
        )
    else:
        summary = (
            f"{best['title']} is expected to remove {best['entropyReduction']:.2f} of the "
            f"{h0:.2f} nats of tier uncertainty for {best['costSeconds']:.0f} s of recording "
            f"(utility {best['utility']:.4f} nats/s)."
        )

    return {
        "status": "ok",
        "stop": stop,
        "entropy": round(h0, 4),
        "targetEntropy": TARGET_ENTROPY,
        "minUtility": MIN_UTILITY,
        "coverage": round(coverage, 3),
        "score": round(float(mean), 1),
        "scoreSd": round(math.sqrt(max(score_variance(variances), 1e-6)), 2),
        "tierProbabilities": {k: round(v, 3)
                              for k, v in _tier_probabilities(
                                  mean, math.sqrt(max(score_variance(variances), 1e-6)),
                                  _abstain_probability(coverage)).items()},
        "next": best,
        "candidates": candidates,
        "plan": rollout,
        "summary": summary,
    }
