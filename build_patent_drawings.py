"""
Build the patent-drawing sheets for the AI Mental Health Assessment
(voice-based fitness-for-shift) system.

Sheet format follows the Patents Rules 2003, rule 15:
  * A4 sheets, clear margin of at least 4 cm top and left, 3 cm bottom and right
  * applicant name in the left top corner, sheet number and total in the right
    top corner, signature block in the right bottom corner
  * figures numbered systematically; dimensions never marked
  * no descriptive matter except in the flow diagrams (the one-line figure
    caption is kept as the figure title, as in the agent's reference sheets)

Drawing grammar follows the agent's reference drawings: heavy framed blocks in
bold upper case, the reference numeral in parentheses on its own line, group
frames with the numeral beside the group title, lozenge decisions with YES/NO
tags, heavy shafts with large solid arrow heads, a serif caption beneath the
figure, and the agent block bottom right.

Run:  python build_patent_drawings.py
Out:  "AI Mental Health Assessment - Patent Drawings.pdf"
"""

from typing import NamedTuple

from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONT = "Arial"
FONT_B = "Arial-Bold"
try:
    pdfmetrics.registerFont(TTFont(FONT, "C:/Windows/Fonts/arial.ttf"))
    pdfmetrics.registerFont(TTFont(FONT_B, "C:/Windows/Fonts/arialbd.ttf"))
except Exception:  # non-Windows fallback
    FONT, FONT_B = "Helvetica", "Helvetica-Bold"

W, H = A4                       # 595.28 x 841.89 pt
CM = 72.0 / 2.54
ML = MT = 4.0 * CM              # 113.39
MR = MB = 3.0 * CM              # 85.04

X0 = ML
X1 = W - MR
DW = X1 - X0                    # 396.85
YTOP = H - MT - 9               # first baseline inside the top margin
BOT = 172.0                     # lowest y any drawing may reach

TOTAL = 8
TOP = 664.0                     # top of every figure's drawing area
CAPTION_Y = 152.0
APPLICANT = "BITS Pilani - Dubai Branch Campus"

OUT = "AI Mental Health Assessment - Patent Drawings.pdf"


class Rect(NamedTuple):
    left: float
    bottom: float
    right: float
    top: float

    @property
    def cx(self):
        return (self.left + self.right) / 2.0

    @property
    def cy(self):
        return (self.bottom + self.top) / 2.0

    @property
    def w(self):
        return self.right - self.left

    @property
    def h(self):
        return self.top - self.bottom


# --------------------------------------------------------------- primitives
def wrap(text, font, size, maxw):
    words = text.split()
    lines, cur = [], ""
    for word in words:
        trial = word if not cur else cur + " " + word
        if pdfmetrics.stringWidth(trial, font, size) <= maxw:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines or [""]


def _lines(spec, maxw):
    out = []
    for text, font, size in spec:
        for line in wrap(text, font, size, maxw):
            out.append((line, font, size))
    return out


def block(c, x, top, w, h, title, subs=(), num=None, tsize=7.6, ssize=6.1,
          dashed=False, lw=1.35):
    """Framed block: bold upper-case title, small bold sublines, numeral line."""
    y = top - h
    c.saveState()
    c.setLineWidth(lw)
    if dashed:
        c.setDash(5, 3)
    c.rect(x, y, w, h, stroke=1, fill=0)
    c.setDash()

    t_size, s_size = tsize, ssize
    maxw = w - 12
    while True:
        spec = [(title.upper(), FONT_B, t_size)]
        spec += [(s, FONT_B, s_size) for s in subs]
        if num is not None:
            spec.append(("(%s)" % num, FONT_B, t_size - 0.9))
        built = _lines(spec, maxw)
        total = sum(sz * 1.2 for _, _, sz in built)
        if total <= h - 4 or t_size <= 5.2:
            break
        t_size -= 0.2
        s_size = max(4.8, s_size - 0.2)

    cur = y + (h + total) / 2.0
    for line, font, size in built:
        cur -= size * 1.2
        c.setFont(font, size)
        c.drawCentredString(x + w / 2, cur + size * 0.26, line)
    c.restoreState()
    return Rect(x, y, x + w, top)


def group(c, x, top, w, h, title, num=None, lw=1.6):
    """Grouping frame; the title sits inside the top edge so that an incoming
    arrow can meet the border cleanly."""
    y = top - h
    c.saveState()
    c.setLineWidth(lw)
    c.rect(x, y, w, h, stroke=1, fill=0)
    label = title.upper() + ("  (%s)" % num if num else "")
    size = 7.8
    while pdfmetrics.stringWidth(label, FONT_B, size) > w - 24 and size > 5.6:
        size -= 0.2
    c.setFont(FONT_B, size)
    c.drawCentredString(x + w / 2, top - 10.0, label)
    c.restoreState()
    return Rect(x, y, x + w, top)


def diamond(c, cx, top, w, h, title, num=None, size=7.2):
    cy = top - h / 2.0
    p = c.beginPath()
    p.moveTo(cx, top)
    p.lineTo(cx + w / 2, cy)
    p.lineTo(cx, top - h)
    p.lineTo(cx - w / 2, cy)
    p.close()
    c.saveState()
    c.setLineWidth(1.35)
    c.drawPath(p, stroke=1, fill=0)

    spec = [(title.upper(), FONT_B, size)]
    if num is not None:
        spec.append(("(%s)" % num, FONT_B, size - 0.8))
    built = _lines(spec, w * 0.54)
    total = sum(sz * 1.2 for _, _, sz in built)
    cur = cy + total / 2.0
    for line, font, s in built:
        cur -= s * 1.2
        c.setFont(font, s)
        c.drawCentredString(cx, cur + s * 0.26, line)
    c.restoreState()
    return Rect(cx - w / 2, top - h, cx + w / 2, top)


def arrow(c, pts, dashed=False, lw=1.7, head=9.0):
    c.saveState()
    c.setLineWidth(lw)
    c.setLineJoin(1)
    c.setLineCap(1)
    if dashed:
        c.setDash(5, 3)
    p = c.beginPath()
    p.moveTo(*pts[0])
    for q in pts[1:]:
        p.lineTo(*q)
    c.drawPath(p, stroke=1, fill=0)
    c.setDash()

    (x0, y0), (x1, y1) = pts[-2], pts[-1]
    dx, dy = x1 - x0, y1 - y0
    d = (dx * dx + dy * dy) ** 0.5 or 1.0
    hl = min(head, max(3.5, d * 0.7))
    half = hl * 0.42
    ux, uy = dx / d, dy / d
    bx, by = x1 - ux * hl, y1 - uy * hl
    tri = c.beginPath()
    tri.moveTo(x1, y1)
    tri.lineTo(bx + uy * half, by - ux * half)
    tri.lineTo(bx - uy * half, by + ux * half)
    tri.close()
    c.setFillColorRGB(0, 0, 0)
    c.drawPath(tri, stroke=0, fill=1)
    c.restoreState()


def down(c, a, b, dashed=False, head=9.0):
    """Vertical arrow from the bottom of a down to the top of b."""
    arrow(c, [(a.cx, a.bottom), (b.cx, b.top)], dashed=dashed, head=head)


def vgap(c, x, ytop, ybot, dashed=False, head=9.0):
    arrow(c, [(x, ytop), (x, ybot)], dashed=dashed, head=head)


def tag(c, x, y, text, size=6.4, rot=0):
    c.saveState()
    c.setFont(FONT_B, size)
    if rot:
        c.translate(x, y)
        c.rotate(rot)
        c.drawCentredString(0, 0, text)
    else:
        c.drawCentredString(x, y, text)
    c.restoreState()


def mtag(c, x, ytop, ybot, text):
    """Small branch label centred in the gap between two shapes."""
    tag(c, x, (ytop + ybot) / 2.0 - 2.0, text, size=5.7)


def agent_block(c):
    """Right bottom corner: draft signature line and the agent's designation."""
    c.saveState()
    c.setLineWidth(0.9)
    c.line(X1 - 150, 128, X1, 128)
    c.setFont("Times-Roman", 9.4)
    c.drawRightString(X1 - 6, 114, "Agent for the Applicant")
    c.drawRightString(X1 - 6, 102, "of ______________________________")
    c.restoreState()


class Frame:
    """Vertical stack helper. Raises if a box would cross the bottom margin."""

    def __init__(self, c, x, w, top, gap=12.0, fig=""):
        self.c, self.x, self.w, self.y, self.gap, self.fig = c, x, w, top, gap, fig

    def add(self, h, title, subs=(), num=None, **kw):
        if self.y - h < BOT:
            raise SystemExit("FIG %s overflows the page at '%s'" % (self.fig, title))
        b = block(self.c, self.x, self.y, self.w, h, title, subs, num, **kw)
        self.y -= h + self.gap
        return b

    def row(self, h, specs, gap=13.0, inset=0.0):
        """specs: list of (title, subs, num, kwargs). Lays them out side by side."""
        n = len(specs)
        avail = self.w - inset * 2 - gap * (n - 1)
        w = avail / n
        out = []
        for i, (title, subs, num, kw) in enumerate(specs):
            x = self.x + inset + i * (w + gap)
            out.append(block(self.c, x, self.y, w, h, title, subs, num, **kw))
        self.y -= h + self.gap
        return out


class Sheet:
    def __init__(self, c, n, caption):
        self.c, self.n = c, n
        self.header()
        self.caption(caption)

    def header(self):
        c = self.c
        c.setFont(FONT_B, 9.0)
        c.drawString(X0, YTOP, "INDIAN PATENT APPLICATION NO. ______________")
        c.drawString(X0, YTOP - 12, APPLICANT.upper())
        c.drawRightString(X1, YTOP, "Sheet %d" % self.n)
        c.drawRightString(X1, YTOP - 12, "Total Sheets %d" % TOTAL)
        c.setFont(FONT_B, 14.5)
        c.drawString(X0, YTOP - 44, "FIG. %d" % self.n)

    def caption(self, text):
        c = self.c
        c.setFont("Times-Roman", 9.4)
        y = CAPTION_Y
        for line in wrap(text, "Times-Roman", 9.4, DW - 34):
            c.drawString(X0 + 34, y, line)
            y -= 11.6


# ================================================================== FIGURE 1
def fig1(c):
    Sheet(c, 1, "FIG. 1 is a block diagram illustrating the architecture of the voice-based "
                "shift-readiness assessment system.")

    wx = (DW - 13) / 2.0
    f = Frame(c, X0, DW, TOP, gap=13, fig=1)

    b100 = f.add(38, "Communication device", ["microphone, speaker and display"], 100)
    b101 = f.add(42, "Browser capture module",
                  ["PCM16 at 16 kHz; enhancement and gain control off"], 101)

    row_top = f.y
    b102 = block(c, X0, row_top, wx, 54, "PROTOCOL RUNNER",
                 ["ten-task check-in: cue, count-in, metronome, quality meter"], 102)
    b103 = block(c, X0 + wx + 13, row_top, wx, 54, "CONVERSATION RUNNER",
                 ["spoken check-in: one live session supplies the instruments"], 103)
    f.y = row_top - 54 - 13

    # engine group
    gtop = f.y
    gh = 22 + 3 * 54 + 2 * 11 + 8
    gw = DW
    gx = X0
    bw = (gw - 24 - 13) / 2.0
    bx1 = gx + 12
    bx2 = gx + 12 + bw + 13
    r1 = gtop - 22
    r2 = r1 - 54 - 11
    r3 = r2 - 54 - 11
    e = []
    e.append(block(c, bx1, r1, bw, 54, "Task recorder",
                   ["frame gate, fixed window, take acceptance"], 105))
    e.append(block(c, bx2, r1, bw, 54, "Task-gated analysis",
                   ["measurement set and instruments by task kind"], 106))
    e.append(block(c, bx1, r2, bw, 54, "Merge and correction",
                   ["weighted median; level and pitch corrected"], 107))
    e.append(block(c, bx2, r2, bw, 54, "Baseline and reliability",
                   ["median, spread, standard error, detectable change"], 108))
    e.append(block(c, bx1, r3, bw, 54, "Scoring and verdict",
                   ["ratios, dimensions, fusion, gate, tier"], 109))
    e.append(block(c, bx2, r3, bw, 54, "Research layers",
                   ["capacity, joint pattern, next-recording plan"], 110))
    g = group(c, gx, gtop, gw, gh, "Assessment engine", 104)
    f.y = g.bottom - 15

    b111 = block(c, X0, f.y, wx, 64, "Model provider",
                 ["in-process by default; cloud is optional",
                  "three cloud calls per rolling minute"],
                 111, dashed=True)
    b112 = block(c, X0 + wx + 13, f.y, wx, 64, "Verdict record and local store",
                 ["score, tier, confidence, coverage, findings and flags",
                  "derived numbers only, audio discarded"], 112)
    f.y -= 64

    down(c, b100, b101)
    # split from the capture module into the two runners
    rail = b101.bottom - 7
    for b in (b102, b103):
        arrow(c, [(DW / 2 + X0, b101.bottom), (DW / 2 + X0, rail),
                  (b.cx, rail), (b.cx, b.top)])
    vgap(c, b102.cx, b102.bottom, g.top)
    vgap(c, b103.cx, b103.bottom, g.top)
    # provider feeds the engine
    vgap(c, b111.cx, b111.top, g.bottom, dashed=True)
    # engine issues the record
    vgap(c, b112.cx, g.bottom, b112.top)
    agent_block(c)


# ================================================================== FIGURE 2
def fig2(c):
    Sheet(c, 2, "FIG. 2 is a flowchart illustrating the structured check-in, the acceptance "
                "decision taken for every take, and the session evidence gate.")

    sx, sw = 250.0, 230.0               # spine column 250 .. 480
    bcx, bw = 365.0, 214.0              # decision lozenges
    brx, brw = 130.0, 105.0             # side branch column 130 .. 235
    lane = 121.0                        # retry lane, left of the branch column
    gut = 490.0                         # next-task lane, right of the spine

    f = Frame(c, sx, sw, TOP, gap=13, fig=2)
    b200 = f.add(46, "Load the personal baseline and open the session",
                 ["median, spread, error and detectable change, or population bands"], 200)
    b201 = f.add(46, "Speak the instruction and hold the preparation window",
                 ["four seconds, six when the task is paced; nothing recorded"], 201)
    b202 = f.add(44, "Record and segment the take",
                 ["fixed window when paced; energy and silence rule otherwise"], 202)
    b203 = f.add(44, "Analyse the take with the gated measure set",
                 ["task kind selects the measures, as in FIG. 3"], 203)

    d204t = f.y
    d204 = diamond(c, bcx, d204t, bw, 64,
                   "Take accepted? speech at least the minimum and quality at least 0.35", 204)
    f.y = d204t - 64 - 13

    d205t = f.y
    d205 = diamond(c, bcx, d205t, bw, 52, "Every task attempted?", 205)
    f.y = d205t - 52 - 13

    d206t = f.y
    d206 = diamond(c, bcx, d206t, bw, 50, "Session gate satisfied?", 206)
    f.y = d206t - 50 - 13

    b207 = f.add(46, "Assemble and issue the verdict record",
                 ["score null when the gate fails"], 207)

    b208 = block(c, brx, d204.cy + 28, brw, 56, "Take kept as rejected evidence",
                 ["reasons stored; retry or skip"], 208)
    b209 = block(c, brx, d206.cy + 30, brw, 60, "Insufficient evidence",
                 ["score null; six tasks, 25 s, coverage 0.45 and a stable repeat are required"], 209)

    for a, b in ((b200, b201), (b201, b202), (b202, b203)):
        down(c, a, b)
    vgap(c, bcx, b203.bottom, d204.top)
    vgap(c, bcx, d204.bottom, d205.top)
    vgap(c, bcx, d205.bottom, d206.top)
    vgap(c, bcx, d206.bottom, b207.top)
    tag(c, bcx + 14, (d204.bottom + d205.top) / 2 - 2, "YES")
    tag(c, bcx + 14, (d205.bottom + d206.top) / 2 - 2, "YES")

    # rejection out to the left
    arrow(c, [(bcx - bw / 2, d204.cy), (b208.right, d204.cy)])
    tag(c, b208.right + 11, d204.cy + 7, "NO")
    # retry: back to the record step along the outer lane
    arrow(c, [(b208.left, d204.cy), (lane, d204.cy), (lane, b202.cy + 9), (b202.left, b202.cy + 9)])
    tag(c, lane + 6, b203.cy + 24, "RETRY", rot=90)
    # next task: back to the record step along the right lane
    arrow(c, [(bcx + bw / 2, d205.cy), (gut, d205.cy), (gut, b202.cy - 9), (b202.right, b202.cy - 9)])
    tag(c, gut + 9, d205.cy + 7, "NO")

    # gate failure
    arrow(c, [(bcx - bw / 2, d206.cy), (b209.right, d206.cy)])
    tag(c, b209.right + 11, d206.cy + 7, "NO")
    agent_block(c)


# ================================================================== FIGURE 3
def fig3(c):
    Sheet(c, 3, "FIG. 3 is a block diagram illustrating the task-gated measurement pipeline that "
                "turns captured speech into a corrected feature set.")

    f = Frame(c, X0, DW, TOP, gap=13, fig=3)
    b302 = f.add(36, "Audio frames", ["25 ms analysis frames, 10 ms hop, 16 kHz"], 300)
    b303 = f.add(40, "Adaptive voice-activity detection",
                 ["adaptive floor, spectral flatness, zero crossings, hysteresis"], 301)
    b304 = f.add(40, "Frame-level feature extraction",
                 ["pitch and periodicity, spectral shape, energy, pause structure"], 302)

    d305t = f.y
    d305 = diamond(c, X0 + DW / 2, d305t, 230, 50, "Task kind?", 303)
    f.y = d305t - 50 - 20

    row_top = f.y
    branch_w = (DW - 24) / 3.0
    bx = [X0, X0 + branch_w + 12, X0 + 2 * (branch_w + 12)]
    b306 = block(c, bx[0], row_top, branch_w, 48, "Held vowel",
                 ["cycle perturbation behind a harmonicity gate, cepstral prominence"], 304)
    b307 = block(c, bx[1], row_top, branch_w, 48, "Paced and maximal",
                 ["burst onsets, intervals, synchrony, repetition rate"], 305)
    b308 = block(c, bx[2], row_top, branch_w, 48, "Connected speech",
                 ["timing and pauses, modulation, coordination, instruments"], 306)
    f.y = row_top - 48 - 14

    # measurement catalogue
    gtop = f.y
    gh = 22 + 3 * 32 + 2 * 7 + 8
    bw = (DW - 24 - 13) / 2.0
    c1, c2 = X0 + 12, X0 + 12 + bw + 13
    names = [
        (c1, "Voice quality", "jitter, shimmer, harmonicity, cepstral prominence", 307),
        (c2, "Prosody", "pitch level, range, variability", 308),
        (c1, "Pacing", "speech and articulation rate, pauses", 309),
        (c2, "Articulation", "repetition rate, regularity, coordination", 310),
        (c1, "Loudness and energy", "level, dynamic range, phonation", 311),
        (c2, "Recording quality", "signal-to-noise ratio, clipping, usable fraction", 312),
    ]
    cat = []
    for i, (x, title, sub, num) in enumerate(names):
        r = i // 2
        cat.append(block(c, x, gtop - 22 - r * (32 + 7), bw, 32, title, [sub], num))
    g = group(c, X0, gtop, DW, gh, "Measurement catalogue", None)
    f.y = g.bottom - 14

    row_top = f.y
    b315, b316, b317 = block(c, X0, row_top, branch_w, 46, "Merge across tasks",
                             ["weighted median by speech and quality"], 313), None, None
    b316 = block(c, bx[1], row_top, branch_w, 46, "Correct for noise",
                 ["level and pitch against the floor"], 314)
    b317 = block(c, bx[2], row_top, branch_w, 46, "Corrected feature set",
                 ["measured and inferred tagged"], 315)
    f.y = row_top - 46

    down(c, b302, b303)
    down(c, b303, b304)
    vgap(c, b304.cx, b304.bottom, d305.top)
    rail = d305.bottom - 10
    for b in (b306, b307, b308):
        arrow(c, [(d305.cx, d305.bottom), (d305.cx, rail), (b.cx, rail), (b.cx, b.top)])
    for b in (b306, b307, b308):
        vgap(c, b.cx, b.bottom, g.top)
    vgap(c, b315.cx, g.bottom, b315.top)
    arrow(c, [(b315.right, b315.cy), (b316.left, b316.cy)])
    arrow(c, [(b316.right, b316.cy), (b317.left, b317.cy)])
    agent_block(c)


# ================================================================== FIGURE 4
def fig4(c):
    Sheet(c, 4, "FIG. 4 is a block diagram illustrating the personal-baseline reliability model and "
                "the derivation of a readiness verdict from reliability-weighted evidence.")

    f = Frame(c, X0, DW, TOP, gap=12, fig=4)
    mid = X0 + DW / 2.0

    # 400 personal baseline
    gtop = f.y
    bh, gh = 52, 24 + 52 + 10
    bw = (DW - 24 - 22) / 3.0
    xs = [X0 + 12 + i * (bw + 11) for i in range(3)]
    r1 = gtop - 24
    block(c, xs[0], r1, bw, bh, "Robust location",
          ["median and spread; spread never below the error"], 401)
    block(c, xs[1], r1, bw, bh, "Error hierarchy",
          ["replicate, then between sessions, then prior"], 402)
    block(c, xs[2], r1, bw, bh, "Detectable change",
          ["1.96 x root two x error; reliability weight"], 403)
    g1 = group(c, X0, gtop, DW, gh, "Personal baseline", 400)
    f.y = g1.bottom - 12

    # 404 measurement ratio
    gtop = f.y
    bh, gh = 50, 24 + 50 + 10
    bw = (DW - 24 - 13) / 2.0
    block(c, X0 + 12, gtop - 24, bw, bh, "Personal basis",
          ["own spread; a change inside the band scores as unchanged"], 405)
    block(c, X0 + 12 + bw + 13, gtop - 24, bw, bh, "Population basis",
          ["reference band only, capped below full marks and labelled"], 406)
    g2 = group(c, X0, gtop, DW, gh, "Measurement ratio", 404)
    f.y = g2.bottom - 12

    # 407 five dimensions
    gtop = f.y
    bh, gh = 48, 24 + 48 + 10
    bw = (DW - 24 - 32) / 5.0
    dims = [("Pacing", "0.24", 408), ("Stability", "0.22", 409), ("Activation", "0.20", 410),
            ("Prosody", "0.18", 411), ("Affect", "0.16", 412)]
    for i, (name, wt, num) in enumerate(dims):
        block(c, X0 + 12 + i * (bw + 8), gtop - 24, bw, bh, name, ["weight " + wt], num, tsize=6.9)
    g3 = group(c, X0, gtop, DW, gh, "Five dimensions, reliability weighted", 407)
    f.y = g3.bottom - 12

    # 413 fusion
    gtop = f.y
    bh, gh = 46, 24 + 46 + 10
    block(c, X0 + 12, gtop - 24, (DW - 24 - 13) / 2.0, bh, "Session fusion",
          ["weight times coverage"], 414)
    block(c, X0 + 12 + (DW - 24 - 13) / 2.0 + 13, gtop - 24, (DW - 24 - 13) / 2.0, bh,
          "Error propagation", ["an interval spanning two tiers is flagged"], 415)
    g4 = group(c, X0, gtop, DW, gh, "Fusion and uncertainty", 413)
    f.y = g4.bottom - 12

    half = (DW - 13) / 2.0
    row_top = f.y
    b416 = block(c, X0, row_top, DW, 46, "Evidence gate",
                 ["six tasks, 25 s of speech, coverage 0.45, repeat check"], 416)
    f.y = row_top - 46 - 12

    row_top = f.y
    b417 = block(c, X0, row_top, half, 48, "Insufficient evidence",
                 ["score null; missing items named"], 417)
    b418 = block(c, X0 + half + 13, row_top, half, 48, "Tier, confidence, findings",
                 ["cleared, advisory, review; observed kept apart"], 418)

    vgap(c, mid, g1.bottom, g2.top)
    vgap(c, mid, g2.bottom, g3.top)
    vgap(c, mid, g3.bottom, g4.top)
    vgap(c, mid, g4.bottom, b416.top)
    arrow(c, [(mid - 34, b416.bottom), (mid - 34, b416.bottom - 12),
              (b417.cx, b416.bottom - 12), (b417.cx, b417.top)])
    tag(c, mid - 26, b416.bottom - 5, "NO")
    arrow(c, [(mid + 34, b416.bottom), (mid + 34, b416.bottom - 12),
              (b418.cx, b416.bottom - 12), (b418.cx, b418.top)])
    tag(c, mid + 26, b416.bottom - 5, "YES")
    agent_block(c)


# ================================================================== FIGURE 5
def fig5(c):
    Sheet(c, 5, "FIG. 5 is a block diagram illustrating the extraction of a rate-tolerance "
                "threshold and a capacity reserve from a paced demand ladder.")

    bw = (DW - 24) / 3.0
    xs = [X0, X0 + bw + 12, X0 + 2 * (bw + 12)]

    fa = Frame(c, xs[0], bw, TOP, gap=10, fig=5)
    fb = Frame(c, xs[1], bw, TOP, gap=10, fig=5)
    fc = Frame(c, xs[2], bw, TOP, gap=10, fig=5)

    b500 = fa.add(50, "Paced demand ladder",
                  ["four steps at 4.0, 4.8, 5.6 and 6.4 syllables per second"], 500)
    b501 = fa.add(46, "Burst onset detection", ["band-limited envelope, rise and gap rules"], 501)
    b502 = fa.add(46, "Sequential beat matching", ["matched to the intended beat"], 502)
    b503 = fa.add(46, "Step outcome",
                  ["rate, kept fraction, synchrony spread, drift"], 503)
    b504 = fa.add(46, "Tolerance curve fit", ["logistic fit, ridge stabilised"], 504)
    b505 = fa.add(52, "Rate tolerance and interval",
                  ["censoring, flat-curve fallback, resolution stated"], 505)

    b506 = fb.add(50, "All-out bout", ["ten seconds, no clicks, maximal rate"], 506)
    b507 = fb.add(46, "Peak rate and accuracy", ["robust central band of intervals"], 507)
    b508 = fb.add(42, "Reserve", ["peak divided by the tolerance"], 508)
    b509 = fb.add(46, "Unpaced continuation", ["twelve seconds at the driver's own tempo"], 509)
    b510 = fb.add(50, "Timing split",
                  ["clock and motor variance, rejected on positive lag"], 510)
    b511 = fb.add(46, "Within-bout drift", ["slope across quarters, exploratory"], 511)

    b512 = fc.add(56, "Loudness response probe",
                  ["twice as loud against the anchor, plausibility band"], 512)
    b513 = fc.add(52, "Load response",
                  ["same sentence after the effort, not scored"], 513)
    b514 = fc.add(52, "Evidence tag per quantity",
                  ["task-defined, published, model-based or exploratory"], 514)

    for a, b in ((b500, b501), (b501, b502), (b502, b503), (b503, b504), (b504, b505)):
        down(c, a, b)
    for a, b in ((b506, b507), (b507, b508), (b508, b509), (b509, b510), (b510, b511)):
        down(c, a, b)
    for a, b in ((b512, b513), (b513, b514)):
        down(c, a, b)

    b515 = block(c, X0, 214, DW, 44, "Capacity block, shipped with its evidence tags",
                 ["no composite capacity index is formed"], 515)

    for b in (b505, b511, b514):
        vgap(c, b.cx, b.bottom, b515.top)
    agent_block(c)


# ================================================================== FIGURE 6
def fig6(c):
    Sheet(c, 6, "FIG. 6 is a block diagram illustrating the conversational check-in, in which one "
                "live speech session both interviews the driver and supplies the instruments.")

    half = (DW - 13) / 2.0
    lx, rx = X0, X0 + half + 13

    f = Frame(c, lx, half, TOP, gap=10, fig=6)
    b600 = f.add(40, "Driver audio", ["100 ms chunks, browser processing off"], 600)
    b601 = f.add(46, "One live session", ["spans the conversation; automatic turn detection"], 601)
    b602 = f.add(44, "Per-turn analysis", ["the gated pipeline of FIG. 3"], 602)
    b603 = f.add(44, "Audit stamp per turn",
                 ["seconds, words, pitch, level, pauses, onset"], 603)

    g = Frame(c, rx, half, TOP, gap=10, fig=6)
    b604 = g.add(44, "Model asks the next question",
                 ["from the answer just given; no question list"], 604)
    b605 = g.add(40, "Agent speech and captions", ["the question, spoken and captioned"], 605)
    b606 = g.add(44, "Turn ended by model detector",
                 ["or the silence rule in the fallback"], 606)
    b607 = g.add(44, "Slice the session log", ["transcript and affect for that turn"], 607)
    b608 = g.add(50, "Congruence per turn",
                 ["words against pitch range, pauses, activation, latency"], 608)

    gutter = lx + half + 9.0
    down(c, b600, b601)
    down(c, b601, b602)
    down(c, b602, b603)
    down(c, b604, b605)
    down(c, b605, b606)
    down(c, b606, b607)
    down(c, b607, b608)
    # the session puts the question to the driver
    arrow(c, [(b601.right, b601.cy), (gutter, b601.cy), (gutter, b604.cy), (b604.left, b604.cy)])
    # the sensed turn is sliced into the per-turn analysis as well
    arrow(c, [(b607.left, b607.cy), (gutter, b607.cy), (gutter, b602.cy), (b602.right, b602.cy)])

    # the three session-level reports, gathered from the measured turns
    row1 = min(b603.bottom, b608.bottom) - 24
    rail = row1 + 13
    bw = (DW - 26) / 3.0
    x1 = X0
    x2 = X0 + bw + 13
    x3 = X0 + 2 * (bw + 13)
    b609 = block(c, x1, row1, bw, 58, "Congruence consensus",
                 ["counts and a dominant state"], 609)
    b610 = block(c, x2, row1, bw, 58, "Signature agreement",
                 ["three of six markers beyond their own change"], 610)
    b611 = block(c, x3, row1, bw, 58, "Conversation gate",
                 ["four turns, 45 s of speech, coverage 0.40"], 611)

    c.saveState()
    c.setLineWidth(1.7)
    p = c.beginPath()
    p.moveTo(b603.cx, b603.bottom)
    p.lineTo(b603.cx, rail)
    p.lineTo(b608.cx, rail)
    p.lineTo(b608.cx, b608.bottom)
    c.drawPath(p, stroke=1, fill=0)
    c.restoreState()
    for b in (b609, b610, b611):
        vgap(c, b.cx, rail, b.top)

    row2 = row1 - 58 - 12
    b612 = block(c, x1, row2, half, 52, "Two tier caps, score unchanged",
                 ["masking holds at advisory; hesitation raises to review"], 612)
    row3 = row2 - 52 - 14
    b613 = block(c, X0, row3, DW, 42, "Verdict record",
                 ["score unchanged by both caps; capacity and repeat reported unavailable"], 613)
    vgap(c, b609.cx, b609.bottom, b612.top)
    vgap(c, b612.cx, b612.bottom, b613.top)
    vgap(c, b611.cx, b611.bottom, b613.top)
    agent_block(c)


# ================================================================== FIGURE 7
def fig7(c):
    Sheet(c, 7, "FIG. 7 is a flowchart illustrating the joint personal-deviation test and the "
                "order in which a joint pattern is decided.")

    sx, sw = 160.0, 215.0
    cx, dw_ = sx + sw / 2.0, sw - 6
    lx, lw = 388.0, X1 - 388.0
    lane = 148.0

    f = Frame(c, sx, sw, TOP, gap=7, fig=7)
    b700 = f.add(36, "Oriented measurements to five dimensions",
                 ["direction-aligned z, averaged within dimension"], 700)
    b701 = f.add(40, "Shrunk correlation and joint distance",
                 ["more shrinkage when sessions are few"], 701)
    b702 = f.add(36, "Threshold from leave-one-out scores",
                 ["percentile when sessions allow, otherwise the largest"], 702)

    d703t = f.y
    d703 = diamond(c, cx, d703t, dw_, 46, "Contested dimension?", 703)
    f.y = d703t - 46 - 7
    d705t = f.y
    d705 = diamond(c, cx, d705t, dw_, 46, "Within the joint threshold?", 705)
    f.y = d705t - 46 - 7
    d706t = f.y
    d706 = diamond(c, cx, d706t, dw_, 46, "Conjunction, and every z below 1.96?", 706)
    f.y = d706t - 46

    b708 = block(c, sx, f.y - 6, sw, 36, "Within range", ["normal joint range"], 708)
    f.y = b708.bottom - 22
    d709t = f.y
    d709 = diamond(c, cx, d709t, dw_, 48, "Off-manifold share exceeded, two dimensions opposed?", 709)
    f.y = d709t - 48 - 7
    d711t = f.y
    d711 = diamond(c, cx, d711t, dw_, 46, "Any z at least 1.96?", 711)
    f.y = d711t - 46

    b713 = block(c, sx, f.y - 6, sw, 38, "Sub-threshold joint", ["plain, jointly unusual"], 713)

    l1 = block(c, lx, d703.cy + 20, lw, 40, "Discordant", ["within-dimension conflict"], 704)
    l2 = block(c, lx, d706.cy + 20, lw, 40, "Distributed shift", ["whole dimension moved"], 707)
    l4 = block(c, lx, d709.cy + 20, lw, 40, "Off manifold", ["unseen combination"], 710)
    l5 = block(c, lx, d711.cy + 20, lw, 40, "Joint shift", ["outside, and one moved"], 712)

    down(c, b700, b701)
    down(c, b701, b702)
    vgap(c, cx, b702.bottom, d703.top)
    vgap(c, cx, d703.bottom, d705.top)
    vgap(c, cx, d705.bottom, d706.top)
    vgap(c, cx, d706.bottom, b708.top)

    vgap(c, cx, d709.bottom, d711.top)
    vgap(c, cx, d711.bottom, b713.top)

    arrow(c, [(cx + dw_ / 2, d703.cy), (l1.left, d703.cy)])
    tag(c, cx + dw_ / 2 + 9, d703.cy + 6, "YES")
    tag(c, cx + 26, d703.bottom - 3.2, "NO", size=5.7)

    tag(c, cx + 34, d705.bottom - 2.6, "YES", size=5.7)
    arrow(c, [(cx + dw_ / 2, d706.cy), (l2.left, d706.cy)])
    tag(c, cx + dw_ / 2 + 9, d706.cy + 6, "YES")
    mtag(c, cx + 15, d706.bottom, b708.top, "NO")

    arrow(c, [(cx + dw_ / 2, d709.cy), (l4.left, d709.cy)])
    tag(c, cx + dw_ / 2 + 9, d709.cy + 6, "YES")
    tag(c, cx + 26, d709.bottom - 3.2, "NO", size=5.7)

    arrow(c, [(cx + dw_ / 2, d711.cy), (l5.left, d711.cy)])
    tag(c, cx + dw_ / 2 + 9, d711.cy + 6, "YES")
    mtag(c, cx + 15, d711.bottom, b713.top, "NO")

    # the joint threshold's NO path bypasses the conjunction test
    arrow(c, [(cx - dw_ / 2, d705.cy), (lane, d705.cy), (lane, d709.cy), (cx - dw_ / 2, d709.cy)])
    tag(c, lane - 7, d705.cy, "NO", rot=90)
    agent_block(c)


# ================================================================== FIGURE 8
def fig8(c):
    Sheet(c, 8, "FIG. 8 is a block diagram illustrating the advisory planner that ranks the next "
                "recording by the tier uncertainty it is expected to remove.")

    w = 300.0
    x = X0 + (DW - w) / 2.0
    f = Frame(c, x, w, TOP, gap=14, fig=8)

    b800 = f.add(48, "Current score and posterior variance",
                 ["per measurement, in z units"], 800)
    b801 = f.add(48, "Score gradient per spread",
                 ["numeric, from the real fusion function"], 801)
    b802 = f.add(52, "Predicted posterior per task",
                 ["noise multiplier by task kind, doubled for repeats"], 802)
    b803 = f.add(52, "Tier entropy and soft abstention",
                 ["probability of each tier; coverage ramp"], 803)
    b804 = f.add(48, "Utility per second",
                 ["expected reduction in entropy over the task cost"], 804)
    b805 = f.add(48, "Greedy rollout and stopping rule",
                 ["three selections; a minimum utility to stop"], 805)
    b806 = f.add(54, "Candidates ranked, plan and summary",
                 ["the fixed protocol still runs; the plan is advisory"], 806)

    for a, b in ((b800, b801), (b801, b802), (b802, b803), (b803, b804), (b804, b805), (b805, b806)):
        down(c, a, b)
    agent_block(c)


def main():
    c = canvas.Canvas(OUT, pagesize=A4)
    c.setTitle("AI Mental Health Assessment - Patent Drawings")
    c.setAuthor(APPLICANT)
    for fn in (fig1, fig2, fig3, fig4, fig5, fig6, fig7, fig8):
        fn(c)
        c.showPage()
    c.save()
    print("wrote", OUT)


if __name__ == "__main__":
    main()
