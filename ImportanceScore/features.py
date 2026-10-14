# features.py
"""
Orchestrate configured feature preprocessing and prepare the model matrix.

Transformation operations, numeric pruning, and coverage diagnostics live in
``transformations.py``. This class owns their ordering and label extraction.
"""
import logging
from pathlib import Path
from typing import Tuple, Dict, Any, List

from ImportanceScore import transformations
from ImportanceScore.model import get_target_column
import pandas as pd

LOGGER = logging.getLogger(__name__)


class FeaturePreprocessor:
    """
    Orchestrates the feature preprocessing pipeline by executing a configurable
    sequence of independent transformation strategies.
    """

    def __init__(self, model_config: Dict[str, Any], category: str, model_name: str,
                 *, source_config_path: Path | None = None):
        """Initialize preprocessing, retaining the source YAML for diagnostics."""
        self.config = model_config
        self.category = category
        self.model_name = model_name
        self.source_config_path = source_config_path
        self.target_col_name = get_target_column(self.config, self.model_name)
        self.logger = LOGGER

        # This property will store the names of columns created during one-hot encoding.
        self.one_hot_column_names: List[str] = []

        self.pipeline_steps = [("feature_interactions", transformations.apply_feature_interactions),
                               ("derived_features", transformations.apply_derived_features),
                               ("fillna", lambda df, cfg, log: transformations.apply_fillna(df, cfg,
                                                                                            [self.target_col_name],
                                                                                            log,
                                                                                            self.category)),
                               ("text_weight_columns",
                                lambda df, cfg, log: transformations.apply_text_weight_scoring(df, {
                                    "columns": cfg
                                }, self.category, log, source_config_path=self.source_config_path)), ("conditional_adjustment",
                                                          transformations.apply_conditional_adjustment), ]

    def transform(
            self, raw_dataframe: pd.DataFrame, training: bool = True
    ) -> Tuple[pd.DataFrame, pd.Series, pd.Series]:
        """Executes the full preprocessing pipeline in the correct order."""
        self.logger.info("Preprocessing features")
        self.logger.debug("Input records: %d", len(raw_dataframe))

        try:
            processed_df = raw_dataframe.copy()

            # --- Step 1: Handle the special case of one-hot encoding first ---
            one_hot_config = {"columns": self.config.get("one_hot_columns", [])}
            processed_df, self.one_hot_column_names = transformations.apply_one_hot_encoding(
                processed_df, one_hot_config, self.logger)

            # --- Step 2: Run the rest of the data-driven pipeline ---
            for config_key, transform_func in self.pipeline_steps:
                step_config = self.config.get(config_key, {})
                processed_df = transform_func(processed_df, step_config, self.logger)

            # --- Step 3: Post-Transformation Orchestration ---
            y, labeled_mask = self._extract_labels(processed_df, training)
            feature_matrix_X = transformations.prune_columns(
                processed_df, self.config.get("ignore_columns", []), self.logger)
            feature_matrix_X = transformations.clip_outliers(feature_matrix_X,
                                                             self.config.get("clip_outliers", {}),
                                                             self.logger)
            feature_matrix_X = transformations.scale_features(feature_matrix_X,
                                                              self.config.get("scaler", {}),
                                                              self.logger)
            transformations.report_feature_coverage(feature_matrix_X, self.logger)

            return feature_matrix_X, y, labeled_mask

        except (ValueError, KeyError):
            self.logger.exception("Feature preprocessing failed")
            raise

    # --- Training-label orchestration ---

    def _extract_labels(self, df: pd.DataFrame, training: bool) -> Tuple[pd.Series, pd.Series]:
        """Extracts the target variable (y) and a mask of labeled rows."""
        if not training:
            return pd.Series([pd.NA] * len(df), dtype="Int64"), pd.Series([False] * len(df))

        if self.target_col_name not in df.columns:
            raise KeyError(
                f"Label column '{self.target_col_name}' is required for training but is missing.")

        dtype = "Int64" if self.config.get("task_type") == "classification" else "float64"
        y = df[self.target_col_name].astype(dtype)
        return y, y.notna()
