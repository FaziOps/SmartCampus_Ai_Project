"""
ann_module.py
-----------------------------------------------------------------------
Module 3.3 - ANN Priority Module (built on AIMA learning.py)

Predicts the urgency / priority of a request.

  * Perceptron : binary baseline (1 = Urgent/High, 0 = Normal/Low)
                 aima network(8, [], 1) - one sigmoid unit, inputs x1..x7 + bias
  * MLP        : final multiclass model 7(+bias) -> 4 -> 3 -> 4
                 aima network(8, [4, 3], 4) - outputs Urgent/High/Normal/Low
  Both are trained with aima learning.BackPropagationLearner and wrapped
  in aima learning.DataSet objects.

The training data is a synthetic campus dataset generated with numpy
and stored with pandas.

IMPORTANT RULE: the ANN predicts PRIORITY ONLY. It never grants
permission and never replaces the Logic / KB validation.
-----------------------------------------------------------------------
"""

import json
import os
import random
from contextlib import contextmanager

import numpy as np
import pandas as pd

import config
from aima_bridge import aima_learning

NUMBER_OF_INPUTS = len(config.ANN_FEATURE_NAMES) + 1      # x1..x7 + bias input
PERCEPTRON_LEARNING_RATE, PERCEPTRON_EPOCHS = 0.1, 40
MLP_LEARNING_RATE, MLP_EPOCHS = 0.05, 60


class ModelError(Exception):
    """Raised for invalid model input or untrained models."""


# -------------------------------------------------------------------
# Synthetic dataset
# -------------------------------------------------------------------
REQUEST_TYPE_URGENCY = {
    "Navigation_Only": 0.2, "Eligibility_Check": 0.1, "Booking_or_Scheduling": 0.3,
    "Urgent_Service_Request": 1.0, "Full_Service_Request": 0.6,
}
ROLE_URGENCY = {"Student": 0.3, "Instructor": 0.6, "Staff": 0.5}
PRIORITY_THRESHOLDS = (0.65, 0.50, 0.35)       # Urgent >= .65 > High >= .50 > Normal >= .35 > Low


def scale_level(level_value):
    """
    Function: scale_level
    Purpose : Map a 1..5 level (severity, time sensitivity, crowd) to [0, 1].
    """
    return (np.asarray(level_value, dtype=float) - config.LEVEL_MIN) / (config.LEVEL_MAX - config.LEVEL_MIN)


def generate_dataset(number_of_samples=1500, random_seed=config.RANDOM_SEED, save_path=None):
    """
    Function: generate_dataset
    Purpose : Create a synthetic but realistic campus request dataset.
              The hidden urgency score is a weighted sum of the inputs
              (severity and time sensitivity matter most) plus Gaussian
              noise; thresholds turn it into four priority classes.
    Returns : pandas DataFrame with raw columns, scaled features x1..x7,
              'priority' (class name), 'priority_index' and 'is_urgent'
    """
    if number_of_samples < 50:
        raise ModelError("Use at least 50 samples to train the ANN.")
    generator = np.random.default_rng(random_seed)
    roles = generator.choice(config.VALID_ROLES, size=number_of_samples, p=[0.6, 0.25, 0.15])
    request_types = generator.choice(config.REQUEST_TYPES, size=number_of_samples)
    severity = generator.integers(1, 6, size=number_of_samples)
    time_sensitivity = generator.integers(1, 6, size=number_of_samples)
    crowd_level = generator.integers(1, 6, size=number_of_samples)
    distance = np.round(generator.uniform(0, config.MAX_ROUTE_DISTANCE, size=number_of_samples), 1)
    eligibility = generator.integers(0, 2, size=number_of_samples)

    data_frame = pd.DataFrame({
        "role": roles, "request_type": request_types, "severity": severity,
        "time_sensitivity": time_sensitivity, "crowd_level": crowd_level,
        "distance": distance, "eligibility": eligibility,
    })
    features = encode_dataframe(data_frame)
    urgency_score = (0.35 * features[:, 2] + 0.25 * features[:, 3] + 0.10 * features[:, 4]
                     + 0.10 * features[:, 5]
                     + 0.08 * data_frame["request_type"].map(REQUEST_TYPE_URGENCY).to_numpy()
                     + 0.07 * data_frame["role"].map(ROLE_URGENCY).to_numpy()
                     + 0.05 * features[:, 6]
                     + generator.normal(0, 0.03, size=number_of_samples))
    priority_index = np.select(
        [urgency_score >= PRIORITY_THRESHOLDS[0], urgency_score >= PRIORITY_THRESHOLDS[1],
         urgency_score >= PRIORITY_THRESHOLDS[2]], [0, 1, 2], default=3)

    for column_index, feature_name in enumerate(config.ANN_FEATURE_NAMES):
        data_frame[f"x{column_index + 1}_{feature_name}"] = np.round(features[:, column_index], 4)
    data_frame["urgency_score"] = np.round(urgency_score, 4)
    data_frame["priority_index"] = priority_index
    data_frame["priority"] = [config.PRIORITY_CLASSES[i] for i in priority_index]
    data_frame["is_urgent"] = (priority_index <= 1).astype(int)

    if save_path:
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        data_frame.to_csv(save_path, index=False)
    return data_frame


def encode_dataframe(data_frame):
    """
    Function: encode_dataframe
    Purpose : Convert raw request columns into the scaled feature matrix
              in the fixed order x1 Role ... x7 Eligibility (all in [0,1]).
    """
    role_codes = data_frame["role"].map(config.ROLE_ENCODING)
    type_codes = data_frame["request_type"].map(config.REQUEST_TYPE_ENCODING)
    if role_codes.isna().any() or type_codes.isna().any():
        raise ModelError("Dataset contains an unknown role or request type.")
    return np.column_stack([
        role_codes.to_numpy(dtype=float) / (len(config.VALID_ROLES) - 1),
        type_codes.to_numpy(dtype=float) / (len(config.REQUEST_TYPES) - 1),
        scale_level(data_frame["severity"]),
        scale_level(data_frame["time_sensitivity"]),
        scale_level(data_frame["crowd_level"]),
        np.clip(data_frame["distance"].to_numpy(dtype=float) / config.MAX_ROUTE_DISTANCE, 0, 1),
        data_frame["eligibility"].to_numpy(dtype=float),
    ])


def train_test_split(features, labels, test_ratio=0.2, random_seed=config.RANDOM_SEED):
    """
    Function: train_test_split
    Purpose : Shuffle the data with numpy and split it into train/test parts.
    """
    generator = np.random.default_rng(random_seed)
    order = generator.permutation(len(features))
    test_count = int(len(features) * test_ratio)
    test_indices, train_indices = order[:test_count], order[test_count:]
    return features[train_indices], features[test_indices], labels[train_indices], labels[test_indices]


def confusion_matrix(true_labels, predicted_labels, number_of_classes):
    """
    Function: confusion_matrix
    Purpose : Count (true, predicted) pairs into a square numpy matrix.
    """
    matrix = np.zeros((number_of_classes, number_of_classes), dtype=int)
    for true_label, predicted_label in zip(true_labels, predicted_labels):
        matrix[int(true_label), int(predicted_label)] += 1
    return matrix




# -------------------------------------------------------------------
# AIMA neural networks
# -------------------------------------------------------------------
def to_aima_rows(features, labels):
    """
    Function: to_aima_rows
    Purpose : Turn a feature matrix + labels into AIMA example rows:
              [x1..x7, bias=1.0, label]. The constant bias input plays the
              role of the bias weight b in the project diagrams (AIMA's
              network() has no separate bias unit).
    """
    return [[float(value) for value in row] + [1.0, int(label)] for row, label in zip(features, labels)]


def make_aima_dataset(rows, name):
    """
    Function: make_aima_dataset
    Purpose : Wrap example rows in an AIMA learning.DataSet whose inputs
              are the 7 features + bias and whose target is the last column.
    """
    attribute_names = [f"x{i + 1}" for i in range(NUMBER_OF_INPUTS - 1)] + ["bias", "target"]
    return aima_learning.DataSet(examples=rows, inputs=list(range(NUMBER_OF_INPUTS)),
                                 target=NUMBER_OF_INPUTS, attr_names=attribute_names, name=name)


@contextmanager
def keep_current_weights(net):
    """
    Function: keep_current_weights
    Purpose : AIMA's BackPropagationLearner always starts by giving every
              unit random weights (through utils.random_weights). To train
              one epoch at a time - so that a learning curve can be drawn -
              we temporarily make that hook return the CURRENT weights, in
              the same order AIMA visits the units. The learning rule itself
              is AIMA's, untouched.
    """
    saved_weights = iter([list(node.weights) for layer in net for node in layer])
    original_hook = aima_learning.random_weights
    aima_learning.random_weights = lambda min_value, max_value, num_weights: next(saved_weights)
    try:
        yield
    finally:
        aima_learning.random_weights = original_hook


class AimaNetwork:
    """
    Class: AimaNetwork
    Purpose: A feed-forward network built with aima learning.network() and
             trained with aima learning.BackPropagationLearner().
               * hidden_layers = []      -> Perceptron (single sigmoid unit)
               * hidden_layers = [4, 3]  -> MLP 7(+bias) -> 4 -> 3 -> 4
    """

    def __init__(self, hidden_layers, output_units, learning_rate, epochs, name):
        """
        Function: __init__
        Purpose : Store the architecture and training settings.
        """
        self.hidden_layers = list(hidden_layers)
        self.output_units = output_units
        self.learning_rate = learning_rate
        self.epochs = epochs
        self.name = name
        self.net = None
        self.history = {"train_accuracy": [], "test_accuracy": [], "train_error": []}

    @property
    def trained(self):
        """
        Function: trained
        Purpose : True once the network has weights.
        """
        return self.net is not None

    @property
    def layer_sizes(self):
        """
        Function: layer_sizes
        Purpose : Units per layer, input layer included (bias counted).
        """
        return [NUMBER_OF_INPUTS] + self.hidden_layers + [self.output_units]

    def fit(self, train_rows, test_rows=None, progress_callback=None):
        """
        Function: fit
        Purpose : Train with AIMA back-propagation, one epoch per call, and
                  record train/test accuracy after every epoch.
        Inputs  : progress_callback(epoch, epochs, train_acc, test_acc)
                  optional, used by the UI progress bar
        """
        random.seed(config.RANDOM_SEED)
        dataset = make_aima_dataset(train_rows, self.name)
        self.net = aima_learning.network(NUMBER_OF_INPUTS, self.hidden_layers, self.output_units)
        self.history = {"train_accuracy": [], "test_accuracy": [], "train_error": []}
        for epoch in range(self.epochs):
            if epoch == 0:
                aima_learning.BackPropagationLearner(dataset, self.net, self.learning_rate, 1)
            else:
                with keep_current_weights(self.net):
                    aima_learning.BackPropagationLearner(dataset, self.net, self.learning_rate, 1)
            train_accuracy = self.accuracy(train_rows)
            test_accuracy = self.accuracy(test_rows) if test_rows else float("nan")
            self.history["train_accuracy"].append(train_accuracy)
            self.history["test_accuracy"].append(test_accuracy)
            self.history["train_error"].append(1 - train_accuracy)
            if progress_callback:
                progress_callback(epoch + 1, self.epochs, train_accuracy, test_accuracy)
        return self

    def output_activations(self, inputs):
        """
        Function: output_activations
        Purpose : Forward pass (same computation as AIMA's predict) that
                  returns every output unit's sigmoid activation.
        """
        if not self.trained:
            raise ModelError(f"{self.name} is not trained yet.")
        if len(inputs) != NUMBER_OF_INPUTS:
            raise ModelError(f"{self.name} expects {NUMBER_OF_INPUTS} inputs, got {len(inputs)}.")
        for value, input_unit in zip(inputs, self.net[0]):
            input_unit.value = value
        for layer in self.net[1:]:
            for unit in layer:
                incoming = [source.value for source in unit.inputs]
                unit.value = unit.activation(aima_learning.dot_product(incoming, unit.weights))
        return [unit.value for unit in self.net[-1]]

    def predict(self, inputs):
        """
        Function: predict
        Purpose : Class index: argmax of the outputs (AIMA find_max_node),
                  or output >= 0.5 for a single-output perceptron.
        """
        outputs = self.output_activations(inputs)
        if self.output_units == 1:
            return int(outputs[0] >= 0.5)
        return aima_learning.find_max_node(self.net[-1])

    def accuracy(self, rows):
        """
        Function: accuracy
        Purpose : Fraction of example rows predicted correctly.
        """
        if not rows:
            return float("nan")
        return sum(self.predict(row[:-1]) == row[-1] for row in rows) / len(rows)

    def to_dict(self):
        """
        Function: to_dict
        Purpose : Weights + settings as a JSON-friendly dictionary.
        """
        return {"name": self.name, "hidden_layers": self.hidden_layers, "output_units": self.output_units,
                "learning_rate": self.learning_rate, "epochs": self.epochs, "history": self.history,
                "weights": [[list(unit.weights) for unit in layer] for layer in self.net]}

    def load_dict(self, data):
        """
        Function: load_dict
        Purpose : Rebuild the AIMA network and copy the saved weights in.
        """
        self.hidden_layers, self.output_units = list(data["hidden_layers"]), int(data["output_units"])
        self.learning_rate, self.epochs = data["learning_rate"], data["epochs"]
        self.history = data.get("history", self.history)
        self.net = aima_learning.network(NUMBER_OF_INPUTS, self.hidden_layers, self.output_units)
        if len(data["weights"]) != len(self.net):
            raise ModelError("Saved weights do not match the network shape.")
        for layer, saved_layer in zip(self.net, data["weights"]):
            if len(layer) != len(saved_layer):
                raise ModelError("Saved weights do not match the network shape.")
            for unit, saved_weights in zip(layer, saved_layer):
                unit.weights = list(saved_weights)
        return self


class PriorityPredictor:
    """
    Class: PriorityPredictor
    Purpose: Owns the Perceptron (binary baseline) and the MLP (final
             multiclass model). Remember: it predicts PRIORITY ONLY.
    """

    def __init__(self):
        """
        Function: __init__
        Purpose : Create both untrained AIMA networks with default settings.
        """
        self.perceptron = AimaNetwork([], 1, PERCEPTRON_LEARNING_RATE, PERCEPTRON_EPOCHS, "Perceptron")
        self.mlp = AimaNetwork(list(config.MLP_HIDDEN_LAYERS), len(config.PRIORITY_CLASSES),
                               MLP_LEARNING_RATE, MLP_EPOCHS, "MLP")
        self.metrics = None

    def train(self, number_of_samples=1500, mlp_epochs=MLP_EPOCHS, mlp_learning_rate=MLP_LEARNING_RATE,
              perceptron_epochs=PERCEPTRON_EPOCHS, verbose=True, progress_callback=None):
        """
        Function: train
        Purpose : Generate the dataset, train both networks with AIMA,
                  evaluate them on the held-out 20 % and save everything.
        Inputs  : progress_callback(stage, epoch, epochs) for the UI
        Returns : metrics dict
        """
        if not 5 <= mlp_epochs <= 1000 or not 5 <= perceptron_epochs <= 1000:
            raise ModelError("Epochs must be between 5 and 1000.")
        if not 0 < mlp_learning_rate <= 5:
            raise ModelError("Learning rate must be between 0 and 5.")
        data_frame = generate_dataset(number_of_samples, save_path=config.ANN_DATASET_PATH)
        features = data_frame[[f"x{i + 1}_{n}" for i, n in enumerate(config.ANN_FEATURE_NAMES)]].to_numpy()
        train_x, test_x, train_y, test_y = train_test_split(features, data_frame["priority_index"].to_numpy())
        _, _, train_b, test_b = train_test_split(features, data_frame["is_urgent"].to_numpy())
        multiclass_train, multiclass_test = to_aima_rows(train_x, train_y), to_aima_rows(test_x, test_y)
        binary_train, binary_test = to_aima_rows(train_x, train_b), to_aima_rows(test_x, test_b)

        def report(stage):
            """
            Function: report
            Purpose : Build a per-epoch callback for one training stage.
            """
            def callback(epoch, epochs, train_accuracy, test_accuracy):
                """
                Function: callback
                Purpose : Print progress and forward it to the UI.
                """
                if verbose and (epoch % 10 == 0 or epoch == epochs):
                    print(f"    {stage} epoch {epoch:3d}/{epochs}: train {train_accuracy:.2%}, "
                          f"test {test_accuracy:.2%}")
                if progress_callback:
                    progress_callback(stage, epoch, epochs)
            return callback

        if verbose:
            print(f"  Dataset: {len(data_frame)} samples saved to {config.ANN_DATASET_PATH}")
            print("  Training Perceptron with aima BackPropagationLearner (binary baseline)...")
        self.perceptron.epochs = perceptron_epochs
        self.perceptron.fit(binary_train, binary_test, report("Perceptron"))
        if verbose:
            print("  Training MLP 7(+bias)-4-3-4 with aima BackPropagationLearner (multiclass)...")
        self.mlp.epochs, self.mlp.learning_rate = mlp_epochs, mlp_learning_rate
        self.mlp.fit(multiclass_train, multiclass_test, report("MLP"))

        perceptron_predictions = [self.perceptron.predict(row[:-1]) for row in binary_test]
        mlp_predictions = [self.mlp.predict(row[:-1]) for row in multiclass_test]
        self.metrics = {
            "samples": len(data_frame), "train_size": len(train_x), "test_size": len(test_x),
            "perceptron_accuracy": float(np.mean(np.array(perceptron_predictions) == test_b)),
            "perceptron_confusion": confusion_matrix(test_b, perceptron_predictions, 2).tolist(),
            "mlp_accuracy": float(np.mean(np.array(mlp_predictions) == test_y)),
            "mlp_confusion": confusion_matrix(test_y, mlp_predictions, len(config.PRIORITY_CLASSES)).tolist(),
            "class_distribution": data_frame["priority"].value_counts()
                                  .reindex(config.PRIORITY_CLASSES, fill_value=0).astype(int).to_dict(),
        }
        self.save()
        return self.metrics

    def save(self, path=config.ANN_MODEL_PATH):
        """
        Function: save
        Purpose : Write both networks and the metrics to one JSON file.
        """
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as model_file:
            json.dump({"perceptron": self.perceptron.to_dict(), "mlp": self.mlp.to_dict(),
                       "metrics": self.metrics}, model_file)

    def load(self, path=config.ANN_MODEL_PATH):
        """
        Function: load
        Purpose : Restore both networks and the metrics from JSON.
        """
        with open(path, encoding="utf-8") as model_file:
            data = json.load(model_file)
        self.perceptron.load_dict(data["perceptron"])
        self.mlp.load_dict(data["mlp"])
        self.metrics = data.get("metrics")
        return self

    def load_or_train(self, verbose=False):
        """
        Function: load_or_train
        Purpose : Load saved weights if possible, otherwise train new models.
        """
        try:
            if os.path.exists(config.ANN_MODEL_PATH):
                return self.load()
        except (OSError, KeyError, ValueError, TypeError, ModelError) as error:
            if verbose:
                print(f"  Saved models unreadable ({error}); retraining.")
        self.train(verbose=verbose)
        return self

    def predict(self, feature_vector):
        """
        Function: predict
        Purpose : Predict the priority of one request feature vector (7
                  values in [0, 1]; the bias input is added here).
        Returns : dict with MLP label, confidence, class scores (normalised
                  output activations), perceptron flag and the features
        """
        if not (self.mlp.trained and self.perceptron.trained):
            raise ModelError("ANN models are not trained. Train them first.")
        values = [float(v) for v in np.asarray(feature_vector, dtype=float).ravel()]
        if len(values) != len(config.ANN_FEATURE_NAMES):
            raise ModelError(f"Expected {len(config.ANN_FEATURE_NAMES)} features, got {len(values)}.")
        inputs = values + [1.0]
        activations = self.mlp.output_activations(inputs)
        total = sum(activations) or 1.0
        scores = [activation / total for activation in activations]
        predicted_index = int(np.argmax(activations))
        perceptron_output = self.perceptron.output_activations(inputs)[0]
        return {
            "priority": config.PRIORITY_CLASSES[predicted_index],
            "confidence": float(scores[predicted_index]),
            "probabilities": {name: round(float(score), 3) for name, score in zip(config.PRIORITY_CLASSES, scores)},
            "perceptron_urgent": bool(perceptron_output >= 0.5),
            "perceptron_output": round(float(perceptron_output), 3),
            "features": dict(zip(config.ANN_FEATURE_NAMES, [round(v, 3) for v in values])),
        }
