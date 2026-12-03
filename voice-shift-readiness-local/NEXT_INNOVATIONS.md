# Next Innovations — a critical re-evaluation of Voice Shift Readiness

**Status:** exploratory. This document was written before the protocol was rebuilt.
Since then the two algorithms analysed in Part 3 (joint personal deviation, decision-entropy
planner) have been implemented and are exercised by `bench/innovation_check.py`; everything
in Part 4 is still unbuilt. `RESEARCH.md` §9 is the re-verification pass over the maths and
the citations. Nothing here is a patentability opinion. Where I claim a number, I measured it or cite the source; where I
claim novelty, I say what I compared against.

**Date:** 23 November 2026
**Scope:** the whole local application (`voice-shift-readiness-local/`), including the two
algorithms added in the previous phase, plus research beyond the 24 candidates and 5
proposals in `INVENTION_DISCOVERY.md`.

**Method.** (1) Re-read every module of the engine and the client that consumes it.
(2) Ran two measurements against the real code rather than reasoning about it: the
measurement-error model (§1.2) and the planner under a decision-theoretic objective (§3.2).
(3) Six targeted literature searches into fields this project has not touched: multivariate
statistical process control and its physiological use, vocal tremor and motor-noise
physiology, anytime-valid inference and value-of-information, active acoustic calibration
and glottal inverse filtering, endurance/critical-power testing transferred to speech, and
idiographic methodology (DSEM, person-fit, early-warning signals, hysteresis).
(4) Rebuilt the idea set from what those fields actually support.

**Honesty tags** used throughout:

| Tag | Meaning |
|---|---|
| **[C]** | Conventional. Textbook method, widely used in this domain. |
| **[A]** | Adapted. A known method applied here with a domain-specific modification. |
| **[O]** | Original-in-application. No direct precedent found in voice/readiness monitoring; the underlying mathematics is not new. |
| **[N]** | Candidate new mechanism. The formulation itself is not in the literature I could find, and it is falsifiable. |
| **[?]** | Unverified. Plausible, but I could not establish the claim. |

---

## Part 1 — What we actually built

### 1.1 Component-by-component verdict

| Component | What it really is | Verdict | Who did it first |
|---|---|---|---|
| Capture path | 16 kHz mono, browser DSP disabled, AudioWorklet | **[C]** | standard |
| VAD / gating | Energy + spectral flatness, hangover, pre-roll | **[C]** | classic VAD |
| F0, jitter, shimmer, HNR, CPP, MFCC | Praat-equivalent DSP in NumPy/SciPy | **[C]** | Praat, Boersma 1993 |
| Timing / pause features | Thresholded silence detection | **[C]** | standard |
| wav2vec2 affect head | Frozen SSL encoder + regression on arousal/dominance/valence | **[C]** | MSP-Podcast, Yang 2021 |
| faster-whisper ASR + lexical polarity | Off-the-shelf ASR, small lexicon | **[C]** | — |
| Personal baseline | Median + MAD per feature, per driver | **[A]** | psychometrics: MDC, Stratford 1996; driver monitoring: Krajewski 2009 |
| Robust z per feature | `(x − median) / spread` | **[C]** | — |
| Directional/readiness orientation | Sign applied *before* aggregation so adverse movements share a sign | **[O]** | no precedent found; small but non-obvious |
| Lombard correction | Level-dependent F0/level offset | **[A]** | Lombard 1911; Junqua 1993 |
| Bimodal congruence | Overlap of acoustic/lexical evidence intervals | **[A]** | sensor-fusion practice |
| Abstention | Refuse to score when coverage/quality insufficient | **[O]** | decision-theory practice; rarely shipped in wellness apps |
| Repeat-phrase consistency | Same content twice → reliability gate | **[O]** | closest prior art is reading-passage stability checks |
| Joint Personal Deviation (JPD) | Shrunk personal covariance, D², subspace split, LOO thresholds | **[A]** → see §1.3 | Hotelling 1931; Jackson & Mudholkar 1979; Ledoit–Wolf 2004 |
| Decision-Entropy planner | One-step expected information gain per second | **[A]**, weak | Lindley 1956; Bayesian experimental design |
| Confidence | Heuristic product of quality, coverage, agreement | **[C]** | not calibrated |

### 1.2 The flaw that matters most: the error model is circular

`baseline._empirical_sem()` returns the **between-session standard deviation** and labels it
the standard error of measurement. Every downstream quantity inherits that substitution:

```
SEM  := SD(sessions)          # measured: equals the observed SD to 4 decimal places
MDC   = 1.96·√2·SEM = 2.77·SD(sessions)
```

Measured on 12 synthetic sessions from the project's own generator:

| feature | SD across sessions | stored SEM | MDC | MDC / SD |
|---|---|---|---|---|
| articulationRateSps | 0.2979 | 0.2979 | 0.8258 | 2.77 |
| pauseRatio | 0.0217 | 0.0217 | 0.0601 | 2.77 |
| f0SemitoneRange | 0.3379 | 0.3379 | 0.9366 | 2.77 |
| hnrDb | 1.2812 | 1.2812 | 3.5512 | 2.77 |
| energyMeanDb | 1.1416 | 1.1416 | 3.1644 | 2.77 |

**Why this is not a nitpick.** Between-session variance is *true state variation plus
measurement error*. Using it as the error term means the detector demands that a change
exceed 2.77 × (a quantity that already includes the change). The test is therefore
self-defeating in one direction and permissive in the other: real effects are suppressed,
while any feature whose between-session variance happens to be small gets a proportionally
tight band and fires on noise. Concretely, injecting a uniform 1.5-spread degradation into
seven measurements flagged only three (`pauseRatio`, `meanPauseMs`, `ddkRateSps`) and
missed articulation rate and both energy measures — i.e. it caught the features with small
between-session variance and ignored the ones that actually carry the effect.

The consequence is architectural, not cosmetic: the marginal change path mostly reports
"unchanged", and the score is carried by the ratio term and by dimensions that happen to
have low session-to-session variance. That is the opposite of what a measurement system
should do, and it is invisible from the UI because "no significant change" looks like a
conservative, well-calibrated answer.

**The fix is available and cheap** — the protocol already records the same sentence twice,
and many features are measured in several tasks. That is a within-session replication
structure, which is exactly what a variance-components model needs:

```
σ²_obs  = σ²_true + σ²_error
σ²_error estimated from replicate disagreement (repeat pair, multi-task features)
SEM     = √σ²_error            ← the correct denominator
MDC     = 1.96·√2·SEM
```

This is idea **N07** below, and I would do it before anything else in this document. It
changes no UI and no score semantics; it makes existing numbers mean what the code already
claims they mean.

### 1.3 The second flaw: my "off-manifold" score is not mine

The previous phase presented the split of a personal Mahalanobis distance into
"along-manifold" and "off-manifold" as the novel core of JPD. That split is the
`T²`/`Q` decomposition of PCA-based multivariate statistical process control:

```
T²  = tᵀ Λ⁻¹ t          over retained components
Q   = ‖z − P Pᵀ z‖²     squared prediction error, the residual
```

Jackson introduced PCA control charts in 1959; Jackson & Mudholkar published the residual
procedures in 1979; Yue & Qin's combined index is 2001; dynamic PCA (Ku, Storer &
Georgakis 1995), CVA-based state/residual monitoring (Negiz & Cinar 1997) and kernel
T²/Q (Choi 2005) all postdate that. Physiologically it is already deployed: Fujiwara et al.
(2016) on HRV for seizure prediction, Yamakawa et al. (2020) on wearable HRV, and Zhou &
Kan (2021) who calibrate a **personal** T² limit from a single patient's first 5,000 normal
ECG cycles. That last one is structurally the same move as "build a per-driver reference
set and monitor against it".

One technical correction in my favour, which does not rescue the claim: my residual is the
*whitened* residual `Σ_{i>M} t_i²/λ_i`, which is the exact second term of the full D², not
the standard unwhitened Q. So the implementation is not literally Q. But "split D² by
eigenspace" is a definition, not an invention — any orthogonal decomposition of a quadratic
form does this. Downgrading it honestly: **[A]**, not **[O]**.

What survives from JPD, and is worth keeping:

- **Readiness orientation before averaging** — a measurement-model transform, not a
  distance calculation. Without it, opposing unhealthy movements cancel. This is the part I
  would defend.
- **Off-manifold reinterpreted as instrument/novelty, not fault** — the statistics are old;
  the *decision* to route it to "retest or recalibrate" rather than "you are impaired" is a
  product/measurement distinction, not mathematics.
- **Threshold resolution reported as 1/(n+1)** instead of a p-value that the sample size
  cannot support. This is honesty encoded in the output, and it is rarer than it should be.
- **Opposite-direction discrimination** (two displaced dimensions moving in opposite
  directions ⇒ combination, not severity). A heuristic, but a well-motivated one, and it is
  what makes the off-manifold output actionable rather than alarming.

### 1.4 What is genuinely interesting in the application today

Not nothing. In descending order of how much I would defend it:

1. **The abstention procedure.** Most voice-AI products always answer. This one refuses,
   says why, and reports what is missing. That is a design position with real consequences
   (no false reassurance), and it is the single most defensible thing in the codebase.
2. **Session-local personalisation.** The reference distribution is the driver's own; the
   score is a position within it. Conventional in psychometrics, unusual in consumer voice
   products, and the correct architecture for a high-between-person, low-within-person
   signal.
3. **Repeat-phrase consistency as a gate rather than a feature.** Using a repeated
   production to *test the instrument* instead of to average more data is a small
   epistemic move that most pipelines get wrong.
4. **The explicit insufficient-evidence semantics end to end** — engine, types, UI, flags.
   The system can distinguish "fine" from "unknown".

Everything else — DSP, VAD, ASR, affect, Lombard, z-scores, weighted fusion — is competent
engineering of known methods. That is not a criticism; it is the baseline any new work has
to beat.

---

## Part 2 — Are we solving the right problem?

### 2.1 What the system currently answers

> "Is today's voice different from this driver's usual voice, and is the difference in the
> adverse direction?"

Four hidden assumptions sit inside that sentence:

1. **That readiness is a state deviation.** It might be a *capacity* or a *rate*.
2. **That the usual voice is a good reference.** With n≈7 sessions the "usual" is itself
   estimated with large error, and it drifts with season, health, and microphone.
3. **That the difference is attributable to the driver.** We have no way to separate
   "driver is tired" from "room changed" from "mic changed" from "the model moved".
4. **That a difference is decision-relevant.** §3.2 measures this and finds it often is not.

### 2.2 Four ways to formulate the problem

| Formulation | Question | Data needed | Strength | Weakness |
|---|---|---|---|---|
| **F1 State deviation** (current) | How far is today from my normal? | 10+ prior sessions | simple, interpretable, works with missing data | no capacity notion; baseline error; confound-blind |
| **F2 Reserve / endurance** | How much output can I still produce? | 1 session (+ within-session comparison) | measures the thing "readiness" actually means; self-normalising | needs a demanding task; unknown reliability |
| **F3 Dynamics** | Where on the fatigue–recovery trajectory am I, and where will I be? | 20+ sessions + context | predicts, distinguishes onset from recovery | data-hungry; identifiability |
| **F4 Evidence** | How much evidence have I accumulated for "impaired"? | any | correct error control over unlimited checks | needs a defined alternative hypothesis |

These are not competitors — they are layers. Today we have a thin F1 with no F2, a heuristic
F3, and no F4 at all. The interesting realisation: **F1 is the only formulation that gets
*harder* with more honesty about measurement error**, whereas F2 is largely immune, because
a within-session before/after comparison cancels the microphone, the room, the driver's
anatomy, and their dialect. Reserve is measured against the person, in the same minute, on
the same device.

That is the strongest argument in this document for changing direction, and it does not
require abandoning anything: F2 adds one task to the protocol and a second model.

### 2.3 What "readiness" would have to mean to be decidable

A decision needs three things the current system does not state: a **horizon** ("fit for the
next 4 hours"), an **action** ("proceed / shorten / stop"), and a **cost asymmetry**
(missing an unfit driver ≫ annoying a fit one). Once those are written down, the planner
(§3.2) and the monitor (§N04) become well-posed; without them, any threshold is arbitrary.
This is not a mathematical nicety: it is why the current planner cannot be evaluated.
---

## Part 3 — The two new algorithms, judged against alternatives

### 3.1 Joint Personal Deviation

**What it does beyond conventional multivariate anomaly detection: very little, in the
mathematics; a bit more in the measurement model.** Being precise about which is which:

| Element | Status | Alternative that would be better |
|---|---|---|
| 16 features → 5 dimensions | **[A]** pragmatic response to n≈7 | nothing better at this n; the reduction is defensible but is a concession, not a contribution |
| Shrunk covariance `(1−λ)R̂ + λI` | **[C]** Ledoit–Wolf 2004, with a declared λ | empirical-Bayes covariance with a *population* prior (see below) |
| `D²` vs personal reference | **[C]** Hotelling 1931 | — |
| Subspace split | **[A]** = T²/Q, 1979 | — |
| LOO thresholds | **[C]** cross-validation thinking | conformal prediction (distribution-free, finite-sample); equivalently cheap, strictly better guarantee |
| Opposite-direction rule | **[A]** heuristic | model-based: two-parameter mixture over "severity" vs "combination" |
| Readiness orientation | **[O]** | keep |

**The deepest limitation is not the statistics, it is the reference set.** With n≈7 the
covariance is estimated from the same sessions used to calibrate the threshold, so the
threshold is a resubstitution quantity wearing a leave-one-out costume. The right fix is not
a cleverer estimator of a 5×5 matrix from 7 observations; it is **partial pooling across
drivers**:

```
R̂_i = (1−λ_i)·corr(G_i) + λ_i·R_pop ,   λ_i = k/(k+n_i)
```

where `R_pop` is a population correlation estimated from all drivers (or shipped as a
published hyperparameter). At n=7 with λ≈0.6, most of the structure comes from the
population and most of the *scale* from the person. This is standard hierarchical modelling,
it is cheap, and it degrades gracefully to the current behaviour at large n. It is also the
only way to get a usable covariance in the first week, which is when a driver most needs the
system.

**Second improvement: make the deviation conditional, not marginal.** Right now every
session is compared to the same reference. But a 06:00 session and a 22:00 session are not
exchangeable (circadian F0 and rate effects are large and well documented), and the protocol
currently manages this by *design* — fixing the time of day. A context-conditional reference
(`E[z | time since waking, recent load]` subtracted before scoring) is idea **N16**, and it
buys robustness without adding tasks.

**Third: replace the threshold with conformal prediction.** Split-conformal on the LOO
scores gives `P(D²_new ≤ q) ≥ 1−α` with no distributional assumption, which is what the
current empirical percentile approximates but does not guarantee. Same cost, stronger claim,
and it composes with the e-process in N04.

**Verdict:** JPD is a reasonable instrument with an honest calibration story and one
genuinely non-obvious transform. It is not a new mathematical object. Its value will come
from the reference model (pooling, conditioning, error decomposition), not from the distance.

### 3.2 Decision-Entropy Assessment Planner

**What it is:** greedy one-step maximisation of expected entropy reduction in the tier
distribution, divided by task duration, with a hand-set stopping threshold and a heuristic
"coverage" term that inflates abstention probability when few features exist.

**Three structural problems.**

1. **Entropy is loss-blind.** Minimising `H(tier)` treats "I mistakenly cleared an unfit
   driver" and "I flagged a fit one" as equally bad, and treats "caution" and "stop" as
   equally distant. Readiness decisions are strongly asymmetric.
2. **The action space is the bottleneck, not the ordering.** I measured this. Under a 10:1
   false-clear : false-flag loss, over 205 states with genuine uncertainty
   (`H₀ > 0.3` nats), **no single remaining task changed the optimal action in any state**:

   ```
   informative states: 205
   decision-sensitive states (some task flips clear↔flag): 0  (0.0%)
   ```

   The decision is already determined by the posterior mean; shaving 0.7 nats off a
   distribution whose 0.09-probability tail decides the action does not move the decision.
   So the planner's *measured* value of information is nil in this regime — not because the
   selection rule is bad, but because the tasks it can choose between are all too weak.
3. **It reports a plan it cannot act on.** The recommendation is computed at assessment
   time, after the protocol has finished, so the entropy it claims to reduce has already
   been spent.

**What would be genuinely better — three levels.**

*Level 1 — loss-aware stopping (cheap, correct).* Replace entropy with expected terminal
risk under an explicit cost matrix:

```
R_stop(p) = min{ p·C_FN , (1−p)·C_FP }
V_t(p)    = min{ R_stop(p), min_j [ c_j + Σ_o P(o|p,j)·V_{t+1}(τ(p,j,o)) ] }
```

`C_FN/C_FP` becomes a visible product setting (how much worse is a missed unfit driver than
a false alarm?). This is idea **N05**. It is textbook decision theory (Naghshvar & Javidi
2013 for the sequential-testing form; Bellman for the recursion), and it makes the planner
*evaluable* — you can score it by realised decision loss.

*Level 2 — new actions, not new orderings.* Add tasks that carry decision-relevant
information the current five cannot: a paced ramp to failure (N01), a load-then-remeasure
challenge (N03), a gain-invariance probe (N14). With those in the action set, the planner
gains an actual reason to exist, because the tasks differ in *kind* of evidence, not just in
which feature they fill.

*Level 3 — accumulate instead of re-deciding.* A per-session threshold throws away history
between checks. An e-process (N04) accumulates evidence across sessions with a guarantee
that survives daily checking. Combined with Level 1, "should I test more now?" and "how much
evidence do I have overall?" become two different, well-posed questions.

**Verdict:** the planner's mathematics is sound but aimed at the wrong quantity, and its
practical value is currently zero by measurement. Keep the module; retarget it at expected
loss over a richer action set, and move it into the live session rather than the report.

---

## Part 4 — Eighteen directions

Scored 1–5 on **Impact** (how much it could change the product's technical core),
**Originality** (how far from existing practice), **Feasibility** (on this hardware, this
data, this codebase), **Usefulness** (would a driver or operator act differently). Total /20
is a rough priority, not a truth.

| # | Idea | Impact | Orig. | Feas. | Useful | Total |
|---|---|---|---|---|---|---|
| N07 | Replicate-based variance decomposition | 5 | 3 | 5 | 5 | **18** |
| N01 | Vocal Critical Power (endurance curve) | 5 | 5 | 4 | 4 | **18** |
| N04 | Anytime-valid evidence monitor (e-process) | 4 | 4 | 5 | 5 | **18** |
| N02 | Two-timescale fatigue state with recovery | 5 | 4 | 3 | 5 | **17** |
| N03 | In-session load-and-recover challenge | 5 | 3 | 4 | 4 | **16** |
| N14 | Instrument self-test by gain invariance | 4 | 4 | 4 | 3 | **15** |
| N15 | Per-driver reliability weights | 4 | 3 | 4 | 4 | **15** |
| N06 | Prequential surprisal scoring | 4 | 4 | 3 | 4 | **15** |
| N16 | Context-conditional deviation | 4 | 3 | 4 | 3 | **14** |
| N05 | Loss-aware (VOI) planner | 3 | 3 | 4 | 4 | **14** |
| N11 | Session transfer-function covariate | 3 | 3 | 4 | 4 | **14** |
| N10 | Signal-dependent noise exponent β | 4 | 5 | 3 | 2 | **14** |
| N09 | Tremor band (4–12 Hz) as neuromotor marker | 3 | 3 | 4 | 2 | **12** |
| N13 | Articulatory information rate | 3 | 4 | 3 | 2 | **12** |
| N17 | Biomechanical digital twin | 4 | 5 | 1 | 2 | **12** |
| N08 | IRT scoring with person-fit | 3 | 3 | 2 | 3 | **11** |
| N12 | Glottal source features (IAIF) | 3 | 2 | 3 | 3 | **11** |
| N18 | Dynamical/topological invariants | 2 | 4 | 2 | 1 | **9** |

### Tier A — do these first

#### N07 · Replicate-based variance decomposition

**Plainly.** Right now the system treats day-to-day variation as if it were measurement
error, so it almost never calls a change real. Measure the error properly, using the repeats
the protocol already records.

**Technically interesting.** It separates `σ²_error` from `σ²_true` with a variance-components
model fitted per feature per driver, using the within-session replicate structure as the
error channel. It is the difference between a detector that can work and one that cannot,
and it is a *measurement-model* contribution rather than another scoring trick.

**Builds on.** Classical test theory; generalisability theory (Cronbach); Bland–Altman;
the MDC framework already in `baseline.py`.

**What could be new here.** Not the statistics — the *use of in-session task replication as
a free error channel in a consumer voice check*. Clinical voice work estimates reliability
in dedicated studies; here the error term is estimated continuously, per driver, per device,
with no extra recording.

**How to develop.** (1) For each feature, regress replicate disagreement on task and quality.
(2) Fit `σ²_error` as a random effect. (3) Replace `_empirical_sem` with it; keep the old
value as an upper bound. (4) Add a bench check: inject a known shift and verify detection
improves without inflating null alarms.

**Advantages.** Makes every existing number mean what it claims; likely a large gain in
sensitivity; no UI change; also yields a per-feature "how much can this measurement be
trusted today" that the UI can show.

**Feasibility.** High. One module, one bench, no new data collection. The main work is
deciding which tasks replicate which features (already tabulated in `TASK_FEATURES`).

**Falsification.** If `σ²_error` estimated from replicates is not smaller than between-session
variance on real recordings, the model is wrong or the features are dominated by true
variation — both informative, both testable in a week of pilot data.

#### N01 · Vocal Critical Power — an endurance curve for speech

**Plainly.** Instead of asking "does your voice look tired today", ask "how fast can you
still talk, and how long can you keep it up". Pace the driver through a short ramp of
repetitions that gets faster until they can no longer keep time, then fit the same curve
exercise physiologists use for cyclists.

**Technically interesting.** The critical-power model is a hyperbolic endurance law:

```
T(r) = W′ / (r − r_c)        r > r_c
```

`r_c` is the highest rate that can be sustained indefinitely (the asymptote), `W′` is the
finite capacity above it. Fit from a ramp, you get two physiological-looking parameters per
driver per session, both in the units of the task, both comparable across people and across
days. To my knowledge **no speech or voice study has fitted a critical-power model to
articulatory output**; the closest analogue is a "critical frequency" of ~2.2 Hz in
finger-coordination tasks and 18% rate decline over 30 s of maximal tapping — neither is a
CP model, and neither is speech.

**Builds on.** Hill's hyperbolic model; Monod & Scherrer 1965; critical power reviews
(Poole 2016); maximum performance tasks in speech pathology (MPT, DDK maximum rate — both
established, both unmodelled).

**What could be new here.** Two-parameter endurance estimation from a 45–60 s audio task,
with the parameters entering the readiness model as *capacity* rather than *deviation*. If
`r_c` or `W′` move with sleep loss while resting features do not, that is a genuinely new
result about voice, not a new feature.

**How to develop.** (1) Metronome-paced `/pataka/` at 3.0 → 7.5 syl/s in 8 steps, ~5 s each.
(2) Detect syllable onsets from the energy envelope, compute per-step achieved rate. (3) Fit
`T(r)` by robust least squares on the steps where the driver fell behind. (4) Report
`r_c`, `W′` with profile-likelihood intervals. (5) Test–retest on 10 drivers across 5 days.

**Advantages.** Measures reserve directly; largely immune to mic/room (it is a timing
measure); near-zero marginal cost in the existing protocol; produces an intuitive number
("you can hold 4.6 syllables/s today, your usual is 5.2").

**Feasibility.** High on existing hardware — the audio path already resolves syllable onsets.
The unknown is task tolerance: 60 s of fast repetition is effortful, and effort is exactly
what we are trying to measure, so the protocol must be bounded and stopped on failure.

**Falsification.** If `r_c` has poor test–retest reliability (ICC < 0.7), or does not respond
to a 2-hour sleep restriction while resting features do, the model is measuring task
learning rather than capacity.

#### N04 · Anytime-valid evidence monitor

**Plainly.** The system checks the driver every morning. If it alarms whenever a daily test
crosses a line, it will cry wolf by arithmetic alone. Accumulate evidence instead, with a
guarantee that holds no matter how often you look.

**Technically interesting.** Build a test supermartingale over the standardised deviation and
alarm when it crosses `1/α`:

```
E[E] ≤ 1 ,   Ville:  P( sup_t M_t ≥ 1/α ) ≤ α
p_t = min(1, 1 / max_{s≤t} E_s) ,   C_t = { m : K_t(m) < 1/α }
```

With a hedged-capital construction (Waudby-Smith & Ramdas 2023) you get a confidence
sequence on the driver's true deviation that is valid *simultaneously for all t*. This
replaces "today's flag" with "evidence so far", which is the correct object for a monitor
that runs indefinitely.

**Builds on.** Ville 1939; e-values/e-processes (Ramdas et al. 2023; Grünwald et al. 2024);
confidence sequences (Howard et al. 2021); online FDR with e-values (Xu & Ramdas 2024).

**What could be new here.** No deployed voice or physiological screening system appears to
use anytime-valid inference; the physiological literature uses fixed-sample tests or ad-hoc
rolling windows. A per-driver e-process over a *personal* reference — where the null is
"this driver's voice is drawn from their own baseline" — is a formulation I could not find.

**How to develop.** (1) Define the null as a bounded, standardised per-session statistic.
(2) Bet on the adverse direction with predictable stakes. (3) Calibrate on the null
simulator already in `bench/innovation_check.py`. (4) Report `p_t` and the running evidence
in the UI instead of a per-session p-value.

**Advantages.** Honest error control under daily use; removes the incentive to game
thresholds; composes with conformal thresholds and with N05.

**Feasibility.** Very high — pure NumPy, no models, no data collection, and the bench to
validate it already exists.

**Falsification.** If the martingale has low power against realistic effect sizes at n=30
(the width of the confidence sequence may stay too large to be useful), it is a correctness
improvement with no practical payoff — worth knowing before shipping it.

#### N02 · Two-timescale fatigue state with recovery

**Plainly.** Fatigue is not one number. There is a fast component that recovers overnight
and a slow component that accumulates across a week. Model both, and the system can say
"you have not recovered from yesterday" instead of "you are 8% worse than usual".

**Technically interesting.** A three-compartment model borrowed from muscle-fatigue
modelling, fitted at the level of sessions:

```
Ṁ_A = C(t) − F·M_A
Ṁ_F = F·M_A − R·M_F
Ṁ_R = −C(t) + R·M_F
```

with separate onset `F` and recovery `R` rates. The evidence that recovery is *not* the
reverse of onset is good: a three-compartment model overpredicted torque decline by 23.3%
until recovery during rest was given its own multiplier (Looft et al. 2018), and sleep
studies show residual impairment after recovery sleep with cumulative deterioration on
rechallenge (`d_z = 1.06`).

**Builds on.** Looft 2018; two-process sleep regulation (Borbély); hysteresis in fatigue.

**What could be new here.** Fitting an onset/recovery state model to *voice* measurements at
the resolution of one check per day, and using the fitted `R` to forecast tomorrow. The
prediction target — next-session score given today's state and load — is a testable,
falsifiable claim, and no voice-readiness product makes one.

**How to develop.** (1) Add a load proxy (tasks completed, time speaking). (2) Fit a
discrete-time state-space version with `F, R` person-specific and partially pooled.
(3) Evaluate one-step-ahead forecast error against a persistence baseline. (4) Only then
expose a forecast.

**Advantages.** Turns a static score into a trajectory; gives the operator a recovery
horizon; naturally explains why two drivers with the same score need different advice.

**Feasibility.** Medium. Needs ~20–30 sessions per driver before the fit is identified
(DSEM guidance: individual AR(1) is usually fitted with 50–100 observations; pooled models
are reasonable around 25 and marginal around 14). Ship as a *population-prior* model first,
personalise as data arrives.

**Falsification.** If the one-step forecast is no better than "same as yesterday", the state
model adds nothing and should be dropped.

#### N03 · In-session load-and-recover challenge

**Plainly.** A cardiac stress test does not measure the heart at rest. Do the same for the
voice: three minutes of demanding speech, then repeat the reference task, and score the
*response* and the *recovery*, not the resting sample.

**Technically interesting.** The measured quantity becomes a ratio of within-session
changes:

```
load response  = Δ(reference features) after 180 s of loud speech
recovery       = (post-rest − post-load) / (baseline − post-load)
```

Both numerator and denominator are measured minutes apart on the same device, so the
microphone, room, dialect and anatomy cancel. Published vocal-loading work shows effects are
real but protocol-dependent (H1–H2 changed in one study, not another; self-perceived effort
changed without acoustic change in a 20-minute protocol), and recovery after a 2-hour load
was ~90% within 4–6 h, full within 12–18 h. That is a usable dynamic range for a 3-minute
mini-challenge, but it is not yet evidence that a 3-minute version works.

**Builds on.** Vocal loading tests; exercise stress testing; pre/post designs in
phoniatrics.

**What could be new here.** A 3-minute, self-administered, acoustically-scored stress test
with a *recovery ratio* as the output. Clinical loading protocols are 10–120 minutes and
scored by expert ratings; none is short enough for a daily check, and none reports a
recovery ratio computed from the driver's own pre-load reference.

**How to develop.** (1) Pilot 10 drivers: reference task, 3 min loud reading over babble,
reference task again, 2 min rest, reference again. (2) Find which features move and which
recover. (3) Only keep the protocol if the effect exceeds N07's error estimate.

**Advantages.** Measures reserve rather than state; channel-immune; produces a genuinely
different number from the current score.

**Feasibility.** Medium. Needs a 3-minute loud task and a quiet room (babble can be played
through headphones to control effort). Comfort risk: vocal loading is fatiguing by design,
which is ethically acceptable only with a clear stop rule.

**Falsification.** If the load response is not larger than the replicate error from N07, the
challenge is too weak at this duration and should be lengthened or dropped.
### Tier B — research bets with real upside

#### N14 · Instrument self-test by gain invariance

**Plainly.** If the microphone, the room, or the driver's distance changed, several features
move together in a way that a real voice change does not. Ask for the same phrase at two
loudness levels and use the *ratio* of changes to fingerprint the channel.

**Technically interesting.** Under a change of channel `y' = h * y`, features that are
spectrally flat scale with gain while channel-coloured features (HNR, spectral tilt, CPP) do
not scale predictably. Under a controlled gain change produced by the driver (soft/loud
instruction), a channel change predicts a systematic divergence between the two
replications that a genuine state change does not:

```
invariance residual  ρ = ‖ f_loud − f_soft − g·1 ‖  /  σ_f
```

High `ρ` on the *invariant* features ⇒ device/room change; high `ρ` on gain-sensitive
features only ⇒ speaking effort changed. This is a cheap identifiability probe built from a
task the protocol can already record.

**Builds on.** Lombard-effect normalisation; channel identification using long-term average
speech spectrum; the invariance principle in measurement (MSSD, differential item
functioning).

**What could be new here.** Using the driver's own gain manipulation as a *probe signal*
rather than as a nuisance to be corrected — i.e., treating the session as an experiment with
a known intervention. I found no voice-monitoring product that does this.

**How to develop.** (1) Recruit 8 drivers × 3 sessions × 2 devices. (2) Fit the
gain-invariance model per feature. (3) Pick the feature subset with the best
device-separation / state-separation trade-off. (4) Ship as a session-level flag
(`measurement_conflict` already exists as a mechanism).

**Advantages.** Detects the confound the current system cannot see; converts a nuisance into
information; no new hardware.

**Feasibility.** High. One extra loud/soft pair; existing feature code; the flag plumbing is
already there.

**Falsification.** If the invariance residual is as large for repeat sessions on the same
device as for device changes, the probe is not identifying the channel.

#### N15 · Per-driver reliability weights

**Plainly.** Some features are trustworthy for you and noisy for someone else, and some are
fine on your laptop and useless on your phone. Let the system learn which, per driver, from
its own repeat disagreements.

**Technically interesting.** Replace fixed dimension weights in `config.py` with a
reliability model:

```
w_f  ∝  σ²_true,f / (σ²_true,f + σ²_error,f)      (per driver, per device)
```

which is a shrinkage weight in the sense of a hierarchical reliability model, and reduces to
the current uniform weighting when reliabilities are equal. It makes the fusion
*self-correcting*: as evidence accumulates, the system moves weight away from measurements
that have proven unreliable for this person.

**Builds on.** Generalisability theory; factor-score shrinkage; the ICC literature on speech
features (0.02–0.55 across features, per the previous phase's review).

**What could be new here.** Continuous reliability estimation inside a consumer check, with
the weights visible to the user ("we trust your pace measurements more than your loudness").

**How to develop.** (1) Needs N07 first. (2) Fit reliability from replicate disagreement and
between-session variance. (3) Bound the weights (e.g. [0.5, 2.0]× uniform) so the model
cannot collapse onto one feature.

**Advantages.** Explains rather than hides heterogeneity; likely improves both sensitivity
and stability; makes the system's own uncertainty adaptive.

**Feasibility.** High, but strictly downstream of N07.

**Falsification.** If learned weights do not improve out-of-sample forecast of the next
session's score versus uniform weights, the complexity is not buying anything.

#### N06 · Prequential surprisal scoring

**Plainly.** Stop asking "how far is today from my average" and start asking "how surprising
is today, given what my voice has been doing lately". A change that is normal for you in
December is not a warning; a sudden break from your own recent trend is.

**Technically interesting.** Score by negative log predictive density under a per-driver
model:

```
S_t = −log p(y_t | y_{<t}, x_t)
    = ½[ log 2πσ_t² + (y_t − μ_t)²/σ_t² ]
```

This is a *proper scoring rule*, so it is comparable across drivers and across time, and it
naturally handles heteroscedasticity: the same deviation is unsurprising when your voice is
volatile and surprising when it is stable. Unlike a deviation from a fixed baseline, it
conditions on the recent trajectory, so a slow drift is not repeatedly flagged.

**Builds on.** Prequential/online prediction (Dawid); proper scoring rules (Gneiting &
Raftery 2007); GP forecasting for patient deterioration (Colopy et al.); state-space models.

**What could be new here.** Personal prequential surprisal as the *primary* readiness
statistic, with the deviation model kept as a secondary, interpretable view. The literature
uses reconstruction error or distance; a calibrated predictive log-score with a
per-driver model is a different object.

**How to develop.** (1) Small state-space or GP model over 3–5 latent dimensions with
context. (2) Compute one-step log-score per session. (3) Calibrate the score's null
distribution on historical sessions. (4) Report both surprisal and deviation and let pilot
data decide which predicts the outcome.

**Advantages.** Self-calibrating; handles drift; gives a principled "how unusual is today"
that is comparable across drivers.

**Feasibility.** Medium. Needs ~25–50 sessions for a personal model (DSEM guidance), so ship
a pooled model with a personal random effect first.

**Falsification.** If surprisal and deviation rank sessions similarly on real data (high
correlation of ranks), the extra machinery buys nothing.

#### N16 · Context-conditional deviation

**Plainly.** Your voice at 6 a.m. is not your voice at 10 p.m. Compare today to what today
*should* look like given the time and your recent load, not to a single average.

**Technically interesting.** Fit `E[z | context]` (time since waking, hours since last check,
recent task load, ambient noise) and score the residual. This is a regression-adjusted
personal reference; it removes a large, well-documented circadian component (F0 and speech
rate both vary systematically across the day) that the current design controls only by
fixing the check time.

**Builds on.** Circadian variation in speech; covariate-adjusted reference intervals in
clinical chemistry; residual-based monitoring.

**What could be new here.** Not the adjustment — the *product decision* to let drivers check
at any time and adjust rather than mandate a fixed slot. That materially changes adherence.

**How to develop.** (1) Log context at capture. (2) Fit a small additive model per driver
with strong pooling. (3) Score residuals; show both raw and adjusted.

**Advantages.** Removes a known confound; allows flexible check times; cheap.

**Feasibility.** High, but needs context logging that does not exist yet (a few fields, not
a sensing stack).

**Falsification.** If the context model explains <5% of between-session variance on real
data, skip it and keep the fixed-time protocol.

#### N05 · Loss-aware planner (value of information)

**Plainly.** Ask not "which task reduces my uncertainty most" but "which task could change
what I would do, and is that worth 12 seconds".

**Technically interesting.** Replace `ΔH/cost` with expected terminal-risk reduction per
second, where terminal risk encodes the asymmetry:

```
R_stop(p) = min{ p·C_FN , (1−p)·C_FP }
VOI(j)    = [ R_stop(p) − E_o R_stop(p') ] / c_j
```

Two consequences: tasks that cannot move the decision get zero value (correctly), and the
stopping rule becomes *the decision is already determined* rather than *entropy is below a
constant*.

**Builds on.** Bayesian decision theory; VOI in diagnostic testing; POMDP formulations of
costly test ordering; Naghshvar & Javidi 2013.

**What could be new here.** Applying it to a sub-30-second voice protocol, and exposing
`C_FN/C_FP` as a user setting so the system's conservatism is a choice rather than a hidden
constant.

**How to develop.** (1) Implement the Bellman recursion over the 5-tier belief (discretised
or analytic). (2) Calibrate `C_FN/C_FP` with the operator. (3) Bench it against entropy on
realised decision loss. Note: measured on the current task set it will recommend *stopping*
almost always (§3.2), which is the honest answer and the argument for N01/N03.

**Advantages.** Makes the planner evaluable; removes an arbitrary stop threshold; aligns the
system with the decision it exists to support.

**Feasibility.** High — it is a modification of `adaptive.plan`, not a new subsystem.

**Falsification.** If VOI and entropy pick the same task in most states *after* N01/N03 are
added, the simpler rule wins on parsimony.

#### N11 · Session transfer-function covariate

**Plainly.** Play a half-second chirp at the start of each check, measure the room and the
device, and use that measurement to explain part of today's numbers instead of pretending
the room did not change.

**Technically interesting.** An exponential sine sweep gives the combined
speaker→room→microphone response (Farina 2000). You cannot separate the three terms without
a calibrated reference, so deconvolution is unsafe — but the *descriptors* of the combined
response (direct-to-reverberant ratio, spectral deviation from the driver's modal response,
clarity index) are usable covariates. Published room effects on voice measures are large
enough to matter: HNR shifts of −1.2 to −1.9 dB and AVQI of +1.2 to +1.8 across rooms,
while jitter and CPPS are comparatively robust.

**Builds on.** ESS measurement; DRR; covariate adjustment; the reproducibility literature on
voice measurement across rooms.

**What could be new here.** Using a *measured* per-session acoustic fingerprint as a
regression covariate in a personal-baseline system, rather than assuming the environment is
constant or attempting blind dereverberation. I found no study quantifying the variance
reduction this achieves — that is an open, publishable measurement.

**How to develop.** (1) Chirp + deconvolution in the client (a few hundred ms). (2) Extract
three descriptors. (3) Add them as covariates in N16's model. (4) Measure how much
between-session variance they explain.

**Advantages.** Attacks the largest unmodelled confound; also detects "you moved rooms" as a
fact rather than an inference.

**Feasibility.** High technically, medium practically — it requires playing sound, which
changes the check-in experience and fails with headphones off/mic muted.

**Falsification.** If the descriptors explain <5% of between-session variance, the session
fingerprint is not worth the UX cost.

#### N10 · Signal-dependent noise exponent β

**Plainly.** In human movement, variability grows with speed. Measure *how fast it grows* in
your speech timing. That exponent is a property of your motor system, and it may change when
you are depleted.

**Technically interesting.** Fit the signal-dependent-noise law within a DDK series:

```
SD(interval) = k · mean(interval)^β      →  log SD = log k + β log mean
```

estimable within a single session from the natural variation across syllable rates, or
across paced steps. Harris & Wolpert (1998) use β=1 to derive speed–accuracy tradeoffs;
isometric force shows a slope of 1.05 ± 0.48. **No speech study I could find estimates β at
all**, let alone its dependence on fatigue — so this is a clean, falsifiable gap.

**Builds on.** Signal-dependent noise; Fitts' law; motor unit firing variability.

**What could be new here.** β as a *person-specific motor parameter* tracked over time. It is
dimensionless, rate-independent, and — crucially — insensitive to microphone and room,
because it is computed entirely from timing.

**How to develop.** (1) Use the N01 ramp data (already paced). (2) Regress log SD on log mean
per session. (3) Test–retest β across 10 drivers × 5 days. (4) Only then test response to
sleep restriction.

**Advantages.** A new, channel-immune, theoretically grounded parameter with a clear
physiological interpretation.

**Feasibility.** Medium — needs many analysed syllables per rate to estimate a slope, so the
ramp must be longer than the minimum for N01.

**Falsification.** If β's between-session reliability is poor (wide CI overlapping zero
change), it is not a usable state variable, however interesting it is in principle.

### Tier C — interesting, but I would not build them yet

**N09 · Tremor band (4–12 Hz).** *Plainly:* look for a 4–12 Hz wobble in pitch and loudness
and track its size. *Interesting because:* it is a neuromotor oscillation with a plausible
laryngeal and reflex-loop origin, and the one direct study found nonlinear *jumps* in
tremor frequency near EMG-defined laryngeal fatigue (Boucher 2008, n=7) — an event marker,
not a level marker. *Builds on:* vocal tremor analysis, F0-contour demodulation.
*Could be new:* using tremor prominence relative to its own aperiodic background as a
per-driver state feature. *Develop:* Welch PSD of the F0 residual, prominence over a fitted
1/f background, per task. *Advantage:* channel-robust, orthogonal to existing features.
*Feasibility:* high computationally, low evidentially — postural tremor changes under sleep
loss (n=15, 36 h) and caffeine (3 mg/kg) are established, but **vocal** tremor has never been
shown to track sleep loss, and it is confounded by anxiety and caffeine. *Falsification:*
if tremor prominence does not exceed its own test–retest error, drop it.

**N13 · Articulatory information rate.** *Plainly:* measure how many bits per second you are
actually conveying — syllables per second times how unpredictable each syllable is.
*Interesting because:* it composes timing with linguistic content, and both plausibly fall
under load; the ASR is already in the pipeline so the marginal cost is near zero.
*Builds on:* entropy rate of language; speech rate; the surprisal literature in
psycholinguistics. *Could be new:* an information-rate composite as a readiness feature.
*Develop:* small n-gram model over the transcript, mean surprisal per syllable × rate.
*Advantage:* cheap, interpretable, uses an existing model. *Feasibility:* high, but the
construct is fragile — it depends on the prompt text, so it must be computed on a fixed
passage only, which sharply limits its range. *Falsification:* if it does not vary more than
the fixed-passage baseline, it is a constant.

**N17 · Biomechanical digital twin.** *Plainly:* fit a physical model of the vocal folds to
each driver's voice and track the physical parameters (stiffness, damping, asymmetry) instead
of acoustic features. *Interesting because:* parameters are interpretable and, in principle,
channel-independent. *Builds on:* two-mass and body-cover models; Bayesian/EKF parameter
estimation (demonstrated on *synthetic* observations and on high-speed video plus airflow —
not on consumer-microphone speech); speech-based adjoint estimation exists for sustained
vowels (arXiv 1910.08886). *Could be new:* a constrained latent physiological state with a
personal prior. *Develop:* amortised inference (simulation-based) on a reduced-order model,
EKF at runtime (two orders of magnitude cheaper than particle filtering). *Advantage:*
physical interpretability. *Feasibility:* **low.** Ordinary speech is badly underconstrained
— many parameter combinations produce similar acoustics — so a "twin" fitted to a phone
recording is a constrained estimate at best, and the literature's successes used
endoscopy/airflow. *Falsification:* if recovered parameters are not stable within a driver
across days, identifiability has failed and no amount of prior will fix it.

**N08 · IRT scoring with person-fit.** *Plainly:* score each task like a test item with a
difficulty and a discrimination, estimate one latent readiness, and use the *pattern* of
responses as a check on whether the session makes sense. *Interesting because:* it replaces
the hand-weighted sum with a measurement model, gives an interval-scale score, and provides
a principled "this pattern is implausible" statistic (infit/outfit, `l_z`) — a much better
version of the current `contested` heuristic. There is precedent for heterogeneous
physiological indicators: a 2PL model over 12 dichotomised biomarkers, N=3,751.
*Builds on:* Rasch/2PL; person-fit (Meijer, Tendeiro). *Could be new:* person-fit as a
*session-validity check* in a voice product. *Develop:* requires item calibration across many
drivers, which is a data-collection problem, not a coding one. *Feasibility:* low today —
pooling across drivers is mandatory and item parameters need thousands of sessions.
*Falsification:* if a one-factor model does not fit (local dependence among tasks is likely,
since they measure the same features), IRT is the wrong model.

**N12 · Glottal source features (IAIF).** *Plainly:* separate the voice source from the vocal
tract and measure the source directly (NAQ, QOQ, H1–H2, source CPP). *Interesting because:*
source parameters are closer to physiology than cepstral features. *Builds on:* IAIF (Alku),
NAQ (Alku 2002). *Could be new:* nothing much — this is well-trodden in clinical voice.
*Feasibility:* medium; inverse-filtering error is 0.32 on sustained vowels and **0.43 on
continuous speech**, and there is no evidence these features are more microphone-robust than
cepstral ones (a common assumption in this space that the literature does not support).
*Falsification:* if source features do not improve device-to-device agreement, the added
complexity is unjustified.

**N18 · Dynamical/topological invariants.** *Plainly:* characterise the *shape* of your
session trajectory rather than its level — recurrence structure, determinism, drift modes.
*Interesting because:* it is a genuinely different mathematical lens (recurrence
quantification, Koopman/DMD). *Feasibility:* **low** — these need long, densely sampled
series, and a daily check gives one point per day; the statistical power at n≈20 is
negligible. *Falsification:* almost certain to fail power analysis at this sampling rate.
Listed for completeness because it is the kind of idea that looks exciting and is not
testable here.

---

## Part 5 — The architecture I would actually build

The current pipeline is a straight line: capture → features → personal z → weighted fusion →
tier. Each idea above that is worth building fits a layer that the line does not have.

```
L0  Signal        capture · VAD · ASR · affect            (exists, keep)
L1  Measurement   replicate error model (N07) · reliability weights (N15)
                  · gain-invariance self-test (N14) · transfer-function covariates (N11)
L2  Personal model deviation (exists) · context-conditional (N16) · surprisal (N06)
L3  Capacity      ramp endurance r_c, W′ (N01) · load/recovery ratio (N03) · noise exponent β (N10)
L4  Dynamics      two-timescale state, onset vs recovery (N02)
L5  Evidence      e-process monitor (N04) · conformal thresholds
L6  Decision      loss-aware planner, live in-session (N05) · abstention (exists)
```

Three things this buys that the current architecture cannot:

1. **A measurement layer.** Today there is none: features are assumed exact and the error
   model is inferred from the signal it is supposed to be separating from (§1.2). L1 is what
   makes every number above it falsifiable.
2. **A capacity layer.** Deviation answers "different from usual"; capacity answers "how much
   is left". These are different questions and the second is closer to what a readiness
   decision needs.
3. **An evidence layer.** Without it, every check is an independent coin flip and the false
   alarm rate compounds silently.

### Sequenced roadmap

| Phase | Work | Effort | Why this order |
|---|---|---|---|
| **1** | N07 error model + bench | 1–2 days | It changes the meaning of every existing number and unblocks N15. Cheapest large gain. |
| **2** | N04 e-process + conformal | 2 days | Pure maths on existing data; fixes the statistical story before adding features. |
| **3** | N01 ramp + N10 β | 1–2 weeks | The only route to a genuinely new measurement. Needs a task, onset detection, fitting, and a pilot. |
| **4** | N05 planner retarget + live session wiring | 2–3 days | Only meaningful once N01/N03 add decision-relevant actions. |
| **5** | N02 state model | 2 weeks + data | Needs 20–30 sessions per driver to fit; start collecting now, ship later. |
| **6** | N03 load challenge | Pilot after 1–3 | Ethical care needed (it is deliberately fatiguing); only keep if effect > error. |

**What I would stop doing now:** treating the tier threshold as the decision rule. It has no
loss function behind it, it cannot accumulate evidence, and the planner built on it cannot
move it (§3.2). Replace it with L5+L6 when they exist, and in the meantime be explicit that
the tier is a description, not a decision.

---

## Part 6 — If I were building this from scratch

1. **Start with the measurement model, not the score.** Every feature would carry an explicit
   error estimate from day one, estimated from replicates inside each session. A score
   without an error bar is not a measurement.
2. **Make the protocol a sequence of interventions, not a questionnaire of tasks.** Soft/loud
   pair (channel probe), paced ramp to failure (capacity), load-then-recover (reserve). The
   current tasks are all "say something and we will measure it"; none of them *disturbs* the
   system to see how it responds.
3. **Score in the units of the decision.** Not 0–100 with a hidden threshold, but "probability
   you would fail a 30-minute vigilance task in the next 4 hours" — a quantity that can be
   validated against an outcome, and whose loss is explicit.
4. **Accumulate, don't re-test.** One e-process per driver, updated at every check, with the
   α spent once.
5. **Personalise the measurement, not just the reference.** Which features are reliable for
   *this* person, on *this* device, with *this* microphone — learned continuously.
6. **Keep the abstention.** It is the best idea in the current build, and it becomes much
   stronger once the system knows how much evidence it has accumulated (L5) rather than just
   how many features are present.
7. **Give up on the resting snapshot as the primary signal.** It is the part of the pipeline
   most exposed to confounds and least connected to capacity.

---

## Part 7 — Threats to validity, and what would change my mind

- **The synthetic bench is not evidence.** Every number in §1.2 and §3.2 comes from the
  project's own generative model. It shows internal inconsistency and decision-theoretic
  behaviour; it says nothing about real drivers. Both findings need replication on recordings.
- **n≈7 cannot fit what we are asking of it.** A 5×5 covariance, a threshold, a state model
  and a reliability model all compete for the same handful of sessions. Pooling is not
  optional; it is the only way these quantities are identifiable.
- **No outcome variable exists.** "Readiness" has no ground truth in this project. Without
  one, everything here is construct validity by assertion. The single highest-value
  non-software task is to define a measurable outcome (a vigilance task, a supervisor rating,
  a self-report with known reliability) and collect it alongside the voice checks.
- **Ethics.** A fatigue monitor invites over-trust and can be used to pressure drivers to
  work. The abstention and the "insufficient evidence" semantics are not just engineering
  niceties; they are the guardrail. Any move toward a binary "fit/unfit" output needs
  governance, not just a threshold.
- **What would change my mind about N01.** If `r_c` turns out to be dominated by task
  learning within the first week, the endurance framing collapses and the ramp becomes just
  another rate measurement.

---

## References

**Multivariate monitoring / the T²–Q decomposition**
Hotelling H. (1931) *Ann. Math. Stat.* 2:360–378. · Jackson J.E. (1959) *Technometrics*
1:359–377. · Jackson J.E. & Mudholkar G.S. (1979) *Technometrics* 21:341–349. · Ku W.,
Storer R.H. & Georgakis C. (1995) *Chemom. Intell. Lab. Syst.* 30:179–196. · Negiz A. &
Cinar A. (1997) *Chemom. Intell. Lab. Syst.* 38:15–28. · Schölkopf B. et al. (1998) *Neural
Comput.* 10:1299–1319. · Yue H.H. & Qin S.J. (2001) *Ind. Eng. Chem. Res.* 40:4403–4414. ·
Choi S.W. et al. (2005) *Chemom. Intell. Lab. Syst.* 75:55–67. · De Ketelaere B. et al.
(2014) *J. Qual. Technol.* (review) · Fujiwara K. et al. (2016) *IEEE TBME* 63:1321–1332
(HRV, seizure prediction) · Yamakawa T. et al. (2020) *Sensors* 20:3987 · Zhou & Kan (2021)
*Sensors* 21:4173 (personal 5,000-cycle T² limit).

**Measurement error / reliability**
Stratford P.W. et al. (1996) MDC. · Bland J.M. & Altman D.G. (1986) *Lancet*. · Cronbach
L.J. et al. (1972) generalisability theory. · Speech-feature ICC range 0.02–0.55 (previous
phase review).

**Endurance / capacity**
Monod H. & Scherrer J. (1965). · Poole D.C. et al. (2016) *Med. Sci. Sports Exerc.*
(review) · *Critical power test–retest* ICC 0.94/0.95, CV 2.6%/8.2% (PLoS ONE 2017). ·
Mental fatigue reduces W′ but not CP (PMC5754415). · Finger-tapping 18% rate decline over 30 s
(PMC6008331). · MPT reliability ICC 0.94–0.998. · s/z ratio not diagnostic
(S0892199718305289). · Vocal loading recovery ~90% in 4–6 h, full 12–18 h (PMC3311979). ·
PTP 2.38–2.98 cm H₂O controls (PMID 10089970); not estimable from acoustics alone.

**Motor noise / tremor**
Harris C.M. & Wolpert D.M. (1998) *Nature* 394:780–784. · Jones K.E. et al. (2002)
*J. Neurophysiol.* 88:1533 (force slope 1.05 ± 0.48). · Boucher V.J. (2008) vocal tremor and
laryngeal fatigue (n=7). · Postural tremor after 36 h sleep loss (PMID 25609888). · Caffeine
3 mg/kg (PMID 9493502).

**Anytime-valid inference / decisions**
Ville J. (1939). · Ramdas A. et al. (2023) *Stat. Sci.* 38 (game-theoretic statistics). ·
Howard S.R. et al. (2021) *Ann. Stat.* 49 (confidence sequences). · Waudby-Smith I. & Ramdas
A. (2023) betting/hedged capital. · Grünwald P. et al. (2024) *JRSS-B* (safe testing). ·
Xu Z. & Ramdas A. (2024) online FDR with e-values. · Naghshvar M. & Javidi B. (2013)
*Ann. Stat.* 41 (active sequential hypothesis testing). · Gneiting T. & Raftery A.E. (2007)
*JASA* (proper scoring rules). · Colopy G. et al. (GP deterioration forecasting).

**Idiographic methods**
Asparouhov T., Hamaker E. & Muthén B. (DSEM). · McNeish D. & Hamaker E. (2020) small-sample
multilevel. · Meijer R.R., Niessen A.S.M. & Tendeiro J.N. (2015) person-fit guide. ·
IRT on 12 biomarkers, N=3,751 (PMC9216382). · Smit A.C. et al. (2025) early-warning signals
in EMA depression: sensitivity 32.9%, specificity 83.8%. · Looft J.M. et al. (2018)
three-compartment fatigue model with rest multiplier. · Sleep recovery residual impairment
`d_z = 1.06` (PMC6084743).

**Acoustics / channel**
Farina A. (2000) swept-sine measurement. · Voice measurement across rooms/mics: HNR −1.2 to
−1.9 dB, AVQI +1.2 to +1.8, jitter/CPPS robust (PMC6529301). · Reverberation jitter change up
to 60% at T₂₀ = 1.8 s (PMC11673399). · IAIF error 0.32 (vowels) / 0.43 (continuous speech)
(PMC8279087). · NAQ (Alku et al. 2002). · Body-cover Bayesian estimation on synthetic data
(PMID 27250162); EKF alternative (PMID 28464670); speech-based adjoint estimation
(arXiv:1910.08886).
