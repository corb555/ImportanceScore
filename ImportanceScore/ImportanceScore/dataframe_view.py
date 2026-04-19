from pathlib import Path
from typing import Optional, List, Union

import pandas as pd
from PySide6.QtCore import Qt, QAbstractTableModel, QModelIndex, Signal
from PySide6.QtWidgets import (QTableView, QHeaderView, QMessageBox, QApplication)


# --- 1. THE HIGH-PERFORMANCE MODEL ------------------------------------------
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
        """Native Pandas Sort (The Secret Sauce)"""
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


# --- 2. THE GENERIC VIEW (No Search Bar) ------------------------------------
class DataFrameView(QTableView):
    """
    A QTableView optimized for large Pandas DataFrames.
    """

    def __init__(
            self, parent=None, row_height: int = 24, word_wrap: bool = False,
            alternating_colors: bool = True
            ):
        super().__init__(parent)

        # Performance Settings
        self.setWordWrap(word_wrap)
        self.setAlternatingRowColors(alternating_colors)

        # Fixed Row Heights (Crucial for 25k+ rows)
        v_header = self.verticalHeader()
        v_header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        v_header.setDefaultSectionSize(row_height)

        # Selection Behavior
        self.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QTableView.SelectionMode.SingleSelection)  # or ExtendedSelection

        # Internal Search State
        self._search_results = []
        self._current_search_idx = -1

    def load_data(self, data: Union[pd.DataFrame, str, Path],
                  hide_columns: Optional[List[str]] = None,
                  float_precision: int = 4):
        """
            Load data from a DataFrame or a CSV path.
            :param data: Path to CSV or pandas DataFrame
            :param hide_columns: List of column names to drop
            """
        self.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)

        try:
            # 1. Ingest Data
            if isinstance(data, (str, Path)):
                df = pd.read_csv(data)
            elif isinstance(data, pd.DataFrame):
                df = data.copy()
            else:
                raise ValueError("Data must be a DataFrame or file path")

            # 2. Hide Columns (Drop them from the display dataframe)
            if hide_columns:
                df.drop(columns=hide_columns, errors='ignore', inplace=True)

            df.fillna("", inplace=True)

            # 3. Setup Model
            model = FastPandasModel(df, float_precision=float_precision)

            self.setSortingEnabled(False)
            self.setModel(model)
            self.setSortingEnabled(True)

            # 4. Header Config
            h_header = self.horizontalHeader()
            h_header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
            h_header.setDefaultSectionSize(120)
            h_header.setStretchLastSection(True)

            self._search_results = []
            self._current_search_idx = -1

        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to load data: {str(e)}")

    def clear(self):
        self.setModel(None)
        self._search_results = []

    def find_next(self, text: str) -> bool:
        """
        Public API to find text. Returns True if found, False otherwise.
        Decoupled from any specific UI button.
        """
        model = self.model()
        if not model or model.rowCount() == 0 or not text:
            return False

        df = model.get_dataframe()
        text = text.lower()

        # Generate Index of matches if new search
        if not self._search_results:
            mask = df.astype(str).apply(
                lambda x: x.str.contains(text, case=False, na=False)
            )
            self._search_results = mask.stack()[mask.stack()].index.tolist()

        if not self._search_results:
            return False

        # Cycle through results
        self._current_search_idx = (self._current_search_idx + 1) % len(self._search_results)
        label_idx, col_name = self._search_results[self._current_search_idx]

        try:
            # Map DataFrame Label -> Current Integer Position (because of sorting)
            row_int = df.index.get_loc(label_idx)
            col_int = df.columns.get_loc(col_name)

            index = model.index(row_int, col_int)
            if index.isValid():
                self.setCurrentIndex(index)
                self.scrollTo(index, QTableView.ScrollHint.PositionAtCenter)
                self.setFocus()
                return True
        except KeyError:
            # Index shifted or changed
            self._search_results = []

        return False

    def reset_search(self):
        """Call this when the search text changes"""
        self._search_results = []
        self._current_search_idx = -1
