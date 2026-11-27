"""
qt_ui/page_ann.py
-----------------------------------------------------------------------
ANN Priority - shows the AIMA Perceptron and MLP: accuracy, learning
curves, confusion matrices and the training data; retrains them in the
background; and offers a live "what-if" predictor with sliders.
Reminder shown on the page: the ANN predicts PRIORITY ONLY.
-----------------------------------------------------------------------
"""

import threading

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QProgressBar, QSlider, QSpinBox,
                               QTabWidget, QVBoxLayout)

import config
import preprocessing
from ann_module import MLP_EPOCHS, MLP_LEARNING_RATE, ModelError, PriorityPredictor
from qt_ui import charts, style
from qt_ui.widgets import Card, FigurePanel, Page, hline, label
SLIDERS = (("severity", "x3 Severity", 1, 5, 1), ("time_sensitivity", "x4 Time sensitivity", 1, 5, 1),
           ("crowd_level", "x5 Crowd level", 1, 5, 1), ("distance", "x6 Route distance", 0, 15, 10))


class AnnPage(Page):
    """
    Class: AnnPage
    Purpose: Training dashboard and interactive predictor for the ANN.
    """

    def __init__(self, app):
        """
        Function: __init__
        Purpose : Build the KPI row, charts, training controls and predictor.
        """
        super().__init__(app, "ANN priority model",
                         "Perceptron (binary baseline) and MLP 7-4-3-4 (final multiclass model) built with aima "
                         "learning.network and trained with BackPropagationLearner.")
        self.training_thread = None
        self.progress = {}
        self.train_button = self.header.add_button("Retrain models", self.retrain, primary=True)
        self.tiles = self.add_stats([("mlp", "MLP accuracy", "4 classes"), ("perceptron", "Perceptron accuracy",
                                                                             "urgent or not"),
                                     ("train", "Training samples", "synthetic requests"),
                                     ("test", "Test samples", "held out")])
        body = QHBoxLayout()
        body.setSpacing(20)
        body.addWidget(self._build_charts(), 7, Qt.AlignmentFlag.AlignTop)
        side = QVBoxLayout()
        side.setSpacing(20)
        side.addWidget(self._build_training())
        side.addWidget(self._build_predictor(), 1)
        body.addLayout(side, 5)
        self.column.addLayout(body, 1)
        self.refresh()

    @property
    def predictor(self):
        """
        Function: predictor
        Purpose : The predictor currently used by the running system.
        """
        return self.app.system.priority_predictor

    # ---------------------------------------------------------------
    # Layout
    # ---------------------------------------------------------------
    def _build_training(self):
        """
        Function: _build_training
        Purpose : Training controls card (epochs, learning rate, progress).
        """
        card = Card("Training", "Settings for the next retrain.")
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.addWidget(label("MLP epochs", "field"), 0, 0)
        grid.addWidget(label("Learning rate", "field"), 0, 1)
        self.epochs = QSpinBox()
        self.epochs.setRange(5, 500)
        self.epochs.setValue(MLP_EPOCHS)
        grid.addWidget(self.epochs, 1, 0)
        self.learning_rate = QComboBox()
        self.learning_rate.setEditable(True)
        self.learning_rate.addItems(["0.01", "0.05", "0.1", "0.3", "0.5"])
        self.learning_rate.setEditText(str(MLP_LEARNING_RATE))
        grid.addWidget(self.learning_rate, 1, 1)
        for widget in (self.epochs, self.learning_rate):
            widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        card.body_layout.addLayout(grid)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setFixedHeight(8)
        card.body_layout.addSpacing(8)
        card.body_layout.addWidget(self.progress_bar)
        self.train_message = label("Models loaded from disk.", "muted", wrap=True)
        card.body_layout.addWidget(self.train_message)
        return card

    def _build_charts(self):
        """
        Function: _build_charts
        Purpose : Tabs with learning curves, confusion matrices and data.
        """
        card = Card(padding=14)
        tabs = QTabWidget()
        tabs.setDocumentMode(True)
        self.curve_panel = FigurePanel(7, 3.4, minimum_height=360)
        self.confusion_panel = FigurePanel(7, 3.4, minimum_height=360)
        self.data_panel = FigurePanel(7, 3.4, minimum_height=360)
        for panel in (self.curve_panel, self.confusion_panel, self.data_panel):
            panel.setMaximumHeight(400)
        tabs.addTab(self.curve_panel, "Learning curves")
        tabs.addTab(self.confusion_panel, "Confusion matrices")
        tabs.addTab(self.data_panel, "Training data")
        card.body_layout.addWidget(tabs)
        card.body_layout.addStretch(1)
        return card

    def _build_predictor(self):
        """
        Function: _build_predictor
        Purpose : "What-if" inputs x1..x7 in two groups (the request, the
                  situation), each slider on its own row with its value,
                  then the live prediction and its probability bars.
        """
        card = Card("What-if predictor",
                    "Change an input and both networks predict again. The ANN predicts priority only; permission "
                    "is always decided by the Logic / KB module.", padding=20)
        body = card.body_layout
        body.setSpacing(0)

        body.addWidget(label("The request", "groupLabel"))
        body.addSpacing(8)
        self.role = QComboBox()
        self.role.addItems(config.VALID_ROLES)
        self.request_type = QComboBox()
        self.request_type.addItems(config.REQUEST_TYPES)
        self.request_type.setCurrentText("Urgent_Service_Request")
        for text, box in (("x1  Role", self.role), ("x2  Request type", self.request_type)):
            box.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            box.currentTextChanged.connect(lambda _: self.predict())
            body.addWidget(label(text, "field"))
            body.addSpacing(4)
            body.addWidget(box)
            body.addSpacing(12)

        body.addSpacing(6)
        body.addWidget(label("The situation", "groupLabel"))
        body.addSpacing(8)
        self.sliders, self.value_labels = {}, {}
        defaults = {"severity": 4, "time_sensitivity": 4, "crowd_level": 3, "distance": 40}
        for key, text, low, high, scale in SLIDERS:
            row = QHBoxLayout()
            row.addWidget(label(text.replace(" ", "  ", 1), "field"))
            row.addStretch(1)
            self.value_labels[key] = label("", "field")
            row.addWidget(self.value_labels[key])
            body.addLayout(row)
            body.addSpacing(6)
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(low * scale, high * scale)
            slider.setValue(defaults[key])
            slider.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            slider.valueChanged.connect(lambda _: self.predict())
            body.addWidget(slider)
            body.addSpacing(16)
            self.sliders[key] = (slider, scale)
        self.eligible = QCheckBox("x7  Registered campus user")
        self.eligible.setChecked(True)
        self.eligible.toggled.connect(lambda _: self.predict())
        body.addWidget(self.eligible)

        body.addSpacing(18)
        body.addWidget(hline())
        body.addSpacing(14)
        body.addWidget(label("Prediction", "groupLabel"))
        body.addSpacing(4)
        self.prediction_label = label("", "bigFigure")
        body.addWidget(self.prediction_label)
        body.addSpacing(2)
        self.perceptron_label = label("", "muted", wrap=True)
        body.addWidget(self.perceptron_label)
        body.addSpacing(8)
        self.predict_panel = FigurePanel(4, 1.9, minimum_height=180)
        body.addWidget(self.predict_panel, 1)
        return card

    # ---------------------------------------------------------------
    # Drawing
    # ---------------------------------------------------------------
    def refresh(self):
        """
        Function: refresh
        Purpose : Update tiles and charts from the current predictor.
        """
        metrics = self.predictor.metrics or {}
        if metrics:
            self.tiles["perceptron"].set(f"{metrics['perceptron_accuracy']:.1%}", "urgent or not", "info")
            self.tiles["mlp"].set(f"{metrics['mlp_accuracy']:.1%}", "4 priority classes", "success")
            self.tiles["train"].set(metrics["train_size"], "synthetic requests", "info")
            self.tiles["test"].set(metrics["test_size"], "held out", "info")
        self._draw_curves()
        self._draw_confusions(metrics)
        self._draw_data(metrics)
        self.predict()

    def _draw_curves(self):
        """
        Function: _draw_curves
        Purpose : Test accuracy per epoch, one small multiple per network
                  on a shared 0-100 % axis, with a light band up to the
                  training accuracy (so the two never overlap as lines).
        """
        figure = self.curve_panel.figure
        figure.clear()
        axes = figure.subplots(1, 2, sharey=True)
        for axis, (network, name) in zip(axes, ((self.predictor.perceptron, "Perceptron"),
                                                (self.predictor.mlp, "MLP 7-4-3-4"))):
            history = network.history
            charts.base_axis(axis, grid_axis="y")
            if history.get("train_accuracy"):
                epochs = list(range(1, len(history["train_accuracy"]) + 1))
                charts.accuracy_with_band(axis, epochs, history["test_accuracy"], history["train_accuracy"])
                axis.set_xlim(1, epochs[-1] * 1.12)
            charts.percent_axis(axis)
            axis.set_xlabel("Epoch")
            charts.title(axis, name, f"learning rate {network.learning_rate}, {network.epochs} epochs")
        charts.band_legend(figure)
        figure.get_layout_engine().set(rect=(0, 0, 1, 0.93))
        self.curve_panel.redraw()

    def _draw_confusions(self, metrics):
        """
        Function: _draw_confusions
        Purpose : Both confusion matrices as tiles: count and row share.
        """
        figure = self.confusion_panel.figure
        figure.clear()
        if not metrics:
            self.confusion_panel.redraw()
            return
        axes = figure.subplots(1, 2, gridspec_kw={"width_ratios": [1, 1.6]})
        for axis, (key, names, name, detail) in zip(axes, (
                ("perceptron_confusion", ["Not urgent", "Urgent"], "Perceptron", "binary: urgent or not"),
                ("mlp_confusion", config.PRIORITY_CLASSES, "MLP", "four priority classes"))):
            matrix = np.asarray(metrics[key]).tolist()
            charts.heat_cells(axis, matrix, names, names)
            charts.title(axis, name, detail)
        self.confusion_panel.redraw()

    def _draw_data(self, metrics):
        """
        Function: _draw_data
        Purpose : Class distribution of the synthetic training data.
        """
        figure = self.data_panel.figure
        figure.clear()
        axis = figure.add_subplot(111)
        distribution = (metrics or {}).get("class_distribution", {})
        if distribution:
            names = list(distribution)
            charts.bars(axis, names, [distribution[n] for n in names], colours=style.PRIORITY_COLOURS,
                        value_format="{:.0f}", thickness=24)
        charts.title(axis, "Training data by priority class",
                     f"{(metrics or {}).get('samples', 0)} synthetic campus requests; the label is a weighted "
                     "urgency score plus noise")
        self.data_panel.redraw()

    def predict(self):
        """
        Function: predict
        Purpose : Build the 7-feature vector from the inputs and predict.
        """
        values = {key: slider.value() / scale for key, (slider, scale) in self.sliders.items()}
        levels = {key: int(round(values[key])) for key in ("severity", "time_sensitivity", "crowd_level")}
        distance = round(values["distance"], 1)
        for key, value in levels.items():
            self.value_labels[key].setText(str(value))
        self.value_labels["distance"].setText(f"{distance}")
        request = {"role": self.role.currentText(), "request_type": self.request_type.currentText(), **levels}
        vector = preprocessing.build_feature_vector(request, distance, self.eligible.isChecked())
        try:
            result = self.predictor.predict(vector)
        except ModelError as error:
            self.prediction_label.setText(str(error))
            self.prediction_label.setStyleSheet(f"color: {style.DANGER};")
            return
        self.prediction_label.setText(f"{result['priority']}  {result['confidence']:.0%}")
        self.prediction_label.setStyleSheet(f"color: {style.PRIORITY_COLOURS[result['priority']]};")
        self.perceptron_label.setText(
            f"MLP confidence shown. Perceptron output {result['perceptron_output']:.2f}, so "
            f"{'urgent (Urgent or High)' if result['perceptron_urgent'] else 'not urgent (Normal or Low)'}.")
        figure = self.predict_panel.figure
        figure.clear()
        axis = figure.add_subplot(111)
        names = list(result["probabilities"])
        charts.bars(axis, names, [result["probabilities"][n] for n in names], highlight=names.index(result["priority"]),
                    horizontal=True, thickness=12, maximum=1.0, track=True)
        self.predict_panel.redraw()

    # ---------------------------------------------------------------
    # Training
    # ---------------------------------------------------------------
    def retrain(self):
        """
        Function: retrain
        Purpose : Validate the settings and train a NEW predictor in a
                  background thread; swap it in when finished.
        """
        try:
            epochs, learning_rate = self.epochs.value(), float(self.learning_rate.currentText())
            if not 5 <= epochs <= 500 or not 0 < learning_rate <= 5:
                raise ValueError
        except ValueError:
            self.train_message.setText("Epochs must be 5-500 and the learning rate 0-5.")
            self.train_message.setStyleSheet(f"color: {style.DANGER};")
            return
        self.train_button.setEnabled(False)
        self.progress = {"value": 0, "text": "Generating the dataset…"}
        self.new_predictor = PriorityPredictor()

        def on_progress(stage, epoch, total):
            """
            Function: on_progress
            Purpose : Called from the training thread after every epoch.
            """
            share, start = (0.25, 0) if stage == "Perceptron" else (0.75, 25)
            self.progress = {"value": start + share * 100 * epoch / total, "text": f"{stage}: epoch {epoch}/{total}"}

        def work():
            """
            Function: work
            Purpose : Background training job.
            """
            try:
                self.new_predictor.train(mlp_epochs=epochs, mlp_learning_rate=learning_rate, verbose=False,
                                         progress_callback=on_progress)
                self.progress["done"] = True
            except (ModelError, ValueError, OSError) as error:
                self.progress["error"] = str(error)

        self.training_thread = threading.Thread(target=work, daemon=True)
        self.training_thread.start()
        QTimer.singleShot(120, self._poll_training)

    def _poll_training(self):
        """
        Function: _poll_training
        Purpose : Update the progress bar until training ends.
        """
        self.progress_bar.setValue(int(self.progress.get("value", 0)))
        self.train_message.setText(self.progress.get("text", ""))
        self.train_message.setStyleSheet(f"color: {style.DEEP};")
        if self.training_thread.is_alive():
            QTimer.singleShot(120, self._poll_training)
            return
        self.train_button.setEnabled(True)
        if "error" in self.progress:
            self.train_message.setText(f"Training failed: {self.progress['error']}")
            self.train_message.setStyleSheet(f"color: {style.DANGER};")
            return
        self.app.system.priority_predictor = self.new_predictor
        self.progress_bar.setValue(100)
        self.train_message.setText("Training finished. The new weights are saved and in use.")
        self.train_message.setStyleSheet(f"color: {style.SUCCESS};")
        self.refresh()
