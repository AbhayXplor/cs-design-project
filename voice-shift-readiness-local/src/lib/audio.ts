/**
 * Microphone capture and speech synthesis.
 *
 * Browser DSP is deliberately disabled (echo cancellation, noise suppression and
 * AGC all distort the measurements we care about), so the engine sees the raw
 * signal and can report honest recording-quality numbers instead of chasing
 * browser-side processing.
 */

import type { ClickSpec } from "../types";

const WORKLET_URL = "/worklet-capture.js";

export class MicCapture {
  private ctx: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private node: AudioWorkletNode | null = null;
  private source: MediaStreamAudioSourceNode | null = null;
  private analyser: AnalyserNode | null = null;
  private data: Float32Array = new Float32Array(0);
  private clickBus: GainNode | null = null;
  private clickNodes: OscillatorNode[] = [];

  level = 0;
  pitch = 0;
  recentWave: number[] = [];
  private pitchTick = 0;
  onFrame: (pcm: ArrayBuffer) => void = () => {};

  async start(): Promise<void> {
    if (this.ctx) await this.stop();

    const stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        echoCancellation: false,
        noiseSuppression: false,
        autoGainControl: false,
        sampleRate: 16000,
      },
    });
    this.stream = stream;

    const ctx = new AudioContext({ sampleRate: 16000, latencyHint: "interactive" });
    this.ctx = ctx;
    await ctx.audioWorklet.addModule(WORKLET_URL);

    this.source = ctx.createMediaStreamSource(stream);
    this.node = new AudioWorkletNode(ctx, "shift-capture", { numberOfOutputs: 1, outputChannelCount: [1] });
    this.analyser = ctx.createAnalyser();
    this.analyser.fftSize = 1024;

    this.node.port.onmessage = (ev: MessageEvent<Float32Array>) => {
      const f32 = ev.data;
      this.onFrame(float32ToPcm16(f32));
    };

    // mic -> worklet -> muted gain -> destination keeps the graph alive in Chromium
    const silent = ctx.createGain();
    silent.gain.value = 0;
    this.source.connect(this.node);
    this.node.connect(silent);
    silent.connect(ctx.destination);
    this.source.connect(this.analyser);

    this.data = new Float32Array(this.analyser.fftSize);
  }

  /**
   * Display-only metering. The engine recomputes every measurement from the raw
   * PCM it receives; nothing shown here feeds a score.
   */
  tickLevel(): number {
    if (!this.analyser) return 0;
    this.analyser.getFloatTimeDomainData(this.data as any);
    let sum = 0;
    for (let i = 0; i < this.data.length; i++) sum += this.data[i] * this.data[i];
    const rms = Math.sqrt(sum / this.data.length);
    this.level = Math.max(0, Math.min(1, rms * 7));

    // 8-point envelope for the scrolling trace
    const buckets = 8;
    const size = Math.floor(this.data.length / buckets);
    const wave: number[] = [];
    for (let b = 0; b < buckets; b++) {
      let acc = 0;
      for (let i = 0; i < size; i++) acc += this.data[b * size + i];
      wave.push(acc / size);
    }
    this.recentWave = wave;

    this.pitchTick += 1;
    if (this.pitchTick % 4 === 0) this.pitch = this.estimatePitch();
    return this.level;
  }

  private estimatePitch(): number {
    const buf = this.data;
    const sr = this.ctx?.sampleRate ?? 16000;
    if (this.level < 0.02) return 0;
    const minLag = Math.floor(sr / 400);
    const maxLag = Math.min(Math.floor(sr / 70), buf.length - 8);
    let best = 0;
    let bestLag = 0;
    for (let lag = minLag; lag <= maxLag; lag += 2) {
      let corr = 0;
      let e1 = 0;
      let e2 = 0;
      for (let i = 0; i + lag < buf.length; i += 2) {
        corr += buf[i] * buf[i + lag];
        e1 += buf[i] * buf[i];
        e2 += buf[i + lag] * buf[i + lag];
      }
      const d = Math.sqrt(e1 * e2);
      const norm = d > 0 ? corr / d : 0;
      if (norm > best) {
        best = norm;
        bestLag = lag;
      }
    }
    return best > 0.45 && bestLag > 0 ? sr / bestLag : 0;
  }

  /**
   * Play the metronome for a paced task.
   *
   * Clicks go only to the output device, never into the captured stream, so the
   * recording stays clean. They are scheduled on the audio clock rather than a
   * JS timer: a 20 ms timer jitter would be a fifth of a beat at the fastest
   * step and would corrupt the synchrony measurement it exists to support.
   */
  scheduleClicks(spec: ClickSpec): void {
    const ctx = this.ctx;
    if (!ctx) return;
    this.stopClicks();
    const bus = ctx.createGain();
    bus.gain.value = 0.6;
    bus.connect(ctx.destination);
    this.clickBus = bus;

    const t0 = ctx.currentTime + 0.06;
    const count = Math.max(1, Math.min(200, Math.floor(spec.count)));
    const countIn = Math.max(0, Math.min(8, Math.floor(spec.countIn ?? 0)));
    // Count-in beats share the tempo but are not scored: they exist so the driver
    // hears the speed instead of inferring it, and so the first scored beat
    // arrives on a pulse rather than on a page change.
    const total = count + countIn;
    for (let i = 0; i < total; i += 1) {
      const beat = i - countIn;
      const at = t0 + spec.firstSec + beat * spec.intervalSec;
      if (at < ctx.currentTime) continue;
      const lead = beat < 0;
      const osc = ctx.createOscillator();
      const env = ctx.createGain();
      osc.type = "square";
      // Above the band the engine measures onsets in, so speaker bleed cannot be
      // counted as a syllable (engine/config.py CAPACITY.click_hz).
      osc.frequency.value = lead ? 2600 : 2080;
      env.gain.setValueAtTime(0.0001, at);
      env.gain.linearRampToValueAtTime(lead ? 0.16 : 0.3, at + 0.004);
      env.gain.exponentialRampToValueAtTime(0.0001, at + 0.04);
      osc.connect(env);
      env.connect(bus);
      osc.start(at);
      osc.stop(at + 0.05);
      this.clickNodes.push(osc);
    }
  }

  stopClicks(): void {
    for (const node of this.clickNodes) {
      try {
        node.stop();
        node.disconnect();
      } catch {
        /* already stopped */
      }
    }
    this.clickNodes = [];
    try {
      this.clickBus?.disconnect();
    } catch {
      /* already disconnected */
    }
    this.clickBus = null;
  }

  async stop(): Promise<void> {
    this.stopClicks();
    try {
      this.node?.port.close();
      this.node?.disconnect();
      this.source?.disconnect();
      this.analyser?.disconnect();
      this.stream?.getTracks().forEach((t) => t.stop());
      await this.ctx?.close();
    } catch {
      /* already torn down */
    }
    this.ctx = null;
    this.stream = null;
    this.node = null;
    this.source = null;
    this.analyser = null;
    this.level = 0;
  }
}

/**
 * Plays the model's spoken reply.
 *
 * The live session returns raw PCM16 mono at 24 kHz, in the same chunks it was
 * synthesised in, so playback is a queue of short buffers scheduled back to
 * back on one context. This is the voice of the check-in: without it the app is
 * a form with a microphone.
 */
export class PcmPlayer {
  private ctx: AudioContext | null = null;
  private nextAt = 0;
  private live: AudioBufferSourceNode[] = [];

  private ensure(): AudioContext {
    if (!this.ctx) this.ctx = new AudioContext({ sampleRate: 24000 });
    if (this.ctx.state === "suspended") void this.ctx.resume();
    return this.ctx;
  }

  play(base64: string, rate = 24000): void {
    if (!base64) return;
    const ctx = this.ensure();
    const binary = atob(base64);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    const count = Math.floor(bytes.length / 2);
    if (!count) return;

    const pcm = new DataView(bytes.buffer);
    const f32 = new Float32Array(count);
    for (let i = 0; i < count; i++) f32[i] = pcm.getInt16(i * 2, true) / 32768;

    const buffer = ctx.createBuffer(1, count, rate);
    buffer.copyToChannel(f32, 0);
    const src = ctx.createBufferSource();
    src.buffer = buffer;
    src.connect(ctx.destination);
    const at = Math.max(ctx.currentTime + 0.01, this.nextAt);
    src.start(at);
    this.nextAt = at + buffer.duration;
    src.onended = () => {
      this.live = this.live.filter((s) => s !== src);
    };
    this.live.push(src);
  }

  /** True while queued speech is still audible. */
  get speaking(): boolean {
    return this.ctx ? this.ctx.currentTime < this.nextAt - 0.04 : false;
  }

  /** Barge-in: the driver started talking, so the reply must stop now. */
  stop(): void {
    for (const src of this.live) {
      try {
        src.stop();
      } catch {
        /* already ended */
      }
    }
    this.live = [];
    if (this.ctx) this.nextAt = this.ctx.currentTime;
  }

  close(): void {
    this.stop();
    const ctx = this.ctx;
    this.ctx = null;
    if (ctx) void ctx.close();
  }
}

function float32ToPcm16(input: Float32Array): ArrayBuffer {
  const out = new ArrayBuffer(input.length * 2);
  const view = new DataView(out);
  for (let i = 0; i < input.length; i++) {
    const s = Math.max(-1, Math.min(1, input[i]));
    view.setInt16(i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
  }
  return out;
}

// ------------------------------------------------------------------- speech
let currentUtterance: SpeechSynthesisUtterance | null = null;
let speechGen = 0;
let cachedVoice: SpeechSynthesisVoice | null = null;

const FEMALE = /female|samantha|serena|kate|zira|aria|jenny|sonia|libby|hazel|susan/i;

export function speechSupported(): boolean {
  return typeof window !== "undefined" && "speechSynthesis" in window;
}

function chooseVoice(voices: SpeechSynthesisVoice[]): SpeechSynthesisVoice | null {
  if (!voices.length) return null;
  const langs = ["en-GB", "en-US", "en-AU", "en-IN"];
  for (const lang of langs) {
    const match = voices.find(
      (v) => v.lang.replace("_", "-").toLowerCase().startsWith(lang.toLowerCase()) && FEMALE.test(v.name),
    );
    if (match) return match;
  }
  for (const lang of langs) {
    const match = voices.find((v) => v.lang.replace("_", "-").toLowerCase().startsWith(lang.toLowerCase()));
    if (match) return match;
  }
  return voices.find((v) => v.lang.toLowerCase().startsWith("en")) ?? voices[0];
}

/**
 * One voice for the whole check-in, chosen once.
 *
 * `getVoices()` is empty until the browser finishes loading its voice list, so
 * asking on the first line used to fall back to the system default and then
 * switch to another voice on the next line — heard as a man starting the
 * conversation and a woman finishing it.
 */
export function preferredVoice(): SpeechSynthesisVoice | null {
  if (!speechSupported()) return null;
  if (!cachedVoice) cachedVoice = chooseVoice(window.speechSynthesis.getVoices());
  return cachedVoice;
}

function voiceReady(timeoutMs = 800): Promise<void> {
  const synth = window.speechSynthesis;
  if (synth.getVoices().length) return Promise.resolve();
  return new Promise((resolve) => {
    let settled = false;
    const done = () => {
      if (settled) return;
      settled = true;
      try {
        synth.removeEventListener("voiceschanged", done);
      } catch {
        /* older engines */
      }
      resolve();
    };
    try {
      synth.addEventListener("voiceschanged", done);
    } catch {
      /* older engines */
    }
    window.setTimeout(done, timeoutMs);
  });
}

export function speak(text: string, onDone: () => void, onStart?: () => void): void {
  if (!speechSupported() || !text) {
    setTimeout(onDone, Math.min(6000, text.length * 45));
    return;
  }

  const gen = ++speechGen;
  // Cancel the whole queue, not just our own utterance: Chrome can keep an
  // orphaned utterance from a previous call and replay it underneath the next
  // one, which sounds like the same line looping in a second voice.
  currentUtterance = null;
  try {
    window.speechSynthesis.cancel();
  } catch {
    /* noop */
  }

  const run = () => {
    if (gen !== speechGen) return;
    const u = new SpeechSynthesisUtterance(text);
    const voice = preferredVoice();
    if (voice) u.voice = voice;
    // Just under natural pace: default rate reads as a schedule announcement.
    u.rate = 0.98;
    u.pitch = 1.0;
    u.volume = 1.0;

    let settled = false;
    let started = false;
    let startTimer = 0;
    let endTimer = 0;
    const clearTimers = () => {
      window.clearTimeout(startTimer);
      window.clearTimeout(endTimer);
    };
    const settle = () => {
      if (settled) return;
      settled = true;
      clearTimers();
      if (currentUtterance === u) currentUtterance = null;
      onDone();
    };

    u.onstart = () => {
      started = true;
      window.clearTimeout(startTimer);
      onStart?.();
    };
    u.onend = () => settle();
    u.onerror = () => settle();

    // No `start` event means the engine has no usable voice: advance the
    // interview instead of waiting for audio that will never play.
    startTimer = window.setTimeout(() => {
      if (!started) settle();
    }, 4000);
    // A missing `end` is Chrome's other failure mode.
    endTimer = window.setTimeout(settle, Math.min(45_000, 5000 + text.length * 120));

    currentUtterance = u;
    try {
      window.speechSynthesis.speak(u);
    } catch {
      settle();
    }
  };

  // Let the browser populate its voice list once, so both halves of the
  // conversation come from the same speaker.
  if (window.speechSynthesis.getVoices().length === 0) {
    void voiceReady().then(() => window.setTimeout(run, 30));
  } else {
    window.setTimeout(run, 30);
  }
}

export function stopSpeaking(): void {
  speechGen += 1;
  currentUtterance = null;
  if (!speechSupported()) return;
  try {
    window.speechSynthesis.cancel();
  } catch {
    /* noop */
  }
}
