/** Client for the local Python engine. Everything is loopback-only. */

import type {
  AcousticProfile,
  Assessment,
  BaselineStats,
  CaptureState,
  EngineStatus,
  Prompt,
  ProtocolTask,
  ProvidersState,
  ProviderTestResult,
  TaskProgress,
  Verdict,
} from "../types";

const PORT = import.meta.env.VITE_ENGINE_PORT || 8817;

export const ENGINE_HTTP = "http://127.0.0.1:" + PORT;
export const ENGINE_WS = "ws://127.0.0.1:" + PORT + "/ws/session";
export const ASSESS_WS = "ws://127.0.0.1:" + PORT + "/ws/assess";

export async function fetchHealth(timeoutMs = 2500): Promise<EngineStatus> {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), timeoutMs);
  try {
    const res = await fetch(ENGINE_HTTP + "/health", { signal: ctl.signal });
    if (!res.ok) throw new Error("engine " + res.status);
    return (await res.json()) as EngineStatus;
  } finally {
    clearTimeout(t);
  }
}

export async function postBaseline(
  sessions: { excluded: boolean; features: Record<string, number>; quality?: number }[],
): Promise<BaselineStats> {
  const res = await fetch(ENGINE_HTTP + "/baseline", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ sessions }),
  });
  if (!res.ok) throw new Error("baseline " + res.status);
  return (await res.json()) as BaselineStats;
}

export async function warmup(): Promise<EngineStatus> {
  const res = await fetch(ENGINE_HTTP + "/warmup", { method: "POST" });
  return (await res.json()) as EngineStatus;
}

// ---------------------------------------------------------------- live session
export type SessionEvent =
  | {
      type: "ready";
      driver: { name: string; calibrated: boolean };
      engine: unknown;
      /** null when the agent speaks for itself. */
      prompt: Prompt | null;
      /**
       * "live" = the model voices its turns, "text" = scripted fallback, and
       * "monitor" = this session only measures; the browser runs the agent.
       */
      agent: "live" | "text" | "monitor";
      /** The Live model that opened, e.g. "gemini-3.8-live". */
      voiceModel?: string | null;
      /** Why the browser voice is standing in, when it is. */
      voiceError?: string | null;
      /** Interview shape: target length, planned exchanges, stage labels. */
      conversation?: {
        targetSeconds: number;
        maxSeconds: number;
        idealTurns: number;
        stages: { id: string; label: string }[];
      };
    }
  | { type: "agent_audio"; data: string; rate: number }
  | { type: "agent_text"; text: string }
  | { type: "agent_turn_end" }
  | { type: "agent_complete" }
  | { type: "interrupted" }
  | { type: "agent_turn_end" }
  | { type: "speech_start"; utteranceId: string }
  | { type: "discarded"; reason: string; durationMs: number }
  | { type: "analysing"; utteranceId: string }
  | { type: "turn"; utteranceId: string; turnIndex: number; profile: AcousticProfile; assessment: Assessment; partial: Verdict }
  | { type: "prompt"; prompt: Prompt }
  | { type: "ready_to_close"; verdict: Verdict }
  | { type: "verdict"; verdict: Verdict }
  | { type: "error"; message: string };

export interface SessionStartPayload {
  driverId: string;
  driverName: string;
  calibrated: boolean;
  baseline: BaselineStats | null;
  /**
   * "monitor" turns the engine into a measuring instrument only: it opens no
   * model session, speaks no prompts, and scores the transcript the browser
   * hands it. The conversation itself runs on /api/live.
   */
  mode?: "monitor";
}

export class SessionClient {
  private ws: WebSocket | null = null;
  onEvent: (e: SessionEvent) => void = () => {};
  onClose: (code: number) => void = () => {};

  open(): Promise<void> {
    return new Promise((resolve, reject) => {
      const ws = new WebSocket(ENGINE_WS);
      this.ws = ws;
      const fail = () => reject(new Error("could not reach the local engine"));
      ws.onerror = fail;
      ws.onopen = () => {
        ws.onerror = null;
        resolve();
      };
      ws.onmessage = (ev) => {
        try {
          this.onEvent(JSON.parse(ev.data) as SessionEvent);
        } catch {
          /* ignore malformed frame */
        }
      };
      ws.onclose = (ev) => this.onClose(ev.code);
    });
  }

  start(payload: SessionStartPayload) {
    this.send({ type: "start", ...payload });
  }

  sendAudio(pcm16: ArrayBuffer) {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) return;
    this.ws.send(JSON.stringify({ type: "audio", pcm: base64FromBuffer(pcm16) }));
  }

  agentDone() {
    this.send({ type: "agent_done" });
  }

  /** The driver's finished words for the turn, straight from the live session. */
  sendTranscript(text: string) {
    if (text.trim()) this.send({ type: "turn_text", text });
  }

  end() {
    this.send({ type: "end" });
  }

  close() {
    try {
      this.ws?.close();
    } catch {
      /* noop */
    }
    this.ws = null;
  }

  private send(obj: unknown) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify(obj));
  }
}

// --------------------------------------------------------- structured assessment
export type AssessEvent =
  | {
      type: "ready";
      driver: { name: string | null; calibrated: boolean };
      engine: unknown;
      protocol: ProtocolTask[];
      session: { minSpeechSec: number; minTasks: number; tasks: number };
    }
  | { type: "task_armed"; taskId: string; attempt: number; maxSec: number }
  | { type: "voicing"; taskId: string }
  | ({ type: "capture" } & CaptureState)
  | { type: "analysing"; taskId: string }
  | {
      type: "task_result";
      taskId: string;
      accepted: boolean;
      reasons: string[];
      profile: AcousticProfile;
      speechSec: number;
      quality: number;
      progress: TaskProgress;
    }
  | { type: "task_cleared"; taskId: string; progress: TaskProgress }
  | { type: "protocol_complete"; progress: TaskProgress }
  | { type: "verdict"; verdict: Verdict }
  | { type: "error"; message: string };

export class AssessmentClient {
  private ws: WebSocket | null = null;
  onEvent: (e: AssessEvent) => void = () => {};
  onClose: (code: number) => void = () => {};

  open(): Promise<void> {
    return new Promise((resolve, reject) => {
      const ws = new WebSocket(ASSESS_WS);
      this.ws = ws;
      ws.onerror = () => reject(new Error("could not reach the local engine"));
      ws.onopen = () => {
        ws.onerror = null;
        resolve();
      };
      ws.onmessage = (ev) => {
        try {
          this.onEvent(JSON.parse(ev.data) as AssessEvent);
        } catch {
          /* ignore malformed frame */
        }
      };
      ws.onclose = (ev) => this.onClose(ev.code);
    });
  }

  start(payload: { driverId: string; driverName: string; calibrated: boolean; baseline: BaselineStats | null }) {
    this.send({ type: "start", ...payload });
  }

  begin(taskId: string) {
    this.send({ type: "task_begin", taskId });
  }

  sendAudio(pcm16: ArrayBuffer) {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) return;
    this.ws.send(JSON.stringify({ type: "audio", pcm: base64FromBuffer(pcm16) }));
  }

  endTask() {
    this.send({ type: "task_end" });
  }

  retry(taskId: string) {
    this.send({ type: "retry", taskId });
  }

  finish() {
    this.send({ type: "finish" });
  }

  close() {
    try {
      this.ws?.close();
    } catch {
      /* noop */
    }
    this.ws = null;
  }

  private send(obj: unknown) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify(obj));
  }
}

export function base64FromBuffer(buf: ArrayBuffer): string {
  const bytes = new Uint8Array(buf);
  let bin = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    bin += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(bin);
}

// ------------------------------------------------------------------ providers
export async function fetchProviders(): Promise<ProvidersState> {
  const res = await fetch(ENGINE_HTTP + "/providers");
  if (!res.ok) throw new Error("providers " + res.status);
  return (await res.json()) as ProvidersState;
}

export async function saveProviders(patch: Record<string, unknown>): Promise<ProvidersState> {
  const res = await fetch(ENGINE_HTTP + "/providers", {
    method: "PUT",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(patch),
  });
  if (!res.ok) {
    let detail = "providers " + res.status;
    try {
      const body = (await res.json()) as { detail?: string };
      if (body?.detail) detail = body.detail;
    } catch {
      /* non-JSON error body */
    }
    throw new Error(detail);
  }
  return (await res.json()) as ProvidersState;
}

export async function testProvider(provider?: string): Promise<ProviderTestResult> {
  const res = await fetch(ENGINE_HTTP + "/providers/test", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(provider ? { provider } : {}),
  });
  return (await res.json()) as ProviderTestResult;
}
