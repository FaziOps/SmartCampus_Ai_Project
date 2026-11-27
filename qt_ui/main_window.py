"""
qt_ui/main_window.py
-----------------------------------------------------------------------
Main window of the Qt interface: a white sidebar (logo, Modules / Tools
groups, icon navigation), a top bar with a working search and the course
label, and the page area. Also: a small publish/subscribe event bus so
pages stay in sync (a booking made in the Service Desk appears in the
Scheduler, a fact told in the Knowledge Base changes the Service Desk),
a loading screen while the AI modules start, keyboard shortcuts and the
report-screenshot tool.
-----------------------------------------------------------------------
"""

import importlib
import os
import sys
import threading

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QMessageBox, QProgressBar, QPushButton, QStackedWidget, QVBoxLayout,
                               QWidget)

import config
from main import DEMO_REQUESTS
from qt_ui import style
from qt_ui.widgets import Badge, Page, Placeholder, install_wheel_guard, label, repolish

# key, label, search keywords, icon, module, class
PAGES = [
    ("desk", "Service desk", "request submit pipeline form", "grid", "qt_ui.page_desk", "ServiceDeskPage"),
    ("navigation", "Campus navigator", "route search map bfs ucs a* path", "route", "qt_ui.page_navigation",
     "NavigationPage"),
    ("knowledge", "Knowledge base", "logic facts rules fol query kb", "logic", "qt_ui.page_knowledge",
     "KnowledgePage"),
    ("scheduler", "CSP scheduler", "csp exam timetable rooms booking slots", "calendar", "qt_ui.page_scheduler",
     "SchedulerPage"),
    ("ann", "ANN priority", "neural network perceptron mlp training priority", "network", "qt_ui.page_ann",
     "AnnPage"),
    ("history", "History", "responses batch csv export demo", "history", "qt_ui.page_history", "HistoryPage"),
]


class SearchBox(QLineEdit):
    """
    Class: SearchBox
    Purpose: Top-bar search with live suggestions: pages, buildings
             (opens a route), logic queries (asks the KB) and request IDs.
    """

    def __init__(self, window):
        """
        Function: __init__
        Purpose : Field with icon, placeholder, Ctrl K hint and a popup list.
        """
        super().__init__()
        self.window = window
        self.results = []
        self.setObjectName("Search")
        self.setPlaceholderText("Search pages, buildings, logic queries or request IDs")
        self.setMinimumWidth(560)
        icon = QLabel(self)
        icon.setPixmap(style.icon_pixmap("search", style.MUTED, 18))
        icon.setStyleSheet("background: transparent;")
        icon.move(12, 10)
        self.hint = Badge("Ctrl K", style.MUTED, style.SURFACE)
        self.hint.setParent(self)
        self.popup = QListWidget(window)
        self.popup.setObjectName("Suggestions")
        self.popup.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.popup.hide()
        self.popup.itemClicked.connect(lambda item: self._choose(self.popup.row(item)))
        self.textEdited.connect(self._refresh)
        self.returnPressed.connect(lambda: self._choose(max(self.popup.currentRow(), 0)))

    def resizeEvent(self, event):
        """
        Function: resizeEvent
        Purpose : Keep the Ctrl K hint at the right edge.
        """
        super().resizeEvent(event)
        self.hint.adjustSize()
        self.hint.move(self.width() - self.hint.width() - 10, (self.height() - self.hint.height()) // 2)

    def keyPressEvent(self, event):
        """
        Function: keyPressEvent
        Purpose : Up / Down move through the suggestions, Escape closes.
        """
        if event.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up) and self.popup.isVisible():
            step = 1 if event.key() == Qt.Key.Key_Down else -1
            self.popup.setCurrentRow(max(0, min(self.popup.count() - 1, self.popup.currentRow() + step)))
            return
        if event.key() == Qt.Key.Key_Escape:
            self.popup.hide()
            self.clear()
            self.window.setFocus()
            return
        super().keyPressEvent(event)

    def focusOutEvent(self, event):
        """
        Function: focusOutEvent
        Purpose : Close the suggestions shortly after focus leaves.
        """
        super().focusOutEvent(event)
        QTimer.singleShot(150, self.popup.hide)

    def _matches(self, text):
        """
        Function: _matches
        Purpose : Suggestions for the typed text: (label, detail, action).
        """
        query = text.strip()
        lower = query.lower()
        if not lower:
            return []
        results = []
        for key, name, keywords, _, _, _ in PAGES:
            if lower in name.lower() or any(word.startswith(lower) for word in keywords.split()):
                results.append((name, "Open page", lambda k=key: self.window.navigate(k)))
        for building in self.window.system.campus_graph.nodes:
            if lower in building.lower().replace("_", " ") or lower in building.lower():
                results.append((building.replace("_", " "), "Route from the current start",
                                lambda b=building: self.window.route_to(b)))
        history = self.window.pages.get("history")
        for response in reversed(getattr(history, "responses", [])):
            if lower in str(response["request_id"]).lower() and response["request_id"] != "-":
                results.append((response["request_id"], f"{response['request_type']}, {response['status'].lower()}",
                                lambda r=response["request_id"]: self.window.open_request(r)))
        if "(" in query:
            results.append((query, "Ask the knowledge base", lambda q=query: self.window.ask_kb(q)))
        return results[:7]

    def _refresh(self, text):
        """
        Function: _refresh
        Purpose : Update and place the suggestion popup as the user types.
        """
        self.results = self._matches(text)
        self.popup.clear()
        if not self.results:
            self.popup.hide()
            return
        for name, detail, _ in self.results:
            item = QListWidgetItem(f"{name}      {detail}")
            self.popup.addItem(item)
        self.popup.setCurrentRow(0)
        corner = self.mapTo(self.window, QPoint(0, self.height() + 4))
        self.popup.setGeometry(corner.x(), corner.y(), self.width(), 12 + 36 * len(self.results))
        self.popup.show()
        self.popup.raise_()

    def _choose(self, index):
        """
        Function: _choose
        Purpose : Run a suggestion's action.
        """
        if not self.results:
            self.results = self._matches(self.text())
        if not self.results or index >= len(self.results):
            return
        _, _, action = self.results[index]
        self.popup.hide()
        self.clear()
        self.window.setFocus()
        action()


class NavItem(QWidget):
    """
    Class: NavItem
    Purpose: One sidebar entry: an accent edge marker and a checkable
             button with icon and label (keyboard reachable with Tab).
    """

    def __init__(self, text, icon_name, command):
        """
        Function: __init__
        Purpose : Marker, button and optional count badge.
        """
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 1, 16, 1)
        row.setSpacing(14)
        self.marker = QFrame()
        self.marker.setObjectName("NavMarker")
        self.marker.setFixedWidth(4)
        row.addWidget(self.marker)
        self.button = QPushButton(text)
        self.button.setProperty("nav", True)
        self.button.setCheckable(True)
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.icons = {state: style.icon_pixmap(icon_name, colour, 20)
                      for state, colour in (("idle", style.SUBTLE), ("active", style.PRIMARY))}
        self.button.setIcon(self.icons["idle"])
        self.button.setIconSize(self.icons["idle"].deviceIndependentSize().toSize())
        self.button.clicked.connect(lambda _=False: command())
        row.addWidget(self.button, 1)
        self.badge = Badge("0", style.DEEP, style.WASH)
        self.badge.setParent(self.button)
        self.badge.hide()

    def set_active(self, active):
        """
        Function: set_active
        Purpose : Active (accent marker, checked) or idle look.
        """
        self.button.setChecked(active)
        self.button.setIcon(self.icons["active" if active else "idle"])
        self.marker.setProperty("active", active)
        repolish(self.marker)

    def set_badge(self, count):
        """
        Function: set_badge
        Purpose : Show a live count on the right of the entry.
        """
        self.badge.set(str(count), style.DEEP, style.WASH)
        self.badge.adjustSize()
        self.badge.move(self.button.width() - self.badge.width() - 12, (self.button.height() - self.badge.height()) // 2)
        self.badge.setVisible(count > 0)


class MainWindow(QMainWindow):
    """
    Class: MainWindow
    Purpose: Root window: loading screen first, then sidebar + top bar +
             pages once the AI modules are ready.
    """

    def __init__(self):
        """
        Function: __init__
        Purpose : Window size, the event bus and the loading screen.
        """
        super().__init__()
        self.setWindowTitle("Smart Campus AI - Decision Support & Automation")
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1440, int(screen.width() * 0.92)), min(900, int(screen.height() * 0.9)))
        self.setMinimumSize(1120, 680)
        self.system = None
        self.pages = {}
        self.nav_items = {}
        self.subscribers = {}
        self.current_page = None
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)
        self._show_loading()

    # ---------------------------------------------------------------
    # Event bus
    # ---------------------------------------------------------------
    def subscribe(self, event_name, callback):
        """
        Function: subscribe
        Purpose : Register a callback for an event name.
        """
        self.subscribers.setdefault(event_name, []).append(callback)

    def publish(self, event_name, payload):
        """
        Function: publish
        Purpose : Call every subscriber; one failing page never stops the others.
        """
        for callback in self.subscribers.get(event_name, []):
            try:
                callback(payload)
            except Exception as error:          # keep the UI alive, but report the problem
                print(f"UI event '{event_name}' handler failed: {type(error).__name__}: {error}", file=sys.stderr)

    # ---------------------------------------------------------------
    # Start-up
    # ---------------------------------------------------------------
    def _show_loading(self):
        """
        Function: _show_loading
        Purpose : Loading screen while the KB, CSP, map and ANN start (the
                  ANN is trained with AIMA on the very first run).
        """
        screen = QWidget()
        screen.setObjectName("Loading")
        outer = QVBoxLayout(screen)
        outer.addStretch(2)
        logo = QLabel()
        logo.setPixmap(style.icon_pixmap("campus", style.PRIMARY, 56))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addWidget(logo)
        title = label("Smart Campus AI", "pageTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addWidget(title)
        subtitle = label("Decision support and automation for campus services", "subtitle")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addWidget(subtitle)
        outer.addSpacing(18)
        bar = QProgressBar()
        bar.setRange(0, 0)
        bar.setFixedWidth(320)
        outer.addWidget(bar, 0, Qt.AlignmentFlag.AlignHCenter)
        self.loading_message = label("Loading AIMA, the knowledge base, the CSP and the ANN…", "muted")
        self.loading_message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addWidget(self.loading_message)
        outer.addStretch(3)
        self.stack.addWidget(screen)
        self.outcome = {}

        def work():
            """
            Function: work
            Purpose : Build the SmartCampusSystem off the UI thread.
            """
            try:
                from router import SmartCampusSystem
                self.outcome["system"] = SmartCampusSystem(verbose=False)
            except Exception as error:          # shown in a dialog instead of crashing
                self.outcome["error"] = error

        self.loader = threading.Thread(target=work, daemon=True)
        self.loader.start()
        self.loading_timer = QTimer(self)
        self.loading_timer.timeout.connect(self._check_loaded)
        self.loading_timer.start(100)

    def _check_loaded(self):
        """
        Function: _check_loaded
        Purpose : Build the interface once the background start-up ends.
        """
        if self.loader.is_alive():
            return
        self.loading_timer.stop()
        if "error" in self.outcome:
            QMessageBox.critical(self, "Start-up failed", f"The AI modules could not start:\n\n{self.outcome['error']}")
            self.close()
            return
        self.system = self.outcome["system"]
        self._build_layout()

    def _build_layout(self):
        """
        Function: _build_layout
        Purpose : Sidebar + top bar + page stack; create every page.
        """
        shell = QWidget()
        row = QHBoxLayout(shell)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self._build_sidebar())
        right = QVBoxLayout()
        right.setSpacing(0)
        right.addWidget(self._build_topbar())
        self.page_stack = QStackedWidget()
        right.addWidget(self.page_stack, 1)
        row.addLayout(right, 1)
        for key, text, _, _, module_name, class_name in PAGES:
            page = self._create_page(text, module_name, class_name)
            self.pages[key] = page
            self.page_stack.addWidget(page)
        self.stack.addWidget(shell)
        self.stack.setCurrentWidget(shell)
        self.subscribe("request_processed", lambda _: self._update_history_badge())
        for index, (key, _, _, _, _, _) in enumerate(PAGES, start=1):
            QShortcut(QKeySequence(f"Ctrl+{index}"), self, activated=lambda k=key: self.navigate(k))
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self.search.setFocus)
        self.navigate("desk")

    def _create_page(self, text, module_name, class_name):
        """
        Function: _create_page
        Purpose : Import and build one page; a page that is not available
                  fails) shows an explanation instead of crashing.
        """
        try:
            module = importlib.import_module(module_name)
            return getattr(module, class_name)(self)
        except ModuleNotFoundError as error:
            if error.name != module_name:
                raise
            message = f"The page module {module_name} is missing from the project."
        except Exception as error:              # report and keep the rest of the app usable
            message = f"The page could not be built: {type(error).__name__}: {error}"
            print(message, file=sys.stderr)
        page = Page(self, text, "")
        page.column.addWidget(Placeholder(f"{text} is not available", message), 1)
        return page

    def _build_sidebar(self):
        """
        Function: _build_sidebar
        Purpose : Logo, navigation groups and the AI status footer.
        """
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(244)
        column = QVBoxLayout(sidebar)
        column.setContentsMargins(0, 24, 0, 22)
        column.setSpacing(2)
        brand = QHBoxLayout()
        brand.setContentsMargins(22, 0, 22, 22)
        logo = QLabel()
        logo.setPixmap(style.icon_pixmap("campus", style.PRIMARY, 30))
        brand.addWidget(logo)
        names = QVBoxLayout()
        names.setSpacing(0)
        brand_label = QLabel("Smart Campus")
        brand_label.setObjectName("Brand")
        names.addWidget(brand_label)
        names.addWidget(label("Decision desk", "muted"))
        brand.addLayout(names, 1)
        column.addLayout(brand)

        column.addWidget(self._group_label("Modules"))
        for key, text, _, icon_name, _, _ in PAGES:
            item = NavItem(text, icon_name, lambda k=key: self.navigate(k))
            self.nav_items[key] = item
            column.addWidget(item)
        column.addSpacing(10)
        column.addWidget(self._group_label("Tools"))
        column.addWidget(NavItem("Report screenshots", "camera", self.capture_screenshots))
        column.addWidget(NavItem("Keyboard shortcuts", "bolt", self.show_shortcuts))
        column.addStretch(1)

        footer = QVBoxLayout()
        footer.setContentsMargins(22, 0, 22, 0)
        status = QHBoxLayout()
        dot = QLabel()
        dot.setFixedSize(9, 9)
        dot.setStyleSheet(f"background: {style.SUCCESS_FILL}; border-radius: 4px;")
        status.addWidget(dot)
        ready = label("AI modules ready", "field")
        status.addWidget(ready, 1)
        footer.addLayout(status)
        metrics = self.system.priority_predictor.metrics or {}
        if metrics:
            footer.addWidget(label(f"MLP {metrics['mlp_accuracy']:.0%} accuracy, built on aima-python", "muted",
                                   wrap=True))
        column.addLayout(footer)
        return sidebar

    @staticmethod
    def _group_label(text):
        """
        Function: _group_label
        Purpose : Quiet group label in the sidebar ("Modules").
        """
        widget = QLabel(text)
        widget.setObjectName("GroupLabel")
        widget.setContentsMargins(26, 8, 0, 6)
        return widget

    def _build_topbar(self):
        """
        Function: _build_topbar
        Purpose : White top bar: search on the left, course label right.
        """
        bar = QFrame()
        bar.setObjectName("Topbar")
        bar.setFixedHeight(70)
        row = QHBoxLayout(bar)
        row.setContentsMargins(32, 0, 32, 0)
        self.search = SearchBox(self)
        row.addWidget(self.search)
        row.addStretch(1)
        row.addWidget(label("AL2002  ·  AI Lab  ·  Fall 2026", "muted"))
        return bar

    # ---------------------------------------------------------------
    # Navigation and search actions
    # ---------------------------------------------------------------
    def navigate(self, key):
        """
        Function: navigate
        Purpose : Show a page and highlight its sidebar entry.
        """
        if key not in self.pages:
            return
        self.current_page = key
        for name, item in self.nav_items.items():
            item.set_active(name == key)
        page = self.pages[key]
        self.page_stack.setCurrentWidget(page)
        if hasattr(page, "on_show"):
            page.on_show()

    def _update_history_badge(self):
        """
        Function: _update_history_badge
        Purpose : Live count of responses next to "History" in the sidebar.
        """
        history = self.pages.get("history")
        if history is not None and hasattr(history, "responses"):
            self.nav_items["history"].set_badge(len(history.responses))

    def route_to(self, building):
        """
        Function: route_to
        Purpose : Open the navigator with this building as the goal.
        """
        page = self.pages["navigation"]
        self.navigate("navigation")
        if hasattr(page, "set_route"):
            page.set_route(None, building)

    def ask_kb(self, query):
        """
        Function: ask_kb
        Purpose : Run a logic query on the Knowledge Base page.
        """
        page = self.pages["knowledge"]
        self.navigate("knowledge")
        if hasattr(page, "ask_query"):
            page.ask_query(query)

    def open_request(self, request_id):
        """
        Function: open_request
        Purpose : Show one response on the History page.
        """
        self.navigate("history")
        page = self.pages["history"]
        if hasattr(page, "select_request"):
            page.select_request(request_id)

    def show_shortcuts(self):
        """
        Function: show_shortcuts
        Purpose : List the keyboard shortcuts.
        """
        lines = [f"Ctrl+{index}    {text}" for index, (_, text, _, _, _, _) in enumerate(PAGES, start=1)]
        QMessageBox.information(self, "Keyboard shortcuts",
                                "\n".join(lines + ["", "Ctrl+K    Search", "Tab        Move between controls",
                                                   "Enter      Activate the focused button"]))

    def capture_screenshots(self):
        """
        Function: capture_screenshots
        Purpose : Visit every page (with a full-service request on the
                  Service Desk) and save a PNG of the window for the Word
                  report in outputs/screenshots/ui_*.png. Qt grabs its own
                  window, so no screen-capture permission is needed.
        """
        os.makedirs(config.SCREENSHOT_DIRECTORY, exist_ok=True)

        def call(key, method, *args):
            """
            Function: call
            Purpose : Call a page method if that page provides it.
            """
            target = getattr(self.pages.get(key), method, None)
            return target(*args) if target else None

        plan = [("desk", lambda: call("desk", "submit", DEMO_REQUESTS[7]["request"]), 2600),
                ("desk_rejected", lambda: call("desk", "submit", DEMO_REQUESTS[3]["request"]), 1800),
                ("navigation", lambda: call("navigation", "compare"), 700),
                ("knowledge", lambda: call("knowledge", "ask"), 700),
                ("scheduler", lambda: (call("scheduler", "solve"), call("scheduler", "compare")), 700),
                ("ann", lambda: None, 900),
                ("history", lambda: None, 700)]
        saved = []

        def shoot(index):
            """
            Function: shoot
            Purpose : Save the previous page, then prepare the next one.
            """
            if index > 0:
                path = os.path.join(config.SCREENSHOT_DIRECTORY, f"ui_{index:02d}_{plan[index - 1][0]}.png")
                if self.grab().save(path):
                    saved.append(path)
            if index == len(plan):
                QMessageBox.information(self, "Screenshots",
                                        f"Saved {len(saved)} screenshots to\n{config.SCREENSHOT_DIRECTORY}\n\n"
                                        "Run generate_report.py to put them in the Word report.")
                return
            name, prepare, delay = plan[index]
            self.navigate(name.split("_")[0])
            prepare()
            QTimer.singleShot(delay, lambda: shoot(index + 1))

        shoot(0)


def run():
    """
    Function: run
    Purpose : Start the Qt interface.
    """
    application = QApplication.instance() or QApplication(sys.argv)
    application.setApplicationName("Smart Campus AI")
    style.apply(application)
    install_wheel_guard(application)
    window = MainWindow()
    window.show()
    return application.exec()


__all__ = ["MainWindow", "PAGES", "run"]
