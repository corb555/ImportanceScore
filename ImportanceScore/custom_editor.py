# custom_editor.py
import re

from pygments.lexers import YamlLexer
from pygments.styles import get_style_by_name
from pygments.token import Token
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import QPlainTextEdit


MISSING_SPACE_AFTER_COLON_RE = re.compile(r":[^\s#]")
COMMENT_RE = re.compile(r"\s#")


class YamlEditor(QPlainTextEdit):
    """Simple YAML editor with syntax highlighting and basic YAML warnings."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.tab_spaces = 2  # YAML standard is 2 spaces
        PygmentsHighlighter(self.document())

    def keyPressEvent(self, event):
        """Handle editor convenience behaviors for YAML editing."""
        cursor = self.textCursor()

        # --- Feature 1: Smart Tab (Insert Spaces) ---
        if event.key() == Qt.Key_Tab:
            cursor.insertText(" " * self.tab_spaces)
            return

        # --- Feature 2: Auto-Indent on Enter ---
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            block = cursor.block()
            text = block.text()

            indentation = ""
            for char in text:
                if char == " ":
                    indentation += " "
                else:
                    break

            if text.strip().endswith(":"):
                indentation += " " * self.tab_spaces

            cursor.insertText("\n" + indentation)
            self.ensureCursorVisible()
            return

        # --- Feature 3: Smart Backspace (placeholder) ---
        if event.key() == Qt.Key_Backspace:
            pass

        super().keyPressEvent(event)


class PygmentsHighlighter(QSyntaxHighlighter):
    """A QSyntaxHighlighter that uses Pygments plus simple YAML warnings."""

    def __init__(self, parent):
        super().__init__(parent)

        self.lexer = YamlLexer()
        self.styles = {}
        style = get_style_by_name("dracula")

        for token, style_def in style:
            q_format = QTextCharFormat()
            if style_def["color"]:
                q_format.setForeground(QColor(f"#{style_def['color']}"))
            self.styles[token] = q_format

        self.error_format = QTextCharFormat()
        self.error_format.setBackground(QColor("#4a2020"))
        self.error_format.setUnderlineStyle(QTextCharFormat.WaveUnderline)
        self.error_format.setUnderlineColor(QColor("#ff5555"))

    def highlightBlock(self, text: str):
        """Highlight a single text block."""
        # --- 1. Standard Pygments Highlighting ---
        tokens = self.lexer.get_tokens_unprocessed(text)
        for index, token_type, value in tokens:
            current_format = None
            temp_token_type = token_type
            while current_format is None:
                current_format = self.styles.get(temp_token_type)
                if temp_token_type is Token:
                    break
                temp_token_type = temp_token_type.parent

            if current_format:
                self.setFormat(index, len(value), current_format)

        # --- 2. Custom YAML warnings applied AFTER Pygments ---

        stripped = text.strip()
        if not stripped or text.lstrip().startswith("#"):
            return

        # A) Odd indentation width: highlight leading spaces AND first visible char
        leading_spaces = len(text) - len(text.lstrip(" "))
        if leading_spaces % 2 != 0:
            if leading_spaces > 0:
                self.setFormat(0, leading_spaces, self.error_format)

            first_non_space = leading_spaces
            if first_non_space < len(text):
                self.setFormat(first_non_space, 1, self.error_format)

        # B) Colon without following space, e.g. "key:value"
        #    Ignore full-line comments.
        comment_match = COMMENT_RE.search(text)
        scan_text = text[:comment_match.start()] if comment_match else text

        for match in MISSING_SPACE_AFTER_COLON_RE.finditer(scan_text):
            self.setFormat(match.start(), 2, self.error_format)