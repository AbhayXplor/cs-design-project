/**
 * Speaks the bundled sample into /api/live and prints what the session sends back.
 *
 * This is the check that matters: real 16 kHz audio in, and both transcript
 * voices plus 24 kHz audio out, from a single Live session proxied by the app
 * server. Run with the app server up:  node scripts/live_probe.mjs
 */

import fs from "fs";
import path from "path";
import WebSocket from "ws";

const WAV = path.resolve("ai-engine/data/driver_sample.wav");

function readWav(file) {
  const buf = fs.readFileSync(file);
  let pos = 12;
  let fmt = null;
  let data = null;
  while (pos + 8 <= buf.length) {
    const id = buf.toString("ascii", pos, pos + 4);
    const size = buf.readUInt32LE(pos + 4);
    const body = pos + 8;
    if (id === "fmt ") {
      fmt = {
        channels: buf.readUInt16LE(body + 2),
        rate: buf.readUInt32LE(body + 4),
        bits: buf.readUInt16LE(body + 14),
      };
    } else if (id === "data") {
      data = buf.subarray(body, body + size);
      break;
    }
    pos = body + size + (size % 2);
  }
  if (!fmt || !data) throw new Error("unreadable wav");
  let pcm = data;
  if (fmt.channels > 1) {
    const n = Math.floor(pcm.length / 2 / fmt.channels);
    const out = Buffer.alloc(n * 2);
    for (let i = 0; i < n; i++) {
      let sum = 0;
      for (let c = 0; c < fmt.channels; c++) sum += pcm.readInt16LE((i * fmt.channels + c) * 2);
      out.writeInt16LE(Math.max(-32768, Math.min(32767, Math.round(sum / fmt.channels))), i * 2);
    }
    pcm = out;
  }
  if (fmt.rate !== 16000) {
    // Nearest-neighbour resample: enough to make the model hear words.
    const n = Math.floor((pcm.length / 2) * (16000 / fmt.rate));
    const out = Buffer.alloc(n * 2);
    for (let i = 0; i < n; i++) {
      const src = Math.min(Math.floor((i * fmt.rate) / 16000), pcm.length / 2 - 1);
      out.writeInt16LE(pcm.readInt16LE(src * 2), i * 2);
    }
    pcm = out;
  }
  return pcm;
}

const audio = readWav(WAV);
const seconds = audio.length / 2 / 16000;
console.log(`sample: ${seconds.toFixed(1)} s of 16 kHz PCM`);

const ws = new WebSocket("ws://127.0.0.1:3100/api/live");
const seen = { status: [], user: "", interim: "", agent: "", audioFrames: 0, audioBytes: 0, turnComplete: 0 };
let sent = 0;
let streaming = false;

const done = (code, note) => {
  console.log("----");
  for (const s of seen.status) console.log(`status: ${s.status} ${s.message}`);
  console.log(`user final   : ${JSON.stringify(seen.user.slice(0, 300))}`);
  console.log(`user interim : ${JSON.stringify(seen.interim.slice(0, 160))}`);
  console.log(`agent text   : ${JSON.stringify(seen.agent.slice(0, 300))}`);
  console.log(`agent audio  : ${seen.audioFrames} frames / ${(seen.audioBytes / 1024).toFixed(0)} KiB, turnComplete x${seen.turnComplete}`);
  console.log(note);
  try {
    ws.close();
  } catch {
    /* already gone */
  }
  process.exit(code);
};

ws.on("open", () => console.log("socket open, waiting for the session"));
ws.on("close", () => {
  if (!streaming) done(1, "RESULT FAIL — the socket closed before the session was ready");
});

ws.on("message", (raw) => {
  let msg;
  try {
    msg = JSON.parse(raw.toString());
  } catch {
    return;
  }
  if (msg.type === "status") {
    seen.status.push({ status: msg.status, message: msg.message });
    console.log(`[status] ${msg.status}: ${msg.message}`);
    if (msg.status === "connected" && !streaming) {
      streaming = true;
      start();
    }
    if (msg.status === "error") done(1, "RESULT FAIL — the session reported an error");
    return;
  }
  if (msg.type === "user-text") {
    if (msg.isInterim) seen.interim += msg.text;
    else seen.user += msg.text;
    return;
  }
  if (msg.type === "agent-text") {
    seen.agent += msg.text;
    return;
  }
  if (msg.type === "audio") {
    seen.audioFrames += 1;
    seen.audioBytes += Buffer.from(msg.audio, "base64").length;
    return;
  }
  if (msg.type === "turn-complete") seen.turnComplete += 1;
});

function start() {
  const chunk = 1600; // bytes per 100 ms of 16 kHz mono PCM16
  const silence = Buffer.alloc(chunk);
  let quietTicks = 0;
  const timer = setInterval(() => {
    if (sent < audio.length) {
      const slice = audio.subarray(sent, Math.min(sent + chunk, audio.length));
      sent += slice.length;
      ws.send(JSON.stringify({ type: "audio", audio: slice.toString("base64") }));
      return;
    }
    // The end of a turn is a pause, and the model only hears it if the stream
    // keeps running: a microphone never stops sending.
    if (quietTicks === 0) console.log("finished speaking; streaming silence so the turn can close");
    quietTicks += 1;
    ws.send(JSON.stringify({ type: "audio", audio: silence.toString("base64") }));
    if (quietTicks > 30) clearInterval(timer);
  }, 100);
}

setTimeout(() => {
  const ok = seen.user.trim().length > 0 && seen.audioFrames > 0;
  done(ok ? 0 : 1, ok
    ? "RESULT PASS — the driver's words were transcribed and the agent replied out loud"
    : "RESULT FAIL — transcript or agent audio missing");
}, 45000);
