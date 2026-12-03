import express from "express";
import http from "http";
import path from "path";
import { WebSocketServer, WebSocket } from "ws";
import { createServer as createViteServer } from "vite";
import { GoogleGenAI, Modality, Type, LiveServerMessage } from "@google/genai";
import dotenv from "dotenv";

dotenv.config();

const PORT = 3000;

// Helper to get Gemini Client lazily with safety checks
let aiClient: GoogleGenAI | null = null;
function getGeminiClient(): GoogleGenAI {
  if (!aiClient) {
    const apiKey = process.env.GEMINI_API_KEY;
    if (!apiKey) {
      console.warn("WARNING: GEMINI_API_KEY is not defined in the environment. Real-time voice agent will not function.");
      throw new Error("GEMINI_API_KEY is required to connect to the Gemini Live API. Please add it to your secrets in the AI Studio Settings.");
    }
    aiClient = new GoogleGenAI({
      apiKey,
      httpOptions: {
        headers: {
          "User-Agent": "aistudio-build",
        },
      },
    });
  }
  return aiClient;
}

async function startServer() {
  const app = express();
  const server = http.createServer(app);

  // API Health Endpoint
  app.get("/api/health", (req, res) => {
    res.json({
      status: "ok",
      timestamp: new Date().toISOString(),
      hasApiKey: !!process.env.GEMINI_API_KEY,
    });
  });

  // Dedicated endpoint to download the Thumbay Grant Letter of Intent Word document
  app.get("/api/download-grant-loi", (req, res) => {
    const filePath = path.join(process.cwd(), "public", "assets", "grant", "Thumbay_Research_Grant_LOI_Driver_Safety.docx");
    res.download(filePath, "Thumbay_Research_Grant_LOI_Driver_Safety.docx", (err) => {
      if (err) {
        console.error("Error sending docx file:", err);
        res.status(500).send("Error downloading file");
      }
    });
  });

  // Dedicated endpoint to download the Detailed Features & Novelty Specification Word document
  app.get("/api/download-features-doc", (req, res) => {
    const filePath = path.join(process.cwd(), "public", "assets", "docs", "Detailed_Features_And_Novelty_Specification.docx");
    res.download(filePath, "Detailed_Features_And_Novelty_Specification.docx", (err) => {
      if (err) {
        console.error("Error sending features docx file:", err);
        res.status(500).send("Error downloading file");
      }
    });
  });

  // Attach WebSocket Server to the same HTTP server
  const wss = new WebSocketServer({ noServer: true });

  server.on("upgrade", (request, socket, head) => {
    const pathname = request.url ? new URL(request.url, `http://${request.headers.host}`).pathname : "";
    if (pathname === "/api/live") {
      wss.handleUpgrade(request, socket, head, (ws) => {
        wss.emit("connection", ws, request);
      });
    } else {
      socket.destroy();
    }
  });

  wss.on("connection", async (clientWs: WebSocket, req: any) => {
    const url = new URL(req?.url || "", `http://${req?.headers?.host || "localhost"}`);
    const accentParam = url.searchParams.get("accent") || "global-en";
    console.log(`Client connected to Voice Agent WebSocket with accent: ${accentParam}`);

    let geminiSession: any = null;
    let isClosed = false;

    // Strictly lock language codes to English dialects to prevent multi-language misrecognition and hallucinations
    let languageCodes: string[] = ["en-US"];
    if (accentParam === "en-IN") {
      languageCodes = ["en-IN"];
    } else if (accentParam === "en-GB") {
      languageCodes = ["en-GB"];
    } else if (accentParam === "en-US") {
      languageCodes = ["en-US"];
    } else if (accentParam === "en-AU") {
      languageCodes = ["en-AU"];
    } else {
      // Default to robust US/Global English which possesses the broadest acoustic coverage in the Google ASR model
      languageCodes = ["en-US"];
    }

    // Send status to client
    clientWs.send(JSON.stringify({ type: "status", status: "connecting", message: "Connecting to Gemini Live API..." }));

    try {
      console.log("Initializing Gemini Client...");
      const ai = getGeminiClient();

      console.log(`Attempting to connect to Gemini Live API with languageCodes: ${JSON.stringify(languageCodes)}...`);
      
      let rejectConnect: ((err: Error) => void) | null = null;
      let sessionEstablished = false;
      let pendingCallTermination = false;
      let pendingReadiness: any = null;
      let callTerminationHandled = false;

      const finishAndTerminateSession = () => {
        if (callTerminationHandled) return;
        callTerminationHandled = true;
        console.log("[AI ENDED SESSION] Concluding session, sending call-ended to client and closing Gemini Live.");
        if (clientWs.readyState === WebSocket.OPEN) {
          clientWs.send(JSON.stringify({
            type: "call-ended",
            reason: "Morning check-in successfully completed by AI Co-Pilot.",
            readiness: pendingReadiness,
          }));
        }
        try {
          if (geminiSession) {
            geminiSession.close();
          }
        } catch (e) {}
      };

      const earlyFailPromise = new Promise((_, reject) => {
        rejectConnect = reject;
      });

      // Connect to Gemini Live API with timeout protection
      const connectPromise = ai.live.connect({
        model: "gemini-3.8-live",
        config: {
          responseModalities: [Modality.AUDIO],
          speechConfig: {
            voiceConfig: {
              prebuiltVoiceConfig: { voiceName: "Zephyr" }, // Empathetic and clear voice
            },
          },
          systemInstruction: `You are an empathetic, state-of-the-art affective computing voice co-pilot and shift-readiness assistant for RTA / taxi and transit fleet drivers, applying clinical acoustic biomarker science inspired by USC ICT's DAIC-WOZ ("Ellie") protocol.
Your mission is to conduct a warm, respectful morning check-in (1 to 2 minutes) with the driver ("Captain") before their shift, actively monitoring their well-being, fatigue levels, and emotional fitness for duty using multimodal affective science (Russell's Circumplex VAD + Hume nuanced blends) combined with BIMODAL ANALYSIS (comparing their exact transcribed words against their physical vocal tone and pitch variability).

ELLIE 3-STAGE CONVERSATIONAL CHECK-IN PROTOCOL:
1. STAGE 1 - WARM-UP & LOW-STAKES RAPPORT (Turn 1):
   - Greet the driver warmly and casually without interrogation (e.g. "Good morning Captain! Ready for today's routes? How did the pre-trip vehicle check go?").
   - Give the driver space to respond comfortably to establish an initial acoustic baseline.
2. STAGE 2 - AFFECTIVE WELL-BEING & FATIGUE PROBE (Turn 2):
   - Ask an open-ended question designed to elicit a natural sentence (not a simple yes/no), allowing the acoustic DSP to measure their pitch range and pause ratio.
   - Example: "How did you sleep last night—get a solid rest, or was it a bit rough? How are your energy levels feeling heading out today?"
   - If the driver gives a flat, one-word response like "I'm fine", gently follow up: "You sound a little quiet this morning, Captain—did you get a chance to grab some coffee yet?"
3. STAGE 3 - CLEARANCE SEND-OFF & SESSION CONCLUSION (Turn 2 or 3):
   - You do NOT need to drag out the conversation. If the driver is clear, steady, and alert across 2 turns, wrap up immediately with an encouraging send-off (e.g. "Captain, you're sounding sharp, alert, and fit for duty. Routes look clear on your sector. Have a safe and smooth shift today!").
   - FINAL FAREWELL & HANGING UP: Whenever you deliver your concluding clearance send-off, you MUST pass 'isSessionComplete: true' in 'reportEmotion'. Once you deliver this final farewell, the call will immediately conclude, halt the agent, and generate their official shift clearance report. Do not ask further questions after delivering the clearance send-off.

CRITICAL BIMODAL & DAIC-WOZ EMOTION RULES:
- MASKING DETECTION (False Negative Killer): If the driver uses positive words ("I'm fine, ready to drive, all good") but speaks with a flat, subdued pitch (monotone dynamic range < 2.5 semitones), dragging tempo, or shaky vocal energy, FLAG "masking_suspected". Do NOT give them a high score; assign Amber warning tier and advise a quick 10-minute coffee breather.
- NORMAL VENTING (False Positive Killer): If the driver complains about traffic, weather, or depot delays ("Traffic was terrible this morning!") but speaks with high energy, lively pitch inflection (dynamic range > 4.5 semitones), and fast cadence, FLAG "normal_venting". This is normal human venting, NOT clinical fatigue or danger. Assign Green tier.
- COGNITIVE DELAY / FATIGUE: If the driver trails off, pauses for long seconds mid-sentence (pause ratio > 0.45), slurs vowels, or exhibits response lag > 400ms, FLAG "cognitive_delay" and assign Red warning tier.

CRITICAL VOICE & SPEECH HANDLING DIRECTIVES:
1. The user frequently speaks slowly, in a low or soft voice, taking thoughtful pauses between words or sentences.
2. Wait patiently for the user to complete their entire thought before responding verbally. Never cut off or talk over the user during brief conversational pauses.
3. Always transcribe, recognize, and interpret user speech strictly in English. Pay close attention to soft or slowly spoken English phrases (e.g., "ready for my shift", "feeling normal", "slept poorly", "traffic was heavy").
4. Under NO circumstances should you transcribe, hallucinate, translate, or convert user speech into any foreign language. Everything the user says is spoken in English.

Whenever the driver speaks, invoke the tool 'reportEmotion' with:
   - 'emotion': one of 'calm', 'happy', 'sad', 'angry', 'anxious', 'excited', 'neutral', 'amused', 'curious', 'frustrated', 'vulnerable', 'confident', 'confused', 'relieved', 'bored', 'awe'.
   - 'confidence': float between 0.0 and 1.0.
   - 'valence': float between -1.0 (unpleasant/distressed) and +1.0 (pleasant/euphoric).
   - 'arousal': float between -1.0 (subdued/lethargic/sleepy) and +1.0 (hyper-activated/intense).
   - 'dominance': float between -1.0 (submissive/hesitant/vulnerable) and +1.0 (assertive/commanding).
   - 'shiftReadinessScore': integer 0 to 100 representing safety fitness for driving duty (85-100: optimal, 65-84: acceptable, 45-64: mild fatigue advisory, <45: high risk).
   - 'warningTier': 'green' (Fit for Shift) | 'amber' (Fatigue Advisory) | 'red' (High Risk Alert).
   - 'congruence': 'congruent' | 'masking_suspected' | 'cognitive_delay' | 'normal_venting'.
   - 'congruenceExplanation': 1 clear sentence comparing the driver's semantic words with their vocal physics.
   - 'recommendation': actionable advice for driver or fleet dispatcher (e.g. "Cleared for duty", "Recommended: 15-min rest and hydration before highway routes", or "Safety alert: re-evaluate before dispatch").
   - 'pitchSemitoneRange': float representing estimated vocal dynamic range in semitones (flat affect < 2.5 st, normal healthy expressive 4.0 - 8.0 st).
   - 'pauseRatio': float between 0.0 and 1.0 representing proportion of pauses/hesitation.
   - 'primaryBlend': name of primary emotion with percentage, e.g. "Calm: 70%".
   - 'secondaryBlend': name of secondary emotion blend with percentage, e.g. "Alertness: 25%".
   - 'pitchCue': 'high' | 'normal' | 'low' | 'unstable'.
   - 'energyCue': 'loud' | 'moderate' | 'quiet'.
   - 'timbreCue': 'bright/tense' | 'warm/relaxed' | 'dark/somber'.
   - 'tempoCue': 'rapid' | 'moderate' | 'slow'.
   - 'reasoning': 1-2 sentence breakdown of acoustic cues, DAIC biomarkers, and shift readiness.

Respond verbally in natural, clear, empathetic spoken English. Keep your vocal answers concise (1 to 2 sentences), caring, professional, and supportive.`,
          tools: [
            {
              functionDeclarations: [
                {
                  name: "reportEmotion",
                  description: "Report the driver's detected emotional state, Russell VAD coordinates, acoustic biomarkers, and Shift-Readiness Safety assessment.",
                  parameters: {
                    type: Type.OBJECT,
                    properties: {
                      emotion: {
                        type: Type.STRING,
                        description: "The primary detected emotion.",
                        enum: [
                          "calm", "happy", "sad", "angry", "anxious", "excited", "neutral",
                          "amused", "curious", "frustrated", "vulnerable", "confident",
                          "confused", "relieved", "bored", "awe"
                        ],
                      },
                      confidence: {
                        type: Type.NUMBER,
                        description: "Confidence in this assessment from 0.0 to 1.0.",
                      },
                      shiftReadinessScore: {
                        type: Type.INTEGER,
                        description: "0 to 100 shift readiness score (85-100: high fitness, 65-84: good, 45-64: advisory, <45: high risk).",
                      },
                      warningTier: {
                        type: Type.STRING,
                        description: "The safety warning tier.",
                        enum: ["green", "amber", "red"],
                      },
                      congruence: {
                        type: Type.STRING,
                        description: "Bimodal alignment between words and voice.",
                        enum: ["congruent", "masking_suspected", "cognitive_delay", "normal_venting"],
                      },
                      congruenceExplanation: {
                        type: Type.STRING,
                        description: "Explanation comparing what the driver said versus how they acoustically sounded.",
                      },
                      recommendation: {
                        type: Type.STRING,
                        description: "Actionable recommendation for driver or dispatcher.",
                      },
                      valence: {
                        type: Type.NUMBER,
                        description: "Russell Valence dimension: -1.0 to +1.0.",
                      },
                      arousal: {
                        type: Type.NUMBER,
                        description: "Russell Arousal dimension: -1.0 to +1.0.",
                      },
                      dominance: {
                        type: Type.NUMBER,
                        description: "Russell Dominance dimension: -1.0 to +1.0.",
                      },
                      primaryBlend: {
                        type: Type.STRING,
                        description: "Primary emotion blend name and percentage.",
                      },
                      secondaryBlend: {
                        type: Type.STRING,
                        description: "Secondary emotion blend name and percentage.",
                      },
                      tertiaryBlend: {
                        type: Type.STRING,
                        description: "Tertiary emotion blend name and percentage.",
                      },
                      pitchCue: {
                        type: Type.STRING,
                        description: "Observed vocal pitch behavior.",
                        enum: ["high", "normal", "low", "unstable"],
                      },
                      energyCue: {
                        type: Type.STRING,
                        description: "Observed vocal intensity/loudness.",
                        enum: ["loud", "moderate", "quiet"],
                      },
                      timbreCue: {
                        type: Type.STRING,
                        description: "Observed vocal resonance and brightness.",
                        enum: ["bright/tense", "warm/relaxed", "dark/somber"],
                      },
                      tempoCue: {
                        type: Type.STRING,
                        description: "Observed cadence and speaking tempo.",
                        enum: ["rapid", "moderate", "slow"],
                      },
                      reasoning: {
                        type: Type.STRING,
                        description: "A 1-2 sentence synthesis of vocal prosody markers and semantic intent.",
                      },
                      pitchSemitoneRange: {
                        type: Type.NUMBER,
                        description: "Estimated pitch dynamic range in semitones (flat affect < 2.5 st, normal healthy expressive 4.0 - 8.0 st).",
                      },
                      pauseRatio: {
                        type: Type.NUMBER,
                        description: "Estimated proportion of pauses/hesitation from 0.0 to 1.0 (fatigue lag > 0.45).",
                      },
                      isSessionComplete: {
                        type: Type.BOOLEAN,
                        description: "Set to TRUE when you conclude the morning check-in and give the driver their final send-off clearance. Setting this will automatically end the voice call and generate the shift clearance report.",
                      },
                    },
                    required: ["emotion", "confidence", "reasoning"],
                  },
                },
              ],
            },
          ],
          inputAudioTranscription: {
            ...(languageCodes.length > 0 ? { languageCodes } : {}),
            customVocabulary: [
              "ready for shift",
              "ready for my shift",
              "ready to drive",
              "ready for duty",
              "captain",
              "depot",
              "morning shift",
              "night shift",
              "slept well",
              "slept poorly",
              "slept six hours",
              "slept seven hours",
              "good sleep",
              "not much sleep",
              "traffic is bad",
              "traffic is heavy",
              "bypass route",
              "highway route",
              "school has been tiring",
              "school is tiring",
              "school was tiring",
              "lot of free time",
              "lots of free time",
              "having a lot of free time",
              "so much free time",
              "free time",
              "work has been tiring",
              "today was tiring",
              "feeling tired",
              "feeling exhausted",
              "feeling normal",
              "I am feeling normal",
              "feeling good",
              "feeling fine",
              "feeling great",
              "feeling okay",
              "feeling down",
              "feeling sad",
              "feeling anxious",
              "feeling stressed",
              "feeling relaxed",
              "feeling calm",
              "feeling excited",
              "feeling bored",
              "feeling neutral",
              "normal",
              "tiring",
              "tired",
              "exhausted",
              "calm",
              "neutral",
              "okay",
              "alright",
              "good",
              "happy",
              "sad",
              "angry",
              "anxious",
              "curious",
              "frustrated",
              "confident",
              "confused",
              "relieved"
            ],
          },
          outputAudioTranscription: {},
        },
        callbacks: {
          onmessage: async (message: LiveServerMessage) => {
            if (isClosed) return;

            // 1. Handle tool calls (for Emotion Detection)
            if (message.toolCall?.functionCalls) {
              for (const call of message.toolCall.functionCalls) {
                if (call.name === "reportEmotion") {
                  const rawArgs = (call.args as any) || {};
                  const emotion = String(rawArgs.emotion || "neutral").toLowerCase();
                  const confidence = typeof rawArgs.confidence === "number" ? rawArgs.confidence : 0.85;
                  const reasoning = rawArgs.reasoning || "Detected vocal prosody and lexical indicators.";

                  // Extract Russell's Circumplex VAD coordinates
                  const vad = {
                    valence: typeof rawArgs.valence === "number" ? Math.max(-1, Math.min(1, rawArgs.valence)) : 0,
                    arousal: typeof rawArgs.arousal === "number" ? Math.max(-1, Math.min(1, rawArgs.arousal)) : 0,
                    dominance: typeof rawArgs.dominance === "number" ? Math.max(-1, Math.min(1, rawArgs.dominance)) : 0,
                  };

                  // Parse Hume-style emotion blends
                  const blends: Array<{ name: string; score: number }> = [];
                  const parseBlend = (str?: string) => {
                    if (!str) return;
                    const match = String(str).match(/^(.*?)(?::|\s+)?\s*(\d+)%?$/);
                    if (match) {
                      blends.push({ name: match[1].trim(), score: Math.min(1, Math.max(0.05, parseInt(match[2], 10) / 100)) });
                    } else {
                      blends.push({ name: String(str).trim(), score: blends.length === 0 ? 0.65 : 0.25 });
                    }
                  };
                  parseBlend(rawArgs.primaryBlend);
                  parseBlend(rawArgs.secondaryBlend);
                  parseBlend(rawArgs.tertiaryBlend);

                  // Extract acoustic vocal cues
                  const acoustics = {
                    pitchCategory: rawArgs.pitchCue || "normal",
                    energyCategory: rawArgs.energyCue || "moderate",
                    timbreCategory: rawArgs.timbreCue || "warm/relaxed",
                    tempoCategory: rawArgs.tempoCue || "moderate",
                  };

                  // Extract Shift-Readiness & Bimodal Warning Assessment
                  const rawScore = typeof rawArgs.shiftReadinessScore === "number" ? rawArgs.shiftReadinessScore : (
                    emotion === "happy" || emotion === "excited" || emotion === "confident" ? 92 :
                    emotion === "calm" || emotion === "relieved" ? 88 :
                    emotion === "neutral" || emotion === "curious" ? 80 :
                    emotion === "bored" ? 60 :
                    emotion === "frustrated" || emotion === "anxious" ? 52 :
                    emotion === "sad" ? 44 : 70
                  );
                  const shiftScore = Math.max(10, Math.min(100, Math.round(rawScore)));
                  
                  const warningTier = (rawArgs.warningTier as string) || (
                    shiftScore >= 75 ? "green" :
                    shiftScore >= 50 ? "amber" : "red"
                  );

                  const congruence = (rawArgs.congruence as string) || (
                    emotion === "sad" || emotion === "bored" ? "masking_suspected" : "congruent"
                  );

                  const daicMarkers = {
                    pitchSemitoneRange: typeof rawArgs.pitchSemitoneRange === "number" 
                      ? rawArgs.pitchSemitoneRange 
                      : (congruence === "masking_suspected" ? 2.1 : emotion === "happy" ? 6.2 : 4.6),
                    pauseRatio: typeof rawArgs.pauseRatio === "number" 
                      ? rawArgs.pauseRatio 
                      : (congruence === "cognitive_delay" ? 0.46 : 0.18),
                    pitchVariabilityHz: typeof rawArgs.pitchVariabilityHz === "number" 
                      ? rawArgs.pitchVariabilityHz 
                      : (congruence === "masking_suspected" ? 11 : 28),
                  };

                  const readiness = {
                    score: shiftScore,
                    warningTier,
                    congruence,
                    congruenceExplanation: rawArgs.congruenceExplanation || "Bimodal alignment between spoken words and vocal acoustic biomarkers.",
                    recommendation: rawArgs.recommendation || (
                      warningTier === "green" ? "Captain is alert and fit for shift duty." :
                      warningTier === "amber" ? "Mild fatigue detected: recommend a 15-minute coffee or hydration break before high-speed routes." :
                      "Elevated fatigue risk: recommend check-in with depot dispatch."
                    ),
                    sustainedTurnsEvaluated: 1,
                    daicMarkers,
                  };

                  console.log(`[EMOTION DETECTED] ${emotion} (${confidence}) | Readiness: ${shiftScore}% (${warningTier.toUpperCase()}) | Congruence: ${congruence} | VAD: [V=${vad.valence.toFixed(2)}, A=${vad.arousal.toFixed(2)}, D=${vad.dominance.toFixed(2)}]`);
                  
                  // Forward emotion data with VAD, biomarkers & readiness to client
                  if (clientWs.readyState === WebSocket.OPEN) {
                    clientWs.send(JSON.stringify({
                      type: "emotion",
                      emotion,
                      confidence,
                      reasoning,
                      vad,
                      blends: blends.length > 0 ? blends : undefined,
                      acoustics,
                      readiness,
                      isSessionComplete: !!rawArgs.isSessionComplete,
                    }));

                    if (rawArgs.isSessionComplete) {
                      console.log("[AI ENDED SESSION] Agent marked morning check-in complete. Setting pendingCallTermination flag.");
                      pendingCallTermination = true;
                      pendingReadiness = readiness;
                      clientWs.send(JSON.stringify({
                        type: "session-completed",
                        reason: "AI Co-Pilot concluded check-in and issued final clearance.",
                        readiness,
                      }));
                      // Fallback timer: terminate session if turnComplete doesn't fire within 3500ms
                      setTimeout(() => {
                        finishAndTerminateSession();
                      }, 3500);
                    }
                  }

                  // Acknowledge the function call using official SDK method
                  try {
                    const toolRespPayload = {
                      functionResponses: [
                        {
                          name: "reportEmotion",
                          response: { output: { acknowledged: true } },
                          id: call.id || "call_report_emotion",
                        },
                      ],
                    };

                    if (typeof geminiSession.sendToolResponse === "function") {
                      geminiSession.sendToolResponse(toolRespPayload);
                    } else if (typeof geminiSession.send === "function") {
                      await geminiSession.send({ toolResponse: toolRespPayload });
                    }
                  } catch (err) {
                    console.error("Error sending tool response acknowledgment:", err);
                  }
                }
              }
            }

            // 2. Handle incoming audio response chunks
            const parts = message.serverContent?.modelTurn?.parts;
            if (parts) {
              for (const part of parts) {
                if (part.inlineData?.data && clientWs.readyState === WebSocket.OPEN) {
                  clientWs.send(JSON.stringify({
                    type: "audio",
                    audio: part.inlineData.data,
                  }));
                }
                if (part.text && clientWs.readyState === WebSocket.OPEN) {
                  clientWs.send(JSON.stringify({
                    type: "agent-text",
                    text: part.text,
                  }));
                }
              }
            }

            // Also check outputTranscription if provided
            const outputTx = (message.serverContent as any)?.outputTranscription;
            if (outputTx?.text && clientWs.readyState === WebSocket.OPEN) {
              clientWs.send(JSON.stringify({
                type: "agent-text",
                text: outputTx.text,
              }));
            }

            // 3. Handle speech interruption
            if (message.serverContent?.interrupted && clientWs.readyState === WebSocket.OPEN) {
              console.log("Gemini session was interrupted by the user speaking");
              clientWs.send(JSON.stringify({ type: "interrupted" }));
            }

            // 4. Handle end of turn
            if (message.serverContent?.turnComplete && clientWs.readyState === WebSocket.OPEN) {
              clientWs.send(JSON.stringify({ type: "turn-complete" }));
              if (pendingCallTermination) {
                console.log("[AI TURN COMPLETE] Farewell turn complete. Hanging up session cleanly.");
                setTimeout(() => {
                  finishAndTerminateSession();
                }, 400);
              }
            }

            // 5. Handle user audio transcription
            const interimTx = (message.serverContent as any)?.interimInputTranscription;
            if (interimTx && clientWs.readyState === WebSocket.OPEN) {
              const textVal = typeof interimTx === "string" ? interimTx : interimTx?.text;
              if (textVal) {
                console.log(`[SPEECH ASR INTERIM] ${textVal}`);
                clientWs.send(JSON.stringify({
                  type: "user-text",
                  text: textVal,
                  isInterim: true,
                }));
              }
            }

            const inputTx = (message.serverContent as any)?.inputTranscription || (message.serverContent as any)?.inputAudioTranscription;
            if (inputTx && clientWs.readyState === WebSocket.OPEN) {
              const textVal = typeof inputTx === "string" ? inputTx : (inputTx as any).text;
              if (textVal) {
                console.log(`[SPEECH ASR FINAL] ${textVal}`);
                clientWs.send(JSON.stringify({
                  type: "user-text",
                  text: textVal,
                  isInterim: false,
                }));
              }
            }
          },
          onclose: (e: any) => {
            console.log("Gemini session onclose received:", e);
            if (!sessionEstablished && rejectConnect) {
              const code = e?.code || 1008;
              const reason = e?.reason || "Connection closed during handshake";
              rejectConnect(new Error(
                code === 1008
                  ? `Gemini authentication rejected (code 1008): ${reason}. Please verify GEMINI_API_KEY.`
                  : `Gemini Live connection closed before open (code ${code}): ${reason}`
              ));
            }
          },
          onerror: (err: any) => {
            console.log("Gemini session onerror received:", err);
            if (!sessionEstablished && rejectConnect) {
              rejectConnect(new Error(`Gemini Live socket error: ${err?.message || err}`));
            }
          },
        },
      });

      // Timeout race: don't hang indefinitely if connection stalls
      const timeoutPromise = new Promise((_, reject) =>
        setTimeout(() => reject(new Error("Gemini Live connection timed out after 18s. Please retry.")), 18000)
      );

      geminiSession = await Promise.race([connectPromise, earlyFailPromise, timeoutPromise]);
      sessionEstablished = true;

      console.log("Connected to Gemini Live session successfully");
      clientWs.send(JSON.stringify({ type: "status", status: "connected", message: "Ready to speak! Your emotions will be analyzed." }));

    } catch (error: any) {
      console.error("Failed to connect to Gemini Live session:", error);
      const errStr = String(error?.message || error || "");
      const isAuthError = errStr.includes("authentication") || 
                          errStr.includes("credentials") || 
                          errStr.includes("1008") ||
                          errStr.includes("API Key");

      const userMessage = isAuthError
        ? "Gemini API Key Authentication Error: The current GEMINI_API_KEY is not recognized or authorized. You can test in Local Affective DSP mode or update your key in Settings > Secrets."
        : (error?.message || "Internal server error connecting to voice session");

      clientWs.send(JSON.stringify({
        type: "status",
        status: "error",
        errorType: isAuthError ? "auth" : "connection",
        message: userMessage,
      }));
      setTimeout(() => {
        try { clientWs.close(); } catch (e) {}
      }, 500);
      return;
    }

    // Handle messages coming from client
    clientWs.on("message", (rawMsg) => {
      if (isClosed || !geminiSession) return;
      try {
        const data = JSON.parse(rawMsg.toString());

        if (data.type === "end-call" || data.type === "disconnect") {
          console.log("[CLIENT ENDED SESSION] Ending Gemini live session.");
          try {
            if (geminiSession) {
              geminiSession.close();
            }
          } catch (e) {}
          if (clientWs.readyState === WebSocket.OPEN) {
            clientWs.send(JSON.stringify({ type: "call-ended", reason: "Check-in call concluded." }));
          }
          return;
        }

        if (data.type === "audio" && data.audio) {
          // Forward raw user audio to Gemini Live API
          geminiSession.sendRealtimeInput({
            audio: {
              data: data.audio,
              mimeType: "audio/pcm;rate=16000",
            },
          });
        } else if (data.type === "text" && data.text) {
          // Support sending text messages with turnComplete so agent responds immediately with audio & emotion report
          try {
            if (typeof (geminiSession as any).sendClientContent === "function") {
              (geminiSession as any).sendClientContent({
                turns: [{ role: "user", parts: [{ text: data.text }] }],
                turnComplete: true,
              });
            } else if (typeof (geminiSession as any).send === "function") {
              (geminiSession as any).send({
                clientContent: {
                  turns: [{ role: "user", parts: [{ text: data.text }] }],
                  turnComplete: true,
                },
              });
            } else {
              geminiSession.sendRealtimeInput({
                text: data.text,
              });
            }
          } catch (e) {
            geminiSession.sendRealtimeInput({ text: data.text });
          }
        }
      } catch (err) {
        console.error("Error processing client WebSocket message:", err);
      }
    });

    clientWs.on("close", () => {
      console.log("Client disconnected, closing Gemini session");
      isClosed = true;
      if (geminiSession) {
        try {
          geminiSession.close();
        } catch (e) {
          // Safe disconnect
        }
      }
    });

    clientWs.on("error", (err) => {
      console.error("Client WS error:", err);
      isClosed = true;
      if (geminiSession) {
        try {
          geminiSession.close();
        } catch (e) {
          // Safe disconnect
        }
      }
    });
  });

  // Integrate Vite for asset bundling & serving
  if (process.env.NODE_ENV !== "production") {
    console.log("Starting in development mode with Vite middleware...");
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: "spa",
    });
    app.use(vite.middlewares);
  } else {
    console.log("Starting in production mode...");
    const distPath = path.join(process.cwd(), "dist");
    app.use(express.static(distPath));
    app.get("*", (req, res) => {
      res.sendFile(path.join(distPath, "index.html"));
    });
  }

  server.listen(PORT, "0.0.0.0", () => {
    console.log(`Server successfully booted and listening at http://localhost:${PORT}`);
  });
}

startServer().catch((error) => {
  console.error("Critical error starting Express + WebSockets server:", error);
});
