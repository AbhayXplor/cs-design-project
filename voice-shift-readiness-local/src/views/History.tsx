import type { Driver, StoredSession } from "../types";
import { actions, sessionsFor } from "../lib/store";
import { Empty, Panel, Pill, Section, Sparkline } from "../components/ui";
import { num, pct, stamp, tierTone } from "../lib/format";

export default function History({ driver, onOpenRecord }: { driver: Driver; onOpenRecord: (s: StoredSession) => void }) {
  const sessions = sessionsFor(driver.id);
  const scored = sessions.filter((s) => s.score !== null);
  const avg = scored.length ? scored.reduce((a, s) => a + (s.score ?? 0), 0) / scored.length : null;
  const counts = {
    green: sessions.filter((s) => s.tier === "green").length,
    amber: sessions.filter((s) => s.tier === "amber").length,
    red: sessions.filter((s) => s.tier === "red").length,
    none: sessions.filter((s) => s.tier === "none").length,
  };

  return (
    <div className="fade-in">
      <Section index="01" title="Trend" meta={`${sessions.length} sessions · ${driver.name}`}>
        <div className="panel panel-pad">
          {sessions.length === 0 ? (
            <Empty title="No sessions yet">Run a check-in to start the trend line.</Empty>
          ) : (
            <>
              <div className="spread" style={{ marginBottom: 10 }}>
                <div className="row gap20">
                  <div>
                    <div className="tiny">Mean score</div>
                    <div className="num" style={{ fontSize: 24 }}>{avg === null ? "—" : Math.round(avg)}</div>
                  </div>
                  <div>
                    <div className="tiny">Sessions</div>
                    <div className="num" style={{ fontSize: 24 }}>{sessions.length}</div>
                  </div>
                </div>
                <div className="row gap6">
                  <Pill tone="green">{counts.green}</Pill>
                  <Pill tone="amber">{counts.amber}</Pill>
                  <Pill tone="red">{counts.red}</Pill>
                  {counts.none > 0 && <Pill tone="neutral">{counts.none} unscored</Pill>}
                </div>
              </div>
              <Sparkline values={sessions.map((s) => s.score ?? 0)} height={90} />
              <div className="row" style={{ justifyContent: "space-between", marginTop: 4 }}>
                <span className="tiny">{sessions.length ? stamp(sessions[0].at) : ""}</span>
                <span className="tiny">{sessions.length ? stamp(sessions[sessions.length - 1].at) : ""}</span>
              </div>
            </>
          )}
        </div>
      </Section>

      <Section index="02" title="All records">
        <div className="panel">
          {sessions.length === 0 ? (
            <Empty title="Nothing recorded" />
          ) : (
            <table className="ledger">
              <thead>
                <tr>
                  <th>When</th>
                  <th className="r">Score</th>
                  <th>Tier</th>
                  <th className="r">Conf.</th>
                  <th className="r">Coverage</th>
                  <th className="r">Turns</th>
                  <th>Basis</th>
                  <th>Flags</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {[...sessions].reverse().map((s) => (
                  <tr key={s.id} style={{ opacity: s.excluded ? 0.45 : 1 }}>
                    <td className="mono" style={{ fontSize: 11.5 }}>{stamp(s.at)}</td>
                    <td className="r mono">{s.score === null ? "—" : Math.round(s.score)}</td>
                    <td><Pill tone={tierTone(s.tier)}>{s.verdict.tier.label}</Pill></td>
                    <td className="r mono">{pct(s.confidence)}</td>
                    <td className="r mono">{pct(s.coverage)}</td>
                    <td className="r mono">{s.turns}</td>
                    <td className="small dim">{s.verdict.baselineBasis}</td>
                    <td className="small dim" style={{ maxWidth: 200 }}>{s.verdict.flags.slice(0, 2).join(", ").replace(/_/g, " ") || "—"}</td>
                    <td className="r">
                      <div className="row gap6" style={{ justifyContent: "flex-end" }}>
                        <button className="btn ghost sm" onClick={() => onOpenRecord(s)}>Record</button>
                        <button className="btn ghost sm" onClick={() => actions.toggleExcluded(s.id)}>
                          {s.excluded ? "include" : "exclude"}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </Section>

      {sessions.length > 0 && (
        <div className="mt24 row gap10" style={{ justifyContent: "flex-end" }}>
          <span className="tiny">{num(sessions.reduce((a, s) => a + s.durationSec, 0), 0)} s of speech analysed locally</span>
          <button className="btn ghost sm" onClick={() => actions.clearDriverHistory(driver.id)}>
            <span style={{ color: "var(--red)" }}>Delete this driver's history</span>
          </button>
        </div>
      )}
    </div>
  );
}
