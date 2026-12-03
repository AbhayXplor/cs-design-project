# Complete Guide: Building a Real-Time Two-Way Conversational Gemini Live Voice AI

This guide explains how to build a real-time voice AI that talks back and forth with a user like a real human. Every API call, event name, audio sample rate, and code snippet below is verified against the official `@google/genai` TypeScript SDK and a working live deployment.

---

## 1. How It Works (Big Picture)

A real human-like voice AI does not wait for you to press "Record", upload a file, wait for transcription, wait for a text reply, and wait for text-to-speech. Instead, both sides stream raw audio continuously over WebSockets:

```
[Browser Microphone]
   │ 1. Capture hardware mic -> resample to 16,000 Hz Mono Int16 PCM
   ▼
[Browser WebSocket Client]  ──── base64 PCM (16 kHz) ────►  [Node.js Server (server.ts)]
   ▲                                                                 │
   │ 4. base64 PCM (24 kHz!) + transcripts + tool events             │ 2. ai.live.connect()
   │                                                                 ▼
[Browser Speaker Queue]                                   [Gemini Live API: gemini-3.8-live]
   │ Play 24,000 Hz chunks back-to-back                      (3. Understands audio directly,
   │ Stop immediately if user interrupts ("barge-in")         speaks back natively, runs tools)
```

### The 3 Rules Most AIs Mess Up
If another AI tried to build this and failed, it almost certainly hit one of these mistakes:
1. **Wrong SDK methods:** `@google/genai` Live API uses **`ai.live.connect({ model, config, callbacks })`**, **`session.sendRealtimeInput({ audio: ... })`**, **`session.sendToolResponse(...)`**, and **`session.sendClientContent(...)`**. Methods like `ai.sessions.create()`, `session.stream`, `generationConfig`, or `{ mediaChunks: [...] }` do not work or are deprecated.
2. **Sample rate mismatch (garbled/slow/chipmunk audio):**
   - **Mic input to Gemini MUST be `16,000 Hz` (16 kHz)** mono 16-bit little-endian PCM.
   - **Audio output from Gemini comes back at `24,000 Hz` (24 kHz)** mono 16-bit little-endian PCM. Playing 24 kHz audio on a 16 kHz `AudioContext` makes the AI sound slow and creepy. Always use a **24 kHz `AudioContext`** for playback and explicitly **resample** mic audio from hardware rate (often 44.1 kHz or 48 kHz) down to 16 kHz.
3. **Echo loops & broken barge-in:** If speaker audio loops back into the mic without echo cancellation, the AI hears itself and stops talking. Conversely, if the user speaks while the AI is talking, you must immediately stop all queued `AudioBufferSourceNode`s — resetting a timestamp alone does not stop already-scheduled audio.

---

## 2. Which Gemini Model & Capabilities to Use

### Model Selection
* **`gemini-3.8-live`** *(Recommended for real-time voice conversation)*:
  * **What it does:** Native audio-to-audio streaming, natural human cadence, interruption ("barge-in") detection, live speech transcription (`inputAudioTranscription` / `outputAudioTranscription`), and function/tool calling mid-conversation.
  * **Modalities:** Set `responseModalities: [Modality.AUDIO]`. You do **not** put `Modality.TEXT` here for a voice agent — you get text captions via `inputAudioTranscription: {}` and `outputAudioTranscription: {}`.
  * **Rule:** Do **not** set `thinkingConfig` on `gemini-3.8-live`.
  * **Available built-in voices:** `"Zephyr"`, `"Puck"`, `"Charon"`, `"Kore"`, `"Fenrir"`.

* **`gemini-3.8-live-extended-thinking`** *(Only if you need heavy reasoning or async background tools during voice)*:
  * Supports `thinkingConfig: { thinkingLevel: ThinkingLevel.LOW | MEDIUM | HIGH }` (not `MINIMAL`).
  * Any tool you give it **must** set `behavior: Behavior.NON_BLOCKING`.
  * Track `message.serverContent?.interactionStatus` (`InteractionStatus.IN_PROGRESS` vs `InteractionStatus.IDLE`) instead of only `turnComplete`, because it may speak short filler phrases while thinking.

*(Do not use deprecated models like `gemini-1.5-*` or `gemini-2.0-*`.)*

### Capabilities Built Into `gemini-3.8-live`
* **Automatic Turn-Taking (VAD):** You do not have to click "Done Speaking". Gemini detects natural pauses and starts answering.
* **Barge-In (Interruption):** If the user speaks while Gemini is talking, Gemini stops generating and sends `{ serverContent: { interrupted: true } }` so your app can stop playback immediately.
* **Live Bilingual-Safe Captions:** Passing `inputAudioTranscription: { languageCodes: ["en-US"] }` (or `[]` for auto-detect) gives you both live interim text (`interimInputTranscription`) and final text (`inputTranscription`), while `outputAudioTranscription: {}` gives text of what the AI spoke.
* **Real-Time Tool / Function Calling:** While talking, Gemini can silently trigger structured JSON functions (e.g., logging sentiment, saving notes, looking up info, or ending the call).

---

## 3. Prerequisites & Installation

Install the required packages (ensure `@google/genai` is `>= 2.29.1` for `gemini-3.8-*`):

```bash
npm install @google/genai@^2.29.1 express ws dotenv
npm install -D typescript @types/express @types/ws @types/node tsx
```

Add your API key to `.env` (server-side only, never in React/client files):
```env
GEMINI_API_KEY=your_api_key_here
```

---

## 4. Step 1: Build the Backend WebSocket Proxy (`server.ts`)

Browsers should never hold `GEMINI_API_KEY`. Run an Express HTTP + WebSocket server that accepts browser connections on `/api/live` and opens an `ai.live.connect()` session to Gemini.

```typescript
import express from "express";
import http from "http";
import { WebSocketServer, WebSocket } from "ws";
import { GoogleGenAI, LiveServerMessage, Modality, Type } from "@google/genai";
import dotenv from "dotenv";

dotenv.config();

const PORT = 3000;
const app = express();
const server = http.createServer(app);
const wss = new WebSocketServer({ noServer: true });

// Initialize SDK lazily server-side
const ai = new GoogleGenAI({
  apiKey: process.env.GEMINI_API_KEY,
  httpOptions: {
    headers: { "User-Agent": "aistudio-build" },
  },
});

// Handle HTTP -> WebSocket upgrade on /api/live
server.on("upgrade", (req, socket, head) => {
  const pathname = req.url ? new URL(req.url, `http://${req.headers.host}`).pathname : "";
  if (pathname === "/api/live") {
    wss.handleUpgrade(req, socket, head, (ws) => wss.emit("connection", ws, req));
  } else {
    socket.destroy();
  }
});

wss.on("connection", async (clientWs: WebSocket) => {
  let geminiSession: any = null;
  let isClosed = false;
  let sessionEstablished = false;
  let rejectConnect: ((err: Error) => void) | null = null;

  clientWs.send(JSON.stringify({ type: "status", status: "connecting", message: "Connecting to Gemini Live..." }));

  try {
    const earlyFailPromise = new Promise((_, reject) => {
      rejectConnect = reject;
    });

    const connectPromise = ai.live.connect({
      model: "gemini-3.8-live",
      config: {
        // Must be [Modality.AUDIO] for voice agents
        responseModalities: [Modality.AUDIO],
        speechConfig: {
          voiceConfig: {
            // Options: "Zephyr", "Puck", "Charon", "Kore", "Fenrir"
            prebuiltVoiceConfig: { voiceName: "Zephyr" },
          },
        },
        systemInstruction:
          "You are a warm, natural conversational partner. Speak concisely in 1 to 2 sentences at a time, wait patiently if the user pauses briefly, and respond like a helpful human.",
        // Enable speech-to-text transcripts for both sides
        inputAudioTranscription: {
          languageCodes: ["en-US"], // Omit or use [] for auto language detection
        },
        outputAudioTranscription: {},
        // Optional: allow Gemini to call structured functions mid-conversation
        tools: [
          {
            functionDeclarations: [
              {
                name: "logMood",
                description: "Logs the user's current mood or intent when clear from speech.",
                parameters: {
                  type: Type.OBJECT,
                  properties: {
                    mood: { type: Type.STRING, description: "Short mood label, e.g. calm, stressed, excited" },
                    summary: { type: Type.STRING, description: "One sentence reason" },
                  },
                  required: ["mood", "summary"],
                },
              },
            ],
          },
        ],
      },
      callbacks: {
        onmessage: (message: LiveServerMessage) => {
          if (isClosed || clientWs.readyState !== WebSocket.OPEN) return;

          // 1. Tool calls from Gemini -> forward to client + send required acknowledgment back to Gemini
          if (message.toolCall?.functionCalls) {
            for (const call of message.toolCall.functionCalls) {
              clientWs.send(JSON.stringify({ type: "tool", name: call.name, args: call.args }));
              try {
                geminiSession?.sendToolResponse({
                  functionResponses: [
                    {
                      id: call.id,
                      name: call.name,
                      response: { output: { ok: true } },
                    },
                  ],
                });
              } catch (err) {
                console.error("Failed to send tool response:", err);
              }
            }
          }

          // 2. Model audio output (24 kHz Int16 PCM base64) & inline text
          const parts = message.serverContent?.modelTurn?.parts ?? [];
          for (const part of parts) {
            if (part.inlineData?.data) {
              clientWs.send(JSON.stringify({ type: "audio", audio: part.inlineData.data }));
            }
            if (part.text) {
              clientWs.send(JSON.stringify({ type: "agent-text", text: part.text }));
            }
          }

          // 3. Model speech transcription (captions of what Gemini spoke)
          const outputTx = (message.serverContent as any)?.outputTranscription;
          if (outputTx?.text) {
            clientWs.send(JSON.stringify({ type: "agent-text", text: outputTx.text }));
          }

          // 4. User speech transcription (live interim + final)
          const interimTx = (message.serverContent as any)?.interimInputTranscription;
          if (interimTx?.text) {
            clientWs.send(JSON.stringify({ type: "user-text", text: interimTx.text, isInterim: true }));
          }
          const inputTx = (message.serverContent as any)?.inputTranscription;
          if (inputTx?.text) {
            clientWs.send(JSON.stringify({ type: "user-text", text: inputTx.text, isInterim: false }));
          }

          // 5. Barge-in (user interrupted AI mid-sentence)
          if (message.serverContent?.interrupted) {
            clientWs.send(JSON.stringify({ type: "interrupted" }));
          }

          // 6. AI finished speaking its turn
          if (message.serverContent?.turnComplete) {
            clientWs.send(JSON.stringify({ type: "turn-complete" }));
          }
        },
        onclose: (ev: any) => {
          if (!sessionEstablished && rejectConnect) {
            rejectConnect(new Error(`Gemini Live closed during handshake (code ${ev?.code}): ${ev?.reason || "unknown"}`));
          }
        },
        onerror: (err: any) => {
          if (!sessionEstablished && rejectConnect) {
            rejectConnect(new Error(err?.message || "Gemini Live WebSocket error"));
          }
        },
      },
    });

    const timeoutPromise = new Promise((_, reject) =>
      setTimeout(() => reject(new Error("Gemini Live connection timed out after 15s.")), 15000)
    );

    geminiSession = await Promise.race([connectPromise, earlyFailPromise, timeoutPromise]);
    sessionEstablished = true;

    clientWs.send(JSON.stringify({ type: "status", status: "connected", message: "Connected — start speaking!" }));
  } catch (err: any) {
    console.error("Gemini Live connect error:", err);
    if (clientWs.readyState === WebSocket.OPEN) {
      clientWs.send(JSON.stringify({ type: "status", status: "error", message: err?.message || "Connection failed" }));
      clientWs.close();
    }
    return;
  }

  // Forward browser audio/text messages to Gemini
  clientWs.on("message", (raw) => {
    if (isClosed || !geminiSession) return;
    try {
      const msg = JSON.parse(raw.toString());

      if (msg.type === "audio" && msg.audio) {
        // Must use { audio: ... }, NOT { media: ... } or { mediaChunks: ... }
        geminiSession.sendRealtimeInput({
          audio: {
            data: msg.audio,
            mimeType: "audio/pcm;rate=16000",
          },
        });
      } else if (msg.type === "text" && msg.text) {
        // Allows typing text messages inside the same live voice call
        geminiSession.sendClientContent({
          turns: [{ role: "user", parts: [{ text: msg.text }] }],
          turnComplete: true,
        });
      } else if (msg.type === "end-call") {
        isClosed = true;
        try { geminiSession.close(); } catch {}
        clientWs.close();
      }
    } catch (err) {
      console.error("Bad client message:", err);
    }
  });

  clientWs.on("close", () => {
    isClosed = true;
    try { geminiSession?.close(); } catch {}
  });
});

server.listen(PORT, "0.0.0.0", () => {
  console.log(`Server listening on http://localhost:${PORT}`);
});
```

---

## 5. Step 2: Capture & Resample Mic Audio in the Browser (16 kHz PCM)

### Why Resampling Is Mandatory
Even if you request `sampleRate: 16000` in `getUserMedia()`, most desktop and mobile microphones run natively at **44,100 Hz** or **48,000 Hz**. If you forward 48 kHz samples without downsampling, Gemini thinks it received 16 kHz audio — making your voice 3x too slow and unintelligible.

### Part A: Anti-Aliased AudioWorklet (`public/worklet-capture.js`)
Place this file in your `public/` folder so it loads off the main UI thread (zero UI stutter):

```javascript
class ShiftCaptureProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.targetRate = 16000;
    this.frameSize = 320; // 20 ms chunks at 16 kHz
    this.buffer = new Float32Array(this.frameSize);
    this.bufferIdx = 0;
    this.fracPhase = 0;
    this.active = true;

    this.port.onmessage = (e) => {
      if (e.data?.type === "stop") this.active = false;
    };
  }

  process(inputs) {
    if (!this.active) return false;
    const channel = inputs[0]?.[0];
    if (!channel || channel.length === 0) return true;

    const inRate = sampleRate || 48000;
    const ratio = inRate / this.targetRate;

    if (Math.abs(inRate - this.targetRate) < 50) {
      for (let i = 0; i < channel.length; i++) this.pushSample(channel[i]);
      return true;
    }

    let pos = this.fracPhase;
    while (pos < channel.length) {
      const start = Math.floor(pos);
      const end = Math.min(channel.length, Math.floor(pos + ratio));
      let sum = 0;
      let count = 0;
      for (let j = start; j < end; j++) {
        sum += channel[j];
        count++;
      }
      const val = count > 0 ? sum / count : channel[Math.min(start, channel.length - 1)];
      this.pushSample(val);
      pos += ratio;
    }
    this.fracPhase = pos - channel.length;
    return true;
  }

  pushSample(sample) {
    this.buffer[this.bufferIdx++] = sample;
    if (this.bufferIdx >= this.frameSize) {
      const copy = new Float32Array(this.buffer);
      this.port.postMessage({ type: "frame", samples: copy }, [copy.buffer]);
      this.bufferIdx = 0;
    }
  }
}

registerProcessor("shift-capture", ShiftCaptureProcessor);
```

### Part B: Encoding Helper (Float32 -> Little-Endian Int16 PCM -> Base64)
Always use `DataView.setInt16(..., true)` so byte order is guaranteed little-endian across every device:

```typescript
export function float32ToInt16Base64(samples: Float32Array): string {
  const buf = new ArrayBuffer(samples.length * 2);
  const view = new DataView(buf);
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true); // little-endian = true
  }
  const bytes = new Uint8Array(buf);
  let binary = "";
  const chunkSize = 0x8000;
  for (let i = 0; i < bytes.length; i += chunkSize) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunkSize));
  }
  return window.btoa(binary);
}
```

### Part C: Starting the Microphone Without Feedback
Notice how the worklet connects through a **muted `GainNode` (`gain = 0`)** to `audioCtx.destination`. This keeps the browser's audio graph running without echoing your own mic back through your speakers.

```typescript
const stream = await navigator.mediaDevices.getUserMedia({
  audio: {
    channelCount: 1,
    sampleRate: { ideal: 16000 },
    echoCancellation: true,  // Enable when using speakers so AI doesn't hear itself!
    noiseSuppression: false, // Keep false so quiet speech and pauses aren't clipped
    autoGainControl: true,
  },
});

const captureCtx = new AudioContext();
if (captureCtx.state === "suspended") await captureCtx.resume();

const source = captureCtx.createMediaStreamSource(stream);
const mutedSink = captureCtx.createGain();
mutedSink.gain.setValueAtTime(0, captureCtx.currentTime);
mutedSink.connect(captureCtx.destination);

await captureCtx.audioWorklet.addModule("/worklet-capture.js");
const worklet = new AudioWorkletNode(captureCtx, "shift-capture");

worklet.port.onmessage = (ev) => {
  const frame: Float32Array | undefined = ev.data?.samples;
  if (!frame || frame.length === 0) return;

  const base64Audio = float32ToInt16Base64(frame);
  if (wsRef.current?.readyState === WebSocket.OPEN) {
    wsRef.current.send(JSON.stringify({ type: "audio", audio: base64Audio }));
  }
};

source.connect(worklet);
worklet.connect(mutedSink);
```

---

## 6. Step 3: Smooth 24 kHz Audio Playback & Barge-In Stop

Create a dedicated **24,000 Hz `AudioContext`** when the user clicks "Start Call" (must be inside a user click gesture so browsers allow audio playback).

```typescript
// Refs (in React, NEVER store AudioContext or nextPlayTime in useState!)
const outCtxRef = useRef<AudioContext | null>(null);
const nextPlayTimeRef = useRef<number>(0);
const activeSourcesRef = useRef<AudioBufferSourceNode[]>([]);

function initPlaybackContext() {
  if (!outCtxRef.current) {
    outCtxRef.current = new AudioContext({ sampleRate: 24000 }); // Gemini outputs 24 kHz!
  }
  if (outCtxRef.current.state === "suspended") {
    outCtxRef.current.resume();
  }
  nextPlayTimeRef.current = outCtxRef.current.currentTime;
}

function playGeminiAudioChunk(base64Data: string) {
  const ctx = outCtxRef.current;
  if (!ctx) return;

  // 1. Decode base64 -> Uint8Array -> signed 16-bit PCM -> Float32
  const bin = window.atob(base64Data);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const i16 = new Int16Array(bytes.buffer);
  const f32 = new Float32Array(i16.length);
  for (let i = 0; i < i16.length; i++) f32[i] = i16[i] / 32768;

  // 2. Build 24 kHz mono AudioBuffer
  const audioBuffer = ctx.createBuffer(1, f32.length, 24000);
  audioBuffer.getChannelData(0).set(f32);

  const src = ctx.createBufferSource();
  src.buffer = audioBuffer;
  src.connect(ctx.destination);

  // 3. Schedule gapless playback cleanly ahead of current time
  const now = ctx.currentTime;
  if (nextPlayTimeRef.current < now) {
    nextPlayTimeRef.current = now + 0.04; // 40ms jitter buffer
  }
  src.start(nextPlayTimeRef.current);
  nextPlayTimeRef.current += audioBuffer.duration;

  // Track active node so barge-in ("interrupted") can stop it immediately
  activeSourcesRef.current.push(src);
  src.onended = () => {
    activeSourcesRef.current = activeSourcesRef.current.filter((n) => n !== src);
  };
}

function stopPlaybackImmediately() {
  for (const src of activeSourcesRef.current) {
    try { src.stop(); } catch {}
  }
  activeSourcesRef.current = [];
  if (outCtxRef.current) {
    nextPlayTimeRef.current = outCtxRef.current.currentTime;
  }
}
```

### Handling Server WebSocket Events in the Browser
```typescript
const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
const ws = new WebSocket(`${protocol}//${window.location.host}/api/live`);

ws.onmessage = (event) => {
  const msg = JSON.parse(event.data);

  if (msg.type === "audio" && msg.audio) {
    playGeminiAudioChunk(msg.audio);
  } else if (msg.type === "interrupted") {
    // User started speaking while AI was talking -> stop AI voice right away
    stopPlaybackImmediately();
  } else if (msg.type === "user-text" && msg.text) {
    // User speech caption (msg.isInterim tells if partial or final)
  } else if (msg.type === "agent-text" && msg.text) {
    // AI speech caption chunk
  } else if (msg.type === "turn-complete") {
    // AI finished speaking this reply
  } else if (msg.type === "status" && msg.status === "error") {
    console.error("Live error:", msg.message);
  }
};
```

---

## 7. Quick Debugging Checklist (If Anything Goes Wrong)

| Symptom | Root Cause | Fix |
| :--- | :--- | :--- |
| **TypeScript / Runtime error: `sessions.create` or `.stream` is not a function** | Outdated or hallucinated SDK call. | Use `await ai.live.connect({ model: "gemini-3.8-live", config, callbacks })`. |
| **AI sounds slow-motion or deep-voiced** | Playing 24 kHz output chunks on a 16 kHz `AudioContext`. | Set output `new AudioContext({ sampleRate: 24000 })` and `ctx.createBuffer(1, len, 24000)`. |
| **AI hears gibberish or misses everything you say** | Mic runs at 48 kHz and wasn't resampled to 16 kHz. | Resample in `AudioWorklet` (or `ScriptProcessor`) from `sampleRate` to `16000`. |
| **AI replies to itself or cuts off immediately** | Speaker output leaking into mic (acoustic echo loop). | Enable `echoCancellation: true` or test with headphones. |
| **AI keeps talking after you interrupt it** | Client didn't stop scheduled `AudioBufferSourceNode`s on `"interrupted"`. | Track every playing node in `activeSourcesRef` and call `.stop()` on all of them when `msg.type === "interrupted"`. |
| **Audio skips, clicks, or plays words on top of each other** | Calling `source.start()` immediately on network arrival. | Maintain `nextPlayTimeRef` and schedule `src.start(nextPlayTimeRef.current)`. |
| **Browser stays silent even though WebSocket receives `"audio"`** | Browser blocked autoplay before user click. | Initialize and `await outCtx.resume()` inside the button `onClick` handler. |
| **React ignores live updates inside WS / audio callbacks** | Reading `useState` inside closures. | Store WebSocket, contexts, and flags in `useRef`, not just `useState`. |
| **SDK error calling `sendRealtimeInput({ mediaChunks: ... })`** | Deprecated parameter format. | Send `{ audio: { data, mimeType: "audio/pcm;rate=16000" } }`. |
| **Tool call freezes the conversation** | Forgot to acknowledge the function call. | Always call `session.sendToolResponse({ functionResponses: [{ id: call.id, name: call.name, response: ... }] })`. |
