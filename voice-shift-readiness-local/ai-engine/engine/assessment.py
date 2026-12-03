"""
Session assembly for the structured voice assessment.

The conversational path scored each answer and then averaged dimension scores.
That is statistically loose: it lets a feature that appears in one task outvote
the same feature measured better in another, and it hides which task produced
which number.

This module instead:

1. merges every feature across the tasks that measured it, weighted by speech
   duration and recording quality;
2. corrects level and pitch for the background-noise (Lombard) confound;
3. scores once, against the personal baseline, under minimum-detectable-change
   rules;
4. propagates measurement error into an explicit score interval;
5. compares the two readings of the same sentence and reports whether the
   instrument was stable enough to be believed;
6. separates what was *observed* from what is *inferred*.
"""

from __future__ import annotations

import math

import numpy as np

from . import adaptive as adaptive_mod
from . import baseline as baseline_mod
from . import capacity as capacity_mod
from . import config, deviation as deviation_mod, fusion

CORE_CONSISTENCY_KEYS = ("articulationRateSps", "pauseRatio", "cppsDb", "f0Median")


def _weighted_median(pairs: list[tuple[float, float]]) -> float | None:
    if not pairs:
        return None
    pairs = sorted(pairs, key=lambda p: p[0])
    total = sum(w for _, w in pairs)
    if total <= 0:
        return float(np.median([v for v, _ in pairs]))
    acc = 0.0
    for v, w in pairs:
        acc += w
        if acc >= total / 2.0:
            return float(v)
    return float(pairs[-1][0])


def merge_features(tasks: list[dict]) -> dict[str, float]:
    """Weighted median per feature across tasks; quality gates the weight."""
    buckets: dict[str, list[tuple[float, float]]] = {}
    for t in tasks:
        profile = t.get("profile") or {}
        feats = profile.get("features") or {}
        quality = float((profile.get("acoustic") or {}).get("quality", {}).get("score", 0.5) or 0.5)
        speech = max(0.5, float(profile.get("speechSec") or 0.0))
        w = speech * (0.3 + 0.7 * quality)
        for k, v in feats.items():
            if isinstance(v, (int, float)):
                buckets.setdefault(k, []).append((float(v), w))
    return {k: round(float(_weighted_median(v)), 4) for k, v in buckets.items() if v}


def lombard_correction(tasks: list[dict], merged: dict, baseline: dict | None = None) -> dict:
    """
    Remove the part of loudness and pitch that the room explains.

    Voices rise with background noise at roughly 0.24-0.54 dB per dB, and F0
    rises by tens of Hz at cabin noise levels. Without this, a loud vehicle
    scores as a more alert driver. When the session itself spans enough noise
    (>=3 dB across tasks) the driver's own slope is estimated; otherwise the
    literature midpoint is used and labelled as such.
    """
    cfg = config.LOMBARD
    floors = []
    levels = []
    f0s = []
    for t in tasks:
        q = ((t.get("profile") or {}).get("acoustic") or {}).get("quality") or {}
        f = q.get("noiseFloorDb")
        if isinstance(f, (int, float)):
            floors.append(float(f))
        prof = t.get("profile") or {}
        feats = prof.get("features") or {}
        if "energyMeanDb" in feats and isinstance(f, (int, float)):
            levels.append((float(f), float(feats["energyMeanDb"])))
            if "f0Median" in feats:
                f0s.append((float(f), float(feats["f0Median"])))

    if not floors:
        return {"applied": False, "reason": "no_noise_estimate", "noiseFloorDb": None,
                "levelCorrectionDb": 0.0, "f0CorrectionSt": 0.0, "slope": None, "source": "none"}

    noise = float(np.median(floors))
    lo, hi = cfg["slope_bounds"]
    slope = cfg["level_slope_db_per_db"]
    source = "prior"
    if len(levels) >= 3 and (max(f for f, _ in levels) - min(f for f, _ in levels)) >= 3.0:
        xs = np.asarray([p[0] for p in levels], dtype=np.float64)
        ys = np.asarray([p[1] for p in levels], dtype=np.float64)
        if np.std(xs) > 1e-6:
            A = np.vstack([xs, np.ones_like(xs)]).T
            coef, *_ = np.linalg.lstsq(A, ys, rcond=None)
            cand = float(coef[0])
            if lo <= cand <= hi:
                slope = cand
                source = "measured"

    # Compare against this driver's usual room when we know it; a driver who
    # always works in a noisy depot should not be corrected every single day.
    reference = float(cfg["reference_floor_db"])
    reference_source = "constant"
    bstats = ((baseline or {}).get("features") or {}).get("noiseFloorDb") or {}
    if bstats.get("median") is not None and int(bstats.get("n") or 0) >= 3:
        reference = float(bstats["median"])
        reference_source = "personal"

    delta_noise = noise - reference
    level_corr = float(min(cfg["max_correction_db"], max(0.0, slope * delta_noise)))
    f0_corr_st = float(min(4.0, max(0.0, cfg["f0_slope_semitones_per_db"] * delta_noise)))

    corrected = dict(merged)
    if "energyMeanDb" in corrected:
        corrected["energyMeanDb"] = round(corrected["energyMeanDb"] - level_corr, 2)
    if "f0Median" in corrected and f0_corr_st > 0:
        corrected["f0Median"] = round(corrected["f0Median"] * (2.0 ** (-f0_corr_st / 12.0)), 1)

    return {
        "applied": bool(level_corr > 0.15 or f0_corr_st > 0.05),
        "noiseFloorDb": round(noise, 1),
        "levelCorrectionDb": round(level_corr, 2),
        "f0CorrectionSt": round(f0_corr_st, 2),
        "f0CorrectionHz": round(float(merged.get("f0Median") or 0.0) - float(corrected.get("f0Median") or 0.0), 1),
        "slope": round(slope, 3),
        "source": source,
        "referenceFloorDb": round(reference, 1),
        "referenceSource": reference_source,
        "features": corrected,
    }


def repeat_consistency(tasks: list[dict], baseline: dict | None) -> dict:
    """
    Same speaker, same sentence, two readings.

    If the difference between the two takes exceeds measurement error, the
    session itself is not stable enough to support a verdict — microphone
    moved, voice warming up, or the driver did not read it the same way. This
    is a self-check on the instrument, not a clinical finding.
    """
    by_id = {t.get("taskId"): t for t in tasks}
    a = by_id.get("passage")
    b = by_id.get("post")
    if not a or not b:
        return {"status": "unavailable", "pairs": [], "index": None, "note":
                "Both readings are needed to check instrument consistency."}

    fa = (a.get("profile") or {}).get("features") or {}
    fb = (b.get("profile") or {}).get("features") or {}
    stats = (baseline or {}).get("features") or {}

    keys = [k for k in ("articulationRateSps", "pauseRatio", "f0Median", "f0SemitoneRange",
                        "cppsDb", "hnrDb", "energyMeanDb", "vtcEntropy", "stmProsodyRatio")
            if isinstance(fa.get(k), (int, float)) and isinstance(fb.get(k), (int, float))]
    if not keys:
        return {"status": "unavailable", "pairs": [], "index": None,
                "note": "Neither reading produced comparable measurements."}

    pairs: list[dict] = []
    exceeded = 0
    ratios: list[float] = []
    for k in keys:
        spec = config.MEASUREMENTS.get(k, {})
        s = stats.get(k) or {}
        sem = float(s.get("sem") or baseline_mod.prior_sem(k))
        mdc = float(s.get("mdc") or config.RELIABILITY["mdc_z"] * math.sqrt(2.0) * sem)
        delta = float(fb[k]) - float(fa[k])
        over = abs(delta) > mdc
        exceeded += int(over)
        ratios.append(min(1.0, abs(delta) / mdc) if mdc > 0 else 0.0)
        pairs.append({
            "key": k,
            "label": spec.get("label", k),
            "unit": spec.get("unit", ""),
            "first": round(float(fa[k]), 3),
            "second": round(float(fb[k]), 3),
            "delta": round(delta, 3),
            "mdc": round(mdc, 3),
            "exceeded": bool(over),
            "core": k in CORE_CONSISTENCY_KEYS,
        })

    core_exceeded = sum(1 for p in pairs if p["core"] and p["exceeded"])
    index = round(max(0.0, 1.0 - float(np.mean(ratios))), 3)
    if core_exceeded >= 2 or exceeded >= max(3, len(pairs) // 2):
        status = "unstable"
    elif core_exceeded == 1 or exceeded >= 2:
        status = "borderline"
    else:
        status = "stable"

    note = {
        "stable": "Both readings agree within measurement error.",
        "borderline": "One core measure differs between the two readings; the session carries extra noise.",
        "unstable": "The same sentence produced different measurements twice; this session is not a reliable sample.",
    }[status]

    return {"status": status, "pairs": pairs, "index": index, "note": note,
            "exceeded": exceeded, "of": len(pairs)}


def replicate_error(tasks: list[dict]) -> dict:
    """
    Estimate measurement error from within-session replication.

    The baseline previously used the between-session SD as the standard error of
    measurement. That is circular: the between-session SD already contains the
    real day-to-day variation the detector is meant to find, so MDC came out at
    2.77x the total spread and almost no real change could ever clear it.

    The same sentence is read twice in one session, minutes apart, on one device.
    The difference between those two readings is dominated by measurement error
    rather than by state change, so |delta|/sqrt(2) is an estimate of the SEM for
    that feature. It is a single pair per session - noisy on its own - which is
    why the baseline aggregates it across sessions before using it.
    """
    by_id = {t.get("taskId"): t for t in tasks}
    a = (by_id.get("passage") or {}).get("profile") or {}
    b = (by_id.get("post") or {}).get("profile") or {}
    fa = a.get("features") or {}
    fb = b.get("features") or {}
    qa = float(((a.get("acoustic") or {}).get("quality") or {}).get("score") or 0.0)
    qb = float(((b.get("acoustic") or {}).get("quality") or {}).get("score") or 0.0)

    keys = [k for k in config.MEASUREMENTS
            if isinstance(fa.get(k), (int, float)) and isinstance(fb.get(k), (int, float))]
    if not keys or qa < 0.35 or qb < 0.35:
        return {"status": "unavailable", "sem": {},
                "note": "Both readings are needed, at usable quality, to estimate error."}

    # Two identical readings are not evidence of zero measurement error; they are
    # evidence that this pair carries no error information at all. Zero SEM would
    # propagate into a zero minimal detectable change, which would flag every
    # later difference as real. Those features are dropped, not set to zero.
    changed = [k for k in keys if abs(float(fb[k]) - float(fa[k])) > 1e-9]
    if len(changed) < max(3, len(keys) // 2):
        return {"status": "degenerate", "sem": {}, "pairs": 1,
                "note": ("The two readings were numerically identical, so this pair "
                         "cannot estimate measurement error.")}

    sem = {k: round(abs(float(fb[k]) - float(fa[k])) / math.sqrt(2.0), 4) for k in changed}
    return {
        "status": "ok",
        "sem": sem,
        "pairs": 1,
        "note": ("Single pair this session. Aggregated across sessions before it "
                 "replaces the literature prior."),
    }


def _fuse(dims: list[dict]) -> float | None:
    num = den = 0.0
    for d in dims:
        if d.get("score") is None:
            continue
        w = float(d.get("weight") or 0.0) * max(0.05, float(d.get("coverage") or 0.0))
        num += w * float(d["score"])
        den += w
    return (num / den) if den > 0 else None


def _tier(score: float | None) -> dict:
    if score is None:
        return {"tier": "none", "min": 0, "label": "Not assessed", "colour": "neutral",
                "summary": "Not enough usable speech to make a shift-readiness call."}
    for t in config.TIERS:
        if score >= t["min"]:
            return t
    return config.TIERS[-1]


def uncertainty(dims: list[dict], merged: dict, baseline: dict, quality: float) -> dict:
    """
    Propagate each measurement's standard error into score points.

    This is a sensitivity analysis, not a coverage guarantee: it answers "how
    much would this score move if every measurement were one SEM off?" It is
    deliberately *not* called a confidence interval in the UI, because the
    conformal machinery that would justify that needs far more calibration data
    than a seven-session baseline (Kladny et al., AI in Medicine, 2026).
    """
    base = _fuse(dims)
    if base is None:
        return {"halfWidth": None, "method": "none", "calibrated": False}

    stats = (baseline or {}).get("features") or {}
    personal = (baseline or {}).get("usable", 0) >= 2
    total_sq = 0.0
    contributors = 0
    for d in config.DIMENSIONS:
        for key, w in config.DIMENSION_MEASUREMENTS[d["key"]].items():
            if not isinstance(merged.get(key), (int, float)):
                continue
            sem = float((stats.get(key) or {}).get("sem") or baseline_mod.prior_sem(key))
            if sem <= 0:
                continue
            probe = dict(merged)
            probe[key] = float(merged[key]) + sem
            shifted = _fuse(fusion.score_dimensions(probe, baseline if personal else None, quality,
                                                    [d["key"]]))
            if shifted is None:
                continue
            total_sq += ((shifted - base) * float(d["weight"])) ** 2
            contributors += 1
    if contributors == 0:
        return {"halfWidth": None, "method": "none", "calibrated": False}

    sem_points = math.sqrt(total_sq)
    widen = 1.0 if personal else 1.6
    half = min(40.0, config.RELIABILITY["mdc_z"] * sem_points * widen)
    return {
        "halfWidth": round(half, 1),
        "low": round(max(0.0, base - half), 1),
        "high": round(min(100.0, base + half), 1),
        "semPoints": round(sem_points, 2),
        "method": "measurement-error propagation (1 SEM per feature, 95 % multiplier)",
        "calibrated": False,
        "contributors": contributors,
        "basis": "personal" if personal else "population",
    }


def assess_session(tasks: list[dict], driver: dict | None = None, baseline: dict | None = None,
                   mode: str = "protocol") -> dict:
    """
    tasks: [{taskId, profile, ...}] in protocol order. Missing tasks are simply
    absent; the verdict reports what is missing rather than assuming it.

    mode="conversation" scores answered turns with the same measurement merge,
    Lombard correction, dimension scoring and uncertainty propagation, but with
    the conversation's own evidence gate, no repeated-sentence check (a
    conversation has no second reading of one sentence), no capacity model (the
    ladder was not run) and no task planner. That is the point: the two paths
    should not silently use each other's assumptions.
    """
    conversation = mode == "conversation"
    driver = driver or {}
    baseline = baseline or {}
    scored = [t for t in tasks if (t.get("profile") or {}).get("features")]

    merged = merge_features(scored)
    lombard = lombard_correction(scored, merged, baseline)
    corrected = lombard.get("features") or merged

    qualities = [float(((t.get("profile") or {}).get("acoustic") or {}).get("quality", {}).get("score", 0.0) or 0.0)
                 for t in scored]
    quality = float(np.mean(qualities)) if qualities else 0.0
    speech_seconds = sum(float((t.get("profile") or {}).get("speechSec") or 0.0) for t in scored)

    dims = fusion.score_dimensions(corrected, baseline, quality)
    unc = uncertainty(dims, corrected, baseline, quality)
    joint = _joint_pattern(corrected, baseline, quality)
    if conversation:
        repeat = {"status": "unavailable", "of": 0, "exceeded": 0,
                  "note": "A conversation has no second reading of one fixed sentence, "
                          "so the repeated-sentence self-check does not run."}
        plan = {"status": "not_applicable",
                "summary": "Task planning applies to the ten-task protocol, not to a conversation."}
        errors = {"status": "unavailable", "sem": {}}
        capacity = {"status": "not_attempted",
                    "summary": "The paced ladder is a task-protocol measurement and was not run "
                               "in this conversation. Nothing is inferred in its absence."}
    else:
        repeat = repeat_consistency(scored, baseline)
        plan = _next_task(corrected, baseline, quality, scored)
        errors = replicate_error(scored)
        try:
            capacity = capacity_mod.build(scored)
        except Exception as exc:  # noqa: BLE001 - a research layer must not break a report
            capacity = {"status": "error", "summary": f"Capacity model failed ({type(exc).__name__})."}

    score = _fuse(dims)
    coverage_num = coverage_den = 0.0
    for d in config.DIMENSIONS:
        slot = next(x for x in dims if x["key"] == d["key"]) if any(x["key"] == d["key"] for x in dims) else None
        cov = float(slot["coverage"]) if slot else 0.0
        coverage_num += d["weight"] * cov
        coverage_den += d["weight"]
    coverage = coverage_num / coverage_den if coverage_den else 0.0

    scores = [d["score"] for d in dims if d["score"] is not None]
    dispersion = float(np.std(scores)) if len(scores) >= 2 else 25.0
    agreement = max(0.0, 1.0 - min(0.6, dispersion / 70.0))

    gate = config.SESSION_GATE
    insufficient: list[str] = []
    if conversation:
        need_turns = int(gate["conversation_min_turns"])
        need_speech = float(gate["conversation_min_speech_seconds"])
        need_coverage = float(gate["conversation_min_coverage"])
        unit = "answered turn(s)"
    else:
        need_turns = int(gate["min_tasks"])
        need_speech = float(gate["min_speech_seconds"])
        need_coverage = float(gate["min_coverage"])
        unit = "completed task(s)"
    if len(scored) < need_turns:
        insufficient.append(f"{need_turns - len(scored)} more {unit}")
    if speech_seconds < need_speech:
        insufficient.append(f"{need_speech - speech_seconds:.0f}s more speech")
    if coverage < need_coverage:
        insufficient.append("usable microphone levels on more answers" if conversation
                           else "usable microphone levels on more tasks")
    if not conversation and repeat.get("status") == "unstable":
        insufficient.append("a stable reading of the repeated sentence")

    status = "insufficient_evidence" if insufficient else "assessed"
    tier = _tier(score if status == "assessed" else None)

    # Confidence stays a heuristic index of evidence sufficiency. It is not a
    # probability and is never presented as one.
    confidence = 0.0 if score is None else max(
        0.0, min(1.0, coverage * (max(0.05, quality) ** 0.5) * agreement))

    tier_low = _tier(unc.get("low"))["tier"] if unc.get("low") is not None else None
    tier_high = _tier(unc.get("high"))["tier"] if unc.get("high") is not None else None
    uncertain_tier = bool(tier_low and tier_high and tier_low != tier_high)

    findings = _findings(corrected, baseline, lombard, repeat, merged, scored)
    findings.extend(_joint_findings(joint))
    findings.extend(_capacity_findings(capacity))
    flags = sorted({f for t in scored for f in ((t.get("profile") or {}).get("flags") or [])})
    if lombard.get("applied"):
        flags.append("lombard_corrected")
    if not conversation and repeat.get("status") == "unstable":
        flags.append("repeat_inconsistent")
    if conversation:
        flags.append("conversation_mode")
    if joint.get("pattern") in ("off_manifold", "subthreshold_joint", "joint_shift",
                                "distributed_shift"):
        flags.append("joint_pattern")
    if joint.get("pattern") == "discordant":
        flags.append("measurement_conflict")
    if capacity.get("status") == "partial":
        flags.append("capacity_partial")
    if (capacity.get("channel") or {}).get("status") in ("weak", "excess"):
        flags.append("channel_unstable")
    if (capacity.get("continuation") or {}).get("status") == "model_rejected":
        flags.append("timing_model_rejected")

    return {
        "status": status,
        # A fused score exists whenever any dimension scored, but publishing it
        # while evidence is insufficient would be exactly the fabricated
        # certainty this product is meant to avoid.
        "score": round(score, 1) if (score is not None and status == "assessed") else None,
        "tier": tier,
        "confidence": round(confidence, 3),
        "confidenceKind": "heuristic",
        "uncertainty": unc,
        "uncertainTier": uncertain_tier,
        "coverage": round(coverage, 3),
        "quality": round(quality, 3),
        "agreement": round(agreement, 3),
        "dispersion": round(dispersion, 1),
        "dimensions": dims,
        "features": {k: round(float(v), 4) for k, v in corrected.items()},
        "rawFeatures": {k: round(float(v), 4) for k, v in merged.items()},
        "baselineComparison": baseline_mod.compare(corrected, baseline),
        "lombard": {k: v for k, v in lombard.items() if k != "features"},
        "repeat": repeat,
        "deviation": joint,
        "adaptive": plan,
        "capacity": capacity,
        "errorModel": errors,
        "speechSeconds": round(speech_seconds, 1),
        "taskCount": len(scored),
        "mode": mode,
        "tasks": [{
            "taskId": t.get("taskId"),
            "kind": (t.get("profile") or {}).get("kind"),
            "speechSec": (t.get("profile") or {}).get("speechSec"),
            "quality": round(float(((t.get("profile") or {}).get("acoustic") or {})
                                   .get("quality", {}).get("score", 0.0) or 0.0), 3),
        } for t in scored],
        "insufficient": insufficient,
        "flags": flags,
        "findings": findings,
        "baselineBasis": "personal" if baseline.get("usable", 0) >= 2 else "population",
        "baselineSessions": int(baseline.get("usable") or 0),
        "recommendations": _recommendations(tier, dims, flags, insufficient),
        "limits": _limits(baseline, repeat),
    }


def _findings(corrected, baseline, lombard, repeat, raw, tasks) -> list[dict]:
    """
    Observed measurements first, interpretations second, each labelled.

    The product must never present an inference as a measurement, so every
    entry declares which it is and what produced it.
    """
    out: list[dict] = []
    comp = baseline_mod.compare(corrected, baseline)

    ordered = sorted(
        [c for c in comp.values() if c["changed"]],
        key=lambda c: abs(c["deltaSem"]), reverse=True,
    )
    for c in ordered[:4]:
        up = c["direction"] == "up"
        out.append({
            "kind": "observed",
            "text": f"changed by {c['delta']:+g} against your history "
                    f"({abs(c['deltaSem']):.1f}× measurement error, MDC {c['mdc']:g})",
            "key": None,
            "tone": "watch" if not up else "note",
        })
    has_personal = bool((baseline or {}).get("features")) if isinstance(baseline, dict) else False
    if not has_personal:
        out.append({"kind": "limitation",
                    "text": "No usable history yet, so nothing here is compared with your own "
                            "baseline; this score uses population reference bands only.",
                    "key": None, "tone": "note"})
    elif not ordered:
        out.append({"kind": "observed",
                    "text": "No measurement moved beyond its minimum detectable change "
                            "against your own history.",
                    "key": None, "tone": "ok"})

    # The salient raw values are always reported, so the driver (and anyone
    # auditing the result) can see what the score was computed from.
    salient = [
        ("speechRateSps", "speech rate"),
        ("ddkRateSps", "pa-ta-ka rate"),
        ("f0Median", "median pitch"),
        ("hnrDb", "harmonics-to-noise"),
        ("jitterPct", "cycle jitter"),
        ("shimmerPct", "cycle shimmer"),
        ("pauseRatio", "pause share of reading"),
        ("mptSec", "longest sustained phonation"),
    ]
    shown = 0
    for key, name in salient:
        if shown >= 4:
            break
        val = corrected.get(key)
        if not isinstance(val, (int, float)):
            val = raw.get(key)
        if not isinstance(val, (int, float)):
            continue
        spec = config.MEASUREMENTS.get(key) or {}
        unit = str(spec.get("unit") or "")
        digits = 0 if abs(val) >= 100 else 2
        out.append({"kind": "observed",
                    "text": f"{name} {val:.{digits}f}{(' ' + unit) if unit else ''}",
                    "key": key, "tone": "ok"})
        shown += 1

    if repeat.get("status") in ("stable", "borderline", "unstable") and repeat.get("of"):
        out.append({"kind": "observed",
                    "text": f"the two readings of the fixed sentence agreed on "
                            f"{int(repeat['of']) - int(repeat.get('exceeded') or 0)} of "
                            f"{int(repeat['of'])} measures within measurement error",
                    "key": None, "tone": "ok" if repeat["status"] == "stable" else "note"})

    if lombard.get("applied"):
        out.append({
            "kind": "correction",
            "text": f"level adjusted {lombard['levelCorrectionDb']:+.1f} dB and pitch "
                    f"{lombard['f0CorrectionSt']:+.1f} st for a {lombard['noiseFloorDb']:.0f} dB "
                    f"noise floor ({lombard['source']} slope)",
            "key": None, "tone": "note",
        })
    if repeat.get("status") in ("unstable", "borderline"):
        out.append({"kind": "reliability", "text": repeat.get("note", ""), "key": None,
                    "tone": "watch" if repeat["status"] == "unstable" else "note"})

    # Only a held vowel can support cycle perturbation. A conversation never
    # requests one, so its absence there is expected and must not be reported as
    # a withheld measurement — that would imply the take failed when no such take
    # was ever asked for.
    had_vowel = any(((t.get("profile") or {}).get("kind") == "vowel") for t in tasks)
    if had_vowel and "jitterPct" not in raw:
        out.append({"kind": "limitation",
                    "text": "Cycle-level jitter/shimmer withheld: the vowel recording was not "
                            "periodic enough to measure perturbation honestly.",
                    "key": "jitterPct", "tone": "note"})
    return out


def _recommendations(tier: dict, dims: list[dict], flags: list[str], insufficient: list[str]) -> list[dict]:
    out: list[dict] = []
    if insufficient:
        out.append({"action": "repeat", "label": "Repeat the assessment",
                    "detail": "Missing: " + "; ".join(insufficient) + "."})
        return out

    t = tier.get("tier")
    if t == "green":
        out.append({"action": "cleared", "label": "Cleared for dispatch",
                    "detail": "No measurement moved beyond its detectable-change threshold."})
    elif t == "amber":
        out.append({"action": "advisory", "label": "Short recovery before highway work",
                    "detail": "Water, daylight and ten minutes, then reassess if the driver still sounds flat."})
    elif t == "red":
        out.append({"action": "review", "label": "Second check-in before dispatch",
                    "detail": "Escalate to the duty manager if a second check-in reproduces this pattern."})

    scored = sorted([d for d in dims if d["score"] is not None], key=lambda d: d["score"])
    for d in scored[:2]:
        if d["score"] >= 80:
            continue
        out.append({"action": d["key"],
                    "label": f"{d['label']} below this driver's normal",
                    "detail": f"Scored {d['score']:.0f}/100 with {int(d['coverage'] * 100)}% evidence coverage."})

    if "repeat_inconsistent" in flags:
        out.append({"action": "environment", "label": "Repeat in a steadier position",
                    "detail": "The two reads of the same sentence disagreed; microphone movement or "
                              "voice warm-up is the likely cause."})
    return out


def _limits(baseline: dict, repeat: dict) -> list[str]:
    out = [
        "Scores are relative to this driver's own measurements, not to a clinical norm.",
        "Readiness is inferred from acoustic change; fatigue is not directly measured.",
    ]
    n = int(baseline.get("usable") or 0)
    if n < config.RELIABILITY["min_sessions_for_empirical"]:
        out.append(f"Measurement error is a literature prior until {config.RELIABILITY['min_sessions_for_empirical']} "
                   f"sessions are archived ({n} so far).")
    if baseline.get("usable", 0) < 2:
        out.append("No personal baseline yet: this session uses population reference bands and is capped accordingly.")
    if repeat.get("status") == "unavailable":
        out.append("The repeated-sentence check did not run.")
    return out


# ------------------------------------------------------------ joint pattern layer
def _joint_pattern(corrected: dict, baseline: dict | None, quality: float) -> dict:
    """Multivariate personal deviation. Never changes the score, only the report."""
    if not (baseline or {}).get("deviation"):
        return {"status": "unavailable", "pattern": "unavailable",
                "summary": "A joint pattern model is fitted once the driver has four sessions."}
    try:
        return deviation_mod.score(corrected, baseline, quality)
    except Exception as exc:  # noqa: BLE001 - a research layer must not break a report
        return {"status": "error", "pattern": "unavailable",
                "summary": f"Joint pattern model could not be evaluated ({type(exc).__name__})."}


def _next_task(corrected: dict, baseline: dict | None, quality: float,
               scored: list[dict]) -> dict:
    """Expected-information-gain task selection. Advisory: the protocol still runs."""
    try:
        return adaptive_mod.plan(corrected, baseline, quality,
                                 completed=[t.get("taskId") for t in scored])
    except Exception as exc:  # noqa: BLE001
        return {"status": "error", "stop": False, "entropy": None, "candidates": [],
                "summary": f"Adaptive planning unavailable ({type(exc).__name__})."}


def _capacity_findings(cap: dict) -> list[dict]:
    """Capacity results, each tagged by how much evidence stands behind it."""
    if cap.get("status") not in ("ok", "partial"):
        return []
    out: list[dict] = []
    tol = cap.get("tolerance") or {}
    if tol.get("rStar") is not None:
        out.append({
            "kind": "observed",
            "text": (f"held the paced rhythm up to {tol['rStar']} syllables/s "
                     f"({'lower bound' if tol.get('censored') == 'high' else 'tolerance curve'})"),
            "key": None, "tone": "ok" if tol.get("status") == "ok" else "note",
        })
    peak = cap.get("peak") or {}
    if peak.get("rateSps"):
        out.append({"kind": "observed",
                    "text": f"all-out peak {peak['rateSps']} syllables/s",
                    "key": None, "tone": "ok"})
    reserve = (cap.get("reserve") or {}).get("ratio")
    if reserve:
        out.append({"kind": "interpretation",
                    "text": (f"peak was {reserve}x the tolerated pace, i.e. the ladder did not "
                             f"reach your limit" if reserve >= 1.3 else
                             f"peak was only {reserve}x the tolerated pace, i.e. little reserve "
                             f"above the last step you held"),
                    "key": None, "tone": "note"})
    wk = cap.get("continuation") or {}
    if wk.get("status") == "ok":
        out.append({"kind": "interpretation",
                    "text": (f"self-paced timing split into {wk['sigmaTMs']:.0f} ms central "
                             f"and {wk['sigmaMMs']:.0f} ms motor variability"),
                    "key": None, "tone": "note"})
    if (cap.get("channel") or {}).get("status") in ("weak", "excess"):
        out.append({"kind": "reliability", "text": cap["channel"]["note"],
                    "key": None, "tone": "watch"})
    out.append({"kind": "limitation",
                "text": ("Capacity is a voice-motor measurement, not a validated readiness "
                         "test: no study links it to driving outcomes."),
                "key": None, "tone": "note"})
    return out


def _joint_findings(joint: dict) -> list[dict]:
    if joint.get("status") != "ok":
        return []
    out: list[dict] = []
    pattern = joint.get("pattern")
    if pattern != "within_range":
        out.append({
            "kind": "interpretation" if pattern != "discordant" else "reliability",
            "text": joint.get("summary", ""),
            "key": None,
            "tone": "watch" if pattern in ("off_manifold", "subthreshold_joint",
                                           "joint_shift", "discordant") else "note",
        })
    top = [c for c in joint.get("contributions", []) if c.get("share", 0) >= 0.15][:2]
    if top:
        parts = ", ".join(f"{c['label'].lower()} {int(round(c['share'] * 100))}%" for c in top)
        out.append({
            "kind": "interpretation",
            "text": f"the joint distance is carried mainly by {parts} "
                    f"(D-squared {joint['d2']} against a personal threshold of {joint['threshold']})",
            "key": None, "tone": "note",
        })
    if not joint.get("calibrated"):
        out.append({
            "kind": "limitation",
            "text": f"the joint threshold is the largest deviation seen in "
                    f"{joint.get('sessions')} sessions, so its resolution is about "
                    f"1 in {int(1 / max(joint.get('resolution') or 0.1, 1e-6))}",
            "key": None, "tone": "note",
        })
    return out
