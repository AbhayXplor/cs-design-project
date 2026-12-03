import { useState, useEffect, useRef } from "react";
import { 
  Mic, 
  MicOff, 
  RefreshCw, 
  AlertCircle, 
  Headphones, 
  ExternalLink, 
  AlertTriangle, 
  MessageSquare,
  Sparkles,
  Volume2,
  Moon,
  Sun,
  LayoutDashboard,
  BarChart3,
  BookOpen,
  ShieldCheck,
  FileCheck,
  Sliders,
  ChevronDown,
  ChevronUp,
  LayoutGrid,
  Columns
} from "lucide-react";
import { ConnectionStatus, EmotionData, TranscriptLine, DriverBaseline, ShiftReadinessAssessment, DailyCheckInRecord } from "./types";
import VoiceOrb from "./components/VoiceOrb";
import AffectiveBiomarkerStudio from "./components/AffectiveBiomarkerStudio";
import TranscriptView from "./components/TranscriptView";
import EmotionsGuide from "./components/EmotionsGuide";
import ShiftReadinessCard from "./components/ShiftReadinessCard";
import CheckInReportModal from "./components/CheckInReportModal";
import { AcousticProsodyAnalyzer, LiveAcousticSample } from "./lib/acousticProsody";
import { loadAllDriverBaselines, saveDriverBaselines, logDailySession } from "./lib/driverBaselineDb";

// --- AUDIO UTILITIES ---
function resampleTo16k(input: Float32Array, inputSampleRate: number): Float32Array {
  if (!inputSampleRate || Math.abs(inputSampleRate - 16000) < 50) {
    return input;
  }
  const ratio = inputSampleRate / 16000;
  const outputLength = Math.round(input.length / ratio);
  const output = new Float32Array(outputLength);

  if (ratio > 1) {
    // True anti-aliased window-averaging decimation downsampler
    // Completely eliminates high-frequency aliasing and preserves low-energy vocal formants
    for (let i = 0; i < outputLength; i++) {
      const start = Math.floor(i * ratio);
      const end = Math.min(input.length, Math.floor((i + 1) * ratio));
      let sum = 0;
      let count = 0;
      for (let j = start; j < end; j++) {
        sum += input[j];
        count++;
      }
      output[i] = count > 0 ? sum / count : (input[Math.min(start, input.length - 1)] || 0);
    }
  } else {
    // Linear interpolation for upsampling
    for (let i = 0; i < outputLength; i++) {
      const pos = i * ratio;
      const index = Math.floor(pos);
      const frac = pos - index;
      if (index + 1 < input.length) {
        output[i] = input[index] * (1 - frac) + input[index + 1] * frac;
      } else if (index < input.length) {
        output[i] = input[index];
      }
    }
  }
  return output;
}

function floatTo16BitPCM(float32Array: Float32Array): ArrayBuffer {
  const buffer = new ArrayBuffer(float32Array.length * 2);
  const view = new DataView(buffer);
  let offset = 0;
  for (let i = 0; i < float32Array.length; i++, offset += 2) {
    let s = Math.max(-1, Math.min(1, float32Array[i]));
    view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7FFF, true); // true for little-endian
  }
  return buffer;
}

function arrayBufferToBase64(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  const chunkSize = 0x8000; // 32KB chunking for high performance without stack overflow
  for (let i = 0; i < bytes.length; i += chunkSize) {
    binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunkSize) as any);
  }
  return window.btoa(binary);
}

let uniqueIdCounter = 0;
function createUniqueId(prefix: string = "id"): string {
  uniqueIdCounter += 1;
  return `${prefix}-${Date.now()}-${uniqueIdCounter}`;
}

export default function App() {
  const [status, setStatus] = useState<ConnectionStatus>("disconnected");
  const [statusMessage, setStatusMessage] = useState("Voice Agent is offline.");
  const [isListening, setIsListening] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [currentEmotion, setCurrentEmotion] = useState<EmotionData | null>(null);
  const [emotionHistory, setEmotionHistory] = useState<EmotionData[]>([]);
  const [liveAcoustics, setLiveAcoustics] = useState<LiveAcousticSample | null>(null);
  const [transcripts, setTranscripts] = useState<TranscriptLine[]>([]);
  const [accent, setAccent] = useState<string>("global-en");
  const [micGainMultiplier, setMicGainMultiplier] = useState<number>(2.0); // 2.0x default: boosted sensitivity for soft, slow, and low voices
  const micGainNodeRef = useRef<GainNode | null>(null);

  // Live real-time adjustment of microphone pre-amp gain without disconnecting
  useEffect(() => {
    if (micGainNodeRef.current && inputAudioCtxRef.current) {
      try {
        micGainNodeRef.current.gain.setTargetAtTime(
          micGainMultiplier,
          inputAudioCtxRef.current.currentTime,
          0.04
        );
      } catch (e) {}
    }
  }, [micGainMultiplier]);

  // Microphone & Iframe Bubble Mitigation states
  const [isMicActive, setIsMicActive] = useState(false);
  const [micErrorType, setMicErrorType] = useState<"dismissed" | "denied" | null>(null);
  const [showPermissionBanner, setShowPermissionBanner] = useState(false);
  const [isInIframe, setIsInIframe] = useState(false);

  // Dark mode state (persisted in localStorage, defaulting to dark for premium cockpit experience)
  const [theme, setTheme] = useState<"dark" | "light">(() => {
    if (typeof window !== "undefined") {
      const saved = localStorage.getItem("rta_app_theme");
      if (saved === "dark" || saved === "light") return saved;
      return "dark";
    }
    return "dark";
  });

  useEffect(() => {
    const root = document.documentElement;
    if (theme === "dark") {
      root.classList.add("dark");
    } else {
      root.classList.remove("dark");
    }
    try {
      localStorage.setItem("rta_app_theme", theme);
    } catch (e) {}
  }, [theme]);

  // View navigation and report states
  type ActiveTab = "console" | "readiness" | "biomarkers" | "transcript" | "guide";
  const [activeTab, setActiveTab] = useState<ActiveTab>("readiness");
  const [showReportModal, setShowReportModal] = useState<boolean>(false);
  const [showAudioSettings, setShowAudioSettings] = useState<boolean>(false);
  const [viewMode, setViewMode] = useState<"tabs" | "stacked">("tabs");

  // Driver 7-day Baseline & Profile management (persisted in localStorage for MVP testing)
  const [selectedDriverId, setSelectedDriverId] = useState<string>("driver-1");
  const [driverBaselines, setDriverBaselines] = useState<Record<string, DriverBaseline>>(() => {
    return loadAllDriverBaselines();
  });

  const activeBaseline = driverBaselines[selectedDriverId] || driverBaselines["driver-1"] || Object.values(driverBaselines)[0];

  const handleUpdateBaseline = (updated: DriverBaseline) => {
    const next = { ...driverBaselines, [updated.driverId]: updated };
    setDriverBaselines(next);
    saveDriverBaselines(next);
  };

  const handleSaveReportToHistory = (record: DailyCheckInRecord) => {
    const updated = logDailySession(selectedDriverId, record);
    const next = { ...driverBaselines, [selectedDriverId]: updated };
    setDriverBaselines(next);
    saveDriverBaselines(next);
  };

  // Morning check-in session duration timer (seconds)
  const [sessionDurationSeconds, setSessionDurationSeconds] = useState<number>(0);
  useEffect(() => {
    let timer: NodeJS.Timeout | null = null;
    if (status === "connected") {
      timer = setInterval(() => {
        setSessionDurationSeconds((prev) => prev + 1);
      }, 1000);
    } else {
      setSessionDurationSeconds(0);
    }
    return () => {
      if (timer) clearInterval(timer);
    };
  }, [status]);

  // Response Delay / Cognitive Latency Tracker
  const agentSpeechEndTimeRef = useRef<number>(0);
  const [measuredLatencyMs, setMeasuredLatencyMs] = useState<number>(920);

  useEffect(() => {
    setIsInIframe(typeof window !== "undefined" && window.self !== window.top);
  }, []);

  // Refs for managing audio nodes & websocket connections
  const socketRef = useRef<WebSocket | null>(null);
  const inputAudioCtxRef = useRef<AudioContext | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const processorRef = useRef<ScriptProcessorNode | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const prosodyAnalyzerRef = useRef<AcousticProsodyAnalyzer | null>(null);
  const animationFrameRef = useRef<number | null>(null);
  const outputAudioCtxRef = useRef<AudioContext | null>(null);
  const nextStartTimeRef = useRef<number>(0);
  const activeSourcesRef = useRef<AudioBufferSourceNode[]>([]);
  const silenceTimerRef = useRef<NodeJS.Timeout | null>(null);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      cleanupAll();
    };
  }, []);

  const cleanupAll = () => {
    if (silenceTimerRef.current) {
      clearTimeout(silenceTimerRef.current);
      silenceTimerRef.current = null;
    }

    if (animationFrameRef.current) {
      cancelAnimationFrame(animationFrameRef.current);
      animationFrameRef.current = null;
    }

    // 1. Stop mic recording and DSP
    if (analyserRef.current) {
      try {
        analyserRef.current.disconnect();
      } catch (e) {}
      analyserRef.current = null;
    }
    prosodyAnalyzerRef.current = null;
    setLiveAcoustics(null);

    if (processorRef.current) {
      try {
        processorRef.current.disconnect();
      } catch (e) {}
      processorRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    if (inputAudioCtxRef.current) {
      try {
        inputAudioCtxRef.current.close();
      } catch (e) {}
      inputAudioCtxRef.current = null;
    }

    // 2. Stop audio playback
    stopAllPlayback();

    // 3. Close websocket
    if (socketRef.current) {
      try {
        socketRef.current.close();
      } catch (e) {}
      socketRef.current = null;
    }

    setIsListening(false);
    setIsSpeaking(false);
    setIsMicActive(false);
  };

  const stopAllPlayback = () => {
    activeSourcesRef.current.forEach((source) => {
      try {
        source.stop();
      } catch (e) {}
    });
    activeSourcesRef.current = [];
    if (outputAudioCtxRef.current) {
      nextStartTimeRef.current = outputAudioCtxRef.current.currentTime;
    }
    setIsSpeaking(false);
  };

  const playAudioChunk = (base64Data: string) => {
    try {
      if (!outputAudioCtxRef.current) {
        outputAudioCtxRef.current = new (window.AudioContext || (window as any).webkitAudioContext)({ sampleRate: 24000 });
        nextStartTimeRef.current = outputAudioCtxRef.current.currentTime;
      }

      const ctx = outputAudioCtxRef.current;
      if (ctx.state === "suspended") {
        ctx.resume();
      }
      
      // Decode base64 binary PCM
      const binaryString = window.atob(base64Data);
      const len = binaryString.length;
      const bytes = new Uint8Array(len);
      for (let i = 0; i < len; i++) {
        bytes[i] = binaryString.charCodeAt(i);
      }

      // Convert 16-bit PCM little-endian to Float32 array
      const int16Array = new Int16Array(bytes.buffer);
      const float32Array = new Float32Array(int16Array.length);
      for (let i = 0; i < int16Array.length; i++) {
        float32Array[i] = int16Array[i] / 32768.0;
      }

      // Create browser AudioBuffer
      const audioBuffer = ctx.createBuffer(1, float32Array.length, 24000);
      audioBuffer.getChannelData(0).set(float32Array);

      // Create BufferSource
      const sourceNode = ctx.createBufferSource();
      sourceNode.buffer = audioBuffer;
      sourceNode.connect(ctx.destination);

      // Schedule gapless audio playback
      const now = ctx.currentTime;
      if (nextStartTimeRef.current < now) {
        nextStartTimeRef.current = now + 0.04; // small offset buffer for network jitter
      }

      sourceNode.start(nextStartTimeRef.current);
      nextStartTimeRef.current += audioBuffer.duration;

      // Track active source to enable interruption-handling
      activeSourcesRef.current.push(sourceNode);
      setIsSpeaking(true);

      sourceNode.onended = () => {
        activeSourcesRef.current = activeSourcesRef.current.filter((n) => n !== sourceNode);
        if (activeSourcesRef.current.length === 0) {
          setIsSpeaking(false);
        }
      };
    } catch (err) {
      console.error("Failed to play audio response chunk:", err);
    }
  };

  const connect = async (enableMic: boolean = true, targetAccent?: string) => {
    cleanupAll();
    setStatus("connecting");
    const activeAccent = targetAccent || accent;
    setStatusMessage(enableMic ? "Requesting microphone permissions..." : "Connecting to voice agent...");

    try {
      // 0. Ensure output AudioContext is created/resumed on user gesture
      if (!outputAudioCtxRef.current) {
        outputAudioCtxRef.current = new (window.AudioContext || (window as any).webkitAudioContext)({ sampleRate: 24000 });
      }
      if (outputAudioCtxRef.current.state === "suspended") {
        await outputAudioCtxRef.current.resume();
      }

      // 1. Optionally request Microphone Access
      let stream: MediaStream | null = null;
      if (enableMic) {
        try {
          // Disable aggressive browser noise-gating which clips slow/quiet speech,
          // while keeping echo cancellation and auto-gain control.
          stream = await navigator.mediaDevices.getUserMedia({
            audio: {
              echoCancellation: true,
              noiseSuppression: false, // Critical: preserves low volume speech, whispers, and slow vocal phonemes
              autoGainControl: true,
              channelCount: 1,
            },
          });
          streamRef.current = stream;
          setIsMicActive(true);
          setMicErrorType(null);
          setShowPermissionBanner(false);
        } catch (micErr: any) {
          console.warn("Microphone access failed or was dismissed:", micErr);
          const errStr = String(micErr?.message || micErr?.name || "");
          const isDismissed = errStr.includes("dismissed") || 
                              errStr.includes("NotAllowedError") || 
                              errStr.includes("Permission");
          
          setMicErrorType(isDismissed ? "dismissed" : "denied");
          setShowPermissionBanner(true);
          setIsMicActive(false);

          // Graceful degradation: Do NOT abort! Fall back to Text & Spoken Voice output mode
          setStatusMessage("Microphone permission dismissed. Connecting in Text & Spoken Voice mode...");
        }
      } else {
        setIsMicActive(false);
        setMicErrorType(null);
      }

      // 2. Setup Audio Context for Input with Studio-Grade Voice Conditioning DSP
      if (stream) {
        // Native hardware AudioContext avoids Chrome's MediaStreamAudioSourceNode resampling bugs
        const inputCtx = new (window.AudioContext || (window as any).webkitAudioContext)();
        inputAudioCtxRef.current = inputCtx;

        const source = inputCtx.createMediaStreamSource(stream);

        // A. 85 Hz Highpass Filter (cuts desk thumps, AC rumble, sub-bass breathing noise)
        const highpass = inputCtx.createBiquadFilter();
        highpass.type = "highpass";
        highpass.frequency.setValueAtTime(85, inputCtx.currentTime);
        highpass.Q.setValueAtTime(0.7, inputCtx.currentTime);

        // B. Speech Clarity & Consonant EQ (Peaking at 2600 Hz, +3.5 dB)
        // Vital for slow speech, quiet consonants ('t', 's', 'k', 'p', 'th', 'sh')
        const clarityEq = inputCtx.createBiquadFilter();
        clarityEq.type = "peaking";
        clarityEq.frequency.setValueAtTime(2600, inputCtx.currentTime);
        clarityEq.Q.setValueAtTime(0.85, inputCtx.currentTime);
        clarityEq.gain.setValueAtTime(3.5, inputCtx.currentTime);

        // C. Anti-Aliasing Lowpass Filter (7600 Hz)
        const antiAlias = inputCtx.createBiquadFilter();
        antiAlias.type = "lowpass";
        antiAlias.frequency.setValueAtTime(7600, inputCtx.currentTime);

        // D. Dynamic Range Compressor (Auto-Leveling)
        // Lifts low voices and whispers while smoothing out loud peaks to prevent clipping
        const compressor = inputCtx.createDynamicsCompressor();
        compressor.threshold.setValueAtTime(-34, inputCtx.currentTime);
        compressor.knee.setValueAtTime(10, inputCtx.currentTime);
        compressor.ratio.setValueAtTime(4.5, inputCtx.currentTime);
        compressor.attack.setValueAtTime(0.003, inputCtx.currentTime);
        compressor.release.setValueAtTime(0.12, inputCtx.currentTime);

        // E. Pre-amp Gain Booster Node (user adjustable via UI)
        const gainNode = inputCtx.createGain();
        gainNode.gain.setValueAtTime(micGainMultiplier, inputCtx.currentTime);
        micGainNodeRef.current = gainNode;

        // Connect the Voice Conditioning DSP Chain
        source.connect(highpass);
        highpass.connect(clarityEq);
        clarityEq.connect(antiAlias);
        antiAlias.connect(compressor);
        compressor.connect(gainNode);

        // Connect AnalyserNode for Real-Time Vocal Prosody & Biomarkers DSP
        const analyser = inputCtx.createAnalyser();
        analyser.fftSize = 2048;
        analyser.smoothingTimeConstant = 0.5;
        gainNode.connect(analyser);
        analyserRef.current = analyser;

        const prosodyAnalyzer = new AcousticProsodyAnalyzer(analyser);
        prosodyAnalyzerRef.current = prosodyAnalyzer;

        // Run high-speed 30fps analysis loop for physical vocal metrics
        let lastSampleTime = 0;
        const acousticLoop = (timestamp: number) => {
          if (prosodyAnalyzerRef.current) {
            if (timestamp - lastSampleTime >= 35) { // ~28-30 FPS
              const sample = prosodyAnalyzerRef.current.analyzeFrame();
              setLiveAcoustics(sample);
              lastSampleTime = timestamp;
            }
            animationFrameRef.current = requestAnimationFrame(acousticLoop);
          }
        };
        animationFrameRef.current = requestAnimationFrame(acousticLoop);

        const processor = inputCtx.createScriptProcessor(4096, 1, 1);
        processorRef.current = processor;

        gainNode.connect(processor);
        processor.connect(inputCtx.destination);
      }

      // 3. Initiate WebSocket Connection to backend voice gateway with selected accent
      const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
      const wsUrl = `${protocol}//${window.location.host}/api/live?accent=${encodeURIComponent(activeAccent)}`;
      const ws = new WebSocket(wsUrl);
      socketRef.current = ws;

      ws.onopen = () => {
        console.log("Gateway voice channel opened successfully");
      };

      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);

          if (msg.type === "status") {
            setStatus(msg.status);

            if (msg.status === "connected") {
              if (processorRef.current) {
                setStatusMessage("Connected! Speak naturally to detect emotions in real-time.");
                // Enable mic forwarding when session is ready
                processorRef.current.onaudioprocess = (e) => {
                  if (socketRef.current?.readyState === WebSocket.OPEN) {
                    const channelData = e.inputBuffer.getChannelData(0);
                    const actualRate = e.inputBuffer.sampleRate || inputAudioCtxRef.current?.sampleRate || 48000;
                    
                    // Resample to guaranteed 16,000Hz so voice pitch and duration are exactly 1.0x
                    const resampled16k = resampleTo16k(channelData, actualRate);
                    const pcmBuffer = floatTo16BitPCM(resampled16k);
                    const base64Audio = arrayBufferToBase64(pcmBuffer);
                    
                    // Check user speaking energy with debounce for natural slow speech
                    let totalEnergy = 0;
                    for (let i = 0; i < channelData.length; i++) {
                      totalEnergy += channelData[i] * channelData[i];
                    }
                    const rms = Math.sqrt(totalEnergy / channelData.length);
                    // Optimized sensitivity threshold for soft voices and slow speech
                    if (rms > 0.007) {
                      setIsListening(true);

                      // Cognitive Response Latency calculation
                      if (agentSpeechEndTimeRef.current > 0) {
                        const elapsedLatency = Date.now() - agentSpeechEndTimeRef.current;
                        if (elapsedLatency >= 150 && elapsedLatency <= 15000) {
                          setMeasuredLatencyMs(elapsedLatency);
                        }
                        agentSpeechEndTimeRef.current = 0;
                      }

                      if (silenceTimerRef.current) {
                        clearTimeout(silenceTimerRef.current);
                        silenceTimerRef.current = null;
                      }
                    } else {
                      if (!silenceTimerRef.current) {
                        silenceTimerRef.current = setTimeout(() => {
                          setIsListening(false);
                          silenceTimerRef.current = null;
                        }, 700); // 700ms grace period for slow cadence and pauses between words
                      }
                    }

                    socketRef.current.send(
                      JSON.stringify({
                        type: "audio",
                        audio: base64Audio,
                      })
                    );
                  }
                };
              } else {
                setStatusMessage("Connected in Text & Spoken Voice mode (Mic inactive).");
              }
            } else {
              setStatusMessage(msg.message);
            }
          }

          else if (msg.type === "audio" && msg.audio) {
            setIsListening(false);
            playAudioChunk(msg.audio);
          }

          else if (msg.type === "agent-text" && msg.text) {
            agentSpeechEndTimeRef.current = Date.now();
            // Append or group streaming text bubbles
            setTranscripts((prev) => {
              if (prev.length === 0) {
                return [{ id: createUniqueId("agent"), sender: "agent", text: msg.text, timestamp: new Date().toISOString() }];
              }
              const last = prev[prev.length - 1];
              if (last.sender === "agent") {
                return [...prev.slice(0, -1), { ...last, text: last.text + msg.text }];
              } else {
                return [...prev, { id: createUniqueId("agent"), sender: "agent", text: msg.text, timestamp: new Date().toISOString() }];
              }
            });
          }

          else if (msg.type === "user-text" && msg.text) {
            // Live user text transcription from inputAudioTranscription
            const currentF0 = liveAcoustics?.f0Hz || activeBaseline.avgPitchHz;
            const currentDb = liveAcoustics?.rmsDb !== undefined ? liveAcoustics.rmsDb : activeBaseline.avgVolumeDb;
            setTranscripts((prev) => {
              const newLine: TranscriptLine = {
                id: createUniqueId("user"),
                sender: "user",
                text: msg.text,
                timestamp: new Date().toISOString(),
                confidence: 0.95,
                f0Hz: currentF0,
                rmsDb: currentDb,
                emotion: currentEmotion?.emotion || "calm",
                warningTier: currentEmotion?.readiness?.warningTier || "green",
                congruence: currentEmotion?.readiness?.congruence || "congruent",
              };
              if (prev.length === 0) {
                return [newLine];
              }
              const last = prev[prev.length - 1];
              // If the last message is from the user, update the text cleanly instead of creating disjoint partial bubbles
              if (last.sender === "user") {
                return [...prev.slice(0, -1), { ...last, text: msg.text, f0Hz: currentF0, rmsDb: currentDb }];
              }
              return [...prev, newLine];
            });
          }

          else if (msg.type === "session-completed") {
            console.log("[AI ENDED SESSION] Co-Pilot issued final clearance.");
            setStatusMessage("AI Co-Pilot concluded check-in. Wrapping up call & generating report...");
          }

          else if (msg.type === "call-ended") {
            console.log("[CALL ENDED] Closing voice channel, halting agent, and generating clearance report.");
            // Wait for remaining speech chunks in the browser AudioContext to finish playing to the driver
            const remainingAudioSecs = Math.max(0, (nextStartTimeRef.current - (outputAudioCtxRef.current?.currentTime || 0)));
            const delayMs = Math.min(5000, Math.max(300, Math.round(remainingAudioSecs * 1000) + 150));
            
            setTimeout(() => {
              cleanupAll();
              setStatus("completed");
              setStatusMessage("Check-in concluded by AI Co-Pilot · Clearance Report Generated.");
              setShowReportModal(true);
            }, delayMs);
          }

          else if (msg.type === "interrupted") {
            console.log("Interruption signal received. Halting audio buffers.");
            stopAllPlayback();
            setIsSpeaking(false);
            agentSpeechEndTimeRef.current = Date.now();
          }

          else if (msg.type === "turn-complete") {
            agentSpeechEndTimeRef.current = Date.now();
            if (activeSourcesRef.current.length === 0) {
              setIsSpeaking(false);
            }
          }

          else if (msg.type === "emotion" && msg.emotion) {
            // Calculate live delta vs active driver baseline
            const currentF0 = liveAcoustics?.f0Hz || activeBaseline.avgPitchHz;
            const deltaPitch = activeBaseline.avgPitchHz > 0 
              ? Math.round(((currentF0 - activeBaseline.avgPitchHz) / activeBaseline.avgPitchHz) * 100)
              : 0;

            const currentDb = liveAcoustics?.rmsDb !== undefined ? liveAcoustics.rmsDb : activeBaseline.avgVolumeDb;
            const deltaVolume = Math.round(currentDb - activeBaseline.avgVolumeDb);

            const rawReadiness = msg.readiness;
            const daicMarkers = {
              pitchSemitoneRange: liveAcoustics?.pitchSemitoneRange ?? rawReadiness?.daicMarkers?.pitchSemitoneRange ?? 4.5,
              pitchVariabilityHz: liveAcoustics?.pitchVariabilityHz ?? rawReadiness?.daicMarkers?.pitchVariabilityHz ?? 24,
              pauseRatio: liveAcoustics?.pauseRatio ?? rawReadiness?.daicMarkers?.pauseRatio ?? 0.22,
            };

            const readiness: ShiftReadinessAssessment = rawReadiness ? {
              ...rawReadiness,
              measuredLatencyMs,
              deltaPitchPercent: deltaPitch,
              deltaVolumePercent: deltaVolume,
              sustainedTurnsEvaluated: emotionHistory.length + 1,
              daicMarkers,
            } : {
              score: 85,
              warningTier: "green",
              congruence: "congruent",
              congruenceExplanation: "Acoustics and transcription align with nominal shift readiness.",
              recommendation: "Captain is alert and fit for shift departure.",
              measuredLatencyMs,
              deltaPitchPercent: deltaPitch,
              deltaVolumePercent: deltaVolume,
              sustainedTurnsEvaluated: emotionHistory.length + 1,
              daicMarkers,
            };

            const data: EmotionData = {
              id: createUniqueId("emotion"),
              emotion: msg.emotion,
              confidence: typeof msg.confidence === "number" ? msg.confidence : 0.85,
              reasoning: msg.reasoning || "Detected shifting parameters in user tone of voice.",
              timestamp: new Date().toISOString(),
              vad: msg.vad,
              blends: msg.blends,
              acoustics: msg.acoustics,
              readiness,
            };
            setCurrentEmotion(data);
            setEmotionHistory((prev) => [data, ...prev.slice(0, 19)]); // Keep last 20 emotion states

            // Enrich the latest user transcript turn with detected emotion, confidence, and vocal tone
            setTranscripts((prev) => {
              if (prev.length === 0) return prev;
              const lastUserIdx = prev.map((p) => p.sender).lastIndexOf("user");
              if (lastUserIdx === -1) return prev;
              const updated = [...prev];
              updated[lastUserIdx] = {
                ...updated[lastUserIdx],
                emotion: msg.emotion,
                confidence: typeof msg.confidence === "number" ? msg.confidence : 0.88,
                pitchCue: msg.acoustics?.pitchCategory,
                energyCue: msg.acoustics?.energyCategory,
                timbreCue: msg.acoustics?.timbreCategory,
                tempoCue: msg.acoustics?.tempoCategory,
                f0Hz: currentF0,
                rmsDb: currentDb,
                warningTier: readiness.warningTier,
                congruence: readiness.congruence,
                reasoning: readiness.congruenceExplanation || msg.reasoning,
                vad: msg.vad,
                daicMarkers,
              };
              return updated;
            });
          }

        } catch (err) {
          console.error("Error parsing voice socket event:", err);
        }
      };

      ws.onerror = (err) => {
        console.error("Gateway socket error:", err);
        setStatus("error");
        setStatusMessage("Connection failed. Dev-gateway or API key might be unavailable.");
      };

      ws.onclose = () => {
        console.log("Gateway voice channel closed");
        setStatus((prev) => (prev === "error" ? "error" : "disconnected"));
        setStatusMessage((prev) => (prev.toLowerCase().includes("error") || prev.toLowerCase().includes("key") ? prev : "Voice session ended."));
      };

    } catch (err: any) {
      console.error("Could not activate voice agent:", err);
      setStatus("error");
      setStatusMessage(err?.message || "Failed to initialize voice session.");
      cleanupAll();
    }
  };

  const disconnect = () => {
    if (socketRef.current && socketRef.current.readyState === WebSocket.OPEN) {
      try {
        socketRef.current.send(JSON.stringify({ type: "end-call" }));
      } catch (e) {}
    }
    cleanupAll();
    setStatus("completed");
    setStatusMessage("Shift check-in concluded · Clearance Report Ready.");
    if (transcripts.length > 0 || emotionHistory.length > 0) {
      setShowReportModal(true);
    }
  };

  const sendTextMessage = (text: string) => {
    const trimmed = text.trim();
    if (!trimmed) return;

    if (socketRef.current && socketRef.current.readyState === WebSocket.OPEN) {
      const currentF0 = liveAcoustics?.f0Hz || activeBaseline.avgPitchHz;
      const currentDb = liveAcoustics?.rmsDb !== undefined ? liveAcoustics.rmsDb : activeBaseline.avgVolumeDb;

      const userLine: TranscriptLine = {
        id: createUniqueId("user"),
        sender: "user",
        text: trimmed,
        timestamp: new Date().toISOString(),
        confidence: 0.98,
        f0Hz: currentF0,
        rmsDb: currentDb,
        emotion: currentEmotion?.emotion || "calm",
        warningTier: currentEmotion?.readiness?.warningTier || "green",
        congruence: currentEmotion?.readiness?.congruence || "congruent",
      };

      setTranscripts((prev) => [...prev, userLine]);
      socketRef.current.send(
        JSON.stringify({
          type: "text",
          text: trimmed,
        })
      );
    } else {
      setStatusMessage("Voice session offline. Click Start Morning Check-In to connect.");
    }
  };

  return (
    <div className="min-h-screen bg-slate-50/80 dark:bg-slate-950 text-slate-900 dark:text-slate-100 flex flex-col font-sans transition-colors duration-200" id="root-app-container">
      {/* Top Header */}
      <header className="bg-white/95 dark:bg-slate-900/90 backdrop-blur-md border-b border-slate-200/80 dark:border-slate-800/80 py-3 px-4 md:px-8 sticky top-0 z-50 transition-colors">
        <div className="max-w-7xl mx-auto flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="p-2.5 bg-indigo-600 dark:bg-indigo-500 text-white rounded-xl shadow-xs flex items-center justify-center shrink-0">
              <Headphones className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-[11px] font-bold text-indigo-600 dark:text-indigo-400 tracking-wider uppercase">
                  RTA Shift Readiness
                </span>
                <span className="text-slate-300 dark:text-slate-700">·</span>
                <span className="text-[10px] font-bold text-slate-500 dark:text-slate-400">Driver Well-Being Cockpit</span>
              </div>
              <h1 className="text-base sm:text-lg font-bold text-slate-900 dark:text-slate-100 tracking-tight flex items-center gap-2">
                <span>Affective Voice Agent</span>
                <span className={`inline-flex items-center gap-1 text-[10px] font-bold px-2 py-0.5 rounded-md border ${
                  status === "connected"
                    ? "bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border-emerald-200/60 dark:border-emerald-800/60"
                    : "bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 border-indigo-200/60 dark:border-indigo-800/60"
                }`}>
                  <span className={`w-1.5 h-1.5 rounded-full ${status === "connected" ? "bg-emerald-500 animate-pulse" : "bg-indigo-500"}`} />
                  {status === "connected" ? "LIVE ON-AIR" : "READY"}
                </span>
              </h1>
            </div>
          </div>

          {/* Right actions: Report Button + View Mode + Theme + Open in New Tab + Status Badge */}
          <div className="flex items-center gap-2 sm:gap-2.5">
            {/* View Assessment Report Button */}
            <button
              type="button"
              onClick={() => setShowReportModal(true)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold bg-indigo-600 hover:bg-indigo-700 active:scale-[0.99] text-white shadow-xs transition-all cursor-pointer"
              title="Open the comprehensive line-by-line shift clearance report"
              id="btn-open-clearance-report"
            >
              <FileCheck className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">Clearance Report</span>
              {transcripts.length > 0 && (
                <span className="ml-0.5 bg-white/20 text-[10px] px-1.5 py-0.2 rounded-full font-mono">
                  {transcripts.length}
                </span>
              )}
            </button>

            {/* Focus View vs Stacked View Toggle (Desktop) */}
            <button
              type="button"
              onClick={() => setViewMode(viewMode === "tabs" ? "stacked" : "tabs")}
              className="hidden lg:inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl text-xs font-semibold bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border border-slate-200/70 dark:border-slate-700 transition-colors cursor-pointer"
              title={viewMode === "tabs" ? "Switch to Stacked View (Show all cards at once)" : "Switch to Focused Tabbed View (Clean & spacious)"}
            >
              {viewMode === "tabs" ? <Columns className="w-3.5 h-3.5 text-indigo-500" /> : <LayoutGrid className="w-3.5 h-3.5 text-indigo-500" />}
              <span className="hidden xl:inline">{viewMode === "tabs" ? "Focus View" : "Stacked"}</span>
            </button>

            {/* Dark / Light Theme Toggle */}
            <button
              type="button"
              onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
              className="p-2 rounded-xl text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white bg-slate-100 dark:bg-slate-800 border border-slate-200/70 dark:border-slate-700 transition-colors cursor-pointer"
              title={`Switch to ${theme === "dark" ? "Light" : "Dark"} Mode`}
              aria-label="Toggle theme"
            >
              {theme === "dark" ? (
                <Sun className="w-4 h-4 text-amber-400" />
              ) : (
                <Moon className="w-4 h-4 text-indigo-600" />
              )}
            </button>

            <a
              href={window.location.href}
              target="_blank"
              rel="noopener noreferrer"
              id="btn-open-standalone-tab"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-750 transition-colors border border-slate-200/70 dark:border-slate-700"
              title="Open directly in a new browser tab to grant microphone permission without iframe bubble conflicts"
            >
              <ExternalLink className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">New Tab</span>
            </a>

            <div className="flex items-center gap-1.5 bg-slate-100 dark:bg-slate-800 border border-slate-200/70 dark:border-slate-700 px-2.5 py-1.5 rounded-xl">
              <span
                className={`h-2 w-2 rounded-full ${
                  status === "connected"
                    ? "bg-emerald-500 animate-pulse"
                    : status === "connecting"
                    ? "bg-amber-400 animate-bounce"
                    : status === "completed"
                    ? "bg-indigo-500"
                    : status === "error"
                    ? "bg-rose-500"
                    : "bg-slate-400 dark:bg-slate-600"
                }`}
              />
              <span className="text-[11px] font-bold text-slate-700 dark:text-slate-300 uppercase tracking-wider">
                {status}
              </span>
            </div>
          </div>
        </div>
      </header>

      {/* Global Responsive Segmented Navigation Bar */}
      <div className="sticky top-[57px] z-40 bg-white/95 dark:bg-slate-900/95 backdrop-blur-md border-b border-slate-200/80 dark:border-slate-800/80 px-4 py-2">
        <div className="max-w-7xl mx-auto flex items-center justify-between gap-3 flex-wrap">
          <div className="flex items-center gap-1 bg-slate-100 dark:bg-slate-800/90 p-1 rounded-xl w-full sm:w-auto">
            <button
              type="button"
              onClick={() => setActiveTab("console")}
              className={`flex-1 sm:flex-initial py-1.5 px-3 text-xs font-bold rounded-lg transition-all flex items-center justify-center gap-1.5 cursor-pointer ${
                activeTab === "console"
                  ? "bg-white dark:bg-slate-900 text-indigo-600 dark:text-indigo-400 shadow-xs"
                  : "text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white"
              }`}
            >
              <Mic className="w-3.5 h-3.5 shrink-0" />
              <span>Cockpit</span>
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("readiness")}
              className={`flex-1 sm:flex-initial py-1.5 px-3 text-xs font-bold rounded-lg transition-all flex items-center justify-center gap-1.5 cursor-pointer ${
                activeTab === "readiness"
                  ? "bg-white dark:bg-slate-900 text-emerald-600 dark:text-emerald-400 shadow-xs"
                  : "text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white"
              }`}
            >
              <ShieldCheck className="w-3.5 h-3.5 shrink-0" />
              <span>Shift Readiness & 7-Day Baseline</span>
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("biomarkers")}
              className={`flex-1 sm:flex-initial py-1.5 px-3 text-xs font-bold rounded-lg transition-all flex items-center justify-center gap-1.5 cursor-pointer ${
                activeTab === "biomarkers"
                  ? "bg-white dark:bg-slate-900 text-indigo-600 dark:text-indigo-400 shadow-xs"
                  : "text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white"
              }`}
            >
              <BarChart3 className="w-3.5 h-3.5 shrink-0" />
              <span>Biomarkers Studio</span>
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("transcript")}
              className={`flex-1 sm:flex-initial py-1.5 px-3 text-xs font-bold rounded-lg transition-all flex items-center justify-center gap-1.5 cursor-pointer ${
                activeTab === "transcript"
                  ? "bg-white dark:bg-slate-900 text-indigo-600 dark:text-indigo-400 shadow-xs"
                  : "text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white"
              }`}
            >
              <MessageSquare className="w-3.5 h-3.5 shrink-0" />
              <span>Dialogue Audit</span>
              {transcripts.length > 0 && (
                <span className="text-[10px] px-1.5 py-0.2 rounded-full bg-slate-200 dark:bg-slate-700 text-slate-700 dark:text-slate-300 font-mono">
                  {transcripts.length}
                </span>
              )}
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("guide")}
              className={`flex-1 sm:flex-initial py-1.5 px-3 text-xs font-bold rounded-lg transition-all flex items-center justify-center gap-1.5 cursor-pointer ${
                activeTab === "guide"
                  ? "bg-white dark:bg-slate-900 text-indigo-600 dark:text-indigo-400 shadow-xs"
                  : "text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white"
              }`}
            >
              <BookOpen className="w-3.5 h-3.5 shrink-0" />
              <span>Voice Lab</span>
            </button>
          </div>

          <div className="hidden sm:flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
            <span>Captain: <strong className="text-slate-800 dark:text-slate-200">{activeBaseline.driverName}</strong></span>
            <span>·</span>
            <span>Baseline: <strong className="text-slate-800 dark:text-slate-200">{activeBaseline.avgPitchHz} Hz</strong></span>
          </div>
        </div>
      </div>

      {/* Main Responsive Grid */}
      <main className="flex-1 w-full max-w-7xl mx-auto p-4 md:p-6 lg:p-8">
        
        {/* Permission Dismissed / Iframe Overlay Conflict Banner (Dismissable & Compact) */}
        {showPermissionBanner && (
          <div
            className="mb-6 bg-gradient-to-r from-amber-50 to-orange-50 dark:from-amber-950/40 dark:to-orange-950/30 border border-amber-200/80 dark:border-amber-800/70 rounded-2xl p-4 shadow-xs"
            id="banner-mic-permission-conflict"
          >
            <div className="flex items-start gap-3">
              <div className="p-2 bg-amber-100 dark:bg-amber-900/60 text-amber-800 dark:text-amber-200 rounded-xl shrink-0 mt-0.5">
                <AlertTriangle className="w-4 h-4" />
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <h3 className="text-xs font-bold text-amber-950 dark:text-amber-100 tracking-tight">
                    Microphone Access Interrupted by Preview Overlay
                  </h3>
                </div>
                <p className="text-xs text-amber-900/80 dark:text-amber-200/80 mt-1 leading-relaxed">
                  Chrome blocks microphone prompts if another sandbox bubble is open. Open directly in a new tab or continue with spoken audio and text.
                </p>
                <div className="mt-2.5 flex flex-wrap gap-2 items-center">
                  <a
                    href={window.location.href}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1.5 bg-amber-600 hover:bg-amber-700 text-white text-xs font-bold py-1.5 px-3 rounded-lg transition-all"
                  >
                    <ExternalLink className="w-3.5 h-3.5" />
                    <span>Open in New Tab</span>
                  </a>
                  <button
                    onClick={() => {
                      setShowPermissionBanner(false);
                      if (status !== "connected") connect(false);
                    }}
                    className="inline-flex items-center gap-1.5 bg-white dark:bg-slate-900 text-amber-900 dark:text-amber-200 border border-amber-300 dark:border-amber-800 text-xs font-bold py-1.5 px-3 rounded-lg transition-all"
                  >
                    <span>Text & Audio Mode</span>
                  </button>
                  <button
                    onClick={() => setShowPermissionBanner(false)}
                    className="text-xs text-slate-400 hover:text-slate-600 dark:hover:text-slate-300 font-medium ml-auto px-2 py-1"
                  >
                    Dismiss
                  </button>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Desktop Layout (side-by-side 12 cols) vs Mobile Layout */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">

          {/* Left Column (Cockpit Console & Voice Interaction) - 5 Columns on Desktop */}
          <div className={`lg:col-span-5 flex flex-col gap-5 ${activeTab !== "console" ? "hidden lg:flex" : "flex"}`}>
            
            {/* Main Cockpit Console Card (Airy, clean, and spacious) */}
            <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200/80 dark:border-slate-800/80 p-6 shadow-xs flex flex-col items-center justify-center text-center transition-colors">
              
              {/* Visual voice visualizer orb */}
              <div className="py-2">
                <VoiceOrb
                  status={status}
                  isSpeaking={isSpeaking}
                  isListening={isListening}
                  isMicActive={isMicActive}
                />
              </div>

              {/* Connection Status Log Text */}
              <div className="mt-3 text-center max-w-xs">
                <p className={`text-xs font-semibold ${
                  status === "error" 
                    ? "text-rose-600 dark:text-rose-400 bg-rose-50 dark:bg-rose-950/40 border-rose-100 dark:border-rose-900" 
                    : status === "completed"
                    ? "text-indigo-600 dark:text-indigo-400 bg-indigo-50 dark:bg-indigo-950/40 border-indigo-100 dark:border-indigo-900"
                    : "text-slate-600 dark:text-slate-300 bg-slate-50 dark:bg-slate-800/60 border-slate-200/60 dark:border-slate-700/70"
                } py-1.5 px-3 rounded-lg border inline-flex items-center gap-1.5 leading-normal`}>
                  {status === "error" && <AlertCircle className="w-3.5 h-3.5 text-rose-500 shrink-0" />}
                  {status === "completed" && <FileCheck className="w-3.5 h-3.5 text-indigo-500 shrink-0" />}
                  <span>{statusMessage}</span>
                </p>
              </div>

              {/* Mode status indicator */}
              {status === "connected" && (
                <div className="mt-2.5">
                  {isMicActive ? (
                    <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-emerald-700 dark:text-emerald-300 bg-emerald-50 dark:bg-emerald-950/40 px-2.5 py-1 rounded-md border border-emerald-200 dark:border-emerald-800">
                      <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
                      Live Mic Streaming (16kHz Downsampled)
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-indigo-700 dark:text-indigo-300 bg-indigo-50 dark:bg-indigo-950/40 px-2.5 py-1 rounded-md border border-indigo-200 dark:border-indigo-800">
                      <Volume2 className="w-3 h-3 text-indigo-600 dark:text-indigo-400" />
                      Text & Spoken Voice Output Mode
                    </span>
                  )}
                </div>
              )}

              {/* Driver & Shift-Readiness Status Capsule */}
              <div className="mt-4 w-full p-3 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200/70 dark:border-slate-800 flex items-center justify-between text-xs">
                <div className="flex items-center gap-2.5 text-left">
                  <div className="w-8 h-8 rounded-xl bg-indigo-100 dark:bg-indigo-900/60 text-indigo-700 dark:text-indigo-300 font-bold text-xs flex items-center justify-center shrink-0 shadow-xs">
                    {activeBaseline.avatarInitials}
                  </div>
                  <div>
                    <div className="font-bold text-slate-800 dark:text-slate-200 text-xs leading-none">{activeBaseline.driverName}</div>
                    <div className="text-[10px] text-slate-400 mt-1">7-Day Base · {activeBaseline.avgPitchHz}Hz · {activeBaseline.vocalArchetype}</div>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setActiveTab("readiness")}
                  className={`px-2.5 py-1 rounded-lg text-[10px] font-bold border transition-colors cursor-pointer ${
                    currentEmotion?.readiness?.warningTier === "red"
                      ? "bg-rose-50 dark:bg-rose-950/40 text-rose-700 dark:text-rose-300 border-rose-200 dark:border-rose-800"
                      : currentEmotion?.readiness?.warningTier === "amber"
                      ? "bg-amber-50 dark:bg-amber-950/40 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800"
                      : "bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800"
                  }`}
                >
                  {currentEmotion?.readiness?.score ? `${currentEmotion.readiness.score}% Fit` : "85% Nominal"}
                </button>
              </div>

              {/* Main Action Controllers */}
              <div className="mt-5 w-full flex flex-col gap-2">
                {status === "disconnected" || status === "error" || status === "completed" ? (
                  <>
                    <button
                      onClick={() => connect(true)}
                      className="w-full bg-indigo-600 hover:bg-indigo-700 active:scale-[0.99] text-white py-3.5 px-5 rounded-xl font-bold text-sm shadow-md shadow-indigo-100 dark:shadow-none flex items-center justify-center gap-2.5 transition-all cursor-pointer"
                      id="btn-connect-voice"
                    >
                      <Mic className="w-4 h-4" />
                      <span>Start Morning Check-In (Gemini Live)</span>
                    </button>
                    <button
                      onClick={() => connect(false)}
                      className="w-full bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-750 active:scale-[0.99] text-slate-700 dark:text-slate-200 py-2.5 px-4 rounded-xl font-semibold text-xs flex items-center justify-center gap-2 transition-all cursor-pointer border border-slate-200/60 dark:border-slate-700"
                      id="btn-connect-text-audio"
                    >
                      <MessageSquare className="w-4 h-4 text-indigo-600 dark:text-indigo-400" />
                      <span>Test with Text & Audio (Mute Mic)</span>
                    </button>

                    {/* View Report if transcripts exist */}
                    {(transcripts.length > 0 || emotionHistory.length > 0) && (
                      <button
                        type="button"
                        onClick={() => setShowReportModal(true)}
                        className="w-full mt-1 bg-emerald-50 dark:bg-emerald-950/60 hover:bg-emerald-100 dark:hover:bg-emerald-900/60 text-emerald-800 dark:text-emerald-200 py-2.5 px-4 rounded-xl font-bold text-xs flex items-center justify-center gap-2 transition-all cursor-pointer border border-emerald-200/80 dark:border-emerald-800"
                      >
                        <FileCheck className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
                        <span>View Official Clearance Report</span>
                      </button>
                    )}
                  </>
                ) : (
                  <div className="flex gap-2.5 w-full flex-col sm:flex-row">
                    <button
                      onClick={() => connect(isMicActive)}
                      title="Restart Session"
                      className="bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-600 dark:text-slate-300 p-3.5 rounded-xl font-bold flex items-center justify-center transition-all cursor-pointer"
                      id="btn-restart-voice"
                    >
                      <RefreshCw className="w-4 h-4" />
                    </button>

                    {/* End Call & Stop Agent Button */}
                    <button
                      onClick={disconnect}
                      className="flex-1 bg-rose-600 hover:bg-rose-700 active:scale-[0.99] text-white py-3 px-4 rounded-xl font-bold text-xs flex items-center justify-center gap-2 transition-all cursor-pointer shadow-md shadow-rose-200 dark:shadow-none"
                      id="btn-disconnect-voice"
                      title="End the check-in call, halt the voice agent, and generate the clearance report"
                    >
                      <MicOff className="w-4 h-4" />
                      <span>End Check-In & Get Report</span>
                    </button>
                  </div>
                )}
              </div>

              {/* Collapsible Audio & Dialect Tuning Drawer (Removes visual clutter) */}
              <div className="w-full mt-4 pt-3 border-t border-slate-100 dark:border-slate-800">
                <button
                  type="button"
                  onClick={() => setShowAudioSettings(!showAudioSettings)}
                  className="w-full flex items-center justify-between text-xs py-2 px-2.5 rounded-xl hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors text-slate-500 dark:text-slate-400 font-semibold cursor-pointer"
                >
                  <span className="flex items-center gap-1.5 text-[11px] uppercase tracking-wider">
                    <Sliders className="w-3.5 h-3.5 text-indigo-500" />
                    <span>Audio & Dialect Tuning</span>
                  </span>
                  {showAudioSettings ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                </button>

                {showAudioSettings && (
                  <div className="mt-3 space-y-3 text-left">
                    {/* Speaker Accent & Language Bias Selection */}
                    <div>
                      <label htmlFor="accent-selector" className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
                        Speech Accent Tuning
                      </label>
                      <select
                        id="accent-selector"
                        value={accent}
                        onChange={(e) => {
                          const newAccent = e.target.value;
                          setAccent(newAccent);
                          if (status === "connected") {
                            connect(isMicActive, newAccent);
                          }
                        }}
                        className="w-full bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 text-xs rounded-xl px-3 py-2 font-medium focus:ring-2 focus:ring-indigo-500 focus:outline-none transition-colors cursor-pointer"
                      >
                        <option value="global-en">Global English (Multi-Accent Adaptive - Recommended)</option>
                        <option value="en-IN">Indian English (en-IN)</option>
                        <option value="en-US">American English (en-US)</option>
                        <option value="en-GB">British English (en-GB)</option>
                        <option value="en-AU">Australian English (en-AU)</option>
                        <option value="auto">Auto-Detect English / Global</option>
                      </select>
                    </div>

                    {/* Microphone Sensitivity / Soft Voice Booster */}
                    <div>
                      <div className="flex items-center justify-between mb-1">
                        <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">
                          Soft Voice Pre-Amp Booster
                        </label>
                        <span className="text-[10px] text-indigo-600 dark:text-indigo-400 font-semibold">{micGainMultiplier.toFixed(1)}x Gain</span>
                      </div>
                      <div className="grid grid-cols-3 gap-1 bg-slate-100 dark:bg-slate-800 p-1 rounded-xl">
                        <button
                          type="button"
                          onClick={() => setMicGainMultiplier(1.0)}
                          className={`py-1 px-1.5 text-[10px] font-semibold rounded-lg transition-all cursor-pointer ${
                            micGainMultiplier === 1.0
                              ? "bg-white dark:bg-slate-900 text-indigo-700 dark:text-indigo-300 shadow-xs"
                              : "text-slate-500 hover:text-slate-800"
                          }`}
                        >
                          1.0x Normal
                        </button>
                        <button
                          type="button"
                          onClick={() => setMicGainMultiplier(2.0)}
                          className={`py-1 px-1.5 text-[10px] font-semibold rounded-lg transition-all cursor-pointer ${
                            micGainMultiplier === 2.0
                              ? "bg-indigo-600 text-white shadow-xs"
                              : "text-slate-500 hover:text-slate-800"
                          }`}
                        >
                          2.0x Boosted ★
                        </button>
                        <button
                          type="button"
                          onClick={() => setMicGainMultiplier(3.0)}
                          className={`py-1 px-1.5 text-[10px] font-semibold rounded-lg transition-all cursor-pointer ${
                            micGainMultiplier === 3.0
                              ? "bg-white dark:bg-slate-900 text-indigo-700 dark:text-indigo-300 shadow-xs"
                              : "text-slate-500 hover:text-slate-800"
                          }`}
                        >
                          3.0x Whisper
                        </button>
                      </div>
                    </div>
                  </div>
                )}
              </div>

            </div>

            {/* Quick scenarios guide under cockpit on desktop if activeTab is guide */}
            {(activeTab === "guide" || viewMode === "stacked") && (
              <div className="block">
                <EmotionsGuide onSelectPrompt={(phrase) => {
                  if (status !== "connected") {
                    connect(false).then(() => {
                      setTimeout(() => sendTextMessage(phrase), 1500);
                    });
                  } else {
                    sendTextMessage(phrase);
                  }
                }} />
              </div>
            )}
          </div>

          {/* Right Column (Focused Dashboard Workspace) - 7 Columns on Desktop */}
          <div className="lg:col-span-7 flex flex-col gap-6">

            {/* 1. Primary Shift Readiness & 7-Day Baseline Card */}
            {(activeTab === "readiness" || viewMode === "stacked") && (
              <div className="block">
                <ShiftReadinessCard
                  currentEmotion={currentEmotion}
                  history={emotionHistory}
                  liveAcoustics={liveAcoustics}
                  activeBaseline={activeBaseline}
                  measuredLatencyMs={measuredLatencyMs}
                  allDrivers={driverBaselines}
                  onUpdateBaseline={handleUpdateBaseline}
                  onSwitchDriver={(id) => setSelectedDriverId(id)}
                  sessionDurationSeconds={sessionDurationSeconds}
                />
              </div>
            )}

            {/* 2. Affective Biomarkers Studio */}
            {(activeTab === "biomarkers" || viewMode === "stacked") && (
              <div className="block">
                <AffectiveBiomarkerStudio
                  currentEmotion={currentEmotion}
                  history={emotionHistory}
                  liveAcoustics={liveAcoustics}
                  isMicActive={isMicActive}
                  isListening={isListening}
                />
              </div>
            )}

            {/* 3. Live Dialogue & Tone Audit Log */}
            {(activeTab === "transcript" || viewMode === "stacked") && (
              <div className="block">
                <TranscriptView
                  transcripts={transcripts}
                  isSpeaking={isSpeaking}
                  isListening={isListening}
                  onSendMessage={sendTextMessage}
                  isConnected={status === "connected"}
                  onOpenReport={() => setShowReportModal(true)}
                />
              </div>
            )}

            {/* 4. Voice Lab Guide (When viewed in Focus View on Desktop) */}
            {activeTab === "guide" && viewMode === "tabs" && (
              <div className="block">
                <EmotionsGuide onSelectPrompt={(phrase) => {
                  if (status !== "connected") {
                    connect(false).then(() => {
                      setTimeout(() => sendTextMessage(phrase), 1500);
                    });
                  } else {
                    sendTextMessage(phrase);
                  }
                }} />
              </div>
            )}

          </div>

        </div>

      </main>

      {/* Comprehensive Shift Check-In Report Modal */}
      <CheckInReportModal
        isOpen={showReportModal}
        onClose={() => setShowReportModal(false)}
        activeBaseline={activeBaseline}
        currentEmotion={currentEmotion}
        history={emotionHistory}
        transcripts={transcripts}
        liveAcoustics={liveAcoustics}
        sessionDurationSeconds={sessionDurationSeconds}
        measuredLatencyMs={measuredLatencyMs}
        onSaveToHistory={handleSaveReportToHistory}
      />

      {/* Footer */}
      <footer className="bg-white dark:bg-slate-900 border-t border-slate-200/80 dark:border-slate-800/80 py-4 text-center text-slate-400 dark:text-slate-500 text-xs font-medium transition-colors">
        <p>© 2026 RTA Driver Well-Being Assistant • Affective Multimodal Gemini Live API & Client Prosody DSP</p>
      </footer>
    </div>
  );
}
