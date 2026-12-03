import { useEffect, useState } from "react";
import type { BaselineStats, Driver, EngineStatus, StoredSession } from "../types";
import { postBaseline } from "../lib/engine";
import { baselinePayload, sessionsFor } from "../lib/store";
import { Bar, Empty, Gauge, Panel, Pill, Section, Sparkline, Stat } from "../components/ui";
import Icon from "../components/Icon";
import { isToday, num, pct, signed, tierTone, when } from "../lib/format";

/**
 * The repeat of the fixed sentence is the only self-check the structured
 * protocol performs. Legacy conversational sessions stored a text/emotion
 * "congruence" flag instead, and that is shown for what it was.
 */
function repeatCell(s: StoredSession): string {
  const rep = s.verdict.repeat;
  if (rep && rep.status !== "unavailable") {
    return `${rep.status}${rep.of ? ` · ${(rep.of ?? 0) - (rep.exceeded ?? 0)}/${rep.of}` : ""}`;
  }
  const legacy = s.verdict.flags.find((f) => f.includes("mask") || f.includes("delay") || f.includes("vent"));
  return legacy ? legacy.replace(/_/g, " ") : "not run";
}

export default function Today({
  driver,
  engine,
  onBegin,
  onTalk,
  onOpenReport,
  onOpen,
}: {
  driver: Driver;
  engine: { status: EngineStatus | null; error: string | null };
  onBegin: () => void;
  onTalk: () => void;
  onOpenReport: (s: StoredSession) => void;
  onOpen: (tab: "baseline" | "history" | "runtime") => void;
}) {
  const sessions = sessionsFor(driver.id);
  const last = sessions[sessions.length - 1] ?? null;
  const todaySession = [...sessions].reverse().find((s) => isToday(s.at)) ?? null;
  const [baseline, setBaseline] = useState<BaselineStats | null>(null);

  useEffect(() => {
    let alive = true;
    postBaseline(baselinePayload(driver.id))
      .then((b) => alive && setBaseline(b))
      .catch(() => alive && setBaseline(null));
    return () => {
      alive = false;
    };
  }, [driver.id, sessions.length]);

  const usable = baseline?.usable ?? 0;
  const target = baseline?.target ?? 7;
  const recent = sessions.slice(-14);
  const ready = engine.status?.boot.state === "ready" || engine.status?.boot.state === "degraded";
  const affect = engine.status?.models.find((m) => m.kind === "affect-regression");
  const asr = engine.status?.models.find((m) => m.kind === "asr");

  return (
    <div className="fade-in">
      <Section index="01" title="Today" meta={new Date().toLocaleDateString(undefined, { weekday: "long", day: "2-digit", month: "long" })}>
        <div className="split">
          <div className="panel">
            <div className="panel-head">
              <span>Shift verdict</span>
              <span style={{ letterSpacing: 0, textTransform: "none" }}>
                {todaySession ? `logged ${when(todaySession.at)}` : "not yet assessed"}
              </span>
            </div>
            <div style={{ padding: 22, display: "grid", gridTemplateColumns: "auto 1fr", gap: 26, alignItems: "center" }}>
              <Gauge score={todaySession?.score ?? null} tier={todaySession?.tier ?? "none"} size={200} />
              <div>
                {todaySession ? (
                  <>
                    <div className="row gap10" style={{ flexWrap: "wrap" }}>
                      <Pill tone={tierTone(todaySession.tier)}>{todaySession.verdict.tier.label}</Pill>
                      <span className="tiny">confidence {pct(todaySession.confidence)}</span>
                      <span className="tiny">coverage {pct(todaySession.coverage)}</span>
                    </div>
                    <p className="lede" style={{ margin: "10px 0 0" }}>{todaySession.verdict.tier.summary}</p>
                    <div className="row gap10 mt16">
                      <button className="btn" onClick={() => onOpenReport(todaySession)}>
                        <Icon name="report" size={13} /> Open record
                      </button>
                      <button className="btn ghost" onClick={onBegin}>
                        <Icon name="mic" size={13} /> Again
                      </button>
                    </div>
                  </>
                ) : (
                  <>
                    <div className="h2">
                      {baseline?.calibrated ? "No check-in logged today" : "Calibrate first, then talk"}
                    </div>
                    <p className="lede" style={{ margin: "8px 0 0" }}>
                      {baseline?.calibrated ? (
                        <>
                          Talk to the co-pilot: a three-to-five-minute intake conversation — pre-trip, sleep,
                          hours and breaks, body, food and medication, what is on your mind, the shift ahead —
                          answered out loud. Every turn is measured and merged against {driver.name}'s own
                          baseline, and the conversation ends with the same report as the deep check. The ten-task
                          protocol stays available when you want the repeatable deep measurement.
                        </>
                      ) : (
                        <>
                          The first seven usable sessions come from the ten-task check-in: it measures each
                          dimension with a controlled task (sustained vowel, read passage, paced ladder,
                          all-out rate, self-paced continuation) so the personal baseline is built on comparable
                          evidence. {usable}/{target} so far. After that the daily check is just the conversation.
                          You can talk now too — it is scored against population bands and seeds the baseline.
                        </>
                      )}
                    </p>
                    <div className="row gap10 mt16" style={{ flexWrap: "wrap" }}>
                      {baseline?.calibrated ? (
                        <>
                          <button className="btn" onClick={onTalk}>
                            <Icon name="mic" size={13} /> Talk to the co-pilot
                          </button>
                          <button className="btn ghost" onClick={onBegin}>
                            <Icon name="wave" size={13} /> Deep check (ten tasks)
                          </button>
                        </>
                      ) : (
                        <>
                          <button className="btn" onClick={onBegin}>
                            <Icon name="wave" size={13} /> Calibrate: ten-task check-in
                          </button>
                          <button className="btn ghost" onClick={onTalk}>
                            <Icon name="mic" size={13} /> Talk instead
                          </button>
                        </>
                      )}
                    </div>
                  </>
                )}
              </div>
            </div>
            {todaySession && (
              <div className="grid g4" style={{ borderTop: "1px solid var(--rule)", padding: 16, gap: 18 }}>
                <Stat label="Score" value={todaySession.score === null ? "—" : Math.round(todaySession.score)} unit="/100" />
                <Stat label="Speech analysed" value={num(todaySession.durationSec, 0)} unit="s" />
                <Stat
                  label={todaySession.verdict.mode === "conversation" ? "Answered turns" : "Tasks captured"}
                  value={todaySession.verdict.taskCount ?? todaySession.turns}
                  unit={
                    todaySession.verdict.mode === "conversation"
                      ? `of ${todaySession.verdict.conversation?.idealTurns ?? 8}`
                      : todaySession.verdict.protocol
                        ? `of ${todaySession.verdict.protocol.total}`
                        : "tasks"
                  }
                />
                <Stat label="Baseline basis" value={todaySession.verdict.baselineBasis === "personal" ? "Personal" : "Reference"} />
              </div>
            )}
          </div>

          <div className="stack gap14">
            <Panel
              title="Personal baseline"
              right={<button className="btn ghost sm" onClick={() => onOpen("baseline")}>Open</button>}
            >
              <div className="spread" style={{ marginBottom: 8 }}>
                <span className="h3">{usable} / {target} sessions</span>
                <span className={`pill ${baseline?.calibrated ? "green" : "amber"}`}>
                  {baseline?.calibrated ? "calibrated" : "calibrating"}
                </span>
              </div>
              <Bar value={(Math.min(target, usable) / target) * 100} tone={baseline?.calibrated ? "green" : "amber"} />
              <div className="small dim mt10">
                {baseline?.calibrated
                  ? "Deviations are measured against this driver's own robust median and MAD."
                  : `Collect ${Math.max(0, 3 - usable)} more session(s) for a minimum baseline, ${Math.max(0, target - usable)} for full calibration. Until then, population reference bands are used and confidence is capped.`}
              </div>
              {recent.length > 1 && (
                <div className="mt16">
                  <div className="tiny" style={{ marginBottom: 4 }}>Readiness trend</div>
                  <Sparkline values={recent.map((s) => s.score ?? 0)} height={40} />
                </div>
              )}
            </Panel>

            <Panel title="Engine" right={<button className="btn ghost sm" onClick={() => onOpen("runtime")}>Details</button>}>
              <div className="stack gap10">
                <div className="spread">
                  <span className="small">Status</span>
                  <span className={`pill ${ready ? "green" : engine.error ? "red" : "amber"}`}>
                    {ready ? "ready" : engine.error ? "offline" : (engine.status?.boot.state ?? "unknown")}
                  </span>
                </div>
                <div className="spread">
                  <span className="small">Affect model</span>
                  <span className="mono" style={{ fontSize: 11 }}>{affect?.ready ? `${affect.device} · ${num(affect.lastLatencyMs, 0)} ms` : "loading"}</span>
                </div>
                <div className="spread">
                  <span className="small">Speech recognition</span>
                  <span className="mono" style={{ fontSize: 11 }}>{asr?.ready ? `${asr.device} · ${num(asr.lastLatencyMs, 0)} ms` : "loading"}</span>
                </div>
                <div className="spread">
                  <span className="small">GPU memory</span>
                  <span className="mono" style={{ fontSize: 11 }}>
                    {engine.status?.resources.gpu?.allocatedMb !== undefined
                      ? `${num(engine.status.resources.gpu.allocatedMb, 0)} / ${num(engine.status.resources.gpu.totalMb ?? 0, 0)} MB`
                      : "—"}
                  </span>
                </div>
              </div>
            </Panel>
          </div>
        </div>
      </Section>

      <Section index="02" title="Recent check-ins" meta={<button className="btn ghost sm" onClick={() => onOpen("history")}>Full history</button>}>
        <div className="panel">
          {sessions.length === 0 ? (
            <Empty
              title="No sessions recorded"
              action={<button className="btn ghost sm" onClick={onBegin}>Start the first check-in</button>}
            >
              Assessments will appear here with the measurements behind each verdict.
            </Empty>
          ) : (
            <table className="ledger">
              <thead>
                <tr>
                  <th>When</th>
                  <th className="r">Score</th>
                  <th>Tier</th>
                  <th className="r">Conf.</th>
                  <th className="r">Coverage</th>
                  <th className="r">Speech</th>
                  <th>Repeat check</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {[...sessions].reverse().slice(0, 6).map((s) => (
                  <tr key={s.id}>
                    <td className="mono" style={{ fontSize: 12 }}>{when(s.at)}</td>
                    <td className="r mono">{s.score === null ? "—" : Math.round(s.score)}</td>
                    <td><Pill tone={tierTone(s.tier)}>{s.verdict.tier.label}</Pill></td>
                    <td className="r mono">{pct(s.confidence)}</td>
                    <td className="r mono">{pct(s.coverage)}</td>
                    <td className="r mono">{num(s.durationSec, 0)} s</td>
                    <td className="small">{repeatCell(s)}</td>
                    <td className="r">
                      <button className="btn ghost sm" onClick={() => onOpenReport(s)}>Record</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </Section>

      {last && last.verdict.dimensions.length > 0 && (
        <Section index="03" title="Last profile" meta={last.verdict.baselineBasis === "personal" ? "relative to personal baseline" : "relative to reference bands"}>
          <div className="grid g3">
            {last.verdict.dimensions.map((d) => (
              <div key={d.key} className="panel panel-pad">
                <div className="spread">
                  <span className="tiny">{d.label}</span>
                  <span className="mono" style={{ fontSize: 11 }}>{d.score === null ? "—" : Math.round(d.score)}</span>
                </div>
                <div style={{ marginTop: 8 }}>
                  <Bar value={d.score ?? 0} tone={d.score === null ? "accent" : Math.round(d.score) >= 82 ? "green" : Math.round(d.score) >= 62 ? "amber" : "red"} />
                </div>
                <div className="small dim2" style={{ marginTop: 8, fontSize: 11 }}>
                  weight {pct(d.weight)} · {d.coverage > 0 ? `evidence ${pct(d.coverage)}` : "no evidence"}
                </div>
              </div>
            ))}
          </div>
        </Section>
      )}
    </div>
  );
}
