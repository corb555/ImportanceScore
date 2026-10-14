# weighted_linear_model.py
import logging
from typing import Dict, Optional, Tuple, Iterator

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, RegressorMixin
from sklearn.utils.validation import check_is_fitted

LOGGER = logging.getLogger(__name__)


class WeightedLinearModel(BaseEstimator, RegressorMixin):
    """
    A scikit-learn compatible rule-based regressor that computes scores by applying user-defined
    coefficients and modes to input features.
    """

    # Class-level version number.
    __version__ = "2.0"

    def __init__(
            self, feature_coefficients: Dict[str, Dict], base_score_column: Optional[str] = None,
            intercept: float = 0.0, max_contribution: Optional[float] = None, verbose: bool = True
    ):
        """Initializes the WeightedLinearModel."""
        self.feature_coefficients = feature_coefficients
        self.base_score_column = base_score_column
        self.intercept = intercept
        self.max_contribution = max_contribution
        self.verbose = verbose  # self._is_fitted = True  # It's "fitted" by definition upon  #
        # instantiation

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        """Computes weighted scores for input samples."""
        # check_is_fitted(self, "_is_fitted")
        # Call compute but only keep the scores.
        try:
            scores, _ = self._compute_predictions(X)
        except Exception:
            LOGGER.exception("WLM prediction failed")
            raise
        return scores

    def shap_values(self, X: pd.DataFrame) -> pd.DataFrame:
        """
        Returns a detailed DataFrame of all raw features and their calculated contributions.
        This is the primary method for getting the full explanation table.
        """
        check_is_fitted(self, "_is_fitted")
        # Call compute and return the FULL explanation DataFrame.
        _, explanations = self._compute_predictions(X)
        return explanations

    def _compute_predictions(self, X: pd.DataFrame) -> Tuple[np.ndarray, pd.DataFrame]:
        """
        Internal method to compute scores and the full explanation breakdown.
        """
        try:
            features_used = [f for f, _ in self._iter_feature_coefficients()]
        except Exception as e:
            raise ValueError(f"   {e}")

        if self.verbose:
            LOGGER.debug("WLM configuration: intercept=%s, base_score_column=%s", self.intercept,
                         self.base_score_column, )
            LOGGER.debug("WLM features used: %s", features_used)

        if self.base_score_column and self.base_score_column not in X.columns:
            raise ValueError(
                f"Features CSV is missing required base_score_column '{self.base_score_column}' "
                f"set in model config")

        # The `explanations_df` starts as a copy of all input features.
        explanations_df = X.copy()
        total_contribution = pd.Series(self.intercept, index=X.index)

        for feature, coefficient in self._iter_feature_coefficients():
            if feature not in X.columns:
                if self.verbose:
                    LOGGER.warning("Feature column %r not found; skipping", feature)
                # Add the empty contribution column so the explanation schema is consistent.
                explanations_df[f"{feature}_X"] = 0.0
                continue

            contribution = self._get_feature_contribution(X[feature], coefficient)
            explanations_df[f"{feature}_X"] = contribution
            total_contribution += contribution

        explanations_df["total_contribution"] = total_contribution

        contribution_columns = [c for c in explanations_df.columns if c.endswith('_contrib')] + [
            'total_contribution']
        explanations_df[contribution_columns] = explanations_df[contribution_columns].round(2)

        return total_contribution.to_numpy(), explanations_df

    def _get_feature_contribution(
            self, feature_value: pd.Series, coefficient: float
    ) -> pd.Series:
        """
        Compute a feature's weighted contribution:

            contribution = feature_value * coefficient
        """
        contribution = coefficient * feature_value.astype(float)

        if self.max_contribution is not None:
            contribution = contribution.clip(upper=self.max_contribution)

        return contribution

    def _iter_feature_coefficients(self) -> Iterator[Tuple[str, float]]:
        """
        Yield ``(feature, coefficient)`` pairs from the WLM model configuration.

        Expected model.yml shape::

            WeightedLinearModel:
              features:
                sub_category_score:
                  coefficient: 1.0
                article_length:
                  coefficient: 0.0002
        """
        if not isinstance(self.feature_coefficients, dict):
            raise ValueError(
                "WLM 'features' must be a mapping of feature names to coefficient settings")

        for feature, config in self.feature_coefficients.items():
            if not isinstance(config, dict):
                raise ValueError(f"WLM feature '{feature}' must define a coefficient mapping")

            if "coefficient" not in config:
                raise ValueError(f"WLM feature '{feature}' is missing required key 'coefficient'")

            coefficient = config["coefficient"]
            if not isinstance(coefficient, (int, float)):
                raise ValueError(
                    f"WLM coefficient for '{feature}' must be numeric, got {coefficient!r}")

            yield feature, float(coefficient)

    def get_params(self, deep: bool = True) -> Dict:
        """Returns model parameters for scikit-learn compatibility."""
        return {
            "feature_coefficients": self.feature_coefficients,
            "base_score_column": self.base_score_column, "intercept": self.intercept,
            "max_contribution": self.max_contribution, "verbose": self.verbose,
        }

    def set_params(self, **params) -> "WeightedLinearModel":
        """Set model parameters for scikit-learn compatibility."""
        for key, value in params.items():
            setattr(self, key, value)
        return self

    def fit(self, X: pd.DataFrame, y: Optional[pd.Series] = None):
        """No-op for compatibility with scikit-learn pipelines."""
        self.feature_names_in_ = np.array(X.columns)
        self._is_fitted = True
        return self
