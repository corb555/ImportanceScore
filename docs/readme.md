# ImportanceScore

> **EXPERIMENTAL — DO NOT USE IN PRODUCTION.** Features and interfaces are evolving; updates may not be backward compatible. Back up configuration and project files before use, as bugs may corrupt them.

**ImportanceScore** is a configurable framework for **preparing tabular data and producing scores or predictions** using scikit-learn estimators or an expert-defined Weighted Linear Model (WLM).

Use it when a dataset has many potentially useful attributes, no single field adequately captures what you want to predict or rank, and you need a repeatable way to preprocess data, experiment with models, and understand the results. It is particularly useful when **labeled training data is scarce or unavailable**: start with explicit WLM coefficients, then move to supervised learning when you have reliable labels.

### Why use it?

- **Start without training labels.** Use domain expertise to configure deterministic, rule-based scores with WLM.
- **Choose the right estimator.** Switch among supported classification and regression models without rewriting the data-preparation pipeline.
- **Prepare real-world features.** Configure missing-value handling, outlier clipping, scaling, and feature transformations.
- **Inspect and improve results.** Use explanations, diagnostics, and an iterative `score → explain → tune` workflow.
- **Repeat experiments.** Keep model settings in YAML, and preserve datasets and model artifacts for comparison and reuse.

ImportanceScore works with **generic tabular data**. 

> For the GUI, see the [Usage Guide](docs/usage.md).

ImportanceScore prepares feature data, constructs or trains estimators, and generates predictions or scores. 
The framework supports both supervised classification/regression and WLM's configuration-driven scoring. Its inputs 
and outputs can be composed with other command-line tools through CSV files.

## Models and preprocessing

Supported estimators include:

| Task               | Models                                                                                                |
|--------------------|-------------------------------------------------------------------------------------------------------|
| Classification     | Random Forest (RF), Gradient Boosting (GBT), Logistic Regression (LOGR), Support Vector Machine (SVM) |
| Regression         | Random Forest (RFR), Gradient Boosting (GBR), Linear Regression (LR), Support Vector Regression (SVR) |
| Rule-based scoring | Weighted Linear Model (WLM)                                                                           |

WLM uses manually configured coefficients and implements a scikit-learn-style estimator interface, allowing it to 
participate in the same model-building and prediction workflows. Its scoring modes include `presence`, `value`, and 
`base_multiplier`. See the [WLM guide](docs/weighted_linear_model.md).

Preprocessing is configured rather than hard-coded. Options include missing-value handling, outlier clipping 
(`clip_outliers`), and feature interactions. External enrichment—including keyword-based text scores—can be 
prepared separately and supplied as numeric features.

## A useful progression: WLM to supervised learning

When labeled examples don't yet exist, a practical approach is:

1. **Encode expertise:** Define WLM coefficients and rules in configuration.
2. **Score the dataset:** Generate an initial set of scores and examine the explanations.
3. **Curate labels:** Review diverse examples and assign or correct target scores.
4. **Train a supervised model:** Select an estimator such as RFR, train it against the curated labels, and evaluate its 
5. performance.

The input preparation can remain consistent while the estimator changes. The supervised model is only as good as the 
labels and evaluation process; switching models does not automatically improve results.

## Organization

Projects can organize configurations by **category** (a reusable kind of dataset, such as `peaks`) and data outputs 
by **segment** (a subset, such as `yellowstone` or `uswest`). For example:

```text
config/peaks_model.yml
models/peaks.joblib
data/raw/uswest_peaks_features.csv
build/uswest/interim/uswest_peaks_score.csv
logs/uswest_peaks_explain.csv
```

These conventions help keep configurations reusable and results identifiable across experiments. For commands, 
configuration formats, and GUI workflows, consult the [Usage Guide](docs/usage.md).

## Workflow  
```mermaid
graph TD;
    SetExtent[SetExtent]:::root;
    LoadOSM[LoadOSM]:::process;
    ValidateElevation[ValidateElevation]:::process;
    ExtractFeatures[ExtractFeatures]:::process;
    NameScore[NameScore]:::process;
    CategoryScore[CategoryScore]:::process;
    SpatialMatchProminence[SpatialMatchProminence]:::process;
    CacheWikipedia[CacheWikipedia]:::process;
    GetWikiCategories[GetWikiCategories]:::process;
    MatchWikipedia[MatchWikipedia]:::process;
    EnrichFeatures[EnrichFeatures]:::process;
    TrainModel[TrainModel]:::process;
    PredictScores[PredictScores]:::process;
    GeoTiers[GeoTiers]:::process;
    UpdateDB[UpdateDB]:::process;
    CreateMBTile[CreateMBTile]:::process;
    SetExtent --> LoadOSM;
    LoadOSM --> ValidateElevation;
    ValidateElevation --> ExtractFeatures;
    ExtractFeatures --> NameScore;
    ExtractFeatures --> CategoryScore;
    ExtractFeatures --> SpatialMatchProminence;
    ExtractFeatures --> CacheWikipedia;
    ExtractFeatures --> MatchWikipedia;
    ExtractFeatures --> EnrichFeatures;
    NameScore --> EnrichFeatures;
    CategoryScore --> EnrichFeatures;
    SpatialMatchProminence --> EnrichFeatures;
    CacheWikipedia --> GetWikiCategories;
    CacheWikipedia --> MatchWikipedia;
    GetWikiCategories --> MatchWikipedia;
    MatchWikipedia --> EnrichFeatures;
    EnrichFeatures --> TrainModel;
    EnrichFeatures --> PredictScores;
    TrainModel --> PredictScores;
    PredictScores --> GeoTiers;
    GeoTiers --> UpdateDB;
    UpdateDB --> CreateMBTile;
    classDef root fill:#d4edda,stroke:#155724,color:#155724;
    classDef process fill:#e2e3e5,stroke:#383d41,color:#383d41;
```