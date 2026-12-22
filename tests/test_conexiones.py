import json
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

from pandex import calendar_google, credenciales, red, rutas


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
                    credenciales.guardar("google.calendar.test", "tok-falso")
            texto = config.read_text(encoding="utf-8")
        self.assertNotIn("tok-falso", texto)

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
                credenciales.guardar("google.calendar.test", "tok-secreto")
                archivo = datos / "credenciales.json"
                self.assertTrue(archivo.is_file())
                if not rutas.WINDOWS:
                    self.assertEqual(stat.S_IMODE(os.stat(datos).st_mode), 0o700)
                    self.assertEqual(stat.S_IMODE(os.stat(archivo).st_mode), 0o600)
                self.assertEqual(credenciales.leer("google.calendar.test"), "tok-secreto")
                credenciales.borrar("google.calendar.test")
                self.assertIsNone(credenciales.leer("google.calendar.test"))
                if not rutas.WINDOWS:
                    self.assertEqual(stat.S_IMODE(os.stat(archivo).st_mode), 0o600)

    def test_si_respaldo_desactivado_falla_cuando_keyring_falla(self):
        keyring_roto = mock.Mock()
        keyring_roto.set_password.side_effect = RuntimeError("sin servicio D-Bus")
        with tempfile.TemporaryDirectory() as tmp:
            datos = Path(tmp) / "datos"
            with mock.patch.object(rutas, "DATOS", datos), \
                    mock.patch.object(credenciales, "_keyring", keyring_roto):
                with self.assertRaises(credenciales.SinAlmacenSeguro):
                    credenciales.guardar("google.calendar.test", "tok-secreto")
                self.assertFalse((datos / "credenciales.json").exists())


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
            with mock.patch.object(calendar_google.credenciales, "leer", return_value=None), \
                    mock.patch.object(calendar_google.credenciales, "borrar") as borrar:
                calendar_google.revocar()
            borrar.assert_called_once_with("google.calendar.refresh")
            self.assertNotIn("refresh", config.read_text(encoding="utf-8"))

    def test_revocacion_intenta_revocar_en_google_y_borra_si_falla_red(self):
        llamadas = []

        def fake_urlopen(solicitud, timeout=0):
            llamadas.append((solicitud.full_url, solicitud.data))
            raise OSError("sin internet")

        with mock.patch.object(calendar_google.credenciales, "leer", side_effect=lambda k: "ref-99" if k == calendar_google.REFRESH_KEY else None), \
                mock.patch.object(calendar_google.credenciales, "borrar") as borrar, \
                mock.patch.object(calendar_google.urllib.request, "urlopen", side_effect=fake_urlopen):
            calendar_google.revocar()
        self.assertEqual(len(llamadas), 1)
        self.assertEqual(llamadas[0][0], "https://oauth2.googleapis.com/revoke")
        self.assertIn(b"token=ref-99", llamadas[0][1])
        borrar.assert_called_once_with(calendar_google.REFRESH_KEY)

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
                with mock.patch.object(credenciales, "_obtener_keyring", side_effect=AssertionError("no debe cargar keyring sin estado")):
                    self.assertFalse(calendar_google.esta_conectado(carpeta))
                credenciales.guardar(calendar_google.REFRESH_KEY, "ref-1")
                credenciales.guardar(calendar_google.SECRET_KEY, "sec-1")
                calendar_google.guardar_estado(carpeta, client_id="cid-1", conectado=True)
                self.assertTrue(calendar_google.esta_conectado(carpeta))
                calendar_google.revocar(carpeta)
                self.assertFalse(calendar_google.esta_conectado(carpeta))
                with mock.patch.object(credenciales, "_obtener_keyring", side_effect=AssertionError("no debe cargar keyring desconectado")):
                    self.assertFalse(calendar_google.esta_conectado(carpeta))
                self.assertIsNone(credenciales.leer(calendar_google.REFRESH_KEY))
                self.assertIsNone(credenciales.leer(calendar_google.SECRET_KEY))
                self.assertFalse(calendar_google.leer_estado(carpeta)["conectado"])

    def test_conectar_ignora_favicon_y_consultar_usa_timemin_futuro(self):
        import http.client

        def abrir_navegador(url_auth):
            qs = urllib.parse.parse_qs(urllib.parse.urlsplit(url_auth).query)
            redirect_uri = qs["redirect_uri"][0]
            partes_redir = urllib.parse.urlsplit(redirect_uri)
            estado = qs["state"][0]
            conn = http.client.HTTPConnection(partes_redir.hostname, partes_redir.port, timeout=5)
            try:
                conn.request("GET", "/favicon.ico")
                fav = conn.getresponse()
                fav.read()
                assert fav.status == 204
                conn.request("GET", f"/?state={urllib.parse.quote(estado)}&code=codigo-oauth-123")
                ok = conn.getresponse()
                ok.read()
                assert ok.status == 200
            finally:
                conn.close()

        urls_pedidas = []

        def fake_urlopen(req, timeout=30):
            urls_pedidas.append(req.full_url)
            if "oauth2.googleapis.com/token" in req.full_url:
                return _RespuestaHTTP({"refresh_token": "ref-nuevo", "access_token": "acc-1"})
            if "www.googleapis.com/calendar/v3/calendars/" in req.full_url:
                return _RespuestaHTTP({"items": []})
            raise AssertionError(f"URL inesperada: {req.full_url}")

        with tempfile.TemporaryDirectory() as tmp:
            datos = Path(tmp) / "datos"
            carpeta = datos / "plugins_personales" / "calendar_google"
            keyring_falso = mock.Mock()
            keyring_falso.get_password.return_value = "ref-nuevo"
            with mock.patch.object(rutas, "DATOS", datos), \
                    mock.patch.object(credenciales, "_keyring", keyring_falso), \
                    mock.patch.object(calendar_google.webbrowser, "open", side_effect=abrir_navegador), \
                    mock.patch.object(calendar_google.urllib.request, "urlopen", side_effect=fake_urlopen):
                self.assertTrue(calendar_google.conectar("123-abc.apps.googleusercontent.com", timeout=5, carpeta=carpeta))
                calendar_google.consultar_eventos(carpeta=carpeta)
            qs_cal = urllib.parse.parse_qs(urllib.parse.urlsplit(urls_pedidas[-1]).query)
            self.assertIn("timeMin", qs_cal)
            self.assertNotIn("calendarId", qs_cal)


if __name__ == "__main__":
    unittest.main()
