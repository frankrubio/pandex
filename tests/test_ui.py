"""La interfaz se construye y se pinta sin errores (ventanas invisibles, sin internet)."""

import json
import os
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication  # noqa: E402

from pandex.config import Config  # noqa: E402
from pandex.ui import tema  # noqa: E402

app = QApplication.instance() or QApplication([])


class Interfaz(unittest.TestCase):
    def setUp(self):
        self.carpeta = Path(tempfile.mkdtemp())
        self.config = Config(self.carpeta / "config.json")
        tema.aplicar(app)

    def tearDown(self):
        shutil.rmtree(self.carpeta, ignore_errors=True)

    def test_pagina_de_onedrive_solo_fuera_de_windows(self):
        from unittest import mock

        from pandex import onedrive, rutas
        from pandex.ui import configuracion, onedrive as ui_onedrive

        cuenta = onedrive.Cuenta(
            "pandex-utec",
            "UTEC",
            "business",
            str(self.carpeta / "OneDrive - UTEC"),
            origen="pandex",
            servicio="onedrive",
        )
        remoto_u = onedrive.RemotoUsuario(
            "onedrive-personal",
            "onedrive",
            "personal",
            str(self.carpeta / "user_rclone.conf"),
            carpeta_sugerida=str(self.carpeta / "OneDrive"),
        )
        remoto_g = onedrive.RemotoUsuario(
            "mi-drive",
            "drive",
            "google_drive",
            str(self.carpeta / "user_rclone.conf"),
            carpeta_sugerida=str(self.carpeta / "mi-drive"),
        )
        vinculadas = [cuenta]

        def fake_usar(remoto, carpeta=None, **_k):
            nueva = onedrive.Cuenta(
                remoto.remoto,
                remoto.remoto,
                remoto.tipo,
                str(carpeta or remoto.carpeta_sugerida or self.carpeta / remoto.remoto),
                origen="usuario",
                servicio=remoto.servicio,
                config_rclone=remoto.config_rclone,
            )
            vinculadas.append(nueva)
            return nueva

        with mock.patch.object(onedrive, "cuentas", side_effect=lambda: list(vinculadas)), \
                mock.patch.object(onedrive, "disponible", return_value=True), \
                mock.patch.object(onedrive, "remotos_rclone_usuario", return_value=[remoto_u, remoto_g]), \
                mock.patch.object(onedrive, "usar_remoto_usuario", side_effect=fake_usar) as usar_mock:
            for windows, esperado in ((False, True), (True, False)):
                with mock.patch.object(rutas, "WINDOWS", windows):
                    dlg = configuracion.DialogoConfiguracion(self.config, [])
                    nombres = [dlg.navegacion.item(i).text() for i in range(dlg.navegacion.count())]
                    self.assertEqual("OneDrive y Drive" in nombres, esperado)
                    if esperado:
                        pagina = dlg.paginas.widget(nombres.index("OneDrive y Drive"))
                        self.assertEqual(pagina.lista.count(), 1)
                        self.assertIn("UTEC", pagina.lista.item(0).text())
                        self.assertTrue(pagina.quitar.isEnabled())
                        # Muestra las carpetas detectadas reales (sin inventar Google Drive)
                        self.assertEqual(pagina.lista_detectadas.count(), 2)
                        self.assertIn("mi-drive", pagina.lista_detectadas.item(1).text())
                        self.assertNotIn("Google Drive · carpeta:", pagina.lista_detectadas.item(1).text())
                        pagina.lista_detectadas.setCurrentRow(0)
                        pagina._usar_detectada()
                        usar_mock.assert_called_once_with(remoto_u)
                        self.assertEqual(pagina.lista.count(), 2)
                        self.assertEqual(pagina.lista_detectadas.count(), 1)
                        # Permite elegir otra carpeta para una cuenta detectada o cambiarla después
                        elegida = str(self.carpeta / "mi_drive_custom")
                        with mock.patch.object(ui_onedrive.QFileDialog, "getExistingDirectory", return_value=elegida):
                            pagina.lista_detectadas.setCurrentRow(0)
                            pagina._elegir_carpeta_detectada()
                        self.assertEqual(usar_mock.call_args.kwargs.get("carpeta"), elegida)
                        with mock.patch.object(onedrive, "cambiar_carpeta") as cc_mock, \
                                mock.patch.object(ui_onedrive.QFileDialog, "getExistingDirectory", return_value=elegida):
                            pagina.lista.setCurrentRow(1)
                            pagina._cambiar_carpeta()
                        cc_mock.assert_called_once()
                        # Quitar cuenta de origen="usuario" aclara que no borra el perfil de rclone
                        pagina.lista.setCurrentRow(1)
                        with mock.patch.object(
                            ui_onedrive.QMessageBox,
                            "question",
                            return_value=ui_onedrive.QMessageBox.StandardButton.No,
                        ) as preg:
                            pagina._quitar()
                        self.assertIn("rclone", preg.call_args.args[2])
                    dlg.deleteLater()

    def test_cada_personaje_un_cuadro_fijo_por_estado(self):
        from pandex.ui import personajes

        todos = personajes.catalogo()
        self.assertEqual(next(iter(todos)), "rusty", "Rusty va primero")
        for esperado in ("rusty", "bmo", "robot", "panda_clasico"):
            self.assertIn(esperado, todos)
        for ident, p in todos.items():
            self.assertTrue(p.icono.exists(), f"falta {ident}/icono.ico")
            for estado in personajes.ESTADOS:
                pix = personajes.imagen(ident, estado, 126)
                self.assertFalse(pix.isNull())
                self.assertLessEqual(pix.height(), 126)
                self.assertIs(pix, personajes.imagen(ident, estado, 126), "la segunda vez sale de la caché")
            self.assertFalse(personajes.cabeza(ident).isNull())
        pix = personajes.imagen("rusty", "idle", 126, 1.5)
        self.assertEqual(pix.devicePixelRatio(), 1.5)

    def test_un_personaje_que_no_existe_cae_en_rusty(self):
        from pandex.ui import personajes
        from pandex.ui.mascota import Mascota

        self.assertEqual(personajes.elegir("vectorial").id, "rusty")
        self.config.mascota["personaje"] = "no_existe"
        self.assertEqual(Mascota(self.config).personaje, "rusty")

    def test_el_logo_sigue_al_personaje_o_queda_fijo(self):
        from pandex.ui import logo

        self.assertEqual(logo.elegido({"personaje": "bmo"}), "bmo")
        self.assertEqual(logo.elegido({"personaje": "bmo", "logo": "personaje"}), "bmo")
        self.assertEqual(logo.elegido({"personaje": "bmo", "logo": "robot"}), "robot")
        self.assertEqual(logo.elegido({"personaje": "pixel", "logo": "no_existe"}), "rusty")
        self.assertFalse(logo.icono("bmo").isNull())
        self.assertFalse(logo.pixmap(48, ident="robot").isNull())

    def test_el_acceso_directo_usa_el_icono_del_logo_elegido(self):
        import json
        from unittest import mock

        from pandex import accesos

        ruta = self.carpeta / "config.json"
        casos = [({"personaje": "bmo"}, "bmo"), ({"personaje": "bmo", "logo": "robot"}, "robot"),
                 ({"personaje": "../../algo"}, None), ({}, None)]
        for mascota, esperado in casos:
            ruta.write_text(json.dumps({"mascota": mascota}), encoding="utf-8")
            with mock.patch.object(accesos, "CONFIG_FILE", ruta):
                ico = accesos.icono_elegido()
            self.assertEqual(ico.parent.name if esperado else ico, esperado or accesos.ICONO)

    def test_la_mascota_es_estatica(self):
        from PyQt6.QtCore import QTimer

        from pandex.ui.mascota import Mascota

        m = Mascota(self.config)
        m.show()
        m.set_estado("trabajando")
        activos = [t for t in m.findChildren(QTimer) if t.isActive()]
        self.assertEqual(activos, [], "en reposo o trabajando no corre ningún temporizador")
        m.set_estado("feliz", 1.5)
        self.assertEqual(len([t for t in m.findChildren(QTimer) if t.isActive()]), 1,
                         "solo el disparo único que la devuelve al reposo")
        m.grab()
        m.close()

    def test_dialogos(self):
        from pandex.ui.configuracion import DialogoConfiguracion
        from pandex.ui.informe import DialogoInforme
        from pandex.ui.visor_registro import VisorRegistro

        for dlg in (DialogoConfiguracion(self.config, []), DialogoInforme("Prueba", "línea 1\nlínea 2"),
                    VisorRegistro()):
            self.assertFalse(dlg.grab().isNull())

    def test_configuracion_abre_rapido(self):
        """IU-04: con todas las tareas, Configuración se crea y se muestra en ≤ 1 s en la CI
        (mediana de 3; en la PC de referencia el objetivo es ≤ 300 ms)."""
        import statistics
        import time

        from pandex.tareas import descubrir
        from pandex.ui.configuracion import DialogoConfiguracion

        tareas = descubrir()
        tiempos = []
        for _ in range(3):
            inicio = time.perf_counter()
            dlg = DialogoConfiguracion(self.config, tareas)
            dlg.show()
            app.processEvents()
            tiempos.append(time.perf_counter() - inicio)
            dlg.close()
            dlg.deleteLater()
        self.assertLessEqual(statistics.median(tiempos), 1.0, f"tiempos: {tiempos}")

    def test_liberar_espacio_suma_lo_marcado(self):
        from pandex import limpieza
        from pandex.ui.limpieza import DialogoLiberar

        elementos = [limpieza.Elemento("pip", "Caché de pip", [self.carpeta], 300 * 1024 ** 2, True, "nota"),
                     limpieza.Elemento("copia:x", "Otra copia de Pandex", [self.carpeta], 200 * 1024 ** 2, False)]
        dlg = DialogoLiberar(elementos, liberado=50 * 1024 ** 2)
        self.assertEqual(dlg.titulo.text(), "Puedo liberar 300 MB")
        dlg.casillas[1][0].setChecked(True)
        self.assertEqual(dlg.titulo.text(), "Puedo liberar 500 MB")
        dlg.casillas[0][0].setChecked(False)
        dlg.casillas[1][0].setChecked(False)
        self.assertFalse(dlg.principal.isEnabled())
        self.assertFalse(dlg.grab().isNull())
        vacio = DialogoLiberar([])
        self.assertEqual(vacio.titulo.text(), "No hay nada más que liberar")
        self.assertFalse(vacio.principal.isVisibleTo(vacio))

    def test_al_estrenar_version_limpia_una_sola_vez(self):
        from unittest import mock

        from pandex import __version__
        from pandex.app import PandexApp
        from pandex.ui import limpieza as ui_limpieza

        falso = type("App", (), {"config": self.config, "mascota": mock.Mock()})()
        self.config.datos["version_vista"] = __version__
        with mock.patch.object(ui_limpieza, "revisar") as revisar:
            PandexApp._estrenar_version(falso)
        revisar.assert_not_called()

        self.config.datos["version_vista"] = "2.4.0"
        with mock.patch.object(ui_limpieza, "revisar", side_effect=lambda _p, listo, **_k: listo(5 * 1024 ** 2)):
            PandexApp._estrenar_version(falso)
        self.assertEqual(self.config.datos["version_vista"], __version__)
        self.assertIn("Liberé 5 MB", falso.mascota.decir.call_args.args[0])

    def test_desinstalar_muestra_la_lista_y_no_borra_sin_confirmar(self):
        from pathlib import Path
        from unittest import mock

        from pandex import desinstalar
        from pandex.ui.desinstalar import DialogoDesinstalar

        pasos = [desinstalar.Paso("Datos de Pandex", [Path("/datos/Pandex")])]
        with mock.patch.object(desinstalar, "plan", return_value=pasos) as plan, \
                mock.patch.object(desinstalar, "ejecutar") as ejecutar:
            dlg = DialogoDesinstalar()
            self.assertIn("Datos de Pandex", dlg.lista.toPlainText())
            dlg.conservar.setChecked(False)
            self.assertFalse(plan.call_args.args[1], "sin conservar config.json")
            self.assertFalse(dlg.grab().isNull())
            dlg.reject()
        ejecutar.assert_not_called()

    def test_elegir_navegador_de_canvas(self):
        from unittest import mock

        from pandex.canvas import navegador
        from pandex.ui.configuracion import DialogoConfiguracion

        canvas = type("T", (), {"id": "sync_canvas", "nombre": "Sincronizar Canvas", "descripcion": "",
                                "schedule": None, "programable": True})()
        self.config.tarea("sync_canvas")["navegador"] = "edge"
        with mock.patch.object(navegador, "instalados", return_value=["firefox", "edge"]), \
                mock.patch.object(navegador, "predeterminado", return_value="firefox"):
            dlg = DialogoConfiguracion(self.config, [canvas])
        combo = dlg.navegador_canvas
        self.assertEqual([combo.itemData(i) for i in range(combo.count())], ["auto", "firefox", "edge"])
        self.assertEqual(combo.itemText(0), "El que uso siempre (Firefox)")
        self.assertEqual(combo.currentData(), "edge")
        combo.setCurrentIndex(0)
        dlg._guardar()
        self.assertEqual(self.config.tarea("sync_canvas")["navegador"], "auto")

    def test_reconectar_carpeta_de_cursos(self):
        """Spec 009 (REC-06): un botón para volver a adaptarse a la carpeta renombrada."""
        import shutil
        import tempfile
        from pathlib import Path
        from unittest import mock

        from pandex.ui import configuracion
        from pandex.ui.configuracion import DialogoConfiguracion

        nueva = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, nueva, True)
        (nueva / "Programación I").mkdir()
        canvas = type("T", (), {"id": "sync_canvas", "nombre": "Sincronizar Canvas", "descripcion": "",
                                "schedule": None, "programable": True})()
        tarea = self.config.tarea("sync_canvas")
        tarea.update(destino="/ya/no/existe", cursos=[{"canvas_id": 1, "carpeta": "Programacion_I"}])
        dlg = DialogoConfiguracion(self.config, [canvas])
        self.assertEqual(dlg.reconectar.text(), "Reconectar carpeta de cursos…")
        Mensajes = mock.Mock()
        Mensajes.StandardButton.Yes = 1
        Mensajes.question.return_value = 1
        with mock.patch.object(configuracion.QFileDialog, "getExistingDirectory", return_value=str(nueva)), \
                mock.patch.object(configuracion, "QMessageBox", Mensajes), \
                mock.patch("pandex.canvas.reconectar.guardar_copia") as copia:
            dlg.reconectar.click()
        self.assertEqual(tarea["destino"], str(nueva))
        self.assertEqual(tarea["cursos"][0]["carpeta"], "Programación I")
        copia.assert_called_once()
        self.assertIn("Programacion_I → Programación I", Mensajes.question.call_args.args[2])

        tarea["destino"] = "/ya/no/existe"  # si dices que no, no cambia nada
        Mensajes.question.return_value = 0
        with mock.patch.object(configuracion.QFileDialog, "getExistingDirectory", return_value=str(nueva)), \
                mock.patch.object(configuracion, "QMessageBox", Mensajes):
            dlg.reconectar.click()
        self.assertEqual(tarea["destino"], "/ya/no/existe")

    def test_actualizar_pide_confirmar_y_luego_reinicia(self):
        """ACT-01: nada se instala hasta pulsar «Actualizar ahora»; después reinicia solo."""
        from PyQt6.QtCore import QEventLoop, QTimer

        from pandex import actualizar
        from pandex.ui.actualizacion import DialogoActualizacion

        original = actualizar.aplicar
        aplicados = []
        actualizar.aplicar = lambda avisar=None, **k: aplicados.append(k) or {"modo": "zip", "archivos": 3,
                                                                              "respaldo": None}
        reinicios = []

        def esperar(ms):
            espera = QEventLoop()
            QTimer.singleShot(ms, espera.quit)
            espera.exec()

        try:
            info = {"local": "2.1.0", "remota": "2.2.0", "hay_nueva": True, "novedades": "## 2.2.0"}
            dlg = DialogoActualizacion(lambda: reinicios.append(1), info=info)
            esperar(300)
            self.assertEqual((aplicados, reinicios), ([], []), "sin confirmar no instala")
            dlg.principal.click()
            esperar(2500)
        finally:
            actualizar.aplicar = original
        self.assertEqual(aplicados, [{"info": info}], "instala lo que mostró la ventana")
        self.assertEqual(reinicios, [1], "confirmado: aplica y reinicia solo")
        dlg.deleteLater()

    def test_globo_de_progreso_no_se_reanima(self):
        from pandex.ui.globo import Globo

        g = Globo()
        g.progreso("Voy 1 de 3…", 1, 3)
        g.setWindowOpacity(1.0)
        g._fade.stop()
        g.progreso("Voy 2 de 3…", 2, 3)
        self.assertEqual(g._avance, (2, 3))
        g.ocultar_ya()


class PersonajesPropios(unittest.TestCase):
    """Añadir un personaje desde una imagen: el formato se reconoce solo."""

    def setUp(self):
        self.carpeta = Path(tempfile.mkdtemp())
        self.destino = self.carpeta / "personajes"

    def tearDown(self):
        shutil.rmtree(self.carpeta, ignore_errors=True)

    def _pose(self, color, fondo=(0, 0, 0, 0)):
        from PIL import Image, ImageDraw

        img = Image.new("RGBA", (60, 80), fondo)
        ImageDraw.Draw(img).ellipse((10, 10, 50, 70), fill=color)
        return img

    def test_una_tira_de_poses_se_parte_en_su_orden(self):
        from PIL import Image

        from pandex import personaje_nuevo

        tira = Image.new("RGBA", (240, 80))
        for i, color in enumerate(("red", "green", "blue", "yellow")):
            tira.paste(self._pose(color), (i * 60, 0))
        ruta = self.carpeta / "mi_gato.png"
        tira.save(ruta)
        ident, poses, animaciones, _ = personaje_nuevo.importar(ruta, "Mi gato", self.destino, ocupados={"rusty"})
        self.assertEqual((ident, poses, animaciones), ("mi_gato", 4, 0), "4 poses: se queda con las 4, sin moverse")
        datos = json.loads((self.destino / ident / "personaje.json").read_text(encoding="utf-8"))
        self.assertEqual(datos["cuadros"], {"idle": 0, "trabajando": 1, "feliz": 2, "error": 3})
        self.assertEqual(datos["nombre"], "Mi gato")

    def test_una_imagen_sola_con_fondo_blanco_pierde_el_fondo(self):
        from PIL import Image

        from pandex import personaje_nuevo

        ruta = self.carpeta / "dibujo.jpg"
        self._pose((200, 40, 40, 255), fondo=(255, 255, 255, 255)).convert("RGB").save(ruta, quality=95)
        ident, poses, *_ = personaje_nuevo.importar(ruta, "Dibujo", self.destino)
        self.assertEqual(poses, 1)
        hoja = Image.open(self.destino / ident / "spritesheet.png")
        self.assertEqual(hoja.getpixel((0, 0))[3], 0, "el fondo blanco ya no está")

    def test_un_gif_da_una_pose_por_cuadro_y_el_nombre_no_choca(self):
        from pandex import personaje_nuevo

        ruta = self.carpeta / "rusty.gif"
        cuadros = [self._pose(c).convert("RGB") for c in ("red", "blue", "green")]
        cuadros[0].save(ruta, save_all=True, append_images=cuadros[1:], duration=100)
        ident, poses, *_ = personaje_nuevo.importar(ruta, "Rusty", self.destino, ocupados={"rusty"})
        self.assertEqual((ident, poses), ("rusty_2", 3), "no pisa a un personaje de Pandex")

    def test_el_catalogo_lo_muestra_y_se_puede_quitar(self):
        from unittest import mock

        from pandex import personaje_nuevo
        from pandex.ui import logo, personajes

        ruta = self.carpeta / "zorro.png"
        self._pose("orange").save(ruta)
        ident = personaje_nuevo.importar(ruta, "Zorro", self.destino).ident
        with mock.patch.object(personajes, "PERSONAJES_PROPIOS", self.destino):
            personajes.recargar()
            try:
                p = personajes.catalogo()[ident]
                self.assertTrue(p.propio)
                self.assertFalse(personajes.catalogo()["rusty"].propio)
                self.assertFalse(personajes.imagen(ident, "feliz", 120).isNull())
                logo.guardar_ico(ident)
                self.assertTrue(p.icono.exists())
                personaje_nuevo.quitar(ident, self.destino)
                personajes.recargar()
                self.assertNotIn(ident, personajes.catalogo())
            finally:
                personajes.recargar()
        with self.assertRaises(personaje_nuevo.ErrorPersonaje):
            personaje_nuevo.quitar("rusty", self.destino)

    def _atlas_codex(self, filas=9):
        """Un atlas como los de Codex Pets: 8 columnas de 192×208, un color por fila."""
        from PIL import Image, ImageDraw

        atlas = Image.new("RGBA", (8 * 192, filas * 208))
        dibujo = ImageDraw.Draw(atlas)
        for fila in range(filas):
            for columna in range(6):
                x, y = columna * 192, fila * 208
                dibujo.ellipse((x + 40, y + 30, x + 150, y + 190), fill=(fila * 25, 100, columna * 40, 255))
        return atlas

    def test_un_atlas_de_codex_pets_usa_la_fila_de_cada_estado(self):
        from PIL import Image

        from pandex import personaje_nuevo

        ruta = self.carpeta / "spritesheet.webp"
        self._atlas_codex(11).save(ruta, lossless=True)
        (self.carpeta / "pet.json").write_text(json.dumps({"displayName": "Patito"}), encoding="utf-8")
        self.assertEqual(personaje_nuevo.nombre_desde_archivo(ruta), "Patito")
        ident, poses, animaciones, _ = personaje_nuevo.importar(ruta, "Patito", self.destino)
        self.assertEqual((poses, animaciones), (4, 3), "trabajando, feliz y error se mueven")
        datos = json.loads((self.destino / ident / "personaje.json").read_text(encoding="utf-8"))
        self.assertEqual(len(datos["animaciones"]["feliz"]["cuadros"]), 6, "toda la fila de saludar")
        hoja = Image.open(self.destino / ident / "spritesheet.png")
        ancho = datos["cuadro"][0]
        rojo = [hoja.getpixel((i * ancho + ancho // 2, hoja.height // 2))[0] for i in range(4)]
        # normal = fila 0, trabajando = fila 8 (revisar), feliz = fila 3 (saludar), error = fila 5
        self.assertEqual(rojo, [0, 200, 75, 125])

    def test_el_zip_de_codex_pets_se_abre_directo(self):
        from pandex import personaje_nuevo

        imagen = self.carpeta / "tmp.webp"
        self._atlas_codex().save(imagen, lossless=True)
        ruta = self.carpeta / "duck.zip"
        with zipfile.ZipFile(ruta, "w") as z:
            z.writestr("duck/pet.json", json.dumps({"id": "duck", "displayName": "Pato programador",
                                                    "spritesheetPath": "spritesheet.webp"}))
            z.write(imagen, "duck/spritesheet.webp")
        self.assertEqual(personaje_nuevo.nombre_desde_archivo(ruta), "Pato programador")
        hecho = personaje_nuevo.importar(ruta, "Pato programador", self.destino)
        self.assertEqual((hecho.ident, hecho.poses, hecho.ya_estaba), ("pato_programador", 4, False))
        # la misma mascota otra vez (ahora por su imagen suelta): no se duplica
        otra_vez = personaje_nuevo.importar(imagen, "Otro nombre", self.destino)
        self.assertEqual((otra_vez.ident, otra_vez.ya_estaba), ("pato_programador", True))
        # y Pandex guardó su propia copia: el original se puede borrar
        ruta.unlink()
        imagen.unlink()
        self.assertTrue((self.destino / "pato_programador" / "spritesheet.png").exists())

    def test_elegir_el_pet_json_tambien_sirve(self):
        from pandex import personaje_nuevo

        self._atlas_codex().save(self.carpeta / "spritesheet.webp", lossless=True)
        manifiesto = self.carpeta / "pet.json"
        manifiesto.write_text(json.dumps({"displayName": "Duck", "spritesheetPath": "spritesheet.webp"}),
                              encoding="utf-8")
        self.assertEqual(personaje_nuevo.nombre_desde_archivo(manifiesto), "Duck")
        ident, poses, *_ = personaje_nuevo.importar(manifiesto, "Duck", self.destino)
        self.assertEqual((ident, poses), ("duck", 4))

    def test_un_pet_json_que_apunta_fuera_de_su_carpeta_se_rechaza(self):
        from pandex import personaje_nuevo

        manifiesto = self.carpeta / "pet.json"
        manifiesto.write_text(json.dumps({"spritesheetPath": "../../secreto.png"}), encoding="utf-8")
        with self.assertRaises(personaje_nuevo.ErrorPersonaje):
            personaje_nuevo.importar(manifiesto, "X", self.destino)

    def test_se_mueve_solo_mientras_trabaja_y_vuelve_a_quedarse_quieta(self):
        from unittest import mock

        from PyQt6.QtCore import QTimer

        from pandex import personaje_nuevo
        from pandex.config import Config
        from pandex.ui import personajes
        from pandex.ui.mascota import Mascota

        ruta = self.carpeta / "spritesheet.webp"
        self._atlas_codex().save(ruta, lossless=True)
        ident = personaje_nuevo.importar(ruta, "Patito", self.destino).ident
        with mock.patch.object(personajes, "PERSONAJES_PROPIOS", self.destino):
            personajes.recargar()
            try:
                config = Config(self.carpeta / "config.json")
                config.mascota["personaje"] = ident
                m = Mascota(config)
                m.show()
                activos = lambda: [t for t in m.findChildren(QTimer) if t.isActive()]  # noqa: E731
                self.assertEqual(activos(), [], "en reposo: quieta, sin temporizadores")
                m.set_estado("trabajando")
                self.assertEqual(len(m._cuadros), 6)
                self.assertEqual(len(activos()), 1, "solo el de la animación")
                primero = m._cuadro
                m._siguiente_cuadro()
                self.assertNotEqual(m._cuadro, primero)
                m.grab()
                m.set_estado("idle")
                self.assertEqual(activos(), [], "al volver al reposo se apaga")
                config.mascota["animar"] = False
                m.set_estado("trabajando")
                self.assertEqual(activos(), [], "con las animaciones apagadas, queda fija")
            finally:
                personajes.recargar()

    def test_lo_que_no_es_imagen_da_un_mensaje_claro(self):
        from pandex import personaje_nuevo

        ruta = self.carpeta / "roto.png"
        ruta.write_text("no soy una imagen", encoding="utf-8")
        with self.assertRaises(personaje_nuevo.ErrorPersonaje):
            personaje_nuevo.importar(ruta, "Roto", self.destino)


class HorarioSinCron(unittest.TestCase):
    def test_lee_y_arma_los_horarios_simples(self):
        from PyQt6.QtCore import QTime

        from pandex.ui.configuracion import Horario, armar_horario, leer_horario

        self.assertEqual(leer_horario(None)[0], "manual")
        self.assertEqual(leer_horario("0 19 * * *"), ("diario", QTime(19, 0)))
        self.assertEqual(leer_horario("30 7 * * 1-5"), ("semana", QTime(7, 30)))
        self.assertEqual(leer_horario("*/30 8-18 * * 1-5")[0], "cron")
        self.assertEqual(armar_horario("semana", QTime(19, 5)), "5 19 * * 1-5")
        self.assertIsNone(armar_horario("manual", QTime(19, 5)))
        self.assertEqual(Horario("*/30 8-18 * * 1-5").valor(), "*/30 8-18 * * 1-5", "lo avanzado no se pierde")
        diario = Horario("0 19 * * *")
        self.assertEqual(diario.hora.text().replace("\xa0", " "), "7:00 p. m.")


class ExploradorDeArchivos(unittest.TestCase):
    def setUp(self):
        self.carpeta = Path(tempfile.mkdtemp())
        for nombre in ("Clase 2.pdf", "Clase 10.pdf", "AP3-Sem3.pdf", "Clase 2.md"):
            (self.carpeta / nombre).write_text("x", encoding="utf-8")
        (self.carpeta / "Lecturas").mkdir()

    def tearDown(self):
        shutil.rmtree(self.carpeta, ignore_errors=True)

    def test_columnas_orden_busqueda_y_marcar(self):
        from PyQt6.QtCore import Qt

        from pandex.markdown.navegador import ESTADO, NOMBRE, Navegador

        nav = Navegador([("Pruebas", self.carpeta)])
        nav._mostrar(self.carpeta)
        filas = nav._filas()
        self.assertEqual([f.text(NOMBRE) for f in filas],
                         ["..", "Lecturas", "AP3-Sem3.pdf", "Clase 2.pdf", "Clase 10.pdf"])
        estados = {f.text(NOMBRE): f.text(ESTADO) for f in filas}
        self.assertEqual(estados["Clase 2.pdf"], "✓ Ya en .md")
        self.assertTrue(estados["AP3-Sem3.pdf"].startswith("No:"))

        nav.lista.sortItems(NOMBRE, Qt.SortOrder.DescendingOrder)
        nombres = [f.text(NOMBRE) for f in nav._filas()]
        self.assertEqual(nombres[:2], ["..", "Lecturas"], "«..» y las carpetas siempre arriba")
        self.assertEqual(nombres[2], "Clase 10.pdf")

        nav.buscar.setText("clase")
        visibles = [f.text(NOMBRE) for f in nav._filas() if not f.isHidden()]
        self.assertEqual(sorted(visibles), ["..", "Clase 10.pdf", "Clase 2.pdf"])

        nav._marcar_todo()
        self.assertEqual(len(nav.marcados), 2, "marca el material de estudio visible")
        nav._elegir_marcados()
        self.assertEqual(len(nav.resultado["archivos"]), 2)


class EstiloAntigravityYTienda(unittest.TestCase):
    """IU-01, IU-02, nueva paleta Antigravity, Conexiones y Tienda de Extensiones."""

    def setUp(self):
        self.carpeta = Path(tempfile.mkdtemp())
        self.config = Config(self.carpeta / "config.json")
        tema.aplicar(app)

    def tearDown(self):
        shutil.rmtree(self.carpeta, ignore_errors=True)

    @staticmethod
    def _contraste(hex_a, hex_b):
        def lum(hex_c):
            rgb = [int(hex_c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            lin = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb]
            return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

        l1, l2 = lum(hex_a), lum(hex_b)
        return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)

    def test_contraste_de_paletas(self):
        """IU-02: todo par texto/fondo principal en CLARO y OSCURO tiene contraste >= 4.5:1."""
        pares = [
            ("texto", "fondo"), ("texto", "superficie"), ("texto", "superficie_2"), ("texto", "acento_suave"),
            ("texto_suave", "fondo"), ("texto_suave", "superficie"), ("texto_suave", "superficie_2"),
            ("sobre_acento", "acento"), ("sobre_acento", "acento_hover"),
            ("acento", "fondo"), ("acento", "superficie"), ("acento", "superficie_2"), ("acento", "acento_suave"),
            ("exito", "fondo"), ("exito", "superficie"), ("exito", "superficie_2"), ("exito", "acento_suave"),
            ("aviso", "fondo"), ("aviso", "superficie"), ("aviso", "superficie_2"),
            ("error", "fondo"), ("error", "superficie"),
            ("terracota", "fondo"), ("terracota", "superficie"),
        ]
        for nombre, paleta in (("CLARO", tema.CLARO), ("OSCURO", tema.OSCURO)):
            for fg, bg in pares:
                with self.subTest(tema=nombre, fg=fg, bg=bg):
                    ratio = self._contraste(paleta[fg], paleta[bg])
                    self.assertGreaterEqual(ratio, 4.5, f"{nombre} {fg} sobre {bg}: {ratio:.2f} < 4.5")

    def test_colores_solo_en_tema(self):
        """IU-01: ningún módulo en pandex/ (fuera de tema.py, personajes.py y comentarios) hardcodea #RRGGBB ni font-size."""
        import io
        import re
        import tokenize

        from pandex.rutas import RAIZ

        patron_color = re.compile(r"#[0-9a-fA-F]{6}\b")
        patron_estilo = re.compile(r"\b(?:font-size|border-radius)\s*:")
        excluidos = {"tema.py", "personajes.py"}
        ofensas = []
        for archivo in sorted((RAIZ / "pandex").rglob("*.py")):
            if archivo.name in excluidos:
                continue
            fuente = archivo.read_text(encoding="utf-8")
            for tok in tokenize.generate_tokens(io.StringIO(fuente).readline):
                if tok.type == tokenize.STRING:
                    if patron_color.search(tok.string) or patron_estilo.search(tok.string):
                        ofensas.append(f"{archivo.relative_to(RAIZ)}:{tok.start[0]} -> {tok.string[:40]}")
        self.assertEqual(ofensas, [], f"Estilos hardcoded encontrados: {ofensas}")

    def test_iconos_y_animacion_pagina(self):
        from PyQt6.QtCore import QTimer
        from PyQt6.QtWidgets import QWidget

        from pandex.ui import iconos

        self.assertEqual(tema.FUENTE_TITULO, "Segoe UI Variable Display")
        # estilo tipo ChatGPT: botón principal negro en claro y blanco en oscuro, fondo #212121
        self.assertEqual(tema.CLARO["acento"], "#0D0D0D")
        self.assertEqual(tema.OSCURO["acento"], "#ECECEC")
        self.assertEqual(tema.OSCURO["fondo"], "#212121")
        from PyQt6.QtWidgets import QMenu

        menu = QMenu()
        tema.animar_menu(menu)
        self.assertEqual([t for t in menu.findChildren(QTimer) if t.isActive()], [])
        menu.deleteLater()
        for nombre in ("calendario", "tienda", "escudo"):
            with self.subTest(icono=nombre):
                self.assertFalse(iconos.icono(nombre).isNull())

        w = QWidget()
        tema.animar_cambio_pagina(w)
        activos = [t for t in w.findChildren(QTimer) if t.isActive()]
        self.assertEqual(activos, [])
        w.deleteLater()

    def test_configuracion_conexiones_y_tienda_extensiones(self):
        from unittest import mock

        from PyQt6.QtCore import Qt

        from pandex import app as mod_app, codex_pets, plugins, rutas
        from pandex.ui import configuracion
        from pandex.ui.configuracion import DialogoCodexPets, DialogoConfiguracion

        personal = self.carpeta / "plugins_personales"
        personal.mkdir()
        plugins.sembrar_conectores(personal)
        cambios = []

        with mock.patch.object(rutas, "PLUGINS_PERSONALES", personal), \
                mock.patch.object(configuracion.rutas, "PLUGINS_PERSONALES", personal), \
                mock.patch.object(mod_app, "PLUGINS_PERSONALES", personal):
            dlg = DialogoConfiguracion(self.config, [], al_cambiar_extensiones=lambda: cambios.append(1))
            # Google Calendar (Beta), Codex Pets y Tienda presentes; funciones privadas retiradas de Conexiones
            for attr in ("google_cliente", "google_secret", "cal_aviso_beta", "cal_titulo", "cal_inicio", "cal_fin", "cal_id",
                         "cal_estado", "explorar_codex_btn",
                         "extensiones_lista", "extension_detalle", "extension_instalar", "extension_eliminar"):
                self.assertTrue(hasattr(dlg, attr), f"Falta atributo {attr}")
            self.assertIn("Beta", dlg.cal_aviso_beta.text())
            self.assertIn("recomendable todavía no usarla", dlg.cal_aviso_beta.text())
            for retirado in ("ia_tipo", "ia_badge", "ia_ejecutable", "ia_endpoint", "ia_clave", "ia_modelo",
                             "oculto_int_1", "oculto_estado"):
                self.assertFalse(hasattr(dlg, retirado), f"Atributo retirado aún presente: {retirado}")

            # Tienda: filtros, búsqueda, tema oscuro y desactivar un plugin llama al callback
            self.assertGreaterEqual(dlg.extensiones_lista.count(), 1)
            ids_tienda = [
                dlg.extensiones_lista.item(i).data(Qt.ItemDataRole.UserRole)["id"]
                for i in range(dlg.extensiones_lista.count())
                if dlg.extensiones_lista.item(i).data(Qt.ItemDataRole.UserRole)
            ]
            self.assertIn("calendar_google", ids_tienda)
            dlg.extensiones_lista.setCurrentRow(0)
            self.assertIn("frankrubio", dlg.extension_detalle.text())
            self.assertIn("MIT", dlg.extension_detalle.text())

            dlg._botones_filtro["catalogo"].click()
            self.assertTrue(all(
                not dlg.extensiones_lista.item(i).isHidden()
                for i in range(dlg.extensiones_lista.count())
                if dlg.extensiones_lista.item(i).data(Qt.ItemDataRole.UserRole)
            ))
            dlg.extension_buscar.setText("calendar")
            visibles = [
                dlg.extensiones_lista.item(i).data(Qt.ItemDataRole.UserRole)["id"]
                for i in range(dlg.extensiones_lista.count())
                if not dlg.extensiones_lista.item(i).isHidden() and dlg.extensiones_lista.item(i).data(Qt.ItemDataRole.UserRole)
            ]
            self.assertEqual(visibles, ["calendar_google"])
            dlg.extension_buscar.setText("no_existe_ninguno")
            self.assertFalse(dlg.extension_toggle.isEnabled())
            self.assertIn("Selecciona una extensión", dlg.extension_detalle.text())
            dlg._botones_filtro["todos"].click()
            dlg.extension_buscar.clear()

            dlg.extension_toggle.click()
            self.assertEqual(cambios, [1])

            # Galería Codex Pets construye limpio con respaldo offline
            with mock.patch.object(codex_pets, "buscar_catalogo", return_value={"pets": list(codex_pets.DESTACADOS[:4]), "total": 4, "en_linea": False}):
                dlg_codex = DialogoCodexPets(self.config, parent=dlg, cargar_al_abrir=False)
                dlg_codex._al_cargar_catalogo(0, {"pets": list(codex_pets.DESTACADOS[:4]), "total": 4, "en_linea": False})
                self.assertEqual(dlg_codex.lista.count(), 4)
                self.assertEqual(dlg_codex.instalar_btn.property("rol"), "primario")
                self.assertFalse(dlg_codex.grab().isNull())
                dlg_codex.deleteLater()

            # Tema oscuro renderiza limpio
            tema.aplicar(app, oscuro=True)
            dlg.navegacion.setCurrentRow(dlg.navegacion.count() - 2)
            self.assertFalse(dlg.grab().isNull())
            tema.aplicar(app)

            # Actualizar ZIP con permisos nuevos pide confirmación mencionando el permiso nuevo
            zip_v1 = self.carpeta / "mi_p_v1.zip"
            zip_v2 = self.carpeta / "mi_p_v2.zip"
            for ruta_z, ver, perms in (
                (zip_v1, "1.0.0", ["avisos.locales"]),
                (zip_v2, "1.1.0", ["avisos.locales", "calendario.escribir"]),
            ):
                with zipfile.ZipFile(ruta_z, "w") as zf:
                    zf.writestr("manifest.json", json.dumps({
                        "id": "mi_ext",
                        "nombre": "Mi Extensión",
                        "version": ver,
                        "entrada": "mi_ext.py",
                        "licencia": "MIT",
                        "permisos": perms,
                    }))
                    zf.writestr("mi_ext.py", "class Task:\n    id = 'mi_ext'\n    def run(self, ctx):\n        return {'ok': True}\n")

            plugins.instalar_personal(zip_v1, personal)
            mensajes = mock.Mock()
            mensajes.StandardButton.Yes = 1
            mensajes.StandardButton.No = 0
            mensajes.question.return_value = 1
            with mock.patch.object(configuracion.QFileDialog, "getOpenFileName", return_value=(str(zip_v2), "")), \
                    mock.patch.object(configuracion, "QMessageBox", mensajes):
                dlg._instalar_extension()
            self.assertIn("calendario.escribir", mensajes.question.call_args.args[2])
            self.assertEqual(plugins.leer_manifest(personal / "mi_ext")["version"], "1.1.0")
            self.assertEqual(len(cambios), 2)

            # Verificar _recargar_tareas silencioso en PandexApp
            falsa_app = mock.MagicMock()
            falsa_app.tareas = []
            mod_app.PandexApp._recargar_tareas(falsa_app, silencioso=True)
            falsa_app.mascota.decir.assert_not_called()
            mod_app.PandexApp._recargar_tareas(falsa_app, silencioso=False)
            falsa_app.mascota.decir.assert_called_once()
            dlg.deleteLater()

    def test_configurar_canvas_en_configuracion_y_guias(self):
        """Configurar Canvas vive en Configuración → Tareas y los plugins oficiales tienen guías."""
        from unittest import mock

        from pandex import plugins, tareas as mod_tareas
        from pandex.ui.configuracion import DialogoConfiguracion
        from pandex.ui.guia import DialogoGuia

        personal = self.carpeta / "plugins_personales"
        plugins.sembrar_conectores(personal)

        # 1. Botón Configurar Canvas… dentro de Configuración → Tareas
        configuradas = []
        dlg = DialogoConfiguracion(
            self.config,
            mod_tareas.descubrir(),
            al_configurar_tarea=lambda t: configuradas.append(t.id),
        )
        self.assertTrue(hasattr(dlg, "configurar_canvas_btn"))
        dlg.configurar_canvas_btn.click()
        self.assertEqual(configuradas, ["sync_canvas"])
        self.assertTrue(hasattr(dlg, "extension_guia"))
        dlg.deleteLater()

        # 2. Guía paso a paso embebida en el conector oficial de Google Calendar (Beta)
        guia_cal = plugins.leer_guia(personal, "calendar_google")
        self.assertIn("Google Cloud Console", guia_cal)
        self.assertIn("App de escritorio", guia_cal)
        self.assertIn("Beta", guia_cal)
        visor = DialogoGuia("Google Calendar (Beta)", guia_cal)
        self.assertFalse(visor.openLinks() if hasattr(visor, "openLinks") else visor.visor.openLinks())
        from PyQt6.QtCore import QUrl
        from pandex.ui import guia as mod_guia
        with mock.patch.object(mod_guia.QDesktopServices, "openUrl") as abrir_url:
            visor._abrir_enlace(QUrl("file:///etc/passwd"))
            visor._abrir_enlace(QUrl("http://ejemplo.com"))
            abrir_url.assert_not_called()
            visor._abrir_enlace(QUrl("https://console.cloud.google.com/"))
            abrir_url.assert_called_once()
        self.assertFalse(visor.grab().isNull())
        visor.deleteLater()

    def test_configuracion_y_conexion_onedrive_no_tapan_navegador(self):
        """Configuración es ventana normal no modal y OneDrive cede el frente al navegador."""
        from unittest import mock

        from PyQt6.QtCore import Qt
        from PyQt6.QtWidgets import QWidget

        from pandex import app as mod_app, onedrive as mod_onedrive
        from pandex.ui import configuracion, onedrive as ui_onedrive

        with mock.patch.object(mod_onedrive, "remotos_rclone_usuario", return_value=[]), \
                mock.patch.object(mod_onedrive, "cuentas", return_value=[]):
            dlg = configuracion.DialogoConfiguracion(self.config, [])
            flags = dlg.windowFlags()
            self.assertTrue(bool(flags & Qt.WindowType.Window))
            self.assertFalse(bool(flags & Qt.WindowType.WindowStaysOnTopHint))
            self.assertEqual(flags & Qt.WindowType.WindowType_Mask, Qt.WindowType.Window)
            self.assertEqual(dlg.windowModality(), Qt.WindowModality.NonModal)

            padre = QWidget()
            with mock.patch.object(ui_onedrive._Hilo, "start"):
                conexion = ui_onedrive.DialogoConexion("Personal", padre)
            self.assertFalse(bool(conexion.windowFlags() & Qt.WindowType.WindowStaysOnTopHint))
            self.assertEqual(conexion.windowModality(), Qt.WindowModality.WindowModal)
            conexion._al_estado("Sesión iniciada. Configurando…")
            self.assertIn("Sesión iniciada", conexion.texto.text())
            with mock.patch.object(conexion, "lower") as b_hija, mock.patch.object(padre, "lower") as b_padre:
                conexion._mostrar_enlace("http://127.0.0.1:53682/auth?state=x")
            b_hija.assert_called_once()
            b_padre.assert_called_once()

            # PaginaOneDrive usa open() no bloqueante en vez de exec()
            pagina = ui_onedrive.PaginaOneDrive(
                lambda t, _s=None: configuracion._titulo(t, _s),
                configuracion._tarjeta,
                parent=dlg,
            )
            with mock.patch.object(ui_onedrive.QInputDialog, "getItem", return_value=("OneDrive", True)), \
                    mock.patch.object(ui_onedrive.QInputDialog, "getText", return_value=("Personal", True)), \
                    mock.patch.object(ui_onedrive._Hilo, "start"), \
                    mock.patch.object(ui_onedrive.DialogoConexion, "open") as abrir_no_bloq, \
                    mock.patch.object(ui_onedrive.DialogoConexion, "exec", side_effect=AssertionError("no debe usar exec()")):
                pagina._conectar()
            abrir_no_bloq.assert_called_once()

        # PandexApp._abrir_configuracion usa show() y guarda en _dialogos
        falsa_app = mock.MagicMock()
        falsa_app.config = self.config
        falsa_app.tareas = []
        falsa_app._dialogos = []
        with mock.patch.object(mod_app, "_clase_ui", return_value=configuracion.DialogoConfiguracion), \
                mock.patch.object(configuracion.DialogoConfiguracion, "show") as mostrar, \
                mock.patch.object(configuracion.DialogoConfiguracion, "exec", side_effect=AssertionError("no usar exec()")):
            mod_app.PandexApp._abrir_configuracion(falsa_app)
            self.assertEqual(len(falsa_app._dialogos), 1)
            abierto = falsa_app._dialogos[0]
            mostrar.assert_called_once()
            # Segunda llamada reutiliza el diálogo abierto en vez de abrir otro
            mod_app.PandexApp._abrir_configuracion(falsa_app)
            self.assertEqual(len(falsa_app._dialogos), 1)
            abierto.accepted.emit()
            falsa_app.mascota.recargar_apariencia.assert_called_once()
            abierto.deleteLater()

        conexion.deleteLater()
        padre.deleteLater()
        dlg.deleteLater()

    def test_actualizacion_escapa_html_filtra_enlaces_y_no_reinicia_doble(self):
        from unittest import mock

        from PyQt6.QtCore import QUrl

        from pandex.ui.actualizacion import DialogoActualizacion

        reinicios = []
        dlg = DialogoActualizacion(lambda: reinicios.append(1), info={"hay_nueva": False, "local": "2.9.1"})
        with mock.patch("pandex.ui.actualizacion.QDesktopServices.openUrl") as abrir:
            dlg.novedades.anchorClicked.emit(QUrl("file:///etc/passwd"))
            dlg.novedades.anchorClicked.emit(QUrl("javascript:alert(1)"))
            abrir.assert_not_called()
            dlg.novedades.anchorClicked.emit(QUrl("https://github.com/frankrubio/pandex"))
            abrir.assert_called_once()
        dlg._al_actualizar({"respaldo": "<img src=x onerror=alert(1)>"})
        self.assertNotIn("<img", dlg.detalle.text())
        self.assertIn("&lt;img", dlg.detalle.text())
        dlg._reiniciar_ya()
        dlg._reiniciar_ya()
        self.assertEqual(len(reinicios), 1)
        dlg.deleteLater()

    def test_desinstalar_tiene_casilla_plugins_personales_y_calendario_usa_qdatetimeedit(self):
        from unittest import mock

        from PyQt6.QtWidgets import QDateTimeEdit

        from pandex import desinstalar
        from pandex.ui.configuracion import DialogoConfiguracion
        from pandex.ui.desinstalar import DialogoDesinstalar

        with mock.patch.object(desinstalar, "plan", return_value=[]) as plan:
            dlg_d = DialogoDesinstalar()
            self.assertFalse(dlg_d.borrar_personales.isChecked())
            dlg_d.conservar.setChecked(False)
            dlg_d.borrar_personales.setChecked(True)
            self.assertTrue(plan.call_args.kwargs.get("borrar_personales"))
            dlg_d.reject()

        dlg_c = DialogoConfiguracion(self.config, [])
        self.assertIsInstance(dlg_c.cal_inicio, QDateTimeEdit)
        self.assertIsInstance(dlg_c.cal_fin, QDateTimeEdit)
        dlg_c.deleteLater()


if __name__ == "__main__":
    unittest.main()
