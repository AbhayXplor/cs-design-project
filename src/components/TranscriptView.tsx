import { useState, useEffect, useRef, FormEvent } from "react";
import { motion, AnimatePresence } from "motion/react";
import { User, MessageSquare, Send, Languages, BookOpen, FileCheck } from "lucide-react";
import { TranscriptLine } from "../types";

interface TranscriptViewProps {
  transcripts: TranscriptLine[];
  isSpeaking: boolean;
  isListening: boolean;
  onSendMessage?: (text: string) => void;
  isConnected?: boolean;
  onOpenReport?: () => void;
}

const QUICK_TEST_PROMPTS = [
  { label: "Alert & Ready (+Fit)", text: "Good morning! Slept seven hours, vehicle inspected, ready for my morning shift." },
  { label: "Normal Venting (Test False Pos)", text: "The highway traffic was unbelievable this morning and the depot was completely packed!" },
  { label: "Masking Suspected (Test False Neg)", text: "I'm totally fine and ready to drive, don't worry about me at all." },
  { label: "Severe Fatigue (Amber/Red)", text: "Barely slept two hours last night... eyelids feeling so heavy and headache." },
  { label: "Cognitive Delay (Hesitation)", text: "Yeah... uh... what was the route again? I guess I'm okay to drive..." },
  { label: "Soft/Normal Speech (Low Volume)", text: "I am feeling normal today, ready for the routes." },
];

export default function TranscriptView({
  transcripts,
  isSpeaking,
  isListening,
  onSendMessage,
  isConnected,
  onOpenReport,
}: TranscriptViewProps) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const [inputText, setInputText] = useState("");

  // Auto scroll to bottom when transcripts or states change
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTo({
        top: scrollRef.current.scrollHeight,
        behavior: "smooth",
      });
    }
  }, [transcripts, isSpeaking, isListening]);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (inputText.trim() && onSendMessage) {
      onSendMessage(inputText);
      setInputText("");
    }
  };

  return (
    <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-100 dark:border-slate-800/80 p-6 shadow-sm flex flex-col h-full min-h-[360px] transition-colors" id="live-conversations-log">
      <div className="flex items-center justify-between mb-4 flex-wrap gap-2">
        <h2 className="text-xs font-bold text-slate-500 dark:text-slate-400 uppercase tracking-wider flex items-center gap-2">
          <MessageSquare className="w-4 h-4 text-indigo-500 dark:text-indigo-400" />
          <span>Live Conversation & Transcription</span>
        </h2>
        <div className="flex items-center gap-2">
          {onOpenReport && transcripts.length > 0 && (
            <button
              type="button"
              onClick={onOpenReport}
              className="inline-flex items-center gap-1.5 px-2.5 py-1 text-[11px] font-bold rounded-lg bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 border border-indigo-200/60 dark:border-indigo-800 hover:bg-indigo-100 dark:hover:bg-indigo-900/60 transition-colors cursor-pointer"
            >
              <FileCheck className="w-3.5 h-3.5 text-indigo-600 dark:text-indigo-400" />
              <span>View Full Report</span>
            </button>
          )}
          <span className="text-[11px] text-slate-400 dark:text-slate-500 font-medium">
            {transcripts.length} message{transcripts.length === 1 ? "" : "s"}
          </span>
        </div>
      </div>

      {/* Transcript Log Box */}
      <div
        ref={scrollRef}
        className="flex-1 overflow-y-auto space-y-4 pr-1 min-h-[220px] max-h-[380px] scrollbar-thin"
      >
        <AnimatePresence initial={false}>
          {transcripts.length > 0 ? (
            transcripts.map((line, idx) => {
              const isUser = line.sender === "user";
              return (
                <motion.div
                  key={line.id || `line-${idx}-${line.timestamp}`}
                  initial={{ opacity: 0, y: 12, scale: 0.98 }}
                  animate={{ opacity: 1, y: 0, scale: 1 }}
                  exit={{ opacity: 0, scale: 0.95 }}
                  className={`flex gap-3 max-w-[85%] ${isUser ? "ml-auto flex-row-reverse" : "mr-auto"}`}
                >
                  {/* Avatar bubble */}
                  <div className={`w-8 h-8 rounded-full flex items-center justify-center shrink-0 shadow-sm border ${
                    isUser
                      ? "bg-indigo-50 dark:bg-indigo-950/50 text-indigo-600 dark:text-indigo-400 border-indigo-100 dark:border-indigo-900"
                      : "bg-teal-50 dark:bg-teal-950/50 text-teal-600 dark:text-teal-400 border-teal-100 dark:border-teal-900"
                  }`}>
                    {isUser ? (
                      <User className="w-4 h-4" />
                    ) : (
                      <svg className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                        <circle cx="12" cy="12" r="10" />
                        <path d="M8 12h.01M12 12h.01M16 12h.01" strokeLinecap="round" strokeLinejoin="round" />
                      </svg>
                    )}
                  </div>

                  {/* Message Bubble */}
                  <div className={`p-4 rounded-2xl text-sm leading-relaxed ${
                    isUser
                      ? "bg-indigo-600 text-white rounded-tr-none shadow-sm shadow-indigo-100 dark:shadow-none"
                      : "bg-slate-50 dark:bg-slate-800/80 text-slate-800 dark:text-slate-100 rounded-tl-none border border-slate-100 dark:border-slate-700/60"
                  }`}>
                    {/* Primary text */}
                    <p className="whitespace-pre-wrap select-text font-medium">{line.text}</p>

                    {/* Phonetic transliteration (for Kannada / non-Latin scripts) */}
                    {line.transliteration && line.transliteration !== line.text && (
                      <div className={`mt-2 pt-2 border-t text-xs ${
                        isUser ? "border-indigo-500/60 text-indigo-100" : "border-slate-200/70 dark:border-slate-700 text-slate-600 dark:text-slate-300"
                      }`}>
                        <div className="flex items-center gap-1.5 mb-0.5 text-[10px] uppercase font-bold tracking-wider opacity-80">
                          <BookOpen className="w-3 h-3" />
                          <span>Phonetic Pronunciation:</span>
                        </div>
                        <p className="italic font-mono text-[12px]">{line.transliteration}</p>
                      </div>
                    )}

                    {/* English Translation */}
                    {line.translation && line.translation !== line.text && (
                      <div className={`mt-2 pt-2 border-t text-xs ${
                        isUser ? "border-indigo-500/60 text-indigo-100" : "border-slate-200/70 dark:border-slate-700 text-slate-700 dark:text-slate-200"
                      }`}>
                        <div className="flex items-center gap-1.5 mb-0.5 text-[10px] uppercase font-bold tracking-wider opacity-80">
                          <Languages className="w-3 h-3" />
                          <span>English Translation:</span>
                        </div>
                        <p className="font-semibold text-[12px]">{line.translation}</p>
                      </div>
                    )}

                    {/* Turn Affective & Vocal Prosody Tag */}
                    {isUser && line.emotion && (
                      <div className="mt-2.5 pt-2 border-t border-indigo-500/40 flex items-center justify-between flex-wrap gap-1.5 text-[10px]">
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <span className="font-bold px-1.5 py-0.5 rounded bg-indigo-700/60 text-indigo-100 capitalize">
                            {line.emotion} ({line.confidence ? `${Math.round(line.confidence * 100)}%` : "90%"})
                          </span>
                          {line.pitchCue && (
                            <span className="px-1.5 py-0.5 rounded bg-indigo-800/60 text-indigo-200 font-mono">
                              Pitch: {line.pitchCue}
                            </span>
                          )}
                          {line.energyCue && (
                            <span className="px-1.5 py-0.5 rounded bg-indigo-800/60 text-indigo-200 font-mono">
                              Energy: {line.energyCue}
                            </span>
                          )}
                        </div>
                        {line.congruence && (
                          <span className="font-semibold text-indigo-200 text-[9px] uppercase tracking-wider">
                            {line.congruence}
                          </span>
                        )}
                      </div>
                    )}

                    <div className="flex items-center justify-between gap-2 mt-2">
                      {line.detectedLanguage && (
                        <span className={`text-[10px] px-2 py-0.5 rounded-full font-semibold ${
                          isUser ? "bg-indigo-500 text-indigo-100" : "bg-slate-200/80 dark:bg-slate-700 text-slate-600 dark:text-slate-300"
                        }`}>
                          {line.detectedLanguage}
                        </span>
                      )}
                      <span className={`block text-[10px] ${isUser ? "text-indigo-200" : "text-slate-400 dark:text-slate-500"} text-right font-medium ml-auto`}>
                        {new Date(line.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}
                      </span>
                    </div>
                  </div>
                </motion.div>
              );
            })
          ) : (
            <motion.div
              key="empty-transcript-state"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="flex flex-col items-center justify-center h-full py-12 text-center text-slate-400 dark:text-slate-500"
            >
              <MessageSquare className="w-12 h-12 stroke-[1] text-slate-300 dark:text-slate-600 mb-2" />
              <p className="text-sm font-semibold text-slate-500 dark:text-slate-400">Ready for Conversation</p>
              <p className="text-xs text-slate-400 dark:text-slate-500 max-w-xs mt-1">
                Speak into your microphone or try one of the quick test prompts below.
              </p>
            </motion.div>
          )}

          {/* User speaking indicator */}
          {isListening && (
            <motion.div
              key="user-speaking-indicator"
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -5 }}
              className="flex gap-3 max-w-[85%] ml-auto flex-row-reverse items-center"
            >
              <div className="w-8 h-8 rounded-full bg-indigo-50 dark:bg-indigo-950/50 border border-indigo-100 dark:border-indigo-900 text-indigo-600 dark:text-indigo-400 flex items-center justify-center shrink-0">
                <User className="w-4 h-4" />
              </div>
              <div className="bg-indigo-50/50 dark:bg-indigo-950/40 border border-indigo-100/30 dark:border-indigo-900/40 text-indigo-600 dark:text-indigo-300 py-3 px-4 rounded-2xl rounded-tr-none text-xs flex items-center gap-1.5 font-medium">
                <span className="relative flex h-2 w-2">
                  <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-indigo-400 opacity-75"></span>
                  <span className="relative inline-flex rounded-full h-2 w-2 bg-indigo-500"></span>
                </span>
                <span>You are speaking...</span>
              </div>
            </motion.div>
          )}

          {/* Agent speaking indicator */}
          {isSpeaking && transcripts.length > 0 && transcripts[transcripts.length - 1].sender !== "agent" && (
            <motion.div
              key="agent-speaking-indicator"
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -5 }}
              className="flex gap-3 max-w-[85%] mr-auto items-center"
            >
              <div className="w-8 h-8 rounded-full bg-teal-50 dark:bg-teal-950/50 border border-teal-100 dark:border-teal-900 text-teal-600 dark:text-teal-400 flex items-center justify-center shrink-0">
                <svg className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                  <circle cx="12" cy="12" r="10" />
                  <path d="M8 12h.01M12 12h.01M16 12h.01" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </div>
              <div className="bg-teal-50 dark:bg-teal-950/40 border border-teal-100 dark:border-teal-900/40 text-teal-700 dark:text-teal-300 py-3 px-4 rounded-2xl rounded-tl-none text-xs flex items-center gap-1.5 font-medium">
                <span className="relative flex h-2 w-2">
                  <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-teal-400 opacity-75"></span>
                  <span className="relative inline-flex rounded-full h-2 w-2 bg-teal-500"></span>
                </span>
                <span>Agent is responding...</span>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {/* Quick Test Chips & Manual Text Input */}
      <div className="mt-4 pt-4 border-t border-slate-100 dark:border-slate-800/80 flex flex-col gap-2.5">
        <div className="flex items-center gap-1.5 overflow-x-auto pb-1 text-xs">
          <span className="text-[11px] font-semibold text-slate-400 dark:text-slate-500 shrink-0">Quick test:</span>
          {QUICK_TEST_PROMPTS.map((prompt, i) => (
            <button
              key={`quick-prompt-${i}-${prompt.label}`}
              type="button"
              onClick={() => onSendMessage && onSendMessage(prompt.text)}
              className="px-2.5 py-1 rounded-lg bg-slate-50 dark:bg-slate-800/80 hover:bg-indigo-50 dark:hover:bg-indigo-950/50 hover:text-indigo-600 dark:hover:text-indigo-300 text-slate-600 dark:text-slate-300 border border-slate-200/60 dark:border-slate-700/60 text-[11px] font-medium whitespace-nowrap transition-colors duration-150"
            >
              {prompt.label}
            </button>
          ))}
        </div>

        {onSendMessage && (
          <form onSubmit={handleSubmit} className="flex gap-2">
            <input
              type="text"
              value={inputText}
              onChange={(e) => setInputText(e.target.value)}
              placeholder={isConnected ? "Or type a message to the agent..." : "Connect session to chat or speak..."}
              className="flex-1 bg-slate-50 dark:bg-slate-800/60 border border-slate-200/80 dark:border-slate-700/80 rounded-xl px-3.5 py-2 text-xs text-slate-800 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition-all"
              id="input-text-message"
            />
            <button
              type="submit"
              disabled={!inputText.trim()}
              className="bg-indigo-600 hover:bg-indigo-700 disabled:opacity-40 text-white px-3.5 py-2 rounded-xl text-xs font-semibold flex items-center gap-1 transition-all shadow-sm shadow-indigo-100 dark:shadow-none cursor-pointer"
              id="btn-send-message"
            >
              <Send className="w-3.5 h-3.5" />
              <span>Send</span>
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
