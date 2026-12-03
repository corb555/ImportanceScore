# Development checkpoint and task review

**Date:** 2026-10-15  
**Scope:** ImportanceRank / ImportanceScore / ExtractOSM refactor, LiteBuild, GeoFramework, and related LandWeaver work.  
**Status:** Working draft for **joint priority and sequencing decisions**, not an approved roadmap.

## How to read this

**Priority** = how valuable/urgent a task is, *independently of when it can sensibly be done*. **Sequence** = proposed execution order, constrained by dependencies, test cost, and opportunities to bundle related changes. A high-priority task may appear in a later sequence because its prerequisites are unfinished; a modest-priority task may be done early because it unblocks validation.

- **P0:** Blocking the current milestone or correctness; **P1:** high value; **P2:** useful; **P3:** optional/longer-horizon.
- **Sequence:** **Now** = finish current pipeline milestone; **Next** = validate and stabilize it; **After** = distinct next development tranches; **Later** = backlog with no committed execution slot.
- **Status:** `BLOCKED`, `OPEN`, `PARTIAL`, `VERIFY`, `DONE`, `DEFERRED`. Priorities and sequence are **proposals**.
- Do not interpret “Later” as low priority, or “Now” as intrinsically highest value.

## Checkpoint: what is already working

- LiteBuild remains a standalone, declaration-first DAG executor with explicitly selected targets and profiles, parameter-aware incremental builds, structured 
NDJSON build-status events, historical per-step/profile timings, and optional declared-source provenance coverage checks.
- CSV file contracts isolate extraction, enrichment, preparation/modeling, tiering, and DB publishing; neither ImportanceScore nor UpdateDB knows GIS/cartographic 
semantics.
- ImportanceScore supports WLM (expert-defined, label-free) and scikit-learn classifiers/regressors through a common model registry. WLM is **optional**, not 
the architectural center.
- New independent `NameScore` and `CategoryScore` producers, with self-contained weights YAML and CSV outputs, have been demonstrated in Yellowstone geology. 
TextScore is distinct from the separate Wikipedia TF-IDF/Ridge utility.
- GeoFramework / ImportanceRank GUI is substantially operational; YAML editing, build monitoring, console filtering, debug/error recognition, and console 
responsiveness have seen successful tick/tock use.
- **Not yet milestone complete:** Cross-category config/CSV alignment and full incremental/regression validation remain outstanding. `UpdateDB` remains 
deliberately outside the current refactor/testing scope.

## Decision board — priority and sequence are separate

| ID | Task / outcome | Status | Proposed priority | Proposed sequence | Dependency / reason for order |
|---|---|---|---|---|---|
| **A01** | **Fix `uswest_geysers` enrichment wiring**: replace obsolete `uswest_geysers_text_enrich.csv` reference, merge `name_score` and `category_score`, and confirm required enrichment producer files/columns | **BLOCKED** | **P0** | **Now · 1** | Concrete PredictScores blocker; EnrichFeatures currently skips legacy file with `--ignore-errors` and WLM cannot find `name_score` |
| **A02** | **Audit remaining category/segment config contracts**: canonical `name`, `category`, `name_score`, `category_score`; self-contained weights; source-specific ID (`osm_id` or `fault_id`); declared file paths and producer columns | OPEN | P0 | Now · 2 | Prevent a repeat of A01 across peaks, placenames, geology, geysers, faults and segment profiles |
| **A03** | **Run end-to-end CSV-pipeline smoke tests** for each relevant category/profile through `PredictScores`, explanation CSV and `GeoTiers`; verify IDs, row counts, required numeric features, score and tier contracts | PARTIAL | P0 | Now · 3 | Requires A01/A02; avoid unnecessary expensive source/cache regeneration |
| **A04** | **Validate LiteBuild invalidation/staleness**: no-op rebuild, change name weights (only `NameScore` + downstream), change category weights (only `CategoryScore` + downstream), source/config dependency changes, accurate up-to-date reporting | VERIFY | P1 | Now · 4 | Proves refactor's central independent-producer contract |
| **A05** | **Exercise negative/error paths deliberately**: missing required enrichment file, missing score column, malformed/empty weights configurations, absent declared input, wrong ID; ensure actionable failure and no false success | PARTIAL | P1 | Now · 5 | Test after normal paths; distinguish valid `text_weights: []` from missing malformed rules |
| **A06** | **Checkpoint milestone acceptance and freeze**: retain known-good results/config, compare like-for-like baselines, list defects, and decide whether CSV refactor is complete | OPEN | P1 | Now · 6 | Yellowstone samples and USWest full extracts aren't interchangeable baselines |
| **B01** | Full GUI regression for ImportanceRank + GeoFramework, especially profile/category changes, YAML invalid edits, dirty-state navigation, Build/Stop, console and diagnostics | PARTIAL | P1 | Next · 1 | Once refactor's output contract is stable; tick/tock, not just syntax tests |
| **B02** | GeoTiers spatial separation and rank/zoom tier validation against actual outputs | VERIFY | P1 | Next · 2 | GeoTiers is separate from ImportanceScore; test with completed score CSVs |
| **B03** | Audit provenance and input declarations for all active LiteBuild steps, including `GetWikiCategories` warning (declared input absent from command text); assess whether behavior is legitimate or declaration is stale | OPEN | P1 | Next · 3 | Makes dependency and provenance contracts reliable; no silent undeclared reads |
| **B04** | Ensure documentation reflects **actual modular boundaries**: LiteBuild, ExtractOSM, independent enrichers, ImportanceScore, GeoTiers, UpdateDB; quick-start examples and README accuracy | PARTIAL | P2 | Next · 4 | Recent README drafts partly updated; final documentation should follow validated behavior |
| **B05** | Review all CLI tools for standard `--id-column` / `{TARGET_KEY}` behavior; handle `fault_id` without OSM-specific assumptions | DEFERRED | P1 | After · 1 | Explicit separate audit; do not expand current refactor without evidence of blocker |
| **B06** | Review modules to improve logging quality and consistency: severity prefix/levels, standalone emoji continuation, redundant error prefixes, INFO vs DEBUG, repeated failures, terminology, actionable diagnostics | DEFERRED | P2 | After · 2 | Console is responsive and classification works; avoid re-entering side quest during A-series |
| **B07** | Improve useful failure diagnostics for utility errors and mismatched output schemas, maintaining provenance/line context where available | PARTIAL | P2 | After · 3 | Coordinate with B06, but fix actual current blockers immediately |
| **C01** | Evaluate Wikipedia `MatchWikipedia` redesign, including ambiguous `LANGUAGE_MISMATCH` classification for Echinus Geyser despite accepted English Wikidata sitelink | DEFERRED | P1 | After · 4 | Separate subsystem; preserve expensive Wikipedia caches and matching results while experimenting |
| **C02** | Improve `CacheWikipedia` performance (large cache scan even 100% cached) and other high-cost step reuse | DEFERRED | P2 | After · 5 | Optimize only after correctness and staleness tests; protect ~hours-to-recreate cache |
| **C03** | Explore alternate data/labels and scoring research: quantify WLM weak spots in middle tiers, experiment with supervised regression or residual correction only with independently reviewed labels | DEFERRED | P2 | Later | WLM currently useful; no evidence yet that RFR/GBR beats it on held-out rankings |
| **C04** | Expand geographic importance features where justified: isolation, local relief annuli, elevation/prominence ratios, iconic low-relief/low-elevation exceptions | DEFERRED | P2 | Later | Model-quality initiative, distinct from the plumbing refactor |
| **C05** | Keep two-pass spatial enrichment idea (`EnrichFeatures` lat/lon → `MatchWikipedia` → final `EnrichFeatures`) as an isolated future proposal | DEFERRED | P2 | Later | Explicitly excluded from current work; do not merge enrichment into MatchWikipedia |
| **C06** | Add supplemental geothermal areas/basins (e.g. Yellowstone article-derived geography) as independently sourced features | DEFERRED | P3 | Later | New content/data project, not refactor |
| **D01** | Finish and verify shared GeoFramework GUI polish: YAML section/forms editing, hero/header presentation, package resources/icons, missing-icon diagnostics | PARTIAL | P2 | After · 6 | Generic framework work should be proved in client app before extracting further |
| **D02** | Shared LiteBuild “Rebuild Required” / freshness indicator for GUI | DEFERRED | P2 | After · 7 | Cross-application benefit; not ImportanceRank-specific |
| **D03** | Review profile-group Build UI limitations and explicit app-managed profile/category synchronization | PARTIAL | P2 | After · 8 | Framework must not infer category from profile names; app handles interpretation |
| **D04** | Validate remaining LandWeaver regression and rendering work (snow/gully realism, water edges/texture, performance) as its own milestone | DEFERRED | P2 | Later | Separate product; avoid stealing capacity from current ImportanceRank main quest |
| **D05** | UpdateDB publishing performance and validation, when publication work resumes | DEFERRED | P2 | Later | Intentionally disabled/out of current scope; general CSV → configured DB/table/column updater |
| **D06** | Evaluate a common/configurable top-level model YAML section instead of requiring GUI handling of standalone top-level scalars | DEFERRED | P3 | Later | Schema/editor simplification, not a current dependency |

## Suggested sequence (not a re-ranking)

1. **Finish the current refactor** — A01 → A02 → A03 → A04 → A05 → A06. Work on real blockers immediately; add discovered side issues to this file.
2. **Stabilize and verify** — B01/B02/B03; B04 after the behavior is validated. These can overlap when independent.
3. **Choose the next milestone deliberately** — candidate areas: cross-tool ID/input contract (B05), Wikipedia matching correctness (C01), or shared GUI maturity (D01–D03). Their sequence is a planning decision, *not determined solely by priority*.
4. **Batch the polish** — B06/B07 together, not as interruptions to A01–A06.
5. **Return to research/product improvements** — model scoring quality, new geographic features, and LandWeaver work as individually scoped efforts.

## Guardrails / decisions to preserve

- **Everything is declarative:** no implicit default LiteBuild step, no magic `ALL`, no hidden dependency discovery; target and profile are explicit. Profile groups are declared.
- **File interfaces:** independent CLI programs communicate by CSV. Every relevant input is declared to LiteBuild; the build system can only validate declared dependencies, and only declared source inputs are eligible for provenance coverage checks.
- **One primary output per LiteBuild step.** Auxiliary diagnostics may exist, but one artifact defines step completion.
- **No gratuitous compatibility scaffolding:** prefer clean canonical field names and configs instead of aliases or layered legacy fallbacks.
- **Preserve expensive caches and source work.** Do not rerun OSM extraction, Wikipedia fetching, or CalcLatLon unless needed.
- **Keep scope boundaries:** ImportanceScore is generic modeling/data prep; GeoTiers performs spatial tiering; UpdateDB is generic CSV-to-DB publishing; LiteBuild is orchestration; source utilities own extraction/enrichment.
- **No speculative fix disguised as a blocker:** if a behavior is not yet reproduced, keep it in VERIFY/OPEN rather than asserting failure.
- **Development method:** scope/spec → design → incremental implementation → tick/tock (build/use/evaluate/refine), including missing-resource and malformed-input tests.

## Open prioritization decisions

Before implementation, review these explicitly:

- Is **A01–A06** the correct *main-quest completion line*, or does a category/profile deserve inclusion or exclusion?
- Which **P1** items are genuinely higher-value: source/config integrity, Wikipedia matching, GeoTiers correctness, or GUI regression? Their order can differ from their priority.
- After the current milestone, should the next committed tranche be **correctness**, **framework/GUI**, or **model/data quality**?
- Does the team want one unified development backlog or a parent backlog with per-project sections? This document currently uses one cross-project view.

## Jewel-capture rule

When a new idea appears, record: **problem/example, relevant module, why it matters, proposed priority, prerequisite, and candidate sequence**. Unless it blocks current acceptance, **capture it without implementing it**, then return to the current task. Review the unsequenced backlog at each checkpoint.
