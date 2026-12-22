"""Desinstalar Pandex: deja la PC como estaba, salvo la carpeta de tus cursos (RES-07/08/09).

Orden: despertador → arranque automático → accesos directos → OneDrive de Pandex → perfiles
de navegador de snap → carpeta de datos → ``.venv`` y ``.python``. Antes muestra la lista exacta y pide
confirmación; puede conservar tu ``config.json`` para reinstalar. Lo que no se pudo borrar
se lista al final, con su ruta. La carpeta del proyecto se borra a mano (un programa no
puede borrarse a sí mismo mientras corre): se explica cómo.

Desde la terminal (lo usan ``desinstalar.sh`` y ``desinstalar.bat``)::

    python -m pandex.desinstalar            # muestra la lista y pregunta
    python -m pandex.desinstalar --si       # sin preguntar
    python -m pandex.desinstalar --borrar-config --sin-venv
"""

import os
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

from . import inventario
from .log import get_logger
from .rutas import CONFIG_FILE, DATOS, RAIZ, WINDOWS

log = get_logger("pandex.desinstalar")


@dataclass
class Paso:
    nombre: str
    rutas: list = field(default_factory=list)
    accion: object = None  # función extra (p. ej. apagar el temporizador); recibe nada


def _accesos_conocidos():
    from . import accesos

    rutas = [accesos.ruta_inicio(), accesos.carpeta_inicio() / accesos.LEGADO]
    if WINDOWS:
        rutas += [Path.home() / d / f"{accesos.NOMBRE}.lnk" for d in ("Desktop", "Escritorio")]
        rutas += [Path.home() / "OneDrive" / d / f"{accesos.NOMBRE}.lnk" for d in ("Desktop", "Escritorio")]
    else:
        rutas.append(accesos._carpeta_menu() / accesos.DESKTOP)
        escritorio = accesos._carpeta_escritorio()
        if escritorio is not None:
            rutas.append(escritorio / accesos.DESKTOP)
    return rutas


def _perfiles_snap():
    if WINDOWS:
        return []
    return sorted((Path.home() / "snap").glob("*/common/pandex-perfil"))


def _ruta_p3_permitida(ruta, raiz, datos):
    """True solo si ``ruta`` vive dentro de una ubicación autorizada de P3 (sin seguir último symlink)."""
    from . import accesos, despertador

    candidato = Path(os.path.normpath(str(ruta)))
    permitidos = [Path(raiz), Path(datos), accesos.carpeta_inicio()]
    if WINDOWS:
        for d in ("Desktop", "Escritorio"):
            permitidos.append(Path.home() / d)
            permitidos.append(Path.home() / "OneDrive" / d)
    else:
        permitidos.append(accesos._carpeta_menu())
        permitidos.append(despertador._carpeta_systemd())
        escritorio = accesos._carpeta_escritorio()
        if escritorio is not None:
            permitidos.append(escritorio)
        snap = Path.home() / "snap"
        if snap.is_dir():
            permitidos.extend(snap.glob("*/common/pandex-perfil"))
    for base in permitidos:
        try:
            base_norm = Path(os.path.normpath(str(base)))
            if candidato == base_norm or candidato.is_relative_to(base_norm):
                return True
        except (OSError, ValueError):
            continue
    return False


def plan(raiz=RAIZ, conservar_config=True, con_venv=True, borrar_personales=False, datos=None):
    """La lista de pasos, con las rutas que existen de verdad (nada se borra todavía)."""
    from . import despertador, onedrive

    if datos is None:
        datos = DATOS
    anotadas = []
    for d in inventario.todo():
        cruda = Path(d["ruta"])
        if _ruta_p3_permitida(cruda, raiz, datos):
            anotadas.append(cruda)
        else:
            log.warning("desinstalar ignoró ruta fuera de P3 en inventario: %s", cruda)
    pasos = []

    if WINDOWS:  # la tarea programada no es un archivo: se quita siempre (si no existe, no pasa nada)
        pasos.append(Paso("Despertador (tarea programada «Pandex», si la activaste)", [], despertador.quitar))
    else:
        systemd = [despertador._carpeta_systemd() / f"{despertador.NOMBRE}.{e}" for e in ("timer", "service")]
        systemd = [r for r in systemd if r.exists()]
        if systemd:
            pasos.append(Paso("Despertador (abrir Pandex a la hora de sus tareas)", systemd, despertador.quitar))

    accesos_ = {r for r in _accesos_conocidos() + [a for a in anotadas if a.suffix in (".lnk", ".desktop")]}
    pasos.append(Paso("Accesos directos y arranque automático", sorted(r for r in accesos_ if r.exists())))

    if not WINDOWS and onedrive.disponible():
        cuentas = onedrive.cuentas()
        if cuentas:
            def desconectar():
                for cuenta in onedrive.cuentas():
                    onedrive.quitar(cuenta)  # tus archivos siguen en OneDrive
            pasos.append(Paso("Conexiones de OneDrive (tus archivos siguen en la nube)",
                              [Path(c.ruta) for c in cuentas], desconectar))

    perfiles = {*_perfiles_snap(), *(a for a in anotadas if a.name == "pandex-perfil")}
    pasos.append(Paso("Perfil del navegador de Pandex (fuera de la carpeta de datos)",
                      sorted(p for p in perfiles if p.exists())))

    borrables = []
    if datos.exists():
        personal = (datos / "plugins_personales").resolve()
        if borrar_personales:
            borrables.append(datos)
        else:
            if personal.is_dir():
                borrables.extend(
                    ruta for ruta in sorted(datos.iterdir())
                    if ruta.resolve() != personal
                )
            else:
                borrables.append(datos)
    pasos.append(Paso("Datos de Pandex: sesión del navegador, historial de Canvas, respaldos",
                      borrables))
    if not conservar_config or borrar_personales:
        estado_cal = datos / "plugins_personales" / "calendar_google" / "estado.json"
        if (datos / "credenciales.json").exists() or estado_cal.exists():
            def _limpiar_credenciales():
                from . import credenciales

                for clave in ("google.calendar.refresh", "google.calendar.secret"):
                    try:
                        credenciales.borrar(clave)
                    except Exception:
                        pass
            pasos.append(Paso("Credenciales guardadas en el llavero del sistema", [], _limpiar_credenciales))
    if not conservar_config:
        pasos.append(Paso("Tu configuración (config.json)", [p for p in [Path(raiz) / CONFIG_FILE.name] if p.exists()]))
    if con_venv:
        pasos.append(Paso("Entorno de Python de Pandex (.venv y, si lo bajó el instalador, .python)",
                          [p for p in (Path(raiz) / ".venv", Path(raiz) / ".python") if p.exists()]))
    return [p for p in pasos if p.rutas or p.accion]


def _borrar(ruta):
    ruta = Path(ruta)
    if ruta.is_dir() and not ruta.is_symlink() and not os.path.ismount(ruta):
        shutil.rmtree(ruta)
    elif ruta.is_dir() and os.path.ismount(ruta):
        return  # un OneDrive montado: lo desmonta su paso, aquí nunca se borra
    else:
        ruta.unlink(missing_ok=True)


def ejecutar(pasos):
    """Hace los pasos en orden. Sigue aunque algo falle. Devuelve las rutas que quedaron."""
    quedan = []
    for paso in pasos:
        if paso.accion:
            try:
                paso.accion()
            except Exception as exc:
                log.warning("%s: %s", paso.nombre, exc)
        for ruta in paso.rutas:
            if paso.nombre.startswith("Conexiones de OneDrive"):
                try:
                    Path(ruta).rmdir()  # solo si quedó vacía al desmontar
                except OSError:
                    pass
                continue
            try:
                _borrar(ruta)
            except OSError as exc:
                log.warning("no pude borrar %s: %s", ruta, exc)
            if Path(ruta).exists() and not os.path.ismount(ruta):
                quedan.append(Path(ruta))
    log.info("Pandex desinstalado; quedan %d ruta(s)", len(quedan))
    return quedan


def como_borrar_la_carpeta(raiz=RAIZ):
    if WINDOWS:
        return f"Para terminar, borra la carpeta {raiz} (clic derecho → Eliminar)."
    return f"Para terminar, borra la carpeta {raiz}  (en la terminal: rm -rf \"{raiz}\")"


def cerrar_pandex_abierto():
    """Si Pandex está abierto, le pide que se cierre (para poder borrar sus archivos)."""
    try:
        import getpass

        from PyQt6.QtNetwork import QLocalSocket
    except ImportError:
        return False
    socket = QLocalSocket()
    socket.connectToServer(f"Pandex-{getpass.getuser()}")
    if not socket.waitForConnected(300):
        return False
    socket.write(b"salir")
    socket.flush()
    socket.waitForBytesWritten(300)
    socket.disconnectFromServer()
    return True


def _cli(argumentos):
    si = "--si" in argumentos
    con_venv = "--sin-venv" not in argumentos
    conservar = "--borrar-config" not in argumentos
    borrar_personales = "--borrar-plugins-personales" in argumentos
    if not si and Path(RAIZ / CONFIG_FILE.name).exists() and "--borrar-config" not in argumentos:
        respuesta = input(" ¿Conservar tu configuración (config.json) para reinstalar después? [S/n] ")
        conservar = respuesta.strip().lower() not in ("n", "no")
    pasos = plan(RAIZ, conservar, con_venv, borrar_personales)
    print()
    print(" Esto es lo que se va a quitar (tu carpeta de cursos no se toca):")
    for paso in pasos:
        print(f"  • {paso.nombre}")
        for ruta in paso.rutas:
            print(f"      {ruta}")
    if not con_venv:
        print(f"  • Entorno de Python: {RAIZ / '.venv'}")
        if (RAIZ / ".python").exists():
            print(f"  • Python que bajó el instalador: {RAIZ / '.python'}")
    print()
    if not si and input(" ¿Desinstalar Pandex? [s/N] ").strip().lower() not in ("s", "si", "sí", "y", "yes"):
        print(" No toqué nada.")
        return 2
    if cerrar_pandex_abierto():
        import time

        print(" Cerré Pandex, que estaba abierto.")
        time.sleep(2)
    quedan = ejecutar(pasos)
    print()
    print(" Listo: Pandex se desinstaló.")
    if quedan:
        print(" No pude borrar (quizás está en uso; ciérralo y bórralo a mano):")
        for ruta in quedan:
            print(f"   {ruta}")
    if conservar and (RAIZ / CONFIG_FILE.name).exists():
        print(f" Tu configuración quedó en {RAIZ / CONFIG_FILE.name}.")
    return 0


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
