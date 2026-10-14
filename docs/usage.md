# Importance Rank App - Usage Guide

The **Importance Rank** application automates the process of scoring and ranking geographic features from OpenStreetMap
(OSM) for use in cartography.

It performs the following end-to-end workflow:

1. **Extract:** Pulls the specific items to rank from an OSM file (e.g., peaks, waterfalls, etc.).
2. **Clean & Enhance:** Normalizes the data and adds external metrics (e.g., Wikipedia popularity, population, peak
   prominence).
3. **Score:** Calculates a raw importance score for each item based on configurable rules.
4. **Rank:** Converts scores into ranks, ensuring important features are spatially separated. Each rank has a minimum
   score and separation.
5. **Publish:** Loads the ranks into your GIS database.

---

## Workflow Overview - Random Forest Regressor (RFR)

If you have quality training data, you can use the Random Forest Regressor.
TODO

## Workflow Overview - Weighted Linear Model (WLM)

If you don't have training data, you can instead use WLM and manually set coefficients for attributes, such as height,
number of OSM tags, length of wikipedia article, etc.
Defining the best Weighted Linear coefficients requires
experimentation to find the right balance between multiple attributes.

The Importance Rank GUI is designed specifically for this iterative loop:

**Step 1: Tune the Scores **
First, you must ensure the model correctly identifies which items score higher than others.

1. **Edit:**
    * Create and adjust weighting coefficients in the **Classification** tab.
    * Cap outliers and normalize data ranges in the **Model** tab.
    * Boost specific keywords or sub categories using the **Text Scoring** tabs.
2. **Run:** Execute the ranking engine.
3. **Analyze:** Sort the results table by the calculated score. Look at the columns ending in
   `_X` (e.g., `prominence_X`, `wikipedia_X`). These show how many points each feature
   contributed to the final score.
4. **Refine Scores:** If a specific item, "Half Dome", is ranked too low, you can directly increase the
   `item_name_score` coefficient.
   If obscure peaks are ranked too high, decrease the `elevation` coefficient. Repeat until the
   scores match your preference.
   **Step 2: Tune the Ranks (Final Buckets)**
   Once the scores are correct (i.e., the "best" items have the highest scores), you adjust the **Tiers**.

* The ranking system converts raw scores into discrete ranks/tiers.
* Use the **Tiers** tab to adjust the tier cutoffs. For example, if too many items are ending up
  in Rank 1, you may need to adjust the score cutoffs to spread them out.

---

## Usage

The GUI acts as a unified control center for managing the configuration files and executing the ranking.

## 1. Global Controls

* **Region:** Enter the geographic region identifier (e.g., `uswest`, `useast`).
* **Category:** Enter the entity type you are working on (e.g., `peaks`, `waterfalls`, `places`).
    * *Tip:* You define classification rules once for a Category (e.g., `peaks`) and re-use them across multiple
      Regions.
* **[New]:** Creates a set of template configuration files for a new Category.
* **[Load]:** Loads all existing configuration files for the specified Category/Region.
* **[Save]:** Saves changes made in any of the tabs.
* **[Rank]:** Runs the ranking engine pipeline.

---

## 2. Starting a New Project

The system requires several configuration files to define how items are scored. The **[New]** button simplifies this
setup.

### Quick Start Guide (example Peaks)

1. **Data:** Download a small `.osm.pbf` file (e.g., a mountainous area) and place it in `data/external/` under your
   working directory.
2. **Initialize:** Enter `peaks` in the **Category** field and your region name in the **Region** field. Click **[New]
   **.
3. **Templates:** The system will generate **sample** files for ranking.
4. **Run:** Click **[Rank]** to see the initial results, then use the tabs to tune the scoring logic.

### Custom Categories

To rank a different entity (e.g., `poi`), simply enter `poi` as the category and click **[New]**. You will then need to
update the
config files from being peaks oriented to being focused on the new category.

1. Edit the **Classification** tab to change the OSM filter (e.g., from `natural=peak` to `amenity=restaurant`).
2. Edit the **Model** tab to change the scoring criteria (e.g., remove `elevation` and add `tag_count`).

## 3. Configuration Tabs

The application organizes the configuration files into editable tabs.

> **Note:** The built-in editor provides basic YAML syntax highlighting but **does not enforce formatting rules**.
> Please
> ensure your YAML indentation is correct.

| Tab Name                 | Function                                                                                          | Documentation                         |
|:-------------------------|:--------------------------------------------------------------------------------------------------|:--------------------------------------|
| **Classification**       | Defines the high-level rules for extracting and grouping features from OSM.                       | [See Guide](classification_config.md) |
| **Model**                | Defines the scoring model (Weighted Linear or Random Forest) and data pre-processing steps.       | [See Guide](model_config.md)          |
| **Tiers**                | Configures how raw scores are translated into final ranks  and how spatial separation is applied. | [See Guide](tiers_config.md)          |
| **Item Name Weights**    | Defines rules for scoring features based on keywords in their name (e.g., "Mount" > "Hill").      | [See Guide](text_feature_scoring.md)  |
| **Sub Category Weights** | Defines rules for scoring features based on their specific type or subtype.                       | [See Guide](text_feature_scoring.md)  |

---

## 3. Running the Engine

Once your configuration is complete, click the **Rank** button.

* **Rank Button:** Clicking this executes the full pipeline. You can watch the progress in
  the log window.
* This triggers: feature extraction, enrichment, scoring calculation, tier assignment, and GIS database updates.

## Workflow Visualization

```mermaid
graph TD
;
    ExtractFeatures[ExtractFeatures]:::source;
    GetLatLon[GetLatLon]:::source;
    GetWikipedia[GetWikipedia]:::process;
    EnrichFeatures[EnrichFeatures]:::process;
    TrainModel[TrainModel]:::process;
    PredictScores[PredictScores]:::process;
    GeoTiers[GeoTiers]:::process;
    UpdateColumn[UpdateColumn]:::process;
    ExtractFeatures --> GetWikipedia;
    ExtractFeatures --> EnrichFeatures;
    GetLatLon --> EnrichFeatures;
    GetWikipedia --> EnrichFeatures;
    EnrichFeatures --> TrainModel;
    EnrichFeatures --> PredictScores;
    TrainModel --> PredictScores;
    PredictScores --> GeoTiers;
    GeoTiers --> UpdateColumn;
    classDef source fill: #d4edda, stroke: #155724, color: #155724;
    classDef process fill: #e2e3e5, stroke: #383d41, color: #383d41;
```

---

## 4. Analyzing Results

The bottom section of the application displays a detailed, interactive table of the results. This allows you to verify
if your
scoring logic is working as intended and use the edit tabs to tweak as needed. Focus on getting scores correct before
working
on ranks.

* **Scores Tab:** Shows the raw data and calculated scores.
    * **Tip:** Columns ending in `_X` represent the **weighted contribution** of that feature to the final score. This
      helps you debug which factors are driving the ranking.
* **Ranks Tab:** Shows the final percentile rank assigned to each item.
* **Sorting/Searching:** You can click column headers to sort or use the search bar to find specific features (e.g., "
  Rainier").

## 5. Advanced: Customizing the Workflow

The processing steps (extraction, model training, database update) are orchestrated by **LiteBuild**, driven by the
`BUILD_classify_OSM.yml` workflow configuration. _Most users will never need to modify this file_.

### How it runs

When you click "Rank," the application launches LiteBuild based on your inputs:

1. **Profile Check:** It first checks `BUILD_classify_OSM.yml` for a specific **Profile** matching the name
   `{Region}_{Category}`
2. (e.g., `uswest_fault`).
    * If found, it runs that specific profile (useful for overriding default parameters or filenames).
2. **Generic Mode:** If no profile exists, it passes your inputs as  (`--vars SEGMENT={Region} 
CATEGORY={Category}`). This allows the standard workflow to apply to any new region without editing the config file.

## 6. Detailed Workflow Sample

The following shows all the steps that are automatically run by LiteBuild to rank
Region=uswest Category=peaks

### ExtractFeatures

_Executes rule: `extract_osm`_

**Inputs:**

* `data/external/uswest_peaks.osm`
* `config/osm_substitutions.yml`
* `config/ignore_tags.yml`

**Output:** `build/uswest/interim/uswest_peaks_base_features.csv`

**Command:**

```bash
extract-osm --input data/external/uswest_peaks.osm --config config/peaks_classification.yml --substitutions config/osm_substitutions.yml --ignore-tags config/ignore_tags.yml --output build/uswest/interim/uswest_peaks_base_features.csv --log-level 5
```

---

### GetLatLon

_Executes rule: `get_latlon`_

**Inputs:**

* `data/external/uswest_peaks.osm`

**Output:** `data/external/uswest_peaks_latitude_enrich.csv`

**Command:**

```bash
calc-latlon --osm-file data/external/uswest_peaks.osm --build-dir build/uswest --output data/external/uswest_peaks_latitude_enrich.csv --config config/peaks_classification.yml
```

---

### GetWikipedia

_Executes rule: `get_wikipedia`_

**Inputs:**

* `build/uswest/interim/uswest_peaks_base_features.csv`

**Output:** `data/external/uswest_peaks_wikipedia_enrich.csv`

**Command:**

```bash
get-wikipedia --input build/uswest/interim/uswest_peaks_base_features.csv --output data/external/uswest_peaks_wikipedia_enrich.csv --cache data/external/uswest_wikipedia_cache.json --project 'importance ranking' --email 'corb@aol.com'
```

---

### EnrichFeatures

_Executes rule: `enrich_features`_

**Inputs:**

* `build/uswest/interim/uswest_peaks_base_features.csv`

**Output:** `build/uswest/interim/uswest_peaks_features.csv`

**Command:**

```bash
enrich-features --input build/uswest/interim/uswest_peaks_base_features.csv --config config/peaks_classification.yml --enrichment-dir data/external --segment uswest --output build/uswest/interim/uswest_peaks_features.csv --ignore-errors
```

---

### TrainModel

_Executes rule: `importance_train`_

**Inputs:**

* `build/uswest/interim/uswest_peaks_features.csv`
* `build/uswest/raw/peaks_targets.csv`
* `config/peaks_model.yml`
* `config/peaks_classification.yml`

**Output:** `models/peaks_model.joblib`

**Command:**

```bash
importance-train --features build/uswest/interim/uswest_peaks_features.csv --targets build/uswest/raw/peaks_targets.csv --config config/peaks_model.yml --wlm-config config/peaks_classification.yml --category peaks --output models/peaks_model.joblib --log-level 5
```

---

### PredictScores

_Executes rule: `importance_predict`_

**Inputs:**

* `models/peaks_model.joblib`
* `build/uswest/interim/uswest_peaks_features.csv`
* `config/peaks_model.yml`
* `config/peaks_classification.yml`

**Output:** `build/uswest/interim/uswest_peaks_score.csv`

**Command:**

```bash
importance-predict --model models/peaks_model.joblib --features build/uswest/interim/uswest_peaks_features.csv --config config/peaks_model.yml --output build/uswest/interim/uswest_peaks_score.csv --category peaks --explain --log-level 5
```

---

### GeoTiers

_Executes rule: `geotier`_

**Inputs:**

* `build/uswest/interim/uswest_peaks_score.csv`
* `config/peaks_tiers.yml`
* `config/tier_separation.yml`

**Output:** `build/uswest/interim/uswest_peaks_tiers.csv`

**Command:**

```bash
geotier --input build/uswest/interim/uswest_peaks_score.csv --category-config config/peaks_tiers.yml --separation-config config/tier_separation.yml --output build/uswest/interim/uswest_peaks_tiers.csv --log-level 5
```

---

### UpdateColumn

_Executes rule: `update_column`_

**Inputs:**

* `build/uswest/interim/uswest_peaks_tiers.csv`
* `config/db_config.yml`

**Output:** `build/markers/uswest_peaks_rank.updated`

**Command:**

```bash
update-column --target-column rank --target-key osm_id --target-tables planet_osm_point --target-tables planet_osm_line --target-tables planet_osm_polygon --input-csv build/uswest/interim/uswest_peaks_tiers.csv --db-config config/db_config.yml --marker-file build/markers/uswest_peaks_rank.updated --ignore-errors
```

---

## Configuration files

BUILD_classify_OSM.yml
db_config.yml
ignore_tags.yml
layer_studio.yml
tier_separation.yml
martin_config.yml
martin_cp.yml
omt_functions.yml
omt_prepare.yml

Per category files:
xx_classification.yml
xx_features.yml
xx_item_name_weights.yml
xx_model.yml
xx_sub_category.yml
xx_tiers.yml