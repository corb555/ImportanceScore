# transformations.py
"""
This module provides a collection of pure, self-contained transformation
functions for the feature preprocessing pipeline.

Each function represents a single "strategy" that can be orchestrated by the
FeaturePreprocessor. They accept a logger to report progress and are driven
by a dedicated configuration block.
"""

import logging
from pathlib import Path
from typing import Dict, Any, List, Tuple

from ImportanceScore.text_weight_score import apply_text_weights
import numpy as np
import pandas as pd
from sklearn.preprocessing import (QuantileTransformer, PowerTransformer, MinMaxScaler,
                                   RobustScaler, StandardScaler)


# --- Transformation Strategies ---

def apply_feature_interactions(
        df: pd.DataFrame, config: List[Dict], logger: logging.Logger
) -> pd.DataFrame:
    """Creates new features based on the 'feature_interactions' config."""
    if not config:
        return df

    logger.info("➡️ Applying feature interactions...")
    for rule in config:
        output_col = rule["output_column"]
        input_cols = rule["input_columns"]
        method = rule["method"]
        missing = [col for col in input_cols if col not in df.columns]
        if missing:
            raise ValueError(f"Cannot create feature interaction '{output_col}': "
                             f"missing input column(s): {missing}")
        if method != "logical_or":
            raise ValueError(f"Unsupported feature interaction method {method!r} "
                             f"for {output_col!r}")

        combined_series = df[input_cols].any(axis=1)
        df[output_col] = combined_series.astype(int)
        num_created = df[output_col].sum()
        logger.info(
            f"  • Created feature '{output_col}' from {input_cols} for {num_created} rows.")
    return df


def apply_derived_features(
        df: pd.DataFrame, config: List[Dict], logger: logging.Logger
) -> pd.DataFrame:
    """Creates numeric features derived from pairs of existing columns."""
    if not config:
        return df

    logger.info("➡️ Applying derived features...")

    operations = {
        "add": lambda left, right: left + right, "subtract": lambda left, right: left - right,
        "multiply": lambda left, right: left * right,
    }

    for rule in config:
        output_col = rule["output_column"]
        input_cols = rule["input_columns"]
        method = rule["method"]

        missing_cols = [col for col in input_cols if col not in df.columns]
        if missing_cols:
            raise ValueError(f"Cannot create derived feature '{output_col}': "
                             f"missing input column(s): {missing_cols}")

        left_col, right_col = input_cols
        left = pd.to_numeric(df[left_col], errors="coerce")
        right = pd.to_numeric(df[right_col], errors="coerce")

        if method == "divide":
            zero_division = rule.get("zero_division")
            denominator_is_zero = right.eq(0)

            result = left.div(right.mask(denominator_is_zero))
            if zero_division is not None:
                result = result.mask(denominator_is_zero, zero_division)
        else:
            result = operations[method](left, right)

        df[output_col] = result
        logger.info(f"  • Created derived feature '{output_col}' using "
                    f"{left_col} {method} {right_col}.")

    return df


def apply_one_hot_encoding(
        df: pd.DataFrame, config: Dict[str, Any], logger: logging.Logger
) -> Tuple[pd.DataFrame, List[str]]:  # <-- CHANGE 1: Update return signature
    """
    Performs one-hot encoding and returns the transformed DataFrame and the
    names of the newly created dummy columns.
    """
    one_hot_columns = config.get("columns", [])
    if not one_hot_columns:
        logger.info("➡️ No one-hot encoding.")
        return df, []  # Return an empty list

    logger.info(f"➡️ One hot encoding columns: {one_hot_columns}")

    new_dummy_columns = []  # <-- CHANGE 2: Create a list to track new columns

    for col in one_hot_columns:
        if col not in df.columns:
            raise ValueError(f"Column '{col}' for one-hot encoding not found in DataFrame.")

        dummies = pd.get_dummies(df[col], prefix=col, dtype=int)
        new_dummy_columns.extend(dummies.columns.tolist())  # Add new names to the list
        df = pd.concat([df, dummies], axis=1)
        logger.info(f"  • Encoded '{col}' into {len(dummies.columns)} new columns.")

    final_df = df.drop(columns=one_hot_columns, errors="ignore")
    return final_df, new_dummy_columns


def apply_fillna(
        df: pd.DataFrame, config: Dict[str, Any], suppress_warnings_for: List[str],
        logger: logging.Logger, category: str
) -> pd.DataFrame:
    """Validates and fills missing values based on the 'fillna' config block."""
    logger.info("➡️ Validating and filling NaNs...")

    missing = [col for col in config if col not in df.columns]
    if missing:
        raise ValueError(f"Cannot apply fillna: configured column(s) missing: {missing}")

    for col, fill_value in config.items():
        if df[col].isnull().any():
            nan_count = df[col].isnull().sum()
            df[col] = df[col].fillna(fill_value)
            log_fill_value = f"'{fill_value}'" if isinstance(fill_value, str) else fill_value
            logger.info(f"  • Filled {nan_count} NaN row(s) in '{col}' with: {log_fill_value}")

    unhandled_nan_columns = [col for col in df.columns if
                             col not in suppress_warnings_for and df[col].isnull().any()]

    if unhandled_nan_columns:
        # Create a detailed, multi-line error message that is a mini-guide.
        error_message = (f"After running fill Nans, there is still missing data in column(s): "
                         f"{unhandled_nan_columns}.\n\n"
                         f"      To fix this, edit the configuration file\n\n"
                         f"      Add the above column(s) and a default value to the 'fillna' "
                         f"section.\n"
                         f"      For example:\n\n"
                         f"      fillna:\n")
        # Dynamically create the example snippet based on the missing columns.
        for col in unhandled_nan_columns:
            # Check if the column is likely text to suggest a smart default.
            if 'name' in col or 'text' in col:
                default_suggestion = '""'  # Suggest empty string for text
            else:
                default_suggestion = 0  # Suggest 0 for numbers
            error_message += f"        {col}: {default_suggestion}\n"

        raise ValueError(error_message)

    logger.info("  ✅ All NaN values resolved.")

    return df


def apply_text_weight_scoring(
        df: pd.DataFrame, config: Dict[str, Any], category: str, logger: logging.Logger,
        *, source_config_path: Path | None = None
) -> pd.DataFrame:
    """Apply text weights, retaining the model YAML path for diagnostics."""
    text_weight_cols = config.get("columns", [])
    if not text_weight_cols:
        return df

    apply_text_weights(df, text_weight_cols, category, "config",
                       source_config_path=source_config_path)
    return df


def apply_conditional_adjustment(
        df: pd.DataFrame, config: Dict[str, Any], logger: logging.Logger
) -> pd.DataFrame:
    """Conditionally adjusts a numeric column based on the 'conditional_adjustment' config."""
    if not config:
        return df

    logger.info("➡️ Applying conditional adjustments...")
    required = ("flag_col", "target_col", "new_col", "factor")
    missing_settings = [key for key in required if key not in config]
    if missing_settings:
        raise ValueError(f"Conditional adjustment missing configuration key(s): {missing_settings}")

    flag_col, target_col = config["flag_col"], config["target_col"]
    new_col, factor = config["new_col"], config["factor"]
    missing = [col for col in (flag_col, target_col) if col not in df.columns]
    if missing:
        raise ValueError(f"Cannot apply conditional adjustment '{new_col}': "
                         f"missing input column(s): {missing}")

    modified_rows_mask = (df[flag_col] == 1)
    modified_count = modified_rows_mask.sum()
    df[new_col] = np.where(modified_rows_mask, df[target_col] * factor, df[target_col])
    logger.info(f"  • Conditionally scaled {modified_count} rows in '{target_col}'.")
    return df


def clip_outliers(
        df: pd.DataFrame, config: Dict[str, Any], logger: logging.Logger
) -> pd.DataFrame:
    """Clips outliers using methods defined in the 'clip_outliers' config block."""
    if not config:
        logger.info("➡️ No outliers clipped.")
        return df

    logger.info("➡️ Clipping outliers...")
    missing = [col for col in config if col not in df.columns]
    if missing:
        raise ValueError(f"Cannot clip outliers: configured column(s) missing: {missing}")

    for col, spec in config.items():
        method = spec["method"]
        original_min, original_max = df[col].min(), df[col].max()
        clipped_series = df[col].copy()

        if method == "IQR":
            factor = spec.get("factor", 1.5)
            q1, q3 = df[col].quantile(0.25), df[col].quantile(0.75)
            iqr = q3 - q1
            lower_bound, upper_bound = q1 - factor * iqr, q3 + factor * iqr
            clipped_series = df[col].clip(lower_bound, upper_bound)
        elif method == "threshold":
            min_val, max_val = spec.get("min"), spec.get("max")
            clipped_series = df[col].clip(lower=min_val, upper=max_val)
        else:
            raise ValueError(f"Unsupported clip_outliers method {method!r} for {col!r}")

        num_clipped = (df[col] != clipped_series).sum()
        if num_clipped > 0:
            new_min, new_max = clipped_series.min(), clipped_series.max()
            logger.info(f"  • {col} ({method}): Clipped {num_clipped} values. "
                        f"Range changed from [{original_min:.2f}, {original_max:.2f}] "
                        f"to [{new_min:.2f}, {new_max:.2f}].")
        df[col] = clipped_series
    return df


def scale_features(
        X: pd.DataFrame, config: Dict[str, Any], logger: logging.Logger
) -> pd.DataFrame:
    """Applies feature scaling based on the 'scaler' config block."""
    if not config:
        return X

    logger.info("➡️ Scaling numeric features...")
    is_binary = X.apply(lambda col: set(col.dropna().unique()).issubset({0, 1}))
    non_binary_cols = [col for col in X.columns if not is_binary.get(col, False)]

    scalers = {
        "standard": StandardScaler, "minmax": MinMaxScaler, "robust": RobustScaler,
        "quantile": QuantileTransformer, "power": PowerTransformer
    }

    missing = [col for col in config if col not in X.columns]
    if missing:
        raise ValueError(f"Cannot scale features: configured column(s) missing: {missing}")

    for col, scale_type in config.items():
        if scale_type != "sublinear" and scale_type not in scalers:
            raise ValueError(f"Unsupported scaler {scale_type!r} for {col!r}")
        if col not in non_binary_cols:
            logger.debug("Skipping scaling for binary feature %r", col)
            continue
        if scale_type == "sublinear":
            X[col] = X[col].apply(lambda x: x ** 0.4 if pd.notnull(x) and x >= 0 else x)
            logger.info(f"  • Scaled '{col}' using sublinear exponent (x**0.4).")
        else:
            X[[col]] = scalers[scale_type]().fit_transform(X[[col]])
            logger.info(f"  • Scaled '{col}' using '{scale_type}' scaler.")
    return X


# --- Feature-matrix preparation and diagnostics ---

def prune_columns(df: pd.DataFrame, ignore_columns: List[str],
                  logger: logging.Logger) -> pd.DataFrame:
    """Remove explicitly ignored and non-numeric columns for model input.

    Every configured ignored column must exist. Other non-numeric columns are
    automatically omitted because the model matrix is numeric; their removal
    is reported at debug level for provenance.
    """
    logger.info("Pruning columns to create feature matrix")
    missing = [col for col in ignore_columns if col not in df.columns]
    if missing:
        raise ValueError(f"Cannot prune features: ignore_columns references "
                         f"missing column(s): {missing}")
    df = df.drop(columns=ignore_columns)
    numeric_dtypes = ["int64", "float64", "bool"]
    non_numeric = df.select_dtypes(exclude=numeric_dtypes).columns.tolist()
    df = df.drop(columns=non_numeric)
    logger.debug("Ignored columns dropped: %s", ignore_columns)
    logger.debug("Non-numeric columns dropped: %s", non_numeric or "none")
    return df


def report_feature_coverage(df: pd.DataFrame, logger: logging.Logger,
                            threshold_percent: float = 1) -> None:
    """Log feature coverage; low coverage is advisory, not a fatal error."""
    logger.info("Feature column coverage")
    for column in df.columns:
        coverage = df[column].fillna(0).ne(0).mean()
        log = logger.debug if coverage >= threshold_percent / 100 else logger.warning
        log("Feature %r coverage: %.2f%% filled", column, coverage * 100)
