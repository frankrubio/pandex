"""La aplicación: une la mascota, el menú, la bandeja, el ejecutor y el reloj.

Flujo de una tarea::

    menú / reloj ─► Ejecutor.ejecutar(tarea) ─► [preparar(ctx) en la UI]
                 ─► hilo: tarea.run(ctx) ─► resultado ─► globo + ventana de informe
"""

import logging
import os
import sys
import time
from pathlib import Path

from PyQt6.QtCore import QObject, QProcess, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QMenu, QMessageBox, QSystemTrayIcon

from . import accesos, actualizar, despertador, extras, horas, onedrive, pendientes
from . import plugins as extension_loader
from . import tareas as plugins
from .rutas import PLUGINS_PERSONALES
from .config import Config
from .ejecutor import Ejecutor
from .log import get_logger
from .programador import Programador
from .rutas import RAIZ
from .tareas import TaskContext
from .ui import iconos, logo, personajes
from .ui.mascota import Mascota

DialogoActualizacion = None
HiloFondo = None
DialogoConfiguracion = None
DialogoCodexPets = None
DialogoInforme = None
VisorRegistro = None

_CLASES_UI = {
    "DialogoActualizacion": (".ui.actualizacion", "DialogoActualizacion"),
    "HiloFondo": (".ui.actualizacion", "_Hilo"),
    "DialogoConfiguracion": (".ui.configuracion", "DialogoConfiguracion"),
    "DialogoCodexPets": (".ui.configuracion", "DialogoCodexPets"),
    "DialogoInforme": (".ui.informe", "DialogoInforme"),
    "VisorRegistro": (".ui.visor_registro", "VisorRegistro"),
}


def _clase_ui(nombre):
    """Carga una clase de UI bajo demanda, respetando mocks puestos en este módulo."""
    actual = globals()[nombre]
    if actual is not None:
        return actual
    modulo_rel, attr = _CLASES_UI[nombre]
    import importlib

    modulo = importlib.import_module(modulo_rel, __package__)
    return getattr(modulo, attr)

log = get_logger("pandex.app")

PENDIENTES_CADA = 10 * 60 * 1000  # ms
ESPERA_AL_SALIR = 5000  # ms: lo que se espera a una tarea cancelada antes de cerrar (ROB-06)
SALIR_TRAS = 9000  # ms: lo justo para leer el último globo
PROGRESO_CADA = 0.25  # s: el globo de avance se refresca como mucho 4 veces por segundo
REVISAR_TRAS = 45_000          # ms tras abrir: la primera revisión no frena el arranque
REVISAR_CADA = 24 * 3600_000   # ms: una consulta pequeña a GitHub al día, como mucho
ESTRENAR_TRAS = 20_000         # ms tras abrir una versión nueva: limpiar lo que ya no se usa


class PandexApp(QObject):
    _disparo_programado = pyqtSignal(str)
    _error_inesperado = pyqtSignal(str)  # puede venir de cualquier hilo (pandex/errores.py)

    def __init__(self, qapp, salir_al_terminar=False):
        super().__init__()
        self.qapp = qapp
        # lo abrió el sistema a la hora de una tarea: la hace y se cierra (modo «a la hora»)
        self.salir_al_terminar = salir_al_terminar
        self.config = Config()
        extension_loader.sembrar_conectores(PLUGINS_PERSONALES)
        self.tareas = plugins.descubrir()
        personales = extension_loader.descubrir_personales(PLUGINS_PERSONALES)
        ids = {t.id for t in self.tareas}
        self.tareas.extend(t for t in personales if t.id not in ids)
        self._dialogos = []
        self._ultimo_progreso = 0.0
        self.servidor = None  # canal de instancia única (lo pone main.py)
        self._nueva = None    # la versión nueva que encontró la revisión diaria

        self.mascota = Mascota(self.config)
        self.mascota.menu_pedido.connect(self._abrir_menu)
        self.mascota.al_clic = self._clic_en_mascota
        self._error_inesperado.connect(self._decir_error, Qt.ConnectionType.QueuedConnection)

        self.ejecutor = Ejecutor(self.config)
        self.ejecutor.iniciada.connect(self._tarea_iniciada)
        self.ejecutor.decir.connect(self.mascota.decir)
        self.ejecutor.progreso.connect(self._tarea_progreso)
        self.ejecutor.terminada.connect(self._tarea_terminada)

        # el reloj corre en otro hilo: la señal trae el disparo de vuelta a la UI
        self.programador = Programador(self.config, self._disparo_programado.emit)
        self._disparo_programado.connect(self._ejecutar_por_id, Qt.ConnectionType.QueuedConnection)
        self.programador.montar(self.tareas)
        self.programador.iniciar()

        self._logo = None
        self.aplicar_logo()
        self._crear_bandeja()

    # ---------- errores inesperados (ROB-01) ----------

    def avisar_error(self, texto):
        """Lo llama ``errores.atender`` desde el hilo que sea."""
        self._error_inesperado.emit(texto)

    def _decir_error(self, texto):
        self.mascota.set_estado("error", 4)
        self.mascota.decir(texto, tipo="error", segundos=10)

    # ---------- arranque ----------

    def iniciar(self):
        # lo que dejaron versiones anteriores (una actualización por ZIP no borra nada)
        actualizar.limpiar_obsoletos()
        self.mascota.show()
        self.mascota.raise_()
        nombre = self.config.mascota.get("nombre", "Pandex")
        log.info("Pandex iniciado con %d tarea(s)%s", len(self.tareas),
                 " (a la hora de una tarea)" if self.salir_al_terminar else "")
        self._abrir_onedrive()
        # tareas programadas que se perdieron con la PC apagada: al abrir y cada 10 min
        # (también cubre la PC suspendida, que el reloj interno no ve)
        self._reloj_pendientes = QTimer(self)
        self._reloj_pendientes.timeout.connect(self._ponerse_al_dia)
        self._reloj_pendientes.start(PENDIENTES_CADA)
        QTimer.singleShot(3000 if not self.salir_al_terminar else 500, self._ponerse_al_dia)
        if self.salir_al_terminar:
            self.mascota.decir(f"¡{horas.saludo()}! Vengo a hacer lo que toca y me voy.")
            return
        from . import vuelta

        devuelta = vuelta.aviso_pendiente()  # ACT-05: la versión nueva no abrió y volví sola
        if devuelta:
            self.mascota.decir(devuelta + " Si se repite, mira «Ver registro».", tipo="error", segundos=15)
        elif self.config.recuperada == "copia":  # ROB-02: config.json estaba dañado
            self.mascota.decir("Tu configuración estaba dañada. Recuperé la última copia buena; revisa que "
                               "todo esté como lo dejaste.", tipo="error", segundos=15)
        elif self.config.recuperada == "fabrica":
            self.mascota.decir("Tu configuración estaba dañada y no tenía copia. Empecé de cero: vamos a "
                               "configurar Canvas otra vez.", tipo="error", segundos=15)
        else:
            self.mascota.decir(f"¡{horas.saludo()}! Soy {nombre}. Clic derecho para ver lo que puedo hacer.")
        QTimer.singleShot(1500, self._primera_vez)
        QTimer.singleShot(ESTRENAR_TRAS, self._estrenar_version)
        # revisar actualizaciones: un disparo al rato de abrir y luego uno al día
        self._reloj_actualizaciones = QTimer(self)
        self._reloj_actualizaciones.timeout.connect(self._revisar_actualizaciones)
        self._reloj_actualizaciones.start(REVISAR_CADA)
        QTimer.singleShot(REVISAR_TRAS, self._revisar_actualizaciones)

    def _ponerse_al_dia(self):
        """Corre la siguiente tarea programada que quedó pendiente (una a la vez)."""
        if self.ejecutor.ocupado:
            return  # al terminar la actual se vuelve a revisar
        por_defecto = {t.id: t.schedule for t in self.tareas if t.schedule}
        try:
            vencidas = pendientes.vencidas(self.config.datos, por_defecto=por_defecto)
        except Exception:
            log.exception("no pude revisar las tareas pendientes")
            vencidas = []
        for task_id in vencidas:
            tarea = next((t for t in self.tareas if t.id == task_id), None)
            if tarea is not None and extras.disponible(tarea) and getattr(tarea, "programable", True):
                log.info("tarea pendiente: %s", task_id)
                self.ejecutor.ejecutar(tarea)
                return
        if self.salir_al_terminar:
            # nada más que hacer: dejar leer el último globo y cerrarse
            QTimer.singleShot(SALIR_TRAS, self._salir_si_toca)

    def _salir_si_toca(self):
        if self.salir_al_terminar and not self.ejecutor.ocupado and not self._dialogos:
            log.info("tareas listas: Pandex se cierra hasta la próxima")
            self._cerrar()

    def _me_usan(self):
        """Si abres el menú o la configuración, ya no se cierra solo."""
        self.salir_al_terminar = False

    def _abrir_onedrive(self):
        """Linux: monta las cuentas de OneDrive conectadas (en segundo plano, sin esperar)."""
        if not onedrive.cuentas():
            return
        self._hilo_onedrive = _clase_ui("HiloFondo")(lambda _aviso: onedrive.montar_todas())
        self._hilo_onedrive.listo.connect(
            lambda errores: errores and self.mascota.decir(
                "No pude abrir tu OneDrive. " + errores[0], tipo="error", segundos=12))
        self._hilo_onedrive.start()

    def _estrenar_version(self):
        """La primera vez que abre una versión nueva: quita lo que ya no se usa (ADR-0001, D4).

        Lo de Pandex (paquetes que sobran, respaldos viejos) se limpia solo y en otro hilo;
        si fuera de Pandex hay 20 MB o más que liberar, abre «Liberar espacio» para preguntar.
        """
        from . import __version__, limpieza
        from .ui import limpieza as ui_limpieza

        if self.config.datos.get("version_vista") == __version__:
            return

        def listo(liberado):
            self.config.datos["version_vista"] = __version__
            self.config.guardar()
            if liberado >= 1024 * 1024:
                self.mascota.decir(f"Liberé {limpieza.texto_tamano(liberado)} que ya no se usaban.")

        self._hilo_limpieza = ui_limpieza.revisar(None, listo, solo_si_vale_la_pena=True)

    def _primera_vez(self):
        """Abre el asistente de las tareas que aún no se configuraron (una sola vez)."""
        for tarea in self.tareas:
            params = self.config.tarea(tarea.id)
            necesita = getattr(tarea, "necesita_configurar", None)
            if not callable(necesita) or params.get("asistente_visto") or not params.get("activa", True):
                continue
            try:
                if not necesita(params):
                    continue
            except Exception:
                log.exception("necesita_configurar de %s falló", tarea.id)
                continue
            params["asistente_visto"] = True
            self.config.guardar()
            self.mascota.decir(f"Antes de empezar, configuremos «{tarea.nombre}».")
            self._configurar(tarea)
            return  # un asistente por arranque es suficiente

    # ---------- bandeja ----------

    def _icono(self):
        return logo.icono()

    def aplicar_logo(self):
        """Pone el logo elegido en las ventanas y la bandeja. Devuelve True si cambió."""
        elegido = logo.elegido(self.config.mascota)
        if elegido == self._logo:
            return False
        cambio = self._logo is not None
        self._logo = elegido
        logo.fijar(elegido)
        self.qapp.setWindowIcon(self._icono())
        if cambio:
            self.bandeja.setIcon(self._icono())
            # y los accesos directos que ya existen (Escritorio, arranque con Windows)
            ruta = personajes.ruta_icono(elegido)
            if ruta is not None:
                accesos.cambiar_icono(ruta)
        log.info("logo: %s", elegido)
        return True

    def _crear_bandeja(self):
        self.bandeja = QSystemTrayIcon(self._icono(), self.qapp)
        self.bandeja.setToolTip(self.config.mascota.get("nombre", "Pandex"))
        self.bandeja.activated.connect(self._click_bandeja)
        self.bandeja.messageClicked.connect(self.actualizar_ya)
        # hay que guardar la referencia: setContextMenu no toma posesión del menú
        self._menu_bandeja = self._construir_menu(parent=None)
        self.bandeja.setContextMenu(self._menu_bandeja)
        self.bandeja.show()

    def _click_bandeja(self, razon):
        if razon in (QSystemTrayIcon.ActivationReason.Trigger,
                     QSystemTrayIcon.ActivationReason.DoubleClick):
            self._mostrar_mascota()

    def _mostrar_mascota(self):
        self.mascota.show()
        self.mascota.raise_()
        self.mascota.activateWindow()

    def asomarse(self):
        """Doble clic en el acceso directo con Pandex ya abierto: aparece y saluda."""
        self._mostrar_mascota()
        self.mascota.set_estado("feliz", 1.8)
        self.mascota.decir("¡Aquí estoy! Ya estaba abierto.")

    # ---------- menú ----------

    def _construir_menu(self, parent):
        menu = QMenu(parent)
        menu.setToolTipsVisible(True)
        # esquinas redondeadas de verdad: sin marco ni sombra nativa (rectangulares) y con
        # fondo transparente; si no, Windows pinta de negro lo que queda fuera del borde
        menu.setWindowFlags(menu.windowFlags() | Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.NoDropShadowWindowHint)
        menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        def accion(texto, icono, al_elegir, ayuda=None):
            a = QAction(iconos.icono(icono), texto, menu)
            a.triggered.connect(al_elegir)
            if ayuda:
                a.setToolTip(ayuda)
            menu.addAction(a)
            return a

        def seccion(texto):
            # Fusion no muestra el texto de addSection: un título deshabilitado sí se ve
            titulo = QAction(texto.upper(), menu)
            titulo.setEnabled(False)
            fuente = titulo.font()
            fuente.setPointSizeF(7.5)
            fuente.setBold(True)
            titulo.setFont(fuente)
            menu.addAction(titulo)

        if self._nueva and not actualizar.es_mas_nueva(self._nueva.get("remota", ""), actualizar.version_local()):
            self._nueva = None
        if self._nueva:
            nueva = accion(f"Actualizar a la versión {self._nueva['remota']}…", "descargar", self.actualizar_ya,
                           "Muestra qué trae y te pregunta antes de instalar. Tu configuración no se toca.")
            fuente = nueva.font()
            fuente.setBold(True)
            nueva.setFont(fuente)
            menu.addSeparator()

        if self.ejecutor.ocupado:  # ROB-05: lo que está corriendo se puede cancelar
            accion(f"Cancelar «{self.ejecutor.actual}»", "salir", self.ejecutor.cancelar,
                   "Para la tarea. Lo que ya se guardó se queda.")
            menu.addSeparator()

        seccion("Tareas")
        programador = bool(self.config.datos.get("modo_programador"))
        for tarea in self.tareas:
            if not extras.disponible(tarea):  # función opcional no instalada: ni se muestra
                continue
            if not plugins.visible(tarea, self.config.datos):  # el ejemplo, solo para quien programa
                continue
            accion(tarea.nombre, tarea.icono, lambda _c=False, t=tarea: self.ejecutor.ejecutar(t),
                   tarea.descripcion)
        if not self.tareas:
            vacio = QAction("No hay tareas en tasks/", menu)
            vacio.setEnabled(False)
            menu.addAction(vacio)

        configurables = [t for t in self.tareas
                         if callable(getattr(t, "configurar", None))
                         and getattr(t, "configurar_en_menu", True)
                         and extras.disponible(t)
                         and plugins.visible(t, self.config.datos)]
        for tarea in configurables:
            texto = getattr(tarea, "configurar_texto", None) or f"Configurar «{tarea.nombre}»…"
            accion(texto, "engranaje", lambda _c=False, t=tarea: self._configurar(t))

        menu.addSeparator()
        seccion("Pandex")
        accion("Configuración…", "engranaje", self._abrir_configuracion)
        accion("Ver registro", "lista", self._abrir_registro)
        if programador:  # IU-19: a quien solo estudia no le sirve
            accion("Recargar tareas", "recargar", self._recargar_tareas)
        accion("Buscar actualizaciones…", "descargar", self.buscar_actualizaciones)
        menu.addSeparator()
        if parent is None or self.mascota.isVisible():
            accion("Ocultar", "ocultar", self.mascota.hide)
        if parent is None or not self.mascota.isVisible():
            accion("Mostrar", "mostrar", self._mostrar_mascota)
        accion("Salir", "salir", self.salir)
        return menu

    def _abrir_menu(self, punto_global):
        self._me_usan()
        menu = self._construir_menu(self.mascota)
        # se libera al cerrarse: antes quedaba un QMenu huérfano por cada clic derecho
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        from .ui import tema

        tema.animar_menu(menu)
        menu.popup(punto_global)

    # ---------- tareas ----------

    def _ejecutar_por_id(self, task_id):
        tarea = next((t for t in self.tareas if t.id == task_id), None)
        if tarea is None:
            log.warning("el reloj pidió '%s' pero esa tarea ya no existe", task_id)
            return
        if not extras.disponible(tarea):
            log.info("%s no está instalada: no la corro", task_id)
            return
        log.info("disparo programado de %s", task_id)
        self.ejecutor.ejecutar(tarea)

    def _configurar(self, tarea):
        if self.ejecutor.ocupado:
            self.mascota.decir("Espera a que termine lo que estoy haciendo.")
            return
        ctx = TaskContext(tarea.id, self.config, self.mascota.decir)
        try:
            entrada = tarea.configurar(ctx)
        except Exception:
            log.exception("configurar de %s falló", tarea.id)
            self.mascota.decir("No pude abrir la configuración. Mira el registro.")
            return
        self.programador.montar(self.tareas)  # el asistente puede haber puesto un horario
        self.actualizar_despertador()
        if entrada is not None:
            self.ejecutor.ejecutar(tarea, entrada)

    def _nombre_de(self, task_id):
        return next((t.nombre for t in self.tareas if t.id == task_id), task_id)

    def _tarea_iniciada(self, task_id):
        self._ultimo_progreso = 0.0
        self.mascota.set_estado("trabajando")
        self.mascota.decir(f"Empecé: {self._nombre_de(task_id)}", tipo="progreso")

    def _tarea_progreso(self, hechos, total):
        if total <= 0:
            return
        ahora = time.monotonic()
        # cientos de avances por segundo no deben repintar el globo cientos de veces
        if hechos < total and ahora - self._ultimo_progreso < PROGRESO_CADA:
            return
        self._ultimo_progreso = ahora
        self.mascota.progreso(f"Voy {hechos} de {total}…", hechos, total)

    def _tarea_terminada(self, task_id, resultado):
        tarea = next((t for t in self.tareas if t.id == task_id), None)
        cron = self.config.tarea(task_id).get("schedule", getattr(tarea, "schedule", None))
        if cron:
            pendientes.marcar(task_id, cron)
        QTimer.singleShot(1000, self._ponerse_al_dia)  # ¿quedó otra pendiente?
        if resultado.get("cancelada"):  # la cancelaste tú: no es un error
            self.mascota.set_estado("idle")
            self.mascota.decir(resultado["resumen"])
            return
        ok = resultado["ok"]
        self.mascota.set_estado("feliz" if ok else "error", 4)
        resumen = resultado["resumen"] or ("Listo." if ok else "Algo falló.")
        self.mascota.decir(resumen, tipo="exito" if ok else "error")

        if resultado.get("informe"):
            dlg = _clase_ui("DialogoInforme")(
                self._nombre_de(task_id), resultado["informe"], resultado.get("carpeta"))
            self._dialogos.append(dlg)
            dlg.finished.connect(lambda _r, d=dlg: self._dialogos.remove(d) if d in self._dialogos else None)
            # modo «a la hora»: se cierra cuando ya leíste el resumen
            dlg.finished.connect(lambda _r: QTimer.singleShot(SALIR_TRAS, self._salir_si_toca))
            dlg.show()
            dlg.raise_()
            dlg.activateWindow()

    def _recargar_tareas(self, silencioso=False):
        extension_loader.sembrar_conectores(PLUGINS_PERSONALES)
        self.tareas = plugins.descubrir()
        personales = extension_loader.descubrir_personales(PLUGINS_PERSONALES)
        ids = {t.id for t in self.tareas}
        self.tareas.extend(t for t in personales if t.id not in ids)
        self.programador.montar(self.tareas)
        self._menu_bandeja = self._construir_menu(parent=None)
        self.bandeja.setContextMenu(self._menu_bandeja)
        if not silencioso:
            self.mascota.decir(f"Recargué: {len(self.tareas)} tarea(s).")

    # ---------- diálogos ----------

    def _abrir_configuracion(self):
        self._me_usan()
        clase = _clase_ui("DialogoConfiguracion")
        abierto = next((d for d in self._dialogos if isinstance(clase, type) and isinstance(d, clase)), None)
        if abierto:
            abierto.raise_()
            abierto.activateWindow()
            return
        dlg = clase(
            self.config,
            self.tareas,
            al_buscar_actualizaciones=self.buscar_actualizaciones,
            al_desinstalar=self._cerrar,
            al_cambiar_extensiones=lambda: self._recargar_tareas(silencioso=True),
            al_configurar_tarea=self._configurar,
        )

        def aplicar():
            self.mascota.recargar_apariencia()
            self.programador.montar(self.tareas)
            self._menu_bandeja = self._construir_menu(parent=None)  # el modo programador cambia el menú
            self.bandeja.setContextMenu(self._menu_bandeja)
            self.actualizar_despertador()
            self.aplicar_logo()
            self.bandeja.setToolTip(self.config.mascota.get("nombre", "Pandex"))
            self.mascota.decir("Configuración guardada.", tipo="exito")

        self._dialogos.append(dlg)
        dlg.accepted.connect(aplicar)
        dlg.finished.connect(lambda _r, d=dlg: self._dialogos.remove(d) if d in self._dialogos else None)
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def actualizar_despertador(self):
        """Modo «a la hora»: que el sistema abra Pandex a la hora de cada tarea."""
        try:
            despertador.actualizar(self.config.datos, {t.id: t.schedule for t in self.tareas if t.schedule})
        except Exception as exc:
            log.warning("no pude programar el despertador: %s", exc)
            self.mascota.decir(f"No pude programar que me abra solo: {exc}", tipo="error", segundos=12)

    def _abrir_registro(self):
        _clase_ui("VisorRegistro")().exec()

    def abrir_codex_pets(self):
        """Abre la galería directa de Codex Pets y aplica al instante el diseño elegido."""
        self._me_usan()

        def aplicar(ident):
            self.config.mascota["personaje"] = ident
            self.config.guardar()
            self.mascota.recargar_apariencia()
            self.aplicar_logo()
            self.mascota.set_estado("feliz", 2.5)
            self.mascota.decir("¡Hola! Ahora uso este diseño.", tipo="exito")

        dlg = _clase_ui("DialogoCodexPets")(self.config, al_aplicar=aplicar)
        dlg.exec()

    def tema_cambiado(self):
        """Windows pasó a claro/oscuro: el menú de la bandeja se rehace con los colores nuevos."""
        self._menu_bandeja = self._construir_menu(parent=None)
        self.bandeja.setContextMenu(self._menu_bandeja)
        self.mascota.globo.update()

    # ---------- actualizar ----------

    def buscar_actualizaciones(self):
        clase = _clase_ui("DialogoActualizacion")
        abierto = next((d for d in self._dialogos if isinstance(clase, type) and isinstance(d, clase)), None)
        if abierto:
            abierto.raise_()
            abierto.activateWindow()
            return
        dlg = clase(self.reiniciar)
        self._dialogos.append(dlg)
        dlg.finished.connect(lambda _r, d=dlg: self._dialogos.remove(d) if d in self._dialogos else None)
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _revisar_actualizaciones(self):
        """Pregunta a GitHub en segundo plano si hay versión nueva (si no la apagaste)."""
        if not self.config.datos.get("buscar_actualizaciones", True) or self._nueva:
            return
        ultima = float(self.config.datos.get("ultima_busqueda") or 0)
        if time.time() - ultima < 20 * 3600:
            return
        self._hilo_busqueda = _clase_ui("HiloFondo")(lambda _aviso: actualizar.buscar())
        self._hilo_busqueda.listo.connect(self._al_revisar)
        self._hilo_busqueda.fallo.connect(lambda m: log.info("revisión de actualizaciones: %s", m))
        self._hilo_busqueda.start()

    def _al_revisar(self, info):
        self.config.datos["ultima_busqueda"] = time.time()
        self.config.guardar()
        if not info.get("hay_nueva") or not actualizar.es_mas_nueva(info.get("remota", ""), actualizar.version_local()):
            return
        self._nueva = info
        log.info("hay una versión nueva: %s", info["remota"])
        self._menu_bandeja = self._construir_menu(parent=None)
        self.bandeja.setContextMenu(self._menu_bandeja)
        self.mascota.set_estado("feliz", 3)
        self.mascota.decir(f"¡Hay una versión nueva ({info['remota']})! Haz clic en mí para ver "
                           "qué trae.", tipo="exito", segundos=15)
        self.bandeja.showMessage("Pandex", f"Versión {info['remota']} disponible. Clic aquí para ver "
                                 "qué trae.", self._icono(), 10_000)

    def _clic_en_mascota(self):
        """Con una actualización pendiente, el clic en Rusty muestra qué trae (ACT-01)."""
        if not self._nueva or self.ejecutor.ocupado:
            return False
        self.actualizar_ya()
        return True

    def actualizar_ya(self):
        """Abre la ventana con las novedades: nada se instala hasta pulsar «Actualizar ahora» (ACT-01)."""
        if self._nueva and not actualizar.es_mas_nueva(self._nueva.get("remota", ""), actualizar.version_local()):
            self._nueva = None
        if not self._nueva:
            self.buscar_actualizaciones()
            return
        if self.ejecutor.ocupado:
            self.mascota.decir("Termino lo que estoy haciendo y luego actualizo.")
            return
        clase = _clase_ui("DialogoActualizacion")
        abierto = next((d for d in self._dialogos if isinstance(clase, type) and isinstance(d, clase)), None)
        if abierto:
            abierto.raise_()
            return
        info = self._nueva
        if info.get("local") != actualizar.version_local():
            info = {**info, "local": actualizar.version_local()}
        dlg = clase(self.reiniciar, info=info)
        self._dialogos.append(dlg)
        dlg.finished.connect(lambda _r, d=dlg: self._dialogos.remove(d) if d in self._dialogos else None)
        dlg.show()
        dlg.raise_()

    def reiniciar(self):
        """Cierra Pandex y lo vuelve a abrir (después de actualizar)."""
        if self.ejecutor.ocupado:
            self.mascota.decir("Termino lo que estoy haciendo y luego reinicias.", tipo="error")
            return
        if self.servidor is not None:
            self.servidor.close()  # libera el canal: si no, el nuevo creería que ya hay uno abierto
        exe = Path(sys.executable)
        if exe.with_name("pythonw.exe").exists():
            exe = exe.with_name("pythonw.exe")  # sin ventana de consola
        QProcess.startDetached(str(exe), [str(RAIZ / "main.py")], str(RAIZ))
        self._cerrar()

    # ---------- salida ----------

    def salir(self):
        if self.ejecutor.ocupado:
            respuesta = QMessageBox.question(
                None, "Salir", "Hay una tarea corriendo. Si sales, la cancelo. ¿Salir igual?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if respuesta != QMessageBox.StandardButton.Yes:
                return
        self._cerrar()

    def _cerrar(self):
        log.info("cerrando Pandex")
        self.programador.detener()
        self.mascota.globo.ocultar_ya()
        self.bandeja.hide()
        if self.ejecutor.ocupado:  # ROB-06: no se deja una tarea a medias
            self.ejecutor.cancelar()
            if not self.ejecutor.esperar(ESPERA_AL_SALIR):
                log.warning("la tarea no alcanzó a terminar en %d s: cierro igual", ESPERA_AL_SALIR // 1000)
                self._forzar_salida()
                return
        self.qapp.quit()

    def _forzar_salida(self):
        """Con el hilo de una tarea aún vivo, una salida normal haría que Qt aborte el proceso
        (un cierre con error). Se cierra el registro y se sale ya; el navegador sin ventana que
        quede lo cierra Pandex la próxima vez (010, SES-08)."""
        logging.shutdown()
        os._exit(0)
