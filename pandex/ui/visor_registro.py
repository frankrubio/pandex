"""Ventana «Ver registro»: las últimas líneas de ``logs/pandex.log``, con filtro."""

import getpass
import re
from pathlib import Path
from urllib.parse import urlsplit

from PyQt6.QtGui import QColor, QSyntaxHighlighter, QTextCharFormat
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from .. import log as mod_log
from ..rutas import CONFIG_FILE, LOG_FILE
from . import iconos, tema

LINEAS = 400

_MARCA = re.compile(r"^\d{4}-(\d{2})-(\d{2}) (\d{2}):(\d{2}):(\d{2}),\d{3} ")
_MARCA_LEGIBLE = re.compile(r"^(?:\d{2}/\d{2} \d{1,2}:\d{2}:\d{2} [ap]\. m\.|\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})")
_CORREO_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_RUTA_HOME_RE = re.compile(r"(/home/)[^/\s'\"\\]+|(C:\\Users\\)[^\\\s'\"]+|(C:/Users/)[^/\s'\"]+", re.IGNORECASE)


def legible(linea):
    """``2026-10-08 19:56:01,123 [INFO]…`` → ``08/10 7:56:01 p. m. [INFO]…``"""
    m = _MARCA.match(linea)
    if not m:
        return linea
    mes, dia, h, mi, s = m.groups()
    h = int(h)
    return f"{dia}/{mes} {(h % 12) or 12}:{mi}:{s} {'a. m.' if h < 12 else 'p. m.'} {linea[m.end():]}"


def _canvas_url_config():
    import json

    try:
        datos = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        return str((datos.get("tareas") or {}).get("sync_canvas", {}).get("canvas_url") or "")
    except (OSError, ValueError, AttributeError):
        return ""


def anonimizar_para_issue(lineas, *, home=None, usuario=None, canvas_url=""):
    """Prepara las líneas del registro sin rutas personales, correos ni secretos (PRI-05)."""
    casa = str(home if home is not None else Path.home()).rstrip("/\\")
    user = str(usuario if usuario is not None else getpass.getuser()).strip()
    host_canvas = ""
    if canvas_url:
        try:
            host_canvas = (urlsplit(canvas_url).hostname or "").lower()
        except ValueError:
            host_canvas = ""
    salida = []
    for raw in lineas:
        texto = mod_log.limpiar(str(raw))
        if casa:
            texto = texto.replace(casa, "~")
            if "\\" in casa:
                texto = texto.replace(casa.replace("\\", "/"), "~")
            else:
                texto = texto.replace(casa.replace("/", "\\"), "~")
        texto = _RUTA_HOME_RE.sub(lambda m: (m.group(1) or m.group(2) or m.group(3)) + "usuario", texto)
        if host_canvas:
            texto = re.sub(re.escape(host_canvas), "canvas.ejemplo", texto, flags=re.IGNORECASE)
        texto = _CORREO_RE.sub("<correo>", texto)
        if user and len(user) >= 3:
            texto = re.sub(rf"\b{re.escape(user)}\b", "usuario", texto, flags=re.IGNORECASE)
        salida.append(texto)
    return "\n".join(salida)


class _Colores(QSyntaxHighlighter):
    """Avisos y errores resaltados; solo colorea lo que está en pantalla."""

    def __init__(self, documento):
        super().__init__(documento)
        self._formatos = {}
        for nivel, nombre in (("[WARNING]", "aviso"), ("[ERROR]", "error"), ("[CRITICAL]", "error")):
            f = QTextCharFormat()
            f.setForeground(QColor(tema.hex_(nombre)))
            self._formatos[nivel] = f
        self._suave = QTextCharFormat()
        self._suave.setForeground(QColor(tema.hex_("texto_suave")))

    def highlightBlock(self, texto):
        m = _MARCA_LEGIBLE.match(texto)
        if m:  # la fecha al inicio, más tenue
            self.setFormat(0, m.end(), self._suave)
        for nivel, formato in self._formatos.items():
            i = texto.find(nivel)
            if i >= 0:
                self.setFormat(i, len(texto) - i, formato)
                return


class VisorRegistro(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Registro de Pandex")
        self.resize(820, 500)
        self._lineas = []

        titulo = QLabel("Registro")
        titulo.setProperty("rol", "titulo")
        ayuda = QLabel("Qué hizo Pandex y por qué. Útil si algo falla.")
        ayuda.setProperty("rol", "suave")

        self.filtro = QLineEdit()
        self.filtro.setPlaceholderText("Filtrar…  (p. ej. canvas, error, el nombre de un archivo)")
        self.filtro.setClearButtonEnabled(True)
        self.filtro.textChanged.connect(self._mostrar)
        self.solo_problemas = QCheckBox("Solo avisos y errores")
        self.solo_problemas.toggled.connect(self._mostrar)
        filtros = QHBoxLayout()
        filtros.addWidget(self.filtro, 1)
        filtros.addWidget(self.solo_problemas)

        self.texto = QPlainTextEdit(readOnly=True)
        self.texto.setFont(tema.fuente_mono(9))
        self.texto.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self._colores = _Colores(self.texto.document())

        recargar = QPushButton(iconos.icono("recargar"), "Recargar")
        recargar.clicked.connect(self.cargar)
        self.copiar_issue = QPushButton("Copiar para un issue")
        self.copiar_issue.clicked.connect(self._copiar_para_issue)
        cerrar = QPushButton("Cerrar")
        cerrar.setProperty("rol", "primario")
        cerrar.clicked.connect(self.reject)
        botones = QHBoxLayout()
        botones.addWidget(recargar)
        botones.addWidget(self.copiar_issue)
        botones.addStretch()
        botones.addWidget(cerrar)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 16)
        layout.setSpacing(10)
        layout.addWidget(titulo)
        layout.addWidget(ayuda)
        layout.addLayout(filtros)
        layout.addWidget(self.texto, 1)
        layout.addLayout(botones)
        self.cargar()

    def showEvent(self, evento):
        super().showEvent(evento)
        tema.preparar_dialogo(self)

    def cargar(self):
        if not LOG_FILE.exists():
            self._lineas = []
            self.texto.setPlainText("Todavía no hay registro.")
            return
        with open(LOG_FILE, encoding="utf-8", errors="replace") as fh:
            self._lineas = fh.read().splitlines()[-LINEAS:]
        self._mostrar()

    def _lineas_filtradas(self):
        buscado = self.filtro.text().strip().lower()
        problemas = self.solo_problemas.isChecked()
        return [l for l in self._lineas
                if (not buscado or buscado in l.lower())
                and (not problemas or "[WARNING]" in l or "[ERROR]" in l or "[CRITICAL]" in l)]

    def _copiar_para_issue(self):
        lineas = [legible(l) for l in self._lineas_filtradas()]
        anonimo = anonimizar_para_issue(lineas, canvas_url=_canvas_url_config())
        portapapeles = QApplication.clipboard()
        if portapapeles is not None:
            portapapeles.setText(anonimo)
        QMessageBox.information(
            self,
            "Copiado sin datos personales",
            "Se copió el registro anonimizado al portapapeles.\nRevisa que no quede nada personal antes de pegarlo.",
        )

    def _mostrar(self, *_):
        lineas = self._lineas_filtradas()
        self.texto.setPlainText("\n".join(map(legible, lineas)) if lineas else "Nada coincide con el filtro.")
        barra = self.texto.verticalScrollBar()
        barra.setValue(barra.maximum())
