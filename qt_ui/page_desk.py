"""
qt_ui/page_desk.py
-----------------------------------------------------------------------
Service Desk - the main screen. A structured request form on the left;
on the right the animated pipeline (Input -> Router -> ANN -> Logic ->
CSP -> Search -> Response), the final status and one tab per module
output (summary, route map, ANN priority, logic proof, CSP schedule).
Everything is produced by router.SmartCampusSystem.process_request.
-----------------------------------------------------------------------
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QGridLayout, QHBoxLayout, QRadioButton, QSlider, QSpinBox, QTabWidget,
                               QVBoxLayout, QWidget)

import config
from main import DEMO_REQUESTS
from router import PIPELINES
from qt_ui import charts, style
from qt_ui.campus_map import CampusMap
from qt_ui.widgets import (Card, FigurePanel, Page, PipelineStepper, ReadOnlyText, StatusBanner, SwitchablePanel,
                           Table, button, hline, label)

TYPE_FIELDS = {
    "Navigation_Only": ["source", "destination", "route_preference"],
    "Eligibility_Check": ["target"],
    "Booking_or_Scheduling": ["resource_type", "group_size", "preferred_slot", "sessions"],
    "Urgent_Service_Request": ["source", "service_type", "severity", "time_sensitivity", "crowd_level"],
    "Full_Service_Request": ["source", "resource_type", "group_size", "preferred_slot", "sessions",
                             "severity", "time_sensitivity", "crowd_level", "route_preference"],
}
TYPE_DESCRIPTIONS = {
    "Navigation_Only": "Route guidance between two buildings.",
    "Eligibility_Check": "Is the user eligible for a course / allowed to use a resource?",
    "Booking_or_Scheduling": "Book a room or resource slot (permission is checked first).",
    "Urgent_Service_Request": "Emergency help: priority, permission, fastest route to the service.",
    "Full_Service_Request": "Everything: priority, permission, booking and the route to it.",
}
ROUTE_PREFERENCE_LABELS = [("distance", "Shortest walk (A*)"), ("stops", "Fewest stops (BFS)"),
                           ("distance_no_heuristic", "Shortest walk, no heuristic (UCS)")]
LEVEL_NAMES = {1: "very low", 2: "low", 3: "medium", 4: "high", 5: "critical"}
ANY_SLOT = "(any slot)"
DEFAULTS = {"request_type": "Full_Service_Request", "user_id": "Ali", "role": "Student", "source": "Main_Gate",
            "destination": "AI_Lab", "route_preference": "distance", "target": "AI", "resource_type": "ComputerLab",
            "group_size": "20", "preferred_slot": ANY_SLOT, "sessions": "1", "service_type": "Medical",
            "severity": 3, "time_sensitivity": 4, "crowd_level": 2}


def combo(values, current, on_change, editable=False):
    """
    Function: combo
    Purpose : Combo box with the current value selected; on_change(text)
              is called whenever the text changes.
    """
    box = QComboBox()
    box.setEditable(editable)
    box.addItems([str(value) for value in values])
    box.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    index = box.findText(str(current))
    if index >= 0:
        box.setCurrentIndex(index)
    elif editable:
        box.setEditText(str(current))
    box.currentTextChanged.connect(on_change)
    return box


class LevelSlider(QWidget):
    """
    Class: LevelSlider
    Purpose: 1-5 slider that snaps to whole numbers and names the level.
    """

    def __init__(self, value, on_change):
        """
        Function: __init__
        Purpose : Build the slider and its value label.
        """
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(1, 5)
        self.slider.setPageStep(1)
        self.slider.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.slider.setValue(int(value) if 1 <= int(value) <= 5 else 3)
        layout.addWidget(self.slider, 1)
        self.text = label("", "muted")
        self.text.setMinimumWidth(80)
        layout.addWidget(self.text)
        self.on_change = on_change
        self.slider.valueChanged.connect(self._changed)
        self._changed(self.slider.value())

    def _changed(self, value):
        """
        Function: _changed
        Purpose : Show "4  high" and report the new level.
        """
        self.text.setText(f"{value}  {LEVEL_NAMES.get(value, 'out of range')}")
        self.on_change(value)


class ServiceDeskPage(Page):
    """
    Class: ServiceDeskPage
    Purpose: Submit structured requests and see how the platform routed
             and answered them.
    """

    def __init__(self, app):
        """
        Function: __init__
        Purpose : Build the header, KPI row, form (left) and results (right).
        """
        super().__init__(app, "Service desk",
                         "Submit a structured request. The Request Router picks the pipeline, each AI module "
                         "runs in order, and the Final Response Layer combines their outputs.")
        self.system = app.system
        self.values = dict(DEFAULTS)
        self.session = []
        self.header.add_button("Reset form", self._reset_form)
        self.header.add_button("Run sample request", lambda: self.submit(DEMO_REQUESTS[7]["request"]), primary=True)
        self.stats = self.add_stats([("total", "Requests processed", "this session"),
                                     ("approved", "Approved", "none yet"), ("rejected", "Rejected", "none yet"),
                                     ("time", "Avg pipeline time", "per request")])
        for key in ("total", "approved", "rejected"):
            self.stats[key].set("0")
        app.subscribe("request_processed", self._update_stats)
        app.subscribe("kb_changed", lambda _: self._refresh_user_list())

        body = QHBoxLayout()
        body.setSpacing(20)
        body.addWidget(self._build_form(), 0)
        body.addLayout(self._build_results(), 1)
        self.column.addLayout(body, 1)
        self._rebuild_dynamic_fields()

    # ---------------------------------------------------------------
    # Form
    # ---------------------------------------------------------------
    def _build_form(self):
        """
        Function: _build_form
        Purpose : Left card with example loader, common fields, the
                  type-specific fields and the submit buttons.
        """
        card = Card("New request", "Fields change with the request type.")
        card.setFixedWidth(420)
        form = card.body_layout
        form.addWidget(label("Start from an example", "field"))
        self.example = QComboBox()
        self.example.addItem("Choose a ready-made scenario…")
        self.example.addItems([demo["title"] for demo in DEMO_REQUESTS])
        self.example.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.example.activated.connect(lambda index: self._load_example(index - 1))
        form.addWidget(self.example)
        form.addSpacing(8)
        form.addWidget(hline())
        form.addSpacing(8)

        form.addWidget(label("Request type", "field"))
        self.type_box = combo(config.REQUEST_TYPES, self.values["request_type"], self._type_changed)
        form.addWidget(self.type_box)
        self.type_hint = label("", "muted", wrap=True)
        form.addWidget(self.type_hint)
        self.pipeline_hint = label("", "accent", wrap=True)
        form.addWidget(self.pipeline_hint)

        users = QGridLayout()
        users.setHorizontalSpacing(10)
        users.setVerticalSpacing(4)
        users.addWidget(label("User ID", "field"), 0, 0)
        users.addWidget(label("Role", "field"), 0, 1)
        self.user_box = combo([], self.values["user_id"], self._user_changed, editable=True)
        users.addWidget(self.user_box, 1, 0)
        self.role_box = combo(config.VALID_ROLES, self.values["role"], lambda text: self._set("role", text))
        users.addWidget(self.role_box, 1, 1)
        form.addSpacing(6)
        form.addLayout(users)
        self.user_hint = label("", "muted", wrap=True)
        form.addWidget(self.user_hint)

        self.dynamic = QWidget()
        self.dynamic_layout = QVBoxLayout(self.dynamic)
        self.dynamic_layout.setContentsMargins(0, 0, 0, 0)
        self.dynamic_layout.setSpacing(4)
        form.addWidget(self.dynamic)

        buttons = QHBoxLayout()
        buttons.addWidget(button("Submit request", self.submit, primary=True), 1)
        buttons.addWidget(button("Reset", self._reset_form))
        form.addSpacing(16)
        form.addLayout(buttons)
        form.addStretch(1)
        self._refresh_user_list()
        return card

    def _set(self, name, value):
        """
        Function: _set
        Purpose : Remember a field value typed or picked by the user.
        """
        self.values[name] = value

    def _type_changed(self, request_type):
        """
        Function: _type_changed
        Purpose : New request type: show only the fields it needs.
        """
        self.values["request_type"] = request_type
        self._rebuild_dynamic_fields()

    def _user_changed(self, text):
        """
        Function: _user_changed
        Purpose : Remember the user and fill in their KB role.
        """
        self.values["user_id"] = text
        self._auto_fill_role()

    def _refresh_user_list(self):
        """
        Function: _refresh_user_list
        Purpose : Offer every user the knowledge base knows (it can change
                  on the Knowledge Base page).
        """
        self.known_users = self.system.knowledge_base.known_users()
        current = self.values["user_id"]
        self.user_box.blockSignals(True)
        self.user_box.clear()
        self.user_box.addItems(list(self.known_users) + ["Guest"])
        self.user_box.setEditText(current)
        self.user_box.blockSignals(False)
        self._auto_fill_role()

    def _auto_fill_role(self):
        """
        Function: _auto_fill_role
        Purpose : When a known user is chosen, fill in their KB role and
                  say what the KB knows about them.
        """
        user = self.values["user_id"].strip()
        user = user[:1].upper() + user[1:]
        if user in self.known_users:
            role = self.known_users[user]
            self.values["role"] = role
            self.role_box.setCurrentText(role)
            self.user_hint.setText(f"Registered in the KB as {role}.")
            self.user_hint.setStyleSheet(f"color: {style.SUCCESS};")
        elif user:
            self.user_hint.setText("Not in the knowledge base - Logic/KB will reject the role.")
            self.user_hint.setStyleSheet(f"color: {style.WARNING};")
        else:
            self.user_hint.setText("")

    def _rebuild_dynamic_fields(self):
        """
        Function: _rebuild_dynamic_fields
        Purpose : Show only the fields the chosen request type needs.
        """
        request_type = self.values["request_type"]
        self.type_hint.setText(TYPE_DESCRIPTIONS.get(request_type, ""))
        self.pipeline_hint.setText("Runs  " + "  →  ".join(PIPELINES.get(request_type, [])))
        while self.dynamic_layout.count():
            item = self.dynamic_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        locations = self.system.campus_graph.nodes
        setter = self._set
        builders = {
            "source": ("Current location", lambda: combo(locations, self.values["source"],
                                                         lambda t: setter("source", t))),
            "destination": ("Destination", lambda: combo(locations, self.values["destination"],
                                                         lambda t: setter("destination", t))),
            "target": ("Course or resource to check",
                       lambda: combo(self.system.eligibility_targets(), self.values["target"],
                                     lambda t: setter("target", t))),
            "resource_type": ("Resource type", lambda: combo(config.RESOURCE_TYPES, self.values["resource_type"],
                                                             lambda t: setter("resource_type", t))),
            "group_size": ("Group size (people)", lambda: self._spin(1, 500, "group_size")),
            "preferred_slot": ("Preferred time slot", lambda: combo([ANY_SLOT] + config.TIME_SLOTS,
                                                                    self.values["preferred_slot"],
                                                                    lambda t: setter("preferred_slot", t))),
            "sessions": ("Number of sessions", lambda: self._spin(1, len(config.TIME_SLOTS), "sessions")),
            "service_type": ("Service needed", self._service_selector),
            "severity": ("Severity", lambda: LevelSlider(self.values["severity"], lambda v: setter("severity", v))),
            "time_sensitivity": ("Time sensitivity", lambda: LevelSlider(self.values["time_sensitivity"],
                                                                         lambda v: setter("time_sensitivity", v))),
            "crowd_level": ("Crowd level on the way", lambda: LevelSlider(self.values["crowd_level"],
                                                                          lambda v: setter("crowd_level", v))),
            "route_preference": ("Route preference (Search policy)", self._route_selector),
        }
        for field_name in TYPE_FIELDS.get(request_type, []):
            text, factory = builders[field_name]
            title = label(text, "field")
            self.dynamic_layout.addSpacing(8)
            self.dynamic_layout.addWidget(title)
            self.dynamic_layout.addWidget(factory())

    def _spin(self, low, high, name):
        """
        Function: _spin
        Purpose : Whole-number spin box bound to a field.
        """
        box = QSpinBox()
        box.setRange(low, high)
        box.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        try:
            box.setValue(int(str(self.values[name]).strip()))
        except ValueError:
            box.setValue(low)
        box.valueChanged.connect(lambda value: self._set(name, str(value)))
        return box

    def _service_selector(self):
        """
        Function: _service_selector
        Purpose : Service type combo box that also shows where it is.
        """
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        hint = label("", "muted")

        def changed(service):
            """
            Function: changed
            Purpose : Store the service and show its building.
            """
            self._set("service_type", service)
            place = config.SERVICE_DESTINATIONS.get(service, "?").replace("_", " ")
            hint.setText(f"at {place}")

        box = combo(list(config.SERVICE_DESTINATIONS), self.values["service_type"], changed)
        row.addWidget(box, 1)
        row.addWidget(hint)
        changed(box.currentText())
        return holder

    def _route_selector(self):
        """
        Function: _route_selector
        Purpose : Radio buttons for the three route policies.
        """
        holder = QWidget()
        column = QVBoxLayout(holder)
        column.setContentsMargins(0, 2, 0, 0)
        column.setSpacing(4)
        for value, text in ROUTE_PREFERENCE_LABELS:
            radio = QRadioButton(text)
            radio.setChecked(self.values["route_preference"] == value)
            radio.toggled.connect(lambda checked, v=value: checked and self._set("route_preference", v))
            column.addWidget(radio)
        return holder

    def _reset_form(self):
        """
        Function: _reset_form
        Purpose : Default values for every field.
        """
        request_type = self.values["request_type"]
        self.values = dict(DEFAULTS, request_type=request_type)
        self.user_box.setEditText(self.values["user_id"])
        self.role_box.setCurrentText(self.values["role"])
        self._rebuild_dynamic_fields()

    def _load_example(self, index):
        """
        Function: _load_example
        Purpose : Copy a demo scenario into the form (raw values, so the
                  invalid example really reaches the validator).
        """
        if index < 0:
            return
        request = DEMO_REQUESTS[index]["request"]
        canonical = config.REQUEST_TYPE_ALIASES.get(str(request["request_type"]).lower(), request["request_type"])
        for name, value in request.items():
            if name == "request_type" or name not in self.values:
                continue
            if name in ("severity", "time_sensitivity", "crowd_level"):
                self.values[name] = int(value)
            elif name in ("source", "destination"):
                matches = [n for n in self.system.campus_graph.nodes
                           if n.lower().replace("_", " ") == str(value).lower().replace("_", " ")]
                self.values[name] = matches[0] if matches else str(value)
            else:
                self.values[name] = str(value)
        self.values.setdefault("preferred_slot", ANY_SLOT)
        if "preferred_slot" not in request:
            self.values["preferred_slot"] = ANY_SLOT
        if "sessions" not in request:
            self.values["sessions"] = "1"
        self.user_box.setEditText(self.values["user_id"])
        self.role_box.setCurrentText(self.values["role"])
        self.values["request_type"] = canonical
        self.type_box.blockSignals(True)
        self.type_box.setCurrentText(canonical)
        self.type_box.blockSignals(False)
        self._rebuild_dynamic_fields()

    def collect_request(self):
        """
        Function: collect_request
        Purpose : Build the raw request dictionary from the form. Values
                  are passed as text: Input & Preprocessing validates them.
        """
        request_type = self.values["request_type"]
        raw = {"request_type": request_type, "user_id": self.user_box.currentText(), "role": self.values["role"]}
        for field_name in TYPE_FIELDS.get(request_type, []):
            value = self.values.get(field_name, "")
            if field_name == "preferred_slot" and value == ANY_SLOT:
                continue
            raw[field_name] = value
        return raw

    # ---------------------------------------------------------------
    # Results
    # ---------------------------------------------------------------
    def _build_results(self):
        """
        Function: _build_results
        Purpose : Right side: stepper, status banner and result tabs.
        """
        column = QVBoxLayout()
        column.setSpacing(14)
        stepper_card = Card("Request lifecycle", "Which modules the Router selected, ran or skipped.")
        self.stepper = PipelineStepper()
        stepper_card.body_layout.addWidget(self.stepper)
        column.addWidget(stepper_card)
        self.banner = StatusBanner()
        column.addWidget(self.banner)

        tabs_card = Card(padding=18)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        tabs_card.body_layout.addWidget(self.tabs)
        tabs_card.setMinimumHeight(460)
        column.addWidget(tabs_card, 1)

        self.summary_text = ReadOnlyText()
        self.summary_text.set_lines([("The combined answer appears here", "heading"),
                                     ("Submit a request, or start from an example. The summary lists the "
                                      "priority, permission, assignment and route, then explains each step "
                                      "the pipeline took.", "muted")])
        self.tabs.addTab(self.summary_text, "Summary")

        self.route_panel = SwitchablePanel("No route yet", "The Search module has not run.")
        self.route_map = CampusMap(self.system.campus_graph, minimum_height=320)
        self.route_panel.content_layout.addWidget(self.route_map)
        self.tabs.addTab(self.route_panel, "Route")

        self.priority_panel = SwitchablePanel("No priority yet", "The ANN module has not run.")
        row = QHBoxLayout()
        self.priority_figure = FigurePanel(5.4, 2.6, minimum_height=260)
        self.priority_figure.setMaximumHeight(300)
        row.addWidget(self.priority_figure, 1, Qt.AlignmentFlag.AlignTop)
        self.feature_table = Table(("Feature", "Value"), widths={"Feature": 150}, rows=8)
        self.feature_table.setFixedWidth(230)
        row.addWidget(self.feature_table)
        self.priority_panel.content_layout.addLayout(row)
        self.tabs.addTab(self.priority_panel, "Priority")

        self.logic_panel = SwitchablePanel("No logic check yet", "The Logic / KB module has not run.")
        self.proof_table = Table(("Justification",), widths={"Goal / proof step": 460},
                                 tree_header="Goal / proof step", monospace=True, rows=10)
        self.logic_panel.content_layout.addWidget(self.proof_table)
        self.tabs.addTab(self.logic_panel, "Permission")

        self.schedule_panel = SwitchablePanel("No assignment yet", "The CSP module has not run.")
        self.assignment_table = Table(("Session", "Slot", "Room", "Building", "Capacity"), rows=4)
        self.schedule_panel.content_layout.addWidget(self.assignment_table)
        self.csp_text = ReadOnlyText()
        self.schedule_panel.content_layout.addWidget(self.csp_text, 1)
        self.tabs.addTab(self.schedule_panel, "Schedule")
        return column

    def submit(self, raw_request=None):
        """
        Function: submit
        Purpose : Process the request through the real pipeline, animate it
                  and fill every result tab.
        """
        raw_request = raw_request or self.collect_request()
        response = self.system.process_request(raw_request)
        self.app.publish("request_processed", response)
        self.banner.show_pending("Running the selected modules…")
        self.stepper.animate(response, on_finished=lambda: self._show_response(response))

    def _show_response(self, response):
        """
        Function: _show_response
        Purpose : Fill the banner and every tab from the final response.
        """
        details = response["details"]
        headline = {"COMPLETED": "Route ready", "APPROVED": "Request approved", "DISPATCHED": "Help dispatched",
                    "REJECTED": "Request rejected", "UNSCHEDULABLE": "No conflict-free slot",
                    "INVALID": "Request not accepted", "ERROR": "Module error"}.get(response["status"], "Done")
        last_line = response["explanation"][-1] if response["explanation"] else ""
        self.banner.show_result(f"{headline}  ·  {response['request_id']}", response["status"], last_line)
        self._fill_summary(response)
        not_used = "The Request Router did not include this module in the {} pipeline."

        if "search" in details:
            search = details["search"]
            policy = search.get("policy", "")
            self.route_map.show_route(search["path"], search.get("expanded_order"),
                                      caption=f"{search['algorithm']}: cost {search['cost']}, {search['hops']} stops, "
                                              f"{search['nodes_expanded']} nodes expanded"
                                              + (f"  ({policy})" if policy else ""))
            self.route_panel.show_content()
        else:
            self.route_panel.show_placeholder("Search not used", self._skip_reason(response, "Search", not_used))

        if "ann" in details:
            self._fill_priority(details["ann"])
            self.priority_panel.show_content()
        else:
            self.priority_panel.show_placeholder("ANN not used", self._skip_reason(response, "ANN", not_used))

        if "logic" in details:
            self._fill_proof(details["logic"])
            self.logic_panel.show_content()
        else:
            self.logic_panel.show_placeholder("Logic / KB not used", self._skip_reason(response, "Logic", not_used))

        if "csp" in details:
            self._fill_schedule(details["csp"])
            self.schedule_panel.show_content()
        else:
            self.schedule_panel.show_placeholder("CSP not used", self._skip_reason(response, "CSP", not_used))
        if response["request_type"] and response["status"] != "INVALID":
            self.tabs.setCurrentIndex(0)

    @staticmethod
    def _skip_reason(response, module, template):
        """
        Function: _skip_reason
        Purpose : Explain WHY a module produced nothing.
        """
        if response["status"] == "INVALID":
            return "Input & Preprocessing rejected the request, so no AI module ran."
        if module in response["pipeline"]:
            return "The pipeline stopped before this module (see the Summary tab)."
        return template.format(response["request_type"])

    def _fill_summary(self, response):
        """
        Function: _fill_summary
        Purpose : Key facts and the numbered explanation in the Summary tab.
        """
        lines = [(f"{response['request_type'].replace('_', ' ')} for {response['user_id']} ({response['role']})",
                  "heading"),
                 (f"Pipeline: {' → '.join(response['pipeline']) or '(none)'}.  "
                  f"Modules run: {', '.join(response['modules_run']) or 'none'}.", "muted"), ""]
        for text, key in (("Priority", "priority"), ("Permission", "authorization"),
                          ("Assignment", "assignment"), ("Route", "route")):
            if response[key]:
                tag = "danger" if response[key] == "DENIED" else ("success" if response[key] == "ALLOWED" else "bold")
                lines.append((f"{text}:  {response[key]}", tag))
        lines.append(("How the answer was produced", "heading"))
        lines += [f"{number}. {sentence}" for number, sentence in enumerate(response["explanation"], start=1)]
        timings = response["details"].get("timings_ms")
        if timings:
            lines += ["", ("Module time: " + ", ".join(f"{k} {v:.1f} ms" for k, v in timings.items()), "muted")]
        self.summary_text.set_lines(lines)

    def _fill_priority(self, ann):
        """
        Function: _fill_priority
        Purpose : Bar chart of the MLP class scores and the feature table.
        """
        figure = self.priority_figure.figure
        figure.clear()
        axis = figure.add_subplot(111)
        classes = list(ann["probabilities"])
        values = [ann["probabilities"][name] for name in classes]
        charts.bars(axis, classes, values, highlight=classes.index(ann["priority"]), horizontal=True, thickness=14,
                    maximum=1.0, track=True)
        charts.title(axis, f"MLP predicts {ann['priority']}",
                     f"Perceptron {ann.get('perceptron_output', 0):.2f}: "
                     f"{'urgent' if ann['perceptron_urgent'] else 'not urgent'}")
        self.priority_figure.redraw()
        self.feature_table.clear_rows()
        for index, (name, value) in enumerate(ann["features"].items(), start=1):
            self.feature_table.add((f"x{index} {name}", f"{value:.3f}"))
        self.feature_table.add(("bias", "1.000"), tags=("muted",))

    def _fill_proof(self, logic):
        """
        Function: _fill_proof
        Purpose : Proof trees (from the traced AIMA backward chaining) for
                  every Logic/KB check, plus the missing premises.
        """
        self.proof_table.clear_rows()

        def add_node(node, parent):
            """
            Function: add_node
            Purpose : Insert one proof node and its children recursively.
            """
            justification = "known fact" if node["by"] == "fact" else f"by rule {node['by']}"
            item = self.proof_table.add((justification,), text=node["goal"], parent=parent,
                                        tags=("muted",) if node["by"] == "fact" else ())
            for child in node["children"]:
                add_node(child, item)

        for text, result in logic["checks"]:
            item = self.proof_table.add(("ENTAILED" if result["entailed"] else "NOT ENTAILED",),
                                        text=f"{text}:  {result['query']}",
                                        tags=("success" if result["entailed"] else "danger", "bold"))
            if result.get("tree"):
                add_node(result["tree"], item)
            for reason in result["missing"]:
                self.proof_table.add(("cannot be proved",), text=f"missing: {reason}", parent=item, tags=("danger",))
        self.proof_table.expandAll()

    def _fill_schedule(self, csp):
        """
        Function: _fill_schedule
        Purpose : Assigned sessions and AIMA solver statistics.
        """
        self.assignment_table.clear_rows()
        for row in csp["assignments"]:
            self.assignment_table.add((row["session"], row["slot"], row["room"], row["building"], row["capacity"]))
        stats = csp["statistics"]
        lines = [("AIMA backtracking_search with AC-3, MRV, LCV and forward checking", "bold"),
                 f"Candidate (slot, room) values in the domain: {csp['domain_size']}",
                 f"Assignments: {stats.get('assignments', 0)}   Backtracks: {stats.get('backtracks', 0)}   "
                 f"Values pruned by AC-3: {stats.get('ac3_pruned', 0)}"]
        lines += [(f"• {reason}", "success" if csp["success"] else "danger") for reason in csp["reasons"]]
        if not csp["assignments"]:
            lines.append(("No conflict-free assignment exists for this request.", "danger"))
        self.csp_text.set_lines(lines)

    def _update_stats(self, response):
        """
        Function: _update_stats
        Purpose : Live KPI figures for every response in this session.
        """
        self.session.append(response)
        total = len(self.session)
        approved = sum(r["status"] in ("COMPLETED", "APPROVED", "DISPATCHED") for r in self.session)
        rejected = sum(r["status"] in ("REJECTED", "UNSCHEDULABLE", "ERROR") for r in self.session)
        times = [sum(r["details"].get("timings_ms", {}).values()) for r in self.session
                 if r.get("details", {}).get("timings_ms")]
        self.stats["total"].set(total, f"{total} this session", "info")
        self.stats["approved"].set(approved, f"{approved / total:.0%} of requests", "success")
        self.stats["rejected"].set(rejected, f"{rejected / total:.0%} of requests", "danger" if rejected else "neutral")
        if times:
            self.stats["time"].set(f"{sum(times) / len(times):.0f} ms",
                                   f"over {len(times)} run{'s' if len(times) != 1 else ''}", "info")

    def on_show(self):
        """
        Function: on_show
        Purpose : Called when the page becomes visible.
        """
        self._refresh_user_list()
