from pathlib import Path
from typing import List, Optional, Union

import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout,
                               QLineEdit, QPushButton, QLabel, QMessageBox)

from ImportanceScore.dataframe_view import DataFrameView


class DataFrameWidget(QWidget):
    """A drop-in widget that includes a DataFrame table and search bar."""

    def __init__(self, parent=None, **view_kwargs):
        """Initialize the DataFrame widget.

        Args:
            parent: Optional parent widget.
            **view_kwargs: Keyword arguments passed to ``DataFrameView``.
        """
        super().__init__(parent)

        layout = QVBoxLayout(self)

        self.view = DataFrameView(self, **view_kwargs)
        self.view.search_position_changed.connect(self._update_search_status)

        self.search_layout = QHBoxLayout()

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search...")
        self.search_input.textChanged.connect(self.view.reset_search)
        self.search_input.returnPressed.connect(self._on_find)

        self.find_btn = QPushButton("Find")
        self.find_btn.clicked.connect(self._on_find)

        self.search_status_label = QLabel("0/0")
        self.search_status_label.setMinimumWidth(48)
        self.search_status_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )

        self.search_layout.addWidget(QLabel("Find:"))
        self.search_layout.addWidget(self.search_input)
        self.search_layout.addWidget(self.find_btn)
        self.search_layout.addWidget(self.search_status_label)
        self.search_layout.addStretch()

        layout.addWidget(self.view)
        layout.addLayout(self.search_layout)

    def load(
        self,
        path_or_df: Union[pd.DataFrame, str, Path],
        hide_columns: Optional[List[str]] = None,
        float_precision: int = 4,
    ) -> None:
        """Load data into the table.

        Args:
            path_or_df: Path to CSV or pandas DataFrame.
            hide_columns: Optional list of columns to hide.
            float_precision: Number of decimal places for float values.
        """
        self.view.load_data(
            path_or_df,
            hide_columns=hide_columns,
            float_precision=float_precision,
        )

    def clear(self) -> None:
        """Clear the table."""
        self.view.clear()

    def _on_find(self) -> None:
        """Find and select the next search match."""
        search_text = self.search_input.text()
        found = self.view.find_next(search_text)

        if not found and search_text.strip():
            QMessageBox.information(self, "Find", "No matches found.")

    def _update_search_status(self, current: int, total: int) -> None:
        """Update the search status label.

        Args:
            current: Current selected match number.
            total: Total number of matches.
        """
        self.search_status_label.setText(f"{current}/{total}")