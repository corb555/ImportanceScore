# Weighted Linear Model (WLM) Guide

## Overview

The `WeightedLinearModel` (WLM) is a custom, rule-based regressor designed for creating heuristic-based importance
scores. Unlike traditional machine learning models that learn from labeled data, the WLM's logic is defined entirely by
a set of manually configured **coefficients** and rules.

This makes it an ideal tool in scenarios where:

* Labeled training data is sparse, unavailable, or unreliable.
* Domain expertise can be translated into a set of clear, quantitative rules.
* A transparent, easily debuggable, and highly iterative scoring model is useful.

The WLM is fully compatible with the scikit-learn API, allowing it to be used seamlessly within the project's existing
`train` and `predict` workflows.

---

## The "Training" Process: Creating a Versioned Snapshot

For the WLM, the "training" step performed by `train_model.py` is not a learning process. Instead, it acts as a *
*configuration snapshot**.

When you run `train_model.py` for a WLM, it does the following:

1. **Reads Configurations:** It loads the latest rules from both the `_model.yml` and `_classification.yml` files.
2. **Extracts Parameters:** It extracts the required parameters (like `intercept`, `base_score_column`, and
   `feature_coefficients`) from these files.
3. **Builds & Saves Model:** It saves the WLM parameters and metadata as a `model.joblib` file.

The `train` step is instantaneous because it is simply creating an archivable model from the current text-based
configuration.

### What is in the `model.joblib` file?

The `model.joblib` artifact contains a complete, self-contained snapshot of the model's scoring logic and metadata,
including:

* **`feature_coefficients`**: The complete list of feature weighting rules (feature name, coefficient, and mode).
* **`intercept`**: The base score that every item starts with before contributions are added.
* **`base_score_column`**: The name of the feature to be used for the `base_multiplier` mode.
* **`max_contribution`**: The optional cap for individual feature contributions.
* **`model_name`**: The name of the model (e.g., "WLM").
* **`version`**: The version number of the WLM model.

> ⚠️**Note:** The model artifact does **NOT** contain:
> * Any information learned from your `_features.csv` data.
> * Configuration related to the **preprocessing pipeline** (e.g., `fillna` rules, `clip_outliers` thresholds, or
    `text_weight` rules).

---

## The Prediction Process

When you run `predict_model.py`, it follows a reproducible and safe workflow:

1. **Loads the Model:** It reads the `model.joblib` file, restoring the exact WLM coefficients that were saved during
   the "train" step.
3. **Loads Preprocessing Configs:** It reads the live `_model.yml` and any associated `_text_weights.yml` files *solely*
   to configure the feature preprocessing pipeline.
4. **Executes:** It runs the live preprocessing pipeline on your input data and then feeds the resulting feature matrix
   to the WLM to calculate the final scores.

---

## Recommended Workflow

The standard workflow for the WLM is designed to be explicit and reproducible.

#### **When to Run `train_model.py`**

> ⚠️You **must** re-run `train_model.py` whenever you make a change to the core model logic. This includes any edits to:
>
> * The `features` block (coefficients and modes) in your `_classification.yml` file.
> * The `intercept` or `base_score_column` in your `_model.yml` file.

Running `train` ensures that these changes are captured and saved into a new `model.joblib`.

#### **When You DON'T Need to Run `train_model.py`**

You **do not** need to re-run `train` if you are only changing the **preprocessing logic**. These changes will be picked
up automatically by `predict_model.py`. This includes edits to:

* The `fillna`, `clip_outliers`, or `feature_interactions` blocks in `_model.yml`.
* Any of the `_text_weights.yml` files.

This design provides a powerful balance, allowing you to iterate quickly on feature engineering and data cleaning while
maintaining a stable, versioned artifact for the core scoring logic itself.