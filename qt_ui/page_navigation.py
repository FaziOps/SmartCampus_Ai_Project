"""
qt_ui/page_navigation.py
-----------------------------------------------------------------------
Campus Navigator - runs the AIMA search algorithms on the campus graph,
compares them in a table and animates the order in which each one
expands the buildings. Click buildings on the map to pick From / To.
-----------------------------------------------------------------------
"""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QVBoxLayout

from search_navigation import (ALGORITHM_DESCRIPTIONS, DEMO_ALGORITHMS, OPERATIONAL_ALGORITHMS, NavigationError,
                               compare_algorithms)
from qt_ui import style
from qt_ui.campus_map import CampusMap
from qt_ui.widgets import Card, Page, Table, button, label

SHORT_DESCRIPTIONS = {"BFS": "fewest stops", "UCS": "cheapest, no h(n)", "A*": "cheapest, uses h(n)"}
MAP_HINT = "Click a building to set the start, then another to set the goal."


class NavigationPage(Page):
    """
    Class: NavigationPage
    Purpose: Interactive comparison of BFS, UCS, A* and the demo searches.
    """

    def __init__(self, app):
        """
        Function: __init__
        Purpose : Build the controls, the map and the results table.
        """
        super().__init__(app, "Campus navigator",
                         "AIMA search on the campus graph. Policy: BFS for fewest stops, A* for weighted routes "
                         "with a heuristic, UCS as the fallback without one.")
        self.campus_map = app.system.campus_graph
        self.next_click_sets = "source"
        self.results = []
        self.header.add_button("Animate search", self.animate)
        self.header.add_button("Compare algorithms", self.compare, primary=True)
        self.stats = self.add_stats([("nodes", "Buildings", "campus graph"), ("edges", "Walkways", "weighted edges"),
                                     ("best", "Best route cost", "run a comparison"),
                                     ("expanded", "Nodes expanded", "by the best route")])
        self.stats["nodes"].set(len(self.campus_map.nodes))
        self.stats["edges"].set(len(self.campus_map.edges))

        body = QHBoxLayout()
        body.setSpacing(20)
        body.addWidget(self._build_controls(), 0)
        right = QVBoxLayout()
        right.setSpacing(20)
        map_card = Card("Campus map", MAP_HINT)
        self.map_hint = map_card.subtitle_label
        self.map = CampusMap(self.campus_map, on_node_click=self._on_map_click, minimum_height=420)
        map_card.body_layout.addWidget(self.map)
        right.addWidget(map_card, 3)
        table_card = Card("Comparison", "Select a row to highlight its path and expanded nodes on the map.")
        self.table = Table(("Algorithm", "Cost", "Stops", "Expanded", "Optimal", "Path"),
                           widths={"Algorithm": 110, "Cost": 60, "Stops": 60, "Expanded": 84, "Optimal": 80}, rows=6)
        self.table.itemSelectionChanged.connect(self._highlight_selected)
        table_card.body_layout.addWidget(self.table)
        right.addWidget(table_card, 2)
        body.addLayout(right, 1)
        self.column.addLayout(body, 1)
        QTimer.singleShot(200, self.compare)

    def _build_controls(self):
        """
        Function: _build_controls
        Purpose : Left card: endpoints, algorithm check boxes, notes.
        """
        card = Card("Route query")
        card.setFixedWidth(340)
        form = card.body_layout
        locations = list(self.campus_map.nodes)
        top = QHBoxLayout()
        top.addWidget(label("From", "field"))
        top.addStretch(1)
        top.addWidget(button("Swap", self._swap, small=True))
        form.addLayout(top)
        self.source = QComboBox()
        self.source.addItems(locations)
        self.source.setCurrentText("Main_Gate")
        form.addWidget(self.source)
        form.addSpacing(6)
        form.addWidget(label("To", "field"))
        self.destination = QComboBox()
        self.destination.addItems(locations)
        self.destination.setCurrentText("AI_Lab")
        form.addWidget(self.destination)
        for box in (self.source, self.destination):
            box.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        form.addSpacing(12)
        form.addWidget(label("Operational algorithms", "field"))
        self.selected = {}
        for name in OPERATIONAL_ALGORITHMS:
            self.selected[name] = QCheckBox(f"{name}, {SHORT_DESCRIPTIONS[name]}")
            self.selected[name].setChecked(True)
            form.addWidget(self.selected[name])
        form.addSpacing(10)
        form.addWidget(label("For comparison", "field"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        for index, name in enumerate(DEMO_ALGORITHMS):
            self.selected[name] = QCheckBox(name)
            self.selected[name].setChecked(name in ("Greedy", "IDS"))
            grid.addWidget(self.selected[name], index // 2, index % 2)
        form.addLayout(grid)
        form.addSpacing(10)
        self.show_heuristic = QCheckBox("Show h(n) on the map")
        self.show_heuristic.toggled.connect(lambda _: self._toggle_heuristic())
        form.addWidget(self.show_heuristic)
        self.message = label("", "muted", wrap=True)
        form.addSpacing(6)
        form.addWidget(self.message)
        scale = self.campus_map.heuristic_scale
        form.addSpacing(10)
        form.addWidget(label(f"A* uses h(n) = {scale:.3f} × straight-line distance, scaled so it never "
                             "overestimates the true cost (admissible).", "muted", wrap=True))
        form.addStretch(1)
        return card

    def _say(self, text, colour=style.MUTED):
        """
        Function: _say
        Purpose : Show a status message under the controls.
        """
        self.message.setText(text)
        self.message.setStyleSheet(f"color: {colour};")

    def set_route(self, source, destination):
        """
        Function: set_route
        Purpose : Set the endpoints (used by the top-bar search) and compare.
        """
        if destination:
            self.destination.setCurrentText(destination)
        if source:
            self.source.setCurrentText(source)
        elif self.source.currentText() == destination:
            others = [node for node in self.campus_map.nodes if node != destination]
            self.source.setCurrentText("Main_Gate" if destination != "Main_Gate" else others[0])
        self.compare()

    def _swap(self):
        """
        Function: _swap
        Purpose : Exchange From and To and recompute.
        """
        source, destination = self.source.currentText(), self.destination.currentText()
        self.source.setCurrentText(destination)
        self.destination.setCurrentText(source)
        self.compare()

    def _on_map_click(self, building):
        """
        Function: _on_map_click
        Purpose : First click sets FROM, second sets TO, then compare.
        """
        if self.next_click_sets == "source":
            self.source.setCurrentText(building)
            self.next_click_sets = "destination"
            self.map.show_route(source=building, caption=f"Start: {building.replace('_', ' ')}. Now click the goal.")
            self.map_hint.setText("Now click the goal building.")
        else:
            self.destination.setCurrentText(building)
            self.next_click_sets = "source"
            self.map_hint.setText(MAP_HINT)
            self.compare()

    def _toggle_heuristic(self):
        """
        Function: _toggle_heuristic
        Purpose : Show or hide h(n) towards the current destination.
        """
        destination = self.destination.currentText()
        if self.show_heuristic.isChecked() and self.campus_map.has_node(destination):
            problem = self.campus_map.make_problem(self.source.currentText(), destination)
            self.map.set_heuristic_labels({node: problem.h(node) for node in self.campus_map.nodes})
        else:
            self.map.set_heuristic_labels({})

    def compare(self):
        """
        Function: compare
        Purpose : Run every selected AIMA algorithm and fill the table.
        """
        algorithms = [name for name, box in self.selected.items() if box.isChecked()]
        source, destination = self.source.currentText(), self.destination.currentText()
        if not algorithms:
            self._say("Select at least one algorithm.", style.DANGER)
            return
        if source == destination:
            self._say("From and To are the same building.", style.DANGER)
            return
        try:
            self.results = compare_algorithms(source, destination, algorithms, self.campus_map)
        except NavigationError as error:
            self._say(str(error), style.DANGER)
            return
        self.table.clear_rows()
        for result in self.results:
            tags = ("success",) if result["optimal"] else (("danger",) if not result["found"] else ())
            self.table.add((result["algorithm"], result["cost"] if result["cost"] is not None else "-",
                            result["hops"] if result["path"] else "-", result["nodes_expanded"],
                            "yes" if result["optimal"] else "no",
                            " → ".join(result["path"]) or result["note"]), tags=tags)
        best = min((r for r in self.results if r["path"]), key=lambda r: (r["cost"], r["nodes_expanded"]),
                   default=None)
        self._say(f"{len(self.results)} algorithms run. Green rows found the optimal route.")
        if best:
            self.stats["best"].set(best["cost"], f"{best['algorithm']}, {best['hops']} stops", "success")
            self.stats["expanded"].set(best["nodes_expanded"], f"by {best['algorithm']}", "info")
        self._toggle_heuristic()
        names = [r["algorithm"] for r in self.results]
        target = names.index("A*") if "A*" in names else (self.results.index(best) if best else None)
        if target is not None:
            self.table.setCurrentItem(self.table.topLevelItem(target))

    def _selected_result(self):
        """
        Function: _selected_result
        Purpose : Result dict of the selected table row (or None).
        """
        index = self.table.selected_index()
        return self.results[index] if index is not None and index < len(self.results) else None

    def _highlight_selected(self):
        """
        Function: _highlight_selected
        Purpose : Draw the selected algorithm's path and expanded nodes.
        """
        result = self._selected_result()
        if result:
            self.map.show_route(result["path"], result["expanded_order"], self.source.currentText(),
                                self.destination.currentText(),
                                caption=f"{result['algorithm']}: {ALGORITHM_DESCRIPTIONS[result['algorithm']]}. "
                                        "Numbers show the expansion order.")

    def animate(self):
        """
        Function: animate
        Purpose : Replay the selected algorithm's expansions step by step.
        """
        result = self._selected_result()
        if result is None:
            self._say("Run a comparison and select a row first.", style.DANGER)
            return
        self.map.animate_search(result["expanded_order"], result["path"], self.source.currentText(),
                                self.destination.currentText(), caption=result["algorithm"])
