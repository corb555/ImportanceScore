# ImportanceRank — Feature Pipeline and Configuration Refactor

**Status:** High-level specification — proposed  
**Scope:** ExtractOSM, EnrichFeatures, TextScore, ImportanceScore, configuration schemas, LiteBuild workflow, Diagnostics  
**Implementation:** Not started  
**Approach:** Incremental implementation with build, use, evaluate, refine after each step

---

## 1. Purpose

Refactor ImportanceRank's data preparation pipeline to establish clear ownership of data, eliminate 
redundant configuration, and make column provenance explicit.

The current architecture has several problems:

- `features` mixes OSM extraction rules, enrichment columns, and model-generated scores.
- ExtractOSM creates placeholder columns for data that will be produced by enrichment.
- EnrichFeatures sometimes fills placeholders that should never have existed.
- Text scoring occurs inside model preprocessing, although it is a deterministic data-enrichment operation.
- Some configuration parameters have historically been guessed or defaulted.
- The resulting base features CSV can contain columns that have no meaningful data at the extraction stage.
- Configuration changes are difficult to trace through all pipeline consumers.

The refactor should establish the principle:

**Every column is produced by the stage that owns it, and every transformation has an explicit 
configuration contract.**

No stage should create placeholder data for a future stage.

## 2. Architectural principles

1. **Source independence.** Base datasets may originate from OpenStreetMap, USGS, or other providers.
2. **Dataset-specific identifiers.** Each dataset explicitly declares its join identifier, such as 
`osm_id` or `fault_id`.
3. **Single-purpose stages.** Extraction, enrichment production, feature assembly, preprocessing, and 
prediction have distinct responsibilities.
4. **Explicit configuration.** Missing required parameters cause errors. No guessed names, aliases, or 
implicit mappings.
5. **Deterministic provenance.** The producing stage, source file, transformation, and output column 
can be identified from configuration.
6. **No fabricated placeholders.** A column first appears when the corresponding producer creates it.
7. **Reusable processing.** EnrichFeatures is source-independent and operates on declared CSV inputs.
8. **Preserve established behavior.** OSM classification, text-weight calculations, and WLM mathematics 
must not change inadvertently.
9. **Simple YAML.** Favor compact mappings compatible with the section-based YAML editor.
10. **Clean migration.** No unnecessary backward-compatibility scaffolding. Preserve expensive caches 
where their underlying contracts remain valid.

## 3. Target architecture

```text
SOURCE ACQUISITION
──────────────────────────────────
ExtractOSM       USGS       Other
    │              │          │
    └──────────────┴──────────┘
                   │
                   ▼
           base_features.csv
                   │
                   ├─────────────────────┐
                   │                     │
                   ▼                     │
        ENRICHMENT PRODUCTION            │
        ─────────────────────            │
        GetLatLon                        │
        MatchWikipedia                   │
        GetProminence                    │
        TextScore (new)                  │
        Other producers                  │
                   │                     │
                   ▼                     ▼
         *_enrich.csv files      base_features.csv
                   │                     │
                   └──────────┬──────────┘
                              ▼
                        EnrichFeatures
                              │
                              ▼
                         features.csv
                              │
                              ▼
                       FeaturePreprocessor
                              │
                              ▼
                       Numeric model inputs
                              │
                              ▼
                        Train / Predict
                              │
                              ▼
                       Scores / Explanations
                              │
                              ▼
                           GeoTiers
```

LiteBuild owns the execution graph, artifact dependencies, and rebuild decisions.

Individual processing modules must not independently orchestrate other pipeline stages.

## 4. Source acquisition

### 4.1 Common base dataset contract

Every category supplies one base features CSV.

Its producer may be:

- ExtractOSM for OpenStreetMap categories.
- A USGS download or import for faults.
- A different external source or generator for future categories.

The common contract requires:

- An explicitly configured identifier column.
- A readable CSV header.
- Valid join identifiers.
- Unique entity identifiers, where the dataset contract requires one record per entity.
- No artificial enrichment or scoring placeholders.

Other columns are determined by the source producer.

EnrichFeatures must not assume that the dataset originated in OpenStreetMap.

### 4.2 Dataset identifiers

Examples:

| Category | Base source | Identifier |
|---|---|---|
| Peaks | OpenStreetMap | `osm_id` |
| Placenames | OpenStreetMap | `osm_id` |
| Geology | OpenStreetMap | `osm_id` |
| Geysers | OpenStreetMap | `osm_id` |
| Faults | USGS | `fault_id` |

`id_column` continues to declare the dataset's identifier.

Every enrichment dataset must use that identifier to associate records with base entities.

Do not automatically translate between `osm_id`, `fault_id`, or other names.

### 4.3 External source verification

External data producers must have a real output artifact and a separate LiteBuild verification marker.

For existing externally produced base CSVs:

1. Verify that the source CSV exists.
2. Verify that it is readable and contains the configured identifier.
3. Publish the verification marker only after validation succeeds.
4. Fail without updating the marker if validation fails.

The source CSV must be declared as a LiteBuild input.

The marker must be declared as the verification step's output.

The existing ExtractOSM `--touch-only` implementation may be extended with `--verify`, or a dedicated verification command may be introduced. The final choice should avoid conflating source generation with source verification.

For OSM categories, ExtractOSM continues producing the actual base CSV.

## 5. ExtractOSM

### 5.1 Responsibility

ExtractOSM reads OSM data, applies category filters, extracts configured attributes, performs existing OSM-specific calculations, and writes `base_features.csv`.

It must not load or join external enrichment CSVs.

### 5.2 Configuration

Introduce `extract_osm` in the Features YAML.

The configuration declares which OSM-derived values are extracted, how they are interpreted, and their output names.

Conceptual example:

```yaml
extract_osm:
  osm_id: osm_id
  name: name
  lat: lat
  lon: lon
  osm_category: osm_category
  sub_category: sub_category

  wikipedia:
    column: wikipedia
    mode: asis

  tourism:
    column: tourism
    mode: presence

  "geyser:height":
    column: geyser_height
    mode: value

  tag_count:
    column: tag_count
    mode: value
```

**This syntax is provisional.** It illustrates the required information rather than finalizing the YAML representation.

A compact representation is preferred, especially for fields with no special options.

The mapping must support:

- Source field.
- Output column name.
- Extraction mode when applicable.

No separate `core_columns` configuration is required.

Internally, ExtractOSM may continue distinguishing OSM metadata, tags, calculated fields, and classifications because they require different retrieval logic.

### 5.3 OSM classification

Preserve the existing `OSMHandler` classification behavior.

In particular:

- `osm_category` retains its current meaning and generation logic.
- `sub_category` retains its current meaning and generation logic.
- OSM filters retain their existing semantics.
- Alternate-name handling is preserved.

This refactor changes column declarations and output naming, not geographic classification.

### 5.4 Extraction modes

Retain all four existing modes until their downstream semantics are fully documented.

| Existing mode | Extraction meaning | Migration |
|---|---|---|
| `value` | Convert an OSM value to a number | Preserve |
| `asis` | Preserve the OSM text value | Preserve |
| `presence` | 1 if the tag exists, otherwise 0 | Preserve |
| `score` | Same initial presence calculation, with additional downstream scoring behavior | Preserve and investigate |

Do not merge `presence` and `score` solely because their initial CSV values are identical.

Their distinct semantics must survive the migration.

### 5.5 Remove obsolete enrichment support

The reviewed `OSMData` currently contains extraction-time `EnrichmentManager` functionality.

This appears obsolete because enrichment datasets are produced later in the pipeline.

After confirming there are no active callers, remove:

- EnrichmentManager initialization in OSMData.
- Per-record enrichment application.
- Enrichment-key inclusion in base CSV headers.
- Legacy enrichment-file loading methods.

ExtractOSM will write only actual OSM-derived attributes.

## 6. Enrichment production

### 6.1 Responsibility

Enrichment producers calculate or retrieve additional attributes for base entities.

Each producer writes an independent enrichment CSV keyed by the dataset identifier.

Examples:

| Producer | Example columns |
|---|---|
| GetLatLon | `lat`, `lon` |
| GetProminence | `prominence`, related prominence attributes |
| MatchWikipedia | `article_length`, other Wikipedia attributes |
| Geyser activity enrichment | `active` |
| Fault magnitude enrichment | `length`, `magnitude` |
| TextScore | `name_score`, `category_score` |

Individual enrichment producers must not merge themselves into the final feature table.

### 6.2 TextScore — new enrichment stage

Move deterministic text scoring out of FeaturePreprocessor and into its own enrichment producer.

For each configured source column, TextScore:

1. Reads the appropriate base-data column.
2. Loads the corresponding text-weight configuration.
3. Applies the existing deterministic text matching rules.
4. Writes an enrichment CSV containing the dataset identifier and calculated score column.

Preserve the filename and output conventions:

```text
name
  → {category}_name_weights.yml
  → name_score
```

```text
category
  → {category}_category_weights.yml
  → category_score
```

The actual source column must be explicitly configured.

Missing source columns or weight files are errors.

The text-weight matching algorithm and scores must remain unchanged.

**Training and prediction will no longer calculate text weights.** They will consume the resulting numeric columns in `features.csv`.

TextScore initially consumes the base dataset. Any future need to score columns introduced by another enrichment stage should be handled through explicit LiteBuild dependencies, not hidden lookups.

## 7. EnrichFeatures

### 7.1 Responsibility

EnrichFeatures assembles the final feature table.

Inputs:

- One base features CSV.
- Zero or more enrichment CSVs.
- Enrichment declarations.
- Dataset identifier configuration.

Output:

- One validated `features.csv`.

EnrichFeatures does not know whether the source is OSM, USGS, or another provider.

### 7.2 Supported operations

Enrichment serves two purposes.

**Add columns**

Example: Wikipedia enrichment introduces `article_length`.

The column does not exist in the base file and first appears in the final features CSV.

**Complete or update existing columns**

Example: OSM nodes already have coordinates, while ways and polygons may require representative coordinates from GetLatLon.

The enrichment stage can fill missing or placeholder coordinate values according to an explicit policy.

### 7.3 Merge modes

The existing implementation supports two update behaviors:

- `safe`: Update existing values considered missing, zero, or empty.
- `overwrite`: Prefer a non-null enrichment value over the existing value.

The proposed configuration should make operations explicit.

| Mode | Meaning |
|---|---|
| `add` | Add new columns; reject collisions |
| `safe` | Fill existing missing values according to a defined missing-value policy |
| `overwrite` | Replace existing values according to an explicit overwrite policy |

`add` is proposed as a new strict operation.

`safe` and `overwrite` preserve existing capabilities, but their exact missing-value semantics must be specified.

In particular, zero must not be treated universally as missing without an explicit rule. Zero is a legitimate value for many attributes.

No merge mode should be silently guessed.

### 7.4 Consolidated enrichment configuration

Combine enrichment source declarations and column typing in one section.

Proposed example:

```yaml
enrichment:
  - file_suffix: geysers_active_enrich.csv
    mode: add
    columns:
      active: numeric

  - file_suffix: geysers_latitude_enrich.csv
    mode: safe
    columns:
      lat: numeric
      lon: numeric

  - file_suffix: geysers_wikipedia_enrich.csv
    mode: add
    columns:
      article_length: numeric

  - file_suffix: geysers_name_score_enrich.csv
    mode: add
    columns:
      name_score: numeric
```

This associates the following properties in one location:

- Enrichment filename.
- Merge operation.
- Column names.
- Column types.

The existing standalone `features` section is eliminated after its extraction and scoring declarations have been migrated.

### 7.5 Type declarations

Initially support:

| Type | Meaning |
|---|---|
| `numeric` | Validate and interpret as numeric |
| `text` | Preserve as text |

Missing values remain distinct from invalid values.

Invalid numeric data must not silently become zero.

Type declarations belong to the enrichment columns they describe.

### 7.6 Validation and output

EnrichFeatures must validate:

- Base identifier column exists.
- Join identifiers are valid.
- Enrichment files exist unless explicitly optional under a defined policy.
- Declared columns exist in their source files.
- Duplicate identifiers are rejected where one-to-one joins are required.
- Duplicate column producers are rejected unless an explicit update contract allows them.
- Numeric/text typing is valid.
- Merge operations are recognized and applicable.
- The final output schema contains the expected columns.

Retain atomic output writing so failed merges do not publish partial results.

Remove silent skipping of incomplete enrichment declarations.

Production builds should not silently omit required enrichment data.

## 8. Model preprocessing and prediction

The final `features.csv` becomes the common input to training and prediction.

FeaturePreprocessor remains responsible for model-oriented transformations:

- One-hot encoding.
- Feature interactions.
- Derived numeric features.
- Missing-value handling.
- Conditional adjustments.
- Feature pruning.
- Outlier clipping.
- Scaling.
- Coverage diagnostics.

Remove text-weight generation from this stage.

Retain the recently implemented strict missing-column checks and explicit parameter requirements.

The model must not infer column names or manufacture missing feature values.

Required WLM feature columns must exist after preprocessing.

The WLM scoring mathematics remains unchanged.

## 9. Configuration migration — master inventory

This section is the authoritative list of YAML changes.

### 9.1 Features YAML

Applies to:

- `peaks_features.yml`
- `placenames_features.yml`
- `geology_features.yml`
- `geysers_features.yml`
- `fault_features.yml`

| Current setting | Proposed setting | Action |
|---|---|---|
| `config_type: Features` | Unchanged | Keep |
| `id_column` | Unchanged | Keep; source-specific |
| `require_name` | Unchanged | Keep for applicable OSM producers |
| `osm_filter` | Unchanged | Keep for OSM categories; not mandatory for external sources |
| `debug_ids` | Unchanged | Keep if still supported |
| `features` entries sourced from OSM | `extract_osm` | Move, retaining mode semantics |
| `features` entries sourced from enrichment | `enrichment[].columns` | Move, adding type |
| `features` entries for text scores | TextScore enrichment declaration | Move |
| `features` placeholder declarations | None | Remove |
| `enrichment[].file_suffix` | Unchanged | Keep |
| `enrichment[].columns` list | Typed column mapping | Change |
| `enrichment[].mode` | Explicit merge operation | Define and require where applicable |
| `style` | Unchanged | Keep if actively consumed |
| New `extract_osm` | Source/output/mode mapping | Add for OSM-backed categories |

The existing `features` list must not simply be deleted. Every entry must first be assigned to its proper producer.

### 9.2 Model YAML

Applies to each `{category}_model.yml`.

| Current setting | Proposed action |
|---|---|
| `id_column` | Keep explicitly configured |
| `name_column` | Keep explicitly configured; migrate `item_name` to `name` where appropriate |
| `text_weight_columns` | Remove from model preprocessing configuration |
| `score_key` | Keep explicit |
| `output_columns` | Update to match the new final CSV schema |
| `WeightedLinearModel.features` | Preserve intended coefficients and feature names |
| `ignore_columns` | Remove obsolete placeholders; validate against actual columns |
| `fillna` | Review defaults made obsolete by removing placeholders |
| `feature_interactions` | Preserve, validate dependencies |
| `derived_features` | Preserve, validate dependencies |
| `one_hot_columns` | Preserve |
| `conditional_adjustment` | Preserve |
| `clip_outliers` | Preserve |
| `scaler` | Preserve |

**Important:** Removing text-weight generation from prediction must not remove `name_score` or `category_score` from WLM feature weighting when they remain legitimate predictors.

Those columns will now arrive through EnrichFeatures.

### 9.3 Text-weight configurations

Affected file patterns:

- `{category}_name_weights.yml`
- `{category}_category_weights.yml`
- Other `{category}_{source_column}_weights.yml` files.

Migration rules:

- Preserve matching rules and numerical weights.
- Preserve deterministic filename lookup.
- Preserve generated score-column naming.
- Move configuration ownership to TextScore.
- Update source-column references as part of the `item_name` → `name` migration.
- Verify output equivalence before accepting the new stage.

Do not introduce a separate configurable filename mapping.

### 9.4 LiteBuild workflow YAML

File: `BUILD_ranking.yml`

| Workflow area | Required migration |
|---|---|
| Source acquisition | Support external base datasets with verification markers |
| `ExtractOSM` | Use revised extraction contract |
| `GetLatLon` | Preserve existing coordinate production |
| `GetProminence` | Preserve existing producer |
| `CacheWikipedia` | Verify name-column dependencies |
| `MatchWikipedia` | Preserve matching implementation |
| New `TextScore` | Produce text-score enrichment CSVs |
| `EnrichFeatures` | Consume consolidated enrichment configuration |
| `TrainModel` | Stop recalculating text weights |
| `PredictScores` | Stop recalculating text weights |
| `GeoTiers` | Verify metadata/column references |
| `UpdateDB` | Preserve source-specific identifier mappings |

Every step must declare the configuration and artifact inputs needed for LiteBuild to detect changes.

The new TextScore step must be an explicit dependency of final feature assembly.

Do not add the two-pass spatial enrichment workflow during this refactor.

### 9.5 Features schema

File: `classification_schema.py` (currently defines `FEATURES_CONFIG_SCHEMA`).

Required changes:

- Add `extract_osm` schema.
- Preserve OSM-specific extraction modes.
- Extend `enrichment` to declare types and merge operations.
- Remove the old `features` section after migration.
- Allow externally sourced categories without OSM-only settings.
- Preserve required `id_column`.
- Add validation for duplicate output names and incompatible mappings.
- Standardize the schema name and remove the obsolete `CLASSIFICATION_SCHEMA` alias once consumers are migrated.

The generic YAML loader can remain unchanged unless new validation requirements expose a specific limitation.

### 9.6 Tier configurations

Files: `{category}_tiers.yml`.

Verify:

- Identifier column.
- Name/metadata column references.
- Latitude/longitude columns.
- Score column.
- Any legacy `item_name` references.

Changes should be limited to actual schema migrations.

### 9.7 Other configuration files

Review for dependencies, but do not change without cause:

- OSM substitutions and ignored-tag configurations.
- Wikipedia preprocessing and validation YAML.
- Prominence matching configuration.
- Database update configuration.
- Tier separation configuration.
- Training targets configuration.

These are not automatically part of the migration merely because they participate in the workflow.

## 10. Category migration ledger

Each category must have a complete column-provenance inventory before implementation.

| Category | Source | ID | Extraction migration | Enrichment migration | Model migration |
|---|---|---|---|---|---|
| Peaks | OSM | `osm_id` | Pending | Pending | Pending |
| Placenames | OSM | `osm_id` | Pending | Pending | Pending |
| Geology | OSM | `osm_id` | Pending | Pending | Pending |
| Geysers | OSM | `osm_id` | Pending | Pending | Pending |
| Faults | USGS | `fault_id` | Not applicable to primary USGS source | Pending | Pending |

### 10.1 Geysers — initial column migration example

Based on the reviewed configuration:

| Current `features` entry | Producer | Proposed destination |
|---|---|---|
| `geyser:height` | ExtractOSM | `extract_osm` |
| `tag_count` | ExtractOSM | `extract_osm` |
| `active` | Geyser activity enrichment | `enrichment` |
| `wikipedia` | ExtractOSM | `extract_osm` |
| `tourism` | ExtractOSM | `extract_osm`, preserve `presence` |
| `article_length` | Wikipedia enrichment | `enrichment` |
| `name_score` | TextScore | TextScore enrichment |
| `wikidata` | ExtractOSM | `extract_osm` |

This example is only the starting ledger. Actual migration should verify other fields supplied by each enrichment source.

### 10.2 Faults

The fault category originates from a USGS dataset.

Its base file uses `fault_id`.

It must not be required to declare or execute OSM extraction merely to participate in the shared enrichment and scoring pipeline.

Source verification should produce a marker rather than touch or fabricate the externally generated base CSV.

## 11. Python implementation migration inventory

| Module | Required work |
|---|---|
| `ExtractOSM/osm_data.py` | Replace hardcoded output schema; read extraction declarations; remove obsolete enrichment machinery |
| `ExtractOSM/extract_osm.py` | Adapt extraction orchestration as needed |
| `ExtractOSM/run_extract_osm.py` | Update schema usage and source verification behavior |
| `ExtractOSM/classification_schema.py` | Implement revised Features configuration schema |
| `ExtractOSM/yaml_config.py` | Likely unchanged |
| `enrich_features.py` | Implement typed columns, explicit add/fill/update operations, stronger validation |
| `text_weight_score.py` | Preserve scoring engine; provide reusable calculation for new enrichment entry point |
| New TextScore CLI/module | Read source data and weight rules; write keyed score enrichment CSV |
| `ImportanceScore/features.py` | Remove text-weight transformation from preprocessing orchestration |
| `ImportanceScore/transformations.py` | Remove unused text-scoring dispatch; preserve other transformations |
| `ImportanceScore/predict_model.py` | Consume precomputed score columns; retain strict model contracts |
| Training entry point | Remove text-scoring execution; verify input contract |
| Model configuration schema | Remove obsolete text-weight preprocessing declarations |
| `diagnostics_tab.py` | Trace sources, enrichment, preprocessing, scoring, and output lineage |

Additional consumers of renamed columns must be identified through repository searches before each related implementation change.

## 12. Diagnostics

Diagnostics should explain the entire data flow using the configuration and available CSV headers.

It must not depend on LiteBuild workflow parsing or execute pipeline steps.

Required views include:

**Source columns**

- Source producer.
- Configured source field.
- Output CSV column.
- Extraction mode when applicable.
- Presence in existing base CSV.

**Enrichment columns**

- Enrichment producer/file.
- Output column.
- Declared type.
- Merge operation.
- Presence in enrichment and final features CSVs.

**Model transformations**

- Input columns.
- Derived columns.
- Column removal.
- Missing dependencies.
- WLM feature consumption.

**Outputs**

- Score column and metadata.
- Explanation columns where determinable.
- Tier input/output contracts.

Distinguish:

- Present
- Expected
- Missing
- Created
- Recalculated
- Blocked
- Output

Avoid classifying columns as missing simply because they are generated later in the pipeline.

## 13. Artifact and rebuild contract

Changes to a configuration must invalidate the appropriate downstream artifacts.

Examples:

| Changed configuration | Minimum affected work |
|---|---|
| `extract_osm` field mapping | Base CSV and dependent stages |
| `osm_filter` | Base CSV and dependent stages |
| Enrichment column/type declarations | Final features CSV and dependent model steps |
| Enrichment merge operation | Final features CSV and dependent model steps |
| Text-weight YAML | TextScore enrichment and dependent stages |
| Model coefficients | Model/prediction outputs as required |
| Tier configuration | Tier calculation and subsequent outputs |

The exact rebuild graph must follow actual LiteBuild dependency behavior.

The refactor should avoid unnecessary regeneration of expensive Wikipedia caches where the cached information remains valid.

Cached data must not be reused when its key semantics or content contract have changed.

## 14. Implementation sequence

### Step 1 — Complete the migration inventory

- Trace downstream semantics of `mode: score`.
- Inventory `features` entries for all five categories.
- Identify all consumers of old column names.
- Finalize the compact `extract_osm` YAML syntax.
- Confirm intended enrichment merge policies for existing overlapping columns.

**Deliverable:** Approved configuration migration ledger.

### Step 2 — Configuration schema

- Implement the new Features schema.
- Add cross-section semantic validation.
- Migrate category YAML declarations without changing processing yet.
- Verify that editors can load, edit, and validate the new structure.

**Deliverable:** Validated new configuration contract.

The application must not be left executing old processing code against new configuration semantics during integration testing.

### Step 3 — ExtractOSM

- Support source-to-output mappings.
- Preserve classification and extraction-mode behavior.
- Remove placeholder feature generation.
- Remove obsolete extraction-time enrichment support.
- Verify base CSV columns.

**Deliverable:** OSM base files containing only actual OSM-derived attributes.

### Step 4 — External sources

- Add verified external-source artifact handling and marker semantics.
- Preserve USGS fault data and its `fault_id`.
- Verify LiteBuild detects changes to the source CSV.

**Deliverable:** A valid external-source workflow without synthetic base data.

### Step 5 — EnrichFeatures

- Support typed enrichment declarations.
- Add strict append semantics.
- Preserve explicit fill/overwrite operations.
- Validate joins, columns, types, and output.
- Remove dependence on placeholder columns.

**Deliverable:** Correct final features CSV.

### Step 6 — TextScore

- Add the new keyed enrichment producer.
- Reuse the existing matching engine.
- Preserve rules, filenames, and score calculations.
- Add TextScore to LiteBuild and EnrichFeatures.
- Remove text-weight execution from training and prediction.

**Deliverable:** Text scores visible in enrichment and final feature artifacts.

### Step 7 — Model integration

- Verify all categories consume the revised final CSV schema.
- Remove obsolete model YAML settings.
- Verify WLM features, scores, and explanations.
- Ensure no double application of text weights.

**Deliverable:** Equivalent intended ranking behavior.

### Step 8 — Diagnostics

- Add source and enrichment provenance.
- Update transformation lineage.
- Validate against available artifacts.
- Preserve read-only behavior.

**Deliverable:** Accurate end-to-end column diagnostics.

### Step 9 — Category migration and acceptance

Run each category using the new contract.

Verify both valid configurations and deliberately introduced failures.

Compare output headers, entity counts, enrichment coverage, text scores, and ranking results.

Accept each category only after hands-on evaluation.

## 15. Acceptance criteria

The refactor is complete when:

- Base CSVs contain only data available from their source producers.
- Enrichment columns first appear in the appropriate enrichment artifacts.
- Text scores are generated once, before model prediction.
- ExtractOSM no longer creates enrichment or score placeholders.
- EnrichFeatures supports both adding and explicitly completing existing columns.
- Dataset-specific IDs work without special-case mappings.
- OSM classification and all required extraction modes behave as before.
- YAML declarations are unambiguous and validated.
- No processing module silently guesses mandatory settings.
- Configuration changes trigger correct rebuilds.
- Diagnostics shows truthful end-to-end column lineage.
- All five categories successfully produce validated scoring outputs.

## 16. Backlog — excluded from current refactor

### Two-pass spatial enrichment

**Problem:** MatchWikipedia requires valid coordinates for ways and polygons, but representative-coordinate enrichment is currently merged afterward.

**Proposed future workflow:**

```text
ExtractOSM
   ↓
GetLatLon
   ↓
EnrichFeatures (coordinates only)
   ↓
spatial_features.csv
   ↓
MatchWikipedia
   ↓
EnrichFeatures (remaining sources)
   ↓
features.csv
```

Constraints:

- Do not add enrichment logic to MatchWikipedia.
- Reuse EnrichFeatures.
- Maintain correct LiteBuild artifact dependencies.
- Do not implement as part of the current refactor.

## 17. Outstanding decisions

Before implementation, resolve:

1. Exact downstream behavior of `mode: score`. << i cant find this so we need to keep as-is
2. Final compact YAML representation of `extract_osm` field mappings and extraction modes.
3. Whether enrichment type declarations should be limited to `numeric` and `text`. << yes
4. Precise distinction among `add`, `safe`, and `overwrite`, including treatment of zero values.
5. Whether optional enrichment files are needed in production and, if so, how they are explicitly declared. 
6. Final external-source verification command and marker design.
7. Whether a TextScore enrichment file should contain one or several score columns when multiple source 
text fields are configured. << only one column is supported

These questions should be resolved in the master migration ledger rather than answered implicitly during coding.

### Model input contract — source independence

TrainModel and PredictModel operate exclusively on feature tables.

Their responsibilities are:

- Read the supplied feature CSV.
- Validate its columns against the model configuration.
- Apply model-specific preprocessing.
- Train or execute the configured model.
- Produce model artifacts, predictions, and explanations.

They must not:

- Reference OSM or USGS data structures or field conventions.
- Assume identifiers such as `osm_id` or `fault_id`.
- Assume column names such as `name`, `lat`, or `lon` unless explicitly required by configuration.
- Know which enrichment process produced a column.
- Perform extraction, external-data lookup, or enrichment joins.
- Contain category-specific logic.

### Architectural boundary

```
OSM / USGS / Other sources
          │
          ▼
  Source acquisition
          │
          ▼
  Enrichment producers
          │
          ▼
    EnrichFeatures
          │
          ▼
  Validated feature table
  ═══════════════════════════
       MODEL BOUNDARY
  ═══════════════════════════
          │
     ┌────┴────┐
     ▼         ▼
 TrainModel  PredictModel
```

The model configuration defines which columns are identifiers, predictors, targets, metadata, and outputs. 
Those roles are explicit, but their physical column names are not hardcoded.

