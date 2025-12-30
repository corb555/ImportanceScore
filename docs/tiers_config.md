
# Tiers Config File

Tiering is the final and most critical step in the ranking pipeline. It converts raw, calculated importance scores into discrete, standardized ranks (Tiers) designed for map display.

The goal is to produce a dataset that allows a map to **filter by zoom level** while maintaining a consistent visual density.
*   **At Zoom 4:** Only Tier 1 items (the most important, widely separated) are shown.
*   **At Zoom 10:** Tier 1 through Tier 60 items are shown.

This system guarantees that the "most important" items always appear first, and that the map never becomes cluttered, regardless of the zoom level.

## Key Features

*   **Discrete Tiers:** Converts continuous scores (e.g., 45.2, 89.7) into simplified integer buckets (e.g., Rank 10, Rank 50) optimized for map styling rules.
*   **Normalization:** Allows different categories (e.g., Peaks vs. Lakes) with  different raw score ranges to be mapped to the same standardized Tiers.
*   **Spatial Separation Guarantee:** The system actively checks the distance between items. If two important items are too close to each other, the  less important one is "demoted" to a lower 
tier to prevent label collisions.

## How It Works

*   **Inputs:** A dataset with raw importance scores (e.g., `score_column: score`).
*   **Process:**
    1.  **Ranking:** Items are sorted by score.
    2.  **Percentile Mapping:** The configured percentiles determine which items qualify for which Tier (e.g., "Top 1% go to Tier 10").
    3.  **Spatial Conflict Resolution:** The system checks the `tier_separation.yml` rules. If an item qualifies for Tier 10 but is too close to an existing Tier 10 item, it is pushed down to the next available Tier.
*   **Output:** The dataset is updated with a final `rank` column containing the assigned Tier ID.

---

## **Tier Configuation**
The `tier_separation.yml` file defines the **spatial density** for each rank tier. It ensures that items assigned to a specific tier are spaced far enough apart to be displayed at a specific zoom 
level without clutter.

> **Note:** This file is global and hidden from the GUI because it defines the foundational grid for the entire map. It must remain consistent across all categories (peaks, lakes, towns) so that 
> zoom-level filtering works predictably.
> If a tier_id in the classification file is not present in the tier_separation file, the system will interpolate.

**For the Cartographer**:
This shared set of tiers (10, 20, 30... 120) becomes the universal language for your map styles. In Maputnik or MapLibre, you simply write rules based on these standard integers, knowing that the 
density has already been mathematically guaranteed for every zoom level.
> Note that for OpenMapTiles, the _lowest_ rank is considered the most important.  That is the default structure for this tool

### How Separation Works (The Doubling Rule)
The logic mirrors the mechanics of a web map tile pyramid: every time you zoom out one level, the available screen space shrinks by half. Therefore, the required separation distance between features
must **double** for each lower tier to maintain consistent label density.

*   **High Tiers (120):** Have very small separation distances (8 m). These items are dense and appear only when zoomed in.
*   **Low Tiers (10):** Have massive separation distances (16,000 m). These are globally significant items (like Mt. Everest) that must stand alone even when viewing a large region.

### Configuration Example

| Tier ID  | Separation (m)   | Intended Zoom Level  |
|:---------|:-----------------|:---------------------|
| **120**  | 8 m              | Zoom 12+             |
| **110**  | 16 m             | Zoom 11              |
| **100**  | 32 m             | Zoom 10              |
| **...**  | ...              | ...                  |
| **10**   | 16,000 m         | Zoom 1 (Global View) |

```yaml
tiers:
  - tier_id: 120
    separation: 8      # Visible at Zoom 12
  - tier_id: 110
    separation: 16     # Visible at Zoom 11 (Distance doubles)
  - tier_id: 100
    separation: 32     # Visible at Zoom 10 (Distance doubles)
  # ...
  - tier_id: 10
    separation: 16000  # Visible at Zoom 1
```

## Tiers Tab - Threshold Configuration

Tier cutoff thresholds are defined in **Tiers Tab**. This maps the statistical distribution of your data (percentiles) to the standardized Tier IDs.
This is the critical step where you determine which items to show at each tier (zoom)

### General Parameters
```yaml
id_column: osm_id             # Unique identifier for features
score_column: score           # The raw importance score to use for ranking
classification: percentile    # (Default) Ranks items based on their position in the distribution. Alternatively "score" can be used as a cutoff for a tier
output_tier_column: rank      # The column name for the final Tier ID
output_raw_tier_column: "raw_tier" # (Optional) Debug column showing rank before spatial demotion
default_tier_id: 120          # Tier ID for items that don't meet any minimum criteria
approximate_distance: false   # If true, uses faster but less accurate distance math
ignore_scores_below: 0.0001   # Drops items with negligible scores to speed up processing
```

### Tier Definitions
You define a list of Tiers. For each Tier, you set a **`minimum` percentile**.
*   **Percentiles:** `99` means "The top 1% of items." `50` means "The top 50% of items."
*   **Logic:** The system processes Tiers from the top down (most exclusive to least exclusive).

**Example: Ranking Peaks**
In this example, only the top 0.03% of peaks (the absolute elite) get Tier 1. The top 1% get Tier 10. 

```yaml
tiers:
  - tier_id:  1
    minimum: 99.97    
    
  - tier_id: 10
    minimum: 99     # Top 1% (Global landmarks)

  - tier_id: 30
    minimum: 90     # Top 10% (Major regional peaks)

  - tier_id: 50
    minimum: 70     # Top 30% (Significant local peaks)

  - tier_id: 80
    minimum: 40     # Top 60% (Common peaks)

  - tier_id: 100
    minimum: 20     # Top 80% (Minor bumps)
```

---
