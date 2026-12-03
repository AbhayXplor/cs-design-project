import { motion } from "motion/react";
import { Mic, MicOff, Volume2 } from "lucide-react";
import { ConnectionStatus } from "../types";

interface VoiceOrbProps {
  status: ConnectionStatus;
  isSpeaking: boolean;
  isListening: boolean;
  isMicActive?: boolean;
}

export default function VoiceOrb({ status, isSpeaking, isListening, isMicActive = true }: VoiceOrbProps) {
  // Determine state styling and animation properties
  const getOrbColor = () => {
    switch (status) {
      case "disconnected":
        return "from-slate-400 to-slate-500 shadow-slate-200";
      case "connecting":
        return "from-indigo-400 to-violet-500 animate-pulse shadow-indigo-200";
      case "error":
        return "from-rose-400 to-rose-600 shadow-rose-200";
      case "connected":
        if (isSpeaking) {
          return "from-emerald-400 to-teal-500 shadow-emerald-200";
        }
        if (isListening) {
          return "from-sky-400 to-blue-500 shadow-sky-200";
        }
        return "from-violet-400 to-indigo-500 shadow-indigo-100";
    }
  };

  const getStatusText = () => {
    switch (status) {
      case "disconnected":
        return "Off-line";
      case "connecting":
        return "Waking up...";
      case "error":
        return "Connection Lost";
      case "connected":
        if (isSpeaking) return "Agent Speaking";
        if (isListening) return "Listening to you...";
        return isMicActive ? "Ready - Start speaking!" : "Ready - Send prompt or text";
    }
  };

  // Pulse animation configurations
  const orbScale = isSpeaking ? [1, 1.15, 1] : isListening ? [1, 1.08, 1] : [1, 1.03, 1];
  const orbTransition = {
    duration: isSpeaking ? 1.2 : isListening ? 1.8 : 3,
    repeat: Infinity,
    ease: "easeInOut"
  };

  return (
    <div className="flex flex-col items-center justify-center py-6 px-4" id="voice-orb-container">
      <div className="relative w-48 h-48 flex items-center justify-center">
        {/* Outer glowing pulsing circles */}
        {status === "connected" && (
          <>
            <motion.div
              animate={{
                scale: isSpeaking ? [1.1, 1.5, 1.1] : isListening ? [1.05, 1.25, 1.05] : [1.02, 1.1, 1.02],
                opacity: isSpeaking ? [0.15, 0.4, 0.15] : [0.1, 0.25, 0.1],
              }}
              transition={{
                duration: isSpeaking ? 1.5 : 2.5,
                repeat: Infinity,
                ease: "easeInOut",
              }}
              className={`absolute inset-0 rounded-full bg-gradient-to-tr ${getOrbColor()} blur-xl`}
            />
            <motion.div
              animate={{
                scale: isSpeaking ? [1.2, 1.8, 1.2] : isListening ? [1.1, 1.4, 1.1] : [1, 1, 1],
                opacity: isSpeaking ? [0.05, 0.2, 0.05] : [0.02, 0.1, 0.02],
              }}
              transition={{
                duration: isSpeaking ? 2 : 3,
                repeat: Infinity,
                ease: "easeInOut",
              }}
              className={`absolute inset-0 rounded-full bg-gradient-to-tr ${getOrbColor()} blur-2xl`}
            />
          </>
        )}

        {/* Central Orb */}
        <motion.div
          animate={{ scale: orbScale }}
          transition={orbTransition}
          className={`relative z-10 w-36 h-36 rounded-full bg-gradient-to-tr ${getOrbColor()} shadow-2xl flex flex-col items-center justify-center text-white transition-all duration-500`}
        >
          {/* Audio Waveform SVG Overlay for dynamic feel */}
          {status === "connected" && (isSpeaking || isListening) && (
            <svg
              className="absolute inset-0 w-full h-full opacity-30 animate-[spin_20s_linear_infinite]"
              viewBox="0 0 100 100"
            >
              <circle
                cx="50"
                cy="50"
                r="44"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeDasharray="6 12 18 4"
              />
              <circle
                cx="50"
                cy="50"
                r="38"
                fill="none"
                stroke="currentColor"
                strokeWidth="1"
                strokeDasharray="24 10"
              />
            </svg>
          )}

          <div className="flex flex-col items-center gap-1">
            {status === "disconnected" && <MicOff className="w-10 h-10 text-slate-100 opacity-80" />}
            {status === "connecting" && (
              <svg className="animate-spin h-8 w-8 text-white" fill="none" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
              </svg>
            )}
            {status === "error" && <MicOff className="w-10 h-10 text-rose-100" />}
            {status === "connected" && (
              isSpeaking ? (
                <Volume2 className="w-12 h-12 text-teal-50" />
              ) : (
                <Mic className={`w-12 h-12 text-sky-50 ${isListening ? "animate-pulse" : ""}`} />
              )
            )}
          </div>
        </motion.div>
      </div>

      <div className="mt-4 text-center">
        <h3 className="text-xl font-bold text-slate-800 dark:text-slate-100 tracking-tight transition-colors duration-300">
          {getStatusText()}
        </h3>
        {status === "connected" && !isSpeaking && !isListening && (
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 max-w-xs leading-normal">
            Microphone is active. Say hello, or share how your morning is going.
          </p>
        )}
      </div>
    </div>
  );
}
