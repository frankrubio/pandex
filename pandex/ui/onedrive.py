"""Configuración → OneDrive (solo Linux): conectar, abrir y quitar cuentas de OneDrive."""

import html
from pathlib import Path

from PyQt6.QtCore import Qt, QThread, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import onedrive
from ..log import get_logger
from . import iconos, tema

log = get_logger("pandex.ui.onedrive")


class _Hilo(QThread):
    enlace = pyqtSignal(str)
    estado = pyqtSignal(str)
    listo = pyqtSignal(object)
    fallo = pyqtSignal(str)

    def __init__(self, conexion):
        super().__init__()
        self.conexion = conexion

    def run(self):
        try:
            self.listo.emit(self.conexion.ejecutar(self.enlace.emit, self.estado.emit))
        except onedrive.ErrorOneDrive as exc:
            self.fallo.emit(str(exc))
        except Exception as exc:  # que nunca tumbe la app
            log.exception("conectar nube rclone falló")
            self.fallo.emit(f"Algo salió mal: {exc}")


class _HiloAccion(QThread):
    listo = pyqtSignal(object)
    fallo = pyqtSignal(str)

    def __init__(self, fn):
        super().__init__()
        self._fn = fn

    def run(self):
        try:
            self.listo.emit(self._fn())
        except (onedrive.ErrorOneDrive, OSError) as exc:
            self.fallo.emit(str(exc))
        except Exception as exc:
            log.exception("operación rclone falló")
            self.fallo.emit(f"Algo salió mal: {exc}")


class DialogoConexion(QDialog):
    """Mientras inicias sesión en el navegador. Se cierra sola al terminar."""

    def __init__(self, nombre, parent=None, servicio="onedrive"):
        super().__init__(parent.window() if parent is not None else None)
        self._nombre = nombre
        self._servicio = servicio if servicio in onedrive.SERVICIOS else "onedrive"
        etiqueta = onedrive.SERVICIOS[self._servicio]
        proveedor = "Google" if self._servicio == "drive" else "Microsoft"
        self.setWindowTitle(f"Conectar {etiqueta}")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, False)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.cuenta = None
        self.error = None
        self.texto = QLabel(f"<b>Conectando «{html.escape(str(nombre))}»</b><br>Abrí tu navegador: inicia sesión con tu "
                            f"cuenta de {proveedor} y pulsa <b>Aceptar</b> en el permiso. Cuando termines, "
                            "esta ventana se cierra sola.")
        self.texto.setWordWrap(True)
        self.enlace = QLabel()
        self.enlace.setOpenExternalLinks(True)
        self.enlace.setWordWrap(True)
        self.enlace.hide()
        nota_txt = (
            "Si Google bloquea una cuenta institucional, verifica si tu universidad permite Drive externo."
            if self._servicio == "drive"
            else "Si Microsoft dice que necesitas la aprobación de un administrador, tu "
                 "universidad no deja usar apps externas con esa cuenta: usa tu cuenta "
                 "personal o pídele acceso a TI."
        )
        nota = QLabel(nota_txt)
        nota.setProperty("rol", "suave")
        nota.setWordWrap(True)
        cancelar = QPushButton("Cancelar")
        cancelar.clicked.connect(self._cancelar)
        fila = QHBoxLayout()
        fila.addStretch()
        fila.addWidget(cancelar)
        caja = QVBoxLayout(self)
        for w in (self.texto, self.enlace, nota):
            caja.addWidget(w)
        caja.addLayout(fila)
        self.resize(460, 0)

        self.conexion = onedrive.Conexion(nombre, servicio=self._servicio)
        self.hilo = _Hilo(self.conexion)
        self.hilo.enlace.connect(self._mostrar_enlace)
        self.hilo.estado.connect(self._al_estado)
        self.hilo.listo.connect(self._listo)
        self.hilo.fallo.connect(self._fallo)
        self.hilo.start()

    def _al_estado(self, mensaje):
        self.texto.setText(f"<b>Conectando «{html.escape(str(self._nombre))}»</b><br>{html.escape(str(mensaje))}")

    def _mostrar_enlace(self, url):
        url_esc = html.escape(str(url), quote=True)
        self.enlace.setText(f"¿No se abrió? <a href=\"{url_esc}\">Abre este enlace</a>.")
        self.enlace.show()
        padre = self.parentWidget()
        if padre is not None:
            padre.lower()
        self.lower()

    def _listo(self, cuenta):
        self.cuenta = cuenta
        self.accept()

    def _fallo(self, mensaje):
        self.error = mensaje
        self.reject()

    def _cancelar(self):
        self.conexion.cancelar()

    def reject(self):
        if self.hilo.isRunning():  # Esc o la X: primero cortar rclone
            self.conexion.cancelar()
            self.hilo.wait(5000)
        super().reject()


class PaginaOneDrive(QWidget):
    """Solo Linux: usa cuentas activas de tu ``rclone`` o conecta una nueva (OneDrive o Drive)."""

    def __init__(self, titulo, tarjeta, parent=None):
        super().__init__(parent)
        caja = QVBoxLayout(self)
        caja.setContentsMargins(0, 0, 0, 0)
        caja.addLayout(titulo(
            "OneDrive y Drive (solo Linux)",
            "Reutiliza cuentas activas de tu rclone sin duplicar perfiles, o conecta una nueva como carpeta.",
        ))

        self.falta = QLabel(f"<b>Falta rclone</b>, el programa que conecta OneDrive y Drive en Linux. "
                            f"Instálalo en una terminal y vuelve aquí:<br><code>{onedrive.comando_instalar()}</code>")
        self.falta.setWordWrap(True)
        self.falta.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        caja.addWidget(self.falta)

        self.marco_detectadas = tarjeta()
        caja_det = QVBoxLayout(self.marco_detectadas)
        caja_det.setContentsMargins(16, 12, 16, 12)
        caja_det.setSpacing(6)
        caja_det.addWidget(QLabel("<b>Detectadas en tu rclone (sin duplicar ni montar de golpe)</b>"))
        self.lista_detectadas = QListWidget()
        self.lista_detectadas.setMaximumHeight(92)
        self.lista_detectadas.currentRowChanged.connect(self._habilitar)
        caja_det.addWidget(self.lista_detectadas)
        fila_det = QHBoxLayout()
        self.usar_detectada = QPushButton(iconos.icono("mas"), "Usar esa carpeta")
        self.usar_detectada.clicked.connect(self._usar_detectada)
        self.elegir_carpeta_detectada = QPushButton("Elegir otra carpeta…")
        self.elegir_carpeta_detectada.clicked.connect(self._elegir_carpeta_detectada)
        fila_det.addWidget(self.usar_detectada)
        fila_det.addWidget(self.elegir_carpeta_detectada)
        fila_det.addStretch()
        caja_det.addLayout(fila_det)
        caja.addWidget(self.marco_detectadas)

        marco = tarjeta()
        interno = QVBoxLayout(marco)
        interno.setContentsMargins(16, 12, 16, 12)
        interno.setSpacing(8)
        interno.addWidget(QLabel("<b>Tus cuentas en Pandex</b>"))
        self.lista = QListWidget()
        self.lista.setMinimumHeight(105)
        self.lista.currentRowChanged.connect(self._habilitar)
        interno.addWidget(self.lista)
        self.aviso = QLabel()
        self.aviso.setWordWrap(True)
        self.aviso.hide()
        interno.addWidget(self.aviso)
        botones = QHBoxLayout()
        botones.setSpacing(10)
        self.conectar = QPushButton(iconos.icono("mas"), "Conectar nueva…")
        self.conectar.clicked.connect(self._conectar)
        self.abrir = QPushButton("Abrir carpeta")
        self.abrir.clicked.connect(self._abrir)
        self.montar = QPushButton("Montar")
        self.montar.setToolTip("Monta o desmonta la carpeta de rclone en este equipo")
        self.montar.clicked.connect(self._montar)
        self.cambiar_carpeta = QPushButton("Cambiar carpeta…")
        self.cambiar_carpeta.clicked.connect(self._cambiar_carpeta)
        self.quitar = QPushButton("Quitar")
        self.quitar.clicked.connect(self._quitar)
        for b in (self.conectar, self.abrir, self.montar, self.cambiar_carpeta, self.quitar):
            botones.addWidget(b)
        botones.addStretch()
        interno.addLayout(botones)
        caja.addWidget(marco)

        ayuda = QLabel("En Windows ya usas OneDrive y Google Drive directo como carpeta, así que esta "
                       "pestaña solo aparece en Linux. Para tus cuentas de rclone (como "
                       "<code>onedrive-personal</code> o <code>mi-drive</code>), Pandex respeta su carpeta "
                       "y solo las monta si una tarea la usa o cuando pulses «Montar».")
        ayuda.setProperty("rol", "suave")
        ayuda.setWordWrap(True)
        caja.addWidget(ayuda)
        caja.addStretch()
        self.refrescar()

    # ---------- estado ----------

    def _etiqueta_tipo(self, servicio, tipo):
        if servicio == "drive":
            return "Google Drive"
        return "OneDrive personal" if tipo == "personal" else "OneDrive trabajo o universidad"

    def refrescar(self):
        hay = onedrive.disponible()
        self.falta.setVisible(not hay)
        self.conectar.setEnabled(hay)
        actuales = onedrive.cuentas()
        vinculados_usuario = {c.remoto for c in actuales if c.origen == "usuario"}

        self.lista.clear()
        for cuenta in actuales:
            mont = onedrive.montada(cuenta)
            if mont:
                estado = "✓ montada"
            elif cuenta.origen == "usuario":
                estado = "en espera (se monta al usarla)"
            else:
                estado = "sin abrir"
            tipo_txt = self._etiqueta_tipo(cuenta.servicio, cuenta.tipo)
            origen_txt = " · tu rclone" if cuenta.origen == "usuario" else ""
            item = QListWidgetItem(f"{cuenta.nombre}  ·  {tipo_txt}{origen_txt}  ·  {estado}\n{cuenta.carpeta}")
            item.setData(Qt.ItemDataRole.UserRole, cuenta)
            self.lista.addItem(item)
        if self.lista.count():
            self.lista.setCurrentRow(0)

        self.lista_detectadas.clear()
        for rem in onedrive.remotos_rclone_usuario():
            if rem.remoto in vinculados_usuario:
                continue
            tipo_txt = self._etiqueta_tipo(rem.servicio, rem.tipo)
            carpeta_txt = rem.carpeta_montada or rem.carpeta_sugerida or f"~/{rem.remoto}"
            estado_txt = "ya montada" if rem.carpeta_montada else "sin montar (se monta al usarla)"
            item = QListWidgetItem(f"{rem.remoto}  ·  {tipo_txt}  ·  carpeta: {carpeta_txt} ({estado_txt})")
            item.setData(Qt.ItemDataRole.UserRole, rem)
            self.lista_detectadas.addItem(item)
        if self.lista_detectadas.count():
            self.lista_detectadas.setCurrentRow(0)
        self.marco_detectadas.setVisible(self.lista_detectadas.count() > 0)
        self._habilitar()

    def _elegida(self):
        item = self.lista.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _detectada_elegida(self):
        item = self.lista_detectadas.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _habilitar(self, *_):
        cuenta = self._elegida()
        hay = cuenta is not None
        for b in (self.abrir, self.montar, self.cambiar_carpeta, self.quitar):
            b.setEnabled(hay)
        if hay:
            self.montar.setText("Desmontar" if onedrive.montada(cuenta) else "Montar")
        else:
            self.montar.setText("Montar")
        hay_det = onedrive.disponible() and self._detectada_elegida() is not None
        self.usar_detectada.setEnabled(hay_det)
        self.elegir_carpeta_detectada.setEnabled(hay_det)

    def _avisar(self, texto, tipo="exito"):
        self.aviso.setText(texto)
        self.aviso.setStyleSheet(f"color: {tema.hex_(tipo)};")
        self.aviso.show()

    # ---------- acciones ----------

    def _usar_detectada(self, remoto=None):
        remoto = remoto or self._detectada_elegida()
        if remoto is None:
            return
        try:
            cuenta = onedrive.usar_remoto_usuario(remoto)
            self._avisar(
                f"✓ «{cuenta.nombre}» vinculada a {cuenta.carpeta} (se montará solo cuando la necesites)."
            )
        except (onedrive.ErrorOneDrive, OSError) as exc:
            self._avisar(str(exc), "error")
        self.refrescar()

    def _elegir_carpeta_detectada(self):
        remoto = self._detectada_elegida()
        if remoto is None:
            return
        inicial = remoto.carpeta_montada or remoto.carpeta_sugerida or str(Path.home())
        carpeta = QFileDialog.getExistingDirectory(self, f"Carpeta para «{remoto.remoto}»", inicial)
        if not carpeta:
            return
        try:
            cuenta = onedrive.usar_remoto_usuario(remoto, carpeta=carpeta)
            self._avisar(f"✓ «{cuenta.nombre}» vinculada a {cuenta.carpeta}.")
        except (onedrive.ErrorOneDrive, OSError) as exc:
            self._avisar(str(exc), "error")
        self.refrescar()

    def _conectar(self):
        opciones = ["OneDrive", "Google Drive"]
        elegido, ok = QInputDialog.getItem(
            self, "Conectar nube nueva", "¿Qué servicio quieres conectar?", opciones, 0, False
        )
        if not ok:
            return
        servicio = "drive" if elegido == "Google Drive" else "onedrive"
        vinculados = {c.remoto for c in onedrive.cuentas() if c.origen == "usuario"}
        existentes = [r for r in onedrive.remotos_rclone_usuario()
                      if r.servicio == servicio and r.remoto not in vinculados]
        if existentes:
            primero = existentes[0]
            resp = QMessageBox.question(
                self, "Ya tienes una cuenta en rclone",
                f"Ya detecté «{primero.remoto}» ({elegido}) configurada en tu rclone.\n\n"
                "¿La uso directo en Pandex para no duplicar perfiles ni volver a iniciar sesión?",
            )
            if resp == QMessageBox.StandardButton.Yes:
                self._usar_detectada(primero)
                return

        if servicio == "drive":
            sugerido = "Google Drive"
        else:
            sugerido = "Personal" if any(c.tipo != "personal" for c in onedrive.cuentas()) else "UTEC"
        nombre, ok = QInputDialog.getText(
            self, f"Conectar {elegido}",
            "¿Cómo llamamos a esta cuenta? (por ejemplo UTEC o Personal)",
            text=sugerido,
        )
        if not ok or not nombre.strip():
            return
        self.conectar.setEnabled(False)
        dialogo = DialogoConexion(nombre, self.window(), servicio=servicio)
        self._dialogo_conexion = dialogo

        def terminar(_resultado):
            self._dialogo_conexion = None
            self.conectar.setEnabled(onedrive.disponible())
            self.refrescar()
            if dialogo.cuenta is not None:
                self._avisar(f"✓ Listo: tu {elegido} «{dialogo.cuenta.nombre}» está en {dialogo.cuenta.carpeta}.")
            elif dialogo.error:
                self._avisar(dialogo.error, "error")
            dialogo.deleteLater()

        dialogo.finished.connect(terminar)
        dialogo.open()

    def _ejecutar_en_hilo(self, fn, al_terminar, al_fallar=None):
        hilos = getattr(self, "_hilos_accion", None)
        if hilos is None:
            hilos = set()
            self._hilos_accion = hilos
        for b in (self.conectar, self.abrir, self.montar, self.cambiar_carpeta, self.quitar):
            b.setEnabled(False)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        hilo = _HiloAccion(fn)
        hilos.add(hilo)

        def _fin():
            QApplication.restoreOverrideCursor()
            hilos.discard(hilo)
            hilo.deleteLater()
            self._habilitar()

        hilo.listo.connect(lambda res: (_fin(), al_terminar(res)))
        hilo.fallo.connect(lambda err: (_fin(), (al_fallar(err) if al_fallar else self._avisar(err, "error")), self.refrescar()))
        hilo.start()

    def closeEvent(self, evento):
        for hilo in list(getattr(self, "_hilos_accion", ())):
            if hilo.isRunning():
                hilo.wait(2000)
        super().closeEvent(evento)

    def _abrir(self):
        cuenta = self._elegida()
        if cuenta is None:
            return
        if not onedrive.montada(cuenta):
            def _listo(_res):
                self.refrescar()
                QDesktopServices.openUrl(QUrl.fromLocalFile(cuenta.carpeta))

            self._ejecutar_en_hilo(lambda: onedrive.montar(cuenta), _listo)
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(cuenta.carpeta))

    def _montar(self):
        cuenta = self._elegida()
        if cuenta is None:
            return
        estaba_montada = onedrive.montada(cuenta)

        def _trabajo():
            if estaba_montada:
                onedrive.desmontar(cuenta)
                return ("desmontar", onedrive.montada(cuenta))
            onedrive.montar(cuenta)
            return ("montar", False)

        def _listo(res):
            accion, sigue_montada = res
            if accion == "desmontar":
                if sigue_montada:
                    self._avisar(f"No pude desmontar «{cuenta.nombre}» (¿hay un archivo abierto ahí?).", "error")
                else:
                    self._avisar(f"✓ «{cuenta.nombre}» quedó desmontada.")
            else:
                self._avisar(f"✓ «{cuenta.nombre}» está montada.")
            self.refrescar()

        self._ejecutar_en_hilo(_trabajo, _listo)

    def _cambiar_carpeta(self):
        cuenta = self._elegida()
        if cuenta is None:
            return
        carpeta = QFileDialog.getExistingDirectory(self, f"Carpeta para «{cuenta.nombre}»", cuenta.carpeta)
        if not carpeta:
            return
        try:
            actualizada = onedrive.cambiar_carpeta(cuenta, carpeta)
            self._avisar(f"✓ Ahora «{actualizada.nombre}» usa {actualizada.carpeta}.")
        except (onedrive.ErrorOneDrive, OSError) as exc:
            self._avisar(str(exc), "error")
        self.refrescar()

    def _quitar(self):
        cuenta = self._elegida()
        if cuenta is None:
            return
        etiqueta = onedrive.SERVICIOS.get(cuenta.servicio, "OneDrive")
        if cuenta.origen == "usuario":
            cuerpo = (f"¿Dejo de usar «{cuenta.nombre}» en Pandex? Tu perfil en rclone y tus archivos "
                      f"en {etiqueta} no se tocan ni se borran.")
        else:
            cuerpo = (f"¿Desconecto «{cuenta.nombre}»? Tus archivos siguen en {etiqueta}; solo dejarán "
                      "de verse en esta PC.\n\nSi Pandex acaba de guardar archivos ahí, espera un minuto "
                      "a que terminen de subir.")
        r = QMessageBox.question(self, f"Quitar {etiqueta}", cuerpo)
        if r != QMessageBox.StandardButton.Yes:
            return
        def _listo(_res):
            self._avisar(f"Desconecté «{cuenta.nombre}».")
            self.refrescar()

        self._ejecutar_en_hilo(
            lambda: onedrive.quitar(cuenta),
            _listo,
            al_fallar=lambda err: self._avisar(f"No pude quitarla: {err}", "error"),
        )
