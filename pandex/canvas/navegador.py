"""Tu navegador (Firefox, Chrome o Edge) controlado con Selenium, en Windows y en Linux.

Pandex no descarga navegadores: usa el que ya tienes, con un perfil propio dentro de la
carpeta de datos (no toca tus pestañas, tu historial ni tus contraseñas). Lo único que
se descarga, la primera vez, es el «driver» que deja a Selenium manejarlo (3 a 15 MB). Va
a ``DATOS/navegadores`` y se borra al desinstalar.

Por defecto se usa **tu navegador predeterminado**, si es uno de los tres. Si no, el
primero que encuentre: Edge → Chrome → Firefox en Windows (Edge siempre está), y
Firefox → Chrome → Edge en Linux. Se puede elegir en Configuración → Tareas → Sincronizar
Canvas.

Imita las pocas piezas de Playwright que usa ``sesion.py`` (contexto, pestaña, pedidos y
cookies), así el inicio de sesión es el mismo con cualquier navegador.
"""

import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

from .. import linux_distro
from ..log import get_logger
from ..rutas import DATOS, NAVEGADORES, WINDOWS, carpeta_privada

log = get_logger("pandex.navegador")

TODOS = ("firefox", "chrome", "edge")
# Google rechaza el inicio de sesión («software de pruebas automatizadas está controlando…»)
# si Selenium controla Chrome o Edge. Ahí la persona entra en una ventana normal, sin control
# remoto, y Pandex solo comprueba después con el navegador sin ventana.
VENTANA_NORMAL = ("chrome", "edge")
NOMBRES = {"firefox": "Firefox", "chrome": "Google Chrome", "edge": "Microsoft Edge"}
ORDEN = ("edge", "chrome", "firefox") if WINDOWS else ("firefox", "chrome", "edge")

PERFILES = {
    "firefox": DATOS / "browser-profile-firefox",
    "chrome": DATOS / "browser-profile",  # el mismo que usaba Playwright: la sesión sigue
    "edge": DATOS / "browser-profile-edge",
}

def comando_instalar_linux(nombre):
    """Cómo instalar ``nombre`` en la familia de Linux actual (P2: sin sudo)."""
    if nombre == "firefox":
        return linux_distro.comando_instalar("firefox")
    return {
        "chrome": "descárgalo de google.com/chrome",
        "edge": "descárgalo de microsoft.com/edge",
    }.get(nombre, linux_distro.comando_instalar(nombre))


INSTALAR_LINUX = {
    "firefox": comando_instalar_linux("firefox"),
    "chrome": "descárgalo de google.com/chrome",
    "edge": "descárgalo de microsoft.com/edge",
}

_LINUX = {
    "firefox": ("firefox", "firefox-esr"),
    "chrome": ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"),
    "edge": ("microsoft-edge", "microsoft-edge-stable"),
}
_WINDOWS = {
    "firefox": (r"Mozilla Firefox\firefox.exe",),
    "chrome": (r"Google\Chrome\Application\chrome.exe",),
    "edge": (r"Microsoft\Edge\Application\msedge.exe",),
}


_SIN_VENTANA = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # Windows: sin consola que parpadee


class ErrorNavegador(Exception):
    """El navegador no abrió, o lo cerraste."""


class SinRed(ErrorNavegador):
    """No hay internet. La ventana para iniciar sesión no lo arregla: se dice enseguida."""


class SinInstalar(ErrorNavegador):
    """Falta el navegador, Selenium o su driver. Tampoco lo arregla la ventana."""


# ---------- cuál ----------


def ruta(nombre):
    """Dónde está instalado ``nombre`` (``firefox``, ``chrome`` o ``edge``), o None."""
    if WINDOWS:
        bases = [os.environ.get(v) for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
        for base in filter(None, bases):
            for relativa in _WINDOWS[nombre]:
                candidato = Path(base) / relativa
                if candidato.is_file():
                    return str(candidato)
        return None
    for programa in _LINUX[nombre]:
        encontrado = shutil.which(programa)
        if encontrado:
            return encontrado
    return None


def instalados():
    return [n for n in TODOS if ruta(n)]


def predeterminado():
    """Tu navegador predeterminado, si es Firefox, Chrome o Edge (si no, None). Solo lee."""
    try:
        if WINDOWS:
            import winreg

            clave = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, clave) as k:
                texto = winreg.QueryValueEx(k, "ProgId")[0]
        else:
            texto = subprocess.run(["xdg-settings", "get", "default-web-browser"], capture_output=True,
                                   text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    texto = texto.lower()
    if "firefox" in texto:
        return "firefox"
    if "msedge" in texto or "microsoft-edge" in texto:
        return "edge"
    if "chrome" in texto or "chromium" in texto:
        return "chrome"
    return None


USADO = DATOS / "navegador_usado"  # el último navegador con el que se consiguió entrar a Canvas


def recordar(nombre):
    """Anota con qué navegador se consiguió entrar, para seguir con él la próxima vez."""
    if nombre not in TODOS:
        return
    try:
        USADO.parent.mkdir(parents=True, exist_ok=True)
        USADO.write_text(nombre, encoding="utf-8")
    except OSError as exc:  # sin esto Pandex funciona igual
        log.warning("no pude anotar el navegador: %s", exc)


def recordado():
    """El navegador con el que ya entraste: el anotado, o el Chrome que usaban las versiones 2.x."""
    try:
        nombre = USADO.read_text(encoding="utf-8").strip()
    except OSError:
        nombre = ""
    if nombre in TODOS:
        return nombre
    # las versiones anteriores a la 2.5 entraban con Chrome en este mismo perfil
    if (PERFILES["chrome"] / "Default").exists():
        return "chrome"
    return None


def elegir(preferido="auto"):
    """El navegador a usar. ``preferido``: ``auto`` o uno de ``TODOS``.

    ``auto``: el que ya usabas con Pandex (si sigue instalado); si no, tu predeterminado; si no,
    el primero que haya. Lanza ``ErrorNavegador`` si el elegido (o ninguno) está instalado.
    """
    if preferido in TODOS:
        if ruta(preferido):
            return preferido
        raise SinInstalar(f"No encontré {NOMBRES[preferido]}. Instálalo o elige otro navegador en "
                             "Configuración → Tareas → Sincronizar Canvas.")
    usado = recordado()
    if usado and ruta(usado):
        return usado
    tuyo = predeterminado()
    if tuyo and ruta(tuyo):
        return tuyo
    for nombre in ORDEN:
        if ruta(nombre):
            return nombre
    raise SinInstalar("No encontré Firefox, Chrome ni Edge. Instala uno (en Linux: "
                         f"{comando_instalar_linux('firefox')}) y vuelve a intentar.")


def _snap(binario):
    """``/snap/<nombre>/…`` → ``<nombre>``; si no viene de snap, None."""
    partes = Path(binario).resolve().parts
    return partes[2] if len(partes) > 2 and partes[1] == "snap" else None


def perfil(nombre, binario=None):
    """La carpeta del perfil de Pandex. Un navegador de snap (Ubuntu) no puede entrar a carpetas
    ocultas de tu casa: ahí va en ``~/snap/<navegador>/common/pandex-perfil``."""
    binario = binario or ruta(nombre)
    snap = _snap(binario) if binario and not WINDOWS else None
    if snap:
        return Path.home() / "snap" / snap / "common" / "pandex-perfil"
    return PERFILES[nombre]


def hay_sesion(nombre):
    """¿Ya se entró a Canvas con este navegador? Si no, el intento sin ventana es tiempo perdido.

    Cuenta el navegador anotado (o el Chrome de las versiones 2.x). Un perfil solo no basta: un
    intento que Google rechazó también lo deja creado.
    """
    if recordado() not in (None, nombre):
        return False
    try:
        carpeta = perfil(nombre)
    except OSError:
        return False
    return (carpeta / ("cookies.sqlite" if nombre == "firefox" else "Default")).exists()


def _se_puede_abrir(archivo):
    """Windows: un navegador abierto tiene su candado tomado y nadie más lo puede abrir para escribir."""
    try:
        fd = os.open(archivo, os.O_WRONLY)
    except PermissionError:
        return False
    except OSError:
        return True
    os.close(fd)
    return True


def _linea_de_comandos(pid):
    """Linux: los argumentos de un proceso en un solo texto, o None si ya no existe o no es tuyo."""
    try:
        return Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace")
    except OSError:
        return None


def _usa_perfil(texto, nombre, carpeta):
    """¿Esa línea de comandos abre el perfil ``carpeta``? No cuenta otro que empieza igual
    (``browser-profile`` y ``browser-profile-edge``)."""
    rutas = {str(carpeta)}
    try:
        rutas.add(str(Path(carpeta).resolve()))
    except OSError:
        pass
    opcion = r"-profile\s+" if nombre == "firefox" else r"--user-data-dir="
    for ruta_perfil in rutas:
        patron = rf'(?:^|[\s"]){opcion}"?{re.escape(ruta_perfil)}[\\/]?(?=["\s]|$)'
        if re.search(patron, texto, re.IGNORECASE):
            return True
    return False


def _es_principal(texto):
    """El proceso principal del navegador; no sus pestañas, la GPU ni el «zygote» (``--type=``)."""
    return "--type=" not in texto and "-contentproc" not in texto


def _es_invisible(texto):
    return re.search(r"(?:^|[\s\"])--?headless\b", texto) is not None


def _candado_tomado(enlace, nombre, carpeta):
    """Linux: el candado es un enlace a ``equipo-pid`` (Chrome y Edge) o ``ip:+pid`` / ``ip:pid``
    (Firefox). Cuenta solo si ese proceso existe y abre este perfil: tras reiniciar, el número puede
    ser de otro programa."""
    try:
        numero = re.search(r"(\d+)$", os.readlink(enlace))
    except OSError:
        return False
    texto = _linea_de_comandos(numero.group(1)) if numero else None
    return bool(texto) and _usa_perfil(texto, nombre, carpeta)


def en_uso(nombre, carpeta=None):
    """¿Hay un navegador abierto ahora con el perfil de Pandex? Solo mira el candado del perfil."""
    try:
        carpeta = Path(carpeta) if carpeta else perfil(nombre)
    except OSError:
        return False
    if WINDOWS:
        candado = carpeta / ("parent.lock" if nombre == "firefox" else "lockfile")
        return candado.exists() and not _se_puede_abrir(candado)
    return _candado_tomado(carpeta / ("lock" if nombre == "firefox" else "SingletonLock"), nombre, carpeta)


_EXE = {"firefox": "firefox.exe", "chrome": "chrome.exe", "edge": "msedge.exe"}


def _leer_procesos(salida, nombre, carpeta):
    """``pid línea-de-comandos`` por renglón → ``[(pid, sin_ventana)]`` de los que abren ``carpeta``."""
    hallados = []
    for renglon in salida.splitlines():
        pid, _, texto = renglon.strip().lstrip("\ufeff").partition(" ")
        if pid.isdigit() and texto and _es_principal(texto) and _usa_perfil(texto, nombre, carpeta):
            hallados.append((int(pid), _es_invisible(texto)))
    return hallados


def _procesos_windows(nombre):
    """``pid línea-de-comandos`` de cada proceso de ese navegador, con PowerShell (viene con Windows)."""
    import base64

    orden = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
             f"Get-CimInstance Win32_Process -Filter \"Name='{_EXE[nombre]}'\" | "
             "ForEach-Object { [string]$_.ProcessId + ' ' + $_.CommandLine }")
    codificada = base64.b64encode(orden.encode("utf-16-le")).decode("ascii")
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", codificada],
                       capture_output=True, timeout=30, creationflags=_SIN_VENTANA)
    return r.stdout.decode("utf-8-sig", "replace") if r.returncode == 0 else None  # sin la marca BOM


def procesos_del_perfil(nombre, carpeta):
    """``[(pid, sin_ventana)]`` de los navegadores abiertos con el perfil de Pandex, o None si no se
    pudo saber. Solo se usa cuando el perfil está tomado, para no confundir un navegador sin ventana
    que quedó abierto con la ventana de Pandex."""
    try:
        if WINDOWS:
            salida = _procesos_windows(nombre)
        else:
            salida = "\n".join(f"{entrada.name} {_linea_de_comandos(entrada.name) or ''}"
                                for entrada in Path("/proc").iterdir() if entrada.name.isdigit())
        return None if salida is None else _leer_procesos(salida, nombre, carpeta)
    except Exception as exc:  # solo es para decidir mejor: si falla, se sigue como antes
        log.info("no pude ver qué navegador tiene el perfil: %s", exc.__class__.__name__)
        return None


def cerrar_procesos(pids, forzar=False):
    """Cierra navegadores sin ventana que Pandex dejó abiertos con su perfil (y sus procesos hijos)."""
    import signal

    for pid in pids:
        try:
            if WINDOWS:
                subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=15,
                               creationflags=_SIN_VENTANA)
            else:
                os.kill(pid, signal.SIGKILL if forzar else signal.SIGTERM)
        except (OSError, subprocess.SubprocessError) as exc:
            log.info("no pude cerrar el proceso %s: %s", pid, exc.__class__.__name__)


_PROPIOS = Counter()  # perfiles con un navegador de Selenium abierto ahora por este Pandex


def abierto_aqui(carpeta):
    """¿Otra tarea de este mismo Pandex tiene abierto un navegador con ese perfil?"""
    return carpeta is not None and _PROPIOS[str(carpeta)] > 0


# ---------- el contexto (lo que usa sesion.py) ----------


class _Respuesta:
    def __init__(self, status):
        self.status = status


def _del_sitio(dominio, host):
    """¿Una cookie de ``dominio`` va a ``host``? (Como el navegador: el mismo o uno padre.)"""
    if not dominio:
        return True  # sin dominio: es de la página actual
    dominio = dominio.lstrip(".").lower()
    host = (host or "").lower()
    return host == dominio or host.endswith("." + dominio)


_CERRADO = ("no such window", "invalid session id", "target window already closed", "session deleted",
            "not connected to devtools", "not reachable", "tab crashed", "browsing context has been discarded",
            "without establishing a connection", "failed to decode response from marionette",
            "max retries exceeded", "connection refused", "failed to establish a new connection")
_SIN_RED = ("ERR_INTERNET_DISCONNECTED", "ERR_NAME_NOT_RESOLVED", "ERR_CONNECTION", "ERR_ADDRESS_UNREACHABLE",
            "ERR_NETWORK_CHANGED", "ERR_TIMED_OUT", "ERR_PROXY", "about:neterror")
FALLOS_SEGUIDOS = 10


def _cerrado(exc):
    """¿El error dice que la ventana o el navegador ya no están? Los demás son pasajeros: pasan
    mientras la página redirige al login de tu institución."""
    if type(exc).__name__ in ("NoSuchWindowException", "InvalidSessionIdException"):
        return True
    texto = str(exc).lower()
    return any(p in texto for p in _CERRADO)


# una dirección y lo que va desde su primer «?», «#» o «;» (también codificados: %3F, %23, %3B)
_PARAMETROS = re.compile(r"(\b[a-z][a-z0-9+.-]*:(?:(?!%3f|%23|%3b)[^\s?#;\"'<>])*)(?:[?#;]|%3f|%23|%3b)[^\s\"'<>]*",
                         re.IGNORECASE)


def limpiar(texto):
    """Quita los parámetros de toda dirección de un texto: pueden traer códigos del login (P1)."""
    return _PARAMETROS.sub(r"\1", texto)


def _sin_traza(exc):
    texto = str(exc).strip()
    texto = texto[len("Message:"):].strip() if texto.startswith("Message:") else texto
    return [linea.strip() for linea in re.split(r"\n\s*(?:Stacktrace|Backtrace):", texto)[0].splitlines()
            if linea.strip()]


def primera_linea(exc):
    """El motivo de un error de Selenium en una línea, sin «Message:», la traza ni parámetros."""
    return limpiar((_sin_traza(exc) or [""])[0])[:200]


def para_registro(exc):
    """El error completo para el registro, en una línea, sin la traza ni parámetros."""
    return limpiar(" | ".join(_sin_traza(exc)))[:400] or exc.__class__.__name__


class _Pedidos:
    """``contexto.request.get(url).status`` con las cookies del navegador que son de ese sitio.

    Solo las de ese sitio: mientras inicias sesión, la página puede estar en el login de tu
    institución (p. ej. Microsoft) y sus cookies no deben llegar a Canvas (P1).
    """

    def __init__(self, contexto):
        self._contexto = contexto

    def get(self, url, timeout=15000):
        from urllib.parse import urlsplit

        import requests

        host = urlsplit(url).hostname
        try:
            ua = self._contexto.user_agent()
            frasco = {c["name"]: c["value"] for c in self._contexto.cookies() if _del_sitio(c.get("domain"), host)}
            r = requests.get(url, cookies=frasco, headers={"User-Agent": ua},
                             timeout=timeout / 1000, allow_redirects=False)
        except Exception as exc:  # navegador cerrado o sin red: para quien llama, «aún no»
            raise ErrorNavegador(str(exc)) from exc
        return _Respuesta(r.status_code)


class _Pestana:
    def __init__(self, driver):
        self.driver = driver
        self.url = None  # la última vista al esperar
        self._fallos = 0

    def evaluate(self, js):
        try:
            return self.driver.execute_script(f"return {js}")
        except Exception as exc:
            raise ErrorNavegador(str(exc)) from exc

    def goto(self, url, wait_until=None, timeout=60000):
        from selenium.common.exceptions import TimeoutException

        try:
            self.driver.set_page_load_timeout(timeout / 1000)
            self.driver.get(url)
        except TimeoutException:
            pass  # la página sigue cargando (SSO): se sigue preguntando a la API
        except Exception as exc:
            if any(p in str(exc) for p in _SIN_RED):
                raise SinRed(str(exc)) from exc
            if _cerrado(exc):
                raise ErrorNavegador(str(exc)) from exc
            # p. ej. net::ERR_ABORTED: una redirección cortó la carga; se sigue preguntando a la API
            log.info("la página siguió con un aviso del navegador: %s", para_registro(exc))

    def wait_for_timeout(self, ms):
        try:
            self.url = self.driver.current_url  # si cerraste la ventana, esto falla
            self._fallos = 0
        except Exception as exc:
            self.url = None  # sin leerla no se sabe si la página se movió: no cuenta como quieta
            self._fallos += 1
            if _cerrado(exc) or self._fallos >= FALLOS_SEGUIDOS:
                raise ErrorNavegador("el navegador se cerró: " + primera_linea(exc)) from exc
            log.info("el navegador no respondió un momento: %s", primera_linea(exc))
        time.sleep(ms / 1000)


class Contexto:
    def __init__(self, driver, carpeta=None):
        self.driver = driver
        self.pages = [_Pestana(driver)]
        self.request = _Pedidos(self)
        self._ua = None
        self._carpeta = str(carpeta) if carpeta is not None else None
        if self._carpeta:
            _PROPIOS[self._carpeta] += 1

    def user_agent(self):
        """Se lee una vez, antes de navegar (``sesion._pagina``): en plena redirección es lo que más falla."""
        if self._ua is None:
            self._ua = self.pages[0].evaluate("navigator.userAgent")
        return self._ua

    def cookies(self):
        for intento in range(3):
            try:
                return [{"name": c["name"], "value": c["value"], "domain": c.get("domain"),
                         "path": c.get("path", "/")} for c in self.driver.get_cookies()]
            except Exception as exc:
                if _cerrado(exc) or intento == 2:
                    raise ErrorNavegador(str(exc)) from exc
                time.sleep(0.3)  # la página terminaba de redirigir

    def new_page(self):
        return self.pages[0]

    def close(self):
        try:
            self.driver.quit()
        except Exception:
            pass
        finally:
            if self._carpeta and _PROPIOS[self._carpeta] > 0:
                _PROPIOS[self._carpeta] -= 1
            self._carpeta = None


# ---------- abrir ----------


def _driver_del_sistema(nombre, binario):
    """Un driver que ya trae el sistema (p. ej. el de snap), para no descargar otro."""
    programa = {"firefox": "geckodriver", "chrome": "chromedriver", "edge": "msedgedriver"}[nombre]
    encontrado = shutil.which(programa)
    if encontrado:
        return encontrado
    snap = _snap(binario) if not WINDOWS else None
    if snap:
        for candidato in (f"/snap/bin/{programa}", f"/snap/bin/{snap}.{programa}"):
            if Path(candidato).exists():
                return candidato
    return None


def _opciones(webdriver, nombre, binario, carpeta, headless):
    if nombre == "firefox":
        opciones = webdriver.FirefoxOptions()
        opciones.add_argument("-profile")
        opciones.add_argument(str(carpeta))
        if headless:
            opciones.add_argument("-headless")
    else:
        opciones = webdriver.EdgeOptions() if nombre == "edge" else webdriver.ChromeOptions()
        for argumento in (f"--user-data-dir={carpeta}", "--no-first-run", "--no-default-browser-check",
                          "--window-size=1366,900", "--disable-blink-features=AutomationControlled"):
            opciones.add_argument(argumento)
        opciones.add_experimental_option("excludeSwitches", ["enable-automation"])
        if headless:
            opciones.add_argument("--headless=new")
    opciones.binary_location = binario
    opciones.page_load_strategy = "eager"  # como «domcontentloaded»: no esperar imágenes
    return opciones


def abrir_ventana_normal(nombre, url):
    """Abre ``url`` en una ventana normal de ``nombre`` con el perfil de Pandex (sin control remoto).

    Devuelve el proceso: cuando la persona cierra la ventana, termina. Lanza ``ErrorNavegador``.
    """
    from urllib.parse import urlsplit

    try:
        partes = urlsplit(str(url or ""))
    except ValueError as exc:
        raise ErrorNavegador("La dirección del navegador no es válida.") from exc
    host = (partes.hostname or "").lower()
    if partes.scheme not in ("https", "http") or not host or (partes.scheme == "http" and host not in ("127.0.0.1", "localhost")):
        raise ErrorNavegador("Pandex solo abre direcciones HTTPS en el navegador.")
    binario = ruta(nombre)
    if binario is None:
        raise SinInstalar(f"No encontré {NOMBRES[nombre]}. Instálalo o elige otro navegador en "
                          "Configuración → Tareas → Sincronizar Canvas.")
    carpeta = carpeta_privada(perfil(nombre, binario))  # PRI-06: tu sesión, solo para ti
    comando = [binario, f"--user-data-dir={carpeta}", "--no-first-run", "--no-default-browser-check",
               "--disable-background-mode", "--disable-features=msStartupBoost,StartupBoost", "--", str(url)]
    try:
        return subprocess.Popen(comando)
    except OSError as exc:
        log.error("%s no abrió: %s", NOMBRES[nombre], para_registro(exc))
        raise ErrorNavegador(f"No pude abrir {NOMBRES[nombre]}. Vuelve a intentar; si sigue, el motivo "
                             "está en «Ver registro».") from exc


def abrir(nombre, headless):
    """Abre ``nombre`` con el perfil de Pandex. Lanza ``ErrorNavegador`` si no puede."""
    binario = ruta(nombre)
    if binario is None:
        raise SinInstalar(f"No encontré {NOMBRES[nombre]}."
                             + ("" if WINDOWS else f" Instálalo ({comando_instalar_linux(nombre)}) o elige otro "
                                "en Configuración → Tareas → Sincronizar Canvas."))
    try:
        from selenium import webdriver
    except ImportError as exc:
        raise SinInstalar("Falta Selenium: ejecuta " + ("instalar.bat" if WINDOWS else "./instalar.sh")
                             + " de nuevo.") from exc

    # el driver que descarga Selenium va a la carpeta de Pandex (no a ~/.cache/selenium)
    NAVEGADORES.mkdir(parents=True, exist_ok=True)
    os.environ["SE_CACHE_PATH"] = str(NAVEGADORES)
    os.environ.setdefault("SE_AVOID_STATS", "true")  # Selenium Manager no manda estadísticas (P1)

    carpeta = perfil(nombre, binario)
    if not carpeta.exists() and not carpeta.is_relative_to(DATOS):
        from ..inventario import anotar

        anotar(carpeta, f"perfil de {NOMBRES[nombre]} (snap)")
    carpeta_privada(carpeta)  # PRI-06: tu sesión, solo para ti
    opciones = _opciones(webdriver, nombre, binario, carpeta, headless)
    clase, servicio = {
        "firefox": (webdriver.Firefox, webdriver.FirefoxService),
        "chrome": (webdriver.Chrome, webdriver.ChromeService),
        "edge": (webdriver.Edge, webdriver.EdgeService),
    }[nombre]
    propio = _driver_del_sistema(nombre, binario)
    try:
        driver = clase(options=opciones, service=servicio(executable_path=propio) if propio else servicio())
    except Exception as exc:
        log.error("%s no abrió: %s", NOMBRES[nombre], para_registro(exc))
        if type(exc).__name__ == "NoSuchDriverException":  # Selenium no pudo bajar su driver
            raise SinInstalar(f"No pude descargar lo que {NOMBRES[nombre]} necesita para Pandex (3 a 15 MB). "
                              "Revisa tu internet y vuelve a intentar.") from exc
        raise ErrorNavegador(f"No pude abrir {NOMBRES[nombre]}. Vuelve a intentar; si sigue, el motivo "
                             "está en «Ver registro».") from exc
    if nombre == "firefox":
        try:
            driver.set_window_size(1366, 900)
        except Exception:
            pass
    return Contexto(driver, carpeta)


if __name__ == "__main__":  # diagnóstico: python -m pandex.canvas.navegador
    print("Instalados:", ", ".join(NOMBRES[n] for n in instalados()) or "ninguno")
    print("Predeterminado:", NOMBRES.get(predeterminado() or "", "otro o desconocido"))
    try:
        print("Pandex usaría:", NOMBRES[elegir()])
    except ErrorNavegador as exc:
        print(exc)
    sys.exit(0)
