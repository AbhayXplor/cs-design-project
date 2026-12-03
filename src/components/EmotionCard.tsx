import { motion } from "motion/react";
import { Smile, Sparkles, Frown, Zap, Activity, Flame, ShieldAlert, Heart, Clock } from "lucide-react";
import { EmotionType, EmotionData } from "../types";

interface EmotionCardProps {
  currentEmotion: EmotionData | null;
  history: EmotionData[];
}

const EMOTION_CONFIGS: Record<
  string,
  {
    label: string;
    description: string;
    colorClasses: string;
    progressColor: string;
    icon: any;
    bgColor: string;
  }
> = {
  calm: {
    label: "Serene & Calm",
    description: "Relaxed tone, steady breathing, and peaceful pacing.",
    colorClasses: "text-emerald-700 bg-emerald-50 border-emerald-200",
    progressColor: "bg-emerald-500",
    icon: Smile,
    bgColor: "bg-emerald-50/50",
  },
  happy: {
    label: "Joyful & Happy",
    description: "Warm pitch, bright resonance, and positive vocabulary.",
    colorClasses: "text-amber-700 bg-amber-50 border-amber-200",
    progressColor: "bg-amber-500",
    icon: Sparkles,
    bgColor: "bg-amber-50/50",
  },
  sad: {
    label: "Melancholic or Sad",
    description: "Lower pitch, slower speech tempo, or softer vocal volume.",
    colorClasses: "text-blue-700 bg-blue-50 border-blue-200",
    progressColor: "bg-blue-500",
    icon: Frown,
    bgColor: "bg-blue-50/50",
  },
  angry: {
    label: "Frustrated or Angry",
    description: "Sharp tone, sudden emphasis, higher intensity, or fast tempo.",
    colorClasses: "text-rose-700 bg-rose-50 border-rose-200",
    progressColor: "bg-rose-500",
    icon: Flame,
    bgColor: "bg-rose-50/50",
  },
  anxious: {
    label: "Tense or Anxious",
    description: "Trembling pitch, frequent hesitations, or rapid, shallow pacing.",
    colorClasses: "text-purple-700 bg-purple-50 border-purple-200",
    progressColor: "bg-purple-500",
    icon: ShieldAlert,
    bgColor: "bg-purple-50/50",
  },
  excited: {
    label: "Energetic & Excited",
    description: "Highly animated modulation, rapid delivery, and loud dynamics.",
    colorClasses: "text-orange-700 bg-orange-50 border-orange-200",
    progressColor: "bg-orange-500",
    icon: Activity,
    bgColor: "bg-orange-50/50",
  },
  neutral: {
    label: "Balanced & Neutral",
    description: "Standard conversational flow with steady, objective modulation.",
    colorClasses: "text-slate-700 bg-slate-50 border-slate-200",
    progressColor: "bg-slate-500",
    icon: Heart,
    bgColor: "bg-slate-50/50",
  },
};

export default function EmotionCard({ currentEmotion, history }: EmotionCardProps) {
  const activeConfig = currentEmotion ? EMOTION_CONFIGS[currentEmotion.emotion] : null;
  const ActiveIcon = activeConfig ? activeConfig.icon : null;

  return (
    <div className="flex flex-col gap-6" id="emotion-monitor-section">
      {/* Current Emotion Dashboard Card */}
      <div className="bg-white rounded-2xl border border-slate-100 p-6 shadow-sm relative overflow-hidden">
        <div className="absolute top-0 left-0 w-full h-1 bg-gradient-to-r from-violet-400 via-indigo-400 to-sky-400" />
        
        <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wider mb-4">
          Real-Time Emotional Signature
        </h2>

        {currentEmotion && activeConfig && ActiveIcon ? (
          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            key={currentEmotion.id || currentEmotion.timestamp || "current-emotion"}
            className="flex flex-col gap-5"
          >
            {/* Primary Emotion Banner */}
            <div className={`flex items-start gap-4 p-4 rounded-xl border ${activeConfig.colorClasses}`}>
              <div className="p-3 rounded-lg bg-white/80 shadow-sm shrink-0">
                <ActiveIcon className="w-8 h-8" />
              </div>
              <div>
                <h3 className="text-lg font-bold tracking-tight">{activeConfig.label}</h3>
                <p className="text-xs opacity-90 mt-0.5 leading-relaxed">{activeConfig.description}</p>
              </div>
            </div>

            {/* Confidence Gauge */}
            <div className="space-y-2">
              <div className="flex justify-between items-center text-xs font-semibold">
                <span className="text-slate-500">Analysis Confidence</span>
                <span className="text-slate-700 font-bold">
                  {Math.round(currentEmotion.confidence * 100)}%
                </span>
              </div>
              <div className="w-full bg-slate-100 h-2 rounded-full overflow-hidden">
                <motion.div
                  initial={{ width: 0 }}
                  animate={{ width: `${currentEmotion.confidence * 100}%` }}
                  transition={{ duration: 0.8, ease: "easeOut" }}
                  className={`h-full rounded-full ${activeConfig.progressColor}`}
                />
              </div>
            </div>

            {/* Vocal Cues & Reason */}
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-100/50 space-y-1">
              <span className="text-[10px] uppercase font-bold tracking-wider text-slate-400">
                Acoustic & Lexical Insights
              </span>
              <p className="text-sm text-slate-700 font-medium leading-relaxed">
                "{currentEmotion.reasoning}"
              </p>
            </div>
          </motion.div>
        ) : (
          <div className="flex flex-col items-center justify-center py-12 text-center text-slate-400 border border-dashed border-slate-200 rounded-xl">
            <Smile className="w-12 h-12 stroke-[1.2] mb-3 animate-pulse text-slate-300" />
            <p className="text-sm font-medium">Emotion analysis is sleeping</p>
            <p className="text-xs text-slate-400 mt-1 max-w-[200px]">
              Start the conversation so the voice agent can analyze your tone of voice.
            </p>
          </div>
        )}
      </div>

      {/* Emotion shift History timeline */}
      <div className="bg-white rounded-2xl border border-slate-100 p-6 shadow-sm flex-1 flex flex-col min-h-[220px]">
        <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wider mb-4 flex items-center justify-between">
          <span>Emotional Shifts Tracker</span>
          {history.length > 0 && (
            <span className="text-[11px] font-normal text-slate-500 bg-slate-100 px-2 py-0.5 rounded-full">
              {history.length} {history.length === 1 ? "state" : "states"} detected
            </span>
          )}
        </h2>

        {history.length > 0 ? (
          <div className="relative border-l-2 border-slate-100 pl-4 space-y-5 py-1 max-h-[280px] overflow-y-auto pr-1">
            {history.map((item, idx) => {
              const cfg = EMOTION_CONFIGS[item.emotion];
              const HistIcon = cfg?.icon || Smile;
              const isLatest = idx === 0;

              return (
                <motion.div
                  initial={{ opacity: 0, x: -10 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: idx * 0.05 }}
                  key={item.id || `hist-${item.timestamp || "ts"}-${idx}`}
                  className="relative group"
                >
                  {/* Timeline Dot */}
                  <span className={`absolute -left-[25px] top-1.5 flex h-4 w-4 items-center justify-center rounded-full border bg-white shadow-sm ring-4 ring-white ${isLatest ? "border-indigo-500" : "border-slate-300"}`}>
                    <span className={`h-1.5 w-1.5 rounded-full ${isLatest ? "bg-indigo-500 animate-ping" : "bg-slate-400"}`} />
                  </span>

                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <HistIcon className={`w-4 h-4 ${cfg?.colorClasses.split(" ")[0] || "text-slate-600"}`} />
                      <span className="text-sm font-bold text-slate-800 capitalize">
                        {item.emotion}
                      </span>
                      <span className="text-[10px] text-slate-400 font-semibold flex items-center gap-0.5 ml-auto">
                        <Clock className="w-2.5 h-2.5" />
                        {new Date(item.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}
                      </span>
                    </div>
                    <p className="text-xs text-slate-500 leading-relaxed pl-6">
                      {item.reasoning}
                    </p>
                  </div>
                </motion.div>
              );
            })}
          </div>
        ) : (
          <div className="flex flex-col items-center justify-center py-8 text-center text-slate-300 border border-dashed border-slate-100 rounded-xl my-auto">
            <Clock className="w-10 h-10 stroke-[1.2] mb-2 text-slate-200" />
            <p className="text-xs font-semibold text-slate-400">Timeline Empty</p>
            <p className="text-[11px] text-slate-400 mt-0.5 max-w-[180px]">
              No vocal emotions have been recorded yet.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
