import ast
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from pandex import plugins, rutas


def _crear_zip(ruta_zip, archivos):
    with zipfile.ZipFile(ruta_zip, "w") as zf:
        for nombre, contenido in archivos.items():
            if isinstance(contenido, dict):
                contenido = json.dumps(contenido, ensure_ascii=False)
            zf.writestr(nombre, contenido)


class Manifiestos(unittest.TestCase):
    def test_directorio_personal_esta_fuera_del_repositorio(self):
        """PLG-05: plugins personales viven fuera del repositorio."""
        raiz = rutas.RAIZ.resolve()
        self.assertFalse(raiz in rutas.PLUGINS_PERSONALES.resolve().parents)
        self.assertEqual(rutas.PLUGINS_PERSONALES, rutas.DATOS / "plugins_personales")

    def test_manifest_valido(self):
        """PLG-01: manifest válido con id, nombre, versión, entrada, licencia y permisos."""
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = Path(tmp)
            manifest = {
                "id": "depa",
                "nombre": "Departamento",
                "version": "1.0.0",
                "entrada": "depa.py",
                "descripcion": "Tareas del departamento",
                "permisos": ["red.departamento", "datos.tareas", "avisos.locales"],
                "licencia": "MIT",
            }
            (carpeta / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            (carpeta / "depa.py").write_text("class Task:\n    id = 'depa'\n", encoding="utf-8")
            data = plugins.leer_manifest(carpeta)
        self.assertEqual(data["id"], "depa")
        self.assertIn("datos.tareas", data["permisos"])

    def test_manifest_rechaza_permisos_y_rutas_inseguras(self):
        """PLG-03: entrada fuera de carpeta o permiso desconocido se rechazan."""
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = Path(tmp)
            for entrada in ("../main.py", "/tmp/main.py", "C:\\windows\\system32\\mal.py"):
                (carpeta / "manifest.json").write_text(json.dumps({
                    "id": "malo",
                    "nombre": "Malo",
                    "version": "1.0.0",
                    "entrada": entrada,
                    "permisos": ["sistema.archivos"],
                    "licencia": "MIT",
                }), encoding="utf-8")
                with self.assertRaises(plugins.ErrorManifest):
                    plugins.leer_manifest(carpeta)

    def test_instalar_zip_impide_ruta_de_escape(self):
        """PLG-04: ZIP con rutas de escape no escribe fuera del destino."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            archivo = base / "mal.zip"
            destino = base / "personal"
            with zipfile.ZipFile(archivo, "w") as zf:
                zf.writestr("../fuera.py", "x = 1")
            with self.assertRaises(plugins.ErrorPaquete):
                plugins.instalar_zip(archivo, destino)
            self.assertFalse((base / "fuera.py").exists())

    def test_plugin_personal_valido_se_carga_sin_exponer_ganchos_peligrosos(self):
        """PLG-01/PLG-05: plugin personal válido carga y adjunta su manifiesto."""
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = Path(tmp)
            plugin = carpeta / "depa"
            plugin.mkdir()
            (plugin / "manifest.json").write_text(json.dumps({
                "id": "depa",
                "nombre": "Departamento",
                "version": "1.0.0",
                "entrada": "depa.py",
                "licencia": "MIT",
                "permisos": ["datos.tareas", "avisos.locales"],
            }), encoding="utf-8")
            (plugin / "depa.py").write_text(
                "class Task:\n"
                "    id = 'depa'\n"
                "    nombre = 'Departamento'\n"
                "    def run(self, ctx):\n"
                "        return {'ok': True, 'resumen': 'Listo'}\n",
                encoding="utf-8",
            )
            encontradas = plugins.descubrir_personales(carpeta)
        self.assertEqual([t.id for t in encontradas], ["depa"])
        self.assertEqual(encontradas[0].plugin_manifest["id"], "depa")

    def test_instalar_zip_personal_usa_el_id_del_manifest(self):
        """PLG-02/PLG-05: instala en carpeta/<id> validando el manifest."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            archivo = base / "depa.zip"
            personal = base / "personales"
            _crear_zip(archivo, {
                "manifest.json": {
                    "id": "depa",
                    "nombre": "Departamento",
                    "version": "1.0.0",
                    "entrada": "depa.py",
                    "licencia": "MIT",
                    "permisos": ["datos.tareas"],
                },
                "depa.py": "class Task:\n    id = 'depa'\n",
            })
            destino = plugins.instalar_personal(archivo, personal)
            self.assertEqual(destino, personal / "depa")
            self.assertTrue((destino / "manifest.json").is_file())

    def test_sembrar_conectores_crea_plugins_fuera_del_repo(self):
        """PLG-14/P5: siembra calendar_google e ia con docs MIT y sin imports pesados arriba."""
        pesados = ("PyQt6", "pandex.ia", "pandex.calendar_google", "pandex.depa", "requests", "selenium")
        with tempfile.TemporaryDirectory() as tmp:
            personal = Path(tmp) / "plugins_personales"
            sembrados = plugins.sembrar_conectores(personal)
            self.assertEqual({p.name for p in sembrados}, {"calendar_google", "ia"})
            for carpeta in sembrados:
                manifest = plugins.leer_manifest(carpeta)
                self.assertTrue((carpeta / "README.md").is_file(), f"falta README.md en {carpeta.name}")
                self.assertTrue((carpeta / "CHANGELOG.md").is_file(), f"falta CHANGELOG.md en {carpeta.name}")
                licencia = carpeta / "LICENSE"
                self.assertTrue(licencia.is_file(), f"falta LICENSE en {carpeta.name}")
                self.assertIn("MIT License", licencia.read_text(encoding="utf-8"))

                codigo = (carpeta / manifest["entrada"]).read_text(encoding="utf-8")
                arbol = ast.parse(codigo)
                for nodo in arbol.body:
                    self.assertNotIsInstance(nodo, (ast.Import, ast.ImportFrom),
                                             f"{carpeta.name} tiene import al nivel superior")
                for mod in pesados:
                    primera_linea_clase = next(
                        (n.lineno for n in arbol.body if isinstance(n, ast.ClassDef)), len(codigo)
                    )
                    cabecera = "\n".join(codigo.splitlines()[:primera_linea_clase - 1])
                    self.assertNotIn(mod, cabecera)
            self.assertTrue(all(rutas.RAIZ.resolve() not in p.resolve().parents for p in sembrados))


class TiendaYPermisos(unittest.TestCase):
    def test_catalogo_oficial_y_descripciones(self):
        """PLG-08/PLG-13: catálogo oficial aprobado por frankrubio y descripciones de permisos."""
        self.assertEqual(set(plugins.DESCRIPCION_PERMISOS), set(plugins.PERMISOS))
        self.assertIn("red.departamento", plugins.PERMISOS)
        self.assertIn("red.departamento", plugins.DESCRIPCION_PERMISOS)
        for clave, texto in plugins.DESCRIPCION_PERMISOS.items():
            self.assertIsInstance(texto, str)
            self.assertTrue(texto.strip(), clave)

        self.assertEqual(set(plugins.CATALOGO_OFICIAL), {"calendar_google", "ia"})
        for pid, entrada in plugins.CATALOGO_OFICIAL.items():
            self.assertEqual(entrada["id"], pid)
            self.assertEqual(entrada["propietario"], "frankrubio")
            self.assertEqual(entrada["licencia"], "MIT")
            self.assertEqual(entrada["estado"], "aprobado")
            self.assertEqual(entrada["origen"], "oficial")
            self.assertTrue(set(entrada["permisos"]).issubset(plugins.PERMISOS))

    def test_listar_tienda_combina_catalogo_y_personales(self):
        """PLG-08/PLG-12: lista catálogo oficial junto con plugins instalados y detecta actualizables."""
        with tempfile.TemporaryDirectory() as tmp:
            personal = Path(tmp) / "plugins_personales"
            vacio = plugins.listar_tienda(personal)
            self.assertEqual({x["id"] for x in vacio}, {"calendar_google", "ia"})
            for item in vacio:
                self.assertFalse(item["instalado"])
                self.assertFalse(item["activo"])
                self.assertFalse(item["actualizable"])
                self.assertTrue(item["oficial"])
                self.assertEqual(item["estado"], "aprobado")
                self.assertEqual(len(item["sha256"]), 64)

            # Instalar un oficial con versión antigua y un personal por ZIP
            viejo = personal / "ia"
            viejo.mkdir(parents=True)
            (viejo / "manifest.json").write_text(json.dumps({
                "id": "ia",
                "nombre": "Conectar una IA",
                "version": "0.9.0",
                "entrada": "ia.py",
                "licencia": "MIT",
                "permisos": ["ia.delegar"],
            }), encoding="utf-8")
            (viejo / "ia.py").write_text("class Task:\n    id = 'ia'\n", encoding="utf-8")

            zip_extra = Path(tmp) / "apuntes.zip"
            _crear_zip(zip_extra, {
                "manifest.json": {
                    "id": "apuntes_extra",
                    "nombre": "Apuntes Extra",
                    "version": "1.2.0",
                    "entrada": "apuntes.py",
                    "descripcion": "Ordena apuntes",
                    "licencia": "MIT",
                    "permisos": ["avisos.locales"],
                },
                "apuntes.py": "class Task:\n    id = 'apuntes_extra'\n    def run(self, ctx):\n        return {'ok': True}\n",
            })
            plugins.instalar_personal(zip_extra, personal)

            lista = {x["id"]: x for x in plugins.listar_tienda(personal)}
            self.assertIn("apuntes_extra", lista)
            self.assertTrue(lista["ia"]["instalado"])
            self.assertTrue(lista["ia"]["activo"])
            self.assertTrue(lista["ia"]["actualizable"])
            self.assertEqual(lista["ia"]["version"], "0.9.0")
            self.assertEqual(lista["ia"]["version_catalogo"], plugins.CATALOGO_OFICIAL["ia"]["version"])

            extra = lista["apuntes_extra"]
            self.assertTrue(extra["instalado"])
            self.assertTrue(extra["activo"])
            self.assertFalse(extra["actualizable"])
            self.assertFalse(extra["oficial"])
            self.assertEqual(extra["estado"], "personal")
            self.assertEqual(len(extra["sha256"]), 64)

    def test_instalar_del_catalogo_conserva_estado_y_registra_sha256(self):
        """PLG-06/PLG-08: instalar o actualizar oficial valida manifest, preserva estado.json y guarda sha256."""
        with tempfile.TemporaryDirectory() as tmp:
            personal = Path(tmp) / "plugins_personales"
            destino = personal / "ia"
            destino.mkdir(parents=True)
            (destino / "estado.json").write_text(json.dumps({"proveedor": "opencode"}), encoding="utf-8")

            info = plugins.instalar_del_catalogo("ia", personal)
            self.assertEqual(info["id"], "ia")
            self.assertEqual(len(info["sha256"]), 64)
            self.assertEqual(json.loads((destino / "estado.json").read_text(encoding="utf-8")), {"proveedor": "opencode"})
            registro = json.loads((personal / "registro.json").read_text(encoding="utf-8"))
            self.assertEqual(registro["ia"]["sha256"], info["sha256"])

            with self.assertRaises(plugins.ErrorPaquete):
                plugins.instalar_del_catalogo("inexistente", personal)
            with self.assertRaises(plugins.ErrorPaquete):
                plugins.instalar_del_catalogo("depa", personal)

    def test_plugin_personal_oculto_en_tienda_se_carga_pero_no_sale_en_tienda(self):
        """PLG-08/PLG-12: plugin personal con oculto_en_tienda no aparece en la tienda, pero sí carga."""
        with tempfile.TemporaryDirectory() as tmp:
            personal = Path(tmp) / "plugins_personales"
            oculto = personal / "depa"
            oculto.mkdir(parents=True)
            (oculto / "manifest.json").write_text(json.dumps({
                "id": "depa",
                "nombre": "Mi Depa",
                "version": "1.0.0",
                "entrada": "depa.py",
                "descripcion": "Turnos privados",
                "licencia": "MIT",
                "oculto_en_tienda": True,
                "permisos": ["red.departamento", "avisos.locales", "almacenamiento.plugin"],
            }), encoding="utf-8")
            (oculto / "depa.py").write_text(
                "class Task:\n"
                "    id = 'depa'\n"
                "    nombre = 'Mi Depa'\n"
                "    def run(self, ctx):\n"
                "        return {'ok': True, 'resumen': 'Listo'}\n",
                encoding="utf-8",
            )

            manifest = plugins.leer_manifest(oculto)
            self.assertTrue(manifest["oculto_en_tienda"])
            ids_tienda = {x["id"] for x in plugins.listar_tienda(personal)}
            self.assertEqual(ids_tienda, {"calendar_google", "ia"})
            self.assertNotIn("depa", ids_tienda)

            cargadas = {t.id: t for t in plugins.descubrir_personales(personal)}
            self.assertIn("depa", cargadas)
            self.assertTrue(cargadas["depa"].run(SimpleNamespace(entrada=None))["ok"])

    def test_exigir_permiso_rechaza_permiso_no_declarado(self):
        """PLG-11: exigir_permiso lanza ErrorPermisoPlugin cuando falta el permiso en manifest."""
        manifest = {"id": "prueba", "nombre": "Prueba", "permisos": ["datos.tareas"]}
        self.assertTrue(plugins.exigir_permiso(manifest, "datos.tareas"))
        with self.assertRaises(plugins.ErrorPermisoPlugin):
            plugins.exigir_permiso(manifest, "calendario.escribir")
        with self.assertRaises(plugins.ErrorPermisoPlugin):
            plugins.exigir_permiso(None, "datos.tareas")

    def test_permisos_nuevos_detecta_permisos_agregados_al_actualizar(self):
        """PLG-09: permisos_nuevos devuelve solo los permisos recién solicitados conservando orden."""
        actuales = ["datos.tareas", "calendario.leer"]
        nuevos = ["calendario.leer", "calendario.escribir", "avisos.locales", "calendario.escribir"]
        self.assertEqual(plugins.permisos_nuevos(actuales, nuevos), ["calendario.escribir", "avisos.locales"])
        self.assertEqual(plugins.permisos_nuevos([], ["avisos.locales"]), ["avisos.locales"])

    def test_activar_y_desactivar_plugin_en_activos_json(self):
        """PLG-12: cambiar_activo/esta_activo usa activos.json y descubrir_personales salta los desactivados."""
        with tempfile.TemporaryDirectory() as tmp:
            personal = Path(tmp) / "plugins_personales"
            plugins.sembrar_conectores(personal)
            self.assertEqual(plugins.archivo_activos(personal), personal / "activos.json")
            self.assertTrue(plugins.esta_activo(personal, "ia"))

            plugins.cambiar_activo(personal, "ia", False)
            self.assertFalse(plugins.esta_activo(personal, "ia"))
            self.assertTrue((personal / "activos.json").is_file())

            cargadas = plugins.descubrir_personales(personal)
            self.assertEqual({t.id for t in cargadas}, {"calendar_google"})

            plugins.cambiar_activo(personal, "ia", True)
            self.assertTrue(plugins.esta_activo(personal, "ia"))
            cargadas = plugins.descubrir_personales(personal)
            self.assertEqual({t.id for t in cargadas}, {"calendar_google", "ia"})

    def test_actualizar_personal_conserva_estado_json(self):
        """PLG-06/PLG-09: actualizar_personal reemplaza el plugin y preserva estado.json."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            personal = base / "plugins_personales"
            zip_v1 = base / "v1.zip"
            zip_v2 = base / "v2.zip"
            _crear_zip(zip_v1, {
                "manifest.json": {
                    "id": "notas",
                    "nombre": "Notas",
                    "version": "1.0.0",
                    "entrada": "notas.py",
                    "licencia": "MIT",
                    "permisos": ["avisos.locales"],
                },
                "notas.py": "class Task:\n    id = 'notas'\n    def run(self, ctx):\n        return {'ok': True, 'v': 1}\n",
            })
            destino = plugins.instalar_personal(zip_v1, personal)
            (destino / "estado.json").write_text(json.dumps({"tema": "oscuro"}), encoding="utf-8")

            _crear_zip(zip_v2, {
                "manifest.json": {
                    "id": "notas",
                    "nombre": "Notas",
                    "version": "1.1.0",
                    "entrada": "notas.py",
                    "licencia": "MIT",
                    "permisos": ["avisos.locales", "almacenamiento.plugin"],
                },
                "notas.py": "class Task:\n    id = 'notas'\n    def run(self, ctx):\n        return {'ok': True, 'v': 2}\n",
            })
            destino_act = plugins.actualizar_personal(zip_v2, personal)
            self.assertEqual(destino_act, destino)
            self.assertEqual(plugins.leer_manifest(destino)["version"], "1.1.0")
            self.assertEqual(json.loads((destino / "estado.json").read_text(encoding="utf-8")), {"tema": "oscuro"})

    def test_plugin_roto_se_salta(self):
        """PLG-10: un plugin con error de sintaxis o excepción al importar no tumba descubrir_personales."""
        with tempfile.TemporaryDirectory() as tmp:
            personal = Path(tmp) / "plugins_personales"
            sintaxis = personal / "roto_sintaxis"
            sintaxis.mkdir(parents=True)
            (sintaxis / "manifest.json").write_text(json.dumps({
                "id": "roto_sintaxis",
                "nombre": "Roto Sintaxis",
                "version": "1.0.0",
                "entrada": "roto.py",
                "licencia": "MIT",
                "permisos": [],
            }), encoding="utf-8")
            (sintaxis / "roto.py").write_text("def mala(:\n    pass\n", encoding="utf-8")

            excepcion = personal / "roto_import"
            excepcion.mkdir(parents=True)
            (excepcion / "manifest.json").write_text(json.dumps({
                "id": "roto_import",
                "nombre": "Roto Import",
                "version": "1.0.0",
                "entrada": "boom.py",
                "licencia": "MIT",
                "permisos": [],
            }), encoding="utf-8")
            (excepcion / "boom.py").write_text("raise RuntimeError('fallo al importar')\n", encoding="utf-8")

            bueno = personal / "bueno"
            bueno.mkdir(parents=True)
            (bueno / "manifest.json").write_text(json.dumps({
                "id": "bueno",
                "nombre": "Bueno",
                "version": "1.0.0",
                "entrada": "bueno.py",
                "licencia": "MIT",
                "permisos": ["avisos.locales"],
            }), encoding="utf-8")
            (bueno / "bueno.py").write_text(
                "class Task:\n    id = 'bueno'\n    def run(self, ctx):\n        return {'ok': True}\n",
                encoding="utf-8",
            )

            cargadas = plugins.descubrir_personales(personal)
        self.assertEqual([t.id for t in cargadas], ["bueno"])

    def test_conectores_sembrados_respetan_permisos_y_contrato(self):
        """PLG-11/P5: conectores ia y calendar_google verifican permisos y funcionan."""
        with tempfile.TemporaryDirectory() as tmp:
            personal = Path(tmp) / "plugins_personales"
            plugins.sembrar_conectores(personal)
            tareas = {t.id: t for t in plugins.descubrir_personales(personal)}
            self.assertEqual(set(tareas), {"calendar_google", "ia"})

            cal_t = tareas["calendar_google"]
            cal_t.plugin_manifest = {"id": "calendar_google", "permisos": ["red.google"]}
            with self.assertRaises(plugins.ErrorPermisoPlugin):
                cal_t.run(SimpleNamespace(entrada=None))
            cal_t.plugin_manifest = dict(plugins.CATALOGO_OFICIAL["calendar_google"])
            from pandex import calendar_google as mod_cal
            with mock.patch.object(mod_cal, "consultar_eventos", return_value=[{"summary": "Clase", "start": {"dateTime": "2026-11-22T10:00:00"}}]):
                res_cal = cal_t.run(SimpleNamespace(entrada=None))
            self.assertTrue(res_cal["ok"])
            self.assertIn("1 evento", res_cal["resumen"])
            self.assertIn("Clase", res_cal["informe"])

            ia_t = tareas["ia"]
            ia_t.plugin_manifest = {"id": "ia", "permisos": []}
            with self.assertRaises(plugins.ErrorPermisoPlugin):
                ia_t.run(SimpleNamespace(entrada="Hola"))

            # Con permisos válidos, IA local y compatible funcionan según estado.json
            ia_t.plugin_manifest = dict(plugins.CATALOGO_OFICIAL["ia"])
            from pandex import credenciales, ia as mod_ia

            fake_resp = mock.Mock(ok=True, texto="listo", error="")
            (personal / "ia" / "estado.json").write_text(json.dumps({
                "proveedor": "opencode",
                "ejecutable": "opencode",
            }), encoding="utf-8")
            with mock.patch.object(mod_ia, "AdaptadorLocal") as local_cls:
                local_cls.return_value.responder.return_value = fake_resp
                res_local = ia_t.run(SimpleNamespace(entrada="Di listo"))
            self.assertTrue(res_local["ok"])

            (personal / "ia" / "estado.json").write_text(json.dumps({
                "proveedor": "compatible",
                "endpoint": "https://api.openai.com/v1/chat/completions",
                "model": "gpt-4o-mini",
            }), encoding="utf-8")
            with mock.patch.object(credenciales, "leer", return_value="sk-prueba") as leer_key, \
                    mock.patch.object(mod_ia, "AdaptadorCompatible") as adapt_cls:
                adapt_cls.return_value.responder.return_value = fake_resp
                res = ia_t.run(SimpleNamespace(entrada="Di listo"))
            self.assertTrue(res["ok"])
            self.assertEqual(res["informe"], "listo")
            if not hasattr(mod_ia, "crear_adaptador_desde_estado"):
                leer_key.assert_called_with("ia.compatible.key")

    def test_zip_mayor_al_limite_y_enlaces_simbolicos_se_rechazan(self):
        """PLG-04: ZIP mayor al límite o con enlaces simbólicos se rechaza sin escribir destino."""
        import stat

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            grande = base / "grande.zip"
            _crear_zip(grande, {"a.txt": "x" * 200})
            with mock.patch.object(plugins, "MAX_PAQUETE", 50):
                with self.assertRaises(plugins.ErrorPaquete):
                    plugins.instalar_zip(grande, base / "dest1")

            enlace = base / "symlink.zip"
            with zipfile.ZipFile(enlace, "w") as zf:
                info = zipfile.ZipInfo("malo")
                info.create_system = 3
                info.external_attr = (stat.S_IFLNK | 0o777) << 16
                zf.writestr(info, "/etc/passwd")
            with self.assertRaises(plugins.ErrorPaquete):
                plugins.instalar_zip(enlace, base / "dest2")


if __name__ == "__main__":
    unittest.main()
