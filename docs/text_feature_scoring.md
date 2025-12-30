
# Text Feature Scoring

This utility converts unstructured text fields (e.g., `name`, `description`) into quantitative numerical scores based on customizable phrase matching rules. It transforms domain-specific language into actionable data for machine learning models.

## Key Features

*   **Quantitative Transformation:** Turns messy text into clean numeric features.
*   **Human-Editable Config:** Rules are defined in simple YAML files, making them easy to tune without coding.
*   **High Performance:** Built on the **`FlashText`** library to process millions of rows efficiently.

## How It Works

The system scans a specified text column in your dataset for keywords or phrases defined in your configuration. When a match is found, a specific point value (weight) is added to that row's score.

*   **Inputs:** A pandas DataFrame and a target text column.
*   **Process:** It reads rules from external YAML files and scans the text for matches.
*   **Output:** It appends a new score column to the DataFrame (e.g., `name` $\rightarrow$ `name_score`).

## Configuration

Text feature scoring is configured in two locations:

### 1. Enable Columns (`_model.yml`)
In your main model configuration file, list the columns you want to score.

```yaml
text_weight_columns:
  - item_name
  - sub_category
```

### 2. Define Rules (`<category>_<column>_weights.yml`)
For each column listed above, you must provide a corresponding configuration file defining the weights.

**Rule Structure:**
Each entry defines a scoring tier:
*   **`weight`**: The numeric value added to the score if a match is found. (Can be positive or negative).
*   **`description`**: A human-readable label explaining the intent of this tier.
*   **`contains`**: A list of **substrings**. If the text contains this phrase anywhere, the weight is applied.
*   **`match`**: A list of **exact matches**. The text must equal this phrase exactly to trigger the weight.

> **Notes:**
> *   Matching is **case-insensitive**.
> *   The order of tiers does not matter.
> *   Multiple matches are **additive**.
> *   Weights can be **negative** to penalize specific phrases.

### Example: Scoring Peaks

In this example (peaks_item_name_weights.yml)
*   "Shiprock" receives **+15** points (Exact Match).
*   "Lava Field" receives **+15** points (Contains "lava").
*   "Lava Vent" receives **+20** points (Contains "lava" [+15] AND contains "vent" [+5]).

```yaml
text_weights:
  - weight: 15
    description: "High Importance Volcanic Features"
    match:
      - "Shiprock"
      - "Devils Tower"
    contains:
      - "lava"
      - "caldera"
  
  - weight: 5
    description: "Medium Importance"
    contains:
      - "cinder cone"
      - "vent"
```