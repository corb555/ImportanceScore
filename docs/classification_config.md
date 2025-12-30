# Classification Configuration

The Classification configuration file defines how features are extracted from OSM, enriched with external data, and scored 
using a Weighted Linear Model.

## Top-Level Settings

| Setting        | Description                                                                                                                   |
|:---------------|:------------------------------------------------------------------------------------------------------------------------------|
| `config_type`  | Must be set to `"Classification"`.                                                                                            |
| `score_key`    | The name of the column where the raw calculated score will be stored (e.g., `score`).                                         |
| `output_tag`   | The name of the column where the final rank will be stored (e.g., `tier` or `rank`).                                          |
| `require_name` | If `true`, features without a `name` tag in OSM will be discarded immediately.                                                |
| `debug_ids`    | A list of OSM IDs to track. The pipeline will output detailed logs for these specific items to help you debug scoring issues. |

---

## 1. Feature Selection (`keys`)
This section tells the system exactly what to extract from the OpenStreetMap file. It uses a 
key/value filter logic.

**Example:**
```yaml
keys:
  natural:
    filters:
      - volcano
      - peak
```
*This extracts any feature where `natural=volcano` OR `natural=peak`.*

---

## 2. Scoring Model (`features`)
This defines the **Weighted Linear Model**. Each entry represents a factor used to calculate the 
final importance score.

Formula:
$$Score = \sum (Value \times Coefficient)$$

### Configuration Options per Feature
*   **`mode`**:
    *   `"value"`: Uses the numeric value of the column directly (e.g., elevation in meters).
    *   `"asis"`: Passes the column through to the output file without using it in the score calculation.
    *   `"presence"`: Returns 1 if the field is present in the OSM file.
*   **`coefficient`**: The multiplier for this feature.
    *   *High Coefficient:* This feature strongly drives the score.
    *   *Low Coefficient:* This feature has a minor impact.

> In some cases, "value" may have outliers that need clipping.  See model_config.md for clipping

### Example: Scoring Peaks

If you simply score peaks by **Elevation**, you get a 
map cluttered with high-altitude but obscure peaks, while famous landmarks like 
**Half Dome** (which is relatively low elevation) disappear entirely.

This configuration solves that problem by using a **Weighted Multi-Factor Model**. It balances 
elevation with additional factors that signal importance.

1.  **Physical Attributes (Elevation & Prominence)**: Ensures massive mountains are ranked high, but 
refines the score using topological prominence. A high-elevation peak that is just a  bump on 
a ridge is less  significant than a lower peak that stands alone, towering over the 
surrounding landscape.
2.  **Cultural Significance (Wikipedia & Name):** Ensures famous but smaller landmarks (like Devils 
Tower or Half Dome) get the boost they need to appear on the map.
3.  **Data Quality (Tag Count):** Uses OSM metadata density as a proxy for importance—if a feature 
has 20 tags, it is likely more significant than a feature with only a name.

The following configuration demonstrates how to blend these factors into a single, cohesive score:
```yaml
features:
  - ele:
      mode: "value"
      coefficient: .005      # Small coefficient compensates for large scale (0-4000+ meters)

  - prominence:
      mode: "value"
      coefficient: .0015     # Prominence is a critical factor for identifying major peaks

  - tag_count:
      mode: "value"
      coefficient: 0.6       # Heavily rewards items with rich OSM metadata

  - article_length:
      mode: "value"
      coefficient: .00006    # Very small coefficient because article length can be huge (10k+)
      # Acts as a proxy for cultural importance/fame

  - item_name_score:
      mode: "value"
      coefficient: 1.00      # Boosts features with iconic names (e.g., "Half Dome", "Devils Tower")

  - sub_category_score:
      mode: "value"
      coefficient: 1.00      # Provides a small bonus to specific types (e.g., Volcanoes)

  - wikipedia:
      mode: "asis"           # Required for the article length lookup script, but not used for score directly
      coefficient: 0
```

## 3. Enrichment Data (`enrichment`)
Use this section to join external CSV data (like prominence or Wikipedia stats) to your OSM features.

*   **`file_suffix`**: The script looks for files named `{Region}_{file_suffix}`.
*   **`columns`**: The specific columns to import from that CSV.

**Example:**
```yaml
enrichment:
  - file_suffix: "peaks_wikipedia_enrich.csv"
    columns:
      - article_length
```

---