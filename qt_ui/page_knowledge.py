"""
qt_ui/page_knowledge.py
-----------------------------------------------------------------------
Knowledge Base - browse the AIMA FolKB (facts and rules R1..R17), TELL
or RETRACT facts, ASK queries with backward chaining (proof tree) and
run forward chaining. Changes are shared with the Service Desk, e.g.
telling Completed(Sara, ProgrammingFundamentals) makes Sara eligible.
-----------------------------------------------------------------------
"""

import threading

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QComboBox, QGridLayout, QHBoxLayout, QLineEdit, QMessageBox

from knowledge_base import KnowledgeBaseError, build_campus_knowledge_base
from qt_ui import style
from qt_ui.widgets import Badge, Card, Page, Table, button, label

EXAMPLE_QUERIES = ["Eligible(Ali, AI)", "Eligible(Sara, AI)", "UsesLab(DrKhan, Lab1)", "Eligible(Ahmed, c)",
                   "CanBook(Fatima, SeminarRoom)", "CanBook(x, ComputerLab)", "HasRole(u, r)",
                   "CanRequest(Bilal, UrgentService)"]


class KnowledgePage(Page):
    """
    Class: KnowledgePage
    Purpose: Interactive first-order logic workbench on the campus KB.
    """

    def __init__(self, app):
        """
        Function: __init__
        Purpose : Build the facts/rules column and the query column.
        """
        super().__init__(app, "Knowledge base",
                         "First-order definite clauses in an AIMA FolKB. Lower-case words are variables, "
                         "capitalised words are constants. Logic/KB is the gatekeeper before CSP.")
        self.header.add_button("Reset KB", self.reset)
        self.forward_button = self.header.add_button("Derive all facts", self.forward_chain, primary=True)
        self.stats = self.add_stats([("facts", "Facts", "told to the KB"), ("rules", "Rules", "definite clauses"),
                                     ("derived", "Derived facts", "not run yet"), ("query", "Last query", "ask a query")])
        self.stats["derived"].set("–")
        self.stats["query"].set("–")
        grid = QGridLayout()
        grid.setSpacing(20)
        grid.addWidget(self._build_facts(), 0, 0)
        grid.addWidget(self._build_rules(), 1, 0)
        grid.addWidget(self._build_query(), 0, 1)
        grid.addWidget(self._build_forward(), 1, 1)
        grid.setColumnStretch(0, 2)
        grid.setColumnStretch(1, 3)
        self.column.addLayout(grid, 1)
        self.refresh()

    @property
    def kb(self):
        """
        Function: kb
        Purpose : The shared knowledge base of the running system.
        """
        return self.app.system.knowledge_base

    # ---------------------------------------------------------------
    # Layout
    # ---------------------------------------------------------------
    def _build_facts(self):
        """
        Function: _build_facts
        Purpose : Facts table with TELL and RETRACT controls.
        """
        card = Card("Facts", padding=16)
        self.fact_count = Badge("0")
        card.header_actions.addWidget(self.fact_count)
        row = QHBoxLayout()
        self.fact_entry = QLineEdit("Completed(Sara, ProgrammingFundamentals)")
        self.fact_entry.setCursorPosition(0)
        self.fact_entry.returnPressed.connect(self.tell)
        row.addWidget(self.fact_entry, 1)
        row.addWidget(button("Tell", self.tell, primary=True))
        card.body_layout.addLayout(row)
        self.fact_message = label("", "muted", wrap=True)
        card.body_layout.addWidget(self.fact_message)
        self.facts_table = Table(("Fact",), monospace=True, rows=7)
        card.body_layout.addWidget(self.facts_table, 1)
        actions = QHBoxLayout()
        actions.addWidget(button("Retract selected", self.retract, small=True))
        actions.addStretch(1)
        card.body_layout.addLayout(actions)
        return card

    def _build_rules(self):
        """
        Function: _build_rules
        Purpose : Read-only table of the rules R1..R17.
        """
        card = Card("Rules", "R1 to R4, in bold, come from the project's FOL diagram.", padding=16)
        self.rules_table = Table(("Rule", "Definite clause", "Meaning"), widths={"Rule": 50, "Definite clause": 300},
                                 rows=6)
        card.body_layout.addWidget(self.rules_table, 1)
        return card

    def _build_query(self):
        """
        Function: _build_query
        Purpose : ASK box with examples, result badge and proof tree.
        """
        card = Card("Ask a query", "Backward chaining with fol_bc_ask.", padding=16)
        row = QHBoxLayout()
        self.query = QComboBox()
        self.query.setEditable(True)
        self.query.addItems(EXAMPLE_QUERIES)
        self.query.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.query.lineEdit().returnPressed.connect(self.ask)
        self.query.activated.connect(lambda _: self.ask())
        row.addWidget(self.query, 1)
        row.addWidget(button("Ask", self.ask, primary=True))
        card.body_layout.addLayout(row)
        result = QHBoxLayout()
        result.setSpacing(10)
        self.result_badge = Badge("No query yet", style.MUTED, style.HOVER)
        result.addWidget(self.result_badge)
        self.answer_label = label("", wrap=True)
        result.addWidget(self.answer_label, 1)
        card.body_layout.addSpacing(4)
        card.body_layout.addLayout(result)
        self.proof_table = Table(("Justification",), widths={"Proof tree (premises under each conclusion)": 340},
                                 tree_header="Proof tree (premises under each conclusion)", monospace=True, rows=7)
        card.body_layout.addWidget(self.proof_table, 1)
        return card

    def _build_forward(self):
        """
        Function: _build_forward
        Purpose : Forward chaining message and the derived-facts table.
        """
        card = Card("Forward chaining", "Derives every fact the rules allow, with fol_fc_ask.", padding=16)
        self.forward_message = label("Not run yet. Derive all facts to fill the table.", "muted", wrap=True)
        card.body_layout.addWidget(self.forward_message)
        self.derived_table = Table(("Derived fact", "Rule", "From premises"),
                                   widths={"Derived fact": 240, "Rule": 56}, monospace=True, rows=6)
        card.body_layout.addWidget(self.derived_table, 1)
        return card

    # ---------------------------------------------------------------
    # Actions
    # ---------------------------------------------------------------
    def refresh(self):
        """
        Function: refresh
        Purpose : Reload the facts and rules tables from the KB.
        """
        self.facts_table.clear_rows()
        for fact in self.kb.facts:
            self.facts_table.add((str(fact),))
        self.fact_count.set(str(len(self.kb.facts)), style.DEEP, style.WASH)
        self.stats["facts"].set(len(self.kb.facts), "told to the KB", "info")
        self.stats["rules"].set(len(self.kb.rules), "R1 to R" + str(len(self.kb.rules)), "info")
        self.rules_table.clear_rows()
        for name, rule, description in self.kb.rules:
            self.rules_table.add((name, str(rule), description),
                                 tags=("bold",) if name in ("R1", "R2", "R3", "R4") else ())

    def _say(self, text, colour):
        """
        Function: _say
        Purpose : Show a message under the fact entry.
        """
        self.fact_message.setText(text)
        self.fact_message.setStyleSheet(f"color: {colour};")

    def _changed(self, text, colour):
        """
        Function: _changed
        Purpose : Show a message, refresh, and tell the other pages.
        """
        self._say(text, colour)
        self.refresh()
        self.app.publish("kb_changed", None)

    def tell(self):
        """
        Function: tell
        Purpose : Add the typed fact with FolKB.tell.
        """
        try:
            fact = self.kb.tell_fact(self.fact_entry.text())
        except KnowledgeBaseError as error:
            self._say(str(error), style.DANGER)
            return
        self._changed(f"Told {fact}. Ask a query or re-run a request in the Service Desk.", style.SUCCESS)

    def retract(self):
        """
        Function: retract
        Purpose : Remove the selected fact with FolKB.retract.
        """
        item = self.facts_table.currentItem()
        if item is None or not item.isSelected():
            self._say("Select a fact to retract.", style.DANGER)
            return
        text = item.text(0)
        try:
            self.kb.retract_fact(text)
        except KnowledgeBaseError as error:
            self._say(str(error), style.DANGER)
            return
        self._changed(f"Retracted {text}.", style.WARNING)

    def reset(self):
        """
        Function: reset
        Purpose : Rebuild the original campus KB after confirmation.
        """
        answer = QMessageBox.question(self, "Reset knowledge base", "Restore the original facts and rules?")
        if answer == QMessageBox.StandardButton.Yes:
            self.app.system.knowledge_base = build_campus_knowledge_base()
            self._changed("Knowledge base restored.", style.MUTED)

    def ask_query(self, query):
        """
        Function: ask_query
        Purpose : Put a query in the box and ask it (used by the search).
        """
        self.query.setEditText(query)
        self.ask()

    def ask(self):
        """
        Function: ask
        Purpose : Run the query and show ENTAILED / NOT ENTAILED, answers
                  and the proof tree or the missing premises.
        """
        self.proof_table.clear_rows()
        try:
            result = self.kb.ask(self.query.currentText())
        except KnowledgeBaseError as error:
            self.result_badge.set("Error", "white", style.DANGER)
            self.answer_label.setText(str(error))
            self.answer_label.setStyleSheet(f"color: {style.DANGER};")
            return
        if result["entailed"]:
            self.result_badge.set("Entailed", "white", style.SUCCESS_FILL)
            self.stats["query"].set("Entailed", result["query"][:28], "success")
            answers = ", ".join("{" + ", ".join(f"{k} = {v}" for k, v in a.items()) + "}" for a in result["answers"])
            self.answer_label.setText(f"Answers: {answers}" if answers else f"{result['query']} follows from the KB.")
            self.answer_label.setStyleSheet(f"color: {style.TEXT};")

            def add(node, parent):
                """
                Function: add
                Purpose : Insert a proof node and its premises.
                """
                item = self.proof_table.add(("known fact" if node["by"] == "fact" else f"by {node['by']}",),
                                            text=node["goal"], parent=parent,
                                            tags=("muted",) if node["by"] == "fact" else ("bold",))
                for child in node["children"]:
                    add(child, item)
            add(result["tree"], None)
            self.proof_table.expandAll()
        else:
            self.result_badge.set("Not entailed", "white", style.DANGER)
            self.stats["query"].set("No proof", result["query"][:28], "danger")
            self.answer_label.setText(f"{result['query']} cannot be proved.")
            self.answer_label.setStyleSheet(f"color: {style.DANGER};")
            for reason in result["missing"]:
                self.proof_table.add(("missing premise",), text=reason, tags=("danger",))

    def forward_chain(self):
        """
        Function: forward_chain
        Purpose : Run AIMA fol_fc_ask in a background thread (it takes about
                  a second) and show the derived facts.
        """
        self.forward_button.setEnabled(False)
        self.forward_message.setText("Running fol_fc_ask…")
        self.forward_message.setStyleSheet(f"color: {style.DEEP};")
        self.forward_outcome = {}

        def work():
            """
            Function: work
            Purpose : Background job.
            """
            try:
                self.forward_outcome["rows"] = self.kb.forward_chain()
            except Exception as error:          # reported in the UI, never crashes the app
                self.forward_outcome["error"] = error

        self.forward_thread = threading.Thread(target=work, daemon=True)
        self.forward_thread.start()
        QTimer.singleShot(100, self._forward_finished)

    def _forward_finished(self):
        """
        Function: _forward_finished
        Purpose : Back on the UI thread: wait for the job, fill the table.
        """
        if self.forward_thread.is_alive():
            QTimer.singleShot(100, self._forward_finished)
            return
        self.forward_button.setEnabled(True)
        if "error" in self.forward_outcome:
            self.forward_message.setText(f"Error: {self.forward_outcome['error']}")
            self.forward_message.setStyleSheet(f"color: {style.DANGER};")
            return
        rows = self.forward_outcome["rows"]
        self.derived_table.clear_rows()
        for row in rows:
            self.derived_table.add((row["fact"], row["rule"], " & ".join(row["premises"])))
        self.stats["derived"].set(len(rows), "by fol_fc_ask", "success")
        self.forward_message.setText(f"{len(rows)} new facts derived from {len(self.kb.facts)} facts and "
                                     f"{len(self.kb.rules)} rules.")
        self.forward_message.setStyleSheet(f"color: {style.SUCCESS};")

    def on_show(self):
        """
        Function: on_show
        Purpose : Refresh the tables when the page becomes visible.
        """
        self.refresh()
