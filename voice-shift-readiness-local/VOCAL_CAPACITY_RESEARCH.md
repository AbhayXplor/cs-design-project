# Vocal Capacity & Recovery — research and protocol design

**Status:** research only. Nothing here is implemented. No claim of validity for driving safety.
**Date:** 23 November 2026
**Constraint:** a driver check-in of **2–3 minutes**, not a clinical assessment.

---

## 0. Verdict first

Three findings decide the design.

1. **A speech analogue of critical power does not exist, and a 60-second version cannot be
   assumed to work.** No study has fitted a hyperbolic endurance model (`T = W′/(P − CP)`) to
   speech, tapping, chewing, swallowing or cognitive throughput. Even in cycling, the
   *threshold* parameter (end-test power) is reliable — CV 2–3%, `r = .99` against multi-trial
   CP — while the *reserve* parameter (W′) is not (CV 13–14%, `r = .84`). Rearranging a
   hyperbolic model onto speech would produce one usable number and one unreliable one, and no
   evidence that either means anything about readiness.
2. **Recovery cannot be measured inside 3 minutes.** The shortest demonstrated vocal recovery
   is a **10-minute** restoration period after a **10-minute** load (CPP moves `d = .72` under
   load, returns at `d = .76` after 10 min of rest — Fujiki et al. 2021). Anything shorter than
   minutes is a *load response*, not recovery. A 3-minute check-in can measure capacity and
   acute load response; recovery has to come from cross-session modelling.
3. **Capacity measures are the only family here with genuinely good reliability evidence**,
   and they are timing-based, which makes them immune to the room and the microphone — the two
   confounds that dominate everything else in the current pipeline.

**Recommendation (§5): a 2:50 "Capacity Ladder" — four paced rate steps, one all-out bout,
one continuation phase, a loud/soft channel probe and a post-load repeat of the existing
sentence — scored as a tolerance threshold, a fatigability slope and a clock/motor variance
split. It is not a readiness test. It is a voice-motor capacity test, and that distinction has
to survive into the UI.**

---

## 1. What "capacity" can actually mean here

"Vocal capacity" is doing a lot of work in the brief. There are five distinct constructs, and
they need different tasks, different durations and different maths. Conflating them is how
this direction would fail.

| Construct | Operational definition | Task needed | Minimum duration | Measurement quality |
|---|---|---|---|---|
| **C1 Rate tolerance** | Highest repetition rate at which output stays accurate and synchronised | Paced ladder to failure | 35–45 s | **good** — many events, timing-based |
| **C2 Peak output** | Maximum rate achievable in a short burst | All-out repetition | 8–12 s | **good** — but practice-sensitive |
| **C3 Fatigability** | Rate of decline in output per unit of work | Repeated trials, same task | 30–45 s | **unknown for speech** — no published slope |
| **C4 Load response** | How far voice quality moves under demand, and whether it returns | Load then re-measure | 60 s load + 10 min for return | **mixed** — CPP responsive at 10 min, not at 2–5 |
| **C5 Reserve** | Finite work above the sustainable threshold (`W′`) | Multi-effort or all-out | ≥150 s per cycling evidence | **poor** — fragile even in exercise science |

The protocol can afford C1, C2 and C4-as-acute-response. It cannot afford C5, and it cannot
measure C4-as-recovery.

### 1.1 Why C1 is the interesting one

A rate ladder is a **psychophysical threshold task**: raise the demand in steps, score whether
the driver keeps up, fit a curve, read off the 50% point. That machinery (staircases, logistic
tolerance curves, Wald intervals) is a century old and *well understood* — which is exactly
what makes it usable, because we know what its error looks like. The novel part is not the
statistics; it is that **nobody has applied it to speech as a daily capacity measure**, and it
produces a number in units a driver can understand ("you held 5.4 syllables per second today;
your usual is 6.1").

Two cautions from the literature, both load-bearing:

- **`r*` is not `CP`.** `CP` is a metabolic asymptote with a physiological rationale. `r*` is a
  behavioural tolerance point that can move with motivation, practice, intelligibility strategy
  and task instruction. Calling it "critical" anything would be a category error.
- **C2 is practice-sensitive.** Maximum repetition rate improves measurably with familiarisation
  (Wav2DDK reports +0.21 syllables/s per month in healthy speakers — a *longitudinal* training
  effect, not fatigue). Any peak measure needs either practice trials inside the session or
  rank-only interpretation.

---

## 2. Evidence review, by measurement family

Numbers here are from the sources in §8; where evidence is thin I say so rather than rounding
it into confidence.

### 2.1 Diadochokinesis / maximum repetition rate — the strongest evidence base

| Property | Value | Source |
|---|---|---|
| Adult nonword `/pataka/` rate | 5.91 ± 0.93 syl/s (accuracy .89) | 78 Dutch adults, ICPhS 2019 |
| Adult real-word DDK | 6.33 ± 0.71 syl/s (accuracy .94) | same |
| Habitual sentence reading | 5.62 ± 0.61 syl/s | same |
| Pooled adult oral-DDK | 6.23 ± 0.81, lower bound 5.4 | Icht & Ben-David 2014 |
| Automated rate vs manual | `r = .98`, mean error 0.071 syl/s | Wav2DDK, 2023 |
| Test–retest (≈3 days) | `r = .95` overall; `.85` healthy | Wav2DDK |
| Trial-to-trial (3 consecutive) | no significant rate difference | Jordanian adult study |

**What this means.** Rate is the single best-evidenced brief speech-motor measure available:
large between-person spread, automated scoring validated against human raters, and repeatable
across days even in healthy speakers. It is also the measure where a 10-second sample is
demonstrably enough (the 78-adult study scored a 7-second window).

**What is missing.** There is **no published within-session fatigue slope** for repeated
maximum-rate speech. In the one study that ran three consecutive trials, rate did not differ.
So "fatigability" (C3) cannot be assumed to exist; it must be *tested for* rather than measured.

### 2.2 Timing precision and sensorimotor synchronisation — mathematically the richest

Speech-to-metronome synchronisation is measurable and has a direct precedent: repeated
Cantonese syllables land **15.77 ms before the beat (SD 37.10 ms)**, with consonant onsets
aligning better than vowel onsets (Chow et al. 2015). The onset landmark must be fixed by
convention, because the choice changes the answer.

The Wing–Kristofferson two-process model decomposes interval variance:

```
Var(Iₙ) = σ²_T + 2σ²_M          Cov(Iₙ, Iₙ₋₁) = −σ²_M
σ²_M = −γ₁ ,   σ²_T = γ₀ + 2γ₁ ,   with −0.5 ≤ ρ₁ ≤ 0
```

This is the only measurement in the whole space that separates **central timing noise** from
**motor execution noise** — a genuinely different quantity from anything the current engine
computes.

**Critical caveat, and it changes the protocol.** The model assumes *self-paced* responding.
Under metronome pacing, phase correction adds a term to the interval series and the negative
lag-1 covariance is no longer purely motor. So the decomposition must be applied to a
**continuation phase** (metronome stops, driver keeps going), not to the paced phase. The paced
phase yields asynchrony mean, SD and drift; the continuation phase yields the decomposition.

**Reliability status.** Tapping asynchrony and SD have ICC > .75 across a week (pooled), .86–.89
aggregated. **No speech-to-metronome ICC has been published.** This is the single biggest
evidential gap in the most mathematically interesting option.

### 2.3 Habitual rate, pauses and the reliability ceiling of short samples

| Measure (≈32 s passage, 138-day retest) | ICC | SEM | MDC₉₅ |
|---|---|---|---|
| Speaking rate | .56 (.33–.73) | 15.5 wpm | **42.6 wpm** |
| Speech duration (pauses excluded) | .61 | 1.93 s | 5.35 s |
| Pause count | .47 | — | — |
| Percent pause | .49 | — | — |
| Mean pause duration | .36 | 0.14 s | 0.30 s |

Two lessons. First, **passage-level rate is a weak instrument for individual change**: an MDC₉₅
of 42.6 wpm on a ~150 wpm baseline means a ~28% change is needed before it is distinguishable
from noise. Second, **pause measures are worse** and should not be primary endpoints. The
current engine uses pause ratio as a scored feature; on this evidence it is a low-precision
channel.

Rate estimates stabilise after about **9 seconds** of speech for articulation rate and **8.7 s**
for speech rate (8 speakers, Portuguese); 5 seconds is not enough. The current `passage` task
targets 6 s — below the reported stabilisation point.

### 2.4 Voice quality: what survives a 3-minute session

Same-day reliability differs enormously by measure (pediatric reference data, JAMA-OTO 2013):

| Measure (sustained vowel) | ICC |
|---|---|
| F0 | .98 |
| CPP | .64 |
| Jitter | .36 |
| Shimmer | .04 |
| NHR | −.09 |

And from a 5-day adult study (Park & Stepp; note: **nine** vowel recordings averaged per point):
F0 .99, shimmer .91, HNR .91, jitter .67, vowel CPPS good, **speech CPPS .76**.

So: **F0 and connected-speech CPP/CPPS are usable; single-token jitter and shimmer are not.**
The current protocol records three vowels partly for this reason — but uses jitter/shimmer as
scored measurements, which the reliability data do not support.

**Warm-up is a real confound.** One minute of water-resistance phonation changed jitter,
shimmer and NHR in a single-subject 7-week series; straw phonation raises SPL from minute 1 in
men and minute 5 in women. A check-in that starts with demanding speech is measuring a
moving target. The design implication is in §5: **collect the reference sample first, then
load** — which also makes the load task double as the warm-up instead of fighting it.

**Load response and recovery.** 10 min of vocal exertion raised connected-speech CPP
(`d = .72`); 10 min of rest or straw phonation returned it (`d = .76`). In a 10-min loud-vowel
protocol, CPP changed from the 2-minute mark onward, with direction varying by fatigue group.
A 20-minute load changed perceived effort but not most acoustic measures. A 2-hour load needed
4–6 hours for 90% recovery.

The honest reading: **a 60-second load may not move anything measurable**, and if it does, the
return takes minutes we do not have.

### 2.5 Effort scaling and level — useful, but as a control rather than a capacity score

| Quantity | Value |
|---|---|
| Lombard SPL slope | 0.24 dB/dB below 43 dBA; 0.65 dB/dB above; 0.54 dB/dB ambulatory |
| F0 slope | ≈1 Hz/dB laboratory; 1.56–2.79 Hz/dB ambulatory |
| Comfortable vs "+10 dB" cue vs "twice as loud" vs noise | 79 / 89 / 88 / 90 dB (n=30) |
| Maximum intensity ICC (untrained) | .854 |
| Intensity range ICC | .830 |
| Retest gain | +1.4 dB max SPL, +2.2 dB range |

The "twice as loud" instruction produces ~+9 dB — close enough to a target-SPL cue to be usable
without a sound level meter, and it is a *within-session* comparison so the absolute calibration
cancels. That makes it a good channel probe and a mediocre capacity measure.

### 2.6 Pitch, dual task, reaction time — measured, but not yet trustworthy

- **Pitch matching:** mean absolute error 38 cents in nonmusicians, 23% above 50 cents — but the
  protocol used up to 100 trials. **No validated short form, no test–retest ICC.**
- **Pitch drift over 5–10 s:** no established magnitude, no reliability. Not usable yet.
- **Dual-task speech cost:** group effects are real but inconsistent in direction — reading under
  working-memory load *speeds up* articulation rate (F(1,286)=4.40, p=.037) while a pursuit-rotor
  task slows speech by 17–44%. **No speech dual-task ICC exists**; the locomotor analogue gives
  cognitive-cost ICC .27. Difference scores with unknown reliability are a trap.
- **Vocal reaction time:** laboratory minimum ~195 ms; a small study reports speech-onset effects
  for fatigue (`d = .34`) with only four participants in the repeated-session follow-up. Not a
  validated alertness measure.

### 2.7 The validity ceiling

There is **no study showing that a brief speech measure predicts lane position, lane deviation
or brake reaction time.** The best-known driving result — 83.8% recognition of slight vs strong
fatigue from 12 drivers — used **speaker-dependent baselines**. A 2024 PLOS Computational
Biology study could not fit a generic cross-speaker classifier at all. Vocal effort and general
fatigue are routinely conflated in the literature (JSLHR consensus, 2019).

Every design below must therefore be sold as **vocal motor capacity**, not as readiness, until
someone validates it against an outcome.
---

## 3. Fourteen candidate approaches

Scored on **Reliability** (is the measurement repeatable enough to detect change?), **Sensitivity**
(any evidence it moves with demand/fatigue?), **Novelty**, **Cost** (seconds of recording) and
**Channel-robustness** (does a new microphone or room break it?). 1–5, higher is better.

| # | Approach | Reliability | Sensitivity | Novelty | Channel | Cost | Total |
|---|---|---|---|---|---|---|---|
| A1 | Paced rate ladder → tolerance threshold `r*` | 5 | 2 | 5 | 5 | 40 s | **17** |
| A2 | All-out peak rate (single bout) | 4 | 3 | 3 | 5 | 10 s | **15** |
| A3 | Fatigability slope across trials | 3 | 1 | 5 | 5 | 30 s | **14** |
| A4 | Continuation-phase clock/motor split (WK) | 2 | 1 | 5 | 5 | 15 s | **13** |
| A5 | Synchronisation precision (asynchrony SD, drift) | 3 | 2 | 4 | 5 | 30 s | **14** |
| A6 | Load + CPP probe (compressed 10-min protocol) | 3 | 4 | 2 | 2 | 60 s | **11** |
| A7 | MPT / s:z (respiratory capacity) | 5 | 2 | 1 | 3 | 45 s | **11** |
| A8 | Effort scaling / VRP-lite (max SPL, gain) | 4 | 2 | 2 | 2 | 15 s | **10** |
| A9 | Pitch matching / drift | 1 | 1 | 3 | 4 | 20 s | **9** |
| A10 | Dual-task speech cost | 1 | 3 | 4 | 4 | 40 s | **12** |
| A11 | Vocal reaction time | 2 | 2 | 4 | 5 | 20 s | **13** |
| A12 | Rate–accuracy frontier (errors at speed) | 4 | 2 | 4 | 5 | 15 s | **15** |
| A13 | Habitual passage rate + pauses | 3 | 3 | 1 | 4 | 20 s | **11** |
| A14 | Vowel perturbation (jitter/shimmer/CPP) | 2 | 3 | 1 | 2 | 15 s | **9** |

### A1 · Paced rate ladder — tolerance threshold

**Mechanism.** A metronome sets four ascending syllable rates; the driver repeats `/pataka/` in
time with each for ~9 s. Score whether they kept up, by how much they drifted, and where it
broke down. Fit a logistic tolerance curve over steps and read off the 50% point.

**Why it is the strongest candidate.** Every event is countable, so precision scales with the
number of syllables rather than with spectral quality. It is a **timing** measure, so a different
microphone, a different room, and a different distance change nothing. It produces a number in
comprehensible units. The staircase/threshold statistical machinery is mature. And the
measurement is *within-session*, which sidesteps the n≈7 baseline problem entirely.

**What it builds on.** Psychophysical staircase methods; DDK maximum-rate protocols; the
"all-out" logic of the 3-minute critical-power test — but deliberately *not* its hyperbolic model.

**What would be new.** A speech **rate-tolerance curve** with a per-driver longitudinal record.
No published speech work estimates a tolerance threshold this way; DDK work reports a single
maximum rate, not a curve with a detectable breakpoint.

**Development.** Metronome through headphones or speakers; detect syllable onsets from the
energy envelope; per step compute achieved rate, asynchrony SD, dropouts, and errors. Threshold
by logistic regression on keep-up success across steps.

**Advantage.** Channel-immune, high event count, comprehensible output, no baseline required for
the within-session value.

**Feasibility.** High. Sub-second timing accuracy is trivial in the browser; onset detection on
plosive bursts is the easiest segmentation problem in speech DSP.

**Falsification.** If the 50% threshold moves more across two sessions on the same day than it
moves under 24-hour sleep restriction, it is measuring practice, not capacity.

### A2 · All-out peak rate

**Mechanism.** Eight to twelve seconds of maximum-rate repetition, no pacing.

**Value.** It anchors the top of the scale and calibrates the ladder — the gap between the
highest paced step achieved and the all-out peak is a genuine *reserve* estimate that requires
no model:

```
reserve ratio = peak rate / tolerated step rate
```

**Caveat.** Practice-sensitive (Wav2DDK shows +0.21 syl/s/month in healthy speakers), so it is
only interpretable against the same driver's own history, and only after a consistent
within-session warm-up — which the ladder provides.

### A3 · Fatigability slope

**Mechanism.** Regress achieved rate on cumulative syllables produced across the ladder and the
all-out bout; the slope is a decline per unit work.

**Honest status.** **No published speech fatigability slope exists**, and the one three-trial
study found no decline. This is the most interesting quantity in the document *because*
nobody knows whether it exists. It should be computed, reported as exploratory, and tested —
not scored.

### A4 · Continuation-phase clock/motor decomposition

**Mechanism.** The metronome stops; the driver continues at the same rate for ~15 s. Apply
Wing–Kristofferson to the resulting self-paced intervals:

```
σ²_M = −γ₁ ,  σ²_T = γ₀ + 2γ₁ ,  ρ₁ ∈ [−0.5, 0]
```

**What it would give.** Two interpretable numbers per session: central timing noise (clock) and
motor execution noise. A fatigued motor system plausibly raises `σ²_M` before it lowers rate —
which would be an *early* signal rather than a late one. That is a genuinely attractive
hypothesis and it is completely untested for speech.

**Risks.** The model is rejected by real tapping data in its strict form (Wing 1977); speech
adds a segmentation ambiguity that tapping does not have; and `ρ₁` estimates from ~40 intervals
are noisy. Report the components with intervals, or not at all.

### A5 · Synchronisation precision

**Mechanism.** Mean asynchrony, SD of asynchrony, and drift (ms/s) during the paced phase.

**Value.** SD of asynchrony is a clean, interpretable precision measure, and negative mean
asynchrony (people anticipate the beat by tens of ms) is a robust phenomenon.

**Weakness.** No speech ICC exists; the values depend on the onset landmark choice by ~10–20 ms.
Use consonant burst onset, fix it in code, and never compare across landmark definitions.

### A6 · Compressed load-and-probe

**Mechanism.** A 60-second demanding task, then re-measure the sentence's CPP and rate.

**Honest status.** The published load protocols are 10–120 minutes. CPP begins moving at the
2-minute mark in a 10-minute protocol. A 60-second load is **below the demonstrated threshold**,
so the expected effect is small-to-absent. Include it as a probe, not as a scored axis, and only
if the recording budget allows.

### A7 · MPT and s:z ratio

**Mechanism.** Maximum sustained phonation and the /s/:/z/ ratio.

**Value.** MPT has excellent reliability (one-trial across-day ICC .939) and directly indexes
respiratory-phonatory capacity.

**Cost.** The consensus protocol wants **three trials, longest used** — realistically 45–60 s
including breaths, i.e. a third of the budget for one number that is highly instruction- and
effort-sensitive. s:z adds little: its diagnostic value is contested and it is not a capacity
measure. **Verdict: cut.** The ladder carries more capacity information per second.

### A8 · Effort scaling / VRP-lite

**Mechanism.** One "twice as loud" repetition of the fixed sentence; measure the SPL gain.

**Value.** Doubles as the **channel probe** (§5.4): if the gain is plausible (~+9 dB) the device
and distance are behaving; if it is +2 dB or +20 dB, something changed. Maximum intensity and
intensity range have acceptable ICCs (.85/.83) but retest gains of 1–2 dB mean small changes are
not interpretable.

### A9 · Pitch matching / drift — reject

Twelve-hundred-cent error metrics are easy to compute and pleasant to display, but there is no
short-form reliability, no established drift magnitude, and no evidence either tracks demand.
**Not worth 20 seconds.**

### A10 · Dual-task speech cost — reject for now

The most seductive idea in the list, and the least trustworthy. Direction of effect flips by
paradigm (speech speeds up under working-memory load, slows by 17–44% under tracking load), no
speech dual-task ICC exists, and the locomotor analogue reports cognitive-cost ICC .27. Building
a check-in on a difference score with unknown reliability would be exactly the kind of
plausible-looking arithmetic this project should avoid.

### A11 · Vocal reaction time

Cheap (20 s, ~10 trials) and channel-immune. But the only sleep/fatigue evidence is `d = .34`
with four participants in the repeated-session follow-up, and no test–retest data for simple
phonation RT. Keep as an *optional* extra if the budget ever grows; do not build on it now.

### A12 · Rate–accuracy frontier

**Mechanism.** At the top ladder step, count errors as well as rate; the *pair* (rate, accuracy)
is the capacity frontier.

**Why it matters.** Adult data show accuracy varies a lot at maximum rate (tongue twisters: 4.22
syl/s at .59 accuracy) while rate and accuracy are often uncorrelated within a task. A driver who
holds 6.4 syl/s but produces .70 accuracy has a different capacity from one at 6.4 and .95. This
costs nothing extra — the errors are already in the audio.

**Caveat.** Automated error scoring of `/pataka/` is tractable (three known syllables, distinctive
burst structure); do not attempt it on free speech.

### A13 · Habitual passage rate — keep as anchor, not as primary

Reliable enough to be stable, too imprecise to detect change (MDC₉₅ ≈ 42.6 wpm). It stays in the
protocol because it is the existing anchor, it supplies CPP for the load probe, and 20–30 s of
speech is the documented stabilisation requirement. **The current 6-second target is too short;
lengthen to 8–10 s of speech.**

### A14 · Vowel perturbation — narrow it

Keep one sustained vowel for F0 and CPP (ICC .98 and .64); stop treating single-token jitter and
shimmer as scored endpoints (ICC .36 and .04 same-day). Three vowels averaged helps, but the
budget is better spent on the ladder.

---

## 4. Four protocols, compared

| | **P0 Current** | **P1 Minimal capacity** | **P2 Ladder (recommended)** | **P3 Maximal** |
|---|---|---|---|---|
| Vowels | 3 × 5 s | 1 × 5 s | 1 × 5 s | 3 × 5 s |
| Passage | 2 × 6 s | 1 × 9 s + 1 × 9 s (post) | 1 × 9 s + 1 × 9 s (post) | 2 × 9 s + 1 × 9 s (post) |
| Paced ladder | — | — | 4 × 9 s | 5 × 9 s |
| All-out | 1 × 4 s | 1 × 8 s | 1 × 10 s | 1 × 10 s |
| Continuation | — | — | 1 × 12 s | 1 × 15 s |
| Loud probe | — | 1 × 4 s | 1 × 5 s | 1 × 5 s |
| MPT | — | — | — | 2 × 15 s |
| **Speech time** | 31 s | 44 s | **98 s** | 173 s |
| **Wall clock** | ~2:00 | ~1:45 | **~2:50** | ~4:30 |
| Capacity measures | 1 (peak rate) | 2 | **5** | 6 |
| Channel probe | no | yes | **yes** | yes |
| Fits 3-min budget | yes | comfortably | **at the limit** | **no** |

P3 is included to show the cost of completeness: adding MPT and recovery pushes past the brief and
still does not measure recovery (which needs 10 minutes).

---

## 5. Recommended design — "Capacity Ladder" (≈2:50)

### 5.1 Timeline

```
 0:00  Intro + mic check                                    (10 s)
 0:10  [1] Anchor vowel — steady "ahh"                        5 s
 0:15  [2] Anchor passage — fixed sentence, normal pace        9 s
 0:24  [3] Loud probe — same sentence, "twice as loud"         5 s
 0:29  transition + metronome instruction                      (8 s)
 0:37  [4] Ladder step 1 — /pataka/ at 4.0 syl/s              9 s
 0:46  [5] Ladder step 2 — 4.8 syl/s                          9 s
 0:55  [6] Ladder step 3 — 5.6 syl/s                          9 s
 1:04  [7] Ladder step 4 — 6.4 syl/s                          9 s
 1:13  transition                                               (4 s)
 1:17  [8] All-out — "as fast as you can"                    10 s
 1:27  transition                                               (3 s)
 1:30  [9] Continuation — keep the same pace, no clicks      12 s
 1:42  transition                                               (5 s)
 1:47  [10] Post-load passage — same sentence, normal pace    9 s
 1:56  finish, scoring                                          (5 s)
```

Speech: 92 s. Wall clock: **≈2:50** including instructions. Transitions can be tightened to land
at 2:35 if the intro is pre-recorded.

### 5.2 Why this order

- **Anchor first.** Warm-up changes jitter, shimmer and SPL within a minute. The reference sample
  must precede any load, or every "change" is partly warm-up.
- **The ladder is the load.** Instead of bolting on a separate 60-second demanding task, the
  ladder *is* the demanding task — it doubles as warm-up and as the stimulus for the post-load
  probe. This removes a block and turns a confound into the intervention.
- **All-out after the ladder**, so the peak is measured warm, not cold, and the reserve ratio
  compares like with like.
- **Continuation immediately after**, while the pacing is still entrained.
- **Post-load last**, 15–20 s after the load peaks — which is what the literature lets us say:
  acute response, not recovery.

### 5.3 What each block yields

| Block | Measures | Status |
|---|---|---|
| 1 vowel | F0, CPP | reliable, existing |
| 2 passage | rate, articulation rate, CPP/CPPS, pause structure | reliable-but-coarse |
| 3 loud probe | SPL gain, F0 shift → **channel self-test** | new |
| 4–7 ladder | achieved/target per step, asynchrony SD, drift, errors → **`r*`** | new, primary |
| 8 all-out | peak rate, accuracy → **reserve ratio** | new |
| 9 continuation | `σ²_T`, `σ²_M` → **clock/motor split** | new, exploratory |
| 10 post-load | ΔCPP, Δrate vs anchor → **load response** | new, probe |

### 5.4 The channel self-test (the part that answers "environmental interference")

The brief asks whether a short test can separate normal variation, interference, and real
change. Timing measures are immune by construction; level and spectral measures are not. So the
probe is explicit:

```
SPL gain   g = L(loud) − L(anchor)            expect ≈ +9 dB, plausible band +5…+14
F0 shift   Δ = semitones(loud) − semitones(anchor)
channel flag if g outside band, or if the
  pass-to-post Δ exceeds 1.5× the driver's
  own historical pass-to-post distribution
```

A new microphone or a moved chair changes `g`, `L` and the spectral shape across *all* blocks
together; a real capacity change leaves `g` roughly intact and moves the timing measures. That
is a genuine, cheap discrimination — and it is the only one available without metadata.

### 5.5 Instructions matter more than the maths

Because `r*` is a behavioural threshold, the wording sets it. Fixed script, no cheerleading, no
"try harder" on the last step, a stated stop rule ("if you cannot keep up, keep going as best you
can until the section ends"), and the same voice prompt every session. Treat the instruction
text as part of the instrument and version it.
---

## 6. Scoring mathematics

Five formulas, in order of how much confidence I have in them. Only F1, F2 and F3 should be
computed as *measurements*; F4 is exploratory; F5 is bookkeeping that makes the others honest.

### F1 · Rate tolerance threshold `r*`

For each ladder step `j` with target rate `r_j`, define success `y_j = 1` if the driver held the
step (achieved/target ≥ 1 − ε and asynchrony SD below the step's tolerance). Fit

```
P(y = 1 | r) = logistic(α + β(r − r₀))
r* = r₀ + (logit(0.5) − α)/β = r₀ − α/β
```

with a Wald interval from the covariance of `(α̂, β̂)`. With four steps this is barely identified,
so report the interval and treat `r*` as ordinal until the interval is narrower than the
step spacing — which is exactly the honesty the current threshold reporting already practices.

**Why this and not the hyperbolic CP model.** `T = W′/(P − CP)` needs a duration–intensity
relation across several exhausting efforts; at 9 s per step the "duration" is fixed by design, so
`W′` is unidentifiable and `CP` reduces to a restatement of the tolerance point anyway. The
logistic form is the honest one: it models *probability of failure under demand*, which is what
the data actually are.

**Alternative estimator (simpler, more robust).** Breakpoint detection on the asynchrony SD
series: the smallest `r_j` at which `s_j > s₁ + 3·MAD(s₁…s_j)`. Uses the same data, needs no
model, and is easy to explain in the UI. Compute both; if they disagree by more than one step,
report "not resolved".

### F2 · Fatigability slope `β_f`

Across the ladder and the all-out bout, regress achieved rate on cumulative syllables produced:

```
a_k = a₀ + β_f · (Σ syllables)_k + ε_k        →  β_f in syllables/s per 100 syllables
```

Robust regression (Theil–Sen) because the last step is censored by failure. **No published slope
exists for speech**, so this must ship as exploratory: display it, do not score it, and only
promote it if Stage 2 shows it moves under sleep restriction.

### F3 · Reserve ratio

```
R = peak rate (all-out) / r*            dimensionless, ≈ 1.1–1.4 expected
```

Cheap, interpretable, and — unlike `W′` — it needs no model because both terms are measured
directly. A collapse in `R` (peak falls toward `r*`) is the most plausible signature of a motor
system at its limit. **Prediction to test, not a finding.**

### F4 · Clock/motor decomposition (continuation phase only)

```
γ₀ = Var(I) ,  γ₁ = Cov(Iₙ, Iₙ₋₁)
σ²_M = −γ₁ ,   σ²_T = γ₀ + 2γ₁
ratio κ = σ²_T / (σ²_T + 2σ²_M)   (share of variance from central timing)
```

Apply **only** to the unpaced continuation. Under pacing, phase correction contaminates `γ₁` and
the decomposition is invalid — this is the easiest way to get a confidently wrong number here.
Report `σ_T`, `σ_M` with bootstrap intervals from ~40 intervals; if `ρ₁ > 0` the model is rejected
for that session and the output should say so rather than returning a negative variance.

### F5 · Precision arithmetic — why timing beats level

This is the quantitative argument for the whole design, and it is the part I would put in front of
a sceptic.

A passage-rate measurement has MDC₉₅ ≈ 42.6 wpm on a ~150 wpm baseline: **~28% change** before
it is distinguishable from noise. A ladder step at 5.6 syl/s for 9 s contains ~50 syllables. If
syllable intervals have SD 25 ms, the standard error of the mean interval is

```
SE = σ/√N = 25/√50 ≈ 3.5 ms  →  0.12% of a 179 ms interval
```

Even allowing a 10× inflation for serial dependence, that is **~1.2%** — two orders of magnitude
better precision than passage rate, from a shorter block. Rate precision scales as `1/√N`, and a
paced ladder manufactures `N` on demand. That is why the capacity blocks are worth their 60
seconds: they are the only measurements in the whole protocol whose precision is *designed*
rather than inherited.

The same arithmetic tells you the detection floor: a within-session change in rate is
distinguishable at roughly `1.96·√2·SE`, i.e. a few percent — provided the task and instruction
are held fixed. Which is a statement about *measurement*, not about *meaning*.

### F6 · What not to compute

No single composite "Capacity Index" in phase 1. Combining `r*`, `β_f`, `R` and `κ` into one
number would require weights that only validation data can supply, and it would hide exactly the
disagreements that are informative (a driver can have a normal threshold and a collapsed reserve).
Report primitives; abstain when they conflict.

---

## 7. Critical appraisal

### 7.1 What this measures, and what it does not

**It measures vocal motor performance under increasing demand, within a session, on a known
device.** That is a clean, defensible claim.

**It does not measure readiness, fatigue, or fitness to drive.** The causal chain would have to
run: sleep loss / circadian trough → reduced motor output capacity → measurable drop in `r*`,
`R` or `κ` → increased driving risk. Every link is plausible; **none is established for speech**,
and the last link has no supportive study at all (no work links brief speech measures to lane
position or brake reaction time).

There is a specific reason to be sceptical of the chain: speech is *over-learnt*. A tired person
can produce a fixed sentence almost normally, and the acoustic literature's own summary is that
effects of sleep loss on speech are real but feature-inconsistent, with generic cross-speaker
classifiers failing to fit (PLOS Comput Biol 2024). A capacity ladder is a better probe than a
resting sample precisely because it pushes past the over-learnt regime — but "better probe" is
not "validated marker".

### 7.2 Practical failure modes, in order of likelihood

1. **Audio latency.** Bluetooth output adds 100–300 ms. Asynchrony measured against a delayed
   click is meaningless and would look like a large, stable negative bias. **Requirement:** wired
   or on-device output, or a measured round-trip offset subtracted before scoring. This alone
   could silently invalidate the whole ladder.
2. **Metronome bleed into the microphone.** Clicks recorded on the voice track corrupt onset
   detection at exactly the frequencies we care about. **Requirement:** headphones, or click
   gating, or a band-limited click plus high-passed onset detection.
3. **Headphone occlusion.** Occluded ears raise self-monitored loudness and suppress the Lombard
   response — which changes SPL and F0, the two measures used for the channel probe. **Requirement:**
   one fixed headphone configuration, documented, never mixed within a driver's history.
4. **Instruction drift.** `r*` is behavioural; a changed prompt changes the threshold. Version the
   script like a questionnaire item.
5. **Voice disorders.** A driver with dysphonia may find a maximum-rate ladder effortful or
   aversive, and their ceiling is not a readiness signal. Needs a screening question and a stop
   rule, not a workaround.
6. **Practice within the session.** Four ascending steps teach the task, so step 4 is performed by
   a better-practised driver than step 1. Randomising step order would fix it but destroys the
   ladder logic. Accept the bias, keep the order fixed, and interpret `r*` longitudinally.
7. **Non-native speakers and dialects.** Syllable rate norms are language-specific (Thai 4.6 vs
   Dutch 6.3 for the same nominal task). Only *within-driver* comparisons are defensible.

### 7.3 Ethics

A capacity test that produces a number can be used as a fitness-for-duty gate. That is a
labour-relations decision, not an engineering one. The design should keep the output descriptive
("your speech motor output is below your usual range"), keep the abstention, and avoid any binary
pass/fail until there is validation evidence and governance for how it may be used.

### 7.4 The uncomfortable possibility

The most likely outcome of the validation work is that **`r*` is stable, reliable, channel-immune —
and unrelated to sleepiness.** That would still be a useful measurement (it detects voice and
neurological change, tracks practice, and gives a longitudinal motor record), but it would not be
what the product claims. It is worth deciding in advance what the app says if that happens.

---

## 8. Validation plan

| Stage | Design | n | Primary endpoint | Go/no-go |
|---|---|---|---|---|
| **1. Reliability** | 5 sessions over 10 days, same time of day, same device | 20–30 | ICC and MDC for `r*`, peak rate, `R`, `β_f` | ICC ≥ .75 and MDC < 0.6 syl/s → proceed |
| **2. Manipulation** | Crossover: normal sleep vs 4-h restriction, counterbalanced, blinded scoring | 24 | PVT lapse count; does `r*` or `R` move? | Effect in the predicted direction with CI excluding zero |
| **3. Prediction** | Simulated driving after the same manipulation; incremental validity over KSS | 30 | Lane SD, brake RT | Capacity adds variance beyond subjective sleepiness |

Stage 1 is the gate. With n=20–30 the confidence interval on an ICC will be wide, so the decision
should be made on the *lower* bound; if it lands near .6 the design is not ready regardless of
the point estimate. Stage 2 is where the concept lives or dies: if a 4-hour sleep restriction does
not move `r*` more than it moves on a normal day, the capacity framing has no evidential basis and
should be abandoned rather than re-tuned.

Also required before Stage 1: a **latency calibration** routine (loopback measurement of output
delay) and a **click-bleed test**, or the reliability numbers will be measuring the audio stack.

---

## 9. Is this genuinely more interesting than the current approach?

| | Current (deviation from baseline) | Capacity ladder |
|---|---|---|
| Measurement reliability | inherited, poor for pauses/perturbation | **designed**, `N`-scaled |
| Dependence on n≈7 baseline | total | **none for within-session values** |
| Channel/room robustness | weak (spectral + level) | **strong** (timing) |
| Novelty | T²/Q-style deviation, well trodden | **no speech tolerance-curve literature** |
| Validated against an outcome | no | **no** |
| UX cost | ~2 min, gentle | ~2:50, demanding |
| Implementation risk | low | medium (latency, bleed, instructions) |
| Fails gracefully | yes (abstains) | yes (if ladder unresolved, report that) |

**Answer: yes, more interesting as measurement — not yet as a claim.**

The capacity direction is genuinely better on the two axes that have been blocking this project:
it does not need a long personal baseline, and it is immune to the confounds that make the
current numbers hard to trust. It also opens a real research question (does speech have a
measurable rate-tolerance curve, and does it move with sleep loss?) that nobody has answered.
The previous direction's core problem — a personally-referenced deviation with a circular error
model — is structural; this one's problem — no outcome validation — is empirical and fixable with
a study.

But it is **not a replacement**. The anchor blocks (vowel, passage, loud probe) are what keep the
existing engine, baseline and report meaningful, and they are what the channel self-test compares
against. The honest architecture is: capacity becomes the primary new signal, deviation stays as
context, and neither is called "readiness" until Stage 3.

---

## 10. Implementation addendum — what shipped

Written after the protocol was built and tested, so this section is a record, not
a design.

**What is in the product.** Four ladder steps (4.0/4.8/5.6/6.4 syl/s, 9 s each),
an all-out bout (10 s), and an unpaced continuation (12 s), all fixed-length and
click-aligned. `r*` is the 50 % point of a ridge-logistic tolerance curve over
the four steps with censoring handled; the peak is a separate maximum-rate
estimate; reserve is their ratio. The timing split is computed only on the
continuation, and is withheld when the lag-1 covariance is positive.

**Where the implementation adds something the design did not specify.**

1. *Count-in.* Each paced run opens with four unscored clicks at the tempo of
   that run. The design assumed the instruction was enough; in practice a driver
   cannot infer 6.4 syllables per second from a number on a screen. The count-in
   is excluded from scoring, so it costs 0.9–1.3 s of recording and removes the
   largest source of start-up mismatch.
2. *Click bleed.* Clicks reach the microphone through the speakers and land on
the beat, which would manufacture synchrony. The onset envelope for paced tasks
   is band-limited below the click frequency, and `bench/capacity_check.py`
   verifies that a click louder than the voice adds no onsets.
3. *Coarse-fit flag.* With four steps the interval around `r*` is wider than the
   step spacing. The report says "coarse" instead of implying a precision the
   design cannot deliver.

**What is deliberately absent.** No fatigability claim beyond an exploratory
within-bout slope; no recovery model (the shortest demonstrated load/rest
protocol in the literature is still 10 minutes a side); no composite capacity
score; no claim that any of it predicts driving.

**Reliability.** DDK rate has published retest reliability (r ≈ .95). Synchrony
SD and the Wing–Kristofferson components have no published speech reliability
study, so they are shown with a model tag and never enter the readiness score.

---

## 11. References

**Critical power / endurance**
Vanhatalo A., Doust J.H. & Burnley M. (2007) *J. Appl. Physiol.* — 3-min all-out test; EP vs CP
`r = .99`, SEE ≈ 6 W; WEP vs W′ `r = .84`. https://pubmed.ncbi.nlm.nih.gov/17473782/ ·
Bergstrom et al. (2012) — 150 s is the shortest validated shortening of the all-out test.
https://www.hilarispublisher.com/open-access/estimates-of-critical-power-and-anaerobic-work-capacity-from-a-single-all-out-test-of-less-than-3-min-2161-0673.1000107.pdf ·
Ramp-plus-all-out validity/reliability — EP CV 3%, TE 10 W; WEP CV 14%.
https://jsc-journal.com/index.php/JSC/article/view/141 ·
Running single-effort vs multi-trial CP — retest ICC .86/.69 but agreement CV > 32%.
https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0266012 ·
Model nomenclature (CP1/CP2; hyperbolic 2- and 3-parameter forms).
https://pmc.ncbi.nlm.nih.gov/articles/PMC9265641/

**Diadochokinesis / maximum repetition rate**
Pierce et al. (2013) — first nine syllables protocol. https://pubmed.ncbi.nlm.nih.gov/23650883/ ·
78-adult fast-speech study (DDK 6.33/5.91 syl/s; accuracy .94/.89; tongue twister 4.22/.59).
https://assta.org/proceedings/ICPhS2019Microsite/pdf/full-paper_578.pdf ·
Wav2DDK (2023) — automated rate `r = .98`; test–retest `r = .95`; +0.21 syl/s/month.
https://pmc.ncbi.nlm.nih.gov/articles/PMC10555468/ ·
Icht & Ben-David (2014) — pooled adult DDK 6.23 ± 0.81. https://www.sciencedirect.com/science/article/abs/pii/S0021992414000197 ·
Reliability of DDK measurement methods (5-s count most repeatable).
https://www.tandfonline.com/doi/full/10.1080/13682820701234444 ·
Automatic rate and cycle-to-cycle variability in ALS (τ = .70–.84).
https://pmc.ncbi.nlm.nih.gov/articles/PMC9150739/

**Timing / synchronisation**
Wing A.M. & Kristofferson A.B. (1973) — two-process model.
https://link.springer.com/article/10.3758/BF03198607 ·
Wing (1977) — model rejection and generalisation.
https://bpspsychub.onlinelibrary.wiley.com/doi/abs/10.1111/j.2044-8317.1977.tb00724.x ·
Torre & Delignières (2009) — phase correction and long-range dependence.
https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0007822 ·
Chow et al. (2015) — speech-to-metronome asynchrony (−15.77 ms, SD 37.10).
https://www.sciencedirect.com/science/article/abs/pii/S0095447014000813 ·
Tapping reliability (ICC > .75; .86–.89 aggregated).
https://www.frontiersin.org/journals/psychology/articles/10.3389/fpsyg.2019.02471/full ·
Repp & Su (2013) — negative mean asynchrony review.
https://link.springer.com/article/10.3758/s13423-012-0371-2

**Reliability / stability**
Park & Stepp — 5-day reliability (F0 .99, shimmer .91, HNR .91, speech CPPS .76, jitter .67).
https://pmc.ncbi.nlm.nih.gov/articles/PMC6808369/ ·
Same-day ICCs (F0 .98, CPP .64, jitter .36, shimmer .04, NHR −.09).
https://jamanetwork.com/journals/jamaotolaryngology/fullarticle/1729105 ·
Passage-rate reliability (ICC .56; SEM 15.5 wpm; MDC₉₅ 42.6 wpm; pauses ICC .36–.49).
https://pmc.ncbi.nlm.nih.gov/articles/PMC7080316/ ·
Rate stabilisation after ~9 s. https://revistas.gel.org.br/rg/article/download/1810/1187/6523 ·
Stability over 30 s / 2 h / 1 week. https://pubmed.ncbi.nlm.nih.gov/20171828/

**Loading, warm-up, recovery**
Fujiki et al. (2021) — 10-min exertion, CPP `d = .72`; 10-min restoration, `d = .76`.
https://pmc.ncbi.nlm.nih.gov/articles/PMC8632512/ ·
Loud-vowel exertion, CPP changes from 2 min. https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0268324 ·
2-hour load, recovery 4–6 h / 12–18 h. https://pmc.ncbi.nlm.nih.gov/articles/PMC3311979/ ·
20-min load, perceived effort only. https://www.jvoice.org/article/S0892-1997(22)00304-6/abstract ·
Water-resistance warm-up case series. https://pmc.ncbi.nlm.nih.gov/articles/PMC9133272/ ·
Straw phonation minute-by-minute SPL. https://www.sciencedirect.com/science/article/abs/pii/S0892199723001789 ·
MPT consensus (three trials, longest) and reliability (ICC .939 one-trial across days).
https://scholarlypublications.universiteitleiden.nl/access/item:3764006/download ·
https://www.sciencedirect.com/science/article/abs/pii/S0892199708001689

**Effort / level**
Lombard slopes and ambulatory estimates. https://pmc.ncbi.nlm.nih.gov/articles/PMC5612409/ ·
https://pmc.ncbi.nlm.nih.gov/articles/PMC7316514/ ·
Cue comparison (comfortable 79 dB; +10 dB cue 89; "twice as loud" 88; noise 90).
https://pmc.ncbi.nlm.nih.gov/articles/PMC2657603/ ·
VRP reliability in untrained speakers (max intensity ICC .854, range .830).
https://pmc.ncbi.nlm.nih.gov/articles/PMC12456106/

**Pitch / dual task / reaction time**
Pitch-matching error 38 cents, ~100 trials. https://link.springer.com/article/10.3758/s13414-014-0732-1 ·
Sustained-vowel F0 sampling effects. https://pubmed.ncbi.nlm.nih.gov/9415733 ·
Working-memory load speeds articulation rate (F(1,286)=4.40, p=.037).
https://pmc.ncbi.nlm.nih.gov/articles/PMC4593506/ ·
Pursuit-rotor dual task (121→100→69 wpm). https://pmc.ncbi.nlm.nih.gov/articles/PMC3050491/ ·
Dual-task reliability meta-analysis (motor ICC .61, cognitive .27).
https://www.sciencedirect.com/science/article/abs/pii/S000399932200572X ·
Vocal reaction time (~195 ms minimum). https://pubmed.ncbi.nlm.nih.gov/745366

**Validity / driving**
Krajewski et al. (2009) — 83.8%, speaker-dependent baselines.
https://pubs.lib.uiowa.edu/driving/article/id/28109/ ·
Thoret / PLOS Comput. Biol. (2024) — no generic cross-speaker sleepiness classifier.
https://journals.plos.org/ploscompbiol/article?id=10.1371%2Fjournal.pcbi.1011849 ·
Sleep deprivation 40 h, speech timing worst ~31 h.
https://academic.oup.com/sleep/article-pdf/40/suppl_1/A68/16980876/zsx050.182.pdf ·
Vocal effort vs fatigue construct confusion (JSLHR consensus 2019).
https://pubs.asha.org/doi/abs/10.1044/2019_JSLHR-19-00057 ·
Driving-simulator speech as workload indicator (n=20, "additional indicator" only).
https://www.isca-archive.org/specom_2004/wood04_specom.pdf
