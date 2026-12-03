/**
 * Checks the measuring half of the check-in: the engine in monitor mode opens no
 * model session, measures the audio it is given, and scores the transcript the
 * browser hands it.
 *
 * Run with the engine up:  node scripts/monitor_probe.mjs
 */

import fs from "fs";
import path from "path";
import WebSocket from "ws";

const WAV = path.resolve("ai-engine/data/driver_sample.wav");
const SAID =
  "Good morning. I slept about 6 hours last night and I am feeling pretty steady. " +
  "The pre-trip check was fine. Just a little tired after the long week.";

function readWav(file) {
  const buf = fs.readFileSync(file);
  let pos = 12;
  let data = null;
  let rate = 16000;
  let channels = 1;
  while (pos + 8 <= buf.length) {
    const id = buf.toString("ascii", pos, pos + 4);
    const size = buf.readUInt32LE(pos + 4);
    const body = pos + 8;
    if (id === "fmt ") {
      channels = buf.readUInt16LE(body + 2);
      rate = buf.readUInt32LE(body + 4);
    } else if (id === "data") {
      data = buf.subarray(body, body + size);
      break;
    }
    pos = body + size + (size % 2);
  }
  if (!data) throw new Error("unreadable wav");
  let pcm = data;
  if (channels > 1) {
    const n = Math.floor(pcm.length / 2 / channels);
    const out = Buffer.alloc(n * 2);
    for (let i = 0; i < n; i++) {
      let sum = 0;
      for (let c = 0; c < channels; c++) sum += pcm.readInt16LE((i * channels + c) * 2);
      out.writeInt16LE(Math.max(-32768, Math.min(32767, Math.round(sum / channels))), i * 2);
    }
    pcm = out;
  }
  return pcm;
}

const audio = readWav(WAV);
const ws = new WebSocket("ws://127.0.0.1:8817/ws/session");
const events = [];

const send = (obj) => ws.send(JSON.stringify(obj));

ws.on("open", () => {
  send({
    type: "start",
    driverId: "probe",
    driverName: "Probe",
    calibrated: false,
    baseline: null,
    mode: "monitor",
  });
});

ws.on("message", (raw) => {
  let evt;
  try {
    evt = JSON.parse(raw.toString());
  } catch {
    return;
  }
  events.push(evt);

  if (evt.type === "ready") {
    console.log(`ready: agent=${evt.agent} prompt=${evt.prompt ? "yes" : "none"} idealTurns=${evt.conversation?.idealTurns}`);
    if (evt.agent !== "monitor") {
      console.log("RESULT FAIL — monitor mode did not take");
      process.exit(1);
    }
    stream();
    return;
  }
  if (evt.type === "turn") {
    console.log(`turn ${evt.turnIndex}: transcript=${JSON.stringify(evt.profile.transcript?.text ?? "")}`);
    console.log(`         speech=${evt.profile.speechSec?.toFixed(2)} s  f0=${evt.profile.f0Median?.toFixed(1)} Hz  stamp=${evt.partial?.conversation?.stamps?.length ?? 0}`);
    // The first measured turn is often a breath before the answer; wait for the
    // turn that carries the transcript before closing the session.
    if ((evt.profile.transcript?.text ?? "").trim().length > 0) finish();
    return;
  }
  if (evt.type === "discarded") {
    console.log(`discarded: ${evt.reason}`);
    finish();
    return;
  }
  if (evt.type === "error") {
    console.log(`engine error: ${evt.message}`);
    finish();
  }
});

function stream() {
  const chunk = 1600; // 100 ms
  let pos = 0;
  const silence = Buffer.alloc(chunk);
  let quiet = 0;
  const timer = setInterval(() => {
    if (pos < audio.length) {
      const slice = audio.subarray(pos, Math.min(pos + chunk, audio.length));
      pos += slice.length;
      send({ type: "audio", pcm: slice.toString("base64") });
      if (pos >= audio.length) send({ type: "turn_text", text: SAID });
      return;
    }
    if (quiet === 0) console.log("speech finished; silence closes the turn");
    quiet += 1;
    send({ type: "audio", pcm: silence.toString("base64") });
    if (quiet > 25) clearInterval(timer);
  }, 20);
}

let closed = false;
function finish() {
  if (closed) return;
  closed = true;
  send({ type: "end" });
  setTimeout(() => {
    const verdict = events.filter((e) => e.type === "verdict").pop()?.verdict;
    const turn = events.find((e) => e.type === "turn" && (e.profile.transcript?.text ?? "").trim().length > 0);
    const ok = Boolean(turn && verdict);
    console.log(`verdict: score=${verdict?.score ?? "null"} turns=${verdict?.turnCount ?? "?"} coverage=${verdict?.coverage ?? "?"}`);
    console.log(ok
      ? "RESULT PASS — monitor mode measured the turn with the live transcript and produced a verdict"
      : "RESULT FAIL — no measured turn or no verdict");
    ws.close();
    process.exit(ok ? 0 : 1);
  }, 12000);
}

setTimeout(() => {
  console.log("RESULT FAIL — timed out");
  process.exit(1);
}, 240000);
