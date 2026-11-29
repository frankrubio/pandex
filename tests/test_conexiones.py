import json
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

from pandex import calendar_google, credenciales, ia, red, rutas


class _RespuestaHTTP:
    def __init__(self, cuerpo):
        self._datos = json.dumps(cuerpo).encode("utf-8")

    def read(self):
        return self._datos

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class Credenciales(unittest.TestCase):
    def test_clave_no_se_escribe_en_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "config.json"
            config.write_text(json.dumps({"mascota": {"nombre": "Pandex"}}), encoding="utf-8")
            with mock.patch.object(credenciales, "_keyring", None):
                with self.assertRaises(credenciales.ErrorCredencial):
                    credenciales.guardar("ia.openai.key", "sk-falso")
            texto = config.read_text(encoding="utf-8")
        self.assertNotIn("sk-falso", texto)

    def test_respaldo_privado_si_keyring_falla(self):
        import os
        import stat
        from pandex import rutas

        keyring_roto = mock.Mock()
        keyring_roto.set_password.side_effect = RuntimeError("sin servicio D-Bus")
        keyring_roto.get_password.side_effect = RuntimeError("sin servicio D-Bus")
        keyring_roto.delete_password.side_effect = RuntimeError("sin servicio D-Bus")
        with tempfile.TemporaryDirectory() as tmp:
            datos = Path(tmp) / "datos"
            with mock.patch.object(rutas, "DATOS", datos), \
                    mock.patch.object(credenciales, "_keyring", keyring_roto), \
                    mock.patch.object(credenciales, "_permitir_archivo", True):
                credenciales.guardar("ia.openai.key", "sk-secreto")
                archivo = datos / "credenciales.json"
                self.assertTrue(archivo.is_file())
                if not rutas.WINDOWS:
                    self.assertEqual(stat.S_IMODE(os.stat(datos).st_mode), 0o700)
                    self.assertEqual(stat.S_IMODE(os.stat(archivo).st_mode), 0o600)
                self.assertEqual(credenciales.leer("ia.openai.key"), "sk-secreto")
                credenciales.borrar("ia.openai.key")
                self.assertIsNone(credenciales.leer("ia.openai.key"))
                if not rutas.WINDOWS:
                    self.assertEqual(stat.S_IMODE(os.stat(archivo).st_mode), 0o600)

    def test_si_respaldo_desactivado_falla_cuando_keyring_falla(self):
        keyring_roto = mock.Mock()
        keyring_roto.set_password.side_effect = RuntimeError("sin servicio D-Bus")
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(credenciales, "_keyring", keyring_roto), \
                    mock.patch.object(credenciales, "_permitir_archivo", False):
                with self.assertRaises(credenciales.ErrorCredencial):
                    credenciales.guardar("ia.openai.key", "sk-secreto")


class InteligenciaArtificial(unittest.TestCase):
    def test_endpoint_remoto_desconocido_se_rechaza(self):
        with self.assertRaises(ValueError):
            ia.AdaptadorCompatible("https://ejemplo.net/v1/chat", "clave-falsa")

    def test_ejecutable_local_sin_shell(self):
        adaptador = ia.AdaptadorLocal("opencode", "opencode")
        with mock.patch.object(ia.subprocess, "run") as run:
            run.return_value.stdout = "Listo"
            run.return_value.stderr = ""
            run.return_value.returncode = 0
            resultado = adaptador.responder("Resume mis tareas")
        comando = run.call_args.args[0]
        self.assertEqual(comando[1:], ["run", "Resume mis tareas"])
        self.assertEqual(run.call_args.kwargs["shell"], False)
        self.assertTrue(resultado.ok)

    def test_no_usa_powershell_shell_en_windows(self):
        adaptador = ia.AdaptadorLocal("antigravity", "antigravity")
        comando = adaptador.comando("; borrar todo")
        self.assertIsInstance(comando, list)
        self.assertIn("; borrar todo", comando)

    def test_accion_escritura_requiere_autorizacion(self):
        with self.assertRaises(ia.PermisoRequerido):
            ia.delegar("prepara una entrega", puede_escribir=True, autorizado=False)

    def test_adaptador_local_proveedores_cli(self):
        casos = [
            ("claude", "claude", "", ["claude", "-p", "Resume"]),
            ("codex", "codex", "", ["codex", "exec", "Resume"]),
            ("gemini", "gemini", "", ["gemini", "-p", "Resume"]),
            ("ollama", "ollama", "", ["ollama", "run", "llama3.2", "Resume"]),
            ("ollama", "ollama", "qwen2.5", ["ollama", "run", "qwen2.5", "Resume"]),
            ("otro", "mi-cli", "", ["mi-cli", "Resume"]),
        ]
        with mock.patch.object(ia.shutil, "which", return_value=None):
            for proveedor, ejecutable, modelo, esperado in casos:
                with self.subTest(proveedor=proveedor, modelo=modelo):
                    adaptador = ia.AdaptadorLocal(proveedor, ejecutable, model=modelo)
                    self.assertEqual(adaptador.comando("Resume"), esperado)

    def test_adaptador_local_archivo_faltante_devuelve_resultado_error(self):
        adaptador = ia.AdaptadorLocal("claude", "claude-faltante")
        with mock.patch.object(ia.subprocess, "run", side_effect=FileNotFoundError("no existe")):
            resultado = adaptador.responder("Hola")
        self.assertFalse(resultado.ok)
        self.assertIn("claude-faltante", resultado.error)

    def test_adaptador_compatible_groq_deepseek_openai_anthropic_y_gemini(self):
        # Proveedores OpenAI-compatibles (Groq, DeepSeek)
        for endpoint in (
            "https://api.groq.com/openai/v1/chat/completions",
            "https://api.deepseek.com/chat/completions",
        ):
            with self.subTest(endpoint=endpoint):
                adaptador = ia.AdaptadorCompatible(endpoint, "clave-falsa", "modelo-x")
                with mock.patch.object(
                    ia.urllib.request,
                    "urlopen",
                    return_value=_RespuestaHTTP({"choices": [{"message": {"content": "Respuesta OK"}}]}),
                ) as abrir:
                    res = adaptador.responder("Hola")
                self.assertTrue(res.ok)
                self.assertEqual(res.texto, "Respuesta OK")
                solicitud = abrir.call_args.args[0]
                self.assertEqual(solicitud.get_header("Authorization"), "Bearer clave-falsa")
                cuerpo = json.loads(solicitud.data.decode("utf-8"))
                self.assertEqual(cuerpo["messages"], [{"role": "user", "content": "Hola"}])

        # Anthropic
        ant = ia.AdaptadorCompatible("https://api.anthropic.com/v1/messages", "ant-key", "claude-3-5-haiku")
        with mock.patch.object(
            ia.urllib.request,
            "urlopen",
            return_value=_RespuestaHTTP({"content": [{"type": "text", "text": "Hola Claude"}]}),
        ) as abrir:
            res_ant = ant.responder("Hola")
        self.assertTrue(res_ant.ok)
        self.assertEqual(res_ant.texto, "Hola Claude")
        sol_ant = abrir.call_args.args[0]
        self.assertEqual(sol_ant.get_header("X-api-key"), "ant-key")
        self.assertEqual(sol_ant.get_header("Anthropic-version"), "2023-06-01")
        cuerpo_ant = json.loads(sol_ant.data.decode("utf-8"))
        self.assertEqual(cuerpo_ant["messages"], [{"role": "user", "content": "Hola"}])

        # Google Gemini nativo (:generateContent) y OpenAI-compatible
        gem = ia.AdaptadorCompatible(
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent",
            "gem-key",
        )
        with mock.patch.object(
            ia.urllib.request,
            "urlopen",
            return_value=_RespuestaHTTP(
                {"candidates": [{"content": {"parts": [{"text": "Hola Gemini"}]}}]}
            ),
        ) as abrir:
            res_gem = gem.responder("Hola")
        self.assertTrue(res_gem.ok)
        self.assertEqual(res_gem.texto, "Hola Gemini")
        sol_gem = abrir.call_args.args[0]
        self.assertEqual(sol_gem.get_header("X-goog-api-key"), "gem-key")
        cuerpo_gem = json.loads(sol_gem.data.decode("utf-8"))
        self.assertEqual(cuerpo_gem["contents"], [{"parts": [{"text": "Hola"}]}])

        gem_openai = ia.AdaptadorCompatible(
            "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
            "gem-key",
            "gemini-2.5-flash",
        )
        with mock.patch.object(
            ia.urllib.request,
            "urlopen",
            return_value=_RespuestaHTTP({"choices": [{"message": {"content": "Via OpenAI"}}]}),
        ) as abrir:
            res_gem_oai = gem_openai.responder("Hola")
        self.assertTrue(res_gem_oai.ok)
        self.assertEqual(res_gem_oai.texto, "Via OpenAI")
        self.assertEqual(abrir.call_args.args[0].get_header("Authorization"), "Bearer gem-key")

    def test_crear_adaptador_desde_estado_cli_y_compatible(self):
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = Path(tmp) / "ia"
            ia.guardar_estado(carpeta, "ollama", "ollama", model="llama3.2")
            local = ia.crear_adaptador_desde_estado(carpeta)
            self.assertIsInstance(local, ia.AdaptadorLocal)
            self.assertEqual(local.proveedor, "ollama")
            self.assertEqual(local.model, "llama3.2")

            ia.guardar_estado(
                carpeta,
                "compatible",
                endpoint="https://api.groq.com/openai/v1/chat/completions",
                model="llama-3.3-70b-versatile",
            )
            with mock.patch.object(ia.credenciales, "leer", return_value="sk-groq"):
                remoto = ia.crear_adaptador_desde_estado(carpeta)
            self.assertIsInstance(remoto, ia.AdaptadorCompatible)
            self.assertEqual(remoto.model, "llama-3.3-70b-versatile")

            with mock.patch.object(ia.credenciales, "leer", return_value=None):
                with self.assertRaises(RuntimeError):
                    ia.crear_adaptador_desde_estado(carpeta)

    def test_delegar_bloquea_acciones_destructivas(self):
        adaptador = mock.Mock()
        destructivos = (
            "Ejecuta rm -rf /tmp/todo",
            "Corre rmdir /s /q carpeta",
            "Usa del /f /s C:\\datos",
            "format C:",
            "mkfs.ext4 /dev/sda1",
            "Llama shutil.rmtree('/tmp')",
            "Ejecuta os.remove('archivo')",
            "Quiero borrar todo ahora",
            "Lee /etc/passwd",
            "Modifica /usr/bin/python",
            "Toca C:\\Windows\\System32",
        )
        for prompt in destructivos:
            with self.subTest(prompt=prompt):
                with self.assertRaises(ia.PermisoRequerido):
                    ia.delegar(prompt, puede_escribir=True, autorizado=True, adaptador=adaptador)
        adaptador.responder.assert_not_called()

        adaptador.responder.return_value = ia.ResultadoIA(True, texto="Formato APA resumido")
        ok = ia.delegar("Explica el formato APA", adaptador=adaptador)
        self.assertTrue(ok.ok)
        adaptador.responder.assert_called_once_with("Explica el formato APA")


class GoogleCalendar(unittest.TestCase):
    def test_leer_cliente_json_de_escritorio(self):
        import json
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            bueno = Path(tmp) / "cliente.json"
            bueno.write_text(json.dumps({"installed": {
                "client_id": "123-abc.apps.googleusercontent.com", "client_secret": "s3"}}), encoding="utf-8")
            self.assertEqual(calendar_google.leer_cliente_json(bueno),
                             ("123-abc.apps.googleusercontent.com", "s3"))
            malo = Path(tmp) / "malo.json"
            malo.write_text(json.dumps({"installed": {"client_id": "x.ejemplo.com"}}), encoding="utf-8")
            with self.assertRaises(ValueError):
                calendar_google.leer_cliente_json(malo)
            roto = Path(tmp) / "roto.json"
            roto.write_text("{no", encoding="utf-8")
            with self.assertRaises(ValueError):
                calendar_google.leer_cliente_json(roto)

    def test_crear_evento_requiere_confirmacion(self):
        with self.assertRaises(calendar_google.PermisoRequerido):
            calendar_google.crear_evento(
                {"summary": "Estudiar", "start": {"dateTime": "2026-11-20T10:00:00-05:00"}},
                autorizado=False,
            )

    def test_actualizar_evento_muestra_payload(self):
        evento = calendar_google.actualizar_evento(
            "abc",
            {"summary": "Estudiar",
             "start": {"dateTime": "2026-11-20T10:00:00-05:00"},
             "end": {"dateTime": "2026-11-20T11:00:00-05:00"}},
            autorizado=True,
        )
        self.assertEqual(evento["evento_id"], "abc")
        self.assertEqual(evento["payload"]["summary"], "Estudiar")

    def test_revocacion_no_toca_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "config.json"
            config.write_text("{}", encoding="utf-8")
            with mock.patch.object(calendar_google.credenciales, "borrar") as borrar:
                calendar_google.revocar()
            borrar.assert_called_once_with("google.calendar.refresh")
            self.assertNotIn("refresh", config.read_text(encoding="utf-8"))

    def test_access_token_envia_client_id_y_secret_y_valida_google(self):
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = Path(tmp) / "calendar_google"
            calendar_google.guardar_estado(
                carpeta,
                client_id="cid-oauth-123",
                refresh_token="no-debe-guardarse",
                conectado=True,
            )
            estado = calendar_google.leer_estado(carpeta)
            self.assertNotIn("refresh_token", estado)
            self.assertEqual(estado["client_id"], "cid-oauth-123")

            def leer_cred(clave):
                return {
                    calendar_google.REFRESH_KEY: "ref-abc",
                    calendar_google.SECRET_KEY: "sec-xyz",
                }.get(clave)

            with mock.patch.object(calendar_google.credenciales, "leer", side_effect=leer_cred), \
                    mock.patch.object(red, "exigir", wraps=red.exigir) as exigir, \
                    mock.patch.object(
                        calendar_google.urllib.request,
                        "urlopen",
                        return_value=_RespuestaHTTP({"access_token": "tok-nuevo"}),
                    ) as abrir:
                token = calendar_google._access_token(carpeta=carpeta)
            self.assertEqual(token, "tok-nuevo")
            exigir.assert_called_with("https://oauth2.googleapis.com/token", red.GOOGLE)
            solicitud = abrir.call_args.args[0]
            self.assertEqual(solicitud.full_url, "https://oauth2.googleapis.com/token")
            cuerpo = urllib.parse.parse_qs(solicitud.data.decode("ascii"))
            self.assertEqual(cuerpo["client_id"], ["cid-oauth-123"])
            self.assertEqual(cuerpo["client_secret"], ["sec-xyz"])
            self.assertEqual(cuerpo["refresh_token"], ["ref-abc"])
            self.assertEqual(cuerpo["grant_type"], ["refresh_token"])

            # Sin client_id falla con mensaje claro
            carpeta_vacia = Path(tmp) / "sin_cid"
            with mock.patch.object(calendar_google.credenciales, "leer", return_value="ref-abc"):
                with self.assertRaises(RuntimeError):
                    calendar_google._access_token(carpeta=carpeta_vacia)

    def test_consultar_crear_y_actualizar_validan_url_google(self):
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = Path(tmp) / "calendar_google"
            calendar_google.guardar_estado(carpeta, client_id="cid-1", calendar_id="primary", conectado=True)
            with mock.patch.object(calendar_google, "_access_token", return_value="tok-1") as pedir_tok, \
                    mock.patch.object(red, "exigir", wraps=red.exigir) as exigir, \
                    mock.patch.object(
                        calendar_google.urllib.request,
                        "urlopen",
                        side_effect=[
                            _RespuestaHTTP({"items": [{"summary": "Evento"}]}),
                            _RespuestaHTTP({"id": "ev-1", "summary": "Nuevo"}),
                            _RespuestaHTTP({"id": "ev-1", "summary": "Editado"}),
                        ],
                    ):
                items = calendar_google.consultar_eventos(carpeta=carpeta)
                creado = calendar_google.crear_evento_google({"summary": "Nuevo"}, carpeta=carpeta)
                actualizado = calendar_google.actualizar_evento_google("ev-1", {"summary": "Editado"}, carpeta=carpeta)
        self.assertEqual(items, [{"summary": "Evento"}])
        self.assertEqual(creado["id"], "ev-1")
        self.assertEqual(actualizado["summary"], "Editado")
        self.assertEqual(pedir_tok.call_args_list, [mock.call(carpeta=carpeta)] * 3)
        self.assertEqual(exigir.call_count, 3)
        for llamada in exigir.call_args_list:
            self.assertEqual(llamada.args[1], red.GOOGLE)

    def test_formatear_eventos_12_horas_y_esta_conectado_y_revocar(self):
        eventos = [
            {
                "summary": "Clase de Cálculo",
                "start": {"dateTime": "2026-11-22T19:05:00-05:00"},
                "end": {"dateTime": "2026-11-22T21:00:00-05:00"},
            },
            {
                "summary": "Entrega nocturna",
                "start": {"dateTime": "2026-11-23T00:30:00-05:00"},
            },
            {
                "summary": "Feriado",
                "start": {"date": "2026-11-24"},
            },
        ]
        texto = calendar_google.formatear_eventos(eventos)
        self.assertIn("Clase de Cálculo", texto)
        self.assertIn("7:05 p. m.", texto)
        self.assertIn("9:00 p. m.", texto)
        self.assertIn("12:30 a. m.", texto)
        self.assertIn("martes 24 de noviembre", texto)
        self.assertNotIn("19:05", texto)
        self.assertNotIn("21:00", texto)
        self.assertNotIn("00:30", texto)
        self.assertEqual(calendar_google.formatear_eventos([]), "No hay eventos próximos.")

        with tempfile.TemporaryDirectory() as tmp:
            datos = Path(tmp) / "datos"
            carpeta = datos / "plugins_personales" / "calendar_google"
            keyring_roto = mock.Mock()
            keyring_roto.set_password.side_effect = RuntimeError("sin D-Bus")
            keyring_roto.get_password.side_effect = RuntimeError("sin D-Bus")
            keyring_roto.delete_password.side_effect = RuntimeError("sin D-Bus")
            with mock.patch.object(rutas, "DATOS", datos), \
                    mock.patch.object(credenciales, "_keyring", keyring_roto), \
                    mock.patch.object(credenciales, "_permitir_archivo", True):
                self.assertFalse(calendar_google.esta_conectado(carpeta))
                credenciales.guardar(calendar_google.REFRESH_KEY, "ref-1")
                credenciales.guardar(calendar_google.SECRET_KEY, "sec-1")
                calendar_google.guardar_estado(carpeta, client_id="cid-1", conectado=True)
                self.assertTrue(calendar_google.esta_conectado(carpeta))
                calendar_google.revocar(carpeta)
                self.assertFalse(calendar_google.esta_conectado(carpeta))
                self.assertIsNone(credenciales.leer(calendar_google.REFRESH_KEY))
                self.assertIsNone(credenciales.leer(calendar_google.SECRET_KEY))
                self.assertFalse(calendar_google.leer_estado(carpeta)["conectado"])


if __name__ == "__main__":
    unittest.main()
