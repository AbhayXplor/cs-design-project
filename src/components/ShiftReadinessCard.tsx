import { useState, useEffect } from "react";
import { motion, AnimatePresence } from "motion/react";
import { 
  ShieldCheck, 
  AlertTriangle, 
  AlertOctagon, 
  UserCheck, 
  Clock, 
  Activity, 
  Layers, 
  Sparkles, 
  RefreshCw,
  ChevronDown,
  History,
  CheckCircle2,
  Calendar,
  Volume2,
  Timer,
  Info,
  X,
  FileCheck
} from "lucide-react";
import { ShiftReadinessAssessment, DriverBaseline, EmotionData } from "../types";
import { LiveAcousticSample } from "../lib/acousticProsody";
import { logDailySession, resetDriverToDay1 } from "../lib/driverBaselineDb";

interface ShiftReadinessCardProps {
  currentEmotion: EmotionData | null;
  history: EmotionData[];
  liveAcoustics: LiveAcousticSample | null;
  activeBaseline: DriverBaseline;
  measuredLatencyMs: number;
  allDrivers: Record<string, DriverBaseline>;
  onUpdateBaseline: (updated: DriverBaseline) => void;
  onSwitchDriver: (driverId: string) => void;
  sessionDurationSeconds?: number;
}

export default function ShiftReadinessCard({
  currentEmotion,
  history,
  liveAcoustics,
  activeBaseline,
  measuredLatencyMs,
  allDrivers,
  onUpdateBaseline,
  onSwitchDriver,
  sessionDurationSeconds = 0,
}: ShiftReadinessCardProps) {
  const [showDriverMenu, setShowDriverMenu] = useState(false);
  const [showHistoryModal, setShowHistoryModal] = useState(false);
  const [showClearanceModal, setShowClearanceModal] = useState(false);
  const [loggedTodaySuccess, setLoggedTodaySuccess] = useState(false);

  // Derive readiness data from live currentEmotion or from driver's historical baseline
  const driverNormScore = activeBaseline.historyScores.length > 0
    ? Math.round(activeBaseline.historyScores.reduce((a, b) => a + b, 0) / activeBaseline.historyScores.length)
    : 85;

  const readiness: ShiftReadinessAssessment = currentEmotion?.readiness || {
    score: driverNormScore,
    warningTier: driverNormScore >= 80 ? "green" : driverNormScore >= 60 ? "amber" : "red",
    congruence: "congruent",
    congruenceExplanation: "Awaiting active voice check-in. Showing driver's 7-day calibrated baseline status.",
    recommendation: activeBaseline.isCalibrated ? "Ready for morning check-in conversation." : "Driver is undergoing initial calibration onboarding.",
    sustainedTurnsEvaluated: history.length,
  };

  // Compute live relative deltas vs driver's personal 7-day baseline
  const currentPitch = liveAcoustics?.f0Hz || activeBaseline.avgPitchHz;
  const deltaPitch = activeBaseline.avgPitchHz > 0 
    ? Math.round(((currentPitch - activeBaseline.avgPitchHz) / activeBaseline.avgPitchHz) * 100)
    : 0;

  const currentRms = liveAcoustics?.rmsDb !== undefined ? liveAcoustics.rmsDb : activeBaseline.avgVolumeDb;
  const deltaVolume = Math.round(currentRms - activeBaseline.avgVolumeDb);

  const deltaLatency = measuredLatencyMs > 0
    ? Math.round(measuredLatencyMs - activeBaseline.avgLatencyMs)
    : 0;

  // Turns sufficiency: 1 turn = 35%, 2 turns = 70%, 3+ turns = 100%
  const turnsCount = Math.max(1, history.length);
  const dataSufficiencyPercent = Math.min(100, Math.round((turnsCount / 3) * 100));
  const isDataSufficient = turnsCount >= 3 || (turnsCount >= 2 && readiness.warningTier === "green");

  // Status Styling Configuration
  const tierConfig = {
    green: {
      label: "FIT FOR SHIFT",
      sublabel: "Optimal Alertness · Nominal Baseline",
      bg: "bg-emerald-50/80 dark:bg-emerald-950/30",
      border: "border-emerald-200 dark:border-emerald-800/70",
      text: "text-emerald-800 dark:text-emerald-300",
      badge: "bg-emerald-600 text-white",
      icon: ShieldCheck,
    },
    amber: {
      label: "FATIGUE ADVISORY",
      sublabel: "Mild Fatigue / Cognitive Delay · Rest Advised",
      bg: "bg-amber-50/80 dark:bg-amber-950/30",
      border: "border-amber-200 dark:border-amber-800/70",
      text: "text-amber-800 dark:text-amber-300",
      badge: "bg-amber-600 text-white",
      icon: AlertTriangle,
    },
    red: {
      label: "SAFETY ALERT",
      sublabel: "High Fatigue / Vocal Jitter · Re-Evaluate",
      bg: "bg-rose-50/80 dark:bg-rose-950/30",
      border: "border-rose-200 dark:border-rose-800/70",
      text: "text-rose-800 dark:text-rose-300",
      badge: "bg-rose-600 text-white",
      icon: AlertOctagon,
    },
  }[readiness.warningTier];

  const TierIcon = tierConfig.icon;

  const handleResetCalibration = () => {
    const updated = resetDriverToDay1(activeBaseline.driverId);
    onUpdateBaseline(updated);
  };

  const handleLogTodaySession = () => {
    const updated = logDailySession(activeBaseline.driverId, {
      readinessScore: readiness.score,
      warningTier: readiness.warningTier,
      primaryEmotion: currentEmotion?.emotion || "calm",
      congruence: readiness.congruence,
      pitchHz: currentPitch,
      volumeDb: currentRms,
      latencyMs: measuredLatencyMs,
      durationSeconds: sessionDurationSeconds,
      notes: `Evaluated across ${turnsCount} turns during morning check-in.`,
    });
    onUpdateBaseline(updated);
    setLoggedTodaySuccess(true);
    setTimeout(() => setLoggedTodaySuccess(false), 3500);
  };

  // Format session timer mm:ss
  const formatTimer = (sec: number) => {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${m}:${s < 10 ? "0" : ""}${s}`;
  };

  return (
    <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-100 dark:border-slate-800/80 p-5 md:p-6 shadow-sm flex flex-col gap-5 transition-colors" id="shift-readiness-dashboard">
      
      {/* Top Header bar with Driver Profile Switcher & 7-Day Baseline Status */}
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-indigo-50 dark:bg-indigo-950/60 text-indigo-600 dark:text-indigo-400 border border-indigo-100 dark:border-indigo-900/50 flex items-center justify-center font-bold text-sm shrink-0">
            {activeBaseline.avatarInitials}
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-xs font-bold text-slate-500 dark:text-slate-400 uppercase tracking-wider">
                RTA Fleet Well-being Check-In
              </h3>
              <span className="text-[10px] text-slate-300 dark:text-slate-600">·</span>
              <span className="text-[10px] font-semibold text-slate-400 dark:text-slate-500">
                Turn {turnsCount} · Elapsed {formatTimer(sessionDurationSeconds)} (Max 5m)
              </span>
            </div>
            
            <div className="relative">
              <button
                type="button"
                onClick={() => setShowDriverMenu(!showDriverMenu)}
                className="text-sm font-bold text-slate-800 dark:text-slate-100 flex items-center gap-1.5 hover:text-indigo-600 dark:hover:text-indigo-400 transition-colors cursor-pointer"
              >
                <span>{activeBaseline.driverName}</span>
                <span className="text-xs text-slate-400 font-normal">({activeBaseline.driverRole})</span>
                <ChevronDown className="w-3.5 h-3.5 opacity-60" />
              </button>

              {/* Driver Switch Dropdown */}
              {showDriverMenu && (
                <div className="absolute left-0 mt-1.5 w-72 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl shadow-xl p-1.5 z-40">
                  <span className="text-[10px] uppercase font-bold text-slate-400 dark:text-slate-500 px-2 py-1 block">
                    Select Test Driver Baseline:
                  </span>
                  {Object.values(allDrivers).map((driver) => (
                    <button
                      key={driver.driverId}
                      type="button"
                      onClick={() => {
                        onSwitchDriver(driver.driverId);
                        setShowDriverMenu(false);
                      }}
                      className={`w-full text-left px-2.5 py-2 text-xs font-semibold rounded-lg flex items-center justify-between transition-colors ${
                        driver.driverId === activeBaseline.driverId
                          ? "bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300"
                          : "text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
                      }`}
                    >
                      <div>
                        <div className="font-bold">{driver.driverName}</div>
                        <div className="text-[10px] text-slate-400 truncate max-w-[170px]">{driver.archetypeDescription}</div>
                      </div>
                      <span className={`text-[10px] font-bold shrink-0 ${
                        driver.isCalibrated ? "text-emerald-600 dark:text-emerald-400" : "text-amber-600 dark:text-amber-400"
                      }`}>
                        {driver.isCalibrated ? "7d Calibrated" : `Day ${driver.calibrationDays}/7`}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>

        {/* 7-Day Calibration Status Badge & History Button */}
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setShowHistoryModal(true)}
            className="inline-flex items-center gap-1.5 text-xs font-bold text-indigo-700 dark:text-indigo-300 bg-indigo-50 dark:bg-indigo-950/40 border border-indigo-200 dark:border-indigo-800 px-3 py-1.5 rounded-xl hover:bg-indigo-100 dark:hover:bg-indigo-900/60 transition-colors cursor-pointer"
          >
            <History className="w-3.5 h-3.5" />
            <span>7-Day Baseline DB</span>
            <span className="w-1.5 h-1.5 rounded-full bg-indigo-500" />
          </button>

          {activeBaseline.isCalibrated ? (
            <span className="inline-flex items-center gap-1.5 text-[11px] font-bold text-emerald-700 dark:text-emerald-300 bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800 px-2.5 py-1.5 rounded-xl">
              <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
              Calibrated (7d)
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 text-[11px] font-bold text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 px-2.5 py-1.5 rounded-xl">
              <Clock className="w-3.5 h-3.5" />
              Calibrating (Day {activeBaseline.calibrationDays}/7)
            </span>
          )}
        </div>
      </div>

      {/* Primary Verdict & Safety Score Card */}
      <div className={`p-4 md:p-5 rounded-2xl border ${tierConfig.border} ${tierConfig.bg} flex flex-col md:flex-row items-start md:items-center justify-between gap-4 transition-all duration-300`}>
        <div className="flex items-start md:items-center gap-3.5">
          <div className={`p-3.5 rounded-xl ${tierConfig.badge} shadow-xs shrink-0 mt-0.5 md:mt-0`}>
            <TierIcon className="w-7 h-7" />
          </div>
          <div>
            <div className="flex items-center gap-2.5 flex-wrap">
              <h2 className={`text-lg md:text-xl font-extrabold tracking-tight ${tierConfig.text}`}>
                {tierConfig.label}
              </h2>
              <span className={`text-xs font-mono font-bold px-2 py-0.5 rounded-md bg-white dark:bg-slate-900 border border-slate-200/80 dark:border-slate-700/80 shadow-2xs ${tierConfig.text}`}>
                {readiness.score}% Safety Index
              </span>
            </div>
            <p className="text-xs opacity-90 mt-1 leading-relaxed max-w-xl font-medium">
              {readiness.recommendation}
            </p>
          </div>
        </div>

        {/* Readiness Meter & Clearance Action */}
        <div className="w-full md:w-44 shrink-0 bg-white dark:bg-slate-900 border border-slate-200/80 dark:border-slate-800 p-3 rounded-xl text-center shadow-2xs space-y-2">
          <div className="flex items-center justify-between text-[10px] uppercase font-bold text-slate-400 dark:text-slate-500">
            <span>Data Sufficiency</span>
            <span>{dataSufficiencyPercent}%</span>
          </div>
          <div className="w-full bg-slate-100 dark:bg-slate-800 h-2 rounded-full overflow-hidden p-0.5">
            <motion.div
              initial={{ width: 0 }}
              animate={{ width: `${dataSufficiencyPercent}%` }}
              transition={{ duration: 0.8, ease: "easeOut" }}
              className={`h-full rounded-full ${
                dataSufficiencyPercent >= 70 ? "bg-emerald-500" : "bg-indigo-500"
              }`}
            />
          </div>
          <button
            type="button"
            onClick={() => setShowClearanceModal(true)}
            className="w-full py-1 px-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white font-bold text-[11px] shadow-xs transition-colors cursor-pointer flex items-center justify-center gap-1.5"
          >
            <FileCheck className="w-3.5 h-3.5" />
            <span>Generate Clearance</span>
          </button>
        </div>
      </div>

      {/* Bimodal Congruence & Alignment Box (False Positive & Negative Mitigation) */}
      <div className="p-3.5 rounded-xl bg-slate-50/90 dark:bg-slate-800/50 border border-slate-200/70 dark:border-slate-800 space-y-2">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <div className="flex items-center gap-1.5">
            <Layers className="w-4 h-4 text-indigo-500 dark:text-indigo-400" />
            <span className="text-xs font-bold text-slate-700 dark:text-slate-200 uppercase tracking-wider">
              Bimodal Alignment (Spoken Words vs Vocal Physics)
            </span>
          </div>
          
          {/* Congruence Pill */}
          <span className={`text-[10px] font-bold px-2.5 py-0.5 rounded-md border ${
            readiness.congruence === "congruent"
              ? "bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800"
              : readiness.congruence === "masking_suspected"
              ? "bg-amber-50 dark:bg-amber-950/40 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800"
              : readiness.congruence === "normal_venting"
              ? "bg-sky-50 dark:bg-sky-950/40 text-sky-700 dark:text-sky-300 border-sky-200 dark:border-sky-800"
              : "bg-rose-50 dark:bg-rose-950/40 text-rose-700 dark:text-rose-300 border-rose-200 dark:border-rose-800"
          }`}>
            {readiness.congruence === "congruent" && "Congruent: Semantic & Vocal Prosody Aligned"}
            {readiness.congruence === "masking_suspected" && "Masking Suspected: Words Sound Forced vs Flat Voice"}
            {readiness.congruence === "normal_venting" && "Normal Venting: Energetic Pitch Cancels Negative Words (Safe)"}
            {readiness.congruence === "cognitive_delay" && "Cognitive Delay / Heavy Pauses Detected"}
          </span>
        </div>

        <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed font-medium">
          {readiness.congruenceExplanation}
        </p>

        {/* Explain why this prevents false positives/negatives */}
        <div className="text-[11px] text-slate-400 dark:text-slate-500 flex items-center gap-1.5 pt-1 border-t border-slate-200/50 dark:border-slate-800">
          <Info className="w-3.5 h-3.5 text-indigo-400 shrink-0" />
          <span>
            {readiness.congruence === "normal_venting" 
              ? "False Positive Prevention: High vocal intensity proves driver is alert despite venting about traffic/delays."
              : readiness.congruence === "masking_suspected"
              ? "False Negative Prevention: Flat pitch (<110Hz) overrides polite words like 'I am fine' to catch masked fatigue."
              : "Bimodal Coherence: Semantic intent matches physical vocal frequency distribution."}
          </span>
        </div>
      </div>

      {/* Relative Personal Baseline Deltas (Δ) vs Today's Audio */}
      <div>
        <div className="flex items-center justify-between mb-2">
          <span className="text-[11px] font-bold text-slate-500 dark:text-slate-400 uppercase tracking-wider flex items-center gap-1.5">
            <Activity className="w-3.5 h-3.5 text-indigo-500" />
            Relative Baseline Shifts (Δ vs {activeBaseline.driverName}'s 7-Day Rolling Profile)
          </span>
          <span className="text-[10px] text-slate-400 dark:text-slate-500 font-mono">
            Archetype: {activeBaseline.vocalArchetype}
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
          {/* 1. Pitch Delta */}
          <div className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-slate-100 dark:border-slate-800/80">
            <span className="text-[10px] font-bold text-slate-400 dark:text-slate-500 uppercase tracking-wider block">
              Pitch vs Baseline
            </span>
            <div className="flex items-baseline justify-between mt-0.5">
              <span className="text-sm font-extrabold text-slate-800 dark:text-slate-100 font-mono">
                {currentPitch > 0 ? `${currentPitch} Hz` : "--"}
              </span>
              <span className={`text-xs font-bold ${
                deltaPitch < -20 ? "text-amber-600 dark:text-amber-400" :
                deltaPitch > 35 ? "text-indigo-600 dark:text-indigo-400" : "text-emerald-600 dark:text-emerald-400"
              }`}>
                {deltaPitch > 0 ? `+${deltaPitch}%` : `${deltaPitch}%`}
              </span>
            </div>
            <span className="text-[9px] text-slate-400 dark:text-slate-500 block mt-0.5">
              Personal nominal: {activeBaseline.avgPitchHz} Hz
            </span>
          </div>

          {/* 2. Volume Delta */}
          <div className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-slate-100 dark:border-slate-800/80">
            <span className="text-[10px] font-bold text-slate-400 dark:text-slate-500 uppercase tracking-wider block">
              Loudness vs Baseline
            </span>
            <div className="flex items-baseline justify-between mt-0.5">
              <span className="text-sm font-extrabold text-slate-800 dark:text-slate-100 font-mono">
                {currentRms > -60 ? `${currentRms} dB` : "-60 dB"}
              </span>
              <span className={`text-xs font-bold ${
                deltaVolume < -8 ? "text-amber-600 dark:text-amber-400" : "text-emerald-600 dark:text-emerald-400"
              }`}>
                {deltaVolume > 0 ? `+${deltaVolume} dB` : `${deltaVolume} dB`}
              </span>
            </div>
            <span className="text-[9px] text-slate-400 dark:text-slate-500 block mt-0.5">
              Personal nominal: {activeBaseline.avgVolumeDb} dB
            </span>
          </div>

          {/* 3. Response Latency Delta */}
          <div className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-slate-100 dark:border-slate-800/80">
            <span className="text-[10px] font-bold text-slate-400 dark:text-slate-500 uppercase tracking-wider block">
              Response Delay
            </span>
            <div className="flex items-baseline justify-between mt-0.5">
              <span className="text-sm font-extrabold text-slate-800 dark:text-slate-100 font-mono">
                {measuredLatencyMs > 0 ? `${(measuredLatencyMs / 1000).toFixed(1)}s` : "0.9s"}
              </span>
              <span className={`text-xs font-bold ${
                deltaLatency > 1500 ? "text-rose-500 dark:text-rose-400" :
                deltaLatency > 800 ? "text-amber-600 dark:text-amber-400" : "text-emerald-600 dark:text-emerald-400"
              }`}>
                {deltaLatency > 0 ? `+${(deltaLatency / 1000).toFixed(1)}s Delay` : "Nominal"}
              </span>
            </div>
            <span className="text-[9px] text-slate-400 dark:text-slate-500 block mt-0.5">
              Personal nominal: {(activeBaseline.avgLatencyMs / 1000).toFixed(1)}s
            </span>
          </div>
        </div>
      </div>

      {/* Action Bar: Log to 7-Day DB & Calibration Simulator Controls */}
      <div className="pt-2 border-t border-slate-100 dark:border-slate-800/80 flex items-center justify-between flex-wrap gap-2 text-xs">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleLogTodaySession}
            disabled={loggedTodaySuccess}
            className={`px-3 py-1.5 rounded-xl font-bold text-xs transition-colors cursor-pointer flex items-center gap-1.5 ${
              loggedTodaySuccess
                ? "bg-emerald-600 text-white"
                : "bg-indigo-600 hover:bg-indigo-700 text-white shadow-xs"
            }`}
          >
            {loggedTodaySuccess ? (
              <>
                <CheckCircle2 className="w-3.5 h-3.5" />
                <span>Saved to 7-Day DB!</span>
              </>
            ) : (
              <>
                <Calendar className="w-3.5 h-3.5" />
                <span>Log Session to 7-Day History</span>
              </>
            )}
          </button>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleResetCalibration}
            className="px-2.5 py-1.5 rounded-xl bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-600 dark:text-slate-300 font-semibold border border-slate-200 dark:border-slate-700 text-[11px] transition-colors cursor-pointer flex items-center gap-1"
            title="Reset this driver's rolling profile to Day 1 onboarding"
          >
            <RefreshCw className="w-3 h-3" />
            <span>Reset Baseline to Day 1</span>
          </button>
        </div>
      </div>

      {/* 7-DAY BASELINE DATABASE MODAL / DRAWER */}
      <AnimatePresence>
        {showHistoryModal && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/60 backdrop-blur-xs">
            <motion.div
              initial={{ opacity: 0, scale: 0.95, y: 10 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.95, y: 10 }}
              className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl max-w-2xl w-full p-6 shadow-2xl overflow-hidden flex flex-col max-h-[85vh]"
            >
              <div className="flex items-center justify-between pb-4 border-b border-slate-100 dark:border-slate-800">
                <div className="flex items-center gap-2.5">
                  <div className="p-2 rounded-xl bg-indigo-50 dark:bg-indigo-950/60 text-indigo-600 dark:text-indigo-400">
                    <History className="w-5 h-5" />
                  </div>
                  <div>
                    <h3 className="font-extrabold text-slate-800 dark:text-slate-100 text-base">
                      {activeBaseline.driverName} · 7-Day Vocal Baseline DB
                    </h3>
                    <p className="text-xs text-slate-400 dark:text-slate-500">
                      {activeBaseline.archetypeDescription}
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setShowHistoryModal(false)}
                  className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>

              {/* 7-Day Stats Summary */}
              <div className="grid grid-cols-4 gap-2 my-4 p-3 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-slate-100 dark:border-slate-800 text-center">
                <div>
                  <span className="text-[10px] text-slate-400 uppercase font-bold block">Rolling Pitch</span>
                  <span className="text-sm font-extrabold text-slate-800 dark:text-slate-100 font-mono">{activeBaseline.avgPitchHz} Hz</span>
                </div>
                <div>
                  <span className="text-[10px] text-slate-400 uppercase font-bold block">Rolling Volume</span>
                  <span className="text-sm font-extrabold text-slate-800 dark:text-slate-100 font-mono">{activeBaseline.avgVolumeDb} dB</span>
                </div>
                <div>
                  <span className="text-[10px] text-slate-400 uppercase font-bold block">Rolling Latency</span>
                  <span className="text-sm font-extrabold text-slate-800 dark:text-slate-100 font-mono">{(activeBaseline.avgLatencyMs / 1000).toFixed(1)}s</span>
                </div>
                <div>
                  <span className="text-[10px] text-slate-400 uppercase font-bold block">Calib. Status</span>
                  <span className={`text-xs font-bold ${activeBaseline.isCalibrated ? "text-emerald-600 dark:text-emerald-400" : "text-amber-600 dark:text-amber-400"}`}>
                    {activeBaseline.isCalibrated ? "7/7 Days Ready" : `${activeBaseline.calibrationDays}/7 Days`}
                  </span>
                </div>
              </div>

              {/* Session Log Items */}
              <div className="flex-1 overflow-y-auto space-y-2 pr-1 min-h-[220px]">
                <h4 className="text-xs font-bold text-slate-400 uppercase tracking-wider mb-2">
                  Daily Check-In Timeline (Most Recent):
                </h4>
                {activeBaseline.recentSessions.slice().reverse().map((sess, idx) => (
                  <div
                    key={sess.sessionId || idx}
                    className="p-3 rounded-xl bg-white dark:bg-slate-800/70 border border-slate-200/80 dark:border-slate-700/80 flex items-center justify-between text-xs"
                  >
                    <div className="flex items-center gap-3">
                      <span className={`px-2 py-0.5 rounded font-mono font-bold text-[10px] ${
                        sess.warningTier === "green" ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300" :
                        sess.warningTier === "amber" ? "bg-amber-50 text-amber-700 dark:bg-amber-950 dark:text-amber-300" :
                        "bg-rose-50 text-rose-700 dark:bg-rose-950 dark:text-rose-300"
                      }`}>
                        Day {sess.dayNumber}
                      </span>
                      <div>
                        <div className="font-bold text-slate-700 dark:text-slate-200">{sess.date}</div>
                        <div className="text-[11px] text-slate-400 flex items-center gap-2">
                          <span>Pitch: {sess.pitchHz} Hz</span>
                          <span>·</span>
                          <span>Vol: {sess.volumeDb} dB</span>
                          <span>·</span>
                          <span>Latency: {(sess.latencyMs / 1000).toFixed(1)}s</span>
                        </div>
                      </div>
                    </div>

                    <div className="text-right">
                      <span className="font-extrabold text-sm font-mono text-slate-800 dark:text-slate-100">
                        {sess.readinessScore}%
                      </span>
                      <span className={`block text-[10px] font-bold uppercase ${
                        sess.warningTier === "green" ? "text-emerald-600" :
                        sess.warningTier === "amber" ? "text-amber-600" : "text-rose-600"
                      }`}>
                        {sess.warningTier}
                      </span>
                    </div>
                  </div>
                ))}
              </div>

              <div className="pt-4 border-t border-slate-100 dark:border-slate-800 flex justify-between items-center text-xs text-slate-400">
                <span>Stored locally in browser SQLite / LocalDB emulation</span>
                <button
                  type="button"
                  onClick={() => setShowHistoryModal(false)}
                  className="px-4 py-1.5 rounded-xl bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 font-bold"
                >
                  Close
                </button>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      {/* SHIFT CLEARANCE CERTIFICATE MODAL */}
      <AnimatePresence>
        {showClearanceModal && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/60 backdrop-blur-xs">
            <motion.div
              initial={{ opacity: 0, scale: 0.95, y: 10 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.95, y: 10 }}
              className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl max-w-lg w-full p-6 shadow-2xl overflow-hidden flex flex-col space-y-4"
            >
              <div className="flex items-center justify-between pb-3 border-b border-slate-100 dark:border-slate-800">
                <div className="flex items-center gap-2">
                  <ShieldCheck className="w-5 h-5 text-emerald-500" />
                  <h3 className="font-extrabold text-slate-800 dark:text-slate-100 text-base">
                    RTA Morning Shift Clearance Report
                  </h3>
                </div>
                <button
                  type="button"
                  onClick={() => setShowClearanceModal(false)}
                  className="p-1 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-slate-200"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>

              <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-100 dark:border-slate-800 space-y-2 text-xs">
                <div className="flex justify-between">
                  <span className="text-slate-400 font-medium">Driver Name:</span>
                  <span className="font-bold text-slate-800 dark:text-slate-100">{activeBaseline.driverName}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400 font-medium">Role:</span>
                  <span className="font-bold text-slate-800 dark:text-slate-100">{activeBaseline.driverRole}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400 font-medium">Evaluation Duration:</span>
                  <span className="font-bold text-slate-800 dark:text-slate-100">{formatTimer(sessionDurationSeconds)} ({turnsCount} Turns)</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400 font-medium">Fitness Index:</span>
                  <span className="font-bold font-mono text-slate-800 dark:text-slate-100">{readiness.score}% ({readiness.warningTier.toUpperCase()})</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400 font-medium">Bimodal Status:</span>
                  <span className="font-bold text-slate-800 dark:text-slate-100">{readiness.congruence}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400 font-medium">Baseline Shift (Δ):</span>
                  <span className="font-bold text-slate-800 dark:text-slate-100">
                    Pitch {deltaPitch > 0 ? `+${deltaPitch}%` : `${deltaPitch}%`} · Latency {(measuredLatencyMs / 1000).toFixed(1)}s
                  </span>
                </div>
              </div>

              <div className="p-3 rounded-xl bg-indigo-50/70 dark:bg-indigo-950/40 border border-indigo-100 dark:border-indigo-900/60 text-xs">
                <span className="font-bold text-indigo-900 dark:text-indigo-200 block mb-0.5">Dispatcher Directive:</span>
                <p className="text-indigo-700 dark:text-indigo-300 leading-relaxed font-medium">
                  {readiness.recommendation}
                </p>
              </div>

              <div className="flex gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => {
                    handleLogTodaySession();
                    setShowClearanceModal(false);
                  }}
                  className="flex-1 py-2 px-3 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs shadow-xs transition-colors"
                >
                  Confirm & Archive Clearance
                </button>
                <button
                  type="button"
                  onClick={() => setShowClearanceModal(false)}
                  className="py-2 px-4 rounded-xl bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 font-bold text-xs transition-colors"
                >
                  Dismiss
                </button>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

    </div>
  );
}
