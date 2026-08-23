from pathlib import Path
from typing import Optional, List, Union

import pandas as pd
from PySide6.QtCore import Qt, QAbstractTableModel, QModelIndex, Signal
from PySide6.QtWidgets import (QTableView, QHeaderView, QMessageBox, QApplication, QVBoxLayout,
                               QHBoxLayout, QLineEdit, QPushButton, QLabel, QWidget)


class FastPandasModel(QAbstractTableModel):
    """
    A high-performance Qt Model for Pandas DataFrames.
    Features:
    - Direct Numpy access (Fast read)
    - In-place Pandas sorting (Fast sort)
    - Lazy loading
    """
    layout_changed_signal = Signal()

    def __init__(self, df: pd.DataFrame, float_precision: int = 4):
        super().__init__()
        self._data = df
        self._float_fmt = f"{{:.{float_precision}f}}"

    def rowCount(self, parent=QModelIndex()) -> int:
        return self._data.shape[0]

    def columnCount(self, parent=QModelIndex()) -> int:
        return self._data.shape[1]

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None

        if role == Qt.ItemDataRole.DisplayRole:
            # OPTIMIZATION: Use .iat for scalar access
            val = self._data.iat[index.row(), index.column()]

            # Simple formatter
            if isinstance(val, float):
                return self._float_fmt.format(val)
            return str(val)

        return None

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole:
            if orientation == Qt.Orientation.Horizontal:
                if 0 <= section < self._data.shape[1]:
                    return str(self._data.columns[section])
            if orientation == Qt.Orientation.Vertical:
                if 0 <= section < self._data.shape[0]:
                    return str(self._data.index[section])
        return None

    def sort(self, column: int, order: Qt.SortOrder):
        """Native Pandas Sort """
        if self._data.empty: return

        self.layoutAboutToBeChanged.emit()

        col_name = self._data.columns[column]
        ascending = (order == Qt.SortOrder.AscendingOrder)

        # Sort in-place using Quicksort
        self._data.sort_values(
            by=col_name, ascending=ascending, inplace=True, kind='quicksort', na_position='last'
        )

        self.layoutChanged.emit()
        self.layout_changed_signal.emit()

    def get_dataframe(self) -> pd.DataFrame:
        """Access the underlying modified dataframe"""
        return self._data



DEFAULT_ROW_HEIGHT = 24
DEFAULT_COLUMN_WIDTH = 120
NO_SEARCH_POSITION = 0
NO_SEARCH_TOTAL = 0



class DataFrameView(QTableView):
    """A QTableView optimized for large Pandas DataFrames."""

    search_position_changed = Signal(int, int)

    def __init__(
        self,
        parent=None,
        row_height: int = DEFAULT_ROW_HEIGHT,
        word_wrap: bool = False,
        alternating_colors: bool = True,
    ):
        """Initialize the DataFrame table view.

        Args:
            parent: Optional parent widget.
            row_height: Fixed table row height.
            word_wrap: Whether cell text should wrap.
            alternating_colors: Whether alternating row colors are enabled.
        """
        super().__init__(parent)

        self.setWordWrap(word_wrap)
        self.setAlternatingRowColors(alternating_colors)

        v_header = self.verticalHeader()
        v_header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        v_header.setDefaultSectionSize(row_height)

        self.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QTableView.SelectionMode.SingleSelection)

        self._search_results = []
        self._current_search_idx = -1
        self._last_search_text = ""

    def load_data(
        self,
        data: Union[pd.DataFrame, str, Path],
        hide_columns: Optional[List[str]] = None,
        float_precision: int = 4,
    ) -> None:
        """Load data from a DataFrame or CSV path.

        Args:
            data: Path to CSV or pandas DataFrame.
            hide_columns: Optional list of column names to drop from display.
            float_precision: Number of decimal places for float values.

        Raises:
            ValueError: If ``data`` is not a DataFrame or path-like object.
        """
        self.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)

        try:
            if isinstance(data, (str, Path)):
                df = pd.read_csv(data)
            elif isinstance(data, pd.DataFrame):
                df = data.copy()
            else:
                raise ValueError("Data must be a DataFrame or file path.")

            if hide_columns:
                df.drop(columns=hide_columns, errors="ignore", inplace=True)

            df.fillna("", inplace=True)

            model = FastPandasModel(df, float_precision=float_precision)

            self.setSortingEnabled(False)
            self.setModel(model)
            self.setSortingEnabled(True)

            h_header = self.horizontalHeader()
            h_header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
            h_header.setDefaultSectionSize(DEFAULT_COLUMN_WIDTH)
            h_header.setStretchLastSection(True)

            self.reset_search()

        except Exception as exc:
            QMessageBox.critical(self, "Error", f"Failed to load data: {exc}")

    def clear(self) -> None:
        """Clear the current table model and search state."""
        self.setModel(None)
        self.reset_search()

    def find_next(self, text: str) -> bool:
        """Find the next matching cell.

        Args:
            text: Search text.

        Returns:
            True if a match was found and selected; otherwise False.
        """
        model = self.model()
        search_text = text.strip()

        if not model or model.rowCount() == 0 or not search_text:
            self.reset_search()
            return False

        if search_text != self._last_search_text:
            self._build_search_results(search_text)

        if not self._search_results:
            self.search_position_changed.emit(NO_SEARCH_POSITION, NO_SEARCH_TOTAL)
            return False

        self._current_search_idx = (
            self._current_search_idx + 1
        ) % len(self._search_results)

        label_idx, col_name = self._search_results[self._current_search_idx]

        try:
            df = model.get_dataframe()
            row_int = df.index.get_loc(label_idx)
            col_int = df.columns.get_loc(col_name)

            index = model.index(row_int, col_int)
            if not index.isValid():
                return False

            self.setCurrentIndex(index)
            self.scrollTo(index, QTableView.ScrollHint.PositionAtCenter)
            self.setFocus()

            self.search_position_changed.emit(
                self._current_search_idx + 1,
                len(self._search_results),
            )
            return True

        except KeyError:
            self.reset_search()
            return False

    def reset_search(self) -> None:
        """Reset cached search results and current search position."""
        self._search_results = []
        self._current_search_idx = -1
        self._last_search_text = ""
        self.search_position_changed.emit(NO_SEARCH_POSITION, NO_SEARCH_TOTAL)

    def _build_search_results(self, text: str) -> None:
        """Build the cached search result list for the given text.

        Args:
            text: Search text.
        """
        model = self.model()
        if not model:
            self.reset_search()
            return

        df = model.get_dataframe()
        mask = df.astype(str).apply(
            lambda column: column.str.contains(text, case=False, na=False)
        )

        stacked_matches = mask.stack()
        self._search_results = stacked_matches[stacked_matches].index.tolist()
        self._current_search_idx = -1
        self._last_search_text = text


class ZZDataFrameWidget(QWidget):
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
