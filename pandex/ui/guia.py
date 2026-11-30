"""Visor limpio de guías en Markdown para plugins y conectores."""

from pathlib import Path

from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QTextBrowser, QVBoxLayout

from . import tema


class DialogoGuia(QDialog):
    """Muestra una guía en Markdown (p. ej. README.md de un plugin) con el tema de Pandex."""

    def __init__(self, titulo, markdown_texto, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Guía · {titulo}")
        self.resize(640, 540)

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(22, 18, 22, 16)
        raiz.setSpacing(12)

        encabezado = QLabel(titulo)
        encabezado.setProperty("rol", "titulo")
        raiz.addWidget(encabezado)

        self.visor = QTextBrowser()
        self.visor.setProperty("rol", "guia")
        self.visor.setOpenLinks(False)
        self.visor.anchorClicked.connect(self._abrir_enlace)
        self.visor.setMarkdown(markdown_texto or "Este plugin aún no incluye una guía.")
        raiz.addWidget(self.visor, 1)

        pie = QHBoxLayout()
        pie.addStretch()
        cerrar = QPushButton("Cerrar")
        tema.marcar_primario(cerrar)
        cerrar.clicked.connect(self.accept)
        pie.addWidget(cerrar)
        raiz.addLayout(pie)

    @staticmethod
    def _abrir_enlace(url):
        if url.scheme().lower() == "https":
            QDesktopServices.openUrl(url)

    def showEvent(self, evento):
        super().showEvent(evento)
        tema.preparar_dialogo(self)


def abrir_archivo(titulo, ruta, respaldo="", parent=None):
    """Abre la guía desde ``ruta`` (o usa ``respaldo`` si el archivo no existe)."""
    archivo = Path(ruta) if ruta is not None else None
    texto = ""
    if archivo is not None and archivo.is_file():
        try:
            texto = archivo.read_text(encoding="utf-8")
        except OSError:
            texto = ""
    dlg = DialogoGuia(titulo, texto or respaldo, parent=parent)
    dlg.exec()
