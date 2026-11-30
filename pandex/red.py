"""A qué hosts se conecta Pandex (spec 004, PRI-04). Cualquier host nuevo cambia esa spec.

- El host de tu Canvas (la dirección que escribiste). Las descargas siguen la redirección que
  Canvas mismo manda a su almacenamiento de archivos; Pandex no pide nada fuera de Canvas.
- GitHub, solo al buscar o instalar actualizaciones.

Los programas que Pandex abre (tu navegador, rclone, pip) están en ``docs/privacidad.md``.
"""

from urllib.parse import urlsplit

GITHUB = frozenset({"raw.githubusercontent.com", "codeload.github.com", "github.com", "api.github.com"})
GOOGLE_DRIVE = frozenset({"drive.google.com", "docs.google.com", "drive.usercontent.google.com"})
GOOGLE = frozenset({"accounts.google.com", "oauth2.googleapis.com", "www.googleapis.com"})
CODEX_PETS = frozenset({"codex-pets.net"})


class ErrorRed(RuntimeError):
    """Un pedido a un host que no está en la lista."""


def host(url):
    try:
        partes = urlsplit(str(url))
        nombre = (partes.hostname or "").lower().rstrip(".")
        if (
            partes.scheme not in ("http", "https")
            or partes.username
            or partes.password
            or not nombre
            or ".." in nombre
        ):
            return ""
        return nombre
    except ValueError:
        return ""


def exigir(url, permitidos, solo_https=True):
    """Lanza ``ErrorRed`` si ``url`` no va a uno de ``permitidos`` (o no es https)."""
    destino = host(url)
    if not destino or destino not in permitidos or (solo_https and not str(url).lower().startswith("https://")):
        raise ErrorRed(f"Pandex no se conecta a «{destino or url}»: no está en su lista (docs/privacidad.md).")
    return url


def exigir_subdominio(url, sufijos, solo_https=True):
    """Lanza ``ErrorRed`` si ``url`` no coincide con un dominio o subdominio permitido."""
    destino = host(url)
    if (
        not destino
        or any(not etiqueta for etiqueta in destino.split("."))
        or (solo_https and not str(url).lower().startswith("https://"))
    ):
        raise ErrorRed(f"Pandex no se conecta a «{destino or url}»: no está en su lista (docs/privacidad.md).")
    for sufijo in sufijos:
        s = str(sufijo).strip().lower()
        if not s or s == ".":
            continue
        if s.startswith("."):
            if len(destino) > len(s) and destino.endswith(s):
                return url
        elif destino == s:
            return url
    raise ErrorRed(f"Pandex no se conecta a «{destino}»: no está en su lista (docs/privacidad.md).")
