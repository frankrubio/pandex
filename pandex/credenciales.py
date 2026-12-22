"""Credenciales fuera de config.json y del repositorio."""

import json
import os

from . import rutas

_SIN_CARGAR = object()
_keyring = _SIN_CARGAR
_permitir_archivo = False


class ErrorCredencial(RuntimeError):
    pass


class SinAlmacenSeguro(ErrorCredencial):
    """No hay un llavero seguro disponible y el usuario aún no autorizó archivo privado."""


def _obtener_keyring():
    global _keyring
    if _keyring is _SIN_CARGAR:
        try:
            import keyring

            _keyring = keyring
        except ImportError:
            _keyring = None
    return _keyring


def _clave(nombre):
    if not isinstance(nombre, str) or not nombre or any(c.isspace() for c in nombre):
        raise ErrorCredencial("Nombre de credencial no válido")
    return nombre


def _ruta_archivo():
    return rutas.DATOS / "credenciales.json"


def _leer_archivo():
    archivo = _ruta_archivo()
    if not archivo.is_file():
        return {}
    rutas.privado(archivo)
    try:
        datos = json.loads(archivo.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return datos if isinstance(datos, dict) else {}


def _escribir_archivo(datos):
    rutas.carpeta_privada(rutas.DATOS)
    archivo = _ruta_archivo()
    temporal = archivo.with_name(archivo.name + ".tmp")
    fd = os.open(temporal, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(datos, fh, ensure_ascii=False, indent=2)
    except BaseException:
        temporal.unlink(missing_ok=True)
        raise
    os.replace(temporal, archivo)
    rutas.privado(archivo)


def _borrar_de_archivo(nombre):
    archivo = _ruta_archivo()
    if not archivo.is_file():
        return
    datos = _leer_archivo()
    if nombre not in datos:
        return
    datos.pop(nombre, None)
    try:
        _escribir_archivo(datos)
    except OSError:
        pass


def tiene_archivo():
    """True si ya existe un respaldo privado autorizado en ``DATOS/credenciales.json``."""
    return _ruta_archivo().is_file()


def almacen_disponible():
    """True si ``keyring`` está disponible con un backend seguro utilizable."""
    modulo = _obtener_keyring()
    if modulo is None:
        return False
    obtener_backend = getattr(modulo, "get_keyring", None)
    if callable(obtener_backend):
        try:
            backend = obtener_backend()
        except Exception:
            return False
        prioridad = getattr(backend, "priority", 0)
        nombre = type(backend).__name__.lower()
        if "fail" in nombre or "null" in nombre or (isinstance(prioridad, (int, float)) and prioridad <= 0):
            return False
    return True


def guardar(nombre, valor, permitir_archivo=None):
    nombre = _clave(nombre)
    if not isinstance(valor, str) or not valor:
        raise ErrorCredencial("La credencial está vacía")
    usar_archivo = _permitir_archivo if permitir_archivo is None else bool(permitir_archivo)
    modulo = _obtener_keyring()
    if modulo is None:
        if not usar_archivo:
            raise SinAlmacenSeguro("Instala el soporte de credenciales seguro y vuelve a conectar.")
    else:
        try:
            modulo.set_password("Pandex", nombre, valor)
            _borrar_de_archivo(nombre)
            return
        except Exception as exc:
            if not usar_archivo:
                raise SinAlmacenSeguro("No pude guardar la credencial en el llavero seguro del sistema.") from exc
    try:
        datos = _leer_archivo()
        datos[nombre] = valor
        _escribir_archivo(datos)
    except Exception as exc:
        raise ErrorCredencial("No pude guardar la credencial en el archivo privado.") from exc


def leer(nombre):
    nombre = _clave(nombre)
    modulo = _obtener_keyring()
    if modulo is not None:
        try:
            valor = modulo.get_password("Pandex", nombre)
            if valor is not None:
                return valor
        except Exception:
            pass
    if not _permitir_archivo and not tiene_archivo():
        return None
    valor = _leer_archivo().get(nombre)
    return valor if isinstance(valor, str) and valor else None


def borrar(nombre):
    nombre = _clave(nombre)
    modulo = _obtener_keyring()
    if modulo is not None:
        try:
            modulo.delete_password("Pandex", nombre)
        except Exception:
            pass
    _borrar_de_archivo(nombre)
