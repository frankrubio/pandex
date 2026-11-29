"""Compositor de chat estilo ChatGPT Desktop para delegar tareas a la IA conectada.

Se importa solo bajo demanda al abrir «Delegar a una IA» (0 KB en arranque, P5).
Respeta los permisos del manifiesto, el bloqueo de acciones destructivas (CON-05)
y usa únicamente roles de ``pandex/ui/tema.py`` (IU-01).
"""

from pathlib import Path

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import ia, plugins, rutas
from . import iconos, tema

_HILOS_CHAT = set()

_PROVEEDORES_MENU = (
    ("OpenCode (CLI)", "opencode"),
    ("Antigravity (CLI)", "antigravity"),
    ("Claude Code (CLI)", "claude"),
    ("Codex (CLI)", "codex"),
    ("Gemini (CLI)", "gemini"),
    ("Ollama (local)", "ollama"),
    ("API compatible", "compatible"),
)

_SUGERENCIAS = (
    ("Resumir apuntes", "Resume las ideas clave de este tema en 5 viñetas claras:"),
    ("Planificar mi día", "Ayúdame a organizar mis pendientes de hoy por prioridad y bloques de 45 minutos."),
    ("Explicar un concepto", "Explícame de forma intuitiva y con un ejemplo práctico el concepto de "),
    ("Revisar código", "Revisa este código, detecta errores reales y propón la mejora mínima:\n\n"),
)


class _EntradaCompositor(QPlainTextEdit):
    """Caja multilínea: Enter envía y Shift+Enter inserta salto de línea."""

    enviar_pedido = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setProperty("rol", "compositor_texto")
        self.setPlaceholderText("Pregunta lo que quieras… (Enter para enviar, Shift+Enter nueva línea)")
        self.setMaximumHeight(110)
        self.setMinimumHeight(42)

    def keyPressEvent(self, evento):
        if evento.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if not (evento.modifiers() & Qt.KeyboardModifier.ShiftModifier):
                evento.accept()
                self.enviar_pedido.emit()
                return
        super().keyPressEvent(evento)


class _HiloIA(QThread):
    listo = pyqtSignal(bool, str)

    def __init__(self, prompt, carpeta, manifest):
        super().__init__()
        self._prompt = prompt
        self._carpeta = Path(carpeta)
        self._manifest = manifest
        _HILOS_CHAT.add(self)
        self.finished.connect(lambda: _HILOS_CHAT.discard(self))

    def run(self):
        try:
            estado = ia.leer_estado(self._carpeta)
            proveedor = estado.get("proveedor", "opencode")
            if self._manifest is not None:
                plugins.exigir_permiso(self._manifest, "ia.delegar")
                if proveedor == "compatible":
                    plugins.exigir_permiso(self._manifest, "red.proveedor_ia")
            adaptador = ia.crear_adaptador_desde_estado(self._carpeta)
            res = ia.delegar(self._prompt, adaptador=adaptador)
            if res.ok:
                self.listo.emit(True, res.texto or "(Sin respuesta)")
            else:
                self.listo.emit(False, res.error or "No pude obtener respuesta de la IA.")
        except Exception as exc:
            self.listo.emit(False, str(exc))


class DialogoCompositorIA(QDialog):
    """Ventana interactiva estilo ChatGPT Desktop para conversar o delegar tareas a tu IA."""

    def __init__(self, carpeta=None, manifest=None, parent=None):
        super().__init__(parent)
        self._carpeta = Path(carpeta) if carpeta is not None else (rutas.PLUGINS_PERSONALES / "ia")
        self._manifest = manifest
        self._cerrado = False
        self._ocupado = False
        self._burbuja_pensando = None
        self._trabajadores = []

        self.setWindowTitle("IA · Pandex")
        self.resize(680, 560)
        self.setMinimumSize(520, 420)

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(20, 16, 20, 18)
        raiz.setSpacing(12)

        # Barra superior minimalista tipo ChatGPT Desktop
        barra = QHBoxLayout()
        barra.setSpacing(8)
        ico = QLabel()
        ico.setPixmap(iconos.icono("ia").pixmap(18, 18))
        barra.addWidget(ico)

        self.selector_proveedor = QComboBox()
        for etiqueta, valor in _PROVEEDORES_MENU:
            self.selector_proveedor.addItem(etiqueta, valor)
        estado_actual = ia.leer_estado(self._carpeta)
        prov_actual = estado_actual.get("proveedor", "opencode")
        idx = self.selector_proveedor.findData(prov_actual)
        self.selector_proveedor.setCurrentIndex(max(0, idx))
        self.selector_proveedor.currentIndexChanged.connect(self._cambiar_proveedor)
        barra.addWidget(self.selector_proveedor)

        self.badge_modelo = QLabel()
        self._actualizar_badge_modelo()
        barra.addWidget(self.badge_modelo)
        barra.addStretch()

        self.btn_nuevo = QPushButton("Nuevo chat")
        tema.poner_rol(self.btn_nuevo, "sutil")
        self.btn_nuevo.clicked.connect(self._limpiar_chat)
        barra.addWidget(self.btn_nuevo)
        raiz.addLayout(barra)

        # Zona central: pantalla hero o conversación
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)

        self.contenedor = QWidget()
        self.hilo_layout = QVBoxLayout(self.contenedor)
        self.hilo_layout.setContentsMargins(6, 10, 6, 10)
        self.hilo_layout.setSpacing(14)

        self.panel_hero = self._crear_hero()
        self.hilo_layout.addWidget(self.panel_hero)
        self.hilo_layout.addStretch()
        self.scroll.setWidget(self.contenedor)
        raiz.addWidget(self.scroll, 1)

        # Compositor inferior tipo cápsula ChatGPT
        capsula = QFrame()
        capsula.setProperty("rol", "compositor")
        capsula_l = QHBoxLayout(capsula)
        capsula_l.setContentsMargins(14, 8, 10, 8)
        capsula_l.setSpacing(8)

        self.entrada = _EntradaCompositor()
        self.entrada.textChanged.connect(self._actualizar_boton_enviar)
        self.entrada.enviar_pedido.connect(self._enviar)
        capsula_l.addWidget(self.entrada, 1)

        self.btn_enviar = QPushButton("↑")
        tema.poner_rol(self.btn_enviar, "enviar")
        self.btn_enviar.setToolTip("Enviar (Enter)")
        self.btn_enviar.setEnabled(False)
        self.btn_enviar.clicked.connect(self._enviar)
        capsula_l.addWidget(self.btn_enviar, 0, Qt.AlignmentFlag.AlignBottom)
        raiz.addWidget(capsula)

        self.nota_pie = QLabel("Las acciones destructivas se bloquean automáticamente. Configura claves en Configuración → Conexiones.")
        self.nota_pie.setProperty("rol", "nota")
        self.nota_pie.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.nota_pie.setWordWrap(True)
        raiz.addWidget(self.nota_pie)

    def _crear_hero(self):
        caja = QWidget()
        lay = QVBoxLayout(caja)
        lay.setContentsMargins(16, 36, 16, 16)
        lay.setSpacing(18)

        saludo = QLabel("¿En qué te puedo ayudar?")
        saludo.setProperty("rol", "hero")
        saludo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(saludo)

        sub = QLabel("Escribe abajo o elige una acción rápida para empezar.")
        sub.setProperty("rol", "suave")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(sub)

        rejilla = QGridLayout()
        rejilla.setSpacing(10)
        for i, (titulo, plantilla) in enumerate(_SUGERENCIAS):
            btn = QPushButton(titulo)
            tema.poner_rol(btn, "sugerencia")
            btn.clicked.connect(lambda _c=False, p=plantilla: self._usar_sugerencia(p))
            rejilla.addWidget(btn, i // 2, i % 2)
        lay.addLayout(rejilla)
        return caja

    def showEvent(self, evento):
        super().showEvent(evento)
        tema.preparar_dialogo(self)
        self.entrada.setFocus()

    def done(self, codigo):
        self._cerrado = True
        super().done(codigo)

    def _actualizar_badge_modelo(self):
        estado = ia.leer_estado(self._carpeta)
        modelo = (estado.get("model") or "").strip()
        prov = estado.get("proveedor", "opencode")
        if prov == "compatible":
            texto = modelo or "API"
        elif modelo:
            texto = modelo
        else:
            texto = "CLI local"
        self.badge_modelo.setText(texto)
        tema.poner_rol(self.badge_modelo, "chip")

    def _cambiar_proveedor(self, _idx):
        prov = self.selector_proveedor.currentData()
        estado = ia.leer_estado(self._carpeta)
        ejecutable = estado.get("ejecutable") or prov
        if prov != "compatible" and estado.get("proveedor") != prov:
            ejecutable = prov
        ia.guardar_estado(
            self._carpeta,
            prov,
            ejecutable=ejecutable,
            endpoint=estado.get("endpoint", ""),
            model=estado.get("model", ""),
        )
        self._actualizar_badge_modelo()

    def _usar_sugerencia(self, plantilla):
        self.entrada.setPlainText(plantilla)
        cursor = self.entrada.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.entrada.setTextCursor(cursor)
        self.entrada.setFocus()

    def _actualizar_boton_enviar(self):
        tiene_texto = bool(self.entrada.toPlainText().strip())
        self.btn_enviar.setEnabled(tiene_texto and not self._ocupado)

    def _limpiar_chat(self):
        while self.hilo_layout.count():
            item = self.hilo_layout.takeAt(0)
            w = item.widget()
            if w is not None and w is not self.panel_hero:
                w.deleteLater()
        self.panel_hero.setVisible(True)
        self.hilo_layout.addWidget(self.panel_hero)
        self.hilo_layout.addStretch()
        self._burbuja_pensando = None
        self.entrada.setFocus()

    def _agregar_burbuja(self, texto, es_usuario=False, es_error=False):
        self.panel_hero.setVisible(False)
        # Quitar stretch final temporalmente
        ultimo = self.hilo_layout.count() - 1
        if ultimo >= 0 and self.hilo_layout.itemAt(ultimo).spacerItem() is not None:
            self.hilo_layout.takeAt(ultimo)

        fila = QWidget()
        fila_l = QHBoxLayout(fila)
        fila_l.setContentsMargins(0, 0, 0, 0)
        fila_l.setSpacing(8)

        burbuja = QFrame()
        burbuja.setProperty("rol", "burbuja_usuario" if es_usuario else "burbuja_ia")
        b_l = QVBoxLayout(burbuja)
        b_l.setContentsMargins(14 if es_usuario else 4, 10 if es_usuario else 4, 14 if es_usuario else 4, 10 if es_usuario else 4)
        b_l.setSpacing(6)

        lbl = QLabel(texto)
        lbl.setWordWrap(True)
        lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        if es_error:
            tema.poner_rol(lbl, "error")
        b_l.addWidget(lbl)

        if not es_usuario and not es_error and texto != "Pensando…":
            pie = QHBoxLayout()
            pie.setContentsMargins(0, 2, 0, 0)
            btn_copiar = QPushButton("Copiar")
            tema.poner_rol(btn_copiar, "sutil")
            btn_copiar.clicked.connect(lambda _c=False, t=texto, b=btn_copiar: self._copiar(t, b))
            pie.addWidget(btn_copiar)
            pie.addStretch()
            b_l.addLayout(pie)

        if es_usuario:
            fila_l.addStretch(1)
            fila_l.addWidget(burbuja, 0)
            burbuja.setMaximumWidth(460)
        else:
            ico = QLabel()
            ico.setPixmap(iconos.icono("ia").pixmap(16, 16))
            fila_l.addWidget(ico, 0, Qt.AlignmentFlag.AlignTop)
            fila_l.addWidget(burbuja, 1)

        self.hilo_layout.addWidget(fila)
        self.hilo_layout.addStretch()
        self.scroll.verticalScrollBar().setValue(self.scroll.verticalScrollBar().maximum())
        return fila

    @staticmethod
    def _copiar(texto, boton):
        QGuiApplication.clipboard().setText(texto)
        boton.setText("✓ Copiado")

    def _enviar(self):
        prompt = self.entrada.toPlainText().strip()
        if not prompt or self._ocupado:
            return
        self._ocupado = True
        self.entrada.clear()
        self._actualizar_boton_enviar()

        self._agregar_burbuja(prompt, es_usuario=True)
        self._burbuja_pensando = self._agregar_burbuja("Pensando…", es_usuario=False)

        hilo = _HiloIA(prompt, self._carpeta, self._manifest)
        hilo.listo.connect(self._al_responder)
        self._trabajadores.append(hilo)
        hilo.start()

    def _al_responder(self, ok, texto):
        if self._cerrado:
            return
        self._ocupado = False
        if self._burbuja_pensando is not None:
            self._burbuja_pensando.setParent(None)
            self._burbuja_pensando.deleteLater()
            self._burbuja_pensando = None
        self._agregar_burbuja(texto, es_usuario=False, es_error=not ok)
        self._actualizar_boton_enviar()
        self.entrada.setFocus()


def abrir(carpeta=None, manifest=None, parent=None):
    """Abre el compositor de IA estilo ChatGPT Desktop."""
    if QApplication.instance() is None:
        _app = QApplication([])
    dlg = DialogoCompositorIA(carpeta=carpeta, manifest=manifest, parent=parent)
    dlg.raise_()
    dlg.activateWindow()
    dlg.exec()
    return None
