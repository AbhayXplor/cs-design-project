# SHIFT NOTE — Features and Technical Methods

A complete, code-verified description of everything the local pre-shift voice
assessment (`voice-shift-readiness-local/`) implements: the user-facing product,
the measurement pipeline, the mathematics of every score, and the evidence
behind each choice.

**Scope of this document.** It describes *what exists in this repository now*.
Nothing here is aspirational. Where a component is experimental, model-based,
opinion-driven or unvalidated, it is labelled as such in place and again in
§14. File references are given so each number can be checked against source.

**Out of scope (deliberately):** local model hosting, hardware, installation and
model comparison. The two learned models are described only as *instruments* —
what they emit and how that output is transformed — because the scoring cannot
be reproduced without that.

Engine version: `2.1.0`, schema `5` (`ai-engine/engine/config.py`). Note: the
TypeScript header in `src/types.ts` still says "schema v4"; that comment is
stale, the field set matches schema 5.

---

## 0. The design contract

Five rules are enforced by the code, not just stated in prose. They are the
reason many formulas below look more conservative than a typical demo.

1. **Every score traces to a named measurement with a unit and a reference.**
   `config.MEASUREMENTS` is the single registry; a dimension score is a weighted
   mean of measurement ratios (`engine/fusion.py`).
2. **No evidence means no score, never a default.** A dimension with no usable
   measurement is excluded and lowers coverage. A session below the evidence gate
   returns `status: insufficient_evidence` and `score: null`
   (`assessment.assess_session`).
3. **Personal baseline beats population bands.** Population bands only apply
   before a baseline exists, are capped at 92 % (`REF_FACTOR`), and are labelled
   `basis: population` in the UI.
4. **A difference smaller than measurement error is not a change.** Every
   personal comparison has an indifference band equal to that feature's minimum
   detectable change (MDC); inside it the measurement scores as unchanged.
5. **Observed and inferred are separated.** Findings carry
   `kind: observed | correction | reliability | limitation | interpretation`
   (`assessment._findings`), and the report renders them in separate columns.

---

## 1. System map

```
Browser (React/TS)                         Local engine (Python/FastAPI)
──────────────────                         ────────────────────────────
AudioWorklet capture  ──PCM16/16 kHz──▶  TaskRecorder (gate + segmentation)
  mic DSP disabled                          │
Metronome (WebAudio)                        ▼
Spoken prompt (TTS)                     analysis.analyze()  ← task-aware
localStorage (numbers only)                 │  DSP → features
  drivers / sessions / verdict              │  affect + ASR (reading tasks only)
        ▲                                   ▼
        │                              fusion.score_dimensions()
        └──────── verdict JSON ─────── assessment.assess_session()
                                        baseline.build_baseline()
                                        deviation / capacity / adaptive
```

Transport (`src/lib/engine.ts`):

| Endpoint | Purpose |
| --- | --- |
| `GET /health` | engine version, boot state, instrument status, host resources |
| `POST /warmup` | force instrument load, returns health payload |
| `POST /analyze` | one-shot WAV upload → profile + legacy turn assessment |
| `POST /baseline` | session feature list → robust statistics + reliability model |
| `POST /assess` | stored task profiles → full session verdict (no audio) |
| `WS /ws/assess` | **primary path**: structured 10-task protocol, streaming |
| `WS /ws/session` | **legacy path**: conversational 3-turn check-in |

The structured path is what the UI runs. The conversational path remains in the
engine and in `Report.tsx` (it reads archived `transcript[].assessment` for
older records); its scoring differences are noted where they matter.

---

## 2. User-facing feature inventory

### 2.1 Shell and navigation (`src/App.tsx`)

- Fixed left rail with six sections: **Today, Check-in, Record, Baseline,
  History, Runtime**. Rail footer shows a live engine health dot (green ready /
  amber starting / red offline).
- Persistent top bar: driver selector, "add driver" popover (name + role),
  session count, "on-device inference" label, engine status pill.
- Engine health polled every 6 s (`useEngine`); failures surface as
  "engine offline" rather than blocking the UI.
- Global demo banner rendered whenever the active driver has `demo: true`
  (`src/lib/store.ts`, `App.tsx`): explains the profile is synthetic and offers
  **Reset demo data**.

### 2.2 Driver profiles (`src/lib/store.ts`)

- `Driver { id, name, role, initials, createdAt, demo? }`. Initials are derived
  from the first two words on creation.
- Three seeded profiles: the **demo driver** (`drv-demo`, `demo: true`,
  role "Synthetic baseline — not a person") plus two illustrative drivers
  (`drv-rahman`, `drv-okafor`) with no sessions.
- Actions: `selectDriver`, `addDriver`, `updateDriver`, `removeDriver` (drops the
  driver's sessions too), `addSession`, `toggleExcluded`, `removeSession`,
  `clearDriverHistory`, `resetDemo`, `resetAll`.
- All state in `localStorage` under key `shiftnote.v1`. On load, `withDemo()`
  reinstates the demo driver and its sessions if they were removed, so the demo
  can never be lost by clearing one record.
- Persisted per session: derived numbers only — `features`, `verdict`,
  `replicateSem` — never audio, never a waveform, never a transcript of a real
  take (structured sessions store `transcript: []`).

### 2.3 The demo profile (`src/lib/demo-sessions.ts`)

- Shipped as a checked-in TypeScript module containing **nine complete sessions**
  for `drv-demo`, with populated baseline, dimension scores, capacity block,
  findings, repeat check and joint-pattern result.
- Generated by running the real engine over synthetic audio
  (`ai-engine/bench/make_demo_profile.py`), not hand-written, so every field has
  the shape and plausible range the engine actually produces. The latest session
  is dated "today" at load so the Today view is populated.
- Clearly distinguished in three places: the global banner, a `demo` pill in the
  report masthead, and the seeded role text. Real takes against the demo driver
  are compared with the demo baseline (documented in the banner).

### 2.4 Today (`src/views/Today.tsx`)

- Shift verdict card: gauge, tier pill, tier summary, confidence, coverage,
  "Open record" / "Again" buttons; "not yet assessed" state with a one-paragraph
  explanation and a **Begin check-in** button.
- Four stat cells for a logged session: score, seconds of speech analysed, tasks
  captured (of protocol total), baseline basis (Personal/Reference).
- Personal baseline panel: `usable / target` sessions, calibrated pill, progress
  bar, explanatory text that changes with the count, and a readiness sparkline
  over the last 14 sessions.
- Engine panel: status, affect instrument device+latency, ASR device+latency,
  GPU memory — informational only.
- Recent check-ins table (last 6): score, tier, confidence, coverage, speech,
  **repeat check** cell (`status · n/m` for structured sessions; the legacy
  congruence flag for archived conversational ones), open-record link.
- Last profile: one bar per scored dimension with weight and evidence coverage.

### 2.5 Check-in (`src/views/Session.tsx`)

Five phases: `intro → connecting → running → finishing → error`.

- **Intro**: what happens (5 numbered steps), setup rules (speakers or wired
  headphones; Bluetooth delay warning; stay put; headphones preferred because
  speaker bleed exists but is filtered; normal voice; last two runs are meant to
  feel hard), privacy line, and the microphone-enable button. Duration stated as
  "about 2 min 30 s · ten short tasks".
- **Preparation window** (`READY_SECONDS = 4`, +2 s for paced tasks): the task
  instruction is on screen and *spoken*; a countdown strip shows the number, a
  live microphone meter labelled "not scored", and for paced tasks "Listen for
  the beat". Recording is armed only when the count reaches zero and speech
  synthesis is cancelled first, so the prompt cannot bleed into the take.
- **Running**: task title, kind pill, fixed-length pill, attempt number,
  instruction, passage blockquote for reading tasks, hint; metronome stage (see
  §4.3); a captured/elapsed progress bar; live status pill (Listening /
  Recording / Too quiet / Too noisy / Clipping) with voice dBFS, room dBFS and
  SNR; status-specific coaching text; analysis note; rejection card with reasons
  plus **Try again** / **Skip this task**; "Finish this take" for open-ended
  tasks; a "Why this task" panel giving the measurement rationale per kind.
- **Sidebar**: full protocol list with per-task state and, when done, seconds and
  quality %; accepted counter; total speech captured against the session minimum
  (25 s). A recording-quality panel shows SNR, clipping % and room floor with the
  note "Reported, not scored".
- **Error**: distinguishes `NotAllowedError`/`SecurityError` (permission
  blocked), `NotFoundError` (no microphone) and connection failure, with retry.
- **Finishing**: builds `StoredSession` from the verdict (score, tier,
  confidence, coverage, quality, `durationSec = speechSeconds`, `turns =
  taskCount`, features, verdict, `replicateSem = verdict.errorModel.sem`) and
  navigates to the report.

### 2.6 Report (`src/views/Report.tsx`)

Seven numbered sections plus a capacity block:

1. **Verdict** — gauge, tier pill, baseline basis, "band crosses a tier boundary"
   pill when the uncertainty interval spans two tiers, up to three flag pills,
   tier summary, insufficient-evidence panel listing exactly what is missing,
   an interval band (0–100 scale) with the point score marked, the propagation
   method stated, and three stats: evidence sufficiency ("heuristic index, not a
   probability"), coverage, dimension agreement (with dispersion).
2. **What was measured** — two columns: *Findings* (observed) and *Corrections
   and reliability* (`adj` / `check` / `limit`, including interpretation rows).
3. **Dimension decomposition** — one expandable row per dimension: score, weight,
   evidence-coverage pill when < 100 %, "needs baseline" pill, bar; expanded
   table of every measurement with value, personal median or reference band,
   change, MDC, basis, `changed` pill, `withheld` where a feature was suppressed.
4. **Capacity under demand** — see §7.
5. **Joint pattern** — D², personal threshold, χ² reference, off-manifold share,
   largest |z|, sessions in model, top three contribution shares, threshold kind
   and resolution; and **Next recording**: score SD, coverage, tier
   probabilities, a utility-per-second table for each candidate task, and the
   planned order.
6. **Tasks and evidence** — per-task speech and quality, plus the session's
   stated limits.
7. **Actions** — recommendations with action codes, "New check-in", "Back to
   today".

Also rendered: **Repeat-phrase consistency** (first/second/Δ/MDC per measure,
`core` markers, status pill) and **Environmental correction** (room floor,
reference floor and its source, loudness removed, pitch removed, slope and its
source).

### 2.7 Baseline (`src/views/Baseline.tsx`)

- Calibration card: `usable / target` sessions, calibrated pill, progress bar,
  and a count of sessions kept out by the quality floor.
- Baseline vector table: median, SEM, MDC, latest value, change (or "within
  error"), sample count — for the ~28 tracked measurements.
- Session ledger: every session with score, tier, speech, quality, an
  include/exclude toggle, open and delete. Excluded sessions are dimmed and never
  enter statistics.
- Drift cards: latest session versus the rest, in units of that feature's SEM,
  for pitch level, tension index, HNR, articulation rate and valence.

### 2.8 History (`src/views/History.tsx`)

- Trend panel: mean score, session count, tier counts (green/amber/red/unscored),
  full-width sparkline and date range.
- All-records table: when, score, tier, confidence, coverage, turns, basis, first
  two flags, open/exclude.
- Footer: total seconds of speech analysed locally and "Delete this driver's
  history".

### 2.9 Runtime (`src/views/Runtime.tsx`)

Instrument status (id, device, load and last-inference latency, licence, error),
host resources, a six-stage pipeline description, and the licence/data-handling
list including the statement that turn audio is held in memory, scored and
discarded.

---

## 3. The assessment protocol

Ten tasks, defined in `config.TASKS`, served to the client by
`TaskRecorder._protocol_payload()` and rendered in protocol order. This is a
fixed protocol by design: comparability across shifts requires the same
elicitation every time.

| # | id | kind | Target | Min | Max | Stop rule | Fixed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `vowel-1` | vowel | 5 s | 2.2 s | 9 s | 600 ms silence after ≥0.5 s speech | no |
| 2 | `passage` | passage | 9 s | 4.0 s | 20 s | 1100 ms silence | no |
| 3 | `loud` | loud | 9 s | 3.0 s | 18 s | 1100 ms silence | no |
| 4 | `ramp-1` | ramp | 9 s | 4.0 s | 9 s | clock | 9 s |
| 5 | `ramp-2` | ramp | 9 s | 4.0 s | 9 s | clock | 9 s |
| 6 | `ramp-3` | ramp | 9 s | 4.0 s | 9 s | clock | 9 s |
| 7 | `ramp-4` | ramp | 9 s | 4.0 s | 9 s | clock | 9 s |
| 8 | `allout` | pataka | 10 s | 4.0 s | 10 s | clock | 10 s |
| 9 | `continuation` | continuation | 12 s | 6.0 s | 12 s | clock | 12 s |
| 10 | `post` | repeat | 9 s | 4.0 s | 20 s | 1100 ms silence | no |

Why these tasks (each targets one measurement family, so repeated measures are
comparable):

- **vowel** removes words from the signal, so perturbation and cepstral measures
  can be compared with the same driver's previous takes rather than a stranger's.
- **passage** is long enough for a stable rate estimate; speech rate needs
  roughly 9 s of continuous speech before it stops drifting with sample length.
  The passage is fixed text (`PASSAGE_TEXT`).
- **loud** is an *instrument* check (did the input chain respond?), not a capacity
  measure.
- **ramp 1–4** form a demand ladder at 4.0 / 4.8 / 5.6 / 6.4 syllables·s⁻¹.
- **allout** gives maximum repetition rate without a metronome.
- **continuation** gives self-paced timing, which is the only phase where the
  two-process timing decomposition is valid.
- **post** re-reads the same passage after the effort: a reliability self-check
  and a load-response measure.

**Fixed-length tasks** (`fixed_s`) record from the first frame for the whole
window. This is deliberate: a paced step scored over a VAD-chosen span would get
a different denominator on every attempt, which a rate comparison cannot tolerate
(`TaskRecorder.begin`).

**Acceptance** (`TaskRecorder.analyse`): a take is kept when
`speechSec ≥ task.min_s` **and** `quality.score ≥ 0.35`. Rejected takes are still
stored as evidence about the recording, with reasons
(`too_little_speech`, `poor_recording_quality`), so the UI can explain itself and
the driver can retry or skip.

**Session-level requirements** (`config.SESSION_GATE`, `PROTOCOL`):
≥ 6 scored tasks, ≥ 25 s of speech, weighted coverage ≥ 0.45, and a repeat check
that is not `unstable`.

---

## 4. Capture, timing and the live quality display

### 4.1 Browser capture (`src/lib/audio.ts`)

- `getUserMedia` with `channelCount: 1`, and **`echoCancellation: false`,
  `noiseSuppression: false`, `autoGainControl: false`**, requested at 16 kHz.
  Browser DSP is disabled on purpose: suppression and AGC change exactly the
  spectral and level properties the engine measures, and would make the
  recording-quality numbers meaningless.
- Audio enters an `AudioWorkletNode` (`public/worklet-capture.js`, node name
  `shift-capture`); frames are converted to PCM16 and posted to the engine. The
  graph is kept alive in Chromium by a muted gain node to `destination`.
- An `AnalyserNode` (fftSize 1024) drives display-only metering: RMS scaled to
  0–1, an 8-point envelope, and a naive autocorrelation pitch estimate every 4th
  tick. **None of it feeds a score** — the engine recomputes everything from raw
  PCM.
- Speech prompts use `speechSynthesis` at rate/pitch 1.0 with a preferred
  en-GB/en-US/en-AU/en-IN voice; a watchdog (`1.5 s + 95 ms/char`, max 30 s)
  guarantees the protocol advances if `end` never fires; `stopSpeaking()` is
  called before arming so TTS cannot be recorded.

### 4.2 Frame accounting

Engine-side framing is 20 ms (`config.UTTERANCE.frame_ms`), i.e. 320 samples at
16 kHz. `TaskRecorder.feed()` consumes whole frames, updates `total_ms`,
`speech_ms`, `silence_ms` and a clipping counter
(`|x| ≥ 0.985`, counted per sample), and emits a `capture` event every 8 frames
(160 ms).

### 4.3 Metronome schedule and count-in

The schedule is owned by the engine (`protocol.click_spec`) so playback and
analysis agree by construction:

```
interval  = 1 / rate
lead      = max(0.9, count_in · interval + 0.25)      # count_in = 4
count     = floor((fixed_s − lead) / interval)
firstSec  = lead        # first *scored* beat, in recording seconds
```

| Step | rate (syl/s) | interval (s) | lead (s) | scored beats |
| --- | --- | --- | --- | --- |
| ramp-1 | 4.0 | 0.2500 | 1.250 | 31 |
| ramp-2 | 4.8 | 0.2083 | 1.083 | 38 |
| ramp-3 | 5.6 | 0.1786 | 0.964 | 45 |
| ramp-4 | 6.4 | 0.1563 | 0.900 | 51 |

Client rendering (`MicCapture.scheduleClicks`): square-wave oscillator, count-in
beats at 2600 Hz and 0.16 gain, scored beats at 2080 Hz and 0.30 gain, 4 ms
attack and 40 ms exponential decay, all scheduled on the **audio clock** from
`ctx.currentTime + 0.06` (a 20 ms JS timer would be a fifth of a beat at
6.4 syl/s and would corrupt the synchrony measure it exists to support). Clicks
go only to the output device, never into the captured stream.

The count-in exists because a driver cannot infer 6.4 syllables·s⁻¹ from a number
on a screen. Count-in beats are *not* analysed. Instruction text was rewritten so
the spoken cue, the on-screen cue and the click schedule all describe the same
event ("Four clicks set the beat, then one sound on every click").

### 4.4 Live status machine (`TaskRecorder._live_quality`)

Level is `p90` of the last 80 frames (1.6 s); the floor is `p15` of the last 200
frames (4 s). Every decision is **relative to the measured floor**, never to
absolute dBFS:

```
voiced = any(recent > floor + 9 dB)
snr    = level − floor
warming = fewer than 40 recent frames (0.8 s)
clip_pct = 100 · clipped_samples / max(1, buffered_or_pending_samples)
```

Status order:

| Condition | Status |
| --- | --- |
| `clip_pct > 1.0` | `clipping` |
| `warming` or state `idle` | `waiting` |
| not voiced, within first 4 s and no speech yet | `waiting` |
| not voiced, still listening, floor > −45 dBFS | `noisy` |
| not voiced otherwise | `quiet` |
| voiced but `snr < 9 dB` | `noisy` |
| otherwise | `good` |

Two implementation notes that matter:

- The p90-of-recent-frames choice exists because a 0.5 s mean in a paced run is
  mostly the gap between syllables, which made every clean paced take read as
  "too quiet".
- History is appended in **every** state (fixed, listening, voicing, tail).
  Previously it only grew while listening, which froze the display on "waiting"
  the moment the driver started speaking.
- The absolute-onset bug is gone: the trigger is `db > floor + 10 dB` with no
  dBFS floor, so a low-gain interface no longer refuses to open a take.

The UI additionally shows `voiceDb` — an EWMA (`0.8·old + 0.2·new`) of the level
while voiced — labelled as dBFS and used for display only.

### 4.5 Recording state machine

```
listening ──(db > floor+10)──▶ voicing ──(db ≤ floor+8)──▶ tail ──(silence ≥ stop)──▶ analyse
   │                              ▲                            │
   │                              └────(db > floor+8)──────────┘
   └── fixed-length tasks skip this: buffering starts immediately, ends on the clock
```

Termination conditions: tail silence ≥ task `auto_stop_silence_ms` with ≥ 0.5 s
speech; `speech_ms ≥ max_s`; buffer ≥ `max_s + 5 s`; or, while still listening,
`total_ms ≥ max_s + 5 s`. A 250 ms pre-roll is prepended so onsets are not
clipped. Fixed-length tasks accumulate `speech_ms` per frame above
`floor + 8 dB` but record the full window regardless.

---

## 5. Measurement catalogue (DSP)

All of `engine/dsp.py` is an original NumPy/SciPy implementation — no openSMILE,
no Praat — so the pipeline is redistributable. Working rate is 16 kHz mono
float32; input is resampled by polyphase when the up/down ratio is small
(`max(up,down) ≤ 16`) and by FFT otherwise, then band-passed 60–7600 Hz
(4th-order Butterworth, zero-phase `sosfiltfilt`).

Throughout: `EPS = 1e-12`, `to_db(x) = 20·log10(max(x, 1e-7))`.

### 5.1 Adaptive voice-activity detection (`voice_activity`)

Frames 20 ms / hop 10 ms, Hann-windowed, magnitude spectrum per frame.

```
energy  = rms(frame)
db      = 20·log10(energy)
flatness = geometric_mean(|X|) / arithmetic_mean(|X|)
zcr     = mean(|diff(signbit(frame))|)
```

Noise floor, two passes:

```
loud    = p85(db)
quiet   = { db_i : db_i ≤ loud − 25 }
floor   = median(quiet)            if |quiet| ≥ 5 else loud − 30
near    = { db_i : db_i ≤ floor + 8 }   → floor = median(near) if |near| ≥ 5
floor   = clamp(floor, loud − 50, loud − 8)
snr_dB  = db − floor
```

Speech candidate frames require `snr > 9 dB`, `flatness < 0.62` **and**
`zcr < 0.32`. Hysteresis: open after 3 consecutive candidates (60 ms); once open,
close only after 12 consecutive non-qualifying frames (240 ms), where
"qualifying" is `snr > 5 dB and flatness < 0.70`.

The clamp handles both degenerate cases: digital silence (a −120 dB floor would
make every frame look like speech) and continuous speech (a percentile would
invent a silence that is not there).

`segments()` turns the mask into `[start, end)` seconds, bridging gaps ≤ 200 ms
and discarding runs < 120 ms.

### 5.2 Pitch tracking (`_acf_pitch`, `pitch_track`)

Per 40 ms frame (hop 10 ms), FFT-based autocorrelation at 2·len resolution:

```
x        = frame − mean(frame);        reject if rms(x) < 2.5e−4
ac       = irfft(|rfft(x, nfft)|²)[:n]
norm     = ac / ac[0]
unbiased = norm · n / (n − i)                    # counteracts triangular taper
search   = unbiased[int(sr/fmax) : int(sr/fmin)]  # fmin 60, fmax 450
k        = argmax(search);  peak = search[k]
reject if peak ≤ 0.12
```

**Octave-error guard:** scan the search window and take the *first* local maximum
with `value ≥ 0.88 · peak`. A peak at twice the lag is the sub-harmonic, not the
pitch. Sub-sample refinement by parabolic interpolation
(`delta = 0.5(a−c)/(a−2b+c)`, height `b − 0.25(a−c)δ`), then `f0 = sr / lag`.

Two distinct qualities are returned, and they are used for different things:

- **clarity** — the unbiased normalised ACF peak height, used for octave
  selection and voicing (`voiced = f0 > 60 and clarity ≥ 0.42`).
- **periodicity** — the energy-normalised correlation over the overlapping
  segment at the chosen integer lag:
  `Σ a_i b_i / sqrt(Σa² Σb²)`. This is the quantity HNR is *defined* on;
  using the raw peak height instead under-reported periodicity by roughly 6 dB
  because of window taper.

`_pitch_stats` then reduces the track, using only frames that are both voiced and
inside the VAD mask (falling back to all voiced frames if fewer than five
survive):

```
semitone  = 12·log2(f0 / 100)
f0Median  = median(f0)
f0P05/95  = p5, p95
range_st  = 12·log2(p95 / p05)
std_st    = std(semitone)
slope     = OLS(semitone ~ time) over voiced frames, ≥ 8 frames
voicedRatio = mean(voiced ∧ mask)
```

Pitch level has **no preferred direction** in scoring (`better: "0"`): both a
marked rise and a marked drop are deviations from the driver's own median.

### 5.3 Frame-level voice quality (`voice_quality`)

Computed over 40 ms frames, restricted to voiced frames, with 5-point median
filtering of the F0 and amplitude series.

**Jitter / shimmer (reported under `acoustic.voiceQuality` only).** Each
contiguous voiced run is detrended with a fitted line, and the residual is
measured:

```
residual = series − OLS(series ~ t)          (per contiguous run, min 8 frames)
perturbation_% = 100 · mean(|diff(residual)|) / mean(series)
```

The reported value is the **median across runs**. This restriction is
load-bearing: computed naively frame-to-frame over running speech the same
measure reported 2.4 % "jitter" on clean synthetic speech, purely from
intonation and estimator noise; after detrending within voiced runs the same
audio gave 0.82 %. `analysis.py` deliberately does **not** copy these two numbers
into `features` — only the cycle-based measures of §5.4 do, so the scored jitter
is always the clinical one. (Cosmetic inconsistency worth knowing: the registry
label in `config.MEASUREMENTS` still reads "Jitter (detrended)" / "Shimmer
(detrended)" even though the promoted value comes from the cycle measure. The
label is UI text only; the number and its formula are the cycle-based ones.)

**HNR** per voiced frame, from periodicity `r`:

```
HNR_dB = 10·log10( r / (1 − r) ),   r clipped to 0.9995,  r > 0.02 required
reported = median over voiced frames
```

**CPP** per voiced frame, from the real cepstrum of the dB log-magnitude
spectrum:

```
log_mag_db = 20·log10(|rfft(frame·hann, 2048)| + 1e−8)
ceps       = irfft(log_mag_db)                     # real cepstrum
band       = ceps[int(sr/450) : int(sr/60)]        # quefrency 60–450 Hz
peak       = max(band)
fit        = OLS(band ~ index)                     # cepstral trend
CPP        = (peak − fit[peak_index]) · CPP_SCALE  # CPP_SCALE = 6.0
```

`CPP_SCALE = 6.0` is a documented calibration constant mapping the fixed
2048-point transform onto the dB scale clinical tools report (a synthetic vowel
with HNR ≈ 31 dB reads ≈ 17 dB CPP). It is not a fitted parameter.

### 5.4 Glottal-cycle perturbation (`cycle_perturbation`)

The measure the clinical literature actually reports, applied **only to the
sustained vowel** (`analysis.analyze`: `if kind == "vowel"`).

```
y       = lowpass(x, 1500 Hz)                      # 4th-order Butterworth
f0      = hint if 60 ≤ hint ≤ 400 else median(voiced f0)
min_dist = max(2, 0.62 · sr / f0)
yn      = y / p98(|y|)
peaks   = find_peaks(yn, distance=min_dist, prominence=0.08, height=0.12)
require ≥ 35 peaks
t_i, a_i = parabolic_peak(yn, peak_i) / sr
periods  = diff(t), keep 0 < P < 50 ms; amplitudes a[1:] aligned to periods
```

Local perturbation with Praat-compatible outlier rejection, for lag 1 and lag 3:

```
valid pair ⇔ max(s_i, s_{i+lag}) / min(s_i, s_{i+lag}) ≤ ratio
jitter  = 100 · mean(|P_{i+1} − P_i|) / mean(P)      ratio 1.3
ppq5    = same with lag 3
shimmer = 100 · mean(|A_{i+1} − A_i|) / mean(A)      ratio 1.6
apq5    = same with lag 3
```

**Withholding gate** (`config.PERTURBATION`): values are returned only if
`cycles ≥ 35` **and** `HNR ≥ 10 dB`. Otherwise `jitterPct`/`shimmerPct` are
`None`, `reliable: false`, `reason: "hnr_below_gate"` (or `too_few_cycles`,
`no_valid_pairs`), and `analysis.py` flags `perturbation_withheld`. Below that
gate the numbers track recording noise more than vocal state, so they are
withheld rather than published with a caveat.

### 5.5 Smoothed cepstral peak prominence (`cepstral_prominence`)

CPPS is the measure with the best reproducibility evidence: it survives room,
microphone and noise differences far better than perturbation measures. Same
cepstral computation as CPP, then:

```
per-frame CPPS values → 3-point moving average ("smoothed")
cppsDb        = mean(smoothed)
cppSdDb       = std(smoothed)
cppFrames     = len(smoothed)
cppsLevelNorm = cppsDb − energyMeanDb          # level-normalised variant
```

CPPS is level-dependent, which is why the level-normalised variant exists. That
variant has **no population band** and is scored only against the driver's own
history (`personal_only: True`).

### 5.6 Energy and dynamic range (`energy_stats`)

25 ms frames, VAD-masked:

```
energyMeanDb        = mean(frame dB)
energyP95Db / P05Db = percentiles
energyDynamicRangeDb = p90 − p20
```

The 20th percentile rather than the 10th is used for the lower edge: the 10th
percentile of speech frames is dominated by onset/offset ramps and says nothing
about expressive range.

`energyMeanDb` is `better: "0"` and `personal_only: True`. Absolute dBFS is a
property of microphone gain and distance, not of the driver — a clear voice into
a low-gain input measures −50 dBFS and used to be scored as reduced vocal drive.

### 5.7 Recording-quality audit (`quality_audit`)

This judges the *recording*, not the performance:

```
speech_db   = median(db[mask])
snr         = speech_db − floor_db
clip_%      = 100 · mean(|x| ≥ 0.985)
coverage    = mean(mask)
level_spread= std(db[mask])                       # non-rhythmic tasks
            = p90 − p10 of core (core = db[mask] ≥ p50 − 6 dB)   # rhythmic tasks
```

Issues emitted: `noise_floor_high` (SNR < 8), `noise_floor_moderate` (< 15),
`clipping` (> 1.5 %), `low_speech_coverage` (coverage < 0.2, non-rhythmic),
`level_instability` (> 14 dB non-rhythmic, > 30 dB rhythmic), `loud_room`
(floor > −32 dBFS).

Score:

```
score = 1
score −= max(0, (18 − snr)) / 18 · 0.55
score −= min(0.3, clip_% / 5 · 0.3)
rhythmic:     score −= max(0, level_spread − 30) / 24
otherwise:    score −= max(0, 0.25 − coverage) · 0.6
              score −= max(0, level_spread − 12) / 24
score = clamp(score, 0.05, 1.0)
```

The `rhythmic` branch exists because two criteria describe *continuous* speech
and are simply wrong for a train of bursts: the speaker is supposed to be silent
between syllables, and the frame-level spread is large by construction. Applying
the continuous-speech rules flagged every clean paced take as unusable. For
rhythmic tasks only the microphone criteria effectively count, and the spread is
measured *between syllable cores*.

### 5.8 Per-window usability (`clean_fraction`)

0.25 s windows containing speech: a window is clean when median SNR ≥ 10 dB and
clipping < 3 % inside it. Returns `cleanFraction`, `cleanWindows`,
`totalWindows`. A take with 60 % clean speech still contributes evidence; the
older all-or-nothing gate either accepted or discarded it. `cleanFraction < 0.55`
raises the `partial_noise` flag.

### 5.9 Spectral shape (`spectral_features`)

25 ms frames, VAD-selected frames only:

```
centroid   = Σ(f · |X|) / Σ|X|,  median over frames
rolloff    = frequency below which 85 % of magnitude lies, median
flatness   = geometric / arithmetic mean of magnitude, median
lowHigh_db = 20·log10(Σ|X|<1k / Σ|X|1k–4k), median
flux       = mean(|diff(X)|) across consecutive frames
mfccMean / mfccStd = 12 coefficients (DCT-II ortho of 26-band log-mel, drop c0)
```

Only `centroidHz` is promoted to `features`, and only as an unscored diagnostic
(tracked in the baseline with its own SEM and MDC).

### 5.10 Diadochokinetic rate (`diadochokinetic`)

For the unpaced maximum-rate task (`pataka`):

```
env = lowpass(|x|, 30 Hz)
env = env − moving_average(env, 200 ms);  clip at 0;  env /= p99(env)
peaks = find_peaks(env, distance=0.09 s, prominence=0.10, height=0.10)
require ≥ 5 peaks
intervals = diff(peak_times)[1:−1]           # drop onset/offset ramps
intervals = intervals where 0.06 < iv < 0.5 s, require ≥ 3
ddkRateSps      = 1 / mean(intervals)
ddkRegularityCv = std(intervals) / mean(intervals)
```

Rate and (especially) regularity are the classic clinical DDK measures: a
slowing, irregular sequence is a motor-coordination finding, not a motivational
one. Promoted to `features` only when `ddkPeaks ≥ 5`.

### 5.11 Syllable-nuclei fallback (`syllable_nuclei`)

Used when no transcript exists and articulation rate is still needed:

```
env = lowpass(|x|, 24 Hz);  detrend with a 0.5 s moving average;  clip at 0
peaks = find_peaks(env / p99, distance=0.11 s, prominence=0.06, height=0.05)
nuclei = len(peaks);  rateSps = nuclei / duration
```

A 0.5 s detrend removes the utterance-level loudness trend while leaving the
2–8 Hz syllable band intact (a 0.25 s window attenuates fast speech). This
fallback replaced a constant that made articulation rate *identically*
5.41 syl/s for every recording — a number that could not move. Counting nuclei is
crude next to forced alignment, but it is a measurement.

### 5.12 Burst onsets for rhythm tasks (`capacity.onset_times`)

`/pataka/` is a sequence of stop bursts, so the useful event is a sharp rise in
short-term energy, not a pitch period.

```
[if band_limit] x = lowpass(x, 1000 Hz)        # 4th-order Butterworth
frames: 10 ms window, 5 ms hop → envelope dB
smooth = 3-frame (15 ms) centred moving average
rise   = diff(smooth), first value repeated
floor  = p20(smooth);   peak = p99(smooth)
gate   = max(floor + 9 dB, floor + 0.35·(peak − floor))
refractory = 55 ms
onset accepted when:
    rise_i ≥ 6 dB,  smooth_i ≥ gate,
    rise_i is a local maximum,  i − last_onset ≥ refractory
```

**Band limiting is the anti-bleed mechanism.** The metronome leaves through the
speakers and returns through the microphone, landing exactly on the beat; a click
counted as a syllable would score perfect synchrony for a driver who said
nothing — the worst possible bias for the measure that exists to detect falling
behind. Rather than trying to recognise the beep (a genuine syllable can sit on
top of it), the envelope is band-limited to 1 kHz while the click sits at
2.6 kHz, so bleed is attenuated before it can produce a rise. Verified
separately: a spectral "click-like" rejection rule was tried and rejected,
because it removed 43 of 44 genuine syllables that happened to coincide with a
click.

**Relaxed second pass** for fast trains: at ≥ 5 syllables·s⁻¹ the inter-syllable
dip is shallow, and the strict 6 dB rise misses most of a perfectly regular
train. If fewer than 6 onsets were found and the take is ≥ 1 s, a second pass
uses `rise ≥ 2.5 dB` and `gate = max(floor + 3, floor + 0.22·(peak − floor))`
with the same refractory gap; it is accepted only if it finds more onsets, and
the mode is reported as `relaxed`.

**Only paced tasks are band-limited.** `analysis.py` passes
`band_limit = bool(ctx.get("clicks"))`: at maximum all-out rates the
high-frequency burst is precisely what separates one syllable from the next, and
band-limiting there cut the measured peak from 2.97 to 7.21 syllables·s⁻¹.

### 5.13 Interval statistics

```
intervals = diff(onsets), keep 0.04 < iv < 1.2 s
meanS = mean(intervals);   rate = 1 / meanS
sdMs  = std(intervals, ddof=1) · 1000
cv    = std / mean
```

### 5.14 Articulatory coordination (`coordination`)

Channel-delay correlation eigenspectrum, after the Quatieri/MIT-Lincoln and UMD
Speech Lab line of work. Input is the 12-coefficient MFCC trajectory at 100 Hz
(20 ms window, hop 10 ms, 26 mel bands, 60–7600 Hz).

```
delay = 7 frames (70 ms);  n_delays = 6
span  = T − (n_delays − 1)·delay
E     = [X[0:span], X[7:7+span], …, X[35:35+span]]        # channel × delay
E     = (E − mean) / (std + 1e−9)                          # per column
R     = EᵀE / (span − 1)
w     = eigenvalues(R), clipped at 0
p     = w / Σw
vtcEntropy = −Σ p log p / log(len(p))         # normalised, 0..1
vtcSpread  = 1 / Σ p²                          # participation ratio
```

Requires `T ≥ 6·7 + 20` frames and ≥ 4 channels. Slower, simpler articulator
trajectories concentrate the spectrum; intact coarticulation spreads it. The
summary is deliberately two numbers so it can be shown and compared.
`vtcEntropy` is `personal_only` (no population band exists).

### 5.15 Spectro-temporal modulation (`modulation_profile`)

```
mel spectrogram: 25 ms / 10 ms, 48 bands, 80–7600 Hz, log
per band: remove mean, taper with a Hann window along time
MPS   = |fft2(mel)|²
rates = |fftfreq(T, d=hop/sr)|
share(lo,hi) = Σ MPS in band / Σ MPS (excluding DC)
slow 0.25–1 Hz, syllabic 1–4, mid 4–8, fast 8–16, vfast 16–33
stmProsodyRatio = (slow + syllabic) / (slow + syllabic + mid + fast + vfast)
stmSlopeHz      = spectral-modulation centroid across the band axis
```

This is a cheap approximation of a 128-band constant-Q auditory model: the band
axis is mel rather than logarithmic, so spectral-modulation units are per-band
rather than cycles-per-octave. **The ratio, not the absolute scale, is what the
product uses.** `stmProsodyRatio` is `personal_only`, `better: "0"` (both a
flattened and an exaggerated modulation profile are departures).

### 5.16 Timing, pauses and rate (`analysis._timing`)

Pause structure is derived from the frame energy envelope, **not** from VAD
segments — segment bridging and hangover deliberately swallow short gaps and
would hide exactly the hesitation this is meant to measure.

```
span      = last segment end − first segment start
speech_level = p85(db within span)
quiet_thr = max(floor + 6 dB, speech_level − 20 dB)
gaps      = contiguous runs below quiet_thr of ≥ 180 ms
pauseRatio = Σ gaps / span            (clamped to 1)
meanPauseMs = mean(gaps)·1000
longestPauseMs = max(gaps)·1000
```

Also returned: `pauseCount`, `voicedSegments`, `meanVoicedSegSec`, `speechSpanSec`.

Syllable counting and rate for reading tasks:

- **With transcript**: `syllables = Σ syllable_count(word)` where the counter
  strips non-letters, drops a trailing `e` for words longer than 2 characters
  unless ending `le`/`ee`, and counts vowel groups (minimum 1);
  `speechRateSps = syllables / duration`,
  `articulationRateSps = syllables / max(0.4, speechSec)`. `rateSource: "asr"`.
- **Without transcript**: `syllable_nuclei` count, same rate formulas,
  `rateSource: "nuclei"`.

### 5.17 Lexical polarity and fillers (`lexical_polarity`, `filler_rate`)

```
tokens = lowercase words
for each token in LEXICON:
    look back 2 tokens for a negator {not, no, never, hardly, barely}
    applied = −value if negated else value
score = clamp(Σ applied / max(3, len(tokens)/4), −1, 1)
```

The lexicon is 90 hand-written entries (`config.LEXICON`), e.g. `great +1.2`,
`ready +0.9`, `exhausted −1.4`, `shattered −1.3`, `stressed −1.0`,
`headache −1.0`. It is a congruence cue, **never** a sentiment classifier.
`fillerRate` = filler words per minute (FILLERS: um, uh, erm, ah, hmm, mm, like,
y'know, uhh, ahh). Both are stored; neither is in `MEASUREMENTS`, so neither is
scored.

### 5.18 Affect instrument (`ser.py`)

Dimensional regression rather than categorical classification, because consensus
accuracy on naturalistic corpora is poor while continuous
arousal/valence/dominance regression is meaningfully better. The instrument is a
wav2vec2-large checkpoint pruned to 12 transformer layers and fine-tuned for
continuous attribute regression; the regression head (dense → tanh → dropout →
linear) is reconstructed in code because recent `transformers` removed the
sequence-classification wrapper. With `transformers` 5 the reconstructed class
must also declare `all_tied_weights_keys` (an empty mapping); without it
`from_pretrained` fails during loading finalisation. Found in the numerical
audit and fixed.

```
raw     = sigmoid(head(mean_pooled_hidden))
arousal, dominance, valence = raw[0..2] mapped [0,1] → [−1,+1]
```

`stressIndex` is then derived (not a model output):

```
activation = (arousal + 1) / 2
stressIndex = 0.45·activation + 0.55·((1 − valence) / 2)
```

Run only on reading tasks (`passage`, `repeat`, `loud`): a held vowel has no
lexical content, so the model would add cost without adding evidence. If it is
unavailable the flag `affect_model_unavailable` is raised and the affect
dimension loses coverage instead of defaulting to a middle value.

### 5.19 Transcription instrument (`asr.py`)

Used to obtain (a) words for the syllable count behind speech/articulation rate,
(b) text for lexical polarity, (c) word timings for filler rate. Decoding is
greedy-to-beam-3, `temperature=0`, `condition_on_previous_text=False`,
`vad_filter=False`. Segments are dropped when `no_speech_prob > 0.6` or
`avg_logprob < −1.2`. Confidence is `mean(exp(avg_logprob))` over kept segments.
Language is fixed to English. Without it, the pipeline still scores prosody,
voice quality and affect, and reports `no_transcript` with lower coverage.

### 5.20 Measured feature set (per-task gating)

`analysis.analyze()` only computes what the elicitation supports, then promotes a
whitelist into `features`:

| Feature | Tasks | Notes |
| --- | --- | --- |
| `f0Median`, `f0SemitoneRange`, `f0StdSemitones` | all | |
| `hnrDb`, `cppDb`, `cppsDb`, `cppsLevelNorm` | all | |
| `energyMeanDb`, `energyDynamicRangeDb` | all | |
| `noiseFloorDb` | all | diagnostic, unscored, used by Lombard |
| `jitterPct`, `shimmerPct` | vowel | only when the withholding gate passes |
| `vtcEntropy`, `vtcSpread` | vowel, passage, repeat, loud | needs enough frames |
| `stmProsodyRatio` | passage, repeat, loud | |
| `ddkRateSps`, `ddkRegularityCv` | pataka | ≥ 5 peaks |
| `burstRateSps` | ramp, pataka, continuation | ≥ 6 onsets; timing-only, unscored |
| `mptSec` | vowel | `min(20, speechSec)` |
| `speechRateSps`, `articulationRateSps`, `pauseRatio`, `meanPauseMs` | passage, repeat, loud | |
| `fillerRate`, `lexicalPolarity` | passage, repeat, loud | stored, unscored |
| `onsetLatencyMs` | passage | from context, when supplied |
| `arousal`, `valence`, `dominance`, `stressIndex` | passage, repeat, loud | |
| `centroidHz` | all | diagnostic, unscored |

`mptSec` is explicitly *not* a clinical maximum phonation time: it is the
duration of a requested ~5 s sustained phonation, i.e. a task-completion and
respiratory-support proxy.

---

## 6. Merge and Lombard correction

### 6.1 Feature merge across tasks (`assessment.merge_features`)

Each feature is merged by **weighted median** across the tasks that produced it:

```
w_task      = max(0.5, speechSec) · (0.3 + 0.7 · quality)
merged[key] = weighted_median over tasks of (value, w_task)
```

A weighted median (not mean) means one excellent take carries the value, and a
single poor take cannot drag it. Level-dependent features are later corrected,
not merged away.

### 6.2 Lombard correction (`assessment.lombard_correction`)

Voices rise with background noise at roughly 0.24–0.65 dB per dB (reported
speech-level slopes; 0.5–0.7 in the Lazarus/ISO 9921 review; 0.24 below ≈43 dBA
and 0.65 above in a piecewise fit; ambulatory mean 0.54). Scoring raw level would
reward a loud cab. The correction removes the part of loudness and pitch that the
*measured* noise floor explains.

```
noise  = median(noiseFloorDb over tasks)
slope  = 0.34 (prior, mid-point of the reported range)
source = "prior"

if ≥ 3 tasks with a level and the floor span ≥ 3 dB:
    slope_fit = OLS(energyMeanDb ~ noiseFloorDb).slope
    if 0.15 ≤ slope_fit ≤ 0.60:  slope = slope_fit,  source = "measured"

reference = −56.0 dBFS (constant)
if baseline noiseFloorDb has n ≥ 3:  reference = its median,  source = "personal"

delta      = noise − reference
level_corr = clamp(slope · delta, 0, 9.0)                     dB
f0_corr_st = clamp(0.055 · delta, 0, 4.0)                     semitones

energyMeanDb ← energyMeanDb − level_corr
f0Median     ← f0Median · 2^(−f0_corr_st / 12)
applied = (level_corr > 0.15) or (f0_corr_st > 0.05)
```

Only positive corrections are applied: a room *quieter* than the reference does
not get to inflate the voice. Comparing against the driver's own median floor
(as soon as three sessions exist) prevents permanently penalising someone who
always works in a noisy depot. The correction is reported in the report's
*Corrections* column, as a `lombard_corrected` flag, and in the environmental
correction panel with slope and source.

---

## 7. Capacity under demand (`engine/capacity.py`)

The four ladder steps, the all-out bout and the continuation yield three
*different* quantities. Crucially, **no composite capacity index is computed**:
with no validation data there is no defensible way to weight a threshold, a slope
and a variance split into one number, and hiding their disagreement would be the
opposite of useful.

### 7.1 Step outcome ("did they hold this rung?")

```
achieved = rhythm.rate (burst onsets) or 1/mean(interval)
kept     = min(1, onsets / expected_clicks)
sd       = synchrony SD (ms)
drift    = synchrony drift (ms/s)

success ⇔ achieved ≥ 0.90 · target
        ∧ kept      ≥ 0.70
        ∧ (sd is None or sd ≤ 110 ms)
        ∧ drift     ≥ −35 ms/s
```

A step with < 3 onsets or < 2 clicks is recorded as `status: "no_rhythm"`,
`success: false`, with its distance and syllable count preserved. Each step also
reports `ratio = achieved/target`, `lateFraction`, `syllables` and
`keptUpFraction`. These thresholds are **task definitions**, chosen so the task
is scoreable, kept in `config.CAPACITY` and printed in the report.

### 7.2 Synchrony (`capacity.synchrony`)

Onsets are matched to the beat they were *meant* to land on, sequentially — not
to the nearest click:

```
interval = median(diff(clicks))
k = clip(round((onset[0] − click[0]) / interval), 0, n_clicks − 1)
for each subsequent onset t:
    k += 1
    if k ≥ n_clicks: dropped += remaining beats; break
    d = t − click[k]
    while d > 0.55·interval and k+1 < n_clicks:
        k += 1; dropped += 1; d = t − click[k]
    asynchrony.append(d)

meanAsynchronyMs = mean(d)·1000
driftMsPerS      = OLS(d ~ onset_time).slope · 1000   (≥ 4 points)
lateFraction     = mean(d > 0)
coverage         = matched / n_clicks
```

Nearest-click assignment would alias exactly the failure the ladder exists to
detect: a driver a full beat behind would be scored as *early for the next beat*.
Mean asynchrony carries a constant offset from audio-output latency (roughly
10–40 ms) and is therefore reported but never interpreted in absolute terms;
synchrony **SD** and **drift** are unaffected by a constant shift, which is why
the tolerance decision uses those two.

### 7.3 Rate tolerance `r*` (`capacity.tolerance`)

A logistic tolerance curve over the ladder, i.e. the 50 % point of a tolerance
curve. It is a *behavioural* threshold, **not** a critical power: critical power
is a metabolic asymptote needing ≥ 150 s of all-out work to plateau, with a
different physiology and a different protocol.

```
centre = mean(rates);  X = [1, rates − centre]
β init = [logit(mean(y)), 0]
ridge  = diag(1e−3, 0.05)
Newton: 40 iterations of
    p = σ(Xβ);  W = clip(p(1−p), 1e−6, ∞)
    grad = Xᵀ(y − p) − ridge·β
    H    = (XᵀW)X + ridge
    β   += H⁻¹ grad          (stop when max|step| < 1e−8)

r* = centre − α / slope
```

**Censoring.** If every step was held (or none was), no transition exists, so the
threshold lies outside the tested range:

```
half = 0.5 · median(diff(sorted(rates)))
r*   = max_rate + half        (censored high, reported as a lower bound)
r*   = max(0.5, min_rate − half)  (censored low, reported as an upper bound)
ci   = [r* − 2·half, r* + 2·half]
```

**Flat or inverted curve.** If the fitted slope is ≥ 0, success does not fall as
demand rises, so the data do not locate a threshold: `status: "unresolved"` with
a breakpoint fallback at the lowest failed rate minus half a step.

**Interval and resolution.** Delta method for the 50 % point:

```
cov = H⁻¹ · 1.0
g   = [ −1/slope,  α / slope² ]
se  = sqrt(g ᵀ cov g)
CI  = r* ± 1.96·se
resolved ⇔ (CI width) ≤ 1.6 · step_gap
status   = "ok" if resolved else "coarse"
```

A four-step design cannot resolve a threshold finer than its step spacing,
whatever the model says. The report says "coarse: the interval is wider than the
step spacing" rather than implying unearned precision.

**The estimator refuses to invent a number.** With four steps the slope is barely
identified, so the fit is ridge-stabilised and the interval is reported honestly.

### 7.4 All-out peak, accuracy and reserve

```
peak_rate = rhythm.rate  or  1/mean(intervals)
fallback  : if peak_rate is falsy or onsets < 6 → features.ddkRateSps
accuracyIndex: intervals (≥ 6) →
    med = median(iv);  mad = median(|iv − med|)
    band = max(0.030, 2.5 · 1.4826 · mad)
    accuracy = mean(|iv − med| ≤ band)
reserve = peak_rate / r*
```

The accuracy proxy is the share of intervals inside a robust central band. The
DDK fallback exists because a very fast train can have peaks too shallow for the
burst detector to separate; the envelope peak-picker counts maxima rather than
energy rises and agrees closely with manual counts at these rates.

Reserve is a ratio of two directly measured quantities — no hyperbolic model is
fitted and no finite-work parameter (W′) is claimed. W′ is unreliable even in
cycling (CV 13–14 %) and unidentifiable from 9-second steps.

### 7.5 Two-process timing decomposition (`capacity.wing_kristofferson`)

Wing & Kristofferson (1973), applied **only to the unpaced continuation**:

```
Var(I) = σ_T² + 2σ_M²
Cov(I_n, I_n−1) = −σ_M²

g0 = var(iv, ddof=1);  g1 = cov(iv[:-1], iv[1:], ddof=1)
ρ1 = g1 / g0
σ_M² = −g1;   σ_T² = g0 + 2·g1
```

Requirements and refusals:

- Intervals filtered to 0.05–1.5 s; **≥ 20 intervals** required.
- `ρ1 > 0.05` → `status: "model_rejected"`. The two-process model forbids a
  positive lag-1 covariance, and under metronome pacing the phase-correction term
  contaminates it (Torre & Delignières 2009). Applying this to paced data is the
  fastest way to produce a confidently wrong number.
- `σ_T² < 0` → `model_rejected` (negative clock variance is not reportable).

Outputs: `sigmaTMs`, `sigmaMMs`, `rho1`, `clockShare = σ_T²/(σ_T² + 2σ_M²)`.
The report tags this as **model** and it never enters the readiness score.

### 7.6 Within-bout drift (`capacity.fatigue_slope`) — exploratory

The ladder ascends by design, so a slope taken *across* it would measure the
protocol, not the driver (a faster fourth step would read as "speeding up under
fatigue"). Drift is therefore computed only inside the 12 s constant-demand
continuation, split into quarters:

```
onsets ≥ 16 → 4 equal segments
cumulative syllables accumulated across segments
rate per segment = 1/mean(diff(onsets within segment))
slope = median of all pairwise slopes (Theil–Sen) × 100
        → syllables·s⁻¹ per 100 syllables
```

Negative means slowing. Tagged `exploratory` and labelled as a hypothesis in the
report, because no published within-session decline slope exists for repeated
speech and the one three-trial study found none.

### 7.7 Loudness-response / channel probe (`capacity.channel_probe`)

```
gain_dB = loud.energyMeanDb − anchor.energyMeanDb
f0_st   = 12·log2(loud.f0Median / anchor.f0Median)
band    = [4.0, 16.0] dB
status  = ok | weak (below band) | excess (above band)
```

A "twice as loud" instruction reliably produces about +9 dB in adults, but the
absolute value depends on device and distance, so only a plausibility band is
used. Far too little gain means the microphone or input chain changed; far too
much means the instruction was not followed or the input clipped. This is an
**instrument check, not a capacity measure**; `channel_unstable` is flagged when
out of band.

### 7.8 Load response

```
load.cppsDeltaDb = post.cppsDb − passage.cppsDb
```

The change in cepstral prominence on the same sentence after the effort. Reported
in the effort-response panel; not scored.

### 7.9 Evidence tags shipped with the capacity block

`capacity.build()` returns an `evidence` map so downstream consumers cannot
mistake a model for a measurement:

| Quantity | Tag |
| --- | --- |
| `rateTolerance` | task-defined threshold; no validated speech cut-off |
| `peakRate` | maximum repetition rate has published automated-vs-manual and retest evidence |
| `asynchrony` | no published speech-to-metronome reliability study |
| `clockMotor` | model-based; assumes self-paced responding; unvalidated for speech |
| `fatigue` | exploratory; within-bout slope only, no published reference |

Status is `ok` when every paced step resolved, `partial` when some did, and
`unavailable` when none did. A `partial` block raises `capacity_partial`; a
rejected timing model raises `timing_model_rejected`. The whole capacity call is
wrapped in `try/except` in `assess_session`, so a research layer can never break
a report.

---

## 8. Personal baseline and reliability model (`engine/baseline.py`)

Two clinical-measurement ideas drive it:

1. A baseline is not a mean. It is a robust location plus a scale that is never
   smaller than the measurement's known error — a spread of zero would make every
   later reading look like a 3-sigma event.
2. A change is not a z-score. It is a difference that exceeds the minimum
detectable change for that measurement; below that, the honest report is
"unchanged".

### 8.1 Eligibility

```
eligible ⇔ not excluded ∧ has features ∧ quality ≥ 0.55
```

Sessions below the quality floor are counted in `excludedQuality` and listed in
the Baseline view, but never enter the statistics: a noisy morning must not poison
the reference for the next twelve. The user can also exclude any session manually
(`toggleExcluded`).

`MIN_SESSIONS = 3` (a minimum baseline), `FULL_SESSIONS = 7` (`calibrated` when
reached), `MIN_SESSION_QUALITY = 0.55`.

### 8.2 Robust location and scale

```
median = median(values)
mad    = median(|value − median|)
spread = max(1.4826 · mad, sem)
```

MAD rather than standard deviation so one bad night cannot move the reference,
and the floor at `sem` so a driver who happened to repeat themselves is not
credited with an infinitely precise instrument.

### 8.3 Standard error of measurement — a three-level hierarchy

```
rep = median over sessions of replicateSem[key] · 1.4826     (≥ 3 sessions)
      floor: if between exists and rep < 0.25·between → rep = 0.25·between
between = std(values, ddof=1)                                (≥ 6 sessions)
prior   = config.RELIABILITY.prior_sem[key]                  (else)
          or min_spread·0.4, or 0.08 as a last resort

sem     = max(chosen, 1e−6)
semSource ∈ {replicate, between_sessions, prior}
```

Why each level exists:

- **replicate** — each session already reads the same sentence twice, minutes
  apart, on one device; `|x₁ − x₂|/√2` is a per-session SEM estimate. Using it
  directly was 33 % too small: under Gaussian error that quantity is a
  half-normal draw whose **median** is 0.6745·SEM, so the baseline multiplies by
  `1/0.6745 = 1.4826`. Change detection is deliberately more conservative as a
  result.
- The 0.25·between floor protects against a lucky repeat collapsing the MDC when
  only one or two pairs exist per session.
- **between_sessions** is an *upper bound*, not an estimate: the spread across
  sessions contains the real day-to-day variation the detector is trying to find.
  It is kept as a fallback because it is better than a literature prior, and
  labelled (`semInflated: true`) so the report can say the error model is still
  coarse.
- **prior** values come from test-retest ICCs and coefficients of variation in the
  literature (e.g. `f0Median 2.4`, `jitterPct 0.22`, `shimmerPct 0.85`,
  `hnrDb 1.15`, `cppsDb 0.95`, `pauseRatio 0.045`, `ddkRateSps 0.28`,
  `vtcEntropy 0.018`, `mptSec 0.9`). Anything without a prior falls back to a
  fraction of its own plausible spread, so units stay honest.

### 8.4 Minimum detectable change and reliability weight

```
mdc         = 1.96 · √2 · sem          (Jacobson & Truax reliable-change logic)
reliability = 1 − sem / (spread + sem)  clamped to [0,1]
```

MDC is the change that exceeds measurement error at 95 % confidence for a single
individual. `reliability` becomes the per-measurement evidence weight in scoring
(§9.3), so a feature that cannot be measured repeatably cannot outvote one that
can.

### 8.5 Trend and drift

```
trend (≥ 4 sessions, keys: f0Median, articulationRateSps, cppsDb, hnrDb, pauseRatio)
    OLS over session index → perSession, perSessionSem = slope / sem

drift (≥ 4 sessions)
    for keys {f0Median, stressIndex, hnrDb, articulationRateSps, valence}:
        (latest − median) / sem
```

Drift is the "latest session versus the rest" card in the Baseline view.

### 8.6 Baseline output

```
{ usable, sessions, target: 7, calibrated, minUsable: 3,
  excludedQuality, qualityThreshold,
  features: { key: { median, mad, n, sem, semSource, semPairs,
                     semInflated, mdc, spread, reliability } },
  trend, drift, deviation, reliabilityModel }
```

`replicateFrom: 3` and `empiricalFrom: 6` are shipped so the UI can state exactly
which level of the hierarchy is in force.

---

## 9. Scoring (`engine/fusion.py`, `engine/assessment.py`)

### 9.1 The measurement registry

Each entry in `config.MEASUREMENTS` declares:

| Field | Meaning |
| --- | --- |
| `label`, `unit` | shown in the UI |
| `better` | `+` higher is healthier, `-` lower is healthier, `0` departure in either direction is worse |
| `ref` | population reference band `(lo, hi)`; inside scores 1.0 |
| `floor` | value at which the measurement scores 0.0 |
| `min_spread` | smallest meaningful spread when deriving personal z-scores |
| `personal_only` | may only be scored against the driver's own history |

`personal_only` features: `energyMeanDb`, `cppsLevelNorm`, `vtcEntropy`,
`stmProsodyRatio`. Until a baseline exists they are **reported and excluded from
the score** (`needsBaseline: true`), which lowers coverage instead of inventing a
norm. There is no published reference band for them in a shift-work population;
inventing a cut-off would be exactly the false precision this project avoids.

### 9.2 Measurement ratio — the three semantics

**Personal basis** (`baseline.usable ≥ 2` for that feature, `n ≥ 2`):

```
z      = (x − median) / spread
MDC    = that feature's mdc

mode "0"  (pitch level, speech level, modulation share):
    if |x − median| ≤ MDC:            ratio = 0.96, z_personal = 0
    else: ratio = σ((3 − |z|)·0.9),   z_personal = −|z|

mode "+" or "-"  (directed):
    direction = +1 for "+", −1 for "-"
    z_good    = direction · (x − median) / spread
    if |x − median| ≤ MDC:            ratio = 0.96, z_personal = 0
    else: ratio = σ((z_good + 3)·1.1), z_personal = z_good
```

Where `σ(t) = 1/(1+e^{−t})`. The `0.96` ceiling at the MDC boundary is a
continuity device: "unchanged" is a good outcome, not a perfect one, and it
prevents a sub-threshold wobble from reading as 100 %.

**Population basis** (no usable baseline):

```
if lo ≤ x ≤ hi:          ratio = 1.0, z = 0
if x < lo:
    ratio = (x − f_lo)/(lo − f_lo),          z = −2(lo − x)/(lo − f_lo)
if x > hi:
    ratio = (f_hi − x)/(f_hi − hi),          z = −2(x − hi)/(f_hi − hi)

for directed measures, moving *past* the band in the healthy direction is not
penalised (a pause ratio of 0 is better than 0.12):
    x < lo and direction > 0 → ratio = clamp((x − f_lo)/(lo − f_lo)), z negative
    x < lo and direction < 0 → ratio = 1.0, z positive
    x > hi and direction > 0 → ratio = 1.0, z positive
    x > hi and direction < 0 → ratio = clamp((f_hi − x)/(f_hi − hi)), z negative

z = clip(z, −3, 3)
ratio = clamp(ratio, 0, 1) · REF_FACTOR      REF_FACTOR = 0.92
```

Population scoring cannot reach full marks. Every row carries
`basis: population` so the UI can label it.

### 9.3 Dimension aggregation with reliability weighting

```
reliability_weight = 0.55 + 0.45 · baseline.reliability     (personal basis)
conf = quality · reliability_weight      (personal)
conf = quality · 0.78                    (population)

score      = 100 · Σ(w · ratio · conf) / Σ(w · conf)
coverage   = Σ w_available / Σ w_total
dim.confidence = clamp(Σ w · conf / Σ w_total)
```

Weights (`config.DIMENSION_MEASUREMENTS`):

| Dimension | Weight | Measurements and weights |
| --- | --- | --- |
| pacing | 0.24 | articulation 0.28, pause ratio 0.22, DDK rate 0.20, speech rate 0.12, mean pause 0.10, DDK regularity 0.08 |
| activation | 0.20 | arousal 0.34, speech level 0.28, loudness range 0.20, sustained phonation 0.18 |
| stability | 0.22 | CPPS 0.30, HNR 0.28, jitter 0.15, shimmer 0.12, coordination 0.15 |
| prosody | 0.18 | pitch range 0.30, pitch variability 0.24, pitch level 0.18, dominance 0.13, modulation share 0.15 |
| affect | 0.16 | valence 0.46, tension index 0.38, arousal 0.16 |

Dimension weights (24/22/20/18/16) are **opinionated product decisions**, not
empirically fitted constants, and are printed in the report next to each score.

Because `ratio` already incorporates an MDC indifference band, a change smaller
than measurement error yields `ratio = 0.96` and `z = 0`: the score barely moves,
which is the intended behaviour.

### 9.4 Session fusion

```
num = den = 0
for each dimension d with a score:
    w    = d.weight · max(0.05, d.coverage)
    num += w · d.score;   den += w
score = num / den
```

The `max(0.05, coverage)` term means a poorly covered dimension is down-weighted
but never silently deleted.

### 9.5 Uncertainty propagation (`assessment.uncertainty`)

A sensitivity analysis, **not** a confidence interval, and deliberately not
called one in the UI:

```
for each dimension d, for each of its measurements key:
    sem  = baseline.sem[key] or prior_sem(key)
    probe = merged with key ← key + sem
    shifted = score_dimensions(probe, baseline, quality, [d.key])
    total_sq += ((shifted − base) · d.weight)²

sem_points = √total_sq
widen      = 1.0 (personal) | 1.6 (population)
halfWidth  = min(40, 1.96 · sem_points · widen)
```

Interpretation stated in the report: "how much would this score move if every
measurement were one SEM off?". The conformal machinery that would justify a real
coverage guarantee needs far more calibration data than a seven-session baseline,
so `calibrated: false` is returned and surfaced.

`uncertainTier` is true when the low and high ends of that band fall in different
verdict bands; the report shows a "band crosses a tier boundary" pill.

### 9.6 Verdict bands and confidence

```
TIERS: green ≥ 82 "Cleared" · amber ≥ 62 "Advisory" · red ≥ 0 "Review"

coverage   = Σ(d.weight · d.coverage) / Σ d.weight
dispersion = std(dimension scores)            (25.0 if fewer than 2)
agreement  = clamp(1 − min(0.6, dispersion / 70), 0, 1)
confidence = coverage · √max(0.05, quality) · agreement
```

Confidence is returned with `confidenceKind: "heuristic"` and rendered as
"evidence sufficiency — heuristic index, not a probability". Below 0.45 the
conversational path adds a `low_confidence` modifier.

### 9.7 Evidence gate

```
insufficient if any of:
    tasks scored            < 6
    total speech seconds    < 25
    weighted coverage       < 0.45
    repeat consistency      == "unstable"

if insufficient: status = "insufficient_evidence", score = null,
                 tier = {tier: "none", label: "Not assessed"}
```

The fused score may exist internally, but publishing it while evidence is
insufficient would be exactly the fabricated certainty the product avoids. The
report lists precisely what is missing ("3 more completed task(s)", "8s more
speech", "a stable reading of the repeated sentence").

### 9.8 Repeat-phrase consistency (instrument self-check)

Same speaker, same sentence, two readings minutes apart:

```
keys compared: articulationRateSps, pauseRatio, f0Median, f0SemitoneRange,
               cppsDb, hnrDb, energyMeanDb, vtcEntropy, stmProsodyRatio
core keys:     articulationRateSps, pauseRatio, cppsDb, f0Median

per key: delta = second − first
         exceeded = |delta| > mdc(key)
         ratio    = min(1, |delta| / mdc)

index = 1 − mean(ratio)

unstable   if core_exceeded ≥ 2  or exceeded ≥ max(3, ⌊n/2⌋)
borderline if core_exceeded == 1 or exceeded ≥ 2
stable     otherwise
```

An `unstable` result blocks the verdict ("the same sentence produced different
measurements twice; this session is not a reliable sample") and raises
`repeat_inconsistent`. This is a self-check on the *instrument* — microphone
moved, voice warming up, different reading — not a clinical finding.

### 9.9 Within-session error estimate (`assessment.replicate_error`)

```
requires both readings, each with quality ≥ 0.35
sem[key] = |second − first| / √2

if fewer than max(3, ⌊n/2⌋) features differ by > 1e−9:
    status = "degenerate", sem = {}       # identical readings carry no error information
```

Two identical readings are not evidence of zero error; a zero SEM would propagate
into a zero MDC and flag every later difference as real. Such features are
dropped, not set to zero. The result is attached to the stored session as
`replicateSem` and travels back to `/baseline` on every future call, which is how
the reliability hierarchy improves with use.

### 9.10 Flags

Raised per task by `analysis.analyze`:

| Flag | Condition |
| --- | --- |
| `low_snr` | `quality.snrDb < 15` |
| `clipping` | `clippingPct > 1.5` |
| `low_speech_coverage` | `coverage < 0.15` |
| `partial_noise` | `cleanFraction < 0.55` |
| `perturbation_withheld` | vowel take, jitter not returned |
| `affect_model_unavailable` | reading task, instrument returned nothing |
| `no_transcript` | reading task, empty transcript |
| `empty` | duration < 50 ms |

Raised at session level: `lombard_corrected`, `repeat_inconsistent`,
`joint_pattern` (off-manifold / sub-threshold joint / joint shift / distributed),
`measurement_conflict` (discordant), `capacity_partial`, `channel_unstable`,
`timing_model_rejected`. The UI maps every code to plain language in
`FLAG_TEXT` (`src/lib/format.ts`).

### 9.11 Findings, limits and recommendations

`_findings` emits, in order and each labelled by kind:

1. Up to four **observed** changes exceeding MDC, sorted by `|deltaSem|`, e.g.
   "changed by −0.42 against your history (3.1× measurement error, MDC 0.18)".
2. A **limitation** row if there is no usable history ("population reference
   bands only"), or an **observed** "nothing moved beyond its MDC" row.
3. Up to four salient raw values among speech rate, pa-ta-ka rate, median pitch,
   HNR, jitter, shimmer, pause share, sustained phonation.
4. The repeat-phrase agreement count.
5. A **correction** row for Lombard ("level adjusted +2.4 dB and pitch +0.6 st
   for a −49 dB noise floor (prior slope)").
6. A **reliability** row when the repeat check is borderline or unstable.
7. A **limitation** row when cycle perturbation was withheld.

Plus joint-pattern findings (interpretation/limitation) and capacity findings,
including the standing limitation: "Capacity is a voice-motor measurement, not a
validated readiness test: no study links it to driving outcomes."

`_limits` always states that scores are relative to the driver's own
measurements and that fatigue is not directly measured, and adds the error-model
caveat until six sessions exist.

`_recommendations` returns action codes (`cleared`, `advisory`, `review`,
`repeat`, one per weak dimension, `environment`) with the two lowest-scoring
dimensions named when they fall below 80.

---

## 10. Joint personal-deviation model (`engine/deviation.py`) — experimental

Marginal scoring has two blind spots that no extra feature fixes: it cannot see a
*pattern* (five measurements each moving 0.6 spread in the same direction are
individually unremarkable and jointly unlikely), and it *double-counts*
correlated views of one process (articulation rate, speech rate and pause ratio
are three views of pacing). This layer adds a joint view **on top of** the
marginal one. It never changes the score; it contributes findings, flags and a
retest decision.

### 10.1 Aggregation to five dimensions

Aggregating before estimating covariance is the only defensible route with ~7
sessions: 5×5 with shrinkage is estimable, 16×16 is not.

```
for each dimension, for each of its measurements with median + spread:
    z         = (x − median) / spread
    oriented  = z        if better == "+"
              = −z       if better == "-"
              = −|z|     if better == "0"
    g_dim     = mean(oriented z)
```

Orientation is essential: articulation rate falling and pause ratio rising are
the same physiological direction, and a plain mean of raw z-scores would cancel
them. Averaging z rather than raw units stops a dimension being dominated by
whichever measurement has the largest unit.

Per dimension it also records `moved` (|z| ≥ 0.5), `agreement`
(`|Σsign| / n` over moved features), `direction`, and `contested`
(`max ≥ 2.58 and min ≤ −2.0` among directioned features). A departure-type
measurement cannot contradict anything and is excluded from that test.

### 10.2 Shrunk correlation and D²

```
missing dimensions → filled with 0 (their median in z units)
R = corrcoef(sessions × dimensions); diagonal = 1; clip to [−0.95, 0.95]
λ = max(0.15, k / (k + n))                  # shrink more when sessions are few
R ← (1 − λ)·R + λ·I

D² = gᵀ R⁻¹ g
```

Because the diagonal is 1 by construction, D² reduces to `Σ g²` when dimensions
are independent, which makes "D² exceeds Σg²" a meaningful statement about joint
structure. Shrinkage is fixed and declared, never fitted.

### 10.3 Subspace split (off-manifold distance)

```
w, v = eigh(R) descending;  modes = min(2, max(1, k − 1))
proj = v · g
along       = D² under R      (variance carried by the leading modes)
off         = Σ_{j ≥ modes} proj_j² / w_j
off_share   = off / (along + off)
```

Leading modes are the directions in which this driver's voice normally moves;
what remains is **off-manifold** — a combination the driver has never produced.
This is both the "unusual combination of otherwise normal measurements" detector
and a reliability signal: a session that lands off-manifold is more likely to be
a moved microphone or a partly noisy take than a physiological change. The mode
count is a declared constant rather than a Kaiser eigenvalue rule, because with a
dozen sessions an eigenvalue cut-off is itself noisy.

### 10.4 Thresholds from leave-one-out, not χ²

```
for i in sessions:
    fit R and eigen-decomposition on the other n−1 sessions
    record D²_i and off_i for session i

if n ≥ 10:  thr = p95(LOO values),  kind = "empirical 95th percentile (leave-one-out)"
else:       thr = max(LOO values),  kind = "largest leave-one-out value (too few
                                          sessions for a percentile)"
resolution = 1 / (n + 1)
```

The χ² 95th percentile for the same degrees of freedom is returned alongside and
labelled model-based: a shrunk correlation matrix from a handful of sessions does
not have a χ² null distribution. With seven sessions this test can say "never
seen before"; it cannot say "p < 0.05", and the report says so.

`MIN_SESSIONS = 4`; below that the model reports `insufficient` with a sentence
explaining what is needed.

### 10.5 Dimension-level contrast and conjunction

```
groupSd_dim = max(1.4826 · MAD(all sessions' g_dim), 0.25)
t_dim       = g_dim / groupSd_dim

conjunction ⇔ |t_dim| ≥ 2.58 and moved ≥ 2
displaced   ⇔ |t_dim| ≥ 1.96
```

Averaging k correlated measurements shrinks noise by at most √k, and the
empirical group SD already contains that shrinkage, so the test cannot invent
sensitivity. 2.58 is the two-sided 1 % point, chosen because five dimensions are
tested at once (family-wise ≈ 5 %). This is the "weak but agreeing evidence" case
that independent scoring discards.

### 10.6 Pattern decision (evaluated in this order)

| Pattern | Condition | Reading |
| --- | --- | --- |
| `discordant` | a dimension is `contested` | two measurements in one dimension moved in opposite readiness directions beyond 1.96; usually the recording changed, not the driver |
| `distributed_shift` | D² within threshold, conjunction exists, every \|z\| < 1.96 | the dimension moved as a whole although no single measurement passed its MDC |
| `within_range` | D² within threshold, otherwise | normal joint range |
| `off_manifold` | D² exceeds, off-manifold exceeds, ≥ 2 displaced dimensions with both signs | a combination the driver has never produced |
| `joint_shift` | D² exceeds, max \|z\| ≥ 1.96 | outside the joint range and at least one measurement moved individually too |
| `subthreshold_joint` | D² exceeds, no measurement moved individually | jointly unusual, individually unremarkable |

Novelty requires at least two displaced dimensions moving in *different*
directions: a driver who is worse on everything is having a bad morning, not
producing an unheard-of pattern.

Output includes `d2`, `df`, `threshold`, `exceed`, `chi2Reference`,
`chi2ReferenceExceed`, `pChi2`, `pEmpirical`, `resolution`, `thresholdKind`,
`calibrated` (≥ 10 sessions), `offManifold`, `offShare`, `offExceed`, `modes`,
`maxAbsZ`, `subThreshold`, per-dimension `contributions` with shares
(`x_i · (R⁻¹x)_i / D²`), `contrasts`, `conjunctions`, `contested`, and the
per-dimension `groups` detail. The report shows D², threshold, χ² reference,
off-manifold share, largest |z|, session count, top-three contribution shares, and
the threshold kind with its resolution.

---

## 11. Adaptive protocol planning (`engine/adaptive.py`) — advisory, experimental

Chooses the next task by how much it is expected to change the **decision**, not
by how much data it adds. A task that measures an already-pinned dimension is
worth almost nothing; a task that separates "advisory" from "cleared" is worth a
lot even with fewer features.

### 11.1 Belief and gradient

```
S₀ = current fused score
Var(S) ≈ Σ_j (∂S/∂z_j)² · v_j

v_j = (sem_j / spread_j)²          posterior variance in z units
∂S/∂z_j obtained numerically: re-score the real fusion function with
        feature j shifted by exactly one spread   (points per z unit)
```

No analytic approximation of the scoring curve is used, so the planner stays
correct if weights or reference bands change.

### 11.2 Conjugate update and tier entropy

```
measurement noise for task kind t:  r_tj = ((sem_j/spread_j) · noise_t)²
    noise multipliers: vowel 0.8, pataka 1.1, passage 1.0, repeat 1.0,
                       loud 1.05, ramp 1.2, continuation 1.3
repeat tasks: r × 2   (same content and microphone → correlated error, ~half
                       the independent information; it is a reliability check)

posterior:  v_j' = v_j · r / (v_j + r)

p_c = ∫_{band c} N(S₀, Var(S|t)) dS     over the three tier bands
abstain = σ((coverage − 0.45) / 0.06)   soft version of the hard gate
H(t) = −Σ p log p                       nats
```

The logistic ramp replaces a step because near the coverage gate the decision is
genuinely uncertain; its width (0.06 coverage) is roughly what one short task
produces.

### 11.3 Utility, rollout and stopping

```
U(t) = max(0, H₀ − H(t)) / cost_t        nats per second
cost: vowel 9 s, pataka 12, passage 13, repeat 12, loud 12, ramp 12,
      continuation 16

best = argmax U;  greedy rollout of up to 3 selections
stop ⇔ U(best) < 0.004 nats/s  or  H₀ < 0.35 nats
```

Dependency rules enforced: `post` and `loud` are excluded until `passage` exists,
because both are comparisons against the first reading. With no personal baseline
(`usable < 2`) the planner returns `population_fallback` and the fixed protocol
order is used, because the score's uncertainty is not the quantity being modelled.
When every task is recorded it returns `complete` with `stop: true`.

### 11.4 Output

`status`, `stop`, `entropy`, `targetEntropy`, `minUtility`, `coverage`, `score`,
`scoreSd`, `tierProbabilities` (green/amber/red/abstain), `next` (task id, kind,
title, cost, entropy after, entropy reduction, utility, coverage after, new
measurements), all `candidates` ranked by utility, a greedy `plan`, and a one
sentence `summary` ("…is expected to remove 0.42 of the 0.71 nats of tier
uncertainty for 12 s of recording (utility 0.0350 nats/s)").

This is expected-information-gain / Bayesian-optimal experimental design applied
to *which exercise to run next*. **The protocol still runs in fixed order** — the
planner is advisory, is shown in the report, and does not gate anything.

---

## 12. Assessment workflow, end to end

This is the exact sequence for one real check-in, with the code path at each
step.

### Step 0 — Before the check-in

The Baseline view (or `Today`) posts the driver's stored session features to
`POST /baseline`; `baseline.build_baseline` returns the robust statistics and
reliability model. `Session.beginSession()` does the same and passes the result
into `client.start()`. The engine therefore starts every session already knowing
the driver's median, MAD, SEM, MDC and reliability per feature, plus the fitted
deviation model when ≥ 4 sessions exist. **No baseline → population bands and a
capped score.**

### Step 1 — Session open

`WS /ws/assess` → `{type: "start"}` → `TaskRecorder.start()` returns `ready`
with the full protocol payload (id, kind, ordinal, title, instruction, hint,
passage text, spoken cue, target/accept/min/fixed seconds, click spec) and the
session requirements. The client renders the intro; the microphone is not opened
until the driver presses **Enable microphone and begin**.

### Step 2 — Per task: arm, listen, analyse, accept

For each task in order:

1. **Preparation window** — 4 s (6 s for paced tasks). The instruction is spoken,
the countdown shows, the meter runs, nothing is recorded.
2. **Arm** — `{type: "task_begin"}` → `TaskRecorder.begin()` resets buffers and
returns `task_armed` with attempt number, `maxSec`, `fixedSec` and the click
spec. The client schedules the metronome on the audio clock; the scoring clock
(`taskStartedAt`) starts here.
3. **Record** — frames stream as base64 PCM16. Fixed-length tasks buffer from the
first frame; open-ended tasks open on `db > floor + 10 dB`, close after their
silence rule, and emit `voicing` and `capture` events (the latter every 160 ms
for the live status display).
4. **Analyse** — on termination the buffer goes to `analysis.analyze()` in a
thread executor with `ctx = {task, taskKind, clicks}`. Task gating decides which
measures run: vowel → cycle perturbation + phonation duration; pataka → DDK +
burst onsets at full bandwidth; ramp → band-limited burst onsets; passage/repeat/
loud → pacing, modulation, coordination, affect + ASR; continuation → onsets +
self-paced timing. Rhythm detection is wrapped so a failure can never abort the
take.
5. **Accept or reject** — `speechSec ≥ min_s` and `quality ≥ 0.35`. The result
row returns profile, speech seconds, quality and progress; the record (including
`clicks`) is stored even when rejected. The UI advances only on acceptance.
6. **Protocol complete** — when every task has a record, the client sends
`finish`.

Live quality never gated anything by absolute level; it only tells the driver what
the room and the input chain are doing, in time to act.

### Step 3 — Session assembly (`assessment.assess_session`)

Called with the accepted task records, the driver and the baseline. In order:

1. **Merge** every feature across tasks by speech- and quality-weighted median.
2. **Lombard-correct** level and pitch using the session's median noise floor,
   the estimated or prior slope, and the driver's usual floor.
3. **Mean recording quality** across accepted tasks.
4. **Score dimensions** against the personal baseline under MDC rules, with
   reliability-weighted evidence.
5. **Repeat consistency** between `passage` and `post`.
6. **Uncertainty** by one-SEM perturbation propagation.
7. **Joint pattern** from the fitted deviation model (when available).
8. **Adaptive plan** for the next recording.
9. **Replicate error** for this session's future contribution to the baseline.
10. **Capacity block** from the task records (tolerance, peak, reserve, timing
    split, drift, channel, load).
11. **Fuse**, compute coverage/dispersion/agreement, apply the gate, assign the
    tier, compute confidence, propagate the tier-band comparison.
12. **Findings, flags, limits, recommendations.**

Returned verdict fields: `status`, `score`, `tier`, `confidence`,
`confidenceKind`, `uncertainty`, `uncertainTier`, `coverage`, `quality`,
`agreement`, `dispersion`, `dimensions` (with full `measurements` rows),
`features` (corrected), `rawFeatures` (pre-Lombard), `baselineComparison`,
`lombard`, `repeat`, `deviation`, `adaptive`, `capacity`, `errorModel`,
`speechSeconds`, `taskCount`, `tasks[]`, `insufficient`, `flags`, `findings`,
`baselineBasis`, `baselineSessions`, `recommendations`, `limits`, plus
`protocol.completed/total/attempts` added by `TaskRecorder.finalise()`.

### Step 4 — Persist and display

`Session.finish()` writes a `StoredSession` to `localStorage` and navigates to
`Report`. The report is fully derivable from the stored verdict: no re-analysis
is needed to reopen a record, and the numbers a driver saw yesterday are exactly
the numbers stored.

### Step 5 — Baseline evolution

On the next baseline request the new session joins the pool if its quality ≥ 0.55.
Its `replicateSem` upgrades the SEM estimate for every feature it measured twice;
from the third such session the *replicate* level of the hierarchy takes over from
the prior. At seven usable sessions the baseline reports `calibrated: true` and
the Today view switches from "calibrating" to "calibrated".

### 12.1 The legacy conversational path (still present)

`WS /ws/session` implements an older, still-functional design: a streaming
gate (20 ms frames, 300 ms pre-roll, 700 ms hangover, utterances ≥ 900 ms and
≤ 22 s), a deterministic three-turn `Dialogue` with evidence-driven probes, and
per-turn scoring.

- `Dialogue.opening()` adapts to whether a baseline exists; `respond()` asks for
  more than a one-word answer once, probes masking when positive words meet a flat
  delivery, probes delay when pause ratio or latency is high, and otherwise asks
  a second elicitation question plus a wrap-up.
- Each turn is analysed as `taskKind: passage`, scored with the same
  `fusion.assess()`, and merged by `fusion.session_verdict()`: turn weight
  `duration · (0.35 + 0.65·quality)`, dimension scores merged by
  `weight · confidence`, then the same gate, tier and confidence formulas.
- `turn_congruence()` is unique to this path: it compares lexical polarity with
  acoustic activation and pitch range and returns `congruent`,
  `masking_suspected` (positive words, activation < 0.55, flat pitch range),
  `cognitive_delay` (latency > 2400 ms or pause ratio > 0.46), or
  `normal_venting` (negative words carried by lively delivery). Two of these act
  as score caps: `masking_suspected` caps at 71 (floor 58), `cognitive_delay`
  caps at 64.
- This path is what archived sessions in the report refer to when they show a
  congruence flag instead of a repeat check.

The structured path supersedes it because averaging per-turn scores let a feature
measured once outvote the same feature measured better in another task, and hid
which task produced which number.

---

## 13. Persistence, privacy and data-handling properties

- **Audio never leaves the machine and is never written to disk.** Frames are
  held in memory for the current take, scored, and discarded. The engine binds to
  loopback only.
- **Only derived numbers persist**, in `localStorage` (`shiftnote.v1`): drivers,
sessions (score, tier, confidence, coverage, quality, duration, task count,
  features, the whole verdict, `replicateSem`). Structured sessions store an empty
  transcript array.
- **Exclusion is first-class.** A session can be kept out of the baseline without
  being deleted, and low-quality sessions are excluded automatically.
- **Deletion is explicit and local**: delete one record, delete a driver's whole
  history, or reset everything (`resetAll` restores the seeded state).
- **The demo profile is unmistakable**: banner, report pill, seeded role, and a
  reset button that restores the shipped sessions.

---

## 14. Maturity register — what is established, adapted, experimental or opinion

This table is the honest summary the brief asks for. Nothing in the left column
of a lower row should be described as validated.

| Component | Status | Basis |
| --- | --- | --- |
| Energy/spectral VAD with hysteresis | established method, own implementation | standard two-feature VAD; parameters tuned here |
| ACF pitch tracking with octave guard | established method | classic autocorrelation with unbiased correction and sub-harmonic rejection |
| HNR from periodicity | established | `10·log10(r/(1−r))` is the standard definition |
| CPP / CPPS | established method | cepstral peak above a fitted trend; `CPP_SCALE` is a documented local calibration, so absolute values are comparable within this engine, not with other tools |
| Cycle jitter/shimmer with outlier rejection | established method, independent implementation | Praat-compatible ratios and lag-1/lag-3 averaging; not a certified Praat equivalent |
| HNR-gated withholding of perturbation | adaptation | literature-driven gate (HNR ≥ 10 dB, ≥ 35 cycles); a product decision |
| Speech/articulation rate from ASR syllables | established approach | syllable counting by vowel groups + Whisper word timings |
| Nuclei fallback counting | crude but real measurement | replaced a constant that could not vary |
| Pause structure from the energy envelope | deliberate adaptation | avoids VAD bridging hiding hesitation |
| DDK rate and regularity | established clinical measure | maximum repetition rate is the best-evidenced brief speech-motor measure |
| Vocal-tract coordination eigenspectrum | published method, reduced implementation | channel-delay correlation; mel rather than constant-Q bands; two summary numbers |
| Spectro-temporal modulation ratio | published method, cheap approximation | mel band axis, so spectral-modulation units are per-band |
| Dimensional affect regression | established instrument | continuous A/D/V, mapped to circumplex; one weak channel, never a diagnosis |
| Lexical polarity lexicon | transparent heuristic | 90 words, negation window, congruence cue only |
| Robust personal baseline (median/MAD) | established measurement practice | not machine learning |
| MDC / reliable-change logic | established clinical measurement | `1.96·√2·SEM` |
| Three-level SEM hierarchy | adaptation | replicate → between-session (upper bound) → literature prior, with floors |
| Half-normal correction to replicate SEM | correction of an implementation error | `median(|Δ|/√2)` is 0.6745·SEM, so multiply by 1.4826 |
| Reliability-weighted evidence | adaptation | `0.55 + 0.45·reliability` multiplier on evidence weight |
| Population reference bands | approximate norms | literature-derived bands, not a fitted fleet cohort |
| Directional / departure z-scoring | adaptation | three semantics, including "either direction is worse" |
| Five weighted dimensions (24/22/20/18/16) | opinion | product decision, displayed and versionable |
| Confidence as evidence sufficiency | heuristic | `coverage·√quality·agreement`; explicitly not a probability |
| Measurement-error propagation band | sensitivity analysis | not a calibrated interval; `calibrated: false` |
| Rate tolerance `r*` | task-defined threshold + fitted curve | 50 % point of a ridge-logistic fit; not a critical power |
| Synchrony SD / drift | established timing measure, no speech reliability data | reported with evidence tag; used only for the task-defined step rule |
| Wing–Kristofferson split | model-based, experimental for speech | applied to self-paced continuation only; refuses when ρ₁ > 0.05 |
| Within-bout fatigue slope | exploratory | Theil–Sen inside one constant-demand bout |
| Loudness-response channel probe | instrument check | plausibility band 4–16 dB, not a capacity measure |
| Lombard correction | established effect, adapted correction | prior slope 0.34 dB/dB, personal reference floor |
| Joint Mahalanobis deviation + off-manifold split | **distinctive combination, experimental** | shrunk correlation over 5 dimensions, LOO thresholds, mode split |
| Dimension conjunction / contested logic | **distinctive, experimental** | sign statistics, family-wise 2.58 contrast |
| Adaptive expected-information-gain task selection | **distinctive transfer, experimental** | EIG/Bayesian design applied to task choice; advisory only |
| Repeat-phrase instrument self-check | **distinctive, simple and defensible** | two readings of one sentence against MDC |
| Count-in + band-limited onset envelope | **distinctive engineering fixes** | both solve measured failure modes, not cosmetic |
| Anything predicting driving outcomes | **not established** | no study links these measures to lane position, braking or crash risk |

### 14.1 What is genuinely distinctive here

These are the parts worth carrying into another application, stated without
inflation. Each is a *combination* or a *disciplined refusal*, not a new
physiological discovery.

1. **Per-driver deviation modelling with per-feature error budgets.** The pairing
   of (a) robust median/MAD baselines, (b) an MDC indifference band per feature,
   (c) reliability-weighted evidence, and (d) an explicit evidence gate is what
   makes the score auditable. Any one of these is textbook; enforcing all four
   together, and showing the weights and coverage in the UI, is unusual.
2. **A joint pattern layer separated from the score.** D² plus an off-manifold
   share plus a contested-dimension test, with thresholds from leave-one-out
   rather than χ², and an explicit statement of its resolution. It answers
   "unusual combination" without being allowed to move the verdict.
3. **Task-defined capacity primitives instead of an invented index.** Rate
   tolerance from a censored logistic fit, a separately measured peak, a reserve
   ratio, and a timing decomposition that refuses to run on paced data. The
   refusal to compose them into one number is the design position.
4. **Acoustic self-checks on the instrument, not the person.** The repeat-phrase
   MDC comparison, the loudness-response plausibility band, and the off-manifold
   reliability reading all ask "was this measurement trustworthy?" before asking
   "was the driver tired?".
5. **Failure modes designed out of the rhythm task.** Engine-owned click
   schedule, unscored count-in, per-beat syllable display, band-limited onset
   envelope against speaker bleed, and sequential (not nearest-click) beat
   matching. Each one closes a specific way the measurement could lie.
6. **Decision-theoretic task selection that cannot change the protocol.** The
   planner ranks only tasks that already exist and falls back to fixed order.

### 14.2 What is *not* claimed

- Not a medical device, diagnosis, or fitness-for-duty determination.
- Not a fatigue meter: fatigue is inferred from acoustic change, never measured.
- Not validated against driving outcomes; no such evidence exists for these
  measures.
- Not a sentiment or emotion classifier: the lexicon is a congruence cue and the
  affect instrument is one weak channel reported as such.
- Not a critical-power analogue: `r*` is a behavioural rate threshold from a
  9-second-step protocol.
- Population reference bands are not clinical cut-offs; they are literature-derived
  plausibility ranges used only before a baseline exists.

---

## 15. Verification harness (what the repository checks about itself)

`ai-engine/bench/` contains the evidence behind the claims above. They are
scripts, not a test suite, and they are the reason several parameters have
non-obvious values.

| Script | What it establishes |
| --- | --- |
| `protocol_check.py` | click schedule arithmetic, count-in placement, per-task payload, acceptance rules |
| `capacity_check.py` | onset detection with and without click bleed; verifies that a click louder than the voice adds no onsets; synchrony matching; tolerance fitting and censoring |
| `mic_check.py` | live status decisions across gain, room noise and clipping — in particular that a low-gain but clear voice is not reported "too quiet" |
| `baseline_check.py` | robust statistics, SEM hierarchy, MDC, exclusion and reliable-change behaviour |
| `innovation_check.py` | joint deviation, conjunction logic, adaptive planner, repeat consistency |
| `e2e_live.py` | full engine run over a synthetic driver: features, capacity, tolerance, timing split, level gain |
| `conversation_check.py` | eight-stage interview order, conversation-mode scoring, stamps, latency, congruence consensus, signature count, masking cap (16/16 PASS, no cloud calls) |
| `math_audit.py` | arithmetic of the distinctive methods: MDC 1.96·√2·SEM, 0.96 indifference, 0.92 population cap, Lombard bounds and prior/measured switch, four congruence states, both tier caps, signature counting, onset thresholds, tolerance censoring, Wing–Kristofferson accept/reject, joint-never-scores, confidence formula (29/29 PASS) |
| `ws_session_check.py` | `/ws/session` durability: 20 s idle with pings answered, eight answers, self-close, verdict over the socket (PASS: 8 turns, 55.9 s, 87.6 green) |
| `live_connection_check.py` | Gemini Live transport separated from generation: opens, stays alive 20 s, no error; reports when a reply is blocked by quota |
| `live_speech_probe.py` | sends a leveled, continuous 5 s answer to a live conversation session and reports whether the agent speaks back |
| `make_demo_profile.py` | regenerates `src/lib/demo-sessions.ts` by running the real engine on synthetic audio |
| `smoke.py`, `diag.py`, `ws_flow.py`, `ws_client.py` | endpoint smoke tests and websocket flow drivers |

The important property is that the demo data and the benches use the *same*
engine code as the product, so a change in any formula is visible in both.

---

## 16. Research foundations

Full citations, links and the rejected-option record are in `RESEARCH.md`,
`VOCAL_CAPACITY_RESEARCH.md`, `INVENTION_DISCOVERY.md` and
`NEXT_INNOVATIONS.md`. The load-bearing sources for what is implemented:

**Voice quality and perturbation**
- Praat-compatible jitter/shimmer definitions: period and amplitude perturbation
  with 1.3 / 1.6 outlier ratios, PPQ5/APQ5 local averages.
- HNR as a speech biomarker of vocal fatigue; HNR change after one night of sleep
  loss (PMC, KNN classification).
- Cepstral peak prominence and its smoothed variant as the most reproducible
  dysphonia measure across rooms and microphones; level dependence of CPP.
- Review of acoustic correlates of negative emotion and stress (2024): pauses,
  HNR, L/H ratio, CPP, jitter definitions.
- Vocal-source biomarkers for depression (Interspeech): jitter, shimmer and HNR
  track clinical change.

**Prosody, timing and fatigue**
- SOMVOICE, Martin et al., **LREC 2026** — sleep deprivation changes read-speech
  acoustics; ~20 s of speech for acoustic features to converge, and 5 s is too
  short for a stable rate estimate.
- Association between acoustic features and anxiety/depression symptoms across the
  lifespan (PMC, 2021) — reduced F0 range and speech rate.
- Acoustic/prosodic features and physiological stress, *Scientific Reports* (2024)
  — F0 and voiced-segment rate rise under stress.
- Psychomotor-retardation cluster (slower articulation, longer and more frequent
  pauses, longer response latency) as used in DAIC-derived work.

**Affect modelling**
- Interspeech 2025 SER Challenge in naturalistic conditions — baseline F1-macro
  0.329; CCC 0.623 / 0.638 / 0.477; winning ensemble mean CCC 0.608. This is why
  categorical emotion is not used and continuous A/D/V is.
- Review of automatic estimation of emotions in speech, *Applied Sciences* (2025).
- Real-time SER with deep learning and augmentation, *Artificial Intelligence
  Review* (2024).
- Wav2Vec 2.0 compression for edge SER/SSR, *Multimedia Tools and Applications*
  (2025) — 9–17× smaller, ~91 % accuracy retained (considered, not adopted).
- Driver speech emotion recognition fusing log-Mel and acoustic features,
  *Expert Systems with Applications* (2026).

**Protocol design**
- DAIC-WOZ (USC ICT) — interview structure and behavioural markers informed the
  protocol design only; the corpus is research-licensed, is not redistributed
  here and is not used to train anything in this repository.

**Capacity and timing**
- Wav2DDK (2023), *JSLHR* 66(8S) — automated maximum repetition rate agrees with
  manual raters at r = .98, 3-day retest r = .95.
- Icht & Ben-David (2014) — pooled adult DDK 6.23 ± 0.81 syl/s; the 78-adult
  fast-speech study (DDK 6.33/5.91 syl/s) — context for the 4.0–6.4 ladder and
  the ~7 syl/s all-out peak.
- Pierce et al. (2013) — first-nine-syllables protocol; reliability of DDK
  measurement methods (5-s count most repeatable).
- Wing & Kristofferson (1973) — two-process timing model; Wing (1977) — model
  rejection; Torre & Delignières (2009) — phase correction contaminates lag-1
  covariance under pacing.
- Chow et al. (2015) — speech-to-metronome asynchrony (mean −15.77 ms,
  SD 37.10 ms), which is the scale the 110 ms synchrony-SD rule is set against.
- Repp & Su (2013) — negative mean asynchrony review (why mean asynchrony is not
  interpreted absolutely); tapping reliability ICC > .75 (why the timing split is
  tagged model-based for speech).
- Vanhatalo, Doust & Burnley (2007); Bergstrom et al. (2012) — critical power
  needs ≥ 150 s all-out work and W′ has CV 13–14 %. This is the evidence for
  *not* claiming critical power or W′ from 9-second steps.

**Environmental correction**
- Lombard-effect speech-level slopes: 0.5–0.7 dB/dB (Lazarus / ISO 9921 review);
  piecewise fit 0.24 below ≈43 dBA and 0.65 above; ambulatory mean 0.54. The
  implementation's 0.34 dB/dB prior is the mid-point of the reported range, and
  measured in-session slopes are accepted only inside 0.15–0.60.
- "Twice as loud" produces roughly +9 dB in adults (n = 30) — used only as the
  4–16 dB plausibility band.

**Measurement theory**
- Jacobson & Truax reliable-change logic — MDC = 1.96·√2·SEM, the basis for
  treating sub-threshold differences as "unchanged".
- Test-retest ICCs and coefficients of variation behind `config.RELIABILITY.prior_sem`.
- Conformal prediction / calibration requirements (Kladny et al., *AI in
  Medicine*, 2026) — the reason the uncertainty band is labelled a sensitivity
  analysis rather than a confidence interval.

**Engineering references**
- `SYSTRAN/faster-whisper` (MIT) and `ggml-org/whisper.cpp` (MIT) — ASR route.
- openSMILE (commercially licensed) and Praat/parselmouth (GPL) — explicitly *not*
  used; the feature layer is original NumPy/SciPy so it can be redistributed.
- Dimensional affect checkpoint `audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim`
  (CC BY-NC-SA 4.0): research / non-commercial use. Commercial deployment needs a
  licence from audEERING; this constraint is surfaced in the Runtime view.

---

## 17. Known limitations, stated plainly

1. **No outcome validation.** Nothing here is linked to lane position, braking
   reaction, incident rate or any driving measure. The capacity block and the
   readiness score measure voice and voice-motor behaviour.
2. **Population bands are approximate.** `ref`/`floor` bands are literature-derived
   plausibility ranges, not fitted to a labelled fleet cohort. They exist only for
   the pre-baseline period and are capped at 92 %.
3. **Dimension weights are opinions.** 24/22/20/18/16 is a product judgement. It is
   displayed, versionable and stated in the report.
4. **Confidence is not a probability.** `coverage·√quality·agreement` is an evidence
   sufficiency index; it has no frequentist or Bayesian interpretation.
5. **The uncertainty band is a sensitivity analysis.** One SEM per feature, 95 %
   multiplier, capped at ±40 points. It is not calibrated and says so.
6. **The joint model is small-n.** Four to nine sessions gives a threshold equal to
   the largest leave-one-out value, resolution ≈ 1/(n+1), and no usable p-value. It
   is reported as "never seen before", not as significance.
7. **The timing split is model-based.** Wing–Kristofferson assumes self-paced
   responding; it has no published speech reliability study, so it is tagged and
   never enters the score.
8. **Rate tolerance is task-defined.** The 90 % rate / 70 % beats / 110 ms SD /
   35 ms·s⁻¹ drift rule is a definition chosen to make the task scoreable. A
   different protocol would give a different `r*`.
9. **One microphone, one distance.** A windscreen and fixed head position would
   materially improve SNR. The quality gate reports the consequence instead of
   pretending it does not exist.
10. **Content still leaks into timing features.** The fixed protocol mitigates it;
    it does not eliminate it.
11. **Perturbation is withheld rather than qualified.** Below HNR 10 dB or 35
    cycles there is no jitter/shimmer at all, which lowers stability-dimension
    coverage. That is intentional.
12. **Absolute CPP/CPPS values are engine-internal.** `CPP_SCALE = 6.0` is a local
    calibration; do not compare the numbers with another tool's output.
13. **Live status is display-only.** It never gates recording and never feeds a
    score; a wrong status costs the driver a sentence of coaching, not a
    measurement.
14. **The legacy conversational path scores differently** (per-turn merging,
    congruence caps at 71/64). Archived records that used it are not numerically
    comparable with structured ones.
15. **`fillerRate` and `lexicalPolarity` are stored but unscored**, and
    `burstRateSps` is deliberately outside `MEASUREMENTS` because it is a timing
    primitive, not a norm-referenced feature.

---

## 18. File reference map

| Path | Contains |
| --- | --- |
| `ai-engine/engine/config.py` | every tunable: sample rates, `TASKS`, `CAPACITY`, `RELIABILITY`, `PERTURBATION`, `LOMBARD`, `UTTERANCE`, `QUALITY_GATE`, `SESSION_GATE`, `DIMENSIONS`, `MEASUREMENTS`, `DIMENSION_MEASUREMENTS`, `TIERS`, `CONGRUENCE`, `LEXICON`, `FILLERS` |
| `ai-engine/engine/dsp.py` | VAD, segments, pitch, frame-level quality, cycle perturbation, CPP/CPPS, energy, quality audit, clean fraction, spectral, DDK, nuclei |
| `ai-engine/engine/analysis.py` | task-aware `analyze()` orchestration, pitch stats, pause/timing, syllable counting, lexical polarity, feature promotion, flags |
| `ai-engine/engine/capacity.py` | onset detection (band-limited), interval stats, synchrony, tolerance fit, peak/accuracy, reserve, fatigue slope, Wing–Kristofferson, channel probe, assembly |
| `ai-engine/engine/baseline.py` | robust baseline, SEM hierarchy, MDC, reliability, trend, drift, `compare()` |
| `ai-engine/engine/deviation.py` | group z, shrunk correlation, D², off-manifold split, LOO thresholds, contrasts, pattern decision |
| `ai-engine/engine/fusion.py` | measurement ratio semantics, dimension scoring, congruence, `session_verdict()` for the conversational path |
| `ai-engine/engine/assessment.py` | merge, Lombard, repeat consistency, replicate error, uncertainty, `assess_session()`, findings/limits/recommendations |
| `ai-engine/engine/adaptive.py` | gradients, posterior variance, tier entropy, utility, rollout, stopping |
| `ai-engine/engine/protocol.py` | `click_spec()`, deterministic conversational `Dialogue` |
| `ai-engine/engine/server.py` | endpoints, `LiveSession`, `TaskRecorder`, live quality, acceptance, finalise |
| `ai-engine/engine/ser.py` | dimensional affect instrument (A/D/V → [−1,1]) |
| `ai-engine/engine/asr.py` | transcript, word timings, confidence |
| `src/lib/audio.ts` | capture (DSP disabled), metronome scheduling, meter, TTS with watchdog |
| `src/lib/engine.ts` | HTTP/WS clients and event types |
| `src/lib/store.ts` | localStorage state, demo seeding/reset, baseline payload |
| `src/lib/demo-sessions.ts` | nine synthetic sessions for the demo profile |
| `src/views/Session.tsx` | protocol runner: prep window, count-in, per-beat cues, live status, retry/skip |
| `src/views/Report.tsx` | verdict, findings, dimension tables, capacity, joint pattern, planner, limits, actions |
| `src/views/Baseline.tsx` | calibration, baseline vector, ledger, drift |
| `src/views/Today.tsx` | daily verdict, baseline progress, engine panel, recent table |
| `src/views/History.tsx` | trend, all records, history deletion |
| `src/views/Runtime.tsx` | instrument status, resources, pipeline, licences |
| `src/types.ts` | the wire contract for everything above |
| `RESEARCH.md` | literature review, rejected options, re-verification record |
| `VOCAL_CAPACITY_RESEARCH.md` | capacity evidence review, protocol comparison, scoring maths, implementation addendum, references |

---

## 19. Reproduction checklist for another implementation

If the goal is to rebuild this feature set in another application while keeping
that application's own model, this is the minimum set of behaviours that must be
present for the numbers to mean the same thing.

1. **Task-aware elicitation.** One measurement family per task; fixed text for
   reading; fixed duration for paced and maximal tasks; a repeated sentence inside
   the same session.
2. **Engine-owned timing.** Click schedule computed once, in recording seconds,
   with an unscored count-in; playback scheduled on the audio clock.
3. **Click-safe onset detection.** Envelope band-limited below the click
   frequency for paced tasks; full bandwidth elsewhere; sequential beat matching.
4. **Feature registry with units, direction and reference.** No score may exist
   without one.
5. **Robust baseline with per-feature error.** Median/MAD, SEM from a stated
   hierarchy, MDC per feature, reliability weight.
6. **Indifference band.** Sub-MDC differences must score as unchanged.
7. **Coverage, not defaults.** Missing evidence lowers coverage and can veto a
   verdict.
8. **Corrections before scoring.** Noise-floor (Lombard) correction of level and
   pitch; level features personal-only.
9. **Two self-checks.** Repeat-phrase MDC comparison and loudness-response
   plausibility band.
10. **Separate observation from inference.** Label every finding.
11. **Primitives for anything unvalidated.** No composite index for capacity, no
    probability claim for confidence, no clinical claim for thresholds.
12. **Everything visible.** Weights, coverage, MDC, thresholds, slope sources and
    model tags belong in the report, not in a footnote.

---

## 17. Model transport as implemented

### 17.0 Where a model is actually needed

Seven of the ten tasks are measured without any model at all: the held vowel, the
four-step loudness ladder, the all-out repetition, the continuation and the post
reading are pure DSP (§5, §7). Only three task kinds need instruments — `passage`,
`repeat`, `loud` — and each needs exactly two things: a transcript string and three
affect numbers. Everything lexical, prosodic, capacity-related and scored is
computed from those locally.

That makes the transport a solved, replaceable detail, and the in-process models
already provide both instruments. Measured cost per complete check-in:

| Transport | Provider calls | Needs quota | Failure mode seen in practice |
|---|---|---|---|
| Local (`faster-whisper` + `wav2vec2`, in process) | **0** | no | none; 9 s one-time load, then ~0.3 s per task |
| Gemini batch | 3 (one per instrument task) | yes | `429` queues the task behind the 3/min budget |
| Gemini Live | 1 (one session, sliced per task) | yes | quota exhaustion drops the whole check-in's instruments |

The two paths the app offers are not the same problem:

- **The calibration protocol is deterministic.** Ten fixed tasks with known
  boundaries. Streaming buys nothing there — the transcript is only read after
  the take ends — so it uses the batch instruments, one request for each task
  that needs them, or the in-process models.
- **The conversational check-in is not.** Free-form speech, turn boundaries found
  by VAD, prompts that depend on the previous turn. This is where a Live session
  earns its place: one session spans the conversation, so the model keeps the
  thread between turns and each turn's transcript is ready as the turn closes.

So `live` selects the transport for the **conversation only**; the protocol never
opens a session whatever it is set to. `PROVIDERS.default` is `local`, which means
a fresh install needs no quota at all and the conversation is transcribed
in-process (~0.3 s per turn on the GPU). Selecting Gemini gives the conversation a
Live session (`gemini-3.8-live`, then the two configured backups) while the
protocol stays on the batch call.

Nothing about accuracy changes between the two: `faster-whisper small.en` is a
dedicated ASR and `audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim` is the
regression model the affect dimension was specified against (§6); the cloud
instruments answer the same two questions.

Verified: with `active=local` the full ten-task protocol scores 10/10 (86.0,
confidence 0.82, `pacing 90, activation 77, stability 83, prosody 92, affect 85`)
with the limiter reporting no calls at all; with `active=gemini, live=true` the
conversation opens one session on `gemini-3.8-live` and completes its turns; and
with a deliberately dead session the conversation still completes every turn from
the batch instruments (harness check).

### 17.1 The Live session (conversation)

This section records what the provider layer actually does, because it is the part
the rest of the document treats as an interchangeable input: the two instruments
(`asr`, `affect`) come from a provider; **every number in §5–§13 is computed
locally and is unaffected by which provider answers.**

### 17.1 One Live session per check-in

When the conversational check-in starts, one `BidiGenerateContent` session opens
and stays for the whole conversation. Consequences:

- the model hears every turn in order, so it keeps the thread of the conversation;
- a five-minute talk costs **one** provider call, not one per turn;
- each turn is measured by slicing the session's event log at a mark taken when
speech starts (`mark()` / `collect()` in `providers/live.py`), so the transcript
and affect for a turn describe only that turn.

Each turn closes with a ~1.2 s digital-silence tail (`close_utterance()`), because
the voice-activity detector can only end an utterance on audio. Audio is sent in
exact 100 ms chunks; a burst sent as one large frame is rejected by the endpoint
(`1007`). The ten-task protocol is explicitly excluded: `TaskRecorder` holds no
session at all.

### 17.1.1 The agent's voice

The conversation is the product; the measurement is what happens underneath it.
The same session that transcribes the driver also answers out loud:

- `serverContent.modelTurn.parts[].inlineData` (base64 PCM16 mono, 24 kHz) is
  forwarded to the renderer as `agent_audio` and queued on an `AudioContext` at
  24 kHz (`PcmPlayer` in `src/lib/audio.ts`). `outputTranscription` becomes
  `agent_text`, `interrupted` stops playback, `turnComplete` ends the turn.
- The system instruction is the conversational one (three stages, one question
  per turn, short spoken sentences, never read numbers aloud). When the driver
  has said enough the model gives the send-off and sets `reportAffect.complete`,
  which the renderer turns into "end and report" after the farewell finishes.
- While the agent speaks, the renderer stops sending microphone frames and the
  engine ignores any that arrive: the agent's own voice must never be measured
  as the driver's, and echo cancellation is deliberately off for the DSP.
- If a scored turn produces no agent audio within 3 s, the engine falls back to
  the scripted interviewer's prompt and the renderer speaks it with the browser's
  TTS. A stalled live session then costs voice quality, not the check-in.
- Scoring is untouched: each turn runs the same local analysis and the same
  `fusion.session_verdict`, and the report is identical in shape to the ten-task
  check-in.

### 17.2 Call budget: 3 per rolling minute

Every cloud call — Live session attempts and batch requests alike, retries
included — passes through one `RateLimiter` (`providers/ratelimit.py`,
`rateLimitCalls = 3`, `rateLimitWindowSec = 60`). Exceeding the key's ceiling is
what made earlier check-ins lose a transcript mid-protocol.

- The limiter blocks rather than failing, so the budget is never exceeded.
- A batch call waits at most `rateWaitSec` (20 s) for a slot; if the budget is
  busy the take is measured from the local instruments instead of stalling.
- A `429` is treated as spent quota, not as impatience: the call is not retried.

### 17.3 Model chain and fallback

The Live chain is the configured primary (`gemini-2.5-flash-native-audio-latest`
for the conversation — see §20.5 for why), then one or two explicit backups
(`liveFallbacks`, which include `gemini-3.8-live`), then — only if the chain is
still short — models ranked from the API's `bidiGenerateContent` list, capped by
`liveMaxAttempts = 3`. A failed attempt passes to the next model; a missing
instrument for one task falls through to that task's batch call. Listing the
models itself costs a call, so it is skipped when the chain is already full.

### 17.4 What Live cannot give

Word timings. `inputAudioTranscription.wordTimestamp` is rejected
(`1007 word_timestamp is not supported in BidiGenerateContent`) and final
transcriptions carry no offsets. Nothing in the pipeline reads per-word timings:
rate comes from syllable nuclei (§5.6), pauses from the DSP energy trace, fillers
from the transcript text. Live also has no `responseSchema`, so in instrument
mode affect arrives as a `reportAffect` function call. The conversation model
does **not** get that tool: given it, the model answers a turn with a function
call and no audio, so the driver hears silence. The engine measures affect from
the audio itself, and the conversation session runs with `tools: []`.

### 17.5 Verification status

| Check | Result |
|---|---|
| `bench/conversation_check.py` — eight-stage interview and conversation-mode scoring, local only | PASS 16/16: stages in order and stop at eight; 48.1 s across nine turns; three-session baseline; capacity `not_attempted`; repeat `unavailable`; nine stamps; median onset 1.6 s; masking caps green → amber (`masking_cap`) |
| `bench/math_audit.py` — arithmetic of every distinctive method | PASS 29/29 |
| `bench/ws_session_check.py` — socket held open, then eight answers and a verdict | PASS: 20 s idle with pings answered, self-close after the eighth answer, verdict over `/ws/session` (8 turns, 55.9 s, 87.6 green) |
| `bench/live_connection_check.py` — Gemini Live transport and reply | PASS both: greeting audio and text, session alive 20 s, no error frame. Earlier failures were the API key's `429` quota, since reset. |
| Local instruments through the running engine | PASS: a conversation turn returns the transcript ("Good morning. I slept about 6 hours…"), affect `arousal 0.249 / dominance 0.291 / valence 0.336`, a tested congruence state, and the DSP features. |
| `/ws/session` conversation, Gemini Live | PASS: greeting voiced (58 frames), driver audio transcribed, contextual reply ("It sounds like your sleep was a bit broken…") with no fallback prompt. Three-turn run reached the hours/breaks stage with `prompts=0`. |
| `bench/live_task_check.py` — one paced take, then `finish()` | Earlier: PASS (tail 682 ms). Re-run today: session opens but only `voiceActivity` arrives, `NO RESULT`. The app path finalises because the microphone never stops; the isolated bench does. Recorded rather than hidden. |
| `bench/live_conversation_check.py` — direct session, no continuous microphone | FAIL today: no transcript without continuous audio. Same speech through `/ws/session` succeeds, so the limitation is the bench's silence model, not the app. |
| `providers/live.py` slice test — one session, two tasks | PASS, separate transcript and affect per task, one call spent |
| `providers/ratelimit.py` | PASS, 3 immediate then a full-window wait; `try_acquire` refuses when spent |
| `bench/ws_flow.py` (local provider, warm models, `live=false`) | PASS, 10/10 tasks, score 86.0, confidence 0.82, all five dimensions, 0 cloud calls |
| `bench/protocol_check.py` / `capacity_check.py` / `innovation_check.py` / `baseline_check.py` | PASS (12/12, 16/16, PASS, PASS) |
| Full 10-task check-in over Live | not completed: the key's quota was exhausted mid-run (`429` / `1011`); the run degraded to local instruments and still produced a scored verdict |

---

## 20. The conversational check-in (primary path)

The conversation is the product. The ten-task protocol is the calibration and
deep-measurement path: it exists to build the personal baseline on comparable
evidence, and it stays available afterwards for a repeatable measurement. This
section describes the daily path as implemented in `engine/conversation.py`,
`engine/protocol.py` (`Dialogue`), `engine/providers/live.py`
(`CONVERSATION_INSTRUCTION`) and `src/views/Talk.tsx`.

### 20.1 Shape of the conversation

Three to five minutes, about eight exchanges, and **no question list**. The live
agent hears each answer, reacts to the specific thing that was said, and asks
its next question from that answer, so which topics come up depends on the
driver rather than on a fixed order. `config.CONVERSATION` owns the numbers
(duration ceiling, ideal turns, measurement gates); nothing in the engine tells
the model what to ask. When a turn draws no reply the engine sends a stage
direction ("the driver has just answered you"), never a question of its own.

`config.CONVERSATION_STAGES` is now only the plan of the deterministic
interviewer (`Dialogue`), used when no live model opened at all. Its order is
what that fallback asks, and what `bench/conversation_check.py` scores:

| # | Stage | What it elicits | Why it exists |
| --- | --- | --- | --- |
| 1 | `rapport` | pre-trip vehicle check | low-stakes first sample, unguarded delivery |
| 2 | `sleep` | last night, block or broken | longest natural answer; pitch range, rate, pauses |
| 3 | `hours` | time awake, last real break | sustained wakefulness degrades speech timing and frequency |
| 4 | `body` | headache, eyes, back | symptoms change the recommendation, not the acoustics |
| 5 | `fuel` | food, water, medication, caffeine | confounds for arousal and tremor; recorded, never scored |
| 6 | `load` | passengers, traffic, home | the turn where masking separates from venting |
| 7 | `demand` | highway legs, night finish, heat | turns a score into a dispatch decision |
| 8 | `wrap` | energy out of ten, anything else | final longer turn and the driver's own rating |

The live agent is instructed to work through these stages, to invite detail, to
wait through in-sentence pauses, to re-ask a one-word answer once, to probe
flat delivery over positive words, and to stop asking after the send-off. The
scripted `Dialogue` follows the same order so a fallback conversation produces
comparable turns; it only follows up when a measurement justified it (too
little speech, masking, hesitation), which keeps it reproducible.

### 20.2 Scoring a conversation

`assessment.assess_session(..., mode="conversation")` is the whole scoring path:

1. every answered turn is a *task*, so features merge across turns by weighted
   median (weight = speech seconds × quality), exactly as in §6.1 — a feature
   seen once in a good turn is not outvoted by a poor one;
2. the Lombard correction (§6.2) runs on the merged set;
3. dimensions are scored once, against the personal baseline, under the MDC
   indifference band (§9);
4. measurement error propagates into the same sensitivity band (§9.5);
5. the joint pattern layer runs if the driver has four sessions (§10).

What is deliberately **not** run, and reported as such rather than imputed:

| Component | Conversation | Reason |
| --- | --- | --- |
| Repeated-sentence check | `unavailable` | a conversation has no second reading of one fixed sentence |
| Capacity ladder | `not_attempted` | the paced ladder is a protocol task; nothing is inferred in its absence |
| Adaptive task planner | `not_applicable` | there are no protocol tasks to choose between |
| Within-session replicate SEM | `unavailable` | no repeated utterance; the baseline uses the other two levels of the hierarchy |

The conversation gate is its own: **≥ 4 answered turns, ≥ 45 s of speech,
weighted coverage ≥ 0.40**. Below that the verdict is `insufficient_evidence`
with the missing items named in words a dispatcher can act on ("2 more answered
turns", "8 s more speech").

### 20.3 The conversation layer

Four things exist only because the check-in is a conversation:

1. **Per-turn audit stamps** (`conversation.stamps`) — speech seconds, words,
   median pitch, level, pause share, response onset, congruence and its
   rationale for every answered turn. This is the audit surface; the report
   renders it as a table.
2. **Congruence consensus** (`conversation.congruence`) — the per-turn bimodal
   check of §9.10 aggregated: counts of `masking_suspected`, `cognitive_delay`,
   `normal_venting`, `congruent`, plus a dominant state and the rationale from
   the first turn that produced it. Computed locally from lexical polarity
   against measured pitch range, pause share, activation and latency; the model
   does not decide it.
3. **Response onset** (`conversation.latency`) — median, range and counts above
   1.2 s / 2.4 s. Kept out of the score on purpose: there is no published
   reference band for this protocol. It is reported with the caveat that it
   includes thinking time, and it is used only as decision context.
4. **Fatigue-signature agreement** (`conversation.signature`) — how many of six
   literature-reported features (`f0Median`, `f0SemitoneRange`,
   `articulationRateSps`, `hnrDb`, `shimmerPct`, `pauseRatio`) moved beyond
   their own MDC in the direction the literature reports. Three or more names a
   *pattern*; fewer is "mixed"; none is "no shift". It is not a score and not a
   probability, because single markers are inconsistent across studies (HNR even
   rises after deprivation in one sample).

`conversation.needs()` turns coverage arithmetic into a sentence the next
check-in can act on, and `Dialogue` uses it to nudge for a longer answer.

### 20.4 Two decision rules (they can only lower a tier)

| Rule | Condition | Effect |
| --- | --- | --- |
| Masking cap | dominant congruence `masking_suspected`, at least one turn | tier held at **Advisory**; `masking_cap` modifier |
| Hesitation cap | dominant `cognitive_delay` **and** (median onset ≥ 2.4 s or ≥ 2 delay turns) | tier raised to **Review**; `delay_cap` modifier |

The score is never changed by either rule, and neither can promote a tier. The
report prints the modifier and the congruence rationale, so a capped verdict
says why. This is the reference application's bimodal idea, implemented with
local measurements instead of a model's opinion.

### 20.5 The voice stack — what makes it sound like a conversation

Five implementation details decide whether the conversation is a person or a
script, and all five were wrong at some point before this audit:

1. **The model actually used.** `gemini-3.8-live` is the conversation primary:
it is the native audio-to-audio model, and its own turn detector is what makes
the exchange feel like a phone call. `gemini-2.5-flash-native-audio-latest`
stays in the fallback list, also with `thinkingBudget = 0`. The active model is
printed in the Talk header, so "is this really Gemini?" has an answer on screen.
2. **Automatic turn detection.** The conversation session sets no
`realtimeInputConfig` at all, so the model's own detector ends the turn on the
pause and starts answering while the driver's last word is still ringing. The
`activityStart`/`activityEnd` pair, sent with automatic detection disabled, is
what made an earlier build hear the driver, report `voiceActivity`, finalise
nothing, transcribe nothing and stay silent.
6. **Captions, not words.** The live caption arrives as arbitrary slices — often
a single word — so the renderer joins every delta into the turn's one bubble
(`joinSpeech` in `Talk.tsx`), adding a separator only where neither side
supplies whitespace. Without it the transcript read one word per line.
3. **An opening turn.** A Live model waits for the driver unless a turn is opened
for it. After setup the engine sends a `clientContent` text turn with
`turnComplete: true` ("the driver has just opened the app…"), which is what
produces the spoken greeting immediately instead of after the first answer.
4. **No tools.** The conversation session runs with `tools: []`; the affect
tool made the model reply with a function call and no speech.
5. **No reasoning in the voice.** The native-audio model gets
`thinkingConfig.thinkingBudget = 0`; without it, it narrates its own analysis
("**Initiating the check-in**…") into the spoken output.

The browser voice is only a fallback, and the UI now says so: the Talk header
shows the live model when one is speaking, and an amber notice names the reason
(`quota`, provider set to Local, or no model) when the scripted interviewer is
standing in. The fallback itself picks one English voice once, waits for the
browser's voice list, cancels the whole speech queue before speaking, and stops
if the live voice starts — the earlier male-then-female, repeating delivery came
from a second queued utterance using the system default voice.

### 20.5 Who does what

- **The model conducts.** It writes its own questions: it greets, names back
  what it heard, follows that thread, waits, and delivers the send-off. It never
  reads a score aloud and never says it is measuring. The engine supplies no
  question, so two drivers with different mornings do not get the same
  interview.
- **The engine judges.** Every number in the report comes from §5–§13.
- **The agent's voice is never measured.** The renderer stops sending frames
  while the agent speaks and the engine ignores any that arrive; echo
  cancellation stays off because the DSP needs the raw signal.
- **The renderer owns the ceiling.** Five minutes hard stop, and a 30 s grace
  after the eighth exchange for the agent's farewell.

### 20.6 Verification

`bench/conversation_check.py` (no cloud calls) — 16/16 PASS, and it scores the
*scripted fallback*: its eight stages run in order and stop after eight; nine turns produce 48.1 s of speech with real
features; a three-session baseline builds; the verdict runs in conversation
mode with merged measurements, no capacity, no repeat check; nine audit stamps;
median response onset 1.6 s with 6/9 turns at or above 1.2 s; congruence
consensus present; signature count present; evidence needs listed; **masking
caps a green verdict at amber with `masking_cap`**.

Not verified here: the Gemini Live instruction change end to end (the local
provider exercises the scripted interviewer), and by-ear playback of the agent's
voice.

## 21. Research added for the conversational path

- Krajewski & Kröger (2007), *Using prosodic and spectral characteristics for
  sleepiness detection* — prosodic + spectral features separate sleepy speech.
- SLEEP 2017 abstract 0185, *Speech as a reliable marker of alertness and
  performance impairment under acute sleep deprivation* — speech timing and
  frequency deteriorate after 23 h awake, peak around 31 h, tracking PVT and
  subjective sleepiness.
- *Changes in speech and voice characteristics following two and eight hours of
  acute sleep deprivation*, Indian Journal of Aerospace Medicine (2022) — F0,
  F0 range and silence time fall; shimmer and NNE rise; HNR and SNR fall.
- *Evaluating speech latencies during structured psychiatric interviews as an
  automated objective measure of psychomotor slowing*, Psychiatry Research
  (2024), n = 274, MADRS interviews — response latency between speakers is a
  usable objective timing measure.
- Frontiers in Digital Health (2026), scoping review of voice as a digital
  biomarker — fatigue is multi-feature and less discriminable than depression;
  this is why the signature is an agreement count, not a classifier.
- JMIR Formative Research (2026), *Okaya* conversational platform — the same
  feature families (pauses, rate, response latency, volume, pitch variability)
  in a conversational multimodal fatigue assessment.
- *The “Morning Voice”* (2020) — HNR can move in the opposite direction after
  deprivation in some speakers, which is why every comparison here is against
  the driver's own median, never a fixed direction.

*Document generated by reading the shipped source. Where a number appears here it
is copied from `config.py` or from the function that computes it; where a claim
is weaker than it sounds, the maturity register in §14 says so.*

