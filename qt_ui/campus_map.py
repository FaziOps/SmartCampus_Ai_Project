"""
qt_ui/campus_map.py
-----------------------------------------------------------------------
Interactive drawing of the campus graph (the same AIMA UndirectedGraph
used by the Search module), painted with QPainter. It highlights a
route, numbers the buildings in the order a search expanded them,
animates a search and reports clicks on buildings.
-----------------------------------------------------------------------
"""

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from qt_ui import style
from qt_ui.style import Fonts


# Where each building is DRAWN (0-1 across, 0-1 down). The search itself still
# uses the diagram coordinates in search_navigation.py for A*'s heuristic; this
# only spaces the drawing so that no road runs under a building, roads meeting
# at a building leave it at clearly different angles (Science Block has five)
# and every road has room for its cost badge.
DISPLAY_LAYOUT = {
    "Admin_Block": (0.24, 0.00), "Student_Services": (0.60, 0.00), "Exam_Hall": (0.80, 0.22),
    "Seminar_Room": (0.98, 0.44), "Main_Gate": (0.04, 0.30), "Parking": (0.30, 0.30),
    "Library": (0.60, 0.52), "AI_Lab": (0.97, 0.80), "Bus_Stop": (0.03, 0.62),
    "Medical_Center": (0.08, 0.86), "Hostel": (0.30, 1.00), "Cafeteria": (0.52, 0.86),
    "Science_Block": (0.76, 1.00),
}


class CampusMap(QWidget):
    """
    Class: CampusMap
    Purpose: Scales the diagram coordinates to the widget size and draws
             edges (with costs), buildings, a route and search progress.
    """

    NODE_HEIGHT = 30

    def __init__(self, campus_map, on_node_click=None, minimum_height=300):
        """
        Function: __init__
        Purpose : Store the map, measure the building labels.
        """
        super().__init__()
        self.campus_map = campus_map
        self.on_node_click = on_node_click
        self.label_font = Fonts.font("body", 8.5)
        self.small_font = Fonts.font("semibold", 7.5)
        metrics = QFontMetricsF(Fonts.font("semibold", 8.5))
        self.node_widths = {node: metrics.horizontalAdvance(node.replace("_", " ")) + 20
                            for node in campus_map.coordinates}
        self.node_width = max(self.node_widths.values())
        self.route, self.expanded = [], []
        self.source = self.destination = None
        self.heuristic_labels = {}
        self.caption = ""
        self.node_rects = {}
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._animation_step)
        self.animation = None
        self.setMinimumHeight(minimum_height)
        self.setMouseTracking(True)

    # ---------------------------------------------------------------
    # Public API
    # ---------------------------------------------------------------
    def show_route(self, route=None, expanded=None, source=None, destination=None, caption=""):
        """
        Function: show_route
        Purpose : Set what to highlight and repaint.
        """
        self.stop_animation()
        self.route = list(route or [])
        self.expanded = list(expanded or [])
        self.source = source or (self.route[0] if self.route else None)
        self.destination = destination or (self.route[-1] if self.route else None)
        self.caption = caption
        self.update()

    def set_heuristic_labels(self, labels):
        """
        Function: set_heuristic_labels
        Purpose : Show h(n) under every building (empty dict hides them).
        """
        self.heuristic_labels = dict(labels or {})
        self.update()

    def animate_search(self, expanded_order, route, source, destination, caption="", delay=380):
        """
        Function: animate_search
        Purpose : Reveal the expanded buildings one by one, then the route.
        """
        self.stop_animation()
        self.route, self.expanded = [], []
        self.source, self.destination, self.caption = source, destination, caption
        self.animation = {"order": list(expanded_order), "route": list(route), "caption": caption, "index": 0}
        self._animation_step()
        self.timer.start(delay)

    def stop_animation(self):
        """
        Function: stop_animation
        Purpose : Cancel a running animation.
        """
        self.timer.stop()
        self.animation = None

    def _animation_step(self):
        """
        Function: _animation_step
        Purpose : One animation frame.
        """
        state = self.animation
        if state is None:
            self.timer.stop()
            return
        order, index = state["order"], state["index"]
        if index < len(order):
            self.expanded = order[:index + 1]
            self.caption = (f"{state['caption']}: expanding {order[index].replace('_', ' ')}, "
                            f"step {index + 1} of {len(order)}")
            state["index"] += 1
        else:
            self.route, self.caption = state["route"], state["caption"]
            self.stop_animation()
        self.update()

    # ---------------------------------------------------------------
    # Geometry
    # ---------------------------------------------------------------
    def _layout(self):
        """
        Function: _layout
        Purpose : Pixel position of every building for the current size.
        """
        width, height = max(self.width(), 300), max(self.height(), 220)
        if set(self.campus_map.coordinates) <= set(DISPLAY_LAYOUT):
            margin_x, margin_top, margin_bottom = self.node_width / 2 + 8, 56, 44
            return {node: QPointF(margin_x + fx * (width - 2 * margin_x),
                                  margin_top + fy * (height - margin_top - margin_bottom))
                    for node, (fx, fy) in DISPLAY_LAYOUT.items() if node in self.campus_map.coordinates}
        xs = [x for x, _ in self.campus_map.coordinates.values()]
        ys = [y for _, y in self.campus_map.coordinates.values()]
        margin_x, margin_top, margin_bottom = self.node_width / 2 + 12, 52, 44
        scale_x = (width - 2 * margin_x) / max(max(xs) - min(xs), 1)
        scale_y = (height - margin_top - margin_bottom) / max(max(ys) - min(ys), 1)
        positions = {node: [margin_x + (x - min(xs)) * scale_x, margin_top + (max(ys) - y) * scale_y]
                     for node, (x, y) in self.campus_map.coordinates.items()}
        self._separate(positions, (margin_top, height - margin_bottom), width)
        return {node: QPointF(x, y) for node, (x, y) in positions.items()}

    def _separate(self, positions, vertical_bounds, width, gap=34, rounds=60):
        """
        Function: _separate
        Purpose : Push apart buildings whose boxes overlap (e.g. Bus Stop and
                  Medical Center sit one grid unit apart) and leave room for
                  a cost badge between neighbours, moving each pair
                  along the axis that needs the smaller shift, and keep
                  every box inside the drawing area.
        """
        nodes = list(positions)
        top, bottom = vertical_bounds
        for _ in range(rounds):
            moved = False
            for index, a in enumerate(nodes):
                for b in nodes[index + 1:]:
                    (ax, ay), (bx, by) = positions[a], positions[b]
                    overlap_x = (self.node_widths[a] + self.node_widths[b]) / 2 + gap - abs(ax - bx)
                    overlap_y = self.NODE_HEIGHT + gap / 2 - abs(ay - by)
                    if overlap_x <= 0 or overlap_y <= 0:
                        continue
                    moved = True
                    if overlap_x < overlap_y:                 # move along the axis needing less shift
                        shift = overlap_x / 2 * (1 if bx >= ax else -1)
                        positions[a][0] -= shift
                        positions[b][0] += shift
                    else:
                        shift = overlap_y / 2 * (1 if by >= ay else -1)
                        positions[a][1] -= shift
                        positions[b][1] += shift
            for node in nodes:
                half = self.node_widths[node] / 2 + 4
                positions[node][0] = min(max(positions[node][0], half), width - half)
                positions[node][1] = min(max(positions[node][1], top), bottom)
            if not moved:
                break

    @staticmethod
    def _distance_to_segment(point, start, end):
        """
        Function: _distance_to_segment
        Purpose : Shortest pixel distance from a point to a line segment.
        """
        ax, ay, bx, by = start.x(), start.y(), end.x(), end.y()
        length_squared = (bx - ax) ** 2 + (by - ay) ** 2
        if length_squared == 0:
            return math.hypot(point.x() - ax, point.y() - ay)
        t = max(0, min(1, ((point.x() - ax) * (bx - ax) + (point.y() - ay) * (by - ay)) / length_squared))
        return math.hypot(point.x() - (ax + t * (bx - ax)), point.y() - (ay + t * (by - ay)))

    def _edge_bends(self, positions):
        """
        Function: _edge_bends
        Purpose : How much each road must bow sideways so that no two roads
                  lie on top of each other: a road that would run through
                  another building bows around it, and of two roads leaving
                  the same building at almost the same angle, the longer
                  one bows away from the shorter.
        Returns : {(node_a, node_b): (offset in pixels, point to bow away from or None)}
        """
        bends = {}
        for node_a, node_b, _ in self.campus_map.edges:
            start, end = positions[node_a], positions[node_b]
            blocked = any(self._distance_to_segment(point, start, end) < self.NODE_HEIGHT * 0.9
                          for name, point in positions.items() if name not in (node_a, node_b))
            if blocked:
                length = math.hypot(end.x() - start.x(), end.y() - start.y())
                bends[(node_a, node_b)] = (min(70, length * 0.22), None)
        by_node, straight = {}, set()
        for node_a, node_b, _ in self.campus_map.edges:
            by_node.setdefault(node_a, []).append((node_a, node_b))
            by_node.setdefault(node_b, []).append((node_a, node_b))
        for node, edges in by_node.items():
            for index, first in enumerate(edges):
                for second in edges[index + 1:]:
                    angle_first = self._angle_from(positions, node, first)
                    angle_second = self._angle_from(positions, node, second)
                    difference = abs((angle_first - angle_second + math.pi) % (2 * math.pi) - math.pi)
                    if difference < math.radians(18):
                        longer, shorter = sorted((first, second), key=lambda edge: self._length(positions, edge),
                                                 reverse=True)
                        away = positions[shorter[1] if shorter[0] == node else shorter[0]]
                        bends[longer] = (max(72, bends.get(longer, (0, None))[0]), away)
                        straight.add(shorter)
        for edge in straight:                     # the shorter of a close pair stays straight
            if edge in bends and bends[edge][1] is None:
                del bends[edge]
        return bends

    @staticmethod
    def _angle_from(positions, node, edge):
        """
        Function: _angle_from
        Purpose : Direction in which a road leaves one of its buildings.
        """
        other = edge[1] if edge[0] == node else edge[0]
        return math.atan2(positions[other].y() - positions[node].y(), positions[other].x() - positions[node].x())

    @staticmethod
    def _length(positions, edge):
        """
        Function: _length
        Purpose : Straight-line pixel length of a road.
        """
        start, end = positions[edge[0]], positions[edge[1]]
        return math.hypot(end.x() - start.x(), end.y() - start.y())

    def _edge_path(self, positions, node_a, node_b, bend_spec):
        """
        Function: _edge_path
        Purpose : Straight road, or one bowed sideways (away from a
                  neighbouring road, else towards the side with more space).
        """
        bend = bend_spec[0] if bend_spec else 0
        start, end = positions[node_a], positions[node_b]
        path = QPainterPath(start)
        if not bend:
            path.lineTo(end)
            return path
        middle = QPointF((start.x() + end.x()) / 2, (start.y() + end.y()) / 2)
        dx, dy = end.x() - start.x(), end.y() - start.y()
        length = math.hypot(dx, dy) or 1
        normal = QPointF(-dy / length, dx / length)
        options = [QPointF(middle.x() + sign * normal.x() * bend * scale, middle.y() + sign * normal.y() * bend * scale)
                   for sign in (1, -1) for scale in (2, 3.2)]

        others = [(positions[a], positions[b]) for a, b, _ in self.campus_map.edges
                  if {a, b} != {node_a, node_b}]

        def crowding(control):
            """
            Function: crowding
            Purpose : How close the bowed road would pass to other buildings
                      and other roads (sampled along the curve; lower is better).
            """
            total = 0.0
            for share in (0.2, 0.35, 0.5, 0.65, 0.8):
                u = 1 - share
                sample = QPointF(u * u * start.x() + 2 * u * share * control.x() + share * share * end.x(),
                                 u * u * start.y() + 2 * u * share * control.y() + share * share * end.y())
                total += sum(1 / max(math.hypot(sample.x() - p.x(), sample.y() - p.y()), 8)
                             for name, p in positions.items() if name not in (node_a, node_b))
                total += sum(1 / max(self._distance_to_segment(sample, a, b), 6) for a, b in others)
                total += sum(10 for name, rect in self.node_rects.items()       # under a building: never
                             if name not in (node_a, node_b) and rect.adjusted(-6, -6, 6, 6).contains(sample))
                if not 8 <= sample.y() <= self.height() - 8:
                    total += 10
            return total

        control = min(options, key=lambda c: crowding(c) + 0.004 * math.hypot(c.x() - middle.x(), c.y() - middle.y()))
        control.setX(min(max(control.x(), 8), self.width() - 8))
        control.setY(min(max(control.y(), 8), self.height() - 8))
        path.quadTo(control, end)
        return path

    def _badge_point(self, path, taken):
        """
        Function: _badge_point
        Purpose : A spot on the road for its cost badge that touches no
                  building and no other badge (tries the middle first).
        """
        for share in (0.5, 0.42, 0.58, 0.34, 0.66, 0.27, 0.73, 0.2, 0.8):
            point = path.pointAtPercent(share)
            box = QRectF(point.x() - 13, point.y() - 13, 26, 26)
            if any(box.intersects(rect.adjusted(-3, -3, 3, 3)) for rect in self.node_rects.values()):
                continue
            if any(math.hypot(point.x() - other.x(), point.y() - other.y()) < 24 for other in taken):
                continue
            return point
        middle = path.pointAtPercent(0.5)                 # no room on the road: sit just beside it
        angle = math.radians(path.angleAtPercent(0.5))
        normal = QPointF(-math.sin(angle), -math.cos(angle))
        for distance in (14, -14, 20, -20):
            point = QPointF(middle.x() + normal.x() * distance, middle.y() + normal.y() * distance)
            box = QRectF(point.x() - 11, point.y() - 11, 22, 22)
            if not any(box.intersects(rect) for rect in self.node_rects.values()) and                     not any(math.hypot(point.x() - other.x(), point.y() - other.y()) < 22 for other in taken):
                return point
        return middle

    # ---------------------------------------------------------------
    # Painting
    # ---------------------------------------------------------------
    def paintEvent(self, _event):
        """
        Function: paintEvent
        Purpose : Draw the whole map in its current highlight state.
        """
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        positions = self._layout()
        route_edges = {frozenset(pair) for pair in zip(self.route, self.route[1:])}
        rank = {}
        for index, node in enumerate(self.expanded):
            rank.setdefault(node, index + 1)

        half_h = self.NODE_HEIGHT / 2
        self.node_rects = {node: QRectF(centre.x() - self.node_widths[node] / 2, centre.y() - half_h,
                                        self.node_widths[node], self.NODE_HEIGHT)
                           for node, centre in positions.items()}
        bends = self._edge_bends(positions)
        badges, taken = [], []
        for node_a, node_b, cost in self.campus_map.edges:
            path = self._edge_path(positions, node_a, node_b, bends.get((node_a, node_b)))
            on_route = frozenset((node_a, node_b)) in route_edges
            pen = QPen(QColor(style.PRIMARY if on_route else style.NEUTRAL_MARK), 4 if on_route else 1.4)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
            point = self._badge_point(path, taken)
            taken.append(point)
            badges.append((point, cost, on_route))
        for point, cost, on_route in badges:          # badges above every road
            painter.setPen(QPen(QColor(style.PRIMARY if on_route else style.NEUTRAL_MARK), 1))
            painter.setBrush(QColor(style.PRIMARY if on_route else style.SURFACE))
            painter.drawEllipse(point, 10, 10)
            painter.setFont(self.small_font)
            painter.setPen(QColor("white" if on_route else style.MUTED))
            painter.drawText(QRectF(point.x() - 10, point.y() - 10, 20, 20), Qt.AlignmentFlag.AlignCenter, str(cost))

        for node, centre in positions.items():
            rect = self.node_rects[node]
            fill, edge, text, width, font = style.SURFACE, style.INPUT_BORDER, style.TEXT, 1, self.label_font
            if node in rank:
                fill, edge = style.WARNING_LIGHT, style.WARNING_EDGE
            if node in self.route:
                fill, edge, text, width = style.WASH, style.PRIMARY, style.DEEP, 2
                font = Fonts.font("semibold", 8.5)
            if node == self.source:
                fill, edge, text, width = style.INK, style.INK, "white", 2
            if node == self.destination:
                fill, edge, text, width = style.PRIMARY, style.PRIMARY, "white", 2
            painter.setPen(QPen(QColor(edge), width))
            painter.setBrush(QColor(fill))
            painter.drawRoundedRect(rect, self.NODE_HEIGHT / 2, self.NODE_HEIGHT / 2)   # pill
            painter.setFont(font)
            painter.setPen(QColor(text))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, node.replace("_", " "))
            if node in rank:
                badge = QPointF(rect.right() - 2, rect.top() + 1)
                painter.setPen(QPen(QColor(style.SURFACE), 2))
                painter.setBrush(QColor(style.WARNING))
                painter.drawEllipse(badge, 9, 9)
                painter.setFont(self.small_font)
                painter.setPen(QColor("white"))
                painter.drawText(QRectF(badge.x() - 9, badge.y() - 9, 18, 18), Qt.AlignmentFlag.AlignCenter,
                                 str(rank[node]))
            if node in self.heuristic_labels:
                painter.setFont(Fonts.font("body", 7.5))
                painter.setPen(QColor(style.MUTED))
                painter.drawText(QRectF(rect.left() - 20, rect.bottom() + 1, rect.width() + 40, 16),
                                 Qt.AlignmentFlag.AlignCenter, f"h = {self.heuristic_labels[node]:.2f}")

        if self.caption:
            painter.setFont(self.label_font)
            painter.setPen(QColor(style.MUTED))
            painter.drawText(QRectF(4, self.height() - 34, self.width() - 8, 32),
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap,
                             self.caption)
        self._draw_legend(painter)
        painter.end()

    def _draw_legend(self, painter):
        """
        Function: _draw_legend
        Purpose : Small legend in the top-right corner.
        """
        items = [(style.INK, style.INK, "start"), (style.PRIMARY, style.PRIMARY, "goal"),
                 (style.WASH, style.PRIMARY, "route"), (style.WARNING_LIGHT, style.WARNING_EDGE, "expanded")]
        painter.setFont(self.label_font)
        metrics = QFontMetricsF(self.label_font)
        x, y, box = self.width() - 4, 14, 12
        for fill, edge, text in reversed(items):
            text_width = metrics.horizontalAdvance(text)
            painter.setPen(QColor(style.MUTED))
            painter.drawText(QRectF(x - text_width, y - 9, text_width, 18), Qt.AlignmentFlag.AlignVCenter, text)
            left = x - text_width - 6
            painter.setPen(QPen(QColor(edge), 1))
            painter.setBrush(QColor(fill))
            painter.drawRoundedRect(QRectF(left - box, y - box / 2, box, box), 3, 3)
            x = left - box - 16

    # ---------------------------------------------------------------
    # Mouse
    # ---------------------------------------------------------------
    def _node_at(self, point):
        """
        Function: _node_at
        Purpose : Building under a point, or None.
        """
        return next((node for node, rect in self.node_rects.items() if rect.contains(point)), None)

    def mouseMoveEvent(self, event):
        """
        Function: mouseMoveEvent
        Purpose : Hand cursor over clickable buildings.
        """
        clickable = self.on_node_click and self._node_at(event.position()) is not None
        self.setCursor(Qt.CursorShape.PointingHandCursor if clickable else Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, event):
        """
        Function: mousePressEvent
        Purpose : Report a click on a building.
        """
        node = self._node_at(event.position())
        if node and self.on_node_click and event.button() == Qt.MouseButton.LeftButton:
            self.on_node_click(node)
