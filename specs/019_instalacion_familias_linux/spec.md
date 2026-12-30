# 019 · Instalación fácil en las 3 familias de Linux (Debian/Ubuntu, Fedora y Arch)

> Estado: terminada  ·  Prefijo de requisitos: `DIS`
> Principios que toca: P2, P3, P7, P8, P9

## Por qué

Pandex ya funciona en Linux, pero `instalar.sh`, `herramientas/python_portatil.sh`, varios mensajes
dentro de la app y `docs/linux.md` asumen Debian/Ubuntu/Linux Mint (`sudo apt install ...`). Quien
usa **Fedora** (o derivados con `dnf`) o **Arch** (Arch Linux, CachyOS, Manjaro, EndeavourOS… con
`pacman`) ve comandos `apt` que no existen en su sistema y nombres de paquete distintos
(`libxcb-cursor0` vs `xcb-util-cursor`, `tesseract-ocr-spa` vs `tesseract-langpack-spa` vs
`tesseract-data-spa`, `python3-venv` vs `python3` / `python`).

Además, en sesiones Wayland puras sin XWayland activo (`WAYLAND_DISPLAY` definido y `DISPLAY` vacío),
`main.py` fuerza `QT_QPA_PLATFORM=xcb`, impidiendo que Pandex abra.

## Qué existe hoy

- [instalar.sh](../../instalar.sh) y [herramientas/python_portatil.sh](../../herramientas/python_portatil.sh)
  instalan `.venv` y Python portátil sin `sudo`, pero los avisos y comandos sugeridos usan `apt`.
- [pandex/onedrive.py](../../pandex/onedrive.py), [pandex/ui/onedrive.py](../../pandex/ui/onedrive.py),
  [pandex/markdown/conversion.py](../../pandex/markdown/conversion.py) y
  [pandex/canvas/navegador.py](../../pandex/canvas/navegador.py) muestran comandos `sudo apt install` fijos.
- [main.py](../../main.py) configura `QT_QPA_PLATFORM=xcb` siempre que `WAYLAND_DISPLAY` existe.
- [docs/linux.md](../../docs/linux.md), [README.md](../../README.md), [docs/ayuda.md](../../docs/ayuda.md)
  y [.github/ISSUE_TEMPLATE/error.yml](../../.github/ISSUE_TEMPLATE/error.yml) se enfocan en Mint/Ubuntu y Windows.

## Requisitos

| Id | Requisito | Se comprueba con |
|---|---|---|
| DIS-01 | `pandex/linux_distro.py` y `herramientas/distro_linux.sh` detectan sin `sudo` la familia de Linux desde `/etc/os-release` (`ID` e `ID_LIKE`) con respaldo por gestor en `PATH`: `debian` (`apt`), `fedora` (`dnf`), `arch` (`pacman`) y `otra`. Nunca ejecutan gestores de paquetes (P2). | `tests/test_linux.py::FamiliasLinux`, `tests/test_instaladores.py::DistroLinuxEnShell` |
| DIS-02 | `pandex/linux_distro.py` y `herramientas/distro_linux.sh` devuelven los mismos nombres de paquetes y comandos exactos para `venv`, `xcb_cursor`, `rclone`, `tesseract`, `tesseract_spa`, `ghostscript`, `firefox`, `curl` y `git` en las 3 familias (`sudo apt install ...`, `sudo dnf install ...`, `sudo pacman -S --needed ...`), y un aviso sin `apt` en `otra`. | `tests/test_instaladores.py::DistroLinuxEnShell::test_tabla_shell_coincide_con_python` |
| DIS-03 | `instalar.sh` muestra la distribución/familia detectada, agrupa al final qué falta (obligatorio y opcional) con comandos exactos listos para copiar y pegar para esa familia, detecta `libxcb-cursor` aunque `ldconfig` esté en `/sbin`, y ofrece `./instalar.sh --revisar` (diagnóstico sin modificar nada ni descargar). `herramientas/python_portatil.sh` sugiere `curl` para la familia detectada. | `tests/test_instaladores.py::DistroLinuxEnShell::test_instalar_revisar_por_familia` |
| DIS-04 | Dentro de Pandex, los avisos de instalación de `rclone`/`fuse3` (`onedrive.py`, `ui/onedrive.py`), Tesseract (`markdown/conversion.py`) y Firefox (`canvas/navegador.py`) usan `linux_distro` para mostrar el comando de la familia actual. | `tests/test_linux.py::OcrConTesseract`, `tests/test_onedrive.py::Conectar::test_sin_rclone_dice_como_instalarlo`, `tests/test_linux.py::FamiliasLinux` |
| DIS-05 | En `main.py`, `preparar_linux()` usa `QT_QPA_PLATFORM=xcb` solo cuando hay XWayland activo (`WAYLAND_DISPLAY` y `DISPLAY`); si hay `WAYLAND_DISPLAY` sin `DISPLAY` no fuerza `xcb` (deja Wayland nativo). | `tests/test_linux.py::PrepararLinux` |
| DIS-06 | `docs/linux.md`, `README.md`, `docs/ayuda.md`, `docs/arquitectura.md` y `.github/ISSUE_TEMPLATE/error.yml` cubren de forma clara las 3 familias (Debian/Ubuntu/Mint, Fedora y Arch/CachyOS). | revisión + `tests/test_principios.py::Documentacion` |

## Escenarios

**DIS-01 / DIS-03 · CachyOS / Arch Linux**
- *Dado* un sistema con `/etc/os-release` de CachyOS (`ID=cachyos`, `ID_LIKE=arch`)
- *Cuando* ejecuta `./instalar.sh --revisar` o `./instalar.sh` y falta `xcb-util-cursor` o `rclone`
- *Entonces* detecta `CachyOS (familia Arch)` y muestra `sudo pacman -S --needed ...` con los nombres de paquete de Arch (`xcb-util-cursor`, `rclone fuse3`, `tesseract tesseract-data-spa tesseract-data-eng`), sin ejecutar `sudo`.

**DIS-01 / DIS-03 · Fedora**
- *Dado* un sistema con `/etc/os-release` de Fedora (`ID=fedora`)
- *Cuando* ejecuta `./instalar.sh --revisar` y faltan paquetes
- *Entonces* detecta `Fedora` (familia Fedora) y muestra `sudo dnf install ...` (`xcb-util-cursor`, `rclone fuse3`, `tesseract tesseract-langpack-spa`).

**DIS-01 / DIS-03 · Debian / Ubuntu / Linux Mint**
- *Dado* un sistema con `/etc/os-release` de Linux Mint (`ID=linuxmint`, `ID_LIKE="ubuntu debian"`)
- *Cuando* ejecuta `./instalar.sh --revisar` y faltan paquetes
- *Entonces* detecta `Linux Mint (familia Debian/Ubuntu)` y muestra `sudo apt install ...` (`libxcb-cursor0`, `rclone fuse3`, `tesseract-ocr tesseract-ocr-spa`).

**DIS-01 · Distribución fuera de las 3 familias**
- *Dado* un sistema como openSUSE o NixOS (sin `apt`, `dnf` ni `pacman`)
- *Cuando* falta una dependencia del sistema
- *Entonces* no muestra `sudo apt install`; indica qué programas necesita instalar con el gestor de su sistema.

**DIS-05 · Wayland puro sin XWayland**
- *Dado* `WAYLAND_DISPLAY=wayland-0` y `DISPLAY` vacío
- *Cuando* `preparar_linux()` corre al arrancar
- *Entonces* no fuerza `QT_QPA_PLATFORM=xcb` (permite que Qt abra en Wayland).

## Fuera de alcance

- Ejecutar `sudo`, `apt`, `dnf` o `pacman` automáticamente desde Pandex o `instalar.sh` (viola P2).
- Publicar paquetes `.deb`, `.rpm`, `PKGBUILD`/AUR o Flatpak.
- Cambiar dependencias Python ni aumentar el peso de Pandex (P5).

## Preguntas abiertas

Ninguna: el diseño sigue los principios P2, P3, P7, P8 y P9.

## Historial

| Fecha | Cambio | Por qué |
|---|---|---|
| 2026-12-30 | Creación de la spec 019 y tarea T019.1 | Frank pidió instalación fácil y documentación para las 3 familias de Linux (Debian/Ubuntu/Mint, Fedora y Arch/CachyOS). |
