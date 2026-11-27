"""
qt_ui/palette.py
-----------------------------------------------------------------------
Colours, line icons and chart settings shared by the whole interface.

Design language: "lab notebook", in blue.
  * Cool grey canvas, white cards with a hairline edge (no shadows).
  * Navy ink for text; ONE accent, a clear blue, for marks, links, focus
    and charts. The only gradient is on primary actions (filled buttons,
    the selected tab), so it signals "this is the action".
    Green / amber / red only for state, always beside a label.

Contrast: ink on white is 17:1, muted text 5.9:1, the accent 5.6:1,
white on the button gradient 4.8:1 or more, input edges 3.3:1 (AA needs
4.5:1 for text, 3:1 for UI edges).
-----------------------------------------------------------------------
"""

# -------------------------------------------------------------------
# Colours
# -------------------------------------------------------------------
BACKGROUND = "#F3F5F9"        # canvas
SURFACE = "#FFFFFF"           # sheets (cards), sidebar, top bar
SURFACE_ALT = "#F7F9FC"       # quiet wells inside a card
HOVER = "#F0F3F8"
PRESSED = "#E5EAF2"
MIST = "#EBF0F8"              # active nav, hover tabs
BORDER = "#DFE4EC"            # hairline
CARD_EDGE = "#DCE2EB"
INPUT_BORDER = "#8792A6"
INK = "#101A2E"               # headings
TEXT = "#1F2A3D"              # body
MUTED = "#5B6578"             # secondary text: 5.9:1 on white
SUBTLE = "#9AA3B3"            # disabled / skipped only
NEUTRAL_MARK = "#D5DCE6"

PRIMARY = "#2559D6"           # the accent: marks, charts, icons, links
PRIMARY_STRONG = "#1F4FC4"    # solid fill where a gradient cannot be drawn
PRIMARY_HOVER = "#1A44AD"
PRIMARY_PRESSED = "#163A94"
PRIMARY_DISABLED = "#AFC2EC"
DEEP = "#1C3F99"              # accent text on a tint
AZURE = "#4C86F5"             # focus ring / info marks
WASH = "#E8EFFD"              # accent tint
BAR_IDLE = "#E6ECF6"
# vertical gradients (top, bottom) for primary actions only
GRADIENT = ("#336AE6", "#1C43B0")
GRADIENT_HOVER = ("#2B5FD8", "#173C9E")
GRADIENT_PRESSED = ("#1F4FC4", "#14348A")

SUCCESS = "#2F6B45"           # text; fill uses SUCCESS_FILL
SUCCESS_FILL = "#3C8657"
SUCCESS_LIGHT = "#E5EFE6"
DANGER = "#A3241B"
DANGER_LIGHT = "#F7E4E1"
WARNING = "#8A5606"
WARNING_FILL = "#C38414"
WARNING_LIGHT = "#F7EDD9"
WARNING_EDGE = "#E0BF7C"

PRIORITY_COLOURS = {"Urgent": DANGER, "High": WARNING_FILL, "Normal": "#3D4A61", "Low": "#A3ACBB"}
STATUS_STYLES = {                       # status -> (foreground, background, label)
    "COMPLETED": (SUCCESS, SUCCESS_LIGHT, "Completed"),
    "APPROVED": (SUCCESS, SUCCESS_LIGHT, "Approved"),
    "DISPATCHED": (SUCCESS, SUCCESS_LIGHT, "Dispatched"),
    "REJECTED": (DANGER, DANGER_LIGHT, "Rejected"),
    "UNSCHEDULABLE": (WARNING, WARNING_LIGHT, "No free slot"),
    "INVALID": (WARNING, WARNING_LIGHT, "Invalid input"),
    "ERROR": (DANGER, DANGER_LIGHT, "Error"),
}
STATUS_TONES = {"COMPLETED": "success", "APPROVED": "success", "DISPATCHED": "success", "REJECTED": "danger",
                "UNSCHEDULABLE": "warning", "INVALID": "warning", "ERROR": "danger"}
TONES = {"neutral": (MUTED, MIST), "info": (DEEP, WASH), "success": (SUCCESS, SUCCESS_LIGHT),
         "warning": (WARNING, WARNING_LIGHT), "danger": (DANGER, DANGER_LIGHT)}
BOOKING_COLOURS = {"exam": (WASH, DEEP), "fixed": (MIST, TEXT), "user": (SUCCESS_LIGHT, SUCCESS),
                   "free": (SURFACE, MUTED)}
SLOT_COLOURS = ["#DCE7FB", "#E5EFE6", "#F7EDD9", "#E9E6F2"]


def configure_charts():
    """
    Function: configure_charts
    Purpose : Make matplotlib figures share the UI's fonts and neutrals.
    """
    import matplotlib

    matplotlib.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": ["Segoe UI", "DejaVu Sans"], "font.size": 9,
        "axes.edgecolor": BORDER, "axes.labelcolor": MUTED, "axes.titlecolor": INK,
        "axes.titlesize": 11, "axes.titleweight": "bold", "axes.titlelocation": "left", "axes.titlepad": 12,
        "xtick.color": MUTED, "ytick.color": MUTED, "xtick.labelsize": 8, "ytick.labelsize": 8,
        "grid.color": "#E9EDF3", "grid.linewidth": 0.8, "legend.frameon": False, "legend.fontsize": 8,
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE,
    })


# -------------------------------------------------------------------
# Line icons (drawn with Pillow at 4x, then reduced for smooth edges)
# -------------------------------------------------------------------
def _rgba(colour, alpha=255):
    """
    Function: _rgba
    Purpose : "#RRGGBB" -> (r, g, b, a).
    """
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5)) + (alpha,)


def icon_image(name, colour=MUTED, pixels=20, background=None):
    """
    Function: icon_image
    Purpose : Draw a line icon with Pillow and return the Pillow image.
    Inputs  : pixels - final width/height in real pixels
    """
    from PIL import Image, ImageDraw

    s, f = int(pixels), 4
    n = s * f
    image = Image.new("RGBA", (n, n), _rgba(background) if background else (0, 0, 0, 0))
    d = ImageDraw.Draw(image)
    w = max(f, int(n * 0.085))
    c = _rgba(colour)

    def P(x, y):
        """
        Function: P
        Purpose : Scale a point on a 24-unit grid.
        """
        return (x / 24 * n, y / 24 * n)

    def box(x1, y1, x2, y2):
        """
        Function: box
        Purpose : Scale a box on a 24-unit grid.
        """
        return (*P(x1, y1), *P(x2, y2))

    if name == "grid":
        for x, y in ((3, 3), (13, 3), (3, 13), (13, 13)):
            d.rounded_rectangle(box(x, y, x + 8, y + 8), radius=n * 0.08, outline=c, width=w)
    elif name == "route":
        d.ellipse(box(3, 3, 9, 9), outline=c, width=w)
        d.ellipse(box(15, 15, 21, 21), outline=c, width=w)
        d.line([P(6, 9), P(6, 13), P(12, 13), P(12, 11), P(18, 11), P(18, 15)], fill=c, width=w, joint="curve")
    elif name == "logic":
        d.rounded_rectangle(box(4, 3, 20, 21), radius=n * 0.08, outline=c, width=w)
        d.line([P(8, 8), P(16, 8)], fill=c, width=w)
        d.line([P(8, 12), P(16, 12)], fill=c, width=w)
        d.line([P(8, 16), P(12, 16)], fill=c, width=w)
    elif name == "calendar":
        d.rounded_rectangle(box(3, 5, 21, 21), radius=n * 0.09, outline=c, width=w)
        d.line([P(3, 10), P(21, 10)], fill=c, width=w)
        d.line([P(8, 3), P(8, 7)], fill=c, width=w)
        d.line([P(16, 3), P(16, 7)], fill=c, width=w)
        d.ellipse(box(13, 13.5, 16.5, 17), fill=c)
    elif name == "network":
        for a, b in (((6, 6), (12, 12)), ((6, 18), (12, 12)), ((12, 12), (19, 7)), ((12, 12), (19, 17))):
            d.line([P(*a), P(*b)], fill=c, width=w)
        for x, y, r in ((6, 6, 2.6), (6, 18, 2.6), (12, 12, 3), (19, 7, 2.3), (19, 17, 2.3)):
            d.ellipse(box(x - r, y - r, x + r, y + r), fill=_rgba(background or SURFACE), outline=c, width=w)
    elif name == "history":
        d.arc(box(3, 3, 21, 21), start=-200, end=140, fill=c, width=w)
        d.line([P(3.3, 7), P(4.6, 11), P(8.4, 9.6)], fill=c, width=w, joint="curve")
        d.line([P(12, 7.5), P(12, 12), P(15.5, 14)], fill=c, width=w, joint="curve")
    elif name == "camera":
        d.rounded_rectangle(box(2.5, 7, 21.5, 20), radius=n * 0.08, outline=c, width=w)
        d.line([P(8, 7), P(9.5, 4.5), P(14.5, 4.5), P(16, 7)], fill=c, width=w, joint="curve")
        d.ellipse(box(8.5, 9.5, 15.5, 16.5), outline=c, width=w)
    elif name == "search":
        d.ellipse(box(3.5, 3.5, 16, 16), outline=c, width=w)
        d.line([P(14.5, 14.5), P(20.5, 20.5)], fill=c, width=int(w * 1.1))
    elif name == "check":
        d.ellipse(box(2.5, 2.5, 21.5, 21.5), outline=c, width=w)
        d.line([P(8, 12.5), P(11, 15.5), P(16.5, 9)], fill=c, width=w, joint="curve")
    elif name == "cross":
        d.ellipse(box(2.5, 2.5, 21.5, 21.5), outline=c, width=w)
        d.line([P(9, 9), P(15, 15)], fill=c, width=w)
        d.line([P(15, 9), P(9, 15)], fill=c, width=w)
    elif name == "bolt":
        d.line([P(13.5, 2.5), P(5.5, 13.5), P(11.5, 13.5), P(10.5, 21.5), P(18.5, 10.5), P(12.5, 10.5),
                P(13.5, 2.5)], fill=c, width=w, joint="curve")
    elif name == "clock":
        d.ellipse(box(2.5, 2.5, 21.5, 21.5), outline=c, width=w)
        d.line([P(12, 7), P(12, 12), P(15.5, 14)], fill=c, width=w, joint="curve")
    elif name == "layers":
        d.polygon([P(12, 3), P(21, 8), P(12, 13), P(3, 8)], outline=c, width=w)
        d.line([P(3, 12.5), P(12, 17.5), P(21, 12.5)], fill=c, width=w, joint="curve")
        d.line([P(3, 16.5), P(12, 21.5), P(21, 16.5)], fill=c, width=w, joint="curve")
    elif name == "target":
        d.ellipse(box(2.5, 2.5, 21.5, 21.5), outline=c, width=w)
        d.ellipse(box(7, 7, 17, 17), outline=c, width=w)
        d.ellipse(box(10.5, 10.5, 13.5, 13.5), fill=c)
    elif name == "building":
        d.rounded_rectangle(box(4, 3, 20, 21), radius=n * 0.05, outline=c, width=w)
        for y in (7, 11, 15):
            d.line([P(8, y), P(10, y)], fill=c, width=w)
            d.line([P(14, y), P(16, y)], fill=c, width=w)
    elif name == "spark":
        d.line([P(12, 3), P(12, 21)], fill=c, width=w)
        d.line([P(3, 12), P(21, 12)], fill=c, width=w)
        d.line([P(6, 6), P(18, 18)], fill=c, width=w)
        d.line([P(18, 6), P(6, 18)], fill=c, width=w)
    elif name == "campus":
        d.polygon([P(12, 3), P(22, 8), P(12, 13), P(2, 8)], fill=c)
        d.line([P(6, 10.5), P(6, 16), P(12, 19), P(18, 16), P(18, 10.5)], fill=c, width=w, joint="curve")
        d.line([P(21, 8.5), P(21, 14)], fill=c, width=w)
    elif name == "plus":
        d.line([P(12, 5), P(12, 19)], fill=c, width=w)
        d.line([P(5, 12), P(19, 12)], fill=c, width=w)
    elif name == "play":
        d.polygon([P(8, 5), P(19, 12), P(8, 19)], outline=c, width=w)
    else:
        d.ellipse(box(6, 6, 18, 18), outline=c, width=w)
    return image.resize((s, s), Image.LANCZOS)
