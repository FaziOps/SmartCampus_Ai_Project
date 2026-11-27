"""
qt_ui/charts.py
-----------------------------------------------------------------------
One chart language for every matplotlib figure in the Qt interface:
  * rounded bars: fully rounded data end, drawn in screen pixels so the
    shape stays round at any size; probability bars sit on a soft
    rounded track that shows 100 %;
  * one 2 px line per chart (never two lines drawn on top of each other)
    with a ringed end dot; a second measure is a light band instead;
  * hairline solid gridlines, no chart box, quiet axis text;
  * a small two-line title (name + muted detail);
  * colour by job: one blue for "the answer", a pale tint for the rest,
    a single-hue blue ramp for magnitude, status colours only for state.
-----------------------------------------------------------------------
"""

from matplotlib.colors import LinearSegmentedColormap, to_rgb
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch, Patch
from matplotlib.path import Path
from matplotlib.ticker import MaxNLocator, PercentFormatter
from matplotlib.transforms import IdentityTransform

from qt_ui import style

GRID = "#E9EDF3"
TRACK = "#EEF2F8"
BAND = "#C9DAF8"
BLUE_RAMP = LinearSegmentedColormap.from_list("blue_ramp", ["#EEF3FB", "#9DBBF0", style.PRIMARY, "#173C9E"])


def text_colour_on(fill):
    """
    Function: text_colour_on
    Purpose : White or ink text, whichever reads on a filled cell.
    """
    red, green, blue = to_rgb(fill)
    return "white" if 0.2126 * red + 0.7152 * green + 0.0722 * blue < 0.55 else style.INK


def base_axis(axis, grid_axis="y"):
    """
    Function: base_axis
    Purpose : The shared look: no box, quiet ticks, hairline gridlines.
    """
    axis.set_facecolor(style.SURFACE)
    for side in ("top", "right", "left", "bottom"):
        axis.spines[side].set_visible(False)
    axis.tick_params(colors=style.MUTED, labelsize=8, length=0, pad=6)
    for text_axis in (axis.xaxis, axis.yaxis):
        text_axis.label.set_color(style.MUTED)
        text_axis.label.set_size(8)
    if grid_axis:
        axis.grid(axis=grid_axis, color=GRID, linewidth=1, linestyle="-")
        axis.set_axisbelow(True)


def title(axis, name, detail=""):
    """
    Function: title
    Purpose : Small left-aligned title: the name, then a muted detail line.
    """
    axis.set_title("")
    axis.annotate(name, (0, 1), xycoords="axes fraction", xytext=(0, 26 if detail else 12), textcoords="offset points",
                  ha="left", va="bottom", fontsize=10, fontweight="semibold", color=style.INK, annotation_clip=False)
    if detail:
        axis.annotate(detail, (0, 1), xycoords="axes fraction", xytext=(0, 11), textcoords="offset points", ha="left",
                      va="bottom", fontsize=8, color=style.MUTED, annotation_clip=False)


def rounded_rect_path(left, bottom, right, top, radii):
    """
    Function: rounded_rect_path
    Purpose : Rectangle path with its own radius per corner
              (bottom-left, bottom-right, top-right, top-left).
    """
    width, height = max(right - left, 0), max(top - bottom, 0)
    limit = min(width, height) / 2
    bl, br, tr, tl = (min(r, limit) for r in radii)
    vertices = [(left + bl, bottom), (right - br, bottom), (right, bottom), (right, bottom + br),
                (right, top - tr), (right, top), (right - tr, top), (left + tl, top), (left, top), (left, top - tl),
                (left, bottom + bl), (left, bottom), (left + bl, bottom), (left + bl, bottom)]
    codes = [Path.MOVETO, Path.LINETO, Path.CURVE3, Path.CURVE3, Path.LINETO, Path.CURVE3, Path.CURVE3,
             Path.LINETO, Path.CURVE3, Path.CURVE3, Path.LINETO, Path.CURVE3, Path.CURVE3, Path.CLOSEPOLY]
    return Path(vertices, codes)


class RoundedBar(Patch):
    """
    Class: RoundedBar
    Purpose: A bar drawn in screen pixels: fixed thickness, a fully rounded
             data end (and optionally a rounded base, for tracks). Its
             shape is recomputed at every draw, so it stays round when the
             window is resized.
    """

    def __init__(self, axis, position, value, thickness=18, horizontal=False, round_base=False, start=0, **kwargs):
        """
        Function: __init__
        Purpose : Remember the bar's data position and size.
        """
        super().__init__(**kwargs)
        self.axis_ref, self.position, self.value, self.start = axis, position, value, start
        self.thickness, self.horizontal, self.round_base = thickness, horizontal, round_base
        self.set_transform(IdentityTransform())

    def get_path(self):
        """
        Function: get_path
        Purpose : Outline in display pixels for the current axis layout.
        """
        transform = self.axis_ref.transData
        half = self.thickness * self.axis_ref.figure.dpi / 100 / 2
        end, base = half, (half if self.round_base else 0)
        if self.horizontal:
            (x0, centre), (x1, _) = transform.transform([(self.start, self.position), (self.value, self.position)])
            return rounded_rect_path(x0, centre - half, max(x1, x0 + 0.01), centre + half, (base, end, end, base))
        (centre, y0), (_, y1) = transform.transform([(self.position, self.start), (self.position, self.value)])
        return rounded_rect_path(centre - half, y0, centre + half, max(y1, y0 + 0.01), (base, base, end, end))


def bars(axis, labels, values, highlight=None, colours=None, horizontal=False, value_format="{:.0%}",
         thickness=18, maximum=None, track=False):
    """
    Function: bars
    Purpose : Rounded bars on one baseline. The highlighted bar is the
              accent, the others a pale tint (or fixed colours per label);
              values sit at the bar tips in a text colour. track=True draws
              a soft full-length track behind every bar (for shares of 100 %).
    """
    peak = maximum or (max(values) if values and max(values) > 0 else 1)
    positions = list(range(len(values)))
    if horizontal:
        axis.set_xlim(0, peak * (1.16 if not track else 1.0))
        axis.set_ylim(len(values) - 0.5, -0.5)            # first label on top
    else:
        axis.set_ylim(0, peak * 1.18)
        axis.set_xlim(-0.6, len(values) - 0.4)
    for position, value, name in zip(positions, values, labels):
        if track:
            axis.add_artist(RoundedBar(axis, position, peak, thickness=thickness, horizontal=horizontal,
                                       round_base=True, facecolor=TRACK, edgecolor="none"))
        colour = (colours or {}).get(name) or (style.PRIMARY if position == highlight else "#B7CAEB")
        if value > 0:
            axis.add_artist(RoundedBar(axis, position, value, thickness=thickness, horizontal=horizontal,
                                       round_base=track, facecolor=colour, edgecolor="none"))
        if value_format:
            strong = position == highlight
            if horizontal and track:      # value printed right of the track
                anchor, offset, ha = (peak, position), (8, 0), "left"
            elif horizontal:
                anchor, offset, ha = (value, position), (6, 0), "left"
            else:
                anchor, offset, ha = (position, value), (0, 5), "center"
            axis.annotate(value_format.format(value), anchor, xytext=offset, textcoords="offset points", ha=ha,
                          va="center" if horizontal else "bottom", fontsize=8.5, annotation_clip=False,
                          fontweight="semibold" if strong else "normal", color=style.INK if strong else style.MUTED)
    base_axis(axis, grid_axis=None)
    if horizontal:
        axis.set_yticks(positions, labels)
        axis.set_xticks([])
        axis.tick_params(axis="y", labelsize=9, labelcolor=style.TEXT, pad=8)
    else:
        axis.set_xticks(positions, labels)
        axis.set_yticks([])
        axis.tick_params(axis="x", labelsize=9, labelcolor=style.TEXT, pad=8)


def accuracy_with_band(axis, xs, main, other):
    """
    Function: accuracy_with_band
    Purpose : One accuracy line (test) plus a light band reaching to the
              second measure (train), so the two never sit on top of each
              other and the gap between them is visible.
    """
    axis.fill_between(xs, main, other, color=BAND, alpha=0.55, linewidth=0, zorder=2)
    axis.plot(xs, main, color=style.PRIMARY, linewidth=2, solid_capstyle="round", solid_joinstyle="round", zorder=3)
    axis.scatter([xs[-1]], [main[-1]], s=46, color=style.PRIMARY, edgecolor=style.SURFACE, linewidth=2, zorder=4)
    axis.annotate(f"{main[-1]:.0%}", (xs[-1], main[-1]), xytext=(9, 0), textcoords="offset points", va="center",
                  fontsize=9, fontweight="semibold", color=style.INK, annotation_clip=False)


def percent_axis(axis):
    """
    Function: percent_axis
    Purpose : 0-100 % y axis with clean ticks.
    """
    axis.set_ylim(0, 1.04)
    axis.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
    axis.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    axis.xaxis.set_major_locator(MaxNLocator(5, integer=True))


def band_legend(figure):
    """
    Function: band_legend
    Purpose : Legend row for the line + band encoding (top right).
    """
    handles = [Line2D([0], [0], color=style.PRIMARY, linewidth=2.4),
               Patch(facecolor=BAND, alpha=0.55, edgecolor="none")]
    figure.legend(handles, ["Test accuracy", "Gap to training accuracy"], loc="upper right",
                  bbox_to_anchor=(0.995, 0.995), ncol=2, frameon=False, fontsize=8.5, handlelength=1.4,
                  columnspacing=1.6, labelcolor=style.TEXT)


def heat_cells(axis, matrix, row_names, column_names):
    """
    Function: heat_cells
    Purpose : Confusion matrix as rounded tiles with clear gaps; the colour
              is the row share (single-hue ramp), each tile prints its
              count and row percentage.
    """
    rows, columns = len(row_names), len(column_names)
    gap = 0.05
    for row in range(rows):
        total = sum(matrix[row]) or 1
        for column in range(columns):
            count = matrix[row][column]
            share = count / total
            fill = BLUE_RAMP(share)
            axis.add_patch(FancyBboxPatch((column - 0.5 + gap, row - 0.5 + gap), 1 - 2 * gap, 1 - 2 * gap,
                                          boxstyle="round,pad=0,rounding_size=0.12", facecolor=fill, edgecolor="none"))
            ink = text_colour_on(fill)
            axis.text(column, row - 0.09, f"{count}", ha="center", va="center", fontsize=10 if rows <= 2 else 9,
                      fontweight="semibold", color=ink)
            axis.text(column, row + 0.2, f"{share:.0%}", ha="center", va="center", fontsize=7.5,
                      color=ink if ink == "white" else style.MUTED)
    axis.set_xlim(-0.5, columns - 0.5)
    axis.set_ylim(rows - 0.5, -0.5)
    axis.set_aspect("equal")
    axis.set_xticks(range(columns), column_names)
    axis.set_yticks(range(rows), row_names)
    base_axis(axis, grid_axis=None)
    axis.tick_params(labelsize=8, labelcolor=style.TEXT)
    axis.set_xlabel("Predicted")
    axis.set_ylabel("Actual")
