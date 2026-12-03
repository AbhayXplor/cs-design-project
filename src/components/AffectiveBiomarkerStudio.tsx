import { motion } from "motion/react";
import { 
  Activity, 
  Sparkles, 
  Smile, 
  Frown, 
  Flame, 
  ShieldAlert, 
  Heart, 
  Zap, 
  Radio, 
  Compass, 
  Layers, 
  Waves,
  Eye,
  HelpCircle,
  CheckCircle2,
  TrendingUp,
  Volume2
} from "lucide-react";
import { EmotionData, EmotionType } from "../types";
import { LiveAcousticSample } from "../lib/acousticProsody";

interface AffectiveBiomarkerStudioProps {
  currentEmotion: EmotionData | null;
  history: EmotionData[];
  liveAcoustics: LiveAcousticSample | null;
  isMicActive: boolean;
  isListening: boolean;
}

const EMOTION_THEMES: Record<
  EmotionType,
  { label: string; color: string; badge: string; border: string; icon: any; quadrant: string }
> = {
  calm: { label: "Calm & Serene", color: "from-emerald-500 to-teal-500", badge: "bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-950/30 dark:text-emerald-300 dark:border-emerald-800/60", border: "border-emerald-300 dark:border-emerald-700", icon: Smile, quadrant: "Q4 (+V, -A)" },
  happy: { label: "Joyful & Elated", color: "from-amber-400 to-yellow-500", badge: "bg-amber-50 text-amber-900 border-amber-200 dark:bg-amber-950/30 dark:text-amber-300 dark:border-amber-800/60", border: "border-amber-300 dark:border-amber-700", icon: Sparkles, quadrant: "Q1 (+V, +A)" },
  sad: { label: "Melancholic / Sad", color: "from-blue-500 to-indigo-600", badge: "bg-blue-50 text-blue-800 border-blue-200 dark:bg-blue-950/30 dark:text-blue-300 dark:border-blue-800/60", border: "border-blue-300 dark:border-blue-700", icon: Frown, quadrant: "Q3 (-V, -A)" },
  angry: { label: "Frustrated / Irritated", color: "from-rose-500 to-red-600", badge: "bg-rose-50 text-rose-800 border-rose-200 dark:bg-rose-950/30 dark:text-rose-300 dark:border-rose-800/60", border: "border-rose-300 dark:border-rose-700", icon: Flame, quadrant: "Q2 (-V, +A)" },
  anxious: { label: "Anxious / Tense", color: "from-purple-500 to-violet-600", badge: "bg-purple-50 text-purple-800 border-purple-200 dark:bg-purple-950/30 dark:text-purple-300 dark:border-purple-800/60", border: "border-purple-300 dark:border-purple-700", icon: ShieldAlert, quadrant: "Q2 (-V, +A)" },
  excited: { label: "High Excitement", color: "from-orange-500 to-amber-500", badge: "bg-orange-50 text-orange-900 border-orange-200 dark:bg-orange-950/30 dark:text-orange-300 dark:border-orange-800/60", border: "border-orange-300 dark:border-orange-700", icon: Zap, quadrant: "Q1 (+V, +A)" },
  neutral: { label: "Objective & Neutral", color: "from-slate-400 to-slate-600", badge: "bg-slate-100 text-slate-800 border-slate-200 dark:bg-slate-800/50 dark:text-slate-300 dark:border-slate-700", border: "border-slate-300 dark:border-slate-700", icon: Heart, quadrant: "Origin (0, 0)" },
  amused: { label: "Amused & Playful", color: "from-yellow-400 to-orange-400", badge: "bg-yellow-50 text-yellow-900 border-yellow-200 dark:bg-yellow-950/30 dark:text-yellow-300 dark:border-yellow-800/60", border: "border-yellow-300 dark:border-yellow-700", icon: Sparkles, quadrant: "Q1 (+V, +A)" },
  curious: { label: "Inquisitive & Curious", color: "from-cyan-500 to-blue-500", badge: "bg-cyan-50 text-cyan-900 border-cyan-200 dark:bg-cyan-950/30 dark:text-cyan-300 dark:border-cyan-800/60", border: "border-cyan-300 dark:border-cyan-700", icon: Eye, quadrant: "Q1 (+V, +A)" },
  frustrated: { label: "Strained / Impatient", color: "from-red-500 to-orange-600", badge: "bg-red-50 text-red-900 border-red-200 dark:bg-red-950/30 dark:text-red-300 dark:border-red-800/60", border: "border-red-300 dark:border-red-700", icon: Flame, quadrant: "Q2 (-V, +A)" },
  vulnerable: { label: "Vulnerable / Open", color: "from-indigo-400 to-pink-500", badge: "bg-pink-50 text-pink-800 border-pink-200 dark:bg-pink-950/30 dark:text-pink-300 dark:border-pink-800/60", border: "border-pink-300 dark:border-pink-700", icon: Heart, quadrant: "Q3/Q4 (-D)" },
  confident: { label: "Assured & Assertive", color: "from-emerald-600 to-teal-700", badge: "bg-teal-50 text-teal-900 border-teal-200 dark:bg-teal-950/30 dark:text-teal-300 dark:border-teal-800/60", border: "border-teal-300 dark:border-teal-700", icon: CheckCircle2, quadrant: "Q1 (+V, +D)" },
  confused: { label: "Puzzled / Inquiring", color: "from-violet-400 to-indigo-500", badge: "bg-violet-50 text-violet-900 border-violet-200 dark:bg-violet-950/30 dark:text-violet-300 dark:border-violet-800/60", border: "border-violet-300 dark:border-violet-700", icon: HelpCircle, quadrant: "Q2 (-V, ~A)" },
  relieved: { label: "Relieved & Settled", color: "from-emerald-400 to-sky-400", badge: "bg-emerald-50 text-emerald-900 border-emerald-200 dark:bg-emerald-950/30 dark:text-emerald-300 dark:border-emerald-800/60", border: "border-emerald-300 dark:border-emerald-700", icon: Smile, quadrant: "Q4 (+V, -A)" },
  bored: { label: "Subdued / Apathetic", color: "from-slate-400 to-zinc-500", badge: "bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800/50 dark:text-slate-300 dark:border-slate-700", border: "border-slate-300 dark:border-slate-700", icon: Frown, quadrant: "Q3 (-V, -A)" },
  awe: { label: "Awestruck & Inspired", color: "from-fuchsia-500 to-purple-600", badge: "bg-fuchsia-50 text-fuchsia-900 border-fuchsia-200 dark:bg-fuchsia-950/30 dark:text-fuchsia-300 dark:border-fuchsia-800/60", border: "border-fuchsia-300 dark:border-fuchsia-700", icon: Sparkles, quadrant: "Q1 (+V, +A)" },
};

export default function AffectiveBiomarkerStudio({
  currentEmotion,
  history,
  liveAcoustics,
  isMicActive,
  isListening,
}: AffectiveBiomarkerStudioProps) {
  const activeEmotionKey = (currentEmotion?.emotion || "neutral") as EmotionType;
  const activeConfig = EMOTION_THEMES[activeEmotionKey] || EMOTION_THEMES.neutral;
  const ActiveIcon = activeConfig.icon;

  // Derive Russell coordinates (Fall back to physical live acoustic arousal if model hasn't reported yet)
  const valence = currentEmotion?.vad?.valence ?? (activeEmotionKey === "happy" || activeEmotionKey === "excited" || activeEmotionKey === "calm" ? 0.7 : activeEmotionKey === "sad" || activeEmotionKey === "angry" ? -0.7 : 0);
  const modelArousal = currentEmotion?.vad?.arousal;
  const livePhysicalArousal = liveAcoustics?.physicalArousal ?? 0;
  // Blend model inference with physical real-time DSP arousal
  const arousal = modelArousal !== undefined ? (modelArousal * 0.7 + livePhysicalArousal * 0.3) : livePhysicalArousal;
  const dominance = currentEmotion?.vad?.dominance ?? 0.1;

  // Radar position mapped to percentage: X = (valence + 1)/2 * 100%, Y = (1 - arousal)/2 * 100%
  const radarX = Math.min(94, Math.max(6, ((valence + 1) / 2) * 100));
  const radarY = Math.min(94, Math.max(6, ((1 - arousal) / 2) * 100));

  return (
    <div className="flex flex-col gap-6" id="affective-biomarker-studio">
      {/* Top Header Card: Primary Affect Signature */}
      <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-100 dark:border-slate-800/80 p-6 shadow-sm relative overflow-hidden transition-colors">
        <div className={`absolute top-0 left-0 w-full h-1.5 bg-gradient-to-r ${activeConfig.color}`} />

        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <Radio className={`w-4 h-4 ${isListening ? "text-rose-500 animate-pulse" : "text-slate-400 dark:text-slate-500"}`} />
            <h2 className="text-xs font-bold text-slate-500 dark:text-slate-400 uppercase tracking-wider">
              Multimodal Vocal Affect Engine
            </h2>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-[11px] font-semibold text-indigo-700 dark:text-indigo-300 bg-indigo-50 dark:bg-indigo-950/40 border border-indigo-100 dark:border-indigo-900/50 px-2.5 py-0.5 rounded-md flex items-center gap-1">
              <Compass className="w-3 h-3 text-indigo-500 dark:text-indigo-400" />
              Russell Circumplex + DSP
            </span>
          </div>
        </div>

        {/* Current State Visual Banner */}
        <div className={`p-4 rounded-xl border ${activeConfig.badge} flex flex-col md:flex-row items-start md:items-center justify-between gap-4 transition-all duration-300`}>
          <div className="flex items-center gap-3.5">
            <div className={`p-3 rounded-xl bg-white dark:bg-slate-900 shadow-sm border ${activeConfig.border} shrink-0`}>
              <ActiveIcon className="w-7 h-7" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-base font-extrabold tracking-tight">{activeConfig.label}</h3>
                <span className="text-[10px] font-bold px-2 py-0.5 rounded-md bg-white/90 dark:bg-slate-900/90 border border-slate-200/60 dark:border-slate-700/60 shadow-2xs">
                  {Math.round((currentEmotion?.confidence ?? 0.85) * 100)}% Match
                </span>
              </div>
              <p className="text-xs opacity-90 mt-0.5 leading-relaxed max-w-md">
                {currentEmotion?.reasoning || "Analyzing vocal harmonics, pitch dynamics, and word semantics..."}
              </p>
            </div>
          </div>

          {/* VAD Coordinates Display */}
          <div className="flex items-center gap-2 shrink-0 self-stretch md:self-auto justify-end">
            <div className="bg-white/90 dark:bg-slate-900/90 backdrop-blur-xs border border-slate-200/70 dark:border-slate-800 px-2.5 py-1.5 rounded-lg text-center shadow-2xs">
              <span className="text-[9px] uppercase font-bold text-slate-400 dark:text-slate-500 block">Valence (V)</span>
              <span className={`text-xs font-black ${valence > 0 ? "text-emerald-600 dark:text-emerald-400" : valence < 0 ? "text-rose-600 dark:text-rose-400" : "text-slate-700 dark:text-slate-300"}`}>
                {valence > 0 ? `+${valence.toFixed(2)}` : valence.toFixed(2)}
              </span>
            </div>
            <div className="bg-white/90 dark:bg-slate-900/90 backdrop-blur-xs border border-slate-200/70 dark:border-slate-800 px-2.5 py-1.5 rounded-lg text-center shadow-2xs">
              <span className="text-[9px] uppercase font-bold text-slate-400 dark:text-slate-500 block">Arousal (A)</span>
              <span className={`text-xs font-black ${arousal > 0 ? "text-amber-600 dark:text-amber-400" : arousal < 0 ? "text-blue-600 dark:text-blue-400" : "text-slate-700 dark:text-slate-300"}`}>
                {arousal > 0 ? `+${arousal.toFixed(2)}` : arousal.toFixed(2)}
              </span>
            </div>
            <div className="bg-white/90 dark:bg-slate-900/90 backdrop-blur-xs border border-slate-200/70 dark:border-slate-800 px-2.5 py-1.5 rounded-lg text-center shadow-2xs">
              <span className="text-[9px] uppercase font-bold text-slate-400 dark:text-slate-500 block">Control (D)</span>
              <span className="text-xs font-black text-indigo-600 dark:text-indigo-400">
                {dominance > 0 ? `+${dominance.toFixed(2)}` : dominance.toFixed(2)}
              </span>
            </div>
          </div>
        </div>

        {/* Hume AI-style Nuanced Emotion Blends Spectrum */}
        {currentEmotion?.blends && currentEmotion.blends.length > 0 && (
          <div className="mt-5 pt-4 border-t border-slate-100 dark:border-slate-800/80">
            <div className="flex items-center justify-between mb-2.5">
              <span className="text-[11px] font-bold text-slate-500 dark:text-slate-400 uppercase tracking-wider flex items-center gap-1.5">
                <Layers className="w-3.5 h-3.5 text-indigo-500 dark:text-indigo-400" />
                Nuanced Emotion Blends (Continuous Spectrum)
              </span>
              <span className="text-[10px] text-slate-400 dark:text-slate-500 font-medium">Hume Affect Model</span>
            </div>

            <div className="space-y-2">
              {currentEmotion.blends.map((blend, i) => (
                <div key={`blend-${blend.name}-${i}`} className="flex items-center gap-3">
                  <span className="text-xs font-semibold text-slate-700 dark:text-slate-300 w-24 shrink-0 truncate">
                    {blend.name}
                  </span>
                  <div className="flex-1 bg-slate-100 dark:bg-slate-800 h-2.5 rounded-full overflow-hidden p-0.5">
                    <motion.div
                      initial={{ width: 0 }}
                      animate={{ width: `${Math.round(blend.score * 100)}%` }}
                      transition={{ duration: 0.6, ease: "easeOut" }}
                      className={`h-full rounded-full ${
                        i === 0 ? "bg-indigo-500" : i === 1 ? "bg-sky-400" : "bg-teal-400"
                      }`}
                    />
                  </div>
                  <span className="text-xs font-bold text-slate-600 dark:text-slate-400 w-10 text-right">
                    {Math.round(blend.score * 100)}%
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Two Column Section: Russell Circumplex Radar + Physical Vocal DSP Lab */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        
        {/* Card 1: Russell's 2D Circumplex Model of Affect (Interactive Radar) */}
        <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-100 dark:border-slate-800/80 p-5 shadow-sm flex flex-col justify-between transition-colors" id="circumplex-radar-card">
          <div>
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-xs font-bold text-slate-600 dark:text-slate-300 uppercase tracking-wider flex items-center gap-1.5">
                <Compass className="w-4 h-4 text-indigo-500 dark:text-indigo-400" />
                <span>Russell Circumplex Plane</span>
              </h3>
              <span className="text-[10px] bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 font-bold px-2 py-0.5 rounded-md">
                Valence × Arousal
              </span>
            </div>
            <p className="text-[11px] text-slate-500 dark:text-slate-400 mb-3 leading-relaxed">
              Every vocal expression maps to a 2D neurophysiological coordinate. High energy sits in the upper half; positive emotional valence sits on the right.
            </p>
          </div>

          {/* 2D Coordinate Canvas */}
          <div className="relative w-full aspect-square max-w-[280px] mx-auto bg-slate-50/80 dark:bg-slate-950/70 rounded-xl border border-slate-200 dark:border-slate-800 overflow-hidden shadow-inner p-2 my-2">
            {/* Grid Crosshairs */}
            <div className="absolute top-1/2 left-0 w-full h-[1px] bg-slate-300/80 dark:bg-slate-700/80 -translate-y-1/2 border-dashed" />
            <div className="absolute top-0 left-1/2 h-full w-[1px] bg-slate-300/80 dark:bg-slate-700/80 -translate-x-1/2 border-dashed" />

            {/* Quadrant Labels */}
            {/* Q2: Top-Left (-V, +A) */}
            <div className="absolute top-2 left-2 text-[9px] font-bold text-rose-500/80 dark:text-rose-400/80 tracking-tight leading-tight">
              TENSE / ANGRY
              <span className="block font-normal text-[8px] text-slate-400 dark:text-slate-500">High Arousal, -Valence</span>
            </div>

            {/* Q1: Top-Right (+V, +A) */}
            <div className="absolute top-2 right-2 text-right text-[9px] font-bold text-amber-500/90 dark:text-amber-400/90 tracking-tight leading-tight">
              EXUBERANT / JOY
              <span className="block font-normal text-[8px] text-slate-400 dark:text-slate-500">High Arousal, +Valence</span>
            </div>

            {/* Q3: Bottom-Left (-V, -A) */}
            <div className="absolute bottom-2 left-2 text-[9px] font-bold text-blue-500/80 dark:text-blue-400/80 tracking-tight leading-tight">
              MELANCHOLY / SAD
              <span className="block font-normal text-[8px] text-slate-400 dark:text-slate-500">Low Arousal, -Valence</span>
            </div>

            {/* Q4: Bottom-Right (+V, -A) */}
            <div className="absolute bottom-2 right-2 text-right text-[9px] font-bold text-emerald-500/80 dark:text-emerald-400/80 tracking-tight leading-tight">
              SERENE / CALM
              <span className="block font-normal text-[8px] text-slate-400 dark:text-slate-500">Low Arousal, +Valence</span>
            </div>

            {/* Active Affect Pin on Radar */}
            <motion.div
              animate={{
                left: `${radarX}%`,
                top: `${radarY}%`,
              }}
              transition={{ type: "spring", stiffness: 120, damping: 18 }}
              className="absolute -translate-x-1/2 -translate-y-1/2 z-20 pointer-events-none"
            >
              <div className="relative flex items-center justify-center">
                <span className={`absolute w-6 h-6 rounded-full bg-gradient-to-tr ${activeConfig.color} opacity-40 animate-ping`} />
                <div className={`w-4 h-4 rounded-full bg-gradient-to-tr ${activeConfig.color} border-2 border-white dark:border-slate-900 shadow-md flex items-center justify-center`} />
              </div>
            </motion.div>
          </div>

          <div className="flex items-center justify-between text-[10px] text-slate-400 dark:text-slate-500 font-medium px-1 mt-1">
            <span>-1.0 Negative</span>
            <span className="font-bold text-slate-600 dark:text-slate-300">Origin (0,0)</span>
            <span>+1.0 Positive</span>
          </div>
        </div>

        {/* Card 2: Real-Time Physical Vocal DSP Biomarkers (Web Audio DSP) */}
        <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-100 dark:border-slate-800/80 p-5 shadow-sm flex flex-col justify-between transition-colors" id="vocal-dsp-lab-card">
          <div>
            <div className="flex items-center justify-between mb-2">
              <h3 className="text-xs font-bold text-slate-600 dark:text-slate-300 uppercase tracking-wider flex items-center gap-1.5">
                <Waves className="w-4 h-4 text-emerald-500" />
                <span>Physical Vocal DSP Biomarkers</span>
              </h3>
              <span className={`text-[10px] font-bold px-2 py-0.5 rounded-md border ${
                isMicActive 
                  ? "bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800" 
                  : "bg-slate-50 dark:bg-slate-800 text-slate-400 dark:text-slate-500 border-slate-200 dark:border-slate-700"
              }`}>
                {isMicActive ? "Live DSP 60fps" : "Mic Inactive"}
              </span>
            </div>
            <p className="text-[11px] text-slate-500 dark:text-slate-400 mb-4 leading-relaxed">
              Extracted directly from your audio waveform in real time using autocorrelation and spectral analysis.
            </p>
          </div>

          {/* Biomarkers Gauges Grid */}
          <div className="space-y-3">
            {/* 1. Fundamental Frequency (F0 / Pitch) */}
            <div className="p-2.5 rounded-xl bg-slate-50/70 dark:bg-slate-800/40 border border-slate-100 dark:border-slate-800/80 flex items-center justify-between">
              <div>
                <span className="text-[10px] font-bold text-slate-400 dark:text-slate-500 uppercase tracking-wider block">
                  Fundamental Pitch (F0)
                </span>
                <span className="text-sm font-extrabold text-slate-800 dark:text-slate-100 font-mono">
                  {liveAcoustics?.f0Hz && liveAcoustics.f0Hz > 0 ? `${liveAcoustics.f0Hz} Hz` : "Unvoiced / Rest"}
                </span>
              </div>
              <div className="text-right">
                <span className="text-[10px] font-medium text-slate-400 dark:text-slate-500 block">Micro-Jitter (Tremor)</span>
                <span className={`text-xs font-bold ${
                  (liveAcoustics?.jitter ?? 0) > 0.35 ? "text-rose-500 dark:text-rose-400" : "text-emerald-600 dark:text-emerald-400"
                }`}>
                  {liveAcoustics?.pitchStability ? `${Math.round(liveAcoustics.pitchStability * 100)}% Stable` : "Steady"}
                </span>
              </div>
            </div>

            {/* 2. Intensity & Decibel Energy */}
            <div className="p-2.5 rounded-xl bg-slate-50/70 dark:bg-slate-800/40 border border-slate-100 dark:border-slate-800/80 space-y-1.5">
              <div className="flex justify-between items-center text-xs">
                <span className="text-[10px] font-bold text-slate-400 dark:text-slate-500 uppercase tracking-wider">
                  Vocal Intensity (RMS Energy)
                </span>
                <span className="font-mono text-xs font-extrabold text-slate-700 dark:text-slate-200">
                  {liveAcoustics?.rmsDb !== undefined ? `${liveAcoustics.rmsDb} dB` : "-60 dB"}
                </span>
              </div>
              <div className="w-full bg-slate-200/80 dark:bg-slate-700/60 h-2 rounded-full overflow-hidden">
                <div 
                  className="bg-emerald-500 h-full rounded-full transition-all duration-75"
                  style={{ width: `${(liveAcoustics?.energyNormalized ?? 0) * 100}%` }}
                />
              </div>
            </div>

            {/* 3. Spectral Centroid (Vocal Brightness & Tension) */}
            <div className="p-2.5 rounded-xl bg-slate-50/70 dark:bg-slate-800/40 border border-slate-100 dark:border-slate-800/80 flex items-center justify-between">
              <div>
                <span className="text-[10px] font-bold text-slate-400 dark:text-slate-500 uppercase tracking-wider block">
                  Spectral Brightness (Timbre)
                </span>
                <span className="text-sm font-extrabold text-slate-800 dark:text-slate-100 font-mono">
                  {liveAcoustics?.spectralCentroidHz ? `${liveAcoustics.spectralCentroidHz} Hz` : "--"}
                </span>
              </div>
              <span className="text-[11px] font-bold text-indigo-700 dark:text-indigo-300 bg-indigo-50 dark:bg-indigo-950/40 border border-indigo-100 dark:border-indigo-900/50 px-2 py-0.5 rounded-md capitalize">
                {liveAcoustics?.spectralBrightness || currentEmotion?.acoustics?.timbreCategory || "Warm / Balanced"}
              </span>
            </div>

            {/* 4. DAIC-WOZ Dynamic Pitch Range (Semitones) */}
            <div className="p-2.5 rounded-xl bg-slate-50/70 dark:bg-slate-800/40 border border-slate-100 dark:border-slate-800/80 flex items-center justify-between">
              <div>
                <div className="flex items-center gap-1.5">
                  <span className="text-[10px] font-bold text-slate-400 dark:text-slate-500 uppercase tracking-wider block">
                    Pitch Dynamic Range (DAIC)
                  </span>
                </div>
                <div className="flex items-baseline gap-1 mt-0.5">
                  <span className="text-sm font-extrabold text-slate-800 dark:text-slate-100 font-mono">
                    {(liveAcoustics?.pitchSemitoneRange ?? currentEmotion?.readiness?.daicMarkers?.pitchSemitoneRange ?? 4.5).toFixed(1)} st
                  </span>
                  <span className="text-[10px] text-slate-400">
                    (±{liveAcoustics?.pitchVariabilityHz ?? currentEmotion?.readiness?.daicMarkers?.pitchVariabilityHz ?? 24} Hz σ)
                  </span>
                </div>
              </div>
              <span className={`text-[10px] font-bold px-2 py-0.5 rounded-md border ${
                (liveAcoustics?.pitchSemitoneRange ?? currentEmotion?.readiness?.daicMarkers?.pitchSemitoneRange ?? 4.5) < 2.5
                  ? "bg-rose-50 dark:bg-rose-950/40 text-rose-700 dark:text-rose-300 border-rose-200 dark:border-rose-800"
                  : (liveAcoustics?.pitchSemitoneRange ?? currentEmotion?.readiness?.daicMarkers?.pitchSemitoneRange ?? 4.5) < 3.5
                  ? "bg-amber-50 dark:bg-amber-950/40 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800"
                  : "bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800"
              }`}>
                {(liveAcoustics?.pitchSemitoneRange ?? currentEmotion?.readiness?.daicMarkers?.pitchSemitoneRange ?? 4.5) < 2.5
                  ? "Monotone / Flat"
                  : (liveAcoustics?.pitchSemitoneRange ?? currentEmotion?.readiness?.daicMarkers?.pitchSemitoneRange ?? 4.5) < 3.5
                  ? "Subdued Modulation"
                  : "Dynamic Modulation"}
              </span>
            </div>

            {/* 5. DAIC-WOZ Pause-to-Speech Ratio */}
            <div className="p-2.5 rounded-xl bg-slate-50/70 dark:bg-slate-800/40 border border-slate-100 dark:border-slate-800/80 space-y-1.5">
              <div className="flex justify-between items-center text-xs">
                <span className="text-[10px] font-bold text-slate-400 dark:text-slate-500 uppercase tracking-wider">
                  Pause Ratio (Hesitation Index)
                </span>
                <span className="font-mono text-xs font-bold text-slate-700 dark:text-slate-200">
                  {Math.round((liveAcoustics?.pauseRatio ?? currentEmotion?.readiness?.daicMarkers?.pauseRatio ?? 0.22) * 100)}% Silent
                </span>
              </div>
              <div className="w-full bg-slate-200/80 dark:bg-slate-700/60 h-2 rounded-full overflow-hidden relative">
                <div 
                  className={`h-full rounded-full transition-all duration-100 ${
                    (liveAcoustics?.pauseRatio ?? currentEmotion?.readiness?.daicMarkers?.pauseRatio ?? 0.22) > 0.45
                      ? "bg-rose-500"
                      : (liveAcoustics?.pauseRatio ?? currentEmotion?.readiness?.daicMarkers?.pauseRatio ?? 0.22) > 0.32
                      ? "bg-amber-500"
                      : "bg-emerald-500"
                  }`}
                  style={{ width: `${Math.min(100, Math.max(0, (liveAcoustics?.pauseRatio ?? currentEmotion?.readiness?.daicMarkers?.pauseRatio ?? 0.22) * 100))}%` }}
                />
              </div>
            </div>

            {/* 6. Physical Acoustic Arousal Index */}
            <div className="p-2.5 rounded-xl bg-slate-50/70 dark:bg-slate-800/40 border border-slate-100 dark:border-slate-800/80 space-y-1.5">
              <div className="flex justify-between items-center text-xs">
                <span className="text-[10px] font-bold text-slate-400 dark:text-slate-500 uppercase tracking-wider">
                  Acoustic Physical Arousal
                </span>
                <span className="font-mono text-xs font-bold text-amber-600 dark:text-amber-400">
                  {liveAcoustics?.physicalArousal !== undefined ? (liveAcoustics.physicalArousal > 0 ? `+${liveAcoustics.physicalArousal.toFixed(2)}` : liveAcoustics.physicalArousal.toFixed(2)) : "0.00"}
                </span>
              </div>
              <div className="w-full bg-slate-200/80 dark:bg-slate-700/60 h-2 rounded-full overflow-hidden relative">
                <div 
                  className="bg-amber-500 h-full rounded-full transition-all duration-100"
                  style={{ width: `${Math.min(100, Math.max(0, ((livePhysicalArousal + 1) / 2) * 100))}%` }}
                />
              </div>
            </div>
          </div>

          <div className="text-[10px] text-slate-400 dark:text-slate-500 mt-2.5 flex items-center justify-between border-t border-slate-100 dark:border-slate-800/80 pt-2">
            <span>DAIC-WOZ / COVAREP Standards</span>
            <span>Harmonic YIN Autocorrelation</span>
          </div>
        </div>
      </div>

      {/* Historical Emotion Shifts Timeline */}
      <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-100 dark:border-slate-800/80 p-6 shadow-sm transition-colors">
        <h3 className="text-xs font-bold text-slate-500 dark:text-slate-400 uppercase tracking-wider mb-4 flex items-center justify-between">
          <span className="flex items-center gap-1.5">
            <TrendingUp className="w-3.5 h-3.5 text-indigo-500 dark:text-indigo-400" />
            Vocal Emotion Trajectory ({history.length} Shifts Recorded)
          </span>
          <span className="text-[10px] text-slate-400 dark:text-slate-500">Chronological Prosody Log</span>
        </h3>

        {history.length > 0 ? (
          <div className="relative border-l-2 border-slate-100 dark:border-slate-800 pl-4 space-y-4 max-h-[260px] overflow-y-auto pr-2">
            {history.map((item, idx) => {
              const cfg = EMOTION_THEMES[item.emotion] || EMOTION_THEMES.neutral;
              const HistIcon = cfg.icon;
              const isFirst = idx === 0;

              return (
                <div key={item.id || `shift-${item.timestamp || "ts"}-${idx}`} className="relative group">
                  {/* Pin Dot */}
                  <span className={`absolute -left-[23px] top-1.5 flex h-3.5 w-3.5 items-center justify-center rounded-full border bg-white dark:bg-slate-900 ring-4 ring-white dark:ring-slate-900 ${isFirst ? "border-indigo-500" : "border-slate-300 dark:border-slate-700"}`}>
                    <span className={`h-1.5 w-1.5 rounded-full ${isFirst ? "bg-indigo-500 animate-ping" : "bg-slate-400 dark:bg-slate-600"}`} />
                  </span>

                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <HistIcon className="w-3.5 h-3.5 text-slate-600 dark:text-slate-400" />
                      <span className="text-xs font-bold text-slate-800 dark:text-slate-100 capitalize">
                        {cfg.label}
                      </span>
                      {item.vad && (
                        <span className="text-[9px] font-mono text-slate-500 dark:text-slate-400 bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 rounded">
                          V:{item.vad.valence.toFixed(1)} A:{item.vad.arousal.toFixed(1)}
                        </span>
                      )}
                      <span className="text-[10px] text-slate-400 dark:text-slate-500 font-medium ml-auto">
                        {new Date(item.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}
                      </span>
                    </div>
                    <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed pl-5">
                      {item.reasoning}
                    </p>
                  </div>
                </div>
              );
            })}
          </div>
        ) : (
          <div className="text-center py-6 text-slate-400 dark:text-slate-500 text-xs font-medium border border-dashed border-slate-100 dark:border-slate-800 rounded-xl">
            No emotional shifts recorded yet. Speak into the microphone to populate your live prosody trajectory.
          </div>
        )}
      </div>
    </div>
  );
}
