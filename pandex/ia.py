"""Adaptadores de inteligencia artificial sin shell ni acciones destructivas."""

import json
import os
import re
import shutil
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

from . import credenciales, red, rutas

ENDPOINTS_PERMITIDOS = red.PROVEEDORES_IA

_PREFIJOS_LOCALES = {
    "opencode": ("run",),
    "antigravity": ("agent", "--prompt"),
    "claude": ("-p",),
    "codex": ("exec",),
    "gemini": ("-p",),
}

_PATRONES_DESTRUCTIVOS = (
    re.compile(r"(?:^|[\s;|&`\"'])(?:rm\s+-[a-z]*r[a-z]*f|rm\s+-[a-z]*f[a-z]*r)\b"),
    re.compile(r"\brmdir\s+/s\b"),
    re.compile(r"\bdel\s+(?:/f\s+/s|/s\s+/f)\b"),
    re.compile(r"(?:^|[\s;|&])format\s"),
    re.compile(r"\bmkfs(?:\.[a-z0-9_]+)?\b"),
    re.compile(r"\bshutil\.rmtree\b"),
    re.compile(r"\bos\.remove\b"),
    re.compile(r"\bborrar\s+todo\b"),
)

_RUTAS_PROHIBIDAS = ("/etc/", "/usr/", "c:\\windows", "c:/windows")


class PermisoRequerido(RuntimeError):
    pass


class ResultadoIA:
    def __init__(self, ok, texto="", error=""):
        self.ok = ok
        self.texto = texto
        self.error = error


class AdaptadorLocal:
    """Ejecuta una CLI local con argumentos separados y sin shell."""

    def __init__(self, proveedor, ejecutable="", model=""):
        self.proveedor = proveedor
        self.ejecutable = (ejecutable or "").strip() or (proveedor or "").strip()
        self.model = (model or "").strip()

    def comando(self, prompt):
        """Construye la lista de argumentos sin invocar un intérprete de comandos."""
        exe = (
            self.ejecutable
            if os.path.isabs(self.ejecutable)
            else (shutil.which(self.ejecutable) or self.ejecutable)
        )
        prov = (self.proveedor or "").strip().lower()
        if prov == "ollama":
            return [exe, "run", self.model or "llama3.2", prompt]
        prefijo = _PREFIJOS_LOCALES.get(prov, ())
        return [exe, *prefijo, prompt]

    def responder(self, prompt):
        kwargs = {
            "shell": False,
            "capture_output": True,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "timeout": 300,
            "check": False,
        }
        if rutas.WINDOWS:
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            proc = subprocess.run(self.comando(prompt), **kwargs)
        except FileNotFoundError:
            return ResultadoIA(False, error=f"No encontré «{self.ejecutable}». Instala la CLI y vuelve a probar.")
        except (OSError, subprocess.TimeoutExpired) as exc:
            return ResultadoIA(False, error=str(exc))
        if proc.returncode != 0:
            detalle = (proc.stderr or proc.stdout or "La IA terminó con un error.").strip()
            return ResultadoIA(False, error=detalle[:500])
        return ResultadoIA(True, texto=(proc.stdout or "").strip())


class AdaptadorCompatible:
    """Proveedor HTTP compatible con OpenAI, Anthropic o Google Gemini."""

    def __init__(self, endpoint, api_key, model=""):
        url = (endpoint or "").strip() if isinstance(endpoint, str) else ""
        try:
            red.exigir(url, red.PROVEEDORES_IA)
        except red.ErrorRed as exc:
            raise ValueError("Endpoint no permitido. Usa un proveedor compatible aprobado.") from exc
        self.endpoint = url.rstrip("/")
        self.host = red.host(self.endpoint)
        self.api_key = api_key
        self.model = model

    def _formato(self):
        if self.host == "api.anthropic.com":
            return "anthropic"
        if self.host == "generativelanguage.googleapis.com" and ":generatecontent" in self.endpoint.lower():
            return "gemini"
        return "openai"

    def _construir_solicitud(self, prompt):
        red.exigir(self.endpoint, red.PROVEEDORES_IA)
        formato = self._formato()
        if formato == "anthropic":
            headers = {
                "Content-Type": "application/json",
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
            }
            cuerpo = {
                "model": self.model or "claude-sonnet-4-20250514",
                "max_tokens": 1024,
                "messages": [{"role": "user", "content": prompt}],
            }
        elif formato == "gemini":
            headers = {
                "Content-Type": "application/json",
                "x-goog-api-key": self.api_key,
            }
            cuerpo = {
                "contents": [{"parts": [{"text": prompt}]}],
            }
        else:
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            }
            cuerpo = {
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
            }
        return formato, urllib.request.Request(
            self.endpoint,
            data=json.dumps(cuerpo).encode("utf-8"),
            headers=headers,
            method="POST",
        )

    @staticmethod
    def _extraer_texto(formato, data):
        if formato == "anthropic":
            partes = [
                bloque["text"]
                for bloque in data["content"]
                if isinstance(bloque, dict) and isinstance(bloque.get("text"), str)
                and bloque.get("type", "text") == "text"
            ]
            if not partes:
                raise KeyError("content")
            return "".join(partes)
        if formato == "gemini":
            partes = [
                parte["text"]
                for parte in data["candidates"][0]["content"]["parts"]
                if isinstance(parte, dict) and isinstance(parte.get("text"), str)
            ]
            if not partes:
                raise KeyError("parts")
            return "".join(partes)
        texto = data["choices"][0]["message"]["content"]
        if not isinstance(texto, str):
            raise TypeError("content")
        return texto

    def responder(self, prompt):
        try:
            formato, solicitud = self._construir_solicitud(prompt)
            with urllib.request.urlopen(solicitud, timeout=300) as respuesta:
                data = json.loads(respuesta.read().decode("utf-8"))
        except Exception as exc:
            mensaje = str(exc)
            if isinstance(self.api_key, str) and self.api_key:
                mensaje = mensaje.replace(self.api_key, "[oculto]")
            return ResultadoIA(False, error=mensaje[:500])
        try:
            texto = self._extraer_texto(formato, data)
        except (KeyError, IndexError, TypeError):
            return ResultadoIA(False, error="El proveedor respondió un formato desconocido.")
        return ResultadoIA(True, texto=texto)


def guardar_estado(carpeta, proveedor, ejecutable="", endpoint="", model=""):
    """Guarda la configuración no secreta de la IA en ``estado.json``."""
    carpeta = rutas.carpeta_privada(carpeta)
    estado = {
        "proveedor": proveedor,
        "ejecutable": ejecutable,
        "endpoint": endpoint,
        "model": model,
    }
    archivo = carpeta / "estado.json"
    archivo.write_text(json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8")
    rutas.privado(archivo)
    return estado


def leer_estado(carpeta=None):
    """Lee ``estado.json`` de la carpeta indicada o de la carpeta personal de IA."""
    ruta = Path(carpeta or (rutas.PLUGINS_PERSONALES / "ia")) / "estado.json"
    if not ruta.is_file():
        return {}
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return datos if isinstance(datos, dict) else {}


def crear_adaptador_desde_estado(carpeta=None):
    """Construye el adaptador configurado en ``estado.json``."""
    if carpeta is None:
        carpeta = rutas.PLUGINS_PERSONALES / "ia"
    estado = leer_estado(carpeta)
    proveedor = (estado.get("proveedor") or "opencode").strip()
    model = (estado.get("model") or "").strip()
    if proveedor == "compatible":
        endpoint = (estado.get("endpoint") or "").strip()
        clave = credenciales.leer("ia.compatible.key") or ""
        if not endpoint or not clave:
            raise RuntimeError("Falta el endpoint o la clave API de la IA compatible.")
        return AdaptadorCompatible(endpoint, clave, model)
    ejecutable = (estado.get("ejecutable") or "").strip() or proveedor
    return AdaptadorLocal(proveedor, ejecutable, model=model)


def _es_prompt_destructivo(prompt):
    if not isinstance(prompt, str):
        return False
    texto = prompt.lower()
    if any(ruta in texto for ruta in _RUTAS_PROHIBIDAS):
        return True
    return any(patron.search(texto) for patron in _PATRONES_DESTRUCTIVOS)


def delegar(prompt, puede_escribir=False, autorizado=False, adaptador=None):
    """Delegar texto o una tarea sin permitir operaciones destructivas."""
    if puede_escribir and not autorizado:
        raise PermisoRequerido("Autoriza primero lo que puede cambiar.")
    if _es_prompt_destructivo(prompt):
        raise PermisoRequerido("Pandex bloqueó una acción destructiva o fuera de tu carpeta autorizada.")
    if adaptador is None:
        raise RuntimeError("Conecta una IA antes de delegar una tarea.")
    return adaptador.responder(prompt)
