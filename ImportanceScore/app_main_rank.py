from __future__ import annotations

from pathlib import Path
from typing import Final

from geo_framework.config_session import ConfigSession
from geo_framework.config_workspace_tab import ConfigWorkspaceTab
from geo_framework.dataframe.dataframe_widget import DataFrameWidget
from geo_framework.geo_main_window import GeoMainWindow
from geo_framework.icons import get_icon
from geo_framework.litebuild_client.target_profiles import TargetProfiles
from geo_framework.litebuild_tab.litebuild_tab import BuildTab
from geo_framework.status_service import MessageSeverity
from geo_framework.stylesheet import APP_STYLE
from geo_framework.workspace_banner import WorkspaceBanner
from geo_framework.yaml_util.yaml_code_editor import YamlCodeEditor
from geo_framework.yaml_util.yaml_syntax_highlighter import YamlSyntaxHighlighter
from geo_framework.yaml_util.yaml_reader import ConfigLoader
from geo_framework.yaml_util.yaml_settings_panel_base import YamlSettingsPanelBase
from ImportanceScore.diagnostics_tab import DiagnosticsTab
from ImportanceScore.config_meta import make_config_meta
from ImportanceScore.file_resolver import ImportanceRankFileResolver, ProfileFiles
from ImportanceScore.profile_catalog import ProfileCatalog
from ImportanceScore.results_loader import ResultsLoader, ResultViewerBinding, LoadStatus
from ImportanceScore.schema import (CLASSIFICATION_SCHEMA, MODEL_CONFIG_SCHEMA,
                                    GEOTIER_CONFIG_SCHEMA, TEXT_WEIGHTS_SCHEMA, )
from LiteBuild.lite_build_controller import LiteBuildController
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QMessageBox,
                               QPlainTextEdit, QVBoxLayout, QWidget, )

# These are display preferences only, not modifications to the source CSVs.
EXPLAIN_HIDDEN_COLUMNS = ("article_length", "name_score", "category_score", "area",
                          "wikipedia_X", "link_count", "tag_count",)
TIERS_HIDDEN_COLUMNS = ("osm_category", "lon", "category_score", "area", "wikipedia_X",)

# Application Identity & Window Constraints
APP_NAME: Final[str] = "ImportanceRank"
WINDOW_TITLE: Final[str] = APP_NAME
ORGANIZATION_NAME: Final[str] = "ImportanceRank"

DEFAULT_WIDTH: Final[int] = 1600
DEFAULT_HEIGHT: Final[int] = 1200
MIN_WIDTH: Final[int] = 900
MIN_HEIGHT: Final[int] = 500

# Application-owned descriptions. Keys match configuration metadata suffixes,
# except for the project-wide, read-only Tier Separation reference tab.
WORKSPACE_DESCRIPTIONS: Final[dict[str, tuple[str, str, str]]] = {
    "features": (
        "Features — Prepare attributes for scoring",
        "Select source attributes, enrichment files, and derived features "
        "to assemble the scoring dataset.",
        "Save changes, then run Build to update results.",
    ),
    "model": (
        "Model — Define how importance scores are calculated",
        "Configure normalization, missing-value handling, outlier clipping, and model "
        "coefficients. Columns ending in _X show each feature's weighted contribution to its score.",
        "Save changes, then run Build to update results.",
    ),
    "tiers": (
        "Tiers — Convert scores into map importance tiers",
        "Assign tiers using score percentiles (99 = top 1%). Lower tier numbers indicate "
        "greater importance. The rank column contains the final tier; raw_tier is the "
        "classification before optional spatial separation.",
        "Save changes, then run Build to update results.",
    ),
    "tier_separation": (
        "Tier Separation — Control map feature density",
        "Minimum spacing between features at each tier determines "
        "how densely features appear on the map.",
        "Project-wide settings shared across all categories. Read-only in this editor.",
    ),
    "name_weights": (
        "Name Weights — Score names and keywords",
        "Assign positive or negative weights to exact names and "
        "text patterns used during feature preparation.",
        "Save changes, then run Build to update results.",
    ),
    "category_weights": (
        "Category Weights — Score classifications",
        "Assign positive or negative weights to category "
        "labels used during feature preparation.",
        "Save changes, then run Build to update results.",
    ),
    "diagnostics": (
        "Diagnostics — Trace columns from source to scoring and tiers",
        "Inspect configuration column references and compare them with the existing features CSV.",
        "Read-only; Refresh rereads YAML and CSV headers without rebuilding.",
    ),
    "build": (
        "Build — Generate updated scores and tiers",
        "Run Build to execute the required steps. Up-to-date steps are skipped.",
        "Affected output files are updated. Review the Model and Tiers tabs for results.",
    ),
}


class ResultOutputPanel(QWidget):
    """Label a result viewer with its source artifact's build timestamp.

    The loader owns CSV I/O and timestamps; this widget only presents outcomes.
    """

    def __init__(self, viewer: DataFrameWidget, title: str) -> None:
        super().__init__()
        self._title = title
        self._rebuild_status: bool | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.heading = QLabel(title, self)
        self.heading.setStyleSheet("font-weight: 600;")
        self.heading.setWordWrap(True)
        layout.addWidget(self.heading)
        layout.addWidget(viewer, stretch=1)
        self.set_result(None)

    def set_result(self, outcome) -> None:
        """Update the result heading without losing the rebuild indicator."""
        if outcome is None or outcome.status == LoadStatus.MISSING:
            label = ("No score results available. Run Build to generate results."
                     if self._title == "Score Results" else
                     "No tier results available. Run Build to generate results.")
            tooltip = ""
        elif outcome.status == LoadStatus.ERROR:
            label = f"{self._title} — Unable to load results"
            tooltip = str(outcome.path)
        elif outcome.modified_at is not None:
            timestamp = outcome.modified_at
            label = f"{self._title} — Built {timestamp:%b} {timestamp.day}, {timestamp:%I:%M %p}"
            tooltip = str(outcome.path)
        else:
            label = self._title
            tooltip = str(outcome.path)

        self._result_label = label
        self._result_tooltip = tooltip
        self._update_heading()

    def set_rebuild_required(self, required: bool | None) -> None:
        """Show a warning for stale output; None means freshness is unknown."""
        self._rebuild_status = required
        self._update_heading()

    def _update_heading(self) -> None:
        label = self._result_label
        tooltip = self._result_tooltip
        if self._rebuild_status is True:
            label += "  ⚠ Rebuild Required"
            tooltip += ("\\n" if tooltip else "") + "Configuration is newer than the score results."
        elif self._rebuild_status is None and self._title == "Score Results":
            label += " — Build status unknown"
        self.heading.setText(label)
        self.heading.setToolTip(tooltip)


class MainWindow(GeoMainWindow):
    """ImportanceRank-specific assembly, category navigation and result binding."""

    def __init__(
            self, *, pipeline: str | Path, segment: str,
            text_scores: tuple[str, ...] = ("name", "category"),
            project_root: str | Path = ".", ) -> None:
        super().__init__(
            app_name=APP_NAME,
            organization_name=ORGANIZATION_NAME,
            title=WINDOW_TITLE,
            app_style=APP_STYLE,
            default_size=(DEFAULT_WIDTH, DEFAULT_HEIGHT),
            minimum_size=(MIN_WIDTH, MIN_HEIGHT),
        )

        self.project_root = Path(project_root).expanduser().resolve()
        pipeline_path = Path(pipeline).expanduser()
        self.pipeline_path = (
            pipeline_path if pipeline_path.is_absolute() else self.project_root /
                                                              pipeline_path).resolve()
        self.segment = segment
        self.target_profiles: TargetProfiles | None = None
        self.target_profiles = TargetProfiles(self.pipeline_path)
        self._refresh_target_profiles()

        # LiteBuild supplies the profile list. This controller is for metadata,
        self.controller = LiteBuildController(str(self.pipeline_path))
        self.meta = make_config_meta(CLASSIFICATION_SCHEMA, MODEL_CONFIG_SCHEMA,
            GEOTIER_CONFIG_SCHEMA, TEXT_WEIGHTS_SCHEMA, text_scores, )
        self.resolver = ImportanceRankFileResolver(segment=segment,
            config_dir=self.controller.config_dir, project_root=self.project_root, )
        self.catalog = ProfileCatalog(self.resolver, self.controller.get_profile_list)
        self.choices = self.catalog.refresh()
        self.choices_by_name = {choice.profile_name: choice for choice in self.choices}
        self.session: ConfigSession[str] = ConfigSession()
        self._loaded_files: ProfileFiles | None = None
        self._loading_category = False
        # Status of the configuration editors for the currently loaded category.
        self.config_status: dict[str, str] = {}

        self.category_combo = QComboBox()
        for choice in self.choices:
            self.category_combo.addItem(choice.category, choice.profile_name)
        self.category_bar = QWidget()
        bar = QHBoxLayout(self.category_bar)
        bar.setContentsMargins(5, 3, 5, 3)
        bar.addWidget(QLabel(f"Segment: {self.segment}"))
        bar.addWidget(QLabel("Category:"))
        bar.addWidget(self.category_combo)
        bar.addStretch(1)

        # The shared framework owns the window tab host. For an app-global
        # selector, place the selector above the hosted tabs in its main layout.
        host_layout = self.centralWidget().layout()
        if host_layout is None:
            raise RuntimeError("GeoMainWindow must expose a central widget layout")
        host_layout.insertWidget(0, self.category_bar)

        self.explain_viewer = DataFrameWidget(
            default_sort_column="score",
            default_sort_order=Qt.SortOrder.DescendingOrder,
        )
        self.tiers_viewer = DataFrameWidget(
            default_sort_column="rank",
            default_sort_order=Qt.SortOrder.AscendingOrder,
        )
        self.explain_output = ResultOutputPanel(self.explain_viewer, "Score Results")
        self.tiers_output = ResultOutputPanel(self.tiers_viewer, "Tier Results")
        self.results_loader = ResultsLoader(
            explain=ResultViewerBinding("explain", self.explain_viewer, EXPLAIN_HIDDEN_COLUMNS,
                1, ),
            tiers=ResultViewerBinding("tiers", self.tiers_viewer, TIERS_HIDDEN_COLUMNS, 1, ), )

        self.config_tabs: dict[str, ConfigWorkspaceTab] = {}
        for meta in self.meta:
            placeholder = MissingSettingsPanel(
                self.resolver.config_dir / f"unselected_{meta.suffix}.yml",
                mandatory=meta.mandatory, )
            tab = ConfigWorkspaceTab(placeholder)
            # Application supplies descriptions; GeoFramework renders banners.
            description = WORKSPACE_DESCRIPTIONS.get(meta.suffix)
            if meta.suffix == "model":
                tab.set_output_panel(self.explain_output)
            elif meta.suffix == "tiers":
                tab.set_output_panel(self.tiers_output)
            self.config_tabs[meta.suffix] = tab
            tab.file_saved.connect(self._refresh_rebuild_status)
            tab.file_saved.connect(self._refresh_config_status)
            tab.error_count_changed.connect(self._refresh_config_status)
            self.register_tab(meta.title, tab,
                              banner=WorkspaceBanner(*description) if description else None)
            if meta.suffix == "tiers":
                # A single project-wide reference; it never changes with Category.
                separation_path = self.resolver.config_dir / "tier_separation.yml"
                self.tier_separation_tab = ConfigWorkspaceTab(
                    ReadOnlyYamlPanel(separation_path)
                )
                self.register_tab(
                    "Tier Separation", self.tier_separation_tab,
                    banner=WorkspaceBanner(*WORKSPACE_DESCRIPTIONS["tier_separation"]),
                )

        self.diagnostics_tab = DiagnosticsTab(self)
        self.register_tab("Diagnostics", self.diagnostics_tab)
        for tab in self.config_tabs.values():
            tab.file_saved.connect(self.diagnostics_tab.refresh)

        self.build_tab = BuildTab(pipeline_config_path=self.pipeline_path,
            console_service=self.console_service, status_service=self.status_service, )
        self.register_tab(
            "Build", self.build_tab, icon=get_icon("hammer"), highlight=True,
            banner=WorkspaceBanner(*WORKSPACE_DESCRIPTIONS["build"]),
        )

        self.tab_exited.connect(self._on_tab_exited)
        self.category_combo.currentIndexChanged.connect(self._on_category_changed)
        self.build_tab.profile_changed.connect(self._on_build_profile_changed)
        self.build_tab.litebuild_process.finished.connect(self._on_build_finished)
        if self.choices:
            self._on_category_changed(self.category_combo.currentIndex())
        else:
            self.status_service.publish("ImportanceRank", f"No profiles found for {segment}")

    def _make_panels(self, files: ProfileFiles) -> dict[str, QWidget]:
        """Prepare new editor widgets before mutating the existing workspaces."""
        prepared: dict[str, QWidget] = {}
        try:
            for binding in files.configs:
                if binding.exists:
                    prepared[binding.meta.suffix] = RankSettingsPanel(binding.path,
                        binding.meta.schema, )
                else:
                    prepared[binding.meta.suffix] = MissingSettingsPanel(binding.path,
                        mandatory=binding.meta.mandatory, )
        except Exception:
            for panel in prepared.values():
                panel.deleteLater()
            raise
        return prepared

    def _refresh_target_profiles(self) -> bool:
        """Reload TargetProfiles and distribute them only to enabled consumers."""
        if self.target_profiles is None:
            return False

        try:
            self.target_profiles.load()
        except (ValueError, FileNotFoundError, RuntimeError) as exc:
            self.status_service.publish("Config", "Could not load target profiles.",
                                        MessageSeverity.ERROR)
            self.console_service.error("Config", "Could not load target profiles", details=str(exc))
            QMessageBox.warning(self, "Target Profile Error",
                f"Could not load target profiles.\n\n{exc}", )
            return False

        #self._distribute_target_profiles()
        return True


    def _load_category(self, profile_name: str) -> None:
        choice = self.choices_by_name[profile_name]
        files = self.resolver.resolve(choice, self.meta)
        prepared = self._make_panels(files)
        # Replacing panels (rather than calling YamlSettingsPanelBase._load_yaml)
        # avoids relying on a private framework method for file rebinding.
        for suffix, new_panel in prepared.items():
            tab = self.config_tabs[suffix]
            old_panel = tab.settings_panel
            tab.set_settings_panel(new_panel)
            old_panel.deleteLater()
        self._loaded_files = files
        self.diagnostics_tab.set_category(profile_name, files)
        self._refresh_config_status()
        self._sync_build_profile(profile_name)
        self.refresh_results()
        self._refresh_rebuild_status()
        missing = files.missing_required_configs
        if missing:
            QMessageBox.warning(self, "Missing configuration",
                "Required YAML files are missing:\n" + "\n".join(
                    str(item.path) for item in missing), )

    def _refresh_config_status(self, *_args) -> None:
        """Collect the loaded editors' validation states for the active category.

        The YAML editors remain the validation authority. Missing optional files
        are permitted; missing required files are not.
        """
        if self._loading_category or self._loaded_files is None:
            return

        status: dict[str, str] = {}
        for binding in self._loaded_files.configs:
            tab = self.config_tabs[binding.meta.suffix]
            missing_required = isinstance(tab.settings_panel, MissingSettingsPanel) and binding.meta.mandatory
            needs_repair = missing_required or tab.is_in_recovery or tab.error_count > 0
            status[binding.meta.suffix] = "RECOVERY" if needs_repair else "VALID"
        self.config_status = status
        self._publish_config_status()

    def _publish_config_status(self) -> None:
        """Update single-profile Build access and report overall configuration health."""
        clean = self.is_config_clean()
        category = self.category_combo.currentText()
        needing_repair = self.configurations_requiring_repair()

        if clean:
            self.build_tab.set_profile_build_availability(True)
            message = f"Configuration valid: {category} — Build available."
            severity = MessageSeverity.SUCCESS
        else:
            names = ", ".join(needing_repair)
            reason = (
                f"Build unavailable: correct {names} configuration."
                if len(needing_repair) == 1
                else f"Build unavailable: correct {names} configurations."
                if needing_repair
                else "Build unavailable: configuration status is incomplete."
            )
            self.build_tab.set_profile_build_availability(False, reason)
            if needing_repair:
                label = "Configuration error" if len(needing_repair) == 1 else "Configuration errors"
                message = f"{label}: {category} — {names}. Build disabled."
            else:
                message = f"Configuration status incomplete: {category} — Build disabled."
            severity = MessageSeverity.ERROR

        # This is published after all editor states have been collected.
        # A zero duration keeps the summary visible until another status arrives.
        self.status_service.publish("Config", message, severity, duration_ms=0)

    def is_config_clean(self) -> bool:
        """Whether every configuration for the loaded category is acceptable."""
        return (
            self._loaded_files is not None
            and len(self.config_status) == len(self._loaded_files.configs)
            and all(state == "VALID" for state in self.config_status.values())
        )

    def configurations_requiring_repair(self) -> list[str]:
        """Return display names of configurations currently requiring correction."""
        return [meta.title for meta in self.meta
                if self.config_status.get(meta.suffix) == "RECOVERY"]

    def _on_category_changed(self, _index: int) -> None:
        if self._loading_category:
            return
        profile_name = self.category_combo.currentData()
        if not profile_name:
            return
        self._loading_category = True
        try:
            success = self.session.switch_to(profile_name, editors=self.config_tabs.values(),
                load=self._load_category, )
            if not success:
                self._restore_category_selection()
                self._sync_build_profile(self.session.current)
        except Exception as exc:
            self._restore_category_selection()
            self._sync_build_profile(self.session.current)
            QMessageBox.critical(self, "Unable to switch category", str(exc))
        finally:
            self._loading_category = False
            self._refresh_config_status()

    def _on_build_profile_changed(self, profile_name: str) -> None:
        """Select the category represented by a user-selected Build profile.

        The catalog owns ImportanceRank's profile/category relationship. Reuse
        the existing category-switching path so unsaved edits are handled there.
        """
        if profile_name not in self.choices_by_name:
            return
        index = self.category_combo.findData(profile_name)
        if index >= 0 and index != self.category_combo.currentIndex():
            self.category_combo.setCurrentIndex(index)

    def _restore_category_selection(self) -> None:
        current = self.session.current
        with QSignalBlocker(self.category_combo):
            self.category_combo.setCurrentIndex(
                self.category_combo.findData(current) if current is not None else -1)

    def _sync_build_profile(self, profile_name: str | None) -> None:
        """Reflect the active category in Build without emitting a selection event."""
        if not profile_name:
            return
        combo = self.build_tab.profile_combo
        index = combo.findText(profile_name)
        if index >= 0:
            with QSignalBlocker(combo):
                combo.setCurrentIndex(index)

    def _on_tab_exited(self, tab: QWidget) -> None:
        """Recheck on leaving Build, including cancelled or no-op builds."""
        if tab is self.build_tab:
            self.refresh_results()
            self._refresh_rebuild_status()

    def _refresh_rebuild_status(self, _saved_path: Path | None = None) -> None:
        """Compare current YAML tab files to the Model viewer's CSV artifact.

        This is an approximate freshness indicator, not LiteBuild dependency
        analysis. Missing optional YAML files are not considered inputs.
        """
        files = self._loaded_files
        if files is None:
            self.explain_output.set_rebuild_required(None)
            return

        output = files.results.explain
        try:
            if not output.is_file():
                self.explain_output.set_rebuild_required(True)
                return
            output_mtime = output.stat().st_mtime
            for binding in files.configs:
                if not binding.path.is_file():
                    if binding.meta.mandatory:
                        self.explain_output.set_rebuild_required(None)
                        return
                    continue
                if binding.path.stat().st_mtime > output_mtime:
                    self.explain_output.set_rebuild_required(True)
                    return

            # The project-wide reference YAML also participates in the comparison.
            separation = self.resolver.config_dir / "tier_separation.yml"
            if separation.is_file() and separation.stat().st_mtime > output_mtime:
                self.explain_output.set_rebuild_required(True)
                return
        except OSError:
            self.explain_output.set_rebuild_required(None)
            return

        self.explain_output.set_rebuild_required(False)

    def refresh_results(self) -> None:
        """View whatever output files already exist; never run LiteBuild."""
        if self._loaded_files is None:
            return
        outcomes = self.results_loader.refresh(self._loaded_files.results)
        for outcome in outcomes:
            panel = self.explain_output if outcome.name == "explain" else self.tiers_output
            panel.set_result(outcome)
        for outcome in outcomes:
            if outcome.status == LoadStatus.ERROR:
                QMessageBox.warning(self, "Unable to read CSV", f"{outcome.path}\n{outcome.error}")

    def _on_build_finished(self, exit_code: int) -> None:
        """Refresh any existing results after a successful profile build."""
        if exit_code == 0:
            self.refresh_results()
        self._refresh_rebuild_status()


class ReadOnlyYamlPanel(QWidget):
    """Display a project-wide YAML reference without allowing edits."""

    def __init__(self, path: Path) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(QLabel(f"Project configuration: {path.name}"))
        self.editor = YamlCodeEditor(self)
        self.editor.setReadOnly(True)
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        layout.addWidget(self.editor, stretch=1)
        self._highlighter = YamlSyntaxHighlighter(self.editor.document())
        try:
            self.editor.setPlainText(path.read_text(encoding="utf-8"))
        except OSError as exc:
            self.editor.setPlainText(f"Cannot read project-wide configuration:\n{path}\n\n{exc}")

    def has_unsaved_changes(self) -> bool:
        return False

    def save_if_dirty(self) -> bool:
        return True


class MissingSettingsPanel(QWidget):
    """Non-editable placeholder for an absent required or optional YAML file.

    Missing files are never created automatically; future GeoFramework template
    creation may turn these into editable configurations.
    """

    def __init__(self, path: Path, *, mandatory: bool) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        label = "Required configuration is missing" if mandatory else ("Optional configuration not "
                                                                       "present")
        layout.addWidget(QLabel(f"{label}:\n{path}"))
        layout.addStretch(1)

    def has_unsaved_changes(self) -> bool:
        return False

    def save_if_dirty(self) -> bool:
        return True


class RankSettingsPanel(YamlSettingsPanelBase):
    """Use the generic YAML editor with one ImportanceRank schema."""

    def __init__(self, path: Path, schema, parent=None) -> None:
        super().__init__(path, None, validator=ConfigLoader(schema=schema),
            domain="Settings", parent=parent, )
