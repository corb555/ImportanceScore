# Model Config File

The Model config file is used by the Weighted Linear Model and the RFR model to define parameters for cleaning data and
general parameters for the model. Specific model tuning parameters are in the features section of the
classification config file.

It provides two types of configuration info:

### 1. General Parameters

* **model:** `[RFR, WLM]` (Specifies which model to run)
* **regressor_target:** `base_score`
* **base_score_column:** `length` (Specifies the column for base score)
* **id_column:** `osm_id` (Specifies the ID column)
* **name_column:** `item_name` (Specifies the Name column)

### 2. Data Preparation Parameters

The main tool for data preparation is the `FeaturePreprocessor`, which is configured in your `_model.yml` file.

The `FeaturePreprocessor` orchestrates a series of transformation "strategies." You can enable and configure these
strategies in your `_model.yml` to build a custom cleaning pipeline perfectly suited for your data.

Here are the key strategies, why they are important, and how to use them.

---

## 1. Handling Missing Data (`fillna`)

* **Why it's important:** Machine learning models cannot handle missing values (`NaN`, `null`). A single missing value
  in a row will cause the prediction for that feature to fail. The `fillna` strategy is your first and most critical
  line of defense.
* **How it works:** The `fillna` block in your config file allows you to specify a sensible default value for any column
  that might have missing data.
* **How to use it:** The system will **fail fast** and tell you exactly which columns have unhandled missing data. It
  will even suggest a fix.

**Example `_model.yml` configuration:**

```yaml
# In your <category>_model.yml

# For every column that could have missing data, provide a default value.
fillna:
  elevation: 0      # For numeric columns, 0 is a common default.
  name: ""          # For text columns, an empty string is a good default.
  website: ""
  fee: "no"         # For categorical columns, use a logical default like "no".
```

---

## 2. Creating Features from Text (`text_weight_scoring`)

* **Why it's important:** Often, the most valuable information is hidden inside free-text columns like `name` or
  `description`. This strategy allows you to "read" that text and convert it into a powerful numeric feature by looking
  for specific keywords and phrases.
* **How it works:** You create a separate `_text_weights.yml` file where you assign positive (or negative) scores to
  specific words. For example, in a `name` column, "National Park" is a much stronger indicator of importance than "
  Picnic Area."
* **How to use it:**
    1. In your `_model.yml`, specify which columns contain text you want to score.
    2. Create a `<category>_<column>_text_weights.yml` file and define your phrase scores.

**Example `_model.yml` configuration:**

```yaml
# In your <category>_model.yml

# List the text columns you want to score.
# This will create new features like 'name_score' and 'description_score'.
text_weight_columns:
  columns:
    - name
    - description
```

**Example `peaks_name_text_weights.yml`:**

```yaml
# Phrases that add positive value
text_weights:
  - weight: 100
    description: "Highest tier mountain names"
    phrases:
      - "Mount"
      - "Peak"
  - weight: 50
    description: "Lower tier mountain names"
    phrases:
      - "Butte"
      - "Knob"
      - "Hill"

# --- Optional: Handle Empty Values ---
# What score should an item get if its 'name' is empty?
special_scores:
  on_empty: -200 # Penalize items with no name
```

---

## 3. Converting Categories to Numbers (`one_hot_encoding`)

* **Why it's important:** Models understand numbers, not text categories like `fee: "yes"` vs. `fee: "no"`. One-hot
  encoding is the standard way to convert these text categories into a numeric format the model can use.
* **How it works:** It takes a single categorical column (e.g., `fee`) and creates multiple new "dummy" columns, one for
  each possible category (e.g., `fee_yes`, `fee_no`). A feature will have a `1` in the column corresponding to its
  category and a `0` in the others.
* **How to use it:** List the categorical columns you want to encode in your `_model.yml`.

**Example `_model.yml` configuration:**

```yaml
# In your <category>_model.yml

one_hot_encoding:
  columns:
    - fee       # e.g., 'yes', 'no'
    - access    # e.g., 'public', 'private'
```

---

## 4. Clipping Outliers and Enforcing Range Limits (`clip_outliers`)

* **Why it's important:** Real-world data is often noisy. A single extreme or invalid value in your data (an "outlier")
  can have a disproportionately large effect on the model, skewing the results. Clipping is the process of enforcing a "
  sensible" range on your numeric features, which improves model stability and reliability.
* **How it works:** For any numeric column, you can define a clipping strategy. Any value found outside the defined
  valid range will be "clipped," meaning it will be replaced by the boundary value (the min or max).
* **How to use it:** In your `_model.yml`, add a `clip_outliers` section and specify a method for each column you want
  to clean. There are two primary methods:

### Method 1: `threshold` (Manually Enforcing Hard Limits)

This is the method you should use when you know the absolute valid range for a feature. It's perfect for clipping all
values to a specified amount.

* **Use Case:** You have an `elevation` column. You know that for your study area, any elevation below 0 or above 5000
  meters is physically impossible and represents bad data.
* **Action:** Any value below `min` will be replaced with `min`. Any value above `max` will be replaced with `max`.

**Example `_model.yml` configuration:**

```yaml
# In your <category>_model.yml

clip_outliers:
  tag_count:
    method: threshold
    max: 20
  article_length:
    method: threshold
    max: 35000  
```

### Method 2: `IQR` (Automatically Detecting Statistical Outliers)

This method is best when you don't know the absolute hard limits, but you want to trim the statistical extremities of
the data's distribution.

* **Use Case:** You have a calculated `name_score` that ranges from -200 to +500. Most values are between 0 and 150, but
  a few rare combinations of phrases create extreme scores. You want to rein in these statistical outliers without
  defining arbitrary hard limits.
* **Action:** The method calculates the Interquartile Range (IQR) and removes any values that fall too far below the 1st
  quartile or too far above the 3rd quartile.

**Example `_model.yml` configuration:**

```yaml
# In your <category>_model.yml

clip_outliers:
  # For a calculated score, use the IQR method to automatically find and clip outliers.
  name_score:
    method: "IQR"
    factor: 1.5 # 1.5 is the standard factor for mild outliers.
    # Increase to 3.0 for extreme outliers.
```

---

## 5. Scaling and Normalization (`scaler`)

* **Why it's important:** Machine learning models are sensitive to the scale of the input features. If an `elevation`
  feature ranges from 0 to 5000, and a `name_score` feature ranges from 0 to 200, the model may incorrectly assume that
  `elevation` is thousands of times more "important" simply because its numbers are bigger. Scaling transforms all
  numeric features to a similar, common range, ensuring the model can judge them fairly based on their predictive power,
  not their arbitrary scale. **This is a critical step for almost all models.**
* **How it works:** You choose a scaling strategy for each numeric column. The scaler learns the distribution of your
  data and applies the appropriate mathematical transformation.
* **How to use it:** In your `_model.yml`, add a `scaler` section. You can specify a different method for each numeric
  column.

### Common Scaling Strategies and When to Use Them:

* **`minmax` (Normalization):**
    * **What it does:** Rescales every feature to a fixed range, usually `[0, 1]`. The lowest value becomes 0, the
      highest becomes 1, and everything else is scaled linearly in between.
    * **When to use it:** Excellent for features with a known, bounded range and for algorithms that require features to
      be on a positive scale (like some neural networks). It's a great, simple default.

* **`standard` (Standardization):**
    * **What it does:** Rescales features to have a mean of 0 and a standard deviation of 1. It does **not** produce a
      bounded range; values can be positive or negative.
    * **When to use it:** The absolute workhorse and safest default for most machine learning models. It's particularly
      effective if your data follows a Gaussian (normal) distribution.

* **`robust`:**
    * **What it does:** Similar to the `standard` scaler, but it uses the median and interquartile range instead of the
      mean and standard deviation.
    * **When to use it:** This is your best choice when your data has **significant outliers**. Because it uses the
      median, it is not influenced by a few very large or very small values, resulting in a more reliable scaling of
      the "typical" data.

**Example `_model.yml` configuration:**

```yaml
# In your <category>_model.yml

scaler:
  # 'elevation' has a clear min and max, so 'minmax' is a good choice.
  elevation: "minmax"
  
  # 'name_score' might have outliers from rare phrases. 'robust' is a safe choice.
  name_score: "robust"
  
  # 'some_other_feature' looks like a normal bell curve, so 'standard' is perfect.
  some_other_feature: "standard"