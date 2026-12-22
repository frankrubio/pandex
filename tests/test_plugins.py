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
                "id": "agenda_privada",
                "nombre": "Agenda Privada",
                "version": "1.0.0",
                "entrada": "agenda.py",
                "descripcion": "Tareas personales",
                "permisos": ["red.departamento", "datos.tareas", "avisos.locales"],
                "licencia": "MIT",
            }
            (carpeta / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            (carpeta / "agenda.py").write_text("class Task:\n    id = 'agenda_privada'\n", encoding="utf-8")
            data = plugins.leer_manifest(carpeta)
        self.assertEqual(data["id"], "agenda_privada")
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
            plugin = carpeta / "agenda_privada"
            plugin.mkdir()
            (plugin / "manifest.json").write_text(json.dumps({
                "id": "agenda_privada",
                "nombre": "Agenda Privada",
                "version": "1.0.0",
                "entrada": "agenda.py",
                "licencia": "MIT",
                "permisos": ["datos.tareas", "avisos.locales"],
            }), encoding="utf-8")
            (plugin / "agenda.py").write_text(
                "class Task:\n"
                "    id = 'agenda_privada'\n"
                "    nombre = 'Agenda Privada'\n"
                "    def run(self, ctx):\n"
                "        return {'ok': True, 'resumen': 'Listo'}\n",
                encoding="utf-8",
            )
            encontradas = plugins.descubrir_personales(carpeta)
        self.assertEqual([t.id for t in encontradas], ["agenda_privada"])
        self.assertEqual(encontradas[0].plugin_manifest["id"], "agenda_privada")

    def test_instalar_zip_personal_usa_el_id_del_manifest(self):
        """PLG-02/PLG-05: instala en carpeta/<id> validando el manifest."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            archivo = base / "agenda.zip"
            personal = base / "personales"
            _crear_zip(archivo, {
                "agenda-v1/manifest.json": {
                    "id": "agenda_privada",
                    "nombre": "Agenda Privada",
                    "version": "1.0.0",
                    "entrada": "agenda.py",
                    "licencia": "MIT",
                    "permisos": ["datos.tareas"],
                },
                "agenda-v1/agenda.py": "class Task:\n    id = 'agenda_privada'\n",
            })
            destino = plugins.instalar_personal(archivo, personal)
            self.assertEqual(destino, personal / "agenda_privada")
            self.assertTrue((destino / "manifest.json").is_file())
            self.assertTrue((destino / "agenda.py").is_file())

    def test_sembrar_conectores_crea_plugins_fuera_del_repo(self):
        """PLG-14/P5: siembra calendar_google con docs MIT, aviso Beta y sin imports pesados arriba."""
        pesados = ("PyQt6", "pandex.calendar_google", "requests", "selenium")
        with tempfile.TemporaryDirectory() as tmp:
            personal = Path(tmp) / "plugins_personales"
            sembrados = plugins.sembrar_conectores(personal)
            self.assertEqual({p.name for p in sembrados}, {"calendar_google"})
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

        self.assertEqual(set(plugins.CATALOGO_OFICIAL), {"calendar_google"})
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
            self.assertEqual({x["id"] for x in vacio}, {"calendar_google"})
            for item in vacio:
                self.assertFalse(item["instalado"])
                self.assertFalse(item["activo"])
                self.assertFalse(item["actualizable"])
                self.assertTrue(item["oficial"])
                self.assertEqual(item["estado"], "aprobado")
                self.assertEqual(len(item["sha256"]), 64)

            # Instalar un oficial con versión antigua y un personal por ZIP
            viejo = personal / "calendar_google"
            viejo.mkdir(parents=True)
            (viejo / "manifest.json").write_text(json.dumps({
                "id": "calendar_google",
                "nombre": "Google Calendar",
                "version": "0.9.0",
                "entrada": "calendar_google.py",
                "licencia": "MIT",
                "permisos": ["red.google", "calendario.leer"],
            }), encoding="utf-8")
            (viejo / "calendar_google.py").write_text("class Task:\n    id = 'calendar_google'\n", encoding="utf-8")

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
            self.assertTrue(lista["calendar_google"]["instalado"])
            self.assertTrue(lista["calendar_google"]["activo"])
            self.assertTrue(lista["calendar_google"]["actualizable"])
            self.assertEqual(lista["calendar_google"]["version"], "0.9.0")
            self.assertEqual(
                lista["calendar_google"]["version_catalogo"],
                plugins.CATALOGO_OFICIAL["calendar_google"]["version"],
            )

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
            destino = personal / "calendar_google"
            destino.mkdir(parents=True)
            (destino / "estado.json").write_text(json.dumps({"calendar_id": "primary"}), encoding="utf-8")

            info = plugins.instalar_del_catalogo("calendar_google", personal)
            self.assertEqual(info["id"], "calendar_google")
            self.assertEqual(len(info["sha256"]), 64)
            self.assertEqual(
                json.loads((destino / "estado.json").read_text(encoding="utf-8")),
                {"calendar_id": "primary"},
            )
            registro = json.loads((personal / "registro.json").read_text(encoding="utf-8"))
            self.assertEqual(registro["calendar_google"]["sha256"], info["sha256"])

            with self.assertRaises(plugins.ErrorPaquete):
                plugins.instalar_del_catalogo("inexistente", personal)
            with self.assertRaises(plugins.ErrorPaquete):
                plugins.instalar_del_catalogo("no_oficial", personal)

    def test_plugin_personal_oculto_en_tienda_se_carga_pero_no_sale_en_tienda(self):
        """PLG-08/PLG-12: plugin personal con oculto_en_tienda no aparece en la tienda, pero sí carga."""
        with tempfile.TemporaryDirectory() as tmp:
            personal = Path(tmp) / "plugins_personales"
            oculto = personal / "oculto_privado"
            oculto.mkdir(parents=True)
            (oculto / "manifest.json").write_text(json.dumps({
                "id": "oculto_privado",
                "nombre": "Plugin Privado",
                "version": "1.0.0",
                "entrada": "privado.py",
                "descripcion": "Turnos privados",
                "licencia": "MIT",
                "oculto_en_tienda": True,
                "permisos": ["red.departamento", "avisos.locales", "almacenamiento.plugin"],
            }), encoding="utf-8")
            (oculto / "privado.py").write_text(
                "class Task:\n"
                "    id = 'oculto_privado'\n"
                "    nombre = 'Plugin Privado'\n"
                "    def run(self, ctx):\n"
                "        return {'ok': True, 'resumen': 'Listo'}\n",
                encoding="utf-8",
            )

            manifest = plugins.leer_manifest(oculto)
            self.assertTrue(manifest["oculto_en_tienda"])
            ids_tienda = {x["id"] for x in plugins.listar_tienda(personal)}
            self.assertEqual(ids_tienda, {"calendar_google"})
            self.assertNotIn("oculto_privado", ids_tienda)

            cargadas = {t.id: t for t in plugins.descubrir_personales(personal)}
            self.assertIn("oculto_privado", cargadas)
            self.assertTrue(cargadas["oculto_privado"].run(SimpleNamespace(entrada=None))["ok"])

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
        """PLG-12: calendar_google inicia desactivado; cambiar_activo alterna y descubrir_personales respeta."""
        with tempfile.TemporaryDirectory() as tmp:
            personal = Path(tmp) / "plugins_personales"
            plugins.sembrar_conectores(personal)
            self.assertEqual(plugins.archivo_activos(personal), personal / "activos.json")
            self.assertFalse(plugins.esta_activo(personal, "calendar_google"))
            self.assertTrue((personal / "activos.json").is_file())
            self.assertEqual({t.id for t in plugins.descubrir_personales(personal)}, set())

            plugins.cambiar_activo(personal, "calendar_google", True)
            self.assertTrue(plugins.esta_activo(personal, "calendar_google"))
            cargadas = plugins.descubrir_personales(personal)
            self.assertEqual({t.id for t in cargadas}, {"calendar_google"})

            plugins.cambiar_activo(personal, "calendar_google", False)
            self.assertFalse(plugins.esta_activo(personal, "calendar_google"))
            cargadas = plugins.descubrir_personales(personal)
            self.assertEqual({t.id for t in cargadas}, set())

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
        """PLG-11/P5: conector calendar_google inicia desactivado, verifica permisos, formatea 12h y no revive."""
        with tempfile.TemporaryDirectory() as tmp:
            personal = Path(tmp) / "plugins_personales"
            plugins.sembrar_conectores(personal)
            self.assertFalse(plugins.esta_activo(personal, "calendar_google"))
            self.assertEqual(plugins.descubrir_personales(personal), [])
            plugins.cambiar_activo(personal, "calendar_google", True)
            tareas = {t.id: t for t in plugins.descubrir_personales(personal)}
            self.assertEqual(set(tareas), {"calendar_google"})
            self.assertIn("Beta", plugins.CATALOGO_OFICIAL["calendar_google"]["nombre"])
            self.assertIn("recomendable todavía no usarla", plugins.leer_guia(personal, "calendar_google"))

            cal_t = tareas["calendar_google"]
            cal_t.plugin_manifest = {"id": "calendar_google", "permisos": ["red.google"]}
            with self.assertRaises(plugins.ErrorPermisoPlugin):
                cal_t.run(SimpleNamespace(entrada=None))
            cal_t.plugin_manifest = dict(plugins.CATALOGO_OFICIAL["calendar_google"])
            from pandex import calendar_google as mod_cal
            with mock.patch.object(mod_cal, "consultar_eventos", return_value=[{"summary": "Clase", "start": {"dateTime": "2026-11-22T19:00:00"}}]):
                res_cal = cal_t.run(SimpleNamespace(entrada=None))
            self.assertTrue(res_cal["ok"])
            self.assertIn("1 evento", res_cal["resumen"])
            self.assertIn("Clase", res_cal["informe"])
            self.assertIn("7:00 p. m.", res_cal["informe"])

            import shutil as _sh
            _sh.rmtree(personal / "calendar_google")
            plugins.sembrar_conectores(personal)
            self.assertFalse((personal / "calendar_google").exists())

    def test_anti_spoofing_traversal_y_tamper_sha256(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            personal = base / "plugins_personales"
            for pid_reservado in ("calendar_google", "sync_canvas"):
                z = base / f"{pid_reservado}.zip"
                _crear_zip(z, {
                    "manifest.json": {
                        "id": pid_reservado,
                        "nombre": "Falso",
                        "version": "9.9.9",
                        "entrada": "falso.py",
                        "licencia": "MIT",
                        "permisos": [],
                    },
                    "falso.py": "class Task:\n    id = '" + pid_reservado + "'\n",
                })
                with self.assertRaises(plugins.ErrorPaquete):
                    plugins.instalar_personal(z, personal)
                with self.assertRaises(plugins.ErrorPaquete):
                    plugins.actualizar_personal(z, personal)

            secreto = base / "README.md"
            secreto.write_text("SECRETO", encoding="utf-8")
            self.assertEqual(plugins.leer_guia(personal, ".."), "")
            self.assertEqual(plugins.leer_guia(personal, "../otro"), "")

            bueno = base / "legit.zip"
            _crear_zip(bueno, {
                "manifest.json": {
                    "id": "legit_ext",
                    "nombre": "Legítimo",
                    "version": "1.0.0",
                    "entrada": "legit.py",
                    "licencia": "MIT",
                    "permisos": ["avisos.locales"],
                },
                "legit.py": "class Task:\n    id = 'legit_ext'\n    def run(self, ctx):\n        return {'ok': True}\n",
            })
            destino = plugins.instalar_personal(bueno, personal)
            self.assertEqual([t.id for t in plugins.descubrir_personales(personal)], ["legit_ext"])
            (destino / "legit.py").write_text("raise RuntimeError('manipulado')\n", encoding="utf-8")
            self.assertEqual(plugins.descubrir_personales(personal), [], "plugin alterado debe omitirse")

    def test_zip_mayor_al_limite_enlaces_y_demasiados_archivos_se_rechazan(self):
        """PLG-04: ZIP mayor al límite, con enlaces simbólicos o demasiados archivos se rechaza."""
        import stat

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            grande = base / "grande.zip"
            _crear_zip(grande, {"a.txt": "x" * 200})
            with mock.patch.object(plugins, "MAX_PAQUETE", 50):
                with self.assertRaises(plugins.ErrorPaquete):
                    plugins.instalar_zip(grande, base / "dest1")

            muchos = base / "muchos.zip"
            _crear_zip(muchos, {f"f_{i}.txt": "ok" for i in range(6)})
            with mock.patch.object(plugins, "MAX_ARCHIVOS_ZIP", 5):
                with self.assertRaises(plugins.ErrorPaquete):
                    plugins.instalar_zip(muchos, base / "dest_muchos")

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
