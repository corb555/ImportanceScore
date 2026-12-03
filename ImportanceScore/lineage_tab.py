"""Read-only ImportanceRank pipeline lineage.

Read category YAML and existing features CSV *headers* only; never read LiteBuild
configuration or run preprocessing. Later-stage availability is a static contract
assessment, not a guarantee about data values, dtypes, or runtime success.
"""
from __future__ import annotations

import csv
from enum import Enum
from pathlib import Path

import yaml
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (QHeaderView, QHBoxLayout, QLabel, QPushButton,
                                QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)
from geo_framework.workspace_tab import WorkspaceTab


class Stage(str, Enum):
    """Identifiers for successive stages of the column pipeline."""

    FEATURES = "features"
    PREDICTION = "prediction"
    ONE_HOT = "one_hot"
    INTERACTIONS = "interactions"
    DERIVED = "derived"
    FILL_NA = "fill_na"
    TEXT_WEIGHTING = "text_weighting"
    CONDITIONAL = "conditional"
    PRUNING = "pruning"
    CLIPPING = "clipping"
    SCALING = "scaling"
    WLM = "wlm"
    SCORE_OUTPUT = "score_output"
    TIERS = "tiers"


STAGE_LABELS: dict[Stage, str] = {
    Stage.FEATURES: "Features CSV",
    Stage.PREDICTION: "Prediction",
    Stage.ONE_HOT: "One-hot encoding",
    Stage.INTERACTIONS: "Feature interactions",
    Stage.DERIVED: "Derived features",
    Stage.FILL_NA: "Fill NaNs",
    Stage.TEXT_WEIGHTING: "Text weighting",
    Stage.CONDITIONAL: "Conditional adjustment",
    Stage.PRUNING: "Pruning",
    Stage.CLIPPING: "Outlier clipping",
    Stage.SCALING: "Scaling",
    Stage.WLM: "WLM scoring",
    Stage.SCORE_OUTPUT: "Score output",
    Stage.TIERS: "Tier classification",
}

# The editor describes configuration, not necessarily the producing tool.
STAGE_EDITORS: dict[Stage, str] = {
    stage: ("Features" if stage is Stage.FEATURES else
            "Tiers" if stage is Stage.TIERS else "Model")
    for stage in Stage
}


class LineageTab(WorkspaceTab):
    """Show configured producers, consumers, and column availability by stage."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._files = None
        self._profile_name = ""
        layout = QVBoxLayout(self)
        toolbar = QHBoxLayout()
        self.summary = QLabel("Select a category to inspect its column contracts.")
        self.summary.setWordWrap(True)
        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.setToolTip("Reread category YAML and existing CSV headers; never run a build.")
        self.refresh_button.clicked.connect(self.refresh)
        toolbar.addWidget(self.summary, 1)
        toolbar.addWidget(self.refresh_button)
        layout.addLayout(toolbar)

        self.table = QTableWidget(0, 6, self)
        self.table.setHorizontalHeaderLabels(
            ["Stage", "Operation", "Column", "Availability", "Edit In", "Configuration / provenance"])
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(False)
        self.table.verticalHeader().setVisible(False)
        headers = self.table.horizontalHeader()
        headers.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        headers.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        # Preserve pipeline order until the user chooses a column to sort.
        headers.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        self.table.setSortingEnabled(True)
        layout.addWidget(self.table, 1)
        self._copy_shortcut = QShortcut(QKeySequence.StandardKey.Copy, self.table)
        self._copy_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._copy_shortcut.activated.connect(self._copy_selection)
        self.sources = QLabel("Checks are based on configured contracts and CSV headers, not runtime data.")
        self.sources.setWordWrap(True)
        layout.addWidget(self.sources)

    def _copy_selection(self) -> None:
        """Copy selected diagnostic rows as tab-delimited text.

        Rows retain their current display order and include all six columns,
        making the result suitable for pasting into a spreadsheet.
        """
        selection = self.table.selectionModel()
        if selection is None:
            return

        rows = sorted(index.row() for index in selection.selectedRows())
        if not rows:
            return

        lines = [
            "\t".join(
                self.table.item(row, column).text()
                if self.table.item(row, column) is not None else ""
                for column in range(self.table.columnCount())
            )
            for row in rows
        ]
        QGuiApplication.clipboard().setText("\n".join(lines))

    def set_category(self, profile_name: str, files) -> None:
        """Bind resolved ImportanceRank category files, independent of LiteBuild."""
        self._profile_name = profile_name
        self._files = files
        self.refresh()

    @staticmethod
    def _header(path: Path) -> tuple[list[str] | None, str | None]:
        if not path.is_file():
            return None, "not found"
        try:
            with path.open("r", encoding="utf-8-sig", newline="") as stream:
                return next(csv.reader(stream), []), None
        except (OSError, UnicodeError, csv.Error) as exc:
            return None, str(exc)

    @staticmethod
    def _read_yaml(path: Path) -> tuple[dict, str | None]:
        if not path.is_file():
            return {}, "not found"
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            return (data, None) if isinstance(data, dict) else ({}, "expected a YAML mapping")
        except (OSError, UnicodeError, yaml.YAMLError) as exc:
            return {}, str(exc)

    def _add(self, stage: Stage, operation: str, column: str,
             availability: str, detail: str, *, edit_in: str | None = None) -> None:
        """Append a stage reference using one display-label and editor mapping."""
        if edit_in is None:
            edit_in = STAGE_EDITORS[stage]
            # Enrichment inputs are configured in Enrichment rather than Features.
            if stage is Stage.FEATURES and not detail.startswith("features."):
                edit_in = "Enrichment"
        row = self.table.rowCount()
        self.table.insertRow(row)
        values = (STAGE_LABELS[stage], operation, column, availability, edit_in, detail)
        for index, value in enumerate(values):
            item = QTableWidgetItem(str(value))
            if index == 3 and availability in ("Missing", "Blocked", "Removed", "Config error"):
                item.setText(f"⚠ {availability}")
                item.setToolTip(detail)
            self.table.setItem(row, index, item)

    def refresh(self) -> None:
        """Statically trace configured transformations in execution order."""
        # Sorting during insertRow/setItem would move partially populated rows.
        # Restore the user's selected sort only after all rows are complete.
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        if self._files is None:
            self.table.setSortingEnabled(True)
            return

        configs = {}
        failures = []
        for binding in self._files.configs:
            config, error = self._read_yaml(binding.path)
            configs[binding.meta.suffix] = config
            if error:
                failures.append(f"{binding.path.name}: {error}")
        features = configs.get("features", {})
        model = configs.get("model", {})
        tiers = configs.get("tiers", {})

        explain_path = Path(self._files.results.explain)
        prefix = explain_path.stem.removesuffix("_score_explain")
        features_path = explain_path.with_name(f"{prefix}_features.csv")
        actual, feature_error = self._header(features_path)
        original = set(actual or ())
        # None means there is no CSV header to verify against. Transformations
        # still have known producers, but input availability is unknown.
        available = set(original)
        produced: set[str] = set()
        blocked: set[str] = set()
        removed: set[str] = set()
        missing_sources: set[str] = set()
        problems: set[tuple[Stage, str]] = set()

        def state(column: str) -> str:
            if column in blocked:
                return "Blocked"
            if column in removed:
                return "Removed"
            if column in available:
                return "Derived" if column in produced else "Present"
            if actual is None:
                return "Unknown"
            return "Missing"

        def read(stage: Stage, operation: str, column: str, detail: str,
                 *, from_csv: bool = False) -> str:
            status = ("Unknown" if actual is None else
                      "Present" if column in original else "Missing") if from_csv else state(column)
            if status in ("Missing", "Blocked", "Removed"):
                problems.add((stage, column))
                if from_csv or (column not in produced and column not in removed):
                    missing_sources.add(column)
            self._add(stage, operation, column, status, detail)
            return status

        def create(stage: Stage, column: str, source_ok: bool, detail: str) -> None:
            if not source_ok:
                blocked.add(column)
                available.discard(column)
                status = "Blocked"
                problems.add((stage, column))
            else:
                status = "Recalculated" if column in available else "Created"
                available.add(column)
                produced.add(column)
                blocked.discard(column)
                removed.discard(column)
            self._add(stage, "Writes", column, status, detail)

        def consume_inputs(stage: Stage, operation: str, columns, detail: str) -> bool:
            checks = [read(stage, operation, c, detail) for c in columns if isinstance(c, str)]
            return all(s not in ("Missing", "Blocked", "Removed") for s in checks)

        # Feature-build configuration describes the existing upstream artifact.
        col = features.get("id_column")
        if isinstance(col, str):
            read(Stage.FEATURES, "Identifier", col, "features.id_column", from_csv=True)
        for enrichment in features.get("enrichment", []):
            if isinstance(enrichment, dict):
                for col in enrichment.get("columns", []):
                    if isinstance(col, str):
                        read(Stage.FEATURES, "Enriched field", col,
                             str(enrichment.get("file_suffix", "enrichment")), from_csv=True)
        for entry in features.get("features", []):
            if isinstance(entry, dict):
                for col, spec in entry.items():
                    mode = spec.get("mode", "unspecified") if isinstance(spec, dict) else "unspecified"
                    read(Stage.FEATURES, "Selected feature", str(col),
                         f"features.features; mode: {mode}", from_csv=True)

        # Predict_model checks these *original CSV* columns before preprocessing.
        for key in ("id_column", "name_column"):
            col = model.get(key)
            if isinstance(col, str) and col:
                read(Stage.PREDICTION, key, col, f"model.{key}",
                     from_csv=True)
            else:
                self._add(Stage.PREDICTION, key, f"model.{key}", "Config error",
                          "Required model configuration parameter is missing")
                problems.add((Stage.PREDICTION, key))

        text_sources = [c for c in model.get("text_weight_columns", []) if isinstance(c, str)]
        for col in text_sources:
            read(Stage.PREDICTION, "Text source", col,
                 "model.text_weight_columns", from_csv=True)
        for col in model.get("output_columns", []):
            if isinstance(col, str):
                read(Stage.PREDICTION, "Output metadata", col,
                     "model.output_columns", from_csv=True)
        if "output_columns" not in model:
            self._add(Stage.PREDICTION, "Output metadata", "model.output_columns",
                      "Config error", "Required output_columns configuration is missing")
            problems.add((Stage.PREDICTION, "output_columns"))

        # FeaturePreprocessor order: one-hot, feature interactions, derived features,
        # fillna, text weighting, conditional adjustment, pruning, clipping, scaling.
        one_hot = model.get("one_hot_columns", [])
        for col in one_hot:
            if not isinstance(col, str):
                continue
            result = read(Stage.ONE_HOT, "Reads and drops", col, "model.one_hot_columns")
            if result not in ("Missing", "Blocked", "Removed") and actual is not None:
                available.discard(col)
                removed.add(col)
            self._add(Stage.ONE_HOT, "Creates", f"{col}_*", "Dynamic" if result != "Missing" else "Blocked",
                      "Dummy-column names depend on observed categorical values")

        for rule in model.get("feature_interactions", []):
            if not isinstance(rule, dict):
                continue
            target = rule.get("output_column")
            if not isinstance(target, str):
                continue
            inputs = rule.get("input_columns", [])
            ok = consume_inputs(Stage.INTERACTIONS, "Reads", inputs,
                                f"model.feature_interactions; method: {rule.get('method')}")
            create(Stage.INTERACTIONS, target, ok,
                   f"From {inputs}; method: {rule.get('method')}")

        for rule in model.get("derived_features", []):
            if not isinstance(rule, dict):
                continue
            target = rule.get("output_column")
            if not isinstance(target, str):
                continue
            inputs = rule.get("input_columns", [])
            ok = consume_inputs(Stage.DERIVED, "Reads", inputs,
                                f"model.derived_features; method: {rule.get('method')}")
            create(Stage.DERIVED, target, ok,
                   f"From {inputs}; method: {rule.get('method')}")

        for col in model.get("fillna", {}):
            read(Stage.FILL_NA, "Fills existing", col,
                 "model.fillna")

        for col in text_sources:
            source_status = read(Stage.TEXT_WEIGHTING, "Reads source", col,
                                 "model.text_weight_columns")
            weights_file = f"{self._profile_name}_{col}_weights.yml"
            create(Stage.TEXT_WEIGHTING, f"{col}_score",
                   source_status not in ("Missing", "Blocked", "Removed"),
                   f"{col} → {weights_file} → {col}_score; existing values overwritten; "
                   "rule file validated by scorer at runtime")

        rule = model.get("conditional_adjustment")
        if isinstance(rule, dict) and rule:
            inputs = [rule.get("flag_col"), rule.get("target_col")]
            ok = consume_inputs(Stage.CONDITIONAL, "Reads", inputs,
                                "model.conditional_adjustment")
            target = rule.get("new_col")
            if isinstance(target, str):
                create(Stage.CONDITIONAL, target, ok,
                       f"From {inputs}; factor: {rule.get('factor')}")

        for col in model.get("ignore_columns", []):
            result = read(Stage.PRUNING, "Ignores", col,
                          "model.ignore_columns")
            if result not in ("Missing", "Blocked", "Removed") and actual is not None:
                available.discard(col)
                removed.add(col)
        self._add(Stage.PRUNING, "Removes", "non-numeric columns", "Runtime",
                  "Numeric-matrix pruning depends on actual dtypes; headers cannot verify it")

        for col, spec in model.get("clip_outliers", {}).items():
            read(Stage.CLIPPING, "Modifies", col,
                 f"model.clip_outliers; method: {spec.get('method') if isinstance(spec, dict) else '?'}")
        for col, method in model.get("scaler", {}).items():
            read(Stage.SCALING, "Modifies", col, f"model.scaler: {method}")

        wlm = model.get("WeightedLinearModel", {})
        wlm_features = wlm.get("features", {}) if isinstance(wlm, dict) else {}
        for col, spec in wlm_features.items():
            coefficient = spec.get("coefficient") if isinstance(spec, dict) else None
            status = state(col)
            # The WLM's post-transform validation is strict for nonzero coefficients.
            if coefficient == 0 and status in ("Missing", "Removed", "Blocked"):
                self._add(Stage.WLM, "Inactive feature", col, "Inactive",
                          "coefficient: 0 (inactive)")
            else:
                read(Stage.WLM, "Uses feature", col,
                     f"model.WeightedLinearModel.features; coefficient: {coefficient}")

        score_col = model.get("score_key")
        if isinstance(score_col, str) and score_col:
            self._add(Stage.SCORE_OUTPUT, "Creates", score_col, "Output",
                      "model.score_key")
        else:
            self._add(Stage.SCORE_OUTPUT, "Creates", "model.score_key", "Config error",
                      "Required model score_key parameter is missing")
            problems.add((Stage.SCORE_OUTPUT, "score_key"))

        scored_columns = set(model.get("output_columns", [])) | set(
            [model["id_column"]] if isinstance(model.get("id_column"), str) else [])
        if isinstance(score_col, str):
            scored_columns.add(score_col)
        for key in ("id_column", "score_column"):
            col = tiers.get(key)
            if isinstance(col, str):
                status = "Output" if col in scored_columns else "Missing"
                if status == "Missing":
                    problems.add((Stage.TIERS, col))
                self._add(Stage.TIERS, "Reads scored CSV", col, status,
                          f"tiers.{key}")
        for key in ("output_tier_column", "output_raw_tier_column"):
            col = tiers.get(key)
            if isinstance(col, str):
                self._add(Stage.TIERS, "Creates", col, "Output", f"tiers.{key}")

        if actual is None:
            headline = f"{self._profile_name} — features CSV unavailable; configuration lineage only"
        else:
            headline = (f"{self._profile_name} — {self.table.rowCount()} column references · "
                        f"{len(missing_sources)} missing source column(s) · "
                        f"{len(problems)} contract warning(s)")
        self.summary.setText(headline)
        csv_note = (f"Features CSV: {features_path} ({len(actual)} columns)" if actual is not None
                    else f"Features CSV: {features_path} ({feature_error})")
        yaml_note = ("  |  YAML: " + "; ".join(failures)) if failures else ""
        self.sources.setText(csv_note + yaml_note +
                             "  |  Header-only static analysis; dtypes, rule-file contents, "
                             "and runtime-generated dummy columns are not verified.")
        self.table.setSortingEnabled(True)

    def has_unsaved_changes(self) -> bool:
        """Lineage is read-only."""
        return False

    def save_if_dirty(self) -> bool:
        """Allow tab switches and application shutdown."""
        return True
