#!/usr/bin/env python3
"""
Scores text for a specific domain using TF-IDF feature extraction and Ridge regression.

TF-IDF transforms text into n-gram features while downweighting common corpus-wide vocabulary, and a
linear model learns which terms positively or negatively drive the target score. This provides a
fast,
lightweight, and fully interpretable scoring pipeline with inspectable term weights, avoiding the
computational overhead of deep learning models.

Model behavior is defined by a YAML configuration and stored in the trained model artifact.

Train:
    text-frequency-score train \
        --training-input build/uswest/training/placenames_training.tsv \
        --text-input data/external/uswest_placenames_wikipedia.tsv \
        --config config/placenames_text_frequency.yml \
        --category placenames \
        --output models/placenames_text_frequency.joblib

Predict:
    text-frequency-score predict \
        --text-input data/external/uswest_placenames_wikipedia.tsv \
        --model-input models/placenames_text_frequency.joblib \
        --category placenames \
        --output data/external/placenames_text_frequency_enrich.csv
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
import re
import sys
from typing import Any

from cerberus import Validator
import joblib
import numpy as np
import pandas as pd
from scipy.stats import pearsonr, spearmanr
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import KFold, cross_val_predict
from sklearn.pipeline import Pipeline
import yaml

MODEL_FORMAT_VERSION = 2
CONFIG_TYPE = "text_frequency_score"

TEXT_FREQUENCY_SCHEMA: dict[str, Any] = {
    "config_type": {"type": "string", "required": True, "allowed": [CONFIG_TYPE]}, "data": {
        "type": "dict", "required": True, "schema": {
            "id_column": {"type": "string", "required": True, "empty": False},
            "text_column": {"type": "string", "required": True, "empty": False},
            "score_column": {"type": "string", "required": True, "empty": False},
            "output_score_column": {"type": "string", "required": True, "empty": False},
        },
    }, "tfidf": {
        "type": "dict", "required": True, "schema": {
            "ngram_range": {
                "type": "list", "required": True, "minlength": 2, "maxlength": 2,
                "schema": {"type": "integer", "min": 1},
            }, "min_df": {"type": "integer", "required": True, "min": 1},
            "max_df": {"type": ["integer", "float"], "required": True, "min": 0.000001, "max": 1.0},
            "max_features": {"type": "integer", "required": True, "min": 1},
            "stop_words": {"type": "string", "required": True, "empty": False},
            "token_pattern": {"type": "string", "required": True, "empty": False},
        },
    }, "ridge": {
        "type": "dict", "required": True, "schema": {
            "alpha": {"type": ["integer", "float"], "required": True, "min": 0.0},
        },
    }, "training": {
        "type": "dict", "required": True, "schema": {
            "cv_folds": {"type": "integer", "required": True, "min": 2},
            "random_state": {"type": "integer", "required": True, "min": 0},
            "error_rows": {"type": "integer", "required": True, "min": 1},
        },
    },
}


@dataclass(frozen=True)
class DataConfig:
    id_column: str
    text_column: str
    score_column: str
    output_score_column: str


@dataclass(frozen=True)
class TfidfConfig:
    ngram_range: tuple[int, int]
    min_df: int
    max_df: float
    max_features: int
    stop_words: str
    token_pattern: str


@dataclass(frozen=True)
class RidgeConfig:
    alpha: float


@dataclass(frozen=True)
class TrainingConfig:
    cv_folds: int
    random_state: int
    error_rows: int


@dataclass(frozen=True)
class TextFrequencyConfig:
    config_type: str
    data: DataConfig
    tfidf: TfidfConfig
    ridge: RidgeConfig
    training: TrainingConfig


def clean_text(value: Any) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def _config_from_mapping(raw: object, *, source: str) -> TextFrequencyConfig:
    if not isinstance(raw, dict):
        raise ValueError(f"Text-frequency config must contain a YAML mapping: {source}")

    validator = Validator(TEXT_FREQUENCY_SCHEMA, allow_unknown=False)
    if not validator.validate(raw):
        raise ValueError(f"Invalid text-frequency config {source}: "
                         f"{json.dumps(validator.errors, sort_keys=True)}")

    cfg = validator.document
    ngram_range = cfg["tfidf"]["ngram_range"]
    if ngram_range[1] < ngram_range[0]:
        raise ValueError(f"Invalid text-frequency config {source}: "
                         "tfidf.ngram_range maximum must be >= minimum")

    return TextFrequencyConfig(config_type=str(cfg["config_type"]),
                               data=DataConfig(id_column=str(cfg["data"]["id_column"]),
                                               text_column=str(cfg["data"]["text_column"]),
                                               score_column=str(cfg["data"]["score_column"]),
                                               output_score_column=str(
                                                   cfg["data"]["output_score_column"]), ),
                               tfidf=TfidfConfig(
                                   ngram_range=(int(ngram_range[0]), int(ngram_range[1])),
                                   min_df=int(cfg["tfidf"]["min_df"]),
                                   max_df=float(cfg["tfidf"]["max_df"]),
                                   max_features=int(cfg["tfidf"]["max_features"]),
                                   stop_words=str(cfg["tfidf"]["stop_words"]),
                                   token_pattern=str(cfg["tfidf"]["token_pattern"]), ),
                               ridge=RidgeConfig(alpha=float(cfg["ridge"]["alpha"])),
                               training=TrainingConfig(cv_folds=int(cfg["training"]["cv_folds"]),
                                                       random_state=int(
                                                           cfg["training"]["random_state"]),
                                                       error_rows=int(
                                                           cfg["training"]["error_rows"]), ), )


def _load_config(path: Path) -> TextFrequencyConfig:
    """Load and validate the canonical YAML configuration."""
    if not path.exists():
        raise FileNotFoundError(f"Text-frequency config not found: {path}")
    if path.is_dir():
        raise ValueError(f"Expected a YAML config file but found a directory: {path}")
    with path.open("r", encoding="utf-8") as file:
        raw = yaml.safe_load(file)
    return _config_from_mapping(raw, source=str(path))


def _config_to_dict(config: TextFrequencyConfig) -> dict[str, Any]:
    result = asdict(config)
    result["tfidf"]["ngram_range"] = list(config.tfidf.ngram_range)
    return result


def _require_columns(df: pd.DataFrame, columns: list[str], *, input_path: Path) -> None:
    missing = [column for column in columns if column not in df.columns]
    if missing:
        raise ValueError(
            f"Input file {input_path} is missing required column(s): {', '.join(missing)}")


def _load_tsv(path: Path, *, id_column: str) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Input TSV not found: {path}")
    if path.is_dir():
        raise ValueError(f"Expected a TSV file but found a directory: {path}")
    return pd.read_csv(path, sep="\t", dtype={id_column: str})


def _prepare_training_rows(
        training_df: pd.DataFrame, text_df: pd.DataFrame, *, training_path: Path, text_path: Path,
        config: DataConfig, ) -> pd.DataFrame:
    id_column = config.id_column
    text_column = config.text_column
    score_column = config.score_column

    _require_columns(training_df, [id_column, score_column], input_path=training_path)
    _require_columns(text_df, [id_column, text_column], input_path=text_path)

    training = training_df.copy()
    text_data = text_df.copy()
    training[id_column] = training[id_column].astype(str).str.strip()
    text_data[id_column] = text_data[id_column].astype(str).str.strip()

    if training[id_column].duplicated().any():
        duplicate_ids = training.loc[training[id_column].duplicated(), id_column].head(10).tolist()
        raise ValueError(
            "Training input contains duplicate feature IDs; expected one row per feature. "
            f"Examples: {', '.join(duplicate_ids)}")
    if text_data[id_column].duplicated().any():
        duplicate_ids = text_data.loc[text_data[id_column].duplicated(), id_column].head(
            10).tolist()
        raise ValueError(
            "Text input contains duplicate feature IDs; expected one text record per feature. "
            f"Examples: {', '.join(duplicate_ids)}")

    training[score_column] = pd.to_numeric(training[score_column], errors="coerce")
    text_data[text_column] = text_data[text_column].map(clean_text)

    text_columns = [id_column, text_column] + [column for column in text_data.columns if
                                               column not in training.columns and column not in {
                                                   id_column, text_column}]
    text_data = text_data[text_columns]

    prepared = training.merge(text_data, on=id_column, how="inner", validate="one_to_one")
    prepared = prepared[
        prepared[id_column].ne("") & prepared[text_column].str.strip().ne("") & prepared[
            score_column].notna()].copy()

    if prepared.empty:
        raise ValueError(
            "No usable training rows remain after joining training scores to text summaries")

    training_ids = set(training.loc[training[id_column].ne(""), id_column])
    text_ids = set(text_data.loc[text_data[id_column].ne(""), id_column])
    print(f"Training join: {len(prepared)} matched rows; "
          f"{len(training_ids - text_ids)} training row(s) without text data; "
          f"{len(text_ids - training_ids)} text row(s) without training scores.")
    return prepared


def _prepare_prediction_rows(
        df: pd.DataFrame, *, input_path: Path, config: DataConfig, ) -> pd.DataFrame:
    _require_columns(df, [config.id_column, config.text_column], input_path=input_path)

    prepared = df.copy()
    prepared[config.id_column] = prepared[config.id_column].astype(str).str.strip()
    prepared[config.text_column] = prepared[config.text_column].map(clean_text)
    prepared = prepared[
        prepared[config.id_column].ne("") & prepared[config.text_column].str.strip().ne("")].copy()

    if prepared.empty:
        raise ValueError("No usable prediction rows remain after filtering empty summaries")
    if prepared[config.id_column].duplicated().any():
        duplicate_ids = prepared.loc[
            prepared[config.id_column].duplicated(), config.id_column].head(10).tolist()
        raise ValueError(
            "Text input contains duplicate feature IDs; expected one text record per feature. "
            f"Examples: {', '.join(duplicate_ids)}")
    return prepared


def _build_vectorizer(config: TfidfConfig) -> TfidfVectorizer:
    return TfidfVectorizer(lowercase=True, ngram_range=config.ngram_range, min_df=config.min_df,
                           max_df=config.max_df, max_features=config.max_features,
                           stop_words=config.stop_words, token_pattern=config.token_pattern, )


def _ancillary_path(output: Path, category: str, suffix: str) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    return output.parent / f"{category}_{suffix}"


def _safe_correlation(func, y_true: np.ndarray, y_pred: np.ndarray) -> float | None:
    if len(y_true) < 2 or np.allclose(y_true, y_true[0]) or np.allclose(y_pred, y_pred[0]):
        return None
    result = func(y_true, y_pred)
    value = getattr(result, "statistic", result[0])
    return float(value)


def _write_metrics(
        path: Path, *, category: str, row_count: int, vocabulary_size: int, fold_count: int,
        y_true: np.ndarray, y_pred: np.ndarray, ) -> dict[str, Any]:
    metrics = {
        "category": category, "rows": row_count, "vocabulary_size": vocabulary_size,
        "cross_validation_folds": fold_count, "mae": float(mean_absolute_error(y_true, y_pred)),
        "rmse": float(np.sqrt(mean_squared_error(y_true, y_pred))),
        "r2": float(r2_score(y_true, y_pred)),
        "pearson": _safe_correlation(pearsonr, y_true, y_pred),
        "spearman": _safe_correlation(spearmanr, y_true, y_pred),
    }
    path.write_text(json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return metrics


def _write_term_weights(path: Path, *, vectorizer: TfidfVectorizer, model: Ridge) -> None:
    features = vectorizer.get_feature_names_out()
    weights = np.asarray(model.coef_, dtype=float)
    if weights.ndim != 1 or len(features) != len(weights):
        raise ValueError("Unexpected model coefficient shape")
    terms = pd.DataFrame({"term": features, "weight": weights})
    terms["abs_weight"] = terms["weight"].abs()
    terms["direction"] = np.where(terms["weight"] >= 0.0, "positive", "negative")
    terms.sort_values(["abs_weight", "term"], ascending=[False, True], inplace=True)
    terms.to_csv(path, sep="\t", index=False)


def _diagnostic_columns(source_df: pd.DataFrame, *, config: DataConfig) -> list[str]:
    preferred = [config.id_column, "item_name", "title", "category", "sub_category", "text_length",
                 config.score_column, config.text_column, ]
    return [column for column in preferred if column in source_df.columns]


def train(args: argparse.Namespace) -> None:
    config = _load_config(args.config)
    training_df = _load_tsv(args.training_input, id_column=config.data.id_column)
    text_df = _load_tsv(args.text_input, id_column=config.data.id_column)
    prepared = _prepare_training_rows(training_df, text_df, training_path=args.training_input,
                                      text_path=args.text_input, config=config.data, )

    if len(prepared) < 3:
        raise ValueError("At least 3 usable training rows are required")

    y = prepared[config.data.score_column].to_numpy(dtype=float)
    fold_count = min(config.training.cv_folds, len(prepared))
    if fold_count < 2:
        raise ValueError("Cross-validation requires at least 2 folds")

    cv = KFold(n_splits=fold_count, shuffle=True, random_state=config.training.random_state, )
    cv_pipeline = Pipeline([("vectorizer", _build_vectorizer(config.tfidf)),
                            ("ridge", Ridge(alpha=config.ridge.alpha)), ])
    predicted = cross_val_predict(cv_pipeline, prepared[config.data.text_column], y, cv=cv, )

    vectorizer = _build_vectorizer(config.tfidf)
    X = vectorizer.fit_transform(prepared[config.data.text_column])
    model = Ridge(alpha=config.ridge.alpha)
    model.fit(X, y)

    bundle = {
        "format_version": MODEL_FORMAT_VERSION, "category": args.category,
        "config": _config_to_dict(config), "vectorizer": vectorizer, "model": model,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, args.output)

    metrics_path = _ancillary_path(args.output, args.category, "tfidf_metrics.json")
    predictions_path = _ancillary_path(args.output, args.category, "tfidf_predictions.tsv")
    terms_path = _ancillary_path(args.output, args.category, "tfidf_terms.tsv")
    errors_path = _ancillary_path(args.output, args.category, "tfidf_errors.tsv")

    metrics = _write_metrics(metrics_path, category=args.category, row_count=len(prepared),
                             vocabulary_size=len(vectorizer.get_feature_names_out()),
                             fold_count=fold_count, y_true=y, y_pred=predicted, )

    predictions = prepared[_diagnostic_columns(prepared, config=config.data)].copy()
    predictions["predicted_tfidf_score"] = predicted
    predictions["prediction_error"] = predicted - y
    predictions["absolute_error"] = np.abs(predicted - y)
    predictions.to_csv(predictions_path, sep="\t", index=False)
    predictions.sort_values("absolute_error", ascending=False).head(
        config.training.error_rows).to_csv(errors_path, sep="\t", index=False)
    _write_term_weights(terms_path, vectorizer=vectorizer, model=model)

    print(f"TF-IDF train: {len(prepared)} rows, "
          f"{len(vectorizer.get_feature_names_out())} terms, "
          f"MAE={metrics['mae']:.3f}, RMSE={metrics['rmse']:.3f}, R2={metrics['r2']:.3f}")
    print(f"Model: {args.output}")
    print(f"Diagnostics: {args.output.parent}")


def _load_model_bundle(model_path: Path) -> dict[str, Any]:
    if not model_path.exists():
        raise FileNotFoundError(f"Model not found: {model_path}")
    if model_path.is_dir():
        raise ValueError(f"Expected a model file but found a directory: {model_path}")
    bundle = joblib.load(model_path)
    if not isinstance(bundle, dict):
        raise ValueError("Model artifact must contain a mapping")
    if bundle.get("format_version") != MODEL_FORMAT_VERSION:
        raise ValueError(f"Unsupported model format {bundle.get('format_version')!r}; "
                         f"expected {MODEL_FORMAT_VERSION}")
    if not isinstance(bundle.get("config"), dict):
        raise ValueError("Model artifact is missing configuration metadata")
    if not isinstance(bundle.get("category"), str) or not bundle["category"]:
        raise ValueError("Model artifact is missing category metadata")
    if "vectorizer" not in bundle or "model" not in bundle:
        raise ValueError("Model artifact is missing vectorizer/model components")
    return bundle


def predict(args: argparse.Namespace) -> None:
    bundle = _load_model_bundle(args.model_input)
    model_category = str(bundle["category"])
    if args.category != model_category:
        raise ValueError(f"Category mismatch: command specifies '{args.category}' but model "
                         f"was trained for '{model_category}'")

    config = _config_from_mapping(bundle["config"], source=str(args.model_input))
    df = _load_tsv(args.text_input, id_column=config.data.id_column)
    prepared = _prepare_prediction_rows(df, input_path=args.text_input, config=config.data)

    vectorizer: TfidfVectorizer = bundle["vectorizer"]
    model: Ridge = bundle["model"]
    predicted = model.predict(vectorizer.transform(prepared[config.data.text_column]))

    output_data = {config.data.id_column: prepared[config.data.id_column].astype(str)}
    if "item_name" in prepared.columns:
        output_data["item_name"] = prepared["item_name"].astype(str)
    output_data[config.data.output_score_column] = predicted.astype(float)

    output = pd.DataFrame(output_data)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    output.to_csv(args.output, index=False)
    print(f"TF-IDF predict: wrote {len(output)} rows to {args.output}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Train and predict category-specific text-frequency enrichment models.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    train_parser = subparsers.add_parser("train", help="Train a category-specific model")
    train_parser.add_argument("--training-input", type=Path, required=True,
                              help="Curated training TSV containing feature ID and target score", )
    train_parser.add_argument("--text-input", type=Path, required=True,
                              help="Text corpus TSV containing feature ID and configured text "
                                   "column", )
    train_parser.add_argument("--config", type=Path, required=True,
                              help="Text-frequency YAML configuration", )
    train_parser.add_argument("--category", required=True,
                              help="Category/domain identity stored in the trained model", )
    train_parser.add_argument("--output", type=Path, required=True,
                              help="Primary output: trained joblib model artifact", )
    train_parser.set_defaults(func=train)

    predict_parser = subparsers.add_parser("predict", help="Produce enrichment predictions")
    predict_parser.add_argument("--text-input", type=Path, required=True,
                                help="Text corpus TSV to score", )
    predict_parser.add_argument("--model-input", type=Path, required=True,
                                help="Trained text-frequency model artifact", )
    predict_parser.add_argument("--category", required=True,
                                help="Category/domain identity; must match the trained model", )
    predict_parser.add_argument("--output", type=Path, required=True,
                                help="Primary output: prediction/enrichment CSV", )
    predict_parser.set_defaults(func=predict)
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    try:
        args.func(args)
    except (FileNotFoundError, ValueError) as exc:
        sys.exit(f"ERROR: {exc}")


if __name__ == "__main__":
    main()
