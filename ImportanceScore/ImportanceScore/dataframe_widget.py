from typing import List, Optional

from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout,
                               QLineEdit, QPushButton, QLabel, QMessageBox)

from ImportanceScore.dataframe_view import DataFrameView

class DataFrameWidget(QWidget):
    """
    A drop-in widget that includes the table and a search bar.
    """
    def __init__(self, parent=None, **view_kwargs):
        super().__init__(parent)
        layout = QVBoxLayout(self)

        self.view = DataFrameView(self, **view_kwargs)

        self.search_layout = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search...")
        self.search_input.textChanged.connect(self.view.reset_search)
        self.search_input.returnPressed.connect(self._on_find)

        self.find_btn = QPushButton("Find")
        self.find_btn.clicked.connect(self._on_find)

        self.search_layout.addWidget(QLabel("Find:"))
        self.search_layout.addWidget(self.search_input)
        self.search_layout.addWidget(self.find_btn)
        self.search_layout.addStretch()

        layout.addWidget(self.view)
        layout.addLayout(self.search_layout)

    def load(self, path_or_df,
             hide_columns: Optional[List[str]] = None,
             float_precision: int = 4): # <--- New Parameter
        """
        Load data into the table.
        :param float_precision: Number of decimal places for float values (default 4)
        """
        self.view.load_data(path_or_df, hide_columns=hide_columns, float_precision=float_precision)

    def clear(self):
        self.view.clear()

    def _on_find(self):
        found = self.view.find_next(self.search_input.text())
        if not found and self.search_input.text():
            QMessageBox.information(self, "Find", "No matches found.")