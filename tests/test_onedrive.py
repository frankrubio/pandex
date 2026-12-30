"""OneDrive en Linux con rclone: cuentas, carpetas, montar y la protección de no escribir fuera."""

import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from pandex import onedrive as od


class ConDatosTemporales(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pandex-od-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for nombre, valor in (("CONF", self.tmp / "rclone.conf"), ("CUENTAS", self.tmp / "onedrive.json"),
                              ("DATOS", self.tmp), ("WINDOWS", False)):
            parche = mock.patch.object(od, nombre, valor)
            parche.start()
            self.addCleanup(parche.stop)
        for attr, retval in (("conf_usuario", None), ("_montajes_rclone", {})):
            parche = mock.patch.object(od, attr, return_value=retval, create=True)
            parche.start()
            self.addCleanup(parche.stop)
        xdg_patch = mock.patch.dict(os.environ, {
            "XDG_CONFIG_HOME": str(self.tmp / "sin_xdg_cfg"),
            "XDG_DATA_HOME": str(self.tmp / "sin_xdg_data"),
        })
        xdg_patch.start()
        self.addCleanup(xdg_patch.stop)
        self.casa = self.tmp / "casa"
        self.casa.mkdir()


class Carpetas(ConDatosTemporales):
    def test_la_personal_va_en_onedrive_y_las_demas_con_su_nombre(self):
        self.assertEqual(od.carpeta_para("Personal", "personal", self.casa), self.casa / "OneDrive")
        self.assertEqual(od.carpeta_para("UTEC", "business", self.casa), self.casa / "OneDrive - UTEC")

    def test_una_segunda_personal_no_choca_con_la_primera(self):
        od._guardar([od.Cuenta("pandex-personal", "Personal", "personal", str(self.casa / "OneDrive"))])
        self.assertEqual(od.carpeta_para("Hermano", "personal", self.casa), self.casa / "OneDrive - Hermano")

    def test_nombres_raros_no_rompen_la_ruta(self):
        self.assertEqual(od.carpeta_para("UTEC/../x", "business", self.casa).parent, self.casa)

    def test_cada_cuenta_tiene_su_nombre_en_rclone(self):
        od._guardar([od.Cuenta("pandex-utec", "UTEC", "business", "/x")])
        self.assertEqual(od._slug("utec"), "pandex-utec-2")
        self.assertEqual(od._slug("Mi Cuenta Ñ"), "pandex-mi-cuenta")


class Proteccion(ConDatosTemporales):
    def setUp(self):
        super().setUp()
        self.cuenta = od.Cuenta("pandex-utec", "UTEC", "business", str(self.casa / "OneDrive - UTEC"))
        od._guardar([self.cuenta])

    def test_fuera_de_onedrive_no_hace_nada(self):
        with mock.patch.object(od, "montar") as montar:
            self.assertIsNone(od.asegurar(self.casa / "Documentos"))
        montar.assert_not_called()

    def test_dentro_de_onedrive_lo_abre_antes(self):
        with mock.patch.object(od, "montar") as montar:
            self.assertIsNone(od.asegurar(self.cuenta.ruta / "Ciclo 3" / "Cálculo"))
        montar.assert_called_once()

    def test_si_no_se_puede_abrir_avisa_y_no_deja_seguir(self):
        with mock.patch.object(od, "montar", side_effect=od.ErrorOneDrive("sin internet")):
            mensaje = od.asegurar(self.cuenta.ruta / "Ciclo 3")
        self.assertIn("UTEC", mensaje)
        self.assertIn("sin internet", mensaje)

    def test_no_monta_sobre_una_carpeta_con_archivos(self):
        self.cuenta.ruta.mkdir()
        (self.cuenta.ruta / "local.txt").write_text("x")
        with mock.patch.object(od, "disponible", return_value=True), \
                mock.patch("subprocess.run") as run, self.assertRaises(od.ErrorOneDrive):
            od.montar(self.cuenta)
        run.assert_not_called()


class Conectar(ConDatosTemporales):
    def _authorize_falso(self, codigo, lineas):
        class Proceso:
            returncode = None

            def __init__(self, comando, **_k):
                self.comando = comando
                self.stdout = iter(lineas)

            def __enter__(self):
                return self

            def __exit__(self, *_a):
                self.returncode = codigo

            def poll(self):
                return self.returncode

            def kill(self):
                self.returncode = -9

        return Proceso

    def _run_pasos(self, respuestas, tipo="personal", drive_id="DRV123", escribir_conf=True):
        conf = self.tmp / "rclone.conf"
        llamadas = []

        def fake_run(comando, **_k):
            llamadas.append(list(comando))
            if "delete" in comando:
                return subprocess.CompletedProcess(comando, 0, "", "")
            idx = len([c for c in llamadas if "delete" not in c]) - 1
            resp = respuestas[min(idx, len(respuestas) - 1)]
            if escribir_conf and resp.get("State") == "" and not resp.get("Error"):
                remoto = comando[comando.index("update") + 1] if "update" in comando else comando[comando.index("create") + 1]
                lineas = [f"[{remoto}]", "type = onedrive", f"drive_type = {tipo}"]
                if drive_id:
                    lineas.append(f"drive_id = {drive_id}")
                conf.write_text("\n".join(lineas) + "\n", encoding="utf-8")
            import json

            return subprocess.CompletedProcess(comando, 0, f"NOTICE: step\n{json.dumps(resp)}\n", "")

        return fake_run, llamadas

    def test_conecta_guarda_la_cuenta_y_la_abre(self):
        token_json = '{"access_token":"TOK_SECRET_123","refresh_token":"REF_SECRET_456","expiry":"2099-01-01T00:00:00Z"}'
        lineas = [
            "NOTICE: If your browser doesn't open automatically go to the following link: "
            "http://127.0.0.1:53682/auth?state=abc\n",
            "NOTICE: Waiting for code...\n",
            "Paste the following into your remote machine --->\n",
            f"{token_json}\n",
            "<---End paste\n",
        ]
        pasos = [
            {"State": "choose_type_done", "Option": {"Name": "config_type", "DefaultStr": "onedrive", "Type": "string"}, "Error": ""},
            {
                "State": "driveid_final",
                "Option": {
                    "Name": "config_driveid",
                    "DefaultStr": "",
                    "Examples": [{"Value": "DRV123", "Help": "OneDrive (personal)"}],
                    "Type": "string",
                },
                "Error": "",
            },
            {"State": "drive_ok", "Option": {"Name": "config_driveok", "DefaultStr": "true", "Type": "bool"}, "Error": ""},
            {"State": "", "Option": None, "Error": ""},
        ]
        fake_run, llamadas = self._run_pasos(pasos, tipo="personal", drive_id="DRV123")
        enlaces, estados = [], []
        with mock.patch.object(od, "disponible", return_value=True), \
                mock.patch.object(od.subprocess, "Popen", self._authorize_falso(0, lineas)), \
                mock.patch.object(od.subprocess, "run", side_effect=fake_run), \
                mock.patch.object(od, "montar") as montar, \
                mock.patch.object(od.Path, "home", return_value=self.casa):
            cuenta = od.Conexion("Personal").ejecutar(enlaces.append, estados.append)
        self.assertEqual(enlaces, ["http://127.0.0.1:53682/auth?state=abc"])
        self.assertTrue(any("Configurando" in s for s in estados))
        self.assertIn("update", llamadas[0])
        self.assertIn("--result", llamadas[-1])
        self.assertIn("DRV123", [c[c.index("--result") + 1] for c in llamadas if "--result" in c])
        for cmd in llamadas:
            texto = " ".join(cmd)
            self.assertNotIn("TOK_SECRET_123", texto)
            self.assertNotIn("REF_SECRET_456", texto)
            self.assertNotIn(token_json, texto)
        self.assertEqual((cuenta.tipo, Path(cuenta.carpeta)), ("personal", self.casa / "OneDrive"))
        self.assertEqual([c.remoto for c in od.cuentas()], ["pandex-personal"])
        montar.assert_called_once()

    def test_token_nunca_viaja_en_argv_de_rclone(self):
        token_json = '{"access_token":"TOK_ULTRA_SECRET","refresh_token":"REF_ULTRA_SECRET"}'
        lineas = ["Paste --->\n", f"{token_json}\n", "<---End paste\n"]
        pasos = [
            {"State": "choose_type_done", "Option": {"Name": "config_type", "DefaultStr": "onedrive", "Type": "string"}, "Error": ""},
            {"State": "", "Option": None, "Error": ""},
        ]
        fake_run, llamadas = self._run_pasos(pasos, tipo="personal", drive_id="DRV999")
        comandos_popen = []
        base_auth = self._authorize_falso(0, lineas)

        class PopenSpy(base_auth):
            def __init__(self, comando, **kw):
                comandos_popen.append(list(comando))
                super().__init__(comando, **kw)

        with mock.patch.object(od, "disponible", return_value=True), \
                mock.patch.object(od.subprocess, "Popen", PopenSpy), \
                mock.patch.object(od.subprocess, "run", side_effect=fake_run), \
                mock.patch.object(od, "montar"), \
                mock.patch.object(od.Path, "home", return_value=self.casa):
            od.Conexion("Uni").ejecutar()
        for cmd in [*llamadas, *comandos_popen]:
            texto = " ".join(cmd)
            self.assertNotIn("TOK_ULTRA_SECRET", texto)
            self.assertNotIn("REF_ULTRA_SECRET", texto)
            self.assertNotIn(token_json, texto)

    def test_remoto_invalido_rechazado(self):
        for malo in ("-flag", "../escape", "con espacio", "a/b"):
            cuenta = od.Cuenta(remoto=malo, nombre="Malo", tipo="personal", carpeta=str(self.casa / "Malo"))
            with mock.patch.object(od, "disponible", return_value=True), \
                    mock.patch.object(od, "montada", return_value=False), \
                    self.assertRaises(od.ErrorOneDrive):
                od.montar(cuenta)
            with mock.patch.object(od.subprocess, "run") as run_mock:
                od._borrar_remoto(malo)
                run_mock.assert_not_called()

    def test_si_falla_no_deja_nada_a_medias(self):
        with mock.patch.object(od, "disponible", return_value=True), \
                mock.patch.object(od.subprocess, "Popen", self._authorize_falso(1, ["error\n"])), \
                mock.patch.object(od, "_borrar_remoto") as borrar, self.assertRaises(od.ErrorOneDrive):
            od.Conexion("UTEC").ejecutar()
        borrar.assert_called_once_with("pandex-utec")
        self.assertEqual(od.cuentas(), [])

    def test_no_entra_en_bucle_si_rclone_devuelve_error_en_config_create(self):
        token_json = '{"access_token":"TOK_SECRET_123","refresh_token":"REF_SECRET_456"}'
        lineas = ["Paste --->\n", f"{token_json}\n", "<---End paste\n"]
        pasos = [
            {"State": "choose_type_done", "Option": {"Name": "config_type", "DefaultStr": "onedrive", "Type": "string"}, "Error": ""},
            {"State": "choose_type", "Option": None, "Error": "Failed to query available drives: HTTP error 401"},
        ]
        fake_run, llamadas = self._run_pasos(pasos, escribir_conf=False)
        with mock.patch.object(od, "disponible", return_value=True), \
                mock.patch.object(od.subprocess, "Popen", self._authorize_falso(0, lineas)), \
                mock.patch.object(od.subprocess, "run", side_effect=fake_run), \
                mock.patch.object(od, "_borrar_remoto") as borrar, \
                self.assertRaises(od.ErrorOneDrive):
            od.Conexion("Personal").ejecutar()
        # Solo la llamada inicial + 1 --continue; aborta al recibir Error en JSON sin repetir bucle
        self.assertEqual(len(llamadas), 2)
        borrar.assert_called_once_with("pandex-personal")

    def test_puerto_53682_ocupado_da_aviso_claro(self):
        lineas = ["Fatal error: bind: address already in use 127.0.0.1:53682\n"]
        with mock.patch.object(od, "disponible", return_value=True), \
                mock.patch.object(od.subprocess, "Popen", self._authorize_falso(1, lineas)), \
                mock.patch.object(od, "_borrar_remoto"), \
                self.assertRaises(od.ErrorOneDrive) as ctx:
            od.Conexion("Personal").ejecutar()
        self.assertIn("53682", str(ctx.exception))

    def test_token_no_se_registra_en_logs_si_falla(self):
        from pandex import log as mod_log

        token_line = '{"access_token":"SECRETO_ACCESS_999","refresh_token":"SECRETO_REFRESH_888"}'
        lineas = [token_line + "\n", "Fatal error: boom\n"]
        with mock.patch.object(od, "disponible", return_value=True), \
                mock.patch.object(od.subprocess, "Popen", self._authorize_falso(1, lineas)), \
                mock.patch.object(od, "_borrar_remoto"), \
                self.assertLogs("pandex.onedrive", level="ERROR") as logs:
            with self.assertRaises(od.ErrorOneDrive):
                od.Conexion("Personal").ejecutar()
        limpio = mod_log.limpiar("\n".join(logs.output))
        self.assertNotIn("SECRETO_ACCESS_999", limpio)
        self.assertNotIn("SECRETO_REFRESH_888", limpio)

    def test_conecta_google_drive_nuevo_en_linux(self):
        token_json = '{"access_token":"GDRIVE_TOK","refresh_token":"GDRIVE_REF"}'
        lineas = [
            "NOTICE: If your browser doesn't open automatically go to the following link: "
            "http://127.0.0.1:53682/auth?state=gd1\n",
            "Paste the following into your remote machine --->\n",
            f"{token_json}\n",
            "<---End paste\n",
        ]
        pasos = [
            {"State": "*oauth-authorize,teamdrive,,", "Option": {"Name": "config_token", "Type": "string"}, "Error": ""},
            {
                "State": "teamdrive_ok",
                "Option": {"Name": "config_change_team_drive", "DefaultStr": "false", "Type": "bool"},
                "Error": "",
            },
            {"State": "", "Option": None, "Error": ""},
        ]
        conf = self.tmp / "rclone.conf"
        llamadas = []

        def fake_run(comando, **_k):
            import json

            llamadas.append(list(comando))
            idx = len(llamadas) - 1
            resp = pasos[min(idx, len(pasos) - 1)]
            if resp.get("State") == "":
                remoto = comando[comando.index("create") + 1]
                conf.write_text(f"[{remoto}]\ntype = drive\nscope = drive\ntoken = {token_json}\n", encoding="utf-8")
            return subprocess.CompletedProcess(comando, 0, f"{json.dumps(resp)}\n", "")

        comandos_popen = []
        base_auth = self._authorize_falso(0, lineas)

        class PopenSpy(base_auth):
            def __init__(self, comando, **kw):
                comandos_popen.append(list(comando))
                super().__init__(comando, **kw)

        with mock.patch.object(od, "disponible", return_value=True), \
                mock.patch.object(od.subprocess, "Popen", PopenSpy), \
                mock.patch.object(od.subprocess, "run", side_effect=fake_run), \
                mock.patch.object(od, "montar") as montar, \
                mock.patch.object(od.Path, "home", return_value=self.casa):
            cuenta = od.Conexion("Drive UTEC", servicio="drive").ejecutar()
        self.assertIn("authorize", comandos_popen[0])
        self.assertIn("drive", comandos_popen[0])
        self.assertEqual(llamadas, [], "Drive no debe pasar el token por subprocesos")
        conf_texto = (self.tmp / "rclone.conf").read_text(encoding="utf-8")
        self.assertIn("GDRIVE_TOK", conf_texto)
        self.assertEqual(cuenta.servicio, "drive")
        self.assertEqual(cuenta.tipo, "google_drive")
        self.assertEqual(Path(cuenta.carpeta), self.casa / "Google Drive")
        self.assertEqual([c.remoto for c in od.cuentas()], ["pandex-drive-utec"])
        montar.assert_called_once()

    def test_sin_rclone_dice_como_instalarlo(self):
        from pandex import linux_distro

        for familia, esperado in (
            ("debian", "sudo apt install rclone fuse3"),
            ("fedora", "sudo dnf install rclone fuse3"),
            ("arch", "sudo pacman -S --needed rclone fuse3"),
            ("otra", "rclone"),
        ):
            with self.subTest(familia=familia), \
                    mock.patch.object(linux_distro, "detectar", return_value=linux_distro.InfoDistro(familia, "Linux")), \
                    mock.patch.object(od, "disponible", return_value=False), \
                    self.assertRaises(od.ErrorOneDrive) as error:
                od.Conexion("UTEC").ejecutar()
            self.assertIn(esperado, str(error.exception))
            if familia == "otra":
                self.assertNotIn("apt install", str(error.exception))


class RemotosDeUsuario(ConDatosTemporales):
    """NUB-01..NUB-04: reutilizar cuentas activas de rclone en Linux sin duplicarlas."""

    def _escribir_conf_usuario(self):
        user_conf = self.tmp / "usuario" / "rclone.conf"
        user_conf.parent.mkdir(parents=True)
        user_conf.write_text(
            "[onedrive-personal]\n"
            "type = onedrive\n"
            "token = {\"access_token\":\"secret1\"}\n"
            "drive_id = DRV99\n"
            "drive_type = personal\n\n"
            "[mi-drive]\n"
            "type = drive\n"
            "scope = drive\n"
            "token = {\"access_token\":\"secret2\"}\n\n"
            "[sin-token]\n"
            "type = onedrive\n\n"
            "[s3-otro]\n"
            "type = s3\n"
            "provider = AWS\n",
            encoding="utf-8",
        )
        return user_conf

    def test_detecta_onedrive_y_google_drive_activos_sin_tocar_rclone_del_usuario(self):
        user_conf = self._escribir_conf_usuario()
        antes = user_conf.read_bytes()
        detectadas = od.remotos_rclone_usuario(user_conf)
        self.assertEqual([(r.remoto, r.servicio, r.tipo) for r in detectadas], [
            ("onedrive-personal", "onedrive", "personal"),
            ("mi-drive", "drive", "google_drive"),
        ])
        self.assertEqual(user_conf.read_bytes(), antes)

    def test_detecta_carpeta_existente_por_nombre_y_por_desktop_sin_inventar_google_drive(self):
        user_conf = self._escribir_conf_usuario()
        (self.casa / "mi-drive").mkdir()
        (self.casa / "OneDrive").mkdir()
        autostart = self.tmp / "xdg_cfg" / "autostart"
        autostart.mkdir(parents=True)
        (autostart / "OneDrive Virtual.desktop").write_text(
            "[Desktop Entry]\nExec=rclone mount onedrive-personal: %h/OneDrive --vfs-cache-mode full\n",
            encoding="utf-8",
        )
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.tmp / "xdg_cfg")}):
            detectadas = od.remotos_rclone_usuario(user_conf, casa=self.casa)
        por_nombre = {r.remoto: r for r in detectadas}
        self.assertEqual(Path(por_nombre["onedrive-personal"].carpeta_sugerida), self.casa / "OneDrive")
        self.assertEqual(Path(por_nombre["mi-drive"].carpeta_sugerida), self.casa / "mi-drive")
        self.assertNotIn("Google Drive", por_nombre["mi-drive"].carpeta_sugerida)

    def test_usar_remoto_usuario_no_monta_al_vincular_ni_en_montar_todas(self):
        user_conf = self._escribir_conf_usuario()
        (self.casa / "mi-drive").mkdir()
        (self.casa / "OneDrive").mkdir()
        detectadas = od.remotos_rclone_usuario(user_conf, casa=self.casa)
        propia = od.Cuenta("pandex-utec", "UTEC", "business", str(self.casa / "OneDrive - UTEC"), origen="pandex")
        od._guardar([propia])
        with mock.patch.object(od, "montar") as montar:
            c_od = od.usar_remoto_usuario(detectadas[0], casa=self.casa)
            c_od_dup = od.usar_remoto_usuario(detectadas[0], casa=self.casa)
            c_gd = od.usar_remoto_usuario(detectadas[1], casa=self.casa)
            montar.assert_not_called()
            od.montar_todas()
        montar.assert_called_once_with(propia)
        self.assertEqual(c_od.remoto, c_od_dup.remoto)
        self.assertEqual(Path(c_gd.carpeta), self.casa / "mi-drive")
        self.assertFalse((self.tmp / "rclone.conf").exists())

    def test_asegurar_monta_bajo_demanda_cuenta_vinculada_o_carpeta_rclone_existente(self):
        user_conf = self._escribir_conf_usuario()
        carpeta_gd = self.casa / "mi-drive"
        carpeta_gd.mkdir()
        # 1. Aun sin estar vinculada en onedrive.json, si detecta ~/mi-drive la monta bajo demanda
        rem_gd = od.RemotoUsuario(
            remoto="mi-drive",
            servicio="drive",
            tipo="google_drive",
            config_rclone=str(user_conf),
            carpeta_sugerida=str(carpeta_gd),
        )
        with mock.patch.object(od, "disponible", return_value=True), \
                mock.patch.object(od, "remotos_rclone_usuario", return_value=[rem_gd]), \
                mock.patch.object(od, "montar") as montar:
            self.assertIsNone(od.asegurar(carpeta_gd / "Ciclo_1"))
        montar.assert_called_once()
        self.assertEqual(montar.call_args.args[0].remoto, "mi-drive")
        self.assertEqual(Path(montar.call_args.args[0].carpeta), carpeta_gd)

        # 2. Y si está vinculada en onedrive.json, también la monta bajo demanda
        with mock.patch.object(od, "montar"):
            vinculada = od.usar_remoto_usuario(rem_gd, casa=self.casa)
        with mock.patch.object(od, "montar") as montar_v:
            self.assertIsNone(od.asegurar(carpeta_gd / "Cursos"))
        montar_v.assert_called_once_with(vinculada)

    def test_cambiar_carpeta_actualiza_ruta(self):
        user_conf = self._escribir_conf_usuario()
        detectadas = od.remotos_rclone_usuario(user_conf, casa=self.casa)
        cuenta = od.usar_remoto_usuario(detectadas[1], casa=self.casa)
        nueva = self.casa / "MiDrivePersonal"
        nueva.mkdir()
        with mock.patch.object(od, "desmontar") as desm:
            actualizada = od.cambiar_carpeta(cuenta, nueva)
        desm.assert_called_once()
        self.assertEqual(Path(actualizada.carpeta), nueva)
        self.assertEqual(Path(od.cuentas()[0].carpeta), nueva)

    def test_reutiliza_carpeta_ya_montada_en_proc_mounts(self):
        user_conf = self._escribir_conf_usuario()
        ya_montado = self.casa / "MiOneDrive"
        ya_montado.mkdir()
        with mock.patch.object(od, "_montajes_rclone", return_value={"onedrive-personal": ya_montado}):
            detectadas = od.remotos_rclone_usuario(user_conf, casa=self.casa)
            self.assertEqual(detectadas[0].carpeta_montada, str(ya_montado))
            cuenta = od.usar_remoto_usuario(detectadas[0], casa=self.casa)
        self.assertEqual(Path(cuenta.carpeta), ya_montado)

    def test_montar_cuenta_usuario_usa_su_rclone_conf(self):
        user_conf = self._escribir_conf_usuario()
        cuenta = od.Cuenta(
            remoto="mi-drive",
            nombre="mi-drive",
            tipo="google_drive",
            carpeta=str(self.casa / "Google Drive"),
            origen="usuario",
            servicio="drive",
            config_rclone=str(user_conf),
        )
        comandos = []

        def fake_run(cmd, **_k):
            comandos.append(list(cmd))
            return subprocess.CompletedProcess(cmd, 0, "", "")

        with mock.patch.object(od, "disponible", return_value=True), \
                mock.patch.object(od, "montada", side_effect=[False, True]), \
                mock.patch.object(od.subprocess, "run", side_effect=fake_run):
            od.montar(cuenta)
        self.assertEqual(len(comandos), 1)
        idx = comandos[0].index("--config")
        self.assertEqual(Path(comandos[0][idx + 1]), user_conf)
        self.assertIn("mi-drive:", comandos[0])

    def test_quitar_cuenta_usuario_nunca_borra_su_perfil_rclone(self):
        user_conf = self._escribir_conf_usuario()
        antes = user_conf.read_bytes()
        detectadas = od.remotos_rclone_usuario(user_conf)
        with mock.patch.object(od, "montar"):
            cuenta = od.usar_remoto_usuario(detectadas[0], casa=self.casa)
        with mock.patch.object(od, "desmontar"), mock.patch.object(od, "_borrar_remoto") as borrar:
            od.quitar(cuenta)
        borrar.assert_not_called()
        self.assertEqual(od.cuentas(), [])
        self.assertEqual(user_conf.read_bytes(), antes)

    def test_windows_desactiva_todo_rclone(self):
        user_conf = self._escribir_conf_usuario()
        with mock.patch.object(od, "WINDOWS", True):
            self.assertFalse(od.disponible())
            self.assertEqual(od.remotos_rclone_usuario(user_conf), [])
            self.assertEqual(od.montar_todas(), [])
            self.assertIsNone(od.asegurar(self.casa / "OneDrive" / "Cursos"))


@unittest.skipUnless(not od.WINDOWS and shutil.which("rclone") and shutil.which("fusermount3") and os.path.exists("/dev/fuse"),
                     "hace falta rclone y FUSE")
class MontajeReal(ConDatosTemporales):
    """Con una «nube» que en realidad es otra carpeta: monta, escribe, sube y desmonta."""

    def test_escribir_en_la_carpeta_lo_sube_a_la_nube(self):
        nube = self.tmp / "nube"
        (nube / "Cursos").mkdir(parents=True)
        (self.tmp / "rclone.conf").write_text(f"[pandex-prueba]\ntype = alias\nremote = {nube}\n")
        cuenta = od.Cuenta("pandex-prueba", "Prueba", "business", str(self.casa / "OneDrive - Prueba"))
        od._guardar([cuenta])
        try:
            self.assertIsNone(od.asegurar(cuenta.ruta / "Cursos"))
        except subprocess.SubprocessError as exc:
            self.skipTest(f"no se pudo montar aquí: {exc}")
        if not od.montada(cuenta):
            self.skipTest("FUSE no disponible en este entorno")
        try:
            (cuenta.ruta / "Cursos" / "nuevo.md").write_text("# hola")
            limite = time.monotonic() + 20
            while not (nube / "Cursos" / "nuevo.md").exists() and time.monotonic() < limite:
                time.sleep(0.5)
            self.assertTrue((nube / "Cursos" / "nuevo.md").exists())
        finally:
            od.desmontar(cuenta)
        self.assertFalse(od.montada(cuenta))


if __name__ == "__main__":
    unittest.main()


import tests.test_canvas_sincronizar as _sincronizar  # noqa: E402  (módulo: no repite sus pruebas aquí)


@unittest.skipUnless(not od.WINDOWS and shutil.which("rclone") and shutil.which("fusermount3") and os.path.exists("/dev/fuse"),
                     "hace falta rclone y FUSE")
class SincronizarDentroDeOneDrive(_sincronizar.ConfiguracionClasica):
    """Las mismas pruebas de «Sincronizar Canvas», con la carpeta de cursos dentro de un
    OneDrive montado: tiene que reconocer las carpetas y la estructura que ya había, igual
    que en una carpeta local."""

    def setUp(self):
        super().setUp()  # arma Ciclo/Calculo/Sem 6/Material de clase… en una carpeta local
        nube = self.tmp / "nube"
        nube.mkdir()
        shutil.move(str(self.ciclo), str(nube / "Ciclo"))  # …y lo sube «a la nube»
        datos = self.tmp / "datos-od"
        datos.mkdir()
        for nombre, valor in (("CONF", datos / "rclone.conf"), ("CUENTAS", datos / "cuentas.json"),
                              ("DATOS", datos)):
            parche = mock.patch.object(od, nombre, valor)
            parche.start()
            self.addCleanup(parche.stop)
        (datos / "rclone.conf").write_text(f"[pandex-prueba]\ntype = alias\nremote = {nube}\n")
        self.cuenta = od.Cuenta("pandex-prueba", "Prueba", "business", str(self.tmp / "casa" / "OneDrive - Prueba"))
        od._guardar([self.cuenta])
        try:
            od.montar(self.cuenta)
        except od.ErrorOneDrive as exc:
            self.skipTest(f"no se pudo montar: {exc}")
        self.ciclo = self.cuenta.ruta / "Ciclo"
        self.params["destino"] = str(self.ciclo)

    def tearDown(self):
        od.desmontar(self.cuenta)  # antes de borrar la carpeta temporal
        super().tearDown()

    def test_lo_que_ya_estaba_en_onedrive_se_reconoce(self):
        r, _ = self.sincronizar(self.params)
        # «Clase 6.pdf» ya estaba en Calculo/Sem 6/Material de clase: no se vuelve a bajar
        self.assertTrue(any(linea.startswith("ya lo tenías") and "Clase 6.pdf" in linea
                            for linea in r["detalle"]), r["detalle"])
        clase = list((self.ciclo / "Calculo" / "Sem 6" / "Material de clase").iterdir())
        self.assertEqual(sum(1 for f in clase if f.name.startswith("Clase 6")), 1)
        # la carpeta «Laboratorio» que ya existía se usa, en vez de crear «Lab»
        self.assertTrue((self.ciclo / "Programacion_I" / "Sem 6" / "Laboratorio").is_dir())
        self.assertFalse((self.ciclo / "Programacion_I" / "Sem 6" / "Lab").exists())
