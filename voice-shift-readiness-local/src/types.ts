/** Shared contract with the Python engine (schema v4). */

export type Tier = "green" | "amber" | "red" | "none";
export type CongruenceStatus = "congruent" | "masking_suspected" | "cognitive_delay" | "normal_venting";
export type TaskKind = "vowel" | "pataka" | "passage" | "repeat" | "loud" | "ramp" | "continuation";

export interface ClickSpec {
  firstSec: number;
  intervalSec: number;
  count: number;
  /** Unscored beats at the same tempo before the first scored beat. */
  countIn?: number;
  rate?: number;
}

export interface Measurement {
  key: string;
  label: string;
  unit: string;
  present: boolean;
  weight: number;
  value?: number | null;
  ratio?: number;
  z?: number | null;
  basis?: "personal" | "population";
  reference?: number | number[] | null;
  better?: "+" | "-" | "0";
  delta?: number | null;
  mdc?: number | null;
  changed?: boolean | null;
  sem?: number | null;
  needsBaseline?: boolean;
}

export interface Dimension {
  key: string;
  label: string;
  note: string;
  weight: number;
  score: number | null;
  coverage: number;
  confidence?: number;
  needsBaseline?: number;
  measurements?: Measurement[];
}

export interface Congruence {
  status: CongruenceStatus;
  confidence: number;
  lexicalValence: number;
  acousticActivation: number;
  rangeRatio: number | null;
  rationale: string;
}

export interface Quality {
  snrDb: number;
  noiseFloorDb: number;
  clippingPct: number;
  coverage: number;
  levelSpreadDb: number;
  score: number;
  issues: string[];
  cleanFraction?: number;
  cleanWindows?: number;
  totalWindows?: number;
}

export interface AcousticProfile {
  task?: string;
  kind?: string;
  durationSec: number;
  speechSec: number;
  segments: [number, number][];
  transcript: {
    text: string;
    /** Timings are null for the Live transport: the API rejects word timestamps. */
    words: { w: string; start: number | null; end: number | null; p: number | null }[];
    confidence: number;
    engine: string;
    device?: string;
    latencyMs: number;
  } | null;
  affect: { arousal: number; dominance: number; valence: number; source: string; latencyMs: number } | null;
  acoustic: {
    f0: { f0Median: number; f0P05: number; f0P95: number; f0SemitoneRange: number; f0StdSemitones: number; f0SlopeStPerSec: number; voicedRatio: number };
    voiceQuality: { jitterPct?: number | null; shimmerPct?: number | null; hnrDb: number; cppDb: number; cppsDb?: number; cppsLevelNorm?: number; cppsSdDb?: number };
    perturbation?: { jitterPct: number | null; shimmerPct: number | null; ppq5Pct?: number | null; apq5Pct?: number | null; cycles: number; reliable: boolean; reason?: string };
    coordination?: { vtcEntropy: number; vtcSpread: number; vtcDims?: number };
    modulation?: { stmProsodyRatio: number; stmSlopeHz?: number; stmRates?: Record<string, number>; stmFrames?: number };
    ddk?: { ddkRateSps: number; ddkRegularityCv: number; ddkPeaks: number; ddkMeanIntervalMs?: number };
    spectral: { centroidHz: number; rolloffHz: number; flatness: number; lowHighRatioDb: number; fluxMean: number; mfccMean: number[]; mfccStd: number[] };
    energy: { energyMeanDb: number; energyP95Db: number; energyP05Db: number; energyDynamicRangeDb: number };
    timing: {
      speechRateSps: number; articulationRateSps: number; pauseRatio: number; pauseCount: number;
      meanPauseMs: number; longestPauseMs: number; voicedSegments: number; meanVoicedSegSec: number;
      speechSpanSec: number; onsetLatencyMs: number | null; syllables: number; rateSource: string;
    };
    quality: Quality;
  };
  features: Record<string, number>;
  lexical: { score: number; hits: string[]; negated: string[] };
  flags: string[];
  timings: { dspMs: number; affectMs: number; asrMs: number; totalMs: number };
  engineVersion: string;
}

/** Legacy conversational turn assessment (kept for archived sessions). */
export interface Assessment {
  dimensions: Dimension[];
  congruence: Congruence;
  flags: string[];
  qualityScore: number;
  vad: { arousal: number; dominance: number; valence: number } | null;
  timings: AcousticProfile["timings"];
}

export interface Recommendation {
  action: string;
  label: string;
  detail: string;
}

export interface Uncertainty {
  halfWidth: number | null;
  low?: number;
  high?: number;
  semPoints?: number;
  method: string;
  calibrated: boolean;
  contributors?: number;
  basis?: string;
}

export interface LombardCorrection {
  applied: boolean;
  reason?: string;
  noiseFloorDb: number | null;
  levelCorrectionDb: number;
  f0CorrectionSt: number;
  f0CorrectionHz?: number;
  slope: number | null;
  source: "measured" | "prior" | "none";
  referenceFloorDb?: number;
  referenceSource?: string;
}

export interface RepeatPair {
  key: string;
  label: string;
  unit: string;
  first: number;
  second: number;
  delta: number;
  mdc: number;
  exceeded: boolean;
  core: boolean;
}

export interface RepeatConsistency {
  status: "stable" | "borderline" | "unstable" | "unavailable";
  pairs: RepeatPair[];
  index: number | null;
  note: string;
  exceeded?: number;
  of?: number;
}

export interface DeviationFeatureZ {
  key: string;
  z: number;
  readinessZ: number;
}

export interface DeviationGroup {
  key: string;
  label?: string;
  z: number;
  measurements: number;
  moved: number;
  agreement: number;
  direction: "better" | "worse" | "flat";
  contested: boolean;
  features: DeviationFeatureZ[];
}

export interface DeviationContrast {
  key: string;
  label: string;
  t: number;
  z: number;
  sd: number;
  moved: number;
  measurements: number;
  movedFraction: number;
  agreement: number;
  direction: string;
  contested: boolean;
}

export interface DeviationContribution {
  key: string;
  label: string;
  contribution: number;
  share: number;
  z: number;
}

/** Joint (multivariate) personal-deviation result. Additive to the verdict. */
export interface DeviationResult {
  status: string;
  pattern: string;
  summary: string;
  d2?: number;
  df?: number;
  threshold?: number;
  exceed?: boolean;
  chi2Reference?: number;
  chi2ReferenceExceed?: boolean;
  pChi2?: number;
  pEmpirical?: number | null;
  resolution?: number;
  thresholdKind?: string;
  calibrated?: boolean;
  sessions?: number;
  offManifold?: number;
  offShare?: number;
  offExceed?: boolean;
  modes?: number;
  maxAbsZ?: number;
  subThreshold?: boolean;
  contributions?: DeviationContribution[];
  contrasts?: DeviationContrast[];
  conjunctions?: { key: string; label: string; moved: number; measurements: number; movedFraction: number; direction: string; meanZ: number }[];
  contested?: string[];
  groups?: DeviationGroup[];
}

export interface AdaptiveCandidate {
  taskId: string;
  kind: string;
  title: string;
  costSeconds: number;
  entropyAfter: number;
  entropyReduction: number;
  utility: number;
  coverageAfter: number;
  newMeasurements: string[];
}

/** Expected-information-gain protocol planner. Advisory, not a gate. */
export interface AdaptivePlan {
  status: string;
  stop: boolean;
  entropy: number | null;
  targetEntropy?: number;
  minUtility?: number;
  coverage?: number;
  score?: number;
  scoreSd?: number;
  tierProbabilities?: Record<string, number>;
  next?: AdaptiveCandidate | { taskId: string; kind: string; title: string; utility: number | null };
  candidates?: AdaptiveCandidate[];
  plan?: { taskId: string; kind: string; title: string; entropyAfter: number; coverageAfter: number }[];
  summary: string;
}

export interface Finding {
  kind: "observed" | "correction" | "reliability" | "limitation" | "interpretation";
  text: string;
  key?: string | null;
  tone: "ok" | "note" | "watch";
}

export interface TaskSummary {
  taskId: string;
  kind: string;
  speechSec: number;
  quality: number;
}

/** One answered turn in a conversation, audited from measurements only. */
export interface ConversationStamp {
  index: number;
  speechSec: number;
  quality: number;
  f0Median: number | null;
  energyMeanDb: number | null;
  pauseRatio: number | null;
  f0SemitoneRange: number | null;
  onsetLatencyMs: number | null;
  congruence: string;
  congruenceConfidence: number | null;
  rationale: string;
  lexicalValence: number | null;
  words: number;
  flags: string[];
}

/** The conversation-specific layer: congruence, latency, signature, needs. */
export interface ConversationBlock {
  mode: string;
  turns: number;
  idealTurns: number;
  targetSeconds: number;
  maxSeconds: number;
  stamps: ConversationStamp[];
  congruence: {
    dominant: string;
    counts: Record<string, number>;
    turns: number;
    testedTurns: number;
    maskingTurns: number;
    delayTurns: number;
    ventingTurns: number;
    explanation: string;
    note: string;
  };
  latency: {
    available: boolean;
    n: number;
    medianMs?: number;
    status?: string;
    slowTurns?: number;
    summary: string;
    caveat?: string;
  };
  signature: {
    status: string;
    agreed: number;
    available: number;
    of: number;
    summary: string;
    features: { key: string; available: boolean; agrees?: boolean; delta?: number; mdc?: number }[];
  };
  needs: string[];
}

export interface Verdict {
  status: "assessed" | "insufficient_evidence";
  score: number | null;
  tier: { tier: Tier; label: string; colour: string; summary: string };
  confidence: number;
  confidenceKind?: "heuristic" | "empirical";
  coverage: number;
  quality: number;
  agreement: number;
  dispersion: number;
  dimensions: Dimension[];
  speechSeconds: number;
  turns?: number;
  taskCount?: number;
  tasks?: TaskSummary[];
  insufficient: string[];
  modifiers?: string[];
  flags: string[];
  baselineBasis: "personal" | "population";
  baselineSessions?: number;
  recommendations: Recommendation[];
  farewell?: string;
  turnCount?: number;
  uncertainty?: Uncertainty;
  uncertainTier?: boolean;
  lombard?: LombardCorrection | null;
  repeat?: RepeatConsistency | null;
  deviation?: DeviationResult | null;
  adaptive?: AdaptivePlan | null;
  findings?: Finding[];
  features?: Record<string, number>;
  rawFeatures?: Record<string, number>;
  limits?: string[];
  protocol?: { completed: number; total: number; attempts: Record<string, number> };
  capacity?: CapacityResult | null;
  mode?: "protocol" | "conversation";
  conversation?: ConversationBlock;
  congruence?: ConversationBlock["congruence"];
  latency?: ConversationBlock["latency"];
  signature?: ConversationBlock["signature"];
  needs?: string[];
  errorModel?: { status: string; sem: Record<string, number>; pairs?: number; note: string } | null;
}

/** One rung of the paced demand ladder. */
export interface CapacityStep {
  index: number;
  rate: number;
  achievedRate: number | null;
  ratio?: number;
  keptUpFraction: number;
  asynchronyMs?: number | null;
  asynchronySdMs?: number | null;
  driftMsPerS?: number | null;
  syllables: number;
  success: boolean;
  status: string;
}

/**
 * Vocal capacity block. Every field here is a primitive: no composite index is
 * computed because there is no validation data to weight one defensibly.
 */
export interface CapacityResult {
  status: string;
  summary: string;
  steps?: CapacityStep[];
  tolerance?: {
    status: string;
    rStar: number | null;
    ci: [number, number] | null;
    method: string;
    censored: "high" | "low" | null;
    stepGap?: number;
    note: string;
  };
  peak?: { rateSps: number | null; sdMs: number | null; accuracyIndex: number | null; syllables: number };
  reserve?: { ratio: number | null };
  fatigue?: { status: string; slopePer100: number | null; n: number; note: string };
  continuation?: {
    rateSps: number | null;
    status: string;
    sigmaTMs: number | null;
    sigmaMMs: number | null;
    rho1: number | null;
    clockShare: number | null;
    n?: number;
    note: string;
  };
  load?: { cppsDeltaDb: number | null };
  channel?: { status: string; gainDb: number | null; f0ShiftSt?: number | null; band?: number[]; note: string };
  evidence?: Record<string, string>;
  elapsedSpeechSec?: number;
}

/** Conversational prompt (legacy dialogue path). */
export interface Prompt {
  text: string;
  stage: string;
  stageLabel?: string;
  note: string;
  index: number;
  stageIndex?: number;
  stagesTotal?: number;
  needs?: string[];
}

/** Protocol task descriptor sent by the engine. */
export interface ProtocolTask {
  id: string;
  kind: TaskKind;
  ordinal: number;
  title: string;
  instruction: string;
  hint: string;
  /** Short spoken version of the instruction, played before recording starts. */
  spoken?: string | null;
  text: string | null;
  targetSec: number;
  acceptSec: [number, number];
  minSec: number;
  fixedSec?: number | null;
  clicks?: ClickSpec | null;
}

export interface CaptureState {
  taskId: string | null;
  speechMs: number;
  levelDb: number;
  /** Running estimate of the driver's own speech level, for display only. */
  voiceDb?: number | null;
  noiseDb: number;
  snrDb: number;
  clipPct: number;
  status: "waiting" | "good" | "quiet" | "noisy" | "clipping";
  state: string;
}

export interface TaskProgress {
  completed: number;
  total: number;
  speechSec: number;
  missing: string[];
}

export interface EngineModelStatus {
  id: string;
  kind: string;
  license: string;
  latent?: string;
  ready: boolean;
  device: string;
  dtype?: string;
  computeType?: string;
  loadMs: number;
  lastLatencyMs: number;
  error: string | null;
}

export interface EngineStatus {
  engine: { name: string; version: string; schema: number; python: string };
  boot: { state: string; startedAt: number | null; finishedAt: number | null; error: string | null };
  models: EngineModelStatus[];
  resources: {
    ram?: { totalMb: number; usedMb: number; processMb: number };
    gpu?: { name: string | null; totalMb?: number; freeMb?: number; allocatedMb?: number; reservedMb?: number; peakAllocatedMb?: number };
  };
  audio: { sampleRate: number; frameMs: number };
}

export interface BaselineFeatureStat {
  median: number | null;
  mad: number | null;
  n: number;
  sem?: number;
  mdc?: number;
  spread?: number;
  reliability?: number;
  semSource?: "empirical" | "prior";
}

export interface BaselineStats {
  usable: number;
  sessions: number;
  target: number;
  calibrated: boolean;
  minUsable: number;
  excludedQuality?: number;
  qualityThreshold?: number;
  features: Record<string, BaselineFeatureStat>;
  trend?: Record<string, { perSession: number; perSessionSem: number; sessions: number }>;
  drift: Record<string, number> | null;
  reliabilityModel?: { mdcZ: number; empiricalFrom: number };
}

export interface Driver {
  id: string;
  name: string;
  role: string;
  initials: string;
  createdAt: number;
  /** Built-in profile whose history was generated from synthetic audio. */
  demo?: boolean;
}

export interface StoredSession {
  id: string;
  driverId: string;
  at: number;
  excluded: boolean;
  score: number | null;
  tier: Tier;
  confidence: number;
  coverage: number;
  quality?: number;
  durationSec: number;
  turns: number;
  features: Record<string, number>;
  verdict: Verdict;
  transcript: { sender: "driver" | "agent"; text: string; at: number; assessment?: Assessment }[];
  /** Per-feature measurement error from the within-session repeat, if it ran. */
  replicateSem?: Record<string, number> | null;
  /**
   * Shipped with the demo profile as baseline evidence only. Seeded sessions
   * never appear in history or as a result: a score that came with the app is
   * not a measurement of anybody.
   */
  seed?: boolean;
}

// ---------------------------------------------------------------- providers
export interface ProviderCatalogueEntry {
  label: string;
  cloud: boolean;
  description: string;
  fields: string[];
}

export interface GeminiProviderSettings {
  model: string;
  baseUrl: string;
  apiVersion: string;
  timeoutSec: number;
  stream: boolean;
  maxRetries: number;
  preferredModels: string[];
  params: Record<string, unknown>;
  headers: Record<string, string>;
  live: boolean;
  liveModel: string;
  liveTimeoutSec: number;
  liveConnectTimeoutSec: number;
  liveSilenceMs: number;
  liveLanguages: string[];
  liveVocabulary: string[];
  /** The key itself is never sent to the browser, only its presence and origin. */
  apiKeySet: boolean;
  apiKeySource: "env" | "settings" | "none";
}

export interface ProvidersState {
  active: "gemini" | "local";
  providers: Record<string, ProviderCatalogueEntry>;
  gemini: GeminiProviderSettings;
  local: { affectModel: string; asrModel: string; device: string };
  status?: {
    active: string;
    label: string;
    model: string;
    ready: boolean;
    detail: string;
    error?: string | null;
    cloud: boolean;
    live?: boolean;
    rate?: {
      limit: number;
      windowSec: number;
      used: number;
      remaining: number;
      resetInSec: number;
    };
  };
}

export interface ProviderTestResult {
  provider?: string;
  ok: boolean;
  message: string;
  latencyMs?: number;
  model?: string;
  models?: number;
  usable?: number;
}
