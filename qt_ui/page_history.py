"""
qt_ui/page_history.py
-----------------------------------------------------------------------
History & Batch - every response produced in this session (from the
Service Desk, the demo scenarios or a batch CSV) with status counters;
select one to read the full Final Response. Responses are also appended
to outputs/results_log.csv.
-----------------------------------------------------------------------
"""

import os

import pandas as pd
from PySide6.QtWidgets import QFileDialog, QGridLayout, QHBoxLayout, QMessageBox, QVBoxLayout, QWidget

import config
from main import DEMO_REQUESTS
from response_layer import format_response, log_response
from qt_ui import style
from qt_ui.widgets import Card, Page, ReadOnlyText, SegmentedBar, Table, label, legend_dot

STATUS_TAGS = {"COMPLETED": "success", "APPROVED": "success", "DISPATCHED": "success", "REJECTED": "danger",
               "ERROR": "danger", "UNSCHEDULABLE": "warning", "INVALID": "warning"}
EMPTY_DETAIL = [("Select a response in the table to read it in full.", "muted")]


class HistoryPage(Page):
    """
    Class: HistoryPage
    Purpose: Batch processing and the session's response history.
    """

    def __init__(self, app):
        """
        Function: __init__
        Purpose : Toolbar, counters, table, outcome gauge and detail view.
        """
        super().__init__(app, "History",
                         "Run the demo scenarios or a CSV of requests, then inspect each final response.")
        self.responses = []
        self.header.add_button("Clear", self.clear)
        self.header.add_button("Export…", self.export)
        self.header.add_button("Run batch CSV…", self.run_batch)
        self.header.add_button("Run demo scenarios", self.run_demos, primary=True)
        self.stats = self.add_stats([("total", "Responses", "this session"),
                                     ("approved", "Approved", "completed or dispatched"),
                                     ("rejected", "Rejected", "by Logic or CSP"),
                                     ("attention", "Needs attention", "invalid or no slot")])
        grid = QGridLayout()
        grid.setSpacing(20)
        table_card = Card("Responses", "Newest first. Select one to read it in full.")
        self.table = Table(("ID", "User", "Request type", "Status", "Priority", "Modules run"),
                           widths={"ID": 90, "User": 70, "Request type": 170, "Status": 110, "Priority": 70}, rows=14)
        self.table.itemSelectionChanged.connect(self._show_selected)
        table_card.body_layout.addWidget(self.table, 1)
        grid.addWidget(table_card, 0, 0, 2, 1)

        gauge_card = Card("Outcome mix", "Share of responses by final status.")
        self.headline = label("–", "metric")
        gauge_card.body_layout.addWidget(self.headline)
        self.headline_caption = label("no responses yet", "muted")
        gauge_card.body_layout.addWidget(self.headline_caption)
        gauge_card.body_layout.addSpacing(6)
        self.outcome_bar = SegmentedBar()
        gauge_card.body_layout.addWidget(self.outcome_bar)
        gauge_card.body_layout.addSpacing(8)
        self.legend = QVBoxLayout()
        self.legend.setSpacing(6)
        gauge_card.body_layout.addLayout(self.legend)
        grid.addWidget(gauge_card, 0, 1)

        detail_card = Card("Final response")
        self.detail = ReadOnlyText(monospace=True)
        self.detail.setMinimumHeight(260)
        self.detail.set_lines(EMPTY_DETAIL)
        detail_card.body_layout.addWidget(self.detail, 1)
        grid.addWidget(detail_card, 1, 1)
        grid.setColumnStretch(0, 2)
        grid.setColumnStretch(1, 1)
        self.column.addLayout(grid, 1)
        app.subscribe("request_processed", self.add_response)
        self._update_counters()

    def add_response(self, response):
        """
        Function: add_response
        Purpose : Store, log and list one response (newest first).
        """
        self.responses.append(response)
        log_response(response)
        status = style.STATUS_STYLES.get(response["status"], (None, None, response["status"]))[2]
        self.table.add((response["request_id"], response["user_id"], response["request_type"], status,
                        response["priority"] or "-", " › ".join(response["modules_run"])),
                       tags=(STATUS_TAGS.get(response["status"], ""),), at_top=True)
        self._update_counters()

    def _update_counters(self):
        """
        Function: _update_counters
        Purpose : KPI tiles, the outcome gauge and its legend.
        """
        statuses = [r["status"] for r in self.responses]
        total = len(statuses)
        approved = sum(s in ("COMPLETED", "APPROVED", "DISPATCHED") for s in statuses)
        rejected = sum(s in ("REJECTED", "ERROR") for s in statuses)
        attention = sum(s in ("INVALID", "UNSCHEDULABLE") for s in statuses)
        share = (lambda n: f"{n / total:.0%} of responses") if total else (lambda n: "none yet")
        self.stats["total"].set(total, "this session", "info")
        self.stats["approved"].set(approved, share(approved), "success" if approved else "neutral")
        self.stats["rejected"].set(rejected, share(rejected), "danger" if rejected else "neutral")
        self.stats["attention"].set(attention, share(attention), "warning" if attention else "neutral")
        self.headline.setText(f"{approved / total:.0%}" if total else "–")
        self.headline_caption.setText(f"approved, {approved} of {total} responses" if total else "no responses yet")
        self.outcome_bar.set_parts([("Approved", approved, style.SUCCESS_FILL), ("Rejected", rejected, style.DANGER),
                                    ("Needs attention", attention, style.WARNING_FILL)])
        while self.legend.count():
            item = self.legend.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for colour, text, count in ((style.SUCCESS_FILL, "Approved", approved), (style.DANGER, "Rejected", rejected),
                                    (style.WARNING_FILL, "Needs attention", attention)):
            row = QWidget()
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            line.addWidget(legend_dot(colour))
            line.addWidget(label(text), 1)
            share_text = f"{count}   {count / total:.0%}" if total else "0"
            line.addWidget(label(share_text, "field"))
            self.legend.addWidget(row)

    def _show_selected(self):
        """
        Function: _show_selected
        Purpose : Show the full text response of the selected row.
        """
        item = self.table.currentItem()
        if item is None:
            return
        request_id = item.text(0)
        matches = [r for r in self.responses if r["request_id"] == request_id]
        if matches:
            self.detail.set_lines(format_response(matches[-1]).splitlines())

    def run_demos(self):
        """
        Function: run_demos
        Purpose : Process every built-in demo scenario.
        """
        for demo in DEMO_REQUESTS:
            self.app.publish("request_processed", self.app.system.process_request(demo["request"]))

    def run_batch(self):
        """
        Function: run_batch
        Purpose : Read a CSV of requests with pandas and process each row.
        """
        path, _ = QFileDialog.getOpenFileName(self, "Choose a request CSV", config.DATA_DIRECTORY, "CSV files (*.csv)")
        if not path:
            return
        try:
            frame = pd.read_csv(path, dtype=str, keep_default_na=False)
        except (OSError, pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError) as error:
            QMessageBox.critical(self, "Batch CSV", f"Could not read the file:\n{error}")
            return
        for _, row in frame.iterrows():
            raw_request = {key: value for key, value in row.to_dict().items() if value != ""}
            self.app.publish("request_processed", self.app.system.process_request(raw_request))
        QMessageBox.information(self, "Batch CSV", f"Processed {len(frame)} requests from {os.path.basename(path)}.")

    def export(self):
        """
        Function: export
        Purpose : Save the session history as CSV.
        """
        if not self.responses:
            QMessageBox.information(self, "Export", "There is nothing to export yet.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export history",
                                              os.path.join(config.OUTPUT_DIRECTORY, "session_history.csv"),
                                              "CSV files (*.csv)")
        if not path:
            return
        rows = [{key: (" > ".join(value) if isinstance(value, list) else value) for key, value in r.items()
                 if key not in ("details", "explanation")} | {"explanation": " | ".join(r["explanation"])}
                for r in self.responses]
        try:
            pd.DataFrame(rows).to_csv(path, index=False)
        except OSError as error:
            QMessageBox.critical(self, "Export", str(error))

    def clear(self):
        """
        Function: clear
        Purpose : Empty the on-screen history (the CSV log is kept).
        """
        self.responses = []
        self.table.clear_rows()
        self.detail.set_lines(EMPTY_DETAIL)
        self._update_counters()
        self.app.nav_items["history"].set_badge(0)

    def select_request(self, request_id):
        """
        Function: select_request
        Purpose : Select and show one response (used by the top-bar search).
        """
        for index in range(self.table.topLevelItemCount()):
            item = self.table.topLevelItem(index)
            if item.text(0) == request_id:
                self.table.setCurrentItem(item)
                self.table.scrollToItem(item)
                self._show_selected()
                return
