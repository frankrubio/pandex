"""Lo que cambia en Linux: accesos .desktop, Firefox para Canvas y el OCR con Tesseract.

También el par en Windows de «un solo Pandex por PC», con PowerShell simulado.
"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pandex import accesos, despertador, linux_distro
from pandex.canvas import navegador
from pandex.markdown import conversion


class AccesosLinux(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))
        escritorio = self.tmp / "Escritorio"
        escritorio.mkdir()
        entorno = {"XDG_DATA_HOME": str(self.tmp / "datos"), "XDG_CONFIG_HOME": str(self.tmp / "config")}
        for parche in (mock.patch.dict(os.environ, entorno),
                       mock.patch.object(accesos, "WINDOWS", False),
                       mock.patch.object(despertador, "WINDOWS", False),
                       mock.patch.object(accesos, "DATOS", self.tmp / "pandex"),
                       mock.patch.object(accesos, "_carpeta_escritorio", return_value=escritorio),
                       mock.patch("subprocess.run")):
            parche.start()
            self.addCleanup(parche.stop)
        self.escritorio = escritorio

    def test_crea_el_acceso_en_el_menu_y_en_el_escritorio(self):
        ruta = accesos.crear_en_escritorio()
        self.assertEqual(ruta, self.escritorio / "pandex.desktop")
        self.assertTrue(os.access(ruta, os.X_OK))
        self.assertTrue((self.tmp / "datos" / "applications" / "pandex.desktop").exists())
        texto = ruta.read_text(encoding="utf-8")
        self.assertIn("[Desktop Entry]", texto)
        self.assertIn("main.py", texto)
        self.assertIn("Icon=", texto)
        self.assertTrue((self.tmp / "pandex" / "iconos").is_dir())  # el .ico pasó a PNG

    def _dos_copias(self):
        """Una copia vieja (con tu configuración) y una nueva recién descargada."""
        vieja, nueva = self.tmp / "Descargas" / "pandex", self.tmp / "Documentos" / "pandex"
        for carpeta in (vieja, nueva):
            carpeta.mkdir(parents=True)
            (carpeta / "main.py").write_text("", encoding="utf-8")
        (vieja / "config.json").write_text('{"mis": "cursos"}', encoding="utf-8")
        return vieja, nueva

    def test_instalar_otra_copia_no_deja_pandex_dos_veces(self):
        vieja, nueva = self._dos_copias()
        with mock.patch.object(accesos, "INSTALACION", self.tmp / "pandex" / "instalacion.json"), \
                mock.patch.object(accesos, "RAIZ", vieja):
            self.assertIsNone(accesos.instalar_aqui(vieja, vieja / "config.json"), "primera vez: nada que avisar")
            accesos.activar_arranque()
            self.assertIsNone(accesos.instalar_aqui(vieja, vieja / "config.json"), "reinstalar en la misma carpeta")
        with mock.patch.object(accesos, "INSTALACION", self.tmp / "pandex" / "instalacion.json"), \
                mock.patch.object(accesos, "RAIZ", nueva):
            self.assertEqual(accesos.instalar_aqui(nueva, nueva / "config.json"), vieja)
            self.assertIsNone(accesos.instalacion_anterior(nueva), "solo se avisa una vez")
        self.assertEqual((nueva / "config.json").read_text(encoding="utf-8"), '{"mis": "cursos"}')
        for acceso in (self.escritorio / "pandex.desktop", accesos.ruta_inicio()):
            texto = acceso.read_text(encoding="utf-8")
            self.assertIn(str(nueva), texto, f"{acceso.name} abre la copia nueva")
            self.assertNotIn(str(vieja), texto)

    def test_instalar_otra_copia_mueve_tambien_el_despertador(self):
        """PLA-11: el despertador del modo «a la hora» abre la copia nueva y sus horarios no cambian."""
        vieja, nueva = self._dos_copias()
        instalacion = self.tmp / "pandex" / "instalacion.json"
        unidades = self.tmp / "config" / "systemd" / "user"
        with mock.patch.object(accesos, "INSTALACION", instalacion), mock.patch.object(accesos, "RAIZ", vieja), \
                mock.patch.object(despertador, "RAIZ", vieja):
            accesos.instalar_aqui(vieja, vieja / "config.json")
            self.assertFalse((unidades / "pandex.service").exists(), "sin despertador no se crea uno")
            servicio, temporizador = despertador.unidades({"sync_canvas": "0 19 * * 1-5"})
            unidades.mkdir(parents=True)
            (unidades / "pandex.service").write_text(servicio, encoding="utf-8")
            (unidades / "pandex.timer").write_text(temporizador, encoding="utf-8")
        with mock.patch.object(accesos, "INSTALACION", instalacion), mock.patch.object(accesos, "RAIZ", nueva), \
                mock.patch.object(despertador, "RAIZ", nueva), \
                mock.patch.object(despertador, "_systemctl") as systemctl:
            accesos.instalar_aqui(nueva, nueva / "config.json")
        servicio = (unidades / "pandex.service").read_text(encoding="utf-8")
        self.assertIn(str(nueva), servicio)
        self.assertNotIn(str(vieja), servicio)
        self.assertEqual((unidades / "pandex.timer").read_text(encoding="utf-8"), temporizador)
        systemctl.assert_any_call("daemon-reload")

    def test_reconoce_una_copia_instalada_antes_de_anotar_la_carpeta(self):
        """PLA-12: sin ``instalacion.json`` (instalada con 2.4.0) se reconoce por el lanzador del menú."""
        vieja, nueva = self._dos_copias()
        instalacion = self.tmp / "pandex" / "instalacion.json"
        with mock.patch.object(accesos, "INSTALACION", instalacion), mock.patch.object(accesos, "RAIZ", vieja):
            accesos.crear_en_escritorio()  # lo que dejaba el instalador de 2.4.0
            self.assertIsNone(accesos.instalacion_anterior(vieja), "reinstalar en la misma carpeta")
        with mock.patch.object(accesos, "INSTALACION", instalacion), mock.patch.object(accesos, "RAIZ", nueva):
            self.assertEqual(accesos.instalar_aqui(nueva, nueva / "config.json"), vieja)
        self.assertEqual((nueva / "config.json").read_text(encoding="utf-8"), '{"mis": "cursos"}')

    def test_arranque_se_activa_y_se_desactiva(self):
        self.assertFalse(accesos.arranca_con_el_sistema())
        accesos.activar_arranque()
        self.assertTrue(accesos.arranca_con_el_sistema())
        self.assertEqual(accesos.ruta_inicio().parent, self.tmp / "config" / "autostart")
        accesos.desactivar_arranque()
        self.assertFalse(accesos.arranca_con_el_sistema())

    def test_cambiar_icono_reescribe_solo_la_linea_icon(self):
        accesos.crear_en_escritorio()
        otro = accesos.ASSETS_DIR / "personajes" / "rusty" / "icono.ico"
        accesos.cambiar_icono(otro)
        texto = (self.escritorio / "pandex.desktop").read_text(encoding="utf-8")
        self.assertEqual(texto.count("Icon="), 1)
        self.assertIn("rusty.png", texto)
        self.assertIn("Exec=", texto)

    def test_ruta_con_espacios_queda_entre_comillas(self):
        raiz = Path("/home/ana/mi carpeta/$pandex 100%")
        with mock.patch.object(accesos, "RAIZ", raiz):
            texto = accesos._entrada_desktop(None)
        self.assertIn('"/home/ana/mi carpeta/\\$pandex 100%%/main.py"', texto)


class UnaSolaCopiaEnWindows(unittest.TestCase):
    """PLA-11 y PLA-12 en Windows. PowerShell es simulado: lo que haría de verdad se prueba a mano."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.vieja, self.nueva = self.tmp / "Descargas" / "pandex", self.tmp / "Documentos" / "pandex"
        for carpeta in (self.vieja, self.nueva):
            carpeta.mkdir(parents=True)
            (carpeta / "main.py").write_text("", encoding="utf-8")
        (self.vieja / "config.json").write_text('{"mis": "cursos"}', encoding="utf-8")
        self.scripts = []
        for parche in (mock.patch.dict(os.environ, {"APPDATA": str(self.tmp / "AppData")}),
                       mock.patch.object(accesos, "WINDOWS", True),
                       mock.patch.object(despertador, "WINDOWS", True),
                       mock.patch.object(accesos, "DATOS", self.tmp / "datos"),
                       mock.patch.object(accesos, "INSTALACION", self.tmp / "datos" / "instalacion.json"),
                       mock.patch.object(accesos, "RAIZ", self.nueva),
                       mock.patch.object(despertador, "RAIZ", self.nueva),
                       mock.patch("subprocess.run", side_effect=self._powershell)):
            parche.start()
            self.addCleanup(parche.stop)

    def _powershell(self, args, **kwargs):
        script = args[-1]
        self.scripts.append(script)
        if "ScheduledTask" in script:
            salida = ""
        elif "Save()" in script:  # crear un acceso: devuelve dónde quedó
            salida = str(self.tmp / "Escritorio" / "Pandex.lnk")
        else:  # leer el acceso del Escritorio que dejó la copia anterior
            salida = str(self.vieja)
        return subprocess.CompletedProcess(args, 0, stdout=salida + "\n", stderr="")

    def test_reconoce_una_copia_instalada_antes_de_anotar_la_carpeta(self):
        """PLA-12: sin ``instalacion.json``, por el ``WorkingDirectory`` del acceso del Escritorio."""
        self.assertEqual(accesos.instalar_aqui(self.nueva, self.nueva / "config.json"), self.vieja)
        self.assertEqual((self.nueva / "config.json").read_text(encoding="utf-8"), '{"mis": "cursos"}')

    def test_acceso_arranque_y_despertador_abren_la_copia_nueva(self):
        """PLA-11: el arranque y la tarea «Pandex» pasan a la copia nueva; los horarios no se tocan."""
        accesos.carpeta_inicio().mkdir(parents=True)
        (accesos.carpeta_inicio() / "Pandex.lnk").write_bytes(b"")  # tenía el arranque activado
        accesos.instalar_aqui(self.nueva, self.nueva / "config.json")
        crear = [s for s in self.scripts if "Save()" in s]
        self.assertTrue(any("Startup" in s for s in crear), "el arranque se rehace")
        self.assertTrue(all(str(self.nueva / "main.py") in s for s in crear))
        despertar = [s for s in self.scripts if "ScheduledTask" in s]
        self.assertEqual(len(despertar), 1)
        self.assertIn("if (Get-ScheduledTask -TaskName 'Pandex'", despertar[0], "solo si ya estaba")
        self.assertIn("Set-ScheduledTask -TaskName 'Pandex' -Action $a", despertar[0])
        self.assertNotIn("Trigger", despertar[0], "los horarios quedan como estaban")
        self.assertIn(str(self.nueva / "main.py"), despertar[0])
        self.assertNotIn(str(self.vieja), despertar[0])


class OcrConTesseract(unittest.TestCase):
    def test_sin_tesseract_avisa_como_instalarlo(self):
        """DIS-04: el aviso de Tesseract usa el gestor de paquetes de la familia Linux."""
        casos = [
            ("debian", "sudo apt install tesseract-ocr tesseract-ocr-spa"),
            ("fedora", "sudo dnf install tesseract tesseract-langpack-spa"),
            ("arch", "sudo pacman -S --needed tesseract tesseract-data-spa tesseract-data-eng"),
            ("otra", "tesseract"),
        ]
        for familia, esperado in casos:
            with self.subTest(familia=familia), \
                    mock.patch.object(linux_distro, "detectar", return_value=linux_distro.InfoDistro(familia, "Linux")), \
                    mock.patch.object(conversion.shutil, "which", return_value=None):
                ocr = conversion.OcrTesseract()
                self.assertFalse(ocr.disponible)
                self.assertIn(esperado, ocr.motivo)
                if familia == "otra":
                    self.assertNotIn("apt install", ocr.motivo)

    def test_usa_espanol_e_ingles_si_estan(self):
        listado = mock.Mock(stdout="List of available languages (3):\neng\nspa\nosd\n")
        with mock.patch.object(conversion.shutil, "which", return_value="/usr/bin/tesseract"), \
                mock.patch.object(conversion.subprocess, "run", return_value=listado):
            ocr = conversion.OcrTesseract()
        self.assertTrue(ocr.disponible)
        self.assertEqual(ocr.idioma, "spa+eng")

    def test_sin_esos_idiomas_no_queda_disponible(self):
        listado = mock.Mock(stdout="List of available languages (1):\nosd\n")
        casos = [
            ("debian", "sudo apt install tesseract-ocr-spa"),
            ("fedora", "sudo dnf install tesseract-langpack-spa"),
            ("arch", "sudo pacman -S --needed tesseract-data-spa"),
        ]
        for familia, esperado in casos:
            with self.subTest(familia=familia), \
                    mock.patch.object(linux_distro, "detectar", return_value=linux_distro.InfoDistro(familia, "Linux")), \
                    mock.patch.object(conversion.shutil, "which", return_value="/usr/bin/tesseract"), \
                    mock.patch.object(conversion.subprocess, "run", return_value=listado):
                ocr = conversion.OcrTesseract()
                self.assertFalse(ocr.disponible)
                self.assertIn(esperado, ocr.motivo)

    def test_crear_ocr_elige_segun_el_sistema(self):
        with mock.patch.object(conversion.sys, "platform", "linux"), \
                mock.patch.object(conversion.shutil, "which", return_value=None):
            self.assertIsInstance(conversion.crear_ocr(), conversion.OcrTesseract)


class FamiliasLinux(unittest.TestCase):
    """DIS-01, DIS-02 y DIS-04: detección de las 3 familias (Debian/Ubuntu, Fedora, Arch) sin sudo."""

    def _os_release(self, texto):
        tmp = Path(tempfile.mkdtemp(prefix="pandex-distro-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        ruta = tmp / "os-release"
        ruta.write_text(texto, encoding="utf-8")
        return ruta

    def test_detecta_las_tres_familias_desde_os_release(self):
        casos = [
            ('NAME="Linux Mint"\nID=linuxmint\nID_LIKE="ubuntu debian"\n', "debian", "Linux Mint"),
            ('PRETTY_NAME="Ubuntu 24.04.1 LTS"\nID=ubuntu\nID_LIKE=debian\n', "debian", "Ubuntu 24.04.1 LTS"),
            ('PRETTY_NAME="Fedora Linux 41 (Workstation Edition)"\nID=fedora\n', "fedora", "Fedora Linux 41 (Workstation Edition)"),
            ('PRETTY_NAME="Nobara Linux 41"\nID=nobara\nID_LIKE=fedora\n', "fedora", "Nobara Linux 41"),
            ('PRETTY_NAME="CachyOS"\nID=cachyos\nID_LIKE=arch\n', "arch", "CachyOS"),
            ('PRETTY_NAME="Arch Linux"\nID=arch\n', "arch", "Arch Linux"),
            ('PRETTY_NAME="Manjaro Linux"\nID=manjaro\nID_LIKE=arch\n', "arch", "Manjaro Linux"),
        ]
        for contenido, familia_esperada, nombre_esperado in casos:
            with self.subTest(distro=nombre_esperado):
                info = linux_distro.detectar(os_release=self._os_release(contenido), gestores=())
                self.assertEqual(info.familia, familia_esperada)
                self.assertEqual(info.nombre, nombre_esperado)

    def test_respaldo_por_gestor_de_paquetes_y_distro_desconocida(self):
        vacio = self._os_release('PRETTY_NAME="Mi Linux"\nID=milinux\n')
        self.assertEqual(linux_distro.detectar(os_release=vacio, gestores=("pacman",)).familia, "arch")
        self.assertEqual(linux_distro.detectar(os_release=vacio, gestores=("dnf5",)).familia, "fedora")
        self.assertEqual(linux_distro.detectar(os_release=vacio, gestores=("apt-get",)).familia, "debian")
        otra = linux_distro.detectar(os_release=self._os_release('PRETTY_NAME="openSUSE Tumbleweed"\nID=opensuse-tumbleweed\n'),
                                     gestores=())
        self.assertEqual(otra.familia, "otra")
        self.assertNotIn("apt install", linux_distro.comando_instalar("rclone", familia="otra"))
        self.assertIn("rclone", linux_distro.comando_instalar("rclone", familia="otra"))

    def test_agrupa_varios_paquetes_sin_duplicados(self):
        self.assertEqual(
            linux_distro.comando_paquetes(["xcb_cursor", "rclone", "rclone", "firefox"], familia="arch"),
            "sudo pacman -S --needed xcb-util-cursor rclone fuse3 firefox",
        )
        self.assertEqual(
            linux_distro.comando_paquetes(["venv", "xcb_cursor", "rclone"], familia="fedora"),
            "sudo dnf install python3 xcb-util-cursor rclone fuse3",
        )
        self.assertEqual(
            linux_distro.comando_paquetes(["venv", "xcb_cursor", "rclone"], familia="debian"),
            "sudo apt install python3-venv libxcb-cursor0 rclone fuse3",
        )

    def test_navegador_usa_el_gestor_de_la_familia_en_linux(self):
        for familia, esperado in (
            ("debian", "sudo apt install firefox"),
            ("fedora", "sudo dnf install firefox"),
            ("arch", "sudo pacman -S --needed firefox"),
        ):
            with self.subTest(familia=familia), \
                    mock.patch.object(linux_distro, "detectar", return_value=linux_distro.InfoDistro(familia, "Linux")), \
                    mock.patch.object(navegador, "WINDOWS", False), \
                    mock.patch.object(navegador, "ruta", return_value=None), \
                    mock.patch.object(navegador, "recordado", return_value=None), \
                    mock.patch.object(navegador, "predeterminado", return_value=None):
                with self.assertRaises(navegador.SinInstalar) as error:
                    navegador.elegir("auto")
                self.assertIn(esperado, str(error.exception))


class PrepararLinux(unittest.TestCase):
    """DIS-05: XWayland cuando hay DISPLAY, Wayland nativo si no hay DISPLAY, offscreen sin pantalla."""

    def _correr(self, entorno):
        import main as entrada

        limpio = dict(entorno)
        with mock.patch.object(entrada.sys, "platform", "linux"), \
                mock.patch.dict(os.environ, limpio, clear=True):
            entrada.preparar_linux()
            return os.environ.get("QT_QPA_PLATFORM")

    def test_xwayland_usa_xcb(self):
        self.assertEqual(self._correr({"WAYLAND_DISPLAY": "wayland-0", "DISPLAY": ":0"}), "xcb")

    def test_wayland_puro_sin_display_no_fuerza_xcb(self):
        self.assertIsNone(self._correr({"WAYLAND_DISPLAY": "wayland-0"}))

    def test_sin_pantalla_usa_offscreen(self):
        self.assertEqual(self._correr({}), "offscreen")

    def test_respeta_eleccion_del_usuario(self):
        self.assertEqual(
            self._correr({"WAYLAND_DISPLAY": "wayland-0", "DISPLAY": ":0", "QT_QPA_PLATFORM": "wayland"}),
            "wayland",
        )


if __name__ == "__main__":
    unittest.main()
