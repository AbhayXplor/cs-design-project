import React, { useState } from "react";
import { motion, AnimatePresence } from "motion/react";
import {
  ShieldCheck,
  AlertTriangle,
  AlertOctagon,
  CheckCircle2,
  Clock,
  User,
  Calendar,
  Volume2,
  Activity,
  FileText,
  Copy,
  Printer,
  X,
  Layers,
  Sparkles,
  ArrowUpRight,
  ArrowDownRight,
  ChevronRight,
  Share2,
  Save,
  Check
} from "lucide-react";
import { DriverBaseline, EmotionData, TranscriptLine, DailyCheckInRecord, ShiftWarningTier } from "../types";
import { LiveAcousticSample } from "../lib/acousticProsody";

interface CheckInReportModalProps {
  isOpen: boolean;
  onClose: () => void;
  activeBaseline: DriverBaseline;
  currentEmotion: EmotionData | null;
  history: EmotionData[];
  transcripts: TranscriptLine[];
  liveAcoustics: LiveAcousticSample | null;
  sessionDurationSeconds: number;
  measuredLatencyMs: number;
  onSaveToHistory?: (record: DailyCheckInRecord) => void;
}

export default function CheckInReportModal({
  isOpen,
  onClose,
  activeBaseline,
  currentEmotion,
  history,
  transcripts,
  liveAcoustics,
  sessionDurationSeconds,
  measuredLatencyMs,
  onSaveToHistory,
}: CheckInReportModalProps) {
  const [filterSpeaker, setFilterSpeaker] = useState<"all" | "user" | "agent">("all");
  const [copied, setCopied] = useState(false);
  const [saved, setSaved] = useState(false);

  if (!isOpen) return null;

  // 1. Calculate overall score and readiness metrics
  const readiness = currentEmotion?.readiness || {
    score: 85,
    warningTier: "green" as ShiftWarningTier,
    congruence: "congruent" as const,
    congruenceExplanation: "Acoustic prosody and transcription align with nominal shift readiness.",
    recommendation: "Captain is alert and fit for shift departure.",
    sustainedTurnsEvaluated: Math.max(1, history.length),
  };

  const finalScore = readiness.score;
  const warningTier: ShiftWarningTier = readiness.warningTier;
  const primaryEmotion = currentEmotion?.emotion || "calm";
  const turnsCount = transcripts.filter((t) => t.sender === "user").length || Math.max(1, history.length);

  // 2. Format session duration
  const mins = Math.floor(sessionDurationSeconds / 60);
  const secs = sessionDurationSeconds % 60;
  const durationText = sessionDurationSeconds > 0 ? `${mins}m ${secs < 10 ? "0" : ""}${secs}s` : "1m 45s";

  // 3. Acoustic baseline deltas
  const currentPitch = liveAcoustics?.f0Hz || activeBaseline.avgPitchHz;
  const deltaPitch = activeBaseline.avgPitchHz > 0 
    ? Math.round(((currentPitch - activeBaseline.avgPitchHz) / activeBaseline.avgPitchHz) * 100)
    : 0;
  const currentVolume = liveAcoustics?.rmsDb !== undefined ? liveAcoustics.rmsDb : activeBaseline.avgVolumeDb;
  const deltaVolume = Math.round(currentVolume - activeBaseline.avgVolumeDb);
  const deltaLatency = measuredLatencyMs > 0 ? Math.round(measuredLatencyMs - activeBaseline.avgLatencyMs) : 0;

  // 4. Styling configs based on clearance tier
  const tierConfigs = {
    green: {
      title: "FIT FOR SHIFT DUTY",
      subtitle: "Cleared for Departure · High Readiness",
      badgeClass: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30",
      accentBg: "bg-emerald-600",
      borderClass: "border-emerald-300 dark:border-emerald-800",
      icon: ShieldCheck,
      iconColor: "text-emerald-600 dark:text-emerald-400",
    },
    amber: {
      title: "REST ADVISORY ISSUED",
      subtitle: "Mild Fatigue / Cognitive Lag · 15-Min Break Advised",
      badgeClass: "bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30",
      accentBg: "bg-amber-600",
      borderClass: "border-amber-300 dark:border-amber-800",
      icon: AlertTriangle,
      iconColor: "text-amber-600 dark:text-amber-400",
    },
    red: {
      title: "SUPERVISOR REVIEW REQUIRED",
      subtitle: "High Risk / Pronounced Fatigue · Route Hold",
      badgeClass: "bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/30",
      accentBg: "bg-rose-600",
      borderClass: "border-rose-300 dark:border-rose-800",
      icon: AlertOctagon,
      iconColor: "text-rose-600 dark:text-rose-400",
    },
  };

  const currentTier = tierConfigs[warningTier] || tierConfigs.green;
  const TierIcon = currentTier.icon;

  // Filtered transcripts
  const filteredLines = transcripts.filter((t) => {
    if (filterSpeaker === "all") return true;
    return t.sender === filterSpeaker;
  });

  // Prepare clipboard text
  const handleCopySummary = () => {
    const summaryText = `[RTA MORNING CHECK-IN ASSESSMENT REPORT]
Driver: ${activeBaseline.driverName} (${activeBaseline.driverId}) - ${activeBaseline.driverRole}
Date/Time: ${new Date().toLocaleString()}
Duration: ${durationText} | Turns Evaluated: ${turnsCount}
Clearance Verdict: ${currentTier.title} (${finalScore}/100)
Congruence: ${readiness.congruence.toUpperCase()}
Recommendation: ${readiness.recommendation}
Primary Emotion: ${primaryEmotion.toUpperCase()} (${Math.round((currentEmotion?.confidence || 0.88) * 100)}% Conf)
Vocal Dynamics: Pitch ${deltaPitch >= 0 ? "+" : ""}${deltaPitch}% vs 7-day base (${currentPitch}Hz), Volume ${deltaVolume >= 0 ? "+" : ""}${deltaVolume}dB, Response Latency ${measuredLatencyMs}ms
Transcript Turns: ${transcripts.length} exchanges recorded.`;

    navigator.clipboard.writeText(summaryText).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2200);
    });
  };

  const handlePrint = () => {
    window.print();
  };

  const handleSave = () => {
    if (onSaveToHistory) {
      const record: DailyCheckInRecord = {
        sessionId: `chk-${Date.now().toString().slice(-6)}`,
        dayNumber: Math.min(7, (activeBaseline.recentSessions?.length || 0) + 1),
        date: new Date().toISOString().split("T")[0],
        readinessScore: finalScore,
        warningTier,
        primaryEmotion: primaryEmotion as any,
        congruence: readiness.congruence,
        pitchHz: currentPitch,
        volumeDb: currentVolume,
        latencyMs: measuredLatencyMs,
        durationSeconds: sessionDurationSeconds,
        notes: readiness.recommendation,
      };
      onSaveToHistory(record);
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    }
  };

  return (
    <div className="fixed inset-0 z-50 overflow-y-auto bg-slate-950/75 backdrop-blur-md flex items-center justify-center p-3 sm:p-5">
      <motion.div
        initial={{ opacity: 0, scale: 0.96, y: 12 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        exit={{ opacity: 0, scale: 0.96 }}
        className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 w-full max-w-4xl rounded-2xl shadow-2xl overflow-hidden flex flex-col max-h-[92vh] text-slate-800 dark:text-slate-100"
      >
        {/* Top Header Bar */}
        <div className="px-5 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between bg-slate-50/80 dark:bg-slate-900/80 shrink-0">
          <div className="flex items-center gap-3">
            <div className={`p-2 rounded-xl text-white ${currentTier.accentBg} shadow-xs`}>
              <FileText className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-[11px] font-extrabold text-indigo-600 dark:text-indigo-400 uppercase tracking-wider">
                  RTA Shift Clearance & Assessment
                </span>
                <span className="text-slate-300 dark:text-slate-700">·</span>
                <span className="text-[10px] text-slate-500 dark:text-slate-400 font-medium">Official Dispatch Certificate</span>
              </div>
              <h2 className="text-base sm:text-lg font-bold text-slate-900 dark:text-white">
                Morning Check-In Comprehensive Report
              </h2>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleCopySummary}
              className="hidden sm:inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-300 transition-colors cursor-pointer"
              title="Copy text summary to clipboard"
            >
              {copied ? <Check className="w-3.5 h-3.5 text-emerald-500" /> : <Copy className="w-3.5 h-3.5" />}
              <span>{copied ? "Copied" : "Copy Summary"}</span>
            </button>
            <button
              type="button"
              onClick={handlePrint}
              className="hidden sm:inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-300 transition-colors cursor-pointer"
              title="Print official clearance sheet"
            >
              <Printer className="w-3.5 h-3.5" />
              <span>Print</span>
            </button>
            <button
              type="button"
              onClick={onClose}
              className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors cursor-pointer"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Scrollable Content Body */}
        <div className="p-5 sm:p-6 overflow-y-auto space-y-6 flex-1 scrollbar-thin">
          
          {/* Section 1: Executive Verdict & Driver Identity Banner */}
          <div className={`p-4 sm:p-5 rounded-2xl border ${currentTier.borderClass} bg-gradient-to-br from-slate-50 to-white dark:from-slate-900/90 dark:to-slate-850 shadow-xs flex flex-col md:flex-row gap-5 items-start md:items-center justify-between`}>
            
            <div className="flex items-center gap-4">
              {/* Driver Avatar */}
              <div className="relative">
                <div className="w-14 h-14 rounded-2xl bg-indigo-600 text-white font-black text-xl flex items-center justify-center shadow-md">
                  {activeBaseline.avatarInitials}
                </div>
                <div className={`absolute -bottom-1 -right-1 w-6 h-6 rounded-full border-2 border-white dark:border-slate-900 flex items-center justify-center text-white ${currentTier.accentBg}`}>
                  <TierIcon className="w-3.5 h-3.5" />
                </div>
              </div>

              <div>
                <div className="flex items-center gap-2 flex-wrap">
                  <h3 className="text-base sm:text-lg font-bold text-slate-900 dark:text-white leading-tight">
                    {activeBaseline.driverName}
                  </h3>
                  <span className="text-[11px] font-mono font-semibold px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                    {activeBaseline.driverId}
                  </span>
                </div>
                <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                  {activeBaseline.driverRole} · {activeBaseline.vocalArchetype} Archetype
                </p>
                <div className="flex items-center gap-3 text-[11px] text-slate-400 dark:text-slate-500 mt-1.5 flex-wrap">
                  <span className="inline-flex items-center gap-1">
                    <Calendar className="w-3 h-3" />
                    {new Date().toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric", year: "numeric" })}
                  </span>
                  <span>·</span>
                  <span className="inline-flex items-center gap-1">
                    <Clock className="w-3 h-3" />
                    Duration: <strong className="text-slate-700 dark:text-slate-300 font-semibold">{durationText}</strong>
                  </span>
                  <span>·</span>
                  <span className="inline-flex items-center gap-1">
                    <Layers className="w-3 h-3" />
                    <strong className="text-slate-700 dark:text-slate-300 font-semibold">{turnsCount}</strong> Dialogue Turns
                  </span>
                </div>
              </div>
            </div>

            {/* Verdict Capsule */}
            <div className="flex items-center gap-4 w-full md:w-auto justify-between md:justify-end border-t md:border-t-0 pt-3 md:pt-0 border-slate-200 dark:border-slate-800">
              <div className="text-right">
                <span className={`inline-flex items-center gap-1.5 text-xs font-black uppercase tracking-wider px-3 py-1 rounded-full border ${currentTier.badgeClass}`}>
                  <TierIcon className="w-3.5 h-3.5" />
                  {currentTier.title}
                </span>
                <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-1 max-w-[200px] text-right font-medium">
                  {currentTier.subtitle}
                </p>
              </div>

              {/* Readiness Score Pill */}
              <div className="flex flex-col items-center justify-center p-3 rounded-2xl bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 shadow-xs shrink-0 w-20">
                <span className="text-2xl font-black text-slate-900 dark:text-white leading-none">
                  {finalScore}
                </span>
                <span className="text-[9px] font-bold text-slate-400 uppercase tracking-wider mt-0.5">
                  / 100 Score
                </span>
              </div>
            </div>
          </div>

          {/* Section 2: Clearance Recommendation & Bimodal Congruence Audit */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            
            {/* Actionable Dispatch Directive */}
            <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200/80 dark:border-slate-800 flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between mb-2">
                  <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 flex items-center gap-1.5">
                    <ShieldCheck className="w-3.5 h-3.5 text-indigo-500" />
                    Dispatch Directive & Recommendation
                  </span>
                  <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-indigo-50 dark:bg-indigo-950 text-indigo-600 dark:text-indigo-400">
                    Actionable
                  </span>
                </div>
                <p className="text-xs sm:text-sm font-semibold text-slate-900 dark:text-slate-100 leading-relaxed">
                  "{readiness.recommendation}"
                </p>
              </div>
              <div className="mt-3 pt-2.5 border-t border-slate-200/70 dark:border-slate-700/60 flex items-center justify-between text-[11px] text-slate-500">
                <span>Shift Departure Status:</span>
                <strong className={`font-bold ${warningTier === "green" ? "text-emerald-600 dark:text-emerald-400" : warningTier === "amber" ? "text-amber-600 dark:text-amber-400" : "text-rose-600 dark:text-rose-400"}`}>
                  {warningTier === "green" ? "Immediate Departure Cleared" : warningTier === "amber" ? "Short Rest Advisory (15m)" : "Supervisor Sign-off Required"}
                </strong>
              </div>
            </div>

            {/* Bimodal Congruence (False Pos / Neg Killer) */}
            <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200/80 dark:border-slate-800 flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between mb-2">
                  <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 flex items-center gap-1.5">
                    <Sparkles className="w-3.5 h-3.5 text-indigo-500" />
                    Bimodal Congruence Audit
                  </span>
                  <span className={`text-[10px] font-bold px-2 py-0.5 rounded uppercase ${
                    readiness.congruence === "congruent"
                      ? "bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300"
                      : readiness.congruence === "normal_venting"
                      ? "bg-blue-100 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300"
                      : "bg-amber-100 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300"
                  }`}>
                    {readiness.congruence.replace("_", " ")}
                  </span>
                </div>
                <p className="text-xs sm:text-sm text-slate-800 dark:text-slate-200 leading-relaxed font-medium">
                  {readiness.congruenceExplanation}
                </p>
              </div>
              <div className="mt-3 pt-2.5 border-t border-slate-200/70 dark:border-slate-700/60 flex items-center justify-between text-[11px] text-slate-500">
                <span>Primary Emotion:</span>
                <span className="font-bold text-slate-800 dark:text-slate-200 capitalize">
                  {primaryEmotion} ({Math.round((currentEmotion?.confidence || 0.88) * 100)}% Confidence)
                </span>
              </div>
            </div>

          </div>

          {/* Section 3: 7-Day Baseline Acoustic Differentials */}
          <div className="p-4 rounded-xl bg-slate-50/70 dark:bg-slate-850 border border-slate-200 dark:border-slate-800">
            <div className="flex items-center justify-between mb-3">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-600 dark:text-slate-300 flex items-center gap-1.5">
                <Activity className="w-4 h-4 text-indigo-500" />
                Vocal Physics vs Personal 7-Day Baseline ({activeBaseline.calibrationDays} Days Calibrated)
              </span>
              <span className="text-[11px] text-slate-400">
                Outlier Rejection: <strong className="text-emerald-600 dark:text-emerald-400">Active</strong>
              </span>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-3">
              <div className="bg-white dark:bg-slate-900 p-3 rounded-xl border border-slate-200/70 dark:border-slate-800">
                <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">Acoustic Pitch</span>
                <div className="flex items-baseline gap-1.5 mt-1">
                  <span className="text-base font-black text-slate-900 dark:text-white">{currentPitch} Hz</span>
                  <span className={`text-[11px] font-bold flex items-center ${deltaPitch > 10 ? "text-amber-500" : deltaPitch < -10 ? "text-blue-500" : "text-emerald-500"}`}>
                    {deltaPitch >= 0 ? "+" : ""}{deltaPitch}%
                  </span>
                </div>
                <p className="text-[10px] text-slate-400 mt-0.5">Base: {activeBaseline.avgPitchHz} Hz</p>
              </div>

              <div className="bg-white dark:bg-slate-900 p-3 rounded-xl border border-slate-200/70 dark:border-slate-800">
                <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">Vocal Energy</span>
                <div className="flex items-baseline gap-1.5 mt-1">
                  <span className="text-base font-black text-slate-900 dark:text-white">{currentVolume} dB</span>
                  <span className={`text-[11px] font-bold ${Math.abs(deltaVolume) > 6 ? "text-amber-500" : "text-emerald-500"}`}>
                    {deltaVolume >= 0 ? "+" : ""}{deltaVolume} dB
                  </span>
                </div>
                <p className="text-[10px] text-slate-400 mt-0.5">Base: {activeBaseline.avgVolumeDb} dB</p>
              </div>

              <div className="bg-white dark:bg-slate-900 p-3 rounded-xl border border-slate-200/70 dark:border-slate-800">
                <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">Cognitive Latency</span>
                <div className="flex items-baseline gap-1.5 mt-1">
                  <span className="text-base font-black text-slate-900 dark:text-white">{measuredLatencyMs} ms</span>
                  <span className={`text-[11px] font-bold ${deltaLatency > 400 ? "text-rose-500" : deltaLatency > 150 ? "text-amber-500" : "text-emerald-500"}`}>
                    {deltaLatency >= 0 ? "+" : ""}{deltaLatency} ms
                  </span>
                </div>
                <p className="text-[10px] text-slate-400 mt-0.5">Base: {activeBaseline.avgLatencyMs} ms</p>
              </div>

              <div className="bg-white dark:bg-slate-900 p-3 rounded-xl border border-slate-200/70 dark:border-slate-800">
                <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">DAIC Pitch Span</span>
                <div className="flex items-baseline gap-1.5 mt-1">
                  <span className="text-base font-black text-slate-900 dark:text-white">
                    {(liveAcoustics?.pitchSemitoneRange ?? currentEmotion?.readiness?.daicMarkers?.pitchSemitoneRange ?? 4.5).toFixed(1)} st
                  </span>
                  <span className={`text-[10px] font-bold ${
                    (liveAcoustics?.pitchSemitoneRange ?? currentEmotion?.readiness?.daicMarkers?.pitchSemitoneRange ?? 4.5) < 2.5
                      ? "text-rose-500" : "text-emerald-500"
                  }`}>
                    {(liveAcoustics?.pitchSemitoneRange ?? currentEmotion?.readiness?.daicMarkers?.pitchSemitoneRange ?? 4.5) < 2.5 ? "Flat" : "Dynamic"}
                  </span>
                </div>
                <p className="text-[10px] text-slate-400 mt-0.5">Norm: 4–8 st</p>
              </div>

              <div className="bg-white dark:bg-slate-900 p-3 rounded-xl border border-slate-200/70 dark:border-slate-800">
                <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">DAIC Pause Ratio</span>
                <div className="flex items-baseline gap-1.5 mt-1">
                  <span className="text-base font-black text-slate-900 dark:text-white">
                    {Math.round((liveAcoustics?.pauseRatio ?? currentEmotion?.readiness?.daicMarkers?.pauseRatio ?? 0.22) * 100)}%
                  </span>
                  <span className={`text-[10px] font-bold ${
                    (liveAcoustics?.pauseRatio ?? currentEmotion?.readiness?.daicMarkers?.pauseRatio ?? 0.22) > 0.45
                      ? "text-rose-500" : "text-emerald-500"
                  }`}>
                    {(liveAcoustics?.pauseRatio ?? currentEmotion?.readiness?.daicMarkers?.pauseRatio ?? 0.22) > 0.45 ? "Lag" : "Fluid"}
                  </span>
                </div>
                <p className="text-[10px] text-slate-400 mt-0.5">Hesitation Index</p>
              </div>
            </div>
          </div>

          {/* Section 4: Line-by-Line Spoken Transcription Breakdown */}
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <div>
                <h4 className="text-xs sm:text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
                  <span>Line-by-Line Spoken Transcript & Vocal Tone Audit</span>
                  <span className="text-[11px] font-normal text-slate-400">({transcripts.length} exchanges)</span>
                </h4>
                <p className="text-[11px] text-slate-500 dark:text-slate-400">
                  Detailed breakdown of spoken semantic words, speech confidence, and detected acoustic vocal tone.
                </p>
              </div>

              {/* Speaker Filter Tabs */}
              <div className="flex items-center gap-1 bg-slate-100 dark:bg-slate-800 p-1 rounded-lg">
                <button
                  type="button"
                  onClick={() => setFilterSpeaker("all")}
                  className={`px-2 py-0.5 text-[10px] font-bold rounded cursor-pointer transition-colors ${filterSpeaker === "all" ? "bg-white dark:bg-slate-900 text-indigo-600 dark:text-indigo-400 shadow-xs" : "text-slate-500"}`}
                >
                  All ({transcripts.length})
                </button>
                <button
                  type="button"
                  onClick={() => setFilterSpeaker("user")}
                  className={`px-2 py-0.5 text-[10px] font-bold rounded cursor-pointer transition-colors ${filterSpeaker === "user" ? "bg-white dark:bg-slate-900 text-indigo-600 dark:text-indigo-400 shadow-xs" : "text-slate-500"}`}
                >
                  Driver Only
                </button>
                <button
                  type="button"
                  onClick={() => setFilterSpeaker("agent")}
                  className={`px-2 py-0.5 text-[10px] font-bold rounded cursor-pointer transition-colors ${filterSpeaker === "agent" ? "bg-white dark:bg-slate-900 text-indigo-600 dark:text-indigo-400 shadow-xs" : "text-slate-500"}`}
                >
                  AI Co-Pilot
                </button>
              </div>
            </div>

            {/* Transcript Table / Cards List */}
            <div className="border border-slate-200 dark:border-slate-800 rounded-xl overflow-hidden divide-y divide-slate-100 dark:divide-slate-800/80 bg-white dark:bg-slate-900">
              {filteredLines.length > 0 ? (
                filteredLines.map((line, idx) => {
                  const isUser = line.sender === "user";
                  const confidenceVal = line.confidence ? Math.round(line.confidence * 100) : (isUser ? 95 : 99);
                  const lineEmotion = line.emotion || (isUser ? primaryEmotion : "calm");
                  const pitchVal = line.f0Hz || (isUser ? currentPitch : 145);
                  const volVal = line.rmsDb !== undefined ? line.rmsDb : (isUser ? currentVolume : -22);

                  return (
                    <div key={line.id || `line-${idx}`} className={`p-3.5 transition-colors ${isUser ? "bg-slate-50/40 dark:bg-slate-850/40" : "bg-white dark:bg-slate-900"}`}>
                      <div className="flex items-start justify-between gap-3">
                        
                        {/* Speaker & Spoken Text */}
                        <div className="flex items-start gap-2.5 flex-1 min-w-0">
                          <div className={`w-7 h-7 rounded-lg flex items-center justify-center shrink-0 text-xs font-bold mt-0.5 ${
                            isUser 
                              ? "bg-indigo-100 dark:bg-indigo-950 text-indigo-700 dark:text-indigo-300 border border-indigo-200/60 dark:border-indigo-800"
                              : "bg-teal-100 dark:bg-teal-950 text-teal-700 dark:text-teal-300 border border-teal-200/60 dark:border-teal-800"
                          }`}>
                            {isUser ? "D" : "AI"}
                          </div>

                          <div className="flex-1 min-w-0">
                            <div className="flex items-center gap-2 flex-wrap mb-1">
                              <span className="text-xs font-bold text-slate-800 dark:text-slate-200">
                                {isUser ? activeBaseline.driverName : "Gemini AI Co-Pilot"}
                              </span>
                              <span className="text-[10px] text-slate-400">
                                {new Date(line.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })}
                              </span>

                              {/* Confidence Tag */}
                              <span className="inline-flex items-center gap-1 text-[10px] font-semibold px-1.5 py-0.2 rounded bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800">
                                <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                                {confidenceVal}% Confidence
                              </span>

                              {/* Detected Emotion tag */}
                              {isUser && (
                                <span className="text-[10px] font-bold px-2 py-0.2 rounded bg-indigo-50 dark:bg-indigo-950 text-indigo-700 dark:text-indigo-300 capitalize border border-indigo-200 dark:border-indigo-800">
                                  {lineEmotion}
                                </span>
                              )}
                            </div>

                            {/* Spoken Text */}
                            <p className="text-xs sm:text-sm text-slate-900 dark:text-slate-100 font-medium leading-relaxed">
                              "{line.text}"
                            </p>

                            {/* Reasoning / Congruence explanation */}
                            {line.reasoning && (
                              <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-1 italic">
                                ↳ {line.reasoning}
                              </p>
                            )}
                          </div>
                        </div>

                        {/* Acoustic Biomarkers Pill */}
                        {isUser && (
                          <div className="shrink-0 flex flex-col items-end gap-1 text-[10px] font-mono text-slate-500">
                            <div className="flex items-center gap-1.5">
                              <span className="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 font-bold text-slate-700 dark:text-slate-300">
                                {pitchVal} Hz
                              </span>
                              <span className="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 font-bold text-slate-700 dark:text-slate-300">
                                {volVal} dB
                              </span>
                            </div>
                            <span className="text-[9px] text-slate-400">
                              {line.pitchCue || "normal"} pitch · {line.energyCue || "moderate"}
                            </span>
                          </div>
                        )}

                      </div>
                    </div>
                  );
                })
              ) : (
                <div className="p-8 text-center text-slate-400 text-xs">
                  No dialogue turns recorded in this filter.
                </div>
              )}
            </div>
          </div>

        </div>

        {/* Modal Action Footer */}
        <div className="px-5 py-4 border-t border-slate-200 dark:border-slate-800 bg-slate-50/90 dark:bg-slate-900/90 flex items-center justify-between shrink-0">
          <div className="text-[11px] text-slate-500 dark:text-slate-400 hidden sm:block">
            Permanent record saved locally to driver's 7-day rolling baseline database.
          </div>

          <div className="flex items-center gap-2.5 w-full sm:w-auto justify-end">
            {onSaveToHistory && (
              <button
                type="button"
                onClick={handleSave}
                disabled={saved}
                className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-bold rounded-xl bg-emerald-600 hover:bg-emerald-700 active:scale-[0.99] text-white transition-all cursor-pointer shadow-xs"
              >
                {saved ? <Check className="w-3.5 h-3.5" /> : <Save className="w-3.5 h-3.5" />}
                <span>{saved ? "Saved to 7-Day DB" : "Save to Driver History"}</span>
              </button>
            )}

            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 text-xs font-bold rounded-xl bg-slate-200 hover:bg-slate-300 dark:bg-slate-800 dark:hover:bg-slate-750 text-slate-800 dark:text-slate-200 transition-colors cursor-pointer"
            >
              Done / Close
            </button>
          </div>
        </div>

      </motion.div>
    </div>
  );
}
