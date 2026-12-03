"""
Local check-in dialogue.

No language model: a small, deterministic, stage-based protocol that adapts to
the measured evidence. That keeps the conversation fully offline, reproducible
and testable, and it means the interviewer only ever asks a follow-up because a
measurement justified it.
"""

from __future__ import annotations

import math

from . import config


def click_spec(task: dict) -> dict | None:
    """Metronome schedule for one task, expressed in recording seconds.

    The engine owns the schedule so the analysis and the playback agree by
    construction: the first *scored* click lands `lead` after the take starts and
    then every 1/rate seconds. `countIn` beats at the same tempo precede it and
    are not analysed - they exist so the driver hears the speed rather than
    inferring it from a number, and so the run starts on a known pulse.

    Output-device latency shifts the whole schedule by a roughly constant
    10-40 ms, which biases mean asynchrony but not its spread or drift - the two
    quantities the tolerance decision uses.
    """
    cfg = task.get("clicks")
    if not cfg:
        return None
    try:
        rate = float(cfg.get("rate") or 0.0)
        fixed = float(task.get("fixed_s") or 0.0)
    except (TypeError, ValueError):
        return None
    if rate <= 0 or fixed <= 0:
        return None
    interval = 1.0 / rate
    count_in = int(cfg.get("count_in") or 0)
    lead = float(cfg.get("lead_s") or 0.0)
    if count_in > 0:
        lead = max(0.9, count_in * interval + 0.25)
    if fixed <= lead + interval:
        return None
    count = int(max(1, math.floor((fixed - lead) / interval)))
    return {"firstSec": round(lead, 3), "intervalSec": round(interval, 4),
            "count": count, "countIn": count_in, "rate": rate}


# Stage-specific expansion used when an answer is too thin to measure. The
# re-ask stays on the same stage: a one-word answer is not a sample.
_EXPANSIONS = {
    "rapport": "What did you check, and how did it go?",
    "sleep": "Tell me how the night actually went, start to finish.",
    "hours": "Walk me through your day so far.",
    "body": "Anything you're feeling right now, even if it seems small.",
    "fuel": "What have you had today, and when?",
    "load": "Say a bit more about that.",
    "demand": "Describe the shift you're expecting.",
    "wrap": "Anything else at all, before you pull out.",
}


class Dialogue:
    """
    Scripted interviewer for the conversational check-in.

    Eight stages, one question each, with evidence follow-ups. This runs only
    when no live voice model is available: the live agent writes its own
    questions from what the driver says and is deliberately not given this
    order. A fallback conversation therefore follows a fixed plan and a live one
    does not, which the renderer states on screen.

    The interviewer only asks a follow-up because a *measurement* justified it
    (too little speech, flat delivery over positive words, heavy hesitation),
    never at random, so the transcript stays reproducible.
    """

    def __init__(self, driver_name: str = "Captain", calibrated: bool = True) -> None:
        self.name = (driver_name or "Captain").split(" ")[-1] or "Captain"
        self.calibrated = calibrated
        self.turn_index = 0
        self.stage_index = 0
        self.probes_used = 0
        self.max_turns = len(config.CONVERSATION_STAGES)
        self._asked: set[str] = set()

    # ------------------------------------------------------------------ prompts
    def opening(self) -> dict:
        stage = config.CONVERSATION_STAGES[0]
        text = stage["ask"].format(name=self.name)
        if not self.calibrated:
            text = (f"Morning, {self.name}. I don't have a voice baseline for you yet, so this "
                    f"first conversation sets it — talk to me normally, not carefully. " + text)
        self._asked.add(stage["id"])
        return self._prompt(text, stage, "First sample, deliberately low-stakes.", [])

    def respond(self, turn: dict, hints: dict | None = None) -> dict | None:
        """
        turn:  {profile, assessment}
        hints: {needs: [str], speechSeconds: float, coverage: float}
        Returns the next prompt, or None when the interview is finished.
        """
        self.turn_index += 1
        analysis = turn.get("assessment") or {}
        profile = turn.get("profile") or {}
        transcript = (profile.get("transcript") or {}).get("text") or ""
        words = len([w for w in transcript.split() if w.strip()])
        flags = set(analysis.get("flags") or [])
        hints = hints or {}
        needs = list(hints.get("needs") or [])
        stage = config.CONVERSATION_STAGES[min(self.stage_index, len(config.CONVERSATION_STAGES) - 1)]

        if self.turn_index >= self.max_turns:
            return None

        # 1. A one-word answer carries no usable prosody. Stay on the stage and
        #    ask for a sentence, at most twice in a conversation. A missing
        #    transcript is a failed recogniser, not a short answer: re-asking the
        #    same question there just loops the prompt at the driver.
        if transcript.strip() and words <= config.CONVERSATION["short_answer_words"] and self.probes_used < 2:
            self.probes_used += 1
            extra = _EXPANSIONS.get(stage["id"], "Tell me a bit more.")
            return self._prompt(
                "That was shorter than I need to hear how you're actually doing — " + extra,
                stage, "Answer too short for acoustic comparison; re-asked once.", needs)

        # 2. Evidence-driven probes, budgeted across the whole conversation.
        if ("masking_suspected" in flags and self.probes_used < config.CONVERSATION["probe_budget"]
                and "masking" not in self._asked):
            self.probes_used += 1
            self._asked.add("masking")
            return self._prompt(
                "Your words sound fine, but you sound flatter than I'd expect this morning. "
                "Long night, or something sitting on you?",
                stage, "Positive wording with narrow pitch range — probing for load.", needs)

        if ("cognitive_delay" in flags and self.probes_used < config.CONVERSATION["probe_budget"]
                and "delay" not in self._asked):
            self.probes_used += 1
            self._asked.add("delay")
            return self._prompt(
                "Take your time with this one. When did you last sleep properly, and have you eaten?",
                stage, "Elevated pause ratio or response latency — slowing the exchange down.", needs)

        # 3. Advance one stage. A stage is never skipped, so the interview always
        #    covers sleep, exposure, body, fuel, load and demand.
        self.stage_index = min(self.stage_index + 1, len(config.CONVERSATION_STAGES) - 1)
        nxt = config.CONVERSATION_STAGES[self.stage_index]
        text = nxt["ask"].format(name=self.name)
        if needs:
            # One short nudge for a longer sample, phrased as conversation.
            text += " Take your time with this one — a couple of sentences is ideal."
        self._asked.add(nxt["id"])
        return self._prompt(text, nxt, nxt.get("note") or "", needs)

    def farewell(self, verdict: dict) -> str:
        tier = (verdict.get("tier") or {}).get("tier")
        status = verdict.get("status")
        if status == "insufficient_evidence":
            return (f"Thanks, {self.name}. I didn't get quite enough of your voice to call this "
                    f"properly — we'll do one more before you pull out.")
        if tier == "green":
            return (f"Thanks, {self.name}. You're sounding steady and you answered everything I "
                    f"needed. Have a safe shift.")
        if tier == "amber":
            return (f"Thanks, {self.name}. Take ten minutes with some water before you pull out, "
                    f"and I'll check you again tomorrow.")
        if tier == "red":
            return (f"{self.name}, I'm going to flag this one. Speak to the duty manager before "
                    f"you take the vehicle out — nothing dramatic, just a second pair of eyes.")
        return f"Thanks, {self.name}. Have a safe shift."

    # ------------------------------------------------------------------ helper
    def _prompt(self, text: str, stage: dict, note: str, needs: list[str]) -> dict:
        return {
            "text": text,
            "stage": stage["id"],
            "stageLabel": stage["label"],
            "note": note,
            "needs": list(needs),
            "index": self.turn_index,
            "stagesTotal": len(config.CONVERSATION_STAGES),
            "stageIndex": self.stage_index,
        }
