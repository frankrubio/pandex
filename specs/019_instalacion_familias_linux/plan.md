# 019 · Plan

## Enfoque

1. **Detección compartida sin `sudo` (P2):**
   - `pandex/linux_distro.py`: biblioteca estándar pura, lee `/etc/os-release` y `PATH` para clasificar
     en `debian`, `fedora`, `arch` u `otra`, y arma comandos de instalación individuales o agrupados
     (sin duplicados).
   - `herramientas/distro_linux.sh`: equivalente ligero en bash para `instalar.sh` y
     `herramientas/python_portatil.sh` (que corren antes de tener `.venv`).
   - Prueba automática que valida paridad exacta entre ambas tablas de paquetes.
2. **Instalador amigable (`instalar.sh` y `herramientas/python_portatil.sh`):**
   - Detecta y muestra la distribución y su familia.
   - Agrega `./instalar.sh --revisar` para diagnosticar el equipo sin descargar ni crear archivos.
   - Revisa `libxcb-cursor` con `ldconfig` (incluyendo `/sbin/ldconfig` y `/usr/sbin/ldconfig`) y
     búsqueda directa en rutas estándar de librerías (`/usr/lib*`, `/lib*`).
   - Agrupa lo que falta en un comando copiable para lo necesario y otro para lo opcional, en el
     gestor exacto de la familia.
3. **Mensajes dentro de Pandex:**
   - `pandex/onedrive.py` y `pandex/ui/onedrive.py`: usan `onedrive.comando_instalar()` (basado en
     `linux_distro.comando_instalar("rclone")`).
   - `pandex/markdown/conversion.py`: `OcrTesseract` usa `linux_distro.comando_instalar("tesseract")`
     y `"tesseract_spa"`.
   - `pandex/canvas/navegador.py`: `comando_instalar_linux()` usa
     `linux_distro.comando_instalar("firefox")`.
4. **Wayland puro sin XWayland:**
   - `main.py → preparar_linux()` solo establece `QT_QPA_PLATFORM=xcb` si `WAYLAND_DISPLAY` y
     `DISPLAY` están presentes.
5. **Documentación y plantilla de issues:**
   - `docs/linux.md` reescrito para ser claro y directo en las 3 familias (tabla rápida + pasos
     unificados + sección de notas por escritorio/familia).
   - `README.md`, `docs/ayuda.md`, `docs/arquitectura.md`, `.github/ISSUE_TEMPLATE/error.yml`,
     `CHANGELOG.md` y `pandex/__init__.py`.

## Principios

- **P2 (No toca tu sistema):** Pandex solo lee `/etc/os-release` y `PATH`; nunca llama a `sudo` ni
  instala paquetes globales.
- **P3 (Sin residuos):** `--revisar` no crea archivos ni carpetas; `instalar.sh` mantiene
  `PIP_NO_CACHE_DIR=1` y `--no-compile`.
- **P5 (Liviano):** cero dependencias nuevas.
- **P8 / P9 (Simple):** español de Perú neutro, una responsabilidad por módulo, pruebas sin internet.

## Archivos que se tocan

| Archivo | Cambio |
|---|---|
| `pandex/linux_distro.py` | nuevo: detección de familia Linux y comandos por familia |
| `herramientas/distro_linux.sh` | nuevo: detección y comandos en bash para instaladores |
| `instalar.sh` | soporte multi-familia, `--revisar`, resumen agrupado y detección portable de `libxcb-cursor` |
| `herramientas/python_portatil.sh` | aviso de `curl` adaptado a la familia detectada |
| `pandex/onedrive.py`, `pandex/ui/onedrive.py` | comando de `rclone`/`fuse3` según familia |
| `pandex/markdown/conversion.py` | comando de Tesseract según familia |
| `pandex/canvas/navegador.py` | comando de Firefox según familia |
| `main.py` | `preparar_linux()` seguro en Wayland puro sin `DISPLAY` |
| `tests/test_linux.py`, `tests/test_instaladores.py`, `tests/test_onedrive.py` | pruebas de las 3 familias, `otra`, paridad shell/Python, `--revisar` y `preparar_linux()` |
| `docs/linux.md`, `README.md`, `docs/ayuda.md`, `docs/arquitectura.md` | guía multi-familia y mapa de módulos |
| `.github/ISSUE_TEMPLATE/error.yml` | opciones para Windows y las 3 familias de Linux |
| `CHANGELOG.md`, `pandex/__init__.py` | versión `2.10.0` y resumen de cambios |

## Riesgos

| Riesgo | Qué se hace |
|---|---|
| Desincronización entre `distro_linux.sh` y `linux_distro.py` | Prueba unitaria que compara cada familia y cada clave entre ambos. |
| Pruebas existentes que esperan `apt install` fallan en Arch o Fedora | Actualizar esas pruebas para fijar la familia (y probar las 3 familias + `otra`). |
| `ldconfig` fuera de `PATH` en Debian/Ubuntu | Revisar `ldconfig`, `/sbin/ldconfig`, `/usr/sbin/ldconfig` y `/usr/lib*/libxcb-cursor.so*`. |
