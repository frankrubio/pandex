"""El aspecto de Pandex: colores, tipografía y una sola hoja de estilos para toda la app.

Estilo tipo ChatGPT: neutros limpios (blanco y grises en claro; #212121 en oscuro), botón
principal negro (blanco en oscuro), botones y filtros en píldora, menús flotantes muy
redondeados y entradas suaves, con contraste WCAG AA (>= 4.5:1). Sigue el modo claro/oscuro del sistema. Todo se calcula
una vez: no hay nada animándose en segundo plano.
"""

import sys
from pathlib import Path

from PyQt6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, Qt
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QPalette

CLARO = {
    "fondo": "#FFFFFF",
    "superficie": "#FFFFFF",
    "superficie_2": "#F4F4F4",
    "borde": "#E5E5E5",
    "borde_fuerte": "#D0D0D0",
    "texto": "#0D0D0D",
    "texto_suave": "#5D5D5D",
    "acento": "#0D0D0D",
    "acento_hover": "#2F2F2F",
    "acento_suave": "#ECECEC",
    "sobre_acento": "#FFFFFF",
    "terracota": "#B44D2C",
    "exito": "#0B7A5A",
    "aviso": "#A14B08",
    "error": "#C2261C",
    "sombra": "#000000",
}

OSCURO = {
    "fondo": "#212121",
    "superficie": "#2A2A2A",
    "superficie_2": "#303030",
    "borde": "#3A3A3A",
    "borde_fuerte": "#4E4E4E",
    "texto": "#ECECEC",
    "texto_suave": "#B4B4B4",
    "acento": "#ECECEC",
    "acento_hover": "#FFFFFF",
    "acento_suave": "#3A3A3A",
    "sobre_acento": "#0D0D0D",
    "terracota": "#E6957A",
    "exito": "#4CD9A0",
    "aviso": "#F2AA61",
    "error": "#F28080",
    "sombra": "#000000",
}

FUENTE = "Segoe UI Variable Text"
FUENTE_RESPALDO = "Segoe UI"
FUENTE_TITULO = "Segoe UI Variable Display"
FUENTE_MONO = "Cascadia Mono"

_oscuro = None

# el ✓ de las casillas (QSS no sabe dibujarlo: necesita una imagen)
_UI = Path(__file__).resolve().parent.parent.parent / "assets" / "ui"


def es_oscuro():
    """True si Windows (o el sistema) está en modo oscuro."""
    if _oscuro is not None:
        return _oscuro
    app = QGuiApplication.instance()
    if app is None:
        return False
    return app.styleHints().colorScheme() == Qt.ColorScheme.Dark


def colores():
    return OSCURO if es_oscuro() else CLARO


def color(nombre):
    return QColor(colores()[nombre])


def hex_(nombre):
    """Para HTML dentro de etiquetas: ``<span style='color:{hex_("error")}'>``."""
    return colores()[nombre]


def fuente(puntos=10, peso=QFont.Weight.Normal):
    f = QFont(FUENTE)
    f.setFamilies([FUENTE, FUENTE_RESPALDO, "Inter", "Noto Sans", "Ubuntu", "DejaVu Sans"])
    f.setPointSizeF(puntos)
    f.setWeight(peso)
    return f


def fuente_titulo(puntos=15):
    f = QFont(FUENTE_TITULO)
    f.setFamilies([FUENTE_TITULO, "Inter", FUENTE_RESPALDO, "Noto Sans", "DejaVu Sans"])
    f.setPointSizeF(puntos)
    f.setWeight(QFont.Weight.DemiBold)
    return f


def fuente_mono(puntos=9.5):
    f = QFont(FUENTE_MONO)
    f.setFamilies([FUENTE_MONO, "Consolas", "DejaVu Sans Mono"])
    f.setStyleHint(QFont.StyleHint.Monospace)
    f.setPointSizeF(puntos)
    return f


def hoja_de_estilos(c=None):
    c = c or colores()
    return f"""
* {{ outline: none; }}
QWidget {{ color: {c['texto']}; font-size: 10pt; }}
QDialog, QWizard, QWizardPage, QMainWindow {{ background: {c['fondo']}; }}
QLabel {{ background: transparent; }}
QLabel[rol="titulo"] {{
    font-family: "{FUENTE_TITULO}", "Inter", "Segoe UI", "Noto Sans", sans-serif;
    font-size: 16.5pt; font-weight: 700;
}}
QLabel[rol="hero"] {{
    font-family: "{FUENTE_TITULO}", "Inter", "Segoe UI", "Noto Sans", sans-serif;
    font-size: 19pt; font-weight: 600;
}}
QLabel[rol="subtitulo"], QLabel[rol="suave"] {{ color: {c['texto_suave']}; }}
QLabel[rol="seccion"] {{ color: {c['texto_suave']}; font-size: 8.5pt; font-weight: 600; }}
QLabel[rol="nota"] {{ color: {c['texto_suave']}; font-size: 8.5pt; }}
QLabel[rol="exito"] {{ color: {c['exito']}; }}
QLabel[rol="error"] {{ color: {c['error']}; }}
QLabel[rol="aviso"] {{ color: {c['aviso']}; }}

QLabel[rol="chip"] {{
    background: {c['superficie_2']}; color: {c['texto_suave']};
    border: 1px solid {c['borde']}; border-radius: 11px;
    padding: 2px 9px; font-size: 8.5pt; font-weight: 600;
}}
QLabel[rol="estado_ok"] {{
    background: {c['acento_suave']}; color: {c['exito']};
    border: 1px solid {c['borde']}; border-radius: 10px;
    padding: 2px 10px; font-size: 8.5pt; font-weight: 600;
}}
QLabel[rol="estado_off"] {{
    background: {c['superficie_2']}; color: {c['texto_suave']};
    border: 1px solid {c['borde']}; border-radius: 10px;
    padding: 2px 10px; font-size: 8.5pt; font-weight: 600;
}}
QLabel[rol="codigo"], QPlainTextEdit[rol="codigo"] {{
    font-family: "{FUENTE_MONO}", "Consolas", "DejaVu Sans Mono", monospace;
    font-size: 9pt;
    background: {c['superficie_2']}; color: {c['texto']};
    border: 1px solid {c['borde']}; border-radius: 8px;
    padding: 3px 8px;
}}
QLabel[rol="miniatura"] {{
    background: {c['superficie_2']}; color: {c['texto_suave']};
    border: 1px solid {c['borde']}; border-radius: 14px;
    padding: 6px;
}}

QWidget#lateral {{ background: {c['superficie_2']}; }}
QFrame#separador {{ background: {c['borde']}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; }}

QFrame[rol="tarjeta"], QGroupBox {{
    background: {c['superficie']}; border: 1px solid {c['borde']}; border-radius: 16px;
}}
QFrame[rol="tarjeta"]:hover {{
    border-color: {c['borde_fuerte']};
}}
QFrame[rol="compositor"] {{
    background: {c['superficie_2']}; border: 1px solid {c['borde_fuerte']}; border-radius: 22px;
}}
QFrame[rol="compositor"]:hover {{
    border-color: {c['texto_suave']};
}}
QFrame[rol="burbuja_usuario"] {{
    background: {c['superficie_2']}; border: none; border-radius: 18px;
}}
QFrame[rol="burbuja_ia"] {{
    background: transparent; border: none;
}}
QFrame[rol="fila_checklist"] {{
    background: transparent; border: 1px solid transparent; border-radius: 12px;
}}
QFrame[rol="fila_checklist"]:hover {{
    background: {c['superficie_2']}; border-color: {c['borde']};
}}
QGroupBox {{ margin-top: 22px; padding: 14px 12px 10px 12px; font-weight: 600; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 4px; top: 0px; padding: 0 4px;
    color: {c['texto_suave']}; }}

QPushButton {{
    background: {c['superficie']}; color: {c['texto']};
    border: 1px solid {c['borde_fuerte']}; border-radius: 18px; padding: 7px 18px; min-height: 20px;
    font-weight: 500;
}}
QPushButton:hover {{ background: {c['superficie_2']}; }}
QPushButton:pressed {{ background: {c['acento_suave']}; }}
QPushButton:focus {{ border-color: {c['texto_suave']}; }}
QPushButton:disabled {{ color: {c['texto_suave']}; border-color: {c['borde']}; }}
/* solo el botón marcado a propósito es el principal (no el que tiene el foco), y sin
   negrita: un cambio de grosor haría que el texto no quepa en el ancho calculado */
QPushButton[rol="primario"] {{
    background: {c['acento']}; color: {c['sobre_acento']}; border-color: {c['acento']};
}}
QPushButton[rol="primario"]:hover {{ background: {c['acento_hover']}; border-color: {c['acento_hover']}; }}
QPushButton[rol="primario"]:focus {{ border-color: {c['texto']}; }}
QPushButton[rol="primario"]:disabled {{ background: {c['borde']}; border-color: {c['borde']};
    color: {c['texto_suave']}; }}

QPushButton[rol="filtro"] {{
    background: transparent; color: {c['texto_suave']};
    border: 1px solid {c['borde']}; border-radius: 16px;
    padding: 5px 14px; min-height: 18px; font-size: 9pt;
}}
QPushButton[rol="filtro"]:hover {{
    background: {c['superficie_2']}; color: {c['texto']};
}}
QPushButton[rol="filtro"]:checked, QPushButton[rol="filtro"][checked="true"] {{
    background: {c['acento_suave']}; color: {c['texto']};
    border-color: {c['acento_suave']}; font-weight: 600;
}}
QPushButton[rol="sutil"] {{
    background: transparent; color: {c['texto_suave']};
    border: none; border-radius: 12px; padding: 5px 10px; min-height: 18px;
}}
QPushButton[rol="sutil"]:hover {{
    background: {c['superficie_2']}; color: {c['texto']};
}}
QPushButton[rol="sugerencia"] {{
    background: {c['superficie']}; color: {c['texto']};
    border: 1px solid {c['borde']}; border-radius: 16px;
    padding: 8px 14px; min-height: 20px; font-size: 9.5pt; text-align: left;
}}
QPushButton[rol="sugerencia"]:hover {{
    background: {c['superficie_2']}; border-color: {c['borde_fuerte']};
}}
QPushButton[rol="enviar"] {{
    background: {c['acento']}; color: {c['sobre_acento']};
    border: none; border-radius: 17px;
    min-width: 34px; max-width: 34px; min-height: 34px; max-height: 34px;
    padding: 0px; font-size: 13pt; font-weight: 700;
}}
QPushButton[rol="enviar"]:hover {{
    background: {c['acento_hover']};
}}
QPushButton[rol="enviar"]:disabled {{
    background: {c['borde']}; color: {c['texto_suave']};
}}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTimeEdit, QPlainTextEdit, QTextEdit {{
    background: {c['superficie_2']}; border: 1px solid {c['borde']}; border-radius: 14px;
    padding: 7px 12px; selection-background-color: {c['acento']}; selection-color: {c['sobre_acento']};
}}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QTimeEdit:focus,
QPlainTextEdit:focus, QTextEdit:focus {{ border: 1px solid {c['borde_fuerte']}; background: {c['superficie']}; }}
QPlainTextEdit[rol="compositor_texto"], QPlainTextEdit[rol="compositor_texto"]:focus {{
    background: transparent; border: none; border-radius: 0px; padding: 6px 4px;
}}
QTextBrowser[rol="guia"] {{
    background: {c['superficie']}; border: 1px solid {c['borde']}; border-radius: 16px;
    padding: 14px 18px;
}}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {c['superficie']}; border: 1px solid {c['borde']};
    border-radius: 14px; padding: 6px; selection-background-color: {c['acento_suave']}; selection-color: {c['texto']}; }}

QCheckBox, QRadioButton {{ spacing: 8px; background: transparent; }}
QCheckBox::indicator, QRadioButton::indicator {{
    width: 16px; height: 16px; border: 1px solid {c['borde_fuerte']}; background: {c['superficie']};
}}
QCheckBox::indicator {{ border-radius: 5px; }}
QRadioButton::indicator {{ border-radius: 9px; }}
QCheckBox::indicator:checked {{ image: url("{(_UI / ('check-oscuro.svg' if c is OSCURO else 'check.svg')).as_posix()}"); }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ width: 0; border: none; }}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{
    background: {c['acento']}; border-color: {c['acento']};
}}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color: {c['acento']}; }}
QCheckBox[rol="checklist"] {{ spacing: 12px; font-size: 10.5pt; }}
QCheckBox[rol="checklist"]::indicator {{
    width: 20px; height: 20px; border-radius: 10px;
    border: 1.5px solid {c['borde_fuerte']}; background: {c['superficie']};
}}
QCheckBox[rol="checklist"]::indicator:checked {{
    background: {c['acento']}; border-color: {c['acento']};
    image: url("{(_UI / ('check-oscuro.svg' if c is OSCURO else 'check.svg')).as_posix()}");
}}
QCheckBox[rol="checklist"]::indicator:hover {{ border-color: {c['acento']}; }}

QSlider::groove:horizontal {{ height: 4px; background: {c['borde']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {c['acento']}; border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 16px; height: 16px; margin: -6px 0; border-radius: 8px;
    background: {c['superficie']}; border: 2px solid {c['acento']}; }}

QListWidget, QTreeWidget, QTableWidget {{
    background: {c['superficie']}; border: 1px solid {c['borde']}; border-radius: 12px;
    alternate-background-color: {c['superficie_2']}; gridline-color: {c['borde']};
}}
QListWidget::item, QTreeWidget::item {{ padding: 5px 8px; border-radius: 7px; }}
QListWidget::item:selected, QTreeWidget::item:selected, QTableWidget::item:selected {{
    background: {c['acento_suave']}; color: {c['texto']};
}}
QListWidget#navegacion {{ background: transparent; border: none; }}
QListWidget#navegacion::item {{ padding: 9px 12px; margin: 1px 0; border-radius: 10px; }}
QListWidget#navegacion::item:hover {{ background: {c['acento_suave']}; }}
QListWidget#navegacion::item:selected {{ background: {c['acento_suave']}; color: {c['texto']};
    font-weight: 600; border: none; }}
QHeaderView::section {{ background: {c['superficie_2']}; border: none;
    border-bottom: 1px solid {c['borde']}; padding: 5px 8px; font-weight: 600; }}

QProgressBar {{ background: {c['superficie_2']}; border: none; border-radius: 4px; height: 8px;
    text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {c['acento']}; border-radius: 4px; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle {{ background: {c['borde_fuerte']}; border-radius: 3px; min-height: 24px; min-width: 24px; }}
QScrollBar::handle:hover {{ background: {c['texto_suave']}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
    background: none; border: none; width: 0; height: 0; }}

QMenu {{ background: {c['superficie']}; border: 1px solid {c['borde']}; border-radius: 16px;
    padding: 6px; }}
QMenu::item {{ padding: 8px 28px 8px 12px; border-radius: 10px; background: transparent; }}
QMenu::item:selected {{ background: {c['acento_suave']}; color: {c['texto']}; }}
QMenu::item:disabled {{ color: {c['texto_suave']}; }}
QMenu::icon {{ padding-left: 10px; }}
QMenu::separator {{ height: 1px; background: {c['borde']}; margin: 5px 8px; }}
QMenu::section {{ color: {c['texto_suave']}; font-size: 8.5pt; font-weight: 600;
    padding: 6px 12px 3px 12px; background: transparent; }}

QToolTip {{ background: {c['texto']}; color: {c['fondo']}; border: none; border-radius: 8px;
    padding: 5px 9px; font-weight: 500; }}
QTabWidget::pane {{ border: 1px solid {c['borde']}; border-radius: 12px; background: {c['superficie']}; }}
QTabBar::tab {{ padding: 6px 14px; border: none; color: {c['texto_suave']}; }}
QTabBar::tab {{ border-radius: 14px; margin: 2px; }}
QTabBar::tab:selected {{ color: {c['texto']}; background: {c['acento_suave']}; }}
"""


def _paleta(c):
    p = QPalette()
    rol = QPalette.ColorRole
    for r, nombre in ((rol.Window, "fondo"), (rol.Base, "superficie"), (rol.AlternateBase, "superficie_2"),
                      (rol.Text, "texto"), (rol.WindowText, "texto"), (rol.Button, "superficie"),
                      (rol.ButtonText, "texto"), (rol.Highlight, "acento"),
                      (rol.HighlightedText, "sobre_acento"), (rol.ToolTipBase, "texto"),
                      (rol.ToolTipText, "fondo"), (rol.PlaceholderText, "texto_suave"),
                      (rol.Link, "acento")):
        p.setColor(r, QColor(c[nombre]))
    p.setColor(QPalette.ColorGroup.Disabled, rol.Text, QColor(c["texto_suave"]))
    p.setColor(QPalette.ColorGroup.Disabled, rol.ButtonText, QColor(c["texto_suave"]))
    return p


def aplicar(app, oscuro=None):
    """Estilo Fusion + paleta + hoja de estilos. ``oscuro`` fuerza el tema (capturas, pruebas)."""
    global _oscuro
    _oscuro = oscuro
    app.setStyle("Fusion")
    app.setFont(fuente(10))
    c = colores()
    app.setPalette(_paleta(c))
    app.setStyleSheet(hoja_de_estilos(c))


def seguir_al_sistema(app, al_cambiar=None):
    """Vuelve a aplicar el tema cuando Windows cambia entre claro y oscuro."""

    def cambio(_esquema):
        aplicar(app)
        if al_cambiar:
            al_cambiar()

    app.styleHints().colorSchemeChanged.connect(cambio)


# ---------- ventanas ----------

_DWMWA_USE_IMMERSIVE_DARK_MODE = 20
_DWMWA_WINDOW_CORNER_PREFERENCE = 33
_DWMWA_SYSTEMBACKDROP_TYPE = 38


def aplicar_ventana(ventana):
    """Windows 11: esquinas redondeadas y barra de título en el tema actual.

    En otros sistemas (o Windows 10, que ignora estos atributos) no hace nada.
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes

        hwnd = int(ventana.winId())
        dwm = ctypes.windll.dwmapi

        def poner(atributo, valor):
            v = ctypes.c_int(valor)
            dwm.DwmSetWindowAttribute(hwnd, atributo, ctypes.byref(v), ctypes.sizeof(v))

        poner(_DWMWA_USE_IMMERSIVE_DARK_MODE, 1 if es_oscuro() else 0)
        poner(_DWMWA_WINDOW_CORNER_PREFERENCE, 2)  # redondeadas
    except Exception:
        pass


def _animacion(ventana, propiedad, nombre):
    """Una animación por ventana y propiedad, que vive y muere con la ventana.

    No se usa ``DeleteWhenStopped``: si la ventana se destruye mientras la animación
    corre (cerrar enseguida un diálogo recién abierto), Qt la liberaría dos veces y
    la app se cerraría de golpe.
    """
    anim = getattr(ventana, nombre, None)
    if anim is None:
        anim = QPropertyAnimation(ventana, propiedad, ventana)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        setattr(ventana, nombre, anim)
    anim.stop()
    return anim


def animar_entrada(ventana, desplazamiento=10, ms=170):
    """Aparece con un fundido y un leve ascenso. Una sola vez, al abrir: no cuesta nada después."""
    final = ventana.pos()
    ventana.setWindowOpacity(0.0)
    opacidad = _animacion(ventana, b"windowOpacity", "_pandex_fundido")
    opacidad.setDuration(ms)
    opacidad.setStartValue(0.0)
    opacidad.setEndValue(1.0)
    opacidad.start()
    if desplazamiento:
        mover = _animacion(ventana, b"pos", "_pandex_ascenso")
        mover.setDuration(ms + 40)
        mover.setStartValue(final + QPoint(0, desplazamiento))
        mover.setEndValue(final)
        mover.start()


def animar_cambio_pagina(widget, ms=130):
    """Transición rápida de opacidad (130 ms, OutCubic) reutilizando el efecto en la página."""
    if widget is None:
        return
    from PyQt6.QtWidgets import QGraphicsOpacityEffect

    efecto = getattr(widget, "_pandex_efecto_opacidad", None)
    if efecto is None:
        efecto = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(efecto)
        widget._pandex_efecto_opacidad = efecto
    anim = getattr(widget, "_pandex_anim_pagina", None)
    if anim is None:
        anim = QPropertyAnimation(efecto, b"opacity", widget)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        widget._pandex_anim_pagina = anim
    anim.stop()
    efecto.setOpacity(0.0)
    anim.setDuration(ms)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.start()


def animar_menu(menu, ms=120):
    """Menú flotante que aparece con un fundido corto (como los menús de ChatGPT). Una vez, sin timers."""
    if menu is None:
        return
    try:
        menu.setWindowOpacity(0.0)
    except Exception:
        return
    anim = _animacion(menu, b"windowOpacity", "_pandex_fundido_menu")
    anim.setDuration(ms)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.start()


def poner_rol(widget, rol):
    """Asigna una propiedad ``rol`` y reaplica la hoja de estilos de ese widget."""
    widget.setProperty("rol", rol)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def marcar_primario(boton):
    """El botón principal de una ventana. Vale aunque el botón ya esté a la vista."""
    poner_rol(boton, "primario")


def preparar_dialogo(dialogo):
    """Lo que todo diálogo de Pandex hace al mostrarse: barra de Windows 11 y entrada suave."""
    aplicar_ventana(dialogo)
    animar_entrada(dialogo, desplazamiento=0, ms=140)
