import { useEffect, useRef, useState } from "react";
import type { ConversationBlock, ConversationStamp, Driver, StoredSession, Verdict } from "../types";
import { SessionClient, postBaseline, type SessionEvent } from "../lib/engine";
import { LiveAgent, type LiveEvent } from "../lib/live";
import { MicCapture, PcmPlayer } from "../lib/audio";
import { baselinePayload, actions } from "../lib/store";
import { Bar, Gauge, Panel, Pill, Section } from "../components/ui";
import Icon from "../components/Icon";

type Phase = "intro" | "connecting" | "live" | "finishing" | "error";
type Line = { id: number; role: "agent" | "driver" | "note"; text: string; stamp?: ConversationStamp };

/**
 * Glue one caption delta onto what has been shown so far.
 *
 * The live model streams its caption in arbitrary slices — often a single word,
 * sometimes with the leading space already attached. Adding a separator only
 * where neither side supplies whitespace turns those slices back into a
 * sentence instead of "How did your" / "vehicle" / "check" / "go".
 */
const joinSpeech = (soFar: string, delta: string) => {
  if (!soFar) return delta.replace(/^\s+/, "");
  if (!delta) return soFar;
  const glue = /[\s]$/.test(soFar) || /^[\s.,!?;:)'\u2019-]/.test(delta) ? "" : " ";
  return (soFar + glue + delta).replace(/[ \t]{2,}/g, " ");
};

const CONG_TONE: Record<string, "green" | "amber" | "red" | "neutral"> = {
  congruent: "green",
  normal_venting: "green",
  masking_suspected: "amber",
  cognitive_delay: "red",
};

const CONG_LABEL: Record<string, string> = {
  congruent: "words and voice agree",
  normal_venting: "venting, not fatigue",
  masking_suspected: "masking suspected",
  cognitive_delay: "hesitation",
};

/**
 * The conversational check-in — the daily product.
 *
 * The conversation itself is one Gemini Live session, opened by the app server
 * and spoken straight into the browser: the model hears the driver, answers in
 * its own voice, and the session's own transcription supplies both sides of the
 * transcript. Nothing else is asked of the API, so a rate-limited transcription
 * request can no longer leave the driver talking to "(no words recognised)".
 *
 * The Python engine listens on a second socket with `mode: "monitor"`. It opens
 * no model session and speaks no prompts; it segments the same microphone
 * frames, measures each turn with the local pipeline, and merges them into one
 * MDC-gated, Lombard-corrected verdict.
 */
export default function Talk({
  driver,
  onComplete,
  onCancel,
}: {
  driver: Driver;
  onComplete: (s: StoredSession) => void;
  onCancel: () => void;
}) {
  const [phase, setPhase] = useState<Phase>("intro");
  const [error, setError] = useState<string | null>(null);
  const [lines, setLines] = useState<Line[]>([]);
  const [partial, setPartial] = useState<Verdict | null>(null);
  const [conv, setConv] = useState<ConversationBlock | null>(null);
  const [seconds, setSeconds] = useState(0);
  const [level, setLevel] = useState(0);
  const [turns, setTurns] = useState(0);
  const [calibrated, setCalibrated] = useState<boolean | null>(null);
  const [caption, setCaption] = useState("");
  const [plan, setPlan] = useState<{ idealTurns: number; targetSeconds: number; maxSeconds: number } | null>(null);

  const liveRef = useRef<LiveAgent | null>(null);
  const measureRef = useRef<SessionClient | null>(null);
  const micRef = useRef<MicCapture | null>(null);
  const playerRef = useRef<PcmPlayer | null>(null);
  const mutedRef = useRef(false);
  const closingRef = useRef(false);
  const finishedRef = useRef(false);
  const seqRef = useRef(0);
  const agentLineRef = useRef<number | null>(null);
  const pendingStampRef = useRef<ConversationStamp | undefined>(undefined);
  const startedAt = useRef(0);
  const endRef = useRef<HTMLDivElement | null>(null);
  const closingTimer = useRef<number | null>(null);

  const teardown = async () => {
    if (closingTimer.current) {
      window.clearTimeout(closingTimer.current);
      closingTimer.current = null;
    }
    playerRef.current?.close();
    playerRef.current = null;
    closingRef.current = true;
    liveRef.current?.end();
    liveRef.current = null;
    await micRef.current?.stop();
    micRef.current = null;
    measureRef.current?.close();
    measureRef.current = null;
  };

  useEffect(() => () => void teardown(), []);

  const appendAgent = (text: string) => {
    if (!text) return;
    // One bubble per spoken turn, however many caption deltas it arrives in.
    const id = agentLineRef.current ?? (agentLineRef.current = ++seqRef.current);
    setLines((ls) => {
      const idx = ls.findIndex((l) => l.id === id);
      if (idx < 0) return [...ls, { id, role: "agent" as const, text: joinSpeech("", text) }];
      const next = ls.slice();
      next[idx] = { ...next[idx], text: joinSpeech(next[idx].text, text) };
      return next;
    });
  };

  const addDriverLine = (text: string) => {
    const id = ++seqRef.current;
    const stamp = pendingStampRef.current;
    pendingStampRef.current = undefined;
    setLines((ls) => [...ls, { id, role: "driver" as const, text, stamp }]);
  };

  const finish = (verdict: Verdict) => {
    if (finishedRef.current) return;
    finishedRef.current = true;
    setPhase("finishing");
    void teardown().then(() => {
      const session: StoredSession = {
        id: "ses-" + Date.now().toString(36),
        driverId: driver.id,
        at: Date.now(),
        excluded: false,
        score: verdict.score,
        tier: verdict.tier?.tier ?? "none",
        confidence: verdict.confidence,
        coverage: verdict.coverage,
        quality: verdict.quality,
        durationSec: Math.round(verdict.speechSeconds || 0),
        turns: verdict.turns ?? verdict.turnCount ?? turns,
        features: verdict.features ?? {},
        verdict,
        transcript: lines.map((l, i) => ({
          sender: l.role === "driver" ? ("driver" as const) : ("agent" as const),
          text: l.text,
          at: startedAt.current + i,
        })),
        replicateSem: verdict.errorModel?.sem ?? null,
      };
      actions.addSession(session);
      onComplete(session);
    });
  };

  const finishPartial = () => {
    if (closingRef.current || finishedRef.current) return;
    closingRef.current = true;
    setPhase("finishing");
    // The measuring session holds the turns; asking it to close produces the
    // verdict from exactly what it heard.
    measureRef.current?.end();
  };

  const onLive = (evt: LiveEvent) => {
    switch (evt.type) {
      case "audio": {
        // The model is speaking: hold the microphone so its own voice is never
        // measured as the driver's, and never fed back into the session.
        mutedRef.current = true;
        playerRef.current?.play(evt.audio, 24000);
        break;
      }
      case "agentText":
        appendAgent(evt.text);
        break;
      case "userText": {
        if (evt.interim) {
          setCaption(evt.text);
        } else {
          setCaption("");
          const said = evt.text.trim();
          if (said) {
            addDriverLine(said);
            measureRef.current?.sendTranscript(said);
          }
        }
        break;
      }
      case "interrupted":
        playerRef.current?.stop();
        mutedRef.current = false;
        agentLineRef.current = null;
        setCaption("");
        break;
      case "turnComplete":
        mutedRef.current = false;
        agentLineRef.current = null;
        setLevel(0);
        break;
      case "status":
        if (evt.status === "error" && !closingRef.current && !finishedRef.current) {
          setError(evt.message);
          setPhase("error");
        }
        break;
      default:
        break;
    }
  };

  const onMeasure = (evt: SessionEvent) => {
    switch (evt.type) {
      case "ready": {
        setCalibrated(evt.driver.calibrated);
        if (evt.conversation) {
          setPlan({
            idealTurns: evt.conversation.idealTurns,
            targetSeconds: evt.conversation.targetSeconds,
            maxSeconds: evt.conversation.maxSeconds,
          });
        }
        break;
      }
      case "turn": {
        const block = evt.partial.conversation ?? null;
        setPartial(evt.partial);
        setConv(block);
        setTurns((t) => t + 1);
        const stamp = block?.stamps?.[block.stamps.length - 1];
        if (stamp) {
          setLines((ls) => {
            const last = ls[ls.length - 1];
            if (last && last.role === "driver" && !last.stamp) {
              const next = ls.slice();
              next[next.length - 1] = { ...last, stamp };
              return next;
            }
            // The turn closed before the caption landed: hold the reading for
            // the line that is about to arrive.
            pendingStampRef.current = stamp;
            return ls;
          });
        }
        if (block && block.turns >= block.idealTurns && !closingTimer.current) {
          closingTimer.current = window.setTimeout(() => finishPartial(), 30_000);
        }
        break;
      }
      case "ready_to_close":
        finish(evt.verdict);
        break;
      case "verdict":
        finish(evt.verdict);
        break;
      case "error":
        setError(evt.message);
        setPhase("error");
        break;
      default:
        break;
    }
  };

  const begin = async () => {
    setPhase("connecting");
    setError(null);
    setLines([]);
    setPartial(null);
    setConv(null);
    setTurns(0);
    setSeconds(0);
    setCaption("");
    setCalibrated(null);
    finishedRef.current = false;
    closingRef.current = false;
    mutedRef.current = false;
    agentLineRef.current = null;
    pendingStampRef.current = undefined;
    seqRef.current = 0;

    try {
      playerRef.current = new PcmPlayer();
      const baseline = await postBaseline(baselinePayload(driver.id)).catch(() => null);

      // The measuring instrument. Deliberately opened first so no spoken word
      // goes unmeasured, and deliberately voiceless: it scores, it does not ask.
      const measure = new SessionClient();
      measureRef.current = measure;
      measure.onEvent = onMeasure;
      measure.onClose = () => {
        if (!finishedRef.current && !closingRef.current) {
          setError("The local engine closed the connection.");
          setPhase("error");
        }
      };
      await measure.open();
      measure.start({
        driverId: driver.id,
        driverName: driver.name,
        calibrated: Boolean(baseline && baseline.calibrated),
        baseline,
        mode: "monitor",
      });

      const mic = new MicCapture();
      micRef.current = mic;
      mic.onFrame = (pcm) => {
        if (mutedRef.current) return;
        liveRef.current?.sendAudio(pcm);
        measureRef.current?.sendAudio(pcm);
      };
      await mic.start();

      // The conversation: one Live session for the whole check-in.
      const live = new LiveAgent();
      liveRef.current = live;
      live.onEvent = onLive;
      live.onClose = () => {
        if (!finishedRef.current && !closingRef.current) {
          setError("The live agent closed the connection.");
          setPhase("error");
        }
      };
      await live.connect();
      // One nudge to open the call, and nothing after it: every other word the
      // agent says has to come from what the driver actually tells it.
      live.sendText(
        "The driver has just sat down for their check-in. Greet them in one short spoken sentence as their co-pilot and invite them to start whenever they are ready.",
      );

      startedAt.current = Date.now();
      setPhase("live");
    } catch (e) {
      const name = e instanceof DOMException ? e.name : "";
      setError(
        name === "NotAllowedError" || name === "SecurityError"
          ? "The browser blocked microphone access. Allow the microphone for this page, then retry."
          : name === "NotFoundError"
            ? "No microphone was found. Connect one and retry."
            : e instanceof Error
              ? e.message
              : String(e),
      );
      setPhase("error");
      await teardown();
    }
  };

  useEffect(() => {
    if (phase !== "live") return;
    const id = window.setInterval(() => {
      const elapsed = (Date.now() - startedAt.current) / 1000;
      setSeconds(elapsed);
      setLevel(Math.min(1, micRef.current?.tickLevel() ?? 0));
      // Five-minute ceiling regardless of what the agent is doing.
      if (plan && elapsed > plan.maxSeconds && !closingRef.current) finishPartial();
    }, 120);
    return () => window.clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [phase, plan]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end", behavior: "smooth" });
  }, [lines, caption]);

  const mmss = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
  const congruence = conv?.congruence;
  const latency = conv?.latency;
  const signature = conv?.signature;
  const ideal = plan?.idealTurns ?? 8;
  const progress = Math.min(100, (turns / ideal) * 100);

  return (
    <div className="fade-in">
      <Section index="02" title="Talk" meta={phase === "live" || phase === "finishing" ? "gemini live · spoken conversation" : "conversational check-in"}>
        {phase === "intro" && (
          <div className="panel panel-pad">
            <div className="h2">Speak with the co-pilot</div>
            <div className="small dim mt6" style={{ maxWidth: 640 }}>
              A real conversation, three to five minutes. The agent hears what you actually say and
              asks its next question from your answer — there is no script and no fixed list, so it
              follows whatever you bring up about your night, how you feel, or what is ahead of you
              today, and it comes back to anything that sounded off. It answers out loud in its own
              voice, and asks again when an answer is too short to read much from. Every turn is
              measured as you speak and merged with the others, so the check-in ends with the same
              report the ten-task protocol produces — but scored from one continuous conversation.
            </div>
            <div className="row gap10 mt16" style={{ flexWrap: "wrap" }}>
              <button className="btn" onClick={() => void begin()}>
                <Icon name="mic" size={14} /> Start conversation
              </button>
              <button className="btn ghost" onClick={onCancel}>
                Back
              </button>
            </div>
            <div className="tiny dim mt16">
              Longer answers help: a sentence or two per question is ideal. The agent ends the conversation
              itself; you can also stop at any point with <em>End &amp; report</em>.
            </div>
          </div>
        )}

        {phase === "connecting" && (
          <div className="panel panel-pad">
            <div className="h2">Connecting…</div>
            <div className="small dim mt6">Opening the microphone and the live session.</div>
          </div>
        )}

        {(phase === "live" || phase === "finishing") && (
          <div className="split">
            <Panel title="Conversation" right={`${mmss(seconds)} · ${turns}/${ideal} exchanges`}>
              <div style={{ padding: "0 18px" }}>
                <Bar value={progress} tone={progress >= 100 ? "green" : "amber"} />
                <div className="spread" style={{ marginTop: 6 }}>
                  <span className="tiny dim">conversation</span>
                  <span className="tiny dim">
                    {plan ? `target ${Math.round(plan.targetSeconds / 60)}–${Math.round(plan.maxSeconds / 60)} min` : ""}
                  </span>
                </div>
              </div>
              <div style={{ padding: 18, maxHeight: 420, overflowY: "auto", display: "flex", flexDirection: "column", gap: 10 }}>
                {lines.length === 0 && <div className="small dim">Listening…</div>}
                {lines.map((l) => (
                  <div
                    key={l.id}
                    style={{
                      alignSelf: l.role === "driver" ? "flex-end" : "flex-start",
                      maxWidth: "86%",
                      padding: "9px 12px",
                      borderRadius: 10,
                      background: l.role === "driver" ? "var(--panel-2, #1b1f24)" : "transparent",
                      border: l.role === "driver" ? "1px solid var(--line)" : "1px solid transparent",
                    }}
                  >
                    <div className="tiny dim" style={{ marginBottom: 3 }}>
                      {l.role === "driver" ? "You" : "Co-pilot"}
                    </div>
                    <div className="small">{l.text}</div>
                    {l.stamp && (
                      <div className="row gap6 mt6" style={{ flexWrap: "wrap" }}>
                        <Pill tone={CONG_TONE[l.stamp.congruence] ?? "neutral"}>
                          {CONG_LABEL[l.stamp.congruence] ?? l.stamp.congruence}
                        </Pill>
                        {l.stamp.f0Median != null && <span className="tiny dim">{Math.round(l.stamp.f0Median)} Hz</span>}
                        {l.stamp.energyMeanDb != null && <span className="tiny dim">{Math.round(l.stamp.energyMeanDb)} dB</span>}
                        {l.stamp.pauseRatio != null && <span className="tiny dim">{Math.round(l.stamp.pauseRatio * 100)}% pause</span>}
                        {l.stamp.onsetLatencyMs != null && (
                          <span className="tiny dim">{(l.stamp.onsetLatencyMs / 1000).toFixed(1)} s to answer</span>
                        )}
                        <span className="tiny dim">{l.stamp.speechSec.toFixed(1)} s speech</span>
                      </div>
                    )}
                  </div>
                ))}
                {caption && (
                  <div className="small dim" style={{ alignSelf: "flex-end", maxWidth: "86%", fontStyle: "italic" }}>
                    {caption}
                  </div>
                )}
                <div ref={endRef} />
              </div>
              <div className="row gap10" style={{ padding: "0 18px 18px", alignItems: "center" }}>
                <div style={{ flex: 1 }}>
                  <Bar value={level * 100} />
                </div>
                <button className="btn ghost sm" disabled={phase === "finishing"} onClick={finishPartial}>
                  <Icon name="stop" size={12} /> End &amp; report
                </button>
              </div>
            </Panel>

            <div className="stack gap16">
              <Panel title="Live reading">
                <div style={{ padding: 18, display: "flex", gap: 20, alignItems: "center" }}>
                  <Gauge score={partial?.score ?? null} tier={partial?.tier?.tier ?? "none"} size={150} />
                  <div className="stack gap6">
                    <Pill tone={partial?.score != null ? "green" : "amber"}>
                      {partial?.tier?.label ?? (phase === "finishing" ? "compiling" : "measuring")}
                    </Pill>
                    <span className="tiny dim">confidence {(partial?.confidence ?? 0).toFixed(2)}</span>
                    <span className="tiny dim">coverage {Math.round((partial?.coverage ?? 0) * 100)}%</span>
                    <span className="tiny dim">{turns} answered turn{turns === 1 ? "" : "s"}</span>
                  </div>
                </div>
              </Panel>

              <Panel title="Words vs voice">
                <div style={{ padding: 18 }} className="stack gap8">
                  <div className="row gap8" style={{ flexWrap: "wrap" }}>
                    <Pill tone={CONG_TONE[congruence?.dominant ?? "congruent"] ?? "neutral"}>
                      {CONG_LABEL[congruence?.dominant ?? "congruent"] ?? "congruent"}
                    </Pill>
                    <span className="tiny dim">
                      {congruence ? `${congruence.testedTurns}/${congruence.turns} turns tested` : "waiting for a turn"}
                    </span>
                  </div>
                  <div className="small dim">
                    {congruence?.explanation ??
                      "Each answer is compared word-for-word with its measured pitch range, pause share and activation."}
                  </div>
                  {latency?.available && <div className="tiny dim">{latency.summary}</div>}
                  {signature && signature.status !== "needs_baseline" && (
                    <div className="tiny dim">{signature.summary}</div>
                  )}
                  {conv?.needs?.length ? (
                    <div className="tiny dim" style={{ opacity: 0.8 }}>
                      Still needed: {conv.needs.join(" · ")}
                    </div>
                  ) : null}
                </div>
              </Panel>

              <Panel title="How it is scored">
                <div className="small dim" style={{ padding: 18 }}>
                  The agent conducts; the engine judges. Every answered turn is merged into one measurement
                  set, corrected for room noise, scored against {calibrated === false ? "population bands until your baseline exists" : "your own baseline"} under
                  minimum-detectable-change rules, and checked for coverage before anything is published.
                  {calibrated === false && " This first conversation also seeds your baseline."}
                </div>
              </Panel>
            </div>
          </div>
        )}

        {phase === "error" && (
          <div className="panel panel-pad">
            <div className="h2">Could not run the conversation</div>
            <div className="small dim mt6">{error}</div>
            <div className="row gap10 mt16">
              <button className="btn" onClick={() => void begin()}>
                Try again
              </button>
              <button className="btn ghost" onClick={onCancel}>
                Back
              </button>
            </div>
          </div>
        )}
      </Section>
    </div>
  );
}
