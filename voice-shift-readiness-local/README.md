# Shift Note — local voice readiness

A driver shift-readiness console in which **all audio analysis and inference runs
on this machine**. No Gemini, no cloud calls, no audio leaves the laptop.

The original Gemini application lives in the parent folder and is unchanged.
This folder is an independent, offline engine plus its own UI.

---

## What runs where

```
browser (port 3100)                  python engine (port 8817, loopback)
─────────────────────                ───────────────────────────────────
mic 16 kHz ── WebSocket ────────────► task-gated capture (10 tasks, 90 s)
◄── metronome schedule ──────────────  (the engine owns the click timing)
                                      DSP features (F0, jitter, shimmer,
                                      HNR, CPP/CPPS, MFCC coordination,
                                      modulation, DDK, timing, quality)
                                      affect model (arousal/dominance/valence)
                                      ASR (faster-whisper small.en)
                                      capacity: onset/synchrony analysis,
                                      tolerance curve, timing decomposition
◄──── verdict + evidence ───────────── fusion: MDC-gated personal deviation
                                      + joint (multivariate) pattern layer
                                      + decision-theoretic protocol planner
```

`server.ts` starts the Python engine automatically if one is not already
listening, so `npm run dev` is the only command needed.

---

## Two check-ins: the conversation is the daily one

The product is a **conversation**: three to five minutes, about eight exchanges,
and no script. The co-pilot hears what the driver says, reacts to it, and asks
its own next question from that answer — it will come back to a bad night, a
late finish, or something that hurt, instead of marching through a list. It
speaks out loud, asks one question at a time, waits through pauses, and follows
up when the voice disagrees with the words. Every answered turn is measured and
merged into one measurement-level verdict (MDC-gated against the driver's own
baseline, noise-corrected, coverage-checked) — the model conducts, the engine
judges.

The **ten-task protocol is the calibration and deep-measurement path**. The
first seven usable sessions come from it, because a controlled task measures
each dimension with comparable evidence (a sustained vowel is the only honest
place for cycle perturbation; the paced ladder is the only place for capacity).
Once the baseline is calibrated, the daily check is the conversation and the
protocol stays available as the deep check. The Today screen chooses accordingly.

Conversation-only evidence, reported but never invented: per-turn audit stamps
(pitch, level, pause share, response onset, words vs voice), a congruence
consensus across turns, a response-onset summary, and a fatigue-signature
agreement count over six literature-reported features. A masking turn can hold a
verdict at *Advisory* and repeated hesitation can escalate to *Review*; neither
rule can change the score or promote a tier. Capacity and the repeated-sentence
check are explicitly marked not-run, not guessed.

## First run

Requirements: Node 18+, Python 3.11+, an NVIDIA GPU with CUDA 12 for GPU
inference (the engine falls back to CPU automatically).

```bash
npm install
cd ai-engine
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt torch \
  --index-url https://download.pytorch.org/whl/cu126
cd ..
npm run dev            # UI on http://localhost:3100, engine on :8817
```

The first start downloads two checkpoints (~1 GB total):
`audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim` and
`faster-whisper small.en`. Subsequent starts load them in ~18 s.

## Demo profile

The driver list ships with **Demo driver — synthetic baseline**, which has nine
assessments and a calibrated personal baseline already in place. Select it and
press *Begin check-in* to see the full experience — MDC-gated deviations against
a personal median, the capacity ladder, the joint pattern layer, the report —
without recording anything first.

The nine sessions are not hand-written: `ai-engine/bench/make_demo_profile.py`
runs this engine over a synthetic speaker (parametric vowel, syllable trains on
the click grid, the bundled SAPI passage) and saves what the engine actually
said, session by session, each assessed against the baseline that existed at the
time. Everything in the demo record therefore comes from the same code path as a
real check-in. The audio is not human, which is why the profile is labelled
`synthetic baseline — not a person` in the driver list and carries a `demo data`
badge in the console and on every report.

A check-in recorded while the demo profile is selected joins that profile's
history like any other session; *Reset demo data* in the banner restores the
shipped nine and removes anything added to it.

## Commands

| Command | Purpose |
| --- | --- |
| `npm run dev` | app + engine |
| `npm run engine` | engine only (for a second terminal, or `NO_ENGINE=1 npm run dev`) |
| `npm run lint` | TypeScript check |
| `npm run build` | production bundle |
| `npm run bench` | end-to-end engine benchmark |

## The 2–3 minute protocol

The check-in is ten tasks and 90 s of recording (about 2 min 30 s including
instructions). Every task exists to answer one question, and the report never
looks at a number that no task supports.

| # | Task | Length | What it answers |
| --- | --- | --- | --- |
| 1 | Sustained vowel | free, 5 s | Pitch, harmonic structure, cycle perturbation (the only task where jitter/shimmer are interpretable) |
| 2 | Read passage | free, 9 s | Rate, articulation, coordination, affect — the anchor for everything else |
| 3 | Same passage, twice as loud | free, 9 s | Did the input chain respond? A doubling of effort should give roughly 9 dB |
| 4–7 | Paced `pa-ta-ka`, 4.0 → 6.4 syllables/s | 9 s each, fixed | Where the rhythm breaks: a tolerance threshold, synchrony spread, drift. Four unscored clicks set the tempo first |
| 8 | All-out `pa-ta-ka` | 10 s, fixed | Maximum repetition rate, the best-evidenced brief speech-motor measure |
| 9 | Self-paced continuation | 12 s, fixed | Timing noise split into central clock and motor execution, and drift inside one steady bout |
| 10 | The passage again | free, 9 s | After-effort comparison; also the within-session repeat that estimates measurement error |

Paced tasks are *fixed-length*: the engine records from the first frame and
sends the metronome schedule, so the denominator is identical every time and the
client cannot fall out of step with the analysis. The click schedule lives in
the engine (`engine/protocol.py: click_spec`) and reaches the browser in the
`task_armed` message, so playback and scoring cannot disagree.

Each paced run opens with four quieter **count-in** clicks at the tempo of that
run, then the scored beats begin. The count-in is not analysed: it exists so the
driver hears the speed rather than inferring it, and so the first scored beat
arrives on a known pulse instead of on a page change. During the run the screen
shows the syllable that is due (`pa` → `ta` → `ka`) on every beat, not a bare
row of ticks.

The click is a short 2.6 kHz tone, above the 1 kHz band the onset envelope is
measured in, so speaker bleed is filtered out before it can be counted as a
syllable (`bench/capacity_check.py` mixes a click louder than the voice into
every beat and checks that the rate is unchanged). Headphones remove the
problem entirely.

The ordering is deliberate: the vowel and passage are resting references, the
ladder is the demand, and the second passage is measured against the first on
the same microphone minutes apart.

## Engine checks

```bash
cd ai-engine
.venv/Scripts/python bench/smoke.py --models      # features, dimensions, verdict
.venv/Scripts/python bench/baseline_check.py      # personal-baseline discrimination
.venv/Scripts/python bench/capacity_check.py      # 14 capacity-mathematics checks
.venv/Scripts/python bench/protocol_check.py      # synthetic degradations, Lombard, MDC
.venv/Scripts/python bench/mic_check.py           # input gain, paced gaps, loud room
.venv/Scripts/python bench/make_demo_profile.py   # regenerate the demo profile
.venv/Scripts/python bench/innovation_check.py    # joint-pattern calibration + planner
.venv/Scripts/python bench/e2e_live.py            # full protocol against the live engine
.venv/Scripts/python bench/ws_client.py           # streaming session against a live engine
.venv/Scripts/python bench/diag.py                # per-stage timing
```

`bench/capacity_check.py` is the one to run after touching `capacity.py`. It
builds synthetic syllable trains with a known onset rate, drift, synchrony
spread, tolerance threshold, timing-noise split, loudness gain and silence, then
checks that each estimator recovers the planted value (14/14 pass).

`bench/mic_check.py` is the regression test for the microphone handling. The
same synthetic voice is fed to the recorder at two input gains 22 dB apart, as a
burst train with gaps, and under a loud room. It asserts that a low-gain input is
never reported as a quiet driver, that a paced take with gaps is never reported
as quiet, and that silence is never reported as good. Both settings must produce
an analysed take, because dBFS is a property of the input gain, not of the voice.

`bench/protocol_check.py` is the regression test for what the report claims to
measure. Twelve checks on synthetic audio: a degraded voice scores lower and its
pa-ta-ka is slower; the same voice speaking louder in a noisy room is corrected
(4.6 dB of level, 0.74 st of pitch, from the session's median noise floor) and
does not score higher; identical repeat takes stay silent while an altered one is
flagged; a 0.05 dB change sits under the MDC and a 9 dB drop over it; two tasks
abstain; a poor-quality session stays out of the baseline. The fixtures are
parametric, so this shows the pipeline responds to the changes it claims to
measure — not that it detects fatigue in a real driver.

`bench/e2e_live.py` drives the real engine over its WebSocket with Windows SAPI
speech assembled at protocol timing. It is an integration test, not validation:
the speech is synthetic in content and pacing, so it proves the plumbing, the
models and the arithmetic, not the clinical behaviour.

`bench/innovation_check.py` is the one to run after touching the scoring layer.
It checks 300 null sessions against the joint threshold (reported false-alarm
rate), the effect-size window where the joint layer sees a shift the marginal
rule does not, off-manifold detection of a never-seen combination, contradiction
detection, the planner's task choice, and that an empty session still abstains.

---

## Architecture

Seven files carry the engine. Read them in this order.

| Module | Responsibility |
| --- | --- |
| `ai-engine/engine/config.py` | Every threshold, weight, reference band, prior and task definition. Nothing numeric is hidden in the algorithms. |
| `ai-engine/engine/dsp.py` | Praat-free, openSMILE-free measurement: VAD, F0, perturbation, cepstral prominence, spectral shape, coordination, modulation, DDK, quality. |
| `ai-engine/engine/analysis.py` | Task-aware profile per recording: a sustained vowel is not analysed like a read sentence. Emits the feature dict, the burst-level rhythm series and the per-stage timings. |
| `ai-engine/engine/capacity.py` | The capacity ladder: onset detection, sequential beat matching, logistic tolerance curve, all-out peak, Theil–Sen drift, Wing–Kristofferson timing split, effort comparison. Every output is a primitive. |
| `ai-engine/engine/baseline.py` | Personal reference: median/MAD, spread floored at measurement error, SEM (from within-session repeats where available), MDC, reliability, trend, and the fitted joint model. |
| `ai-engine/engine/fusion.py` | Marginal scoring: oriented personal z, MDC gating, five weighted dimensions, coverage, confidence veto. |
| `ai-engine/engine/assessment.py` | Session assembly: weighted merge across tasks, Lombard correction, one scoring pass, error propagation, repeat consistency, findings. |

Two research modules sit on top and cannot change the score:

| Module | Responsibility |
| --- | --- |
| `ai-engine/engine/deviation.py` | Joint personal deviation: dimension-level D² against the driver's own shrunk correlation, off-manifold split, contribution attribution, contradiction detector, leave-one-out calibration. Emits findings and two flags only. |
| `ai-engine/engine/adaptive.py` | Expected-information-gain task selection: ranks remaining tasks by the expected reduction in tier-decision entropy per second of recording, and states a stopping rule. Advisory. |

## How a score is produced

1. Each recording is segmented, then measured (see `engine/config.py` for every
   threshold and weight).
2. Each measurement is compared with the driver's own median and spread if a
   baseline exists, otherwise with a literature-derived reference band.
3. A difference smaller than that measurement's **minimum detectable change**
   (`MDC = 1.96·√2·SEM`) is scored as *unchanged*, not as a small move.
4. Five weighted dimensions are fused; dimensions without evidence are excluded
   and lower confidence rather than the score.
5. `confidence = coverage × √quality × agreement`. Below 0.45 coverage the result
   is `insufficient_evidence` and no score is shown.
6. Every recommendation names the measurement that produced it.

The score itself is arithmetic on named measurements. The joint layer, the
capacity block and the planner are reported beside it and never overwrite it.

### Where the error term comes from

SEM used to be the between-session SD, which is circular: that SD already
contains the day-to-day change the detector is looking for, so MDC came out at
2.77× the total spread and almost nothing could clear it. Now:

1. The passage is read twice in the same session. `|Δ|/√2` is an estimate of
   that feature's SEM, dominated by measurement error rather than by state.
2. The baseline takes the median of that estimate across sessions once at least
   three sessions carry one, floored at a quarter of the between-session SD, so a
   single lucky repeat cannot collapse the MDC.
3. With fewer sessions it falls back to the between-session SD and *says so*
   (`semSource`, `semInflated`) rather than presenting an inflated error as
   measured.
4. Two numerically identical readings are treated as `degenerate` and discarded:
   they carry no error information, and a zero SEM would make every later
difference look real.

### Capacity, and why there is no capacity score

`capacity.py` reports the tolerated pace (`r*`), the all-out peak, their ratio,
the timing split and the effort response separately. It does **not** combine
them. There is no validation data that would justify weights, and a composite
would hide exactly the disagreement that matters — a driver can have a normal
peak and a poor tolerated pace.

The tolerance threshold comes from a logistic curve fitted to held/failed rungs,
not from a maximum. Critical power models (`T = W′/(P−CP)`) need efforts of
150 s or more and a W′ that is itself unreliable (CV 13–14 %); neither is
available in a nine-second step. `r*` is a task-defined 50 % point, labelled as
such wherever it appears.

## What is implemented, what is proposed

This distinction is maintained everywhere in this repository, and it is the
point of `INVENTION_DISCOVERY.md`.

**Implemented and tested here**

- Praat-free feature extraction with an explicit perturbation HNR gate.
- Robust personal baseline; SEM/MDC; reliability index; quality-gated inclusion.
- Within-session replicate error replacing the circular between-session SD.
- MDC-gated marginal scoring, evidence coverage, confidence veto, abstention.
- Lombard correction with the driver's own noise floor as the reference.
- Capacity ladder: sequential beat matching (so falling a beat behind reads as
  late, not early for the next beat), logistic tolerance curve with a
  delta-method interval, all-out peak with a DDK fallback, Theil–Sen within-bout
  drift, Wing–Kristofferson split applied only when the interval autocovariance
  actually supports it.
- Effort/input-chain probe: a repeated passage at twice the loudness should move
  the level by ~9 dB; the report flags the chain when it does not.
- **Joint personal deviation** (`deviation.py`): readiness-oriented dimension
  scores, shrunk personal covariance, `D²`, off-manifold decomposition,
  contribution attribution, contradiction detector, leave-one-out thresholds.
- **Decision-entropy protocol planner** (`adaptive.py`) with a stopping rule.
- Calibration benches that measure error and false-alarm behaviour rather than
  asserting them.

**Proposed only — no code, no results**

- Dual-timescale state model with persistence-gated change detection
  (CUSUM / BOCPD), and a published false-alarm budget.
- Paired-condition differencing across two measured noise levels within a
  session, with a personal noise-reactivity slope.
- Hierarchical cold start, context-conditioned norms, conformal abstention,
  trajectory features, complexity measures.
- Recovery: not measurable in this protocol. The shortest demonstrated
  load–recovery contrast in the literature is a 10-minute load with a 10-minute
  rest, which does not fit a pre-shift check. What is measured instead is the
  immediate response to load, and it is labelled that way.

`INVENTION_DISCOVERY.md` also records the prior art for each, including the
patents that make the broad versions unclaimable.

## Research foundations

The short version, with citations in `RESEARCH.md` and
`INVENTION_DISCOVERY.md` §3. `VOCAL_CAPACITY_RESEARCH.md` carries the capacity
literature specifically — what a 9-second step can and cannot identify, why
critical power does not transfer to speech, and what recovery would require.

- Speech carries sleep-loss information chiefly *within* a speaker: 0.86
  balanced accuracy with participant-specific classifiers, 0.56 out-of-speaker
  (PLOS Comput Biol 2024). Personal baselines are therefore mandatory, and are
  also old news — do not claim them.
- Subjective sleepiness (KSS) is the hardest speech target (UAR 0.628); objective
  performance outcomes are easier (PVT UAR 0.80–0.86, Interspeech 2026).
- Speech feature repeatability is poor and heterogeneous (median ICC 0.02–0.55),
  which is why this engine carries an explicit error model instead of a single
  confidence number.
- Normative modelling, Mahalanobis health indices and multivariate process
  monitoring all exist; the small-n constraint (`n ≈ 7`, `p = 16`) is the reason
  this implementation aggregates to five dimensions and shrinks the correlation.
- There is no published voice-readiness system that selects tasks by
  decision-theoretic information gain or that uses in-session repetition as a
  measurement-error probe. Those are the two narrow places where a defensible
  technical contribution might exist.

## What was actually verified

Run on the development machine (RTX 4060 Laptop, torch 2.14 + cu126):

- Both models load to CUDA in float16 and report their device over `/health`
  (wav2vec2 affect ~16 s cold, faster-whisper small.en ~3 s; ~340 MB allocated).
- A complete ten-task session over the real WebSocket, with SAPI speech at
  protocol timing, is accepted task by task, exercises ASR and the affect model,
  and returns `status=assessed` with a capacity block: ladder 4.0/4.8/5.6 held
  and 6.4 failed at 5.44, `r* = 6.01 [5.04, 6.99]`, peak 7.21 syllables/s,
  timing split σT 2.3 ms / σM 7.6 ms, loudness gain +7.7 dB.
- `bench/capacity_check.py` recovers planted values: onset rate 5.60, drift
  7.1 ms/s, `r*` 5.2 [4.27, 6.13], σT 19.3 / σM 8.9 ms against planted 20/8,
  paced-phase fit correctly rejected (ρ₁ = 0.60).
- `bench/protocol_check.py` passes 12/12, `bench/baseline_check.py` and
  `bench/innovation_check.py` pass against the ten-task protocol.
- `bench/mic_check.py` passes 6/6 and `bench/protocol_check.py` 12/12,
  `bench/capacity_check.py` 16/16, `bench/innovation_check.py` and
  `bench/baseline_check.py` pass.
- Two engine defects were found and fixed by that run: the quality gate scored
  every paced take as unusable because it assumed continuous speech, and the
  burst detector missed fast repetitive runs where syllable valleys are shallow.
- A later usability review found two more, both fixed and now covered by
  `bench/mic_check.py`: the live status compared absolute dBFS with a fixed -44
  dB cut (a correct voice into a low-gain input was told to speak up), and the
  level was averaged over the last 0.5 s, which in a paced run is mostly the gap
  between syllables. The take-onset gate had the same absolute cut, so a low-gain
  microphone never opened a recording at all.
- The replicate error model was 33 % too small: it used median(|Δ|/√2) as the
  SEM, but for Gaussian error median(|Δ|) = 0.6745·√2·SEM, so the MDC was
  correspondingly too tight. Fixed with the half-normal consistency constant
  (`engine/baseline.py`), which makes change detection more conservative.

**Not verified:** any human being. The end-to-end audio is text-to-speech and a
synthetic vowel, not a driver in a car; no claim here rests on it beyond "the
pipeline works and the arithmetic recovers what was put into it".

## Limits worth stating in the product

- Absolute speech level (dBFS) is reported but scored only against the driver's
  own baseline. It is a property of the microphone and its gain as much as of
  the voice, so there is no cross-device way to score it.
- The demo profile is synthetic. It exercises every code path and is labelled as
  demo everywhere it appears; it is not evidence that the measures work on
  people.
- Reference bands are literature-derived, not fitted to a labelled fleet cohort.
- No study links speech capacity under demand to driving outcomes. The ladder is
  a voice-motor measurement, not a fitness-for-duty test.
- `r*` is defined by the task (10 % shortfall, 70 % beats matched, 110 ms
  synchrony SD, no progressive drift). Different thresholds would give different
  numbers; the report states the definition instead of implying a clinical one.
- The timing split is model-based and assumes self-paced responding; it is
  withheld when the paced phase is included or the autocovariance is positive.
- Within-bout drift is exploratory and has no published reference value.
- Weights (24/22/20/18/16) are explicit product decisions, shown in the UI.
- Content still leaks into timing features; the protocol mitigates this by asking
  the same tasks every shift and by repeating one fixed sentence.
- Jitter/shimmer here are cycle-mark measures on sustained vowels only, withheld
  when the signal is not periodic enough to support them.
- The joint model needs four sessions to exist and about ten before its threshold
  is a percentile rather than a maximum. It says so in the report.
- One microphone, one distance. The quality gate reports the consequence instead
  of pretending it does not exist.
- Nothing here has been validated on real drivers. The benches use synthetic and
  parametric audio.

## Privacy

Turn audio is held in memory, scored, and discarded. Only derived numeric
features and transcripts stay, in this browser's `localStorage`. There is no
upload path in the code.

## Licences

- Affect model: **CC BY-NC-SA 4.0** — research/non-commercial. Commercial use
  requires a licence from audEERING.
- `faster-whisper` / Whisper weights: MIT.
- Feature extraction, fusion, joint deviation and the planner: original code in
  this repository, no openSMILE or Praat dependency.
- The DAIC-WOZ interview protocol informed the question design only; no corpus
  data is included (see `RESEARCH.md` §4).
