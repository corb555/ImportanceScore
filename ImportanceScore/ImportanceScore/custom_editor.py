# custom_editor.py
from pygments.lexers import YamlLexer
from pygments.styles import get_style_by_name
from pygments.token import Token
from PySide6.QtGui import QColor, QSyntaxHighlighter, QTextCharFormat, Qt
from PySide6.QtWidgets import QPlainTextEdit


class YamlEditor(QPlainTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.tab_spaces = 2  # YAML standard is 2 spaces
        PygmentsHighlighter(self.document())

    def keyPressEvent(self, event):
        cursor = self.textCursor()

        # --- Feature 1: Smart Tab (Insert Spaces) ---
        if event.key() == Qt.Key_Tab:
            cursor.insertText(" " * self.tab_spaces)
            return

        # --- Feature 2: Auto-Indent on Enter ---
        if event.key() == Qt.Key_Return or event.key() == Qt.Key_Enter:
            # 1. Get the current line's text
            block = cursor.block()
            text = block.text()

            # 2. Calculate leading whitespace
            indentation = ""
            for char in text:
                if char == " ":
                    indentation += " "
                else:
                    break

            # 3. Check if the previous line ended with a colon (nested block)
            # If so, add one more level of indentation
            stripped = text.strip()
            if stripped.endswith(":"):
                indentation += " " * self.tab_spaces

            # 4. Insert newline + calculated indentation
            cursor.insertText("\n" + indentation)

            # Ensure the view scrolls to the cursor
            self.ensureCursorVisible()
            return

        # --- Feature 3: Smart Backspace (Un-indent) ---
        if event.key() == Qt.Key_Backspace:
            # Check if we are in leading whitespace
            # If cursor is at column 4, and previous 2 chars are spaces, delete 2 spaces.
            # (Simple implementation: just let default backspace handle it for now unless you
            # want complex un-indent)
            pass

        # Default behavior for all other keys
        super().keyPressEvent(event)


class PygmentsHighlighter(QSyntaxHighlighter):
    """A QSyntaxHighlighter that uses the Pygments library for styling."""

    def __init__(self, parent):
        super().__init__(parent)

        self.lexer = YamlLexer()
        self.styles = {}
        style = get_style_by_name('dracula')

        # Build standard Pygments styles
        for token, s in style:
            q_format = QTextCharFormat()
            if s['color']:
                q_format.setForeground(QColor(f"#{s['color']}"))
            self.styles[token] = q_format

        # --- Create Custom Error Format ---
        self.error_format = QTextCharFormat()
        # Dark Red Background to signal danger
        self.error_format.setBackground(QColor("#4a2020"))
        # Underline to make whitespace visible even if empty
        self.error_format.setUnderlineStyle(QTextCharFormat.WaveUnderline)
        self.error_format.setUnderlineColor(QColor("#ff5555"))

    def highlightBlock(self, text: str):
        """
        This method is called by Qt for each block of text to be highlighted.
        """

        # --- 1. Custom Indentation Check (Pre-Pass) ---
        # Count leading spaces
        leading_spaces = 0
        for char in text:
            if char == ' ':
                leading_spaces += 1
            else:
                break

        # If it's not a comment, not empty, and has odd spaces (1, 3, 5...)
        if text.strip() and not text.lstrip().startswith('#'):
            if leading_spaces % 2 != 0:
                # Highlight the leading whitespace in red
                self.setFormat(0, leading_spaces, self.error_format)

        # --- 2. Standard Pygments Highlighting ---
        tokens = self.lexer.get_tokens_unprocessed(text)

        for index, token_type, value in tokens:
            current_format = None
            temp_token_type = token_type
            while current_format is None:
                current_format = self.styles.get(temp_token_type)
                if temp_token_type is Token:
                    break
                temp_token_type = temp_token_type.parent

            # Apply the format if one was found
            # Note: This overwrites our error background if the token has a background color
            # but usually Pygments styles only set Foreground, so they merge nicely.
            if current_format:
                self.setFormat(index, len(value), current_format)