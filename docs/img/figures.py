"""Writes every SVG in docs/img from one definition.

    python docs/img/figures.py            rewrite the SVG files
    python docs/img/figures.py --check    exit 1 if a file on disk differs,
                                          or if the gates figure no longer
                                          shows what its sample prints

Each README figure exists in a light and a dark variant. Both come from the
same drawing function, so their geometry cannot drift: only the palette
changes. Standard library only. Coordinates are CSS pixels at README width
(880), and every color is a key of PALETTE.

social-preview.png is not written here. It is social-preview.svg rendered
1280 pixels wide by a separate tool.
"""

import subprocess
import sys
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAMPLES = HERE.parent.parent / "samples"

SANS = ("-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', "
        "Helvetica, Arial, sans-serif")
MONO = ("ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, "
        "'Liberation Mono', monospace")

# GitHub Primer colors, so a figure looks native on either page theme.
# Wires use three of them: accent for data, held for the hold path, muted
# for control and reporting.
PALETTE = {
    "dark": {"page": "#0d1117", "text": "#e6edf3", "muted": "#8b949e",
             "border": "#30363d", "panel": "#161b22", "accent": "#58a6ff",
             "ok": "#3fb950", "held": "#d29922", "problem": "#f85149"},
    "light": {"page": "#ffffff", "text": "#1f2328", "muted": "#656d76",
              "border": "#d0d7de", "panel": "#f6f8fa", "accent": "#0969da",
              "ok": "#1a7f37", "held": "#9a6700", "problem": "#d1242f"},
}
PAD = 14            # text never sits closer than this to its box edge


class Fig:
    """One SVG drawing. Transparent unless a background color is named."""

    def __init__(self, width, height, theme, background=None):
        self.width, self.height, self.pal = width, height, PALETTE[theme]
        self.parts = []
        if background:
            self.parts.append(f'<rect width="{width}" height="{height}" '
                              f'fill="{self.pal[background]}"/>')

    def box(self, x, y, w, h, stroke="border", fill="panel", weight=1):
        """Rounded rectangle, inset by half its stroke so the edge is crisp."""
        paint = self.pal[fill] if fill else "none"
        thick = "" if weight == 1 else f' stroke-width="{weight}"'
        self.parts.append(
            f'<rect x="{x + weight / 2:g}" y="{y + weight / 2:g}" '
            f'width="{w - weight:g}" height="{h - weight:g}" rx="6" '
            f'fill="{paint}" stroke="{self.pal[stroke]}"{thick}/>')

    def text(self, x, y, s, size=13, color="text", bold=False, mono=False,
             anchor="start"):
        """One line of text; y is the baseline."""
        attrs = f'x="{x}" y="{y}" fill="{self.pal[color]}"'
        if mono:                        # numbers and program output
            weight = "600 " if bold else ""
            attrs += (f' style="font:{weight}{size}px {MONO}" '
                      'xml:space="preserve"')
        else:
            attrs += f' font-size="{size}"'
            if bold:
                attrs += ' font-weight="600"'
        if anchor != "start":
            attrs += f' text-anchor="{anchor}"'
        self.parts.append(f"<text {attrs}>{escape(s, quote=False)}</text>")

    def lines(self, x, y, rows, step=18, **style):
        for i, row in enumerate(rows):
            self.text(x, y + i * step, row, **style)

    def card(self, x, y, w, h, title, rows, stroke="border", color="muted"):
        """A box with a 15px semibold title and 13px lines under it."""
        self.box(x, y, w, h, stroke=stroke)
        self.text(x + PAD, y + 27, title, size=15, bold=True)
        self.lines(x + PAD, y + 47, rows, color=color)

    def wire(self, *points, color="accent", head=True):
        """Orthogonal connector through the points, arrowhead at the end.

        A connector that turns a corner is passed as one call, so the
        corner is drawn as one mitred line.
        """
        paint = self.pal[color]
        (x0, y0), (x1, y1) = points[-2:]
        dx, dy = (x1 > x0) - (x1 < x0), (y1 > y0) - (y1 < y0)
        pts = list(points)
        if head:                        # stop the line at the head's base
            pts[-1] = (x1 - 6 * dx, y1 - 6 * dy)
        path = " ".join(f"{x:g},{y:g}" for x, y in pts)
        self.parts.append(f'<polyline points="{path}" fill="none" '
                          f'stroke="{paint}" stroke-width="1.5"/>')
        if head:
            bx, by = x1 - 7 * dx, y1 - 7 * dy
            tri = (f"{x1:g},{y1:g} {bx - 3.5 * dy:g},{by + 3.5 * dx:g} "
                   f"{bx + 3.5 * dy:g},{by - 3.5 * dx:g}")
            self.parts.append(f'<polygon points="{tri}" fill="{paint}"/>')

    def rule(self, x0, x1, y):
        self.parts.append(f'<line x1="{x0}" y1="{y + .5}" x2="{x1}" '
                          f'y2="{y + .5}" stroke="{self.pal["border"]}"/>')

    def svg(self, title):
        head = (f'<svg xmlns="http://www.w3.org/2000/svg" '
                f'viewBox="0 0 {self.width} {self.height}" '
                f'width="{self.width}" height="{self.height}" role="img" '
                f'style="font:13px {SANS}">')
        body = "\n".join(self.parts)
        return f"{head}\n<title>{escape(title)}</title>\n{body}\n</svg>\n"


# --------------------------------------------------------------------------- #
def pipeline(f):
    """The feeds, the five-stage cycle, the two systems of record, the hold."""
    # Left: one logistics platform read through two channels, and e-mail.
    # The three feeds join and enter the cycle at its frame, not at a stage.
    f.box(0, 0, 214, 176)
    f.text(PAD, 27, "Logistics platform", size=15, bold=True)
    channels = [("REST API", ["flight detection,", "manifest structure"]),
                ("Web interface", ["raw shipment rows,", "per-line weights"])]
    for i, (name, rows) in enumerate(channels):
        f.text(PAD, 53 + i * 66, name, bold=True)
        f.lines(PAD, 71 + i * 66, rows, color="muted")
        f.wire((214, 69 + i * 66), (238, 69 + i * 66), head=False)
    f.card(0, 188, 214, 82, "E-mail",
           ["vendor invoice PDFs,", "duties reports"])
    f.wire((214, 229), (238, 229), (238, 41), (262, 41))

    # Center: the cycle. One script, five stages, top to bottom.
    f.box(262, 0, 356, 351, stroke="muted", fill=None, weight=1.5)
    f.text(290, 27, "The cycle: one deterministic script", size=15, bold=True)
    f.text(290, 47, "each step a subprocess, output captured", color="muted")
    stages = [
        ("Detect", "new flights, more than one source"),
        ("Ingest", "manifests, vendor PDFs, weights"),
        ("Book", "six ledgers, live formulas"),
        ("Verify", "writes re-read against source"),
        ("Bill", "four gates, then the invoice"),
    ]
    for i, (name, what) in enumerate(stages):
        y = 62 + i * 52
        if i:
            f.wire((322, y - 14), (322, y))
        f.box(290, y, 300, 38)
        f.text(304, y + 24, name, size=15, bold=True)
        f.text(378, y + 24, what, color="muted")
    f.text(290, 335, "the same behavior when run by hand", color="muted")

    # Right: the scheduler only fires the script. Book writes the sheet,
    # Verify reads it back, Bill posts.
    f.card(666, 0, 214, 82, "OS scheduler",
           ["fires the script", "twice a day"])
    f.wire((666, 41), (618, 41), color="muted")
    f.card(666, 170, 214, 82, "Google Sheets",
           ["the company's books,", "six ledgers"])
    f.card(666, 269, 214, 82, "QuickBooks Online",
           ["client invoices e-mailed,", "vendor bills booked"])
    f.wire((590, 185), (666, 185))
    f.wire((666, 237), (590, 237))
    f.wire((590, 289), (666, 289))

    # Below: Verify and Bill can hold a flight. The hold is reported in the
    # same e-mail every run sends, whose subject line is one of three tiers.
    f.wire((290, 237), (276, 237), (276, 379), color="held")
    f.wire((290, 289), (276, 289), head=False, color="held")
    f.card(0, 379, 406, 106, "A check fails",
           ["the flight is held, nothing is sent,",
            "reported in the run's e-mail"],
           stroke="held", color="text")
    f.text(PAD, 462, "retried at the next cycle", color="muted")
    f.wire((406, 432), (436, 432), color="held")
    f.wire((527, 351), (527, 379), color="muted")
    f.box(436, 379, 444, 106)
    f.text(450, 406, "Subject line of the run's report e-mail", size=15,
           bold=True)
    tiers = [("[ok]", "ok", "clean run"),
             ("[CHECK: n items]", "text", "fine, but a person should look"),
             ("[N PROBLEMS]", "problem",
              "a step broke or money would be wrong")]
    for i, (tag, color, meaning) in enumerate(tiers):
        f.text(450, 431 + i * 19, tag, color=color, mono=True)
        f.text(590, 431 + i * 19, meaning, color="muted")


# What samples/verification_gate.py prints, line for line, with the note
# drawn beside each line. --check runs the sample and compares.
GATE_OUTPUT = [
    ("000-0000-0001: invoiced + sent", "ok", "all four gates passed"),
    ("HELD 000-0000-0002: no customer e-mail on file", "held",
     "stopped at gate 4"),
    ("HELD 000-0000-0003: verification failed: row 12: boxes 5 vs source 6",
     "held", "stopped at gate 1"),
    ("actually sent: ['000-0000-0001']", "muted",
     "only the clean flight reached send"),
]


def gates(f):
    """One flight, four gates in order, the fork, and the sample's output."""
    f.card(0, 0, 104, 82, "One flight", ["booked,", "ready to bill"])
    checks = [["rows re-verify", "against source"],
              ["every client and", "product resolved"],
              ["pre-send audit", "clean"],
              ["customer e-mail", "on file"]]
    for i, rows in enumerate(checks):
        x = 124 + i * 152
        f.wire((x - 20, 41), (x, 41), color="ok" if i else "muted")
        f.card(x, 0, 132, 82, f"Gate {i + 1}", rows, color="text")
        if i:
            f.wire((x + 66, 82), (x + 66, 141), head=False, color="held")
    f.wire((712, 41), (732, 41), color="ok")
    f.card(732, 0, 148, 82, "All four pass",
           ["invoice created", "and e-mailed"], stroke="ok", color="text")
    f.wire((190, 82), (190, 141), (732, 141), color="held")
    f.card(732, 100, 148, 82, "Any one fails",
           ["held, nothing sent", "retried next cycle"],
           stroke="held", color="text")

    f.box(0, 206, 880, 130)
    f.text(PAD, 231, "$ python samples/verification_gate.py", color="muted",
           mono=True)
    f.text(866, 231, "real output, fictional flights", color="muted",
           anchor="end")
    for i, (printed, color, note) in enumerate(GATE_OUTPUT):
        f.text(PAD, 257 + i * 21, printed, mono=True)
        f.text(600, 257 + i * 21, note, color=color)


# The worked example in samples/weight_reconstruction.py, per shipment line:
# (typed by supplier kg, cases, full-box equivalents, dimensional kg).
SHIPMENT = [(48.92, 9, 6.5, 54.10), (16.31, 3, 2.0, 18.02),
            (122.31, 15, 11.5, 131.40), (24.46, 3, 2.0, 31.50)]
LB_TO_KG = 0.453592
VALIDATION = [("Flight A", 166), ("Flight B", 102), ("Flight C", 202)]


def weights(f):
    """How the stored weight was corrupted, the rule, and the validation."""
    stored_kg = sum(typed * cases for typed, cases, _, _ in SHIPMENT)
    stored_lb = stored_kg / LB_TO_KG
    gross = int(sum(typed for typed, _, _, _ in SHIPMENT) + 0.5)
    chargeable = int(sum(dim for _, _, _, dim in SHIPMENT) + 0.5)
    cases_total = sum(cases for _, cases, _, _ in SHIPMENT)
    boxes = sum(eq for _, _, eq, _ in SHIPMENT)
    assert (round(stored_lb), round(stored_kg), gross, chargeable,
            cases_total, boxes) == (5285, 2397, 212, 235, 30, 22)

    f.box(0, 0, 568, 330)
    f.text(PAD, 27, "One shipment, as the logistics platform stores it",
           size=15, bold=True)
    f.lines(PAD, 47, [f"{boxes:g} full-box equivalents, packed in "
                      f"{cases_total} cases.",
                      "The supplier typed each line's total weight into a "
                      "per-unit field.",
                      "The logistics platform multiplied it by the case "
                      "count."],
            color="muted")
    for x, label in ((250, "typed by supplier (kg)"), (370, "cases"),
                     (554, "dimensional (kg)")):
        f.text(x, 113, label, color="muted", anchor="end")
    for i, (typed, cases, _, dim) in enumerate(SHIPMENT):
        y = 136 + i * 22
        f.text(PAD, y, f"line {i + 1}", color="muted")
        f.text(250, y, f"{typed:.2f}", size=14, mono=True, anchor="end")
        f.text(370, y, f"{cases}", size=14, mono=True, anchor="end")
        f.text(554, y, f"{dim:.2f}", size=14, mono=True, anchor="end")
    f.rule(PAD, 554, 215)
    results = [
        (f"{stored_lb:,.0f} lb", "problem",
         "stored by the logistics platform: typed × cases, summed "
         f"({stored_kg:,.0f} kg)"),
        (f"{gross} kg", "ok",
         "gross, reconstructed: the typed values, summed"),
        (f"{chargeable} kg", "ok",
         "chargeable, reconstructed: the dimensional values, summed"),
    ]
    for i, (value, color, how) in enumerate(results):
        f.text(100, 240 + i * 24, value, size=15, color=color, bold=True,
               mono=True, anchor="end")
        f.text(116, 240 + i * 24, how)
    f.text(PAD, 314, "Fictional rows. samples/weight_reconstruction.py "
           "prints these three results.", color="muted")

    f.box(592, 0, 288, 330)
    f.text(606, 27, "Checked against three flights", size=15, bold=True)
    f.lines(606, 47, ["shipments where the rule gives the",
                      "hand-billed weight, to the kilogram"], color="muted")
    f.text(606, 113, "flight", color="muted")
    f.text(866, 113, "shipments exact", color="muted", anchor="end")
    for i, (flight, n) in enumerate(VALIDATION):
        f.text(606, 136 + i * 22, flight)
        f.text(866, 136 + i * 22, f"{n} / {n}", size=14, mono=True,
               anchor="end")
    total = sum(n for _, n in VALIDATION)
    f.rule(606, 866, 215)
    f.text(606, 240, "Total", size=15, bold=True)
    f.text(866, 240, f"{total} / {total}", size=15, color="ok", bold=True,
           mono=True, anchor="end")
    f.text(606, 314, "Real counts, from a one-time check.", color="muted")


def social(f):
    """The repository's social preview card (1280 x 640, shown off-site)."""
    f.text(80, 92, "Case study by Lucas Utreras Acevedo", size=28,
           color="muted")
    f.text(80, 180, "WWCARGO billing platform", size=72, bold=True)
    f.lines(80, 246, ["One scheduled script books, verifies and invoices an "
                      "air-cargo company's",
                      "flights twice a day, with nobody at the keyboard."],
            step=44, size=31, color="muted")
    f.rule(80, 1200, 334)
    # Three columns: the figure, what it counts, and its date where one is
    # known. The x positions leave equal gaps between the text blocks and
    # end the last block at the right end of the rule.
    numbers = [(80, "909", ["client invoices e-mailed",
                            "with no person involved"],
                "7 Oct to 17 Nov 2026"),
               (521, "26", ["client companies"], ""),
               (862, "1,260", ["tests before every push",
                               "in the private repository"],
                "3 Dec 2026")]
    for x, figure, label, when in numbers:
        f.text(x, 436, figure, size=92, bold=True)
        f.lines(x, 484, label, step=40, size=32)
        if when:
            f.text(x, 486 + len(label) * 40, when, size=28, color="muted")


FIGURES = {
    "pipeline": (pipeline, 880, 485, "Three feeds enter a five-stage cycle "
                 "that writes Google Sheets and QuickBooks Online and holds "
                 "a flight that fails a check."),
    "gates": (gates, 880, 336, "One flight passes four gates in order "
              "before its invoice is created and e-mailed; any failure "
              "holds it."),
    "weights": (weights, 880, 330, "A worked example of the corrupted "
                "stored weight, the reconstruction, and the three-flight "
                "validation."),
}


def build():
    """Return {file name: SVG text} for every figure."""
    out = {}
    for name, (draw, width, height, title) in FIGURES.items():
        for theme in ("light", "dark"):
            fig = Fig(width, height, theme)
            draw(fig)
            out[f"{name}-{theme}.svg"] = fig.svg(title)
    card = Fig(1280, 640, "dark", background="page")
    social(card)
    out["social-preview.svg"] = card.svg("WWCARGO billing platform")
    return out


def gates_figure_is_current():
    """True if samples/verification_gate.py still prints the lines drawn."""
    sample = SAMPLES / "verification_gate.py"
    run = subprocess.run([sys.executable, str(sample)], capture_output=True,
                         text=True, check=False)
    return run.stdout.splitlines() == [line for line, _, _ in GATE_OUTPUT]


def main():
    check = "--check" in sys.argv[1:]
    files = build()
    stale = []
    for name, svg in files.items():
        path = HERE / name
        data = svg.encode("utf-8")
        if not check:
            path.write_bytes(data)
        elif not path.exists() or path.read_bytes() != data:
            stale.append(name)
    if stale:
        print("differs from figures.py:", ", ".join(stale))
    if check and not gates_figure_is_current():
        stale.append("gates")
        print("the gates figure no longer matches what "
              "samples/verification_gate.py prints")
    if stale:
        return 1
    print("checked" if check else "wrote", len(files), "files in", HERE.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
