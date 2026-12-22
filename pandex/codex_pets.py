"""Cliente directo de Codex Pets (codex-pets.net): catálogo, miniaturas e instalación sin navegador.

Carga solo biblioteca estándar al importarse (sin Pillow ni Qt) para no afectar el arranque
ni la memoria en reposo (P5). Toda petición pasa por ``red.exigir(..., red.CODEX_PETS)``.
"""

import json
import re
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import red, rutas
from .log import get_logger

log = get_logger("pandex.codex_pets")

BASE = "https://codex-pets.net"
TIMEOUT = 15
MAX_CACHE_MINIATURAS = 60
MAX_DESCARGA = 40 * 1024 * 1024
_HEADERS = {"User-Agent": "Pandex"}
_ID_SEGURA_RE = re.compile(r"[^a-zA-Z0-9._-]+")


class ErrorCodexPets(RuntimeError):
    """Error legible al consultar o descargar desde Codex Pets."""


def _entrada(
    ident,
    nombre,
    kind,
    descripcion,
    version_ts,
    likes=0,
    uploaded_at="2026-05-02T00:00:00Z",
):
    base_asset = f"{BASE}/assets/pets/v/{version_ts}/{ident}"
    return {
        "id": ident,
        "displayName": nombre,
        "kind": kind,
        "description": descripcion,
        "spritesheetUrl": f"{base_asset}/spritesheet.webp",
        "posterUrl": f"{base_asset}/poster.webp",
        "previewUrl": f"{base_asset}/preview.webp",
        "downloadUrl": f"{BASE}/api/pets/{ident}/download?v={version_ts}",
        "likeCount": likes,
        "uploadedAt": uploaded_at,
    }


# Catálogo curado de respaldo (32 mascotas reales populares de codex-pets.net) cuando no hay conexión.
DESTACADOS = (
    _entrada(
        "rusty",
        "Rusty",
        "animal",
        "A tiny red panda coding companion with a ringed tail and curious expression.",
        "1777720068012",
        likes=7,
        uploaded_at="2026-05-02T11:07:48Z",
    ),
    _entrada(
        "i-rocky",
        "IRocky",
        "creature",
        "A compact faceless stone spider-like digital pet inspired by the Rocky plush reference, with green mineral glow spots.",
        "1777751907520",
        likes=15,
        uploaded_at="2026-05-02T19:58:27Z",
    ),
    _entrada(
        "guga",
        "咕嘎",
        "person",
        "A rounder and cuter chibi penguin hoodie girl pet with a softer face and friendlier proportions.",
        "1777721201758",
        likes=96,
        uploaded_at="2026-05-02T11:26:41Z",
    ),
    _entrada(
        "clawd",
        "Clawd",
        "creature",
        "A compact Codex pet based on official Claude Code pixel Clawd frames, extracted without stretching.",
        "1777707802295",
        likes=64,
        uploaded_at="2026-05-02T07:43:22Z",
    ),
    _entrada(
        "ferris-rust-crab",
        "Ferris",
        "animal",
        "A cheerful pixel-art Rust crab who scuttles, waves, and helps you stay in the coding flow.",
        "1795096600923",
        likes=12,
        uploaded_at="2026-11-19T13:56:40Z",
    ),
    _entrada(
        "shigure-ui",
        "Shigure Ui",
        "person",
        "A cheerful chibi companion who greets you with her car-edit dance.",
        "1795280405472",
        likes=15,
        uploaded_at="2026-11-21T17:00:05Z",
    ),
    _entrada(
        "gemini-luna",
        "gemini-luna",
        "person",
        "A chibi-style Gemini girl with short, light-blonde hair and red eyes, wearing a blue pinafore dress.",
        "1795004271337",
        likes=10,
        uploaded_at="2026-11-18T12:17:51Z",
    ),
    _entrada(
        "frieren",
        "Frieren",
        "person",
        "Uma pequena maga elfa inspirada na Frieren, calma e curiosa.",
        "1777827355363",
        likes=38,
        uploaded_at="2026-05-03T16:55:55Z",
    ),
    _entrada(
        "anya",
        "Anya",
        "person",
        "A tiny pink-haired telepathic schoolgirl desktop pet in Codex digital pet style.",
        "1777814754484",
        likes=37,
        uploaded_at="2026-05-03T13:25:54Z",
    ),
    _entrada(
        "yorha-sit-2b",
        "YoRHa Sit-2B",
        "person",
        "A calm seated chibi YoRHa-style coding companion with a tiny Emil head perched on her shoulder.",
        "1784498451275",
        likes=53,
        uploaded_at="2026-05-02T13:57:53Z",
    ),
    _entrada(
        "miku",
        "Miku",
        "creature",
        "Based on Hatsune Miku in animated chibi pixel style.",
        "1777756884505",
        likes=53,
        uploaded_at="2026-05-02T21:21:24Z",
    ),
    _entrada(
        "nezu",
        "Nezuko",
        "person",
        "A Nezuko-inspired compact chibi girl sitting on the floor with a laptop on her lap, working quietly.",
        "1784527415972",
        likes=40,
        uploaded_at="2026-05-04T08:00:00Z",
    ),
    _entrada(
        "goku",
        "Goku",
        "person",
        "A cute compact Codex pet based on a spiky-haired orange-gi martial arts hero.",
        "1777711765138",
        likes=40,
        uploaded_at="2026-05-02T08:49:25Z",
    ),
    _entrada(
        "makima",
        "Makima",
        "person",
        "A tiny Codex digital pet inspired by Makima, calm and composed in a simplified black-and-white suit.",
        "1777901560851",
        likes=33,
        uploaded_at="2026-05-04T13:32:40Z",
    ),
    _entrada(
        "roxy-pixel",
        "Roxy Pixel",
        "person",
        "Pixel Roxy mage pet with ornate long staff.",
        "1777748800738",
        likes=34,
        uploaded_at="2026-05-02T19:06:40Z",
    ),
    _entrada(
        "kirby",
        "Kirby",
        "creature",
        "A cheerful round pale pink digital pet with big blue oval eyes, rosy cheeks, and deep red shoes.",
        "1778000704711",
        likes=43,
        uploaded_at="2026-05-05T17:05:04Z",
    ),
    _entrada(
        "pika",
        "Pika",
        "creature",
        "A tiny yellow electric mouse digital pet based on the Pika sprite.",
        "1777753044165",
        likes=36,
        uploaded_at="2026-05-02T20:17:24Z",
    ),
    _entrada(
        "doro",
        "Doro",
        "creature",
        "A tiny white chibi pet with pink hair, purple eyes, and a side rose ribbon.",
        "1777788721643",
        likes=45,
        uploaded_at="2026-05-03T06:12:01Z",
    ),
    _entrada(
        "mammum",
        "Mammum",
        "animal",
        "A fluffy ginger cat with amber eyes and a lavender flower collar.",
        "1795099095623",
        likes=11,
        uploaded_at="2026-11-19T14:38:15Z",
    ),
    _entrada(
        "monthly-salary-cat",
        "Monthly salary cat（月薪猫）",
        "animal",
        "A 1:1 restored animated pet version of the white-and-brown teary cat character.",
        "1780647673803",
        likes=62,
        uploaded_at="2026-06-05T08:21:13Z",
    ),
    _entrada(
        "clippit",
        "Clippy",
        "object",
        "A classic paperclip assistant rebuilt from classic desktop agent animation frames.",
        "1777724908947",
        likes=52,
        uploaded_at="2026-05-02T12:28:28Z",
    ),
    _entrada(
        "dario",
        "Dario",
        "person",
        "A tiny frustrated Codex pet with curly dark hair, black glasses, furrowed brow, and skeptical grimace.",
        "1777693574152",
        likes=62,
        uploaded_at="2026-05-02T03:46:14Z",
    ),
    _entrada(
        "luoxiaohei2d",
        "罗小黑",
        "animal",
        "A tiny black cat Codex companion inspired by Luo Xiaohei, simplified into a cute polished digital pet.",
        "1779932867044",
        likes=48,
        uploaded_at="2026-05-28T01:47:47Z",
    ),
    _entrada(
        "xilian",
        "昔涟",
        "person",
        "来自《崩坏：星穹铁道》的昔涟，温柔、梦幻而坚定的记忆命途少女。",
        "1777838422218",
        likes=44,
        uploaded_at="2026-05-03T20:00:22Z",
    ),
    _entrada(
        "xiaoba",
        "小八",
        "animal",
        "Chiikawa-style Hachiware-inspired Codex pet with blue ear cap, white rounded body, and blush cheeks.",
        "1778314796325",
        likes=33,
        uploaded_at="2026-05-09T08:19:56Z",
    ),
    _entrada(
        "duodong",
        "多栋",
        "creature",
        "多栋，一只活泼可爱的比格犬桌面宠物。",
        "1777900916650",
        likes=35,
        uploaded_at="2026-05-04T13:21:56Z",
    ),
    _entrada(
        "rust-logo",
        "Rust Logo",
        "object",
        "An orange pixel-art Rust gear logo that rocks, hops, and spins as you work.",
        "1795176879966",
        likes=9,
        uploaded_at="2026-11-20T12:14:39Z",
    ),
    _entrada(
        "ikun",
        "鸡哥ikun",
        "animal",
        "A chubby duck-like knight pet with a silver haircut, big eyes, orange beak, and brown backpack.",
        "1777808145845",
        likes=50,
        uploaded_at="2026-05-03T11:35:45Z",
    ),
    _entrada(
        "ricklet",
        "Ricklet",
        "person",
        "A tiny chaotic scientist companion inspired by Rick Sanchez.",
        "1777719179138",
        likes=32,
        uploaded_at="2026-05-02T10:52:59Z",
    ),
    _entrada(
        "apupepe",
        "Pepe",
        "creature",
        "A compact Codex-style green frog pet in a plain blue shirt.",
        "1777725238300",
        likes=31,
        uploaded_at="2026-05-02T12:33:58Z",
    ),
    _entrada(
        "chispa",
        "Chispa",
        "object",
        "A tiny helper robot pet with binocular eyes, tank treads, and clamp arms.",
        "1777714708409",
        likes=31,
        uploaded_at="2026-05-02T09:38:28Z",
    ),
    _entrada(
        "levi",
        "Levi",
        "person",
        "A tiny airborne sword fighter who jumps, spins, and swings twin blades.",
        "1777811763511",
        likes=30,
        uploaded_at="2026-05-03T12:36:03Z",
    ),
    _entrada(
        "doge",
        "Doge",
        "animal",
        "A cute Doge-style Shiba Inu companion for Codex.",
        "1777715762673",
        likes=30,
        uploaded_at="2026-05-02T09:56:02Z",
    ),
)


def _resolver_url(raw):
    texto = str(raw or "").strip()
    if not texto:
        return ""
    if texto.startswith("/") and not texto.startswith("//"):
        return f"{BASE}{texto}"
    if "://" in texto or texto.startswith("//"):
        return urllib.parse.urljoin(f"{BASE}/", texto)
    return f"{BASE}/{texto.lstrip('/')}"


def _pet_id_seguro(pet):
    bruto = str(pet.get("id") or pet.get("displayName") or "mascota").strip()
    limpio = _ID_SEGURA_RE.sub("_", bruto).strip("._-")
    return limpio or "mascota"


_URLOPEN_ORIGINAL = urllib.request.urlopen


class _RedireccionSegura(urllib.request.HTTPRedirectHandler):
    """Valida el destino de cada redirección contra ``red.CODEX_PETS`` antes de seguirla."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        red.exigir(newurl, red.CODEX_PETS)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_RedireccionSegura())


def _leer_respuesta(url, timeout=TIMEOUT, limite=MAX_DESCARGA):
    red.exigir(url, red.CODEX_PETS)
    req = urllib.request.Request(url, headers=_HEADERS)
    abrir = _OPENER.open if urllib.request.urlopen is _URLOPEN_ORIGINAL else urllib.request.urlopen
    with abrir(req, timeout=timeout) as resp:
        final_url = getattr(resp, "geturl", lambda: "")()
        if isinstance(final_url, str) and final_url:
            red.exigir(final_url, red.CODEX_PETS)
        datos = resp.read(limite + 1)
        if len(datos) > limite:
            raise ErrorCodexPets("El archivo de Codex Pets es demasiado grande.")
        headers = getattr(resp, "headers", None)
        tipo = ""
        if headers is not None and hasattr(headers, "get"):
            tipo = str(headers.get("Content-Type") or "").lower()
        return datos, tipo


def buscar_catalogo(query="", kind="all", sort="popular", page=1, page_size=24):
    """Consulta ``https://codex-pets.net/api/pets`` con respaldo sin conexión en ``DESTACADOS``."""
    q = str(query or "").strip()
    categoria = str(kind or "all").strip() or "all"
    orden = str(sort or "popular").strip() or "popular"
    pagina = max(1, int(page or 1))
    tamano = max(1, int(page_size or 24))

    params = {"sort": orden, "page": pagina, "pageSize": tamano}
    if q:
        params["q"] = q
    if categoria != "all":
        params["kind"] = categoria

    url = f"{BASE}/api/pets?{urllib.parse.urlencode(params)}"
    red.exigir(url, red.CODEX_PETS)

    try:
        datos, _tipo = _leer_respuesta(url, timeout=TIMEOUT, limite=4 * 1024 * 1024)
        cuerpo = json.loads(datos.decode("utf-8"))
        if not isinstance(cuerpo, dict) or not isinstance(cuerpo.get("pets"), list):
            raise ValueError("Respuesta inesperada del catálogo de Codex Pets")
        mascotas = list(cuerpo["pets"])
        total = int(cuerpo.get("total", len(mascotas)))
        return {
            "pets": mascotas,
            "total": total,
            "page": int(cuerpo.get("page", pagina)),
            "page_size": int(cuerpo.get("pageSize", tamano)),
            "en_linea": True,
        }
    except (OSError, urllib.error.URLError, ValueError, TimeoutError) as exc:
        log.info("catálogo Codex Pets en respaldo local: %s", exc)
        return _respaldo_local(q, categoria, orden, pagina, tamano)


def _respaldo_local(query, kind, sort, page, page_size):
    q_low = query.lower()
    filtrados = []
    for item in DESTACADOS:
        if kind != "all" and item.get("kind") != kind:
            continue
        if q_low:
            texto = " ".join([
                str(item.get("id", "")),
                str(item.get("displayName", "")),
                str(item.get("description", "")),
                str(item.get("kind", "")),
            ]).lower()
            if q_low not in texto:
                continue
        filtrados.append(dict(item))

    if sort in ("new", "recent", "newest"):
        filtrados.sort(key=lambda p: (str(p.get("uploadedAt", "")), str(p.get("id", ""))), reverse=True)
    elif sort == "views":
        filtrados.sort(key=lambda p: int(p.get("likeCount", 0)), reverse=True)

    total = len(filtrados)
    inicio = (page - 1) * page_size
    fin = inicio + page_size
    return {
        "pets": filtrados[inicio:fin],
        "total": total,
        "page": page,
        "page_size": page_size,
        "en_linea": False,
    }


def cache_miniaturas():
    """Carpeta de caché local de miniaturas dentro de ``rutas.DATOS`` (P3)."""
    return rutas.DATOS / "cache_codex_pets"


def _podar_cache(carpeta, preservar=None):
    archivos = [p for p in carpeta.iterdir() if p.is_file() and not p.name.startswith(".")]
    if len(archivos) <= MAX_CACHE_MINIATURAS:
        return
    archivos.sort(key=lambda p: (p.stat().st_mtime_ns, p.name))
    sobran = len(archivos) - MAX_CACHE_MINIATURAS
    for candidato in archivos:
        if sobran <= 0:
            break
        if preservar is not None and candidato == preservar:
            continue
        try:
            candidato.unlink()
            sobran -= 1
        except OSError:
            pass


def descargar_miniatura(pet, carpeta_cache=None):
    """Descarga y guarda la miniatura ``.webp`` manteniendo máximo 60 archivos en caché (P3)."""
    if not isinstance(pet, dict):
        return None
    url = _resolver_url(pet.get("posterUrl") or pet.get("previewUrl"))
    if not url:
        return None
    red.exigir(url, red.CODEX_PETS)

    carpeta = Path(carpeta_cache) if carpeta_cache is not None else cache_miniaturas()
    rutas.carpeta_privada(carpeta)
    archivo = (carpeta / f"{_pet_id_seguro(pet)}.webp").resolve()
    if archivo.parent != carpeta.resolve():
        return None

    if archivo.is_file() and archivo.stat().st_size > 0:
        return archivo

    try:
        datos, _tipo = _leer_respuesta(url, timeout=10, limite=8 * 1024 * 1024)
        if not datos:
            return None
        import os
        import threading

        temporal = archivo.with_name(f".{archivo.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        temporal.write_bytes(datos)
        temporal.replace(archivo)
        rutas.privado(archivo)
        _podar_cache(carpeta, preservar=archivo)
        return archivo
    except (OSError, urllib.error.URLError, ErrorCodexPets, TimeoutError) as exc:
        log.debug("no pude bajar miniatura de %s: %s", pet.get("id"), exc)
        return None


def _nombre_archivo_descarga(url, datos, content_type):
    ruta_url = urllib.parse.urlsplit(url).path.lower()
    if datos[:4] in (b"PK\x03\x04", b"PK\x05\x06") or "zip" in content_type or ruta_url.endswith(".zip"):
        return "mascota.zip"
    if datos[:8] == b"\x89PNG\r\n\x1a\n" or ruta_url.endswith(".png"):
        return "spritesheet.png"
    if datos[:6] in (b"GIF87a", b"GIF89a") or ruta_url.endswith(".gif"):
        return "spritesheet.gif"
    return "spritesheet.webp"


def descargar_e_instalar(pet, nombre=None, destino=None):
    """Descarga una mascota de Codex Pets y la importa en Pandex. Devuelve ``Importado``."""
    from . import personaje_nuevo
    from .ui import logo, personajes

    if not isinstance(pet, dict):
        raise ErrorCodexPets("Mascota inválida.")

    pet_id = str(pet.get("id") or "").strip()
    display_name = str(nombre or pet.get("displayName") or pet_id or "Mascota").strip()
    carpeta_destino = Path(destino) if destino is not None else Path(personajes.PERSONAJES_PROPIOS)

    raw_download = str(pet.get("downloadUrl") or "").strip()
    raw_sprite = str(pet.get("spritesheetUrl") or "").strip()
    if raw_download:
        url = _resolver_url(raw_download)
    elif raw_sprite:
        url = _resolver_url(raw_sprite)
    elif pet_id:
        url = f"{BASE}/api/pets/{urllib.parse.quote(pet_id, safe='')}/download"
    else:
        raise ErrorCodexPets("Esta mascota no tiene archivo de descarga.")

    red.exigir(url, red.CODEX_PETS)

    try:
        datos, content_type = _leer_respuesta(url, timeout=25, limite=MAX_DESCARGA)
    except (OSError, urllib.error.URLError, TimeoutError) as exc:
        raise ErrorCodexPets(
            f"No pude descargar «{display_name}» desde Codex Pets ({exc}). Revisa tu conexión e intenta otra vez."
        ) from exc

    if not datos:
        raise ErrorCodexPets(f"Codex Pets devolvió un archivo vacío para «{display_name}».")

    with tempfile.TemporaryDirectory(prefix="pandex-codex-") as tmp:
        archivo = Path(tmp) / _nombre_archivo_descarga(url, datos, content_type)
        archivo.write_bytes(datos)
        ocupados = personajes.catalogo()
        hecho = personaje_nuevo.importar(archivo, display_name, destino=carpeta_destino, ocupados=ocupados)

    personajes.recargar()
    if not hecho.ya_estaba:
        try:
            from PyQt6.QtGui import QGuiApplication

            if QGuiApplication.instance() is not None and hecho.ident in personajes.catalogo():
                logo.guardar_ico(hecho.ident)
        except Exception as exc:
            log.debug("no pude generar icono.ico para %s: %s", hecho.ident, exc)
    return hecho
