# Invention Discovery Register

**Project:** voice-shift-readiness-local (Shift Note, local voice readiness engine)
**Date of this review:** 23 November 2026
**Literature cut-off:** November 2026
**Status of this document:** an R&D and prior-art *research* record. It is not a
legal opinion, not a freedom-to-operate analysis, and not a patentability
conclusion. Every "possibly novel" statement below is a hypothesis to be tested
by a patent professional, not a finding of law.

**Re-checked 23 November 2026** against the shipped code: the `[implemented]`
tag below means the code path exists and is exercised by a bench script, not that
it has been validated on people. `RESEARCH.md` §9 records that pass, the
citations that were re-verified, and the four implementation errors it found.

---

## 0. How to read this document

The register is deliberately organised around **three different kinds of claim**,
and they are never mixed:

| Tag | Meaning |
| --- | --- |
| `[implemented]` | Code exists in this repository, runs offline, and is exercised by a bench script whose output is reproducible on the target laptop. |
| `[partial]` | A weaker version exists in code; the stronger formulation in this document is proposed, not built. |
| `[proposed]` | Mathematics and prior-art analysis only. Nothing is claimed to work. |

A separate scale is used for **novelty**, and it is a *judgement*, not a
measurement. It answers one question: *after the search recorded in §3–§5, is
there a specific technical mechanism here that I could not find described
elsewhere in this application?*

| Score | Reading |
| --- | --- |
| **N0** | Standard technique applied to a standard problem. No claim. |
| **N1** | Well-known technique, new domain. Weak on its own. |
| **N2** | Known technique with a non-obvious adaptation required by the domain's constraints (small n, correlated features, unreliable measurement). |
| **N3** | Combination of known techniques where the *combination* produces an effect none of them produces alone, and I could not find the combination described. |
| **N4** | A specific mathematical mechanism I could not find in the literature for this problem, with a testable consequence. |

Nothing here is scored N4 except in the narrow sense of "not found in ~90
searches"; absence of evidence in a search is not novelty.

---

## 1. What the existing application actually does

Verified by reading the code, not from the feature specification. Files:
`ai-engine/engine/{dsp,analysis,baseline,fusion,assessment,protocol,ser,asr,config}.py`,
`src/views/{Session,Report,Today,Baseline,History}.tsx`, `src/lib/{engine,store}.ts`.

### 1.1 Pipeline as built

1. **Capture.** Browser captures 16 kHz mono PCM over a WebSocket to a loopback
   Python engine. Six tasks: three sustained /ɑ/, one /pataka/, one fixed
   sentence, one repetition of that sentence (`config.TASKS`).
2. **Features** (`dsp.py`, ~860 lines, NumPy/SciPy only, no Praat, no openSMILE):
   adaptive two-pass VAD with hysteresis; autocorrelation F0 with octave-cost
   selection and parabolic interpolation; HNR from the energy-normalised
   correlation at the chosen lag; CPP from the real cepstrum of the dB spectrum;
   cycle-level jitter/shimmer from glottal-cycle marks with Praat-compatible
   outlier rejection and an HNR gate; MFCC channel-delay correlation
   eigenspectrum ("vocal tract coordination"); spectro-temporal modulation
   profile; diadochokinetic rate and regularity; syllable nuclei; recording
   quality audit; per-25 ms-window clean fraction.
3. **Baseline** (`baseline.py`): per-feature median and MAD over eligible prior
   sessions, spread floored at the measurement error, SEM from within-person SD
   once ≥6 sessions exist, `MDC = 1.96·√2·SEM`, reliability index
   `1 − SEM/(spread+SEM)`, a trend slope per feature, and a quality gate that
   keeps noisy sessions out of the reference entirely.
4. **Scoring** (`fusion.py`): each measurement is turned into a 0–1 ratio against
   the driver's own median (or a literature reference band as fallback), with
   three "better" semantics (+, −, and *departure-is-worse*), and differences
   below MDC scored as unchanged. Five weighted dimensions (24/22/20/18/16 %),
   evidence-coverage weighting, and a confidence veto.
5. **Session assembly** (`assessment.py`): weighted-median merge across tasks,
   Lombard correction of level and F0 by the measured noise floor, one scoring
   pass, measurement-error propagation into a score interval, repeat-phrase
   consistency, and observed-vs-inferred separation in the findings list.

### 1.2 Component-by-component novelty audit

This is the part the project needed most: an unsentimental classification.

| Component | Classification | Comment |
| --- | --- | --- |
| VAD, F0, HNR, CPP, jitter, shimmer | **Conventional** | Textbook measures, competently implemented. The implementation details (detrending before perturbation, energy-normalised correlation for HNR, cepstrum from dB spectrum) are *correctness fixes*, not inventions. |
| Praat-free, licence-clean feature stack | **Engineering choice** | Valuable commercially, not technically novel. |
| Cycle perturbation withheld below an HNR gate | **Adaptation (N2)** | The *refusal to report* is a real design position: most pipelines report jitter regardless of signal quality. Defensible as a system claim, weak as an algorithm claim. |
| Robust personal baseline (median/MAD, spread floored at SEM) | **Adaptation (N2)** | Robust location/scale is standard; flooring the spread at measurement error is a small, sound idea. Not novel alone. |
| MDC-gated change detection | **Adaptation (N2)** | Standard psychometrics (Jacobson–Truax reliable change) applied to voice. Novelty would have to come from what is done with it. |
| Directional z with three semantics, including departure-is-worse | **Adaptation (N2)** | Handles the "low pitch is not bad" problem honestly. Small. |
| Evidence coverage instead of defaults; confidence as veto | **Distinctive design (N2–N3)** | A *decision procedure* that abstains. Rare in commercial vocal-biomarker products, but claims here tend to be abstract. |
| Lombard correction from measured noise floor with personal reference floor | **Adaptation (N2)** | The idea exists in the literature (level/F0 vs noise). Using the driver's own median noise floor as the reference is a small refinement. |
| Repeat-phrase consistency check on the same sentence within one session | **Possibly distinctive (N3)** | Search found no voice-readiness patent or paper that uses a repeated fixed utterance as an *in-session instrument reliability test* whose failure blocks the verdict. Closest art is anti-spoofing (Nuance `US9812133B2`) and ASR calibration (`US9218807B2`). |
| Bimodal lexical/acoustic congruence ("masking suspected") | **Adaptation (N2)** | The DAIC "words vs voice" idea with explicit thresholds. Papers exist; the four-way operationalisation is a product decision. |
| Everything above fused into one verdict | **Combination (N2)** | The combination is coherent but each part is separately known. |

**Verdict on the current system, stated plainly:** it is a *good, honest
instrument* built from known parts. It has no single component that would
survive a novelty challenge on its own, and two components (the in-session
repeat check and the abstention procedure) are the only places where a
defensible technical distinction might exist. That is the honest baseline. The
rest of this document is about creating mechanisms that are not in that
category.

### 1.3 The three weaknesses that matter

1. **Every measurement is scored alone.** Five measurements drifting 0.9 spread
   in the same direction are invisible; one measurement drifting 3 spreads
   dominates. There is no representation of *pattern*.
2. **Correlated features are treated as independent evidence.** Pacing has six
   measurements that mostly measure one process. The fusion can therefore
   over-count a single underlying change.
3. **The protocol is fixed and the decision rule is a threshold.** The engine
   cannot say "I need one more specific measurement to decide", and it cannot
   distinguish a transient bad morning from a sustained change.

Each of those produced a line of invention work below (§6, C01–C24).

---

## 2. Research method and its limits

- ~90 distinct searches across Google Patents, USPTO, WIPO-indexed records,
  Espacenet-indexed records, arXiv, IEEE/ACM/Springer/Elsevier indexes, ISCA
  archive, PubMed/PMC, and GitHub. Terms were expanded deliberately: not only
  "voice fatigue", but *normative modelling, Mahalanobis–Taguchi, condition
  monitoring, reliable change index, generalizability theory, Bayesian
  changepoint detection, computerized adaptive testing, Lombard compensation,
  channel normalisation, copula dependence, distributed detection*.
- Adjacent fields were searched on purpose: industrial prognostics, structural
  health monitoring, aviation FOQA, battery state-of-health, psychometrics,
  sports-science readiness scores.
- **Limits, stated up front:** (a) patent families were not checked
  jurisdiction-by-jurisdiction and pending claims were not read in full; (b) the
  searches surface indexed text, so a granted claim narrower than its abstract
  could have been missed; (c) several 2026 items are conference papers whose
  final versions may differ; (d) no experiment on human drivers was run, so
  every performance claim in §7 is a design prediction with a stated
  falsification test.

---

## 3. Research map: what is established, what is contested, what is absent

### 3.1 Speech carries sleep-loss information, but mostly *within* a person

The single most important result for this project:

| Study | Design | Result | What it means here |
| --- | --- | --- | --- |
| Thoret et al., *PLOS Comput. Biol.* 2024 ([link](https://journals.plos.org/ploscompbiol/article?id=10.1371/journal.pcbi.1011849)) | 22 women, two nights at 3 h sleep, read speech, spectro-temporal modulation features + RBF-SVM | balanced accuracy **0.86 ± 0.09** with *participant-specific* classifiers; **0.56 ± 0.09** leave-one-subject-out | The headline number is personalisation, not a population detector. Population change < 3–11 %; within-person differences larger. |
| Somvoice corpus, LREC 2026 ([link](https://aclanthology.org/2026.lrec-1.438/)) | 28 speakers, 336 recordings, normal vs total deprivation | longer reading duration (β = +0.99 s), lower phoneme rate (β = −0.14, p < .001), more pauses | Content-controlled read speech is the right elicitation; timing is the most robust family. |
| Martin et al., Interspeech 2026 ([link](https://www.isca-archive.org/interspeech_2026/martin26_interspeech.pdf)) | same corpus, eGeMAPS + SVM/RF/GB, speaker-grouped CV | UAR **0.744** deprivation, 0.706 MSLT, **0.628 KSS**, 0.662 fatigue; PVT 0.801–0.858 | Subjective sleepiness is the *hardest* target. Objective performance outcomes are easier than feelings. |
| Polle et al., Interspeech 2025 ([link](https://www.isca-archive.org/interspeech_2025/polle25_interspeech.pdf)) | 1,185 shift workers, 10,286 recordings, TRILLsson embeddings | after 6–7 prior observations per person: AUC **0.777**, balanced accuracy 0.706, r = 0.546 vs +14 % AUC over cross-sectional | Personal history is worth roughly as much as a better model. |
| Krajewski et al., Driving Assessment 2009 ([link](https://pubs.lib.uiowa.edu/driving/article/id/28109/)) | N = 12, simulator, speaker-dependent alert baseline | 83.8 % for slight-vs-strong fatigue | The "personal alert baseline" idea is 17 years old. Do not claim it. |

**Conclusion:** any novelty claim of the form "personal baseline for voice
fatigue" is dead on arrival. The live question is *what is done with the
baseline*, not whether one exists.

### 3.2 Multivariate personal deviation: the technique exists, the application does not

- **Normative modelling** (Marquand et al., *Biol. Psychiatry* 2016,
  [PubMed](https://pubmed.ncbi.nlm.nih.gov/26927419/); Marquand et al.,
  *Mol. Psychiatry* 2019, [Nature](https://www.nature.com/articles/s41380-019-0441-1))
  fits a reference model `y = f(covariates) + ε` and scores
  `z = (y − ŷ)/σ̂`. It is *mass-univariate*: one model per feature, no joint
  score.
- **Multi-task GP normative modelling** (Kia & Marquand, MICCAI 2018,
  [arXiv](https://arxiv.org/abs/1806.01047)) models correlated outputs jointly —
  but in neuroimaging, with thousands of subjects.
- **Mahalanobis in a learned latent space** (Lawry Aguila et al., MICCAI 2023,
  [arXiv](https://arxiv.org/abs/2303.12706)) is the closest published
  multivariate-deviation score: `D² = (z−μ)ᵀΣ⁻¹(z−μ)` on multimodal imaging.
- **The small-n trap is documented.** FAST-MCD needs more observations than
  dimensions and is usually recommended for `n > 5p` (Rousseeuw & Van Driessen
  1999, [DOI](https://doi.org/10.1080/00401706.1999.10485670); Boudt et al. 2017,
  [arXiv](https://arxiv.org/abs/1709.07045)); robust-distance cut-offs are
  poorly controlled when `n` is small (Hardin & Rocke 2009,
  [Springer](https://link.springer.com/article/10.1007/s11222-008-9096-5)). With
  7 sessions and 16 features, *any* 16×16 covariance is fiction.
- **Do not use a GP's predictive uncertainty as the denominator** of a deviation
  score: it is epistemic, not normative (Xu et al., *PLOS ONE* 2021,
  [link](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0252108)).
- **Within-speaker variability is largely idiosyncratic** (Lee, Keating &
  Kreiman, *JASA* 2019, [link](https://pubs.aip.org/asa/jasa/article/146/3/1568/993422/Acoustic-voice-variation-within-and-between)):
  100 speakers, 26 voice-quality variables, three days — the *shape* of
  variation differs by person. That is an argument for a personal covariance,
  and a warning that a population covariance will not transfer.

**Gap found:** no paper or patent found that fits a *speaker-specific,
error-corrected, shrunk covariance* over voice dimensions and uses its
off-manifold component as a state/novelty signal. The nearest voice work is
group-level multivariate analysis of vocal fatigue (Caraty & Montacié,
Interspeech 2010, [PDF](https://www.isca-archive.org/interspeech_2010/caraty10_interspeech.pdf),
6 readers, Wilks' lambda) and speaker-dependent classification, not
individual-level covariance geometry.

### 3.3 Reliability is the binding constraint, and it is measurable

- `SEM = SD·√(1−R)`, `MDC₉₅ = 1.96·√2·SEM ≈ 2.77·SEM` (agreement-type
  reliability; the √2 is for a difference of two measurements).
- Speech feature repeatability is *poor and heterogeneous*: median ICCs of
  0.02–0.55 across features and tasks; about half of tested features failed a
  moderate-reliability criterion ([PMC7772887](https://pmc.ncbi.nlm.nih.gov/articles/PMC7772887/);
  [J. Commun. Disord. 2023](https://www.sciencedirect.com/science/article/abs/pii/S0885230823000669)).
- Within-session repetition changes speaking rate, median F0, F0 range and
  spectral energy even after practice (2024,
  [PMC10990565](https://pmc.ncbi.nlm.nih.gov/articles/PMC10990565/)) — i.e. a
  repeat difference is not automatically a fault.
- Generalizability theory separates person / task / occasion variance and lets a
  D-study predict reliability for a given number of tasks (Brennan,
  [PDF](https://education.uiowa.edu/sites/education.uiowa.edu/files/2026-04/casma-research-report-1-archived.pdf)).
- Small-sample ICC/SEM estimates need interval reporting, not point estimates
  ([Springer 2022](https://link.springer.com/article/10.1007/s10742-022-00293-9)).

**Consequence used in this project:** the engine already carries per-feature SEM
and MDC. That makes a *reliability-weighted* multivariate model possible without
extra data collection — which is exactly what §7 P1 does.

### 3.4 Adaptive testing exists for items, not for voice tasks

- Fisher-information item selection and Bayesian expected-information-gain
  selection are standard in computerized adaptive testing
  ([PMC5968224](https://pmc.ncbi.nlm.nih.gov/articles/PMC5968224/);
  van der Linden & Pashley 1998).
- Bayesian adaptive psychophysics is used for audiometry and speech-in-noise
  ([JASA 2017](https://pubs.aip.org/asa/jasa/article/141/4/2501/1059157/Robust-and-efficient-Bayesian-adaptive);
  [NeurIPS 2015](https://proceedings.neurips.cc/paper/2015/file/d9731321ef4e063ebbee79298fa36f56-Paper.pdf)).
- A computerized adaptive *speech discrimination* test exists
  ([PubMed 9104030](https://pubmed.ncbi.nlm.nih.gov/9104030/)).
- Task choice demonstrably changes voice measurements (sustained vowel vs
  connected speech vs counting), so selecting tasks is meaningful.

**Gap found:** no study or patent that selects *which phonation/DDK/reading task
to administer next* by expected reduction in a **decision** (tier) entropy, with
recording time as the cost denominator. The CAT literature selects calibrated
items measuring one latent trait; heterogeneous voice tasks measure different,
correlated feature sets and have different costs and practice effects.

### 3.5 Environmental confounds: measurable, and partly separable

- Lombard: level rises ~0.24–0.54 dB per dB of noise (a naturalistic study
  measured **0.54 dB/dB**, F0 203 → 288 Hz, and `L1−L2` 10.1 → 2.2 dB, i.e. a
  flatter spectrum; [PMC7316514](https://pmc.ncbi.nlm.nih.gov/articles/PMC7316514)).
  The effect is **frequency-specific** ([PMC3985863](https://pmc.ncbi.nlm.nih.gov/articles/PMC3985863)).
- Distance: free-field level falls ~6 dB per doubling; real rooms need the
  critical-distance correction
  ([Etter 2013](https://zenodo.org/records/1282755/files/article.pdf)). AGC
  cannot distinguish "louder speaker" from "closer microphone".
- Channel: CMVN and fMLLR are *recognition* adaptations, not physical
  calibration; they remove stable coloration but not noise, reverb, or a Lombard
  production response ([ISCA 2006](https://www.isca-archive.org/interspeech_2006/lei06b_interspeech.pdf)).
- Blind room/SNR estimation from speech is model-dependent and content-sensitive
  ([EUSIPCO 2018](https://eurasip.org/Proceedings/Eusipco/Eusipco2018/papers/1570437986.pdf);
  [Interspeech 2017](https://www.isca-archive.org/interspeech_2017/papadopoulos17b_interspeech.pdf)).
- Controlled studies show **not all measures are equally robust**: jitter and
  CPPS survived room/microphone changes comparatively well; spectral tilt did
  not ([PMC6529301](https://pmc.ncbi.nlm.nih.gov/articles/PMC6529301/)).

**Gap found:** repeated identical content across *different noise conditions in
the same session* is used as an experimental control in Lombard research, but we
found no system that uses the pair as an **instrument** — a within-session
paired contrast whose difference cancels the channel exactly and whose
regression slope is the driver's own noise reactivity.

### 3.6 Sequential detection and change points: mature elsewhere, unapplied here

- BOCPD gives a posterior over the time since the last change point
  (Adams & MacKay 2007, [arXiv](https://arxiv.org/abs/0710.3742)).
- CUSUM: `S_t = max(0, S_{t−1} + log[f₁(x_t)/f₀(x_t)])`, alarm at `h`; the reset
  is what makes it resistant to isolated counter-evidence.
- SPRT stops at `log[(1−β)/α]` and `log[β/(1−α)]`.
- Speech applications exist for *within-recording* segmentation (stuttering,
  Parkinsonian syllable repetition; Cmejla et al. 2013), not for day-to-day
  personal deviation.
- A Bayesian changepoint detector has been used on **phonation onset** as a
  critical-transition experiment (`|DEV| = 0.99` in the last 300 samples before
  the transition, [PMC9821862](https://pmc.ncbi.nlm.nih.gov/articles/PMC9821862)) —
  a physical transition, *not* a fatigue transition.

**Gap found:** no calibrated sequential detector on personal voice residuals
that distinguishes a transient bad recording from a sustained change, and no
published false-alarm/detection-delay operating characteristic for such a system.

### 3.7 Nonlinear and information-theoretic measures: mostly not validated for fatigue

- A within-subject partial sleep-deprivation study (77 people, 372 sustained
  vowels, 395 nonlinear features including Lyapunov exponents and embedding
  dimensions) reported best nonlinear-only unweighted accuracy **77.2 % (men) /
  76.8 % (women)**, rising to 79.6/77.1 % with phonetic features; some
  phase-space features correlated with KSS (r = .56, r = −.39)
  ([full text](https://d-nb.info/1220632422/34)). Caveat: speaker-known test data;
  the paper itself lists sample entropy, MSE and DFA as *future* work.
- RQA classifies voice *pathology* strongly (91.8 ± 2.0 % correct;
  [PMC1891291](https://link.springer.com/article/10.1186/1475-925X-6-23)), but not
  fatigue.
- Between-frame entropy in sleepiness estimation correlated r = .71 with
  syllabic rate, and adding voice-quality features improved a baseline by
  19.5 % relative on dev
  ([Interspeech 2019](https://www.isca-archive.org/interspeech_2019/ravi19_interspeech.pdf)).
- Permutation entropy, multiscale entropy, pause-duration entropy, DFA/Hurst of
  speech *production*, bispectral phase coupling, and critical-slowing-down as a
  fatigue early-warning signal: **not verified** as fatigue markers. Treat as
  exploratory, and pre-register them as secondary endpoints if used at all.

### 3.8 The adjacent-field analogue that fits best

- **Mahalanobis–Taguchi (MTS)**: standardise, then `D² = zᵀR⁻¹z`, scaled so the
  reference set's mean squared distance is 1; Gram–Schmidt variants handle
  collinearity and zero variance
  ([US7043401B2](https://patents.google.com/patent/US7043401B2/en)). A human
  "health-management index" using Gram–Schmidt + Mahalanobis was filed in 2010
  ([US20100250274A1](https://patents.google.com/patent/US20100250274A1/en)).
  MTS has been criticised for conceptual and operational weaknesses
  ([Technometrics review](https://www.tandfonline.com/doi/abs/10.1198/004017002188618626)).
- **Structural health monitoring** novelty detection with tiny healthy baselines
  is the closest engineering analogue (damage index from standardised residuals,
  one-class models, limited-data uncertainty;
  [SHM 2025](https://link.springer.com/article/10.1007/s13349-025-01035-4)).
- **Aviation FOQA** supplies the *decision architecture*: composite exceedance
  rules conditioned on phase, with persistence and trend aggregation
  ([FAA AC 120-82](https://www.faa.gov/documentLibrary/media/Advisory_Circular/AC_120-82.pdf)).
- **Consumer readiness scores** (WHOOP/Oura) are personal-baseline composites
  with undisclosed weights; a 2025 review of 14 scores from 10 manufacturers
  found inconsistent windows and little validation
  ([review](https://www.degruyterbrill.com/document/doi/10.1515/teb-2025-0001/html)).
  The lesson is published weights, published windows, published uncertainty.

---

## 4. Patent landscape

### 4.1 Records that matter most

| Publication | Title / assignee / year | Claim theme | Why it matters to us |
| --- | --- | --- | --- |
| [US20140249824A1](https://patents.google.com/patent/US20140249824A1/en) | Detecting a physiological state based on speech — Speech Technology & Applied Research Corp., 2014 | Estimates time without sleep from articulatory landmarks | Direct prior art for "speech → sleepiness". |
| [US9251809B2](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/9251809) | Speech analysis for stress, fatigue and uncertainty — Reiner, 2016 | Prompted speech + **user-specific profile** + task context | Kills any claim resting on "prompted speech + personal profile". |
| [US12347563B2](https://patents.google.com/patent/US12347563B2/en) | Assessing physiological state — Cambridge Cognition, 2025 (priority 2017) | Spoken cognitive tasks **at different loads**, compare voice across tasks | The closest art to condition-controlled contrast. Its disclosure also lists environment, microphone and vocal loading as confounders. |
| [US20220284918A1](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/20220284918) | Tiredness detection — 2022 | Yawn timing/frequency/intensity from microphone | Vocal-event detection, not biomarkers. |
| [US11631395B2](https://patents.google.com/patent/US11631395B2/en) | Cognitive decline from speech — Janssen, 2023 | Ensemble of feature-subset classifiers | Crowded "feature panel + classifier" space. |
| [US12426828B2](https://patents.google.com/patent/US12426828B2/en) | Cognitive impairment from **feature distributions** — IBM, 2025 | Pause-duration **distributions** across tasks of different difficulty | Distribution-level comparison is already claimed. |
| [US10311980B2](https://patents.google.com/patent/US10311980B2/en) | Medical assessment based on voice — Canary Speech, 2019 | Ask a question, record, assess; acoustic features independent of language | Broad. Specification mentions Mahalanobis for feature stability. |
| [US20230072242A1](https://patents.google.com/patent/US20230072242A1/en) | Paired networks comparing two time-separated speech samples — Canary Speech, 2023 | Embedding difference between two samples → change in condition | **Longitudinal comparison is claimed.** Our §7 P3 must be narrower. |
| [US9070357B1](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/9070357) | Personal speech baseline, compare later speech, alert — Buchheit, 2015 | Baseline + deviation + alert | The generic architecture is old art. |
| [US11133026B2](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11133026) | Personal baseline speech model, deviation vs disorder threshold — IBM, 2021 | Baseline + threshold on deviation | As above. |
| [US11138981B2](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11138981) | Voiceprint + per-parameter variation ranges + cause identification — i2x, 2021 | Personal voiceprint, anomaly ranges, notify | Closest to "vocal fingerprint + anomaly". |
| [US9959888B2](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/9959888) | Lombard effect detection — Qualcomm, 2018 | Detect Lombard speech and respond | Lombard detection is claimed; using it to *correct* a health score is not obviously claimed. |
| [US11141102B2](https://patents.google.com/patent/US11141102B2/en) | Pulmonary function from speech + **environmental/contextual data** — IBM, 2021 | Decide whether a contour is environmental | Confounder-attribution is claimed in the pulmonary domain. |
| [US9055861B2](https://patents.google.com/patent/US9055861B2/en) | Diagnose health by voice — Samsung, 2015 | Features vs abnormal reference, monitor change | Baseline change monitoring. |
| [US20240057936A1](https://patents.google.com/patent/US20240057936A1/en) | Speech-based physiological/pathological assessment — Roche, 2024 | Reading task + voice metrics; **specification** uses Mahalanobis for segment outliers | Mahalanobis appears in specifications, not as a joint-normality decision rule. |
| [US9833174B2](https://patents.google.com/patent/US9833174B2/en) | Adaptive hearing threshold test — RIT, 2017 | Item difficulty near estimated ability; SE-based stopping | Adaptive testing with a stopping rule, in audiology. |
| [US9148732B2](https://patents.google.com/patent/US9148732B2/en) | Hearing-aid test — Sivantos, 2015 | Repeated trials, next item chosen from prior response, termination criterion | Adaptive selection + repetition, in audiology. |
| [US9812133B2](https://patents.google.com/patent/US9812133B2/en) | Synthetic-speaker detection — Nuance, 2017 | Compare **multiple samples of the same phrase**; deny if too little variance | Same-phrase repetition is claimed *for anti-spoofing*. Important: our repeat check must be distinguished from it explicitly. |
| [US12020724B2](https://patents.google.com/patent/US12020724B2/en) | Audio sample quality control — Clearspeed, 2024 | Presence, volume, speed, noise checks with prioritised feedback | Recording-quality gating is claimed. |
| [US20230377749A1](https://patents.google.com/patent/US20230377749A1/en) | Speech/language/social assessment — Aural Analytics / Linus Health, 2023 | **Specification** rejects samples failing SNR/content constraints and requests a redo | Retest-on-quality is disclosed. |
| [US7043401B2](https://patents.google.com/patent/US7043401B2/en) | Multivariate data analysis (MTS, Gram–Schmidt) — Taguchi et al., 2006 | Mahalanobis distance over variable combinations, incl. medical | The multivariate-distance machinery is patented as a method. |
| [US8620591B2](https://patents.google.com/patent/US8620591B2/en) | Human-health multivariate residual index — 2013 | Composite residual index from multiple measures | Residual-composite health indices are claimed. |

### 4.2 Crowded ground (do not build a claim here)

1. "Analyse voice to infer a health/mental state" — saturated.
2. "Personal baseline + deviation + alert" — explicitly claimed in several
   families (2015–2021).
3. "Prompted speech + personal profile + classifier" — claimed (Reiner).
4. "Compare two time-separated samples with embeddings to detect change" —
   claimed (Canary 2023).
5. "Speech quality too low → ask for a retake" — claimed/disclosed.
6. "Detect Lombard speech" — claimed (Qualcomm).
7. "Adaptive item selection with a stopping rule" — claimed in audiology.
8. "Mahalanobis distance over multivariate health features" — claimed as a
   general method (Taguchi).

### 4.3 White space, as far as this search reached

Each of these is a *narrow* slot, and each needs a claim that recites a concrete
mechanism, not an outcome:

- A joint-normality decision rule for voice in which the **error covariance is
  explicitly separated from the physiological covariance** (de-attenuation) and
  the **off-manifold component** of the distance is the trigger, with thresholds
  calibrated by leave-one-out on the same person's sessions.
- A **distributed-evidence** test: a dimension-level contrast whose null scale is
  the person's own between-session dispersion, used to accept evidence that no
  single measurement supports, with the marginal rule's abstention preserved.
- **Decision-entropy** task selection for heterogeneous voice tasks with
  seconds-of-recording in the denominator, and stopping when the tier decision
  is settled — as opposed to item-difficulty CAT or fixed protocols.
- Using an **in-session repeated fixed utterance** as a *measurement-reliability
  instrument* whose disagreement (a) suppresses the verdict and (b) updates the
  per-feature error model — distinguished from anti-spoofing and from ASR
  calibration by the purpose and the output.
- **Paired-condition differencing** across two noise levels within one session,
  where the channel cancels exactly and the estimand is the driver's own noise
  reactivity residual.
- A **persistence-gated** change detector on personal voice residuals with a
  published false-alarm/detection-delay characteristic, used to separate a bad
  morning from a sustained deviation.

**Caution, repeated:** the searches found *no* patent that reads on these as
described, which is weak evidence. Each must be checked claim-by-claim, in each
jurisdiction, before any filing decision.

---

## 5. Open-source landscape

| Repository | Approx. stars | Licence | What it is | Personal-deviation scoring? |
| --- | ---: | --- | --- | --- |
| [Inference-LAB/voiceMonitor](https://github.com/Inference-LAB/voiceMonitor) | n/v | MIT (PyPI) | Real-time vocal-fatigue monitoring, sliding windows, **claims personal-baseline calibration** | Closest existing thing. Verify how the baseline enters the score before assuming it is prior art or a competitor. |
| [LIHVOICE/Predi_COVID_Fatigue_Vocal_Biomarker](https://github.com/LIHVOICE/Predi_COVID_Fatigue_Vocal_Biomarker) | n/v | n/v | Mel spectrograms + VGG19 + classifier for COVID fatigue | No — population classifier. |
| [Fsoft-AIC/RoPADet](https://github.com/Fsoft-AIC/RoPADet) | n/v | MIT | Voice pathology under covariate shift with **learned personalisation** | Partially — personalisation, not within-person deviation. |
| [aailab-uct/Automated-Robust-and-Reproducible-Voice-Pathology-Detection](https://github.com/aailab-uct/Automated-Robust-and-Reproducible-Voice-Pathology-Detection) | n/v | GPL-3.0 | Reproducible SVD pathology experiments | No. |
| [danilodsp/AFX](https://github.com/danilodsp/AFX) | n/v | MIT | Praat-free eGeMAPS/NumPy features | No, but the most useful licence-clean reference implementation. |
| [jcvasquezc/disvoice](https://github.com/jcvasquezc/disvoice) | n/v | MIT | Glottal/phonation/articulation/prosody feature framework | No. |
| [SuperKogito/spafe](https://github.com/SuperKogito/spafe) | ~483 | BSD-3 | Praat-free filterbanks/cepstra | No. |
| [yzhao062/pyod](https://github.com/yzhao062/pyod) | ~10k | BSD-2 | Anomaly detection library | Only if fitted per speaker — a building block, not a method. |
| [online-ml/river](https://github.com/online-ml/river) | ~6.1k | BSD-3 | Streaming ML + drift detection | Useful for online baseline updating. |
| [arundo/adtk](https://github.com/arundo/adtk) | ~1.2k | MPL-2.0 | Rule-based/unsupervised TS anomaly detection | Building block. |
| [xuhongzuo/couta](https://github.com/xuhongzuo/couta) | ~76 | Apache-2.0 | Calibrated one-class classifier for TS | Relevant to calibrated novelty, per-series. |
| [TheDatumOrg/TSB-UAD](https://github.com/TheDatumOrg/TSB-UAD) | ~220 | Apache-2.0 | Benchmark of TS anomaly detection | Evaluation methodology. |
| [audeering/opensmile](https://github.com/audeering/opensmile) | n/v | audEERING licence | eGeMAPS/ComParE | Not licence-clean for a shipped product. |

Nothing in the open-source landscape implements a speaker-specific,
error-corrected covariance with an off-manifold trigger, and nothing implements
decision-theoretic task selection for voice protocols. That is consistent with
the literature gap, and it is also the kind of absence that means "no one has
bothered" as often as it means "no one has managed".

---

## 6. Twenty-four innovation candidates

Each candidate states the mechanism, the closest thing already published, my own
novelty judgement, and a decision. "Park" means the idea is sound but cannot be
tested with the data this project can obtain in this phase; "reject" means the
prior art or the statistics make it a dead end.

### C01 — Personal Voice-State Ellipsoid (reliability-whitened, shrunk, personal Mahalanobis) `[implemented]`

**Mechanism.** Reduce 16 measurements to 5 readiness-oriented dimension scores,
estimate the driver's own `5×5` correlation with fixed shrinkage toward identity,
and compute `D² = gᵀR⁻¹g` against leave-one-out-calibrated thresholds. The
orienting step (`better` semantics applied *before* averaging) is what makes the
dimension score a direction rather than a cancellation.

**Prior art.** Normative modelling (Marquand 2016), multi-task GP normative
models (Kia 2018), latent-space Mahalanobis (Lawry Aguila 2023), MTS
(`US7043401B2`), residual health indices (`US8620591B2`). 

**Novelty: N3.** The components are all published; the *application to a
speaker's own small baseline with explicit error separation and an off-manifold
trigger* was not found. Weak alone; useful as the substrate for C02/C03.

**Decision: pursue** — implemented as `engine/deviation.py`, validated by
`bench/innovation_check.py` (null exceedance 5.3 % at a nominal 5 % threshold).

### C02 — Off-manifold decomposition and contribution attribution `[implemented]`

**Mechanism.** Split `D²` into the part carried by the leading eigenmodes of the
driver's covariance ("directions this voice normally moves in") and the remainder
in the minor subspace. A large remainder means a *shape* never produced by this
driver. Contribution attribution `c_g = g_g·(R⁻¹g)_g` sums to `D²` and names the
dimensions responsible.

**Prior art.** PCA-based novelty detection in SHM; Mahalanobis in latent space;
"distance in the orthogonal complement" is standard in multivariate SPC. The
*use as a state-versus-instrument discriminator in voice* is the new part.

**Novelty: N3.** Testable consequence: a session that lands off-manifold should
have a higher repeat-phrase inconsistency rate than one that is far but on-axis.
That is falsifiable with existing bench data and, later, field data.

**Decision: pursue** — implemented; the falsification test is proposed in §8.

### C03 — Distributed-evidence contrast with an empirical personal null `[implemented]`

**Mechanism.** For each dimension, `t = mean(readiness z) / sd_group`, where
`sd_group` is the between-session SD of that dimension's mean z for this driver.
Threshold 2.58 (family-wise ≈ 5 % over five dimensions). A dimension can be
flagged while every individual measurement is inside its own MDC.

**Prior art.** Fisher/Stouffer combination (needs independent p-values),
distributed detection (needs known dependence), G-theory D-studies (not a test).
The *empirical group-level null* is the honest small-n substitute.

**Novelty: N3.** Measured window: in the bench, a uniform 0.9-spread pacing shift
is flagged by the contrast while the marginal rule flags nothing. That number is
a property of this generative model, not a claim about drivers — the field study
must re-measure it.

**Decision: pursue** — implemented; report the window as an empirical result.

### C04 — Contradiction detector (instrument self-diagnosis) `[implemented, partial]`

**Mechanism.** Inside one dimension, a convincing move (≥ 2.58 oriented z) that
is contradicted by a clear move the other way (≤ −2.0 oriented z) is labelled
`discordant`. Departure-type measurements (pitch level) are excluded because they
have no direction and therefore cannot contradict anything.

**Prior art.** Recording-quality gating (`US12020724B2`), retest-on-failure
disclosures (`US20230377749A1`), repeat-phrase anti-spoofing (`US9812133B2`).
None of them detects *internal disagreement between physiological measurements*.

**Novelty: N2–N3.** Simple statistic; the distinctive part is the exclusion of
non-directional measurements and the use as a verdict-suppressing reliability
signal rather than as a data-quality complaint.

**Decision: pursue (partial)** — the simple version ships; the variance-
decomposition version is P3 in §7.

### C05 — Expected-information-gain task selection `[implemented]`

**Mechanism.** `U(t) = max(0, H₀ − H(t))/cost_t` where `H` is the entropy of the
tier decision under a Gaussian posterior over the fused score, whose variance is
propagated through **numeric derivatives of the real scoring function**. The
posterior update for a feature measured by a task is the conjugate Gaussian form
`v' = v·r/(v+r)`.

**Prior art.** CAT item selection, Bayesian adaptive psychophysics, adaptive
hearing tests (`US9833174B2`, `US9148732B2`). None selects among heterogeneous
voice tasks by decision entropy per second.

**Novelty: N3.** Testable consequence: for a given entropy target, the planner
needs fewer seconds than the fixed order. In the bench the first choice removes
0.69 of 0.69 nats for 12 s; the fixed order spends 6 s on /pataka/ first and
removes 0.10. That is a real measured difference **in the model**; whether it
holds with real drivers is an experiment, not a result.

**Decision: pursue** — implemented as `engine/adaptive.py`, advisory only.

### C06 — Decision-entropy stopping rule `[implemented]`

**Mechanism.** Stop when `H < 0.35` nats or the best remaining utility is below
0.004 nats/s, instead of counting tasks.

**Prior art.** SE-based stopping in adaptive testing; FOQA-style sufficiency
rules. 

**Novelty: N2.** A stopping rule by itself is thin. It matters because it turns
"three questions" into a stated decision criterion, which is what a safety case
needs.

**Decision: keep** as part of C05; do not claim alone.

### C07 — Two-timescale state model with partial pooling `[proposed]`

**Mechanism.** Decompose the observation into a slow personal level `b_t`
(EWMA or random walk, half-life ~30 sessions), a session deviation `δ_t`, and
measurement error `e_t`; estimate with a hierarchical model so a driver with 4
sessions borrows strength from the fleet while a driver with 40 is essentially
self-referencing. Score the posterior of `δ_t`, not the raw difference.

**Prior art.** Hierarchical Bayesian normative models with site random effects
(Kia et al. 2020, [PMC7614761](https://pmc.ncbi.nlm.nih.gov/articles/PMC7614761/));
non-Gaussian normative modelling (de Boer 2024,
[MIT Press](https://direct.mit.edu/imag/article/doi/10.1162/imag_a_00132/120371/));
meta-learned speaker-dependent fatigue models (Polle 2025).

**Novelty: N2.** The combination (voice + hierarchical partial pooling + explicit
error term) is plausible but the field is close. The defensible narrow version is
the **cold-start shrinkage schedule**: how much fleet prior to use as a function
of sessions, with a stated criterion.

**Decision: propose** (P4 territory), low priority for a patent.

### C08 — Persistence-gated sequential change detection `[proposed]`

**Mechanism.** Run a one-sided CUSUM on the personal residual `r_t` (or on the
log-likelihood ratio between "normal" and "deviated" personal densities), with
`k = 0.5σ`, and require either two consecutive alarms or a BOCPD posterior
`P(run length < 2) > 0.8` before the verdict changes. Publish the ARL₀ and the
detection delay.

**Prior art.** Page CUSUM, Wald SPRT, Adams–MacKay BOCPD; speech changepoints
only within-recording (Cmejla 2013).

**Novelty: N3** for the *operating characteristic* framing: a readiness system
that states "1 false alarm per 60 driver-sessions, median delay 2.1 sessions" is
a different object from a threshold. Falsifiable by simulation and by replay on
archived sessions.

**Decision: propose** — highest-value unbuilt item for a safety argument.

### C09 — Recovery / restitution modelling `[proposed]`

**Mechanism.** After a flagged session, model the return trajectory
`d(τ) = d₀·exp(−τ/λ) + c` and estimate `λ` (recovery time constant) and the
residual `c` (persistent shift). A long `λ` or non-zero `c` is a different
finding from a single bad morning. Requires ≥2 measurements per day or daily
measurements after a flag.

**Prior art.** Battery state-of-health degradation curves; sports-science
recovery modelling. In voice: nothing found.

**Novelty: N3.** Cheap to compute once data exists; impossible to validate now
(the app has at most one session per driver per day).

**Decision: park** until the protocol supports a same-day retest.

### C10 — Paired-condition differencing against the channel `[proposed]`

**Mechanism.** Record the fixed sentence twice in one session, once in the
ambient condition and once with a controlled noise source (or before/after the
cabin fan). Because the microphone, room and speaker are constant across the
pair, the difference cancels every time-invariant channel effect *exactly*, and
the estimand is the driver's noise reactivity: 
`Δ = (f0₂ − f0₁) − β̂(N₂ − N₁)`.

**Prior art.** Lombard detection (`US9959888B2`); Lombard TTS adaptation
(`US12315490B2`); the Lombard Grid design uses the same sentences across
conditions; Cambridge Cognition compares voice across cognitive loads
(`US12347563B2`).

**Novelty: N2–N3.** Paired differencing is an old experimental-design idea; using
it as a *runtime instrument* for a readiness decision, with the driver's own
slope, was not found. The claim would have to recite the pairing, the cancellation
and the residual test.

**Decision: propose** (P5) — needs a controlled noise source in the kiosk.

### C11 — Blind channel identification from repeated content `[proposed]`

**Mechanism.** Across sessions, the same sentence is spoken by the same person
through the same microphone. The long-term average spectrum of that utterance is
therefore `S(f) = V(f)·H(f)`; changes in `H` (device, gain, position) can be
tracked by the *ratio* of consecutive long-term spectra, and removed before
scoring. This is CMVN done on controlled content, at the level of the physical
channel.

**Prior art.** CMVN/fMLLR; blind normalisation of speech from different channels
([Eurospeech 2003](https://www.isca-archive.org/eurospeech_2003/levin03_eurospeech.pdf));
paired-content channel normalisation (2025 preprint).

**Novelty: N1–N2.** Almost certainly obvious given CMVN + fixed content. 

**Decision: reject as a claim; implement as hygiene if microphone changes become
a real problem.**

### C12 — Vocal self-consistency index `[implemented, partial]`

**Mechanism.** The same sentence twice: per-feature differences vs MDC, giving a
stable/borderline/unstable verdict that can block scoring. The proposed extension
is a **variance decomposition** across the pair (and across the three vowels):
within-session repeatability vs between-session variation, per feature, per
driver — a one-person G-study.

**Prior art.** Repeat-phrase variance in anti-spoofing (`US9812133B2`);
within-talker stability studies (2024, [PMC10990565](https://pmc.ncbi.nlm.nih.gov/articles/PMC10990565/));
variability-as-feature in speaker verification (Sahidullah & Kinnunen 2016).

**Novelty: N3** for using *disagreement between two productions of the same
content* as a state/instrument signal in a readiness decision. **N2** for the
G-study extension (textbook method, new domain).

**Decision: pursue the implemented version; propose the G-study as P3.**

### C13 — Cold-start shrinkage schedule `[proposed]`

**Mechanism.** Explicitly model how much population prior to mix into the
personal baseline as a function of `n` sessions and measured reliability,
`w(n) = n/(n+k)` with `k` chosen so the personal estimate dominates by session 7.

**Prior art.** Standard empirical-Bayes shrinkage; hierarchical normative models.

**Novelty: N1.** The formula is textbook. 

**Decision: reject as a claim; use as an implementation detail.**

### C14 — Within-session paired differencing for channel cancellation `[proposed]`

**Mechanism.** Any two tasks recorded minutes apart share a channel. Score the
*difference* between them for channel-sensitive features (level, spectral tilt,
CPP) and the *level* for channel-robust features (jitter, CPPS at fixed level,
timing). A per-feature decision about which mode to use, driven by that feature's
measured sensitivity to the channel.

**Prior art.** Not found in voice readiness. Adjacent: paired recordings in
voice-quality reproducibility studies.

**Novelty: N2–N3.** Cheap to implement; the claim would need the per-feature
mode-selection rule.

**Decision: propose** — fold into P5.

### C15 — Calibrated abstention with distribution-free risk `[proposed]`

**Mechanism.** Conformal prediction on the fused score: keep a calibration set of
past sessions, and output the tier *set* whose empirical coverage is ≥ 95 %.
Abstain when the tier set has more than one element.

**Prior art.** Conformal prediction is mature; 2025–26 work applies it to SER
([arXiv 2503.22712](https://arxiv.org/html/2503.22712v4)), speech quality (ConformalMOS,
Interspeech 2026) and biomarker trajectories (NeurIPS 2025). **No** voice-health
application found.

**Novelty: N2.** The obstacle is real: conformal guarantees need exchangeability,
and a driver's sessions are not exchangeable across seasons or vehicles. A
*within-driver, within-period* calibration is the honest narrowing.

**Decision: propose as an experiment, not a claim.**

### C16 — Task-invariance weighting `[proposed]`

**Mechanism.** For each feature compute how much of its variance is task-driven
(vowel vs reading) versus occasion-driven, per driver; weight the feature by the
occasion share. A feature that moves because the task changed is not evidence
about the driver.

**Prior art.** G-theory variance components; task effects on voice measures are
documented.

**Novelty: N2.** Sound engineering; weak as an invention.

**Decision: park.**

### C17 — Cumulative vocal-load dose model `[proposed]`

**Mechanism.** Integrate phonation time and estimated vocal effort across the
shift to model vocal fatigue as a dose–response, then compare the *next morning's*
voice against the predicted recovery. This is a physiological model, not a
classifier.

**Prior art.** Vocal-load literature (VocDoc, Haufe 2024,
[ScienceDirect](https://www.sciencedirect.com/science/article/pii/S1746809423010285));
Lombard recovery differences in hyperfunction (2022,
[ASHA](https://pubs.asha.org/doi/10.1044/2022_JSLHR-21-00508)).

**Novelty: N2.** Requires shift-long audio, which this product deliberately does
not collect (privacy). 

**Decision: reject for this product** (data collection contradicts the privacy
position). Keep as a research note.

### C18 — Per-driver feature selection by reliability × sensitivity `[proposed]`

**Mechanism.** For each driver and feature, estimate `reliability` (already in the
baseline) and `sensitivity` (how much the feature moves on known-degraded
sessions); keep the features with the best product. This is a personalized,
shrinkage-regularised feature set.

**Prior art.** Feature selection is ubiquitous; per-subject selection in
pathology detection exists (RoPADet).

**Novelty: N1–N2.** Needs labelled degraded sessions per driver, which do not
exist.

**Decision: park.**

### C19 — Context-conditioned personal norms `[proposed]`

**Mechanism.** Condition the personal baseline on covariates known at check-in
time (time of day, days since last rest day, self-reported sleep, season,
vehicle). Score the residual against the *conditional* norm.

**Prior art.** This is normative modelling with covariates, directly (Marquand
2016; Bethlehem 2022 brain charts use sex-stratified GAMLSS).

**Novelty: N1** as a method; N2 only if the covariate set is voice-specific and
the conditioning is shown to remove a confound that matters.

**Decision: reject as a claim; adopt as a modelling improvement if the fleet data
supports it.**

### C20 — Trajectory-shape features in personal state space `[proposed]`

**Mechanism.** Project each session into the driver's own PCA space and describe
the *path*: speed, curvature, dwell time near the boundary, and direction entropy
over the last `k` sessions.

**Prior art.** Trajectory analysis in disease progression; not found for voice
readiness.

**Novelty: N2.** With 7 sessions a trajectory has 6 segments; curvature is noise.

**Decision: park** until ≥30 sessions per driver exist.

### C21 — Nearest-neighbour trajectory retrieval from own history `[proposed]`

**Mechanism.** Given today's state vector, retrieve the `k` most similar past
sessions and report what happened next ("this pattern preceded two advisory days
in your history"). A case-based explanation layer, not a new model.

**Prior art.** Case-based reasoning; nearest-neighbour prototyping in meta-learned
fatigue models (Polle 2025).

**Novelty: N1.** Explanatory value, no technical contribution.

**Decision: reject as invention; consider as UX.**

### C22 — Channel-invariant representation learning `[proposed]`

**Mechanism.** Train an encoder with an adversarial channel classifier (or a
paired-content reconstruction loss) so that the embedding is invariant to device
and room while remaining sensitive to state. Requires paired recordings across
devices.

**Prior art.** Domain-adversarial training is standard; paired-content channel
normalisation preprints exist (2025).

**Novelty: N1** (application) and it needs data this project does not have.

**Decision: reject for this phase.**

### C23 — Within-recording micro-state detection `[proposed]`

**Mechanism.** Detect short arrests, syllable-rate collapses and pitch-reset
anomalies inside a single 20 s recording; count and time them. A within-session
analogue of microsleeps.

**Prior art.** Disfluency/changepoint detection within recordings (Cmejla 2013);
pause analysis for sleepiness (Martin 2022).

**Novelty: N2.** Plausible; requires careful control of content and breathing.

**Decision: park** — moderate value, high false-positive risk.

### C24 — Complexity battery as secondary markers `[proposed]`

**Mechanism.** Permutation entropy of the pause-duration sequence, DFA exponent of
the F0 contour, sample entropy of the vowel waveform; used as secondary endpoints
with pre-registered directions.

**Prior art.** See §3.7 — mostly unvalidated for fatigue, strongly validated for
pathology.

**Novelty: N0–N1.** 

**Decision: reject as a claim; include in the research protocol as exploratory
endpoints, clearly labelled.**

### 6.1 Candidate summary

| ID | Candidate | Novelty | Status |
| --- | --- | --- | --- |
| C01 | Personal voice-state ellipsoid | N3 | implemented |
| C02 | Off-manifold decomposition + attribution | N3 | implemented |
| C03 | Distributed-evidence contrast, personal null | N3 | implemented |
| C04 | Contradiction detector | N2–N3 | implemented (simple form) |
| C05 | EIG task selection | N3 | implemented |
| C06 | Decision-entropy stopping | N2 | implemented (part of C05) |
| C07 | Two-timescale state model | N2 | proposed |
| C08 | Persistence-gated change detection | N3 | proposed |
| C09 | Recovery/restitution model | N3 | parked |
| C10 | Paired-condition differencing | N2–N3 | proposed (P5) |
| C11 | Blind channel identification | N1–N2 | rejected as claim |
| C12 | Vocal self-consistency index | N3 | implemented (partial) |
| C13 | Cold-start shrinkage | N1 | rejected as claim |
| C14 | Per-feature paired/absolute mode | N2–N3 | proposed (fold into P5) |
| C15 | Conformal abstention | N2 | proposed experiment |
| C16 | Task-invariance weighting | N2 | parked |
| C17 | Vocal-load dose model | N2 | rejected (privacy conflict) |
| C18 | Per-driver feature selection | N1–N2 | parked |
| C19 | Context-conditioned norms | N1 | rejected as claim |
| C20 | Trajectory-shape features | N2 | parked |
| C21 | Trajectory retrieval | N1 | rejected |
| C22 | Channel-invariant representation | N1 | rejected for now |
| C23 | Micro-state detection | N2 | parked |
| C24 | Complexity battery | N0–N1 | exploratory only |

---

## 7. Five detailed proposals

Two are implemented (`[implemented]`), one is partly implemented (`[partial]`),
two are design-only (`[proposed]`). Each proposal ends with the experiment that
could **falsify** it, because a proposal without a failure condition is marketing.

---

### P1 — Personal Voice-State Ellipsoid `[implemented]`

**Name.** Multivariate Personal Deviation with off-manifold decomposition (MVPD).

**Problem.** A readiness score built from independent per-feature comparisons
cannot represent *pattern*: it misses coordinated sub-threshold change and it
double-counts correlated measurements as independent evidence.

**Existing approaches and their limits.**
- Population classifiers (SOMVOICE, Voiceome/HuBERT): degrade badly on unseen
  speakers; the PLOS 2024 result drops from 0.86 to 0.56 out-of-speaker.
- Personal z-scores per feature (current engine; also Krajewski 2009): no joint
  structure, no contradiction detection.
- Normative modelling (Marquand 2016): univariate per feature, needs hundreds of
  reference subjects.
- MTS / Mahalanobis health indices (`US7043401B2`, `US8620591B2`): assume a
  usable covariance estimate, which a 7-session personal baseline does not give.

**Proposed approach.** Estimate a *small* (5-dimensional) personal covariance
from the driver's own sessions, with (a) fixed shrinkage, (b) readiness
orientation applied per feature *before* aggregation, (c) empirical
leave-one-out thresholds instead of chi-square, and (d) a split of the distance
into an "expected variation" part and an "off-manifold" part.

**Mathematical formulation.**

Let `x_j` be a measurement, `m_j` its personal median, `s_j` its personal
robust spread (`max(1.4826·MAD, SEM)`), and `b_j ∈ {+1, −1, 0}` its 
`better` direction.

```
raw z:        z_j = (x_j − m_j) / s_j
oriented z:   z*_j = z_j                if b_j = +1
                     = −z_j             if b_j = −1
                     = −|z_j|           if b_j = 0   (departure-is-worse)
dimension:    g_k = (1/|M_k|) Σ_{j∈M_k} z*_j
correlation:  R̂ = (1−λ)·corr(imputed G) + λ·I ,  λ = max(0.15, K/(K+n))
distance:     D² = gᵀ R̂⁻¹ g
spectrum:     R̂ = Σ_m λ_m v_m v_mᵀ   (λ_1 ≥ λ_2 ≥ …)
off-manifold: O = Σ_{m>M} (v_mᵀ g)² / λ_m ,  M = 2
expected:     A = D² − O
off share:    O / (A + O)
contrast:     t_k = g_k / SD_k          (SD_k from the driver's own sessions)
contribution: c_k = g_k (R̂⁻¹ g)_k ,  Σ_k c_k = D²
```

Null thresholds:
```
for i in sessions: R̂₋ᵢ = fit without session i
                   D²₋ᵢ, O₋ᵢ = score session i against R̂₋ᵢ
threshold_D = P95({D²₋ᵢ})   if n ≥ 10   else max({D²₋ᵢ})
threshold_O = P95({O₋ᵢ})    if n ≥ 10   else max({O₋ᵢ})
resolution   = 1/(n+1)
```

**Algorithm.**
1. Build orientations from `config.MEASUREMENTS[j]["better"]`.
2. Compute `g` and per-feature detail for the session.
3. Keep dimensions present in ≥ 50 % of the baseline sessions.
4. Build `R̂` (impute missing with 0, shrink, clip to ±0.95, diagonal 1).
5. Eigendecompose; `M = min(2, K−1)`.
6. Leave-one-out loop → thresholds and their empirical distribution.
7. At score time: subset `R̂` to present dimensions, compute `D²`, `O`, `A`,
   contrasts, contributions.
8. Decide the pattern label in a fixed order:
   `discordant` → (`within-range`, or `distributed_shift` if a contrast ≥ 2.58) →
   `off_manifold` (D² over threshold, O over threshold, ≥2 dimensions displaced
   in *opposite* directions) → `joint_shift` (some feature ≥ 1.96) →
   `subthreshold_joint`.
9. Never modify the score. Emit findings and two flags.

**Example (from `bench/innovation_check.py`, seed 20261123, 12 synthetic sessions).**

```
baseline        : 5 dimensions, shrinkage 0.294, 2 modes
threshold       : D² = 5.766 (empirical 95th pct, leave-one-out)
null (300 obs)  : 5.3 % exceed, 3.3 % off-manifold
distributed     : 0.9-spread uniform pacing shift
                  D² = 1.33, max |z| = 1.70, marginal rule flags NOTHING
                  pattern = distributed_shift
single large    : f0Median +3 spreads → D² = 6.51, pattern = joint_shift
off-manifold    : prosody down / quality up → 16/20 draws off_manifold
conflict        : range up / variability down → pattern = discordant
```

**Why it might outperform.** Three distinct mechanisms, each independently
testable: (i) orientation-before-averaging makes a dimension a direction, so
opposing unhealthy movements add instead of cancelling; (ii) shrinkage plus
dimension reduction is the only way a 7-session covariance is estimable at all;
(iii) the off-manifold split separates "this driver is worse" from "this driver
produced a shape I have never seen", which is exactly the distinction between a
state change and an instrument fault.

**Computational requirements.** 5×5 linear algebra, ≤ 20 LOO fits per baseline
build. Measured: baseline rebuild with the joint model is milliseconds; the
whole 300-draw calibration bench runs in about 2 s on the i7-13620H CPU with no
GPU. Fits the RTX 4060 laptop trivially.

**Potential patentable aspects (for counsel to assess).**
- Orientation of per-feature deviations into a common "unhealthy" axis *before*
dimension aggregation, then a covariance-based joint distance on the aggregated
vector.
- Splitting the distance into expected/off-manifold components and using the
off-manifold component as a *reliability* trigger.
- Leave-one-out personal thresholds with an explicitly reported resolution
`1/(n+1)` and a decision to abstain when resolution is insufficient.

**Closest prior art.** `US7043401B2` (MTS), `US8620591B2` (residual health
index), `US20100250274A1` (Gram–Schmidt health index), Marquand 2016, Kia 2018,
Lawry Aguila 2023, `US20240057936A1` (Mahalanobis in a specification).
**Distinction to argue:** those either (a) assume a population-scale reference,
(b) treat distance as a single scalar without the subspace split, or (c) do not
separate measurement error from physiological covariance. Whether that is
technically meaningful — and not obvious in view of the cited art — is precisely
the question a patent attorney must answer; it cannot be settled here.

**Experimental validation.** (1) Null calibration on archived healthy sessions:
false-alarm rate at the stated threshold. (2) Sensitivity: staged degradations
(time-stretch, level drop, noise injection, vowel flattening) → does the joint
layer fire before the marginal rule, and at what effect size? (3) Criterion
validity: does the joint flag agree with an independent same-day measure (KSS,
PVT) better than the marginal score? (4) Instrument specificity: is off-manifold
enrichment higher in sessions with a deliberately moved microphone?

**Falsification.** If, on ≥200 real sessions, (a) the null exceedance is far from
nominal, or (b) the joint flag adds no information over the marginal score for
predicting an independent degradation label, or (c) off-manifold is not enriched
in instrument-fault sessions, the proposal fails and should be removed rather
than tuned.

---

### P2 — Decision-directed adaptive protocol `[implemented]`

**Name.** Expected-Information-Gain task selection (EIG-Protocol).

**Problem.** The check-in runs a fixed six-task protocol. A driver whose pacing
is already well measured still spends time on another vowel, while the dimension
that actually decides the tier may be unmeasured. Fixed protocols also give no
principled stopping rule.

**Existing approaches and their limits.** Fixed clinical protocols (DAIC-style);
CAT (selects items measuring one latent trait, no cost model, no heterogeneous
tasks); Bayesian adaptive audiometry (binary responses, one stimulus dimension);
Cambridge Cognition's task-difficulty adaptation (`US12347563B2`) — adapts
difficulty, not *which measurement* to acquire.

**Proposed approach.** Treat the protocol as a sequential experiment whose
objective is the tier decision. Each remaining task is scored by the expected
reduction in the entropy of the tier distribution per second of recording, using
the real scoring function as the link between features and the decision.

**Mathematical formulation.**

```
belief over the score:      S ~ N(S₀, V),  V = Σ_j (∂S/∂z_j)² v_j
numerical gradient:         ∂S/∂z_j ≈ S(x_j + s_j) − S(x_j)   (one spread)
prior variance:             v_j = (SEM_j / s_j)²    if measured
                                  = 1                 if not measured
observation model:          task t measures j with noise r_tj = (SEM_j/s_j · κ_t)²
conjugate update:           v'_j = v_j r_tj / (v_j + r_tj)
coverage:                   C = Σ_k w_k · (available weight in k / total weight in k)
abstain:                    a = 1 / (1 + exp((C − C_gate)/0.06))
tier masses:                p_c = [Φ((hi_c−S₀)/√V') − Φ((lo_c−S₀)/√V')] · (1−a)
entropy:                    H = −Σ_c p_c log p_c
utility:                    U(t) = max(0, H₀ − H_t) / cost_t
choice:                     t* = argmax_t U(t)
stop:                       H₀ < 0.35 nats   or   max_t U(t) < 0.004 nats/s
```

Notes that matter:
- `∂S/∂z` is numerical, so the planner cannot drift out of sync with
  `config.py`. There is no analytic approximation of the fusion curve to
  re-derive when weights change.
- The conjugate update is exact only for a Gaussian feature and a Gaussian
  observation; it is used as a local linearisation, and the Gaussian-entropy
  criterion is a *design heuristic*, not a calibrated posterior. That is why the
  output is advisory and the fixed protocol remains the default.
- `repeat` is excluded until `passage` is done, and its observation noise is
  doubled because the same content through the same microphone is a reliability
  check, not an independent sample.

**Example (bench, vowels completed, coverage 0.442).**

```
entropy H₀ = 0.691 nats;  score SD 0.6 pts;  P(green)=0.465, P(abstain)=0.535
candidates:
  passage  ΔH=0.688  cost 12 s  U=0.0573  coverage→0.933
  pataka   ΔH=0.105  cost  6 s  U=0.0174  coverage→0.509
chosen: passage     (fixed order would spend 6 s on /pataka/ first, ΔH=0.105)
```

**Why it might outperform.** The denominator is time, not information, so the
planner prefers a 12 s reading that settles the decision over a 6 s task that
barely moves it. The criterion also naturally stops: once the tier is settled,
no task can have positive expected value, so the protocol ends early instead of
running to a fixed count.

**Computational requirements.** K+1 fusion evaluations per planning step (K ≈ 20
features), plus a handful of entropies. Sub-millisecond; no GPU. Bench runtime
is dominated by the synthetic data generator, not the planner.

**Potential patentable aspects.**
- Utility defined on the *entropy of a categorical safety decision* rather than
  on parameter variance, with seconds of recording as the cost.
- Selection across *heterogeneous tasks* that measure overlapping, correlated
  feature sets, using an observation model that encodes task-specific noise.
- A stopping rule derived from the same quantity.

**Closest prior art.** `US9833174B2`, `US9148732B2`, `US20230190142A1` (adaptive
hearing tests with stopping rules), `US12347563B2` (task selection by difficulty),
van der Linden & Pashley 1998, Bayesian adaptive psychophysics.
**Distinction to argue:** audiology adapts a single difficulty parameter toward a
threshold; this selects among qualitatively different elicitations to reduce the
entropy of a *multi-category* decision, with heterogeneous costs. Whether that is
inventive over CAT plus a cost term is an open legal question, not a technical one.

**Experimental validation.** Randomise drivers to fixed-order vs planner-order;
primary endpoint seconds-to-decision at equal or better tier accuracy against an
independent label; secondary: entropy actually realised after the chosen task
(ex-post check of the planner's prediction), protocol completion rate, driver
burden. Negative control: a planner that randomises task order should show no
advantage.

**Falsification.** If the planner's predicted entropy reduction does not
correlate with the observed reduction (Spearman < 0.3), or if seconds-to-decision
is not shorter at equal accuracy, the model is wrong and the adaptive layer
should be withdrawn.

---

### P3 — Instrument self-diagnosis by reproducibility decomposition `[partial]`

**Name.** Reliability-Aware Verdict Suppression (RAVS).

**Problem.** The engine multiplies every measurement's confidence by a recording
quality score, but it cannot tell whether *this particular session's* measurements
are reproducible. A session can be quiet and clean and still be unrepresentative
(the driver read the sentence differently, the microphone moved 10 cm, the voice
was warming up).

**Existing approaches and their limits.** Recording-quality gates
(`US12020724B2`) test the *signal*, not the *measurement*. Repeat-phrase variance
is used in anti-spoofing (`US9812133B2`) to detect replay, not to qualify a
physiological reading. G-theory provides the right mathematics but is used
offline in research, not as a per-session runtime gate.

**Proposed approach.** Use the two readings of the same sentence as a *paired
error probe*: estimate the session's own error variance per feature, compare it
with the baseline's SEM, and if the session's error exceeds it, either re-weight
the feature down or suppress the verdict.

**Mathematical formulation.**

```
paired error:      ê²_j = (y_j^(1) − y_j^(2))² / 2          (two readings, same content)
inflation:         κ_j = ê²_j / SEM²_j
session error:     SEM*_j = SEM_j · sqrt(max(1, κ_j))
reliability:       ρ_j = 1 − SEM*_j / (s_j + SEM*_j)
weight in fusion:  w*_j = w_j · ρ_j
decision:          unstable  if  #{j : κ_j > 4} ≥ 3   or   any core j has κ_j > 9
```

The general form is a one-person generalizability study: with `n_t` tasks and
`n_o` occasions,

```
Eρ² = σ²_person / (σ²_person + σ²_person×task / n_t + σ²_error / (n_t·n_o))
```

so the protocol can state, for this driver, how many tasks are needed for a
given reliability — which is the D-study the adaptive planner approximates
online.

**Example.** Current bench: identical takes → `stable` (index 1.0, 0 of 9 pairs
beyond MDC); a 10 % time-stretched second take → `unstable` (4 of 9 pairs). The
proposed extension would turn that into a per-feature `κ_j` and re-weight the
score, instead of only flagging.

**Why it might outperform.** It converts a pass/fail consistency check into a
per-feature error estimate, which is exactly the quantity the fusion already
uses. It also gives an honest explanation to the driver ("the two readings
disagreed on pitch range") grounded in a measured quantity rather than a vibe.

**Computational requirements.** Negligible.

**Potential patentable aspects.** Using same-content repetition to *estimate and
update the measurement-error model used for scoring*, and suppressing a
physiological verdict when the estimate is inconsistent with the historical
error model.

**Closest prior art.** `US9812133B2` (repeat-phrase anti-spoofing: too little
variance → reject), `US12020724B2` (audio quality checks), `US20230377749A1`
(specification: reject and repeat on quality failure), repeatability literature.
**Distinction to argue:** the purpose and the output differ — an error estimate
that propagates into a weighted score, not a spoof decision or a data-quality
complaint. That distinction is narrow; this is the weakest of the five on
inventive step.

**Experimental validation.** Does `κ_j` predict the *next* session's absolute
difference from the current one better than the baseline SEM does? That is a
direct, falsifiable test of whether the pair carries information about the
session's error. If not, the extension is worthless.

**Falsification.** If `κ_j` has no out-of-sample predictive value for
session-to-session error (or is dominated by content effects), revert to the
current flag-only behaviour.

---

### P4 — Persistence-gated personal change detection `[proposed]`

**Name.** Dual-timescale state model with persistence gating (DTS-CUSUM).

**Problem.** The current verdict compares today against a rolling median. That
conflates three things: a transient bad morning, a slow drift, and a genuinely
new sustained state. A single anomalous session is treated the same as the third
in a row.

**Existing approaches and their limits.** Threshold-on-baseline (current; also
`US9070357B1`, `US11133026B2`); BOCPD and CUSUM (mature, no voice-readiness
operating characteristics); meta-learned per-speaker models (Polle 2025) predict
today from history but do not model *state transitions*; battery SOH methods
estimate a latent degradation but with far more frequent observations.

**Proposed approach.** Separate a slow personal level from a fast session
deviation, then run a calibrated sequential test on the fast component with a
persistence requirement, and report the operating characteristic (false alarms
per 100 sessions, median detection delay) as part of the product.

**Mathematical formulation.**

```
observation:      y_t = μ_t + δ_t + e_t ,   e_t ~ N(0, SEM²)
slow level:       μ_t = μ_{t−1} + η_t ,     η_t ~ N(0, σ²_μ)   (random walk)
fast deviation:   δ_t = ρ δ_{t−1} + ξ_t ,   ρ ≈ 0.3
standardised:     r_t = (y_t − μ_{t−1}) / sqrt(SEM² + σ²_δ)
CUSUM:            S_t = max(0, S_{t−1} + r_t − k) ,   k = 0.5
alarm:            S_t > h
persistence:      alarm is *actionable* if  S_t > h and S_{t−1} > h
                  or if P(run length < 2 | data) > 0.8   (BOCPD)
```

Calibration by simulation with the driver's own `SEM` and observed drift: choose
`h` for `ARL₀ ≈ 60` sessions (≈1 false alarm per 3 months of daily checks) and
report the resulting median delay for a 1-SD sustained shift (expected 2–4
sessions). Both numbers are product decisions and must be stated.

**Example.** A driver with `SEM = 0.08` on a standardised composite: a single
session at `r = 2.5` gives `S = 2.0` (no alarm at `h = 4.0`); three consecutive
sessions at `r = 1.5` give `S = 3.0, 4.0, 5.0` → alarm on the third. That is the
intended behaviour: one bad morning is not a state change.

**Why it might outperform.** It answers a question the current system cannot
answer at all ("is this new?"), and it makes the false-alarm budget explicit —
which is the difference between a research score and a safety-relevant decision
aid.

**Computational requirements.** A few scalar recursions per driver per day.
Nothing.

**Potential patentable aspects.** The combination of (a) dual-timescale
separation with (b) a persistence-gated sequential test on personal residuals and
(c) a *published* operating characteristic used to gate a fitness-for-duty
decision.

**Closest prior art.** Page CUSUM, Wald SPRT, Adams–MacKay BOCPD, `US9070357B1`,
`US11133026B2`, `US20230072242A1` (two-sample embedding comparison).
**Distinction to argue:** two-sample comparison detects *difference*; persistence
gating detects *sustained* difference with a stated false-alarm rate. The
mathematics is classical — the inventive step would have to live in the
combination and the decision semantics, which is a hard argument.

**Experimental validation.** Replay archived sessions to estimate `ARL₀`
empirically; then, in a field study with a deliberate perturbation (e.g. a
planned short-sleep night), measure detection delay and whether persistence
reduces false positives relative to the current threshold rule at equal
sensitivity.

**Falsification.** If, at matched sensitivity, persistence gating does not reduce
false positives on real sequences (or delays detection unacceptably), the extra
machinery is not justified.

---

### P5 — Noise-reactivity residual from paired conditions `[proposed]`

**Name.** Paired-Condition Confound Cancellation (PCCC).

**Problem.** The current Lombard correction subtracts a literature-slope times
the noise difference. It assumes (a) a slope, (b) that noise is the only
condition that changed, and (c) that the correction is the same for everyone.
All three are wrong in ways that matter: the Lombard response varies by speaker
and by voice health, and a slope estimated across *tasks* confounds content with
condition.

**Existing approaches and their limits.** Fixed-slope Lombard correction
(literature range 0.24–0.54 dB/dB); per-session regression across tasks (current
engine, when the session spans ≥3 dB); CMVN/fMLLR (recognition features, not
physical calibration); Lombard detection (`US9959888B2`); Lombard TTS
(`US12315490B2`).

**Proposed approach.** Make the noise manipulation an *instrument*: record the
same sentence twice in one session under two measured noise floors. The pair
shares speaker, content, microphone, gain and room, so any time-invariant channel
term cancels **exactly** in the difference. What remains is the driver's noise
response plus measurement error. Estimate each driver's slope from their own
pairs across sessions, and score the *residual* — the part of the response the
slope does not explain.

**Mathematical formulation.**

```
model:        y_c = μ + β·N_c + u + e_c          (u = channel, shared in the pair)
difference:   Δy = β·ΔN + (e₂ − e₁)              (u cancels)
per driver:   β̂ from regressing Δy on ΔN across sessions (shrink to prior β₀)
residual:     r = Δy − β̂·ΔN
score:        z_r = r / sqrt(2)·SEM⁻¹           (two readings, one difference)
              flag if |z_r| > 2.58 for two of {level, F0, tilt}
state feature: β̂ itself (noise reactivity) tracked longitudinally
```

Because the pair is minutes apart, slow drifts (`μ`) also cancel, which is a
second, independent benefit: the contrast is robust to vocal warm-up.

**Example.** Driver A: `ΔN = 12 dB`, `Δlevel = +4.1 dB` → `β̂ = 0.34`. Driver B,
same noise, `Δlevel = +9.8 dB` → `β̂ = 0.82` — far outside the literature range,
which is a *finding* (abnormal noise reactivity or a mis-set gain), not a
readiness score. In the current engine both drivers would be corrected by the
same 0.34 dB/dB and B would look artificially "more alert".

**Why it might outperform.** It removes the channel exactly instead of
approximately, replaces a population slope with a personal one, and turns the
manipulation into an extra measured quantity (reactivity) rather than a nuisance.
The cost is one extra 6 s recording and a noise source.

**Computational requirements.** Two-point regression per session; trivial. The
hardware requirement (a calibrated noise source, e.g. the vehicle fan at a fixed
setting) is the real cost.

**Potential patentable aspects.**
- Using a *within-session paired elicitation across measured noise conditions* to
  cancel channel and slow drift, and scoring the residual against a personal
  noise-response slope.
- Treating the personal slope as a longitudinal state feature in its own right.

**Closest prior art.** `US9959888B2` (detect Lombard), `US12315490B2` (TTS for
noisy environments), `US12347563B2` (compare across cognitive loads),
`US11141102B2` (attribute a speech contour to environment), Lombard Grid corpus
design.
**Distinction to argue:** none of these uses a *paired, same-content, two-noise*
contrast as a calibration instrument for a readiness measurement, nor scores the
residual against a personal slope. Whether a paired-difference design is
"obvious to try" given the Lombard literature is the crux, and it is a genuine
risk: paired designs are textbook experimental method.

**Experimental validation.** (1) Does `β̂` vary more between drivers than within a
driver (ICC)? If not, the personal slope adds nothing. (2) Does the residual `r`
have lower variance than the unpaired difference (i.e. does cancellation actually
work)? (3) Does the residual correlate with an independent state label after
adjusting for noise, where the uncorrected level does not?

**Falsification.** If personal slopes are not stable (low ICC) or the residual is
no noisier than the naive difference, the pairing buys nothing and the current
correction should stay.

---

### 7.1 Which formula should be used? (explicit comparisons)

Where more than one formula was plausible, this is the reasoning, not a
preference:

| Question | Candidate formulas | Choice and why |
| --- | --- | --- |
| How to combine dimensions | (a) weighted mean of ratios (current); (b) `D²`; (c) Fisher/Stouffer on p-values | (a) for the score, because it is auditable and monotone; (b) for the *pattern* layer, because it is the only one that uses covariance. (c) rejected: p-values from 7 sessions are not valid, and dependence is unknown. |
| Distance normalisation | (a) robust MCD; (b) Ledoit–Wolf shrinkage; (c) fixed `k/(k+n)` shrinkage | (c). MCD needs `n > 5p` and is unusable at `n = 7, p = 16`; Ledoit–Wolf is fine but adds a fitted parameter that cannot be validated at this `n`. A declared constant is more honest and reproducible. |
| Threshold | (a) `χ²` quantile; (b) LOO empirical; (c) conformal | (b), with (a) reported as a reference. `χ²` assumes known Gaussian parameters; conformal needs exchangeability across sessions that a driver does not have. |
| Off-manifold criterion | (a) share of `D²`; (b) absolute off component; (c) residual after projecting on top-k modes | (b) with (c) as the computation. A share alone is high for any single-dimension deviation; the absolute component plus a two-direction requirement is what distinguishes a *combination*. |
| Adaptive criterion | (a) variance reduction; (b) Fisher information; (c) decision entropy | (c). (a) and (b) optimise parameter precision, but the product's output is a category; entropy is the quantity that maps to the decision. (a) is retained as a sanity check. |
| Uncertainty for the verdict | (a) SEM propagation (current); (b) conformal interval; (c) bootstrap over tasks | (a) for display, labelled as a sensitivity band, not a confidence interval. (b) needs a calibration set per driver; (c) with 6 tasks gives a very coarse interval. |

---

## 8. Claim concepts for discussion with a patent professional

These are *draft concepts*, written to make a technical conversation possible.
They are not claims, not legal advice, and not a statement that anything is
patentable. Each is deliberately narrowed to a mechanism, because the broad
versions are dead on arrival against §4.2.

1. **Orientation-then-aggregation.** A method in which each of several voice
   measurements is mapped to a common "deviation is adverse" axis by its
   per-measurement polarity, the oriented deviations are aggregated into
   dimension scores, and a covariance-aware joint distance is computed on the
   aggregated vector, the covariance being estimated from the same speaker's
   prior sessions and shrunk toward independence by a fixed, declared factor.
2. **Expected/off-manifold split as a reliability discriminator.** Computing the
   component of the joint distance lying outside the speaker's leading
eigenmodes, and issuing a *reliability* signal (rather than a state signal) when
   that component exceeds a speaker-specific threshold while at least two
   dimensions are displaced in opposite directions.
3. **Empirical per-speaker calibration with a reported resolution.** Choosing the
   joint-distance threshold by leave-one-out over the speaker's own sessions, and
   abstaining from a state output when the achievable resolution `1/(n+1)` is
   below a stated level.
4. **Distributed-evidence acceptance.** Flagging a dimension whose mean oriented
   deviation exceeds a threshold derived from that speaker's between-session
dispersion of the same quantity, while no individual measurement in the
   dimension exceeds its minimum detectable change.
5. **Decision-entropy task selection with a time cost.** Selecting the next voice
   elicitation from a heterogeneous set by the expected reduction in entropy of a
   categorical safety decision per second of recording, using task-specific
   observation noise, and terminating when the best remaining utility falls below
   a threshold.
6. **Same-content repetition as an error probe.** Estimating a per-measurement
   error variance from two productions of the same utterance within one session,
   comparing it with the speaker's historical error model, and re-weighting or
   suppressing the state output accordingly.
7. **Paired-condition residual scoring.** Recording the same utterance under two
   measured noise conditions in one session, differencing the acoustic
   measurements to cancel channel and slow drift, and comparing the residual
   against a speaker-specific noise-response slope estimated from that speaker's
   own pairs.
8. **Persistence-gated change state.** Declaring a *changed state* only when a
   sequential test statistic computed on speaker-specific residuals remains over
   threshold for a required persistence, with a false-alarm rate per unit time
   that is computed and reported as part of the output.

**Where each is weakest.** 1 and 2 are the strongest technical packages but sit
near MTS prior art. 3 and 4 are narrowing limitations rather than independent
inventions. 5 has clean prior-art distance but a small technical effect. 6 is
narrow and close to anti-spoofing art. 7 is technically clean but risks an
"obvious to try" objection because paired designs are textbook. 8 is classical
statistics applied to a new decision, which is usually a hard inventive-step
argument.

---

## 9. Experimental validation plan

Nothing in §7 is evidence. This is the plan that would produce evidence, ordered
by cost.

### 9.1 Study A — measurement reliability (no new hardware, 2 weeks)

- 12–20 volunteers, 10 sessions each, same kiosk, same tasks, two sessions per
day on four of the days.
- Endpoints: per-feature ICC(2,1), SEM, MDC; **G-theory variance components**
  (person / occasion / task / person×task); D-study curve of reliability vs
  number of tasks.
- Analysis: mixed-effects models with random intercepts per person; report
  confidence intervals on ICCs, not point estimates.
- Falsifies: the assumption that repeated measures are stable enough for any of
  this to matter. If occasion variance dominates, the whole approach should be
  reframed as trend detection, not session scoring.

### 9.2 Study B — criterion validity of the joint layer (4–6 weeks)

- Within-subject design, 20–30 drivers, 20 sessions each. Labels: KSS at
  check-in, sleep duration from a wearable or diary, and (for a subset) a 5-minute
  PVT.
- Primary endpoint: does the joint deviation statistic predict the label better
  than the existing marginal score? Nested models, likelihood-ratio test, cluster
  bootstrap by driver.
- Secondary: does `off_manifold` occur more often on days with an instrument
  anomaly (microphone moved, kiosk relocated)? That is a *specificity* test and it
  is the one most likely to fail.
- Pre-register the thresholds and the pattern definitions. No tuning after
  unblinding.

### 9.3 Study C — adaptive vs fixed protocol (randomised, 2 weeks)

- Randomise session order to planner-first vs fixed, within driver (crossover).
- Primary: seconds of recording to reach a decided tier at a fixed accuracy
  against the Study B labels.
- Secondary: does the planner's predicted entropy reduction correlate with the
  realised reduction? (Spearman ≥ 0.3 required.)
- Negative control: randomised task order should show no benefit.

### 9.4 Study D — paired-condition instrument (needs a controlled noise source)

- Same kiosk with a calibrated fan at two fixed settings; measure the noise floor
  from the recording itself and with a sound-level meter.
- Endpoints: between-driver ICC of `β̂` (must be moderate-to-high); variance of the
  paired residual vs the naive difference (must be lower); correlation of the
  residual with KSS after adjusting for noise.

### 9.5 What would falsify the whole programme

1. Occasion variance swamps person variance in Study A → session-level scoring is
   not supportable; only long-run trends are.
2. The joint statistic adds nothing over the marginal score in Study B at equal
   coverage → the multivariate layer is decoration.
3. Off-manifold is not enriched in instrument-fault sessions → the interpretation
   in §7 P1 is wrong.
4. Personal Lombard slopes are unstable → P5 collapses.

Each of these is plausible. The programme is worth running because a negative
result on any one of them is itself publishable and product-relevant.

---

## 10. Limitations, risks and things this document does not claim

**Technical limits.**
- All benchmarks in this repository are synthetic. `bench/innovation_check.py`
  validates *calibration and internal consistency*, not detection of real fatigue.
- With fewer than 10 sessions there is no useful empirical 95th percentile; the
  joint test can say "never seen before", not "p < 0.05". The code says so.
- The covariance is 5-dimensional by construction. That is a modelling choice
  forced by sample size, and it discards within-dimension structure. A driver with
  100 sessions should get a richer model.
- Every threshold in `config.py` is a product decision or a literature anchor,
  not a fitted parameter.

**Scientific risks.**
- The strongest published within-person result (0.86) comes from 22 women under
  controlled partial sleep restriction; the population-level number is 0.56. Any
  claim of general readiness detection would be unsupported.
- Content effects remain: even with a fixed sentence, reading speed and phrasing
  vary. Repeat pairs control for content but not for how the driver read it.
- Fatigue is not sleepiness is not stress is not illness. The acoustic signatures
  overlap and the engine measures deviation, not a construct.

**Ethical and regulatory.**
- A fitness-for-duty decision affects someone's income. A false "not fit" has a
  cost that no ROC curve shows. The product's design position — abstain rather
  than guess, show the measurement behind every number — is a safety requirement,
  not a UX preference.
- Workplace voice monitoring is personal data. This implementation keeps audio in
  memory and stores only derived numbers, but a fleet deployment needs a DPIA, a
  lawful basis, retention limits and works-council consultation in many
  jurisdictions. Depending on the jurisdiction and use, an employment-related
  inference system may be regulated as high-risk AI.
- The engine is not a medical device and must not be presented as screening for
  any condition. The affect model in use is CC BY-NC-SA and cannot ship
  commercially without a licence from audEERING.

**What is explicitly not claimed.**
- No claim that any candidate is patentable.
- No claim that the implemented modules improve safety outcomes; they have not
  been tested on drivers.
- No claim that the literature gaps in §3 are true absences; they are absences in
  a documented search.

---

## 11. Implemented vs proposed — one table

| Capability | State | Where |
| --- | --- | --- |
| Praat-free feature stack | implemented | `engine/dsp.py` |
| Robust personal baseline + SEM/MDC + reliability index | implemented | `engine/baseline.py` |
| MDC-gated marginal scoring, coverage, abstention | implemented | `engine/fusion.py` |
| Lombard correction with personal reference floor | implemented | `engine/assessment.py` |
| Repeat-phrase consistency gate | implemented | `engine/assessment.py` |
| **Joint personal deviation (orientation, shrinkage, D², LOO thresholds)** | **implemented (new)** | `engine/deviation.py` |
| **Off-manifold split + contribution attribution** | **implemented (new)** | `engine/deviation.py` |
| **Distributed-evidence contrast** | **implemented (new)** | `engine/deviation.py` |
| **Contradiction detector** | **implemented (new, simple form)** | `engine/deviation.py` |
| **Decision-entropy adaptive task selection + stopping** | **implemented (new)** | `engine/adaptive.py` |
| Joint-pattern and next-recording panels | implemented (new) | `src/views/Report.tsx` |
| Calibration/sensitivity/planner bench | implemented (new) | `bench/innovation_check.py` |
| Per-feature error probe from the repeat pair (P3 full form) | partial | proposed in §7 |
| Dual-timescale CUSUM/BOCPD state model (P4) | proposed | — |
| Paired-condition residual scoring (P5) | proposed | — |
| Hierarchical cold start, contextual norms, conformal abstention | proposed / parked | — |

---

## 12. References

**Fatigue, sleepiness, voice**
1. Thoret et al. Sleep deprivation detected by voice analysis. *PLOS Comput Biol* 2024. https://journals.plos.org/ploscompbiol/article?id=10.1371/journal.pcbi.1011849
2. Somvoice corpus. *LREC* 2026. https://aclanthology.org/2026.lrec-1.438/
3. Martin et al. Acoustic classification of sleep deprivation. *Interspeech* 2026. https://www.isca-archive.org/interspeech_2026/martin26_interspeech.pdf
4. Polle et al. Meta-learning for speaker-dependent voice fatigue. *Interspeech* 2025. https://www.isca-archive.org/interspeech_2025/polle25_interspeech.pdf
5. Krajewski et al. Estimating fatigue from predetermined speech samples. *Driving Assessment* 2009. https://pubs.lib.uiowa.edu/driving/article/id/28109/
6. Krajewski et al. Nonlinear dynamics features of sleepiness. 2012. https://d-nb.info/1220632422/34
7. Haufe et al. Vocal fatigue in the wild (VocDoc). *Biomed Signal Process Control* 2024. https://www.sciencedirect.com/science/article/pii/S1746809423010285
8. Caraty & Montacié. Multivariate analysis of vocal fatigue. *Interspeech* 2010. https://www.isca-archive.org/interspeech_2010/caraty10_interspeech.pdf
9. Ravi et al. Sleepiness estimation with between-frame entropy. *Interspeech* 2019. https://www.isca-archive.org/interspeech_2019/ravi19_interspeech.pdf

**Normative modelling, multivariate deviation, reliability**
10. Marquand et al. Normative models. *Biol Psychiatry* 2016. https://pubmed.ncbi.nlm.nih.gov/26927419/
11. Marquand et al. Mental disorders as deviations from normative functioning. *Mol Psychiatry* 2019. https://www.nature.com/articles/s41380-019-0441-1
12. Bethlehem et al. Brain charts. *Nature* 2022. https://www.nature.com/articles/s41586-022-04554-y
13. Kia & Marquand. Multi-task GP normative modelling. *MICCAI* 2018. https://arxiv.org/abs/1806.01047
14. Lawry Aguila et al. Multimodal VAE normative modelling with Mahalanobis deviation. *MICCAI* 2023. https://arxiv.org/abs/2303.12706
15. Xu et al. Pitfalls of GPR for normative modelling. *PLOS ONE* 2021. https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0252108
16. Rousseeuw & Van Driessen. FAST-MCD. *Technometrics* 1999. https://doi.org/10.1080/00401706.1999.10485670
17. Hardin & Rocke. Controlling the size of multivariate outlier tests with MCD. *Stat Comput* 2009. https://link.springer.com/article/10.1007/s11222-008-9096-5
18. Boudt et al. MCD and extensions. 2017. https://arxiv.org/abs/1709.07045
19. Lee, Keating & Kreiman. Acoustic voice variation within and between speakers. *JASA* 2019. https://pubs.aip.org/asa/jasa/article/146/3/1568/993422
20. Speech feature repeatability. *J Speech Lang Hear Res* / PMC7772887. https://pmc.ncbi.nlm.nih.gov/articles/PMC7772887/
21. Within-talker, within-session stability. 2024. https://pmc.ncbi.nlm.nih.gov/articles/PMC10990565/
22. Jacobson & Truax reliable change. 1991. https://psycnet.apa.org/fulltext/1991-16094-001.html
23. Brennan. Generalizability theory coefficients. https://education.uiowa.edu/sites/education.uiowa.edu/files/2026-04/casma-research-report-1-archived.pdf

**Adaptive testing, sequential detection**
24. CAT item selection. https://pmc.ncbi.nlm.nih.gov/articles/PMC5968224/
25. van der Linden & Pashley. Bayesian item selection. 1998. https://www.cambridge.org/core/services/aop-cambridge-core/content/view/14D47F76D584D619E628BA5B0DAAE463/S0033312300026600a.pdf
26. Bayesian adaptive psychophysics / audiometry. *JASA* 2017. https://pubs.aip.org/asa/jasa/article/141/4/2501/1059157
27. Adams & MacKay. Bayesian online changepoint detection. 2007. https://arxiv.org/abs/0710.3742
28. CUSUM/SPRT overview. *Phil Trans R Soc A* 2017. https://royalsocietypublishing.org/rsta/article/375/2100/20160298/115457
29. Cmejla et al. Bayesian changepoint detection in speech. *Speech Commun* 2013. https://www.sciencedirect.com/science/article/pii/S0167639312000945
30. Critical transition at phonation onset. 2022. https://pmc.ncbi.nlm.nih.gov/articles/PMC9821862

**Environment, channel, Lombard**
31. Ambulatory Lombard monitoring. 2024. https://pmc.ncbi.nlm.nih.gov/articles/PMC7316514
32. Frequency-specificity of the Lombard effect. https://pmc.ncbi.nlm.nih.gov/articles/PMC3985863
33. Etter. Adaptive distance and near-field microphone compensation. 2013. https://zenodo.org/records/1282755/files/article.pdf
34. fMLLR feature-space adaptation. *Interspeech* 2006. https://www.isca-archive.org/interspeech_2006/lei06b_interspeech.pdf
35. Blind reverberation-time estimation. *EUSIPCO* 2018. https://eurasip.org/Proceedings/Eusipco/Eusipco2018/papers/1570437986.pdf
36. Reproducibility of voice parameters under room and microphone variation. https://pmc.ncbi.nlm.nih.gov/articles/PMC6529301/

**Adjacent fields**
37. Mahalanobis–Taguchi system patent. https://patents.google.com/patent/US7043401B2/en
38. Human health index with Gram–Schmidt + Mahalanobis. https://patents.google.com/patent/US20100250274A1/en
39. MTS review. *Technometrics*. https://www.tandfonline.com/doi/abs/10.1198/004017002188618626
40. SHM damage index with limited data. 2025. https://link.springer.com/article/10.1007/s13349-025-01035-4
41. FAA AC 120-82 (FOQA). https://www.faa.gov/documentLibrary/media/Advisory_Circular/AC_120-82.pdf
42. Review of consumer wearable readiness scores. 2025. https://www.degruyterbrill.com/document/doi/10.1515/teb-2025-0001/html

**Patents cited in §4** — see the table for direct links; the most load-bearing are
`US20140249824A1`, `US9251809B2`, `US12347563B2`, `US9070357B1`, `US11133026B2`,
`US11138981B2`, `US20230072242A1`, `US9812133B2`, `US9833174B2`, `US9959888B2`,
`US7043401B2`.

---

*Prepared from a ~90-search review across academic indexes, patent databases and
GitHub, with the codebase read in full. All numeric results attributed to
`bench/innovation_check.py` are reproducible on the target laptop by running that
script; all others are attributed to their sources.*
