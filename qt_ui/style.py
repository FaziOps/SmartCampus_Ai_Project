"""
qt_ui/style.py
-----------------------------------------------------------------------
Look of the Qt interface: fonts, the application stylesheet (QSS) and
line icons. The colours come from qt_ui/palette.py:
  * cool grey canvas, white cards with a hairline edge (no shadows);
  * navy ink text and ONE blue accent;
  * the only gradient is on primary actions (filled buttons and the
    selected tab), so it always means "this is the action";
  * Sitka (serif) page titles, Segoe UI interface text, Bahnschrift
    figures.
Widgets pick a style through Qt properties, e.g. a QLabel with
role="pageTitle" or a QPushButton with primary=True.
-----------------------------------------------------------------------
"""

import os
import tempfile

from PySide6.QtGui import QColor, QFont, QFontDatabase, QImage, QPalette, QPixmap

from qt_ui import palette

# Colours re-exported so the Qt modules only import this file
BACKGROUND, SURFACE, SURFACE_ALT = palette.BACKGROUND, palette.SURFACE, palette.SURFACE_ALT
HOVER, PRESSED, MIST, BORDER, CARD_EDGE = palette.HOVER, palette.PRESSED, palette.MIST, palette.BORDER, palette.CARD_EDGE
INPUT_BORDER, INK, TEXT, MUTED, SUBTLE = palette.INPUT_BORDER, palette.INK, palette.TEXT, palette.MUTED, palette.SUBTLE
NEUTRAL_MARK, PRIMARY, PRIMARY_STRONG, DEEP = palette.NEUTRAL_MARK, palette.PRIMARY, palette.PRIMARY_STRONG, palette.DEEP
AZURE, WASH, BAR_IDLE = palette.AZURE, palette.WASH, palette.BAR_IDLE
SUCCESS, SUCCESS_FILL, SUCCESS_LIGHT = palette.SUCCESS, palette.SUCCESS_FILL, palette.SUCCESS_LIGHT
DANGER, DANGER_LIGHT = palette.DANGER, palette.DANGER_LIGHT
WARNING, WARNING_FILL, WARNING_LIGHT, WARNING_EDGE = (palette.WARNING, palette.WARNING_FILL, palette.WARNING_LIGHT,
                                                      palette.WARNING_EDGE)
GRADIENT, GRADIENT_HOVER, GRADIENT_PRESSED = palette.GRADIENT, palette.GRADIENT_HOVER, palette.GRADIENT_PRESSED
TONES, STATUS_STYLES, STATUS_TONES = palette.TONES, palette.STATUS_STYLES, palette.STATUS_TONES
PRIORITY_COLOURS, BOOKING_COLOURS, SLOT_COLOURS = palette.PRIORITY_COLOURS, palette.BOOKING_COLOURS, palette.SLOT_COLOURS
TONE_FILLS = {"success": SUCCESS_FILL, "danger": DANGER, "warning": WARNING_FILL, "info": PRIMARY_STRONG,
              "neutral": MUTED}


class Fonts:
    """
    Class: Fonts
    Purpose: Font families chosen once the QApplication exists.
    """
    body = "Segoe UI"
    semibold = "Segoe UI Semibold"
    serif = "Georgia"
    figures = "Segoe UI Semibold"
    mono = "Consolas"

    @classmethod
    def setup(cls):
        """
        Function: setup
        Purpose : Pick the first installed family from each preference list.
        """
        available = set(QFontDatabase.families())

        def first(candidates, fallback):
            """
            Function: first
            Purpose : First installed family of a list, else the fallback.
            """
            return next((name for name in candidates if name in available), fallback)

        cls.body = first(("Segoe UI", "Inter", "Helvetica Neue", "Ubuntu", "DejaVu Sans", "Arial"), "Sans Serif")
        cls.semibold = first(("Segoe UI Semibold",), cls.body)
        cls.serif = first(("Sitka Heading", "Sitka Display", "Georgia", "Cambria", "DejaVu Serif"), cls.body)
        cls.figures = first(("Bahnschrift SemiBold", "Bahnschrift", "Segoe UI Semibold"), cls.semibold)
        cls.mono = first(("Cascadia Mono", "Consolas", "Menlo", "DejaVu Sans Mono", "Courier New"), "Monospace")

    @classmethod
    def font(cls, kind="body", points=10):
        """
        Function: font
        Purpose : A QFont of one of the families above.
        """
        family = {"body": cls.body, "semibold": cls.semibold, "serif": cls.serif, "figures": cls.figures,
                  "mono": cls.mono}.get(kind, cls.body)
        font = QFont(family)
        font.setPointSizeF(points)
        if kind == "semibold" and family == cls.body:
            font.setWeight(QFont.Weight.DemiBold)
        return font


def _chevron_files():
    """
    Function: _chevron_files
    Purpose : Draw the small chevrons used by combo boxes and spin boxes
              into PNG files (a stylesheet can only use image files).
    Returns : {name: path with forward slashes}
    """
    from PIL import Image, ImageDraw

    folder = os.path.join(tempfile.gettempdir(), "smart_campus_qt_icons")
    os.makedirs(folder, exist_ok=True)
    files = {}
    for name, points, colour in (("check", [(6, 12.5), (10.5, 17), (18, 8)], "#FFFFFF"),
                                 ("down", [(6, 9), (12, 15), (18, 9)], MUTED),
                                 ("down_hover", [(6, 9), (12, 15), (18, 9)], INK),
                                 ("up_small", [(6, 15), (12, 9), (18, 15)], MUTED),
                                 ("down_small", [(6, 9), (12, 15), (18, 9)], MUTED)):
        size = 96
        image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        scale = size / 24
        ImageDraw.Draw(image).line([(x * scale, y * scale) for x, y in points], fill=colour,
                                   width=int((3 if name == "check" else 2.2) * scale), joint="curve")
        path = os.path.join(folder, f"{name}.png")
        image.resize((48, 48), Image.LANCZOS).save(path)
        files[name] = path.replace("\\", "/")
    return files


def stylesheet():
    """
    Function: stylesheet
    Purpose : The application-wide QSS, built from the palette and fonts.
    """
    chevrons = _chevron_files()
    top, bottom = GRADIENT
    hover_top, hover_bottom = GRADIENT_HOVER
    press_top, press_bottom = GRADIENT_PRESSED
    gradient = f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {top}, stop:1 {bottom})"
    gradient_hover = f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {hover_top}, stop:1 {hover_bottom})"
    gradient_press = f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {press_top}, stop:1 {press_bottom})"
    f = Fonts
    return f"""
    * {{ font-family: "{f.body}"; font-size: 10pt; color: {TEXT}; }}
    QMainWindow, QWidget#Page, QWidget#PageContent, QWidget#Loading {{ background: {BACKGROUND}; }}
    QToolTip {{ background: {INK}; color: white; border: none; padding: 4px 8px; }}

    /* --- shell ---------------------------------------------------- */
    QFrame#Sidebar {{ background: {SURFACE}; border: none; border-right: 1px solid {BORDER}; }}
    QFrame#Topbar {{ background: {SURFACE}; border: none; border-bottom: 1px solid {BORDER}; }}
    QLabel#Brand {{ font-family: "{f.serif}"; font-size: 15pt; color: {INK}; }}
    QLabel#GroupLabel {{ color: {SUBTLE}; font-size: 9pt; }}
    QPushButton[nav="true"] {{ text-align: left; padding: 9px 14px; border: none; border-radius: 6px;
                               background: transparent; color: {MUTED}; }}
    QPushButton[nav="true"]:hover {{ background: {HOVER}; }}
    QPushButton[nav="true"]:checked {{ background: {MIST}; color: {INK}; font-family: "{f.semibold}"; }}
    QFrame#NavMarker {{ background: transparent; border: none; }}
    QFrame#NavMarker[active="true"] {{ background: {PRIMARY}; }}

    /* --- text roles ----------------------------------------------- */
    QLabel[role="pageTitle"] {{ font-family: "{f.serif}"; font-size: 24pt; color: {INK}; }}
    QLabel[role="subtitle"] {{ color: {MUTED}; font-size: 10.5pt; }}
    QLabel[role="cardTitle"] {{ font-family: "{f.semibold}"; font-size: 12pt; color: {INK}; }}
    QLabel[role="cardSubtitle"], QLabel[role="muted"] {{ color: {MUTED}; font-size: 9pt; }}
    QLabel[role="field"] {{ font-family: "{f.semibold}"; font-size: 9pt; color: {TEXT}; }}
    QLabel[role="statLabel"] {{ font-family: "{f.semibold}"; font-size: 9pt; color: {MUTED}; }}
    QLabel[role="metric"] {{ font-family: "{f.figures}"; font-size: 22pt; color: {INK}; }}
    QLabel[role="bigFigure"] {{ font-family: "{f.figures}"; font-size: 20pt; }}
    QLabel[role="groupLabel"] {{ font-family: "{f.semibold}"; font-size: 9.5pt; color: {MUTED}; }}
    QLabel[role="accent"] {{ font-family: "{f.semibold}"; font-size: 9pt; color: {DEEP}; }}

    /* --- surfaces ------------------------------------------------- */
    QFrame[card="true"] {{ background: {SURFACE}; border: 1px solid {CARD_EDGE}; border-radius: 10px; }}
    QFrame[card="true"] QLabel, QFrame[card="true"] QCheckBox, QFrame[card="true"] QRadioButton {{
        background: transparent; }}
    QFrame[well="true"] {{ background: {SURFACE_ALT}; border: 1px solid {BORDER}; border-radius: 8px; }}

    /* --- buttons -------------------------------------------------- */
    QPushButton {{ font-family: "{f.semibold}"; background: {SURFACE}; color: {INK};
                   border: 1px solid #C7CFDC; border-radius: 6px; padding: 8px 18px; }}
    QPushButton:hover {{ background: {HOVER}; border-color: #A9B4C6; }}
    QPushButton:pressed {{ background: {PRESSED}; }}
    QPushButton:disabled {{ color: {SUBTLE}; background: {SURFACE_ALT}; border-color: {BORDER}; }}
    QPushButton:focus {{ outline: none; border-color: {AZURE}; }}
    QPushButton[primary="true"] {{ background: {gradient}; color: white; border: none; padding: 9px 19px; }}
    QPushButton[primary="true"]:hover {{ background: {gradient_hover}; }}
    QPushButton[primary="true"]:pressed {{ background: {gradient_press}; }}
    QPushButton[primary="true"]:disabled {{ background: {palette.PRIMARY_DISABLED}; color: white; }}
    QPushButton[small="true"] {{ padding: 4px 12px; font-size: 9pt; }}

    /* --- fields --------------------------------------------------- */
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{ background: {SURFACE}; border: 1px solid {INPUT_BORDER};
        border-radius: 6px; padding: 6px 10px; selection-background-color: {WASH}; selection-color: {INK};
        min-height: 20px; }}
    QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {{ border-color: #5F6B80; }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border: 2px solid {PRIMARY};
        padding: 5px 9px; }}
    QLineEdit:disabled, QComboBox:disabled {{ background: {SURFACE_ALT}; color: {SUBTLE}; border-color: {BORDER}; }}
    QLineEdit#Search {{ background: {BACKGROUND}; border: 1px solid {BORDER}; padding: 8px 12px 8px 38px; }}
    QLineEdit#Search:focus {{ background: {SURFACE}; border: 2px solid {PRIMARY}; padding: 7px 11px 7px 37px; }}
    QComboBox::drop-down {{ border: none; width: 28px; }}
    QComboBox::down-arrow {{ image: url("{chevrons['down']}"); width: 12px; height: 12px; }}
    QComboBox::down-arrow:hover {{ image: url("{chevrons['down_hover']}"); }}
    QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url("{chevrons['up_small']}"); width: 10px; height: 10px; }}
    QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url("{chevrons['down_small']}"); width: 10px;
        height: 10px; }}
    QComboBox QAbstractItemView {{ background: {SURFACE}; border: 1px solid {BORDER}; outline: none;
        selection-background-color: {WASH}; selection-color: {DEEP}; padding: 4px; }}
    QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
        border: none; width: 18px; }}

    QSpinBox, QDoubleSpinBox {{ padding-left: 10px; padding-right: 24px; }}
    QSpinBox:focus, QDoubleSpinBox:focus {{ padding-left: 9px; padding-right: 23px; }}
    QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right;
        height: 14px; margin: 3px 4px 0 0; }}
    QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-origin: border;
        subcontrol-position: bottom right; height: 14px; margin: 0 4px 3px 0; }}

    QCheckBox, QRadioButton {{ spacing: 8px; background: transparent; }}
    QCheckBox::indicator, QRadioButton::indicator {{ width: 16px; height: 16px; background: {SURFACE};
        border: 1px solid {INPUT_BORDER}; }}
    QCheckBox::indicator {{ border-radius: 4px; }}
    QRadioButton::indicator {{ border-radius: 9px; }}
    QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color: {PRIMARY}; }}
    QCheckBox::indicator:checked {{ background: {PRIMARY}; border-color: {PRIMARY};
        image: url("{chevrons['check']}"); }}
    QRadioButton::indicator:checked {{ border: 5px solid {PRIMARY}; width: 8px; height: 8px; }}
    QSlider::groove:horizontal {{ height: 6px; background: #D6DFEE; border-radius: 3px; }}
    QSlider::sub-page:horizontal {{ background: {PRIMARY}; border-radius: 3px; }}
    QSlider::handle:horizontal {{ background: {SURFACE}; border: 2px solid {PRIMARY}; width: 14px; height: 14px;
        margin: -6px 0; border-radius: 9px; }}
    QSlider::handle:horizontal:hover {{ border-width: 3px; }}
    QProgressBar {{ background: {BAR_IDLE}; border: none; border-radius: 4px; height: 8px; text-align: center;
        color: transparent; }}
    QProgressBar::chunk {{ background: {gradient}; border-radius: 4px; }}

    /* --- tabs ----------------------------------------------------- */
    QTabWidget::pane {{ border: none; top: 0px; }}
    QTabBar {{ qproperty-drawBase: 0; }}
    QTabBar::tab {{ background: transparent; color: {MUTED}; padding: 7px 16px; margin-right: 4px;
        border-radius: 6px; margin-bottom: 12px; }}
    QTabBar::tab:hover {{ background: {MIST}; color: {INK}; }}
    QTabBar::tab:selected {{ background: {gradient}; color: white; }}

    /* --- tables and text ------------------------------------------ */
    QTreeWidget, QTextBrowser, QListWidget {{ background: {SURFACE}; border: none; outline: none; }}
    QTreeWidget {{ alternate-background-color: {SURFACE_ALT}; }}
    QTreeWidget::item {{ padding: 5px 4px; border: none; }}
    QTreeWidget::item:selected {{ background: {WASH}; color: {INK}; }}
    QTreeWidget::item:hover {{ background: {HOVER}; }}
    QHeaderView::section {{ background: {SURFACE_ALT}; color: {MUTED}; border: none;
        border-bottom: 1px solid {BORDER}; padding: 7px 6px; font-family: "{f.semibold}"; font-size: 9pt; }}
    QListWidget#Suggestions {{ border: 1px solid {BORDER}; border-radius: 8px; padding: 4px; }}
    QListWidget#Suggestions::item {{ padding: 7px 10px; border-radius: 6px; }}
    QListWidget#Suggestions::item:selected {{ background: {WASH}; color: {DEEP}; }}

    /* --- scroll bars ---------------------------------------------- */
    QScrollArea {{ background: transparent; border: none; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: #C9D2E0; border-radius: 3px; min-height: 36px; }}
    QScrollBar::handle:vertical:hover {{ background: #A9B4C6; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
    QScrollBar::handle:horizontal {{ background: #C9D2E0; border-radius: 3px; min-width: 36px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    """


def apply(application):
    """
    Function: apply
    Purpose : Fusion style, the palette (checkbox / selection colours) and
              the stylesheet for the whole application.
    """
    Fonts.setup()
    application.setStyle("Fusion")
    qt_palette = application.palette()
    for role, colour in ((QPalette.ColorRole.Window, BACKGROUND), (QPalette.ColorRole.Base, SURFACE),
                         (QPalette.ColorRole.AlternateBase, SURFACE_ALT), (QPalette.ColorRole.Text, TEXT),
                         (QPalette.ColorRole.WindowText, TEXT), (QPalette.ColorRole.Button, SURFACE),
                         (QPalette.ColorRole.ButtonText, INK), (QPalette.ColorRole.Highlight, PRIMARY),
                         (QPalette.ColorRole.HighlightedText, "#FFFFFF"), (QPalette.ColorRole.Link, PRIMARY)):
        qt_palette.setColor(role, QColor(colour))
    application.setPalette(qt_palette)
    application.setFont(Fonts.font("body", 10))
    application.setStyleSheet(stylesheet())
    palette.configure_charts()        # matplotlib fonts and neutrals (toolkit independent)


_ICON_CACHE = {}


def icon_pixmap(name, colour=MUTED, size=20, ratio=2.0):
    """
    Function: icon_pixmap
    Purpose : One of the line icons (palette.icon_image) as a
              QPixmap, drawn at twice the size so it stays sharp on
              high-DPI screens.
    """
    key = (name, colour, size, ratio)
    if key not in _ICON_CACHE:
        image = palette.icon_image(name, colour, int(size * ratio)).convert("RGBA")
        data = image.tobytes("raw", "RGBA")
        qimage = QImage(data, image.width, image.height, QImage.Format.Format_RGBA8888).copy()
        pixmap = QPixmap.fromImage(qimage)
        pixmap.setDevicePixelRatio(ratio)
        _ICON_CACHE[key] = pixmap
    return _ICON_CACHE[key]
