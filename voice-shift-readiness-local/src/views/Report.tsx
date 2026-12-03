import { useState } from "react";
import type { Dimension, Driver, Measurement, StoredSession } from "../types";
import { Bar, Gauge, Panel, Pill, Section, Stat } from "../components/ui";
import Icon from "../components/Icon";
import { FLAG_TEXT, num, pct, signed, stamp, tierTone } from "../lib/format";

function IntervalBand({ low, high, score }: { low: number; high: number; score: number }) {
  return (
    <div style={{ position: "relative", height: 26, borderTop: "1px solid var(--rule)", borderBottom: "1px solid var(--rule)", background: "var(--panel-sunk)" }}>
      <div
        style={{
          position: "absolute",
          top: 8,
          bottom: 8,
          left: `${Math.max(0, Math.min(100, low))}%`,
          width: `${Math.max(1, Math.min(100, high) - Math.max(0, low))}%`,
          background: "var(--accent)",
          opacity: 0.22,
        }}
      />
      <div
        style={{
          position: "absolute",
          top: 0,
          bottom: 0,
          left: `${Math.max(0, Math.min(100, score))}%`,
          width: 2,
          background: "var(--ink)",
        }}
      />
      {[0, 25, 50, 75, 100].map((g) => (
        <span
          key={g}
          className="mono"
          style={{ position: "absolute", left: `${g}%`, bottom: -14, transform: "translateX(-50%)", fontSize: 8.5, color: "var(--muted)" }}
        >
          {g}
        </span>
      ))}
    </div>
  );
}

export default function Report({
  session,
  driver,
  onClose,
  onBegin,
}: {
  session: StoredSession;
  driver: Driver;
  onClose: () => void;
  onBegin: () => void;
}) {
  const v = session.verdict;
  const [open, setOpen] = useState<string | null>(v.dimensions.find((d) => d.score !== null)?.key ?? null);

  // Structured sessions carry measurements on the verdict; archived
  // conversational sessions carried them on the last turn's assessment.
  const legacy = [...session.transcript].reverse().find((t) => t.assessment)?.assessment ?? null;
  const measured: Record<string, Measurement[]> = {};
  v.dimensions.forEach((d) => {
    const rows = d.measurements ?? legacy?.dimensions.find((x) => x.key === d.key)?.measurements ?? [];
    if (rows.length) measured[d.key] = rows;
  });

  const unc = v.uncertainty;
  const low = unc?.low;
  const high = unc?.high;
  const showBand = typeof low === "number" && typeof high === "number" && session.score !== null;
  const findings = v.findings ?? [];
  const dev = v.deviation ?? null;
  const plan = v.adaptive ?? null;
  const patternLabel = dev?.pattern ? dev.pattern.replace(/_/g, " ") : "unavailable";
  const patternTone: "green" | "amber" | "red" | "neutral" =
    dev?.pattern === "within_range"
      ? "green"
      : dev?.pattern === "off_manifold" || dev?.pattern === "joint_shift"
        ? "red"
        : dev?.pattern === "discordant" || dev?.pattern === "subthreshold_joint"
          ? "amber"
          : "neutral";
  const observed = findings.filter((f) => f.kind === "observed");
  const corrections = findings.filter((f) => f.kind === "correction" || f.kind === "limitation" || f.kind === "reliability");

  return (
    <div className="fade-in">
      <div className="masthead">
        <div>
          <div className="sub">Shift record · {session.id}</div>
          <h1 style={{ marginTop: 6 }}>
            {driver.name} — {stamp(session.at)}
          </h1>
        </div>
        <div className="mast-right">
          {driver.demo && <span className="pill amber">demo data</span>}
          <span className={`stamp ${tierTone(session.tier)}`}>{v.tier.label}</span>
          <button className="btn ghost" onClick={onClose}>
            <Icon name="x" size={13} /> Close
          </button>
        </div>
      </div>

      <Section
        index="01"
        title="Verdict"
        meta={`${v.mode === "conversation" ? `${v.turns ?? v.taskCount ?? 0} answered turns` : `${v.taskCount ?? v.turns ?? 0} tasks`} · ${num(v.speechSeconds ?? session.durationSec, 0)} s of speech`}
      >
        <div className="panel">
          <div style={{ display: "grid", gridTemplateColumns: "auto 1fr", gap: 30, padding: 24, alignItems: "center" }}>
            <Gauge score={session.score} tier={session.tier} size={220} />
            <div>
              <div className="row gap10" style={{ flexWrap: "wrap" }}>
                <Pill tone={tierTone(session.tier)}>{v.tier.label}</Pill>
                <span className="tiny">{v.baselineBasis === "personal" ? "personal baseline" : "population reference bands"}</span>
                {v.uncertainTier && <span className="pill amber">band crosses a tier boundary</span>}
                {(v.flags ?? []).slice(0, 3).map((f) => (
                  <span key={f} className="pill neutral">{FLAG_TEXT[f] ?? f.replace(/_/g, " ")}</span>
                ))}
              </div>
              <p className="lede" style={{ margin: "12px 0 0", maxWidth: "64ch" }}>{v.tier.summary}</p>

              {v.status === "insufficient_evidence" && (
                <div className="mt10" style={{ borderLeft: "2px solid var(--amber)", paddingLeft: 12 }}>
                  <div className="h3" style={{ color: "var(--amber)" }}>Insufficient evidence — no score reported</div>
                  <div className="small">Missing: {v.insufficient.join("; ")}. The system declines to score rather than inventing a number.</div>
                </div>
              )}

              {showBand && (
                <div className="mt24">
                  <div className="spread" style={{ marginBottom: 6 }}>
                    <span className="tiny">Score with measurement-error band</span>
                    <span className="mono tiny">
                      {num(low, 1)} – {num(high, 1)}
                    </span>
                  </div>
                  <IntervalBand low={low as number} high={high as number} score={session.score ?? 0} />
                  <div className="tiny dim mt16" style={{ marginTop: 20 }}>
                    {unc?.method}
                    {!unc?.calibrated && " · not an empirically calibrated interval"}
                  </div>
                </div>
              )}

              <div className="grid g3 mt24">
                <Stat
                  label="Evidence sufficiency"
                  value={pct(v.confidence)}
                  note={v.confidenceKind === "heuristic" ? "heuristic index, not a probability" : "calibrated"}
                />
                <Stat label="Coverage" value={pct(v.coverage)} note="weighted across dimensions" />
                <Stat label="Dimension agreement" value={pct(v.agreement)} note={`dispersion ${num(v.dispersion, 1)}`} />
              </div>
            </div>
          </div>
        </div>
      </Section>

      <Section index="02" title="What was measured" meta="observed values first · no interpretations in this list">
        <div className="grid g2">
          <Panel title="Findings">
            <div className="stack gap10">
              {observed.map((f, i) => (
                <div key={i} className="row gap10" style={{ alignItems: "flex-start" }}>
                  <span className="mono tiny" style={{ width: 44, color: "var(--muted)" }}>obs</span>
                  <span className="small" style={{ flex: 1 }}>{f.text}</span>
                </div>
              ))}
              {observed.length === 0 && <div className="small dim">No measurement recorded.</div>}
            </div>
          </Panel>
          <Panel title="Corrections and reliability">
            <div className="stack gap10">
              {corrections.map((f, i) => (
                <div key={i} className="row gap10" style={{ alignItems: "flex-start" }}>
                  <span className="mono tiny" style={{ width: 44, color: "var(--muted)" }}>
                    {f.kind === "correction" ? "adj" : f.kind === "reliability" ? "check" : "limit"}
                  </span>
                  <span className="small" style={{ flex: 1 }}>{f.text}</span>
                </div>
              ))}
              {corrections.length === 0 && <div className="small dim">No corrections were needed.</div>}
            </div>
          </Panel>
        </div>

        {v.conversation && (
          <div className="mt16">
            <Panel
              title="Conversation audit"
              right={
                <span className="tiny dim">
                  {v.conversation.turns}/{v.conversation.idealTurns} exchanges · computed locally
                </span>
              }
            >
              <div style={{ padding: 18 }} className="stack gap10">
                <div className="row gap8" style={{ flexWrap: "wrap" }}>
                  <Pill
                    tone={
                      v.congruence?.dominant === "masking_suspected"
                        ? "amber"
                        : v.congruence?.dominant === "cognitive_delay"
                          ? "red"
                          : "green"
                    }
                  >
                    {(v.congruence?.dominant ?? "congruent").replace(/_/g, " ")}
                  </Pill>
                  {v.congruence && (
                    <span className="tiny dim">
                      {v.congruence.testedTurns}/{v.congruence.turns} turns tested · masking{" "}
                      {v.congruence.maskingTurns} · hesitation {v.congruence.delayTurns} · venting{" "}
                      {v.congruence.ventingTurns}
                    </span>
                  )}
                </div>
                <div className="small">{v.congruence?.explanation}</div>
                <div className="tiny dim">{v.congruence?.note}</div>
                {v.latency?.available && (
                  <div className="small">
                    <b>Response onset.</b> {v.latency.summary}. <span className="dim">{v.latency.caveat}</span>
                  </div>
                )}
                {v.signature && (
                  <div className="small">
                    <b>Fatigue-signature agreement.</b> {v.signature.summary}
                  </div>
                )}
                {v.needs?.length ? (
                  <div className="small dim">Still needed for the next check: {v.needs.join("; ")}.</div>
                ) : null}
                <table className="ledger">
                  <thead>
                    <tr>
                      <th>#</th>
                      <th className="r">Speech</th>
                      <th className="r">Words</th>
                      <th className="r">Pitch</th>
                      <th className="r">Level</th>
                      <th className="r">Pause</th>
                      <th className="r">Onset</th>
                      <th>Words vs voice</th>
                    </tr>
                  </thead>
                  <tbody>
                    {v.conversation.stamps.map((s) => (
                      <tr key={s.index}>
                        <td className="mono">{s.index}</td>
                        <td className="r mono">{s.speechSec.toFixed(1)} s</td>
                        <td className="r mono">{s.words}</td>
                        <td className="r mono">{s.f0Median == null ? "—" : `${Math.round(s.f0Median)} Hz`}</td>
                        <td className="r mono">{s.energyMeanDb == null ? "—" : `${Math.round(s.energyMeanDb)} dB`}</td>
                        <td className="r mono">{s.pauseRatio == null ? "—" : `${Math.round(s.pauseRatio * 100)}%`}</td>
                        <td className="r mono">
                          {s.onsetLatencyMs == null ? "—" : `${(s.onsetLatencyMs / 1000).toFixed(1)} s`}
                        </td>
                        <td>
                          <span className="small">{(s.congruence ?? "congruent").replace(/_/g, " ")}</span>
                          {s.rationale && <div className="tiny dim">{s.rationale}</div>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <div className="tiny dim">
                  Congruence, response onset and the agreement count are computed in the local engine. The
                  voice model conducts the conversation and does not decide any of these numbers.
                </div>
              </div>
            </Panel>
          </div>
        )}
      </Section>

      <Section index="03" title="Dimension decomposition" meta="click a row for the measurements behind it">
        <div className="panel">
          {v.dimensions.map((d) => {
            const isOpen = open === d.key;
            const rows = measured[d.key] ?? [];
            const rounded = d.score === null ? null : Math.round(d.score);
            return (
              <div key={d.key} style={{ borderBottom: "1px solid var(--rule)" }}>
                <button onClick={() => setOpen(isOpen ? null : d.key)} style={{ width: "100%", textAlign: "left", padding: "13px 16px" }}>
                  <div className="spread" style={{ marginBottom: 6 }}>
                    <div className="row gap10">
                      <span className="h3">{d.label}</span>
                      <span className="tiny">weight {pct(d.weight)}</span>
                      {d.coverage < 0.999 && <span className="pill amber">evidence {pct(d.coverage)}</span>}
                      {Boolean(d.needsBaseline) && <span className="pill neutral">needs baseline</span>}
                    </div>
                    <div className="row gap10">
                      <span className="mono" style={{ fontSize: 13 }}>
                        {d.score === null ? "no evidence" : `${rounded}/100`}
                      </span>
                      <Icon name={isOpen ? "x" : "plus"} size={12} />
                    </div>
                  </div>
                  <Bar value={d.score ?? 0} tone={rounded === null ? "accent" : rounded >= 82 ? "green" : rounded >= 62 ? "amber" : "red"} />
                </button>
                {isOpen && (
                  <div style={{ padding: "0 16px 16px", background: "var(--panel-sunk)" }}>
                    <p className="small" style={{ margin: "4px 0 12px", maxWidth: "78ch" }}>{d.note}</p>
                    {rows.length === 0 ? (
                      <div className="small dim">No per-measurement detail for this dimension.</div>
                    ) : (
                      <table className="ledger">
                        <thead>
                          <tr>
                            <th>Measurement</th>
                            <th className="r">Value</th>
                            <th className="r">
                              {rows.some((r) => r.basis === "personal") ? "Your median" : "Reference band"}
                            </th>
                            <th className="r">Change</th>
                            <th className="r">MDC</th>
                            <th className="r">Basis</th>
                          </tr>
                        </thead>
                        <tbody>
                          {rows.map((m) => (
                            <tr key={m.key} style={{ opacity: m.present ? 1 : 0.45 }}>
                              <td>
                                {m.label}
                                {m.changed ? <span className="pill amber" style={{ marginLeft: 8 }}>changed</span> : null}
                              </td>
                              <td className="r mono">{m.present ? `${num(m.value ?? null, 2)}${m.unit ? ` ${m.unit}` : ""}` : "withheld"}</td>
                              <td className="r mono dim">
                                {Array.isArray(m.reference) ? `${num(m.reference[0], 1)}–${num(m.reference[1], 1)}` : num((m.reference as number) ?? null, 2)}
                              </td>
                              <td className={`r mono ${m.changed ? "z neg" : "z flat"}`}>
                                {m.delta === null || m.delta === undefined ? "—" : signed(m.delta, 2)}
                              </td>
                              <td className="r mono dim">{m.mdc === null || m.mdc === undefined ? "—" : num(m.mdc, 2)}</td>
                              <td className="r small dim">{m.needsBaseline ? "needs baseline" : m.basis ?? "—"}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </Section>

      <div className="grid g2 mt24">
        {v.repeat && v.repeat.status !== "unavailable" ? (
          <Panel
            title="Repeat-phrase consistency"
            right={<Pill tone={v.repeat.status === "stable" ? "green" : v.repeat.status === "borderline" ? "amber" : "red"}>{v.repeat.status}</Pill>}
          >
            <p className="small" style={{ marginTop: 0 }}>{v.repeat.note}</p>
            <table className="ledger" style={{ marginTop: 10 }}>
              <thead>
                <tr>
                  <th>Measure</th>
                  <th className="r">First</th>
                  <th className="r">Second</th>
                  <th className="r">Δ</th>
                  <th className="r">MDC</th>
                </tr>
              </thead>
              <tbody>
                {v.repeat.pairs.map((p) => (
                  <tr key={p.key} style={{ opacity: p.exceeded ? 1 : 0.6 }}>
                    <td>
                      {p.label}
                      {p.core ? <span className="tiny dim" style={{ marginLeft: 6 }}>core</span> : null}
                    </td>
                    <td className="r mono">{num(p.first, 2)}</td>
                    <td className="r mono">{num(p.second, 2)}</td>
                    <td className={`r mono ${p.exceeded ? "z neg" : "z flat"}`}>{signed(p.delta, 2)}</td>
                    <td className="r mono dim">{num(p.mdc, 2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Panel>
        ) : (
          <Panel title="Repeat-phrase consistency">
            <p className="small dim" style={{ margin: 0 }}>
              Both readings of the fixed sentence are needed. This session did not capture them both.
            </p>
          </Panel>
        )}

        <Panel title="Environmental correction" right={v.lombard?.applied ? <Pill tone="green">applied</Pill> : <Pill tone="neutral">none needed</Pill>}>
          {v.lombard && v.lombard.noiseFloorDb !== null ? (
            <>
              <table className="ledger">
                <tbody>
                  <tr>
                    <td className="k">Room noise floor</td>
                    <td className="r mono">{num(v.lombard.noiseFloorDb, 1)} dB</td>
                  </tr>
                  <tr>
                    <td className="k">Reference floor</td>
                    <td className="r mono">
                      {num(v.lombard.referenceFloorDb ?? null, 1)} dB
                      <span className="tiny dim" style={{ marginLeft: 6 }}>{v.lombard.referenceSource}</span>
                    </td>
                  </tr>
                  <tr>
                    <td className="k">Loudness removed</td>
                    <td className="r mono">{signed(-v.lombard.levelCorrectionDb, 1)} dB</td>
                  </tr>
                  <tr>
                    <td className="k">Pitch removed</td>
                    <td className="r mono">{signed(-v.lombard.f0CorrectionSt, 2)} st</td>
                  </tr>
                  <tr>
                    <td className="k">Slope</td>
                    <td className="r mono">
                      {num(v.lombard.slope, 2)} dB/dB <span className="tiny dim" style={{ marginLeft: 6 }}>{v.lombard.source}</span>
                    </td>
                  </tr>
                </tbody>
              </table>
              <p className="tiny dim mt10" style={{ marginBottom: 0 }}>
                Speaking louder in a noisy cab is a reflex, not readiness. The correction removes the part of loudness and
                pitch that the measured noise floor explains.
              </p>
            </>
          ) : (
            <p className="small dim" style={{ margin: 0 }}>
              No noise-floor estimate was available for this session, so no correction was applied.
            </p>
          )}
        </Panel>
      </div>

      <CapacitySection v={v} />

      <Section
        index="05"
        title="Joint pattern"
        meta={dev?.status === "ok" ? `D² ${num(dev.d2 ?? null, 2)} · threshold ${num(dev.threshold ?? null, 2)}` : "not available"}
      >
        <div className="grid g2">
          <Panel
            title="Multivariate personal deviation"
            right={<Pill tone={patternTone}>{patternLabel}</Pill>}
          >
            <p className="small" style={{ margin: "0 0 10px" }}>{dev?.summary}</p>
            {dev?.status === "ok" && (
              <>
                <table className="ledger">
                  <tbody>
                    <tr>
                      <td className="k">Joint distance D²</td>
                      <td className="r mono">{num(dev.d2 ?? null, 2)}</td>
                    </tr>
                    <tr>
                      <td className="k">Personal threshold</td>
                      <td className="r mono">{num(dev.threshold ?? null, 2)}</td>
                    </tr>
                    <tr>
                      <td className="k">Chi-square reference</td>
                      <td className="r mono dim">{num(dev.chi2Reference ?? null, 2)}</td>
                    </tr>
                    <tr>
                      <td className="k">Off-manifold share</td>
                      <td className="r mono">{pct(dev.offShare)}</td>
                    </tr>
                    <tr>
                      <td className="k">Largest single |z|</td>
                      <td className="r mono">{num(dev.maxAbsZ ?? null, 2)}</td>
                    </tr>
                    <tr>
                      <td className="k">Sessions in model</td>
                      <td className="r mono">{dev.sessions ?? "—"}</td>
                    </tr>
                  </tbody>
                </table>
                {(dev.contributions ?? []).length > 0 && (
                  <div className="mt10">
                    <div className="tiny dim" style={{ marginBottom: 6 }}>
                      Share of the joint distance
                    </div>
                    <div className="stack gap6">
                      {(dev.contributions ?? []).slice(0, 3).map((c) => (
                        <div key={c.key} className="spread">
                          <span className="small">{c.label}</span>
                          <span className="mono tiny">
                            {signed(c.z, 2)} · {pct(c.share)}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
                <p className="tiny dim mt10" style={{ marginBottom: 0 }}>
                  {dev.thresholdKind}
                  {dev.calibrated
                    ? ""
                    : ` · resolution about 1 in ${Math.round(1 / Math.max(dev.resolution ?? 0.1, 1e-6))}`}
                </p>
              </>
            )}
          </Panel>

          <Panel
            title="Next recording"
            right={
              plan?.status === "ok" ? (
                <Pill tone="neutral">{plan.stop ? "sufficient" : `${num(plan.entropy ?? null, 2)} nats`}</Pill>
              ) : (
                <Pill tone="neutral">fixed order</Pill>
              )
            }
          >
            <p className="small" style={{ margin: "0 0 10px" }}>{plan?.summary}</p>
            {plan?.status === "ok" && (
              <>
                <table className="ledger">
                  <tbody>
                    <tr>
                      <td className="k">Score uncertainty (1 SD)</td>
                      <td className="r mono">{num(plan.scoreSd ?? null, 1)} pts</td>
                    </tr>
                    <tr>
                      <td className="k">Evidence coverage</td>
                      <td className="r mono">{pct(plan.coverage)}</td>
                    </tr>
                    {Object.entries(plan.tierProbabilities ?? {}).map(([k, value]) => (
                      <tr key={k}>
                        <td className="k">P({k})</td>
                        <td className="r mono">{pct(value)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <div className="mt10">
                  <div className="tiny dim" style={{ marginBottom: 6 }}>
                    Utility per second of recording
                  </div>
                  <table className="ledger">
                    <thead>
                      <tr>
                        <th>Task</th>
                        <th className="r">ΔH</th>
                        <th className="r">Cost</th>
                        <th className="r">Utility</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(plan.candidates ?? []).map((c) => (
                        <tr key={c.taskId} style={{ opacity: c.taskId === (plan.next as { taskId?: string })?.taskId ? 1 : 0.55 }}>
                          <td>{c.taskId}</td>
                          <td className="r mono">{num(c.entropyReduction, 2)}</td>
                          <td className="r mono">{Math.round(c.costSeconds)} s</td>
                          <td className="r mono">{num(c.utility, 4)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {(plan.plan ?? []).length > 1 && (
                  <p className="tiny dim mt10" style={{ marginBottom: 0 }}>
                    Planned order: {(plan.plan ?? []).map((p) => p.taskId).join(" → ")}
                  </p>
                )}
              </>
            )}
          </Panel>
        </div>
      </Section>

      <Section index="06" title="Tasks and evidence" meta={v.protocol ? `${v.protocol.completed} of ${v.protocol.total} completed` : undefined}>
        <div className="grid g2">
          <Panel title="Capture per task" pad>
            <table className="ledger">
              <thead>
                <tr>
                  <th>Task</th>
                  <th className="r">Speech</th>
                  <th className="r">Quality</th>
                </tr>
              </thead>
              <tbody>
                {(v.tasks ?? []).map((t) => (
                  <tr key={t.taskId}>
                    <td>{t.taskId}</td>
                    <td className="r mono">{num(t.speechSec, 1)} s</td>
                    <td className="r mono">{Math.round(t.quality * 100)}%</td>
                  </tr>
                ))}
                {(v.tasks ?? []).length === 0 && (
                  <tr>
                    <td colSpan={3} className="dim small">Per-task detail is not stored for this session.</td>
                  </tr>
                )}
              </tbody>
            </table>
          </Panel>

          <Panel title="Limits of this assessment" pad>
            <ul className="small" style={{ margin: 0, paddingLeft: 18, lineHeight: 1.7 }}>
              {(v.limits ?? ["Limitations were not recorded for this session."]).map((l, i) => (
                <li key={i}>{l}</li>
              ))}
            </ul>
          </Panel>
        </div>
      </Section>

      <Section index="07" title="Actions">
        <div className="panel panel-pad">
          <div className="stack gap10">
            {v.recommendations.map((r, i) => (
              <div key={i} className="row gap10" style={{ alignItems: "flex-start" }}>
                <span className="mono tiny" style={{ width: 54, color: "var(--accent)" }}>{r.action}</span>
                <div style={{ flex: 1 }}>
                  <div className="small" style={{ fontWeight: 500 }}>{r.label}</div>
                  <div className="small dim">{r.detail}</div>
                </div>
              </div>
            ))}
          </div>
          <div className="row gap8 mt16">
            <button className="btn sm" onClick={onBegin}>New check-in</button>
            <button className="btn ghost sm" onClick={onClose}>Back to today</button>
          </div>
        </div>
      </Section>
    </div>
  );
}

/**
 * Capacity under demand.
 *
 * Everything here is a primitive measurement. There is deliberately no single
 * "capacity score": with no validation data, weighting a threshold, a slope and
 * a variance split into one number would hide exactly the disagreements that
 * matter. Each figure carries how much evidence stands behind it.
 */
function CapacitySection({ v }: { v: StoredSession["verdict"] }) {
  const cap = v.capacity;
  if (!cap || (cap.status !== "ok" && cap.status !== "partial")) {
    return (
      <Section index="04" title="Capacity under demand" meta="not measured">
        <Panel>
          <p className="small dim" style={{ margin: 0 }}>
            {cap?.summary ??
              "The paced steps were not captured in this session, so capacity was not measured. Nothing is inferred in their absence."}
          </p>
        </Panel>
      </Section>
    );
  }

  const tol = cap.tolerance;
  const peak = cap.peak;
  const wk = cap.continuation;
  const channel = cap.channel;
  const fatigue = cap.fatigue;
  const held = (cap.steps ?? []).filter((s) => s.success).length;
  const total = (cap.steps ?? []).length;

  return (
    <Section
      index="04"
      title="Capacity under demand"
      meta={tol?.rStar ? `tolerated ${num(tol.rStar, 1)} syllables/s · ${held}/${total} steps held` : undefined}
    >
      <div className="cap-grid">
        <div className="cap-cell">
          <div className="cap-label">Rate tolerance</div>
          <div className="cap-value">
            {tol?.rStar ? num(tol.rStar, 1) : "—"}
            <small>syl/s</small>
          </div>
          <div className="cap-note">
            {tol?.censored === "high"
              ? "Lower bound: every step was held."
              : tol?.status === "ok"
                ? "Logistic tolerance curve, 50 % point."
                : "Coarse: the interval is wider than the step spacing."}
          </div>
        </div>
        <div className="cap-cell">
          <div className="cap-label">All-out peak</div>
          <div className="cap-value">
            {peak?.rateSps ? num(peak.rateSps, 1) : "—"}
            <small>syl/s</small>
          </div>
          <div className="cap-note">
            {peak?.accuracyIndex != null
              ? `${pct(peak.accuracyIndex)} of intervals inside the central band.`
              : "Maximum repetition rate."}
          </div>
        </div>
        <div className="cap-cell">
          <div className="cap-label">Reserve</div>
          <div className="cap-value">
            {cap.reserve?.ratio ? num(cap.reserve.ratio, 2) : "—"}
            <small>×</small>
          </div>
          <div className="cap-note">Peak divided by the tolerated pace.</div>
        </div>
        <div className="cap-cell">
          <div className="cap-label">
            Timing split
            <span className="tag-exp">model</span>
          </div>
          <div className="cap-value">
            {wk?.status === "ok" && wk.sigmaMMs != null ? num(wk.sigmaMMs, 0) : "—"}
            <small>ms motor</small>
          </div>
          <div className="cap-note">
            {wk?.status === "ok"
              ? `${num(wk.sigmaTMs, 0)} ms central · ${pct(wk.clockShare ?? 0)} clock share`
              : wk?.note ?? "Not enough self-paced intervals."}
          </div>
        </div>
      </div>

      <div className="grid g2 mt14">
        <Panel title="The ladder" right={<Pill tone={held === total ? "green" : held > 0 ? "amber" : "red"}>{held}/{total} held</Pill>}>
          <div className="ladder">
            {(cap.steps ?? []).map((s) => {
              const ratio = Math.max(0, Math.min(1, s.achievedRate ? s.achievedRate / s.rate : 0));
              return (
                <div className="ladder-step" key={s.index}>
                  <span className="ladder-rate">{num(s.rate, 1)}</span>
                  <div className="ladder-bar">
                    <div className={"ladder-fill" + (s.success ? "" : " failed")} style={{ width: `${ratio * 100}%` }} />
                  </div>
                  <span className="ladder-rate r">
                    {s.achievedRate ? num(s.achievedRate, 1) : "—"}
                    {s.asynchronySdMs != null ? ` · ±${num(s.asynchronySdMs, 0)} ms` : ""}
                  </span>
                </div>
              );
            })}
          </div>
          <p className="tiny dim mt10" style={{ marginBottom: 0 }}>
            Rate held at each demand level. A step counts as held within 10 % of the target, 70 % of
            beats matched, synchrony SD under 110 ms and no progressive fall-behind. That is a task
            definition, not a clinical cut-off.
          </p>
        </Panel>

        <Panel
          title="Effort response"
          right={
            <Pill tone={channel?.status === "ok" ? "green" : channel?.status === "unavailable" ? "neutral" : "amber"}>
              {channel?.status ?? "unavailable"}
            </Pill>
          }
        >
          <table className="ledger">
            <tbody>
              <tr>
                <td className="k">Loudness gain</td>
                <td className="r mono">{channel?.gainDb != null ? signed(channel.gainDb, 1) + " dB" : "—"}</td>
              </tr>
              <tr>
                <td className="k">Pitch shift</td>
                <td className="r mono">{channel?.f0ShiftSt != null ? signed(channel.f0ShiftSt, 2) + " st" : "—"}</td>
              </tr>
              <tr>
                <td className="k">After-effort CPP</td>
                <td className="r mono">{cap.load?.cppsDeltaDb != null ? signed(cap.load.cppsDeltaDb, 2) + " dB" : "—"}</td>
              </tr>
              <tr>
                <td className="k">
                  Within-bout drift
                  <span className="tag-exp">exploratory</span>
                </td>
                <td className="r mono">
                  {fatigue?.slopePer100 != null ? signed(fatigue.slopePer100, 2) + " /100" : "—"}
                </td>
              </tr>
            </tbody>
          </table>
          <p className="small dim mt10" style={{ marginBottom: 0 }}>
            {channel?.note ?? "No loud repetition was captured."}
          </p>
          <p className="tiny dim mt8" style={{ marginBottom: 0 }}>
            Drift is the slope inside the 12 s self-paced bout only — negative means slowing. The
            faster ladder steps are not pooled into it, because an ascending ladder would make a
            speed-up look like a decline.
          </p>
        </Panel>
      </div>

      <p className="small dim mt14" style={{ marginBottom: 0, maxWidth: "88ch" }}>
        Capacity is a voice-motor measurement taken under increasing demand. It is not a fatigue
        test and it has not been validated against driving outcomes: no published study links a
        speech capacity measure to lane position or braking. Rate tolerance uses a task-defined
        threshold; the timing split is model-based and assumes self-paced responding.
      </p>
    </Section>
  );
}
