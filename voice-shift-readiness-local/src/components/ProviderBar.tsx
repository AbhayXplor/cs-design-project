import { useEffect, useRef, useState } from "react";
import type { ProvidersState } from "../types";
import { saveProviders, testProvider } from "../lib/engine";

/**
 * Model-provider selector.
 *
 * The two providers differ only in which instruments answer — the transcript and
 * the three affect axes. Every acoustic measurement and every score is computed
 * locally either way, so switching cannot change how a number is derived.
 *
 * The chip beside the switch reports the transport: "live" streams the take while
 * it is being recorded (the transcript and affect land as the speech ends),
 * "batch" uploads it once and answers in one call.
 */
export default function ProviderBar({
  state,
  onChange,
}: {
  state: ProvidersState | null;
  onChange: (next: ProvidersState) => void;
}) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [keyDraft, setKeyDraft] = useState("");
  const [model, setModel] = useState("");
  const [liveModel, setLiveModel] = useState("");
  const [live, setLive] = useState(true);
  const boxRef = useRef<HTMLDivElement | null>(null);

  const gem = state?.gemini;

  useEffect(() => {
    if (!gem) return;
    setModel(gem.model);
    setLiveModel(gem.liveModel);
    setLive(gem.live);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [gem?.model, gem?.liveModel, gem?.live]);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (boxRef.current && !boxRef.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);

  if (!state || !gem) return null;

  const active = state.active;

  const choose = async (id: "gemini" | "local") => {
    if (id === active || busy) return;
    setBusy(id);
    setNotice(null);
    try {
      onChange(await saveProviders({ active: id }));
    } catch (e) {
      setNotice(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const save = async () => {
    setBusy("save");
    setNotice(null);
    const patch: Record<string, unknown> = {
      live,
      model: model.trim(),
      liveModel: liveModel.trim(),
    };
    if (keyDraft.trim()) patch.apiKey = keyDraft.trim();
    try {
      onChange(await saveProviders({ gemini: patch }));
      setKeyDraft("");
      setNotice("Saved. The next task uses this configuration.");
    } catch (e) {
      setNotice(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const probe = async () => {
    setBusy("test");
    setNotice(null);
    try {
      const r = await testProvider(active);
      const extra = r.model ? ` · ${r.model}` : "";
      const count = typeof r.usable === "number" ? ` · ${r.usable} models` : "";
      setNotice(`${r.ok ? "Connected" : "Failed"} — ${r.message}${extra}${count}`);
    } catch (e) {
      setNotice(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const chipTone = active === "local" ? "neutral" : !gem.apiKeySet ? "amber" : gem.live ? "green" : "neutral";
  const chipText =
    active === "local" ? "on-device" : !gem.apiKeySet ? "no key" : gem.live ? "live" : "batch";

  return (
    <div className="row gap10" style={{ position: "relative" }} ref={boxRef}>
      <div className="switcher" role="group" aria-label="model provider">
        <button data-on={active === "gemini"} disabled={busy !== null} onClick={() => void choose("gemini")}>
          Gemini
        </button>
        <button data-on={active === "local"} disabled={busy !== null} onClick={() => void choose("local")}>
          Local model
        </button>
      </div>

      <span className={`pill ${chipTone}`}>
        <i className="dot" />
        {chipText}
      </span>

      <button className="btn ghost sm" aria-expanded={open} onClick={() => setOpen((v) => !v)}>
        {open ? "Hide" : "Provider"}
      </button>

      {open && (
        <div className="panel provider-pop">
          <div className="panel-head">
            <span>{active === "gemini" ? "Gemini" : "Local model"}</span>
            <button className="btn ghost sm" onClick={() => void probe()} disabled={busy !== null}>
              {busy === "test" ? "Testing…" : "Test"}
            </button>
          </div>

          <div style={{ padding: 14 }} className="stack gap12">
            <p className="small" style={{ margin: 0 }}>
              {state.providers[active]?.description}
            </p>

            {active === "gemini" ? (
              <>
                {state.status?.error && (
                  <div className="small" style={{ color: "var(--red)" }}>
                    {state.status.error}
                  </div>
                )}
                {state.status?.rate && (
                  <div className="spread">
                    <span className="tiny">Call budget</span>
                    <span className="mono" style={{ fontSize: 11 }}>
                      {state.status.rate.used}/{state.status.rate.limit} per {Math.round(state.status.rate.windowSec)}s
                      {state.status.rate.remaining === 0
                        ? ` · next in ${Math.ceil(state.status.rate.resetInSec)}s`
                        : ""}
                    </span>
                  </div>
                )}
                <div className="spread">
                  <span className="tiny">Transport</span>
                  <div className="switcher">
                    <button data-on={live} onClick={() => setLive(true)}>
                      Live
                    </button>
                    <button data-on={!live} onClick={() => setLive(false)}>
                      Batch
                    </button>
                  </div>
                </div>

                <label className="field">
                  <span>Live model {gem.liveModel ? "" : "· resolved automatically"}</span>
                  <input
                    className="input"
                    value={liveModel}
                    onChange={(e) => setLiveModel(e.target.value)}
                    placeholder="auto — highest stable bidi model for this key"
                    spellCheck={false}
                  />
                </label>

                <label className="field">
                  <span>Batch model (fallback) {gem.model ? "" : "· resolved automatically"}</span>
                  <input
                    className="input"
                    value={model}
                    onChange={(e) => setModel(e.target.value)}
                    placeholder="auto — highest stable audio-capable model"
                    spellCheck={false}
                  />
                </label>

                <label className="field">
                  <span>
                    API key ·{" "}
                    {gem.apiKeySource === "env"
                      ? "set in the environment"
                      : gem.apiKeySet
                        ? "stored in provider settings"
                        : "not set"}
                  </span>
                  <input
                    className="input"
                    type="password"
                    value={keyDraft}
                    onChange={(e) => setKeyDraft(e.target.value)}
                    placeholder={gem.apiKeySet ? "•••••••• (leave blank to keep)" : "paste a Gemini API key"}
                    spellCheck={false}
                    autoComplete="off"
                  />
                </label>

                <p className="small dim2" style={{ margin: 0, fontSize: 11 }}>
                  Live streams the <b>conversational</b> check-in: the transcript and affect arrive as each
                  turn closes, with context carried across the conversation. The ten-task calibration
                  protocol never streams — it asks for one batch call per task that needs an instrument.
                  Live cannot return word timings, and no local measurement uses them.
                </p>
              </>
            ) : (
              <>
                <div className="spread">
                  <span className="tiny">Affect model</span>
                  <span className="mono" style={{ fontSize: 11 }}>
                    {state.local.affectModel || "configured default"}
                  </span>
                </div>
                <div className="spread">
                  <span className="tiny">Speech model</span>
                  <span className="mono" style={{ fontSize: 11 }}>
                    {state.local.asrModel || "configured default"}
                  </span>
                </div>
                <div className="spread">
                  <span className="tiny">Device</span>
                  <span className="mono" style={{ fontSize: 11 }}>
                    {state.local.device}
                  </span>
                </div>
                <p className="small dim2" style={{ margin: 0, fontSize: 11 }}>
                  Nothing leaves this machine. Audio, transcript and affect are all produced locally.
                </p>
              </>
            )}

            {notice && (
              <div className="small" style={{ fontSize: 11.5 }}>
                {notice}
              </div>
            )}
            {gem.apiKeySource === "env" && active === "gemini" && (
              <div className="small dim2" style={{ fontSize: 11 }}>
                A key from the environment takes precedence over one saved here.
              </div>
            )}

            <div className="row gap6">
              <button className="btn sm" onClick={() => void save()} disabled={busy !== null}>
                {busy === "save" ? "Saving…" : "Save"}
              </button>
              <button className="btn ghost sm" onClick={() => setOpen(false)}>
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
