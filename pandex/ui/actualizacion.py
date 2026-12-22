"""Ventana «Buscar actualizaciones»: consulta GitHub y, si quieres, actualiza Pandex.

La consulta y la copia corren en un hilo aparte: la mascota y la ventana responden
mientras tanto. Nada se descarga hasta que pulsas «Actualizar ahora». Si hay un punto de vuelta,
ofrece «Volver a la versión anterior» (spec 012).
"""

import html

from PyQt6.QtCore import Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)

from .. import actualizar, vuelta
from ..log import get_logger
from . import tema

log = get_logger("pandex.ui.actualizacion")

# hilos vivos: si cierras la ventana mientras consulta, el hilo termina tranquilo
# en vez de destruirse a medias junto con ella
_vivos = set()


class _Hilo(QThread):
    aviso = pyqtSignal(str)
    listo = pyqtSignal(object)
    fallo = pyqtSignal(str)

    def __init__(self, funcion):
        super().__init__()
        self._funcion = funcion
        _vivos.add(self)
        self.finished.connect(lambda: _vivos.discard(self))

    def run(self):
        try:
            self.listo.emit(self._funcion(self.aviso.emit))
        except (actualizar.ErrorActualizacion, vuelta.ErrorVuelta) as exc:
            self.fallo.emit(str(exc))
        except Exception:  # que nunca tumbe la app; el detalle va al registro (IU-20)
            log.exception("la actualización falló")
            self.fallo.emit("Algo salió mal y no terminé. Vuelve a intentar; si se repite, mira «Ver registro».")


class DialogoActualizacion(QDialog):
    """``reiniciar`` es la función de la app que cierra Pandex y lo vuelve a abrir.

    Con ``info`` (lo que devolvió ``actualizar.buscar()``) no vuelve a consultar GitHub. Nada se
    instala hasta pulsar «Actualizar ahora»; después reinicia solo (spec 012, ACT-01).
    """

    def __init__(self, reiniciar, parent=None, info=None):
        super().__init__(parent)
        self._reiniciar = reiniciar
        self._hilo = None
        self._info = info
        self._reiniciando = False
        self._timer_reinicio = None
        self.setWindowTitle("Actualizar Pandex")
        self.setMinimumWidth(460)

        self.titulo = QLabel("Buscando actualizaciones…")
        self.titulo.setProperty("rol", "titulo")
        self.detalle = QLabel(f"Tienes la versión {actualizar.version_local()}.")
        self.detalle.setProperty("rol", "suave")
        self.detalle.setWordWrap(True)
        self.detalle.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.detalle.setOpenExternalLinks(True)

        self.barra = QProgressBar()
        self.barra.setRange(0, 0)  # indeterminada
        self.barra.setFixedHeight(6)

        self.novedades = QTextBrowser()
        self.novedades.setOpenLinks(False)
        self.novedades.anchorClicked.connect(self._abrir_enlace)
        self.novedades.setMinimumHeight(170)
        self.novedades.hide()

        self.cerrar = QPushButton("Cerrar")
        self.cerrar.clicked.connect(self.reject)
        self.principal = QPushButton("Actualizar ahora")
        self.principal.setProperty("rol", "primario")
        self.principal.hide()

        botones = QHBoxLayout()
        pagina = QPushButton("Ver en GitHub")
        pagina.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(actualizar.URL_PAGINA)))
        botones.addWidget(pagina)
        self.volver = QPushButton("Volver a la versión anterior…")
        self.volver.setToolTip("Deshace la última actualización. Tu configuración y tus cursos no se tocan.")
        self.volver.clicked.connect(self._volver)
        self.volver.setVisible(vuelta.hay_punto())
        botones.addWidget(self.volver)
        botones.addStretch()
        botones.addWidget(self.cerrar)
        botones.addWidget(self.principal)

        caja = QVBoxLayout(self)
        caja.setContentsMargins(24, 22, 24, 18)
        caja.setSpacing(10)
        caja.addWidget(self.titulo)
        caja.addWidget(self.detalle)
        caja.addWidget(self.barra)
        caja.addWidget(self.novedades, 1)
        caja.addSpacing(6)
        caja.addLayout(botones)

        if info is None:
            self._correr(lambda _aviso: actualizar.buscar(), self._al_buscar)
        else:
            self.barra.hide()
            self._al_buscar(info)

    def showEvent(self, evento):
        super().showEvent(evento)
        tema.preparar_dialogo(self)

    # ---------- pasos ----------

    def _correr(self, funcion, al_terminar):
        self.barra.show()
        self._hilo = _Hilo(funcion)
        self._hilo.aviso.connect(self.detalle.setText)
        self._hilo.listo.connect(al_terminar)
        self._hilo.fallo.connect(self._al_fallar)
        self._hilo.start()

    def _al_buscar(self, info):
        self._info = info
        self.barra.hide()
        if not info.get("hay_nueva") or not actualizar.es_mas_nueva(info.get("remota", ""), info.get("local", "")):
            self.titulo.setText("Estás al día")
            self.detalle.setText(f"Tienes la versión más reciente ({info.get('local', actualizar.version_local())}).")
            return
        self.titulo.setText(f"Pandex {info['remota']} está disponible")
        como = ("con git (tu carpeta es un clon)" if actualizar.modo() == "git"
                else "bajando la versión nueva de GitHub")
        self.detalle.setText(
            f"Tienes la {info['local']}. Se actualiza {como}; tu configuración, tus cursos, "
            "el registro y tus tareas propias no se tocan.")
        if info["novedades"]:
            self.novedades.setMarkdown(info["novedades"])
            self.novedades.show()
        self.principal.show()
        self.principal.setDefault(True)
        self.principal.clicked.connect(self._actualizar)
        self.adjustSize()

    def _actualizar(self):
        self.principal.setEnabled(False)
        self.cerrar.setEnabled(False)
        self.volver.setEnabled(False)
        self.titulo.setText("Actualizando…")
        info = self._info
        self._correr(lambda aviso: actualizar.aplicar(avisar=aviso, info=info), self._al_actualizar)

    def _al_actualizar(self, resultado):
        self.barra.hide()
        self.cerrar.setEnabled(True)
        self.titulo.setText("¡Listo!")
        texto = "Pandex se actualizó. Reinícialo para usar la versión nueva."
        if resultado.get("respaldo"):
            texto += f"<br><small>Copia de lo reemplazado: {html.escape(str(resultado['respaldo']), quote=True)}</small>"
        self.detalle.setText(texto)
        try:
            self.principal.clicked.disconnect()
        except TypeError:
            pass
        self.principal.setText("Reiniciar Pandex")
        self.principal.setEnabled(True)
        self.principal.clicked.connect(self._reiniciar_ya)
        # ya confirmaste: reinicia solo, y así se comprueba que la versión nueva abre (ACT-05)
        self.titulo.setText("¡Listo! Reiniciando…")
        self._timer_reinicio = QTimer(self)
        self._timer_reinicio.setSingleShot(True)
        self._timer_reinicio.timeout.connect(self._reiniciar_ya)
        self._timer_reinicio.start(1500)

    def _volver(self):
        """ACT-04: con confirmación; aparta lo nuevo, no lo borra."""
        punto = vuelta.leer() or {}
        respuesta = QMessageBox.question(
            self, "Volver a la versión anterior",
            f"¿Vuelvo a la versión {punto.get('desde', 'anterior')}?\n\nTu configuración, tus cursos y tus "
            "tareas no se tocan. Lo que trajo la actualización queda apartado en la carpeta de datos.")
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        self.principal.setEnabled(False)
        self.volver.setEnabled(False)
        self.cerrar.setEnabled(False)
        self.titulo.setText("Volviendo a la versión anterior…")
        self._correr(lambda _aviso: vuelta.volver(), self._al_volver)

    def _al_volver(self, punto):
        self.barra.hide()
        self.cerrar.setEnabled(True)
        self.volver.hide()
        self.titulo.setText(f"Volviste a la versión {punto.get('desde', 'anterior')}")
        self.detalle.setText("Reinicia Pandex para usarla.")
        try:
            self.principal.clicked.disconnect()
        except TypeError:  # aún no tenía nada conectado
            pass
        self.principal.setText("Reiniciar Pandex")
        self.principal.setEnabled(True)
        self.principal.show()
        self.principal.clicked.connect(self._reiniciar_ya)

    @staticmethod
    def _abrir_enlace(url):
        if url.scheme().lower() == "https":
            QDesktopServices.openUrl(url)

    def _reiniciar_ya(self):
        if self._reiniciando:
            return
        self._reiniciando = True
        if self._timer_reinicio is not None and self._timer_reinicio.isActive():
            self._timer_reinicio.stop()
        self.accept()
        self._reiniciar()

    def _al_fallar(self, mensaje):
        self.barra.hide()
        self.cerrar.setEnabled(True)
        self.principal.setEnabled(True)
        self.volver.setEnabled(True)
        self.titulo.setText("No se pudo completar")
        self.detalle.setText(f"<span style='color:{tema.hex_('error')}'>{html.escape(str(mensaje), quote=True)}</span>")

    def reject(self):
        if self._hilo and self._hilo.isRunning() and not self.cerrar.isEnabled():
            return  # mientras copia archivos, no se cierra a medias
        super().reject()

    def closeEvent(self, evento):
        if self._hilo and self._hilo.isRunning() and not self.cerrar.isEnabled():
            evento.ignore()
            return
        super().closeEvent(evento)
