export type EmotionType = 
  | "calm" 
  | "happy" 
  | "sad" 
  | "angry" 
  | "anxious" 
  | "excited" 
  | "neutral"
  | "amused"
  | "curious"
  | "frustrated"
  | "vulnerable"
  | "confident"
  | "confused"
  | "relieved"
  | "bored"
  | "awe";

export type ShiftWarningTier = "green" | "amber" | "red";

export type CongruenceStatus = 
  | "congruent" 
  | "masking_suspected" 
  | "cognitive_delay" 
  | "normal_venting";

export interface DaicAcousticMarkers {
  pitchSemitoneRange: number; // Dynamic vocal pitch range in semitones (flat affect < 2.5 st)
  pitchVariabilityHz: number; // Standard deviation of F0 in Hz
  pauseRatio: number; // Fraction of turn spent in pauses/silence (0.0 to 1.0)
  speechRateSps?: number; // Syllables or speech tokens per second
  jitterEstimatePercent?: number; // Micro-perturbation in fundamental period
  shimmerEstimateDb?: number; // Amplitude perturbation
}

export interface ShiftReadinessAssessment {
  score: number; // 0 to 100
  warningTier: ShiftWarningTier;
  congruence: CongruenceStatus;
  congruenceExplanation: string;
  recommendation: string;
  measuredLatencyMs?: number;
  deltaPitchPercent?: number; // Relative change vs personal 7-day baseline
  deltaVolumePercent?: number;
  sustainedTurnsEvaluated: number;
  daicMarkers?: DaicAcousticMarkers;
}

export interface DailyCheckInRecord {
  sessionId: string;
  dayNumber: number; // 1 to 7+
  date: string; // ISO date or formatted
  readinessScore: number;
  warningTier: ShiftWarningTier;
  primaryEmotion: EmotionType;
  congruence: CongruenceStatus;
  pitchHz: number;
  volumeDb: number;
  latencyMs: number;
  durationSeconds: number;
  notes?: string;
  isOutlier?: boolean; // Flagged if driver was sick or anomalous during calibration
}

export interface DriverBaseline {
  driverId: string;
  driverName: string;
  driverRole: string; // e.g. "Senior Taxi Pilot", "Airport Shuttle Driver", "Bus Fleet Captain"
  avatarInitials: string;
  calibrationDays: number; // 1 to 7
  isCalibrated: boolean;
  avgPitchHz: number;
  pitchStdDev?: number;
  avgVolumeDb: number;
  avgLatencyMs: number;
  historyScores: number[];
  recentSessions: DailyCheckInRecord[];
  vocalArchetype: "balanced" | "monotone_low" | "soft_spoken" | "energetic_high" | "calibrating";
  archetypeDescription: string;
}

export interface EmotionBlend {
  name: string;
  score: number; // 0.0 to 1.0
}

export interface RussellCircumplexVAD {
  valence: number; // -1.0 (unpleasant/distressed) to +1.0 (pleasant/euphoric)
  arousal: number; // -1.0 (subdued/sleepy) to +1.0 (activated/hyper-energized)
  dominance: number; // -1.0 (submissive/vulnerable) to +1.0 (commanding/assertive)
}

export interface AcousticBiomarkersSummary {
  pitchCategory: "high" | "normal" | "low" | "unstable";
  energyCategory: "loud" | "moderate" | "quiet";
  timbreCategory: "bright/tense" | "warm/relaxed" | "dark/somber";
  tempoCategory: "rapid" | "moderate" | "slow";
  estimatedF0Hz?: number;
  rmsDb?: number;
}

export interface EmotionData {
  id?: string;
  emotion: EmotionType;
  confidence: number;
  reasoning: string;
  timestamp: string;
  vad?: RussellCircumplexVAD;
  blends?: EmotionBlend[];
  acoustics?: AcousticBiomarkersSummary;
  readiness?: ShiftReadinessAssessment;
}

export interface TranscriptLine {
  id: string;
  sender: "user" | "agent";
  text: string;
  transliteration?: string;
  translation?: string;
  detectedLanguage?: string;
  timestamp: string;
  emotion?: EmotionType;
  confidence?: number;
  pitchCue?: "high" | "normal" | "low" | "unstable";
  energyCue?: "loud" | "moderate" | "quiet";
  timbreCue?: string;
  tempoCue?: "rapid" | "moderate" | "slow";
  f0Hz?: number;
  rmsDb?: number;
  warningTier?: ShiftWarningTier;
  congruence?: CongruenceStatus;
  reasoning?: string;
  vad?: RussellCircumplexVAD;
  daicMarkers?: DaicAcousticMarkers;
}

export interface CheckInReportData {
  sessionId: string;
  timestamp: string;
  driverId: string;
  driverName: string;
  driverRole: string;
  durationSeconds: number;
  turnsCount: number;
  finalScore: number;
  finalWarningTier: ShiftWarningTier;
  finalCongruence: CongruenceStatus;
  primaryEmotion: EmotionType;
  directiveRecommendation: string;
  congruenceExplanation: string;
  deltaPitchPercent: number;
  deltaVolumePercent: number;
  deltaLatencyMs: number;
  averageF0Hz: number;
  averageVolumeDb: number;
  daicMarkers?: DaicAcousticMarkers;
  transcriptsWithAnalysis: TranscriptLine[];
}

export type ConnectionStatus = "disconnected" | "connecting" | "connected" | "completed" | "error";

export interface VoiceState {
  isListening: boolean;
  isSpeaking: boolean;
  status: ConnectionStatus;
  statusMessage: string;
}
