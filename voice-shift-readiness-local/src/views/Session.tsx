import { useCallback, useEffect, useRef, useState } from "react";
import type {
  AcousticProfile,
  CaptureState,
  ClickSpec,
  Driver,
  ProtocolTask,
  StoredSession,
  TaskProgress,
  Verdict,
} from "../types";
import { AssessmentClient, postBaseline, type AssessEvent } from "../lib/engine";
import { MicCapture, speak, stopSpeaking } from "../lib/audio";
import { baselinePayload, actions } from "../lib/store";
import { Bar, Panel, Pill, Section } from "../components/ui";
import Icon from "../components/Icon";
import { num } from "../lib/format";

type Phase = "intro" | "connecting" | "running" | "finishing" | "error";
type TaskState = "pending" | "ready" | "armed" | "voicing" | "analysing" | "done" | "rejected" | "skipped";

interface TaskSlot {
  state: TaskState;
  speechSec: number;
  quality: number;
  reasons: string[];
  profile?: AcousticProfile;
}

const REASON_TEXT: Record<string, string> = {
  too_little_speech: "Not enough speech captured — say it for the full length.",
  poor_recording_quality: "The recording was too noisy to measure.",
};

const STATUS_TEXT: Record<CaptureState["status"], string> = {
  waiting: "Listening",
  good: "Recording",
  quiet: "Too quiet",
  noisy: "Too noisy",
  clipping: "Clipping",
};

const KIND_LABEL: Record<string, string> = {
  vowel: "sustained vowel",
  passage: "read speech",
  loud: "projection",
  ramp: "paced rhythm",
  pataka: "maximum rate",
  continuation: "self-paced rhythm",
  repeat: "read speech · after effort",
};

const READY_SECONDS = 4;

export default function Session({
  driver,
  onComplete,
  onCancel,
}: {
  driver: Driver;
  onComplete: (session: StoredSession) => void;
  onCancel: () => void;
}) {
  const [phase, setPhase] = useState<Phase>("intro");
  const [error, setError] = useState<string | null>(null);
  const [protocol, setProtocol] = useState<ProtocolTask[]>([]);
  const [current, setCurrent] = useState(0);
  const [slots, setSlots] = useState<Record<string, TaskSlot>>({});
  const [capture, setCapture] = useState<CaptureState | null>(null);
  const [progress, setProgress] = useState<TaskProgress | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [elapsed, setElapsed] = useState(0);
  const [countdown, setCountdown] = useState(0);
  const [taskClock, setTaskClock] = useState(0);
  const [clicks, setClicks] = useState<ClickSpec | null>(null);
  const [beat, setBeat] = useState(0);
  const [engineInfo, setEngineInfo] = useState<{ minSpeechSec: number; minTasks: number } | null>(null);

  const clientRef = useRef<AssessmentClient | null>(null);
  const micRef = useRef<MicCapture | null>(null);
  const finishedRef = useRef(false);
  // Set while we are closing the socket ourselves, so a deliberate teardown is
  // not reported to the driver as the engine dropping the connection.
  const closingRef = useRef(false);
  const currentRef = useRef(0);
  const protocolRef = useRef<ProtocolTask[]>([]);
  const startedAt = useRef(0);
  const taskStartedAt = useRef(0);
  const rafRef = useRef<number | null>(null);
  const armedRef = useRef<Record<string, boolean>>({});

  currentRef.current = current;
  protocolRef.current = protocol;

  const task = protocol[current] ?? null;
  const slot = task ? slots[task.id] : undefined;

  const teardown = useCallback(async () => {
    if (rafRef.current) clearTimeout(rafRef.current);
    rafRef.current = null;
    stopSpeaking();
    micRef.current?.stopClicks();
    await micRef.current?.stop();
    closingRef.current = true;
    micRef.current = null;
    clientRef.current?.close();
    clientRef.current = null;
  }, []);

  useEffect(() => () => void teardown(), [teardown]);

  const advance = useCallback((from: number) => {
    const next = from + 1;
    setClicks(null);
    setCapture(null);
    if (next >= protocolRef.current.length) {
      clientRef.current?.finish();
      return;
    }
    // Nothing is armed here. Recording starts only after the preparation window
    // below, otherwise every task after the first began the instant the previous
    // one finished, with the driver still reading the new instruction.
    setCurrent(next);
  }, []);

  const finish = useCallback(
    async (verdict: Verdict) => {
      if (finishedRef.current) return;
      finishedRef.current = true;
      setPhase("finishing");
      await teardown();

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
        turns: verdict.taskCount ?? 0,
        features: verdict.features ?? {},
        verdict,
        transcript: [],
        replicateSem: verdict.errorModel?.sem ?? null,
      };
      actions.addSession(session);
      onComplete(session);
    },
    [driver.id, onComplete, teardown],
  );

  const onEvent = useCallback(
    (evt: AssessEvent) => {
      switch (evt.type) {
        case "ready":
          setProtocol(evt.protocol);
          protocolRef.current = evt.protocol;
          setEngineInfo(evt.session);
          setSlots(
            Object.fromEntries(
              evt.protocol.map((t) => [t.id, { state: "pending" as TaskState, speechSec: 0, quality: 0, reasons: [] }]),
            ),
          );
          break;
        case "task_armed": {
          setAttempt(evt.attempt);
          taskStartedAt.current = Date.now();
          setTaskClock(0);
          const spec = (evt as { clicks?: ClickSpec | null }).clicks ?? null;
          setClicks(spec);
          if (spec) micRef.current?.scheduleClicks(spec);
          setSlots((s) => ({
            ...s,
            [evt.taskId]: { ...(s[evt.taskId] ?? { speechSec: 0, quality: 0, reasons: [] }), state: "armed", reasons: [] },
          }));
          break;
        }
        case "voicing":
          setSlots((s) => ({ ...s, [evt.taskId]: { ...s[evt.taskId], state: "voicing" } }));
          break;
        case "capture":
          setCapture(evt);
          break;
        case "analysing":
          setSlots((s) => ({ ...s, [evt.taskId]: { ...s[evt.taskId], state: "analysing" } }));
          setCapture(null);
          micRef.current?.stopClicks();
          break;
        case "task_result": {
          setProgress(evt.progress);
          setSlots((s) => ({
            ...s,
            [evt.taskId]: {
              state: evt.accepted ? "done" : "rejected",
              speechSec: evt.speechSec,
              quality: evt.quality,
              reasons: evt.reasons,
              profile: evt.profile,
            },
          }));
          if (evt.accepted) advance(currentRef.current);
          break;
        }
        case "protocol_complete":
          setProgress(evt.progress);
          clientRef.current?.finish();
          break;
        case "task_cleared":
          setProgress(evt.progress);
          setSlots((s) => ({ ...s, [evt.taskId]: { state: "pending", speechSec: 0, quality: 0, reasons: [] } }));
          break;
        case "verdict":
          void finish(evt.verdict);
          break;
        case "error":
          setError(evt.message);
          setPhase("error");
          break;
      }
    },
    [advance, finish],
  );

  const beginSession = useCallback(async () => {
    setPhase("connecting");
    setError(null);
    closingRef.current = false;
    try {
      const baseline = await postBaseline(baselinePayload(driver.id)).catch(() => null);
      const client = new AssessmentClient();
      clientRef.current = client;
      client.onEvent = onEvent;
      client.onClose = () => {
        if (!finishedRef.current && !closingRef.current) {
          setError("The local engine closed the connection.");
          setPhase("error");
        }
      };
      await client.open();
      client.start({
        driverId: driver.id,
        driverName: driver.name,
        calibrated: Boolean(baseline && baseline.usable >= 2),
        baseline,
      });

      const mic = new MicCapture();
      micRef.current = mic;
      mic.onFrame = (pcm) => clientRef.current?.sendAudio(pcm);
      await mic.start();

      startedAt.current = Date.now();
      setPhase("running");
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
  }, [driver.id, driver.name, onEvent, teardown]);

  // Preparation window: the instruction is on screen, and read aloud, before
  // capture begins. Paced tasks get longer because the count-in has to be heard
  // before the first scored beat; nobody should be finding the page as the run
  // starts.
  useEffect(() => {
    if (phase !== "running" || !task) return;
    if (armedRef.current[task.id]) return;
    const total = task.clicks ? READY_SECONDS + 2 : READY_SECONDS;
    setCountdown(total);
    if (task.spoken) speak(task.spoken, () => {});
    let left = total;
    const id = window.setInterval(() => {
      left -= 1;
      setCountdown(Math.max(0, left));
      if (left <= 0) {
        window.clearInterval(id);
        // The prompt must not bleed into the recording.
        stopSpeaking();
        if (!armedRef.current[task.id]) {
          armedRef.current[task.id] = true;
          clientRef.current?.begin(task.id);
        }
      }
    }, 1000);
    return () => window.clearInterval(id);
  }, [phase, task]);

  // Clocks
  useEffect(() => {
    if (phase !== "running") return;
    const tick = () => {
      setElapsed((Date.now() - startedAt.current) / 1000);
      if (taskStartedAt.current) {
        const t = (Date.now() - taskStartedAt.current) / 1000;
        setTaskClock(t);
        if (clicks) {
          const phaseBeat = (t - clicks.firstSec) / clicks.intervalSec;
          setBeat(phaseBeat >= 0 ? Math.floor(phaseBeat) : -1);
        }
      }
      micRef.current?.tickLevel();
      rafRef.current = window.setTimeout(tick, 80);
    };
    tick();
    return () => {
      if (rafRef.current) clearTimeout(rafRef.current);
    };
  }, [phase, clicks]);

  const retry = () => {
    if (!task) return;
    clientRef.current?.retry(task.id);
    armedRef.current[task.id] = false;
    setSlots((s) => ({ ...s, [task.id]: { ...s[task.id], state: "pending" } }));
    setCountdown(READY_SECONDS);
    clientRef.current?.begin(task.id);
    armedRef.current[task.id] = true;
  };

  const skip = () => {
    if (!task) return;
    clientRef.current?.retry(task.id);
    setSlots((s) => ({ ...s, [task.id]: { ...s[task.id], state: "skipped" } }));
    advance(currentRef.current);
  };

  const stopEarly = () => clientRef.current?.endTask();

  const doneCount = Object.values(slots).filter((s) => s.state === "done").length;
  const total = protocol.length || 10;

  // ---------------------------------------------------------------- intro
  if (phase === "intro" || phase === "connecting") {
    return (
      <div className="fade-in">
        <div className="masthead">
          <div>
            <div className="sub">Pre-shift voice check</div>
            <h1 style={{ marginTop: 6 }}>{driver.name}</h1>
          </div>
          <div className="mast-right">
            <button className="btn ghost" onClick={onCancel}>
              <Icon name="x" size={13} /> Cancel
            </button>
          </div>
        </div>

        <Section index="01" title="Before you start" meta="about 2 min 30 s · ten short tasks">
          <div className="grid g2">
            <Panel title="What happens">
              <ol className="small" style={{ margin: 0, paddingLeft: 18, lineHeight: 1.9 }}>
                <li>One held vowel and one reading — your resting reference.</li>
                <li>The same words again, twice as loud — a check on the microphone.</li>
                <li>
                  Four paced <span className="mono">pa-ta-ka</span> runs, each faster. Each opens with four clicks
                  that set the beat, then you say one sound on every click.
                </li>
                <li>One maximum-speed run, then twelve seconds keeping the pace alone.</li>
                <li>The reading again — after the effort.</li>
              </ol>
              <p className="small dim" style={{ marginTop: 12, marginBottom: 0 }}>
                Audio is measured here and discarded. Only derived numbers are stored. With the local
                provider nothing leaves this machine; with Gemini the clip of each task goes to the
                selected model and nothing else does.
              </p>
            </Panel>
            <Panel title="Set up">
              <ul className="small" style={{ margin: 0, paddingLeft: 18, lineHeight: 1.9 }}>
                <li>
                  <strong>Use speakers or wired headphones.</strong> Bluetooth adds delay that would
                ruin the rhythm timing.
                </li>
                <li>Stay put; keep the microphone where it is for the whole check.</li>
                <li>
                  Headphones are better for the paced runs. With speakers the clicks are picked up by the
                  microphone; the beat is placed above the measured band so it is filtered out, but
                  headphones remove the problem entirely.
                </li>
                <li>Normal speaking voice — not your phone voice.</li>
                <li>The last two runs are meant to feel hard. Stop if you feel strain.</li>
              </ul>
              {phase === "connecting" ? (
                <div className="mt16 small dim">Connecting to the local engine…</div>
              ) : (
                <button className="btn mt16" onClick={() => void beginSession()}>
                  <Icon name="wave" size={13} /> Enable microphone and begin
                </button>
              )}
            </Panel>
          </div>
        </Section>
      </div>
    );
  }

  // ---------------------------------------------------------------- error
  if (phase === "error") {
    return (
      <div className="fade-in">
        <div className="masthead">
          <div>
            <div className="sub">Pre-shift voice check</div>
            <h1 style={{ marginTop: 6 }}>Could not start</h1>
          </div>
          <button className="btn ghost" onClick={onCancel}>
            <Icon name="x" size={13} /> Close
          </button>
        </div>
        <Panel title="The engine is not available">
          <p className="small" style={{ marginTop: 0 }}>{error}</p>
          <p className="small dim">
            The engine runs locally on port 8817 (<span className="mono">npm run engine</span>), and the
            browser needs microphone permission for this page.
          </p>
          <div className="row gap6 mt16">
            <button className="btn sm" onClick={() => void beginSession()}>Retry</button>
            <button className="btn ghost sm" onClick={onCancel}>Back</button>
          </div>
        </Panel>
      </div>
    );
  }

  // ---------------------------------------------------------------- running
  const fixed = task?.fixedSec ?? null;
  const targetSec = task?.targetSec ?? 5;
  const speechSec = capture ? capture.speechMs / 1000 : 0;
  const activeSec = fixed ? taskClock : speechSec;
  const pctTarget = Math.min(100, (activeSec / (fixed ?? targetSec)) * 100);
  const analysing = slot?.state === "analysing";
  const rejected = slot?.state === "rejected";
  const status = capture?.status ?? "waiting";
  const waitingToArm = countdown > 0 && !clicks;
  const beatsDone = clicks ? Math.max(0, Math.min(clicks.count, beat + 1)) : 0;
  const countIn = clicks?.countIn ?? 0;
  // Negative while the count-in plays, zero on the first scored beat.
  const beatPhase = clicks ? (taskClock - clicks.firstSec) / clicks.intervalSec : -1;
  const beatIndex = clicks ? Math.max(0, Math.floor(beatPhase)) : 0;
  const countInLeft = clicks ? Math.max(0, Math.ceil(-beatPhase)) : 0;
  const syllables = ["pa", "ta", "ka"];
  const dueSyllable = syllables[beatIndex % 3];

  return (
    <div className="fade-in">
      <div className="masthead">
        <div>
          <div className="sub">
            Task {Math.min(current + 1, total)} of {total}
            {engineInfo ? ` · ${engineInfo.minSpeechSec.toFixed(0)} s of speech needed in total` : ""}
          </div>
          <h1 style={{ marginTop: 6 }}>{task?.title ?? "Finishing"}</h1>
        </div>
        <div className="mast-right">
          <span className="tiny mono">{elapsed.toFixed(0)}s</span>
          <button className="btn ghost" onClick={onCancel}>
            <Icon name="x" size={13} /> Stop
          </button>
        </div>
      </div>

      <div className="grid" style={{ gridTemplateColumns: "1.55fr 1fr", gap: 18 }}>
        <div className="stack gap14">
          <div className="panel panel-pad">
            <div className="row gap10" style={{ justifyContent: "space-between" }}>
              <span className="pill neutral">{KIND_LABEL[task?.kind ?? "passage"] ?? task?.kind}</span>
              <div className="row gap6">
                {fixed && <span className="pill neutral">{fixed.toFixed(0)} s fixed</span>}
                {attempt > 1 && <span className="pill amber">attempt {attempt}</span>}
              </div>
            </div>

            {waitingToArm && (
              <div className="ready-strip">
                <span className="ready-num">{countdown}</span>
                <div style={{ flex: 1 }}>
                  <div className="small" style={{ fontWeight: 500 }}>
                    {task?.clicks ? "Listen for the beat" : "Get ready"}
                  </div>
                  <div className="small dim">
                    {task?.clicks
                      ? `${countIn || 4} softer clicks set the pace. Start on the first full click after them.`
                      : "Recording starts when the count ends."}
                  </div>
                </div>
                <div className="mic-meter" title="Microphone input — not scored">
                  <span style={{ width: `${Math.min(100, (micRef.current?.level ?? 0) * 150)}%` }} />
                </div>
              </div>
            )}

            <p style={{ fontSize: 17, lineHeight: 1.5, margin: "14px 0 6px", maxWidth: "46ch" }}>
              {task?.instruction}
            </p>
            {task?.text && (
              <blockquote
                className="mono"
                style={{
                  margin: "12px 0 4px",
                  padding: "14px 16px",
                  fontSize: 14.5,
                  lineHeight: 1.6,
                  borderLeft: "2px solid var(--accent)",
                  background: "var(--panel-sunk)",
                }}
              >
                {task.text}
              </blockquote>
            )}
            <div className="small dim" style={{ marginTop: 8 }}>{task?.hint}</div>

            {clicks && (
              <div className="metronome mt18">
                {beatPhase < 0 ? (
                  <div className="pacing-stage">
                    <div className="stage-head">
                      <span className="stage-tag">Listen</span>
                      <span className="small dim">
                        {countInLeft > 0
                          ? `${countInLeft} click${countInLeft === 1 ? "" : "s"} — do not speak yet`
                          : "the run starts now"}
                      </span>
                    </div>
                    <div className="count-dots" aria-hidden>
                      {Array.from({ length: countIn || 4 }).map((_, i) => (
                        <span key={i} className={"count-dot" + (i < (countIn || 4) - countInLeft ? " on" : "")} />
                      ))}
                    </div>
                  </div>
                ) : (
                  <div className="pacing-stage">
                    <div className="stage-head">
                      <span className="stage-tag live">Speak</span>
                      <span className="small dim">one syllable on every click</span>
                    </div>
                    <div className="say-row">
                      <span className="say-now" key={beatIndex}>{dueSyllable}</span>
                      <div className="say-next">
                        {[1, 2, 3, 4].map((j) => (
                          <span key={j} className="say-item">
                            {syllables[(beatIndex + j) % 3]}
                          </span>
                        ))}
                      </div>
                    </div>
                    <div className="beat-lane" aria-hidden>
                      {Array.from({ length: Math.min(12, Math.max(0, clicks.count - beatIndex)) }).map((_, j) => (
                        <span key={j} className={"beat-slot" + (j === 0 ? " now" : "")} />
                      ))}
                    </div>
                  </div>
                )}
                <div className="spread small dim" style={{ marginTop: 10 }}>
                  <span>{beatPhase < 0 ? "count-in" : `${beatsDone} of ${clicks.count} beats`}</span>
                  <span className="mono">{clicks.rate ? `${clicks.rate.toFixed(1)} beats/s` : ""}</span>
                </div>
              </div>
            )}

            <div style={{ marginTop: 18 }}>
              <div className="spread" style={{ marginBottom: 6 }}>
                <span className="tiny">{fixed ? "elapsed" : "captured"}</span>
                <span className="mono" style={{ fontSize: 12 }}>
                  {num(activeSec, 1)} s / {num(fixed ?? targetSec, 0)} s
                </span>
              </div>
              <Bar value={pctTarget} tone={pctTarget >= 60 ? "green" : "amber"} />
            </div>

            <div className="row gap10 mt16" style={{ flexWrap: "wrap" }}>
              <Pill tone={status === "good" ? "green" : status === "waiting" ? "neutral" : "amber"}>
                {waitingToArm ? "Not recording yet" : STATUS_TEXT[status]}
              </Pill>
              {capture && (
                <>
                  <span className="tiny mono">voice {num(capture.voiceDb ?? capture.levelDb, 0)} dBFS</span>
                  <span className="tiny mono">room {num(capture.noiseDb, 0)} dBFS</span>
                  <span className="tiny mono">SNR {num(capture.snrDb, 0)} dB</span>
                </>
              )}
            </div>

            {(status === "quiet" || status === "noisy" || status === "clipping") && !waitingToArm && (
              <p className="small mt10" style={{ color: "var(--amber)", marginBottom: 0 }}>
                {status === "quiet"
                  ? "Your voice is not getting above the room. Move closer to the microphone or speak up — the check needs about 9 dB above the noise."
                  : status === "noisy"
                    ? "The room is close to your voice level right now. Pause until it drops, or move away from it."
                    : "The input is clipping. Move back from the microphone."}
              </p>
            )}

            {analysing && (
              <p className="small dim mt16" style={{ marginBottom: 0 }}>
                Measuring — the language and affect models only run on the reading tasks.
              </p>
            )}

            {rejected && (
              <div className="mt16" style={{ borderLeft: "2px solid var(--amber)", paddingLeft: 12 }}>
                <div className="h3" style={{ color: "var(--amber)" }}>This take cannot be used</div>
                <div className="small">
                  {slot?.reasons.map((r) => REASON_TEXT[r] ?? r).join(" ")}
                  {slot ? ` Captured ${num(slot.speechSec, 1)} s.` : ""}
                </div>
                <div className="row gap6 mt10">
                  <button className="btn sm" onClick={retry}>Try again</button>
                  <button className="btn ghost sm" onClick={skip}>Skip this task</button>
                </div>
              </div>
            )}

            {!fixed && (slot?.state === "armed" || slot?.state === "voicing") && (
              <div className="row gap6 mt16">
                <button className="btn ghost sm" onClick={stopEarly}>Finish this take</button>
                <span className="small dim" style={{ alignSelf: "center" }}>It stops on its own after a pause.</span>
              </div>
            )}
          </div>

          <Panel title="Why this task" pad>
            <p className="small" style={{ margin: 0, maxWidth: "70ch" }}>
              {task?.kind === "vowel"
                ? "A held vowel removes words from the signal, so pitch and cepstral prominence can be compared with your own previous takes instead of with a stranger's."
                : task?.kind === "passage"
                  ? "The same passage every day, long enough for a stable rate estimate. Speech rate needs about nine seconds before it stops drifting with sample length."
                  : task?.kind === "loud"
                    ? "A doubling of loudness should raise the signal by roughly 9 dB. If it does not, the microphone or the room changed — the check tells the difference between a quiet voice and a broken setup."
                    : task?.kind === "ramp"
                      ? "Each faster rung asks for more than the last. Where the rhythm breaks down is the measurement: it is a tolerance threshold, not a maximum."
                      : task?.kind === "pataka"
                        ? "Maximum repetition rate is the best-evidenced brief speech-motor measure there is — automated scoring matches human raters closely and it repeats across days."
                        : task?.kind === "continuation"
                          ? "Keeping a pace without a metronome isolates your own timing noise, so central timing and motor execution can be separated."
                          : "The same words after the effort. Any change here is measured against the same microphone, minutes apart."}
            </p>
          </Panel>
        </div>

        <div className="stack gap14">
          <Panel title="Protocol" pad>
            <div className="stack gap8">
              {protocol.map((t, i) => {
                const st = slots[t.id]?.state ?? "pending";
                const tone =
                  st === "done"
                    ? "var(--green)"
                    : st === "rejected"
                      ? "var(--amber)"
                      : st === "skipped"
                        ? "var(--muted-dim)"
                        : i === current
                          ? "var(--accent)"
                          : "var(--rule-strong)";
                return (
                  <div key={t.id} className="row gap10" style={{ alignItems: "flex-start" }}>
                    <span className="mono tiny" style={{ width: 16, color: tone }}>
                      {String(t.ordinal).padStart(2, "0")}
                    </span>
                    <div style={{ flex: 1 }}>
                      <div
                        className="small"
                        style={{ color: st === "pending" && i !== current ? "var(--muted)" : "var(--ink)" }}
                      >
                        {t.title}
                      </div>
                      <div className="tiny" style={{ marginTop: 2 }}>
                        {st === "done"
                          ? `${num(slots[t.id].speechSec, 1)} s · quality ${Math.round(slots[t.id].quality * 100)}%`
                          : st === "skipped"
                            ? "skipped"
                            : st === "rejected"
                              ? "needs another take"
                              : i === current
                                ? st === "analysing"
                                  ? "measuring"
                                  : st === "armed" || st === "voicing"
                                    ? "recording"
                                    : "up next"
                                : "not started"}
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
            <div className="spread mt16" style={{ borderTop: "1px solid var(--rule)", paddingTop: 10 }}>
              <span className="tiny">accepted</span>
              <span className="mono tiny">{doneCount}/{total}</span>
            </div>
            {progress && (
              <div className="tiny dim mt6">
                {num(progress.speechSec, 0)} s of speech captured
                {engineInfo ? ` · ${engineInfo.minSpeechSec.toFixed(0)} s minimum for a verdict` : ""}
              </div>
            )}
          </Panel>

          <Panel title="Recording quality" pad>
            <div className="stack gap6">
              <div className="spread">
                <span className="small">Signal-to-noise</span>
                <span className="mono small">{capture ? `${num(capture.snrDb, 0)} dB` : "—"}</span>
              </div>
              <div className="spread">
                <span className="small">Clipping</span>
                <span className="mono small">{capture ? `${num(capture.clipPct, 1)}%` : "—"}</span>
              </div>
              <div className="spread">
                <span className="small">Room floor</span>
                <span className="mono small">{capture ? `${num(capture.noiseDb, 0)} dB` : "—"}</span>
              </div>
            </div>
            <p className="tiny dim mt10" style={{ marginBottom: 0 }}>
              Reported, not scored: a noisy cab is corrected for, not held against you.
            </p>
          </Panel>
        </div>
      </div>
    </div>
  );
}
