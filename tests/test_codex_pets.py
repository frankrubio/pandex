"""Pruebas del cliente directo de Codex Pets y su diálogo de galería (sin internet)."""

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
import zipfile
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pandex import codex_pets, red, rutas  # noqa: E402
from pandex.config import Config  # noqa: E402
from pandex.rutas import RAIZ  # noqa: E402


class _RespuestaHTTP:
    def __init__(self, datos, url="https://codex-pets.net/api/pets", content_type="application/json"):
        self._datos = datos if isinstance(datos, (bytes, bytearray)) else json.dumps(datos).encode("utf-8")
        self._url = url
        self.headers = {"Content-Type": content_type}

    def read(self, n=-1):
        return self._datos if n is None or n < 0 else self._datos[:n]

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


def _atlas_codex_bytes(nombre_archivo="spritesheet.webp"):
    from PIL import Image, ImageDraw

    atlas = Image.new("RGBA", (8 * 192, 9 * 208), (0, 0, 0, 0))
    dibujo = ImageDraw.Draw(atlas)
    for fila in range(9):
        for col in range(5):
            x, y = col * 192, fila * 208
            dibujo.ellipse((x + 40, y + 30, x + 150, y + 185), fill=(20 + fila * 20, 120, 40 + col * 35, 255))
    buf = io.BytesIO()
    fmt = "WEBP" if nombre_archivo.endswith(".webp") else "PNG"
    atlas.save(buf, format=fmt, lossless=True)
    return buf.getvalue()


def _zip_codex_bytes(pet_id="pato_codex", display_name="Pato Codex"):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            f"{pet_id}/pet.json",
            json.dumps({"id": pet_id, "displayName": display_name, "spritesheetPath": "spritesheet.webp"}),
        )
        zf.writestr(f"{pet_id}/spritesheet.webp", _atlas_codex_bytes())
    return buf.getvalue()


def _poster_webp_bytes():
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGBA", (64, 64), (46, 94, 153, 255)).save(buf, format="WEBP")
    return buf.getvalue()


class CodexPetsCatalogoYRed(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pandex-codex-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_no_carga_pillow_ni_qt_al_importar(self):
        codigo = (
            "import sys\n"
            "import pandex.codex_pets\n"
            "cargados = [m for m in sys.modules if m.startswith(('PIL', 'PyQt6'))]\n"
            "assert not cargados, cargados\n"
        )
        res = subprocess.run(
            [sys.executable, "-c", codigo],
            cwd=str(RAIZ),
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_destacados_curados_completos(self):
        self.assertEqual(len(codex_pets.DESTACADOS), 33)
        ids = {p["id"] for p in codex_pets.DESTACADOS}
        esperados = {
            "rusty", "i-rocky", "guga", "clawd", "ferris-rust-crab", "shigure-ui", "gemini-luna",
            "frieren", "anya", "yorha-sit-2b", "miku", "nezu", "goku", "makima",
            "roxy-pixel", "kirby", "pika", "doro", "mammum", "monthly-salary-cat",
            "clippit", "dario", "luoxiaohei2d", "xilian", "xiaoba", "duodong", "rust-logo",
        }
        self.assertTrue(esperados.issubset(ids), f"Faltan: {sorted(esperados - ids)}")
        for pet in codex_pets.DESTACADOS:
            self.assertIn(pet["kind"], ("person", "animal", "creature", "object"))
            for clave in ("id", "displayName", "description", "spritesheetUrl", "posterUrl", "downloadUrl"):
                self.assertTrue(pet.get(clave), f"Falta {clave} en {pet['id']}")

    def test_buscar_catalogo_en_linea_con_parametros_y_user_agent(self):
        peticiones = []

        def fake_urlopen(req, timeout=15):
            peticiones.append((req.full_url, req.get_header("User-agent")))
            return _RespuestaHTTP({
                "pets": [{"id": "rusty", "displayName": "Rusty", "kind": "animal", "description": "Red panda"}],
                "total": 42,
                "page": 2,
                "pageSize": 12,
            })

        with mock.patch.object(codex_pets.urllib.request, "urlopen", side_effect=fake_urlopen):
            res = codex_pets.buscar_catalogo(query="rust", kind="animal", sort="new", page=2, page_size=12)

        self.assertTrue(res["en_linea"])
        self.assertEqual(res["total"], 42)
        self.assertEqual(res["pets"][0]["id"], "rusty")
        url, ua = peticiones[0]
        self.assertEqual(ua, "Pandex")
        qs = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        self.assertEqual(qs["q"], ["rust"])
        self.assertEqual(qs["kind"], ["animal"])
        self.assertEqual(qs["sort"], ["new"])
        self.assertEqual(qs["page"], ["2"])
        self.assertEqual(qs["pageSize"], ["12"])

        with mock.patch.object(codex_pets.urllib.request, "urlopen", side_effect=fake_urlopen):
            codex_pets.buscar_catalogo(query="", kind="all", sort="popular", page=1, page_size=24)
        qs_all = urllib.parse.parse_qs(urllib.parse.urlsplit(peticiones[1][0]).query)
        self.assertNotIn("kind", qs_all)
        self.assertNotIn("q", qs_all)

    def test_buscar_catalogo_fallback_offline(self):
        with mock.patch.object(
            codex_pets.urllib.request,
            "urlopen",
            side_effect=urllib.error.URLError("sin internet"),
        ):
            res_todos = codex_pets.buscar_catalogo()
            res_animal = codex_pets.buscar_catalogo(query="ferris", kind="animal")
            res_recent = codex_pets.buscar_catalogo(sort="new", page=1, page_size=5)

        self.assertFalse(res_todos["en_linea"])
        self.assertEqual(res_todos["total"], 33)
        self.assertEqual(len(res_todos["pets"]), 24)
        self.assertFalse(res_animal["en_linea"])
        self.assertEqual([p["id"] for p in res_animal["pets"]], ["ferris-rust-crab"])
        self.assertEqual(len(res_recent["pets"]), 5)
        self.assertEqual(res_recent["pets"][0]["id"], "shigure-ui")

    def test_rechaza_hosts_no_autorizados_en_red_codex_pets(self):
        with mock.patch.object(codex_pets.urllib.request, "urlopen") as abrir:
            with self.assertRaises(red.ErrorRed):
                codex_pets.descargar_miniatura(
                    {"id": "malo", "posterUrl": "https://otro-sitio.com/poster.webp"},
                    carpeta_cache=self.tmp / "cache",
                )
            with self.assertRaises(red.ErrorRed):
                codex_pets.descargar_e_instalar(
                    {"id": "malo", "displayName": "Malo", "downloadUrl": "https://evil.example/pet.zip"},
                    destino=self.tmp / "personajes",
                )
            with self.assertRaises(red.ErrorRed):
                codex_pets.descargar_e_instalar(
                    {"id": "malo2", "displayName": "Malo 2", "downloadUrl": "http://codex-pets.net/api/pets/x/download"},
                    destino=self.tmp / "personajes",
                )
            abrir.assert_not_called()

        manejador = codex_pets._RedireccionSegura()
        req = codex_pets.urllib.request.Request("https://codex-pets.net/api/pets")
        for malo in ("https://otro.ejemplo.com/pet.zip", "http://codex-pets.net/pet.zip"):
            with self.subTest(redirect=malo), self.assertRaises(red.ErrorRed):
                manejador.redirect_request(req, None, 302, "Found", {}, malo)

    def test_limite_cache_miniaturas_maximo_60(self):
        cache = self.tmp / "datos" / "cache_codex_pets"
        webp = _poster_webp_bytes()

        def fake_urlopen(req, timeout=10):
            return _RespuestaHTTP(webp, url=req.full_url, content_type="image/webp")

        with mock.patch.object(rutas, "DATOS", self.tmp / "datos"), \
                mock.patch.object(codex_pets.urllib.request, "urlopen", side_effect=fake_urlopen):
            self.assertEqual(codex_pets.cache_miniaturas(), cache)
            for i in range(65):
                ruta = codex_pets.descargar_miniatura({
                    "id": f"pet-{i:03d}",
                    "posterUrl": f"https://codex-pets.net/assets/pets/v/1/pet-{i:03d}/poster.webp",
                })
                self.assertIsNotNone(ruta)
                ts = 1_700_000_000 + i * 10
                os.utime(ruta, (ts, ts))

        archivos = sorted(p.name for p in cache.glob("*.webp"))
        self.assertEqual(len(archivos), 60)
        self.assertNotIn("pet-000.webp", archivos)
        self.assertNotIn("pet-004.webp", archivos)
        self.assertIn("pet-005.webp", archivos)
        self.assertIn("pet-064.webp", archivos)

    def test_descargar_e_instalar_zip_y_spritesheet(self):
        from PyQt6.QtWidgets import QApplication

        from pandex.ui import personajes

        QApplication.instance() or QApplication([])
        destino = self.tmp / "personajes"
        destino.mkdir()
        zip_bytes = _zip_codex_bytes("pato_codex", "Pato Codex")
        sprite_bytes = _atlas_codex_bytes()

        llamadas = []

        def fake_urlopen(req, timeout=25):
            llamadas.append(req.full_url)
            if req.full_url.endswith("spritesheet.webp"):
                return _RespuestaHTTP(sprite_bytes, url=req.full_url, content_type="image/webp")
            return _RespuestaHTTP(zip_bytes, url=req.full_url, content_type="application/zip")

        with mock.patch.object(personajes, "PERSONAJES_PROPIOS", destino), \
                mock.patch.object(codex_pets.urllib.request, "urlopen", side_effect=fake_urlopen):
            personajes.recargar()
            try:
                hecho = codex_pets.descargar_e_instalar({
                    "id": "pato-codex",
                    "displayName": "Pato Codex",
                    "downloadUrl": "/api/pets/pato-codex/download?v=123",
                })
                self.assertEqual(hecho.ident, "pato_codex")
                self.assertEqual(hecho.poses, 4)
                self.assertEqual(hecho.animaciones, 3)
                self.assertFalse(hecho.ya_estaba)
                self.assertEqual(llamadas[-1], "https://codex-pets.net/api/pets/pato-codex/download?v=123")
                self.assertTrue((destino / "pato_codex" / "spritesheet.png").is_file())
                self.assertTrue((destino / "pato_codex" / "personaje.json").is_file())
                self.assertTrue((destino / "pato_codex" / "icono.ico").is_file())

                repetido = codex_pets.descargar_e_instalar({"id": "pato-codex", "displayName": "Pato Codex"})
                self.assertTrue(repetido.ya_estaba)
                self.assertEqual(repetido.ident, "pato_codex")
                self.assertEqual(llamadas[-1], "https://codex-pets.net/api/pets/pato-codex/download")

                # Sin downloadUrl usa spritesheetUrl directo
                hecho_sprite = codex_pets.descargar_e_instalar({
                    "id": "sin-zip",
                    "displayName": "Solo Sprite",
                    "spritesheetUrl": "https://codex-pets.net/assets/pets/v/1/sin-zip/spritesheet.webp",
                })
                self.assertEqual(llamadas[-1], "https://codex-pets.net/assets/pets/v/1/sin-zip/spritesheet.webp")
                self.assertTrue(hecho_sprite.ya_estaba)  # mismo atlas en este mock
            finally:
                personajes.recargar()


class DialogoCodexPetsUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pandex-codex-ui-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    @staticmethod
    def _procesar_hasta(condicion, timeout_ms=4000):
        import time
        from PyQt6.QtWidgets import QApplication

        limite = time.monotonic() + timeout_ms / 1000.0
        while time.monotonic() < limite:
            QApplication.processEvents()
            if condicion():
                return True
            time.sleep(0.01)
        QApplication.processEvents()
        return condicion()

    def test_dialogo_descarga_e_instala_en_datos_temporal(self):
        from pandex import app as mod_app
        from pandex.ui import configuracion, personajes, tema

        tema.aplicar(self.app)
        datos = self.tmp / "PANDEX_DATOS"
        propios = datos / "personajes"
        propios.mkdir(parents=True)
        config = Config(self.tmp / "config.json", copia=None)

        zip_bytes = _zip_codex_bytes("ferris", "Ferris")
        poster_bytes = _poster_webp_bytes()
        catalogo_json = {
            "pets": [
                {
                    "id": "ferris-rust-crab",
                    "displayName": "Ferris",
                    "kind": "animal",
                    "description": "Rust crab companion",
                    "posterUrl": "https://codex-pets.net/assets/pets/v/1/ferris/poster.webp",
                    "spritesheetUrl": "https://codex-pets.net/assets/pets/v/1/ferris/spritesheet.webp",
                    "downloadUrl": "/api/pets/ferris-rust-crab/download?v=1",
                },
                {
                    "id": "frieren",
                    "displayName": "Frieren",
                    "kind": "person",
                    "description": "Elf mage",
                    "posterUrl": "https://codex-pets.net/assets/pets/v/1/frieren/poster.webp",
                    "spritesheetUrl": "https://codex-pets.net/assets/pets/v/1/frieren/spritesheet.webp",
                    "downloadUrl": "/api/pets/frieren/download?v=1",
                },
            ],
            "total": 2,
            "page": 1,
            "pageSize": 24,
        }

        def fake_urlopen(req, timeout=15):
            url = req.full_url
            if "/api/pets?" in url:
                qs = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
                kind = qs.get("kind", ["all"])[0]
                pets = [p for p in catalogo_json["pets"] if kind == "all" or p["kind"] == kind]
                return _RespuestaHTTP({"pets": pets, "total": len(pets), "page": 1, "pageSize": 24}, url=url)
            if url.endswith("poster.webp"):
                return _RespuestaHTTP(poster_bytes, url=url, content_type="image/webp")
            if "/download" in url:
                return _RespuestaHTTP(zip_bytes, url=url, content_type="application/zip")
            raise AssertionError(f"URL inesperada en prueba: {url}")

        aplicados = []
        with mock.patch.dict(os.environ, {"PANDEX_DATOS": str(datos)}), \
                mock.patch.object(rutas, "DATOS", datos), \
                mock.patch.object(rutas, "PERSONAJES_PROPIOS", propios), \
                mock.patch.object(personajes, "PERSONAJES_PROPIOS", propios), \
                mock.patch.object(codex_pets.urllib.request, "urlopen", side_effect=fake_urlopen):
            personajes.recargar()
            try:
                dlg = configuracion.DialogoCodexPets(config, al_aplicar=aplicados.append)
                self.assertTrue(
                    self._procesar_hasta(lambda: dlg.lista.count() == 2 and "En línea" in dlg.estado_fuente.text())
                )

                # Filtro de segmento Personas -> 1 elemento
                dlg.filtros["person"].click()
                self.assertTrue(
                    self._procesar_hasta(
                        lambda: "En línea" in dlg.estado_fuente.text() and dlg.detalle_nombre.text() == "Frieren"
                    )
                )
                self.assertEqual(dlg.lista.count(), 1)

                # Volver a Animales -> Ferris y descargar/instalar en QThread
                dlg.filtros["animal"].click()
                self.assertTrue(
                    self._procesar_hasta(
                        lambda: "En línea" in dlg.estado_fuente.text() and dlg.detalle_nombre.text() == "Ferris"
                    )
                )
                self.assertEqual(dlg.lista.count(), 1)

                dlg.instalar_btn.click()
                self.assertTrue(self._procesar_hasta(lambda: len(aplicados) == 1))
                ident = aplicados[0]
                self.assertEqual(ident, "ferris")
                self.assertTrue((propios / ident / "spritesheet.png").is_file())
                self.assertTrue((propios / ident / "personaje.json").is_file())
                self.assertTrue((propios / ident / "icono.ico").is_file())
                self.assertTrue((datos / "cache_codex_pets").is_dir())
                dlg.close()
                dlg.deleteLater()

                # DialogoConfiguracion._al_instalar_codex refresca combos y vista previa
                dlg_cfg = configuracion.DialogoConfiguracion(config, [])
                dlg_cfg._al_instalar_codex(ident)
                self.assertEqual(dlg_cfg.personaje.currentData(), ident)
                self.assertEqual(dlg_cfg.vista.personaje, ident)
                self.assertIn("Codex Pets", dlg_cfg.aviso_propio.text())
                dlg_cfg.deleteLater()

                # PandexApp.abrir_codex_pets aplica y guarda al instante
                falsa_app = mock.MagicMock()
                falsa_app.config = config

                class _FakeDlg:
                    def __init__(self, cfg, al_aplicar=None):
                        self.al_aplicar = al_aplicar

                    def exec(self):
                        self.al_aplicar("ferris")
                        return 1

                with mock.patch.object(mod_app, "DialogoCodexPets", _FakeDlg):
                    mod_app.PandexApp.abrir_codex_pets(falsa_app)

                self.assertEqual(config.mascota["personaje"], "ferris")
                falsa_app.mascota.recargar_apariencia.assert_called_once()
                falsa_app.aplicar_logo.assert_called_once()
                falsa_app.mascota.set_estado.assert_called_once_with("feliz", 2.5)
                falsa_app.mascota.decir.assert_called_once()

                # La acción del menú vive bajo PANDEX (sin desplazar TAREAS)
                falsa_app._nueva = None
                falsa_app.ejecutor.ocupado = False
                falsa_app.tareas = []
                menu = mod_app.PandexApp._construir_menu(falsa_app, None)
                textos = [a.text() for a in menu.actions() if a.text()]
                self.assertIn("Descargar personajes (Codex Pets)…", textos)
                self.assertGreater(textos.index("Descargar personajes (Codex Pets)…"), textos.index("PANDEX"))
            finally:
                personajes.recargar()


if __name__ == "__main__":
    unittest.main()
