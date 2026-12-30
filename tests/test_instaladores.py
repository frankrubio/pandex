"""Instalar sin Python previo (spec 006, PLA-03): el Python portátil se baja fijo y comprobado.

La descarga real y los dos instaladores completos los prueba el job ``instaladores`` de la CI
(con ``PANDEX_PYTHON=portatil``). Aquí, sin internet: el archivo con las huellas, la lógica de
``python_portatil.sh`` con un ``curl`` falso, y que el resto de Pandex respete ``.python/``.
"""

import hashlib
import io
import os
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pandex import red, rutas
from pandex.rutas import RAIZ

FIJO = RAIZ / "herramientas" / "python_portatil.txt"
SISTEMAS = {"linux-x86_64", "linux-aarch64", "windows-x86_64"}


def leer_fijo(ruta=FIJO):
    filas = {}
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        if linea.strip() and not linea.startswith("#"):
            sistema, huella, url = linea.split()
            filas[sistema] = (huella, url)
    return filas


class VersionFija(unittest.TestCase):
    def test_cada_sistema_tiene_huella_y_url_de_github(self):
        filas = leer_fijo()
        self.assertEqual(set(filas), SISTEMAS)
        for sistema, (huella, url) in filas.items():
            with self.subTest(sistema=sistema):
                self.assertRegex(huella, r"^[0-9a-f]{64}$")
                red.exigir(url, {"github.com"})  # solo https y solo ese host
                self.assertIn("/astral-sh/python-build-standalone/releases/download/", url)
                self.assertTrue(url.endswith("-install_only_stripped.tar.gz"), url)

    def test_la_version_es_una_que_prueba_la_ci(self):
        versiones = {re.search(r"cpython-(3\.\d+)\.\d+", url).group(1) for _h, url in leer_fijo().values()}
        self.assertEqual(len(versiones), 1, "los tres sistemas con la misma versión")
        ci = (RAIZ / ".github" / "workflows" / "pruebas.yml").read_text(encoding="utf-8")
        self.assertIn(f'"{versiones.pop()}"', ci)


def _tar_con_python(destino, binario="bin/python3"):
    """Un .tar.gz como el de python-build-standalone, con un «python» de mentira."""
    with tarfile.open(destino, "w:gz") as tar:
        datos = b"#!/bin/sh\necho 3.13\n"
        info = tarfile.TarInfo(f"python/{binario}")
        info.size, info.mode = len(datos), 0o755
        tar.addfile(info, io.BytesIO(datos))
    return hashlib.sha256(Path(destino).read_bytes()).hexdigest()


def _ejecutable(ruta, texto):
    ruta.write_text(texto, encoding="utf-8")
    ruta.chmod(ruta.stat().st_mode | stat.S_IXUSR)


@unittest.skipIf(rutas.WINDOWS or not shutil.which("bash"), "python_portatil.sh es para Linux")
class PythonPortatilEnLinux(unittest.TestCase):
    """``herramientas/python_portatil.sh`` con un ``curl`` y un ``uname`` de mentira."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pandex-portatil-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.raiz = self.tmp / "pandex"
        (self.raiz / "herramientas").mkdir(parents=True)
        shutil.copy2(RAIZ / "herramientas" / "python_portatil.sh", self.raiz / "herramientas")
        self.servido = self.tmp / "servido.tar.gz"
        self.huella = _tar_con_python(self.servido)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.pedidos = self.tmp / "pedidos.txt"
        # curl falso: anota la URL y «descarga» el archivo servido en el destino de -o
        _ejecutable(self.bin / "curl", f"""#!/bin/sh
destino=""; url=""
while [ $# -gt 0 ]; do
    case "$1" in -o) destino="$2"; shift ;; http*) url="$1" ;; esac
    shift
done
echo "$url" >> "{self.pedidos}"
cp "{self.servido}" "$destino"
""")
        self.maquina("x86_64")

    def maquina(self, nombre):
        _ejecutable(self.bin / "uname", f"#!/bin/sh\necho {nombre}\n")

    def fijo(self, huella=None):
        url = "https://github.com/astral-sh/python-build-standalone/releases/download/1/cpython-3.13.0.tar.gz"
        (self.raiz / "herramientas" / "python_portatil.txt").write_text(
            "# comentario\n"
            f"linux-x86_64 {huella or self.huella} {url}\n"
            f"windows-x86_64 {'0' * 64} https://github.com/otro.tar.gz\n", encoding="utf-8")

    def correr(self, respuesta="", **entorno):
        env = {**os.environ, "PATH": f"{self.bin}:/usr/bin:/bin", **entorno}
        env.pop("PANDEX_PYTHON", None)
        env.update(entorno)
        return subprocess.run(["bash", "herramientas/python_portatil.sh"], cwd=self.raiz, input=respuesta,
                              capture_output=True, text=True, env=env, timeout=60)

    def sin_restos(self):
        return sorted(p.name for p in self.raiz.iterdir() if p.name.startswith(".python-"))

    def test_baja_comprueba_y_deja_python_en_la_carpeta(self):
        self.fijo()
        r = self.correr(PANDEX_PYTHON="portatil")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.access(self.raiz / ".python" / "bin" / "python3", os.X_OK))
        self.assertEqual(self.sin_restos(), [], "ni el archivo descargado ni la carpeta temporal")
        self.assertIn("cpython-3.13.0.tar.gz", self.pedidos.read_text(encoding="utf-8"))

    def test_si_no_coincide_la_huella_no_lo_usa(self):
        self.fijo(huella="f" * 64)
        r = self.correr(PANDEX_PYTHON="portatil")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("SHA-256", r.stdout)
        self.assertFalse((self.raiz / ".python").exists())
        self.assertEqual(self.sin_restos(), [])

    def test_pregunta_antes_y_respeta_el_no(self):
        self.fijo()
        r = self.correr(respuesta="n\n")
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(self.pedidos.exists(), "dijiste que no: no descarga nada")
        self.assertFalse((self.raiz / ".python").exists())
        r = self.correr(respuesta="\n")  # Enter = sí
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.raiz / ".python" / "bin" / "python3").exists())

    def test_equipo_sin_python_portatil_no_descarga(self):
        self.fijo()
        self.maquina("riscv64")
        r = self.correr(PANDEX_PYTHON="portatil")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("riscv64", r.stdout)
        self.assertFalse(self.pedidos.exists())

    def test_un_archivo_sin_python_dentro_no_se_usa(self):
        self.huella = _tar_con_python(self.servido, binario="otra/cosa")
        self.fijo()
        r = self.correr(PANDEX_PYTHON="portatil")
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse((self.raiz / ".python").exists())
        self.assertEqual(self.sin_restos(), [])


@unittest.skipIf(rutas.WINDOWS or not shutil.which("bash"), "distro_linux.sh e instalar.sh son para Linux")
class DistroLinuxEnShell(unittest.TestCase):
    """DIS-01, DIS-02 y DIS-03: detección en shell, paridad con Python e instalar.sh --revisar."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pandex-distro-sh-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _os_release(self, texto):
        ruta = self.tmp / "os-release"
        ruta.write_text(texto, encoding="utf-8")
        return ruta

    def _llamar_helper(self, comando_sh, os_release=None, path=None):
        env = {**os.environ}
        if os_release is not None:
            env["PANDEX_OS_RELEASE"] = str(os_release)
        if path is not None:
            env["PATH"] = path
        script = f'source "{RAIZ / "herramientas" / "distro_linux.sh"}"\n{comando_sh}\n'
        return subprocess.run([shutil.which("bash"), "-c", script], capture_output=True, text=True, env=env, timeout=30)

    def test_tabla_shell_coincide_con_python(self):
        """DIS-02: los comandos de distro_linux.sh y pandex/linux_distro.py nunca divergen."""
        from pandex import linux_distro

        claves = ("venv", "xcb_cursor", "rclone", "tesseract", "tesseract_spa", "ghostscript", "firefox", "curl", "git")
        for familia in ("debian", "fedora", "arch", "otra"):
            for clave in claves:
                with self.subTest(familia=familia, clave=clave):
                    r = self._llamar_helper(f'PANDEX_FAMILIA="{familia}"; pandex_comando_instalar "{clave}"')
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertEqual(r.stdout.strip(), linux_distro.comando_instalar(clave, familia=familia))

    def test_detecta_familias_desde_os_release_y_gestores(self):
        casos = [
            ('PRETTY_NAME="Linux Mint 22"\nID=linuxmint\nID_LIKE="ubuntu debian"\n', "debian", "Linux Mint 22"),
            ('PRETTY_NAME="Fedora Linux 41"\nID=fedora\n', "fedora", "Fedora Linux 41"),
            ('PRETTY_NAME="CachyOS"\nID=cachyos\nID_LIKE=arch\n', "arch", "CachyOS"),
            ('PRETTY_NAME="openSUSE"\nID=opensuse-tumbleweed\n', "otra", "openSUSE"),
        ]
        sin_gestores = self.tmp / "bin-vacio"
        sin_gestores.mkdir()
        for contenido, fam, nombre in casos:
            with self.subTest(distro=nombre):
                r = self._llamar_helper(
                    'pandex_detectar_distro; printf "%s|%s\\n" "$PANDEX_FAMILIA" "$PANDEX_DISTRO_NOMBRE"',
                    os_release=self._os_release(contenido),
                    path=f"{sin_gestores}",
                )
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(r.stdout.strip(), f"{fam}|{nombre}")

    def test_instalar_revisar_por_familia(self):
        """DIS-03: instalar.sh --revisar diagnostica sin crear .venv y da comandos por familia."""
        casos = [
            ('PRETTY_NAME="Linux Mint 22"\nID=linuxmint\nID_LIKE="ubuntu debian"\n', "familia Debian/Ubuntu", "sudo apt install"),
            ('PRETTY_NAME="Fedora Linux 41"\nID=fedora\n', "familia Fedora", "sudo dnf install"),
            ('PRETTY_NAME="CachyOS"\nID=cachyos\nID_LIKE=arch\n', "familia Arch", "sudo pacman -S --needed"),
            ('PRETTY_NAME="openSUSE"\nID=opensuse-tumbleweed\n', "otra", None),
        ]
        # Entorno simulado sin navegador/rclone/gs/xcb para comprobar los avisos agrupados
        bin_falso = self.tmp / "bin"
        bin_falso.mkdir()
        for util in ("uname", "dirname", "grep", "cut", "tr", "sed", "head", "python3"):
            origen = shutil.which(util)
            if origen:
                os.symlink(origen, bin_falso / util)
        for contenido, etiqueta, gestor in casos:
            with self.subTest(etiqueta=etiqueta):
                env = {
                    **os.environ,
                    "PATH": str(bin_falso),
                    "PANDEX_OS_RELEASE": str(self._os_release(contenido)),
                    "PANDEX_SIN_LDCONFIG": "1",
                }
                r = subprocess.run([shutil.which("bash"), str(RAIZ / "instalar.sh"), "--revisar"], cwd=self.tmp,
                                   capture_output=True, text=True, env=env, timeout=30)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertFalse((self.tmp / ".venv").exists(), "--revisar no crea .venv")
                self.assertIn(etiqueta, r.stdout)
                if gestor:
                    self.assertIn(gestor, r.stdout)
                else:
                    self.assertIn("Instálalos con:  instala ", r.stdout)
                    self.assertIn("Referencia:", r.stdout)
                    self.assertIn("Debian/Ubuntu/Mint:", r.stdout)
                    self.assertIn("Fedora:", r.stdout)
                    self.assertIn("Arch/CachyOS:", r.stdout)

    def test_python_portatil_sin_curl_sugiere_comando_de_la_familia(self):
        raiz = self.tmp / "pandex"
        (raiz / "herramientas").mkdir(parents=True)
        for nombre in ("python_portatil.sh", "python_portatil.txt", "distro_linux.sh"):
            shutil.copy2(RAIZ / "herramientas" / nombre, raiz / "herramientas")
        bin_sin_curl = self.tmp / "bin-sin-curl"
        bin_sin_curl.mkdir()
        for util in ("uname", "dirname", "grep", "rm", "tr", "sed"):
            origen = shutil.which(util)
            if origen:
                os.symlink(origen, bin_sin_curl / util)
        for contenido, esperado in (
            ('ID=cachyos\nID_LIKE=arch\n', "sudo pacman -S --needed curl"),
            ('ID=fedora\n', "sudo dnf install curl"),
            ('ID=ubuntu\nID_LIKE=debian\n', "sudo apt install curl"),
        ):
            with self.subTest(esperado=esperado):
                env = {
                    "HOME": str(self.tmp),
                    "PATH": str(bin_sin_curl),
                    "PANDEX_PYTHON": "portatil",
                    "PANDEX_OS_RELEASE": str(self._os_release(contenido)),
                }
                r = subprocess.run([shutil.which("bash"), "herramientas/python_portatil.sh"], cwd=raiz,
                                   capture_output=True, text=True, env=env, timeout=30)
                self.assertNotEqual(r.returncode, 0)
                self.assertIn(esperado, r.stdout)


class LosInstaladoresLoUsan(unittest.TestCase):
    def test_instaladores_bajan_python_solo_si_hace_falta(self):
        sh = (RAIZ / "instalar.sh").read_text(encoding="utf-8")
        bat = (RAIZ / "instalar.bat").read_text(encoding="utf-8")
        self.assertIn("herramientas/python_portatil.sh", sh)
        self.assertIn(r"herramientas\python_portatil.bat", bat)
        bat_portatil = (RAIZ / "herramientas" / "python_portatil.bat").read_text(encoding="utf-8")
        for texto in ("python_portatil.txt", "Get-FileHash", "SHA256", "tar -xzf", "PANDEX_PYTHON"):
            self.assertIn(texto, bat_portatil)
        for texto in ("--clear", ".python"):  # un .venv roto (carpeta movida) se rehace
            self.assertIn(texto, sh)
            self.assertIn(texto, bat)

    def test_los_bat_tienen_fin_de_linea_de_windows(self):
        atributos = (RAIZ / ".gitattributes").read_text(encoding="utf-8")
        self.assertIn("*.bat text eol=crlf", atributos)

    def test_python_portatil_fuera_de_git(self):
        ignorados = (RAIZ / ".gitignore").read_text(encoding="utf-8").splitlines()
        for ruta in (".python/", ".python-nuevo/", ".python-descarga.tar.gz"):
            self.assertIn(ruta, ignorados)


class ElRestoLoRespeta(unittest.TestCase):
    def test_actualizar_no_toca_el_python_portatil(self):
        from pandex import actualizar

        self.assertIn(".python", actualizar.PROTEGIDOS)

    def test_desinstalar_lo_quita(self):
        from pandex import desinstalar

        tmp = Path(tempfile.mkdtemp(prefix="pandex-desinstalar-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        (tmp / ".venv").mkdir()
        (tmp / ".python" / "bin").mkdir(parents=True)
        with mock.patch.object(desinstalar, "DATOS", tmp / "no-hay"), \
                mock.patch.object(desinstalar, "inventario") as inventario:
            inventario.todo.return_value = []
            rutas_plan = [r for paso in desinstalar.plan(tmp) for r in paso.rutas]
        self.assertIn(tmp / ".python", rutas_plan)
        for nombre in ("desinstalar.sh", "desinstalar.bat"):
            self.assertIn(".python", (RAIZ / nombre).read_text(encoding="utf-8"), nombre)

    def test_el_peso_lo_cuenta_aparte(self):
        """Hace las veces del Python del sistema, que no cuenta (spec 002); se informa aparte."""
        import importlib.util

        spec = importlib.util.spec_from_file_location("medir_peso", RAIZ / "herramientas" / "medir_peso.py")
        medir_peso = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(medir_peso)
        tmp = Path(tempfile.mkdtemp(prefix="pandex-peso-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        (tmp / ".python" / "bin").mkdir(parents=True)
        (tmp / ".python" / "bin" / "python3").write_bytes(b"x" * 300)
        (tmp / "main.py").write_bytes(b"x" * 100)
        r = medir_peso.medir(tmp, tmp / "no-hay")
        self.assertEqual((r["proyecto_sin_venv"], r["python_portatil"], r["total"]), (100, 300, 100))


if __name__ == "__main__":
    unittest.main()
