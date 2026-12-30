"""OneDrive en Linux: tu OneDrive como una carpeta más, con rclone.

Microsoft no tiene app de OneDrive para Linux. Pandex usa ``rclone`` para *montar* cada
cuenta en una carpeta de tu casa, igual que en Windows:

- cuenta personal → ``~/OneDrive``
- cuenta de la universidad (u otra) → ``~/OneDrive - <nombre>``

Así todo lo demás (bajar de Canvas, ordenar, convertir a Markdown) funciona igual, directo
en tu OneDrive. Lo que escribe Pandex se sube en segundo plano.

Pandex usa su propio archivo de rclone (``rclone.conf`` en su carpeta de datos), así que no
toca otras configuraciones de rclone que tengas. Tu contraseña la escribes tú en la página de
Microsoft: Pandex nunca la ve.

En Windows no hace falta nada de esto: la app de OneDrive ya crea esas carpetas.
"""

import configparser
import json
import os
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

from . import linux_distro
from .log import get_logger, ocultar
from .rutas import DATOS, WINDOWS, carpeta_privada, privado

log = get_logger("pandex.onedrive")

CONF = DATOS / "rclone.conf"
CUENTAS = DATOS / "onedrive.json"
ENLACE = re.compile(r"https?://127\.0\.0\.1:\d+/auth\S*")


def comando_instalar():
    """Comando para instalar ``rclone`` y ``fuse3`` según la familia de Linux (P2: sin sudo)."""
    return linux_distro.comando_instalar("rclone")


INSTALAR = comando_instalar()
SERVICIOS = {"onedrive": "OneDrive", "drive": "Google Drive"}
_SCOPE_DRIVE_B64 = "eyJzY29wZSI6ImRyaXZlIn0"  # {"scope":"drive"}
_REMOTO_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_MAX_LOG_RCLONE = 5 * 1024 * 1024


def _validar_remoto(remoto):
    texto = str(remoto or "")
    if not _REMOTO_RE.fullmatch(texto) or ".." in texto:
        raise ErrorOneDrive("Nombre de cuenta de rclone no válido.")
    return texto


@dataclass
class Cuenta:
    remoto: str  # nombre de la cuenta dentro de rclone.conf
    nombre: str  # lo que ves: «UTEC», «Personal»…
    tipo: str  # "personal", "business" o "google_drive"
    carpeta: str
    origen: str = "pandex"  # "pandex" o "usuario"
    servicio: str = "onedrive"  # "onedrive" o "drive"
    config_rclone: str = ""

    @property
    def ruta(self):
        return Path(self.carpeta)


@dataclass
class RemotoUsuario:
    """Cuenta activa ya configurada en el ``rclone`` del usuario (solo lectura)."""

    remoto: str
    servicio: str  # "onedrive" o "drive"
    tipo: str
    config_rclone: str
    carpeta_montada: str = ""
    carpeta_sugerida: str = ""


class ErrorOneDrive(Exception):
    """Un problema que se le puede decir al usuario tal cual."""


# ---------- disponibilidad ----------

def rclone():
    return shutil.which("rclone")


def disponible():
    """Solo fuera de Windows (Linux/macOS) y con rclone instalado."""
    return not WINDOWS and rclone() is not None


def _rclone(*args, config=None):
    return [rclone() or "rclone", "--config", str(config or CONF), *args]


def _rclone_para(cuenta, *args):
    if cuenta.origen == "usuario":
        ruta = Path(cuenta.config_rclone) if cuenta.config_rclone else conf_usuario()
        if not ruta or not ruta.is_file():
            raise ErrorOneDrive("No encontré tu archivo de configuración de rclone (~/.config/rclone/rclone.conf).")
        return _rclone(*args, config=ruta)
    return _rclone(*args, config=CONF)


def conf_usuario(casa=None):
    """Ruta al ``rclone.conf`` que ya usa el usuario en Linux, o None si no existe."""
    if WINDOWS:
        return None
    base = Path(casa or Path.home())
    xdg = os.environ.get("XDG_CONFIG_HOME")
    candidatos = []
    if os.environ.get("RCLONE_CONFIG"):
        candidatos.append(Path(os.environ["RCLONE_CONFIG"]).expanduser())
    candidatos.append((Path(xdg).expanduser() if xdg else base / ".config") / "rclone" / "rclone.conf")
    candidatos.append(base / ".rclone.conf")
    try:
        propia = CONF.resolve()
    except OSError:
        propia = CONF
    for ruta in candidatos:
        try:
            if ruta.is_file() and ruta.resolve() != propia:
                return ruta
        except OSError:
            continue
    return None


def _decodificar_octales(texto):
    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), texto)


def _montajes_rclone():
    """Mapa ``{remoto: Path(carpeta)}`` con los montajes ``fuse.rclone`` activos en Linux."""
    if WINDOWS:
        return {}
    try:
        lineas = Path("/proc/mounts").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return {}
    salida = {}
    for linea in lineas:
        partes = linea.split()
        if len(partes) < 3 or partes[2] != "fuse.rclone":
            continue
        fuente = _decodificar_octales(partes[0])
        if ":" not in fuente:
            continue
        remoto = fuente.split(":", 1)[0]
        if remoto and remoto not in salida:
            salida[remoto] = Path(_decodificar_octales(partes[1]))
    return salida


_RE_RCLONE_MOUNT = re.compile(
    r"\brclone\b[^\n]*?\bmount\s+[\"']?([A-Za-z0-9_.-]+):[^\s\"']*[\"']?\s+(\"[^\"]+\"|'[^']+'|\S+)"
)


def _expandir_ruta_mount(cruda, base):
    texto = cruda.strip().strip("\"'")
    for prefijo in ("%h", "${HOME}", "$HOME", "~"):
        if texto == prefijo:
            return base
        if texto.startswith(f"{prefijo}/"):
            return base / texto[len(prefijo) + 1 :]
    ruta = Path(texto)
    return ruta if ruta.is_absolute() else None


def _carpetas_configuradas_usuario(casa=None):
    """Busca carpetas ya configuradas en lanzadores ``.desktop`` o unidades systemd del usuario."""
    if WINDOWS:
        return {}
    base = Path(casa or Path.home())
    xdg_cfg = os.environ.get("XDG_CONFIG_HOME")
    xdg_data = os.environ.get("XDG_DATA_HOME")
    cfg_dir = Path(xdg_cfg).expanduser() if xdg_cfg else base / ".config"
    data_dir = Path(xdg_data).expanduser() if xdg_data else base / ".local" / "share"
    carpetas = (
        (cfg_dir / "autostart", "*.desktop"),
        (data_dir / "applications", "*.desktop"),
        (cfg_dir / "systemd" / "user", "*.service"),
    )
    salida = {}
    for directorio, patron in carpetas:
        if not directorio.is_dir():
            continue
        for archivo in sorted(directorio.glob(patron)):
            try:
                contenido = archivo.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for m in _RE_RCLONE_MOUNT.finditer(contenido):
                remoto, destino = m.group(1), _expandir_ruta_mount(m.group(2), base)
                if remoto and destino is not None and remoto not in salida:
                    salida[remoto] = destino
    return salida


def _carpeta_existente_para_remoto(remoto, servicio, tipo, casa=None, montajes=None, configuradas=None):
    """Detecta la carpeta real del usuario para ``remoto`` sin inventar rutas ajenas."""
    base = Path(casa or Path.home())
    if montajes and remoto in montajes:
        return Path(montajes[remoto])
    if configuradas and remoto in configuradas:
        return Path(configuradas[remoto])
    directa = base / remoto
    if directa.is_dir():
        return directa
    try:
        for hijo in sorted(base.iterdir()):
            if hijo.is_dir() and hijo.name.lower() == remoto.lower():
                return hijo
    except OSError:
        pass
    if servicio == "onedrive":
        if (base / "OneDrive").is_dir() and (tipo == "personal" or "onedrive" in remoto.lower()):
            return base / "OneDrive"
        nombre_od = base / f"OneDrive - {remoto}"
        if nombre_od.is_dir():
            return nombre_od
    limpio = _limpiar_nombre(remoto) or remoto
    return base / limpio


def remotos_rclone_usuario(config_ruta=None, montajes=None, casa=None):
    """Lista los remotos activos de OneDrive y Google Drive en el ``rclone`` del usuario."""
    if WINDOWS:
        return []
    ruta = Path(config_ruta) if config_ruta else conf_usuario(casa)
    if not ruta or not ruta.is_file():
        return []
    conf = configparser.ConfigParser(interpolation=None)
    try:
        conf.read(ruta, encoding="utf-8")
    except (configparser.Error, OSError):
        return []
    activos = _montajes_rclone() if montajes is None else montajes
    configuradas = _carpetas_configuradas_usuario(casa)
    salida = []
    for remoto in conf.sections():
        servicio = conf.get(remoto, "type", fallback="").strip().lower()
        if servicio not in SERVICIOS:
            continue
        tiene_cred = bool(
            conf.get(remoto, "token", fallback="").strip()
            or conf.get(remoto, "service_account_file", fallback="").strip()
        )
        if not tiene_cred:
            continue
        if servicio == "onedrive":
            tipo = conf.get(remoto, "drive_type", fallback="personal").strip() or "personal"
        else:
            tipo = "google_drive"
        montado = activos.get(remoto)
        sugerida = _carpeta_existente_para_remoto(
            remoto, servicio, tipo, casa=casa, montajes=activos, configuradas=configuradas
        )
        salida.append(RemotoUsuario(
            remoto=remoto,
            servicio=servicio,
            tipo=tipo,
            config_rclone=str(ruta),
            carpeta_montada=str(montado) if montado else "",
            carpeta_sugerida=str(sugerida),
        ))
    return salida


# ---------- cuentas guardadas ----------

def cuentas():
    try:
        datos = json.loads(CUENTAS.read_text(encoding="utf-8"))
        campos = Cuenta.__dataclass_fields__
        return [Cuenta(**{k: v for k, v in c.items() if k in campos}) for c in datos if isinstance(c, dict)]
    except (OSError, ValueError, TypeError):
        return []


def _guardar(lista):
    carpeta_privada(CUENTAS.parent)
    temporal = CUENTAS.with_suffix(".tmp")
    fd = os.open(temporal, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump([asdict(c) for c in lista], fh, ensure_ascii=False, indent=2)
    except BaseException:
        temporal.unlink(missing_ok=True)
        raise
    temporal.replace(CUENTAS)
    privado(CUENTAS)


def _slug(nombre):
    base = re.sub(r"[^a-z0-9]+", "-", nombre.casefold()).strip("-") or "cuenta"
    usados = {c.remoto for c in cuentas()}
    remoto, n = f"pandex-{base}", 2
    while remoto in usados:
        remoto, n = f"pandex-{base}-{n}", n + 1
    return remoto


def _limpiar_nombre(nombre):
    """Sirve como nombre de carpeta: sin barras ni espacios de más."""
    nombre = re.sub(r"[/\\:*?\"<>|]+", " ", str(nombre or "")).strip()
    return re.sub(r"\s+", " ", nombre)[:40]


def carpeta_para(nombre, tipo, casa=None, servicio="onedrive"):
    """``~/OneDrive`` para la primera cuenta personal; ``~/OneDrive - <nombre>`` o ``~/Google Drive``.

    Usa los nombres estándar para que el resto de Pandex (y tú) las reconozca igual.
    """
    casa = Path(casa or Path.home())
    ocupadas = {c.ruta for c in cuentas()}
    if servicio == "drive":
        if casa / "Google Drive" not in ocupadas:
            return casa / "Google Drive"
        return casa / f"Google Drive - {_limpiar_nombre(nombre) or 'Cuenta'}"
    if tipo == "personal" and casa / "OneDrive" not in ocupadas:
        return casa / "OneDrive"
    return casa / f"OneDrive - {_limpiar_nombre(nombre) or 'Cuenta'}"


def usar_remoto_usuario(remoto_u, nombre=None, carpeta=None, casa=None, montar_ya=False):
    """Vincula en Pandex una cuenta ya activa del ``rclone`` del usuario sin duplicarla ni montarla de golpe."""
    if WINDOWS:
        raise ErrorOneDrive("En Windows puedes usar OneDrive o Google Drive directo como carpeta.")
    existente = next((c for c in cuentas() if c.origen == "usuario" and c.remoto == remoto_u.remoto), None)
    if existente is not None:
        if montar_ya and not montada(existente):
            montar(existente)
        return existente
    visible = _limpiar_nombre(nombre or remoto_u.remoto) or remoto_u.remoto
    destino = (
        Path(carpeta)
        if carpeta
        else (
            Path(remoto_u.carpeta_montada)
            if remoto_u.carpeta_montada
            else (
                Path(remoto_u.carpeta_sugerida)
                if remoto_u.carpeta_sugerida
                else _carpeta_existente_para_remoto(remoto_u.remoto, remoto_u.servicio, remoto_u.tipo, casa=casa)
            )
        )
    )
    cuenta = Cuenta(
        remoto=remoto_u.remoto,
        nombre=visible,
        tipo=remoto_u.tipo,
        carpeta=str(destino),
        origen="usuario",
        servicio=remoto_u.servicio,
        config_rclone=remoto_u.config_rclone,
    )
    previas = cuentas()
    _guardar([*previas, cuenta])
    log.info("Cuenta rclone vinculada: %s (%s) en %s", visible, remoto_u.servicio, cuenta.carpeta)
    if montar_ya:
        try:
            montar(cuenta)
        except Exception:
            _guardar(previas)
            raise
    return cuenta


def cambiar_carpeta(cuenta, nueva_carpeta):
    """Actualiza la carpeta donde Pandex monta/usa una cuenta vinculada."""
    destino = str(Path(nueva_carpeta).expanduser())
    desmontar(cuenta)
    lista = cuentas()
    actualizada = None
    nueva_lista = []
    for c in lista:
        if c.remoto == cuenta.remoto and c.origen == cuenta.origen:
            actualizada = Cuenta(
                remoto=c.remoto,
                nombre=c.nombre,
                tipo=c.tipo,
                carpeta=destino,
                origen=c.origen,
                servicio=c.servicio,
                config_rclone=c.config_rclone,
            )
            nueva_lista.append(actualizada)
        else:
            nueva_lista.append(c)
    if actualizada is None:
        actualizada = Cuenta(
            remoto=cuenta.remoto,
            nombre=cuenta.nombre,
            tipo=cuenta.tipo,
            carpeta=destino,
            origen=cuenta.origen,
            servicio=cuenta.servicio,
            config_rclone=cuenta.config_rclone,
        )
        nueva_lista.append(actualizada)
    _guardar(nueva_lista)
    log.info("Carpeta actualizada para %s: %s", actualizada.nombre, destino)
    return actualizada


def _tipo(remoto):
    if not _REMOTO_RE.fullmatch(str(remoto or "")) or ".." in str(remoto or ""):
        return "personal"
    conf = configparser.ConfigParser(interpolation=None)
    try:
        conf.read(CONF, encoding="utf-8")
        return conf.get(remoto, "drive_type", fallback="personal")
    except configparser.Error:
        return "personal"


def _escribir_conf_remoto(remoto, campos):
    """Escribe ``[remoto]`` directo en ``CONF`` con permisos 0600 (sin pasar tokens por argv)."""
    _validar_remoto(remoto)
    carpeta_privada(CONF.parent)
    conf = configparser.ConfigParser(interpolation=None)
    try:
        if CONF.is_file():
            conf.read(CONF, encoding="utf-8")
    except (configparser.Error, OSError):
        pass
    conf[remoto] = {str(k): str(v) for k, v in campos.items()}
    temporal = CONF.with_name(CONF.name + ".tmp")
    fd = os.open(temporal, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            conf.write(fh)
    except BaseException:
        temporal.unlink(missing_ok=True)
        raise
    os.replace(temporal, CONF)
    privado(CONF)


# ---------- conectar ----------

_MAX_PASOS_RCLONE = 12


def _extraer_token(lineas):
    """Extrae el JSON de token OAuth emitido por ``rclone authorize``."""
    entre_marcas = False
    candidatos = []
    for raw in lineas:
        linea = raw.strip()
        if "--->" in linea:
            entre_marcas = True
            continue
        if "<---End paste" in linea:
            entre_marcas = False
            continue
        if not (linea.startswith("{") and linea.endswith("}")):
            continue
        try:
            datos = json.loads(linea)
        except ValueError:
            continue
        if isinstance(datos, dict) and datos.get("access_token"):
            if entre_marcas:
                return linea
            candidatos.append(linea)
    return candidatos[-1] if candidatos else ""


def _parsear_json_rclone(texto):
    """Lee la respuesta JSON de ``rclone config create --non-interactive``."""
    inicio, fin = texto.find("{"), texto.rfind("}")
    if inicio < 0 or fin <= inicio:
        raise ErrorOneDrive("OneDrive respondió un formato inesperado. Vuelve a intentarlo.")
    try:
        datos = json.loads(texto[inicio : fin + 1])
    except ValueError as exc:
        raise ErrorOneDrive("OneDrive respondió un formato inesperado. Vuelve a intentarlo.") from exc
    if not isinstance(datos, dict):
        raise ErrorOneDrive("OneDrive respondió un formato inesperado. Vuelve a intentarlo.")
    return datos


def _valor_opcion(opcion):
    """Elige el valor automático para avanzar el asistente JSON de rclone."""
    if not isinstance(opcion, dict):
        return ""
    nombre = str(opcion.get("Name") or "")
    ejemplos = [str(e.get("Value") or "") for e in (opcion.get("Examples") or []) if isinstance(e, dict)]
    primero = next((v for v in ejemplos if v), "")
    defecto = str(opcion.get("DefaultStr") or "")
    if nombre == "config_type":
        return "onedrive"
    if nombre == "config_driveid":
        return primero or defecto
    if nombre == "config_change_team_drive":
        return defecto or "false"
    if nombre == "config_driveok" or opcion.get("Type") == "bool":
        return defecto or "true"
    return defecto or primero


def _mensaje_error_rclone(texto):
    """Traduce errores frecuentes de rclone al iniciar sesión en OneDrive."""
    bajo = (texto or "").lower()
    if "address already in use" in bajo or "53682" in bajo and "bind" in bajo:
        return ("El puerto 53682 está ocupado (¿quedó otro inicio de sesión abierto?). "
                "Cierra esa ventana e inténtalo de nuevo.")
    if "admin" in bajo or "approval" in bajo or "need_admin_approval" in bajo or "consent" in bajo:
        return ("Microsoft pidió aprobación de un administrador: usa tu cuenta personal "
                "o solicita acceso a TI de tu universidad.")
    if "failed to query available drives" in bajo or "401" in bajo or "403" in bajo or "unauthorized" in bajo:
        return "Microsoft rechazó el permiso al consultar tu unidad de OneDrive. Vuelve a iniciar sesión."
    if "no drives found" in bajo:
        return "No encontré ninguna unidad de OneDrive en esa cuenta."
    return "No pude conectar tu OneDrive. El motivo exacto está en «Ver registro»."


def _sanitizar_salida(lineas):
    """Evita volcar tokens JSON al registro si ``rclone authorize`` falla tarde."""
    salida = []
    for linea in lineas:
        bajo = linea.lower()
        if any(clave in bajo for clave in ("access_token", "refresh_token", "client_secret")):
            salida.append("[token oculto]")
        else:
            salida.append(linea)
    return salida


class Conexion:
    """Inicia sesión en Microsoft o Google (en tu navegador) y monta la cuenta en Linux.

    ``ejecutar()`` corre en un hilo aparte: tarda lo que tardes en iniciar sesión.
    ``cancelar()`` se puede llamar desde la ventana mientras tanto.
    """

    def __init__(self, nombre, servicio="onedrive"):
        self.nombre = _limpiar_nombre(nombre)
        self.servicio = servicio if servicio in SERVICIOS else "onedrive"
        self.etiqueta = SERVICIOS[self.servicio]
        self.proceso = None
        self.cancelada = False

    def cancelar(self):
        self.cancelada = True
        if self.proceso is not None and self.proceso.poll() is None:
            self.proceso.kill()

    def _correr_paso(self, args):
        return subprocess.run(
            _rclone(*args),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )

    def _args_autorizar(self):
        if self.servicio == "drive":
            return ["authorize", "drive", _SCOPE_DRIVE_B64]
        return ["authorize", "onedrive"]

    def _args_crear_base(self, remoto):
        if self.servicio == "drive":
            return ["config", "create", remoto, "drive", "scope=drive"]
        return ["config", "create", remoto, "onedrive"]

    def _configurar_remoto_con_token(self, remoto, token_json):
        """Escribe el token directo en ``CONF`` (0600) y completa el alta sin exponer secretos en argv."""
        _validar_remoto(remoto)
        if self.servicio == "drive":
            _escribir_conf_remoto(remoto, {"type": "drive", "scope": "drive", "token": token_json})
            conf = configparser.ConfigParser(interpolation=None)
            conf.read(CONF, encoding="utf-8")
            ok = conf.has_section(remoto) and bool(conf.get(remoto, "token", fallback="").strip())
            if not ok:
                _borrar_remoto(remoto)
                raise ErrorOneDrive(f"{self.etiqueta} no devolvió tu unidad. Vuelve a intentarlo.")
            return

        _escribir_conf_remoto(remoto, {"type": "onedrive", "token": token_json})
        base = ["config", "update", remoto, "config_refresh_token=false"]
        r = self._correr_paso([*base, "--non-interactive"])
        datos = None
        for _ in range(_MAX_PASOS_RCLONE):
            if self.cancelada:
                _borrar_remoto(remoto)
                raise ErrorOneDrive(f"Cancelaste la conexión con {self.etiqueta}.")
            if r.returncode != 0 and not (r.stdout or "").strip():
                _borrar_remoto(remoto)
                log.error("rclone config update falló (%s): %s", r.returncode, (r.stderr or "").strip())
                raise ErrorOneDrive(_mensaje_error_rclone(r.stderr))
            datos = _parsear_json_rclone(r.stdout or "")
            if datos.get("Error"):
                _borrar_remoto(remoto)
                log.error("rclone config update devolvió error: %s", datos["Error"])
                raise ErrorOneDrive(_mensaje_error_rclone(datos["Error"]))
            estado = datos.get("State") or ""
            if not estado:
                break
            opcion = datos.get("Option") or {}
            if opcion.get("Name") == "config_token":
                _borrar_remoto(remoto)
                raise ErrorOneDrive("rclone volvió a pedir el permiso de acceso. Vuelve a intentarlo.")
            valor = _valor_opcion(opcion)
            r = self._correr_paso([
                *base, "--non-interactive", "--continue", "--state", estado, "--result", valor,
            ])
        else:
            _borrar_remoto(remoto)
            raise ErrorOneDrive(f"{self.etiqueta} no terminó de configurar tu cuenta. Vuelve a intentarlo.")

        conf = configparser.ConfigParser(interpolation=None)
        conf.read(CONF, encoding="utf-8")
        ok = conf.has_section(remoto) and bool(conf.get(remoto, "drive_id", fallback="").strip())
        if not ok:
            _borrar_remoto(remoto)
            raise ErrorOneDrive(f"{self.etiqueta} no devolvió tu unidad. Vuelve a intentarlo.")

    def ejecutar(self, al_enlace=None, al_estado=None):
        """Devuelve la ``Cuenta``. ``rclone authorize`` abre el navegador; ``al_enlace(url)``
        recibe el enlace y ``al_estado(texto)`` avisa cuando termina el login."""
        if WINDOWS:
            raise ErrorOneDrive("En Windows puedes usar OneDrive o Google Drive directo como carpeta.")
        if not self.nombre:
            raise ErrorOneDrive("Ponle un nombre a la cuenta, por ejemplo «UTEC» o «Personal».")
        if not disponible():
            raise ErrorOneDrive(f"Falta rclone. Instálalo con: {comando_instalar()}")
        remoto = _slug(self.nombre)
        carpeta_privada(CONF.parent)
        self.proceso = subprocess.Popen(
            _rclone(*self._args_autorizar()),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        salida = []
        with self.proceso:
            for linea in self.proceso.stdout:
                salida.append(linea.rstrip())
                enlace = ENLACE.search(linea)
                if enlace and al_enlace:
                    al_enlace(enlace.group(0))
        if self.cancelada:
            log.info("conexión %s cancelada por el usuario", self.etiqueta)
            _borrar_remoto(remoto)
            raise ErrorOneDrive(f"Cancelaste la conexión con {self.etiqueta}.")
        if self.proceso.returncode != 0:
            _borrar_remoto(remoto)
            log.error("rclone authorize falló:\n%s", "\n".join(_sanitizar_salida(salida)[-20:]))
            raise ErrorOneDrive(_mensaje_error_rclone("\n".join(salida[-20:])))

        token_json = _extraer_token(salida)
        if not token_json:
            _borrar_remoto(remoto)
            raise ErrorOneDrive(f"{self.etiqueta} no devolvió el permiso de acceso. Vuelve a intentarlo.")
        ocultar(token_json)
        try:
            datos_tok = json.loads(token_json)
            ocultar(datos_tok.get("access_token"), datos_tok.get("refresh_token"))
        except ValueError:
            pass
        if al_estado:
            al_estado(f"Sesión iniciada. Configurando tu {self.etiqueta} y abriendo la carpeta…")

        self._configurar_remoto_con_token(remoto, token_json)
        privado(CONF)  # PRI-06: el token queda solo para tu usuario
        tipo = "google_drive" if self.servicio == "drive" else _tipo(remoto)
        cuenta = Cuenta(
            remoto=remoto,
            nombre=self.nombre,
            tipo=tipo,
            carpeta=str(carpeta_para(self.nombre, tipo, servicio=self.servicio)),
            origen="pandex",
            servicio=self.servicio,
        )
        _guardar([*cuentas(), cuenta])
        log.info("%s conectado: %s (%s) en %s", self.etiqueta, self.nombre, tipo, cuenta.carpeta)
        montar(cuenta)
        return cuenta


def _borrar_remoto(remoto):
    texto = str(remoto or "")
    if not _REMOTO_RE.fullmatch(texto) or ".." in texto:
        return
    try:
        subprocess.run(_rclone("config", "delete", texto), capture_output=True, timeout=20, check=False)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        if CONF.is_file():
            conf = configparser.ConfigParser(interpolation=None)
            conf.read(CONF, encoding="utf-8")
            if conf.has_section(texto):
                conf.remove_section(texto)
                temporal = CONF.with_name(CONF.name + ".tmp")
                fd = os.open(temporal, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    conf.write(fh)
                os.replace(temporal, CONF)
                privado(CONF)
    except (configparser.Error, OSError):
        pass


def quitar(cuenta):
    """Desvincula la cuenta. Si viene de tu ``rclone``, nunca borra tu perfil ni tu nube."""
    desmontar(cuenta)
    if cuenta.origen != "usuario":
        _borrar_remoto(cuenta.remoto)
    _guardar([c for c in cuentas() if not (c.remoto == cuenta.remoto and c.origen == cuenta.origen)])
    try:
        cuenta.ruta.rmdir()  # solo si quedó vacía
    except OSError:
        pass
    log.info("%s desconectado: %s", SERVICIOS.get(cuenta.servicio, "OneDrive"), cuenta.nombre)


# ---------- montar ----------

def montada(cuenta):
    return os.path.ismount(cuenta.ruta)


def montar(cuenta):
    """Monta la cuenta en su carpeta en Linux. Si ya está montada, no hace nada."""
    if WINDOWS or montada(cuenta):
        return
    remoto = _validar_remoto(cuenta.remoto)
    if not disponible():
        raise ErrorOneDrive(f"Falta rclone. Instálalo con: {comando_instalar()}")
    etiqueta = SERVICIOS.get(cuenta.servicio, "OneDrive")
    carpeta = cuenta.ruta
    carpeta.mkdir(parents=True, exist_ok=True)
    if any(carpeta.iterdir()):
        raise ErrorOneDrive(f"La carpeta «{carpeta}» no está vacía, así que no monto ahí tu {etiqueta}. "
                            "Mueve lo que tiene a otro lado e inténtalo de nuevo.")
    carpeta_privada(DATOS)
    registro = DATOS / f"rclone-{remoto}.log"
    try:
        if registro.exists() and registro.stat().st_size > _MAX_LOG_RCLONE:
            registro.write_text("", encoding="utf-8")
        elif not registro.exists():
            fd = os.open(registro, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            os.close(fd)
        privado(registro)
    except OSError:
        pass
    comando = _rclone_para(
        cuenta, "mount", f"{remoto}:", str(carpeta),
        "--vfs-cache-mode", "full",  # se puede abrir, editar y mover como en un disco
        "--daemon", "--log-file", str(registro), "--log-level", "NOTICE",
    )
    try:
        # sin capturar la salida: el rclone que queda en segundo plano heredaría la tubería
        # y esto esperaría para siempre. Lo que diga queda en su archivo de registro.
        r = subprocess.run(comando, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=90, check=False)
    except subprocess.TimeoutExpired as exc:
        raise ErrorOneDrive(f"{etiqueta} tardó demasiado en responder. Revisa tu internet.") from exc
    if r.returncode != 0 or not montada(cuenta):
        try:
            detalle = registro.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-5:]
        except OSError:
            detalle = []
        log.error("rclone mount falló (%s): %s", r.returncode, detalle or "sin salida")
        texto = " ".join(detalle).lower()
        if "fusermount" in texto or "fuse" in texto:
            raise ErrorOneDrive(f"Falta FUSE para montar {etiqueta}. Instálalo con: {comando_instalar()}")
        if "token" in texto or "unauthorized" in texto or "invalid_grant" in texto:
            raise ErrorOneDrive(f"Tu sesión de {etiqueta} caducó: quita la cuenta y conéctala de nuevo.")
        raise ErrorOneDrive(f"No pude abrir tu {etiqueta}. El motivo exacto está en «Ver registro».")
    log.info("%s montado: %s en %s", etiqueta, cuenta.nombre, carpeta)


def desmontar(cuenta):
    if not montada(cuenta):
        return
    for comando in (["fusermount3", "-u"], ["fusermount", "-u"], ["umount"]):
        if shutil.which(comando[0]):
            subprocess.run([*comando, str(cuenta.ruta)], capture_output=True, timeout=30, check=False)
            if not montada(cuenta):
                return
    log.warning("no pude desmontar %s (¿hay un archivo abierto ahí?)", cuenta.ruta)


def montar_todas():
    """Al abrir Pandex monta cuentas creadas por Pandex; las de tu ``rclone`` quedan bajo demanda."""
    errores = []
    if WINDOWS:
        return errores
    for cuenta in cuentas():
        if cuenta.origen == "usuario":
            continue
        try:
            montar(cuenta)
        except (ErrorOneDrive, OSError) as exc:
            log.warning("OneDrive %s: %s", cuenta.nombre, exc)
            errores.append(f"{cuenta.nombre}: {exc}")
    return errores


def asegurar(ruta):
    """Antes de usar ``ruta``: si cae en una cuenta de ``rclone`` (vinculada o existente), la monta.

    Así no se monta al iniciar sesión ni queda corriendo si nadie usa esa carpeta; solo cuando una
    tarea la necesita. Devuelve un mensaje de error, o ``None`` si se puede seguir.
    """
    if WINDOWS or not ruta:
        return None
    ruta = Path(ruta)
    for cuenta in cuentas():
        if ruta == cuenta.ruta or cuenta.ruta in ruta.parents:
            try:
                montar(cuenta)
            except (ErrorOneDrive, OSError) as exc:
                etiqueta = SERVICIOS.get(cuenta.servicio, "OneDrive")
                return f"Tu {etiqueta} «{cuenta.nombre}» no está disponible: {exc}"
    if disponible():
        for rem in remotos_rclone_usuario():
            if not rem.carpeta_sugerida:
                continue
            destino = Path(rem.carpeta_sugerida)
            if ruta == destino or destino in ruta.parents:
                temporal = Cuenta(
                    remoto=rem.remoto,
                    nombre=rem.remoto,
                    tipo=rem.tipo,
                    carpeta=str(destino),
                    origen="usuario",
                    servicio=rem.servicio,
                    config_rclone=rem.config_rclone,
                )
                try:
                    montar(temporal)
                except (ErrorOneDrive, OSError) as exc:
                    etiqueta = SERVICIOS.get(rem.servicio, "OneDrive")
                    return f"Tu {etiqueta} «{rem.remoto}» no está disponible: {exc}"
                return None
    return None
