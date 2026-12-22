"""Iniciar sesión en Canvas con un navegador de verdad, y cerrarlo enseguida.

Pandex nunca ve ni guarda tu usuario o contraseña: inicias sesión tú, en una ventana de
tu navegador (Firefox, Chrome o Edge; ver ``navegador.py``) con un perfil propio, dentro
de la carpeta de datos de Pandex.
Ese perfil recuerda la sesión, así que las siguientes veces entra solo y sin
ventanas. De ahí se sacan las cookies para hablar con la API; el navegador se
cierra apenas la sesión es válida.
"""

import json
import os
import time
from contextlib import contextmanager
from pathlib import Path

from ..log import get_logger
from ..rutas import DATOS
from ..tareas import Cancelada, fue_cancelada, si_cancelaron
from . import navegador as _navegador
from .cliente import CanvasError

log = get_logger("pandex.sesion")

ESPERA_SSO = 20  # segundos para que un login institucional (SSO) termine solo
QUIETO = 6  # sin navegador a la vista: si la página no se mueve en 6 s, espera que inicies sesión tú

# Atajo de sesión (spec 001, T001.3): las cookies de Canvas de la última vez que entraste.
# Mientras Canvas las acepte, no hace falta abrir el navegador (~4 s menos). Son las mismas
# que ya guarda el perfil del navegador, en la misma carpeta de datos y solo para tu usuario.
# Nunca van al registro; se borran si Canvas las rechaza y al desinstalar.
ATAJO = DATOS / "sesion_canvas.json"
ULTIMO = {"modo": None, "espera_manual": 0.0}  # cómo entró la última vez, para el registro de fases


def error_navegador():
    """Las clases de error del navegador, para un ``except``."""
    return (_navegador.ErrorNavegador,)


def para_registro(exc):
    """Un error del navegador en una línea, sin la traza ni parámetros de direcciones (P1)."""
    return _navegador.para_registro(exc)


def elegir_navegador(navegador="auto", usar_chrome=True):
    """``"firefox"``, ``"chrome"`` o ``"edge"``. ``"auto"``: tu navegador predeterminado.

    ``usar_chrome`` queda por compatibilidad con configuraciones viejas (no hace nada).
    """
    return _navegador.elegir(navegador)


def _hay_perfil(navegador):
    return _navegador.hay_sesion(navegador)


@contextmanager
def _abridor(navegador, usar_chrome=True):
    """Da ``abrir(headless) -> contexto`` y los errores a esperar."""
    yield (lambda headless: _navegador.abrir(navegador, headless)), error_navegador()


def _sesion_valida(contexto, base):
    try:
        return contexto.request.get(f"{base}/api/v1/users/self", timeout=15000).status == 200
    except Exception:  # navegador ocupado redirigiendo o sin red: para nosotros, «todavía no»
        return False


def _donde(url):
    """Sitio y ruta de una dirección, sin parámetros ni los de la ruta: pueden traer códigos del login (P1)."""
    from urllib.parse import urlsplit

    try:
        partes = urlsplit(url or "")
    except ValueError:
        return "?"
    return f"{partes.hostname or '?'}{partes.path.split(';', 1)[0][:80]}"  # sin ``;jsessionid=…``


def _esperar_sesion(contexto, page, base, segundos, paso_ms, quieto=None, ctx=None):
    """Pregunta a la API si ya estás dentro mientras la página hace sus redirecciones.

    Mirar la URL una sola vez no sirve: si el SSO va a medio camino, parece que
    la sesión caducó cuando en realidad está entrando. Con ``quieto``, si la página no cambia de
    dirección en esos segundos, está esperando que inicies sesión: no tiene sentido seguir. Si el
    navegador no deja leer la dirección (pasa en plena redirección), el conteo vuelve a empezar.
    Con ``ctx``, cada vuelta mira si cancelaste la tarea (011, ROB-05).
    """
    ahora = time.monotonic()
    limite, url, desde = ahora + segundos, None, ahora
    while time.monotonic() < limite:
        si_cancelaron(ctx)
        if _sesion_valida(contexto, base):
            return True
        page.wait_for_timeout(paso_ms)  # si cerraste la ventana, esto lanza error
        vista = getattr(page, "url", None)
        if vista is None or vista != url:
            url, desde = vista or url, time.monotonic()
        elif quieto is not None and url and time.monotonic() - desde >= quieto:
            log.info("la página se quedó en %s: hace falta iniciar sesión", _donde(url))
            return False
    log.info("la sesión no se confirmó a tiempo; la página quedó en %s", _donde(url))
    return False


def _pagina(contexto):
    """La pestaña y su user agent, leído ANTES de navegar.

    Leerlo al final fallaba («Execution context was destroyed») si Canvas seguía
    redirigiendo al panel justo cuando la sesión ya era válida.
    """
    page = contexto.pages[0] if contexto.pages else contexto.new_page()
    leer = getattr(contexto, "user_agent", None)  # el de Selenium lo guarda para no pedirlo otra vez
    return page, (leer() if callable(leer) else page.evaluate("navigator.userAgent"))


def guardar_atajo(base, cookies, user_agent):
    """Guarda solo las cookies del sitio de Canvas (no las del login de tu institución)."""
    from urllib.parse import urlsplit

    host = urlsplit(base).hostname
    propias = [{"name": c["name"], "value": c["value"], "domain": c.get("domain") or host, "path": c.get("path", "/")}
               for c in cookies if _navegador._del_sitio(c.get("domain"), host)]
    try:
        ATAJO.parent.mkdir(parents=True, exist_ok=True)
        temporal = ATAJO.with_name(ATAJO.name + ".tmp")
        fd = os.open(temporal, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"base": base.rstrip("/"), "ua": user_agent, "cookies": propias}, fh)
        os.replace(temporal, ATAJO)
        log.info("sesión guardada para la próxima vez (%d cookies)", len(propias))
    except OSError as exc:  # sin atajo Pandex funciona igual, solo un poco más lento
        log.warning("no pude guardar la sesión: %s", exc)


def olvidar_atajo():
    from . import drive

    try:
        ATAJO.unlink(missing_ok=True)
    except OSError as exc:
        log.warning("no pude borrar la sesión guardada: %s", exc)
    drive.olvidar_atajo_drive()


def olvidar():
    """«Olvidar mi sesión» (spec 004, PRI-07): borra los perfiles de navegador de Pandex y el atajo
    de sesión. No toca tus cursos, tu historial ni ``config.json``: la próxima vez inicias sesión
    otra vez. Devuelve lo que no se pudo borrar (un navegador que sigue abierto)."""
    import shutil

    from . import drive

    carpetas = set(_navegador.PERFILES.values())
    for nombre in _navegador.PERFILES:
        try:
            carpetas.add(_navegador.perfil(nombre))  # el de snap, en Linux
        except OSError:
            pass
    fallaron = []
    for carpeta in sorted(carpetas):
        if not carpeta.exists():
            continue
        try:
            shutil.rmtree(carpeta)
        except OSError as exc:
            log.warning("no pude borrar %s: %s", carpeta.name, exc)
            fallaron.append(carpeta)
    for archivo in (ATAJO, drive.ATAJO_DRIVE, _navegador.USADO):
        try:
            archivo.unlink(missing_ok=True)
        except OSError as exc:
            log.warning("no pude borrar %s: %s", archivo.name, exc)
            fallaron.append(archivo)
    log.info("sesión olvidada (%s)", "completa" if not fallaron else f"faltaron {len(fallaron)}")
    return fallaron


def intentar_atajo(base):
    """``(cookies, user_agent)`` si la sesión guardada sigue valiendo; si no, None.

    Una sola pregunta a ``/api/v1/users/self`` (~0,3 s). Si Canvas la rechaza, se borra. Si no
    hay red, se conserva (el problema no es la sesión).
    """
    try:
        datos = json.loads(Path(ATAJO).read_text(encoding="utf-8"))
        guardado, cookies, ua = datos["base"], datos["cookies"], datos["ua"]
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError):
        olvidar_atajo()
        return None
    if guardado != base.rstrip("/") or not cookies:
        olvidar_atajo()
        return None
    from .. import red
    from ..log import ocultar

    ocultar(*(c.get("value") for c in cookies if isinstance(c, dict)))  # PRI-03
    host_canvas = red.host(guardado)
    solo_https = host_canvas not in ("127.0.0.1", "localhost")
    try:
        url_check = red.exigir(f"{guardado}/api/v1/users/self", {host_canvas}, solo_https=solo_https)
    except red.ErrorRed:
        olvidar_atajo()
        return None
    import requests

    try:
        r = requests.get(url_check, cookies={c["name"]: c["value"] for c in cookies},
                         headers={"User-Agent": ua}, timeout=8, allow_redirects=False)
    except requests.RequestException as exc:
        log.info("no pude probar la sesión guardada: %s", exc.__class__.__name__)
        return None
    if r.status_code != 200:
        log.info("la sesión guardada ya no vale (Canvas respondió %s)", r.status_code)
        olvidar_atajo()
        return None
    return cookies, ua


def iniciar_sesion(ctx, base, usar_chrome=True, espera_login=300, invisible_primero=True,
                   navegador="auto"):
    """Entra a Canvas y devuelve ``(cookies, user_agent)``.

    ``ctx`` es cualquier objeto con ``log(msg, nivel)`` y ``decir(texto)``.
    Primero prueba la sesión guardada (sin navegador); luego el navegador sin ventana con tu
    perfil; si no alcanza, abre la ventana para que entres tú. ``ULTIMO`` dice cuál de las tres.
    """
    ULTIMO.update(modo=None, espera_manual=0.0)
    entrada = intentar_atajo(base)
    if entrada:
        ULTIMO["modo"] = "atajo"
        ctx.log("sesión guardada válida: no abrí el navegador")
        return entrada
    navegador = elegir_navegador(navegador, usar_chrome)
    carpeta = _carpeta(navegador)  # una sola vez: buscarla lee el PATH y el disco
    if _navegador.abierto_aqui(carpeta):
        raise CanvasError("Ya estoy entrando a Canvas en otra tarea. Espera a que termine y vuelve a intentar.")
    ocupado = _perfil_ocupado(navegador, carpeta)
    with _abridor(navegador, usar_chrome) as (abrir, errores):
        if invisible_primero and not ocupado and _hay_perfil(navegador):
            entrada = _intento_sin_ventana(ctx, base, navegador, abrir, errores)
            if entrada:
                return entrada
            ctx.log("hace falta iniciar sesión a mano", "warning")
            # el navegador sin ventana puede tardar un poco en soltar el perfil al cerrarse
            ocupado = _perfil_ocupado(navegador, carpeta, esperar=5)

        if navegador in _navegador.VENTANA_NORMAL:
            return _entrar_en_ventana_normal(ctx, base, navegador, abrir, errores, espera_login, ocupado, carpeta)

        ctx.decir("Necesito que inicies sesión en Canvas: te abrí el navegador.")
        espera = time.monotonic()
        contexto = abrir(False)
        try:
            page, ua = _pagina(contexto)
            page.goto(base, wait_until="domcontentloaded", timeout=60000)
            try:
                dentro = _esperar_sesion(contexto, page, base, espera_login, 2000, ctx=ctx)
            except errores as exc:
                raise CanvasError("Cerraste el navegador antes de terminar de iniciar sesión.") from exc
            if not dentro:
                raise CanvasError("Se acabó el tiempo para iniciar sesión en Canvas.")
            ctx.log("sesión iniciada a mano, queda guardada en el perfil")
            ctx.decir("¡Listo, ya entré! Cierro el navegador y sigo yo.")
            ULTIMO.update(modo="manual", espera_manual=time.monotonic() - espera)
            _navegador.recordar(navegador)
            cookies = contexto.cookies()
            guardar_atajo(base, cookies, ua)
            return cookies, ua
        finally:
            try:
                contexto.close()
            except Exception:
                pass


def _carpeta(navegador):
    try:
        return _navegador.perfil(navegador)
    except OSError:
        return None


def _intento_sin_ventana(ctx, base, navegador, abrir, errores):
    """``(cookies, user_agent)`` si el perfil ya tiene la sesión; si no, None (toca la ventana).

    Sin internet, o si falta el navegador, Selenium o su driver, lo dice enseguida: la ventana para
    iniciar sesión no lo arreglaría. Cualquier otro fallo (un perfil viejo, un error de un momento)
    no impide iniciar sesión a mano.
    """
    try:
        contexto = abrir(True)
        try:
            page, ua = _pagina(contexto)
            page.goto(base, wait_until="domcontentloaded", timeout=60000)
            if _esperar_sesion(contexto, page, base, ESPERA_SSO, 500, quieto=QUIETO, ctx=ctx):
                ctx.log("sesión renovada sin abrir ventanas")
                ULTIMO["modo"] = "navegador"
                _navegador.recordar(navegador)
                cookies = contexto.cookies()
                guardar_atajo(base, cookies, ua)
                return cookies, ua
        finally:
            contexto.close()
    except (_navegador.SinRed, _navegador.SinInstalar):
        raise
    except errores as exc:
        log.warning("el intento sin ventana falló (%s): %s", navegador, _navegador.para_registro(exc))
    return None


def _sigue_ocupado(navegador, carpeta, segundos):
    """¿El perfil sigue abierto después de esperar hasta ``segundos``?"""
    for _ in range(int(segundos / 0.2)):
        if not _navegador.en_uso(navegador, carpeta):
            return False
        time.sleep(0.2)
    return _navegador.en_uso(navegador, carpeta)


def _perfil_ocupado(navegador, carpeta, esperar=0):
    """¿Hay una ventana de Pandex abierta con el perfil? Antes espera hasta ``esperar`` segundos a
    que se suelte.

    Si lo tiene un navegador **sin ventana** que quedó abierto (un intento que tardó en cerrarse, o un
    Pandex que se cerró de golpe), Pandex lo cierra: no se le puede pasar Canvas a una ventana que no
    se ve. En Firefox una ventana abierta impide abrir otra, así que se pide cerrarla.
    """
    if not _sigue_ocupado(navegador, carpeta, esperar):
        return False
    procesos = _navegador.procesos_del_perfil(navegador, carpeta) if carpeta is not None else None
    if procesos and all(sin_ventana for _, sin_ventana in procesos):
        pids = [pid for pid, _ in procesos]
        log.info("quedó %s sin ventana con el perfil de Pandex: lo cierro", _navegador.NOMBRES[navegador])
        _navegador.cerrar_procesos(pids)
        if not _sigue_ocupado(navegador, carpeta, 5):
            return False
        _navegador.cerrar_procesos(pids, forzar=True)
        if not _sigue_ocupado(navegador, carpeta, 3):
            return False
    log.info("el perfil de %s ya está abierto", navegador)
    if navegador not in _navegador.VENTANA_NORMAL:
        raise CanvasError(f"Ya hay una ventana de {_navegador.NOMBRES[navegador]} abierta por Pandex. "
                          "Ciérrala y vuelve a intentar.")
    return True


def _entrar_en_ventana_normal(ctx, base, navegador, abrir, errores, espera_login, ocupado=False, carpeta=None):
    """Chrome y Edge: la persona inicia sesión en una ventana normal y la cierra; luego se comprueba.

    Con Selenium controlando la ventana (o con el puerto de depuración), Google no deja iniciar
    sesión. La sesión queda en el perfil de Pandex y el navegador sin ventana la usa (como siempre)
    para renovar la de Canvas.

    Se comprueba cuando el navegador suelta el perfil, no cuando termina el proceso que se abrió:
    si ya había una ventana con ese perfil, el proceso le pasa la dirección y termina enseguida
    (también al reiniciarse el navegador para actualizarse). La comprobación no usa el corte de 6 s:
    ya iniciaste sesión, y un salto lento del SSO no debe obligarte a entrar otra vez.
    """
    if ocupado:
        ctx.decir(f"Tu ventana de {_navegador.NOMBRES[navegador]} de Pandex ya estaba abierta: te abrí Canvas "
                  "ahí. Inicia sesión y, cuando veas tu Canvas, ciérrala y sigo yo. Si no la ves, cierra "
                  f"{_navegador.NOMBRES[navegador]} y reintenta.")
    else:
        ctx.decir("Necesito que inicies sesión en Canvas: te abrí el navegador. "
                  "Cuando veas tu Canvas, ciérrala y sigo yo.")
    espera = time.monotonic()
    ventana = _navegador.abrir_ventana_normal(navegador, base)
    limite = espera + espera_login
    while ventana.poll() is None or _navegador.en_uso(navegador, carpeta):
        vencio = time.monotonic() > limite
        if vencio or fue_cancelada(ctx):
            if ventana.poll() is None:
                ventana.terminate()
            if not vencio:
                raise Cancelada()  # cancelaste la tarea: la ventana se cierra (011, ROB-05)
            raise CanvasError("Se acabó el tiempo para iniciar sesión en Canvas.")
        time.sleep(0.5)
    contexto = abrir(True)
    try:
        page, ua = _pagina(contexto)
        page.goto(base, wait_until="domcontentloaded", timeout=60000)
        if not _esperar_sesion(contexto, page, base, ESPERA_SSO, 500, ctx=ctx):
            raise CanvasError("No pude confirmar tu sesión. Inicia sesión y cierra la ventana solo "
                              "cuando veas tu Canvas.")
        ctx.log("sesión iniciada en ventana normal, queda guardada en el perfil")
        ctx.decir("¡Listo, ya entré! Sigo yo.")
        ULTIMO.update(modo="manual", espera_manual=time.monotonic() - espera)
        _navegador.recordar(navegador)
        cookies = contexto.cookies()
        guardar_atajo(base, cookies, ua)
        return cookies, ua
    except (_navegador.SinRed, _navegador.SinInstalar):
        raise
    except errores as exc:
        log.warning("no pude confirmar la sesión (%s): %s", navegador, _navegador.para_registro(exc))
        raise CanvasError("No pude confirmar tu sesión. Inicia sesión y cierra la ventana solo "
                          "cuando veas tu Canvas.") from exc
    finally:
        try:
            contexto.close()
        except Exception:
            pass


def mensaje_de_error(exc):
    """Una frase corta para el globo: qué pasó y qué hacer (IU-06, IU-07). El detalle va al registro."""
    texto = str(exc)
    if isinstance(exc, _navegador.SinRed) or "net::ERR" in texto or "neterror" in texto:
        return "No hay conexión: no pude llegar a Canvas."
    if isinstance(exc, _navegador.SinInstalar) or (
            isinstance(exc, _navegador.ErrorNavegador) and texto.startswith(("No encontré", "Falta", "No pude"))):
        return texto
    return "No pude entrar a Canvas con el navegador. Vuelve a intentar; si sigue, mira «Ver registro»."
