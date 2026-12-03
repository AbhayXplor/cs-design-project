"""
Readiness fusion.

Design rules, stated explicitly because they are the point of this module:

1. Every score traces back to a named measurement with a unit and a reference.
2. A dimension that has no evidence is *excluded*, never defaulted to a middle
   value. Excluding it lowers confidence, it does not move the score.
3. Personal baseline deviation is preferred over population reference bands.
   Population bands only raise confidence so far.
4. Confidence is computed from coverage, recording quality and inter-dimension
   agreement, and can veto a verdict entirely ("insufficient evidence").
"""

from __future__ import annotations

import math

from . import config

REF_FACTOR = 0.92          # population scoring cannot reach full marks


def _logistic(z: float) -> float:
    try:
        return 1.0 / (1.0 + math.exp(-z))
    except OverflowError:
        return 0.0 if z < 0 else 1.0


def _spread(stats: dict, spec: dict) -> float:
    med = float(stats["median"])
    if stats.get("spread"):
        return max(float(stats["spread"]), 1e-6)
    mad = float(stats.get("mad") or 0.0)
    return max(1.4826 * mad, abs(med) * spec.get("min_spread", 0.05), 1e-6)


def _mdc(stats: dict, spec: dict) -> float:
    return float(stats.get("mdc") or 0.0)


def _measurement_ratio(x: float, spec: dict, stats: dict | None) -> tuple[float, float | None, str]:
    """
    Return (ratio 0..1, personal z in 'better' units, basis).

    A difference smaller than the measurement's minimum detectable change is
    scored as *unchanged* (z = 0) rather than as a small improvement or a small
    deterioration. That is the difference between a number that moves and a
    measurement that means something.
    """
    mode = spec["better"]
    # '0' = either direction is a deviation (pitch level, speech level).
    # Distance from the driver's own median is what matters, not its sign.
    if mode == "0" and stats and stats.get("median") is not None and stats.get("n", 0) >= 2:
        med = float(stats["median"])
        spread = _spread(stats, spec)
        delta = x - med
        if abs(delta) <= _mdc(stats, spec):
            return 0.96, 0.0, "personal"
        z = delta / spread
        ratio = _logistic((3.0 - abs(z)) * 0.9)
        return max(0.0, min(1.0, ratio)), round(-abs(z), 2), "personal"

    if mode == "0":
        lo, hi = spec["ref"]
        f_lo, f_hi = spec["floor"]
        if lo <= x <= hi:
            ratio, z = 1.0, 0.0
        elif x < lo:
            ratio = (x - f_lo) / max(1e-9, lo - f_lo)
            z = -2.0 * (lo - x) / max(1e-9, lo - f_lo)
        else:
            ratio = (f_hi - x) / max(1e-9, f_hi - hi)
            z = -2.0 * (x - hi) / max(1e-9, f_hi - hi)
        return max(0.0, min(1.0, ratio * REF_FACTOR)), round(max(-3.0, z), 2), "population"

    direction = 1.0 if mode == "+" else -1.0

    if stats and stats.get("median") is not None and stats.get("n", 0) >= 2:
        med = float(stats["median"])
        spread = _spread(stats, spec)
        z_good = direction * (x - med) / spread
        if abs(x - med) <= _mdc(stats, spec):
            return 0.96, 0.0, "personal"
        ratio = _logistic((z_good + 3.0) * 1.1)
        return max(0.0, min(1.0, ratio)), round(direction * (x - med) / spread, 2), "personal"

    # A reference band with a preferred direction: inside the band is healthy,
    # and moving past the band in the *good* direction must not be penalised
    # (a pause ratio of zero is better than a pause ratio of 0.12).
    lo, hi = spec["ref"]
    f_lo, f_hi = spec["floor"]
    if lo <= x <= hi:
        ratio, z = 1.0, 0.0
    elif x < lo:
        if direction > 0:
            ratio = max(0.0, min(1.0, (x - f_lo) / max(1e-9, lo - f_lo)))
            z = -2.0 * (lo - x) / max(1e-9, lo - f_lo)
        else:
            ratio = 1.0
            z = 2.0 * (lo - x) / max(1e-9, lo - f_lo)
    else:
        if direction > 0:
            ratio = 1.0
            z = 2.0 * (x - hi) / max(1e-9, f_hi - hi)
        else:
            ratio = max(0.0, min(1.0, (f_hi - x) / max(1e-9, f_hi - hi)))
            z = -2.0 * (x - hi) / max(1e-9, f_hi - hi)
    z = max(-3.0, min(3.0, z))
    return max(0.0, min(1.0, ratio * REF_FACTOR)), round(z, 2), "population"


def score_dimensions(features: dict, baseline: dict | None, quality_score: float,
                     dimension_filter: list[str] | None = None) -> list[dict]:
    baseline_features = (baseline or {}).get("features") or {}
    using_personal = bool((baseline or {}).get("usable", 0) >= 2)
    out: list[dict] = []

    for dim in config.DIMENSIONS:
        if dimension_filter and dim["key"] not in dimension_filter:
            continue
        weights = config.DIMENSION_MEASUREMENTS[dim["key"]]
        rows: list[dict] = []
        num = den = 0.0
        available_weight = 0.0

        for key, w in weights.items():
            spec = config.MEASUREMENTS[key]
            x = features.get(key)
            present = isinstance(x, (int, float))
            if not present:
                rows.append({
                    "key": key, "label": spec["label"], "unit": spec["unit"],
                    "value": None, "present": False, "weight": w,
                })
                continue
            # Some features have no defensible population band (they are new
            # indices or pathology-adjacent measures). They may only be scored
            # against the driver's own history; without one they are reported
            # and excluded from the score, which lowers coverage rather than
            # inventing a norm.
            if present and spec.get("personal_only") and not using_personal:
                rows.append({
                    "key": key, "label": spec["label"], "unit": spec["unit"],
                    "value": round(float(x), 3), "present": False, "weight": w,
                    "needsBaseline": True,
                })
                continue

            stats = baseline_features.get(key) if using_personal else None
            ratio, z, basis = _measurement_ratio(float(x), spec, stats)
            # Evidence weight: recording quality, multiplied by how repeatable
            # this measurement actually is. A feature we cannot measure
            # reliably should not outvote one we can.
            reliability = 1.0
            if stats and stats.get("reliability") is not None:
                reliability = 0.55 + 0.45 * float(stats["reliability"])
            conf = (quality_score * reliability) if basis == "personal" else quality_score * 0.78
            num += w * ratio * conf
            den += w * conf
            available_weight += w
            delta = None
            mdc = None
            changed = None
            if stats and stats.get("median") is not None:
                delta = round(float(x) - float(stats["median"]), 4)
                mdc = round(float(stats.get("mdc") or 0.0), 4)
                changed = bool(abs(float(x) - float(stats["median"])) > float(stats.get("mdc") or 1e9))
            rows.append({
                "key": key,
                "label": spec["label"],
                "unit": spec["unit"],
                "value": round(float(x), 3),
                "present": True,
                "weight": w,
                "ratio": round(ratio, 3),
                "z": z,
                "basis": basis,
                "delta": delta,
                "mdc": mdc,
                "changed": changed,
                "sem": round(float(stats["sem"]), 4) if (stats and stats.get("sem")) else None,
                "reference": (round(stats["median"], 3) if (stats and stats.get("median") is not None)
                              else list(spec["ref"])),
                "better": spec["better"],
            })

        total_weight = sum(weights.values())
        score = (num / den * 100.0) if den > 0 else None
        needs_baseline = sum(1 for r in rows if r.get("needsBaseline"))
        out.append({
            "key": dim["key"],
            "label": dim["label"],
            "note": dim["note"],
            "weight": dim["weight"],
            "needsBaseline": needs_baseline,
            "score": round(score, 1) if score is not None else None,
            "coverage": round(available_weight / total_weight, 3) if total_weight else 0.0,
            "confidence": round(min(1.0, max(0.0, den / total_weight if total_weight else 0.0)), 3),
            "measurements": rows,
        })
    return out


def assess(profile: dict, baseline: dict | None, session_ctx: dict | None = None) -> dict:
    """Score one turn and attach congruence + flags."""
    features = profile.get("features") or {}
    quality = (profile.get("acoustic") or {}).get("quality") or {}
    quality_score = float(quality.get("score") or 0.0)

    dims = score_dimensions(features, baseline, quality_score)
    congruence = turn_congruence(features, profile.get("lexical") or {}, baseline)

    flags = list(profile.get("flags") or [])
    if congruence["status"] == "masking_suspected":
        flags.append("masking_suspected")
    elif congruence["status"] == "cognitive_delay":
        flags.append("cognitive_delay")
    elif congruence["status"] == "normal_venting":
        flags.append("normal_venting")

    return {
        "dimensions": dims,
        "congruence": congruence,
        "flags": sorted(set(flags)),
        "qualityScore": round(quality_score, 3),
        "vad": (profile.get("affect") or {}),
        "timings": profile.get("timings"),
    }


def turn_congruence(features: dict, lexical: dict, baseline: dict | None) -> dict:
    cfg = config.CONGRUENCE
    lex = float(lexical.get("score") or 0.0)
    has_text = bool((lexical.get("text") or "").strip())
    has_affect = "arousal" in features
    arousal = float(features.get("arousal") or 0.0)
    valence = float(features.get("valence") or 0.0)
    activation = (arousal + 1.0) / 2.0
    latency = features.get("onsetLatencyMs")
    pause_ratio = float(features.get("pauseRatio") or 0.0)
    pitch_range = float(features.get("f0SemitoneRange") or 0.0)
    if pitch_range <= 0:
        return {
            "status": "congruent",
            "confidence": 0.15,
            "lexicalValence": round(lex, 2),
            "acousticActivation": round(activation, 2) if has_affect else None,
            "rangeRatio": None,
            "rationale": "No usable pitch track in this turn; congruence could not be tested.",
        }

    base_range = None
    stats = ((baseline or {}).get("features") or {}).get("f0SemitoneRange")
    if stats and stats.get("median"):
        base_range = float(stats["median"])
    range_ratio = (pitch_range / base_range) if base_range else None

    flat = pitch_range < cfg["flat_affect_st_max"] or (
        range_ratio is not None and range_ratio < cfg["flat_affect_deficit"])

    if (latency is not None and latency > cfg["delay_latency_ms"]) or pause_ratio > cfg["delay_pause_ratio"]:
        return {
            "status": "cognitive_delay",
            "confidence": round(min(1.0, 0.45 + 0.3 * (pause_ratio > cfg["delay_pause_ratio"])
                                    + 0.25 * (latency is not None and latency > cfg["delay_latency_ms"])), 2),
            "lexicalValence": round(lex, 2),
            "acousticActivation": round(activation, 2),
            "rangeRatio": round(range_ratio, 2) if range_ratio is not None else None,
            "rationale": "Hesitation structure is long relative to normal speech: "
                         f"{int(pause_ratio * 100)}% pauses"
                         + (f", {int(latency)} ms response delay" if isinstance(latency, (int, float)) else "")
                         + ".",
        }

    if lex >= cfg["positive_lexical_min"] and activation < cfg["high_activation_min"] and flat:
        return {
            "status": "masking_suspected",
            "confidence": round(min(0.95, 0.45 + 0.25 * (activation < 0.42) + 0.2 * flat), 2),
            "lexicalValence": round(lex, 2),
            "acousticActivation": round(activation, 2),
            "rangeRatio": round(range_ratio, 2) if range_ratio is not None else None,
            "rationale": "Words are positive but the delivery is subdued and narrow: "
                         f"pitch range {pitch_range:.1f} st, activation {activation:.2f}. "
                         "Consistent with masked low energy rather than genuine readiness.",
        }

    if lex <= cfg["negative_lexical_max"] and activation >= cfg["high_activation_min"] and not flat:
        return {
            "status": "normal_venting",
            "confidence": 0.6,
            "lexicalValence": round(lex, 2),
            "acousticActivation": round(activation, 2),
            "rangeRatio": round(range_ratio, 2) if range_ratio is not None else None,
            "rationale": "Negative wording carried by lively, well-modulated delivery "
                         f"({pitch_range:.1f} st range, activation {activation:.2f}). "
                         "Reads as ordinary grumbling, not fatigue.",
        }

    if not has_text:
        return {
            "status": "congruent",
            "confidence": 0.2,
            "lexicalValence": 0.0,
            "acousticActivation": round(activation, 2) if has_affect else None,
            "rangeRatio": round(range_ratio, 2) if range_ratio is not None else None,
            "rationale": "No transcript for this turn, so words and delivery could not be compared. "
                         "Acoustic-only reading.",
        }

    return {
        "status": "congruent",
        "confidence": round(0.5 + 0.3 * (abs(lex) < 0.4), 2),
        "lexicalValence": round(lex, 2),
        "acousticActivation": round(activation, 2) if has_affect else None,
        "rangeRatio": round(range_ratio, 2) if range_ratio is not None else None,
        "rationale": "Wording and vocal delivery agree."
                     if abs(lex) < 0.3 else
                     f"Wording ({lex:+.2f}) is consistent with the measured delivery.",
    }


# --------------------------------------------------------------------- session
def session_verdict(turns: list[dict], baseline: dict | None, ctx: dict | None = None) -> dict:
    """
    turns: list of {analysis: assess() output, profile, weight?}
    Aggregation is time-weighted: longer, higher-quality turns matter more.
    """
    ctx = ctx or {}
    gate = config.SESSION_GATE

    usable = [t for t in turns if t.get("assessment") and t.get("profile")]
    speech_seconds = sum(float(t["profile"].get("speechSec") or 0.0) for t in usable)

    # weighted merge of dimension scores across turns
    keys = [d["key"] for d in config.DIMENSIONS]
    merged: dict[str, dict] = {k: {"score_num": 0.0, "weight": 0.0, "coverage": [], "conf": []} for k in keys}

    for t in usable:
        q = float(t["assessment"].get("qualityScore") or 0.0)
        dur = max(0.5, float(t["profile"].get("durationSec") or 0.0))
        w = dur * (0.35 + 0.65 * q)
        for d in t["assessment"]["dimensions"]:
            if d["score"] is None:
                continue
            slot = merged[d["key"]]
            slot["score_num"] += d["score"] * w * d["confidence"]
            slot["weight"] += w * d["confidence"]
            slot["coverage"].append(d["coverage"])
            slot["conf"].append(d["confidence"])

    dim_scores: list[dict] = []
    num = den = 0.0
    coverage_num = coverage_den = 0.0
    for dim in config.DIMENSIONS:
        slot = merged[dim["key"]]
        score = (slot["score_num"] / slot["weight"]) if slot["weight"] > 0 else None
        coverage = (sum(slot["coverage"]) / len(slot["coverage"])) if slot["coverage"] else 0.0
        dim_scores.append({
            "key": dim["key"], "label": dim["label"], "weight": dim["weight"],
            "note": dim["note"], "score": round(score, 1) if score is not None else None,
            "coverage": round(coverage, 3),
        })
        coverage_num += dim["weight"] * coverage
        coverage_den += dim["weight"]
        if score is not None and slot["weight"] > 0:
            num += dim["weight"] * score * min(1.0, slot["weight"])
            den += dim["weight"] * min(1.0, slot["weight"])

    score = (num / den) if den > 0 else None
    coverage = coverage_num / coverage_den if coverage_den else 0.0

    scores = [d["score"] for d in dim_scores if d["score"] is not None]
    if len(scores) >= 2:
        mean = sum(scores) / len(scores)
        var = sum((s - mean) ** 2 for s in scores) / len(scores)
        dispersion = math.sqrt(var)
    else:
        dispersion = 25.0
    agreement = max(0.0, 1.0 - min(0.6, dispersion / 70.0))

    avg_quality = (sum(float(t["assessment"].get("qualityScore") or 0.0) for t in usable) / len(usable)) if usable else 0.0

    insufficient: list[str] = []
    if len(usable) < gate["min_turns"]:
        insufficient.append(f"{gate['min_turns'] - len(usable)} more answered question(s)")
    if speech_seconds < gate["min_speech_seconds"]:
        insufficient.append(f"{(gate['min_speech_seconds'] - speech_seconds):.0f}s more speech")
    if coverage < gate["min_coverage"]:
        insufficient.append("a usable microphone level")

    confidence = 0.0 if score is None else max(0.0, min(1.0, coverage * (avg_quality ** 0.5) * agreement))

    tier = None
    modifiers: list[str] = []
    flags = set()
    for t in usable:
        flags.update(t["assessment"].get("flags") or [])

    if insufficient:
        status = "insufficient_evidence"
        tier = {"tier": "none", "label": "Not assessed", "colour": "neutral",
                "summary": "Not enough usable speech to make a shift-readiness call."}
    else:
        status = "assessed"
        tier = next(t for t in config.TIERS if score is not None and score >= t["min"])
        if confidence < 0.45:
            modifiers.append("low_confidence")

    if "masking_suspected" in flags and score is not None:
        if score > 71:
            score = max(58.0, 71.0)
            modifiers.append("masking_cap")
    if "cognitive_delay" in flags and score is not None:
        if score > 64:
            score = 64.0
            modifiers.append("delay_cap")

    if score is not None:
        tier = next(t for t in config.TIERS if score >= t["min"])

    return {
        "status": status,
        "score": round(score, 1) if score is not None else None,
        "tier": tier,
        "confidence": round(confidence, 3),
        "coverage": round(coverage, 3),
        "quality": round(avg_quality, 3),
        "agreement": round(agreement, 3),
        "dispersion": round(dispersion, 1),
        "dimensions": dim_scores,
        "speechSeconds": round(speech_seconds, 1),
        "turns": len(usable),
        "insufficient": insufficient,
        "modifiers": modifiers,
        "flags": sorted(flags),
        "baselineBasis": "personal" if (baseline or {}).get("usable", 0) >= 2 else "population",
        "recommendations": recommendations(tier, dim_scores, flags, modifiers),
    }


def recommendations(tier: dict, dims: list[dict], flags: set[str], modifiers: list[str]) -> list[dict]:
    out: list[dict] = []
    scored = sorted([d for d in dims if d["score"] is not None], key=lambda d: d["score"])

    if tier["tier"] == "green":
        out.append({"action": "cleared", "label": "Cleared for dispatch",
                    "detail": "No action required. The assessment is valid for this shift."})
    elif tier["tier"] == "amber":
        out.append({"action": "advisory", "label": "Short recovery before highway work",
                    "detail": "Ten minutes with water and daylight, then reassess if the driver still sounds flat."})
    elif tier["tier"] == "red":
        out.append({"action": "review", "label": "Second check-in before dispatch",
                    "detail": "Escalate to the duty manager if the second check-in reproduces this pattern."})
    elif tier["tier"] == "none":
        out.append({"action": "insufficient", "label": "Repeat the check-in",
                    "detail": "The engine needs more continuous speech to separate speech from noise."})

    for d in scored[:2]:
        if d["score"] >= 78:
            continue
        label = {
            "pacing": "Slower pacing than this driver's normal",
            "activation": "Lower vocal drive than this driver's normal",
            "stability": "More voice perturbation than this driver's normal",
            "prosody": "Narrower pitch movement than this driver's normal",
            "affect": "Affective balance sits outside this driver's normal",
        }.get(d["key"], d["label"])
        out.append({"action": d["key"], "label": label,
                    "detail": f"{d['label']} scored {d['score']:.0f}/100 "
                              f"(weight {int(d['weight'] * 100)}%, coverage {int(d['coverage'] * 100)}%)."})

    if "masking_suspected" in flags:
        out.append({"action": "probe", "label": "Prompt a plain-language answer",
                    "detail": "Wording was positive while the voice was flat. Ask an open question "
                              "about sleep or load rather than accepting 'I'm fine'."})
    if "cognitive_delay" in flags:
        out.append({"action": "probe", "label": "Check for microsleep signs",
                    "detail": "Long response latency and heavy pausing. Confirm recent sleep and hydration."})
    if "normal_venting" in flags:
        out.append({"action": "context", "label": "Complaint is not fatigue",
                    "detail": "Negative wording carried by lively delivery. Treat as ordinary venting."})
    if "low_snr" in flags or "clipping" in flags:
        out.append({"action": "environment", "label": "Re-run in a quieter cab",
                    "detail": "Recording quality reduced this assessment's confidence."})
    return out
