"""La API REST de Canvas, usada con las cookies de tu sesión (sin tokens).

Hechos de Canvas que explican el diseño:

- A muchos alumnos ``/courses/{id}/files`` les responde 403 (pasa en UTEC): el
  nombre real y el tamaño de cada archivo hay que pedirlos uno por uno.
- Las respuestas largas vienen paginadas (cabecera ``Link: rel="next"``).
- Si se pregunta muy rápido, Canvas responde 429 o 403 "rate limit": se espera
  un poco y se reintenta.
"""

import threading
import time

from .. import red
from ..log import get_logger, ocultar

log = get_logger("pandex.canvas")


class CanvasError(RuntimeError):
    def __init__(self, mensaje, estado=None):
        super().__init__(mensaje)
        self.estado = estado


class SinConexion(CanvasError):
    """La red se cayó o Canvas no respondió a tiempo."""


_LOCALES = frozenset({"127.0.0.1", "localhost"})
_MAX_REDIRECCIONES = 8
_MAX_PAGINAS = 200
MAX_DESCARGA_BYTES = 2 * 1024 * 1024 * 1024


def _es_local(host):
    return host in _LOCALES


def _meta(info):
    return {"nombre": info.get("display_name") or info.get("filename") or "",
            "tamano": info.get("size")}


class Canvas:
    """Cliente mínimo. Cada hilo tiene su propia conexión: varias peticiones van a la vez."""

    def __init__(self, base_url, cookies, user_agent):
        self.base = base_url.rstrip("/")
        self._hosts = frozenset({red.host(self.base)})
        self._cookies = cookies
        ocultar(*(c.get("value") for c in cookies))  # PRI-03: nunca al registro
        self._ua = user_agent
        self._local = threading.local()
        self.pedidos = 0  # cuántas veces se le preguntó a Canvas (para el registro de fases)
        self._cuenta = threading.Lock()

    def _sesion(self):
        s = getattr(self._local, "s", None)
        if s is None:
            import requests  # al sincronizar, no al abrir Pandex (~17 MB menos en reposo)

            host_base = red.host(self.base)
            s = requests.Session()
            s.headers["User-Agent"] = self._ua
            for c in self._cookies:
                s.cookies.set(c["name"], c["value"], domain=c.get("domain") or host_base, path=c.get("path", "/"))
            self._local.s = s
        return s

    def _get(self, url, params=None, stream=False, timeout=(10, 60)):
        """GET con reintentos, HTTPS obligatorio y redirecciones seguras sin filtrar cookies."""
        from urllib.parse import urljoin

        import requests  # se carga al sincronizar, no al abrir Pandex

        try:  # PRI-04: solo a tu Canvas al iniciar
            red.exigir(url, self._hosts, solo_https=not _es_local(red.host(url)))
        except red.ErrorRed as exc:
            log.warning("%s", exc)
            raise CanvasError("Canvas mandó a otra dirección y no la sigo. Si se repite, mira «Ver registro».") \
                from exc
        actual = url
        params_actual = params
        externa = False
        for _salto in range(_MAX_REDIRECCIONES + 1):
            resp = None
            for intento in range(4):
                with self._cuenta:
                    self.pedidos += 1
                try:
                    if externa:
                        resp = requests.get(
                            actual,
                            headers={"User-Agent": self._ua},
                            stream=stream,
                            timeout=timeout,
                            allow_redirects=False,
                        )
                    else:
                        resp = self._sesion().get(
                            actual,
                            params=params_actual,
                            stream=stream,
                            timeout=timeout,
                            allow_redirects=False,
                        )
                except requests.RequestException as exc:
                    raise SinConexion("Se cortó la conexión con Canvas") from exc
                limitado = resp.status_code == 429 or (
                    resp.status_code == 403 and "rate limit" in resp.text[:300].lower()
                )
                if not limitado:
                    break
                time.sleep(1.5 * (intento + 1))
            loc = (resp.headers or {}).get("Location") or (resp.headers or {}).get("location") or ""
            if resp.status_code in (301, 302, 303, 307, 308) and loc:
                siguiente = urljoin(actual, loc)
                resp.close()
                destino = red.host(siguiente)
                if not destino or (not _es_local(destino) and not siguiente.lower().startswith("https://")):
                    log.warning("redirección insegura bloqueada: %s", destino or siguiente)
                    raise CanvasError("Canvas mandó a otra dirección insegura y no la sigo.")
                if not stream:
                    try:
                        red.exigir(siguiente, self._hosts, solo_https=not _es_local(destino))
                    except red.ErrorRed as exc:
                        log.warning("%s", exc)
                        raise CanvasError("Canvas mandó a otra dirección y no la sigo. Si se repite, mira «Ver registro».") \
                            from exc
                externa = externa or (destino not in self._hosts)
                actual = siguiente
                params_actual = None
                continue
            return resp
        raise CanvasError("Demasiadas redirecciones al conectar con Canvas.")

    def api(self, ruta_o_url, params=None):
        """GET a ``/api/v1…``; junta todas las páginas si la respuesta es una lista."""
        url = ruta_o_url if ruta_o_url.startswith("http") else f"{self.base}/api/v1{ruta_o_url}"
        salida = []
        paginas = 0
        while url:
            paginas += 1
            if paginas > _MAX_PAGINAS:
                raise CanvasError("Canvas devolvió demasiadas páginas; se detuvo por seguridad.")
            resp = self._get(url, params=params)
            params = None  # la página "next" ya trae sus parámetros
            if resp.status_code != 200:
                raise CanvasError(f"Canvas respondió {resp.status_code}", resp.status_code)
            try:
                datos = resp.json()
            except ValueError as exc:
                raise CanvasError("Canvas respondió algo que no es JSON") from exc
            if not isinstance(datos, list):
                return datos
            salida.extend(datos)
            url = resp.links.get("next", {}).get("url")
        return salida

    def cursos(self):
        """Tus cursos activos."""
        return self.api("/courses", {"enrollment_state": "active", "per_page": 100})

    def modulos(self, curso_id):
        """Los módulos del curso con sus ítems (solo lo que el docente publicó).

        ``content_details`` trae si un ítem está bloqueado para ti y desde cuándo se
        abre: así no se intenta bajar lo que el docente programó para más adelante.
        """
        modulos = self.api(f"/courses/{curso_id}/modules",
                           {"include[]": ["items", "content_details"], "per_page": 100})
        for modulo in modulos:
            # con muchos ítems Canvas no los incluye todos en línea (suele truncar en 10): hay que pedirlos aparte
            items = modulo.get("items")
            esperados = int(modulo.get("items_count") or 0)
            if (items is None or len(items) < esperados) and modulo.get("items_url"):
                modulo["items"] = self.api(modulo["items_url"],
                                           {"include[]": "content_details", "per_page": 100})
        return modulos

    def pagina(self, curso_id, page_url):
        """El cuerpo HTML de una página de Canvas, o ``""`` si está bloqueada o no existe."""
        from urllib.parse import quote

        try:
            datos = self.api(f"/courses/{curso_id}/pages/{quote(str(page_url), safe='')}")
            return (datos.get("body") or "") if isinstance(datos, dict) else ""
        except SinConexion:
            raise
        except CanvasError:
            return ""

    def tarea_canvas(self, curso_id, assignment_id):
        """La descripción HTML de una tarea (Assignment) de Canvas, o ``""``."""
        try:
            datos = self.api(f"/courses/{curso_id}/assignments/{assignment_id}")
            return (datos.get("description") or "") if isinstance(datos, dict) else ""
        except SinConexion:
            raise
        except CanvasError:
            return ""

    def archivos_del_curso(self, curso_id):
        """``{file_id: meta}`` en una llamada, o None si Canvas no deja ver el listado."""
        try:
            crudos = self.api(f"/courses/{curso_id}/files", {"per_page": 100})
        except SinConexion:
            raise
        except CanvasError as exc:
            if exc.estado in (401, 403, 404):
                return None
            raise
        return {f["id"]: _meta(f) for f in crudos if isinstance(f, dict) and "id" in f}

    def archivo(self, curso_id, file_id):
        """``{"nombre", "tamano"}`` de un archivo; ``{}`` si está bloqueado u oculto."""
        try:
            return _meta(self.api(f"/courses/{curso_id}/files/{file_id}"))
        except SinConexion:
            raise
        except CanvasError:
            return {}

    def descargar(self, curso_id, file_id, destino_tmp, espera_html=False, parar=None):
        """Baja el archivo a ``destino_tmp`` y devuelve cuántos bytes escribió.

        ``parar()`` se consulta en cada trozo: si da True (el usuario canceló), lanza ``Cancelada``.
        """
        import requests

        from ..tareas import Cancelada
        url = f"{self.base}/courses/{curso_id}/files/{file_id}/download?download_frd=1"
        resp = self._get(url, stream=True, timeout=(10, 180))
        with resp:
            if resp.status_code != 200:
                raise CanvasError(f"Canvas devolvió {resp.status_code}", resp.status_code)
            tipo = (resp.headers.get("content-type") or "").lower()
            if tipo.startswith("text/html") and not espera_html:
                raise CanvasError("Canvas devolvió una página, no el archivo")
            escritos = 0
            try:
                with open(destino_tmp, "wb") as fh:
                    for trozo in resp.iter_content(1 << 16):
                        escritos += len(trozo)
                        if escritos > MAX_DESCARGA_BYTES:
                            raise CanvasError("El archivo supera el tamaño máximo permitido (2 GB).")
                        fh.write(trozo)
                        if parar is not None and parar():
                            raise Cancelada()
            except CanvasError:
                from pathlib import Path

                Path(destino_tmp).unlink(missing_ok=True)
                raise
            except requests.RequestException as exc:
                raise SinConexion("Se cortó la conexión con Canvas") from exc
        if not escritos:
            raise CanvasError("archivo vacío")
        return escritos
