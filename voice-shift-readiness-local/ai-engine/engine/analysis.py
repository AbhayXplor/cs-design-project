"""
Per-task acoustic profile.

`analyze()` is task-aware: a sustained vowel is not analysed the same way as a
read sentence, because the reliability literature is unambiguous that the
measurement has to match the elicitation. Vowel takes yield cycle-level
perturbation and phonation duration; /pataka/ yields diadochokinetic rate and
regularity; read speech yields pacing, modulation structure and coordination.

The function is pure with respect to the models: give it 16 kHz mono float32 and
it returns every measurement the readiness model consumes, plus per-stage
timings so the UI can show real inference cost.
"""

from __future__ import annotations

import re
import time

import numpy as np

from . import config, dsp
from .asr import SpeechRecognizer
from .providers.registry import ROUTER
from .ser import AffectModel

_VOWELS = re.compile(r"[aeiouy]+", re.IGNORECASE)

TASK_KINDS = {t["id"]: t["kind"] for t in config.TASKS}
DEFAULT_KIND = "passage"


def syllable_count(word: str) -> int:
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    if len(w) > 2 and w.endswith("e") and not w.endswith(("le", "ee")):
        w = w[:-1]
    groups = _VOWELS.findall(w)
    return max(1, len(groups))


def lexical_polarity(text: str) -> dict:
    """Small, auditable polarity score with negation handling."""
    if not text:
        return {"score": 0.0, "hits": [], "negated": []}
    tokens = re.findall(r"[a-z']+", text.lower())
    total = 0.0
    hits: list[str] = []
    negated: list[str] = []
    for i, tok in enumerate(tokens):
        val = config.LEXICON.get(tok)
        if val is None:
            continue
        window = tokens[max(0, i - 2): i]
        flip = any(w in ("not", "no", "never", "hardly", "barely") for w in window)
        applied = -val if flip else val
        if flip:
            negated.append(tok)
        hits.append(tok)
        total += applied
    denom = max(3.0, len(tokens) / 4.0)
    return {"score": float(max(-1.0, min(1.0, total / denom))), "hits": hits, "negated": negated}


def filler_rate(transcript: dict, duration: float) -> float:
    words = transcript.get("words") or []
    if not words or duration <= 0:
        return 0.0
    n = sum(1 for w in words if w["w"].strip(".,!?").lower() in config.FILLERS)
    return float(n / max(1.0, duration / 60.0))


def mfcc_series(x: np.ndarray, sr: int, hop_s: float = 0.010, frame_s: float = 0.020,
                n_mfcc: int = 12) -> np.ndarray:
    """(T, n_mfcc) cepstral trajectory at 100 Hz — the input to coordination."""
    win = int(frame_s * sr)
    hop = int(hop_s * sr)
    fr = dsp.frames(x, win, hop)
    if len(fr) == 0:
        return np.zeros((0, n_mfcc))
    n_fft = 2 * (win // 2)
    fb = dsp._mel_filterbank(sr, n_fft, n_mels=26, fmin=60.0, fmax=7600.0)
    spec = np.abs(np.fft.rfft(fr * np.hanning(win), axis=1))
    mel = np.log(spec @ fb.T + 1e-6)
    c = dsp._dct_ii(mel, 13)[:, 1: 1 + n_mfcc]
    return np.asarray(c, dtype=np.float64)


def analyze(pcm: np.ndarray, sr: int, ctx: dict | None = None) -> dict:
    ctx = dict(ctx or {})
    task_id = ctx.get("task") or ""
    kind = ctx.get("taskKind") or TASK_KINDS.get(task_id, DEFAULT_KIND)
    t_start = time.perf_counter()

    x = np.asarray(pcm, dtype=np.float32).reshape(-1)
    if sr != config.SR:
        x = dsp.resample(x, sr, config.SR)
    sr = config.SR
    duration = float(len(x) / sr)

    if duration < 0.05:
        return _empty(duration, kind)

    xf = dsp.bandpass(x, sr, *config.BANDPASS_HZ)

    t0 = time.perf_counter()
    vad = dsp.voice_activity(xf, sr)
    segs = dsp.segments(vad["mask"], vad["hop_s"])
    speech_sec = float(sum(b - a for a, b in segs))

    pitch = dsp.pitch_track(xf, sr, config.PITCH_WIN_S, config.PITCH_HOP_S)
    f0_stats = _pitch_stats(pitch, vad["mask"])
    vq = dsp.voice_quality(xf, sr, pitch)
    energy = dsp.energy_stats(xf, sr, vad["mask"], vad["hop_s"])
    quality = dsp.quality_audit(xf, sr, vad, rhythmic=kind in ("ramp", "continuation"))
    clean = dsp.clean_fraction(xf, sr, vad)
    quality["cleanFraction"] = clean["cleanFraction"]
    quality["cleanWindows"] = clean["cleanWindows"]
    quality["totalWindows"] = clean["totalWindows"]

    cpps = dsp.cepstral_prominence(xf, sr, vad["mask"], vad["hop_s"],
                                   speech_level_db=energy["energyMeanDb"])

    # Cycle perturbation is only meaningful on sustained phonation, and only
    # when the signal is periodic enough to support it.
    perturbation = {"jitterPct": None, "shimmerPct": None, "reliable": False}
    if kind == "vowel":
        perturbation = dsp.cycle_perturbation(xf, sr, float(f0_stats["f0Median"]), float(vq["hnrDb"]))

    coord = {"vtcEntropy": 0.0, "vtcSpread": 0.0}
    modl = {"stmProsodyRatio": 0.0, "stmRates": {}}
    ddk = {"ddkRateSps": 0.0, "ddkRegularityCv": 0.0, "ddkPeaks": 0}
    timing = _timing(segs, vad, speech_sec, duration, ctx)

    if kind in ("passage", "repeat", "loud", "vowel"):
        series = mfcc_series(xf, sr)
        coord = dsp.coordination(series)
    if kind in ("passage", "repeat", "loud"):
        modl = dsp.modulation_profile(xf, sr)
    if kind == "pataka":
        ddk = dsp.diadochokinetic(xf, sr)

    # Burst-level rhythm. The capacity ladder, the all-out bout and the
    # continuation all need the individual syllable onsets, not just a rate:
    # tolerance, synchrony and the timing decomposition are all defined on the
    # onset series. Onsets are returned in seconds from the start of the
    # recording so the engine can line them up with the metronome schedule.
    rhythm: dict = {"onsets": [], "rate": 0.0, "n": 0}
    if kind in ("ramp", "pataka", "continuation"):
        try:
            from . import capacity as capacity_mod

            # Band-limit only where a metronome is playing: at maximum all-out
            # rates the high-frequency burst is what separates syllables.
            detected = capacity_mod.onset_times(xf, sr, band_limit=bool(ctx.get("clicks")))
            ivst = capacity_mod._interval_stats(detected["onsets"])
            rhythm = {
                "onsets": [round(float(t), 3) for t in detected["onsets"]],
                "rate": round(float(ivst.get("rate") or 0.0), 3),
                "n": int(len(detected["onsets"])),
                "intervalSdMs": round(float(ivst.get("sdMs") or 0.0), 1),
                "intervalCv": round(float(ivst.get("cv") or 0.0), 3),
            }
        except Exception:  # noqa: BLE001 - rhythm is additive, never fatal
            rhythm = {"onsets": [], "rate": 0.0, "n": 0, "error": "onset detection failed"}
    dsp_ms = (time.perf_counter() - t0) * 1000.0

    # ---- models: only where they add anything.
    # A held vowel has no lexical content, and /pataka/ has none either, so
    # running ASR on them would cost 300 ms to return a syllable.
    want_asr = kind in ("passage", "repeat", "loud")
    want_affect = kind in ("passage", "repeat", "loud")

    # A streaming provider may already have answered while the take was still
    # being recorded. Those payloads are used as-is for whichever instrument they
    # cover; anything missing falls through to the batch instrument, so a live
    # session that failed costs nothing but the fallback call.
    preset = ctx.get("preset") or {}

    t0 = time.perf_counter()
    ser = (preset.get("affect") if want_affect else None) or (_ser().predict(x, ctx) if want_affect else None)
    ser_ms = (time.perf_counter() - t0) * 1000.0 if want_affect else 0.0

    t0 = time.perf_counter()
    transcript = (preset.get("asr") if want_asr else None) or (_asr().transcribe(x, ctx) if want_asr else None)
    asr_ms = (time.perf_counter() - t0) * 1000.0 if want_asr else 0.0

    if want_asr:
        words = (transcript or {}).get("words") or []
        syllables = sum(syllable_count(w["w"]) for w in words)
        if syllables and transcript and transcript.get("text"):
            spoken = max(0.4, speech_sec)
            timing["syllables"] = syllables
            timing["speechRateSps"] = round(syllables / max(0.5, duration), 2)
            timing["articulationRateSps"] = round(syllables / spoken, 2)
            timing["rateSource"] = "asr"
        else:
            nuclei = dsp.syllable_nuclei(xf, sr)
            count = max(1, int(nuclei["nuclei"]))
            timing["syllables"] = count
            timing["speechRateSps"] = round(count / max(0.5, duration), 2)
            timing["articulationRateSps"] = round(count / max(0.4, speech_sec), 2)
            timing["rateSource"] = "nuclei"

    text = (transcript or {}).get("text", "")
    lex = lexical_polarity(text)
    lex["text"] = text

    features: dict[str, float] = {}

    def put(key: str, value, ndigits: int = 2) -> None:
        if value is None:
            return
        try:
            v = float(value)
        except (TypeError, ValueError):
            return
        if not np.isfinite(v):
            return
        features[key] = round(v, ndigits)

    put("f0Median", f0_stats["f0Median"], 1)
    put("f0SemitoneRange", f0_stats["f0SemitoneRange"], 2)
    put("f0StdSemitones", f0_stats["f0StdSemitones"], 2)
    put("hnrDb", vq["hnrDb"], 2)
    put("cppDb", vq["cppDb"], 2)
    put("cppsDb", cpps["cppsDb"], 2)
    put("cppsLevelNorm", cpps["cppsLevelNorm"], 2)
    put("energyMeanDb", energy["energyMeanDb"], 1)
    put("energyDynamicRangeDb", energy["energyDynamicRangeDb"], 1)
    # Diagnostic, never scored: the room's own floor. Tracked over sessions so
    # the Lombard correction can be relative to this driver's usual cab.
    put("noiseFloorDb", quality["noiseFloorDb"], 1)

    # Only present when reliable: absence is honest, a number would not be.
    put("jitterPct", perturbation.get("jitterPct"), 3)
    put("shimmerPct", perturbation.get("shimmerPct"), 3)

    if coord.get("vtcDims", 0) > 0:
        put("vtcEntropy", coord["vtcEntropy"], 4)
        put("vtcSpread", coord["vtcSpread"], 2)
    if modl.get("stmFrames", 0) > 0:
        put("stmProsodyRatio", modl["stmProsodyRatio"], 3)
    if ddk.get("ddkPeaks", 0) >= 5:
        put("ddkRateSps", ddk["ddkRateSps"], 2)
        put("ddkRegularityCv", ddk["ddkRegularityCv"], 3)
    if rhythm.get("n", 0) >= 6:
        # Burst rate is timing-only: it survives a change of microphone or room,
        # which is why the capacity ladder is built on it rather than on level.
        put("burstRateSps", rhythm["rate"], 2)

    if kind == "vowel":
        # Sustained phonation duration, measured on the task that asked for it.
        put("mptSec", min(20.0, speech_sec), 2)
    if kind in ("passage", "repeat", "loud"):
        put("speechRateSps", timing["speechRateSps"], 2)
        put("articulationRateSps", timing["articulationRateSps"], 2)
        put("pauseRatio", timing["pauseRatio"], 3)
        put("meanPauseMs", timing["meanPauseMs"], 1)
        put("fillerRate", filler_rate(transcript or {}, duration), 2)
        put("lexicalPolarity", lex["score"], 3)
        if timing.get("onsetLatencyMs") is not None:
            put("onsetLatencyMs", timing["onsetLatencyMs"], 0)

    if ser:
        arousal = float(ser["arousal"])
        valence = float(ser["valence"])
        stress = 0.45 * ((arousal + 1.0) / 2.0) + 0.55 * ((1.0 - valence) / 2.0)
        put("arousal", arousal, 3)
        put("valence", valence, 3)
        put("dominance", float(ser["dominance"]), 3)
        put("stressIndex", stress, 3)

    spec = dsp.spectral_features(xf, sr, vad["mask"], vad["hop_s"], config.FRAME_S)
    features["centroidHz"] = round(float(spec["centroidHz"]), 1)

    flags: list[str] = []
    if quality["snrDb"] < config.QUALITY_GATE["low_snr_db"]:
        flags.append("low_snr")
    if quality["clippingPct"] > config.QUALITY_GATE["max_clipping_pct"]:
        flags.append("clipping")
    if quality["coverage"] < 0.15:
        flags.append("low_speech_coverage")
    if quality.get("cleanFraction", 0.0) < config.PROTOCOL["min_clean_fraction"]:
        flags.append("partial_noise")
    if perturbation.get("jitterPct") is None and kind == "vowel":
        flags.append("perturbation_withheld")
    if ser is None and want_affect:
        flags.append("affect_model_unavailable")
    if want_asr and not (transcript and transcript.get("text")):
        flags.append("no_transcript")

    profile = {
        "task": task_id,
        "kind": kind,
        "durationSec": round(duration, 2),
        "speechSec": round(speech_sec, 2),
        "segments": [[round(a, 2), round(b, 2)] for a, b in segs],
        "transcript": transcript,
        "affect": ser,
        "acoustic": {
            "f0": f0_stats,
            "voiceQuality": {**vq, **cpps},
            "perturbation": perturbation,
            "coordination": coord,
            "modulation": modl,
            "ddk": ddk,
            "rhythm": rhythm,
            "spectral": spec,
            "energy": {k: round(v, 2) for k, v in energy.items()},
            "timing": timing,
            "quality": quality,
        },
        "features": features,
        "lexical": lex,
        "flags": flags,
        "provider": {
            # The instruments can come from a different provider than the one the
            # router currently reports (a session that opened before a settings
            # change), so the streamed payload wins when there is one.
            "id": preset.get("provider") or (ROUTER.describe() or {}).get("active"),
            "affect": (ser or {}).get("source") if want_affect else None,
            "asr": (transcript or {}).get("engine") if want_asr else None,
            # True when at least one instrument came from the streaming session
            # instead of a batch call, so a stored profile says how it was made.
            "streamed": bool(preset),
        },
        "timings": {
            "dspMs": round(dsp_ms, 1),
            "affectMs": round(ser_ms, 1),
            "asrMs": round(asr_ms, 1),
            "totalMs": round((time.perf_counter() - t_start) * 1000.0, 1),
        },
        "engineVersion": config.ENGINE_VERSION,
    }
    return profile


def _pitch_stats(pitch: dict, mask: np.ndarray) -> dict:
    f0 = pitch["f0"]
    voiced = pitch["voiced"]
    n = min(len(f0), len(mask))
    speech_and_voiced = voiced[:n] & mask[:n]
    vals = f0[:n][speech_and_voiced]
    vals = vals[vals > 0]
    if vals.size < 5:
        vals = f0[voiced]
        vals = vals[vals > 0]
    if vals.size < 5:
        return {"f0Median": 0.0, "f0P05": 0.0, "f0P95": 0.0, "f0SemitoneRange": 0.0,
                "f0StdSemitones": 0.0, "f0SlopeStPerSec": 0.0, "voicedRatio": 0.0}

    st = 12.0 * np.log2(vals / 100.0)
    p05, p95 = float(np.percentile(vals, 5)), float(np.percentile(vals, 95))
    semitone_range = 12.0 * float(np.log2(max(p95, 1.0) / max(p05, 1.0)))
    std_st = float(np.std(st))

    idx = np.flatnonzero(speech_and_voiced)
    slope = 0.0
    if idx.size >= 8:
        t = idx * pitch["hop_s"]
        A = np.vstack([t, np.ones_like(t)]).T
        target = st[: idx.size] if st.size == idx.size else st[-idx.size:]
        coef, *_ = np.linalg.lstsq(A, target, rcond=None)
        slope = float(coef[0])

    return {
        "f0Median": round(float(np.median(vals)), 1),
        "f0P05": round(p05, 1),
        "f0P95": round(p95, 1),
        "f0SemitoneRange": round(semitone_range, 2),
        "f0StdSemitones": round(std_st, 2),
        "f0SlopeStPerSec": round(slope, 3),
        "voicedRatio": round(float(speech_and_voiced.mean()), 3),
    }


def _timing(segs, vad: dict, speech_sec: float, duration: float, ctx: dict) -> dict:
    """
    Pause structure inside the speech span.

    Derived from the frame energy envelope rather than from the VAD segments:
    segment bridging and the hangover deliberately swallow short gaps, which
    would hide exactly the hesitation this feature is meant to measure.
    """
    gaps: list[float] = []
    span = 0.0
    if segs:
        span = max(0.0, segs[-1][1] - segs[0][0])
        db = vad["db"]
        hop = vad["hop_s"]
        floor = vad["noise_floor_db"]
        i0 = max(0, int(segs[0][0] / hop))
        i1 = min(len(db), int(segs[-1][1] / hop) + 1)
        seg_db = db[i0:i1]
        if seg_db.size:
            speech_level = float(np.percentile(seg_db, 85))
            quiet_thr = max(floor + 6.0, speech_level - 20.0)
            run = 0
            for frame_db in seg_db:
                if frame_db < quiet_thr:
                    run += 1
                    continue
                if run * hop >= 0.18:
                    gaps.append(run * hop)
                run = 0
            if run * hop >= 0.18:
                gaps.append(run * hop)

    pause_total = float(sum(gaps))
    pause_ratio = pause_total / span if span > 0 else 0.0
    mean_pause = float(np.mean(gaps) * 1000.0) if gaps else 0.0
    longest = float(max(gaps) * 1000.0) if gaps else 0.0

    return {
        "speechRateSps": 0.0,
        "articulationRateSps": 0.0,
        "pauseRatio": round(float(min(1.0, pause_ratio)), 3),
        "pauseCount": len(gaps),
        "meanPauseMs": round(mean_pause, 1),
        "longestPauseMs": round(longest, 1),
        "voicedSegments": len(segs),
        "meanVoicedSegSec": round(speech_sec / len(segs), 3) if segs else 0.0,
        "speechSpanSec": round(span, 2),
        "onsetLatencyMs": ctx.get("onsetLatencyMs"),
        "syllables": 0,
        "rateSource": "none",
    }


def _empty(duration: float, kind: str = DEFAULT_KIND) -> dict:
    return {
        "task": "", "kind": kind,
        "durationSec": round(duration, 2), "speechSec": 0.0, "segments": [],
        "transcript": None, "affect": None,
        "acoustic": {"f0": {}, "voiceQuality": {}, "perturbation": {}, "coordination": {},
                     "modulation": {}, "ddk": {}, "spectral": {}, "energy": {}, "timing": {},
                     "quality": {"score": 0.0, "snrDb": 0.0, "issues": ["empty"], "coverage": 0.0}},
        "features": {}, "lexical": {"score": 0.0, "hits": []}, "flags": ["empty"],
        "timings": {"totalMs": 0.0}, "engineVersion": config.ENGINE_VERSION,
    }


_ser_model: AffectModel | None = None
_asr_model: SpeechRecognizer | None = None


def bind_models(ser: AffectModel, asr: SpeechRecognizer) -> None:
    """Pin explicit instruments (bench harnesses and offline checks)."""
    global _ser_model, _asr_model
    _ser_model, _asr_model = ser, asr


def _ser():
    """The affect instrument: a pinned model, or whatever provider is active."""
    return _ser_model or ROUTER


def _asr():
    """The speech instrument: a pinned model, or whatever provider is active."""
    return _asr_model or ROUTER
