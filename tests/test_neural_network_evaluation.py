"""Neural-network evaluation: chronological holdout and per-epoch learning curve."""
import unittest

from model_fixtures import home, office, series, training_rows
from lebanon_energy.evaluation.neural_network import chronological_split, learning_curve


class NeuralNetworkEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.training = {"office": training_rows(series(office)), "home": training_rows(series(home, factor=2.0))}

    def test_holdout_is_the_latest_rows_of_every_source(self):
        train, validation = chronological_split(self.training, 0.2)
        for source, (rows, targets) in self.training.items():
            self.assertEqual([*train[source][1], *validation[source][1]], list(targets))
            self.assertAlmostEqual(len(validation[source][1]) / len(targets), 0.2, delta=0.01)

    def test_learning_curve_records_every_epoch_and_the_best_one(self):
        result = learning_curve(self.training, seed=0, epochs=4)
        self.assertEqual([p["epoch"] for p in result["curve"]], [1, 2, 3, 4])
        best = min(result["curve"], key=lambda p: p["validation_loss"])
        self.assertEqual(result["best_epoch"], best["epoch"])
        self.assertAlmostEqual(result["gap_at_best"], best["validation_loss"] - best["train_loss"])

    def test_patience_stops_training_and_sizes_are_respected(self):
        result = learning_curve(self.training, seed=0, epochs=30, hidden_layer_sizes=(4,), patience=2)
        self.assertEqual(result["hidden_layer_sizes"], [4])
        self.assertLessEqual(result["epochs_run"] - result["best_epoch"], 2)


if __name__ == "__main__":
    unittest.main()
