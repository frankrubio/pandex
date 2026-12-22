"""Registro de eventos en ``logs/pandex.log`` (rota solo al pasar de 1 MB).

Nada secreto llega al archivo (spec 004, PRI-03): un filtro tapa con ``[oculto]`` los valores de
las cookies de tu sesión (``ocultar``), las cabeceras ``Authorization`` y ``Cookie`` y los
parámetros con tokens (``verifier=``, ``access_token=``…), aunque vengan dentro de un error.
"""

import logging
import re
import threading
from logging.handlers import RotatingFileHandler
from urllib.parse import quote

from .rutas import LOG_FILE, carpeta_privada, privado

_CONFIGURADO = False
OCULTO = "[oculto]"

_PATRONES = (
    re.compile(r"""(?i)(['"]?(?:authorization|x-api-key|cookie|set-cookie)['"]?\s*[:=]\s*['"]?)(?:(?:bearer|basic|token)\s+)?[^\s,;'"}\]]+"""),
    re.compile(r"(?i)\b(bearer\s+|basic\s+)[A-Za-z0-9._~+/=-]+"),
    re.compile(r"(?im)\b((?:set-)?cookie\s*:\s*).*$"),
    re.compile(r"(?i)\b((?:access_token|refresh_token|id_token|client_secret|code_verifier|api_key|apikey|"
               r"verifier|password|token|code|_csrf_token|canvas_session|"
               r"_legacy_normandy_session|log_session_id|_normandy_session)=)[^&\s;,'\"]+"),
    re.compile(r"""(?i)(['"](?:access_token|refresh_token|id_token|client_secret|code_verifier|"""
               r"""api_key|apikey|password|token)['"]\s*:\s*['"])[^'"]+"""),  # JSON / dict Python (rclone/OAuth)
    re.compile(r"(?im)^(\s*(?:token|client_secret)\s*=\s*).+$"),  # rclone.conf
)
_VALORES = set()
_candado = threading.Lock()
MINIMO = 6  # un valor más corto taparía palabras comunes
_EXCEPCION_FMT = logging.Formatter()


def ocultar(*valores):
    """Anota valores secretos (las cookies de la sesión): nunca se escriben en el registro."""
    with _candado:
        for v in valores:
            if not v:
                continue
            texto = str(v)
            if len(texto) >= MINIMO:
                _VALORES.add(texto)
                codificado = quote(texto, safe="")
                if codificado != texto and len(codificado) >= MINIMO:
                    _VALORES.add(codificado)


def limpiar(texto):
    """``texto`` sin secretos."""
    with _candado:
        valores = sorted(_VALORES, key=len, reverse=True)
    for valor in valores:
        if valor in texto:
            texto = texto.replace(valor, OCULTO)
    for patron in _PATRONES:
        texto = patron.sub(lambda m: m.group(1) + OCULTO, texto)
    return texto


class FiltroSecretos(logging.Filter):
    def filter(self, record):
        try:
            mensaje = record.getMessage()
        except Exception:  # un formato roto no es motivo para perder la línea
            mensaje = str(record.msg)
        limpio = limpiar(mensaje)
        if limpio != mensaje or record.args:
            record.msg, record.args = limpio, None
        if record.exc_info and not record.exc_text:
            record.exc_text = _EXCEPCION_FMT.formatException(record.exc_info)
            record.exc_info = None
        if record.exc_text:
            record.exc_text = limpiar(record.exc_text)
        return True


class _RotatingPrivado(RotatingFileHandler):
    """Asegura permisos 0600 en el archivo de registro actual y en los rotados."""

    def doRollover(self):
        super().doRollover()
        privado(self.baseFilename)
        for i in range(1, self.backupCount + 1):
            rotado = f"{self.baseFilename}.{i}"
            privado(rotado)


def _manejador(ruta):
    """El archivo de registro, con formato, permisos 0600 y filtro de secretos."""
    from pathlib import Path

    ruta = Path(ruta)
    carpeta_privada(ruta.parent)
    handler = _RotatingPrivado(ruta, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    privado(ruta)
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    handler.addFilter(FiltroSecretos())
    return handler


def get_logger(nombre="pandex"):
    global _CONFIGURADO
    if not _CONFIGURADO:
        carpeta_privada(LOG_FILE.parent)
        raiz = logging.getLogger("pandex")
        raiz.setLevel(logging.INFO)
        raiz.addHandler(_manejador(LOG_FILE))
        _CONFIGURADO = True
    return logging.getLogger(nombre)
