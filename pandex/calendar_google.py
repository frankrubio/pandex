"""Google Calendar: OAuth PKCE y operaciones con confirmación explícita."""

import base64
import hashlib
import http.server
import json
import secrets
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from datetime import date, datetime, timezone
from pathlib import Path

from . import credenciales, horas, red, rutas

REFRESH_KEY = "google.calendar.refresh"
SECRET_KEY = "google.calendar.secret"
_CLAVES_ESTADO = ("client_id", "calendar_id", "conectado")


class PermisoRequerido(RuntimeError):
    pass


def archivo_estado(carpeta=None):
    """Ruta a ``estado.json`` para configuración no secreta de Google Calendar."""
    return Path(carpeta or (rutas.PLUGINS_PERSONALES / "calendar_google")) / "estado.json"


def leer_estado(carpeta=None):
    """Lee configuración no secreta de Google Calendar desde ``estado.json``."""
    ruta = archivo_estado(carpeta)
    if not ruta.is_file():
        return {}
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return datos if isinstance(datos, dict) else {}


def guardar_estado(carpeta=None, **campos):
    """Guarda solo configuración no secreta (``client_id``, ``calendar_id``, ``conectado``)."""
    actual = leer_estado(carpeta)
    estado = {k: actual[k] for k in _CLAVES_ESTADO if k in actual}
    for clave, valor in campos.items():
        if clave not in _CLAVES_ESTADO:
            continue
        if clave == "conectado":
            estado[clave] = bool(valor)
        elif isinstance(valor, str):
            estado[clave] = valor.strip()
        elif valor is not None:
            estado[clave] = valor
    if not estado.get("calendar_id"):
        estado["calendar_id"] = "primary"
    ruta = archivo_estado(carpeta)
    rutas.carpeta_privada(ruta.parent)
    ruta.write_text(json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8")
    rutas.privado(ruta)
    return estado


def leer_cliente_json(ruta):
    """Lee el JSON de cliente OAuth que descarga Google Cloud («App de escritorio»).

    Devuelve ``(client_id, client_secret)``. No guarda nada: el secreto va al almacén seguro
    solo cuando la conexión termina bien (``conectar``).
    """
    try:
        datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("El archivo no es un JSON válido de Google.") from exc
    bloque = datos.get("installed") or datos.get("web") if isinstance(datos, dict) else None
    if not isinstance(bloque, dict):
        raise ValueError("El JSON no tiene credenciales OAuth («installed»).")
    client_id = str(bloque.get("client_id") or "").strip()
    if not client_id.endswith(".apps.googleusercontent.com"):
        raise ValueError("El JSON no trae un ID de cliente de Google válido.")
    return client_id, str(bloque.get("client_secret") or "").strip()


def esta_conectado(carpeta=None):
    """Indica si existen el refresh token en almacén seguro y ``client_id`` en estado."""
    estado = leer_estado(carpeta)
    if not estado.get("client_id") or estado.get("conectado") is False:
        return False
    return bool(credenciales.leer(REFRESH_KEY))


def crear_evento(payload, autorizado=False):
    if not autorizado:
        raise PermisoRequerido("Autoriza antes de crear el evento.")
    if not isinstance(payload, dict) or not payload.get("summary"):
        raise ValueError("El evento necesita un título.")
    return {"accion": "crear", "payload": payload}


def actualizar_evento(evento_id, payload, autorizado=False):
    if not autorizado:
        raise PermisoRequerido("Autoriza antes de actualizar el evento.")
    if not evento_id or not isinstance(payload, dict):
        raise ValueError("Falta el evento o sus datos.")
    return {"accion": "actualizar", "evento_id": evento_id, "payload": payload}


def revocar(carpeta=None):
    """Revoca el token en Google (si hay red), borra credenciales locales y marca desconectado."""
    refresh = credenciales.leer(REFRESH_KEY)
    if refresh:
        try:
            url = red.exigir("https://oauth2.googleapis.com/revoke", red.GOOGLE)
            cuerpo = urllib.parse.urlencode({"token": refresh}).encode("ascii")
            solicitud = urllib.request.Request(
                url,
                data=cuerpo,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                method="POST",
            )
            with urllib.request.urlopen(solicitud, timeout=5):
                pass
        except Exception:
            pass  # desconectar debe funcionar incluso sin conexión
    credenciales.borrar(REFRESH_KEY)
    if credenciales.leer(SECRET_KEY):
        credenciales.borrar(SECRET_KEY)
    ruta = archivo_estado(carpeta)
    if ruta.is_file():
        guardar_estado(ruta.parent, conectado=False)


def _calendar_id(carpeta=None):
    cid = leer_estado(carpeta).get("calendar_id")
    if isinstance(cid, str) and cid.strip():
        return cid.strip()
    return "primary"


def _pedir_json(solicitud):
    with urllib.request.urlopen(solicitud, timeout=30) as respuesta:
        return json.loads(respuesta.read().decode("utf-8"))


def crear_evento_google(payload, carpeta=None):
    """Crea un evento en Google Calendar validando el host remoto."""
    token = _access_token(carpeta=carpeta)
    cal_id = urllib.parse.quote(_calendar_id(carpeta), safe="")
    url = red.exigir(f"https://www.googleapis.com/calendar/v3/calendars/{cal_id}/events", red.GOOGLE)
    cuerpo = json.dumps(payload).encode("utf-8")
    solicitud = urllib.request.Request(
        url,
        data=cuerpo,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    return _pedir_json(solicitud)


def actualizar_evento_google(evento_id, payload, carpeta=None):
    """Actualiza un evento en Google Calendar validando el host remoto."""
    token = _access_token(carpeta=carpeta)
    cal_id = urllib.parse.quote(_calendar_id(carpeta), safe="")
    ev_id = urllib.parse.quote(str(evento_id), safe="")
    url = red.exigir(f"https://www.googleapis.com/calendar/v3/calendars/{cal_id}/events/{ev_id}", red.GOOGLE)
    cuerpo = json.dumps(payload).encode("utf-8")
    solicitud = urllib.request.Request(
        url,
        data=cuerpo,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="PATCH",
    )
    return _pedir_json(solicitud)


def _parametros_pkce():
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def conectar(client_id, timeout=300, client_secret="", carpeta=None, *, permitir_archivo=False):
    """OAuth de escritorio con PKCE y localhost temporal."""
    from .log import ocultar

    if not isinstance(client_id, str) or not client_id.strip():
        raise ValueError("Escribe el ID de cliente OAuth de Google.")
    cid = client_id.strip()
    secreto = client_secret.strip() if isinstance(client_secret, str) else ""
    ocultar(secreto)
    verifier, challenge = _parametros_pkce()
    ocultar(verifier)
    estado = secrets.token_urlsafe(24)
    recibido = {}
    terminado = threading.Event()

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            consulta = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if "code" not in consulta and "error" not in consulta:
                # ignorar peticiones auxiliares del navegador (p. ej. /favicon.ico)
                self.send_response(204)
                self.end_headers()
                return
            if not terminado.is_set():
                recibido.update(consulta)
                respuesta = b"Puedes cerrar esta ventana y volver a Pandex."
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(respuesta)))
                self.end_headers()
                self.wfile.write(respuesta)
                terminado.set()
            else:
                self.send_response(204)
                self.end_headers()

        def log_message(self, _formato, *_args):
            return

    servidor = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    servidor.timeout = 0.5
    puerto = servidor.server_address[1]
    limite_tiempo = time.monotonic() + max(1, timeout)

    def _servir():
        while not terminado.is_set() and time.monotonic() < limite_tiempo:
            servidor.handle_request()

    hilo = threading.Thread(target=_servir, daemon=True)
    hilo.start()
    redirect = f"http://127.0.0.1:{puerto}/"
    consulta = urllib.parse.urlencode({
        "client_id": cid,
        "redirect_uri": redirect,
        "response_type": "code",
        "scope": "https://www.googleapis.com/auth/calendar",
        "access_type": "offline",
        "prompt": "consent",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": estado,
    })
    url_auth = red.exigir("https://accounts.google.com/o/oauth2/v2/auth?" + consulta, red.GOOGLE)
    webbrowser.open(url_auth)
    terminado.wait(timeout)
    servidor.server_close()
    hilo.join(timeout=1)
    if not terminado.is_set():
        raise RuntimeError("Google no confirmó el acceso a tiempo.")
    if recibido.get("state") != [estado]:
        raise RuntimeError("Google devolvió un estado de autorización distinto.")
    if recibido.get("error"):
        raise RuntimeError("Google rechazó la conexión.")
    codigo = recibido.get("code")
    if not codigo:
        raise RuntimeError("Google no devolvió un código de autorización.")
    ocultar(codigo[0])
    parametros_token = {
        "client_id": cid,
        "code": codigo[0],
        "code_verifier": verifier,
        "grant_type": "authorization_code",
        "redirect_uri": redirect,
    }
    if secreto:
        parametros_token["client_secret"] = secreto
    url_token = red.exigir("https://oauth2.googleapis.com/token", red.GOOGLE)
    cuerpo = urllib.parse.urlencode(parametros_token).encode("ascii")
    solicitud = urllib.request.Request(
        url_token,
        data=cuerpo,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(solicitud, timeout=30) as respuesta:
            tokens = json.loads(respuesta.read().decode("utf-8"))
    except Exception as exc:
        raise RuntimeError("Google no pudo completar la autorización.") from exc
    refresh = tokens.get("refresh_token")
    ocultar(tokens.get("access_token"), refresh)
    if not refresh:
        raise RuntimeError("Google no devolvió una credencial renovable.")
    credenciales.guardar(REFRESH_KEY, refresh, permitir_archivo=permitir_archivo)
    if secreto:
        credenciales.guardar(SECRET_KEY, secreto, permitir_archivo=permitir_archivo)
    guardar_estado(carpeta, client_id=cid, conectado=True)
    return True


def _access_token(client_id=None, carpeta=None):
    refresh = credenciales.leer(REFRESH_KEY)
    if not refresh:
        raise RuntimeError("Conecta Google Calendar antes de usarlo.")
    cid = (client_id or "").strip() or (leer_estado(carpeta).get("client_id") or "").strip()
    if not cid:
        raise RuntimeError("Falta el ID de cliente OAuth de Google. Vuelve a conectar Google Calendar.")
    parametros = {
        "client_id": cid,
        "grant_type": "refresh_token",
        "refresh_token": refresh,
    }
    secret = credenciales.leer(SECRET_KEY)
    if secret:
        parametros["client_secret"] = secret
    url = red.exigir("https://oauth2.googleapis.com/token", red.GOOGLE)
    cuerpo = urllib.parse.urlencode(parametros).encode("ascii")
    solicitud = urllib.request.Request(
        url,
        data=cuerpo,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    data = _pedir_json(solicitud)
    token = data.get("access_token")
    if not token:
        raise RuntimeError("Google no renovó el acceso.")
    from .log import ocultar

    ocultar(token, data.get("refresh_token"))
    return token


def consultar_eventos(desde=None, hasta=None, carpeta=None):
    """Consulta próximos eventos de Google Calendar validando el host remoto."""
    token = _access_token(carpeta=carpeta)
    cal_id = _calendar_id(carpeta)
    parametros = {"singleEvents": "true", "orderBy": "startTime", "maxResults": "100"}
    if desde is not None:
        if desde:
            parametros["timeMin"] = desde
    else:
        parametros["timeMin"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    if hasta:
        parametros["timeMax"] = hasta
    cal_ruta = urllib.parse.quote(cal_id, safe="")
    url = red.exigir(
        f"https://www.googleapis.com/calendar/v3/calendars/{cal_ruta}/events?" + urllib.parse.urlencode(parametros),
        red.GOOGLE,
    )
    solicitud = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    data = _pedir_json(solicitud)
    return data.get("items", [])


def _formatear_rango(inicio, fin):
    inicio_dt = (inicio or {}).get("dateTime")
    if inicio_dt:
        try:
            dt_ini = datetime.fromisoformat(inicio_dt)
        except ValueError:
            return ""
        texto = horas.fecha_hora(dt_ini)
        fin_dt = (fin or {}).get("dateTime")
        if fin_dt:
            try:
                dt_fin = datetime.fromisoformat(fin_dt)
            except ValueError:
                return texto
            if dt_fin.date() == dt_ini.date():
                return f"{texto} - {horas.de(dt_fin)}"
            return f"{texto} - {horas.fecha_hora(dt_fin)}"
        return texto
    inicio_fecha = (inicio or {}).get("date")
    if inicio_fecha:
        try:
            d_ini = date.fromisoformat(inicio_fecha)
        except ValueError:
            return ""
        return f"{horas.fecha_larga(d_ini)}, todo el día"
    return ""


def formatear_eventos(eventos):
    """Convierte eventos de Google Calendar a texto en español y formato 12 horas."""
    if not eventos:
        return "No hay eventos próximos."
    lineas = []
    for ev in eventos:
        if not isinstance(ev, dict):
            continue
        titulo = (ev.get("summary") or "").strip() or "(Sin título)"
        cuando = _formatear_rango(ev.get("start"), ev.get("end"))
        lineas.append(f"- {titulo} ({cuando})" if cuando else f"- {titulo}")
    return "\n".join(lineas) if lineas else "No hay eventos próximos."
