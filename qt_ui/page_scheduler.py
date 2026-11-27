"""
qt_ui/page_scheduler.py
-----------------------------------------------------------------------
CSP Scheduler - two views:
  1. Exam timetable: the G1..G6 constraint graph from the project
     diagram, solved with AIMA backtracking_search; heuristics (MRV,
     LCV, AC-3, forward checking / MAC) can be switched on and off and
     all configurations compared.
  2. Room bookings: live grid of time slots x rooms. Bookings made by
     Booking / Full-Service requests appear here immediately; click a
     green cell to cancel it.
-----------------------------------------------------------------------
"""

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QGridLayout, QHBoxLayout, QMessageBox, QRadioButton,
                               QTabWidget, QWidget)

import config
from csp_scheduler import (EXAM_CONSTRAINT_EDGES, EXAM_GROUPS, EXAM_PRECEDENCE, SchedulingError,
                           compare_solver_configurations, solve_exam_schedule)
from qt_ui import style
from qt_ui.style import Fonts
from qt_ui.widgets import Card, Page, Table, button, label

# Two triangles of shared-student conflicts side by side (G1-G2-G4 and G3-G5-G6),
# so no card overlaps another and no edge runs underneath a card
GROUP_POSITIONS = {"G1": (0.0, 0.0), "G4": (0.34, 0.0), "G2": (0.17, 1.0), "G3": (0.66, 0.0),
                   "G6": (1.0, 0.0), "G5": (0.83, 1.0)}
# Time slots are ordered (morning -> evening), so they use one blue ramp, light to dark
SLOT_RAMP = ["#C9DAF8", "#8DB2EE", "#4F82E0", "#1F4FC4"]
EDGE_INK = "#5B6578"
# Constraint kinds are told apart by line style (named once in the legend)
EDGE_STYLES = {"students": ("#B9C3D3", None, 1.8, "Shared students"),
               "examiner": (EDGE_INK, [5, 3], 1.6, "Same examiner"),
               "supervisor": (EDGE_INK, [1, 2.5], 2.0, "Same supervisor")}
NODE_SIZE = (132, 60)
CARD_RADIUS = 16


def edge_kind(text):
    """
    Function: edge_kind
    Purpose : Constraint kind of an edge label from csp_scheduler.
    """
    return "examiner" if "examiner" in text else ("supervisor" if "supervisor" in text else "students")


def styled_pen(colour, dash, width):
    """
    Function: styled_pen
    Purpose : Round-capped pen, optionally dashed (dash in line widths).
    """
    pen = QPen(QColor(colour), width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    if dash:
        pen.setDashPattern(dash)
    return pen


class ConstraintGraph(QWidget):
    """
    Class: ConstraintGraph
    Purpose: G1..G6 as cards (name, students, assigned slot with a slot
             colour stripe) joined by constraint edges; precedence is an
             accent arrow. Legends explain the line styles and slot ramp.
    """

    def __init__(self):
        """
        Function: __init__
        Purpose : Empty solution, minimum size.
        """
        super().__init__()
        self.solution = {}
        self.setMinimumHeight(360)

    def set_solution(self, solution):
        """
        Function: set_solution
        Purpose : Show a new assignment.
        """
        self.solution = dict(solution or {})
        self.update()

    def _positions(self):
        """
        Function: _positions
        Purpose : Centre of every group card for the current size.
        """
        width, height = max(self.width(), 420), max(self.height(), 320)
        half_w, half_h = self._card_width() / 2, NODE_SIZE[1] / 2
        top, bottom = 118 + half_h, height - 76 - half_h       # room for the examiner arc and legends
        return {g: QPointF(half_w + 2 + x * (width - 2 * half_w - 4), top + y * (bottom - top))
                for g, (x, y) in GROUP_POSITIONS.items()}

    def _card_width(self):
        """
        Function: _card_width
        Purpose : Card width that leaves a clear gap between neighbouring
                  cards (the top row has four cards across).
        """
        width = max(self.width(), 420)
        # neighbours are about a third of the free width apart; keep 28 px between cards
        return max(96, min(NODE_SIZE[0], (0.32 * width - 28) / 1.32))

    def paintEvent(self, _event):
        """
        Function: paintEvent
        Purpose : Edges first, then the precedence arrow, the cards and the
                  two legends.
        """
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        point = self._positions()
        card_width = self._card_width()
        half_w, half_h = card_width / 2, NODE_SIZE[1] / 2
        for group_a, group_b, text in EXAM_CONSTRAINT_EDGES:
            colour, dash, width, _ = EDGE_STYLES[edge_kind(text)]
            start, end = point[group_a], point[group_b]
            painter.setPen(styled_pen(colour, dash, width))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            path = QPainterPath(start)
            if edge_kind(text) == "examiner":
                lift = start.y() - NODE_SIZE[1] / 2 - 62        # the arc clears every card in the top row
                path = QPainterPath(QPointF(start.x(), start.y() - NODE_SIZE[1] / 2))
                path.cubicTo(QPointF(start.x(), lift), QPointF(end.x(), lift), QPointF(end.x(), end.y() - NODE_SIZE[1] / 2))
            else:
                path.lineTo(end)
            painter.drawPath(path)
        for group_a, group_b, _ in EXAM_PRECEDENCE:
            start, end = point[group_a], point[group_b]
            angle = math.atan2(end.y() - start.y(), end.x() - start.x())
            a = QPointF(start.x() + (half_w + 6) * math.cos(angle), start.y() + (half_w + 6) * math.sin(angle))
            b = QPointF(end.x() - (half_w + 6) * math.cos(angle), end.y() - (half_w + 6) * math.sin(angle))
            painter.setPen(styled_pen(style.PRIMARY, None, 2.2))
            painter.drawLine(a, QPointF(b.x() - 8 * math.cos(angle), b.y() - 8 * math.sin(angle)))
            head = [b, QPointF(b.x() - 11 * math.cos(angle - 0.45), b.y() - 11 * math.sin(angle - 0.45)),
                    QPointF(b.x() - 11 * math.cos(angle + 0.45), b.y() - 11 * math.sin(angle + 0.45))]
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(style.PRIMARY))
            painter.drawPolygon(QPolygonF(head))

        for group, centre in point.items():
            value = self.solution.get(group)
            rect = QRectF(centre.x() - half_w, centre.y() - half_h, card_width, NODE_SIZE[1])
            painter.setPen(QPen(QColor(style.CARD_EDGE), 1))
            painter.setBrush(QColor(style.SURFACE))
            painter.drawRoundedRect(rect, CARD_RADIUS, CARD_RADIUS)
            if value:
                stripe = QPainterPath()
                stripe.addRoundedRect(rect, CARD_RADIUS, CARD_RADIUS)
                painter.save()
                painter.setClipPath(stripe)
                painter.fillRect(QRectF(rect.left(), rect.top(), 7, rect.height()),
                                 QColor(SLOT_RAMP[config.TIME_SLOTS.index(value[0])]))
                painter.restore()
            painter.setFont(Fonts.font("semibold", 11))
            painter.setPen(QColor(style.INK))
            painter.drawText(QRectF(rect.left() + 16, rect.top() + 8, 40, 22), Qt.AlignmentFlag.AlignVCenter, group)
            painter.setFont(Fonts.font("body", 8.5))
            painter.setPen(QColor(style.MUTED))
            painter.drawText(QRectF(rect.left() + 46, rect.top() + 8, rect.width() - 54, 22),
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                             f"{EXAM_GROUPS[group]} students" if card_width >= 124 else f"{EXAM_GROUPS[group]} st.")
            painter.setFont(Fonts.font("semibold", 9))
            painter.setPen(QColor(style.DEEP if value else style.SUBTLE))
            painter.drawText(QRectF(rect.left() + 16, rect.top() + 32, rect.width() - 24, 20),
                             Qt.AlignmentFlag.AlignVCenter, value[0] if value else "unassigned")
        self._draw_legends(painter)
        painter.end()

    def _draw_legends(self, painter):
        """
        Function: _draw_legends
        Purpose : Line-style legend (left) and slot ramp legend (right).
        """
        small = Fonts.font("body", 8.5)
        metrics = QFontMetricsF(small)
        painter.setFont(small)
        y = self.height() - 14
        x = 2.0
        entries = [EDGE_STYLES[kind] for kind in ("students", "examiner", "supervisor")]
        needed = sum(32 + metrics.horizontalAdvance(text) + 22 for *_, text in entries) + 150
        if needed > self.width():                                  # narrow: legend on two rows
            y -= 20
        for index, (colour, dash, width, text) in enumerate(entries):
            if needed > self.width() and index == 2:
                x, y = 2.0, y + 20
            painter.setPen(styled_pen(colour, dash, width))
            painter.drawLine(QPointF(x, y), QPointF(x + 26, y))
            painter.setPen(QColor(style.TEXT))
            painter.drawText(QPointF(x + 32, y + 4), text)
            x += 32 + metrics.horizontalAdvance(text) + 22
        painter.setPen(styled_pen(style.PRIMARY, None, 2.2))
        painter.drawLine(QPointF(x, y), QPointF(x + 20, y))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(style.PRIMARY))
        painter.drawPolygon(QPolygonF([QPointF(x + 27, y), QPointF(x + 19, y - 4.5), QPointF(x + 19, y + 4.5)]))
        painter.setPen(QColor(style.TEXT))
        painter.drawText(QPointF(x + 34, y + 4), "Must come first")

        right = self.width() - 2.0
        for index in reversed(range(len(config.TIME_SLOTS))):
            slot = config.TIME_SLOTS[index]
            width = metrics.horizontalAdvance(slot)
            painter.setPen(QColor(style.TEXT))
            painter.drawText(QPointF(right - width, 18), slot)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(SLOT_RAMP[index]))
            painter.drawRoundedRect(QRectF(right - width - 18, 8, 12, 12), 3, 3)
            right -= width + 18 + 16
        painter.setPen(QColor(style.MUTED))
        caption = "Slot"
        painter.drawText(QPointF(right - metrics.horizontalAdvance(caption), 18), caption)


class BookingGrid(QWidget):
    """
    Class: BookingGrid
    Purpose: Occupancy grid (time slots x rooms) from the live
             CampusScheduler; user bookings can be clicked to cancel.
    """

    def __init__(self, scheduler_source, on_cancel):
        """
        Function: __init__
        Purpose : Remember where to read bookings and the cancel callback.
        """
        super().__init__()
        self.scheduler_source = scheduler_source
        self.on_cancel = on_cancel
        self.cells = {}
        self.setMinimumHeight(420)
        self.setMouseTracking(True)

    def paintEvent(self, _event):
        """
        Function: paintEvent
        Purpose : Draw headers, every cell and the legend.
        """
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        scheduler = self.scheduler_source()
        rooms, slots = list(config.ROOMS), config.TIME_SLOTS
        width, height = max(self.width(), 700), max(self.height(), 300)
        left, top = 110, 56
        cell_w, cell_h = (width - left - 10) / len(rooms), (height - top - 44) / len(slots)
        strong, small = Fonts.font("semibold", 9), Fonts.font("body", 8.5)
        for column, room in enumerate(rooms):
            info = config.ROOMS[room]
            x = left + column * cell_w
            painter.setFont(strong)
            painter.setPen(QColor(style.TEXT))
            painter.drawText(QRectF(x, 4, cell_w, 20), Qt.AlignmentFlag.AlignCenter, room.replace("_", " "))
            painter.setFont(small)
            painter.setPen(QColor(style.MUTED))
            painter.drawText(QRectF(x, 24, cell_w, 18), Qt.AlignmentFlag.AlignCenter,
                             f"{info['type']}, {info['capacity']} seats")
        self.cells = {}
        for row, slot in enumerate(slots):
            y = top + row * cell_h
            painter.setFont(strong)
            painter.setPen(QColor(style.TEXT))
            painter.drawText(QRectF(0, y, left - 12, cell_h), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                             slot)
            for column, room in enumerate(rooms):
                key = (slot, room)
                kind = scheduler.booking_kind.get(key, "free")
                fill, text_colour = style.BOOKING_COLOURS[kind]
                rect = QRectF(left + column * cell_w + 3, y + 3, cell_w - 6, cell_h - 6)
                painter.setPen(QPen(QColor(style.BORDER if kind == "free" else fill), 1))
                painter.setBrush(QColor(fill))
                painter.drawRoundedRect(rect, 6, 6)
                painter.setFont(small)
                painter.setPen(QColor(text_colour))
                text = scheduler.occupied.get(key, "free").replace(" (", "\n(")
                painter.drawText(rect.adjusted(6, 2, -6, -2), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                                 text)
                if kind == "user":
                    self.cells[key] = rect
        x, y = float(left), height - 18
        metrics = QFontMetricsF(small)
        painter.setFont(small)
        for kind, text in (("exam", "exam (CSP timetable)"), ("fixed", "fixed weekly booking"),
                           ("user", "booked by a request"), ("free", "free")):
            fill, _ = style.BOOKING_COLOURS[kind]
            painter.setPen(QPen(QColor(style.INPUT_BORDER), 1))
            painter.setBrush(QColor(fill))
            painter.drawRoundedRect(QRectF(x, y - 6, 14, 12), 3, 3)
            painter.setPen(QColor(style.MUTED))
            painter.drawText(QPointF(x + 20, y + 4), text)
            x += 20 + metrics.horizontalAdvance(text) + 24
        painter.end()

    def _cell_at(self, point):
        """
        Function: _cell_at
        Purpose : (slot, room) of the user booking under a point, or None.
        """
        return next((key for key, rect in self.cells.items() if rect.contains(point)), None)

    def mouseMoveEvent(self, event):
        """
        Function: mouseMoveEvent
        Purpose : Hand cursor over cancellable bookings.
        """
        over = self._cell_at(event.position()) is not None
        self.setCursor(Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, event):
        """
        Function: mousePressEvent
        Purpose : Ask to cancel the clicked user booking.
        """
        key = self._cell_at(event.position())
        if key and event.button() == Qt.MouseButton.LeftButton:
            self.on_cancel(*key)


class SchedulerPage(Page):
    """
    Class: SchedulerPage
    Purpose: Visual front end of the CSP module.
    """

    def __init__(self, app):
        """
        Function: __init__
        Purpose : Header, KPI row and the two tabs.
        """
        super().__init__(app, "CSP scheduler",
                         "Constraint satisfaction with AIMA csp.py. CSP only runs after Logic/KB has approved a "
                         "request; here you can explore the solver directly.")
        self.header.add_button("Compare configurations", self.compare)
        self.header.add_button("Solve timetable", self.solve, primary=True)
        self.stats = self.add_stats([("groups", "Exam groups", "G1 to G6"), ("rooms", "Rooms", "bookable"),
                                     ("slots", "Time slots", "per day"), ("effort", "Search effort", "solve to measure")])
        self.stats["groups"].set(len(EXAM_GROUPS))
        self.stats["rooms"].set(len(config.ROOMS))
        self.stats["slots"].set(len(config.TIME_SLOTS))
        self.stats["effort"].set("–")
        tabs = QTabWidget()
        tabs.setDocumentMode(True)
        tabs.addTab(self._build_exam_tab(), "Exam timetable, G1 to G6")
        tabs.addTab(self._build_booking_tab(), "Room bookings")
        self.column.addWidget(tabs, 1)
        app.subscribe("request_processed", lambda _: self.bookings.update())
        QTimer.singleShot(150, self.solve)

    # ---------------------------------------------------------------
    # Exam timetable tab
    # ---------------------------------------------------------------
    def _build_exam_tab(self):
        """
        Function: _build_exam_tab
        Purpose : Graph + solver controls on top, timetable and comparison below.
        """
        tab = QWidget()
        grid = QGridLayout(tab)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(20)
        graph_card = Card("Constraint graph", "Every pair also may not share a room in the same slot.", padding=16)
        self.graph = ConstraintGraph()
        graph_card.body_layout.addWidget(self.graph)
        grid.addWidget(graph_card, 0, 0)

        controls = Card("Solver", padding=16)
        body = controls.body_layout
        body.addWidget(label("Algorithm", "field"))
        row = QHBoxLayout()
        self.algorithm = QButtonGroup(self)
        for value, text in (("backtracking", "Backtracking"), ("min_conflicts", "Min-conflicts (local search)")):
            radio = QRadioButton(text)
            radio.setProperty("value", value)
            radio.setChecked(value == "backtracking")
            self.algorithm.addButton(radio)
            row.addWidget(radio)
        row.addStretch(1)
        body.addLayout(row)
        body.addSpacing(6)
        body.addWidget(label("Heuristics", "field"))
        row = QHBoxLayout()
        self.options = {}
        for key, text in (("use_mrv", "MRV"), ("use_lcv", "LCV"), ("use_ac3", "AC-3 before search")):
            self.options[key] = QCheckBox(text)
            self.options[key].setChecked(True)
            row.addWidget(self.options[key])
        row.addStretch(1)
        body.addLayout(row)
        body.addWidget(label("MRV: most constrained variable first. LCV: least constraining value first.", "muted",
                             wrap=True))
        body.addSpacing(6)
        body.addWidget(label("Inference", "field"))
        row = QHBoxLayout()
        self.inference = QButtonGroup(self)
        for value, text in (("forward_checking", "Forward checking"), ("mac", "MAC"), ("none", "None")):
            radio = QRadioButton(text)
            radio.setProperty("value", value)
            radio.setChecked(value == "forward_checking")
            self.inference.addButton(radio)
            row.addWidget(radio)
        row.addStretch(1)
        body.addLayout(row)
        body.addSpacing(10)
        self.result_box = label("", wrap=True)
        self.result_box.setProperty("well", True)
        self.result_box.setStyleSheet(f"background: {style.SURFACE_ALT}; border: 1px solid {style.BORDER}; "
                                      "border-radius: 8px; padding: 10px 12px;")
        body.addWidget(self.result_box)
        body.addStretch(1)
        grid.addWidget(controls, 0, 1)

        timetable_card = Card("Timetable", padding=16)
        self.timetable = Table(("Group", "Students", "Slot", "Room", "Building"),
                               widths={"Group": 70, "Students": 80, "Slot": 110, "Room": 130}, rows=6)
        timetable_card.body_layout.addWidget(self.timetable)
        grid.addWidget(timetable_card, 1, 0)
        comparison_card = Card("Solver comparison", padding=16)
        self.comparison = Table(("Configuration", "Assignments", "Backtracks", "AC-3 pruned"),
                                widths={"Configuration": 170, "Assignments": 96, "Backtracks": 90}, rows=6)
        comparison_card.body_layout.addWidget(self.comparison)
        grid.addWidget(comparison_card, 1, 1)
        grid.setColumnStretch(0, 3)
        grid.setColumnStretch(1, 2)
        return tab

    @staticmethod
    def _checked_value(group):
        """
        Function: _checked_value
        Purpose : The "value" property of the checked radio button.
        """
        checked = group.checkedButton()
        return checked.property("value") if checked else None

    def solve(self):
        """
        Function: solve
        Purpose : Solve the exam CSP with the chosen settings.
        """
        options = {key: box.isChecked() for key, box in self.options.items()}
        options.update(inference=self._checked_value(self.inference), algorithm=self._checked_value(self.algorithm))
        try:
            result = solve_exam_schedule(**options)
        except SchedulingError as error:
            self.graph.set_solution({})
            self.result_box.setText(str(error))
            return
        self.graph.set_solution(result["solution"])
        self.timetable.clear_rows()
        for _, row in result["schedule"].iterrows():
            self.timetable.add(tuple(row))
        stats = result["statistics"]
        violations = len(result["violations"])
        self.stats["effort"].set(f"{stats['assignments']} steps", f"{stats['backtracks']} backtracks",
                                 "success" if not violations else "danger")
        verdict = "All constraints satisfied" if not violations else f"Constraint violations: {violations}"
        self.result_box.setText(f"{stats['assignments']} assignments, {stats['backtracks']} backtracks, "
                                f"{stats['ac3_pruned']} pruned by AC-3, {float(stats['milliseconds']):.1f} ms\n{verdict}")

    def compare(self):
        """
        Function: compare
        Purpose : Run every configuration on the same CSP.
        """
        self.comparison.clear_rows()
        frame = compare_solver_configurations()
        fewest = frame["Assignments"].min()
        for _, row in frame.iterrows():
            self.comparison.add((row["Configuration"], row["Assignments"], row["Backtracks"], row["AC-3 pruned"]),
                                tags=("success",) if row["Assignments"] == fewest else ())

    # ---------------------------------------------------------------
    # Room bookings tab
    # ---------------------------------------------------------------
    def _build_booking_tab(self):
        """
        Function: _build_booking_tab
        Purpose : Booking grid, legend and actions.
        """
        card = Card("Rooms by time slot", padding=16)
        card.header_actions.addWidget(button("Reset user bookings", self._reset_bookings, small=True))
        self.booking_message = label("Green cells were booked through requests. Click one to cancel it.", "muted")
        card.body_layout.addWidget(self.booking_message)
        self.bookings = BookingGrid(lambda: self.app.system.scheduler, self._cancel)
        card.body_layout.addWidget(self.bookings, 1)
        return card

    def _say(self, text, colour):
        """
        Function: _say
        Purpose : Message above the booking grid.
        """
        self.booking_message.setText(text)
        self.booking_message.setStyleSheet(f"color: {colour};")

    def _cancel(self, slot, room):
        """
        Function: _cancel
        Purpose : Cancel one user booking after confirmation.
        """
        owner = self.app.system.scheduler.occupied.get((slot, room))
        answer = QMessageBox.question(self, "Cancel booking", f"Cancel '{owner}' in {room} at {slot}?")
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.app.system.scheduler.cancel(slot, room)
        except SchedulingError as error:
            self._say(str(error), style.DANGER)
            return
        self._say(f"Cancelled {room} at {slot}.", style.SUCCESS)
        self.bookings.update()

    def _reset_bookings(self):
        """
        Function: _reset_bookings
        Purpose : Remove all bookings made by requests.
        """
        answer = QMessageBox.question(self, "Reset bookings", "Remove every booking made through requests?")
        if answer == QMessageBox.StandardButton.Yes:
            self.app.system.scheduler.reset()
            self._say("All request bookings removed.", style.MUTED)
            self.bookings.update()

    def on_show(self):
        """
        Function: on_show
        Purpose : Repaint the booking grid with the latest bookings.
        """
        self.bookings.update()
