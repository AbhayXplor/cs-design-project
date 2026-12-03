"""
Central configuration for the local inference engine.

Every tunable number in the analysis pipeline lives here so that the scoring
behaviour can be audited, versioned and reproduced. Numeric anchors are drawn
from the acoustic-biomarker literature (jitter / shimmer / HNR / CPP reference
bands, pause-ratio and articulation-rate norms); they are *reference bands*, not
validated clinical cut-offs. See RESEARCH.md for per-anchor citations.
"""

from __future__ import annotations

ENGINE_VERSION = "2.1.0"
SCHEMA_VERSION = 5

# ---------------------------------------------------------------- audio format
SR = 16_000                 # internal working rate (matches both models)
FRAME_S = 0.025             # analysis frame (spectral features)
HOP_S = 0.010               # 10 ms hop -> 100 feature frames per second
PITCH_WIN_S = 0.040         # longer window required for low male F0
PITCH_HOP_S = 0.010

BANDPASS_HZ = (60.0, 7600.0)

# --------------------------------------------------------------------- models
SER_MODEL_ID = "audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim"
SER_LICENSE = "CC BY-NC-SA 4.0 (non-commercial / research use)"
SER_LATENT = "3 continuous attributes: arousal, dominance, valence (sigmoid ~[0,1])"

ASR_MODEL_ID = "small.en"
ASR_FALLBACK_ID = "base.en"
ASR_LICENSE = "MIT (model weights: OpenAI Whisper, MIT)"

# ------------------------------------------------------------- model providers
# Only the two *instruments* (affect regression and speech recognition) are
# provider-specific. Every acoustic measurement and every score downstream of it
# is computed locally and is identical whichever provider produced them, which
# is what keeps verdicts comparable across providers.
#
# No model name is compiled into the provider code: the Gemini model id, base
# URL, headers and generation parameters all come from these settings, and an
# empty model id resolves from the live model list at request time.
PROVIDERS = {
    "default": "local",
    # Relative to ai-engine/ — git-ignored, edited from the app's provider panel.
    "settingsPath": "data/providers.json",
    "gemini": {
        "model": "",
        "baseUrl": "https://generativelanguage.googleapis.com",
        "apiVersion": "v1beta",
        "timeoutSec": 60,
        "stream": True,
        "maxRetries": 3,
        "preferredModels": ["flash"],
        "params": {"temperature": 0.1, "maxOutputTokens": 2048},
        "headers": {},
        # Live transport (BidiGenerateContent) belongs to the **conversational**
        # check-in only. Free-form speech has no scripted boundaries, so streaming
        # the transcript and affect while the driver talks is worth a session that
        # spans the conversation. The ten-task calibration protocol never streams:
        # its boundaries are known, so one batch request per task that needs an
        # instrument is cheaper and far more predictable.
        "live": True,
        "liveModel": "gemini-3.8-live",   # primary; verified with the key at runtime
        "liveFallbacks": ["gemini-3.1-flash-live-preview",
                          "gemini-2.5-flash-native-audio-preview-12-2025"],
        "liveMaxAttempts": 3,
        "liveTimeoutSec": 8,           # max wait for one turn's instruments
        "liveConnectTimeoutSec": 10,
        "liveSilenceMs": 600,          # end-of-speech wait on the server's VAD
        "liveLanguages": ["en-US"],
        "liveVocabulary": [],
        # Cloud calls per rolling window, across live sessions and batch calls
        # alike. This key's real ceiling is 3/min; exceeding it is what made
        # check-ins lose their transcript mid-protocol.
        "rateLimitCalls": 3,
        "rateLimitWindowSec": 60,
        # Longest one instrument call queues for a cloud slot before the take is
        # measured from the local instruments instead. Short, because a
        # conversational turn is interactive: waiting a minute for a transcript
        # is worse than answering without it.
        "rateWaitSec": 8,
    },
    "local": {"affectModel": "", "asrModel": "", "device": "auto"},
}

# ---------------------------------------------------- structured assessment
# The check-in is a small clinical protocol rather than an interview. Each task
# targets one measurement family, which is what makes repeated measures
# comparable: sustained phonation isolates voice quality, /pataka/ isolates
# articulatory timing, and read speech carries prosody and pacing.
# The passage is deliberately long enough to stabilise a rate estimate: speech
# rate needs roughly 9 s of continuous speech before it stops drifting with
# sample length (8-speaker duration study), and 5 s is demonstrably too short.
PASSAGE_TEXT = ("The rainbow is a division of white light into many beautiful colours. "
                "A steady voice carries further than a loud one, especially in the "
                "early morning.")

# A 2-3 minute check-in has one job per block: a resting reference, a loudness
# response that doubles as an instrument check, a demand ladder that yields a
# tolerance threshold, an all-out peak, an unpaced continuation for the timing
# decomposition, and a post-load repeat of the same sentence.
#
# fixed_s marks a task that records for exactly that long instead of stopping on
# silence: paced and maximal tasks need every second on the clock, not a VAD
# decision, or the achieved rate is measured over a different span each time.
TASKS = [
    {
        "id": "vowel-1", "kind": "vowel", "ordinal": 1,
        "title": "Steady voice",
        "instruction": "Take a breath, then hold a steady \"ahh\" at a comfortable pitch for about five seconds.",
        "hint": "Steady pitch and volume. Not loud, not whispered.",
        "spoken": "Hold a steady ahh for five seconds, at a comfortable pitch.",
        "target_s": 5.0, "accept_s": (2.6, 8.0), "min_s": 2.2, "max_s": 9.0,
        "auto_stop_silence_ms": 600,
    },
    {
        "id": "passage", "kind": "passage", "ordinal": 2,
        "title": "Read aloud",
        "instruction": "Read this aloud at your normal pace. One clean read, at a comfortable level.",
        "hint": "Your everyday speaking voice. This is the reference for everything after it.",
        "spoken": "Read the passage in your normal speaking voice.",
        "target_s": 9.0, "accept_s": (4.5, 18.0), "min_s": 4.0, "max_s": 20.0,
        "auto_stop_silence_ms": 1100,
        "text": PASSAGE_TEXT,
    },
    {
        "id": "loud", "kind": "loud", "ordinal": 3,
        "title": "Twice as loud",
        "instruction": "Read the same words again — but at twice your normal volume. Project, do not shout.",
        "hint": "The change in level is what matters, not the absolute loudness.",
        "spoken": "Same words again, at twice your normal volume. Project, do not shout.",
        "target_s": 9.0, "accept_s": (3.5, 16.0), "min_s": 3.0, "max_s": 18.0,
        "auto_stop_silence_ms": 1100,
        "text": PASSAGE_TEXT,
    },
    {
        "id": "ramp-1", "kind": "ramp", "ordinal": 4,
        "title": "Pace 1 of 4 — steady",
        "instruction": "Say \"pa, ta, ka\" in a loop — one sound on each click. You hear four clicks to set the beat, then the run starts. Keep going until the clicks stop.",
        "hint": "Land your voice on the click, not after it. Comfortable pace; do not race it.",
        "spoken": "Four clicks set the beat. Then say pa, ta, ka — one sound on every click. Go until the clicks stop.",
        "target_s": 9.0, "accept_s": (9.0, 9.0), "min_s": 4.0, "max_s": 9.0,
        "auto_stop_silence_ms": 2400, "fixed_s": 9.0,
        "clicks": {"rate": 4.0, "count_in": 4},
    },
    {
        "id": "ramp-2", "kind": "ramp", "ordinal": 5,
        "title": "Pace 2 of 4 — quicker",
        "instruction": "Same loop, quicker. Four clicks set the new beat, then \"pa, ta, ka\" — one sound on each click.",
        "hint": "Stay with the beat as it speeds up. If you slip, get back on it — do not stop.",
        "spoken": "Same loop, quicker. Wait for the four clicks, then one sound on every click.",
        "target_s": 9.0, "accept_s": (9.0, 9.0), "min_s": 4.0, "max_s": 9.0,
        "auto_stop_silence_ms": 2400, "fixed_s": 9.0,
        "clicks": {"rate": 4.8, "count_in": 4},
    },
    {
        "id": "ramp-3", "kind": "ramp", "ordinal": 6,
        "title": "Pace 3 of 4 — fast",
        "instruction": "Same again, faster. If you fall behind, keep going as best you can.",
        "hint": "Do not stop if it slips. The point is where it slips.",
        "spoken": "Faster again. Keep the loop going even if you fall behind.",
        "target_s": 9.0, "accept_s": (9.0, 9.0), "min_s": 4.0, "max_s": 9.0,
        "auto_stop_silence_ms": 2400, "fixed_s": 9.0,
        "clicks": {"rate": 5.6, "count_in": 4},
    },
    {
        "id": "ramp-4", "kind": "ramp", "ordinal": 7,
        "title": "Pace 4 of 4 — fastest",
        "instruction": "Last pace — the fastest. Stay with it as long as you can, then keep going on your own if it breaks.",
        "hint": "It is expected to break down here. That is the measurement.",
        "spoken": "Last pace, the fastest. Stay with the clicks as long as you can.",
        "target_s": 9.0, "accept_s": (9.0, 9.0), "min_s": 4.0, "max_s": 9.0,
        "auto_stop_silence_ms": 2400, "fixed_s": 9.0,
        "clicks": {"rate": 6.4, "count_in": 4},
    },
    {
        "id": "allout", "kind": "pataka", "ordinal": 8,
        "title": "All out",
        "instruction": "Now no clicks — \"pa-ta-ka\" as fast and as evenly as you can for ten seconds.",
        "hint": "Maximum speed, but keep the three sounds distinct.",
        "spoken": "No clicks now. As fast and as evenly as you can, for ten seconds.",
        "target_s": 10.0, "accept_s": (6.0, 10.0), "min_s": 4.0, "max_s": 10.0,
        "auto_stop_silence_ms": 2400, "fixed_s": 10.0,
    },
    {
        "id": "continuation", "kind": "continuation", "ordinal": 9,
        "title": "Keep the pace",
        "instruction": "Keep that last rhythm going on your own, no clicks, for twelve seconds. Same even \"pa-ta-ka\".",
        "hint": "Hold your own tempo. If it drifts, steady it — do not speed up on purpose.",
        "spoken": "Keep that rhythm going on your own, no clicks, for twelve seconds.",
        "target_s": 12.0, "accept_s": (8.0, 12.0), "min_s": 6.0, "max_s": 12.0,
        "auto_stop_silence_ms": 2400, "fixed_s": 12.0,
    },
    {
        "id": "post", "kind": "repeat", "ordinal": 10,
        "title": "Read again — after the effort",
        "instruction": "Read the same passage once more, back at your normal pace and volume.",
        "hint": "Same words, same pace as the first read. This is the after-effort comparison.",
        "spoken": "Same passage once more, back at your normal pace.",
        "target_s": 9.0, "accept_s": (4.5, 18.0), "min_s": 4.0, "max_s": 20.0,
        "auto_stop_silence_ms": 1100,
        "text": PASSAGE_TEXT,
    },
]

TASK_BY_ID = {t["id"]: t for t in TASKS}

# Minimum accepted audio before a task is scored, and the total speech a session
# needs. 20 s is the duration the sleep-deprivation literature uses for acoustic
# features to converge (SOMVOICE, Martin et al., LREC 2026).
PROTOCOL = {
    "min_session_speech_s": 25.0,
    "max_task_retries": 2,
    "min_clean_fraction": 0.55,
}

# ------------------------------------------------------------ capacity ladder
# All numbers below define the TASK, not a clinical cut-off. The tolerance
# decision ("did they hold this step?") has to be defined before it can be
# measured, so the definition is written down here, shown in the report, and
# should be versioned rather than tuned silently.
CAPACITY = {
    "ladder": [
        {"rate": 4.0, "seconds": 9.0},
        {"rate": 4.8, "seconds": 9.0},
        {"rate": 5.6, "seconds": 9.0},
        {"rate": 6.4, "seconds": 9.0},
    ],
    # Onset detection for stop-consonant bursts.
    "onset_min_gap_s": 0.055,
    "onset_rise_db": 6.0,
    "onset_floor_margin_db": 9.0,
    # The click sits far above the 1 kHz band the onset envelope is measured in,
    # so speaker bleed cannot be mistaken for a syllable (see capacity.onset_times).
    # Must match the oscillator in the browser (`src/lib/audio.ts`).
    "click_hz": 2600.0,
    "envelope_cutoff_hz": 1000.0,
    # A step counts as held when the achieved rate is within 10 % of the target,
    # at least 70 % of the beats were matched, synchrony SD stayed under 110 ms
    # and the driver was not progressively falling behind.
    "tolerance_rate_shortfall": 0.10,
    "tolerance_min_kept": 0.70,
    "tolerance_max_asynchrony_sd_ms": 110.0,
    "tolerance_max_drift_ms_per_s": 35.0,
    "tolerance_ridge": 0.05,
    "tolerance_interval_scale": 1.0,
    # "Twice as loud" produces roughly +9 dB in adults (n=30). The band is wide
    # because it is an instrument check across unknown devices, not a threshold.
    "effort_gain_band_db": [4.0, 16.0],
    "continuation_min_intervals": 20,
}

# ------------------------------------------------------ measurement reliability
# Within-person standard error of measurement (SEM) priors for every scored
# feature. Values are conservative estimates from the reliability literature
# (test-retest ICCs and coefficients of variation cited in RESEARCH.md §1.4);
# the engine replaces them with empirical values as soon as a driver has enough
# sessions. Minimum detectable change is MDC = 1.96 * sqrt(2) * SEM, i.e. the
# change that exceeds measurement error at 95 % confidence for a single
# individual (Jacobson & Truax reliable-change logic).
RELIABILITY = {
    "min_sessions_for_empirical": 6,
    "mdc_z": 1.96,
    "prior_sem": {
        "f0Median": 2.4, "f0SemitoneRange": 0.55, "f0StdSemitones": 0.22,
        "jitterPct": 0.22, "shimmerPct": 0.85, "hnrDb": 1.15, "cppsDb": 0.95,
        "speechRateSps": 0.22, "articulationRateSps": 0.26, "pauseRatio": 0.045,
        "meanPauseMs": 42.0, "energyMeanDb": 1.5, "energyDynamicRangeDb": 1.3,
        "arousal": 0.055, "valence": 0.06, "dominance": 0.06, "stressIndex": 0.055,
        "ddkRateSps": 0.28, "ddkRegularityCv": 0.035, "mptSec": 0.9,
        "vtcEntropy": 0.018, "vtcSpread": 0.35, "stmProsodyRatio": 0.045,
        # Diagnostics that are tracked but not scored: still need a plausible
        # error scale so their MDC is meaningful in the baseline view.
        "centroidHz": 140.0, "noiseFloorDb": 1.5, "cppSdDb": 0.5,
    },
}

# ------------------------------------------------------------ perturbation
# Jitter and shimmer are only reported when the recording can support them:
# a clean periodic signal with enough cycles. Below the HNR gate the measures
# largely track recording noise (J Voice 2026, n=1611), so they are withheld
# rather than reported with a caveat.
PERTURBATION = {
    "min_hnr_db": 10.0,
    "min_cycles": 35,
    "period_outlier_ratio": 1.3,     # Praat-compatible cycle rejection
    "amplitude_outlier_ratio": 1.6,
}

# ------------------------------------------------------------------ Lombard
# Vocal level and pitch rise with background noise. Reported speech-level slopes
# run 0.24-0.65 dB/dB depending on level and noise type (Lazarus/ISO 9921 review
# 0.5-0.7; piecewise fit 0.24 below ~43 dBA and 0.65 above; ambulatory 0.54).
# Scoring raw level would reward a noisy cab, so level and pitch are adjusted by
# the measured noise floor before comparison.
LOMBARD = {
    "level_slope_db_per_db": 0.34,   # mid-point of the reported range
    "f0_slope_semitones_per_db": 0.055,
    "max_correction_db": 9.0,
    # Quiet-cab reference, replaced by the driver's own median floor as soon as
    # a baseline exists (their usual vehicle is the right comparison).
    "reference_floor_db": -56.0,
    "slope_bounds": (0.15, 0.60),
}

# Streaming utterance segmentation (server-side, energy + spectral gate).
UTTERANCE = {
    "frame_ms": 20,
    "speech_onset_db": 9.0,        # dB above adaptive noise floor
    "speech_onset_frames": 3,      # 60 ms of speech to trigger onset
    "speech_hangover_ms": 700,     # silence that closes an utterance
    "min_utterance_ms": 900,       # shorter -> discarded as a cough/noise
    "max_utterance_ms": 22_000,
}

QUALITY_GATE = {
    "min_duration_s": 1.0,
    "min_snr_db": 6.0,             # below this the turn is reported as unusable
    "low_snr_db": 15.0,            # below this confidence is reduced
    "max_clipping_pct": 1.5,
    "min_coverage": 0.25,          # fraction of the utterance that contains speech
}

SESSION_GATE = {
    "min_speech_seconds": 25.0,    # total voiced audio before a verdict is issued
    "min_turns": 3,
    "min_coverage": 0.45,          # weighted evidence coverage required
    "min_tasks": 6,                # of 10 protocol tasks
    # The conversation is judged by its own gate. Free speech is shorter and
    # less controlled than a task, so the requirement is stated in turns and
    # continuous seconds rather than borrowed from the task protocol.
    "conversation_min_speech_seconds": 45.0,
    "conversation_min_turns": 4,
    "conversation_min_coverage": 0.40,
}

# ---------------------------------------------------------- conversation
# The conversational check-in is the daily product; the ten-task protocol is
# the calibration and deep-measurement path. These numbers define the interview
# and the evidence it is expected to produce.
CONVERSATION = {
    "target_seconds": 210,          # aim for 3.5 minutes
    "max_seconds": 300,             # hard ceiling: five minutes
    "ideal_turns": 8,               # answered driver turns
    "min_turn_speech_seconds": 3.0,  # below this a turn is a word, not a sample
    "short_answer_words": 6,        # re-ask once when an answer is thinner
    "probe_budget": 3,              # total evidence follow-ups in one conversation
    "latency_warn_ms": 1200,        # response onset slower than this is noted
    "latency_alert_ms": 2400,       # ... and this is escalated
    "latency_min_ms": 150,          # ignore clicks
    "signature_min_features": 3,    # agreement needed before a pattern is named
}

# The scripted fallback questions, used only when no live model opened. The
# live conversation has no list at all: the model asks its own next question
# from what the driver just said. These stay because a check-in with no cloud
# model still has to run, and because `bench/conversation_check.py` scores the
# deterministic interviewer.
CONVERSATION_STAGES = [
    {
        "id": "rapport", "label": "Pre-trip and morning",
        "aim": "A low-stakes first sample: settled speech, no interrogation.",
        "ask": "Morning, {name}. Before we get into it — how did the pre-trip check on the vehicle go?",
        "note": "Rapport first so the opening sample is not guarded.",
    },
    {
        "id": "sleep", "label": "Sleep and rest",
        "aim": "Longest natural answer; feeds pitch range, rate and pause structure.",
        "ask": "How did you sleep last night — a proper block, or was it broken?",
        "note": "Sleep is the strongest self-reported antecedent of next-day impairment.",
    },
    {
        "id": "hours", "label": "Hours awake and breaks",
        "aim": "Time since sleep and time since a real break, in the driver's own words.",
        "ask": "How long have you been up, and when did you last get a proper break?",
        "note": "Acoustic timing degrades with sustained wakefulness, so the exposure matters.",
    },
    {
        "id": "body", "label": "Body check",
        "aim": "Symptoms the driver would normally push through.",
        "ask": "Anything physical this morning — headache, eyes, back, anything you'd normally just push through?",
        "note": "A symptom named here changes the recommendation, not the acoustics.",
    },
    {
        "id": "fuel", "label": "Food, water, medication",
        "aim": "Hydration, food and anything taken this morning.",
        "ask": "Have you eaten and had water? And anything you've taken this morning — medication, coffee, something for a cold?",
        "note": "Medication and caffeine are confounds for arousal and tremor; recorded, never scored.",
    },
    {
        "id": "load", "label": "What is on their mind",
        "aim": "Affective load in connected speech, and the words to compare against it.",
        "ask": "What's on your mind about today — passengers, traffic, something at home?",
        "note": "This is the turn where masking and ordinary venting separate.",
    },
    {
        "id": "demand", "label": "The shift ahead",
        "aim": "Route demands that change how conservative the call should be.",
        "ask": "What's the shift asking for today — long highway legs, a night finish, heat, tight turnarounds?",
        "note": "Demand context turns a score into a dispatch decision.",
    },
    {
        "id": "wrap", "label": "Energy and anything else",
        "aim": "A final, longer turn and the driver's own rating.",
        "ask": "Last one: energy for the next four hours, out of ten — and anything else I should know before you pull out?",
        "note": "Self-rating is kept beside the measurement, never substituted for it.",
    },
]

# ---------------------------------------------------------- readiness scoring
# Weights are opinionated product decisions, not empirical constants. They are
# exposed in the UI so a fleet safety officer can see what drove a verdict.
DIMENSIONS = [
    {
        "key": "pacing",
        "label": "Speech pacing",
        "weight": 0.24,
        "note": "Articulation rate, pause structure and diadochokinetic rate. "
                "Slowed speech and more pausing are the best-replicated "
                "correlates of sleep loss (SOMVOICE 2026; Sloboda 2018). This "
                "is a measure of pacing, not of mental workload.",
    },
    {
        "key": "activation",
        "label": "Vocal drive",
        "weight": 0.20,
        "note": "Speech level and arousal, corrected for background noise so "
                "that a loud cabin is not mistaken for an engaged driver.",
    },
    {
        "key": "stability",
        "label": "Voice quality",
        "weight": 0.22,
        "note": "Cepstral prominence, harmonics-to-noise ratio and (only when "
                "the signal supports it) cycle perturbation. Weighted by "
                "measured reliability rather than by face validity.",
    },
    {
        "key": "prosody",
        "label": "Prosodic range",
        "weight": 0.18,
        "note": "Pitch range and modulation depth. Flattened intonation is a "
                "reported correlate of fatigue, with substantial individual "
                "variation.",
    },
    {
        "key": "affect",
        "label": "Model affect",
        "weight": 0.16,
        "note": "Valence/arousal from a general-purpose speech model trained "
                "on acted and podcast speech. Reported as one weak channel, "
                "never as a diagnosis.",
    },
]

# Each measurement declares how to read it. `better` is the direction that
# indicates a healthy, fit-for-shift voice.
#   ref      = population reference band (lo, hi); inside the band scores 1.0
#   floor    = value at which the measurement scores 0.0
#   min_spread = smallest meaningful spread when deriving personal z-scores
MEASUREMENTS = {
    # ---- pacing
    "speechRateSps":         {"label": "Speech rate", "unit": "syl/s", "better": "+", "ref": (3.4, 5.6), "floor": (1.8, 7.4), "min_spread": 0.25},
    "articulationRateSps":   {"label": "Articulation rate", "unit": "syl/s", "better": "+", "ref": (4.0, 6.2), "floor": (2.2, 8.0), "min_spread": 0.3},
    "pauseRatio":            {"label": "Pause ratio", "unit": "", "better": "-", "ref": (0.12, 0.36), "floor": (0.0, 0.62), "min_spread": 0.04},
    "meanPauseMs":           {"label": "Mean pause", "unit": "ms", "better": "-", "ref": (180, 620), "floor": (60, 1400), "min_spread": 45.0},
    "onsetLatencyMs":        {"label": "Response latency", "unit": "ms", "better": "-", "ref": (250, 1200), "floor": (0, 3200), "min_spread": 90.0},
    "ddkRateSps":            {"label": "DDK rate", "unit": "syl/s", "better": "+", "ref": (3.2, 6.4), "floor": (1.2, 9.0), "min_spread": 0.3},
    "ddkRegularityCv":       {"label": "DDK regularity", "unit": "CV", "better": "-", "ref": (0.06, 0.30), "floor": (0.0, 0.65), "min_spread": 0.03},
    # ---- activation
    "arousal":               {"label": "Arousal (model)", "unit": "", "better": "+", "ref": (0.30, 0.80), "floor": (0.0, 1.0), "min_spread": 0.05},
    # Absolute dBFS depends on microphone gain and distance, not only on the
    # driver: a correct, clear voice into a low-gain input measures -50 dBFS. It
    # is therefore reported but only scored against the driver's own baseline,
    # where the recording chain is held constant.
    "energyMeanDb":          {"label": "Speech level", "unit": "dBFS", "better": "0", "ref": (-34, -14), "floor": (-56, -6), "min_spread": 1.6, "personal_only": True},
    "energyDynamicRangeDb":  {"label": "Loudness range", "unit": "dB", "better": "+", "ref": (6, 22), "floor": (1, 32), "min_spread": 1.4},
    # ---- stability
    "jitterPct":             {"label": "Jitter (detrended)", "unit": "%", "better": "-", "ref": (0.10, 1.60), "floor": (0.0, 4.5), "min_spread": 0.12},
    "shimmerPct":            {"label": "Shimmer (detrended)", "unit": "%", "better": "-", "ref": (1.5, 9.0), "floor": (0.3, 18.0), "min_spread": 0.6},
    "hnrDb":                 {"label": "Harmonics-to-noise", "unit": "dB", "better": "+", "ref": (8, 26), "floor": (0, 34), "min_spread": 1.1},
    "cppDb":                 {"label": "Cepstral peak prominence", "unit": "dB", "better": "+", "ref": (9, 22), "floor": (1, 26), "min_spread": 0.8},
    "cppsDb":                {"label": "Smoothed cepstral prominence", "unit": "dB", "better": "+", "ref": (8, 20), "floor": (1, 25), "min_spread": 0.8},
    # No published reference band exists for these in a shift-work population,
    # so they are scored *only* against the driver's own history (see
    # `personal_only`). Until a baseline exists they are reported, not scored —
    # inventing a population cut-off would be exactly the false precision this
    # project is trying to avoid.
    "cppsLevelNorm":         {"label": "Prominence (level-normalised)", "unit": "dB", "better": "+", "ref": (20, 46), "floor": (0, 70), "min_spread": 1.0, "personal_only": True},
    "vtcEntropy":            {"label": "Articulatory coordination", "unit": "", "better": "+", "ref": (0.70, 0.97), "floor": (0.30, 1.0), "min_spread": 0.02, "personal_only": True},
    # Duration of a requested ~5 s sustained phonation. This is a task-completion
    # and respiratory-support proxy, not a clinical maximum phonation time.
    "mptSec":                {"label": "Sustained phonation", "unit": "s", "better": "+", "ref": (3.8, 7.2), "floor": (2.0, 9.0), "min_spread": 0.8},
    # ---- prosody
    # Pitch level has no preferred direction: it is the departure from the
    # driver's own median (a marked drop or rise both matter) that is scored.
    "f0Median":              {"label": "Pitch level", "unit": "Hz", "better": "0", "ref": (85, 230), "floor": (60, 320), "min_spread": 0.045},
    "f0SemitoneRange":       {"label": "Pitch range", "unit": "st", "better": "+", "ref": (4.0, 9.0), "floor": (0.6, 13.0), "min_spread": 0.5},
    "f0StdSemitones":        {"label": "Pitch variability", "unit": "st", "better": "+", "ref": (1.2, 3.2), "floor": (0.2, 5.0), "min_spread": 0.18},
    "stmProsodyRatio":       {"label": "Prosodic modulation share", "unit": "", "better": "0", "ref": (0.40, 0.90), "floor": (0.05, 0.99), "min_spread": 0.04, "personal_only": True},
    "dominance":             {"label": "Dominance (model)", "unit": "", "better": "+", "ref": (0.25, 0.85), "floor": (0.0, 1.0), "min_spread": 0.05},
    # ---- affect
    "valence":               {"label": "Valence (model)", "unit": "", "better": "+", "ref": (0.20, 1.0), "floor": (-0.2, 1.0), "min_spread": 0.05},
    "stressIndex":           {"label": "Tension index", "unit": "", "better": "-", "ref": (0.0, 0.45), "floor": (0.0, 0.95), "min_spread": 0.05},
}

# Which measurements roll up into which dimension, and how much each contributes.
DIMENSION_MEASUREMENTS = {
    "pacing":     {"articulationRateSps": 0.28, "pauseRatio": 0.22, "ddkRateSps": 0.20, "speechRateSps": 0.12, "meanPauseMs": 0.10, "ddkRegularityCv": 0.08},
    "activation": {"arousal": 0.34, "energyMeanDb": 0.28, "energyDynamicRangeDb": 0.20, "mptSec": 0.18},
    "stability":  {"cppsDb": 0.30, "hnrDb": 0.28, "jitterPct": 0.15, "shimmerPct": 0.12, "vtcEntropy": 0.15},
    "prosody":    {"f0SemitoneRange": 0.30, "f0StdSemitones": 0.24, "f0Median": 0.18, "dominance": 0.13, "stmProsodyRatio": 0.15},
    "affect":     {"valence": 0.46, "stressIndex": 0.38, "arousal": 0.16},
}

# Verdict bands applied to the fused 0-100 score.
TIERS = [
    {"tier": "green", "min": 82.0, "label": "Cleared", "colour": "green",
     "summary": "Vocal evidence is consistent with an alert, fit-for-shift state."},
    {"tier": "amber", "min": 62.0, "label": "Advisory", "colour": "amber",
     "summary": "Vocal evidence shows a measurable shift from baseline."},
    {"tier": "red", "min": 0.0, "label": "Review", "colour": "red",
     "summary": "Vocal evidence indicates a substantial readiness concern."},
]

# ---------------------------------------------------------------- congruence
CONGRUENCE = {
    "positive_lexical_min": 0.18,
    "negative_lexical_max": -0.18,
    "flat_affect_st_max": 3.2,
    "flat_affect_deficit": 0.55,    # fraction of baseline pitch range below
    "high_activation_min": 0.55,
    "delay_latency_ms": 2400,
    "delay_pause_ratio": 0.46,
    # Direction of each feature under sleep loss, from the published studies in
    # RESEARCH.md. A personal baseline decides whether the direction actually
    # moved; the signatures only say which way is "worse" in the literature.
    "fatigue_signature": {
        "f0Median": "-",
        "f0SemitoneRange": "-",
        "articulationRateSps": "-",
        "hnrDb": "-",
        "shimmerPct": "+",
        "pauseRatio": "+",
    },
}

# Lexical polarity lexicon. Deliberately small, transparent and auditable —
# it is a congruence cue, never a sentiment classifier.
LEXICON = {
    "good": 1.0, "great": 1.2, "fine": 1.0, "okay": 0.6, "ok": 0.6, "alright": 0.6,
    "ready": 0.9, "well": 0.8, "well-rested": 1.2, "fresh": 1.0, "sharp": 1.0,
    "calm": 0.8, "relaxed": 0.9, "happy": 1.1, "steady": 0.8, "normal": 0.4,
    "energised": 1.0, "energized": 1.0, "alert": 1.0, "solid": 0.8, "smooth": 0.7,
    "slept": 0.4, "rested": 1.0, "confident": 1.0, "easy": 0.7, "clear": 0.7,
    "tired": -1.0, "exhausted": -1.4, "knackered": -1.3, "shattered": -1.3,
    "sleepy": -1.1, "drowsy": -1.1, "rough": -0.9, "bad": -1.0, "terrible": -1.4,
    "awful": -1.4, "horrible": -1.3, "struggle": -0.9, "struggling": -1.0,
    "stress": -1.0, "stressed": -1.0, "anxious": -1.1, "worried": -1.0,
    "sick": -1.2, "unwell": -1.2, "headache": -1.0, "migraine": -1.2,
    "pain": -1.1, "sore": -0.8, "late": -0.5, "heavy": -0.6, "long": -0.4,
    "busy": -0.3, "traffic": -0.4, "delay": -0.5, "delays": -0.5, "jam": -0.6,
    "nightmare": -1.2, "chaos": -0.9, "noisy": -0.5, "cold": -0.4, "hot": -0.4,
    "boring": -0.6, "slow": -0.5, "quiet": -0.3, "nothing": -0.4, "hard": -0.6,
    "not": -0.9, "no": -0.7, "never": -0.8, "barely": -0.7, "hardly": -0.6,
    "little": -0.4, "less": -0.4, "need": -0.3, "wish": -0.4, "worse": -1.0,
}

FILLERS = {"um", "uh", "erm", "ah", "hmm", "mm", "like", "y'know", "uhh", "ahh"}

# ------------------------------------------------------------------ runtime
RUNTIME = {
    "host": "127.0.0.1",
    "port": 8817,
    "max_utterance_one_inflight": 1,
}
