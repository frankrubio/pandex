"""Carga, tienda, permisos y validación segura de extensiones personales y oficiales."""

import hashlib
import importlib.util
import json
import re
import shutil
import stat
import sys
import tempfile
import zipfile
from pathlib import Path

from .log import get_logger
from .rutas import privado

log = get_logger("pandex.plugins")

ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?$")
_UNIDAD_WIN_RE = re.compile(r"^[A-Za-z]:")

PERMISOS = frozenset({
    "red.departamento",
    "red.google",
    "red.proveedor_ia",
    "datos.tareas",
    "calendario.leer",
    "calendario.escribir",
    "ia.delegar",
    "avisos.locales",
    "almacenamiento.plugin",
})

DESCRIPCION_PERMISOS = {
    "red.departamento": "Conectarse al servicio autorizado de Mi Depa.",
    "red.google": "Conectarse a Google Calendar con OAuth oficial.",
    "red.proveedor_ia": "Conectarse al proveedor de IA configurado.",
    "datos.tareas": "Leer datos de tareas permitidas en Pandex.",
    "calendario.leer": "Consultar eventos de Google Calendar.",
    "calendario.escribir": "Crear o editar eventos en Google Calendar solo con tu confirmación.",
    "ia.delegar": "Enviar tareas al proveedor de IA autorizado.",
    "avisos.locales": "Mostrar avisos locales en Pandex.",
    "almacenamiento.plugin": "Guardar su configuración propia dentro de su carpeta personal.",
}

CATALOGO_OFICIAL = {
    "calendar_google": {
        "id": "calendar_google",
        "nombre": "Google Calendar",
        "version": "1.0.0",
        "entrada": "calendar_google.py",
        "descripcion": "Consulta Google Calendar y crea eventos solo con autorización.",
        "propietario": "frankrubio",
        "licencia": "MIT",
        "permisos": ["red.google", "calendario.leer", "calendario.escribir", "almacenamiento.plugin"],
        "estado": "aprobado",
        "origen": "oficial",
    },
    "ia": {
        "id": "ia",
        "nombre": "Conectar una IA",
        "version": "1.0.0",
        "entrada": "ia.py",
        "descripcion": "Delega tareas a OpenCode, Antigravity u otra IA local o compatible.",
        "propietario": "frankrubio",
        "licencia": "MIT",
        "permisos": ["red.proveedor_ia", "ia.delegar", "almacenamiento.plugin"],
        "estado": "aprobado",
        "origen": "oficial",
    },
}

MAX_PAQUETE = 100 * 1024 * 1024

_MIT_LICENSE = """MIT License

Copyright (c) 2026 frankrubio

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""


class ErrorManifest(ValueError):
    pass


class ErrorPaquete(ValueError):
    pass


class ErrorPermisoPlugin(RuntimeError):
    """Lanzada cuando un plugin intenta usar un permiso no declarado en su manifest.json."""


def _es_ruta_relativa_segura(nombre):
    if not isinstance(nombre, str) or not nombre.strip():
        return False
    normalizado = nombre.replace("\\", "/")
    if normalizado.startswith("/") or _UNIDAD_WIN_RE.match(normalizado):
        return False
    if ".." in Path(normalizado).parts:
        return False
    return True


def _ruta_segura(carpeta, nombre):
    if not _es_ruta_relativa_segura(nombre):
        raise ErrorManifest("La entrada del plugin sale de su carpeta")
    base = carpeta.resolve()
    normalizado = nombre.replace("\\", "/")
    destino = (base / normalizado).resolve()
    if base not in destino.parents and destino != base:
        raise ErrorManifest("La entrada del plugin sale de su carpeta")
    return destino


def _leer_json_dict(ruta):
    ruta = Path(ruta)
    if not ruta.is_file():
        return {}
    try:
        data = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _escribir_json(ruta, data):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_name(f".{ruta.name}.tmp")
    temporal.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temporal.replace(ruta)
    privado(ruta)
    return ruta


def _huella_directorio(carpeta):
    carpeta = Path(carpeta)
    digest = hashlib.sha256()
    archivos = []
    for ruta in carpeta.rglob("*"):
        if not ruta.is_file() or ruta.is_symlink():
            continue
        rel = ruta.relative_to(carpeta)
        if "__pycache__" in rel.parts or rel.suffix in (".pyc", ".pyo") or rel.as_posix() == "estado.json":
            continue
        archivos.append((rel.as_posix(), ruta))
    for rel_posix, ruta in sorted(archivos, key=lambda par: par[0]):
        digest.update(rel_posix.encode("utf-8"))
        digest.update(b"\0")
        digest.update(ruta.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _version_tupla(version):
    base, _, pre = str(version).partition("-")
    nums = tuple(int(p) for p in base.split("."))
    if not pre:
        return (nums, 1, ())
    partes = tuple((0, int(p)) if p.isdigit() else (1, p) for p in pre.split("."))
    return (nums, 0, partes)


def exigir_permiso(manifest, permiso):
    """Verifica que ``permiso`` esté declarado en el manifiesto del plugin (PLG-11)."""
    if not isinstance(manifest, dict):
        raise ErrorPermisoPlugin("El plugin no tiene un manifiesto válido para verificar permisos.")
    declarados = manifest.get("permisos", [])
    if not isinstance(declarados, list) or permiso not in PERMISOS or permiso not in declarados:
        nombre = manifest.get("nombre") or manifest.get("id") or "Este plugin"
        raise ErrorPermisoPlugin(f"«{nombre}» intentó usar «{permiso}» sin declararlo en su manifiesto.")
    return True


def permisos_nuevos(actuales, nuevos):
    """Devuelve los permisos de ``nuevos`` que no estaban en ``actuales`` preservando su orden (PLG-09)."""
    vistos = set(actuales or ())
    salida = []
    for permiso in nuevos or ():
        if permiso not in vistos:
            vistos.add(permiso)
            salida.append(permiso)
    return salida


def archivo_activos(carpeta):
    """Ruta al registro local de plugins activos/desactivados (fuera de config.json y Git)."""
    return Path(carpeta) / "activos.json"


def esta_activo(carpeta, id_plugin):
    """True si el plugin está activo (por defecto True salvo que conste como False)."""
    activos = _leer_json_dict(archivo_activos(carpeta))
    valor = activos.get(id_plugin, True)
    return True if valor is None else bool(valor)


def cambiar_activo(carpeta, id_plugin, activo):
    """Guarda si un plugin está activo o desactivado en ``activos.json`` (PLG-12)."""
    carpeta = Path(carpeta)
    ruta = archivo_activos(carpeta)
    activos = _leer_json_dict(ruta)
    activos[id_plugin] = bool(activo)
    _escribir_json(ruta, activos)
    return bool(activo)


def _archivo_registro(carpeta):
    return Path(carpeta) / "registro.json"


def _registrar_huella(carpeta, id_plugin, version, sha256, origen):
    ruta = _archivo_registro(carpeta)
    registro = _leer_json_dict(ruta)
    registro[id_plugin] = {
        "id": id_plugin,
        "version": version,
        "sha256": sha256,
        "origen": origen,
    }
    _escribir_json(ruta, registro)


def leer_manifest(carpeta):
    """Lee y valida manifest.json sin ejecutar código del paquete."""
    carpeta = Path(carpeta)
    ruta = carpeta / "manifest.json"
    if not ruta.is_file():
        raise ErrorManifest("Falta manifest.json")
    try:
        data = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ErrorManifest(f"manifest.json no es válido: {exc}") from exc
    if not isinstance(data, dict):
        raise ErrorManifest("manifest.json debe ser un objeto JSON")

    for clave in ("id", "nombre", "version", "entrada", "licencia"):
        if not isinstance(data.get(clave), str) or not data[clave].strip():
            raise ErrorManifest(f"Falta o está vacío '{clave}'")
    if not ID_RE.fullmatch(data["id"]):
        raise ErrorManifest("id debe usar letras minúsculas ASCII, números y _")
    if not VERSION_RE.fullmatch(data["version"]):
        raise ErrorManifest("version debe usar semántica x.y.z")
    if "descripcion" in data and data["descripcion"] is not None and not isinstance(data["descripcion"], str):
        raise ErrorManifest("descripcion debe ser texto")
    if "oculto_en_tienda" in data and not isinstance(data["oculto_en_tienda"], bool):
        raise ErrorManifest("oculto_en_tienda debe ser booleano")

    entrada = data["entrada"]
    if not isinstance(entrada, str) or not entrada.lower().endswith(".py"):
        raise ErrorManifest("entrada debe ser un archivo Python")
    ruta_entrada = _ruta_segura(carpeta, entrada)
    if not ruta_entrada.is_file():
        raise ErrorManifest("El archivo de entrada no existe")

    permisos = data.get("permisos", [])
    if not isinstance(permisos, list) or not all(isinstance(p, str) for p in permisos):
        raise ErrorManifest("permisos debe ser una lista")
    desconocidos = set(permisos) - PERMISOS
    if desconocidos:
        raise ErrorManifest("Permisos no reconocidos: " + ", ".join(sorted(desconocidos)))
    data["permisos"] = list(dict.fromkeys(permisos))
    return data


def instalar_zip(ruta_zip, destino):
    """Extrae un paquete con límites y sin rutas de escape."""
    ruta_zip = Path(ruta_zip)
    destino = Path(destino)
    try:
        with zipfile.ZipFile(ruta_zip) as zf:
            archivos = zf.infolist()
            if any(a.file_size < 0 for a in archivos) or sum(a.file_size for a in archivos) > MAX_PAQUETE:
                raise ErrorPaquete("El paquete pesa más de 100 MB")
            destino.mkdir(parents=True, exist_ok=True)
            base = destino.resolve()
            leido_total = 0
            for archivo in archivos:
                if stat.S_ISLNK(archivo.external_attr >> 16):
                    raise ErrorPaquete("El paquete contiene un enlace simbólico no permitido")
                nombre = archivo.filename.replace("\\", "/")
                if not _es_ruta_relativa_segura(nombre):
                    raise ErrorPaquete("El paquete contiene una ruta insegura")
                destino_archivo = (base / nombre).resolve()
                if base not in destino_archivo.parents and destino_archivo != base:
                    raise ErrorPaquete("El paquete contiene una ruta insegura")
                if archivo.is_dir():
                    destino_archivo.mkdir(parents=True, exist_ok=True)
                    continue
                destino_archivo.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(archivo) as origen, destino_archivo.open("wb") as salida:
                    while True:
                        bloque = origen.read(1024 * 1024)
                        if not bloque:
                            break
                        leido_total += len(bloque)
                        if leido_total > MAX_PAQUETE:
                            raise ErrorPaquete("El paquete pesa más de 100 MB")
                        salida.write(bloque)
    except zipfile.BadZipFile as exc:
        raise ErrorPaquete("El archivo no es un ZIP válido") from exc

    return destino


def _instalar_desde_temporal(temporal, carpeta, origen):
    carpeta = Path(carpeta)
    manifest = leer_manifest(temporal)
    sha256 = _huella_directorio(temporal)
    id_plugin = manifest["id"]
    destino = carpeta / id_plugin
    carpeta.mkdir(parents=True, exist_ok=True)

    estado_previo = None
    ruta_estado = destino / "estado.json"
    if ruta_estado.is_file():
        estado_previo = ruta_estado.read_bytes()

    respaldo = carpeta / f".{id_plugin}.respaldo"
    if respaldo.exists():
        shutil.rmtree(respaldo)

    try:
        if destino.exists():
            destino.rename(respaldo)
        shutil.copytree(temporal, destino)
        if estado_previo is not None:
            (destino / "estado.json").write_bytes(estado_previo)
        leer_manifest(destino)
    except Exception:
        if destino.exists():
            shutil.rmtree(destino, ignore_errors=True)
        if respaldo.exists():
            respaldo.rename(destino)
        raise
    else:
        if respaldo.exists():
            shutil.rmtree(respaldo, ignore_errors=True)

    _registrar_huella(carpeta, id_plugin, manifest["version"], sha256, origen)
    return destino, manifest, sha256


def instalar_personal(ruta_zip, carpeta):
    """Instala un ZIP personal validado en una carpeta separada por id."""
    carpeta = Path(carpeta)
    with tempfile.TemporaryDirectory(prefix="pandex-plugin-") as tmp:
        temporal = Path(tmp) / "contenido"
        instalar_zip(ruta_zip, temporal)
        manifest = leer_manifest(temporal)
        if (carpeta / manifest["id"]).exists():
            raise ErrorPaquete("Ya existe un plugin personal con ese id")
        destino, manifest, _sha = _instalar_desde_temporal(temporal, carpeta, "personal")
    log.info("plugin personal instalado: %s", manifest["id"])
    return destino


def revisar_personal(ruta_zip):
    """Valida un ZIP personal y devuelve el manifiesto sin instalarlo."""
    with tempfile.TemporaryDirectory(prefix="pandex-plugin-review-") as tmp:
        temporal = Path(tmp) / "contenido"
        instalar_zip(ruta_zip, temporal)
        return leer_manifest(temporal)


def actualizar_personal(ruta_zip, carpeta):
    """Actualiza un plugin personal validando en temporal y preservando estado.json (PLG-06/PLG-09)."""
    carpeta = Path(carpeta)
    revisar_personal(ruta_zip)
    with tempfile.TemporaryDirectory(prefix="pandex-plugin-update-") as tmp:
        temporal = Path(tmp) / "contenido"
        instalar_zip(ruta_zip, temporal)
        destino, manifest, _sha = _instalar_desde_temporal(temporal, carpeta, "personal")
    log.info("plugin personal actualizado: %s (%s)", manifest["id"], manifest["version"])
    return destino


def descubrir_personales(carpeta):
    """Carga plugins personales activos sin exponer ningún plugin roto al resto de Pandex (PLG-10/PLG-12)."""
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    encontradas = []
    vistos = set()
    for directorio in sorted(p for p in carpeta.iterdir() if p.is_dir() and not p.name.startswith(".")):
        modulo_nombre = None
        try:
            manifest = leer_manifest(directorio)
            pid = manifest["id"]
            if pid in vistos:
                log.warning("plugin personal duplicado '%s'", pid)
                continue
            if not esta_activo(carpeta, pid):
                log.info("plugin personal desactivado '%s', se omite", pid)
                continue
            archivo = _ruta_segura(directorio, manifest["entrada"])
            modulo_nombre = f"pandex_plugin_personal_{pid}"
            spec = importlib.util.spec_from_file_location(modulo_nombre, archivo)
            if spec is None or spec.loader is None:
                raise ErrorManifest("No pude preparar la carga del archivo de entrada")
            modulo = importlib.util.module_from_spec(spec)
            sys.modules[modulo_nombre] = modulo
            spec.loader.exec_module(modulo)
            clase = getattr(modulo, "Task", None)
            if clase is None:
                raise ErrorManifest("El plugin no define la clase Task")
            tarea = clase()
            if getattr(tarea, "id", None) != pid:
                raise ErrorManifest("El id de Task no coincide con manifest.json")
            if not callable(getattr(tarea, "run", None)):
                raise ErrorManifest("El plugin no define run(ctx)")
            tarea.nombre = getattr(tarea, "nombre", None) or manifest["nombre"]
            tarea.descripcion = getattr(tarea, "descripcion", None) or manifest.get("descripcion", "")
            tarea.schedule = getattr(tarea, "schedule", None)
            tarea.icono = getattr(tarea, "icono", None) or "tarea"
            tarea.plugin_personal = True
            tarea.plugin_manifest = manifest
            vistos.add(pid)
            encontradas.append(tarea)
        except Exception as exc:
            if modulo_nombre:
                sys.modules.pop(modulo_nombre, None)
            log.error("no pude cargar el plugin personal %s: %s", directorio.name, exc)
    return encontradas


_CODIGO_CALENDAR = '''class Task:
    id = "calendar_google"
    nombre = "Google Calendar"
    descripcion = "Consulta eventos de Google Calendar."
    icono = "calendario"
    schedule = None
    programable = True

    def run(self, ctx):
        from pathlib import Path
        from pandex import plugins

        manifest = getattr(self, "plugin_manifest", None)
        if manifest is None:
            manifest = plugins.leer_manifest(Path(__file__).resolve().parent)
        plugins.exigir_permiso(manifest, "red.google")
        plugins.exigir_permiso(manifest, "calendario.leer")

        from pandex.calendar_google import consultar_eventos

        try:
            eventos = consultar_eventos()
            lineas = []
            for ev in eventos[:15]:
                titulo = ev.get("summary") or "(Sin título)"
                inicio = (ev.get("start") or {}).get("dateTime") or (ev.get("start") or {}).get("date") or ""
                lineas.append(f"- {titulo} ({inicio})" if inicio else f"- {titulo}")
            return {
                "ok": True,
                "resumen": f"Encontré {len(eventos)} evento(s).",
                "informe": "\\n".join(lineas) if lineas else "No hay eventos próximos.",
            }
        except Exception as exc:
            return {"ok": False, "resumen": str(exc)}
'''

_CODIGO_IA = '''class Task:
    id = "ia"
    nombre = "Delegar a una IA"
    descripcion = "Abre el chat rápido con la IA conectada."
    icono = "ia"
    programable = False

    def preparar(self, ctx):
        from pathlib import Path
        from pandex import plugins
        from pandex.ui import compositor_ia

        manifest = getattr(self, "plugin_manifest", None)
        if manifest is None:
            manifest = plugins.leer_manifest(Path(__file__).resolve().parent)
        plugins.exigir_permiso(manifest, "ia.delegar")
        return compositor_ia.abrir(carpeta=Path(__file__).resolve().parent, manifest=manifest)

    def run(self, ctx):
        import inspect
        from pathlib import Path
        from pandex import plugins

        manifest = getattr(self, "plugin_manifest", None)
        if manifest is None:
            manifest = plugins.leer_manifest(Path(__file__).resolve().parent)
        plugins.exigir_permiso(manifest, "ia.delegar")

        from pandex import credenciales, ia
        from pandex.rutas import PLUGINS_PERSONALES

        carpeta = Path(__file__).resolve().parent
        estado = ia.leer_estado(carpeta)
        if not estado:
            alterno = Path(PLUGINS_PERSONALES) / "ia"
            estado = ia.leer_estado(alterno)
            if estado:
                carpeta = alterno

        proveedor = estado.get("proveedor", "opencode")
        if proveedor == "compatible":
            plugins.exigir_permiso(manifest, "red.proveedor_ia")

        prompt = getattr(ctx, "entrada", None)
        if not isinstance(prompt, str) or not prompt.strip():
            return {"ok": False, "resumen": "Indica qué quieres pedirle a la IA."}

        try:
            crear = getattr(ia, "crear_adaptador_desde_estado", None)
            if callable(crear):
                params = list(inspect.signature(crear).parameters)
                if not params:
                    adaptador = crear()
                elif params[0] in ("carpeta", "ruta", "directorio"):
                    adaptador = crear(carpeta)
                else:
                    adaptador = crear(estado)
            elif proveedor == "compatible":
                endpoint = estado.get("endpoint", "")
                clave = credenciales.leer("ia.compatible.key") or ""
                modelo = estado.get("model", "")
                if not endpoint or not clave:
                    return {"ok": False, "resumen": "Falta el endpoint o la clave API de la IA compatible."}
                adaptador = ia.AdaptadorCompatible(endpoint, clave, modelo)
            else:
                ejecutable = estado.get("ejecutable", "") or proveedor
                adaptador = ia.AdaptadorLocal(proveedor, ejecutable)

            resultado = ia.delegar(prompt, adaptador=adaptador)
        except plugins.ErrorPermisoPlugin:
            raise
        except Exception as exc:
            return {"ok": False, "resumen": str(exc)}

        if not resultado.ok:
            return {"ok": False, "resumen": resultado.error}
        return {"ok": True, "resumen": "La IA respondió.", "informe": resultado.texto}
'''

_GUIA_CALENDAR = """# Guía: Conectar Google Calendar en Pandex

Consulta tus eventos próximos en formato de 12 horas y crea o actualiza recordatorios **siempre con tu confirmación previa**.

## Paso 1: Crear tu credencial OAuth en Google Cloud (una sola vez)

1. Entra a [Google Cloud Console](https://console.cloud.google.com/) e inicia sesión con tu cuenta de Google.
2. Crea un proyecto nuevo (por ejemplo `Pandex Calendar`) o selecciona uno existente.
3. En el menú lateral ve a **APIs y servicios → Biblioteca**, busca **Google Calendar API** y pulsa **Habilitar**.
4. Ve a **APIs y servicios → Pantalla de consentimiento de OAuth**:
   - Elige **Externo** y completa el nombre de la app (`Pandex`) y tu correo.
   - En **Usuarios de prueba**, agrega **tu propio correo de Google** (imprescindible mientras la app esté en modo prueba).
5. Ve a **APIs y servicios → Credenciales → Crear credenciales → ID de cliente de OAuth**:
   - Tipo de aplicación: **App de escritorio** (*Desktop app*).
   - Pulsa **Crear** y luego **Descargar JSON**.

## Paso 2: Importar el JSON y conectar en Pandex

1. Abre **Configuración → Conexiones → Google Calendar**.
2. Pulsa **Importar JSON…** y elige el archivo `.json` que descargaste.
3. Pulsa **Conectar Google**. Se abrirá tu navegador para aceptar el acceso.
4. Al volver a Pandex verás el badge en **Conectado**.

## Privacidad y permisos

- `red.google`: conexión OAuth PKCE únicamente hacia dominios oficiales de Google.
- `calendario.leer`: lectura de tus próximos eventos.
- `calendario.escribir`: crear o editar eventos solo cuando confirmas el diálogo.
- `almacenamiento.plugin`: guarda el `client_id` en `estado.json` (fuera de Git); el `refresh_token` y `client_secret` van al almacén seguro del sistema (`keyring`).

## Problemas frecuentes

- **Error 403 `access_denied`**: te faltó agregar tu correo en **Usuarios de prueba** dentro de la pantalla de consentimiento de OAuth.
- **Quiero desconectar mi cuenta**: pulsa **Desconectar** en *Configuración → Conexiones → Google Calendar*. Borra los tokens locales al instante.
"""

_GUIA_IA = """# Guía: Conectar una IA en Pandex

Usa el chat rápido estilo escritorio desde **Delegar a una IA** (menú de la mascota) o desde **Configuración → Conexiones → Inteligencia artificial**.

## Opción A: Herramienta local (CLI, sin enviar claves a terceros)

1. Instala cualquiera de las CLIs compatibles en tu equipo:
   - `opencode`, `antigravity`, `claude` (Claude Code), `codex`, `gemini` o `ollama`.
2. Abre **Configuración → Conexiones → Inteligencia artificial**.
3. Elige tu herramienta en el selector (en Ollama puedes indicar también el modelo, p. ej. `llama3.2`).
4. Pulsa **Guardar y probar**. Pandex ejecuta el binario directamente sin abrir intérprete de comandos (`shell=False`).

## Opción B: API compatible (OpenAI, Anthropic, Gemini, Groq, DeepSeek, OpenRouter, xAI)

1. Elige **API compatible** en *Configuración → Conexiones → Inteligencia artificial*.
2. Indica el endpoint oficial aprobado (por ejemplo `https://api.openai.com/v1/chat/completions`, `https://api.anthropic.com/v1/messages`, `https://generativelanguage.googleapis.com/v1beta/models`, `https://api.groq.com/openai/v1/chat/completions`).
3. Escribe el modelo y pega tu **Clave API** (se guarda únicamente en el almacén seguro del sistema, nunca en `config.json` ni en Git).
4. Pulsa **Guardar y probar**.

## Uso diario y seguridad

- Abre **Delegar a una IA** desde el menú de la mascota: escribe tu consulta (`Enter` envía, `Shift+Enter` agrega línea) o usa las sugerencias rápidas.
- Puedes cambiar de proveedor en cualquier momento desde la barra superior del chat.
- Pandex bloquea automáticamente pedidos destructivos (`CON-05`) y valida que el endpoint pertenezca a un proveedor aprobado.

## Permisos

- `ia.delegar`: enviar tu consulta al adaptador elegido.
- `red.proveedor_ia`: conectar con el endpoint HTTP aprobado en modo API compatible.
- `almacenamiento.plugin`: guardar el proveedor y modelo elegidos en `estado.json`.
"""

_PLANTILLAS_CONECTORES = {
    "calendar_google": {
        "codigo": _CODIGO_CALENDAR,
        "readme": _GUIA_CALENDAR,
        "changelog": "# Historial\n\n## 1.0.0\n\n- Conector oficial inicial de Google Calendar con OAuth PKCE y guía paso a paso.\n",
    },
    "ia": {
        "codigo": _CODIGO_IA,
        "readme": _GUIA_IA,
        "changelog": "# Historial\n\n## 1.0.0\n\n- Conector oficial con compositor de chat moderno, CLI locales, API compatible y guía paso a paso.\n",
    },
}


def leer_guia(carpeta, id_plugin):
    """Devuelve el contenido Markdown de ``README.md`` de un plugin instalado o del catálogo."""
    carpeta = Path(carpeta)
    ruta = carpeta / id_plugin / "README.md"
    if ruta.is_file():
        try:
            texto = ruta.read_text(encoding="utf-8").strip()
            if texto:
                return texto
        except OSError:
            pass
    plantilla = _PLANTILLAS_CONECTORES.get(id_plugin)
    if plantilla:
        return plantilla.get("readme", "")
    return ""


def _archivos_conector(id_plugin):
    cat = CATALOGO_OFICIAL[id_plugin]
    plantilla = _PLANTILLAS_CONECTORES[id_plugin]
    manifest = {
        "id": cat["id"],
        "nombre": cat["nombre"],
        "version": cat["version"],
        "entrada": cat["entrada"],
        "descripcion": cat["descripcion"],
        "propietario": cat["propietario"],
        "licencia": cat["licencia"],
        "permisos": list(cat["permisos"]),
    }
    return {
        "manifest.json": json.dumps(manifest, ensure_ascii=False, indent=2),
        cat["entrada"]: plantilla["codigo"],
        "README.md": plantilla["readme"],
        "CHANGELOG.md": plantilla["changelog"],
        "LICENSE": _MIT_LICENSE,
    }


def _huella_conector(id_plugin):
    with tempfile.TemporaryDirectory(prefix="pandex-cat-hash-") as tmp:
        temporal = Path(tmp) / id_plugin
        temporal.mkdir(parents=True, exist_ok=True)
        for nombre, contenido in _archivos_conector(id_plugin).items():
            (temporal / nombre).write_text(contenido, encoding="utf-8")
        return _huella_directorio(temporal)


def instalar_del_catalogo(id_plugin, carpeta):
    """Instala o actualiza un conector oficial del catálogo preservando estado.json (PLG-08)."""
    if id_plugin not in CATALOGO_OFICIAL:
        raise ErrorPaquete(f"El plugin «{id_plugin}» no existe en el catálogo oficial.")
    carpeta = Path(carpeta)
    with tempfile.TemporaryDirectory(prefix="pandex-cat-install-") as tmp:
        temporal = Path(tmp) / id_plugin
        temporal.mkdir(parents=True, exist_ok=True)
        for nombre, contenido in _archivos_conector(id_plugin).items():
            (temporal / nombre).write_text(contenido, encoding="utf-8")
        destino, manifest, sha256 = _instalar_desde_temporal(temporal, carpeta, "oficial")
    log.info("plugin del catálogo instalado: %s (%s)", id_plugin, manifest["version"])
    return {
        "id": id_plugin,
        "destino": destino,
        "manifest": manifest,
        "sha256": sha256,
        "version": manifest["version"],
    }


def sembrar_conectores(carpeta):
    """Crea los plugins oficiales (calendar_google, ia) fuera de Git sin sobreescribir los ya instalados."""
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    registro = _leer_json_dict(_archivo_registro(carpeta))
    registro_actualizado = False
    sembrados = []
    for id_plugin in CATALOGO_OFICIAL:
        destino = carpeta / id_plugin
        destino.mkdir(parents=True, exist_ok=True)
        for nombre, contenido in _archivos_conector(id_plugin).items():
            ruta = destino / nombre
            if not ruta.exists():
                ruta.write_text(contenido, encoding="utf-8")
            elif id_plugin == "calendar_google" and nombre.endswith(".py"):
                # la plantilla 1.0.0 forzaba un horario cada 30 min: cargaba APScheduler al arrancar (P5)
                actual = ruta.read_text(encoding="utf-8")
                if 'schedule = "*/30 * * * *"' in actual:
                    ruta.write_text(contenido, encoding="utf-8")
                    registro.pop(id_plugin, None)
            elif id_plugin == "ia" and nombre.endswith(".py"):
                # actualizar el viejo QInputDialog al compositor estilo ChatGPT Desktop
                actual = ruta.read_text(encoding="utf-8")
                if "QInputDialog" in actual:
                    ruta.write_text(contenido, encoding="utf-8")
                    registro.pop(id_plugin, None)
            elif nombre == "README.md":
                # reemplazar el README mínimo inicial por la guía paso a paso completa
                actual = ruta.read_text(encoding="utf-8")
                if "## Paso 1:" not in actual and "## Opción A:" not in actual and len(actual) < 600:
                    ruta.write_text(contenido, encoding="utf-8")
                    registro.pop(id_plugin, None)
        if id_plugin not in registro:
            manifest = leer_manifest(destino)
            registro[id_plugin] = {
                "id": id_plugin,
                "version": manifest["version"],
                "sha256": _huella_directorio(destino),
                "origen": "oficial",
            }
            registro_actualizado = True
        sembrados.append(destino)
    if registro_actualizado:
        _escribir_json(_archivo_registro(carpeta), registro)
    return sembrados


def listar_tienda(carpeta):
    """Combina el catálogo oficial con los plugins instalados en ``carpeta`` (PLG-08/PLG-12)."""
    carpeta = Path(carpeta)
    instalados = {}
    if carpeta.is_dir():
        for directorio in sorted(p for p in carpeta.iterdir() if p.is_dir() and not p.name.startswith(".")):
            try:
                manifest = leer_manifest(directorio)
            except ErrorManifest:
                continue
            instalados[manifest["id"]] = (directorio, manifest)

    registro = _leer_json_dict(_archivo_registro(carpeta))
    salida = []

    for pid, cat in CATALOGO_OFICIAL.items():
        instalado = pid in instalados
        if instalado:
            directorio, manifest = instalados[pid]
            version = manifest["version"]
            nombre = manifest["nombre"]
            descripcion = manifest.get("descripcion") or cat["descripcion"]
            licencia = manifest["licencia"]
            permisos = list(manifest["permisos"])
            activo = esta_activo(carpeta, pid)
            actualizable = _version_tupla(cat["version"]) > _version_tupla(version)
            sha256 = (registro.get(pid) or {}).get("sha256") or _huella_directorio(directorio)
        else:
            version = cat["version"]
            nombre = cat["nombre"]
            descripcion = cat["descripcion"]
            licencia = cat["licencia"]
            permisos = list(cat["permisos"])
            activo = False
            actualizable = False
            sha256 = _huella_conector(pid)
        salida.append({
            "id": pid,
            "nombre": nombre,
            "version": version,
            "version_catalogo": cat["version"],
            "descripcion": descripcion,
            "propietario": cat["propietario"],
            "licencia": licencia,
            "permisos": permisos,
            "instalado": instalado,
            "activo": activo,
            "actualizable": actualizable,
            "oficial": True,
            "estado": cat["estado"],
            "sha256": sha256,
        })

    for pid in sorted(instalados):
        if pid in CATALOGO_OFICIAL:
            continue
        directorio, manifest = instalados[pid]
        if manifest.get("oculto_en_tienda"):
            continue
        sha256 = (registro.get(pid) or {}).get("sha256") or _huella_directorio(directorio)
        salida.append({
            "id": pid,
            "nombre": manifest["nombre"],
            "version": manifest["version"],
            "version_catalogo": "",
            "descripcion": manifest.get("descripcion", ""),
            "propietario": manifest.get("propietario", "Personal"),
            "licencia": manifest["licencia"],
            "permisos": list(manifest["permisos"]),
            "instalado": True,
            "activo": esta_activo(carpeta, pid),
            "actualizable": False,
            "oficial": False,
            "estado": "personal",
            "sha256": sha256,
        })

    return salida
