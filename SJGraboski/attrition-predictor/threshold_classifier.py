from sklearn.base import BaseEstimator, ClassifierMixin


class ThresholdClassifier(BaseEstimator, ClassifierMixin):
    """
    Wraps a fitted classifier (or fitted Pipeline) and applies a custom
    probability threshold at prediction time, instead of the default 0.5.

    NOTE: this class must live in this importable module -- both at
    pickle-time (in the notebook) and at load-time (in app.py on the
    Space) -- or joblib/pickle will fail to resolve it.
    """

    def __init__(self, base_model, threshold=0.5):
        self.base_model = base_model
        self.threshold = threshold

    def predict(self, X):
        probs = self.base_model.predict_proba(X)[:, 1]
        return (probs >= self.threshold).astype(int)

    def predict_proba(self, X):
        # keep raw probabilities accessible too
        return self.base_model.predict_proba(X)

    def fit(self, X, y):
        # not typically called directly since base_model is already fit,
        # but included for sklearn API compatibility (e.g. pipelines)
        self.base_model.fit(X, y)
        return self
