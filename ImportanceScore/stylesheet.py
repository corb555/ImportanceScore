from string import Template

HIGHLIGHT_REGION = "QLabel {" \
                   "  background-color: #556a82;" \
                   "  color: palette(highlighted-text);" \
                   "  border-radius: 4px;" \
                   "  padding: 5px 9px;" \
                   "  font-weight: 500;" \
                   "  font-size: 14px;" \
                   "}"

STYLE_COLORS = {
    "bg": "#202224", "panel_bg": "#2b2d2f", "control_bg": "#252729", "button_bg": "#556a82",
    "hover_bg": "#323538", "pressed_bg": "#292b2d", "border": "#3b3e41", "text": "#d9dbdd",
    "text_muted": "#8f9498",

    "accent": "#596778", "accent_muted": "#556a82", "accent_hover": "#67A7F3",

    # Shared build/job status colors.
    "status_complete": "#93ad93", "status_active": "#7da4cc", "status_upcoming": "#d9dbdd",
    "status_failed": "#c45858",

    "hero_bg": "#263342", "hero_border": "#3F6F9F",
}

LW_STYLE_TEMPLATE = Template("""
            /* ---------------------------------------------------------
             * LandWeaver dark UI
             * Small shared palette: hierarchy comes from spacing,
             * surface tone, and restrained amber accents.
             * --------------------------------------------------------- */

            QGroupBox {
                font-weight: 600;
                border: 1px solid $border;
                border-radius: 6px;
                margin-top: 10px;
                padding-top: 8px;
                background: $panel_bg;
                color: $text;
            }

            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
                color: $text;
            }

            QLabel {
                color: $text;
            }

            /* Shared build/job state styling. Set the dynamic property
             * buildStatus to complete, active, upcoming, or failed.
             */
            QLabel[buildStatus="complete"] {
                color: $status_complete;
            }

            QLabel[buildStatus="active"] {
                color: $status_active;
                font-weight: 600;
            }

            QLabel[buildStatus="upcoming"] {
                color: $status_upcoming;
            }

            QLabel[buildStatus="failed"] {
                color: $status_failed;
                font-weight: 600;
            }

            QLabel#navigationSectionHint,
            QLabel#configPathLabel {
                color: $text_muted;
                font-size: 11px;
            }

            QLabel#configPathLabel {
                font-style: italic;
            }

            QLabel#imagePreviewLabel {
                background: $bg;
                color: $text;
                border: none;
            }

            QStatusBar#mainStatusBar {
                color: $text;
                font-size: 13px;
                font-weight: 600;
                padding: 4px 9px;
            }

            QStatusBar#mainStatusBar::item {
                border: none;
            }

            QLineEdit,
            QPlainTextEdit,
            QComboBox {
                background: $control_bg;
                color: $text;
                border: 1px solid $border;
                border-radius: 6px;
                padding: 5px 7px;
                font-size: 13px;
                selection-background-color: $accent;
                selection-color: $text;
            }

            QLineEdit:hover,
            QPlainTextEdit:hover,
            QComboBox:hover {
                background: $hover_bg;
            }

            QLineEdit:focus,
            QPlainTextEdit:focus,
            QComboBox:focus {
                border-color: $accent;
            }

            QLineEdit:disabled,
            QPlainTextEdit:disabled,
            QComboBox:disabled {
                background: $pressed_bg;
                color: $text_muted;
            }

            QComboBox::drop-down {
                border: none;
                width: 22px;
            }

            QComboBox QAbstractItemView {
                background: $control_bg;
                color: $text;
                border: 1px solid $border;
                selection-background-color: $accent;
                selection-color: $text;
                outline: 0;
            }

            QPushButton {
                background: $button_bg;
                color: $text;
                border: 1px solid $border;
                border-radius: 6px;
                padding: 5px 11px;
            }
            
            QPushButton:hover {
                background: $hover_bg;
                border-color: $accent;
            }
            
            QPushButton:pressed {
                background: $pressed_bg;
            }

            QPushButton:focus {
                border-color: $accent;
            }

            QPushButton:disabled {
                background: $pressed_bg;
                color: $text_muted;
            }

            QProgressBar {
                border: 1px solid $border;
                border-radius: 5px;
                background: $control_bg;
                color: $text;
                text-align: center;
            }

            QProgressBar::chunk {
                background: $accent;
                border-radius: 4px;
            }

            QSlider::groove:horizontal {
                height: 4px;
                background: $border;
                border-radius: 2px;
            }

            QSlider::sub-page:horizontal {
                background: $accent;
                border-radius: 2px;
            }

            QSlider::add-page:horizontal {
                background: $border;
                border-radius: 2px;
            }

            QSlider::handle:horizontal {
                background: $accent_hover;
                border: 1px solid $accent_hover;
                width: 14px;
                height: 14px;
                margin: -5px 0;
                border-radius: 7px;
            }

            QSlider::handle:horizontal:hover {
                background: $accent;
                border-color: $accent;
            }

            QTableWidget,
            QTableView {
                background-color: $control_bg;
                alternate-background-color: $panel_bg;
                color: $text;
                gridline-color: $border;
                border: 1px solid $border;
                border-radius: 5px;
                selection-background-color: $accent_muted;
                selection-color: $text;
                outline: 0;
            }

            QTableWidget::item,
            QTableView::item {
                padding: 2px 5px;
                border: none;
            }

            QTableWidget#paletteColorTable {
                border-radius: 0;
                gridline-color: $border;
            }

            QTableWidget#paletteColorTable::item {
                padding: 0;
                margin: 0;
            }

            QTableWidget::item:hover,
            QTableView::item:hover {
                background: $hover_bg;
            }

            QHeaderView::section {
                background-color: $panel_bg;
                color: $text;
                padding: 2px 5px;
                border: none;
                border-bottom: 1px solid $border;
                font-weight: 600;
            }

            QTableCornerButton::section {
                background-color: $panel_bg;
                border: none;
                border-bottom: 1px solid $border;
            }

            QTabBar::tab {
                background: $accent;
                color: $text;
                border: 1px solid $border;
                border-right: none;
                padding: 4px 12px;
            }

            QTabBar::tab:first {
                border-top-left-radius: 5px;
                border-bottom-left-radius: 5px;
            }

            QTabBar::tab:last {
                border-right: 1px solid $border;
                border-top-right-radius: 5px;
                border-bottom-right-radius: 5px;
            }

            QTabBar::tab:hover:!selected {
                background: $pressed_bg;
            }

            QTabBar::tab:selected {
                background: $accent;
                color: $text;
                border-color: $accent;
            }
            
            QWidget#sectionHero {
                background: $hero_bg;
                border: 2px solid $hero_border;
                border-radius: 7px;
            }
            
            QLabel#sectionHeroLabel {
                color: $text;
                font-weight: 600;
                font-size: 14px;
            }
            
            QComboBox#sectionHeroCombo {
                background: $control_bg;
                color: $text;
                border: 1px solid $accent;
                border-radius: 6px;
                padding: 6px 9px;
                font-size: 13px;
                font-weight: 600;
            }
            
            QComboBox#sectionHeroCombo:hover {
                background: $hover_bg;
                border-color: $accent_hover;
            }
            
            QComboBox#sectionHeroCombo:focus {
                border: 1px solid $accent_hover;
            }
            
            QToolButton {
                border: 1px solid #3d3d3d;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                background-color: #353535;
                color: $text_muted;  
                font-weight: bold;
                font-size: 11px;
                padding: 6px;
                text-align: left;
            }
            QToolButton:hover {
                background-color: #404040;
            }
            
            
            """)

LW_STYLE = LW_STYLE_TEMPLATE.substitute(STYLE_COLORS)
