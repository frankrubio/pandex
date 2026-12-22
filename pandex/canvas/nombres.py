"""Reglas de texto compartidas: comparar nombres, limpiarlos y leer semanas."""

import re
import unicodedata
from pathlib import Path

INVALIDOS_WINDOWS = r'<>:"/\|?*'
RE_SEMANA = re.compile(r"(?<![a-z])(?:sem(?:ana)?|week|wk)[\s._-]*(\d{1,2})(?!\d)", re.IGNORECASE)
RE_LAB = re.compile(r"(?<![a-z])lab(?:oratorio|oratory|s)?(?![a-z])")
RE_TEORIA = re.compile(r"(?<![a-z])(?:teor[ií]a|teo|theory|theo|lectures?|lec)(?![a-z])")


def normalizar(texto):
    """Para comparar nombres ignorando tildes, espacios, signos y mayúsculas.

    ``"Teoría"``, ``"teoria"`` y ``"TEORÍA_"`` dan lo mismo: ``"teoria"``.
    """
    texto = unicodedata.normalize("NFKD", str(texto))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", texto.lower())


def palabras(texto):
    """``"Fundamentos_de_Cálculo"`` -> ``["fundamentos", "de", "calculo"]``."""
    texto = unicodedata.normalize("NFKD", str(texto))
    texto = "".join(c for c in texto if not unicodedata.combining(c)).lower()
    return [p for p in re.split(r"[^a-z0-9]+", texto) if p]


_RESERVADOS_WIN = frozenset({
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
})
_CONTROLES_RE = re.compile(r"[\x00-\x1f\x7f]")


def limpiar_nombre(nombre):
    """Quita caracteres de control y lo que Windows no acepta en un nombre."""
    limpio = _CONTROLES_RE.sub("", str(nombre))
    limpio = "".join("-" if c in INVALIDOS_WINDOWS else c for c in limpio)
    limpio = limpio.replace("\t", " ").strip().rstrip(".")
    if not limpio or limpio in (".", ".."):
        return "sin_nombre"
    base = Path(limpio).stem
    if base.upper() in _RESERVADOS_WIN:
        limpio = f"_{limpio}"
    return limpio


# Carpetas nuevas (spec 008). Las que ya tienes nunca se renombran.
#
# - ``"guiones_bajos"`` (lo predeterminado, si no tienes un estilo): sin espacios, tildes,
#   ñ ni signos; solo letras, números y «_». ``Diseño: Teoría`` -> ``Diseno_Teoria``.
# - ``"propio"``: tal como lo tienes (``Sem 8``, ``Teoría``); solo se cambian los signos
#   que Windows no acepta. El asistente lo elige si leyó tu estilo en carpetas que ya tenías.
#
# La carpeta de cada curso siempre va en «guiones_bajos» (``nombre_de_curso``): es la ruta de
# la que cuelga todo, y las tildes ahí suelen dar problemas de permisos y de sincronización.
ESTILOS = ("guiones_bajos", "propio")
ESTILO_CARPETAS = "guiones_bajos"  # lo fija ``Sincronizacion`` o el asistente al empezar


def sin_tildes(texto):
    """``"Diseño Teoría"`` -> ``"Diseno Teoria"``."""
    texto = unicodedata.normalize("NFKD", str(texto))
    return unicodedata.normalize("NFC", "".join(c for c in texto if not unicodedata.combining(c)))


def en_guiones_bajos(nombre):
    """``"Física I (Lab.)"`` -> ``"Fisica_I_Lab"``: solo letras, números y «_»."""
    texto = re.sub(r"[^A-Za-z0-9]+", "_", sin_tildes(nombre)).strip("_")
    return texto or "carpeta"


def nombre_de_carpeta(nombre, estilo=None):
    """El nombre con que se crea una carpeta nueva dentro de un curso."""
    if (estilo or ESTILO_CARPETAS) == "propio":
        return limpiar_nombre(nombre)
    return en_guiones_bajos(nombre)


def nombre_de_curso(nombre):
    """La carpeta de un curso nuevo: siempre en guiones bajos, tengas el estilo que tengas."""
    return en_guiones_bajos(nombre)


def estilo_de(params):
    """El estilo de carpetas de una configuración de Canvas.

    Lo que dice ``estilo_carpetas`` manda. Sin él, quien ya tenía cursos configurados antes
    de esta opción sigue con los nombres que tiene (``propio``) para no mezclar estilos
    dentro de un curso; ``carpetas_sin_tildes: false`` (la opción anterior) también.
    Quien empieza de cero usa ``guiones_bajos``.
    """
    estilo = params.get("estilo_carpetas")
    if estilo in ESTILOS:
        return estilo
    if params.get("carpetas_sin_tildes") is False or (params.get("cursos") and params.get("destino")):
        return "propio"
    return "guiones_bajos"


def separar_extension(nombre_real):
    """La extensión de verdad, sacada del nombre del archivo en Canvas.

    No se puede confiar en ``Path(titulo).suffix``: muchos títulos traen puntos en
    medio (``"Olcina, J., (2011). MEGACIUDADES…"``) y Python los toma como extensión.
    """
    sufijo = Path(nombre_real or "").suffix
    return sufijo if re.fullmatch(r"\.[A-Za-z0-9]{1,6}", sufijo) else ""


def nombre_destino(titulo, nombre_real, limite=200):
    """El nombre que muestra Canvas en el módulo, con la extensión correcta garantizada."""
    base = limpiar_nombre(titulo) if titulo and titulo.strip() else (limpiar_nombre(nombre_real) if nombre_real else "")
    ext = separar_extension(nombre_real)
    if ext and not base.lower().endswith(ext.lower()):
        base += ext
    if len(base) > limite:  # Windows no acepta rutas muy largas
        base = base[: limite - len(ext)].strip().rstrip(".") + ext
    return base


def numero_de_semana(texto):
    """``"Semana 7"`` -> 7, ``"Week 03 - Intro"`` -> 3, ``"Sílabo"`` -> None."""
    encontrado = RE_SEMANA.search(texto or "")
    return int(encontrado.group(1)) if encontrado else None


def es_laboratorio(nombre_curso):
    """«Laboratorio 14» o «Lab. 11» como palabra; no el «lab» de «colaborativo»."""
    return RE_LAB.search(str(nombre_curso).lower()) is not None


def es_teoria(nombre_curso):
    """«Teoría 1», «Teo. 1», «Theory 1» o «Lecture 1» como palabra."""
    return RE_TEORIA.search(str(nombre_curso).lower()) is not None
