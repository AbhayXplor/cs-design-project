import { useCallback, useEffect, useMemo, useState } from "react";
import Icon, { type IconName } from "./components/Icon";
import ProviderBar from "./components/ProviderBar";
import { activeDriver, actions, sessionsFor, useAppState } from "./lib/store";
import { fetchHealth, fetchProviders } from "./lib/engine";
import type { EngineStatus, ProvidersState, StoredSession } from "./types";
import Today from "./views/Today";
import Talk from "./views/Talk";
import Session from "./views/Session";
import Report from "./views/Report";
import Baseline from "./views/Baseline";
import History from "./views/History";
import Runtime from "./views/Runtime";
import Guide from "./views/Guide";

type Tab = "today" | "talk" | "session" | "report" | "baseline" | "history" | "runtime" | "guide";

const NAV: { key: Tab; icon: IconName; label: string }[] = [
  { key: "today", icon: "today", label: "Today" },
  { key: "talk", icon: "mic", label: "Talk" },
  { key: "session", icon: "wave", label: "Check-in" },
  { key: "report", icon: "report", label: "Record" },
  { key: "baseline", icon: "layers", label: "Baseline" },
  { key: "history", icon: "clock", label: "History" },
  { key: "runtime", icon: "chip", label: "Runtime" },
  { key: "guide", icon: "info", label: "Guide" },
];

function useEngine() {
  const [status, setStatus] = useState<EngineStatus | null>(null);
  const [providers, setProviders] = useState<ProvidersState | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      // The provider state is polled with the health check so an external change
      // (or a failed live session) shows up without a reload.
      const [s, p] = await Promise.all([fetchHealth(), fetchProviders().catch(() => null)]);
      setStatus(s);
      if (p) setProviders(p);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    void refresh();
    const id = setInterval(() => void refresh(), 6000);
    return () => clearInterval(id);
  }, [refresh]);

  return { status, providers, setProviders, error, refresh };
}

export default function App() {
  const state = useAppState();
  const driver = activeDriver(state);
  const engine = useEngine();
  const [tab, setTab] = useState<Tab>("today");
  const [report, setReport] = useState<StoredSession | null>(null);
  const [sessionKey, setSessionKey] = useState(0);
  const [talkKey, setTalkKey] = useState(0);
  const [adding, setAdding] = useState(false);
  const [draft, setDraft] = useState({ name: "", role: "" });

  const sessions = sessionsFor(driver.id);
  const lastReport = useMemo(() => report ?? sessions[sessions.length - 1] ?? null, [report, sessions]);

  const startSession = () => {
    setSessionKey((k) => k + 1);
    setTab("session");
  };

  const startTalk = () => {
    setTalkKey((k) => k + 1);
    setTab("talk");
  };

  const onComplete = (s: StoredSession) => {
    setReport(s);
    setTab("report");
  };

  const engineReady = engine.status?.boot.state === "ready" || engine.status?.boot.state === "degraded";

  return (
    <div className="app">
      <nav className="rail" aria-label="sections">
        <div className="rail-mark">
          <b>SHIFT</b> NOTE
        </div>
        <div className="rail-nav">
          {NAV.map((item) => (
            <button
              key={item.key}
              className="rail-btn"
              data-active={tab === item.key}
              onClick={() => {
                if (item.key === "report") {
                  if (lastReport) setReport(lastReport);
                  setTab("report");
                } else {
                  setTab(item.key);
                }
              }}
              aria-label={item.label}
            >
              <Icon name={item.icon} size={18} />
              <span className="rail-tip">{item.label}</span>
            </button>
          ))}
        </div>
        <div className="rail-foot">
          <span
            title={engine.error ?? (engineReady ? "engine ready" : "engine starting")}
            className="dot"
            style={{ width: 7, height: 7, background: engineReady ? "var(--green)" : engine.error ? "var(--red)" : "var(--amber)" }}
          />
          <span
            title={engine.providers?.active === "gemini" ? "instruments in the cloud, scoring local" : "everything on this machine"}
            style={{ writingMode: "vertical-rl", fontFamily: "var(--mono)", fontSize: 8.5, letterSpacing: ".2em", color: "var(--muted-dim)" }}
          >
            {engine.providers?.active === "gemini" ? "CLOUD" : "LOCAL"}
          </span>
        </div>
      </nav>

      <div className="main">
        <div className="topbar">
          <div className="row gap10">
            <span className="tiny">Driver</span>
            <select
              className="select"
              value={driver.id}
              onChange={(e) => {
                actions.selectDriver(e.target.value);
                setReport(null);
              }}
              style={{ padding: "5px 8px", fontSize: 12.5 }}
            >
              {state.drivers.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name} — {d.role}
                </option>
              ))}
            </select>
            <button className="rail-btn" style={{ width: 26, height: 26 }} onClick={() => setAdding((v) => !v)} aria-label="Add driver">
              <Icon name="plus" size={13} />
            </button>
            {adding && (
              <div className="panel" style={{ position: "absolute", top: 44, left: 120, zIndex: 30, padding: 12, width: 300 }}>
                <div className="stack gap10">
                  <label className="field">
                    <span>Name</span>
                    <input
                      className="input"
                      autoFocus
                      value={draft.name}
                      onChange={(e) => setDraft({ ...draft, name: e.target.value })}
                      placeholder="M. Haddad"
                    />
                  </label>
                  <label className="field">
                    <span>Role</span>
                    <input
                      className="input"
                      value={draft.role}
                      onChange={(e) => setDraft({ ...draft, role: e.target.value })}
                      placeholder="Night bus captain"
                    />
                  </label>
                  <div className="row gap6">
                    <button
                      className="btn sm"
                      disabled={!draft.name.trim()}
                      onClick={() => {
                        actions.addDriver(draft);
                        setDraft({ name: "", role: "" });
                        setAdding(false);
                      }}
                    >
                      Add driver
                    </button>
                    <button className="btn ghost sm" onClick={() => setAdding(false)}>
                      Cancel
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>

          <div className="row gap14">
            <ProviderBar state={engine.providers} onChange={engine.setProviders} />
            <span className="tiny">·</span>
            <span className="tiny">{sessions.length} sessions</span>
            <span className={`pill ${engineReady ? "green" : engine.error ? "red" : "amber"}`}>
              <i className="dot" />
              {engine.error ? "engine offline" : engineReady ? "engine ready" : (engine.status?.boot.state ?? "connecting")}
            </span>
          </div>
        </div>

        <div className="wrap">
          {driver.demo && (
            <div className="demo-note">
              <span className="pill amber">demo data</span>
              <span className="small">
                This profile&apos;s <b>baseline</b> is synthetic — generated by the engine from synthetic
                speech so there is something real to compare against. No scores are pre-filled: run a
                check-in and every number you see comes from your own voice.
              </span>
              <button className="btn ghost sm" onClick={() => actions.resetDemo()}>
                Reset demo data
              </button>
            </div>
          )}
          {tab === "today" && (
            <Today
              driver={driver}
              engine={engine}
              onBegin={startSession}
              onTalk={startTalk}
              onOpenReport={(s) => {
                setReport(s);
                setTab("report");
              }}
              onOpen={(t) => setTab(t)}
            />
          )}

          {tab === "talk" && (
            <Talk key={talkKey} driver={driver} onComplete={onComplete} onCancel={() => setTab("today")} />
          )}

          {tab === "session" && (
            <Session key={sessionKey} driver={driver} onComplete={onComplete} onCancel={() => setTab("today")} />
          )}

          {tab === "report" && lastReport && (
            <Report
              session={lastReport}
              driver={driver}
              onClose={() => setTab("today")}
              onBegin={startSession}
            />
          )}

          {tab === "report" && !lastReport && (
            <div className="panel panel-pad" style={{ marginTop: 24 }}>
              <div className="h2">No record selected</div>
              <div className="small dim mt6">Complete a check-in, or open a record from the history.</div>
              <button className="btn ghost sm mt16" onClick={() => setTab("history")}>
                Open history
              </button>
            </div>
          )}

          {tab === "baseline" && (
            <Baseline
              driver={driver}
              onOpenRecord={(s) => {
                setReport(s);
                setTab("report");
              }}
            />
          )}

          {tab === "history" && (
            <History
              driver={driver}
              onOpenRecord={(s) => {
                setReport(s);
                setTab("report");
              }}
            />
          )}

          {tab === "runtime" && <Runtime engine={engine} onRefresh={engine.refresh} />}

          {tab === "guide" && <Guide />}
        </div>
      </div>
    </div>
  );
}
