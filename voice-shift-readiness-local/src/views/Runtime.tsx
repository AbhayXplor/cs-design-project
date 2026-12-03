import { useState } from "react";
import type { EngineStatus } from "../types";
import { warmup } from "../lib/engine";
import { Bar, Panel, Pill, Section } from "../components/ui";
import Icon from "../components/Icon";
import { num, pct } from "../lib/format";

const PIPELINE = [
  ["Capture", "getUserMedia → AudioWorklet, 16 kHz mono, browser DSP disabled"],
  ["Gate", "adaptive energy + spectral-flatness VAD, 700 ms hangover, 300 ms pre-roll"],
  ["Features", "NumPy/SciPy: F0 track, jitter, shimmer, HNR, CPP, MFCC, timing, quality"],
  ["Affect", "provider instrument → arousal / dominance / valence (local wav2vec2, or Gemini)"],
  ["Speech", "provider instrument → transcript (local faster-whisper, or Gemini Live while recording)"],
  ["Fusion", "robust z-scores vs personal baseline → weighted dimensions → verdict"],
];

export default function Runtime({
  engine,
  onRefresh,
}: {
  engine: { status: EngineStatus | null; error: string | null };
  onRefresh: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const s = engine.status;
  const gpu = s?.resources.gpu;
  const ram = s?.resources.ram;

  async function doWarmup() {
    setBusy(true);
    try {
      await warmup();
      onRefresh();
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fade-in">
      <Section
        index="01"
        title="Engine"
        meta={s ? `v${s.engine.version} · schema ${s.engine.schema} · python ${s.engine.python}` : "unreachable"}
      >
        <div className="panel panel-pad">
          <div className="spread" style={{ flexWrap: "wrap", gap: 12 }}>
            <div>
              <div className="row gap10">
                <Pill tone={s?.boot.state === "ready" ? "green" : s?.boot.state === "degraded" ? "amber" : "red"}>
                  {s?.boot.state ?? "offline"}
                </Pill>
                <span className="small dim">{engine.error ?? "loopback 127.0.0.1:8817"}</span>
              </div>
              <div className="small dim mt6">
                {s?.boot.error ?? "All inference runs in this process. No network egress for audio or text."}
              </div>
            </div>
            <div className="row gap10">
              <button className="btn ghost sm" onClick={onRefresh}>
                <Icon name="refresh" size={12} /> Refresh
              </button>
              <button className="btn sm" onClick={doWarmup} disabled={busy}>
                {busy ? "Loading…" : "Warm models"}
              </button>
            </div>
          </div>
        </div>
      </Section>

      <Section index="02" title="Models">
        <div className="grid g2">
          {(s?.models ?? []).map((m) => (
            <div key={m.id} className="panel">
              <div className="panel-head">
                <span>{m.kind === "asr" ? "Speech recognition" : "Affect regression"}</span>
                <Pill tone={m.ready ? "green" : "amber"}>{m.ready ? "loaded" : "not loaded"}</Pill>
              </div>
              <div className="panel-pad">
                <div className="mono" style={{ fontSize: 11.5, wordBreak: "break-all" }}>{m.id}</div>
                {m.latent && <div className="small dim mt6">{m.latent}</div>}
                <table className="ledger mt16">
                  <tbody>
                    <tr><td className="k">Device</td><td className="r mono">{m.device}{m.dtype ? ` · ${m.dtype.replace("torch.", "")}` : m.computeType ? ` · ${m.computeType}` : ""}</td></tr>
                    <tr><td className="k">Load time</td><td className="r mono">{num(m.loadMs, 0)} ms</td></tr>
                    <tr><td className="k">Last inference</td><td className="r mono">{num(m.lastLatencyMs, 0)} ms</td></tr>
                    <tr><td className="k">Licence</td><td className="r small">{m.license}</td></tr>
                  </tbody>
                </table>
                {m.error && <div className="small mt10" style={{ color: "var(--red)" }}>{m.error}</div>}
              </div>
            </div>
          ))}
          {!s && <div className="panel panel-pad small dim">Start the engine to see model status.</div>}
        </div>
      </Section>

      <Section index="03" title="Host resources">
        <div className="grid g2">
          <Panel title="GPU">
            {gpu?.name ? (
              <div className="stack gap14">
                <div>
                  <div className="tiny">{gpu.name}</div>
                  <div className="row gap10 mt6" style={{ alignItems: "baseline" }}>
                    <span className="num" style={{ fontSize: 26 }}>{num(gpu.allocatedMb ?? 0, 0)}</span>
                    <span className="tiny">MB allocated of {num(gpu.totalMb ?? 0, 0)} MB</span>
                  </div>
                </div>
                <Bar value={((gpu.allocatedMb ?? 0) / Math.max(1, gpu.totalMb ?? 1)) * 100} tone="green" />
                <table className="ledger">
                  <tbody>
                    <tr><td className="k">Reserved</td><td className="r mono">{num(gpu.reservedMb ?? 0, 0)} MB</td></tr>
                    <tr><td className="k">Peak allocated</td><td className="r mono">{num(gpu.peakAllocatedMb ?? 0, 0)} MB</td></tr>
                    <tr><td className="k">Free</td><td className="r mono">{num(gpu.freeMb ?? 0, 0)} MB</td></tr>
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="small dim">No CUDA device reported — inference is running on CPU.</div>
            )}
          </Panel>
          <Panel title="System memory">
            {ram ? (
              <div className="stack gap14">
                <div>
                  <div className="row gap10" style={{ alignItems: "baseline" }}>
                    <span className="num" style={{ fontSize: 26 }}>{num(ram.processMb / 1000, 2)}</span>
                    <span className="tiny">GB in engine process</span>
                  </div>
                  <div className="small dim mt6">Host: {num(ram.usedMb / 1000, 1)} / {num(ram.totalMb / 1000, 1)} GB in use</div>
                </div>
                <Bar value={(ram.usedMb / Math.max(1, ram.totalMb)) * 100} tone="accent" />
              </div>
            ) : (
              <div className="small dim">Resource probe unavailable.</div>
            )}
          </Panel>
        </div>
      </Section>

      <Section index="04" title="Pipeline">
        <div className="panel">
          {PIPELINE.map(([stage, detail], i) => (
            <div key={stage} style={{ display: "grid", gridTemplateColumns: "30px 120px 1fr", gap: 14, padding: "11px 16px", borderBottom: i === PIPELINE.length - 1 ? 0 : "1px solid var(--rule)" }}>
              <span className="mono dim2" style={{ fontSize: 10 }}>{String(i + 1).padStart(2, "0")}</span>
              <span className="h3">{stage}</span>
              <span className="small">{detail}</span>
            </div>
          ))}
        </div>
      </Section>

      <Section index="05" title="Licences & data">
        <div className="panel panel-pad">
          <ul className="small" style={{ margin: 0, paddingLeft: 18, lineHeight: 1.8 }}>
            <li><b>audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim</b> — CC BY-NC-SA 4.0. Research and non-commercial use only; commercial deployment requires a licence from audEERING.</li>
            <li><b>faster-whisper / OpenAI Whisper small.en</b> — MIT.</li>
            <li><b>Feature extraction</b> — original NumPy/SciPy implementation in this repository, no openSMILE or Praat dependency.</li>
            <li><b>DAIC-WOZ</b> — the interview protocol informed the question design only. The corpus itself is licensed for non-commercial research under a signed agreement with USC ICT and is not redistributed here.</li>
            <li><b>Audio handling</b> — turn audio is held in memory, scored, and discarded. Only derived numeric features are persisted, in this browser.</li>
          </ul>
          <div className="small dim2 mt10">{pct(1)} of inference is local.</div>
        </div>
      </Section>
    </div>
  );
}
