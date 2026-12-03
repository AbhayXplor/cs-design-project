"""
Conversational check-in assembly.

The conversation is the product; the ten-task protocol is calibration and the
deep measurement. So the conversational path must not be scored with the
protocol's assumptions — and it must not be scored with the older "average the
dimension scores per turn" shortcut either. This module gives the conversation
its own assembly:

1. every answered turn is a *task* for `assessment.assess_session`, so features
   are merged across turns by weighted median, Lombard-corrected, scored once
   against the personal baseline under MDC rules, and given a measurement-error
   band (mode="conversation");
2. the conversation-specific evidence that a task world never needed is added:
   response latency per turn, congruence consensus across turns, and an
   agreement count over the features published as fatigue-sensitive;
3. two decision rules may lower the tier (never raise it) when the words and
   the voice disagree. They are stated as rules, not measurements, and the
   report prints which one fired.

Sources for the markers used here (see RESEARCH.md for full citations):
Krajewski & Kröger 2007 (prosodic/spectral sleepiness); SLEEP 2017 (speech
timing and frequency track 40 h of wakefulness); Indian J Aerospace Med 2022
(F0, F0 range and silence time fall, shimmer rises, HNR falls after 8 h
deprivation); Psychiatry Research 2024 (speech latency during structured
interviews as an automated measure of psychomotor slowing); Frontiers Digital
Health 2026 scoping review (fatigue is multi-feature and less discriminable
than depression — hence an agreement count, not a diagnosis).
"""

from __future__ import annotations

import math

from . import assessment, config


def _f(x) -> float | None:
    return float(x) if isinstance(x, (int, float)) else None


def _round(x, n=2):
    return round(float(x), n) if isinstance(x, (int, float)) else None


def stamps(turns: list[dict]) -> list[dict]:
    """One audit row per answered turn, built from measurements only."""
    out: list[dict] = []
    for i, t in enumerate(turns, 1):
        profile = t.get("profile") or {}
        analysis = t.get("assessment") or {}
        feats = profile.get("features") or {}
        cong = analysis.get("congruence") or {}
        text = (profile.get("transcript") or {}).get("text") or ""
        out.append({
            "index": i,
            "speechSec": _round(profile.get("speechSec") or 0.0, 1),
            "quality": _round(analysis.get("qualityScore") or 0.0, 3),
            "f0Median": _round(feats.get("f0Median"), 1),
            "energyMeanDb": _round(feats.get("energyMeanDb"), 1),
            "pauseRatio": _round(feats.get("pauseRatio"), 3),
            "f0SemitoneRange": _round(feats.get("f0SemitoneRange"), 2),
            "onsetLatencyMs": _round(feats.get("onsetLatencyMs"), 0),
            "congruence": cong.get("status") or "congruent",
            "congruenceConfidence": _round(cong.get("confidence"), 2),
            "rationale": cong.get("rationale") or "",
            "lexicalValence": _round(cong.get("lexicalValence"), 2),
            "words": len([w for w in text.split() if w.strip()]),
            "flags": list(analysis.get("flags") or []),
        })
    return out


def latency(turns: list[dict], rows: list[dict]) -> dict:
    """
    Response onset relative to the agent's previous turn.

    Kept out of the scored dimensions on purpose: there is no published
    reference band for this protocol, so it is reported, thresholded and used
    only as a decision context. The thresholds are stated, not fitted.
    """
    cfg = config.CONVERSATION
    values = [float(r["onsetLatencyMs"]) for r in rows
              if isinstance(r.get("onsetLatencyMs"), (int, float))
              and float(r["onsetLatencyMs"]) >= cfg["latency_min_ms"]]
    if not values:
        return {"available": False, "n": 0,
                "summary": "Response onset was not captured for these turns; "
                           "the agent's speech end and the driver's onset were not both timed."}
    med = sorted(values)[len(values) // 2]
    slow = sum(1 for v in values if v >= cfg["latency_warn_ms"])
    very_slow = sum(1 for v in values if v >= cfg["latency_alert_ms"])
    status = "alert" if (very_slow >= 2 or med >= cfg["latency_alert_ms"]) else \
             "slow" if (slow >= 2 or med >= cfg["latency_warn_ms"]) else "normal"
    return {
        "available": True,
        "n": len(values),
        "medianMs": round(med),
        "minMs": round(min(values)),
        "maxMs": round(max(values)),
        "slowTurns": slow,
        "verySlowTurns": very_slow,
        "status": status,
        "warnMs": cfg["latency_warn_ms"],
        "alertMs": cfg["latency_alert_ms"],
        "summary": (
            f"median response onset {med / 1000:.1f} s "
            f"({slow} of {len(values)} turns at or above {cfg['latency_warn_ms'] / 1000:.1f} s)"
        ),
        "caveat": "A response latency includes the driver's thinking time, so it is a "
                  "behavioural cue, not a physiological measurement.",
    }


_PRIORITY = ("cognitive_delay", "masking_suspected", "normal_venting", "congruent")


def congruence(turns: list[dict], rows: list[dict]) -> dict:
    """Consensus of the per-turn bimodal check: words vs measured delivery."""
    counts = {k: 0 for k in _PRIORITY}
    for r in rows:
        status = r.get("congruence") or "congruent"
        counts[status] = counts.get(status, 0) + 1
    tested = sum(1 for r in rows if (r.get("words") or 0) > 0 and r.get("f0Median"))
    dominant = next((k for k in _PRIORITY if counts.get(k)), "congruent")
    detail = [r for r in rows if r.get("congruence") == dominant]
    return {
        "dominant": dominant,
        "counts": counts,
        "turns": len(rows),
        "testedTurns": tested,
        "maskingTurns": counts.get("masking_suspected", 0),
        "delayTurns": counts.get("cognitive_delay", 0),
        "ventingTurns": counts.get("normal_venting", 0),
        "explanation": (detail[0].get("rationale") if detail else
                        "Every answered turn was compared word-for-word with its measured pitch, "
                        "pause structure and activation."),
        "note": ("Congruence is computed locally from lexical polarity against measured "
                 "pitch range, pause share, activation and response latency. The model does "
                 "not decide it."),
    }


def signature(verdict: dict, baseline: dict | None) -> dict:
    """
    Agreement count over the features the literature reports as fatigue-sensitive.

    Deliberately not a score. Single markers are inconsistent across studies
    (HNR even rises after deprivation in one sample), so a pattern is only named
    when at least three features moved, each beyond its own MDC, in the
    direction the literature reports. Without a personal baseline nothing is
    claimed.
    """
    cfg = config.CONGRUENCE["fatigue_signature"]
    feats = verdict.get("features") or {}
    stats = (baseline or {}).get("features") or {}
    rows: list[dict] = []
    for key, direction in cfg.items():
        st = stats.get(key) or {}
        med = _f(st.get("median"))
        mdc = _f(st.get("mdc"))
        x = _f(feats.get(key))
        if med is None or mdc is None or x is None or int(st.get("n") or 0) < 2:
            rows.append({"key": key, "available": False, "agrees": False})
            continue
        delta = x - med
        moved = abs(delta) > max(mdc, 1e-9)
        agrees = bool(moved and ((direction == "-" and delta < 0) or (direction == "+" and delta > 0)))
        rows.append({"key": key, "available": True, "delta": round(delta, 4),
                     "mdc": round(mdc, 4), "expected": direction,
                     "moved": moved, "agrees": agrees})
    available = [r for r in rows if r.get("available")]
    agreed = [r for r in available if r.get("agrees")]
    if len(available) < 3:
        status, summary = "needs_baseline", (
            "A fatigue-signature agreement count needs at least three of these features in a "
            "personal baseline; this profile does not have them yet.")
    elif len(agreed) >= config.CONVERSATION["signature_min_features"]:
        status, summary = "consistent", (
            f"{len(agreed)} of {len(available)} fatigue-sensitive features moved in the direction "
            "the literature reports, each beyond its own minimum detectable change. This is a "
            "pattern, not a diagnosis and not a probability.")
    elif agreed:
        status, summary = "mixed", (
            f"{len(agreed)} of {len(available)} features moved as expected — below the three "
            "needed to name a pattern.")
    else:
        status, summary = "no_shift", "No fatigue-sensitive feature moved beyond its MDC."
    return {"status": status, "agreed": len(agreed), "available": len(available),
            "of": len(cfg), "features": rows, "summary": summary}


def needs(turns: list[dict], coverage: float | None = None) -> list[str]:
    """What the conversation is still missing, in words a dispatcher can act on."""
    cfg = config.CONVERSATION
    gate = config.SESSION_GATE
    out: list[str] = []
    speech = sum(float((t.get("profile") or {}).get("speechSec") or 0.0) for t in turns)
    longest = max([float((t.get("profile") or {}).get("speechSec") or 0.0) for t in turns] or [0.0])
    if len(turns) < int(gate["conversation_min_turns"]):
        out.append(f"{int(gate['conversation_min_turns']) - len(turns)} more answered turn(s)")
    if speech < float(gate["conversation_min_speech_seconds"]):
        out.append(f"{math.ceil(float(gate['conversation_min_speech_seconds']) - speech)}s more speech")
    if longest < 8.0:
        out.append("one longer answer (8–10 s) for a stable rate estimate")
    if coverage is not None and coverage < float(gate["conversation_min_coverage"]):
        out.append("a quieter room or a steadier microphone position")
    if len(turns) < cfg["ideal_turns"] and not out:
        out.append(f"{cfg['ideal_turns'] - len(turns)} more exchange(s) for the full interview")
    return out


def _cap_tier(tier: dict, target: str) -> dict:
    order = {"green": 0, "amber": 1, "red": 2, "none": 3}
    want = next((t for t in config.TIERS if t["tier"] == target), tier)
    return want if order.get(want["tier"], 3) > order.get(tier.get("tier"), 3) else tier


def verdict(turns: list[dict], baseline: dict | None = None) -> dict:
    """
    Score a conversation with the measurement pipeline and add its own layer.

    The two decision rules below can only *lower* a tier. They never raise one
    and they never change the score, so a masked driver is not cleared on
    positive wording, and a driver who is merely venting is not penalised.
    """
    rows = stamps(turns)
    base = assessment.assess_session(turns, None, baseline, mode="conversation")
    cong = congruence(turns, rows)
    lat = latency(turns, rows)
    sig = signature(base, baseline)
    need = needs(turns, base.get("coverage"))

    tier = base.get("tier") or {}
    modifiers: list[str] = []
    if base.get("status") == "assessed":
        # Rule 1: positive words carried by a flat, narrow delivery may not be
        # read as readiness. One turn of it is enough to hold at Advisory.
        if cong["dominant"] == "masking_suspected" and cong["maskingTurns"] >= 1:
            capped = _cap_tier(tier, "amber")
            if capped.get("tier") != tier.get("tier"):
                modifiers.append("masking_cap")
            tier = capped
        # Rule 2: hesitation is escalated only when it repeats or is severe in
        # the median, because one slow answer is normal.
        delay_severe = lat.get("status") == "alert" or cong["delayTurns"] >= 2
        if delay_severe and cong["dominant"] == "cognitive_delay":
            capped = _cap_tier(tier, "red")
            if capped.get("tier") != tier.get("tier"):
                modifiers.append("delay_cap")
            tier = capped

    flags = sorted(set(base.get("flags") or [])
                   | {r["congruence"] for r in rows if r.get("congruence") != "congruent"})
    recs = list(base.get("recommendations") or [])
    if cong["dominant"] == "masking_suspected":
        recs.append({"action": "probe",
                     "label": "Words and voice disagree",
                     "detail": "Positive wording over a flat, narrow delivery. Ask one plain "
                               "question about sleep or load before dispatch."})
    elif cong["dominant"] == "normal_venting":
        recs.append({"action": "context",
                     "label": "Complaint is not fatigue",
                     "detail": "Negative wording carried by lively, wide-ranging delivery. "
                               "Treated as ordinary venting, not as a readiness concern."})

    base.update({
        "tier": tier if base.get("status") == "assessed" else base.get("tier"),
        "conversation": {
            "mode": "conversation",
            "turns": len(turns),
            "idealTurns": config.CONVERSATION["ideal_turns"],
            "targetSeconds": config.CONVERSATION["target_seconds"],
            "maxSeconds": config.CONVERSATION["max_seconds"],
            "stamps": rows,
            "congruence": cong,
            "latency": lat,
            "signature": sig,
            "needs": need,
        },
        "congruence": cong,
        "latency": lat,
        "signature": sig,
        "needs": need,
        "modifiers": sorted(set(modifiers)),
        "flags": flags,
        "recommendations": recs,
    })
    return base
