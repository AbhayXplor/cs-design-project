"""Build the novel contributions write-up as a clean Word document.

Wording comes from the ChatGPT version supplied by the user; this script only
typesets it (roomy headings, spaced paragraphs, padded table).
"""

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

OUT = "AI Mental Health Assessment - Novel Contributions.docx"

BODY_FONT = "Calibri"
BODY_SIZE = 10.5
HEAD_SIZE = 12.5
TITLE_SIZE = 18

TITLE = "AI Mental Health Assessment"
SUBTITLE = "Novel contributions"

SECTIONS = [
    (
        "1. What the assessment does",
        [],
        [
            "The system is designed to help assess a driver’s readiness before a shift by analysing how they speak. A driver speaks into a phone or computer, and the system produces one of three screening results: cleared, advisory or review. These are assessment categories, not a medical diagnosis or an independent certification of fitness to drive.",
            "There are two ways to complete the assessment: a conversation of about three minutes with an AI voice agent, or a set of ten speaking tasks lasting about two and a half minutes. The results are compared with the driver’s own previous assessments. For a new driver, the system uses general population ranges, limits the maximum score and clearly identifies where these ranges were used.",
        ],
    ),
    (
        "2. The ten-task assessment",
        [],
        [
            "Each task measures a different aspect of speech. Repeating the same tasks across sessions makes it easier to compare the driver’s performance over time.",
        ],
        "table",
        [
            "The faster speaking tasks produce separate results: the speeds the driver can maintain, their comfortable speed limit, their maximum rate and the consistency of their timing. These are not combined into a single score because there is not yet enough evidence to decide how much importance each should have.",
            "The system checks that each recording has enough speech and is clear enough to analyse. If not, the driver can retry or skip the task. Failed attempts are kept as evidence of the microphone and recording conditions.",
            "During rhythm tasks, the system plays a metronome and uses the audio clock to keep its timing accurate. It ignores the initial count-in, compares each spoken sound with its intended beat and looks for speech sounds below the pitch of the metronome clicks to help separate the two.",
        ],
    ),
    (
        "3. What the system measures",
        [],
        [
            "The system measures how high or low the voice is (pitch), how much the pitch and loudness change, voice quality, steadiness, pauses, speaking speed and the regularity of repeated syllables. These measurements are extracted from the recording itself.",
            "An AI model converts speech into text and estimates three aspects of emotional expression: how energetic or calm the voice sounds (arousal), how positive or negative it sounds (valence), and how confident or in control it sounds (dominance). Syllables are counted from the transcript when available, or estimated from peaks in the audio otherwise.",
            "Automatic microphone adjustments, such as noise suppression and automatic volume control, are turned off so they do not alter the measurements. If the audio is too noisy to measure voice quality reliably, the system leaves that measurement out.",
        ],
    ),
    (
        "4. Personal baseline and measurement reliability",
        [],
        [
            "People naturally speak differently. A quiet or low-pitched voice does not necessarily indicate fatigue, and a tired person may still fall within a normal population range. The system therefore builds a personal baseline from each driver’s earlier assessments. It uses the median (middle value) to reduce the effect of unusual sessions. Poor-quality recordings and sessions manually excluded by the user do not enter the baseline.",
            "For each measurement, the system estimates the smallest change that can be distinguished from normal measurement variation. Smaller changes are treated as unchanged, and more consistent measurements receive greater weight. The error estimate comes from repeated readings within the same session, variation across at least six previous sessions, or published repeatability studies, in that order. A minimum error allowance prevents the system from becoming overconfident.",
            "The assessment also checks the recording itself. Reading the same passage at the beginning and end helps detect unreliable measurements. If the difference exceeds the allowed error, the system withholds the result and reports the likely reason. The louder reading helps identify an unresponsive microphone or audio distortion caused by excessive volume (clipping).",
        ],
    ),
    (
        "5. How the readiness score is calculated",
        [],
        [
            "The voice measurements are grouped into five areas: pacing (speech speed and pauses), activation (energy), stability (consistency), prosody (variation in rhythm and pitch), and affect (emotional expression). Each area is compared with the personal baseline, then the five areas are combined into a readiness score. The weights are chosen as part of the system design and are shown in the report.",
            "When the same measurement appears in several tasks, a weighted median combines the values, giving longer and clearer recordings more influence. Measurements without a valid population reference are shown but not scored until a personal baseline is available. The report includes each measured value, the driver’s usual value, the change, its estimated error and the reference used for scoring.",
        ],
    ),
    (
        "6. Recognising unusual patterns",
        [],
        [
            "Sometimes several small changes in the voice become meaningful only when considered together. A separate analysis compares the combined pattern across the five areas with the driver’s previous assessments. It flags unfamiliar combinations, indicates how reliable that observation is and includes it as a note in the report. It does not change the numerical readiness score.",
        ],
    ),
    (
        "7. Adjusting for background noise",
        [],
        [
            "Drivers may speak louder or raise their pitch in a noisy cab even when their condition has not changed. The system measures background noise and adjusts the loudness and pitch measurements before comparing them with earlier sessions. Once enough sessions exist, it uses the driver’s usual noise level as a reference. The loudness correction can only reduce the apparent loudness, and the report shows the adjustment made.",
        ],
    ),
    (
        "8. The conversational assessment",
        [],
        [
            "The AI voice agent holds a natural conversation lasting three to five minutes, usually with around eight exchanges. It chooses its next question based on what the driver has said rather than following a fixed questionnaire. The agent conducts the conversation; the assessment system calculates the results independently instead of asking the agent to decide the driver’s readiness.",
            "The conversation runs through one continuous streaming session rather than starting a separate session for each answer. The system identifies when the driver starts speaking and analyses the audio from each answer separately. The microphone feed is paused while the AI agent speaks, so the agent’s voice is not included in the measurements.",
        ],
    ),
    (
        "9. Comparing what is said with how it is said",
        [],
        [
            "Each answer is recorded as a separate speech sample, including its duration, words, pitch, loudness, pauses and the time taken to begin responding. The system uses three proposed rules to add context to the assessment. Positive words delivered in a flat, narrow tone keep the result at advisory. Negative words delivered in a lively tone are treated as an ordinary complaint under this rule, without an additional penalty. Repeated hesitation, slow responses and long pauses can move the result towards review.",
            "These rules affect the final category, not the numerical score. They still need to be tested for reliability. The system also checks six fatigue-related voice markers from published research and reports a possible pattern when at least three change in the expected direction. Response delay is included as context rather than scored on its own.",
        ],
    ),
    (
        "10. When there is not enough evidence",
        [],
        [
            "The system does not force a result when too little reliable information is available. The conversational assessment requires at least four answered turns and 45 seconds of speech. The task-based assessment requires at least six completed tasks and 25 seconds of speech. Both also require a minimum coverage of the necessary measurements. If these conditions are not met, the report states that the driver was not assessed and explains what is missing.",
            "The report shows how much of the required information was collected, how closely the five areas agree and how much the score could change within the estimated measurement errors. It highlights cases where that range crosses a threshold between assessment categories. If a session ends early, it ranks the remaining tasks by how much each could reduce uncertainty for the time required. This is a recommendation only; it does not change the fixed task order.",
        ],
    ),
    (
        "11. Model flexibility and privacy",
        [],
        [
            "Speech-to-text and emotional-expression models can run locally, without sending audio to an external service, or use a customer’s chosen AI provider. The customer can configure the model, API key, endpoint and connection method in one place, with keys stored on the server. Models can be switched without restarting the system.",
            "A shared usage limit manages external model requests. If the limit is reached, requests wait or fall back to the local models; a rejected request is not automatically retried. If a model is unavailable, the system continues with the measurements it can calculate independently and reports reduced coverage. The same measurement and scoring formulas apply regardless of provider, although model outputs may differ.",
            "The privacy design keeps audio in memory during assessment and discards it after processing, retaining the derived measurements rather than the original recording.",
            "The central contribution is a measurement system that compares each person with their own history, accounts for uncertainty and recording quality, explains its results and knows when there is not enough evidence to provide an assessment.",
        ],
    ),
]

TASK_ROWS = [
    ("1. Hold a vowel sound", "Voice quality and steadiness without the influence of words."),
    ("2. Read a short passage", "Normal speech rate, rhythm and tone; the session’s reference."),
    ("3. Read the passage twice as loudly", "Response to vocal effort and how the microphone handles it."),
    ("4. Speak at a steady pace", "Ability to follow an easy rhythm."),
    ("5. Speak at a quicker pace", "Ability to maintain a moderately faster rhythm."),
    ("6. Speak at a fast pace", "Performance near the expected speed limit."),
    ("7. Speak at the fastest guided pace", "The point at which keeping up becomes difficult."),
    ("8. Repeat syllables as fast as possible", "Maximum speaking rate and consistency without a metronome."),
    ("9. Continue at a self-selected pace", "Ability to maintain timing without a guiding beat."),
    ("10. Read the original passage again", "Consistency of the recording and changes after vocal effort."),
]


def set_cell_margins(cell, top=90, bottom=90, left=120, right=120):
    tcPr = cell._tc.get_or_add_tcPr()
    mar = OxmlElement("w:tcMar")
    for name, value in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        node = OxmlElement(f"w:{name}")
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")
        mar.append(node)
    tcPr.append(mar)


def shade(cell, fill="F2F2F2"):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def set_borders(table, color="BFBFBF", size=4):
    tblPr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        node = OxmlElement(f"w:{edge}")
        node.set(qn("w:val"), "single")
        node.set(qn("w:sz"), str(size))
        node.set(qn("w:space"), "0")
        node.set(qn("w:color"), color)
        borders.append(node)
    tblPr.append(borders)


def repeat_header(row):
    trPr = row._tr.get_or_add_trPr()
    header = OxmlElement("w:tblHeader")
    header.set(qn("w:val"), "true")
    trPr.append(header)


def build(out=OUT):
    doc = Document()

    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(1.9)
    section.bottom_margin = Cm(1.9)
    section.left_margin = Cm(2.1)
    section.right_margin = Cm(2.1)

    normal = doc.styles["Normal"]
    normal.font.name = BODY_FONT
    normal.font.size = Pt(BODY_SIZE)
    normal.font.color.rgb = RGBColor(0x1A, 0x1A, 0x1A)
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.0
    rpr = normal.element.get_or_add_rPr()
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = OxmlElement("w:rFonts")
        rpr.append(fonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs"):
        fonts.set(qn(attr), BODY_FONT)

    title = doc.add_paragraph()
    title.paragraph_format.space_before = Pt(0)
    title.paragraph_format.space_after = Pt(4)
    title_run = title.add_run(TITLE)
    title_run.font.size = Pt(TITLE_SIZE)
    title_run.font.bold = True
    title_run.font.name = BODY_FONT

    subtitle = doc.add_paragraph()
    subtitle.paragraph_format.space_after = Pt(16)
    sub_run = subtitle.add_run(SUBTITLE)
    sub_run.font.size = Pt(12)
    sub_run.font.color.rgb = RGBColor(0x59, 0x59, 0x59)

    for entry in SECTIONS:
        heading_text = entry[0]
        heading = doc.add_paragraph()
        heading.paragraph_format.space_before = Pt(11)
        heading.paragraph_format.space_after = Pt(3)
        heading.paragraph_format.keep_with_next = True
        run = heading.add_run(heading_text)
        run.font.size = Pt(HEAD_SIZE)
        run.font.bold = True
        run.font.name = BODY_FONT

        for text in entry[2]:
            p = doc.add_paragraph(text)
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT

        if len(entry) > 3 and entry[3] == "table":
            table = doc.add_table(rows=1, cols=2)
            table.alignment = WD_TABLE_ALIGNMENT.LEFT
            table.autofit = False
            set_borders(table)

            hdr = table.rows[0]
            repeat_header(hdr)
            for cell, label in zip(hdr.cells, ("Task", "What it measures")):
                cell.width = Cm(6.0) if label == "Task" else Cm(10.0)
                set_cell_margins(cell)
                shade(cell)
                para = cell.paragraphs[0]
                para.paragraph_format.space_after = Pt(0)
                para.paragraph_format.line_spacing = 1.0
                run = para.add_run(label)
                run.font.bold = True
                run.font.size = Pt(10)

            for name, shows in TASK_ROWS:
                row = table.add_row()
                for cell, text, width in ((row.cells[0], name, Cm(6.0)), (row.cells[1], shows, Cm(10.0))):
                    cell.width = width
                    set_cell_margins(cell)
                    para = cell.paragraphs[0]
                    para.paragraph_format.space_after = Pt(0)
                    para.paragraph_format.line_spacing = 1.0
                    run = para.add_run(text)
                    run.font.size = Pt(10.5)

            spacer = doc.add_paragraph()
            spacer.paragraph_format.space_after = Pt(0)
            spacer.paragraph_format.line_spacing = 0.6
            spacer.paragraph_format.space_before = Pt(0)

            for text in entry[4]:
                doc.add_paragraph(text)

    doc.core_properties.title = TITLE
    doc.core_properties.subject = SUBTITLE
    doc.save(OUT)
    print("wrote", OUT)


if __name__ == "__main__":
    build()
