# Text Scoring

Text often contains importance signals that can add key information beyond structured attributes. However, turning
a section of text into a useful numeric score requires specialized methods that can identify and weight the relevant
words, phrases, and patterns.

ImportanceScore has two complementary tools for this:

- `text_frequency_score` — a learned statistical score based on TF-IDF text features and Ridge regression.
- `text_weight_score` — a deterministic, configuration-driven score based on explicit phrase rules.
  These approaches capture different kinds of evidence.

`text_frequency_score` learns broad patterns from a corpus and curated training targets. It is useful for
discovering that terms and phrases such as *major*, *largest*, *mountain range*, or *caldera* tend to correlate
with importance.

`text_weight_score` encodes domain knowledge directly. It is useful when a specific name, phrase, suppression,
or override should have a known effect regardless of what a statistical model would learn.

A downstream importance model can use both signals together with other features:

```text
structured features
    elevation
    prominence
    population
    text_length
    sub-category score
    ...

text features
    text_frequency_score
    text_weight_score

        ↓
Regressor
        ↓
final importance score
````

## Design Principles

Text scoring follows a few important boundaries:

* Input text may come from any source as long as it satisfies the scorer's input contract.
* Data acquisition, matching, and source validation are separate.
* Each scorer should produce a numeric feature that can be inspected independently.
* Learned signal score and explicit rule score are separate so the downstream model can decide how much
  weight to give each. Either or both can be run.

---

# `text_frequency_score`

`text_frequency_score.py` trains and applies a category-specific statistical text model.

It uses:

1. `TfidfVectorizer` to convert text into numeric unigram and bigram features.
2. Ridge regression to learn how those text features relate to a curated importance target.
3. The trained model to produce a single configured output score, normally `text_frequency_score`, for each input
   feature.

TF-IDF determines which words and short phrases are present in each text record and how informative they are within the
training corpus. Ridge regression then learns a coefficient for each of those text features: terms associated with
higher
curated scores receive positive influence, while terms associated with lower scores receive negative influence.

Ridge is a regularized form of linear regression. In addition to trying to fit the training scores, it penalizes
excessively
large coefficients. This is particularly useful for text scoring because a model may contain hundreds of
correlated word and phrase features, often with a much smaller number of curated training examples. Without
regularization,
the model can assign extreme weights to accidental correlations in a small training set. Ridge encourages a more
conservative
and stable model while remaining easy to inspect: every learned term or phrase still has a directly readable
coefficient.

The public feature name is intentionally `text_frequency_score` rather than `tfidf_score`. TF-IDF and Ridge are the
current
internal implementation; the output represents a broader learned lexical/frequency-based text signal.

The scorer is generic. Training consumes a curated training TSV, a separate keyed text TSV, and a validated YAML
configuration. Prediction consumes a keyed text TSV plus the trained model artifact.

## Pipeline contract

`text_frequency_score.py` follows a split between operational CLI arguments and behavioral YAML
configuration.

The CLI arguments define:

- which operation is being run;
- which input artifacts are consumed;
- which category/domain is being processed;
- where the single primary output is written.

The YAML file defines model behavior:

- input/output column names;
- TF-IDF parameters;
- Ridge parameters;
- training and diagnostic parameters.

This keeps all tuning deterministic and config-driven and allows build systems to track the configuration file as an
explicit dependency.

## What it learns

Unlike explicit text weights, this scorer does not contain hand-authored phrase values.

Instead, it learns which words and two-word phrases correlate with higher or lower curated scores in a training corpus.

For example, a geology model may learn positive associations with language describing:

- geographic scale
- regional extent
- major landforms
- superlatives such as highest or largest
- volcanic, basin, canyon, desert, or mountain-range terminology

It may also learn negative associations with language that tends to describe local or minor features.

These associations are conditional on the training corpus. A term weight is not a universal statement about that word;
it reflects how that term contributes to prediction in the fitted model.

## Configuration

The YAML configuration must identify itself with:

```yaml
config_type: text_frequency_score
```

The remaining settings are grouped into shallow sections so they map cleanly to the pipeline YAML editor.

Example:

```yaml
config_type: text_frequency_score

data:
  id_column: osm_id
  text_column: summary_descriptive
  score_column: score
  output_score_column: text_frequency_score

tfidf:
  ngram_range: [1, 2]
  min_df: 3
  max_df: 0.90
  max_features: 10000
  stop_words: english
  token_pattern: "(?u)\\b[a-zA-Z][a-zA-Z0-9'-]+\\b"

ridge:
  alpha: 1.0

training:
  cv_folds: 5
  random_state: 42
  error_rows: 100
```

The configuration structure, types and ranges are validated with Cerberus.
Missing or invalid settings fail validation.

The sections are:

### `data`

```text
id_column
text_column
score_column
output_score_column
```

`id_column` identifies the join/output key.

`text_column` selects the text used by the vectorizer.

`score_column` identifies the curated training target.

`output_score_column` names the prediction feature written by the `predict` command.

### `tfidf`

```text
ngram_range
min_df
max_df
max_features
stop_words
token_pattern
```

The vectorizer lowercases input, applies the configured n-gram range, removes configured stop words, applies the token
pattern, and filters terms using the configured document-frequency and vocabulary limits.

### `ridge`

```text
alpha
```

`alpha` controls Ridge regularization.

### `training`

```text
cv_folds
random_state
error_rows
```

These parameters control cross-validation and diagnostic output rather than the prediction feature itself.

## Training

Training requires three dependency files:

1. a curated training TSV;
2. a keyed text TSV;
3. the category-specific text-frequency YAML configuration.

The curated training TSV supplies:

- the feature ID;
- the target importance score.

The text TSV supplies:

- the same feature ID;
- the configured text column;
- optional metadata used in diagnostics.

The two data inputs are joined one-to-one by the configured feature ID. Rows without usable text or a numeric target
are excluded.

Example:

```bash
python text_frequency_score.py train \
    --training-input geology_training.tsv \
    --text-input geology_text.tsv \
    --config geology_text_frequency.yml \
    --category geology \
    --output models/geology_text_frequency.joblib
```

The operational arguments are:

```text
--training-input   curated training TSV containing IDs and target scores
--text-input       keyed text corpus used to train the model
--config           validated <category>_text_frequency.yml
--category         category/domain identity
--output           primary output: trained joblib model artifact
```

`--category` is operational identity rather than model tuning. It is stored in the trained artifact, used for diagnostic
file naming, and later checked by `predict` to prevent applying a model to the wrong domain.

The configuration file is an explicit LiteBuild input because changing it changes the trained model.

A typical LiteBuild command therefore exposes all three dependencies:

```yaml
COMMAND: >
  text_frequency_score train
  --training-input {INPUTS[0]}
  --text-input {INPUTS[1]}
  --config {INPUTS[2]}
  --category {profile_name}
  --output {OUTPUT}
```

## Model and diagnostics

Training fits a Ridge model on the complete training dataset and saves a joblib bundle containing:

- model format version;
- category identity;
- the exact validated text-frequency configuration;
- fitted TF-IDF vectorizer;
- fitted Ridge regressor.

Cross-validated predictions are generated for diagnostics before the final full-data model is saved. The TF-IDF
vectorizer is fitted inside each cross-validation fold so held-out documents do not leak vocabulary or
document-frequency
information into training.

The diagnostic outputs are ancillary artifacts written beside the trained model:

```text
<category>_tfidf_metrics.json
<category>_tfidf_predictions.tsv
<category>_tfidf_errors.tsv
<category>_tfidf_terms.tsv
```

### Metrics

Metrics include MAE, RMSE, R², Pearson correlation, and Spearman correlation. The terms file records fitted Ridge
coefficients so learned positive and negative lexical signals can be inspected.

The diagnostics may also carry useful metadata when present:

```text
id
item_name
title
category
sub_category
text_length
target score
text
```

These fields are diagnostic only. The model fundamentally requires the configured ID, text column, and training target.

## Prediction

Prediction loads the trained model bundle, validates that the requested category matches the training category,
transforms
each text row through the fitted vectorizer, and predicts a numeric score with the fitted Ridge model.

Example:

```bash
python text_frequency_score.py predict \
    --text-input uswest_geology_text.tsv \
    --model-input models/geology_text_frequency.joblib \
    --category geology \
    --output uswest_geology_text_frequency_enrich.csv
```

The operational arguments are:

```text
--text-input    keyed text corpus to score
--model-input   trained text-frequency model artifact
--category      category/domain identity; must match the model
--output        primary output: prediction/enrichment CSV
```

Prediction does not reload the YAML configuration. The trained model artifact contains the exact validated configuration
used during training, including the ID column, text column, and output score column. This prevents prediction from being
run with behavioral settings that differ from those used to create the model.

The primary output contains:

```text
<configured id column>
item_name                    # when available
<configured output score column>
```

For the normal ImportanceScore configuration this is typically:

```text
osm_id
item_name
text_frequency_score
```

Features without usable text are not given a synthetic semantic zero by this scorer; absence of text should remain
distinguishable from evidence that predicts a low score.

## When to use it

Use `text_frequency_score` when:

- curated training scores exist;
- there are enough text examples to learn meaningful corpus patterns;
- broad lexical patterns are more useful than maintaining many explicit rules;
- you want the text model to discover signals that were not hand-authored.

Do not use it as a replacement for explicit domain rules when a known phrase must always have a prescribed effect.

---

# `text_weight_score`

`text_weight_score.py` applies explicit, deterministic phrase weights to one or more text fields.

It is a rule engine, not a trained statistical model. Phrase weights are authored in YAML and applied directly. There is
no corpus analysis,
learned vocabulary, or regression step inside this scorer.

This makes `text_weight_score` useful in three broad roles:

1. using expert rules to help construct or refine training targets;
2. directly scoring text where exact identity or specific domain knowledge matters more than corpus statistics;
3. augmenting `text_frequency_score` with rare exceptions, suppressions, and other rules a learned model may not capture
   reliably.

Typical rule content includes:

- known high-value names or phrases;
- known low-value or junk patterns;
- suppressions;
- category-specific domain rules;
- exact-name overrides;
- rules that must remain fully explainable and deterministic.

## Configuration

For every source text column, the scorer loads a category-specific YAML file:

```text
<config_dir>/<category>_<column>_weights.yml
```

For example:

```text
config/geology_item_name_weights.yml
```

A rule file contains weighted tiers with two possible match types:

```yaml
text_weights:
  - description: Major named features
    weight: 10
    match:
      - Rocky Mountains
      - Grand Canyon

  - description: Significant feature terminology
    weight: 3
    contains:
      - mountain range
      - caldera
```

`match` means the entire normalized source string must equal the configured phrase.

`contains` means the configured phrase may occur inside the source text.

The configuration loader validates the YAML and converts the tiers into direct phrase-to-weight mappings. No
corpus statistics or model fitting is involved.

## Matching behavior

Text is normalized with Unicode NFKC normalization and lowercasing. The scorer deliberately does not perform
statistical NLP preprocessing such as stemming or stop-word removal.

Matching occurs in three stages:

1. punctuation-only `contains` rules are handled with regular expressions;
2. exact full-string `match` rules provide explicit override scores;
3. remaining word-like `contains` rules are evaluated with FlashText.

For FlashText matches, the longest matching configured phrase wins. This allows a specific phrase
such as `mountain range` to take precedence over an overlapping shorter phrase such as `range`.

`apply_text_weights()` creates a sibling score column for each configured source column:

```text
item_name       → item_name_score
description     → description_score
```

If a requested source column does not exist, an all-zero score column is created. Configuration errors are
treated as fatal because silently ignoring a rule file could materially change importance scoring behavior.

## Three Roles of Text Weight Scoring

`text_weight_score` serves three distinct purposes in the ImportanceScore system.

### 1. Expert-assisted training-set construction

Text weights can encode domain expertise at scale when a large independently labeled training set does not yet exist.

For example, known high-value names, known low-value patterns, suppressions, and category-specific rules can help create
or refine an initial curated importance target. That target can then be used to train `text_frequency_score` or another
learned model.

This is especially useful during the early stages of a category model, when expert knowledge is available but manually
scoring every row is impractical.

This role should be treated carefully: if text weights helped generate the training target, they are not independent
evidence when evaluating a model against that same target. A downstream model that receives `text_weight_score` as an
input may simply rediscover part of the rule system that created the labels.

> Text weights may help create labels, but once labels are treated as ground truth, their provenance must be considered
> when evaluating text-weight features against them.

### 2. Primary scoring when learned frequency scoring is inappropriate

Some text fields are fundamentally about specific identity rather than broad corpus statistics.

`item_name` is a common example. A feature such as `Rocky Mountains`, `Shiprock`, or another specifically known entity
may deserve a prescribed score because of what that exact name represents. A statistical model should not be expected to
infer that reliably from lexical frequency alone.

Use `text_weight_score` as the primary text signal when:

- exact names or phrases carry domain-specific meaning;
- deterministic rules are more appropriate than corpus-derived associations;
- the relevant cases are too sparse or unique for a learned model;
- known suppressions or overrides must remain explicit and traceable.

### 3. Targeted augmentation of learned text scoring

`text_weight_score` can also be used alongside `text_frequency_score`.

A learned frequency model is good at discovering broad lexical patterns, but it may miss:

- rare named exceptions;
- special suppressions;
- uncommon but important domain terminology;
- rules that appear too infrequently in the training corpus to learn reliably.

In those cases, the explicit rule score can be retained as a separate feature and supplied with `text_frequency_score`
to the downstream Weighted Linear Model or regressor.

This preserves the distinction between:

```text
text_frequency_score
    broad learned lexical / corpus signal

text_weight_score
    explicit expert knowledge and exceptions
```

The downstream importance model can then decide how much additional value the explicit rule signal contributes once the
learned text signal and structured features are already present.

Do not use `text_weight_score` to manually recreate every statistical pattern that a learned text model can discover
automatically.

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

* **`weight`**: The numeric value added to the score if a match is found. (Can be positive or negative).
* **`description`**: A human-readable label explaining the intent of this tier.
* **`contains`**: A list of **substrings**. If the text contains this phrase anywhere, the weight is applied.
* **`match`**: A list of **exact matches**. The text must equal this phrase exactly to trigger the weight.

> **Notes:**
> * Matching is **case-insensitive**.
> * The order of tiers does not matter.
> * Multiple matches are **additive**.
> * Weights can be **negative** to penalize specific phrases.

### Example: Scoring Peaks

In this example (`peaks_item_name_weights.yml`):

* `Shiprock` receives **+15** points from the exact `match` rule.
* `Lava Field` receives **+15** points from the `contains: lava` rule.
* `Lava Vent` matches both `lava` and `vent`; because word-like `contains` scoring uses the longest matching configured
  phrase rather than summing every match, only the winning phrase contributes.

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

---

# Using Both Scores

The two scorers are complementary.

Consider a major mountain range.

`text_frequency_score` may recognize broad corpus patterns such as:

```text
mountain range
major
western
region
highest
spans
```

and produce a high learned text score.

At the same time, `text_weight_score` may contain an explicit domain rule for a particularly important named feature, or
an explicit suppression for a known class of undesirable labels.

Those two signals can then be supplied independently to the final importance model:

```text
text_frequency_score
text_weight_score
text_length
sub_category_score
prominence
elevation
population
...
```

A Weighted Linear Model provides explicit control over their contributions. A trained regressor can instead learn how
much additional information each score contributes once the other features are already known.

Because both text features may respond to similar language, downstream model design should be aware of correlated
evidence. In particular, manually adding both at large fixed weights can double-count the same underlying signal.
Keeping them as separate features allows that relationship to be inspected and modeled explicitly.

The architectural rule is:

> Text scorers extract different kinds of text evidence. The final ImportanceScore model decides how much that evidence
> matters.
