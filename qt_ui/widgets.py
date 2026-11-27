"""
qt_ui/widgets.py
-----------------------------------------------------------------------
Reusable Qt building blocks for every page: the scrolling page with its
header and KPI row, cards, badges, the status banner, the animated
request-lifecycle stepper, tables, read-only text, matplotlib panels and
empty states. Chart helpers (pill bars, gauge) live here too.
-----------------------------------------------------------------------
"""

import html

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPointF, QPropertyAnimation, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QAbstractScrollArea, QAbstractSpinBox, QApplication, QComboBox, QFrame, QGridLayout, QHBoxLayout,
                               QHeaderView, QLabel, QPushButton, QScrollArea, QSizePolicy, QSlider, QStackedWidget,
                               QTextBrowser, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from qt_ui import style
from qt_ui.style import Fonts

PAGE_MARGINS = (32, 24, 32, 20)   # left, top, right, bottom
GAP = 20


def label(text="", role=None, wrap=False, parent=None):
    """
    Function: label
    Purpose : QLabel with a stylesheet role ("muted", "field", ...).
    """
    widget = QLabel(text, parent)
    if role:
        widget.setProperty("role", role)
    widget.setWordWrap(wrap)
    return widget


def button(text, command=None, primary=False, small=False):
    """
    Function: button
    Purpose : Push button; primary=True is the gradient action button.
    """
    widget = QPushButton(text)
    widget.setProperty("primary", bool(primary))
    widget.setProperty("small", bool(small))
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if command:
        widget.clicked.connect(lambda _=False: command())
    return widget


def repolish(widget):
    """
    Function: repolish
    Purpose : Re-apply the stylesheet after a property changed.
    """
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


# -------------------------------------------------------------------
# Smooth scrolling
# -------------------------------------------------------------------
class SmoothScrollArea(QScrollArea):
    """
    Class: SmoothScrollArea
    Purpose: Scroll area that glides to the new position (ease-out) on a
             mouse-wheel notch instead of jumping; touchpads that send
             pixel deltas scroll 1:1.
    """

    STEP = 120                    # pixels per wheel notch

    def __init__(self, parent=None):
        """
        Function: __init__
        Purpose : Set up the scroll-bar animation.
        """
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.animation = QPropertyAnimation(self.verticalScrollBar(), b"value", self)
        self.animation.setDuration(260)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.target = None

    def wheelEvent(self, event):
        """
        Function: wheelEvent
        Purpose : Animate towards the accumulated target position.
        """
        bar = self.verticalScrollBar()
        if bar.maximum() == 0:
            event.ignore()
            return
        pixels = event.pixelDelta().y()
        if pixels:                                    # precise touchpad
            self.animation.stop()
            bar.setValue(bar.value() - pixels)
            event.accept()
            return
        notches = event.angleDelta().y() / 120
        start = self.target if self.animation.state() == QPropertyAnimation.State.Running else bar.value()
        self.target = int(max(bar.minimum(), min(bar.maximum(), start - notches * self.STEP)))
        self.animation.stop()
        self.animation.setStartValue(bar.value())
        self.animation.setEndValue(self.target)
        self.animation.start()
        event.accept()


class WheelGuard(QObject):
    """
    Class: WheelGuard
    Purpose: Make the mouse wheel always scroll the page when it should:
             * a combo box, spin box or slider under the pointer must not
               change its value unless it has keyboard focus;
             * a matplotlib chart swallows every wheel event (it does not
               use scrolling), so the wheel goes to the page;
             * a table or text box scrolls itself first and hands the
               wheel to the page once it reaches its top or bottom.
    """

    @staticmethod
    def _page_scroller(widget):
        """
        Function: _page_scroller
        Purpose : Nearest SmoothScrollArea around a widget, or None.
        """
        parent = widget.parentWidget()
        while parent is not None and not isinstance(parent, SmoothScrollArea):
            parent = parent.parentWidget()
        return parent

    def eventFilter(self, watched, event):
        """
        Function: eventFilter
        Purpose : Redirect wheel events to the page scroll area when needed.
        """
        if event.type() != QEvent.Type.Wheel or not isinstance(watched, QWidget):
            return False
        redirect = False
        if isinstance(watched, (QComboBox, QAbstractSpinBox, QSlider)) and not watched.hasFocus():
            redirect = True
        elif isinstance(watched, FigureCanvasQTAgg):
            redirect = True
        else:
            owner = watched.parentWidget() if watched.objectName() == "qt_scrollarea_viewport" else None
            if isinstance(owner, QAbstractScrollArea) and not isinstance(owner, SmoothScrollArea):
                bar = owner.verticalScrollBar()
                going_up = event.angleDelta().y() > 0 or event.pixelDelta().y() > 0
                at_edge = bar.maximum() == 0 or (going_up and bar.value() <= bar.minimum()) or \
                    (not going_up and bar.value() >= bar.maximum())
                redirect = at_edge
                watched = owner
        if not redirect:
            return False
        scroller = self._page_scroller(watched)
        if scroller is not None:
            scroller.wheelEvent(event)
        return True


def install_wheel_guard(application):
    """
    Function: install_wheel_guard
    Purpose : Install one WheelGuard for the whole application.
    """
    guard = WheelGuard(application)
    application.installEventFilter(guard)
    return guard


# -------------------------------------------------------------------
# Page skeleton
# -------------------------------------------------------------------
class Page(QWidget):
    """
    Class: Page
    Purpose: Base class of every screen: a smooth scroll area holding a
             column with the page header, an optional KPI row and the
             page body. Subclasses add their widgets to self.column.
    """

    def __init__(self, app, title, subtitle):
        """
        Function: __init__
        Purpose : Build the scroll area, the content column and the header.
        """
        super().__init__()
        self.app = app
        self.setObjectName("Page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = SmoothScrollArea()
        outer.addWidget(self.scroll)
        content = QWidget()
        content.setObjectName("PageContent")
        self.scroll.setWidget(content)
        self.column = QVBoxLayout(content)
        self.column.setContentsMargins(*PAGE_MARGINS)
        self.column.setSpacing(GAP)
        self.header = PageHeader(title, subtitle)
        self.column.addWidget(self.header)

    def add_stats(self, specs):
        """
        Function: add_stats
        Purpose : Add a row of StatCards: specs = [(key, label, tag), ...].
        """
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(GAP)
        cards = {}
        for key, text, tag in specs:
            cards[key] = StatCard(text, tag=tag)
            layout.addWidget(cards[key], 1)
        self.column.addWidget(row)
        return cards

    def on_show(self):
        """
        Function: on_show
        Purpose : Called when the page becomes visible (override if needed).
        """


class PageHeader(QWidget):
    """
    Class: PageHeader
    Purpose: Serif page title, a one-line description and a slot for the
             page's action buttons on the right.
    """

    def __init__(self, title, subtitle):
        """
        Function: __init__
        Purpose : Title, subtitle and the actions row.
        """
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(2)
        grid.addWidget(label(title, "pageTitle"), 0, 0)
        description = label(subtitle, "subtitle", wrap=True)
        description.setMaximumWidth(760)
        grid.addWidget(description, 1, 0)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(10)
        grid.addLayout(self.actions, 0, 1, 2, 1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        grid.setColumnStretch(0, 1)

    def add_button(self, text, command, primary=False):
        """
        Function: add_button
        Purpose : Add an action button to the header and return it.
        """
        widget = button(text, command, primary=primary)
        self.actions.addWidget(widget)
        return widget


# -------------------------------------------------------------------
# Cards, badges and KPI tiles
# -------------------------------------------------------------------
class Card(QFrame):
    """
    Class: Card
    Purpose: White card with a hairline edge, optional title, subtitle
             and header actions (card.header_actions). Content goes in
             card.body_layout.
    """

    def __init__(self, title=None, subtitle=None, padding=20):
        """
        Function: __init__
        Purpose : Build the header row and the body.
        """
        super().__init__()
        self.setProperty("card", True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(padding, padding - 2, padding, padding)
        layout.setSpacing(4)
        self.title_label = None
        self.subtitle_label = None
        self.header_actions = QHBoxLayout()
        self.header_actions.setSpacing(8)
        if title:
            top = QHBoxLayout()
            self.title_label = label(title, "cardTitle")
            top.addWidget(self.title_label)
            top.addStretch(1)
            top.addLayout(self.header_actions)
            layout.addLayout(top)
        if subtitle:
            self.subtitle_label = label(subtitle, "cardSubtitle", wrap=True)
            layout.addWidget(self.subtitle_label)
        if title or subtitle:
            layout.addSpacing(10)
        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(8)
        layout.addWidget(self.body, 1)


class Badge(QLabel):
    """
    Class: Badge
    Purpose: Small rounded status tag ("Approved", "12 this session").
    """

    def __init__(self, text="", foreground=style.DEEP, background=style.WASH):
        """
        Function: __init__
        Purpose : Create the tag with its colours.
        """
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.set(text, foreground, background)

    def set(self, text, foreground, background):
        """
        Function: set
        Purpose : Change the text and colours.
        """
        self.setText(text)
        self.setStyleSheet(f"background: {background}; color: {foreground}; border-radius: 4px; "
                           f"padding: 2px 8px; font-family: '{Fonts.semibold}'; font-size: 8.5pt;")


class StatCard(Card):
    """
    Class: StatCard
    Purpose: KPI tile: a label, a large figure and a tag underneath.
    """

    def __init__(self, text, value="–", tag="", tone="info"):
        """
        Function: __init__
        Purpose : Build the label, figure and tag.
        """
        super().__init__(padding=18)
        self.body_layout.setSpacing(2)
        self.body_layout.addWidget(label(text, "statLabel"))
        self.value = label(str(value), "metric")
        self.body_layout.addWidget(self.value)
        foreground, background = style.TONES[tone]
        self.tag = Badge(tag or " ", foreground, background)
        self.body_layout.addWidget(self.tag)

    def set(self, value, tag=None, tone=None):
        """
        Function: set
        Purpose : Update the figure and (optionally) the tag and its tone.
        """
        self.value.setText(str(value))
        if tag is not None or tone is not None:
            foreground, background = style.TONES[tone or "info"]
            self.tag.set(tag if tag is not None else self.tag.text(), foreground, background)


class StatusBanner(QFrame):
    """
    Class: StatusBanner
    Purpose: Outcome of the last request on a tinted panel: a status tag,
             a headline and a one-line summary.
    """

    def __init__(self):
        """
        Function: __init__
        Purpose : Build the tag, headline and summary.
        """
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 14, 20, 14)
        layout.setSpacing(6)
        top = QHBoxLayout()
        top.setSpacing(12)
        self.badge = Badge("Waiting", style.MUTED, style.SURFACE)
        top.addWidget(self.badge)
        self.title = label("No request yet", "cardTitle")
        top.addWidget(self.title, 1)
        layout.addLayout(top)
        self.summary = label("Fill in the form and choose Submit request, or load an example.", wrap=True)
        layout.addWidget(self.summary)
        self._paint(style.MIST, style.MUTED)

    def _paint(self, background, summary_colour):
        """
        Function: _paint
        Purpose : Panel tint and summary colour.
        """
        self.setStyleSheet(f"StatusBanner {{ background: {background}; border-radius: 10px; }}")
        self.summary.setStyleSheet(f"color: {summary_colour}; background: transparent;")
        self.title.setStyleSheet("background: transparent;")

    def show_result(self, title, status, summary):
        """
        Function: show_result
        Purpose : Display a final status with its colours.
        """
        tone = style.STATUS_TONES.get(status, "neutral")
        _, background = style.TONES[tone]
        text = style.STATUS_STYLES.get(status, (None, None, status))[2]
        self._paint(background, style.TEXT)
        self.title.setText(title)
        self.badge.set(text, "white", style.TONE_FILLS.get(tone, style.MUTED))
        self.summary.setText(summary)

    def show_pending(self, text):
        """
        Function: show_pending
        Purpose : Blue "working" state while the pipeline animates.
        """
        self._paint(style.WASH, style.MUTED)
        self.badge.set("Running", "white", style.PRIMARY_STRONG)
        self.title.setText("Processing request")
        self.summary.setText(text)


# -------------------------------------------------------------------
# Request lifecycle stepper
# -------------------------------------------------------------------
class PipelineStepper(QWidget):
    """
    Class: PipelineStepper
    Purpose: Draws Input -> Router -> ANN -> Logic -> CSP -> Search ->
             Response and animates which modules the Router selected,
             which ran, which were skipped and where the pipeline stopped.
    """

    STEPS = [("Input", "Preprocess"), ("Router", "Route"), ("ANN", "Priority"), ("Logic", "Logic / KB"),
             ("CSP", "Schedule"), ("Search", "Navigate"), ("Response", "Respond")]
    RADIUS = 17

    def __init__(self):
        """
        Function: __init__
        Purpose : Idle state and a fixed height.
        """
        super().__init__()
        self.setMinimumHeight(100)
        self.setMinimumWidth(460)
        self.states = {name: "idle" for name, _ in self.STEPS}
        self.notes = {}
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._step)
        self.sequence = []
        self.index = 0
        self.on_finished = None

    def reset(self):
        """
        Function: reset
        Purpose : Back to the idle state.
        """
        self.timer.stop()
        self.sequence, self.index, self.on_finished = [], 0, None
        self.states = {name: "idle" for name, _ in self.STEPS}
        self.notes = {}
        self.update()

    def animate(self, response, on_finished=None):
        """
        Function: animate
        Purpose : Play the request through the pipeline step by step.
        Inputs  : response    - final response dict from the router
                  on_finished - called when the animation ends
        """
        self.reset()
        pipeline, ran, status = response["pipeline"], response["modules_run"], response["status"]
        timings = response.get("details", {}).get("timings_ms", {})
        sequence = [("Input", "stopped" if status == "INVALID" else "done", "invalid" if status == "INVALID" else "")]
        if status != "INVALID":
            sequence.append(("Router", "done", f"{len(pipeline)} module{'s' if len(pipeline) != 1 else ''}"))
            last_module = ran[-1] if ran else None
            stopped = status in ("REJECTED", "UNSCHEDULABLE", "ERROR")
            for name in ("ANN", "Logic", "CSP", "Search"):
                if name not in pipeline:
                    sequence.append((name, "skipped", "not needed"))
                elif name in ran:
                    failed = stopped and name == last_module
                    sequence.append((name, "stopped" if failed else "done",
                                     "stopped" if failed else f"{timings.get(name, 0):.0f} ms"))
                else:
                    sequence.append((name, "skipped", "skipped"))
        else:
            sequence += [(name, "skipped", "") for name in ("Router", "ANN", "Logic", "CSP", "Search")]
        sequence.append(("Response", "done", status.lower()))
        self.sequence, self.on_finished = sequence, on_finished
        self.index = 0
        self._step()

    def _step(self):
        """
        Function: _step
        Purpose : Show one more step: 170 ms for a module that ran, 60 ms
                  for a skipped one.
        """
        if self.index >= len(self.sequence):
            finished, self.on_finished = self.on_finished, None
            if finished:
                finished()
            return
        name, state, note = self.sequence[self.index]
        self.states[name], self.notes[name] = state, note
        self.index += 1
        self.update()
        self.timer.start(170 if state != "skipped" else 60)

    def paintEvent(self, _event):
        """
        Function: paintEvent
        Purpose : Draw every connector, step marker and label.
        """
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        count, radius, y = len(self.STEPS), self.RADIUS, 24
        margin = 46
        spacing = (self.width() - 2 * margin) / (count - 1)
        centres = [margin + index * spacing for index in range(count)]
        for index in range(count - 1):
            right = self.states[self.STEPS[index + 1][0]]
            reached = right in ("done", "stopped")
            pen = QPen(QColor(style.PRIMARY if reached else style.NEUTRAL_MARK), 3)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            if right == "skipped":
                pen.setDashPattern([1.2, 1.8])
            painter.setPen(pen)
            painter.drawLine(QPointF(centres[index] + radius + 6, y), QPointF(centres[index + 1] - radius - 6, y))
        label_font, strong_font, note_font = Fonts.font("body", 9), Fonts.font("semibold", 9), Fonts.font("body", 8.5)
        for position, ((name, text), x) in enumerate(zip(self.STEPS, centres), start=1):
            state = self.states[name]
            centre = QPointF(x, y)
            painter.setPen(Qt.PenStyle.NoPen)
            if state == "done":
                painter.setBrush(QColor(style.WASH))
                painter.drawEllipse(centre, radius + 4, radius + 4)
                painter.setBrush(QColor(style.PRIMARY_STRONG))
                painter.drawEllipse(centre, radius, radius)
                self._mark(painter, "check", x, y, "white")
            elif state == "stopped":
                painter.setBrush(QColor(style.DANGER_LIGHT))
                painter.drawEllipse(centre, radius + 4, radius + 4)
                painter.setBrush(QColor(style.DANGER))
                painter.drawEllipse(centre, radius, radius)
                self._mark(painter, "cross", x, y, "white")
            elif state == "skipped":
                pen = QPen(QColor(style.NEUTRAL_MARK), 1.6)
                pen.setDashPattern([2, 2])
                painter.setPen(pen)
                painter.setBrush(QColor(style.SURFACE))
                painter.drawEllipse(centre, radius, radius)
                self._mark(painter, "dash", x, y, style.SUBTLE)
            else:
                painter.setPen(QPen(QColor(style.NEUTRAL_MARK), 1.6))
                painter.setBrush(QColor(style.SURFACE))
                painter.drawEllipse(centre, radius, radius)
                painter.setFont(Fonts.font("semibold", 9))
                painter.setPen(QColor(style.MUTED))
                painter.drawText(QRectF(x - radius, y - radius, 2 * radius, 2 * radius),
                                 Qt.AlignmentFlag.AlignCenter, str(position))
            emphasised = state in ("done", "stopped")
            painter.setFont(strong_font if emphasised else label_font)
            painter.setPen(QColor(style.DANGER if state == "stopped" else (style.INK if emphasised else style.MUTED)))
            painter.drawText(QRectF(x - 60, y + radius + 6, 120, 20), Qt.AlignmentFlag.AlignCenter, text)
            note = self.notes.get(name)
            if note:
                painter.setFont(note_font)
                painter.setPen(QColor(style.MUTED))
                painter.drawText(QRectF(x - 60, y + radius + 25, 120, 18), Qt.AlignmentFlag.AlignCenter, note)
        painter.end()

    @staticmethod
    def _mark(painter, kind, x, y, colour):
        """
        Function: _mark
        Purpose : Check, cross or dash inside a step circle.
        """
        pen = QPen(QColor(colour), 2.4)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if kind == "check":
            painter.drawPolyline([QPointF(x - 6, y), QPointF(x - 1.5, y + 4.5), QPointF(x + 6, y - 4.5)])
        elif kind == "cross":
            painter.drawLine(QPointF(x - 4.5, y - 4.5), QPointF(x + 4.5, y + 4.5))
            painter.drawLine(QPointF(x + 4.5, y - 4.5), QPointF(x - 4.5, y + 4.5))
        else:
            painter.drawLine(QPointF(x - 4, y), QPointF(x + 4, y))


# -------------------------------------------------------------------
# Tables and text
# -------------------------------------------------------------------
TAG_COLOURS = {"success": style.SUCCESS, "danger": style.DANGER, "warning": style.WARNING, "muted": style.MUTED,
               "accent": style.DEEP}


class Table(QTreeWidget):
    """
    Class: Table
    Purpose: Tree/table view with headings, column widths and coloured
             row tags. With tree_header the first column is a tree
             (proof trees); monospace=True is for logic clauses.
    """

    def __init__(self, columns, widths=None, tree_header=None, monospace=False, rows=8):
        """
        Function: __init__
        Purpose : Create the columns and the look.
        """
        super().__init__()
        self.tree_mode = tree_header is not None
        headers = ([tree_header] if self.tree_mode else []) + list(columns)
        self.setColumnCount(len(headers))
        self.setHeaderLabels(headers)
        self.setRootIsDecorated(self.tree_mode)
        self.setUniformRowHeights(True)
        self.setAlternatingRowColors(not self.tree_mode)
        self.setSelectionMode(QTreeWidget.SelectionMode.SingleSelection)
        self.header().setStretchLastSection(True)
        self.header().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        for index, name in enumerate(headers):
            width = (widths or {}).get(name)
            if width:
                self.setColumnWidth(index, width)
        self.monospace = monospace
        if monospace:
            self.setFont(Fonts.font("mono", 9.5))
        self.setMinimumHeight(40 + rows * 30)

    def clear_rows(self):
        """
        Function: clear_rows
        Purpose : Remove every row.
        """
        self.clear()

    def add(self, values, tags=(), parent=None, text=None, at_top=False):
        """
        Function: add
        Purpose : Append a row (or a child row under parent) and return it.
        """
        cells = ([text or ""] if self.tree_mode else []) + [str(value) for value in values]
        item = QTreeWidgetItem(cells)
        colour = next((TAG_COLOURS[tag] for tag in tags if tag in TAG_COLOURS), None)
        bold = "bold" in tags
        for column in range(len(cells)):
            if colour:
                item.setForeground(column, QBrush(QColor(colour)))
            if bold:
                font = Fonts.font("mono", 9.5) if self.monospace else Fonts.font("semibold", 10)
                font.setBold(self.monospace)
                item.setFont(column, font)
        if parent is not None:
            parent.addChild(item)
            parent.setExpanded(True)
        elif at_top:
            self.insertTopLevelItem(0, item)
        else:
            self.addTopLevelItem(item)
        return item

    def selected_index(self):
        """
        Function: selected_index
        Purpose : Row number of the selected top-level row, or None.
        """
        item = self.currentItem()
        if item is None or not item.isSelected():
            return None
        while item.parent() is not None:
            item = item.parent()
        return self.indexOfTopLevelItem(item)


class ReadOnlyText(QTextBrowser):
    """
    Class: ReadOnlyText
    Purpose: Text panel the program fills with (text, tag) lines; the user
             can select and copy but not edit.
    """

    STYLES = {"heading": f"font-family:'{{semibold}}'; font-size:12pt; color:{style.INK}; margin-top:10px;",
              "muted": f"color:{style.MUTED};", "bold": "font-weight:600;", "success": f"color:{style.SUCCESS};",
              "danger": f"color:{style.DANGER};", "accent": f"color:{style.DEEP};"}

    def __init__(self, monospace=False):
        """
        Function: __init__
        Purpose : Read-only, word-wrapped, optional monospace font.
        """
        super().__init__()
        self.setOpenExternalLinks(False)
        self.monospace = monospace
        self.setFont(Fonts.font("mono", 9.5) if monospace else Fonts.font("body", 10))
        self.document().setDocumentMargin(6)

    def set_lines(self, lines):
        """
        Function: set_lines
        Purpose : Replace the content with (text, tag) pairs or plain strings.
        """
        parts = []
        for line in lines:
            text, tag = (line, None) if isinstance(line, str) else line
            css = self.STYLES.get(tag, "").replace("{semibold}", Fonts.semibold)
            body = html.escape(text) if text else "&nbsp;"
            if self.monospace:
                body = body.replace("  ", "&nbsp;&nbsp;")
            parts.append(f"<p style=\"margin:0 0 4px 0; {css}\">{body}</p>")
        self.setHtml("".join(parts))


# -------------------------------------------------------------------
# Charts and empty states
# -------------------------------------------------------------------
class FigurePanel(QWidget):
    """
    Class: FigurePanel
    Purpose: Embeds a matplotlib Figure (no pyplot) in the Qt window.
    """

    def __init__(self, width=6, height=3.4, minimum_height=180):
        """
        Function: __init__
        Purpose : Create the figure and its Qt canvas.
        """
        super().__init__()
        self.figure = Figure(figsize=(width, height), dpi=100, facecolor=style.SURFACE, layout="tight")
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.canvas.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.canvas)
        self.setMinimumHeight(minimum_height)

    def redraw(self):
        """
        Function: redraw
        Purpose : Refresh the canvas.
        """
        self.canvas.draw_idle()


class Placeholder(QWidget):
    """
    Class: Placeholder
    Purpose: Empty state that says what will appear here and why it is
             empty ("ANN not used for this request ...").
    """

    def __init__(self, title, message):
        """
        Function: __init__
        Purpose : Centred icon, title and message.
        """
        super().__init__()
        layout = QVBoxLayout(self)
        layout.addStretch(1)
        icon = QLabel()
        icon.setPixmap(style.icon_pixmap("layers", style.PRIMARY, 26))
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon)
        self.title = label(title, "cardTitle")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.title)
        self.message = label(message, "muted", wrap=True)
        self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.message.setMinimumHeight(40)
        layout.addWidget(self.message)
        layout.setContentsMargins(40, 0, 40, 0)
        layout.addStretch(2)

    def set(self, title, message):
        """
        Function: set
        Purpose : Change the empty-state text.
        """
        self.title.setText(title)
        self.message.setText(message)


class SwitchablePanel(QStackedWidget):
    """
    Class: SwitchablePanel
    Purpose: Shows either its real content (self.content_layout) or a
             Placeholder.
    """

    def __init__(self, empty_title, empty_message):
        """
        Function: __init__
        Purpose : Create the content page and the placeholder page.
        """
        super().__init__()
        self.content = QWidget()
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.placeholder = Placeholder(empty_title, empty_message)
        self.addWidget(self.placeholder)
        self.addWidget(self.content)

    def show_content(self):
        """
        Function: show_content
        Purpose : Show the real content.
        """
        self.setCurrentWidget(self.content)

    def show_placeholder(self, title=None, message=None):
        """
        Function: show_placeholder
        Purpose : Show the placeholder (optionally with new text).
        """
        if title:
            self.placeholder.set(title, message or "")
        self.setCurrentWidget(self.placeholder)


class SegmentedBar(QWidget):
    """
    Class: SegmentedBar
    Purpose: One whole split into parts (e.g. approved / rejected /
             needs attention): proportional blocks with 4 px corners and a
             2 px surface gap; a part's share is printed inside when it fits.
    """

    def __init__(self):
        """
        Function: __init__
        Purpose : Empty bar with a fixed height.
        """
        super().__init__()
        self.parts = []
        self.setFixedHeight(28)

    def set_parts(self, parts):
        """
        Function: set_parts
        Purpose : parts = [(name, value, colour), ...]; repaint.
        """
        self.parts = [part for part in parts if part[1] > 0]
        names = ", ".join(f"{name} {value}" for name, value, _ in self.parts) or "no data"
        self.setToolTip(names)
        self.setAccessibleName(f"Outcome mix: {names}")
        self.update()

    def paintEvent(self, _event):
        """
        Function: paintEvent
        Purpose : Draw the blocks (or the empty track).
        """
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        total = sum(value for _, value, _ in self.parts)
        if not total:
            painter.setBrush(QColor(style.BAR_IDLE))
            painter.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 4, 4)
            painter.end()
            return
        gap = 2
        usable = self.width() - gap * (len(self.parts) - 1)
        x = 0.0
        painter.setFont(Fonts.font("semibold", 8.5))
        for name, value, colour in self.parts:
            width = usable * value / total
            rect = QRectF(x, 0, width, self.height())
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(colour))
            painter.drawRoundedRect(rect, 4, 4)
            text = f"{value / total:.0%}"
            if painter.fontMetrics().horizontalAdvance(text) + 16 < width:
                painter.setPen(QColor("white"))
                painter.drawText(rect.adjusted(8, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                                 text)
            x += width + gap
        painter.end()


def legend_dot(colour, size=10):
    """
    Function: legend_dot
    Purpose : Small filled circle for chart legends.
    """
    dot = QLabel()
    dot.setFixedSize(size, size)
    dot.setStyleSheet(f"background: {colour}; border-radius: {size // 2}px;")
    return dot


def style_axis(axis, grid_axis=None):
    """
    Function: style_axis
    Purpose : The chart look: no box, a baseline rule, light hairlines.
    """
    axis.set_facecolor(style.SURFACE)
    for side in ("top", "right", "left"):
        axis.spines[side].set_visible(False)
    axis.spines["bottom"].set_color(style.BORDER)
    axis.tick_params(colors=style.MUTED, labelsize=8, length=0, pad=6)
    axis.xaxis.label.set_color(style.MUTED)
    axis.yaxis.label.set_color(style.MUTED)
    if axis.get_title():
        axis.set_title(axis.get_title(), color=style.INK, fontweight="bold")
    if grid_axis:
        axis.grid(axis=grid_axis, color="#E9EDF3", linewidth=0.8)
        axis.set_axisbelow(True)


def pill_bars(axis, labels, values, highlight=None, colours=None, label_format="{:.0%}", width=16,
              horizontal=False):
    """
    Function: pill_bars
    Purpose : Round-ended bars: idle bars in a pale tint, the highlighted
              bar in the accent with a value badge.
    """
    positions = list(range(len(values)))
    peak = max(values) if values else 1
    for position, value, name in zip(positions, values, labels):
        colour = (colours or {}).get(name) or (style.PRIMARY if position == highlight else style.BAR_IDLE)
        points = ([0, value], [position, position]) if horizontal else ([position, position], [0, value])
        axis.plot(*points, color=colour, linewidth=width, solid_capstyle="round", clip_on=True)
        if label_format and (highlight is None or position == highlight):
            text = label_format.format(value)
            badge = dict(boxstyle="round,pad=0.35,rounding_size=0.8", fc=style.PRIMARY_STRONG, ec="none") \
                if position == highlight else None
            anchor = (value, position) if horizontal else (position, value)
            offset = (14, 0) if horizontal else (0, 14)
            axis.annotate(text, anchor, xytext=offset, textcoords="offset points",
                          va="center" if horizontal else "bottom", ha="left" if horizontal else "center",
                          fontsize=8, fontweight="bold", color="white" if badge else style.MUTED, bbox=badge)
    if horizontal:
        axis.set_yticks(positions, labels)
        axis.set_xlim(0, peak * 1.3 if peak else 1)
        axis.set_ylim(-0.7, len(values) - 0.3)
        axis.set_xticks([])
    else:
        axis.set_xticks(positions, labels)
        axis.set_ylim(0, peak * 1.3 if peak else 1)
        axis.set_xlim(-0.7, len(values) - 0.3)


def gauge(axis, parts, centre_text, caption):
    """
    Function: gauge
    Purpose : Three-quarter donut gauge.
    Inputs  : parts - list of (value, colour, hatch) drawn clockwise
    """
    from matplotlib.patches import Wedge

    axis.set_aspect("equal")
    axis.axis("off")
    total = sum(value for value, _, _ in parts) or 1
    start, sweep = 225.0, 270.0
    axis.add_patch(Wedge((0, 0), 1, start - sweep, start, width=0.24, facecolor=style.BAR_IDLE, edgecolor="none"))
    angle = start
    for value, colour, hatch in parts:
        span = sweep * value / total
        if span <= 0:
            continue
        axis.add_patch(Wedge((0, 0), 1, angle - span, angle, width=0.24, facecolor=colour if not hatch else "white",
                             edgecolor=colour if hatch else "white", hatch=hatch, linewidth=1.5 if hatch else 2))
        angle -= span
    axis.text(0, 0.06, centre_text, ha="center", va="center", fontsize=24, fontweight="bold", color=style.INK)
    axis.text(0, -0.3, caption, ha="center", va="center", fontsize=8, color=style.MUTED)
    axis.set_xlim(-1.1, 1.1)
    axis.set_ylim(-0.85, 1.1)


def hline():
    """
    Function: hline
    Purpose : Thin horizontal divider.
    """
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet(f"background: {style.BORDER}; border: none;")
    return line


def bold_font(points=10):
    """
    Function: bold_font
    Purpose : Semibold interface font.
    """
    return Fonts.font("semibold", points)


def process_events():
    """
    Function: process_events
    Purpose : Let Qt repaint during a long synchronous job.
    """
    QApplication.processEvents()


__all__ = ["Badge", "Card", "FigurePanel", "Page", "PageHeader", "PipelineStepper", "Placeholder", "ReadOnlyText",
           "SmoothScrollArea", "StatCard", "StatusBanner", "SwitchablePanel", "Table", "bold_font", "button", "gauge",
           "hline", "install_wheel_guard", "label", "legend_dot", "pill_bars", "process_events", "repolish",
           "style_axis"]
