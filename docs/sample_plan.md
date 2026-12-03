# LiteBuild Project Pipeline Documentation
**Profile:** `uswest_geology`  
**Date:**     2026-10-19 21:21  
**Target Output:** `build/uswest.mbtiles`
---
## Overview
Extract data from OSM, gather enhancement data, Score and Rank, Update DB, Create MBTile
---
## Provenance
(Missing Provenance Detail)
* `build/uswest/markers/uswest_db.updated` — 0 B; modified 2026-10-19 15:46:39
* `build/uswest/training/geology_targets.csv` — 0 B; modified 2026-10-19 15:28:43
* `config/db_config.yml` — 188 B; modified 2026-08-31 15:47:43
* `config/geology_category_weights.yml` — 911 B; modified 2026-10-18 23:53:15
* `config/geology_enrichment.yml` — 219 B; modified 2026-10-19 00:59:03
* `config/geology_features.yml` — 739 B; modified 2026-10-15 20:22:14
* `config/geology_ignore_tags.yml` — 315 B; modified 2026-10-18 18:32:40
* `config/geology_model.yml` — 623 B; modified 2026-10-19 01:15:01
* `config/geology_name_weights.yml` — 6.2 KB; modified 2026-10-15 00:13:10
* `config/geology_omt.yml` — 2.3 KB; modified 2026-10-19 18:46:00
* `config/geology_tiers.yml` — 486 B; modified 2026-08-26 17:17:36
* `config/kirmse_peaks.yml` — 971 B; modified 2026-10-14 16:58:27
* `config/martin-cp.yml`
* `config/osm_substitutions.yml` — 522 B; modified 2025-06-16 09:41:53
* `config/tier_separation.yml` — 528 B; modified 2025-10-15 20:10:33
* `config/wiki_lookup_preprocessing.yml` — 654 B; modified 2026-09-18 20:28:51
* `config/wiki_lookup_validation.yml` — 6.0 KB; modified 2026-10-17 15:58:11
* `data/external/USWest2_DEM.tif` — 330.4 MB; modified 2026-10-01 20:33:09
* `data/external/fault_magnitude_enrich.csv` — 0 B; modified 2026-10-16 08:43:59
* `data/external/us.osm.pbf` — 11.3 GB; modified 2026-09-24 15:23:54
* `data/external/uswest_geysers_active_enrich.csv` — 26.6 KB; modified 2025-09-03 19:38:49
* `data/external/uswest_prominence-p100.csv` — 36.1 MB; modified 2026-08-31 19:45:39
---
## Workflow  
```mermaid
graph TD;
    SetExtent[SetExtent]:::root;
    AppendOSM[AppendOSM]:::process;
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
    SetExtent --> AppendOSM;
    AppendOSM --> ValidateElevation;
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
## Detailed Steps
### SetExtent
> Cut a raw OSM file to the extent for our widest features
**Inputs:**
* `data/external/us.osm.pbf`
**Output:** `data/external/uswest.osm.pbf`
**Command:**
```bash
osmium extract --overwrite --bbox -128,21.5,-87.5,52 --progress data/external/us.osm.pbf -o data/external/uswest.osm.pbf
```
---
### AppendOSM
> Append mode load of OSM data into PostgreSQL 'gis' database
**Inputs:**
* `data/external/uswest.osm.pbf`
* `config/geology_features.yml`
* `config/osm_substitutions.yml`
**Output:** `build/uswest/markers/uswest_osm_load.updated`
**Command:**
```bash
echo "DUMMY osm2pgsql --slim -O flex -S openstreetmap-carto-flex.lua -d gis data/external/uswest.osm.pbf --append" echo "touch build/uswest/markers/uswest_osm_load.updated"
```
---
### ValidateElevation
> Validate OSM peak elevations against DEM
**Inputs:**
* `data/external/USWest2_DEM.tif`
**Output:** `build/uswest/interim/validate_elevation.updated`
**Command:**
```bash
validate-elevation --database 'host=localhost port=5432 dbname=gis user=mike' --dem data/external/USWest2_DEM.tif --marker-file build/uswest/interim/validate_elevation.updated --diagnostics build/uswest/interim/elevation_diagnostics.csv --batch-size 1000
```
---
### ExtractFeatures
> Extract category features from the authoritative PostGIS view into the base feature CSV.
**Inputs:**
* `config/geology_omt.yml`
* `config/geology_ignore_tags.yml`
**Output:** `build/uswest/interim/uswest_geology_base_features.csv`
**Command:**
```bash
extract-features --config config/geology_omt.yml --bbox=-128,21.5,-87.5,52 --database 'host=localhost port=5432 dbname=gis user=mike' --tag-count-config config/geology_ignore_tags.yml --count-tags --output build/uswest/interim/uswest_geology_base_features.csv
```
---
### NameScore
> Calculate configured text weights from feature names.
**Inputs:**
* `build/uswest/interim/uswest_geology_base_features.csv`
* `config/geology_name_weights.yml`
**Output:** `data/external/uswest_geology_name_score_enrich.csv`
**Command:**
```bash
text-score --input build/uswest/interim/uswest_geology_base_features.csv --weights config/geology_name_weights.yml --id-column osm_id --output data/external/uswest_geology_name_score_enrich.csv --verbose
```
---
### CategoryScore
> Calculate configured text weights from feature categories.
**Inputs:**
* `build/uswest/interim/uswest_geology_base_features.csv`
* `config/geology_category_weights.yml`
**Output:** `data/external/uswest_geology_category_score_enrich.csv`
**Command:**
```bash
text-score --input build/uswest/interim/uswest_geology_base_features.csv --weights config/geology_category_weights.yml --id-column osm_id --output data/external/uswest_geology_category_score_enrich.csv --verbose
```
---
### SpatialMatchProminence
> Spatially match Kirmse prominence records to extracted peak features and write a prominence enrichment CSV.
**Inputs:**
* `build/uswest/interim/uswest_geology_base_features.csv`
* `data/external/uswest_prominence-p100.csv`
* `config/kirmse_peaks.yml`
**Output:** `data/external/uswest_geology_prominence_enrich.csv`
**Command:**
```bash
spatial-match build/uswest/interim/uswest_geology_base_features.csv data/external/uswest_prominence-p100.csv USWEST --output data/external/uswest_geology_prominence_enrich.csv --config config/kirmse_peaks.yml --touch-only --verbose
```
---
### CacheWikipedia
> Fetch and incrementally update the  Wikipedia/Wikidata cache for the feature names used by this profile.
**Inputs:**
* `build/uswest/interim/uswest_geology_base_features.csv`
* `config/wiki_lookup_preprocessing.yml`
**Output:** `build/uswest/interim/uswest_geology_wikipedia_cache.updated`
**Command:**
```bash
cache-wikipedia --input build/uswest/interim/uswest_geology_base_features.csv --cache-file data/databases/US_wikipedia.sqlite --preprocessing-config config/wiki_lookup_preprocessing.yml --project 'OSM Rank Pipeline' --name-col name --category-col subclass --email corb@aol.com --marker-file build/uswest/interim/uswest_geology_wikipedia_cache.updated
```
---
### GetWikiCategories
> Expand the shared Wikidata class cache with labels and recursive  parent relationships needed for entity validation.
**Inputs:**
* `build/uswest/interim/uswest_geology_wikipedia_cache.updated`
**Output:** `build/uswest/interim/uswest_geology_wiki_categories.updated`
**Command:**
```bash
wiki-categories --metadata-cache 'data/databases/US_wikipedia.sqlite' --category-cache 'data/databases/wiki_categories.json' --project 'OSM Rank Pipeline' --email corb@aol.com --verbose --marker-file build/uswest/interim/uswest_geology_wiki_categories.updated
```
---
### MatchWikipedia
> Lookup cached Wikipedia/Wikidata entities by category and location, producing trusted enrichment.
**Inputs:**
* `build/uswest/interim/uswest_geology_base_features.csv`
* `build/uswest/interim/uswest_geology_wikipedia_cache.updated`
* `build/uswest/interim/uswest_geology_wiki_categories.updated`
* `config/wiki_lookup_validation.yml`
* `config/wiki_lookup_preprocessing.yml`
**Output:** `data/external/uswest_geology_wikipedia_enrich.csv`
**Command:**
```bash
match-wikipedia --category geology --input build/uswest/interim/uswest_geology_base_features.csv --cache-file "data/databases/US_wikipedia.sqlite" --category-cache "data/databases/wiki_categories.json" --validation-config config/wiki_lookup_validation.yml --preprocessing-config config/wiki_lookup_preprocessing.yml --output data/external/uswest_geology_wikipedia_enrich.csv --diagnostics data/external/uswest_geology_wikipedia_diagnostics.csv --id osm_id --verbose
```
---
### EnrichFeatures
> enrich features
**Inputs:**
* `build/uswest/interim/uswest_geology_base_features.csv`
* `config/geology_enrichment.yml`
* `data/external/uswest_geology_wikipedia_enrich.csv`
* `data/external/uswest_geology_prominence_enrich.csv`
* `data/external/uswest_geology_name_score_enrich.csv`
* `data/external/uswest_geology_category_score_enrich.csv`
* `data/external/uswest_geysers_active_enrich.csv`
* `data/external/fault_magnitude_enrich.csv`
**Output:** `build/uswest/interim/uswest_geology_features.csv`
**Command:**
```bash
enrich-features --input build/uswest/interim/uswest_geology_base_features.csv --config config/geology_enrichment.yml --output build/uswest/interim/uswest_geology_features.csv --verbose --enrichment wikipedia=data/external/uswest_geology_wikipedia_enrich.csv --enrichment prominence=data/external/uswest_geology_prominence_enrich.csv --enrichment name_score=data/external/uswest_geology_name_score_enrich.csv --enrichment category_score=data/external/uswest_geology_category_score_enrich.csv --enrichment active=data/external/uswest_geysers_active_enrich.csv --enrichment magnitude=data/external/fault_magnitude_enrich.csv
```
---
### TrainModel
> Train the category-specific ImportanceScore model from enriched features and configured scoring targets.
**Inputs:**
* `build/uswest/interim/uswest_geology_features.csv`
* `build/uswest/training/geology_targets.csv`
* `config/geology_model.yml`
* `config/geology_features.yml`
**Output:** `models/geology_model.joblib`
**Command:**
```bash
importance-train --features build/uswest/interim/uswest_geology_features.csv --targets build/uswest/training/geology_targets.csv --config config/geology_model.yml --wlm-config config/geology_features.yml --category geology --output models/geology_model.joblib --verbose
```
---
### PredictScores
> Apply the trained ImportanceScore model to enriched features and write a score for each OSM feature.
**Inputs:**
* `models/geology_model.joblib`
* `build/uswest/interim/uswest_geology_features.csv`
* `config/geology_model.yml`
* `config/geology_features.yml`
* `config/geology_category_weights.yml`
**Output:** `build/uswest/interim/uswest_geology_score.csv`
**Command:**
```bash
importance-predict --model models/geology_model.joblib --features build/uswest/interim/uswest_geology_features.csv --config config/geology_model.yml --output build/uswest/interim/uswest_geology_score.csv --category geology --explain --verbose
```
---
### GeoTiers
> Convert model scores into map ranks while enforcing the configured spatial separation between features at each tier.
**Inputs:**
* `build/uswest/interim/uswest_geology_score.csv`
* `config/geology_tiers.yml`
* `config/tier_separation.yml`
**Output:** `build/uswest/interim/uswest_geology_tiers.csv`
**Command:**
```bash
geotier --input build/uswest/interim/uswest_geology_score.csv --category-config config/geology_tiers.yml --separation-config config/tier_separation.yml --output build/uswest/interim/uswest_geology_tiers.csv --verbose
```
---
### UpdateDB
> Apply the final tiers to the GIS database and update the category and segment markers after a successful database update.
**Inputs:**
* `build/uswest/interim/uswest_geology_tiers.csv`
* `config/db_config.yml`
**Output:** `build/uswest/markers/uswest_geology_rank.updated`
**Command:**
```bash
update-column --target-column rank --target-key osm_id --target-tables planet_osm_point --target-tables planet_osm_line --target-tables planet_osm_polygon --input-csv build/uswest/interim/uswest_geology_tiers.csv --db-config config/db_config.yml --marker-file build/uswest/markers/uswest_geology_rank.updated --marker-file build/uswest/markers/uswest_db.updated --verbose
```
---
### CreateMBTile
> Generate the segment MBTiles archive from the configured Martin vector sources.
**Inputs:**
* `config/martin-cp.yml`
* `build/uswest/markers/uswest_db.updated`
**Output:** `build/uswest.mbtiles`
**Command:**
```bash
martin-cp --min-zoom 5 --max-zoom 11 --bbox -128,21.5,-87.5,52 --source omt_peaks,omt_geology,omt_ocean,omt_faults,omt_paleo,omt_river_lz,omt_placenames,omt_viewpoint,omt_geysers --config config/martin-cp.yml --output-file build/uswest.mbtiles
```
---