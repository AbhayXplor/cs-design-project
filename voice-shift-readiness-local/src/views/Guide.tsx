import { Panel, Pill, Section } from "../components/ui";

/**
 * The guide page.
 *
 * Written for the person using the app, not for a methods paper: no unexplained
 * acronyms, no statistical shorthand, and every formula the app actually uses
 * written next to the plain-English sentence that says what it is for. The
 * technical version lives in FEATURES_AND_METHODS.md; this one answers "what
 * does it do, how does it decide, and why should I trust it".
 */
export default function Guide() {
  return (
    <div className="fade-in">
      <Section title="Guide" meta="what this does, in plain English">
        <div className="panel panel-pad">
          <div className="h2">It listens to your voice before you drive</div>
          <div className="small dim mt6" style={{ maxWidth: 720 }}>
            Shift Note spends a few minutes with your voice before your shift starts. From how you
            sound — not from what you say — it builds a picture of how rested you are. Nothing is
            recorded and nothing is sent away: the sound is measured as it arrives, and every number
            you see is worked out on this computer.
          </div>
        </div>

        <div className="grid g2 mt16">
          <Panel title="Two ways in" right={<Pill tone="green">start here</Pill>}>
            <div className="small" style={{ lineHeight: 1.65 }}>
              <b>Talk</b> — an ordinary conversation, three to five minutes. This is the everyday one.
              Do it most mornings.
              <div className="mt16" />
              <b>Check-in</b> — ten short voice tasks, about two minutes. Do this a few times when you
              first start using the app, and now and then after that. It is what teaches the app what
              your normal voice sounds like.
            </div>
          </Panel>
          <Panel title="What you get">
            <div className="small" style={{ lineHeight: 1.65 }}>
              One page at the end: a score out of 100, a colour, and one or two sentences about what
              stood out. Sometimes it will say it does not have enough to go on — see{" "}
              <i>&ldquo;When it refuses&rdquo;</i> below. That is on purpose.
            </div>
          </Panel>
        </div>

        <Panel title="The ten tasks — and what each one is actually for" style={{ marginTop: 14 }}>
          <table className="ledger">
            <thead>
              <tr>
                <th style={{ width: 128 }}>Task</th>
                <th>What you do</th>
                <th>What it looks at</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td className="k">1 · Steady voice</td>
                <td className="small">Hold an &ldquo;ahh&rdquo; for about five seconds.</td>
                <td className="small">
                  How steady the note is: a slight wobble, a rough edge, or airiness. Talking at
                  normal speed hides these.
                </td>
              </tr>
              <tr>
                <td className="k">2 · Read aloud</td>
                <td className="small">Read a short paragraph at your normal pace.</td>
                <td className="small">
                  Your normal speed, how often you stop, and how much your voice rises and falls. This
                  is the reference for everything after it.
                </td>
              </tr>
              <tr>
                <td className="k">3 · Twice as loud</td>
                <td className="small">The same paragraph again, but projected.</td>
                <td className="small">
                  Whether you can put energy behind your voice, and how much effort it costs you.
                </td>
              </tr>
              <tr>
                <td className="k">4–7 · Pace 1 to 4</td>
                <td className="small">
                  Say &ldquo;pa, ta, ka&rdquo; — one sound per tick. The ticks get faster each round.
                </td>
                <td className="small">
                  The speed where you stop keeping up. Where it breaks is the interesting part, not
                  the top speed.
                </td>
              </tr>
              <tr>
                <td className="k">8 · All out</td>
                <td className="small">The same sounds as fast as you can, for ten seconds.</td>
                <td className="small">Your top speed, and whether the three sounds stay even.</td>
              </tr>
              <tr>
                <td className="k">9 · Keep the pace</td>
                <td className="small">Hold that rhythm by yourself, no ticks, for twelve seconds.</td>
                <td className="small">Whether you can keep your own beat without something to follow.</td>
              </tr>
              <tr>
                <td className="k">10 · Read again</td>
                <td className="small">The same paragraph once more, back to normal.</td>
                <td className="small">
                  How much the effort took out of you, compared with read number two.
                </td>
              </tr>
            </tbody>
          </table>
          <div className="small dim mt16" style={{ maxWidth: 760 }}>
            Ten small tasks rather than one long recording, because a held note shows things ordinary
            speech hides, and a ticking beat shows things a held note hides. Two of the tasks are the
            same paragraph read twice on purpose — that is how the app learns how much your voice
            naturally varies from one minute to the next.
          </div>
        </Panel>

        <Panel title="The conversation — no script, no list of questions" style={{ marginTop: 14 }}>
          <div className="small" style={{ lineHeight: 1.7, maxWidth: 760 }}>
            Talk is a real conversation. The agent hears your answer and asks its next question from
            what you just said: if you mention a rough night it asks what kept you up, if you finished
            late it asks what time you got in, if something hurts it asks how long it has been like
            that. There is no fixed order and no list it is working through, so two drivers with
            different mornings do not get the same conversation.
            <div className="mt16" />
            It waits through pauses instead of talking over you, asks one thing at a time, and if you
            give a one-word answer it asks once for a sentence. If it goes quiet, the app nudges it to
            answer you — it never cuts in with a question of its own.
            <div className="mt16" />
            Each of your answers is measured exactly the way the ten tasks are measured, and the
            answers are added together into one report, so a conversation gives you the same kind of
            result as the tasks.
          </div>
        </Panel>

        <Panel title="How the “mood” part is actually measured" style={{ marginTop: 14 }}>
          <div className="small" style={{ lineHeight: 1.7, maxWidth: 800 }}>
            There is no list of emotions it picks from. It never decides you are &ldquo;angry&rdquo; or
            &ldquo;sad&rdquo;. It reports three numbers between <b>−1 and +1</b>, which is how research on
            emotion in speech has described feeling since the 1980s (the &ldquo;circumplex&rdquo;
            idea): everything sits somewhere between calm and activated, hesitant and assured,
            unpleasant and pleasant.
          </div>
          <table className="ledger mt16">
            <thead>
              <tr>
                <th style={{ width: 110 }}>Axis</th>
                <th>−1 sounds like</th>
                <th>+1 sounds like</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td className="k">Arousal</td>
                <td className="small">flat, slow, quiet, one note</td>
                <td className="small">loud, fast, lots of pitch movement, animated</td>
              </tr>
              <tr>
                <td className="k">Dominance</td>
                <td className="small">hesitant, soft, trailing off, retreating</td>
                <td className="small">projected, steady, finishing sentences</td>
              </tr>
              <tr>
                <td className="k">Valence</td>
                <td className="small">tight, strained, hard-edged timbre</td>
                <td className="small">warm, relaxed, easy timbre</td>
              </tr>
            </tbody>
          </table>
          <div className="small" style={{ lineHeight: 1.75, maxWidth: 800, marginTop: 14 }}>
            Those three come from a speech model that was trained on thousands of hours of recorded
            voices and asked to rate exactly these axes — not to name a mood. It is the same family of
            model used in academic affective computing, it runs on this machine, and it looks only at
            the sound: pitch, energy, timing and tone colour. When it is not available, the app says so
            rather than guessing.
            <div className="mt16" />
            <b>Tension index</b> — one number built from two of the three, so that &ldquo;worked up and
            unhappy&rdquo; reads as high tension while &ldquo;worked up and cheerful&rdquo; does not:
            <div className="mono mt10" style={{ fontSize: 12 }}>
              tension = 0.45 × (arousal + 1) / 2 + 0.55 × (1 − valence) / 2
            </div>
            <div className="mt16" />
            <b>Words</b> are scored separately, by a short hand-written list of positive and negative
            words, giving a number from −1 to +1. That number is used <i>only</i> to compare what you
            said against how you said it. It never moves your score on its own — otherwise you could
            talk your way to a better morning.
          </div>
        </Panel>

        <Panel title="The five things the score is made of" style={{ marginTop: 14 }}>
          <div className="small dim" style={{ maxWidth: 800, marginBottom: 12 }}>
            Each measurement belongs to one group, and the groups are combined into the final score.
            The percentages are how much each measurement counts inside its own group. A group with
            thin or noisy evidence counts for less overall, rather than being guessed at.
          </div>
          <table className="ledger">
            <thead>
              <tr>
                <th style={{ width: 130 }}>Group</th>
                <th>What it contains</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td className="k">Pacing</td>
                <td className="small">
                  articulation rate 28% · pauses 22% · “pa-ta-ka” speed 20% · overall speech rate 12%
                  · pause length 10% · how evenly the rhythm held 8%
                </td>
              </tr>
              <tr>
                <td className="k">Activation</td>
                <td className="small">
                  arousal 34% · speech level 28% · loudness range 20% · how long you held the note 18%
                </td>
              </tr>
              <tr>
                <td className="k">Stability</td>
                <td className="small">
                  voice clarity 30% · harmonics-to-noise 28% · wobble 15% · breathiness 12% ·
                  pitch-pattern variety 15%
                </td>
              </tr>
              <tr>
                <td className="k">Prosody</td>
                <td className="small">
                  pitch range 30% · pitch variability 24% · median pitch 18% · dominance 13% ·
                  slow pitch movement 15%
                </td>
              </tr>
              <tr>
                <td className="k">Affect</td>
                <td className="small">valence 46% · tension index 38% · arousal 16%</td>
              </tr>
            </tbody>
          </table>
        </Panel>

        <Panel title="Words that don’t match the voice — the exact rules" style={{ marginTop: 14 }}>
          <div className="small" style={{ lineHeight: 1.7, maxWidth: 800 }}>
            This is the part most systems skip: it compares <i>what you said</i> with <i>how you said
            it</i>. Three outcomes are possible, and each has a written threshold rather than a
            judgement call.
          </div>
          <table className="ledger mt16">
            <thead>
              <tr>
                <th style={{ width: 150 }}>Outcome</th>
                <th>When it applies</th>
                <th>What happens</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td className="k">Possible masking</td>
                <td className="small">
                  words are positive (≥ +0.18) <b>and</b> activation is low (&lt; 0.55) <b>and</b> your
                  pitch range is narrow — under 3.2 semitones, or less than 55% of your own usual range
                </td>
                <td className="small">
                  score held at 71 or below, so it cannot be cleared; the report asks one plain
                  question about sleep or load
                </td>
              </tr>
              <tr>
                <td className="k">Ordinary venting</td>
                <td className="small">
                  words are negative (≤ −0.18) <b>but</b> activation is normal or high (≥ 0.55)
                </td>
                <td className="small">noted and set aside — complaining is not treated as fatigue</td>
              </tr>
              <tr>
                <td className="k">Hesitation</td>
                <td className="small">
                  pauses take up 46% or more of the answer, <b>or</b> you take 2.4 s or longer to start
                  answering
                </td>
                <td className="small">
                  the verdict moves to Review when it repeats or is the dominant pattern
                </td>
              </tr>
            </tbody>
          </table>
          <div className="small dim mt16" style={{ maxWidth: 800 }}>
            These rules can only make the result more cautious, never more favourable. They never
            change the score itself — only the colour at the top.
          </div>
        </Panel>

        <Panel title="The loud-cab correction (the Lombard effect)" style={{ marginTop: 14 }}>
          <div className="small" style={{ lineHeight: 1.7, maxWidth: 820 }}>
            Everyone talks louder, higher and brighter in a noisy cab — that is the Lombard effect, and
            it has been measured for over a century. Left alone it would make a driver in a noisy
            vehicle look more alert than the same driver in a quiet one. So the app measures how noisy
            the room actually was and takes that part back out:
            <div className="mono mt10" style={{ fontSize: 12 }}>
              level correction = slope × (your cab noise − your usual cab noise), capped at 9 dB
            </div>
            <div className="mono mt6" style={{ fontSize: 12 }}>
              pitch correction = 0.055 semitones per dB, capped at 4 semitones
            </div>
            <div className="mt16" />
            The slope starts at <b>0.34 dB of voice per dB of noise</b>, the middle of the range
            published in the literature. If one session happens to span a wide enough range of noise,
            the app measures your own slope instead and uses that, provided it lands between 0.15 and
            0.60. And the comparison is against <i>your</i> usual cab once you have three sessions on
            file — a driver who always works in a noisy depot is not corrected every single day.
          </div>
        </Panel>

        <Panel title="The app checking its own instrument" style={{ marginTop: 14 }}>
          <div className="small" style={{ lineHeight: 1.7, maxWidth: 820 }}>
            The same paragraph is read at the start and again at the end. If those two readings differ
            by more than ordinary measurement noise on the core measures — speed, pausing, pitch,
            clarity — then something about the recording was unstable: the phone moved, the voice was
            still warming up, or the paragraph was not read the same way. The session is marked{" "}
            <b>unstable</b> or <b>borderline</b> and says so, because a wobbly instrument cannot support
            a confident verdict.
            <div className="mt16" />
            That pair of readings is also how the app learns its own error margin for your voice, which
            is the next section.
          </div>
        </Panel>

        <div className="grid g2 mt16">
          <Panel title="It measures you against you">
            <div className="small" style={{ lineHeight: 1.7 }}>
              Your first few check-ins teach the app what your voice is like on a normal morning. From
              then on you are compared with yourself, not with other drivers.
              <div className="mt16" />
              It takes the <b>middle value</b> of your past mornings and also works out how much your
              voice naturally drifts from one morning to the next. A difference smaller than that
              normal drift is not called a change.
              <div className="mt16" />
              For example: your usual pitch is 118 and today it reads 121. That is the same, not
              &ldquo;three percent higher&rdquo;. If it read 130, that would be worth mentioning.
              <div className="mt16" />
              <span className="tiny dim">
                Three check-ins is the minimum for a baseline. Seven and it is fully settled. A
                recording made in a noisy cab, or with the phone too far away, is thrown out instead of
                being averaged in.
              </span>
            </div>
          </Panel>

          <Panel title="What the score means">
            <div className="small" style={{ lineHeight: 1.7 }}>
              <b>82 and above</b> — cleared. Everything that was measurable looked like you on a
              normal day.
              <div className="mt16" />
              <b>62 to 81</b> — take care. Something moved further than your normal drift. Usually a
              break, water or food is worth more than a number.
              <div className="mt16" />
              <b>Below 62</b> — worth a second look before you take the vehicle out.
              <div className="mt16" />
              Every score also comes with a <b>plus or minus</b>. If two scores sit inside each
              other&apos;s range, treat them as the same.
            </div>
          </Panel>
        </div>

        <Panel title="“Too small to be real” — the formula that decides that" style={{ marginTop: 14 }}>
          <div className="small" style={{ lineHeight: 1.75, maxWidth: 820 }}>
            This is the single most important number in the app, because it decides what counts as a
            change at all.
            <div className="mt16" />
            The two readings of the same paragraph give the size of ordinary measurement noise for that
            measure:
            <div className="mono mt10" style={{ fontSize: 12 }}>
              noise per reading = middle value of |first − second| ÷ √2, over your sessions
            </div>
            <div className="mt16" />
            Then the smallest difference worth calling a difference is:
            <div className="mono mt10" style={{ fontSize: 12 }}>
              smallest real change = 1.96 × √2 × noise = about 2.8 × noise
            </div>
            <div className="mt16" />
            Anything smaller than that is reported as &ldquo;unchanged&rdquo;, however tempting the
            percentage looks. With fewer than three check-ins on file it falls back to comparing your
            mornings with each other, and it labels the result as approximate rather than pretending it
            is measured. Once it can measure, it uses the measured value.
          </div>
        </Panel>

        <Panel title="When it refuses to score" style={{ marginTop: 14 }}>
          <div className="small" style={{ lineHeight: 1.7, maxWidth: 800 }}>
            If there was not enough speech, too few answers, too much background noise, or the
            microphone kept dropping out, the app will say <b>&ldquo;not enough evidence&rdquo;</b> and
            tell you what was missing. It will not fill the gap with a guess.
            <div className="mt16" />
            The thresholds are fixed and written down:
          </div>
          <table className="ledger mt16">
            <thead>
              <tr>
                <th>Requirement</th>
                <th className="r">Deep check</th>
                <th className="r">Conversation</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td className="small">Speech actually recorded</td>
                <td className="small r">25 seconds</td>
                <td className="small r">45 seconds</td>
              </tr>
              <tr>
                <td className="small">Answers / tasks completed</td>
                <td className="small r">3 turns, 6 of 10 tasks</td>
                <td className="small r">4 turns</td>
              </tr>
              <tr>
                <td className="small">Share of the evidence present</td>
                <td className="small r">45%</td>
                <td className="small r">40%</td>
              </tr>
              <tr>
                <td className="small">Usable signal-to-noise</td>
                <td className="small r">at least 6 dB</td>
                <td className="small r">at least 6 dB</td>
              </tr>
            </tbody>
          </table>
          <div className="small dim mt16" style={{ maxWidth: 800 }}>
            That is a deliberate choice, and an unusual one: most systems of this kind always produce a
            number, even from ten seconds of bad audio.
          </div>
        </Panel>

        <Panel title="What makes this different" style={{ marginTop: 14 }}>
          <div className="small" style={{ lineHeight: 1.8, maxWidth: 820 }}>
            <b>· You are the reference.</b> The comparison is your own voice on your own ordinary days,
            not a population average that decides you are unusual because you are you.
            <div className="mt10" />
            <b>· It is allowed to say &ldquo;I don&apos;t know&rdquo;.</b> A number with a made-up
            amount of confidence is worse than no number.
            <div className="mt10" />
            <b>· Every change has to beat the noise.</b> The app works out its own error margin from
            your voice, twice per deep check, and only calls something a change when it clears it.
            <div className="mt10" />
            <b>· The room is taken out of the measurement.</b> Louder cab, louder voice — corrected
            against your usual cab rather than a fixed number.
            <div className="mt10" />
            <b>· The two ways in feed each other.</b> The ten tasks give measurements that are solid
            but dull to do every day; the conversation is something you would actually do but is
            looser on its own. The tasks set the ruler, the conversation uses it — together they cover
            what neither does alone.
            <div className="mt10" />
            <b>· The agent never scores you.</b> It only talks. Every number comes from the audio
            itself, so a talkative model cannot talk you into a better morning.
            <div className="mt10" />
            <b>· It stays on this machine.</b> The sound is measured as it arrives and is not kept.
          </div>
        </Panel>

        <Panel title="What it is not" style={{ marginTop: 14 }}>
          <div className="small" style={{ lineHeight: 1.7, maxWidth: 760 }}>
            It is not a medical test and it does not diagnose anything. It does not listen to the
            meaning of what you say to decide a score — words only matter in the masking and venting
            rules above. It cannot measure well in a loud cab or with a bad microphone, and it will
            tell you when that has happened rather than pretending. Treat it as something to start a
            conversation with your dispatcher, not as a verdict about you.
          </div>
        </Panel>

        <div className="small dim mt24">
          Start with <b>Check-in</b> a few times to set your baseline, then use <b>Talk</b> on ordinary
          mornings. The full technical write-up, with the studies behind every threshold, is in{" "}
          <span className="mono">FEATURES_AND_METHODS.md</span>.
        </div>
      </Section>
    </div>
  );
}
