/**
 * Local app server.
 *
 * Serves the built (or in-development) UI on :3100 and supervises the Python
 * inference engine on :8817. If an engine is already listening we reuse it, so
 * `npm run engine` + `npm run dev` works exactly as well as `npm run dev` alone.
 */

import express from "express";
import fs from "fs";
import http from "http";
import path from "path";
import { spawn, type ChildProcess } from "child_process";
import { createServer as createViteServer } from "vite";
import { WebSocketServer, WebSocket } from "ws";

// PORT=0 is inherited from some shells; an explicit 0 would bind a random port
// and break the preview, so fall back on the default for anything non-positive.
const PORT = Number(process.env.PORT) > 0 ? Number(process.env.PORT) : 3100;
const ENGINE_PORT = Number(process.env.ENGINE_PORT) > 0 ? Number(process.env.ENGINE_PORT) : 8817;
const ROOT = process.cwd();
const NO_ENGINE = process.env.NO_ENGINE === "1";

const pythonBin = path.join(
  ROOT,
  "ai-engine",
  ".venv",
  process.platform === "win32" ? "Scripts/python.exe" : "bin/python",
);

let engineChild: ChildProcess | null = null;

async function engineReachable(timeoutMs = 900): Promise<boolean> {
  try {
    const ctl = new AbortController();
    const t = setTimeout(() => ctl.abort(), timeoutMs);
    const res = await fetch(`http://127.0.0.1:${ENGINE_PORT}/health`, { signal: ctl.signal });
    clearTimeout(t);
    return res.ok;
  } catch {
    return false;
  }
}

async function startEngine(): Promise<void> {
  if (NO_ENGINE) return;
  if (await engineReachable()) {
    console.log(`[engine] reusing existing engine on :${ENGINE_PORT}`);
    return;
  }
  if (!fs.existsSync(pythonBin)) {
    console.error(`[engine] python venv not found at ${pythonBin}`);
    console.error("[engine] run: cd ai-engine && python -m venv .venv && .venv/Scripts/python -m pip install -r requirements.txt torch --index-url https://download.pytorch.org/whl/cu126");
    return;
  }
  const logDir = path.join(ROOT, "ai-engine", "logs");
  fs.mkdirSync(logDir, { recursive: true });
  const out = fs.createWriteStream(path.join(logDir, "engine.log"), { flags: "a" });
  out.write(`\n\n=== engine start ${new Date().toISOString()} ===\n`);

  engineChild = spawn(pythonBin, ["-m", "engine.server"], {
    cwd: path.join(ROOT, "ai-engine"),
    env: { ...process.env, PYTHONUNBUFFERED: "1", ENGINE_PORT: String(ENGINE_PORT) },
    stdio: ["ignore", "pipe", "pipe"],
  });
  engineChild.stdout?.pipe(out);
  engineChild.stderr?.pipe(out);
  engineChild.on("exit", (code) => {
    out.write(`=== engine exited ${code} ===\n`);
    console.log(`[engine] exited with code ${code}`);
    engineChild = null;
  });

  for (let i = 0; i < 120; i++) {
    await new Promise((r) => setTimeout(r, 500));
    if (await engineReachable()) {
      console.log(`[engine] up on :${ENGINE_PORT}`);
      return;
    }
  }
  console.warn("[engine] did not answer /health yet; models may still be loading");
}

// ---------------------------------------------------------------- live agent
/**
 * The conversational agent, proxied straight from this server to Gemini Live.
 *
 * This is the whole point of the architecture: the browser never holds the API
 * key, one Live session carries the entire conversation, and the *session
 * itself* produces both voices of the transcript (`inputAudioTranscription` and
 * `outputAudioTranscription`). Nothing here makes a second model call, so a
 * conversation costs exactly one request and can never be starved by a per-turn
 * transcription budget.
 *
 * The Python engine is not in this path at all. It listens to the same
 * microphone frames on a separate socket and does the measuring.
 */
const LIVE_MODEL = "gemini-3.8-live";
const GEMINI_WS =
  "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent";

/**
 * The key lives with the engine; one source of truth, never sent to a browser.
 *
 * The project file is read first so the key in ai-engine/.env is the one this
 * app runs on, with the machine's own key (kept there as GEMINI_API_KEY_BACKUP)
 * as the fallback when the file has none.
 */
function geminiKey(): string | null {
  const clean = (v: string | undefined) => (v || "").trim().replace(/^["']|["']$/g, "");
  try {
    const raw = fs.readFileSync(path.join(ROOT, "ai-engine", ".env"), "utf8");
    for (const line of raw.split(/\r?\n/)) {
      const m = line.match(/^\s*(?:export\s+)?(?:GEMINI_API_KEY|GOOGLE_API_KEY)\s*=\s*(.+)\s*$/);
      const key = clean(m?.[1]);
      if (key) return key;
    }
  } catch {
    /* no .env: the environment is next */
  }
  return clean(process.env.GEMINI_API_KEY) || clean(process.env.GOOGLE_API_KEY) || null;
}

const CONVERSATION_INSTRUCTION = [
  "You are talking with a commercial driver in the few minutes before their shift, out loud, like a person would.",
  "You are not reading a questionnaire: you hear what they actually tell you, and what you ask next comes out of their answer. Everything is in English and every reply is spoken.",
  "One or two short sentences per turn, contractions, ordinary spoken English. Never read out numbers, scores or measurements, and never say you are assessing them. At most one question per turn.",
  "Before you ask anything, react to the specific thing they just said, then let the next question grow from it. Never repeat a question they have already answered.",
  "Be curious about whatever affects the next few hours: sleep, how long they have been awake, their body, food and water, what is on their mind, what the shift asks of them. That is not a list to march through.",
  "Soft, slow or accented speech is normal here. Wait for the whole thought and never talk over a pause. If an answer is a single word, ask once for a sentence.",
  "Once you have the picture, or when they say they are ready, give a short specific send-off and stop asking questions.",
].join("\n\n");

const VOCABULARY = [
  "pre-trip check", "pre-trip inspection", "depot", "dispatch", "RTA", "shift",
  "night shift", "morning shift", "airport transfer", "highway route", "taxi",
  "passengers", "breaks", "rest", "slept", "feeling steady", "feeling tired",
];

function attachLiveAgent(server: http.Server): void {
  const wss = new WebSocketServer({ noServer: true, maxPayload: 64 * 1024 * 1024 });

  server.on("upgrade", (req, socket, head) => {
    let pathname = "";
    try {
      pathname = req.url ? new URL(req.url, `http://${req.headers.host ?? "localhost"}`).pathname : "";
    } catch {
      pathname = "";
    }
    if (pathname !== "/api/live") return; // leave every other upgrade to its owner
    wss.handleUpgrade(req, socket as never, head, (client) => wss.emit("connection", client, req));
  });

  wss.on("connection", (client: WebSocket) => {
    let upstream: WebSocket | null = null;
    let done = false;

    const toClient = (payload: unknown) => {
      if (client.readyState === WebSocket.OPEN) client.send(JSON.stringify(payload));
    };
    const fail = (message: string) => {
      toClient({ type: "status", status: "error", message });
      try {
        client.close();
      } catch {
        /* already gone */
      }
    };

    const key = geminiKey();
    if (!key) {
      fail("No Gemini API key found. Add GEMINI_API_KEY to ai-engine/.env (or the environment) and restart.");
      return;
    }

    toClient({ type: "status", status: "connecting", message: "Connecting to Gemini Live…" });

    upstream = new WebSocket(`${GEMINI_WS}?key=${encodeURIComponent(key)}`, {
      maxPayload: 64 * 1024 * 1024,
      handshakeTimeout: 15000,
    });

    upstream.on("open", () => {
      upstream?.send(
        JSON.stringify({
          setup: {
            model: `models/${LIVE_MODEL}`,
            generationConfig: {
              // Voice out, always. Text comes from the two transcription blocks.
              responseModalities: ["AUDIO"],
              temperature: 0.8,
              speechConfig: { voiceConfig: { prebuiltVoiceConfig: { voiceName: "Zephyr" } } },
            },
            systemInstruction: { parts: [{ text: CONVERSATION_INSTRUCTION }] },
            inputAudioTranscription: { languageCodes: ["en-US"], customVocabulary: VOCABULARY },
            outputAudioTranscription: {},
            contextWindowCompression: { slidingWindow: {} },
          },
        }),
      );
    });

    upstream.on("message", (raw) => {
      if (done) return;
      let msg: any = null;
      try {
        msg = JSON.parse(raw.toString());
      } catch {
        return;
      }

      if (msg.setupComplete) {
        toClient({ type: "status", status: "connected", message: "Connected — start speaking." });
        return;
      }
      if (msg.goAway) {
        toClient({ type: "status", status: "error", message: "Gemini Live is closing the session." });
        return;
      }
      if (msg.error) {
        const detail = msg.error?.message || "Gemini Live error";
        toClient({ type: "status", status: "error", message: String(detail).slice(0, 300) });
        return;
      }

      // Model audio (24 kHz PCM16), plus whatever text it streams alongside.
      const parts = msg.serverContent?.modelTurn?.parts ?? [];
      for (const part of parts) {
        if (part.inlineData?.data) toClient({ type: "audio", audio: part.inlineData.data });
        if (part.text) toClient({ type: "agent-text", text: part.text });
      }
      const said = msg.serverContent?.outputTranscription;
      if (said?.text) toClient({ type: "agent-text", text: said.text });

      // Driver captions: interim while they speak, final when the turn closes.
      const interim = msg.serverContent?.interimInputTranscription;
      if (interim?.text) toClient({ type: "user-text", text: interim.text, isInterim: true });
      const final = msg.serverContent?.inputTranscription;
      if (final?.text) toClient({ type: "user-text", text: final.text, isInterim: false });

      if (msg.serverContent?.interrupted) toClient({ type: "interrupted" });
      if (msg.serverContent?.turnComplete) toClient({ type: "turn-complete" });
    });

    upstream.on("error", (err: Error) => {
      if (!done) fail(`Gemini Live socket error: ${err.message}`);
    });

    upstream.on("close", (code: number, reason: Buffer) => {
      if (done) return;
      const why = reason?.toString() || "";
      // 1000/1005 are ordinary closes after the agent ended the call.
      if (code !== 1000 && code !== 1005) {
        toClient({
          type: "status",
          status: "error",
          message:
            code === 1008
              ? "Gemini rejected the API key (1008). Check GEMINI_API_KEY."
              : `Gemini Live closed (${code})${why ? `: ${why}` : ""}`.slice(0, 300),
        });
      }
      try {
        client.close();
      } catch {
        /* already gone */
      }
    });

    client.on("message", (raw) => {
      if (!upstream || upstream.readyState !== WebSocket.OPEN) return;
      try {
        const data = JSON.parse(raw.toString());
        if (data.type === "audio" && data.audio) {
          upstream.send(
            JSON.stringify({
              realtimeInput: {
                audio: { data: data.audio, mimeType: "audio/pcm;rate=16000" },
              },
            }),
          );
        } else if (data.type === "text" && data.text) {
          upstream.send(
            JSON.stringify({
              clientContent: {
                turns: [{ role: "user", parts: [{ text: data.text }] }],
                turnComplete: true,
              },
            }),
          );
        } else if (data.type === "end-call") {
          done = true;
          try {
            upstream.close();
          } catch {
            /* already closed */
          }
          toClient({ type: "status", status: "closed", message: "Call ended." });
          try {
            client.close();
          } catch {
            /* already gone */
          }
        }
      } catch {
        /* a malformed frame must not take the call down */
      }
    });

    client.on("close", () => {
      done = true;
      try {
        upstream?.close();
      } catch {
        /* already closed */
      }
    });
    client.on("error", () => {
      done = true;
      try {
        upstream?.close();
      } catch {
        /* already closed */
      }
    });
  });

  console.log(`[live] /api/live -> ${LIVE_MODEL} (one session per conversation)`);
}

function shutdown() {
  if (engineChild && !engineChild.killed) {
    try {
      engineChild.kill();
    } catch {}
  }
  process.exit(0);
}

async function main() {
  await startEngine();

  const app = express();
  const server = http.createServer(app);
  attachLiveAgent(server);

  app.get("/api/local/health", (_req, res) => {
    res.json({ app: "ok", enginePort: ENGINE_PORT, engineSupervised: !!engineChild });
  });

  if (process.env.NODE_ENV !== "production") {
    const vite = await createViteServer({ server: { middlewareMode: true }, appType: "spa" });
    app.use(vite.middlewares);
  } else {
    const dist = path.join(ROOT, "dist");
    app.use(express.static(dist));
    app.get("*", (_req, res) => res.sendFile(path.join(dist, "index.html")));
  }

  server.on("error", (err: NodeJS.ErrnoException) => {
    if (err.code === "EADDRINUSE") {
      console.error(`\n  port ${PORT} is already in use — stop the other instance and retry.\n`);
      shutdown();
      return;
    }
    throw err;
  });

  server.listen(PORT, "127.0.0.1", () => {
    const addr = server.address();
    const bound = typeof addr === "object" && addr ? addr.port : PORT;
    console.log(`\n  Shift Note  ->  http://localhost:${bound}`);
    console.log(`  engine     ->  http://127.0.0.1:${ENGINE_PORT}\n`);
  });

  process.on("SIGINT", shutdown);
  process.on("SIGTERM", shutdown);
}

main().catch((err) => {
  console.error("failed to start:", err);
  process.exit(1);
});
