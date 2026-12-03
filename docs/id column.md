# GeoSuite — Source-Qualified Feature Identity and Database Updates

## 1. Overview

GeoSuite collects geographic features from multiple datasets, enriches and ranks them, and updates PostgreSQL/PostGIS databases 
used for map production.

Each feature needs an unambiguous identity that can be preserved throughout processing and used to update the correct database 
record.


This architecture uses a **source-qualified feature ID** that identifies both the feature collection and its native 
record identifier.

Feature IDs are generated and stored in PostgreSQL following source-data imports. A dedicated LiteBuild step maintains these 
IDs whenever source tables are created or updated.

Extraction reads the stored feature ID, ranking preserves it, and a new UpdateDB implementation uses it to update the 
designated database record.

The architecture has four principal components:

1. **Source registry:** Declarative source-prefix-to-database mapping.
2. **PopulateFeatureIDs:** A new Database maintenance operation that creates and populates feature IDs.
3. **Extract and Rank:** Existing feature-processing pipeline, passing feature IDs unchanged.
4. **UpdateDB:** A new bulk updater with exact database routing and unmatched-record reporting.

The system separates identity, database routing, and attribute updates.

## 2. Objectives

The design should:

- Provide a consistent identifier for geographic features from multiple datasets.
- Preserve native identifiers, including positive, negative, and textual values.
- Support OSM, USGS, Smithsonian, and additional sources through configuration.
- Use a one-to-one mapping between source prefixes and database tables.
- Generate feature IDs once in PostgreSQL rather than generating them during extraction or ranking.
- Integrate feature-ID population into the LiteBuild dependency graph.
- Support full database rebuilds and incremental source-data updates.
- Minimize changes to the existing extraction, enrichment, scoring, and ranking pipelines.
- Support arbitrary configurable CSV input and PostgreSQL destination columns.
- Report unmatched features without failing otherwise valid updates.
- Use efficient bulk database operations, transactional writes, and fail-fast diagnostics.

## 3. Source-Qualified Feature Identity

### 3.1 Format

Every feature ID has the form:

`SOURCE:NATIVE_ID`

Examples:

| Feature ID         | Source dataset        | Native ID   |
|--------------------|-----------------------|-------------|
| `OSM_PT:1234`      | OSM points            | `1234`      |
| `OSM_LINE:124`     | OSM lines             | `124`       |
| `OSM_POLY:-123`    | OSM polygons          | `-123`      |
| `USGS_FLT:1234`    | USGS faults           | `1234`      |
| `USGS_GYSR:1234`   | USGS geysers          | `1234`      |
| `USGS_VOLC:1234`   | USGS volcanoes        | `1234`      |
| `SMTH_VSG:1234`    | Smithsonian volcanoes | `1234`      |
| `USGS_FLT:ABC_123` | USGS faults           | `ABC_123`   |

### 3.2 Identity rules

- Each prefix identifies exactly one source dataset or database feature collection.
- The separator is `:`.
- Source prefixes may not contain `:`.
- Parsing splits on the first colon only.
- Native identifiers preserve their original sign, spelling, case, and textual representation.
- Native identifiers may themselves contain colons.
- Neither component may be empty.
- No value conversion, sign reconciliation, fuzzy matching, or inferred equivalence occurs.
- Feature IDs must uniquely identify records within their designated database table.

### 3.3 Identity stability

A feature ID identifies a record in a source dataset, not permanently the real-world geographic feature it represents.

Source identifiers may change when datasets are edited, restructured, or reimported.

For example, an OSM object representing Mount Rainier could be replaced with a different OSM object, producing a 
different feature ID without changing the mountain itself.

The guarantees are:

**Within a pipeline run:** Feature identity is preserved exactly.

**Across pipeline runs:** Feature identity remains consistent while the underlying source retains the same native identifier.


## 4. Source Registry

### 4.1 Purpose

The dedicated configuration file `config/feature_sources.yml` is the authoritative mapping between feature ID prefixes and 
PostgreSQL source tables.

Example:

```yaml
SOURCES:
  OSM_PT:
    table: public.planet_osm_point
    key: osm_id

  OSM_LINE:
    table: public.planet_osm_line
    key: osm_id

  OSM_POLY:
    table: public.planet_osm_polygon
    key: osm_id

  USGS_FLT:
    table: public.fault_segments
    key: ogc_fid

  USGS_GYSR:
    table: public.usgs_geysers
    key: ogc_fid

  USGS_VOLC:
    table: public.usgs_volcanoes
    key: ogc_fid

  SMTH_VSG:
    table: public.smithsonian_volcanoes
    key: ogc_fid
```

The unverified table names are illustrative and will be replaced with actual imported table names.

### 4.2 Mapping rules

Each source prefix maps to:

- Exactly one PostgreSQL table.
- Exactly one native identifier column.

A source prefix must never map to multiple tables.

The registry is independent of the database attribute columns being updated.

A source can be added by registering its prefix, table, and native key without changing the common feature-ID and update algorithms.

### 4.3 Database schema independence

The pipeline is table-driven rather than tied to particular OSM or external-data table names.

Today, the OSM sources use `planet_osm_*` tables.

If a future OpenMapTiles implementation uses thematic tables such as `osm_poi_point` or `osm_water_polygon`, the source 
registry and corresponding extraction configuration can be updated.

Each prefix still identifies one table. Where a previous collection is split into distinct collections, new prefixes are 
introduced as required.

The native source IDs are not renumbered as part of this routing change.

## 5. Feature-ID Storage in PostgreSQL

### 5.1 Database column

Each registered source table contains:

```sql
feature_id text
```

The column contains the complete source-qualified identifier.

For example, in `planet_osm_polygon`:

| osm_id   | feature_id      |
|---------:|-----------------|
|     -123 | `OSM_POLY:-123` |
|      456 | `OSM_POLY:456`  |

For a USGS table:

| ogc_fid   | feature_id     |
|----------:|----------------|
|       123 | `USGS_FLT:123` |
|       456 | `USGS_FLT:456` |

`feature_id` is an ordinary PostgreSQL text column, not a generated column.

The native ID column remains in the database for imports, indexing, and database updates.

Only the source-qualified feature ID is carried through the ranking pipeline.

### 5.2 Why an ordinary column

A regular column is preferred over a PostgreSQL stored generated column because:

- LiteBuild already orchestrates source-data imports and their dependencies.
- Bulk imports do not need to calculate generated values on each inserted record.
- Ordinary text columns are straightforward to export, copy, inspect, and maintain.
- No dependency on osm2pgsql compatibility with generated-column definitions is introduced.
- Source-prefix changes can be applied through the maintenance operation without redefining a generated-column expression.

The tradeoff is that feature IDs must be maintained explicitly after source-data changes.

LiteBuild owns that maintenance requirement.

## 6. PopulateFeatureIDs

### 6.1 Purpose

Introduce a new standalone database-maintenance utility:

`populate-feature-ids`

It creates and synchronizes `feature_id` columns for the datasets defined in the source registry.

The operation is invoked by LiteBuild after source-data import steps and before feature extraction.

### 6.2 Inputs

The utility accepts:

- Source registry path.
- Database connection configuration.
- Optional selection of source prefixes to process.
- Logging and dry-run options.
- Optional LiteBuild success marker.

The registry supplies the database table, native key column, and source prefix.

No source-specific SQL is hardcoded into the utility.

### 6.3 Column creation

For each selected source table, ensure the `feature_id` column exists.

Illustrative SQL:

```sql
ALTER TABLE public.planet_osm_polygon
ADD COLUMN IF NOT EXISTS feature_id text;
```

A pre-existing column must have a compatible text type. An incompatible schema is a structural error.

### 6.4 Feature-ID population

Each row receives:

`PREFIX + ':' + NATIVE_ID`

For example:

```sql
UPDATE public.planet_osm_polygon
SET feature_id = 'OSM_POLY:' || osm_id::text
WHERE feature_id IS DISTINCT FROM
      'OSM_POLY:' || osm_id::text;
```

The operation must:

- Preserve signed and textual native IDs.
- Populate missing IDs.
- Correct stale or inconsistent IDs.
- Avoid rewriting rows whose IDs are already correct.
- Reject null or otherwise invalid native identifiers.
- Use the prefix and native key defined in the registry.

The comparison is deliberately `IS DISTINCT FROM`, rather than only `IS NULL`, because incremental source updates or 
mapping changes may leave existing non-null IDs incorrect.

### 6.5 Idempotency

PopulateFeatureIDs is idempotent.

Running it repeatedly without source-data or registry changes produces no database row rewrites.

The operation may still scan source tables to identify inconsistencies, but it does not create unnecessary dead tuples when 
values already match.

### 6.6 Full rebuild behavior

In a full rebuild, osm2pgsql or another importer recreates its destination tables.

PopulateFeatureIDs subsequently:

1. Verifies required source tables and native key columns.
2. Adds the `feature_id` column.
3. Populates IDs for the imported rows.
4. Validates completion.
5. Reports per-table statistics.

A newly created table has no populated feature IDs, so the initial synchronization necessarily updates its rows.

That cost belongs to source-data preparation, rather than being repeated during each ranking operation.

### 6.7 Incremental update behavior

When osm2pgsql runs in append mode, or another importer modifies existing tables, PopulateFeatureIDs runs after the source-data update.

It synchronizes missing or stale feature IDs, including cases where native identifiers have changed.

The operation uses the same SQL logic as a full rebuild and therefore does not depend on assumptions about whether the importer inserts, updates, or replaces individual rows.

A full-table scan may still occur during incremental synchronization.

If profiling later identifies this as an important bottleneck, targeted processing or indexing can be considered without changing the identity model.

### 6.8 Validation

For each source table, the utility validates:

- Table exists.
- Native key column exists.
- `feature_id` is a compatible text column.
- Native IDs are non-null and nonempty.
- Native IDs are unique within the source table.
- Populated feature IDs match their expected source-qualified values.

A structural or synchronization error causes a nonzero exit status.

No success marker is created for a failed operation.

### 6.9 Transactions and diagnostics

The utility performs database changes transactionally.

On success, it commits and writes the success marker.

On failure, it rolls back the changes made by that invocation and reports an actionable error.

The utility reports, by source:

| Statistic  | Meaning                         |
|------------|---------------------------------|
| Total rows | Records examined                |
| Populated  | Previously missing feature IDs  |
| Corrected  | Existing incorrect feature IDs  |
| Unchanged  | Already-correct feature IDs     |
| Invalid    | Records with invalid native IDs |

Routine completion uses concise INFO logging, with detailed diagnostics available through DEBUG.

## 7. LiteBuild Integration

### 7.1 Dependency graph

Feature-ID population becomes an explicit dependency between source-data imports and feature extraction.

The conceptual pipeline is:

```text
LoadOSM / ImportUSGS / ImportSmithsonian
                  |
                  v
          PopulateFeatureIDs
                  |
                  v
        Build / Refresh Views
                  |
                  v
           ExtractFeatures
                  |
                  v
       Enrich / Score / GeoTiers
                  |
                  v
               UpdateDB
```

The actual LiteBuild implementation may use individual population steps per source group or a grouped invocation, depending on the existing build graph.

### 7.2 Dependency correctness

Feature-ID population must rerun when:

- A registered source table is recreated.
- An incremental source-data import modifies relevant records.
- The source-prefix mapping changes.
- The native identifier mapping changes.
- The population implementation changes.

LiteBuild must not treat a success marker from a previous database generation as proof that a newly recreated table contains feature IDs.

The source registry is an explicit dependency of the population operation.

### 7.3 No unnecessary regeneration

Changes to ranking coefficients, tiers, enrichment rules, or map styling do not require repopulating feature IDs.

PopulateFeatureIDs is a source-data preparation step, not a ranking step.

This supports quick iteration without rerunning expensive foundational processing.

## 8. Extraction and Ranking

### 8.1 Extraction

The existing ExtractFeatures implementation remains unchanged.

It reads source-qualified feature IDs from the published PostgreSQL view.

For Phase 1, the exported column remains named `osm_id` for compatibility with existing downstream configurations.

The VectorLayers configuration maps its existing `osm_id` output field to the database's `feature_id` value.

For example:

```yaml
fields:
  - name: osm_id
    value:
      column: feature_id
```

The corresponding published view must preserve the source-qualified value correctly across all configured source branches.

ExtractFeatures does not construct, normalize, or reconcile IDs.

### 8.2 Ranking pipeline

The existing downstream stages continue to use the `osm_id` column.

The column's contents are now source-qualified feature IDs rather than unqualified native OSM IDs.

All intermediate processing treats those values as opaque strings.

No additional native ID or source-prefix column is carried through ranking.

The ranking algorithms, scoring models, enrichment rules, and tier calculations remain unchanged, subject to verifying 
that no intermediate operation assumes numeric IDs.

### 8.3 Optional map attribute

The source-qualified feature ID is available as an ordinary optional MapLibre/Martin vector-tile attribute.

The VectorLayers configuration can include `osm_id` in `martin.output_fields` for debugging:

```yaml
martin:
  output_fields:
    - name
    - class
    - rank
    - subclass
    - osm_id
```

The ID is not required as an internal numeric MVT feature identifier.

It may be used for feature inspection or temporary debug labels.

## 9. UpdateDB — Greenfield Replacement

### 9.1 Purpose

UpdateDB transfers a selected CSV column to a selected PostgreSQL column, locating each record by its source-qualified feature ID.

It is independent of whether the source table contains OSM, USGS, Smithsonian, or other data.

### 9.2 Inputs

The new command accepts:

- Input CSV path.
- Database connection configuration.
- Source registry path.
- Input identifier column.
- Input value column.
- Destination database value column.
- Optional unmatched-feature diagnostics path.
- Optional success markers.
- Dry-run and logging controls.

The identifier column is configurable.

During Phase 1, its normal value is `osm_id`.

The updater interprets its contents as complete feature IDs regardless of the column's name.

The input and destination value columns are also independently configurable.

### 9.3 Routing and matching

For each feature ID, UpdateDB:

1. Splits the identifier at the first colon.
2. Resolves the prefix through the source registry.
3. Selects the one designated database table and native key column.
4. Matches the native identifier using exact equality.

For example:

`OSM_POLY:-123`

matches:

`public.planet_osm_polygon.osm_id = -123`

There is no fallback to alternative tables, absolute-value matching, fuzzy matching, or source inference.

Unknown or unconfigured source prefixes are errors.

### 9.4 Bulk updates

The updater uses PostgreSQL temporary staging tables populated through `COPY`.

It groups inputs by their configured destination and updates each table using its native key index.

Only rows whose destination value differs from the requested value are rewritten.

An unchanged value counts as a successful match.

The implementation avoids individual per-row SQL updates and eliminates the previous separate database-wide validation pass.

### 9.5 Unmatched records

Missing database records are normal diagnostic results.

They are counted and reported, but do not prevent valid updates from committing.

The operation reports:

- Input records.
- Matched records.
- Changed records.
- Already-correct records.
- Unmatched records.

An optional CSV contains every unmatched feature ID and its requested value.

### 9.6 Structural failures

Malformed IDs, duplicate input identities, invalid registry mappings, duplicate destination native keys, missing database 
tables or columns, incompatible values, and database failures are fatal.

On structural failure, all changes in the invocation are rolled back.

### 9.7 Transaction and marker behavior

All destination updates occur in one database transaction.

On success, the transaction commits and success markers are created.

On failure, the transaction rolls back and no success marker is created.

Repeated execution with identical input produces identical database values without unnecessary rewrites.

### 9.8 Dry run

Dry-run mode reports expected matches, updates, unchanged values, and misses without committing database changes.

It must be a meaningful validation run rather than merely printing SQL.

## 10. Performance Expectations

The previous geology UpdateDB run processed approximately 57 records per second.

Most of the time was spent validating IDs against multiple OSM tables before updating them.

The redesigned UpdateDB removes this redundant matching pass and uses exact indexed routing.

PopulateFeatureIDs has a different performance profile:

- Full rebuilds populate all imported records.
- Incremental updates scan for missing or stale IDs but rewrite only changed rows.
- Ranking-only rebuilds skip feature-ID synchronization.

PopulateFeatureIDs runtime must be evaluated separately from UpdateDB runtime.

## 11. Validation and Acceptance Criteria

The implementation must demonstrate:

1. Correct parsing and generation of source-qualified IDs.
2. Exact preservation of signed and textual native identifiers.
3. Exactly one destination table and key column per prefix.
4. Correct population after full source-data rebuilds.
5. Correct synchronization after incremental source updates.
6. No unnecessary rewrites when feature IDs are already correct.
7. Correct rejection of null, invalid, or duplicate native identifiers.
8. Transaction rollback and actionable diagnostics on population failure.
9. Correct LiteBuild invalidation after source-data or registry changes.
10. Unchanged extracted feature counts.
11. Correct preservation of feature IDs through enrichment and ranking.
12. No numeric-ID assumptions in the intermediate pipeline.
13. Optional availability of feature IDs as MapLibre attributes.
14. Correct UpdateDB routing and exact native-ID matching.
15. Independent configuration of input and destination value columns.
16. Complete unmatched-feature reporting.
17. Skipping unchanged database attribute values.
18. Transaction rollback on structural failures.
19. Correct success-marker behavior.
20. Materially improved UpdateDB performance.

Negative-path testing must include missing registry entries, absent source tables, invalid native IDs, duplicate keys, incorrect existing feature IDs, missing database matches, and transaction failures.

## 12. Implementation Plan

Implementation follows our incremental build, use, evaluate, and refine process.

### Step 1 — Source registry

Create `config/feature_sources.yml` and a small shared utility for loading, validating, constructing, and parsing 
source-qualified feature IDs.

Keep it independent of GeoFramework and any GUI implementation.

### Step 2 — New PopulateFeatureIDs

Implement the new standalone population utility.

Validate it against selected OSM tables and exercise repeated execution, missing IDs, stale IDs, and structural failures.

Confirm compatibility with both full-rebuild and append-update workflows.

### Step 3 — VectorLayers integration

Modify the relevant VectorLayers configurations and view-generation logic so that the existing `osm_id` view field contains 
the stored source-qualified feature ID.

Verify correct handling of multiple source branches.

Preserve the existing ExtractFeatures implementation.

### Step 4 — Ranking validation

Run the existing enrichment, scoring, and GeoTiers workflow.

Confirm feature IDs survive unchanged and outputs remain otherwise equivalent.

Do not run the old numeric-ID UpdateDB against these outputs.

### Step 5 — New UpdateDB

Implement and test the new source-qualified bulk updater.

Verify routing, transactional behavior, diagnostics, unchanged-value handling, and performance.

### Step 6 — LiteBuild integration

Integrate population, extraction, and the new updater into the LiteBuild dependency graph.

Run full-build and incremental-update tick/tock tests.

Compare database results with the previous implementation and retire obsolete ID reconciliation logic.

### Deferred Phase 2 — Column naming cleanup

After Phase 1 has passed end-to-end validation, rename the legacy internal column:

`osm_id` → `feature_id`

Update the associated  configurations and  hardcoded defaults.

This is a terminology refactor only. It must not change feature identity, matching, scoring, or update behavior.

## 13. Resolved Design Decisions

| Decision                        | Resolution                                              |
|---------------------------------|---------------------------------------------------------|
| Identity format                 | `SOURCE:NATIVE_ID`                                      |
| Prefix meaning                  | Specific dataset/database feature collection            |
| Prefix routing                  | Exactly one table and one native key column             |
| Registry                        | Dedicated `config/feature_sources.yml`                  |
| PostgreSQL storage              | Ordinary `feature_id text` column                       |
| ID generation                   | Standalone LiteBuild `PopulateFeatureIDs` step          |
| Full import                     | Add column and populate all source records              |
| Incremental import              | Synchronize missing or stale feature IDs                |
| Synchronization rule            | `IS DISTINCT FROM` expected ID                          |
| Extraction                      | Reads stored feature IDs; no ID construction            |
| Phase 1 CSV column              | Existing `osm_id`                                       |
| Intermediate pipeline           | Unchanged, subject to compatibility validation          |
| Map publication                 | Feature ID available as an optional ordinary attribute  |
| UpdateDB                        | Greenfield transactional bulk updater                   |
| Update matching                 | Exact native ID in the prefix's designated table        |
| Input/destination value columns | Independently configurable                              |
| Missing destination records     | Count and report; not fatal                             |
| Structural errors               | Fail and roll back                                      |
| Source identity persistence     | Stable during processing, not permanently guaranteed    |
| Phase 2                         | Rename `osm_id` to `feature_id` throughout the pipeline |

## 14. Architectural Principles

**Feature identity is established at the database boundary.** Source-data import is followed by a deterministic feature-ID population operation.

**One feature, one pipeline identifier.** The complete source-qualified ID is passed unchanged through extraction, ranking, and updating.

**The registry is authoritative.** Exactly one table and one native key column are associated with each source prefix.

**Pipeline stages are table-independent.** Extraction, ranking, and updating rely on declarative mappings rather than source-specific identity logic.

**Source maintenance is separate from ranking.** Expensive imports and feature-ID synchronization are not rerun for ordinary ranking changes.

**Updates are transactional and observable.** Valid matches are updated efficiently, missing records are reported, and structural failures roll back changes.

**Migrate behavior before terminology.** Phase 1 introduces the new identity system while retaining the legacy `osm_id` column name. Phase 2 renames the column after end-to-end validation.