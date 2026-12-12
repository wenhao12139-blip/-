"""Create a synthetic reading-order fixture. Usage: python example.py DESTINATION.pdf

Requires reportlab 4.x only. All positions below are points from the top left.
The two columns share baselines and deliberately alternate in PDF stream order.
"""
import argparse
from pathlib import Path

from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

W, H = 612, 792
INK, TEAL, MUTED = "#182F42", "#006E70", "#4F6676"
LEFT, RIGHT = 54, 324

L = (
    "Quartz marks the first transparent vessel.",
    "Water fills the tube to a depth of 30 mm.",
    "Pencil marks along the side form a scale.",
    "Spacing between marks is one millimetre.",
    "Before each reading, the platform is levelled.",
    "Light enters the vessel from behind the scale.",
    "Observers read the lower edge of the meniscus.",
    "Finally, the first reading is copied to the log.",
)
R = (
    "Amber identifies the second vessel.",
    "Both tubes stand on the same platform.",
    "Each has a uniform internal cross section.",
    "Another reading is taken after ten minutes.",
    "Depth changes are recorded in millimetres.",
    "Positive values indicate a fall in water level.",
    "Differences are computed for each tube.",
    "Results for the two labels appear in Table 1.",
)


def make_example(destination: Path):
    destination.parent.mkdir(parents=True, exist_ok=True)
    c = Canvas(str(destination), pagesize=(W, H), invariant=1)
    c.setTitle("Water levels in two vessels | Synthetic layout example")
    c.setAuthor("Synthetic layout example")

    def line(x1, y1, x2, y2, color="#91A6AE", weight=0.7):
        c.setStrokeColor(color)
        c.setLineWidth(weight)
        c.line(x1, H - y1, x2, H - y2)

    def text(x, y, label, size=12, face="Times-Roman", color=INK, center=False):
        c.setFillColor(color)
        c.setFont(face, size)
        if center:
            x -= stringWidth(label, face, size) / 2
        c.drawString(x, H - y, label)
        return x + stringWidth(label, face, size)

    def section(y, title):
        text(LEFT, y, title, 15, "Helvetica-Bold", TEAL)

    def frame(page):
        text(LEFT, 35, "LAB NOTES   /   SYNTHETIC EXAMPLE", 9, "Helvetica-Bold", TEAL)
        line(LEFT, 46, W - LEFT, 46, TEAL, 1.1)
        line(LEFT, 739, W - LEFT, 739)
        text(W / 2, 762, str(page), 10, "Helvetica", MUTED, center=True)

    frame(1)
    text(LEFT, 98, "Water levels in two vessels", 28, "Times-Bold")
    text(LEFT, 123, "A layout demonstration with invented readings. All values are illustrative.",
         13, "Times-Italic", MUTED)
    section(167, "1  Reading the scale")
    for i, (left, right) in enumerate(zip(L, R)):
        text(LEFT, 196 + 17 * i, left)
        text(RIGHT, 196 + 17 * i, right)

    text(LEFT, 362, "Table 1. Water depth at two observation times and change in level.",
         12, "Times-Bold")
    # Full-width table. One shared header spans the two depth columns.
    x = (54, 192, 312, 432, 558)
    y = (377, 404, 431, 461, 491)
    c.setFillColor("#E5F1F1")
    c.rect(x[0], H - y[2], x[-1] - x[0], y[2] - y[0], stroke=0, fill=1)
    for i, xx in enumerate(x):
        line(xx, y[1] if i == 2 else y[0], xx, y[-1])
    for i, yy in enumerate(y):
        a, b = (x[1], x[3]) if i == 1 else (x[0], x[-1])
        line(a, yy, b, yy)
    for xx, yy, label in ((123, 408, "Vessel"), (312, 395, "Depth (mm)"),
                          (252, 422, "0 min"), (372, 422, "10 min"), (495, 408, "Drop (mm)")):
        text(xx, yy, label, 10, "Helvetica-Bold", center=True)
    for yy, row in ((450, ("Quartz", "30", "28", "2")), (480, ("Amber", "34", "31", "3"))):
        for xx, label in zip((123, 252, 372, 495), row):
            text(xx, yy, label, center=True)
    text(LEFT, 513, "Note. Drop equals the initial depth minus the final depth.",
         10, "Times-Italic", MUTED)

    section(565, "2  Converting units")
    end = text(LEFT, 594, "The liquid in both vessels is H")
    end = text(end, 597, "2", 8)
    text(end, 594, "O. A square centimetre is equivalent to one hundred square millimetres.")
    end = text(246, 637, "1 cm", 16)
    end = text(end, 631, "2", 10)
    end = text(end, 637, " = 100 mm", 16)
    text(end, 631, "2", 10)
    text(537, 637, "(1)")
    text(LEFT, 684, "Equation (1) relates two units of area. The next page shows the change in depth for each vessel.")
    c.showPage()

    frame(2)
    section(98, "3  Comparing paired observations")
    text(LEFT, 128, "The lines in Figure 1 connect two readings for each vessel. Only the endpoints are observations.")
    text(LEFT, 146, "No readings were taken between them. The line segments illustrate the difference in depth.")
    text(112, 206, "Depth (mm)", 10, "Helvetica-Bold", MUTED)
    for d in (26, 28, 30, 32, 34):
        top = 439 - (d - 26) * 24
        text(94, top + 3, str(d), 10, "Helvetica", MUTED, center=True)
        line(112, top, 462, top, "#C1D1D5")
    for xx, label in ((142, "0 min"), (450, "10 min")):
        text(xx, 461, label, 10, "Helvetica", MUTED, center=True)
    for name, start, stop, color in (("Quartz", 30, 28, TEAL), ("Amber", 34, 31, "#A04D15")):
        y1, y2 = (439 - (d - 26) * 24 for d in (start, stop))
        line(142, y1, 450, y2, color, 2)
        c.setFillColor(color)
        for xx, yy in ((142, y1), (450, y2)):
            c.circle(xx, H - yy, 4, fill=1, stroke=0)
        text(472, y2 + 4, name, 11, "Helvetica-Bold", color)
    text(LEFT, 512, "Figure 1. Initial and final water depths for the two vessels.", 12, "Times-Bold")
    section(575, "3.1  Limits of the example")
    text(LEFT, 605, "The readings specify changes in depth. The vessel dimensions are absent, so changes in volume")
    text(LEFT, 623, "cannot be computed from these values alone. There are no replicate measurements.")
    c.showPage()
    c.save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, metavar="DESTINATION.pdf")
    args = parser.parse_args()
    if args.destination.suffix.lower() != ".pdf":
        parser.error("the destination must end in .pdf")
    make_example(args.destination)
