"""Ventana «Configuración»: apariencia de la mascota, comportamiento y horario de cada tarea."""

import html
import re
import shutil

from PyQt6.QtCore import QDateTime, QLocale, QSize, Qt, QThread, QTime, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from .. import __version__, accesos, calendar_google, codex_pets, credenciales, extras, personaje_nuevo, plugins, rutas
from ..tareas import visible
from . import iconos, logo, personajes, tema

HORARIOS = (("manual", "Solo cuando lo pida"), ("diario", "Todos los días"),
            ("semana", "De lunes a viernes"), ("cron", "Personalizado (cron)"))
ESPANOL = QLocale(QLocale.Language.Spanish, QLocale.Country.Peru)  # «7:00 p. m.»
_SIMPLE = re.compile(r"^(\d{1,2}) (\d{1,2}) \* \* (\*|1-5)$")


def leer_horario(cron):
    """``"0 19 * * 1-5"`` → ``("semana", QTime(19, 0))``; lo que no es simple, ``"cron"``."""
    if not cron:
        return "manual", QTime(19, 0)
    m = _SIMPLE.match(cron.strip())
    if m and int(m[1]) < 60 and int(m[2]) < 24:
        return ("diario" if m[3] == "*" else "semana"), QTime(int(m[2]), int(m[1]))
    return "cron", QTime(19, 0)


def armar_horario(tipo, hora, texto=""):
    if tipo == "diario":
        return f"{hora.minute()} {hora.hour()} * * *"
    if tipo == "semana":
        return f"{hora.minute()} {hora.hour()} * * 1-5"
    if tipo == "cron":
        return texto.strip() or None
    return None


class TrabajadorConexion(QThread):
    terminado = pyqtSignal(bool, str)

    def __init__(self, funcion, *args):
        super().__init__()
        self.funcion = funcion
        self.args = args

    def run(self):
        try:
            resultado = self.funcion(*self.args)
            if isinstance(resultado, list):
                if resultado and isinstance(resultado[0], dict) and "summary" in resultado[0]:
                    texto = f"Sincronizado(s) {len(resultado)} evento(s)."
                else:
                    texto = f"Encontré {len(resultado)} evento(s)."
            elif isinstance(resultado, dict):
                if "ok" in resultado and not resultado["ok"]:
                    self.terminado.emit(False, resultado.get("error") or "No pude completar la consulta.")
                    return
                texto = resultado.get("summary") or resultado.get("resumen") or "Operación completada."
            elif isinstance(resultado, str) and resultado.strip():
                texto = resultado
            else:
                texto = "Conexión completada."
            self.terminado.emit(True, texto)
        except Exception as exc:
            self.terminado.emit(False, str(exc))


class Horario(QWidget):
    """Cuándo corre sola una tarea, sin tener que saber cron."""

    def __init__(self, cron, parent=None):
        super().__init__(parent)
        tipo, hora = leer_horario(cron)
        self.tipo = QComboBox()
        for clave, texto in HORARIOS:
            self.tipo.addItem(texto, clave)
        self.tipo.setCurrentIndex(self.tipo.findData(tipo))
        self.hora = QTimeEdit(hora)
        self.hora.setLocale(ESPANOL)
        self.hora.setDisplayFormat("h:mm ap")
        self.a_las = QLabel("a las")
        self.cron = QLineEdit(cron or "")
        self.cron.setPlaceholderText("minuto hora día mes día-semana · ej. 0 19 * * 1-5")
        fila = QHBoxLayout(self)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(8)
        fila.addWidget(self.tipo)
        fila.addWidget(self.a_las)
        fila.addWidget(self.hora)
        fila.addWidget(self.cron, 1)
        fila.addStretch()
        self.tipo.currentIndexChanged.connect(self._mostrar)
        self._mostrar()

    def _mostrar(self, *_):
        tipo = self.tipo.currentData()
        con_hora = tipo in ("diario", "semana")
        self.a_las.setVisible(con_hora)
        self.hora.setVisible(con_hora)
        self.cron.setVisible(tipo == "cron")

    def valor(self):
        return armar_horario(self.tipo.currentData(), self.hora.time(), self.cron.text())


class VistaPrevia(QWidget):
    """La mascota tal como se verá. Se pinta solo cuando cambias algo."""

    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.config = config
        self.personaje = config.mascota.get("personaje", personajes.POR_DEFECTO)
        self.opacidad = float(config.mascota.get("opacidad", 1.0))
        self.setFixedSize(150, 150)

    def poner(self, personaje=None, opacidad=None):
        if personaje is not None:
            self.personaje = personaje
        if opacidad is not None:
            self.opacidad = opacidad
        self.update()

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(tema.color("superficie_2"))
        p.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), 16, 16)
        p.setOpacity(self.opacidad)
        pix = personajes.imagen(self.personaje, "idle", 126, self.devicePixelRatioF())
        ancho = round(pix.width() / pix.devicePixelRatio())
        alto = round(pix.height() / pix.devicePixelRatio())
        p.drawPixmap((self.width() - ancho) // 2, (self.height() - alto) // 2, pix)


def _tarjeta():
    marco = QFrame()
    marco.setProperty("rol", "tarjeta")
    return marco


def _titulo(texto, subtitulo=None):
    caja = QVBoxLayout()
    caja.setSpacing(2)
    t = QLabel(texto)
    t.setProperty("rol", "titulo")
    caja.addWidget(t)
    if subtitulo:
        s = QLabel(subtitulo)
        s.setProperty("rol", "suave")
        s.setWordWrap(True)
        caja.addWidget(s)
    caja.addSpacing(10)
    return caja


_TIPOS_CODEX = {
    "person": "Persona",
    "animal": "Animal",
    "creature": "Criatura",
    "object": "Objeto",
}


class _TrabajadorCodex(QThread):
    listo = pyqtSignal(int, object)
    fallo = pyqtSignal(int, str)

    def __init__(self, seq, funcion, *args):
        super().__init__()
        self.seq = seq
        self.funcion = funcion
        self.args = args

    def run(self):
        try:
            self.listo.emit(self.seq, self.funcion(*self.args))
        except Exception as exc:
            self.fallo.emit(self.seq, str(exc))


class DialogoCodexPets(QDialog):
    """Galería directa de Codex Pets: búsqueda, filtros, vista previa e instalación sin navegador."""

    def __init__(self, config, al_aplicar=None, parent=None, cargar_al_abrir=True):
        super().__init__(parent)
        self.config = config
        self._al_aplicar = al_aplicar
        self._hilos = set()
        self._cerrando = False
        self._busqueda_seq = 0
        self._mini_seq = 0
        self._timer_busqueda = QTimer(self)
        self._timer_busqueda.setSingleShot(True)
        self._timer_busqueda.setInterval(350)
        self._timer_busqueda.timeout.connect(lambda: self._cargar_catalogo(1))
        self._pagina = 1
        self._page_size = 24
        self._total = 0
        self._filtro_kind = "all"
        self._pet_actual = None
        self._instalando = False

        self.setWindowTitle("Galería de Codex Pets")
        self.resize(790, 560)

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(20, 18, 20, 16)
        raiz.setSpacing(12)

        cabecera = QHBoxLayout()
        cabecera.setSpacing(10)
        cabecera.addLayout(_titulo("Codex Pets", "Explora mascotas de codex-pets.net e instálalas directo en Pandex."), 1)
        self.estado_fuente = QLabel("Cargando catálogo…")
        self.estado_fuente.setProperty("rol", "chip")
        cabecera.addWidget(self.estado_fuente, 0, Qt.AlignmentFlag.AlignTop)
        raiz.addLayout(cabecera)

        barra = QHBoxLayout()
        barra.setSpacing(8)
        self.buscar = QLineEdit()
        self.buscar.setPlaceholderText("Buscar mascota por nombre, id o estilo…")
        self.buscar.setClearButtonEnabled(True)
        self.buscar_btn = QPushButton(iconos.icono("buscar"), "Buscar")
        self.buscar_btn.setAutoDefault(False)
        self.orden = QComboBox()
        self.orden.addItem("Populares", "popular")
        self.orden.addItem("Recientes", "new")
        barra.addWidget(self.buscar, 1)
        barra.addWidget(self.buscar_btn)
        barra.addWidget(self.orden)
        raiz.addLayout(barra)

        filtros_fila = QHBoxLayout()
        filtros_fila.setSpacing(6)
        self.filtros = {}
        for clave, etiqueta in (
            ("all", "Todos"),
            ("person", "Personas"),
            ("animal", "Animales"),
            ("creature", "Criaturas"),
            ("object", "Objetos"),
        ):
            btn = QPushButton(etiqueta)
            btn.setProperty("rol", "filtro")
            btn.setCheckable(True)
            btn.setChecked(clave == "all")
            btn.setAutoDefault(False)
            btn.clicked.connect(lambda _c=False, k=clave: self._seleccionar_filtro(k))
            self.filtros[clave] = btn
            filtros_fila.addWidget(btn)
        filtros_fila.addStretch()
        raiz.addLayout(filtros_fila)

        cuerpo = QHBoxLayout()
        cuerpo.setSpacing(12)

        izquierda = QVBoxLayout()
        izquierda.setSpacing(8)
        self.lista = QListWidget()
        self.lista.setMinimumWidth(260)
        izquierda.addWidget(self.lista, 1)

        paginacion = QHBoxLayout()
        paginacion.setSpacing(6)
        self.pag_anterior = QPushButton("Anterior")
        self.pag_anterior.setAutoDefault(False)
        self.pag_anterior.setEnabled(False)
        self.pag_info = QLabel("Página 1")
        self.pag_info.setProperty("rol", "suave")
        self.pag_info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pag_siguiente = QPushButton("Siguiente")
        self.pag_siguiente.setAutoDefault(False)
        self.pag_siguiente.setEnabled(False)
        paginacion.addWidget(self.pag_anterior)
        paginacion.addWidget(self.pag_info, 1)
        paginacion.addWidget(self.pag_siguiente)
        izquierda.addLayout(paginacion)
        cuerpo.addLayout(izquierda, 2)

        detalle = _tarjeta()
        detalle_caja = QVBoxLayout(detalle)
        detalle_caja.setContentsMargins(16, 16, 16, 14)
        detalle_caja.setSpacing(10)

        encabezado_det = QHBoxLayout()
        encabezado_det.setSpacing(14)
        self.miniatura = QLabel("Sin vista previa")
        self.miniatura.setProperty("rol", "miniatura")
        self.miniatura.setFixedSize(128, 128)
        self.miniatura.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.miniatura.setWordWrap(True)
        encabezado_det.addWidget(self.miniatura, 0, Qt.AlignmentFlag.AlignTop)

        meta = QVBoxLayout()
        meta.setSpacing(6)
        self.detalle_nombre = QLabel("Elige una mascota")
        self.detalle_nombre.setProperty("rol", "titulo")
        self.detalle_nombre.setWordWrap(True)
        meta.addWidget(self.detalle_nombre)

        chips = QHBoxLayout()
        chips.setSpacing(6)
        self.detalle_tipo = QLabel("Diseño")
        self.detalle_tipo.setProperty("rol", "chip")
        self.detalle_id = QLabel("")
        self.detalle_id.setProperty("rol", "codigo")
        self.detalle_id.hide()
        chips.addWidget(self.detalle_tipo)
        chips.addWidget(self.detalle_id)
        chips.addStretch()
        meta.addLayout(chips)
        meta.addStretch()
        encabezado_det.addLayout(meta, 1)
        detalle_caja.addLayout(encabezado_det)

        self.detalle_desc = QLabel("Selecciona una mascota de la lista para ver su descripción e instalarla.")
        self.detalle_desc.setProperty("rol", "suave")
        self.detalle_desc.setWordWrap(True)
        detalle_caja.addWidget(self.detalle_desc)
        detalle_caja.addStretch()

        self.estado_lbl = QLabel("")
        self.estado_lbl.setProperty("rol", "suave")
        self.estado_lbl.setWordWrap(True)
        detalle_caja.addWidget(self.estado_lbl)

        acciones = QHBoxLayout()
        acciones.setSpacing(8)
        acciones.addStretch()
        self.cerrar_btn = QPushButton("Cerrar")
        self.cerrar_btn.setAutoDefault(False)
        self.instalar_btn = QPushButton(iconos.icono("descargar"), "Descargar y usar")
        self.instalar_btn.setProperty("rol", "primario")
        self.instalar_btn.setAutoDefault(False)
        self.instalar_btn.setEnabled(False)
        acciones.addWidget(self.cerrar_btn)
        acciones.addWidget(self.instalar_btn)
        detalle_caja.addLayout(acciones)

        cuerpo.addWidget(detalle, 3)
        raiz.addLayout(cuerpo, 1)

        self.buscar.returnPressed.connect(lambda: self._cargar_catalogo(1))
        self.buscar.textChanged.connect(self._al_cambiar_busqueda)
        self.buscar_btn.clicked.connect(lambda: self._cargar_catalogo(1))
        self.orden.currentIndexChanged.connect(lambda _i: self._cargar_catalogo(1))
        self.pag_anterior.clicked.connect(lambda: self._cargar_catalogo(max(1, self._pagina - 1)))
        self.pag_siguiente.clicked.connect(lambda: self._cargar_catalogo(self._pagina + 1))
        self.lista.currentItemChanged.connect(self._al_seleccionar)
        self.cerrar_btn.clicked.connect(self.reject)
        self.instalar_btn.clicked.connect(self._descargar_y_usar)

        if cargar_al_abrir:
            self._cargar_catalogo(1)

    def showEvent(self, evento):
        super().showEvent(evento)
        tema.preparar_dialogo(self)

    def _esperar_hilos(self):
        self._cerrando = True
        if self._timer_busqueda.isActive():
            self._timer_busqueda.stop()
        for hilo in list(self._hilos):
            if hilo.isRunning():
                hilo.wait(2000)

    def done(self, resultado):
        self._esperar_hilos()
        super().done(resultado)

    def closeEvent(self, evento):
        self._esperar_hilos()
        super().closeEvent(evento)

    def _lanzar(self, fn, *args, al_terminar=None, al_fallar=None, seq=0):
        hilo = _TrabajadorCodex(seq, fn, *args)
        self._hilos.add(hilo)
        if callable(al_terminar):
            hilo.listo.connect(al_terminar)
        if callable(al_fallar):
            hilo.fallo.connect(al_fallar)
        hilo.finished.connect(lambda h=hilo: (self._hilos.discard(h), h.deleteLater()))
        hilo.start()
        return hilo

    def _seleccionar_filtro(self, kind):
        self._filtro_kind = kind
        for clave, btn in self.filtros.items():
            btn.setChecked(clave == kind)
        self._cargar_catalogo(1)

    def _al_cambiar_busqueda(self, texto):
        self._filtrar_lista_local(texto)
        self._timer_busqueda.start()

    def _filtrar_lista_local(self, texto):
        q = texto.strip().lower()
        for i in range(self.lista.count()):
            item = self.lista.item(i)
            pet = item.data(Qt.ItemDataRole.UserRole)
            if not pet:
                continue
            buscable = " ".join([
                str(pet.get("id", "")),
                str(pet.get("displayName", "")),
                str(pet.get("description", "")),
                str(pet.get("kind", "")),
            ]).lower()
            item.setHidden(bool(q) and q not in buscable)

    @staticmethod
    def _ya_instalado(pet):
        catalogo = personajes.catalogo()
        pid = str(pet.get("id") or "")
        ident_guion = pid.replace("-", "_").lower()
        ident_nombre = personaje_nuevo.id_para(str(pet.get("displayName") or pid), set())
        return pid in catalogo or ident_guion in catalogo or ident_nombre in catalogo

    @staticmethod
    def _etiqueta_lista(pet, instalado):
        tipo_es = _TIPOS_CODEX.get(pet.get("kind"), str(pet.get("kind") or "Diseño"))
        nombre = str(pet.get("displayName") or pet.get("id") or "Mascota")
        return f"{nombre} · {tipo_es}" + (" (instalado)" if instalado else "")

    def _cargar_catalogo(self, pagina=None):
        if pagina is not None:
            self._pagina = max(1, int(pagina))
        self._busqueda_seq += 1
        seq = self._busqueda_seq
        tema.poner_rol(self.estado_fuente, "chip")
        self.estado_fuente.setText("Cargando catálogo…")
        self._lanzar(
            codex_pets.buscar_catalogo,
            self.buscar.text().strip(),
            self._filtro_kind,
            self.orden.currentData() or "popular",
            self._pagina,
            self._page_size,
            seq=seq,
            al_terminar=self._al_cargar_catalogo,
            al_fallar=self._al_fallar_catalogo,
        )

    def _al_cargar_catalogo(self, seq, res):
        if self._cerrando or seq != self._busqueda_seq:
            return
        mascotas = list((res or {}).get("pets") or [])
        self._total = int((res or {}).get("total", len(mascotas)))
        en_linea = bool((res or {}).get("en_linea", False))
        if en_linea:
            tema.poner_rol(self.estado_fuente, "estado_ok")
            self.estado_fuente.setText(f"En línea · {self._total} diseños")
        else:
            tema.poner_rol(self.estado_fuente, "chip")
            self.estado_fuente.setText(f"Catálogo destacado · {self._total} diseños")

        prev_id = (self._pet_actual or {}).get("id")
        self.lista.clear()
        if not mascotas:
            vacio = QListWidgetItem("No encontré mascotas con ese filtro.")
            vacio.setData(Qt.ItemDataRole.UserRole, None)
            vacio.setFlags(vacio.flags() & ~Qt.ItemFlag.ItemIsEnabled)
            self.lista.addItem(vacio)
            self._al_seleccionar(None, None)
        else:
            fila = 0
            for idx, pet in enumerate(mascotas):
                item = QListWidgetItem(self._etiqueta_lista(pet, self._ya_instalado(pet)))
                item.setData(Qt.ItemDataRole.UserRole, pet)
                self.lista.addItem(item)
                if prev_id and pet.get("id") == prev_id:
                    fila = idx
            self.lista.setCurrentRow(fila)

        total_paginas = max(1, (self._total + self._page_size - 1) // self._page_size)
        self.pag_info.setText(f"Página {self._pagina} de {total_paginas}")
        self.pag_anterior.setEnabled(self._pagina > 1)
        self.pag_siguiente.setEnabled(self._pagina * self._page_size < self._total)

    def _al_fallar_catalogo(self, seq, msg):
        if self._cerrando or seq != self._busqueda_seq:
            return
        tema.poner_rol(self.estado_fuente, "estado_off")
        self.estado_fuente.setText("Sin conexión")
        tema.poner_rol(self.estado_lbl, "error")
        self.estado_lbl.setText(f"No pude consultar Codex Pets: {msg}")

    def _al_seleccionar(self, item, _anterior):
        pet = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        self._pet_actual = pet
        if not pet:
            self.detalle_nombre.setText("Elige una mascota")
            self.detalle_tipo.setText("Diseño")
            self.detalle_id.hide()
            self.detalle_desc.setText("Selecciona una mascota de la lista para ver su descripción e instalarla.")
            self.miniatura.setPixmap(QPixmap())
            self.miniatura.setText("Sin vista previa")
            self.instalar_btn.setEnabled(False)
            return

        self.detalle_nombre.setText(str(pet.get("displayName") or pet.get("id") or "Mascota"))
        self.detalle_tipo.setText(_TIPOS_CODEX.get(pet.get("kind"), str(pet.get("kind") or "Diseño")))
        self.detalle_id.setText(str(pet.get("id") or ""))
        self.detalle_id.setVisible(bool(pet.get("id")))
        self.detalle_desc.setText(str(pet.get("description") or "Sin descripción."))
        self.instalar_btn.setEnabled(not self._instalando)
        tema.poner_rol(self.estado_lbl, "suave")
        self.estado_lbl.setText("Listo para descargar e instalar." if not self._ya_instalado(pet) else "Ya está instalado en Pandex.")

        self._mini_seq += 1
        seq = self._mini_seq
        ruta_cache = codex_pets.cache_miniaturas() / f"{codex_pets._pet_id_seguro(pet)}.webp"
        if ruta_cache.is_file() and ruta_cache.stat().st_size > 0:
            self._mostrar_miniatura(seq, ruta_cache)
            return
        self.miniatura.setPixmap(QPixmap())
        self.miniatura.setText("Cargando vista…")
        self._lanzar(
            codex_pets.descargar_miniatura,
            pet,
            seq=seq,
            al_terminar=self._mostrar_miniatura,
            al_fallar=lambda s, _m: self._fallo_miniatura(s),
        )

    def _fallo_miniatura(self, seq):
        if self._cerrando or seq != self._mini_seq:
            return
        self.miniatura.setPixmap(QPixmap())
        self.miniatura.setText("Sin vista previa")

    def _mostrar_miniatura(self, seq, ruta):
        if self._cerrando or seq != self._mini_seq:
            return
        if ruta is None:
            self.miniatura.setPixmap(QPixmap())
            self.miniatura.setText("Sin vista previa")
            return
        pix = QPixmap(str(ruta))
        if pix.isNull():
            self.miniatura.setPixmap(QPixmap())
            self.miniatura.setText("Sin vista previa")
            return
        escalado = pix.scaled(
            114,
            114,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.miniatura.setText("")
        self.miniatura.setPixmap(escalado)

    def _descargar_y_usar(self):
        pet = self._pet_actual
        if not pet or self._instalando:
            return
        self._instalando = True
        nombre_pet = str(pet.get("displayName") or pet.get("id") or "")
        self.instalar_btn.setEnabled(False)
        tema.poner_rol(self.estado_lbl, "suave")
        self.estado_lbl.setText("Descargando e instalando…")
        self._lanzar(
            codex_pets.descargar_e_instalar,
            pet,
            seq=0,
            al_terminar=lambda s, hecho, nom=nombre_pet: self._al_instalar_exito(s, hecho, nom),
            al_fallar=self._al_instalar_error,
        )

    def _refrescar_etiquetas_lista(self):
        for i in range(self.lista.count()):
            item = self.lista.item(i)
            pet = item.data(Qt.ItemDataRole.UserRole)
            if pet:
                item.setText(self._etiqueta_lista(pet, self._ya_instalado(pet)))

    def _al_instalar_exito(self, _seq, hecho, nombre_instalado=""):
        if self._cerrando:
            return
        self._instalando = False
        self.instalar_btn.setEnabled(self._pet_actual is not None)
        nombre = nombre_instalado or (self._pet_actual or {}).get("displayName") or hecho.ident
        tema.poner_rol(self.estado_lbl, "exito")
        if hecho.ya_estaba:
            self.estado_lbl.setText(f"✓ Ya tenías «{nombre}» como «{hecho.ident}»: quedó elegido.")
        else:
            self.estado_lbl.setText(f"✓ «{nombre}» descargado y listo para usar.")
        self._refrescar_etiquetas_lista()
        if callable(self._al_aplicar):
            self._al_aplicar(hecho.ident)

    def _al_instalar_error(self, _seq, msg):
        if self._cerrando:
            return
        self._instalando = False
        self.instalar_btn.setEnabled(self._pet_actual is not None)
        tema.poner_rol(self.estado_lbl, "error")
        self.estado_lbl.setText(msg)


class DialogoConfiguracion(QDialog):
    def __init__(
        self,
        config,
        tareas,
        parent=None,
        al_buscar_actualizaciones=None,
        al_desinstalar=None,
        al_cambiar_extensiones=None,
        al_configurar_tarea=None,
    ):
        super().__init__(parent)
        self.config = config
        self.tareas = [t for t in tareas if visible(t, config.datos)]  # IU-19: el ejemplo, solo para quien programa
        self._al_buscar = al_buscar_actualizaciones
        self._al_desinstalar = al_desinstalar
        self._al_cambiar_extensiones = al_cambiar_extensiones
        self._al_configurar_tarea = al_configurar_tarea
        self._hilos_conexion = set()
        self._botones_google = []
        self.setWindowTitle("Configuración de Pandex")
        self.setWindowFlags(
            (self.windowFlags() & ~Qt.WindowType.Dialog & ~Qt.WindowType.WindowStaysOnTopHint)
            | Qt.WindowType.Window
        )
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.resize(780, 600)

        self.navegacion = QListWidget()
        self.navegacion.setObjectName("navegacion")
        self.navegacion.setFixedWidth(185)
        self.navegacion.setIconSize(QSize(16, 16))
        self.paginas = QStackedWidget()
        paginas = [
            ("Apariencia", "mostrar", self._pagina_apariencia()),
            ("Comportamiento", "engranaje", self._pagina_comportamiento()),
            ("Tareas", "tarea", self._pagina_tareas()),
            ("Conexiones", "calendario", self._pagina_conexiones()),
            ("Extensiones", "tienda", self._pagina_extensiones()),
            ("Acerca de", "hola", self._pagina_acerca()),
        ]
        if not rutas.WINDOWS:  # en Windows las nubes ya se usan directo como carpeta del sistema
            from .onedrive import PaginaOneDrive

            paginas.insert(3, ("OneDrive y Drive", "carpeta", PaginaOneDrive(_titulo, _tarjeta)))
        for nombre, icono, pagina in paginas:
            QListWidgetItem(iconos.icono(icono), nombre, self.navegacion)
            self.paginas.addWidget(pagina)
        self.navegacion.setCurrentRow(0)
        self.paginas.setCurrentIndex(0)
        self.navegacion.currentRowChanged.connect(self._cambiar_pagina)

        lateral = QVBoxLayout()
        lateral.setContentsMargins(14, 18, 8, 14)
        marca = QLabel("Pandex")
        marca.setProperty("rol", "titulo")
        lateral.addWidget(marca)
        lateral.addSpacing(10)
        lateral.addWidget(self.navegacion, 1)

        guardar = QPushButton("Guardar")
        guardar.setProperty("rol", "primario")
        guardar.setDefault(True)
        guardar.clicked.connect(self._guardar)
        cancelar = QPushButton("Cancelar")
        cancelar.clicked.connect(self.reject)
        botones = QHBoxLayout()
        botones.setSpacing(10)
        botones.addStretch()
        botones.addWidget(cancelar)
        botones.addWidget(guardar)

        derecha = QVBoxLayout()
        derecha.setContentsMargins(18, 18, 22, 16)
        derecha.setSpacing(12)  # si no, hereda el 0 de la ventana y todo queda pegado
        derecha.addWidget(self.paginas, 1)
        derecha.addLayout(botones)

        separador = QFrame()
        separador.setObjectName("separador")
        separador.setFixedWidth(1)

        raiz = QHBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)
        lado = QWidget()
        lado.setObjectName("lateral")
        lado.setLayout(lateral)
        raiz.addWidget(lado)
        raiz.addWidget(separador)
        raiz.addLayout(derecha, 1)

    def _cambiar_pagina(self, indice):
        self.paginas.setCurrentIndex(indice)
        if self.isVisible():
            tema.animar_cambio_pagina(self.paginas.currentWidget())

    def showEvent(self, evento):
        super().showEvent(evento)
        tema.preparar_dialogo(self)

    # ---------- páginas ----------

    @staticmethod
    def _cabecera_tarjeta(titulo_texto, icono_nombre, badge_widget):
        cabecera = QHBoxLayout()
        cabecera.setSpacing(8)
        ico = QLabel()
        ico.setPixmap(iconos.icono(icono_nombre).pixmap(16, 16))
        cabecera.addWidget(ico)
        cabecera.addWidget(QLabel(f"<b>{html.escape(str(titulo_texto), quote=True)}</b>"), 1)
        cabecera.addWidget(badge_widget)
        return cabecera

    @staticmethod
    def _actualizar_badge(etiqueta, estado_rol, texto):
        etiqueta.setText(texto)
        tema.poner_rol(etiqueta, estado_rol)

    def _pagina_conexiones(self):
        pagina = QWidget()
        marco = QVBoxLayout(pagina)
        marco.setContentsMargins(0, 0, 0, 0)
        marco.addLayout(_titulo("Conexiones", "Conecta servicios opcionales con permisos visibles."))

        contenedor = QWidget()
        caja = QVBoxLayout(contenedor)
        caja.setContentsMargins(0, 0, 8, 0)
        caja.setSpacing(12)

        # --- Google Calendar (Beta) ---
        calendario_tarjeta = _tarjeta()
        calendario_layout = QVBoxLayout(calendario_tarjeta)
        calendario_layout.setContentsMargins(16, 14, 16, 14)
        calendario_layout.setSpacing(10)
        estado_cal = calendar_google.leer_estado()
        cal_conectado = calendar_google.esta_conectado()
        self.cal_badge = QLabel()
        self._actualizar_badge(
            self.cal_badge,
            "estado_ok" if cal_conectado else "estado_off",
            "Conectado" if cal_conectado else "Desconectado",
        )
        calendario_layout.addLayout(self._cabecera_tarjeta("Google Calendar (Beta)", "calendario", self.cal_badge))

        self.cal_aviso_beta = QLabel(
            "⚠ Función en fase Beta: esta conexión todavía está en pruebas y es recomendable todavía no usarla."
        )
        self.cal_aviso_beta.setProperty("rol", "aviso")
        self.cal_aviso_beta.setWordWrap(True)
        calendario_layout.addWidget(self.cal_aviso_beta)

        form_cal_cred = QFormLayout()
        form_cal_cred.setVerticalSpacing(8)
        self.google_cliente = QLineEdit(estado_cal.get("client_id", ""))
        self.google_cliente.setPlaceholderText("ID de cliente OAuth de Google")
        form_cal_cred.addRow("ID de cliente", self.google_cliente)
        self.google_secret = QLineEdit()
        self.google_secret.setEchoMode(QLineEdit.EchoMode.Password)
        self.google_secret.setPlaceholderText("Opcional (almacén seguro)")
        form_cal_cred.addRow("Client Secret", self.google_secret)
        calendario_layout.addLayout(form_cal_cred)

        ayuda_cal = QLabel(
            "Crea un cliente OAuth «App de escritorio» en "
            "<a href='https://console.cloud.google.com/apis/credentials'>Google Cloud</a>, "
            "descarga el JSON e impórtalo aquí."
        )
        ayuda_cal.setProperty("rol", "nota")
        ayuda_cal.setWordWrap(True)
        ayuda_cal.setOpenExternalLinks(True)
        calendario_layout.addWidget(ayuda_cal)

        cal_botones = QHBoxLayout()
        importar_google = QPushButton("Importar JSON…")
        importar_google.clicked.connect(self._importar_json_google)
        cal_botones.addWidget(importar_google)
        conectar_google = QPushButton("Conectar Google")
        tema.marcar_primario(conectar_google)
        consultar_google = QPushButton("Consultar")
        guia_cal = QPushButton("Ver guía")
        tema.poner_rol(guia_cal, "sutil")
        guia_cal.clicked.connect(lambda: self._abrir_guia_plugin("calendar_google", "Google Calendar (Beta)"))
        desconectar_google = QPushButton("Desconectar")
        tema.poner_rol(desconectar_google, "sutil")
        conectar_google.clicked.connect(self._conectar_google)
        consultar_google.clicked.connect(self._consultar_google)
        desconectar_google.clicked.connect(self._desconectar_google)
        cal_botones.addWidget(conectar_google)
        cal_botones.addWidget(consultar_google)
        cal_botones.addWidget(guia_cal)
        cal_botones.addStretch()
        cal_botones.addWidget(desconectar_google)
        calendario_layout.addLayout(cal_botones)

        self.cal_toggle_evento = QPushButton("Crear o editar evento manual")
        self.cal_toggle_evento.setProperty("rol", "filtro")
        self.cal_toggle_evento.setCheckable(True)
        self.cal_toggle_evento.setChecked(False)
        calendario_layout.addWidget(self.cal_toggle_evento, 0, Qt.AlignmentFlag.AlignLeft)

        self.cal_panel_evento = QWidget()
        evento_caja = QVBoxLayout(self.cal_panel_evento)
        evento_caja.setContentsMargins(0, 4, 0, 0)
        evento_caja.setSpacing(8)
        form_evento = QFormLayout()
        form_evento.setVerticalSpacing(8)
        ahora_redondo = QDateTime.currentDateTime()
        ahora_redondo = ahora_redondo.addSecs(3600 - (ahora_redondo.time().minute() * 60 + ahora_redondo.time().second()))
        self.cal_titulo = QLineEdit()
        self.cal_inicio = QDateTimeEdit(ahora_redondo)
        self.cal_inicio.setLocale(ESPANOL)
        self.cal_inicio.setDisplayFormat("dd/MM/yyyy h:mm ap")
        self.cal_inicio.setCalendarPopup(True)
        self.cal_fin = QDateTimeEdit(ahora_redondo.addSecs(3600))
        self.cal_fin.setLocale(ESPANOL)
        self.cal_fin.setDisplayFormat("dd/MM/yyyy h:mm ap")
        self.cal_fin.setCalendarPopup(True)
        self.cal_id = QLineEdit()
        form_evento.addRow("Título", self.cal_titulo)
        form_evento.addRow("Inicio", self.cal_inicio)
        form_evento.addRow("Fin", self.cal_fin)
        form_evento.addRow("ID al actualizar", self.cal_id)
        evento_caja.addLayout(form_evento)

        accion_cal = QHBoxLayout()
        crear_cal = QPushButton("Crear evento")
        actualizar_cal = QPushButton("Actualizar")
        crear_cal.clicked.connect(self._crear_evento_google)
        actualizar_cal.clicked.connect(self._actualizar_evento_google)
        accion_cal.addWidget(crear_cal)
        accion_cal.addWidget(actualizar_cal)
        accion_cal.addStretch()
        evento_caja.addLayout(accion_cal)
        self._botones_google = [conectar_google, consultar_google, desconectar_google, crear_cal, actualizar_cal]

        self.cal_panel_evento.setVisible(False)
        self.cal_toggle_evento.toggled.connect(self.cal_panel_evento.setVisible)
        calendario_layout.addWidget(self.cal_panel_evento)

        self.cal_estado = QLabel("Google Calendar conectado." if cal_conectado else "Google Calendar no está conectado.")
        self.cal_estado.setProperty("rol", "suave")
        self.cal_estado.setWordWrap(True)
        calendario_layout.addWidget(self.cal_estado)
        caja.addWidget(calendario_tarjeta)
        caja.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(contenedor)
        marco.addWidget(scroll, 1)
        return pagina

    def _importar_json_google(self):
        from pathlib import Path

        ruta, _ = QFileDialog.getOpenFileName(self, "JSON de cliente OAuth", str(Path.home()), "JSON (*.json)")
        if not ruta:
            return
        try:
            cliente, secreto = calendar_google.leer_cliente_json(ruta)
        except ValueError as exc:
            QMessageBox.warning(self, "JSON no válido", str(exc))
            return
        self.google_cliente.setText(cliente)
        self.google_secret.setText(secreto)
        self.cal_estado.setText("Credenciales cargadas. Pulsa «Conectar Google» e inicia sesión en el navegador.")

    def _esperar_hilos_conexion(self):
        for hilo in list(self._hilos_conexion):
            try:
                hilo.terminado.disconnect()
            except TypeError:
                pass
            if hilo.isRunning():
                hilo.wait(2000)

    def done(self, resultado):
        self._esperar_hilos_conexion()
        super().done(resultado)

    def closeEvent(self, evento):
        self._esperar_hilos_conexion()
        super().closeEvent(evento)

    def _lanzar_conexion(self, fn, *args, accion="conectar", **kwargs):
        for b in self._botones_google:
            b.setEnabled(False)
        trabajador = TrabajadorConexion(lambda: fn(*args, **kwargs))
        self._hilos_conexion.add(trabajador)
        trabajador.terminado.connect(lambda ok, texto, a=accion: self._resultado_google(ok, texto, accion=a))

        def _limpiar(h=trabajador):
            self._hilos_conexion.discard(h)
            h.deleteLater()
            for b in self._botones_google:
                b.setEnabled(True)

        trabajador.finished.connect(_limpiar)
        trabajador.start()

    def _conectar_google(self):
        cliente = self.google_cliente.text().strip()
        if not cliente:
            QMessageBox.warning(self, "Falta el ID", "Escribe el ID de cliente OAuth de Google.")
            return
        secreto = self.google_secret.text().strip()
        permitir_archivo = False
        if not credenciales.almacen_disponible():
            if credenciales.tiene_archivo():
                permitir_archivo = True
            else:
                r = QMessageBox.question(
                    self,
                    "Sin llavero seguro",
                    "Tu sistema no tiene un llavero seguro activo (keyring).\n\n"
                    "¿Deseas guardar las credenciales en un archivo privado solo de tu usuario "
                    "(permisos 0600 en ~/.local/share/Pandex/credenciales.json)?",
                )
                if r != QMessageBox.StandardButton.Yes:
                    self.cal_estado.setText("Conexión cancelada: falta un llavero seguro en el sistema.")
                    return
                permitir_archivo = True
        self.cal_estado.setText("Abrí Google en tu navegador: inicia sesión y acepta el acceso a Calendar…")
        self._lanzar_conexion(
            calendar_google.conectar,
            cliente,
            300,
            secreto,
            permitir_archivo=permitir_archivo,
            accion="conectar",
        )

    def _resultado_google(self, ok, texto, accion="conectar", es_conexion=None):
        if es_conexion is True:
            accion = "conectar"
        if ok:
            self._actualizar_badge(self.cal_badge, "estado_ok", "Conectado")
            if accion == "conectar":
                self.google_secret.clear()
                plugins.cambiar_activo(rutas.PLUGINS_PERSONALES, "calendar_google", True)
                if getattr(self, "extensiones_lista", None) is not None:
                    self._refrescar_extensiones()
                self._notificar_cambio_extensiones()
                self.cal_estado.setText("Google Calendar conectado.")
            else:
                self.cal_estado.setText(texto)
        else:
            prefijos = {
                "conectar": "No pude conectar",
                "consultar": "No pude consultar eventos",
                "crear": "No pude crear el evento",
                "actualizar": "No pude actualizar el evento",
            }
            self.cal_estado.setText(f"{prefijos.get(accion, 'No pude completar la acción')}: {texto}")

    def _consultar_google(self):
        self._lanzar_conexion(
            lambda: calendar_google.formatear_eventos(calendar_google.consultar_eventos()),
            accion="consultar",
        )

    def _desconectar_google(self):
        calendar_google.revocar()
        self._actualizar_badge(self.cal_badge, "estado_off", "Desconectado")
        self.cal_estado.setText("Google Calendar desconectado.")

    def _evento_desde_formulario(self):
        titulo = self.cal_titulo.text().strip()
        dt_inicio = self.cal_inicio.dateTime().toPyDateTime().astimezone()
        dt_fin = self.cal_fin.dateTime().toPyDateTime().astimezone()
        if not titulo:
            QMessageBox.warning(self, "Faltan datos", "Indica el título del evento.")
            return None
        if dt_fin <= dt_inicio:
            QMessageBox.warning(self, "Horario inválido", "La hora de fin debe ser posterior a la de inicio.")
            return None
        return {
            "summary": titulo,
            "start": {"dateTime": dt_inicio.isoformat()},
            "end": {"dateTime": dt_fin.isoformat()},
        }

    def _crear_evento_google(self):
        payload = self._evento_desde_formulario()
        if payload is None:
            return
        respuesta = QMessageBox.question(
            self,
            "Crear evento",
            f"Se creará «{payload['summary']}».\n¿Autorizar esta acción?",
        )
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        calendar_google.crear_evento(payload, autorizado=True)
        self._lanzar_conexion(calendar_google.crear_evento_google, payload, accion="crear")

    def _actualizar_evento_google(self):
        evento_id = self.cal_id.text().strip()
        payload = self._evento_desde_formulario()
        if not evento_id or payload is None:
            QMessageBox.warning(self, "Faltan datos", "Indica el ID del evento y sus datos.")
            return
        respuesta = QMessageBox.question(
            self,
            "Actualizar evento",
            f"Se actualizará «{payload['summary']}».\n¿Autorizar esta acción?",
        )
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        calendar_google.actualizar_evento(evento_id, payload, autorizado=True)
        self._lanzar_conexion(calendar_google.actualizar_evento_google, evento_id, payload, accion="actualizar")

    # ---------- Tienda de Extensiones ----------

    def _pagina_extensiones(self):
        pagina = QWidget()
        caja = QVBoxLayout(pagina)
        caja.setContentsMargins(0, 0, 0, 0)
        caja.setSpacing(10)
        caja.addLayout(_titulo("Extensiones", "Extensiones oficiales de Pandex y plugins personales (instala solo paquetes de confianza)."))

        self.extension_buscar = QLineEdit()
        self.extension_buscar.setPlaceholderText("Buscar extensión por nombre, descripción o permiso…")
        self.extension_buscar.setClearButtonEnabled(True)
        caja.addWidget(self.extension_buscar)

        filtros_fila = QHBoxLayout()
        filtros_fila.setSpacing(6)
        self._filtro_extensiones = "todos"
        self._botones_filtro = {}
        for clave, texto in (
            ("todos", "Todos"),
            ("instalados", "Instalados"),
            ("catalogo", "Catálogo"),
            ("personales", "Personales"),
        ):
            btn = QPushButton(texto)
            btn.setProperty("rol", "filtro")
            btn.setCheckable(True)
            btn.setChecked(clave == "todos")
            btn.clicked.connect(lambda _c=False, k=clave: self._seleccionar_filtro_extensiones(k))
            self._botones_filtro[clave] = btn
            filtros_fila.addWidget(btn)
        filtros_fila.addStretch()
        caja.addLayout(filtros_fila)

        contenido = QHBoxLayout()
        contenido.setSpacing(10)
        self.extensiones_lista = QListWidget()
        self.extensiones_lista.setMinimumWidth(235)
        contenido.addWidget(self.extensiones_lista, 2)

        derecha = QFrame()
        derecha.setProperty("rol", "tarjeta")
        detalle_caja = QVBoxLayout(derecha)
        detalle_caja.setContentsMargins(14, 14, 14, 14)
        detalle_caja.setSpacing(10)
        self.extension_detalle = QLabel("Selecciona una extensión para ver sus permisos y huella.")
        self.extension_detalle.setTextFormat(Qt.TextFormat.PlainText)
        self.extension_detalle.setWordWrap(True)
        self.extension_detalle.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        detalle_scroll = QScrollArea()
        detalle_scroll.setWidgetResizable(True)
        detalle_scroll.setFrameShape(QFrame.Shape.NoFrame)
        detalle_scroll.setWidget(self.extension_detalle)
        detalle_caja.addWidget(detalle_scroll, 1)

        fila_catalogo = QHBoxLayout()
        fila_catalogo.setSpacing(8)
        self.extension_accion_catalogo = QPushButton("Instalar")
        self.extension_accion_catalogo.setProperty("rol", "primario")
        self.extension_accion_catalogo.setEnabled(False)
        self.extension_accion_catalogo.setVisible(False)
        self.extension_toggle = QPushButton("Desactivar")
        self.extension_toggle.setEnabled(False)
        fila_catalogo.addWidget(self.extension_accion_catalogo)
        fila_catalogo.addWidget(self.extension_toggle)
        fila_catalogo.addStretch()
        detalle_caja.addLayout(fila_catalogo)

        botones = QHBoxLayout()
        botones.setSpacing(8)
        self.extension_guia = QPushButton("Ver guía")
        self.extension_guia.setEnabled(False)
        self.extension_instalar = QPushButton("Instalar ZIP…")
        self.extension_eliminar = QPushButton("Eliminar")
        self.extension_eliminar.setEnabled(False)
        botones.addWidget(self.extension_guia)
        botones.addWidget(self.extension_instalar)
        botones.addWidget(self.extension_eliminar)
        botones.addStretch()
        detalle_caja.addLayout(botones)
        contenido.addWidget(derecha, 3)
        caja.addLayout(contenido, 1)

        self.extension_buscar.textChanged.connect(lambda _t: self._filtrar_extensiones())
        self.extensiones_lista.currentItemChanged.connect(self._mostrar_extension)
        self.extension_accion_catalogo.clicked.connect(self._accion_catalogo_extension)
        self.extension_toggle.clicked.connect(self._alternar_extension)
        self.extension_guia.clicked.connect(self._ver_guia_extension)
        self.extension_instalar.clicked.connect(self._instalar_extension)
        self.extension_eliminar.clicked.connect(self._eliminar_extension)
        self._refrescar_extensiones()
        return pagina

    def _seleccionar_filtro_extensiones(self, filtro):
        self._filtro_extensiones = filtro
        for clave, btn in self._botones_filtro.items():
            btn.setChecked(clave == filtro)
        self._filtrar_extensiones()

    def _notificar_cambio_extensiones(self):
        if callable(self._al_cambiar_extensiones):
            self._al_cambiar_extensiones()

    def _refrescar_extensiones(self):
        actual = self.extensiones_lista.currentItem()
        id_previo = (actual.data(Qt.ItemDataRole.UserRole) or {}).get("id") if actual is not None else None
        self.extensiones_lista.clear()
        carpeta = rutas.PLUGINS_PERSONALES
        carpeta.mkdir(parents=True, exist_ok=True)
        tienda = [e for e in plugins.listar_tienda(carpeta) if not e.get("oculto_en_tienda")]
        if not tienda:
            item = QListWidgetItem("No hay extensiones disponibles")
            item.setData(Qt.ItemDataRole.UserRole, None)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
            self.extensiones_lista.addItem(item)
            self._mostrar_extension(None, None)
            return
        fila_seleccion = 0
        for idx, entrada in enumerate(tienda):
            if entrada["instalado"]:
                estado_txt = "Activo" if entrada["activo"] else "Desactivado"
                if entrada["actualizable"]:
                    estado_txt += " · Actualizable"
            else:
                estado_txt = "Catálogo"
            item = QListWidgetItem(f"{entrada['nombre']} · {entrada['version']} ({estado_txt})")
            item.setData(Qt.ItemDataRole.UserRole, entrada)
            self.extensiones_lista.addItem(item)
            if id_previo and entrada["id"] == id_previo:
                fila_seleccion = idx
        if self.extensiones_lista.count():
            self.extensiones_lista.setCurrentRow(fila_seleccion)
        self._filtrar_extensiones()

    def _filtrar_extensiones(self):
        texto = self.extension_buscar.text().strip().lower()
        filtro = self._filtro_extensiones
        primer_visible = None
        for i in range(self.extensiones_lista.count()):
            item = self.extensiones_lista.item(i)
            entrada = item.data(Qt.ItemDataRole.UserRole)
            if not entrada:
                continue
            cumple_filtro = (
                filtro == "todos"
                or (filtro == "instalados" and entrada["instalado"])
                or (filtro == "catalogo" and entrada["oficial"])
                or (filtro == "personales" and not entrada["oficial"])
            )
            buscable = " ".join([
                entrada.get("nombre", ""),
                entrada.get("id", ""),
                entrada.get("descripcion", ""),
                entrada.get("propietario", ""),
                " ".join(entrada.get("permisos", [])),
            ]).lower()
            cumple_texto = not texto or texto in buscable
            visible_item = bool(cumple_filtro and cumple_texto)
            item.setHidden(not visible_item)
            if visible_item and primer_visible is None:
                primer_visible = item
        actual = self.extensiones_lista.currentItem()
        if actual is None or actual.isHidden() or actual.data(Qt.ItemDataRole.UserRole) is None:
            if primer_visible is not None:
                self.extensiones_lista.setCurrentItem(primer_visible)
            else:
                self.extensiones_lista.setCurrentItem(None)
                self._mostrar_extension(None, None)

    @staticmethod
    def _texto_permisos(lista_permisos):
        if not lista_permisos:
            return "Ninguno"
        return "\n".join(
            f"• {p}: {plugins.DESCRIPCION_PERMISOS.get(p, p)}"
            for p in lista_permisos
        )

    def _mostrar_extension(self, item, _anterior):
        entrada = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if not entrada:
            self.extension_detalle.setText("Selecciona una extensión para ver sus permisos y huella.")
            self.extension_accion_catalogo.setEnabled(False)
            self.extension_accion_catalogo.setVisible(False)
            self.extension_toggle.setEnabled(False)
            self.extension_guia.setEnabled(False)
            self.extension_eliminar.setEnabled(False)
            return

        origen_txt = "Oficial" if entrada["oficial"] else "Personal"
        if entrada["instalado"]:
            estado_txt = "Instalado (activo)" if entrada["activo"] else "Instalado (desactivado)"
        else:
            estado_txt = f"Disponible en catálogo ({entrada['estado']})"
        version_txt = entrada["version"]
        if entrada.get("actualizable") and entrada.get("version_catalogo"):
            version_txt += f" → {entrada['version_catalogo']} disponible"
        huella = (entrada.get("sha256") or "")[:12] + "…" if entrada.get("sha256") else "N/D"
        descripcion = entrada.get("descripcion") or "Sin descripción."

        self.extension_detalle.setText(
            f"{entrada['nombre']} · {version_txt}\n\n"
            f"{descripcion}\n\n"
            f"Propietario: {entrada.get('propietario', 'N/D')}\n"
            f"Licencia: {entrada['licencia']}\n"
            f"Origen / Estado: {origen_txt} · {estado_txt}\n"
            f"Huella SHA-256: {huella}\n\n"
            f"Permisos:\n{self._texto_permisos(entrada.get('permisos', []))}"
        )

        if entrada["oficial"] and not entrada["instalado"]:
            self.extension_accion_catalogo.setText("Instalar")
            self.extension_accion_catalogo.setEnabled(True)
            self.extension_accion_catalogo.setVisible(True)
        elif entrada["oficial"] and entrada.get("actualizable"):
            self.extension_accion_catalogo.setText(f"Actualizar a {entrada['version_catalogo']}")
            self.extension_accion_catalogo.setEnabled(True)
            self.extension_accion_catalogo.setVisible(True)
        else:
            self.extension_accion_catalogo.setEnabled(False)
            self.extension_accion_catalogo.setVisible(False)

        self.extension_toggle.setEnabled(bool(entrada["instalado"]))
        self.extension_toggle.setText("Desactivar" if entrada.get("activo") else "Activar")
        self.extension_guia.setEnabled(bool(plugins.leer_guia(rutas.PLUGINS_PERSONALES, entrada["id"])))
        self.extension_eliminar.setEnabled(bool(entrada["instalado"]))

    def _accion_catalogo_extension(self):
        item = self.extensiones_lista.currentItem()
        entrada = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if not entrada or not entrada.get("oficial"):
            return
        pid = entrada["id"]
        cat = plugins.CATALOGO_OFICIAL[pid]
        permisos_cat = cat["permisos"]
        mensaje = f"{cat['nombre']} ({cat['version']}) de {cat['propietario']} pide:\n\n"
        mensaje += self._texto_permisos(permisos_cat)
        if entrada["instalado"]:
            nuevos = plugins.permisos_nuevos(entrada.get("permisos", []), permisos_cat)
            if nuevos:
                mensaje += "\n\nPermisos nuevos en esta actualización:\n" + self._texto_permisos(nuevos)
            mensaje += "\n\n¿Actualizar este plugin conservando tu configuración?"
            titulo = "Actualizar plugin oficial"
        else:
            mensaje += "\n\n¿Instalar este plugin oficial?"
            titulo = "Permisos del plugin"

        if QMessageBox.question(self, titulo, mensaje) != QMessageBox.StandardButton.Yes:
            return
        try:
            plugins.instalar_del_catalogo(pid, rutas.PLUGINS_PERSONALES)
            self._refrescar_extensiones()
            self._notificar_cambio_extensiones()
            QMessageBox.information(self, "Plugin listo", f"Listo «{cat['nombre']}».")
        except (plugins.ErrorPaquete, plugins.ErrorManifest) as exc:
            QMessageBox.warning(self, "No pude instalar", str(exc))

    def _alternar_extension(self):
        item = self.extensiones_lista.currentItem()
        entrada = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if not entrada or not entrada.get("instalado"):
            return
        nuevo = not bool(entrada.get("activo"))
        plugins.cambiar_activo(rutas.PLUGINS_PERSONALES, entrada["id"], nuevo)
        self._refrescar_extensiones()
        self._notificar_cambio_extensiones()

    def _instalar_extension(self):
        ruta, _ = QFileDialog.getOpenFileName(self, "Instalar plugin personal", "", "Plugin ZIP (*.zip)")
        if not ruta:
            return
        try:
            manifest = plugins.revisar_personal(ruta)
            destino = rutas.PLUGINS_PERSONALES / manifest["id"]
            ya_existe = destino.exists()
            permisos_txt = self._texto_permisos(manifest["permisos"])
            if ya_existe:
                actuales = []
                try:
                    actuales = plugins.leer_manifest(destino).get("permisos", [])
                except plugins.ErrorManifest:
                    pass
                nuevos = plugins.permisos_nuevos(actuales, manifest["permisos"])
                cuerpo = (
                    f"«{manifest['nombre']}» ya está instalado. ¿Actualizar a {manifest['version']} conservando tu estado?\n\n"
                    f"Permisos:\n{permisos_txt}\n\n"
                    "Aviso: los plugins personales ejecutan código Python en tu equipo. Instala solo paquetes de confianza."
                )
                if nuevos:
                    cuerpo += "\n\nPermisos nuevos solicitados:\n" + self._texto_permisos(nuevos)
                titulo = "Actualizar plugin personal"
            else:
                cuerpo = (
                    f"{manifest['nombre']} ({manifest['version']}) pide:\n\n{permisos_txt}\n\n"
                    "Aviso: los plugins personales ejecutan código Python en tu equipo. Instala solo paquetes de confianza.\n\n"
                    "¿Instalar este plugin personal?"
                )
                titulo = "Permisos del plugin"

            respuesta = QMessageBox.question(self, titulo, cuerpo)
            if respuesta != QMessageBox.StandardButton.Yes:
                return
            if ya_existe:
                plugins.actualizar_personal(ruta, rutas.PLUGINS_PERSONALES)
                accion_txt = "actualizado"
            else:
                plugins.instalar_personal(ruta, rutas.PLUGINS_PERSONALES)
                accion_txt = "instalado"
            self._refrescar_extensiones()
            self._notificar_cambio_extensiones()
            QMessageBox.information(self, f"Plugin {accion_txt}", f"Plugin «{manifest['nombre']}» {accion_txt}.")
        except (plugins.ErrorPaquete, plugins.ErrorManifest) as exc:
            QMessageBox.warning(self, "No pude instalar", str(exc))

    def _eliminar_extension(self):
        item = self.extensiones_lista.currentItem()
        entrada = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if not entrada or not entrada.get("instalado"):
            return
        pid = str(entrada.get("id") or "")
        if not plugins.ID_RE.fullmatch(pid):
            QMessageBox.warning(self, "Error", "Identificador de plugin no válido.")
            return
        respuesta = QMessageBox.question(
            self,
            "Eliminar plugin personal",
            f"¿Eliminar «{entrada['nombre']}» y su estado local?\nEsta acción no se puede deshacer.",
        )
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        base = rutas.PLUGINS_PERSONALES.resolve()
        destino = (base / pid).resolve()
        if not destino.is_relative_to(base) or destino == base:
            QMessageBox.warning(self, "Error", "La ruta del plugin no es válida.")
            return
        if pid == "calendar_google":
            calendar_google.revocar(destino)
        shutil.rmtree(destino, ignore_errors=True)
        for ruta_meta in (plugins._archivo_registro(rutas.PLUGINS_PERSONALES), plugins.archivo_activos(rutas.PLUGINS_PERSONALES)):
            datos_meta = plugins._leer_json_dict(ruta_meta)
            if pid in datos_meta:
                datos_meta.pop(pid, None)
                plugins._escribir_json(ruta_meta, datos_meta)
        self._refrescar_extensiones()
        self._notificar_cambio_extensiones()
        QMessageBox.information(self, "Plugin eliminado", f"Eliminé «{entrada['nombre']}».")

    def _pagina_apariencia(self):
        m = self.config.mascota
        pagina = QWidget()
        marco = QVBoxLayout(pagina)
        marco.setContentsMargins(0, 0, 0, 0)
        marco.addLayout(_titulo("Apariencia", "Cómo se ve tu mascota en el escritorio."))

        contenedor = QWidget()
        caja = QVBoxLayout(contenedor)
        caja.setContentsMargins(0, 0, 8, 0)

        fila = QHBoxLayout()
        self.vista = VistaPrevia(self.config)
        fila.addWidget(self.vista, 0, Qt.AlignmentFlag.AlignTop)
        fila.addSpacing(16)

        form = QFormLayout()
        form.setVerticalSpacing(12)
        self.nombre = QLineEdit(m.get("nombre", "Pandex"))
        form.addRow("Nombre", self.nombre)

        self.personaje = QComboBox()
        form.addRow("Personaje", self.personaje)
        # el ícono de la app: la cara del personaje elegido, u otro fijo
        self.logo = QComboBox()
        self._llenar_combos(m.get("personaje", personajes.POR_DEFECTO),
                            m.get("logo") or logo.SIGUE_AL_PERSONAJE)
        self.personaje.currentIndexChanged.connect(self._personaje_cambiado)
        self.logo.currentIndexChanged.connect(self._mostrar_logo)
        self.logo_vista = QLabel()
        self.logo_vista.setFixedSize(36, 36)
        fila_logo = QHBoxLayout()
        fila_logo.setSpacing(10)
        fila_logo.addWidget(self.logo_vista)
        fila_logo.addWidget(self.logo, 1)
        form.addRow("Logo", fila_logo)
        self._mostrar_logo()

        self.tamano, fila_tamano = self._deslizador(60, 400, int(m.get("tamano", 120)), " px")
        form.addRow("Tamaño", fila_tamano)
        self.opacidad, fila_opacidad = self._deslizador(20, 100, round(float(m.get("opacidad", 1.0)) * 100), " %")
        self.opacidad.valueChanged.connect(lambda v: self.vista.poner(opacidad=v / 100))
        form.addRow("Opacidad", fila_opacidad)
        fila.addLayout(form, 1)
        caja.addLayout(fila)
        caja.addSpacing(14)
        caja.addWidget(self._tarjeta_personaje_propio())
        caja.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(contenedor)
        marco.addWidget(scroll, 1)

        self._personaje_cambiado()
        return pagina

    def _tarjeta_personaje_propio(self):
        tarjeta = _tarjeta()
        caja = QVBoxLayout(tarjeta)
        caja.setContentsMargins(16, 12, 16, 12)
        caja.setSpacing(6)
        caja.addWidget(QLabel("<b>Tu propio personaje</b>"))
        ayuda = QLabel("Explora la galería de Codex Pets o elige una imagen PNG, GIF o JPG (o su ZIP). "
                       "Si tiene varias poses en fila, van en este orden: normal, trabajando, feliz y "
                       "error. El fondo liso se quita solo.")
        ayuda.setProperty("rol", "suave")
        ayuda.setWordWrap(True)
        caja.addWidget(ayuda)
        self.aviso_propio = QLabel()
        self.aviso_propio.setWordWrap(True)
        self.aviso_propio.hide()
        caja.addWidget(self.aviso_propio)
        botones = QHBoxLayout()
        botones.setSpacing(10)
        anadir = QPushButton(iconos.icono("mas"), "Añadir personaje…")
        anadir.clicked.connect(self._anadir_personaje)
        self.explorar_codex_btn = QPushButton(iconos.icono("buscar"), "Explorar Codex Pets…")
        self.explorar_codex_btn.clicked.connect(self._explorar_codex_pets)
        self.quitar_propio = QPushButton("Quitar")
        self.quitar_propio.setToolTip("Quita el personaje elegido arriba (solo los que añadiste tú)")
        self.quitar_propio.clicked.connect(self._quitar_personaje)
        botones.addWidget(anadir)
        botones.addWidget(self.explorar_codex_btn)
        botones.addWidget(self.quitar_propio)
        botones.addStretch()
        caja.addLayout(botones)
        return tarjeta

    def _explorar_codex_pets(self):
        dlg = DialogoCodexPets(self.config, al_aplicar=self._al_instalar_codex, parent=self)
        dlg.exec()

    def _al_instalar_codex(self, ident):
        self._llenar_combos(ident, self.logo.currentData())
        self._personaje_cambiado()
        elegido = personajes.catalogo().get(ident)
        nombre = elegido.nombre if elegido else ident
        self._avisar_propio(f"✓ Listo «{nombre}» desde Codex Pets. Pulsa Guardar para usarlo.")

    def _llenar_combos(self, personaje, logo_elegido):
        for combo in (self.personaje, self.logo):
            combo.blockSignals(True)
            combo.clear()
        self.logo.addItem("Igual que el personaje", logo.SIGUE_AL_PERSONAJE)
        for p in personajes.catalogo().values():
            texto = f"{p.nombre} (tuyo)" if p.propio else p.nombre
            self.personaje.addItem(texto, p.id)
            self.logo.addItem(texto, p.id)
        self.personaje.setCurrentIndex(max(0, self.personaje.findData(personaje)))
        self.logo.setCurrentIndex(max(0, self.logo.findData(logo_elegido)))
        for combo in (self.personaje, self.logo):
            combo.blockSignals(False)

    def _avisar_propio(self, texto, tipo="exito"):
        self.aviso_propio.setText(texto)
        tema.poner_rol(self.aviso_propio, tipo)
        self.aviso_propio.show()

    def _anadir_personaje(self):
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Elige la imagen de tu personaje", "",
            "Imágenes o Codex Pets (*.png *.gif *.webp *.jpg *.jpeg *.zip pet.json)")
        if not ruta:
            return
        nombre, ok = QInputDialog.getText(self, "Añadir personaje", "¿Cómo se llama?",
                                          text=personaje_nuevo.nombre_desde_archivo(ruta))
        if not ok or not nombre.strip():
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            hecho = personaje_nuevo.importar(ruta, nombre, ocupados=personajes.catalogo())
            personajes.recargar()
            if not hecho.ya_estaba:
                logo.guardar_ico(hecho.ident)
        except personaje_nuevo.ErrorPersonaje as exc:
            QApplication.restoreOverrideCursor()
            self._avisar_propio(str(exc), "error")
            return
        except Exception as exc:  # una imagen rara no debe cerrar la ventana
            QApplication.restoreOverrideCursor()
            self._avisar_propio(f"No pude añadirlo: {exc}", "error")
            return
        QApplication.restoreOverrideCursor()
        self._llenar_combos(hecho.ident, self.logo.currentData())
        self._personaje_cambiado()
        if hecho.ya_estaba:
            ya = personajes.catalogo()[hecho.ident].nombre
            self._avisar_propio(f"Ya lo tenías como «{ya}»: lo dejé elegido, sin duplicarlo.")
            return
        if hecho.poses == 1:
            detalle = "la misma imagen para todos los estados"
        else:
            detalle = f"{hecho.poses} poses: " + ", ".join(("normal", "trabajando", "feliz", "error")[:hecho.poses])
        if hecho.animaciones:
            detalle += f"; se mueve en {hecho.animaciones} estado(s)"
        self._avisar_propio(f"✓ Añadí «{nombre.strip()}» ({detalle}). Pulsa Guardar para usarlo.")

    def _quitar_personaje(self):
        p = personajes.catalogo().get(self.personaje.currentData())
        if p is None or not p.propio:
            return
        r = QMessageBox.question(self, "Quitar personaje", f"¿Quito a «{p.nombre}»? Se borra su imagen "
                                 "de Pandex (tu archivo original no se toca).")
        if r != QMessageBox.StandardButton.Yes:
            return
        try:
            personaje_nuevo.quitar(p.id)
        except (OSError, personaje_nuevo.ErrorPersonaje) as exc:
            self._avisar_propio(f"No pude quitarlo: {exc}", "error")
            return
        personajes.recargar()
        logo_actual = self.logo.currentData()
        self._llenar_combos(personajes.POR_DEFECTO,
                            logo.SIGUE_AL_PERSONAJE if logo_actual == p.id else logo_actual)
        self._personaje_cambiado()
        self._avisar_propio(f"Quité a «{p.nombre}».")

    def _personaje_cambiado(self, _indice=None):
        self.vista.poner(self.personaje.currentData())
        self._mostrar_logo()
        p = personajes.catalogo().get(self.personaje.currentData())
        self.quitar_propio.setEnabled(bool(p and p.propio))

    def _logo_elegido(self):
        return logo.elegido({"logo": self.logo.currentData(), "personaje": self.personaje.currentData()})

    def _mostrar_logo(self, _indice=None):
        self.logo_vista.setPixmap(logo.pixmap(36, self.devicePixelRatioF(), self._logo_elegido()))

    def _deslizador(self, minimo, maximo, valor, sufijo):
        deslizador = QSlider(Qt.Orientation.Horizontal)
        deslizador.setRange(minimo, maximo)
        deslizador.setValue(valor)
        etiqueta = QLabel(f"{valor}{sufijo}")
        etiqueta.setProperty("rol", "suave")
        etiqueta.setMinimumWidth(52)
        etiqueta.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        deslizador.valueChanged.connect(lambda v: etiqueta.setText(f"{v}{sufijo}"))
        fila = QHBoxLayout()
        fila.addWidget(deslizador, 1)
        fila.addWidget(etiqueta)
        return deslizador, fila

    def _pagina_comportamiento(self):
        m = self.config.mascota
        pagina = QWidget()
        caja = QVBoxLayout(pagina)
        caja.setContentsMargins(0, 0, 0, 0)
        caja.addLayout(_titulo("Comportamiento", "Cómo te avisa y dónde vive."))

        tarjeta = _tarjeta()
        interno = QVBoxLayout(tarjeta)
        interno.setContentsMargins(16, 14, 16, 14)
        interno.setSpacing(10)
        self.globo = QCheckBox("Mostrar el globo de diálogo")
        self.globo.setChecked(bool(m.get("globo_activo", True)))
        interno.addWidget(self.globo)
        fila = QHBoxLayout()
        fila.addSpacing(26)
        fila.addWidget(QLabel("El globo dura"))
        self.globo_segundos = QSpinBox()
        self.globo_segundos.setRange(2, 30)
        self.globo_segundos.setSuffix(" s")
        self.globo_segundos.setValue(int(m.get("globo_segundos", 5)))
        self.globo.toggled.connect(self.globo_segundos.setEnabled)
        self.globo_segundos.setEnabled(self.globo.isChecked())
        fila.addWidget(self.globo_segundos)
        fila.addStretch()
        interno.addLayout(fila)

        self.encima = QCheckBox("Siempre encima de las demás ventanas")
        self.encima.setChecked(bool(m.get("siempre_encima", True)))
        interno.addWidget(self.encima)
        self.animar = QCheckBox("Mover al personaje mientras trabaja o reacciona (si trae movimientos)")
        self.animar.setToolTip("Solo para personajes con varias poses, como los de Codex Pets.\n"
                               "En reposo siempre queda quieto y no gasta CPU.")
        self.animar.setChecked(bool(m.get("animar", True)))
        interno.addWidget(self.animar)
        self.inicio = QCheckBox("Arrancar con Windows" if rutas.WINDOWS else "Arrancar al iniciar sesión")
        self.inicio.setChecked(accesos.arranca_con_el_sistema())
        interno.addWidget(self.inicio)
        interno.addSpacing(4)
        interno.addWidget(QLabel("<b>Cuando no está haciendo nada</b>"))
        self.modo_siempre = QRadioButton("Quedarse en el escritorio (como siempre)")
        self.modo_hora = QRadioButton("Cerrarse, y abrirse sola a la hora de sus tareas")
        self.modo_hora.setToolTip(
            "No ocupa memoria el resto del día. A la hora de una tarea el sistema abre a Pandex,\n"
            "la hace y se cierra. Si la PC estaba apagada, la hace apenas la prendas.")
        (self.modo_hora if self.config.datos.get("modo") == "a_la_hora" else self.modo_siempre).setChecked(True)
        interno.addWidget(self.modo_siempre)
        interno.addWidget(self.modo_hora)
        nota_modo = QLabel("Las horas se eligen en «Tareas». En los dos modos, si la PC estuvo apagada "
                           "a esa hora, la tarea se hace apenas vuelvas.")
        nota_modo.setProperty("rol", "suave")
        nota_modo.setWordWrap(True)
        interno.addWidget(nota_modo)
        interno.addSpacing(4)
        self.avisar_nuevas = QCheckBox("Avisarme cuando haya una versión nueva (revisa una vez al día)")
        self.avisar_nuevas.setChecked(bool(self.config.datos.get("buscar_actualizaciones", True)))
        interno.addWidget(self.avisar_nuevas)
        self.programador = QCheckBox("Mostrar opciones para programadores")
        self.programador.setToolTip("Agrega al menú el ejemplo «Saludar» y «Recargar tareas»,\n"
                                    "útiles si creas tus propias tareas en tasks/.")
        self.programador.setChecked(bool(self.config.datos.get("modo_programador", False)))
        interno.addWidget(self.programador)
        caja.addWidget(tarjeta)

        caja.addSpacing(10)
        acceso = _tarjeta()
        fila = QHBoxLayout(acceso)
        fila.setContentsMargins(16, 12, 16, 12)
        texto = QLabel("<b>Acceso directo</b><br>Un ícono en tu Escritorio, con el logo que "
                       "elegiste: doble clic y aparece la mascota.")
        texto.setWordWrap(True)
        fila.addWidget(texto, 1)
        crear = QPushButton(iconos.icono("descargar"), "Crear en el Escritorio")
        crear.clicked.connect(self._crear_acceso)
        fila.addWidget(crear)
        caja.addWidget(acceso)

        caja.addSpacing(10)
        espacio = _tarjeta()
        fila = QHBoxLayout(espacio)
        fila.setContentsMargins(16, 12, 16, 12)
        texto = QLabel("<b>Espacio en disco</b><br>Quita lo que Pandex ya no usa: paquetes viejos, "
                       "respaldos de más, cachés y otras copias de Pandex. O desinstálalo por completo.")
        texto.setWordWrap(True)
        fila.addWidget(texto, 1)
        columna = QVBoxLayout()
        liberar = QPushButton("Liberar espacio…")
        liberar.clicked.connect(self._liberar_espacio)
        columna.addWidget(liberar)
        quitar = QPushButton("Desinstalar Pandex…")
        quitar.clicked.connect(self._desinstalar)
        columna.addWidget(quitar)
        fila.addLayout(columna)
        caja.addWidget(espacio)
        caja.addStretch()
        return pagina

    def _desinstalar(self):
        from .desinstalar import DialogoDesinstalar

        def cerrar_pandex():
            self.reject()  # sin guardar: ya no hay nada que guardar
            if self._al_desinstalar:
                self._al_desinstalar()

        DialogoDesinstalar(cerrar_pandex, self).exec()

    def _liberar_espacio(self):
        from . import limpieza as ui_limpieza

        self._hilo_limpieza = ui_limpieza.revisar(self)

    def _pagina_tareas(self):
        pagina = QWidget()
        caja = QVBoxLayout(pagina)
        caja.setContentsMargins(0, 0, 0, 0)
        caja.addLayout(_titulo("Tareas", "Actívalas y elige si corren solas. Si la PC está apagada "
                                         "a esa hora, se hacen apenas la prendas."))
        self.filas = {}
        if not self.tareas:
            vacio = QLabel("No hay tareas en la carpeta tasks/.")
            vacio.setProperty("rol", "suave")
            caja.addWidget(vacio)
            caja.addStretch()
            return pagina

        lista = QWidget()
        filas = QVBoxLayout(lista)
        filas.setContentsMargins(0, 0, 6, 0)
        filas.setSpacing(10)
        for tarea in self.tareas:
            opciones = self.config.tarea(tarea.id)
            tarjeta = _tarjeta()
            interno = QVBoxLayout(tarjeta)
            interno.setContentsMargins(16, 12, 16, 12)
            cabecera = QHBoxLayout()
            nombre = QLabel(f"<b>{html.escape(str(tarea.nombre), quote=True)}</b>")
            cabecera.addWidget(nombre, 1)
            activa = QCheckBox("Activa")
            activa.setChecked(bool(opciones.get("activa", True)))
            cabecera.addWidget(activa)
            interno.addLayout(cabecera)
            if tarea.descripcion:
                descripcion = QLabel(tarea.descripcion)
                descripcion.setProperty("rol", "suave")
                descripcion.setWordWrap(True)
                interno.addWidget(descripcion)
            if not extras.disponible(tarea):
                # función opcional que no instalaste: Pandex no la carga ni la muestra en el menú
                activa.setEnabled(False)
                interno.addLayout(self._fila_instalar(tarea.requiere))
                filas.addWidget(tarjeta)
                self.filas[tarea.id] = (activa, None)
                continue
            if not getattr(tarea, "programable", True):
                # pide algo antes de empezar (p. ej. qué archivos): no tiene sentido a una hora fija
                cron = None
                nota = QLabel("Se usa desde el menú: cada vez eliges qué hacer.")
                nota.setProperty("rol", "suave")
                interno.addWidget(nota)
            else:
                cron = Horario(opciones.get("schedule") or tarea.schedule)
                interno.addWidget(cron)
            if tarea.id == "sync_canvas":
                interno.addLayout(self._fila_navegador(opciones.get("navegador", "auto")))
                interno.addLayout(self._fila_repetidos(bool(opciones.get("repetidos_cada_semana", False))))
                interno.addLayout(self._fila_reconectar(tarea))
            filas.addWidget(tarjeta)
            self.filas[tarea.id] = (activa, cron)
        filas.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(lista)
        caja.addWidget(scroll, 1)
        return pagina

    def _fila_repetidos(self, actual):
        """Elegir si bajar un archivo repetido cada semana (p. ej. una guía o formulario semanal) siempre o solo una vez."""
        fila = QHBoxLayout()
        fila.addWidget(QLabel("Archivos repetidos cada semana"))
        self.repetidos_canvas = QComboBox()
        self.repetidos_canvas.addItem("Descargar solo una vez", False)
        self.repetidos_canvas.addItem("Descargar siempre (en cada semana)", True)
        indice = self.repetidos_canvas.findData(bool(actual))
        self.repetidos_canvas.setCurrentIndex(max(indice, 0))
        self.repetidos_canvas.setToolTip(
            "Si en un curso suben el mismo archivo todas las semanas (p. ej. una guía o formulario semanal),\n"
            "elige si guardarlo solo en la primera semana o en la carpeta de cada semana."
        )
        fila.addWidget(self.repetidos_canvas)
        fila.addStretch()
        return fila

    def _fila_reconectar(self, tarea_canvas=None):
        """Configuración y recuperación de Canvas dentro de Configuración → Tareas (spec 009)."""
        fila = QHBoxLayout()
        fila.setSpacing(8)
        self.configurar_canvas_btn = QPushButton("Configurar Canvas…")
        tema.marcar_primario(self.configurar_canvas_btn)
        self.configurar_canvas_btn.setToolTip(
            "Abre el asistente de Canvas para elegir cursos, carpeta destino y orden."
        )
        self.configurar_canvas_btn.clicked.connect(
            lambda _c=False, t=tarea_canvas: self._configurar_tarea(t)
        )
        fila.addWidget(self.configurar_canvas_btn)
        self.reconectar = QPushButton("Reconectar carpeta de cursos…")
        self.reconectar.setToolTip("Úsalo si renombraste o moviste la carpeta donde Pandex guarda tus cursos.\n"
                                   "No mueve ni borra nada: solo vuelve a apuntar a ella.")
        self.reconectar.clicked.connect(self._reconectar_carpeta)
        fila.addWidget(self.reconectar)
        self.olvidar_sesion = QPushButton("Olvidar mi sesión…")
        self.olvidar_sesion.setToolTip("Borra la sesión de Canvas que guarda el navegador de Pandex.\n"
                                       "No toca tus cursos ni tu configuración: la próxima vez\n"
                                       "inicias sesión otra vez.")
        self.olvidar_sesion.clicked.connect(self._olvidar_sesion)
        fila.addWidget(self.olvidar_sesion)
        fila.addStretch()
        return fila

    def _refrescar_widgets_tareas(self):
        for task_id, (activa, cron) in self.filas.items():
            opciones = self.config.tarea(task_id)
            activa.setChecked(opciones.get("activa", True))
            if cron is not None:
                tipo, hora = leer_horario(opciones.get("schedule"))
                cron.tipo.setCurrentIndex(cron.tipo.findData(tipo))
                cron.hora.setTime(hora)
                cron.cron.setText(opciones.get("schedule") or "")
                cron._mostrar()
        if getattr(self, "navegador_canvas", None) is not None:
            idx = self.navegador_canvas.findData(self.config.tarea("sync_canvas").get("navegador", "auto"))
            self.navegador_canvas.setCurrentIndex(max(idx, 0))
        if getattr(self, "repetidos_canvas", None) is not None:
            idx = self.repetidos_canvas.findData(bool(self.config.tarea("sync_canvas").get("repetidos_cada_semana", False)))
            self.repetidos_canvas.setCurrentIndex(max(idx, 0))

    def _configurar_tarea(self, tarea):
        if tarea is None:
            return
        if callable(self._al_configurar_tarea):
            self._al_configurar_tarea(tarea)
            self._refrescar_widgets_tareas()
            return
        from ..tareas import TaskContext

        ctx = TaskContext(tarea.id, self.config, lambda _t: None)
        tarea.configurar(ctx)
        self._refrescar_widgets_tareas()

    def _abrir_guia_plugin(self, id_plugin, titulo):
        from . import guia

        contenido = plugins.leer_guia(rutas.PLUGINS_PERSONALES, id_plugin)
        guia.DialogoGuia(titulo, contenido, parent=self).exec()

    def _ver_guia_extension(self):
        item = self.extensiones_lista.currentItem()
        entrada = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if not entrada:
            return
        self._abrir_guia_plugin(entrada["id"], entrada["nombre"])

    def _olvidar_sesion(self):
        """PRI-07: con confirmación; no hay nada que deshacer más allá de volver a iniciar sesión."""
        from ..canvas import sesion

        respuesta = QMessageBox.question(
            self, "Olvidar mi sesión",
            "¿Borro la sesión de Canvas que guarda Pandex?\n\nTus cursos, tu historial y tu configuración "
            "no se tocan. La próxima vez que sincronices, inicias sesión otra vez.")
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        fallaron = sesion.olvidar()
        if fallaron:
            QMessageBox.warning(self, "Olvidar mi sesión",
                                "No pude borrar todo: el navegador de Pandex sigue abierto. Ciérralo y vuelve a "
                                "intentar.")
        else:
            QMessageBox.information(self, "Olvidar mi sesión", "Listo: Pandex ya no guarda tu sesión de Canvas.")

    def _reconectar_carpeta(self):
        from pathlib import Path

        from ..canvas import reconectar

        opciones = self.config.tarea("sync_canvas")
        actual = Path(opciones.get("destino") or "")
        inicio = str(actual if actual.is_dir() else actual.parent if actual.parent.is_dir() else Path.home())
        elegida = QFileDialog.getExistingDirectory(
            self, "Elige la carpeta donde están las carpetas de tus cursos", inicio)
        if not elegida:
            return
        try:
            nuevos, informe = reconectar.adaptar(opciones, elegida)
        except reconectar.ErrorReconectar as exc:
            QMessageBox.warning(self, "Reconectar carpeta", str(exc))
            return
        r = QMessageBox.question(self, "Reconectar carpeta",
                                 informe.texto() + "\n\nNo se mueve ni se borra nada. ¿Guardo esto?")
        if r != QMessageBox.StandardButton.Yes:
            return
        reconectar.guardar_copia(opciones, rutas.DATOS)
        opciones.update(nuevos)
        self.config.guardar()
        QMessageBox.information(self, "Reconectar carpeta", "Listo. La próxima sincronización usará esa carpeta.")

    def _fila_navegador(self, actual):
        """Con qué navegador inicias sesión en Canvas (ADR-0001): el tuyo, o el que elijas."""
        from ..canvas import navegador

        fila = QHBoxLayout()
        fila.addWidget(QLabel("Iniciar sesión con"))
        self.navegador_canvas = QComboBox()
        tuyo = navegador.predeterminado()
        self.navegador_canvas.addItem(
            "El que uso siempre" + (f" ({navegador.NOMBRES[tuyo]})" if tuyo else ""), "auto")
        for nombre in navegador.instalados():
            self.navegador_canvas.addItem(navegador.NOMBRES[nombre], nombre)
        indice = self.navegador_canvas.findData(actual)
        self.navegador_canvas.setCurrentIndex(max(indice, 0))
        self.navegador_canvas.setToolTip("Pandex no descarga navegadores: usa el tuyo con un perfil aparte,\n"
                                         "sin tocar tus pestañas, tu historial ni tus contraseñas.")
        fila.addWidget(self.navegador_canvas)
        fila.addStretch()
        return fila

    def _fila_instalar(self, extra):
        datos = extras.EXTRAS[extra]
        fila = QHBoxLayout()
        nota = QLabel(f"No está instalada ({datos['peso']}). Si no la usas, Pandex queda más liviano.")
        nota.setProperty("rol", "suave")
        nota.setWordWrap(True)
        boton = QPushButton(iconos.icono("descargar"), "Instalar")
        fila.addWidget(nota, 1)
        fila.addWidget(boton)

        def instalar():
            from .actualizacion import _Hilo

            boton.setEnabled(False)
            nota.setText("Instalando… tarda unos minutos. Puedes seguir usando Pandex.")

            def trabajo(_aviso):
                try:
                    extras.instalar(extra)
                except extras.ErrorExtra as exc:
                    return str(exc)
                return None

            def _al_instalar(error):
                nota.setText(error or f"✓ Listo: «{datos['nombre']}» ya está en el menú.")
                boton.setEnabled(bool(error))
                if not error:
                    self._notificar_cambio_extensiones()
                    self._refrescar_widgets_tareas()

            hilo = _Hilo(trabajo)
            hilo.listo.connect(_al_instalar)
            hilo.fallo.connect(nota.setText)
            self._hilo_extra = hilo
            hilo.start()

        boton.clicked.connect(instalar)
        return fila

    def _pagina_acerca(self):
        pagina = QWidget()
        caja = QVBoxLayout(pagina)
        caja.setContentsMargins(0, 0, 0, 0)
        caja.addLayout(_titulo("Acerca de"))

        fila = QHBoxLayout()
        logo_ = QLabel()
        logo_.setFixedSize(72, 72)
        logo_.setPixmap(logo.pixmap(72, self.devicePixelRatioF()))
        fila.addWidget(logo_)
        fila.addSpacing(12)
        texto = QLabel(
            f"<b>Pandex {__version__}</b><br>Una mascota que ordena tus cursos de Canvas, "
            "convierte tu material a Markdown y conecta Google Calendar y extensiones opcionales. Todo en tu PC.")
        texto.setWordWrap(True)
        fila.addWidget(texto, 1)
        caja.addLayout(fila)
        caja.addSpacing(14)

        botones = QHBoxLayout()
        actualizar = QPushButton(iconos.icono("descargar"), "Buscar actualizaciones")
        actualizar.clicked.connect(self._buscar_actualizaciones)
        actualizar.setEnabled(self._al_buscar is not None)
        github = QPushButton("Ver en GitHub")
        github.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://github.com/frankrubio/pandex")))
        botones.addWidget(actualizar)
        botones.addWidget(github)
        botones.addStretch()
        caja.addLayout(botones)
        caja.addStretch()
        return pagina

    def _crear_acceso(self):
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            ruta = accesos.crear_en_escritorio(personajes.ruta_icono(self._logo_elegido()))
        except Exception as exc:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Acceso directo", f"No pude crearlo:\n{exc}")
            return
        QApplication.restoreOverrideCursor()
        QMessageBox.information(self, "Acceso directo", "Listo: «Pandex» está en tu Escritorio" + ("" if rutas.WINDOWS else " y en el menú de aplicaciones") + f".\n{ruta}")

    def _buscar_actualizaciones(self):
        if self._al_buscar:
            self._al_buscar()

    # ---------- guardar ----------

    def _guardar(self):
        from .. import pendientes

        horarios_nuevos = {}
        for task_id, (activa, cron) in self.filas.items():
            if cron is not None:
                valor = cron.valor()
                if valor:
                    try:
                        pendientes.disparador(valor)
                    except Exception:
                        QMessageBox.warning(
                            self,
                            "Horario no válido",
                            f"La expresión cron «{valor}» no es válida. Usa 5 campos (ej. 0 19 * * 1-5).",
                        )
                        return
                horarios_nuevos[task_id] = valor

        m = self.config.mascota
        m["nombre"] = self.nombre.text().strip() or "Pandex"
        m["personaje"] = self.personaje.currentData()
        m["logo"] = self.logo.currentData()
        m["tamano"] = self.tamano.value()
        m["opacidad"] = round(self.opacidad.value() / 100, 2)
        m["globo_activo"] = self.globo.isChecked()
        m["globo_segundos"] = self.globo_segundos.value()
        m["siempre_encima"] = self.encima.isChecked()
        m["animar"] = self.animar.isChecked()
        self.config.datos["buscar_actualizaciones"] = self.avisar_nuevas.isChecked()
        self.config.datos["modo_programador"] = self.programador.isChecked()

        for task_id, (activa, cron) in self.filas.items():
            opciones = self.config.tarea(task_id)
            opciones["activa"] = activa.isChecked()
            if cron is not None:
                opciones["schedule"] = horarios_nuevos[task_id]
        if getattr(self, "navegador_canvas", None) is not None:
            self.config.tarea("sync_canvas")["navegador"] = self.navegador_canvas.currentData()
        if getattr(self, "repetidos_canvas", None) is not None:
            self.config.tarea("sync_canvas")["repetidos_cada_semana"] = bool(self.repetidos_canvas.currentData())

        if self.inicio.isChecked() != accesos.arranca_con_el_sistema():
            try:
                if self.inicio.isChecked():
                    accesos.activar_arranque()
                else:
                    accesos.desactivar_arranque()
            except Exception as exc:
                QMessageBox.warning(self, "Arranque automático", f"No pude cambiarlo:\n{exc}")
        self.config.datos["arrancar_con_windows"] = accesos.arranca_con_el_sistema()
        self.config.datos["modo"] = "a_la_hora" if self.modo_hora.isChecked() else "siempre"

        self.config.guardar()
        self.accept()
