# Pipeline Configuration Guidelines

These guidelines govern the creation, schema design, and maintenance of configuration files within **LiteBuild**.

The purpose of these rules is to ensure that pipeline configurations are **explicit, deterministic, auditable, and easy
to maintain**. In addition,
these design constraints are specifically structured to facilitate a clean, generic GUI editor.

---

## 1. LiteBuild Owns Execution Wiring

LiteBuild is responsible for dependency graph resolution, change detection, and command orchestration.

* **Transparent Dependencies:** All build dependencies must be visible in the rule `COMMAND` and explicitly declared
  under `INPUTS`.
* **Single Primary Product:** Each task must produce exactly one primary `OUTPUT` artifact that represents the task's
  completion.
* **Ancillary Diagnostics:** Diagnostic files (e.g., metrics JSON, error TSVs, term weights) are permitted as
  side-effects for human inspection, but they
  are not tracked pipeline products. If a downstream task requires an artifact, that artifact must be elevated to an
  explicit, tracked pipeline product.

## 2. Tool Configuration Files Own Behavior

Operational mechanics belong on the command line; domain logic belongs in version-controlled configuration files.

* **Behavior Lives in YAML:** All tuning parameters, thresholds, feature sets, mathematical weights, switches, and
  policies must reside in YAML configuration files.
* **Strict CLI Boundaries:** Command-line arguments are reserved strictly for operational execution (e.g., input/output
  file paths,
  operational subcommands, and high-level domain tags like `--category`).
* **No Behavioral CLI Flags:** Avoid allowing behavioral hyperparameters as CLI flags. If a setting alters mathematical
  or logical output, it
  belongs in YAML so it can be edited by the GUI and tracked by build hashes.
* **Tracked Dependencies:** Every behavioral configuration file must be declared as an explicit LiteBuild `INPUT`
  dependency so parameter changes
  automatically trigger rebuilds.

## 3. Configuration is Explicit and Deterministic

Pipeline behavior must be predictable across runs, developers, and environments.

* **No Runtime Magic Defaults:** Scripts must never invent undocumented default parameters at runtime.
* **Fail-Fast Validation:** If a required parameter is omitted or malformed, the tool must fail immediately at the
  configuration validation
  boundary before running any processing.
* **Constrained Schema Defaults:** Defaults defined within the schema validation layer (Cerberus) are permitted only
  when they are obvious, safe,
  deterministic, and fully documented.

## 4. Every YAML Config Has Explicit Identity and Versioning

Configurations must be self-identifying and forward-compatible.

* **`config_type`:** Every configuration file must contain a top-level `config_type` string that uniquely identifies the
  expected schema.
* **`schema_version`:** Configurations should declare a schema version (e.g., `schema_version: 1`) to ensure tools and
  the GUI editor can
  detect breaking structural changes and support schema migrations gracefully.

## 5. Every Config Type Has a Formal Cerberus Schema

All configuration files must pass strict schema validation prior to consumption by the tool.

* **Strict Validation Rules:** Each `config_type` must have an associated Cerberus schema that enforces:
    * Required versus optional fields.
    * Explicit data types (string, integer, float, boolean, list, dict).
    * Allowed sets and enumerations.
    * Numeric boundaries (minimums, maximums, and valid intervals).
* **No Unknown Fields:** Schemas must reject unrecognized top-level and nested keys (`allow_unknown: False`) to catch
  typos
  and deprecated fields immediately.

## 6. Hierarchy Design: Default to Flat Schemas

Schemas must prioritize flat, shallow structures to maximize human readability and tooling compatibility.

* **Two-Level Standard:** Configuration schemas should default to a strict two-level structure:
  $$\text{Section} \longrightarrow \text{Key: Value}$$
* **The "Landweaver" Principle:** Real-world experience across Landweaver has proven that flattening nested hierarchies
  substantially
  improves human comprehension, simplifies Git diffs, and reduces manual indentation errors—independent of any UI
  considerations.
* **Avoid Gratuitous Nesting:** Do not create nested dictionary wrappers simply to group related scalars if clear
  compound keys (e.g.,
  `article_length_max` vs. `article_length: { max: ... }`) achieve the same clarity.
* **Open Architectural Challenge (Complex Structures):**
    * Certain domains resist pure flattening without contorting the underlying data model (notably: repeating lists of
      structured objects,
      such as `enrichment` file definitions, or deeply polymorphic model blocks).
    * Structures requiring three levels or lists of structured mappings are considered **exceptional** and require
      explicit justification in the schema design.
    * Finding the optimal balance between expressive nested structures and flat-schema simplicity remains an active
      architectural target.

## 7. GUI Editor Strategic Alignment

To ensure configuration files can be seamlessly managed through a generic graphical interface, schemas and tools must
align with
the editor's architectural model:

* **Section-Oriented Navigation:** The editor interface presents configuration files one bounded section at a time (
  e.g., via top-level and
  optional second-level section selectors) to minimize cognitive load.
* **Cerberus as the Transactional Gatekeeper:**
    * The GUI editor uses Cerberus as the authoritative validation engine.
    * While user interaction occurs section by section, validation is authoritative against the complete document state.
    * Invalid edits are flagged immediately and cannot become the next working baseline. Only configurations that pass
      complete schema validation
      can commit to disk.
* **Separation of Concerns:** Specific user-interaction behaviors (such as list parsing, widget choices, and field-level
  error mapping) are left
  to the *GUI Editor Specification* and are decoupled from this pipeline strategy.