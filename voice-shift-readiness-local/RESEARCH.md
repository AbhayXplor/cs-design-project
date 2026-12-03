# Research record

What was investigated before any of this was built, what it changed, and what was
rejected. Cut-off: November 2026. Every claim below is either measured in this
repository (`ai-engine/bench/`) or cited to a source listed at the end.

---

## 1. The problem, stated precisely

The original application asks a driver three questions and produces a 0–100
"shift readiness" score. Two things make that hard to do honestly:

1. **Speech emotion labels are weak supervision.** Consensus accuracy on
   naturalistic corpora is poor. The Interspeech 2025 SER Challenge baseline
   reaches F1-macro **0.329** on categorical emotion and CCC of **0.623 / 0.638 /
   0.477** for arousal / valence / dominance; the winning ensemble reached an
   average CCC of **0.608**. A four-class "emotion" reading is therefore close to
   noise, while continuous arousal/valence regression is meaningfully better.
2. **Absolute thresholds do not transfer between people.** Baseline F0 spans
   roughly 85–230 Hz across adults, and habitual loudness varies by >10 dB. Any
   fixed cut-off ("pitch < 100 Hz means tired") is a demographic classifier, not
   a fatigue detector.

The product decision that follows: **score deviation from the individual's own
baseline on continuous dimensions, and report how much evidence supported each
number.** That is what `engine/fusion.py` implements.

---

## 2. Speech emotion recognition — what is actually usable

| Family | Example | Strength | Weakness for this product |
| --- | --- | --- | --- |
| SSL fine-tune, categorical | WavLM/HuBERT/Whisper ensembles (IS25 winners) | Best F1 available | 1–2 GB per model; category granularity is noisy |
| SSL fine-tune, dimensional | `audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim` | Continuous A/D/V, maps onto circumplex axes | CC BY-NC-SA (non-commercial); 12-layer pruned large is ~500 MB |
| Compact CNN/attention | ResLSTM-SA (Interspeech-style tiny models) | ~0.05 M parameters, UAR 0.65 on RAVDESS | Trained on acted corpora; weak on naturalistic speech |
| Compression of SSL | layer pruning + distillation + quantisation (2025) | 9–17× smaller, 3.9–8.6× faster, ~91 % SER accuracy retained | Needs a training pipeline to reproduce |
| Hand-crafted + classical ML | eGeMAPS-style features + SVM/KNN | Tiny, explainable, CPU-only | Accuracy ceiling on affect; strong on *fatigue/stress* proxies |

**Chosen:** one dimensional SSL model (arousal/dominance/valence) **plus** a
hand-written acoustic feature layer. The features are not a fallback — they are
the part that is explainable, licence-free, and fast enough to run on every turn.

The tiny-model route was seriously considered. It is attractive on paper
(0.05 M params), but its reported UAR comes from RAVDESS, an acted corpus; there
is no evidence it transfers to a tired driver at 06:40. Using a weak model as the
primary signal would repeat the original app's mistake of confident-sounding
outputs with no evidential basis.

**Implemented:** `engine/ser.py` (reconstructs the regression head, because
`transformers>=5` removed `Wav2Vec2ForSpeechClassification`), `engine/dsp.py`.

---

## 3. Fatigue and stress markers that hold up

Across the stress, depression and fatigue literature the recurring acoustic
markers are:

- **Voice quality:** jitter (cycle-to-cycle period perturbation), shimmer
  (amplitude perturbation), harmonics-to-noise ratio, cepstral peak prominence.
  HNR is the most consistently reported single marker of vocal fatigue; sleep
  deprivation studies show significant HNR change before other measures move.
- **Prosody:** reduced F0 range (flat affect), reduced F0 variability, lower
  mean F0, reduced pitch declination.
- **Timing:** slower articulation rate, longer and more frequent pauses, longer
  voiced-segment duration, increased response latency — the "psychomotor
  retardation" cluster that dominates DAIC-derived work.
- **Energy:** reduced loudness, compressed dynamic range, reduced variability.

Two engineering consequences shaped the implementation:

1. **Jitter and shimmer are defined on sustained phonation.** Computed naively
   frame-to-frame over running speech they report intonation as pathology: the
   first implementation here measured 2.4 % "jitter" on clean synthetic speech
   purely from estimator noise and prosody. Fixed by (a) median-smoothing the F0
   track, (b) restricting the measure to contiguous voiced runs, and
   (c) removing a fitted local linear trend before taking the residual. Same
   audio, same speaker: 2.4 % → 0.82 %.
2. **HNR needs the right correlation.** The autocorrelation *peak height* under-
   reports periodicity by ~6 dB because of window taper. Using the energy-
   normalised correlation over the overlapping segment at the chosen lag (the
   quantity HNR is defined on) gives values in the expected 8–20 dB range.

**Implemented:** `dsp.voice_quality`, `dsp._run_perturbation`, `_acf_pitch`.

---

## 4. DAIC-WOZ: what it gives us, what it does not

- 189 sessions, 7–33 minutes each (mean 16), semi-structured interviews by an
  animated interviewer ("Ellie") with a human wizard, plus transcripts,
  questionnaire scores and facial features.
- **Licence: research only.** The End-User Licence Agreement must be signed and
  returned; the data may not be used commercially and may not be redistributed.
  Access to the download page does not itself grant a licence. The corpus also
  cannot be embedded in a shipped product.
- Therefore: **no DAIC audio or annotations are used or redistributed here.** The
  contribution taken from that line of work is *protocol design* — a warm-up
  turn, an open affective probe, then a wrap-up, with a small number of long
  answers preferred over many short ones — plus the specific behavioural markers
  above. That is why `engine/protocol.py` asks exactly three questions and
  re-prompts once if an answer is too short to measure.
- Anyone extending this with the corpus must sign the EULA and keep it out of
  the shipped build; the scoring code would then train a *population prior* to
  complement the personal baseline.

---

## 5. Audio front-end choices

| Need | Options | Decision |
| --- | --- | --- |
| VAD | Silero (MIT, ~1 MB), WebRTC VAD, energy+spectral | Own two-feature gate (energy + spectral flatness, two-pass noise floor, hysteresis). No model download, no extra dependency, and it exposes the frame energies the pause analysis needs anyway |
| ASR | Whisper via `openai-whisper` / `faster-whisper` / `whisper.cpp` | `faster-whisper` `small.en`. All three are MIT and share weights, so WER is equivalent; faster-whisper is ~4× the PyTorch reference and needs only ~0.5 GB VRAM on this class of GPU. Measured here: **281 ms** warm for a 3 s utterance on the 4060 |
| Feature extraction | openSMILE, Praat/parselmouth, librosa | Own NumPy/SciPy implementation. openSMILE is free for research but commercially licensed; Praat is GPL. Neither can be shipped in a product without strings attached, and both are far heavier than the ~15 features we consume |
| Resampling | polyphase vs FFT | Polyphase when the up/down ratio is small; FFT otherwise. 22050→16000 needs 320/441, where `resample_poly` is ~1 s for 18 s of audio versus ~10 ms for the FFT path |

**Measured on the target machine** (i7-13620H, RTX 4060 Laptop 8 GB, 64 GB RAM):

| Stage | Time | Notes |
| --- | --- | --- |
| DSP feature extraction | ~280 ms | 17.7 s utterance, 100 frames/s, CPU |
| Affect regression | 191 ms first, **42 ms** warm | CUDA fp16, 446 MB peak VRAM |
| ASR small.en | 480 ms first, **281 ms** warm | CUDA fp16, ~330 MB VRAM total with affect |
| Whole turn, end to end | **350–530 ms** | inside the 700 ms silence window the protocol already waits for |

---

## 6. Methods adopted beyond the standard pipeline

These are the parts that make the assessment defensible rather than decorative.

1. **Robust personal baseline.** Median and MAD per feature over the driver's
   prior sessions (minimum 3, full calibration at 7), with user-excludable
   sessions. MAD rather than standard deviation so one bad night cannot move the
   reference.
2. **Directional z-scoring with three measurement semantics.** Higher-is-better,
   lower-is-better, and *departure-is-worse* (pitch level, speech level). The
   third kind is what lets a marked pitch drop be penalised without claiming
   that low voices are bad.
3. **Evidence coverage instead of defaults.** A dimension with no measurement is
   *excluded*, not set to 50. The first version of this engine reported
   "arousal 0.00" whenever the affect model was unavailable, which silently
   scored every driver as maximally subdued — exactly the failure mode the
   original app had with its hard-coded 125 Hz fallback.
4. **Confidence as a veto.** `confidence = coverage × √quality × agreement`, and
   below 0.45 coverage the verdict is `insufficient_evidence` with a list of
   what is missing. Verified: a two-turn session with 2.8 s of speech returns no
   score at all.
5. **Recording-quality gate.** SNR from the VAD floor, clipping ratio, level
   stability, speech coverage, and a high-noise-room test. Quality multiplies
   every measurement's confidence rather than being mentioned in a footnote.
6. **Bimodal congruence.** Lexical polarity from the transcript compared with
   acoustic activation and pitch range produces four readings: congruent,
   masking suspected (positive words, flat delivery), cognitive delay (long
   pauses/latency), normal venting (negative words, lively delivery). This is
   the DAIC "words vs voice" idea with explicit thresholds in
   `config.CONGRUENCE`, not a model guess.

---

## 7. What was rejected, and why

- **LLM-authored scores.** The original app let the model emit
  `shiftReadinessScore` directly. Nothing downstream could audit it. Every number
  here is an arithmetic function of a named measurement.
- **Absolute population thresholds as the primary basis.** They remain only as
  the uncalibrated fallback, are capped at 92 % of maximum, and are labelled
  `basis: population` in the UI.
- **Commercial research models without a licence path.** openSMILE and the
  audEERING checkpoints are flagged in the runtime panel. The affect model is
  CC BY-NC-SA: fine for research and evaluation, **not** for a shipped commercial
  product without a licence from audEERING. `faster-whisper`/Whisper and all
  feature code here are MIT/original.
- **A local conversational LLM.** A 3–4 B parameter model plus TTS would have
  added ~3 GB of VRAM and a second failure mode to save one layer of scripting.
  The interviewer is a deterministic protocol, which also makes the dialogue
  reproducible in tests.

---

## 8. Limits worth stating in the product

- Reference bands are literature-derived, not fitted to a labelled fleet cohort.
  Weights (24/22/20/18/16) are explicit product decisions, shown in the UI.
- Content still leaks into timing features. The protocol mitigates this by asking
  the same three questions every shift.
- Jitter/shimmer are now measured on individual glottal cycles with
  Praat-compatible outlier rejection, on sustained vowels only and only above an
  HNR gate; the earlier frame-level proxy was replaced. It is still an
  independent implementation, not a certified Praat equivalent.
- One microphone, one distance. A windscreen and a fixed head position would
  materially improve SNR; the quality gate reports the consequence instead of
  pretending it does not exist.

---

## 9. Re-verification, November 2026

Everything above was written before the protocol was rebuilt. This pass re-read
it against the shipped code, checked the load-bearing citations again, and
re-derived the formulas. Four things changed as a result. Nothing was added to
make the product look more novel; three of the four changes remove a number the
implementation had no right to.

### 9.1 Citations that were checked again

| Claim | Status |
| --- | --- |
| Automated DDK agrees with manual raters at r = .98, retest r = .95 | Confirmed — Wav2DDK, *JSLHR* 66(8S), 2023 (n = 970 assessments, 7,919 longitudinal) |
| Sleep deprivation changes read-speech acoustics, 20 s of speech | Confirmed as a corpus/method — SOMVOICE, Martin et al., **LREC 2026** (not Interspeech; the comment in `config.py` was corrected) |
| IS25 SER baseline: F1-macro 0.329, CCC 0.623 / 0.638 / 0.477 | Confirmed from the challenge paper |
| Lombard slope in the 0.24–0.65 dB/dB range | Confirmed — Lazarus/ISO 9921 review 0.5–0.7; piecewise fit 0.24 below ≈43 dBA and 0.65 above; ambulatory mean 0.54 |
| "Twice as loud" produces roughly +9 dB | Retained as a plausibility band only (4–16 dB), because the product does not control distance or device |
| Wing–Kristofferson applies to self-paced, not paced, responding | Retained; the implementation refuses the decomposition when lag-1 covariance is positive |

### 9.2 Corrections made to the implementation

1. **The replicate SEM was 33 % too small.** `replicate_error` stores
   |x₁ − x₂|/√2 per session. Under Gaussian error that is a half-normal draw
   whose *median* is 0.6745·SEM, so using it directly understated the error and
   tightened the MDC by the same factor. The baseline now scales the median by
   1/0.6745. Change detection is deliberately more conservative as a result.
2. **Absolute speech level is no longer scored against a population band.**
   dBFS depends on microphone gain and distance; a clear voice into a low-gain
   input measured −50 dBFS and was scored as reduced vocal drive. Level is now
   reported always and scored only against the driver's own baseline, where the
   chain is held constant.
3. **Metronome bleed can no longer be counted as speech.** The clicks leave
   through the speakers and land exactly on the beat, which would produce perfect
   synchrony for a silent driver. The onset envelope for paced tasks is now
   band-limited below the click (2.6 kHz) instead of trying to recognise the beep
   — a real syllable can sit on top of it. Unpaced tasks keep full bandwidth,
   because at maximum rates the high-frequency burst is what separates syllables.
4. **The live "too quiet" status is relative now.** It compared absolute dBFS
   with a fixed −44 dB cut and averaged the last 0.5 s, which in a paced run is
   mostly the gap between syllables; the onset gate had the same absolute cut and
   could refuse to open a recording on a low-gain microphone at all. Both are now
   judged against the measured room floor.

### 9.3 What the re-check did *not* change

- The five weighted dimensions are still an opinionated product decision, not an
  empirically fitted model. They remain visible, with weights, in the report.
- No capacity index was introduced. The tolerance threshold, peak rate, reserve
  and timing split remain primitives because no dataset supports weighting them.
- The joint (multivariate) personal-deviation layer and the planner remain
  implemented and described as experimental; neither gates a verdict.
- There is still no evidence linking any of this to driving outcomes. That is a
  property of the literature, not of the implementation, and the product says so.

---

## Sources

- Real-time SER with deep learning and augmentation, *Artificial Intelligence
  Review* (2024) — CNN+BiLSTM over MFCC/ZCR/RMS/chroma.
- Wav2Vec 2.0 compression for edge SER/SSR, *Multimedia Tools and Applications*
  (2025) — 9–17× size reduction, 3.87–8.57× CPU speed-up, ~91 % accuracy retained.
- Interspeech 2025 SER Challenge in naturalistic conditions — baseline CCC
  0.623/0.638/0.477; winner CCC 0.6076.
- Pitch Contour Model with cross-attention (Interspeech 2025).
- Review of automatic estimation of emotions in speech, *Applied Sciences* (2025).
- Driver speech emotion recognition fusing log-Mel and acoustic features,
  *Expert Systems with Applications* (2026).
- Acoustic/prosodic features and physiological stress, *Scientific Reports* (2024)
  — F0 and voiced-segment rate rise under stress.
- Measuring negative emotions and stress through acoustic correlates: systematic
  review (2024) — pauses, HNR, L/H ratio, CPP, jitter definitions.
- Vocal-source biomarkers for depression (Interspeech) — jitter, shimmer, HNR
  track clinical improvement.
- HNR as a speech biomarker for fatigue, KNN classification (PMC) — significant
  HNR change after one night of sleep loss.
- Association between acoustic features and anxiety/depression symptoms across
  the lifespan (PMC, 2021) — F0 range and rate reductions.
- DAIC-WOZ Database, USC ICT — corpus description and End-User Licence Agreement
  (research-only, no redistribution).
- `SYSTRAN/faster-whisper` (MIT) — GPU benchmark table; `ggml-org/whisper.cpp`
  (MIT).
