"""Ventana «Desinstalar Pandex…»: la lista exacta de lo que se quita, y confirmar.

La lógica está en ``pandex/desinstalar.py`` (la misma que usan ``desinstalar.sh`` y
``desinstalar.bat``). Al terminar, Pandex se cierra; la carpeta del proyecto se borra a mano.
"""

import html
import subprocess

from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)

from .. import desinstalar
from ..rutas import RAIZ, WINDOWS
from . import tema
from .actualizacion import _Hilo


def _borrar_venv_al_salir():
    """En Windows el ``.venv`` está en uso mientras Pandex corre: lo borra PowerShell unos segundos después.

    Usa ``-EncodedCommand`` y ``-LiteralPath`` con comillas simples para evitar inyección de
    metacaracteres en ``cmd.exe`` y esperar con ``Start-Sleep`` (no ``timeout``).
    """
    import base64

    objetivos = [ruta for ruta in (RAIZ / ".venv", RAIZ / ".python") if ruta.exists()]
    if not objetivos:
        return
    borrados = "; ".join(
        f"Remove-Item -LiteralPath '{str(ruta).replace(chr(39), chr(39) * 2)}' -Recurse -Force -ErrorAction SilentlyContinue"
        for ruta in objetivos
    )
    script = f"Start-Sleep -Seconds 5; {borrados}"
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    subprocess.Popen(
        ["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-EncodedCommand", encoded],
        creationflags=getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0),
        close_fds=True,
    )


class DialogoDesinstalar(QDialog):
    def __init__(self, al_terminar=None, parent=None):
        super().__init__(parent)
        self._al_terminar = al_terminar
        self._hilo = None
        self.setWindowTitle("Desinstalar Pandex")
        self.setMinimumWidth(520)

        self.titulo = QLabel("¿Desinstalar Pandex?")
        self.titulo.setProperty("rol", "titulo")
        explicacion = QLabel("Se quita todo lo que Pandex creó en tu PC. <b>Tu carpeta de cursos no se "
                             "toca</b>, ni tus archivos de OneDrive.")
        explicacion.setWordWrap(True)
        self.conservar = QCheckBox("Conservar mi configuración (config.json) para reinstalar después")
        self.conservar.setChecked(True)
        self.conservar.toggled.connect(self._mostrar_lista)
        self.borrar_personales = QCheckBox("Eliminar también mis plugins personales")
        self.borrar_personales.setChecked(False)
        self.borrar_personales.toggled.connect(self._mostrar_lista)
        self.lista = QTextBrowser()
        self.lista.setMinimumHeight(180)

        self.cancelar = QPushButton("Cancelar")
        self.cancelar.clicked.connect(self.reject)
        self.principal = QPushButton("Desinstalar")
        self.principal.setProperty("rol", "primario")
        self.principal.clicked.connect(self._desinstalar)
        botones = QHBoxLayout()
        botones.addStretch()
        botones.addWidget(self.cancelar)
        botones.addWidget(self.principal)

        caja = QVBoxLayout(self)
        caja.setContentsMargins(24, 22, 24, 18)
        caja.setSpacing(10)
        caja.addWidget(self.titulo)
        caja.addWidget(explicacion)
        caja.addWidget(self.lista, 1)
        caja.addWidget(self.conservar)
        caja.addWidget(self.borrar_personales)
        caja.addSpacing(6)
        caja.addLayout(botones)
        self._mostrar_lista()

    def showEvent(self, evento):
        super().showEvent(evento)
        tema.preparar_dialogo(self)

    def pasos(self):
        # en Linux el .venv se puede borrar aunque esté en uso; en Windows lo borra PowerShell al salir
        return desinstalar.plan(
            RAIZ,
            self.conservar.isChecked(),
            con_venv=not WINDOWS,
            borrar_personales=self.borrar_personales.isChecked(),
        )

    def _mostrar_lista(self, *_):
        partes = []
        for paso in self.pasos():
            rutas = "".join(f"<br><small>{html.escape(str(r), quote=True)}</small>" for r in paso.rutas)
            partes.append(f"• {html.escape(str(paso.nombre), quote=True)}{rutas}")
        if WINDOWS and (RAIZ / ".venv").exists():
            partes.append(f"• Entorno de Python de Pandex (.venv)<br><small>{html.escape(str(RAIZ / '.venv'), quote=True)}</small>")
        self.lista.setHtml("<br>".join(partes) or "No encontré nada que quitar.")

    def _desinstalar(self):
        pasos = self.pasos()
        self.principal.setEnabled(False)
        self.cancelar.setEnabled(False)
        self.conservar.setEnabled(False)
        self.borrar_personales.setEnabled(False)
        self.titulo.setText("Desinstalando…")
        self._hilo = _Hilo(lambda _aviso: desinstalar.ejecutar(pasos))
        self._hilo.listo.connect(self._al_desinstalar)
        self._hilo.fallo.connect(lambda texto: self._al_desinstalar([], texto))
        self._hilo.start()

    def _al_desinstalar(self, quedan, error=None):
        if WINDOWS:
            _borrar_venv_al_salir()
        self.titulo.setText("Pandex se desinstaló")
        lineas = []
        if quedan:
            lineas.append("No pude borrar (bórralo a mano):")
            lineas += [f"• {html.escape(str(r), quote=True)}" for r in quedan]
        if error:
            lineas.append(html.escape(str(error), quote=True))
        lineas.append(html.escape(str(desinstalar.como_borrar_la_carpeta(RAIZ)), quote=True))
        self.lista.setHtml("<br>".join(lineas))
        self.principal.setText("Cerrar Pandex")
        self.principal.setEnabled(True)
        self.principal.clicked.disconnect()
        self.principal.clicked.connect(self._cerrar_pandex)

    def _cerrar_pandex(self):
        self.accept()
        if self._al_terminar:
            self._al_terminar()

    def reject(self):
        if self._hilo is not None:
            return  # ya se desinstaló (o está en eso): solo queda cerrar Pandex
        super().reject()
