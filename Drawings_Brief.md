# Notes on the drawings

The file `AI Mental Health Assessment - Patent Drawings.pdf` contains eight
drawing sheets. This note explains what each sheet shows, in the same plain
wording as the patent write-up.

## What the drawings show

The system assesses a driver before a shift by analysing how they speak. The
driver speaks into a phone or computer, and the system produces one of three
screening results: cleared, advisory or review. These are assessment categories,
not a medical diagnosis or an independent certification of fitness to drive.

There are two ways to complete the assessment. One is a conversation of about
three minutes with an AI voice agent. The other is a set of ten speaking tasks
lasting about two and a half minutes. The results are compared with the driver's
own earlier assessments. For a new driver, the system uses general population
ranges, limits the maximum score and clearly identifies where those ranges were
used.

The measurements are taken on the device itself. The audio is used during the
assessment and then discarded. Only the derived numbers are kept.

## The eight sheets

Sheet 1 shows how the parts fit together. The driver's phone or computer captures
the voice and runs either the ten tasks or the conversation. The assessment
engine then records each task, measures it, merges the measurements, compares
them with the driver's baseline, scores them and issues a result. The language
and emotion models sit to one side and only supply a transcript and three
emotion values, so the measurements and the score stay the same whichever model
is used.

Sheet 2 shows the ten task check-in as a sequence. The system loads the driver's
baseline, speaks the instruction and waits while the driver prepares, records
the take, and measures it. Each take is then accepted or rejected. A take is
accepted when there is enough speech and the recording is clear enough. If it is
rejected, the reasons are kept as evidence and the driver can try again or skip
the task. When every task has been attempted, the system checks whether there is
enough evidence for a result. If not, it says the driver was not assessed and
names what is missing.

Sheet 3 shows how one recording becomes a set of numbers. The audio is split into
frames, the frames are sorted into speech and background, and a first set of
features is measured. The kind of task then decides which measurements are
relevant, because a held vowel, a paced rhythm and a read passage each show
different things. All the measurements are gathered in one catalogue, combined
across tasks and corrected for background noise before scoring.

Sheet 4 shows the personal baseline and the score. For each measurement the
system keeps the driver's usual value and the smallest change that can be told
apart from normal variation. A change smaller than that is treated as unchanged.
The measurements are grouped into five areas, each compared with the baseline,
and the five areas are combined into one readiness score. The score is only
issued when there is enough evidence.

Sheet 5 shows the faster speaking tasks. The system plays a metronome at four
rising speeds and records how well the driver keeps up, which gives the fastest
speed they can hold and an estimate of how much spare capacity they have. It also
records a maximum speed attempt, a stretch at the driver's own pace, a louder
reading and a second reading after the effort. These results are reported
separately with a note on how much evidence stands behind each one, and they are
not combined into a single score.

Sheet 6 shows the conversational assessment. One continuous session runs the
whole conversation, so the agent asks its next question from what the driver has
just said rather than from a fixed list. Each answer is measured on its own, and
the system records what the driver said next to how they said it. It also counts
six fatigue related voice markers from published research, and reports a possible
pattern when at least three of them change in the expected direction. Two rules
can lower the category, and neither changes the score.

Sheet 7 shows the check for unusual patterns. Sometimes several small changes
only mean something together. The system compares the combined pattern across the
five areas with the driver's own history, and reports a pattern it has not seen
before. The order in which the six possible patterns are decided matters, so the
sheet shows the decisions as branches rather than as a list. This check adds a
note to the report and does not change the score.

Sheet 8 shows the recommendation for the next recording. When a session ends
early, the system works out which remaining task would reduce uncertainty about
the result the most for the time it takes, and lists the tasks in that order.
This is a recommendation only. The fixed task order still runs.

## What is new here

Each driver is compared with their own history rather than with a general range,
and a difference smaller than the measurement error is not treated as a change.
Where evidence is missing the system declines to score instead of assuming a
value. The check in sheet 7 can report a combination that ordinary scoring would
miss, and it does so without changing the score. The conversational path uses one
live session both to interview the driver and to supply the measurements, and its
two rules can only lower a category.

## The numbers on the drawings

Every box and decision carries a number in brackets. The numbers are reference
signs, and the description should refer to them in brackets after the feature
they name, for example "a browser capture module (101)".

Each sheet has its own range, so a number can never appear twice in the set.
Sheet 1 uses 100 to 112, sheet 2 uses 200 to 209, sheet 3 uses 300 to 315, sheet
4 uses 400 to 418, sheet 5 uses 500 to 515, sheet 6 uses 600 to 613, sheet 7 uses
700 to 713, and sheet 8 uses 800 to 806. That is 109 numerals in total. Within a
sheet they run in reading order, from the top of the figure to the bottom.

## The sheet layout

The sheets follow rule 15 of the Patents Rules. They are A4, with a clear margin
of 4 cm at the top and the left and 3 cm at the bottom and the right. The
application number and the applicant's name sit at the left of the top edge, the
sheet number and the total at the right. A signature block sits at the right of
the bottom edge and is left blank for the agent to sign. No dimensions are marked
on the drawings.

## Two things to confirm before filing

The applicant name printed at the top left needs to be confirmed.

The one line caption under each figure may need to move into the description
instead, because rule 15(7) allows no descriptive matter on the drawings except
in flow diagrams. That is a decision for the patent agent, and the captions can
be deleted or kept without touching the figures.

## If a change is needed

The drawings are produced by one script, so a label, a number or the applicant
name can be changed and the sheets rebuilt in a few seconds.
