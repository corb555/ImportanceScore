Here is a prioritized summary of the fixes, architectural improvements, and data enhancements across *
*`transformations.py`**, **`train_model.py`**, **`predict_model.py`**, and your data collection pipeline.

---

### Tier 1: High Priority (Pipeline Integrity & Code Fixes)

These address silent bugs and control-flow contradictions that affect how `train` and `predict` interact:

1. **Unify Control Flow for WLM in `train_model.py`**
    * *The Issue:* In `train_model.py`, the `rule_based` block in `main()` saves the artifact and calls `sys.exit(0)`
      immediately. This makes the `train()` function and its evaluation logic dead code for WLM.
    * *The Fix:* Let WLM flow through the `train()` function just like supervised models. Even if WLM doesn't fit
      weights, having it execute the transform step, validate features, and output evaluation metrics maintains exact
      parity with scikit-learn models.

2. **Fix the "Fit vs. Transform" Train-Serve Skew in `transformations.py`**
    * *The Issue:* `scale_features` calls `.fit_transform()` dynamically during prediction. This means features are
      scaled relative to whatever batch is currently being predicted, rather than a fixed training baseline.
    * *The Fix:* When graduating from WLM to scikit-learn models (RFR/LGBM), fitted scalers (mean, standard deviation,
      min/max) must be preserved from the training run so that `predict_model.py` applies the exact same mathematical
      scale during inference.

3. **Categorical Stability in One-Hot Encoding**
    * *The Issue:* `pd.get_dummies` in `apply_one_hot_encoding` will generate different column sets if a regional
      extract lacks certain categories present during training, causing dimension mismatch errors during prediction.
    * *The Fix:* Ensure the categorical encoder aligns the prediction columns against the fixed set of columns
      established during training.

---

### Tier 2: Core Cartographic Quality & Data Fixes

These directly resolve the peak labeling errors (homonyms, shoulder bumps, and missing prominent summits):

```text
               ┌────────────────────────────────────────────────────────┐
               │              Data Ingestion & Filtering                │
               │  - Andrew Kirmse / P2000 Prominence (Full CONUS)       │
               │  - Wikipedia Coordinate Check (P625 distance ≤ 30km)   │
               └──────────────────────────┬─────────────────────────────┘
                                          │
                                          ▼
               ┌────────────────────────────────────────────────────────┐
               │           transformations.py (Preprocessing)           │
               │  - Prominence Baseline: (prom - 100m).clip(lower=0)    │
               │  - Suppresses sub-peaks, shoulders, and valley crags   │
               └──────────────────────────┬─────────────────────────────┘
                                          │
                                          ▼
               ┌────────────────────────────────────────────────────────┐
               │             WLM / RFR Model Prediction                 │
               │  - Clean separation: Real summits float to top ranks   │
               └────────────────────────────────────────────────────────┘
```

1. **Wikipedia Coordinate Distance Validation (Kills Homonym Theft)**
    * *The Problem:* Minor peaks borrow huge Wikipedia article lengths from famous homonyms elsewhere (e.g., Lake
      County's minor *Parry Peak* stealing the Front Range *Parry Peak's* article).
    * *The Fix:* During data collection, extract coordinates from Wikidata (`P625`). Compare the distance between the
      OSM node and the Wikipedia coordinate. If distance $> 30\text{ km}$, reject the match and set
      `article_length = 0`.

2. **Ingest a Complete Open Prominence Dataset**
    * *The Problem:* Only having the top 200 CONUS peaks forces the model to rely almost entirely on raw elevation,
      causing high-altitude shoulders (13,800 ft) to outrank prominent standalone mountains (10,500 ft).
    * *The Solution:* Ingest **Andrew Kirmse’s Open Prominence Dataset** (or Peaklist.org / Lists of John / Wikidata
      `P2660`). This provides exact prominence in meters for *every single summit in CONUS* down to 100 ft (30 m),
      giving the model complete coverage.

3. **Sub-100m Prominence Penalty / Threshold Strategy**
    * *The Goal:* Penalize or zero-out points with $< 100\text{m}$ (300 ft) prominence to prevent climbing crags (
      *Monitor Rock*) and flat shoulders (*Quail Mountain*) from competing with true summits.
    * *Implementation in `transformations.py`:* Add a baseline shifting and clipping strategy:
      $$\text{prominence\_effective} = \max(0, \text{prominence} - 100\text{m})$$
        * Peaks above 100m receive an incremental boost.
        * Everything below 100m is flattened to zero (or pushed negative), ensuring non-summits drop to bottom ranks.

---

### Tier 3: Architecture & Workflow Polish

1. **Bundle Preprocessor State into the Model Artifact**
    * *Current State:* `predict_model.py` loads `model.joblib` and then independently instantiates a brand new
      `FeaturePreprocessor` from live YAML files.
    * *Improvement:* Save the preprocessor and model together (or in a scikit-learn `Pipeline`) inside the `.joblib`
      artifact. This guarantees that `predict` always executes the exact transformations the model was configured or
      trained with.

2. **Clean Up Target Handling for WLM**
    * *Current State:* `train_model.py` uses `.touch()` to create an empty dummy target file to satisfy file path
      validation when running WLM.
    * *Improvement:* Make `--targets` explicitly optional in the CLI argument parser for `rule_based` models so the
      pipeline doesn't have to create empty placeholder files on disk.

3. **Batch-Independent MinMax Output Scaling**
    * *Observation:* In `predict_model.py`, the optional `MinMaxScaler` scales scores relative to the current batch
      min/max. If you run predictions on small regional chunks separately, their score ranges may drift.
    * *Improvement:* Rely on your percentile ranker (Pass B) for final standardization rather than batch-dependent
      MinMax scaling.

---

### Summary Checklist

| Component                | Task                                                             | Impact                                            |
|:-------------------------|:-----------------------------------------------------------------|:--------------------------------------------------|
| **Data Ingest**          | Ingest Kirmse / P2000 Prominence dataset                         | Gives full coverage for all peaks in CONUS        |
| **Data Ingest**          | Add Wikipedia/Wikidata `P625` distance check ($\le 30\text{km}$) | Eliminates homonym score inflation (*Parry Peak*) |
| **`transformations.py`** | Add baseline shift & floor for prominence ($P - 100\text{m}$)    | Suppresses shoulders and crags (*Monitor Rock*)   |
| **`train_model.py`**     | Remove early `sys.exit(0)` for WLM; unify `train()` flow         | Fixes dead code; ensures WLM & RFR parity         |
| **`predict_model.py`**   | Persist/bundle preprocessor state with model artifact            | Prevents train-serve skew and config drift        |