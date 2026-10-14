# Map Label Density

A critical part of map design is deciding **which labels appear at each zoom level** and **how densely they are
displayed**. Standard labeling systems usually prevent overlapping labels, but they provide limited control over which
items are shown in the first place and how much spacing should exist between them.

This system adds that control by combining **importance scoring**, **tier assignment**, and **separation filtering** so
that the most important items are shown first and label density stays appropriate for each zoom level.

## Why the Process Has Multiple Steps

A single score is not enough to solve the full labeling problem. The system needs to answer three separate questions:

1. **How important is this item within its category?**
2. **How many items from this category should be shown at a given density?**
3. **How should each importance level be styled on the map?**

Because those are different problems, the workflow is split into three steps.

### 1. Raw Score

Each item first receives a **raw score** based on weighted attributes for its category.

This score is category-specific. A `peaks` score is not meant to be directly compared with a `placenames` score, because
each category uses different attributes and weighting logic.

For example, `peaks` might use:

```yaml
- elevation:
    coefficient: 0.005
- prominence:
    coefficient: 0.0018
- article_length:
    coefficient: 0.00004
```

A different category, such as `placenames`, might use:

```yaml
- population:
    coefficient: 0.0004
- sub_category_score:
    # e.g. City, Town, Hamlet
    coefficient: 1.00
- item_name_score:
    # Ability to promote specific low ranked sites such as Los Alamos
    coefficient: 1.00
- article_length:
    coefficient: 0.0002
```

The raw score answers:

**“How important is this item relative to others in the same category?”**

### 2. Convert Raw Score to a Tier

The raw score is then converted into a **tier** using percentile thresholds.

This is useful because score distributions differ by category. One category may have a narrow range, while another may
be much broader or more skewed. Percentile-based tiers create a stable relative ranking within each category even when
the raw scores are on very different scales.

This step also enforces **separation distance**. If an item is too close to a more important item for its assigned tier,
it is demoted until it fits the spacing allowed for that level.

The Importance Rank system uses a **fine-grained internal tier ladder**, and intermediate values may be interpolated
between configured tier levels. This allows the filtering system to make more precise density decisions than the final
map styling layer.

### 3. Store the Tier in PMTiles for GL JS Styling

The final tier is then written into the data used by GL JS. Because the generic Importance Rank system uses the term
tier while GL JS
conventionally uses rank, the ranking system writes its final tier assignment into the PMTiles rank attribute, so the
two are the same
value.
By the time the data reaches GL JS, the important decisions have already been made:

* items have been scored
* converted into tiers
* filtered by separation

GL JS then focuses on presentation: deciding **when** each category/tier becomes visible and **how** it is styled.

## Importance Rank

The **Importance Rank** system assigns a fine-grained tier to each item within its category.

The conceptual chain is:

* **raw score**
* **percentile position**
* **assigned tier**
* **enforced separation**
* **tier written to PMTiles `rank` field**

The scoring and tiering are performed separately for each category, such as:

* peaks
* placenames
* geology
* faults
* geysers
* POI
* waterfalls

The separation values are configured in YAML, but in practice they must align with the zoom-dependent label density. The
separation config is global and should generally not be modified.

> Note: lower numeric rank values are more important. For example, rank `0–9` represents the highest-priority items,
> while larger values represent lower-priority items that can be shown at denser spacing. Although this can feel
> reversed
> at first, it aligns well with standard GL JS style filtering.

## GL JS Style

GL JS uses a much smaller number of broad display styles than the internal Importance Rank system. A category might have
only 3–5 display styles, such as:

* major
* regional
* local
* minor
* micro

Each style matches a strict `rank` range, usually using a filter of this form:

```json
[
  "all",
  [
    ">=",
    "rank",
    10
  ],
  [
    "<",
    "rank",
    20
  ]
]
```

Because the GL JS styles are broader than the internal tier system, a single display style may include **multiple
internal separation levels**.

A style layer typically defines:

* a `rank` filter
* a `minzoom`
* label styling appropriate to that importance level

Spatial separation has already been enforced before rendering. GL JS does not decide spacing directly; it decides **when
** a band becomes visible and **how** it looks.

## Example

### Category: Peaks

Peaks are typically configured for **high label density**, so more styles appear at lower zoom levels.

| Style           | Rank Range | Minzoom | Separation Levels Included (m) |
|-----------------|-----------:|--------:|--------------------------------|
| `peak-major`    |        0–9 |       7 | 32000, 16000                   |
| `peak-regional` |      10–19 |       8 | 16000, 8000                    |
| `peak-local`    |      20–39 |      10 | 8000, 4000                     |
| `peak-minor`    |      40–59 |      11 | 2000, 1000                     |
| `peak-micro`    |     60–120 |      12 | 500 and below                  |

### Category: Placenames

Placenames are typically configured for **lower label density**, so they appear later or more selectively than peaks.

| Style                | Rank Range | Minzoom | Separation Levels Included (m) |
|----------------------|-----------:|--------:|--------------------------------|
| `placename-major`    |        0–9 |       8 | 32000, 16000                   |
| `placename-regional` |      10–19 |       9 | 16000, 8000                    |
| `placename-local`    |      20–39 |      11 | 8000, 4000                     |
| `placename-minor`    |      40–59 |      12 | 2000, 1000                     |
| `placename-micro`    |     60–120 |      13 | 500 and below                  |

## Configuration Files

### 1. `peaks_tiers.yml`

This file defines the percentile thresholds used to assign scored `peaks` items into internal tiers. Higher-priority
items receive lower numeric tier values.

Items that do not satisfy the required separation distance for their assigned tier may be demoted to a lower-priority
tier.

```yaml
config_type: "GeoTierConfig"

tiers:
  - tier_id: 120
    minimum: 1
  - tier_id: 110
    minimum: 10
  - tier_id: 100
    minimum: 20
  - tier_id: 90
    minimum: 30
  - tier_id: 80
    minimum: 40
  - tier_id: 70
    minimum: 50
  - tier_id: 60
    minimum: 60
  - tier_id: 50
    minimum: 70
  - tier_id: 40
    minimum: 80
  - tier_id: 30
    minimum: 90
  - tier_id: 20
    minimum: 94
  - tier_id: 10
    minimum: 99
  - tier_id: 1
    minimum: 99.97
```

### 2. `tier_separation.yml`

This file defines the required spatial separation, in meters, for each internal tier. It is shared globally across
categories and should generally not be modified unless you are intentionally changing the overall zoom-to-density
behavior.

```yaml
config_type: "GeoTierSeparation"

tiers:
  - tier_id: 120
    separation: 8
  - tier_id: 110
    separation: 16
  - tier_id: 100
    separation: 32
  - tier_id: 90
    separation: 64
  - tier_id: 80
    separation: 125
  - tier_id: 70
    separation: 250
  - tier_id: 60
    separation: 500
  - tier_id: 50
    separation: 1000
  - tier_id: 40
    separation: 2000
  - tier_id: 30
    separation: 4000
  - tier_id: 20
    separation: 8000
  - tier_id: 10
    separation: 16000
  - tier_id: 0
    separation: 32000
```

### 3. `style.json`

The GL JS style uses the PMTiles `rank` field to determine which labels are visible at each zoom level. Each layer
usually corresponds to a category/style band and applies a strict range filter, a `minzoom`, and the label styling.

```json
{
  "layers": [
    {
      "id": "peak-regional",
      "type": "symbol",
      "metadata": {
        "interactive": true
      },
      "source": "omt",
      "source-layer": "omt_peak",
      "minzoom": 8,
      "filter": [
        "all",
        [
          ">=",
          "rank",
          10
        ],
        [
          "<",
          "rank",
          20
        ]
      ],
      "layout": {
        "text-field": "{name}",
        "text-font": [
          "Noto Sans Italic"
        ],
        "text-size": {
          "base": 1.2,
          "stops": [
            [
              7,
              10
            ],
            [
              11,
              18
            ]
          ]
        },
        "text-offset": [
          0,
          1
        ],
        "visibility": "visible"
      },
      "paint": {
        "text-color": "rgba(39, 38, 38, 1)",
        "text-halo-color": "rgba(179, 179, 179, 0.9)",
        "text-halo-width": 0.7,
        "text-halo-blur": 0.7
      }
    },
    {
      "id": "peak-major",
      "type": "symbol",
      "metadata": {
        "interactive": true
      },
      "source": "omt",
      "source-layer": "omt_peak",
      "minzoom": 7,
      "maxzoom": 12,
      "filter": [
        "all",
        [
          ">=",
          "rank",
          0
        ],
        [
          "<",
          "rank",
          10
        ]
      ],
      "layout": {
        "text-field": "{name}",
        "text-font": [
          "Noto Sans Regular"
        ],
        "text-size": {
          "base": 1.2,
          "stops": [
            [
              6,
              12
            ],
            [
              11,
              20
            ]
          ]
        },
        "text-offset": [
          0,
          1.1
        ],
        "visibility": "visible"
      },
      "paint": {
        "text-color": "rgba(0, 0, 0, 1)",
        "text-halo-color": "rgba(179, 179, 179, 0.9)",
        "text-halo-width": 0.7,
        "text-halo-blur": 0.7
      }
    }
  ]
}
```
