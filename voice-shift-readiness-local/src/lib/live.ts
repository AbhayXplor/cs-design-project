/**
 * The conversational agent, straight from the app server to Gemini Live.
 *
 * One socket is one conversation: it carries microphone audio up, model audio
 * and both transcript voices down. There is no second model call anywhere on
 * this path, so the transcript can never come back empty because a separate
 * transcription request was rate-limited.
 */

import { base64FromBuffer } from "./engine";

export type LiveEvent =
  | { type: "status"; status: string; message: string }
  | { type: "audio"; audio: string }
  | { type: "agentText"; text: string }
  | { type: "userText"; text: string; interim: boolean }
  | { type: "interrupted" }
  | { type: "turnComplete" };

export class LiveAgent {
  private ws: WebSocket | null = null;
  private ended = false;
  onEvent: (e: LiveEvent) => void = () => {};
  onClose: () => void = () => {};

  isOpen(): boolean {
    return this.ws !== null && this.ws.readyState === WebSocket.OPEN;
  }

  connect(timeoutMs = 20000): Promise<void> {
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    return new Promise((resolve, reject) => {
      let settled = false;
      const ws = new WebSocket(`${proto}//${location.host}/api/live`);
      this.ws = ws;

      const finish = (err?: Error) => {
        if (settled) return;
        settled = true;
        window.clearTimeout(timer);
        if (err) reject(err);
        else resolve();
      };
      const timer = window.setTimeout(() => {
        try {
          ws.close();
        } catch {
          /* already gone */
        }
        finish(new Error("Gemini Live did not answer within 20 s."));
      }, timeoutMs);

      ws.onmessage = (ev) => {
        let msg: any = null;
        try {
          msg = JSON.parse(ev.data as string);
        } catch {
          return;
        }
        if (msg.type === "status") {
          if (msg.status === "connected") finish();
          else if (msg.status === "error") finish(new Error(msg.message || "the live agent reported an error"));
          this.onEvent({ type: "status", status: String(msg.status || ""), message: String(msg.message || "") });
          return;
        }
        if (msg.type === "audio" && msg.audio) {
          this.onEvent({ type: "audio", audio: msg.audio });
          return;
        }
        if (msg.type === "agent-text" && msg.text) {
          this.onEvent({ type: "agentText", text: String(msg.text) });
          return;
        }
        if (msg.type === "user-text" && msg.text) {
          this.onEvent({ type: "userText", text: String(msg.text), interim: !!msg.isInterim });
          return;
        }
        if (msg.type === "interrupted") {
          this.onEvent({ type: "interrupted" });
          return;
        }
        if (msg.type === "turn-complete") this.onEvent({ type: "turnComplete" });
      };

      ws.onerror = () => finish(new Error("Could not reach the live agent — is the app server still running?"));
      ws.onclose = () => {
        window.clearTimeout(timer);
        if (!settled) finish(new Error("The live agent closed before it was ready."));
        if (!this.ended) this.onClose();
        this.ws = null;
      };
    });
  }

  /** 16 kHz mono PCM16, exactly as the capture worklet produced it. */
  sendAudio(pcm16: ArrayBuffer) {
    if (!this.isOpen()) return;
    try {
      this.ws!.send(JSON.stringify({ type: "audio", audio: base64FromBuffer(pcm16) }));
    } catch {
      /* a dropped frame must not end the call */
    }
  }

  sendText(text: string) {
    if (!this.isOpen()) return;
    this.ws!.send(JSON.stringify({ type: "text", text }));
  }

  end() {
    this.ended = true;
    if (this.isOpen()) {
      try {
        this.ws!.send(JSON.stringify({ type: "end-call" }));
      } catch {
        /* already gone */
      }
    }
    this.close();
  }

  close() {
    this.ended = true;
    try {
      this.ws?.close();
    } catch {
      /* already gone */
    }
    this.ws = null;
  }
}
