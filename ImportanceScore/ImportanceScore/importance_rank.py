# importance_rank.py
import argparse
from pathlib import Path
import sys

from cerberus import Validator
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor, QCloseEvent, QFont
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QLabel, QLineEdit, QVBoxLayout,
                               QPushButton, QMessageBox, QTextEdit, QHBoxLayout, QTabWidget,
                               QPlainTextEdit, QSplitter)
import yaml
from YMLEditor.yaml_reader import ConfigLoader

from LiteBuild.build_workers import BuildWorker
from LiteBuild.lite_build_controller import LiteBuildController
from csv_table import CsvTable
from custom_editor import PygmentsHighlighter
from importance_schema import (CLASSIFICATION_SCHEMA, MODEL_CONFIG_SCHEMA, GEOTIER_CONFIG_SCHEMA,
                               TEXT_WEIGHTS_SCHEMA)


# =============================================================================
#  MAIN APPLICATION WINDOW
# =============================================================================
class ImportanceRank(QMainWindow):
    def __init__(self, config_name):
        super().__init__()
        self.setWindowTitle(f"Importance Ranking Editor: {config_name}")
        self.config_name = config_name
        self.controller = LiteBuildController(config_name)

        self.config_files_meta = [
            {"suffix": "classification", "schema": CLASSIFICATION_SCHEMA, "mandatory": True},
            {"suffix": "model", "schema": MODEL_CONFIG_SCHEMA, "mandatory": True},
            {"suffix": "tiers", "schema": GEOTIER_CONFIG_SCHEMA, "mandatory": True},
            {"suffix": "item_name_weights", "schema": TEXT_WEIGHTS_SCHEMA, "mandatory": False},
            {"suffix": "sub_category_weights", "schema": TEXT_WEIGHTS_SCHEMA, "mandatory": False}]

        self.editors = {}
        self._dirty_state = {}

        self.category_input = QLineEdit()
        self.region_input = QLineEdit()  # Moved from runner_widget section
        self.load_button = QPushButton("Load")
        self.save_button = QPushButton("Save All")

        self.editor_tabs = QTabWidget()
        self.viewer_tabs = QTabWidget()

        # Runner widget UI elements (region_input is no longer here)
        self.runner_widget = QWidget()
        self.run_profile_button = QPushButton("Rank")
        self.console_output = QTextEdit()

        # --- columns to drop to the Scores table---
        hide_scores_columns = ["article_length", "item_name_score", "sub_category_score", "area",
            "wikipedia_X"]
        self.scores_tab = CsvTable()

        # --- columns to drop to the Ranks table---
        hide_ranks_columns = ["osm_category", "lon", "sub_category_score", "area", "wikipedia_X"]
        self.tiers_tab = CsvTable()

        self._setup_ui()
        self._connect_signals()

    def _setup_ui(self):
        top_layout = QHBoxLayout()
        top_layout.addWidget(QLabel("Category:"))
        top_layout.addWidget(self.category_input)
        top_layout.addWidget(QLabel("Region:"))
        top_layout.addWidget(self.region_input)
        self.load_button.setFixedWidth(120)
        top_layout.addWidget(self.load_button)
        self.save_button.setFixedWidth(120)
        top_layout.addWidget(self.save_button)

        for meta in self.config_files_meta:
            suffix = meta["suffix"]
            editor = self._create_editor_tab(suffix)
            self.editors[suffix] = editor
            self.editor_tabs.addTab(editor, suffix.replace("_", " ").title())
            self._init_dirty_state(suffix)

        runner_layout = QVBoxLayout()

        run_button_layout = QHBoxLayout()
        run_button_layout.addStretch()  # Add stretch to push the button to the right
        self.run_profile_button.setFixedWidth(120)
        run_button_layout.addWidget(self.run_profile_button)
        run_button_layout.addStretch()  # Add stretch to balance it

        runner_layout.addLayout(run_button_layout)
        runner_layout.addWidget(QLabel("Log:"))
        runner_layout.addWidget(self.console_output)
        self.runner_widget.setLayout(runner_layout)
        self.console_output.setReadOnly(True)
        self.console_output.setStyleSheet(
            "QTextEdit { background-color: #2b2b2b; color: #f0f0f0; font-family: monospace; }"
        )
        self.editor_tabs.addTab(self.runner_widget, "Rank")

        self.viewer_tabs.addTab(self.scores_tab, "Scores")
        self.viewer_tabs.addTab(self.tiers_tab, "Ranks")

        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.addWidget(self.editor_tabs)
        splitter.addWidget(self.viewer_tabs)
        splitter.setSizes([400, 300])

        main_layout = QVBoxLayout()
        main_layout.addLayout(top_layout)
        main_layout.addWidget(splitter)

        container = QWidget()
        container.setLayout(main_layout)
        self.setCentralWidget(container)

    def _init_dirty_state(self, suffix: str):
        if suffix not in self._dirty_state: self._dirty_state[suffix] = False

    def _validate_key(self, suffix: str):
        if suffix not in self._dirty_state: raise KeyError(f"Invalid key: '{suffix}'")

    def mark_dirty(self, suffix: str):
        self._validate_key(suffix)
        if not self._dirty_state[suffix]:
            self._dirty_state[suffix] = True
            index = list(self.editors.keys()).index(suffix)
            self.editor_tabs.setTabText(index, self.editor_tabs.tabText(index) + "*")

    def mark_clean(self, suffix: str):
        self._validate_key(suffix)
        if self._dirty_state[suffix]:
            self._dirty_state[suffix] = False
            index = list(self.editors.keys()).index(suffix)
            self.editor_tabs.setTabText(index, self.editor_tabs.tabText(index).rstrip("*"))

    def get_dirty(self, suffix: str) -> bool:
        self._validate_key(suffix)
        return self._dirty_state[suffix]

    def any_dirty(self) -> bool:
        return any(self._dirty_state.values())

    def _create_editor_tab(self, name: str):
        editor = QPlainTextEdit()
        font = QFont("monospace")
        editor.setFont(font)
        editor.setStyleSheet(
            "QPlainTextEdit { background-color: #272822; color: #F8F8F2; font-size: 14px; }"
            )
        PygmentsHighlighter(editor.document())
        editor.textChanged.connect(lambda name=name: self.mark_dirty(name))
        return editor

    def _connect_signals(self):
        self.load_button.clicked.connect(self.load)
        self.save_button.clicked.connect(self.save_all_files)
        self.category_input.returnPressed.connect(self.load)
        self.run_profile_button.clicked.connect(self.start_profile_build)
        self.editor_tabs.currentChanged.connect(self.on_tab_changed)
        self.controller.build_finished.connect(self.refresh_data_viewers)

        self.controller.build_started.connect(self.on_build_started)
        self.controller.build_finished.connect(self.on_build_finished)
        self.controller.build_finished.connect(self.refresh_data_viewers)  # Auto-refresh on finish
        self.controller.build_error.connect(self.on_build_error)
        self.controller.log_received.connect(self.update_console)

    def on_tab_changed(self, index: int):
        if self.any_dirty():
            reply = QMessageBox.question(
                self, "Unsaved Changes", "Save changes?", QMessageBox.Save | QMessageBox.Cancel
                )
            if reply == QMessageBox.Save: self.save_all_files()

    def get_filename(self, category: str, suffix: str) -> Path:
        return Path("config") / f"{category}_{suffix}.yml"

    def refresh_data_viewers(self):
        """Reloads the data in the bottom viewer tabs."""
        category = self.category_input.text().strip()
        region = self.region_input.text().strip()

        if not category or not region:
            QMessageBox.warning(self, "Input Error", "Please provide a Category and Region.")
            return

        base_path = Path("build") / region / "interim"

        hide_scores_columns = ["article_length", "item_name_score", "sub_category_score", "area",
            "wikipedia_X"]
        scores_file = base_path / f"{region}_{category}_score_explain.csv"
        self.scores_tab.load(scores_file, remove_columns=hide_scores_columns)

        hide_ranks_columns = ["osm_category", "lon", "sub_category_score", "area", "wikipedia_X"]
        tiers_file = base_path / f"{region}_{category}_tiers.csv"
        self.tiers_tab.load(tiers_file, remove_columns=hide_ranks_columns)

    def load(self):
        if self.any_dirty():
            reply = QMessageBox.question(
                self, "Unsaved Changes", "Save before loading?",
                QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel
                )
            if reply == QMessageBox.Save:
                if not self.save_all_files(): return
            elif reply == QMessageBox.Cancel:
                return

        for suffix in self.editors.keys():
            self.editors[suffix].setPlainText("")
            self.mark_clean(suffix)

        category = self.category_input.text().strip()
        if not category:
            print("LOAD - NO CATEGORY")
            return

        for meta in self.config_files_meta:
            suffix, schema, is_mandatory = meta["suffix"], meta["schema"], meta["mandatory"]
            editor = self.editors[suffix]
            file_name = self.get_filename(category, suffix)

            if file_name.exists():
                try:
                    print(f"Loading {file_name}")
                    loader = ConfigLoader(schema)
                    loader.read(file_name)
                    content = file_name.read_text(encoding='utf-8')
                    editor.setPlainText(content)
                except Exception as e:
                    print(f"Error {e}")
                    QMessageBox.critical(
                        self, "Validation Error", f"File '{file_name}' is invalid:\n{e}"
                        )
                    # Load content anyway so user can fix it
                    editor.setPlainText(file_name.read_text(encoding='utf-8'))
            else:
                if is_mandatory:
                    editor.setPlainText(f"# MANDATORY FILE NOT FOUND.")
                else:
                    editor.setPlainText(f"# Optional file not found.")

            self.mark_clean(suffix)

        try:
            self.refresh_data_viewers()
        except Exception as e:
            print(e)

    def save_all_files(self, prompt=True) -> bool:
        category = self.category_input.text().strip()
        region = self.region_input.text().strip()

        if not category:
            if prompt: QMessageBox.warning(self, "Input Error", "Cannot save without category.")
            return False

        any_file_saved = False

        for suffix, editor in self.editors.items():
            if self.get_dirty(suffix):
                file_name = self.get_filename(category, suffix)
                content = editor.toPlainText()
                meta = next(m for m in self.config_files_meta if m['suffix'] == suffix)
                schema = meta['schema']
                try:
                    data = yaml.safe_load(content)
                    v = Validator(schema)
                    if not v.validate(data):
                        raise ValueError(f"Schema validation failed:\n{yaml.dump(v.errors)}")
                except (yaml.YAMLError, ValueError) as e:
                    if prompt: QMessageBox.critical(
                        self, "Validation Error", f"Cannot save '{file_name}'.\n\n{e}"
                    )
                    return False
                try:
                    file_name.write_text(content, encoding='utf-8')
                    self.mark_clean(suffix)
                    any_file_saved = True # Mark that a save occurred
                except Exception as e:
                    if prompt: QMessageBox.critical(
                        self, "File Write Error", f"Could not save '{file_name}':\n{e}"
                    )
                    return False

        # If any file was successfully saved, touch the dependency  file.
        if any_file_saved:
            try:
                # This  file now represents the "last saved" time for this category's config
                marker_file = Path( f"build/{region}/interim/{region}_{category}_features.csv")
                marker_file.touch()
                print(f"--- Touched dependency: {marker_file} ---")
            except Exception as e:
                if prompt: QMessageBox.critical(self, "Marker File Error", f"Could not touch dependency marker file:\n{e}")

        return True


    def closeEvent(self, event: QCloseEvent):
        if self.controller.is_running():
            QMessageBox.warning(self, "Build in Progress", "Please wait for build to complete.")
            event.ignore();
            return
        if self.any_dirty():
            reply = QMessageBox.question(
                self, "Unsaved Changes", "Save before exiting?",
                QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel
                )
            if reply == QMessageBox.Save:
                if not self.save_all_files():
                    event.ignore()
                else:
                    event.accept()
            elif reply == QMessageBox.Discard:
                event.accept()
            else:
                event.ignore()
        else:
            event.accept()

    def start_profile_build(self):
        category, region = self.category_input.text().strip(), self.region_input.text().strip()
        if not region or not category:
            QMessageBox.warning(self, "Input Error", "Provide a valid Category and Region.");
            return
        profile_name = f"{region}_{category}"
        self._execute_build(BuildWorker, profile_name=profile_name)

    def _execute_build(self, worker_class, **kwargs):
        cli_vars = self.controller.parse_vars("")
        self.console_output.clear()
        self.controller.start_build(worker_class, cli_vars=cli_vars, **kwargs)

    def on_build_started(self):
        self._set_ui_enabled(False)

    def on_build_finished(self):
        self._set_ui_enabled(True)

    def on_build_error(self, error_message: str):
        QMessageBox.critical(self, "Build Failed", error_message)

    def update_console(self, text: str):
        self.console_output.moveCursor(QTextCursor.End)
        self.console_output.insertPlainText(text + "\n")

    def _set_ui_enabled(self, enabled: bool):
        self.run_profile_button.setEnabled(enabled)
        self.category_input.setEnabled(enabled)
        self.load_button.setEnabled(enabled)
        self.save_button.setEnabled(enabled)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    parser = argparse.ArgumentParser(description="Importance Ranking Editor")
    parser.add_argument(
        "config", help="Name of the main LiteBuild config file (e.g., 'lite_build.yml')."
        )
    args = parser.parse_args()

    window = ImportanceRank(args.config)
    window.resize(1200, 900)  # Increased height for the new panel
    window.show()
    sys.exit(app.exec())
