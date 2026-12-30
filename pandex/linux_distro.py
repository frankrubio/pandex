"""Detección de la familia de distribución Linux y comandos de instalación sugeridos.

Pandex nunca ejecuta ``sudo`` ni instala paquetes del sistema (P2): solo lee
``/etc/os-release`` y busca qué gestor de paquetes hay en ``PATH`` para mostrar el comando
exacto que el usuario puede copiar y pegar en su terminal.

Soporta las tres familias principales de Linux:

- ``debian``: Debian, Ubuntu, Linux Mint, Pop!_OS, Zorin, elementary, LMDE… (``apt``)
- ``fedora``: Fedora, RHEL, Rocky, AlmaLinux, Nobara, CentOS… (``dnf``)
- ``arch``: Arch Linux, CachyOS, Manjaro, EndeavourOS, Garuda… (``pacman``)
- ``otra``: cualquier otra distribución (no inventa ``sudo apt``).
"""

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

_IDS_FAMILIA = {
    "arch": frozenset({
        "arch", "archlinux", "cachyos", "manjaro", "endeavouros", "garuda",
        "artix", "arcolinux", "steamos", "archcraft", "rebornos", "parabola",
        "hyperbola", "blackarch", "omarchy",
    }),
    "fedora": frozenset({
        "fedora", "rhel", "centos", "rocky", "almalinux", "nobara",
        "ultramarine", "bazzite", "ol", "eurolinux", "miraclelinux",
    }),
    "debian": frozenset({
        "debian", "ubuntu", "linuxmint", "mint", "pop", "zorin", "elementary",
        "mx", "kali", "neon", "kdeneon", "raspbian", "lmde", "devuan",
        "deepin", "antix", "sparky", "parrot", "tails", "bodhi", "peppermint",
    }),
}

ETIQUETAS = {
    "debian": "familia Debian/Ubuntu",
    "fedora": "familia Fedora",
    "arch": "familia Arch",
    "otra": "otra distribución Linux",
}

PREFIJOS = {
    "debian": "sudo apt install",
    "fedora": "sudo dnf install",
    "arch": "sudo pacman -S --needed",
}

PAQUETES = {
    "debian": {
        "venv": ("python3-venv",),
        "xcb_cursor": ("libxcb-cursor0",),
        "rclone": ("rclone", "fuse3"),
        "tesseract": ("tesseract-ocr", "tesseract-ocr-spa"),
        "tesseract_spa": ("tesseract-ocr-spa",),
        "ghostscript": ("ghostscript",),
        "firefox": ("firefox",),
        "curl": ("curl",),
        "git": ("git",),
    },
    "fedora": {
        "venv": ("python3",),
        "xcb_cursor": ("xcb-util-cursor",),
        "rclone": ("rclone", "fuse3"),
        "tesseract": ("tesseract", "tesseract-langpack-spa"),
        "tesseract_spa": ("tesseract-langpack-spa",),
        "ghostscript": ("ghostscript",),
        "firefox": ("firefox",),
        "curl": ("curl",),
        "git": ("git",),
    },
    "arch": {
        "venv": ("python",),
        "xcb_cursor": ("xcb-util-cursor",),
        "rclone": ("rclone", "fuse3"),
        "tesseract": ("tesseract", "tesseract-data-spa", "tesseract-data-eng"),
        "tesseract_spa": ("tesseract-data-spa",),
        "ghostscript": ("ghostscript",),
        "firefox": ("firefox",),
        "curl": ("curl",),
        "git": ("git",),
    },
    "otra": {
        "venv": ("python3 (módulo venv)",),
        "xcb_cursor": ("xcb-util-cursor",),
        "rclone": ("rclone", "fuse3"),
        "tesseract": ("tesseract", "idioma español de tesseract"),
        "tesseract_spa": ("idioma español de tesseract",),
        "ghostscript": ("ghostscript",),
        "firefox": ("firefox",),
        "curl": ("curl",),
        "git": ("git",),
    },
}


@dataclass(frozen=True)
class InfoDistro:
    """Familia detectada (``debian``, ``fedora``, ``arch`` u ``otra``) y nombre legible."""

    familia: str
    nombre: str

    @property
    def etiqueta_familia(self):
        return ETIQUETAS.get(self.familia, ETIQUETAS["otra"])


def _leer_os_release(ruta=None):
    """Lee las claves de ``/etc/os-release`` sin dependencias externas."""
    candidatas = [Path(ruta)] if ruta is not None else []
    if not candidatas:
        propia = os.environ.get("PANDEX_OS_RELEASE")
        if propia:
            candidatas.append(Path(propia))
        else:
            candidatas.extend((Path("/etc/os-release"), Path("/usr/lib/os-release")))
    datos = {}
    for archivo in candidatas:
        try:
            texto = archivo.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for linea in texto.splitlines():
            linea = linea.strip()
            if not linea or linea.startswith("#") or "=" not in linea:
                continue
            clave, valor = linea.split("=", 1)
            valor = valor.strip()
            if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in ('"', "'"):
                valor = valor[1:-1]
            datos[clave.strip()] = valor
        break
    return datos


def _familia_por_tokens(tokens):
    for token in tokens:
        limpio = token.strip().lower()
        for familia in ("arch", "fedora", "debian"):
            if limpio in _IDS_FAMILIA[familia]:
                return familia
    return None


def _familia_por_gestores(gestores=None):
    if gestores is None:
        encontrados = {g for g in ("pacman", "dnf5", "dnf", "apt", "apt-get") if shutil.which(g)}
    else:
        encontrados = {str(g).strip().lower() for g in gestores}
    if "pacman" in encontrados:
        return "arch"
    if "dnf5" in encontrados or "dnf" in encontrados:
        return "fedora"
    if "apt" in encontrados or "apt-get" in encontrados:
        return "debian"
    return "otra"


def detectar(os_release=None, gestores=None):
    """Detecta la familia de Linux (``debian``, ``fedora``, ``arch`` u ``otra``) y su nombre."""
    datos = _leer_os_release(os_release)
    nombre = datos.get("PRETTY_NAME") or datos.get("NAME") or "Linux"
    tokens = []
    if datos.get("ID"):
        tokens.extend(datos["ID"].split())
    if datos.get("ID_LIKE"):
        tokens.extend(datos["ID_LIKE"].split())
    familia = _familia_por_tokens(tokens) or _familia_por_gestores(gestores)
    return InfoDistro(familia=familia, nombre=nombre)


def paquetes_para(clave, familia=None):
    """Tupla de paquetes del sistema para ``clave`` en ``familia``."""
    fam = familia or detectar().familia
    tabla = PAQUETES.get(fam, PAQUETES["otra"])
    return tabla.get(clave, (clave,))


def comando_paquetes(claves, familia=None):
    """Arma un único comando de instalación para varias ``claves``, sin paquetes duplicados."""
    fam = familia or detectar().familia
    vistos = []
    for clave in claves:
        for paquete in paquetes_para(clave, familia=fam):
            if paquete not in vistos:
                vistos.append(paquete)
    if not vistos:
        return ""
    prefijo = PREFIJOS.get(fam)
    if prefijo:
        return f"{prefijo} {' '.join(vistos)}"
    return f"instala {', '.join(vistos)} con el gestor de paquetes de tu Linux"


def comando_instalar(clave, familia=None):
    """Comando listo para copiar y pegar que instala ``clave`` en ``familia`` (o la distro actual)."""
    return comando_paquetes((clave,), familia=familia)
