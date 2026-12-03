# Affective Voice Agent & Shift Readiness Platform: Detailed Features and Novelty Specification

**Document Scope:** Complete Engineering, Signal Processing, Clinical Protocol, and Functional Inventory  
**System Domain:** Pre-Shift Voice-Based Driver Well-Being and Occupational Fatigue Screening  
**Codebase Status:** All algorithms, thresholds, UI modules, and telemetry contracts below are verified directly against the implemented TypeScript frontend, Web Audio DSP engine, and Express/WebSocket gateway.

---

## 1. System Overview & Core Paradigm Shift

Commercial transit and fleet operators typically rely on two inadequate approaches to screen operators for fatigue, sleep deprivation, and acute stress before a shift:

1. **Self-Report Questionnaires / Tablets:** Drivers intentionally or unintentionally mark themselves as fine because flagging fatigue risks losing shift hours or income.
2. **In-Cab Computer Vision Cameras:** Reactive systems that detect eyelid closure only after the operator is already driving, while creating continuous video surveillance friction.

This platform introduces an **active, preventative 1-to-2-minute pre-shift conversational voice check-in** modeled after clinical affective computing research. Instead of asking direct diagnostic yes/no questions ("Are you tired?") or relying solely on what words are typed or transcribed, the system conducts a brief natural conversation while simultaneously extracting **involuntary vocal biomarkers** directly from the physical audio waveform.

### Model-Agnostic Architectural Design
Although the live reference prototype connects to `gemini-3.8-live` over a backend WebSocket proxy to achieve low-latency, full-duplex audio streaming with a single API key, the core intellectual property and signal processing logic do not depend on a single vendor model:

* **Client-Side DSP Independence:** Fundamental pitch ($F_0$), vocal jitter, amplitude shimmer, RMS decibels, spectral centroid, pitch semitone range, and pause ratio are computed mathematically in browser memory via Web Audio APIs before audio ever reaches a neural model.
* **Protocol & Fusion Independence:** The 3-stage conversational probing workflow, bimodal congruence rules, cognitive latency clock, and 7-day longitudinal baseline normalization are modular client/server layers that can sit above self-hosted audio-language models, Whisper + openSMILE pipelines, or fine-tuned occupational speech models without rewriting the application architecture.

---

## 2. Novel Engineering & Scientific Contributions

This section details every novel capability built into the system, the exact failure mode it solves, and the implemented parameters or mathematical formulations behind it.

### Novelty 1: Soft-Speech Preserving Studio Conditioning Chain & Anti-Aliased 16 kHz Decimation

**Problem Solved:** Standard browser `getUserMedia` defaults enable aggressive `noiseSuppression`, which treats quiet consonants, whispered endings, vocal trails, and soft breathing pauses as background noise and gates them out. Furthermore, browser audio contexts run at native hardware sample rates (typically 44.1 kHz or 48 kHz), and naive sample-dropping downsamplers introduce high-frequency aliasing that distorts formant clarity when sending 16 kHz PCM audio to speech models.

**Implemented Solution (`src/App.tsx`):**
1. **Deliberate WebRTC Constraint Tuning:** Microphone capture enables `echoCancellation: true`, `autoGainControl: true`, and `channelCount: 1`, while explicitly setting **`noiseSuppression: false`** so low-amplitude vocal phonemes and slow cadences remain intact.
2. **Five-Stage Hardware-Rate Web Audio DSP Graph:** Before frames touch either the biomarker analyzer or the network encoder, raw microphone input passes sequentially through five Web Audio nodes inside a native hardware-rate `AudioContext`:
   * **Stage A (Highpass Filter):** `BiquadFilterNode` at `85 Hz` (`Q = 0.7`) to remove HVAC rumble, desk thumps, and sub-bass breath pops without touching the human vocal fundamental band.
   * **Stage B (Consonant Clarity Peaking EQ):** `BiquadFilterNode` (`peaking`) centered at `2600 Hz` (`Q = 0.85`, `+3.5 dB` gain) specifically targeting unvoiced fricatives and plosives (`t`, `s`, `k`, `p`, `th`, `sh`) that disappear first in quiet or fatigued speech.
   * **Stage C (Anti-Aliasing Lowpass Filter):** `BiquadFilterNode` (`lowpass`) at `7600 Hz` cutting energy above the Nyquist frequency of the downstream `16,000 Hz` PCM transport (`Nyquist = 8,000 Hz`).
   * **Stage D (Dynamics Compressor):** `DynamicsCompressorNode` configured with `threshold = -34 dB`, `knee = 10 dB`, `ratio = 4.5:1`, `attack = 0.003 s` (3 ms), and `release = 0.12 s` (120 ms). This automatically lifts soft speakers into an intelligible dynamic window while preventing shout peaks from digital clipping.
   * **Stage E (Hot-Adjustable Pre-Amp Gain Stage):** Live `GainNode` defaulting to `2.0x` sensitivity (switchable mid-call across `1.0x Normal`, `2.0x Boosted`, and `3.0x Whisper`) applied via smooth parameter ramping (`setTargetAtTime(..., 0.04)`) without tearing down the audio graph or WebSocket connection.
3. **Anti-Aliased Window-Averaging Decimator (`resampleTo16k`):** Rather than dropping samples at integer strides, when `inputSampleRate / 16000 > 1`, each output sample averages all input samples spanning `[floor(i * ratio), floor((i + 1) * ratio))`. Energy is preserved at exact `1.0x` playback pitch and duration before encoding into little-endian 16-bit signed linear PCM (`Int16`) and base64 32 KB chunks.
4. **Slow-Cadence Debounced Voice Activity Detection:** Speech onset triggers at a sensitive `rms > 0.007`, paired with a `700 ms` silence hold timer so operators taking thoughtful mid-sentence pauses are not visually or turn-level cut off.

---

### Novelty 2: Zero-Mock Real-Time Client DSP Affective Biomarker Engine

**Problem Solved:** Relying solely on an LLM to "guess" acoustic metrics produces ungrounded estimates that fluctuate with prompt phrasing and cannot be audited independently. Our engine measures physical acoustic properties continuously on the client at approximately 28 to 30 frames per second (`requestAnimationFrame` gated at `35 ms`).

**Implemented Mathematical Pipeline (`src/lib/acousticProsody.ts`):**
The `AcousticProsodyAnalyzer` reads time-domain floats (`Float32Array`, `fftSize = 2048`) and frequency-domain magnitudes (`Uint8Array`, 1024 bins, `smoothingTimeConstant = 0.5`) from the post-conditioned `AnalyserNode`:

| Biomarker | Mathematical Formulation & Constraints | Clinical / Affective Interpretation |
| :--- | :--- | :--- |
| **RMS Energy & dB Intensity** | `rms = sqrt((1/N) * sum(x[i]^2))`; `rmsDb = max(-60, 20 * log10(rms + 1e-6))`; `energyNormalized = clamp((rmsDb + 60) / 55, 0, 1)` | Quantifies vocal projection and lethargy. Voiced activity gate set at `rms > 0.012`. |
| **Fundamental Pitch ($F_0$ Hz)** | Normalized autocorrelation across lags corresponding to `75 Hz` (`maxLag`) through `480 Hz` (`minLag`) with stride-2 inner loop for CPU efficiency; requires periodicity correlation `maxCorr >= 0.38`. | Captures vocal fold vibration rate cleanly without harmonic octave errors. |
| **Sub-Bin Parabolic Interpolation** | Fits a parabola across `(lag - 1, lag, lag + 1)` correlations (`alpha, beta, gamma`): `delta = (alpha - gamma) / (2 * (alpha - 2*beta + gamma) + 1e-6)` clamped to `|delta| < 1`; `F0 = sampleRate / (bestLag + delta)`. | Eliminates integer-lag quantization error, crucial for accurate micro-jitter measurement. |
| **Micro-Jitter & Pitch Stability** | Across 24-frame voiced buffer (`maxHistory = 24`): `jitter = min(1, mean(|F0[i] - F0[i-1]|) / (0.15 * meanF0))`; `pitchStability = 1 - jitter`. | Values of `jitter > 0.35` surface vocal fold tremor tied to acute anxiety, adrenaline, or physiological stress. |
| **Amplitude Shimmer** | Across 24-frame RMS history: `shimmer = min(1, mean(|rms[i] - rms[i-1]|) / (0.30 * meanRms))`. | Measures breathiness and unstable glottal closure under fatigue or emotional strain. |
| **Spectral Centroid (Hz) & Timbre** | `centroid = sum(k * binWidth * freqAmp[k]) / sum(freqAmp[k])` categorized into: `dark/somber` (`< 950 Hz`), `warm/balanced` (`< 1650 Hz`), `bright/tense` (`< 2400 Hz`), `sharp/strained` (`>= 2400 Hz`). | Separates relaxed warm resonance from strained vocal tract constriction in anger or panic. |
| **Physical Vocal Arousal Index** | `normF0 = clamp((F0 - 80)/280, 0, 1)`; `normCent = clamp((centroid - 600)/2200, 0, 1)`; `raw = 0.45 * energyNormalized + 0.35 * normF0 + 0.20 * normCent`; `physicalArousal = clamp((raw - 0.4) * 2.5, -1, +1)`. | Continuous physiological activation metric aligned to Russell's vertical arousal axis. |
| **DAIC-WOZ Pitch Span (Semitones)** | `pitchSemitoneRange = 12 * log2(maxF0 / minF0)` plus population standard deviation `pitchVariabilityHz` across the active voiced window. | Values `< 2.5 st` empirically flag flat affect / monotone prosody; healthy expressive speech spans `4.0` to `8.0 st`. |
| **DAIC-WOZ Pause Ratio** | Unvoiced fraction over rolling `maxVoiceHistory = 36` frames: `pauseRatio = silentFrames / totalFrames`. | Values `> 0.32` trigger elevated amber styling; `> 0.45` triggers high-fatigue cognitive lag alert. |

---

### Novelty 3: Hybrid DSP + Foundation Model Affective Fusion

**Problem Solved:** Pure end-to-end neural audio agents act as black boxes: they can hallucinate calm or anxious labels from text alone while ignoring actual microphone energy, or report inconsistent numeric prosody numbers between turns. Conversely, raw DSP metrics alone cannot interpret linguistic sarcasm, complaint context, or narrative coherence.

**Implemented Solution (`src/App.tsx`, `src/components/AffectiveBiomarkerStudio.tsx`, `server.ts`):**
1. **Hardware Ground-Truth Override:** Whenever the AI agent invokes its structured `reportEmotion` tool call, the client (`App.tsx`) overrides or anchors the DAIC markers with live physical DSP measurements: `pitchSemitoneRange`, `pitchVariabilityHz`, `pauseRatio`, current `f0Hz`, and `rmsDb` prefer `liveAcoustics` readings over model-estimated numbers whenever mic streaming is active.
2. **Weighted Arousal Blending:** Inside `AffectiveBiomarkerStudio.tsx`, the plotted Russell Circumplex Arousal coordinate fuses semantic/prosodic inference (`modelArousal`, weight `0.70`) with continuous physical waveform arousal (`livePhysicalArousal`, weight `0.30`), falling back cleanly to 100% DSP physical arousal prior to the first tool report.
3. **Multi-Space Representation (16 States + 3D VAD + Continuous Blends):** Every affective turn is mapped simultaneously into:
   * 16 discrete categorical states (`calm`, `happy`, `sad`, `angry`, `anxious`, `excited`, `neutral`, `amused`, `curious`, `frustrated`, `vulnerable`, `confident`, `confused`, `relieved`, `bored`, `awe`).
   * 3D Russell Circumplex coordinates: **Valence** `[-1.0, +1.0]`, **Arousal** `[-1.0, +1.0]`, and **Dominance / Control** `[-1.0, +1.0]`.
   * Hume-style continuous multi-emotion blends (`primaryBlend`, `secondaryBlend`, `tertiaryBlend`) parsed with normalized percentage bars.

---

### Novelty 4: Bimodal Congruence Engine (Dual False-Positive and False-Negative Elimination)

**Problem Solved:** Single-modality screening suffers from two costly failure modes in fleet operations:
* **False Negatives (Masking):** A sleep-deprived driver says "I'm fine, slept great, ready to drive" to avoid losing a shift. A transcript-only system reads positive words and wrongly clears an unsafe driver.
* **False Positives (Healthy Venting):** An alert, well-rested driver complains animatedly about morning traffic ("Highway traffic was unbelievable!"). A naive sentiment classifier flags negative complaint words and wrongly holds a safe driver off the road.

**Implemented Congruence Classifier (`server.ts`, `ShiftReadinessCard.tsx`):**
The system explicitly evaluates acoustic-semantic alignment across four diagnostic verdicts:

1. **`congruent` (Green / Nominal):** Spoken semantic content aligns with vocal modulation, steady energy, and normal response latency.
2. **`masking_suspected` (False-Negative Killer, Amber):** Triggered when positive or compliant phrases ("I am fine", "ready for duty") co-occur with compressed dynamic range (`pitchSemitoneRange < 2.5 st`), flat inflection, dragging cadence, or subdued vocal energy. Semantic positivity is overridden; the safety score drops to the Amber advisory tier with a 10-to-15-minute coffee/rest break recommendation.
3. **`normal_venting` (False-Positive Killer, Green):** Triggered when negative complaints (traffic, weather, depot congestion) co-occur with wide pitch excursion (`pitchSemitoneRange > 4.5 st`), strong RMS intensity, and brisk tempo. High physiological vitality confirms alertness; the driver is cleared Green despite negative phrasing.
4. **`cognitive_delay` (Safety Alert, Red):** Triggered when trailing off, vowel slurring, `pauseRatio > 0.45`, or severe cognitive response lag occurs. Escalates immediately to Red ("Supervisor Review Required" / route hold).

---

### Novelty 5: 7-Day Individual Longitudinal Vocal Calibration & Archetype Normalization

**Problem Solved:** Universal population thresholds discriminate against healthy neurodiversity and natural vocal variety. A naturally deep baritone driver with compact pitch spread or a softly spoken operator at `-42 dB` will be flagged daily if measured against a single global average pitch/volume cutoff.

**Implemented Longitudinal Model (`src/lib/driverBaselineDb.ts`):**
Instead of judging absolute values against a population mean, the platform maintains per-driver rolling baselines (`rta_driver_baselines_v3` in browser persistence for zero-backend prototyping) and computes **relative within-subject deltas**:

* **Pitch Deviation:** `deltaPitchPercent = Math.round(((currentF0 - baseline.avgPitchHz) / baseline.avgPitchHz) * 100)`
* **Loudness Deviation:** `deltaVolume = Math.round(currentRmsDb - baseline.avgVolumeDb)`
* **Response Latency Deviation:** `deltaLatencyMs = Math.round(measuredLatencyMs - baseline.avgLatencyMs)`

**Seeded Test Archetypes & Edge Cases:**
The database ships with five realistic operational profiles demonstrating how relative normalization adapts:
1. **`balanced` (Captain Ahmed, CA):** 7/7 days calibrated; `125 Hz`, `-30 dB`, `900 ms` latency. Nominal expressive modulation.
2. **`monotone_low` (Captain Vikram, CV):** 7/7 days calibrated; `105 Hz` (`stdDev 6`), `-32 dB`, `850 ms`. Deep, naturally flat delivery where personal baseline prevents constant false fatigue alerts.
3. **`soft_spoken` (Captain Priya, CP):** 7/7 days calibrated; `175 Hz`, `-42 dB`, `1000 ms`. Quiet natural speaking volume protected by the `2.0x` pre-amp booster and personal `-42 dB` baseline.
4. **`energetic_high` (Captain Salem, CS):** 7/7 days calibrated; `160 Hz`, `-24 dB`, `720 ms`. Rapid, loud speaker where dropping to merely average volume/pace represents a meaningful personal dip.
5. **`calibrating` (Captain Zayd, CZ):** `Day 1/7` onboarding state (`130 Hz`, `-33 dB`, `1100 ms`), illustrating progressive multi-day onboarding.

**Outlier Protection (`recalculateRollingBaseline`):**
Any daily session flagged `isOutlier: true` (for example, an acute migraine or seasonal cold) is filtered out before computing the trailing 7-session rolling mean (`pool.slice(-7)`), preventing one transient sick day from permanently skewing a healthy driver's reference profile. Operators can also append live check-ins (`logDailySession`) or simulate Day-1 onboarding resets (`resetDriverToDay1`) from the UI.

---

### Novelty 6: Adapted Clinical DAIC-WOZ ("Ellie") 3-Stage Protocol & Autonomous Turn Closure

**Problem Solved:** Unstructured chatbots wander into long conversations unsuitable for busy morning depot dispatches, while rigid form-readers provoke defensive rehearsed answers. Additionally, abruptly killing a WebSocket on tool completion cuts off the final spoken sentence mid-word.

**Implemented Conversational State Machine (`server.ts`, `src/App.tsx`):**
The system adapts USC ICT's DAIC-WOZ clinical virtual interviewer ("Ellie") into a concise 2-to-3-turn check-in (target 1 to 2 minutes, hard display cap 5 minutes):
1. **Stage 1 (Warm-Up & Low-Stakes Rapport, Turn 1):** Casual non-interrogative greeting (e.g., asking how the morning pre-trip vehicle check went) to capture an unguarded initial acoustic sample.
2. **Stage 2 (Open-Ended Affective & Sleep Probe, Turn 2):** Prompts a full descriptive sentence about sleep quality and morning energy to feed semitone span and pause-ratio analysis. If the driver gives a minimal one-word answer ("I'm fine"), the agent gently follows up without accusation.
3. **Stage 3 (Autonomous Clearance Send-Off & Graceful Dual-Stage Hang-Up):** When sufficient turns confirm readiness or flag risk, the model invokes `reportEmotion` with `isSessionComplete: true` alongside its farewell speech.
   * **Server Buffer Sync:** `server.ts` sets `pendingCallTermination = true`, emits `session-completed`, and waits for Gemini's `turnComplete` event plus `400 ms` (backed by a `3500 ms` fallback timer) before transmitting `call-ended` and closing the upstream session.
   * **Client Playback Drain Sync:** Upon `call-ended`, `src/App.tsx` inspects `outputAudioCtxRef.current.currentTime` vs `nextStartTimeRef.current` to compute exact remaining buffered audio duration (`delayMs = min(5000, max(300, round(remainingAudioSecs * 1000) + 150))`). Only after the spoken farewell finishes reaching the driver's ears does the app run `cleanupAll()`, set status to `"completed"`, and auto-open the Official Check-In Clearance Report.

---

### Novelty 7: Deterministic Cognitive Response Latency & Anti-Hallucination ASR Guardrails

**Implemented Latency Tracking (`src/App.tsx`):**
* Every time the agent emits text (`agent-text`), finishes speaking (`turn-complete`), or handles a barge-in (`interrupted`), `agentSpeechEndTimeRef` records the precise timestamp.
* When the user's audio frame next crosses the speech energy gate (`rms > 0.007`), `elapsedLatency = Date.now() - agentSpeechEndTimeRef.current` is captured (filtered within `[150 ms, 15000 ms]` to reject transient clicks and dead-mic inactivity) and streamed into the readiness differential engine.

**Anti-Hallucination English Dialect & Domain Locking (`server.ts`):**
* Speech-to-text models processing soft or accented utterances frequently hallucinate non-English characters when unconstrained. The gateway strictly locks `inputAudioTranscription.languageCodes` to English variants (`en-US`, `en-IN`, `en-GB`, `en-AU`) paired with a **66-term `customVocabulary`** array spanning operational terms (`ready for shift`, `captain`, `depot`, `bypass route`, `slept poorly`, `highway route`) and affective phrasing (`feeling normal`, `feeling exhausted`, `having a lot of free time`).

---

## 3. Complete Inventory of Implemented System Features

### 3.1 Full-Duplex Backend Gateway (`server.ts`)
* **HTTP & WebSocket Architecture:** Express server running on port `3000` with WebSocket upgrade routing on `/api/live?accent=...`, Vite middleware in development, static SPA serving in production, `/api/health` readiness endpoint, and document download routes.
* **Connection Resiliency:** 18-second handshake timeout race (`Promise.race`) and structured authentication vs socket error handling (detects HTTP/WS code `1008` key issues and surfaces actionable fallback guidance).
* **Real-Time Function Calling Loop:** Intercepts `reportEmotion` tool calls from `gemini-3.8-live` (voice `"Zephyr"`), clamps VAD scores (`[-1, +1]`), parses Hume blend strings via regex, computes fallback readiness tiers if omitted by the model, transmits enriched `"emotion"` packets to the client, and sends synchronous `sendToolResponse` acknowledgments back to Gemini so audio generation resumes smoothly.
* **Text & Hybrid Mode Support:** Handles `{ type: "text" }` payloads via `sendClientContent` (`turnComplete: true`) so every feature works identically even when microphone access is muted or blocked inside embedded browser iframes.

### 3.2 Shift Readiness & Baseline Cockpit (`ShiftReadinessCard.tsx`)
* **Driver Profile Switcher:** Instant dropdown switching among all five driver vocal archetypes with live calibration badge (`Calibrated (7d)` vs `Calibrating (Day X/7)`).
* **3-Tier Verdict Banner:** Color-coded safety status card (`FIT FOR SHIFT` Green, `FATIGUE ADVISORY` Amber, `SAFETY ALERT` Red) with numeric Safety Index (`10` to `100`) and specific dispatcher directive.
* **Data Sufficiency Meter:** Tracks conversational evidence depth across turns (`1 turn = 35%`, `2 turns = 70%`, `3+ turns = 100%`), requiring either 3+ turns or 2 clean Green turns before marking sufficiency complete.
* **Bimodal Alignment Inspector:** Displays congruence badge, explanatory reasoning comparing spoken words against physical acoustics, and explicit annotation of False-Positive or False-Negative prevention logic.
* **Personal Shift Delta Grid:** Three live tiles showing today's Pitch (`Hz` and `% delta`), Loudness (`dB` and `dB delta`), and Cognitive Latency (`s` and delay offset) against the selected driver's 7-day average, color-coded for advisory (`pitch < -20%`, `volume < -8 dB`, `latency > +800 ms`) and alert (`latency > +1500 ms`) thresholds.
* **7-Day Baseline DB Modal & Quick Clearance Modal:** Full reverse-chronological table of historical check-ins (Day #, score, tier pill, pitch, volume, latency), one-click **Log Session to 7-Day History**, and **Reset Baseline to Day 1** onboarding tester.

### 3.3 Affective Biomarkers Studio (`AffectiveBiomarkerStudio.tsx`)
* **Multimodal Affect Banner:** Displays active emotion theme across 16 emotional states, confidence percentage, contextual reasoning, and live Valence (`V`), Arousal (`A`), and Dominance (`D`) numeric pills.
* **Hume Continuous Blends Visualizer:** Animated horizontal progress bars displaying primary, secondary, and tertiary micro-emotion blend weights.
* **Interactive 2D Russell Circumplex Radar:** Square coordinate plane with crosshair axes, four neurophysiological quadrants (`Q1 EXUBERANT / JOY`, `Q2 TENSE / ANGRY`, `Q3 MELANCHOLY / SAD`, `Q4 SERENE / CALM`), and a spring-physics animated target pin plotted at `X = (valence + 1)/2 * 100%`, `Y = (1 - arousal)/2 * 100%`.
* **Physical Vocal DSP Biomarkers Lab:** Six live telemetry cards showing Fundamental Pitch ($F_0$ Hz) + Micro-Jitter Stability %, RMS Intensity (`dB`) progress meter, Spectral Brightness (`Hz` + timbre pill), DAIC Pitch Dynamic Range (`semitones` + `+/- Hz sigma` with flat/subdued/dynamic classification), DAIC Pause Ratio bar (`% Silent`), and Acoustic Physical Arousal gauge.
* **Vocal Emotion Trajectory:** Scrollable chronological audit trail of up to 20 recorded affective shifts during the session with VAD coordinate stamps and animated pulse marker on the active state.

### 3.4 Live Conversation Audit & Test Harness (`TranscriptView.tsx`)
* **Streaming Dialogue Stream:** Combines live interim and final user ASR transcriptions cleanly into unified bubbles alongside streaming agent responses.
* **Per-Turn Affective Metadata:** Stamps each completed driver turn with detected emotion, confidence %, pitch/energy cues, and congruence tag once `reportEmotion` resolves.
* **Live Turn Indicators:** Animated "You are speaking..." and "Agent is responding..." presence bubbles.
* **Six One-Click Edge-Case Test Prompts:** Built-in scenario buttons allowing evaluators to test every classification boundary over text+audio without acting:
  * `Alert & Ready (+Fit)`
  * `Normal Venting (Test False Pos)`
  * `Masking Suspected (Test False Neg)`
  * `Severe Fatigue (Amber/Red)`
  * `Cognitive Delay (Hesitation)`
  * `Soft/Normal Speech (Low Volume)`

### 3.5 Official Check-In Report Modal (`CheckInReportModal.tsx`)
* **Printable Dispatch Certificate:** Executive verdict banner displaying driver initials badge, role, vocal archetype, session duration, dialogue turns count, tier badge, and numeric `/100` readiness score.
* **Side-by-Side Audit Cards:** Displays the actionable dispatcher recommendation and departure clearance status alongside the Bimodal Congruence Audit and primary emotion confidence.
* **5-Metric Differential Breakdown:** Summarizes Acoustic Pitch vs Base, Vocal Energy vs Base, Cognitive Latency vs Base, DAIC Pitch Span (`Norm: 4-8 st`), and DAIC Pause Ratio (`Hesitation Index`).
* **Filterable Line-by-Line Transcript Table:** Filterable across `All`, `Driver Only`, and `AI Co-Pilot`, displaying timestamp, speech confidence badge, detected emotion pill, pitch (`Hz`), volume (`dB`), cue descriptors, and congruence reasoning for every turn.
* **Export & Archival Controls:** One-click **Copy Summary** (formatted plain-text clipboard report), **Print** (`window.print()`), and **Save to Driver History** (`logDailySession`).

### 3.6 Cockpit Shell, Visualizer & Calibration Guide (`App.tsx`, `VoiceOrb.tsx`, `EmotionsGuide.tsx`)
* **Animated `VoiceOrb`:** Multi-layered gradient sphere with dual pulsing aura rings and rotating dashed SVG waveform rings responding visually to `disconnected`, `connecting`, `error`, `Agent Speaking`, `Listening to you...`, and `Ready` states.
* **Layout & Comfort Controls:** `Focus View` (tabbed single-panel workspace) vs `Stacked` desktop toggle, persistent `Dark / Light` theme (`rta_app_theme`), standalone **New Tab** launcher to bypass iframe mic permission conflicts, collapsible **Audio & Dialect Tuning** drawer (`6` accent presets + `3` pre-amp gain stages), and graceful permission-dismissal banner.
* **Interactive `Voice Lab` Guide (`EmotionsGuide.tsx`):** Ten clickable reference cards covering Joy, Serenity, Curiosity, Awe, Frustration, Tension/Anxiety, Melancholy, Objective Neutral, DAIC Flat Affect (Masking), and DAIC Hesitation (Cognitive Delay), each annotated with VAD quadrant tags, acoustic cues, and clickable phrase prompts that auto-connect and run live inference.

---

## 4. End-to-End Data Contracts & Schemas

### 4.1 Core Client Telemetry Structures (`src/types.ts`)

* **`LiveAcousticSample`:** `{ f0Hz, pitchStability, jitter, rmsDb, energyNormalized, shimmer, spectralCentroidHz, spectralBrightness, physicalArousal, isVoiced, pitchSemitoneRange, pitchVariabilityHz, pauseRatio }`
* **`ShiftReadinessAssessment`:** `{ score, warningTier ("green"|"amber"|"red"), congruence ("congruent"|"masking_suspected"|"cognitive_delay"|"normal_venting"), congruenceExplanation, recommendation, measuredLatencyMs, deltaPitchPercent, deltaVolumePercent, sustainedTurnsEvaluated, daicMarkers }`
* **`DriverBaseline`:** `{ driverId, driverName, driverRole, avatarInitials, calibrationDays, isCalibrated, avgPitchHz, pitchStdDev, avgVolumeDb, avgLatencyMs, historyScores, recentSessions, vocalArchetype, archetypeDescription }`
* **`EmotionData`:** `{ id, emotion (16-enum), confidence, reasoning, timestamp, vad { valence, arousal, dominance }, blends [{ name, score }], acoustics { pitchCategory, energyCategory, timbreCategory, tempoCategory }, readiness }`

### 4.2 WebSocket Gateway Protocol (`/api/live`)

| Direction | Message `type` | Purpose & Payload Behavior |
| :--- | :--- | :--- |
| Client -> Server | `audio` | Base64-encoded `16,000 Hz` mono 16-bit little-endian PCM frames forwarded to `sendRealtimeInput`. |
| Client -> Server | `text` | Manual/test prompt routed via `sendClientContent` (`turnComplete: true`) for audio+emotion output. |
| Client -> Server | `end-call` / `disconnect` | Explicit hang-up; closes upstream session and triggers `call-ended`. |
| Server -> Client | `status` | Connection lifecycle (`connecting`, `connected`, `error` with `auth` vs `connection` categorization). |
| Server -> Client | `audio` | Base64 `24,000 Hz` mono 16-bit PCM synthesis chunks scheduled into browser jitter buffer (`0.04 s`). |
| Server -> Client | `user-text` / `agent-text` | Live ASR interim/final driver transcriptions and model text output streams. |
| Server -> Client | `emotion` | Enriched affect object (`emotion`, `vad`, `blends`, `acoustics`, `readiness`, `isSessionComplete`). |
| Server -> Client | `interrupted` | Signals immediate client buffer flush (`stopAllPlayback()`) on user barge-in and resets latency clock. |
| Server -> Client | `turn-complete` | Ends speaking state, stamps `agentSpeechEndTimeRef`, and triggers farewell hang-up timer if complete. |
| Server -> Client | `session-completed` / `call-ended` | Orchestrates clean audio drain and opens `CheckInReportModal`. |

---

## 5. Verified Architectural Scope & Planned Future Extensions

To maintain strict engineering transparency, the boundary between currently implemented code and future deployment milestones is documented explicitly below:

| Capability Area | Currently Implemented in Codebase | Planned Production & Research Extensions |
| :--- | :--- | :--- |
| **Speech & Reasoning Engine** | Single-key reference integration via `gemini-3.8-live` (`Zephyr` voice, WebSocket proxy, `reportEmotion` tool). | Pluggable model adapter supporting self-hosted open-weights models (e.g., Whisper + Qwen-Audio/openSMILE or fine-tuned domain SLMs) without UI/DSP rewrites. |
| **Acoustic Processing** | 5-node Web Audio conditioning chain, 16k window-averaging decimator, 30fps `ScriptProcessorNode` + `AnalyserNode` DSP. | Migration from deprecated `ScriptProcessorNode` to a dedicated off-main-thread `AudioWorklet` processor for zero-jank embedded kiosk hardware. |
| **Baseline Storage & Fleet Scale** | Browser `localStorage` (`rta_driver_baselines_v3`) seeded with 5 driver archetypes and `isOutlier` filtering. | Server-side fleet database (PostgreSQL + encrypted biometric profiles) synced across depot kiosks or driver mobile devices with supervisor dispatch dashboards. |
| **Validation & Dataset Grounding** | Threshold heuristics aligned to DAIC-WOZ/COVAREP literature (`< 2.5 st` flat affect, `> 0.45` pause ratio, `70/30` arousal blend) and 6 synthetic test cases. | Empirical field studies collecting real shift-driver sleep/fatigue labels (Karolinska Sleepiness Scale / actigraphy) to calibrate cohort thresholds and fine-tune acoustic classifiers. |
