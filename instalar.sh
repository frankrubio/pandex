#!/usr/bin/env bash
# Instala Pandex en Linux (Debian/Ubuntu/Mint, Fedora y Arch/CachyOS): entorno virtual,
# dependencias y el acceso directo. Nunca usa sudo ni toca tu sistema (P2).
# Usa tu navegador para Canvas: Firefox, Chrome o Edge (no descarga otro).
# Uso:  ./instalar.sh             (instala o repara Pandex)
#       ./instalar.sh --revisar   (solo revisa qué falta en tu sistema y muestra los comandos)
set -u
ORIGEN="$(cd "$(dirname "$0")" && pwd)" || exit 1
# pip no guarda copias de los paquetes fuera de Pandex (~/.cache/pip)
export PIP_NO_CACHE_DIR=1

case "$(uname -s 2>/dev/null)" in
    MINGW*|MSYS*|CYGWIN*)
        echo " Estás en Windows: usa instalar.bat (doble clic), no este archivo."
        exit 1 ;;
esac

MODO="instalar"
case "${1:-}" in
    --revisar|--check) MODO="revisar" ;;
    -h|--help)
        echo " Uso: ./instalar.sh            Instala o actualiza el entorno de Pandex"
        echo "      ./instalar.sh --revisar  Revisa qué programas del sistema faltan (sin instalar nada)"
        exit 0 ;;
esac

if [ -f "$ORIGEN/herramientas/distro_linux.sh" ]; then
    # shellcheck source=herramientas/distro_linux.sh
    source "$ORIGEN/herramientas/distro_linux.sh"
    pandex_detectar_distro
else
    PANDEX_FAMILIA="otra"
    PANDEX_DISTRO_NOMBRE="Linux"
    PANDEX_FAMILIA_ETIQUETA="otra distribución Linux"
fi

fallo() { echo; echo " Algo falló. Lee el mensaje de arriba; si no se entiende, abre un issue en GitHub."; exit 1; }

buscar_python() {
    PY=""
    if [ -x "$ORIGEN/.python/bin/python3" ]; then
        PY="$ORIGEN/.python/bin/python3"
    elif [ "${PANDEX_PYTHON:-}" != portatil ]; then
        for c in python3.14 python3.13 python3.12 python3; do
            if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' 2>/dev/null; then
                PY="$c"; break
            fi
        done
    fi
}

buscar_navegador() {
    HAY_NAVEGADOR=""
    for n in firefox firefox-esr google-chrome google-chrome-stable chromium chromium-browser microsoft-edge microsoft-edge-stable; do
        if command -v "$n" >/dev/null 2>&1; then
            HAY_NAVEGADOR="$n"
            break
        fi
    done
}

revisar_sistema() {
    local revisar_ocr="${1:-si}"
    local faltan_necesarios=()
    local faltan_opcionales=()
    local notas_necesarias=()
    local notas_opcionales=()

    buscar_navegador
    if [ -z "$HAY_NAVEGADOR" ]; then
        faltan_necesarios+=("firefox")
        notas_necesarias+=("Navegador (Firefox, Chrome o Edge): necesario para iniciar sesión en Canvas.")
    fi

    if ! pandex_tiene_xcb_cursor; then
        faltan_necesarios+=("xcb_cursor")
        notas_necesarias+=("libxcb-cursor: necesaria para mostrar la ventana de Pandex.")
    fi

    if ! command -v rclone >/dev/null 2>&1 || { ! command -v fusermount3 >/dev/null 2>&1 && ! command -v fusermount >/dev/null 2>&1; }; then
        faltan_opcionales+=("rclone")
        notas_opcionales+=("OneDrive y Drive (Configuración → OneDrive y Drive): rclone y fuse3.")
    fi

    if [ "$revisar_ocr" = "si" ] && ! command -v tesseract >/dev/null 2>&1; then
        faltan_opcionales+=("tesseract")
        notas_opcionales+=("OCR para PDFs escaneados (Convertir a Markdown): Tesseract y español.")
    fi

    if ! command -v gs >/dev/null 2>&1; then
        faltan_opcionales+=("ghostscript")
        notas_opcionales+=("Aligerar PDFs al comprimir carpetas: Ghostscript.")
    fi

    if [ "${#faltan_necesarios[@]}" -gt 0 ]; then
        echo
        echo " AVISO: faltan programas del sistema para que Pandex funcione bien:"
        local nota
        for nota in "${notas_necesarias[@]}"; do
            echo "   - $nota"
        done
        echo "   Instálalos con:  $(pandex_comando_paquetes "${faltan_necesarios[@]}")"
        if [ "$PANDEX_FAMILIA" = "otra" ]; then
            echo "   Referencia:"
            echo "     Debian/Ubuntu/Mint: $(PANDEX_FAMILIA=debian pandex_comando_paquetes "${faltan_necesarios[@]}")"
            echo "     Fedora:             $(PANDEX_FAMILIA=fedora pandex_comando_paquetes "${faltan_necesarios[@]}")"
            echo "     Arch/CachyOS:       $(PANDEX_FAMILIA=arch pandex_comando_paquetes "${faltan_necesarios[@]}")"
        fi
    fi

    if [ "${#faltan_opcionales[@]}" -gt 0 ]; then
        echo
        echo " Opcionales del sistema (instala solo los que vayas a usar):"
        local nota
        for nota in "${notas_opcionales[@]}"; do
            echo "   - $nota"
        done
        echo "   Todo lo opcional:  $(pandex_comando_paquetes "${faltan_opcionales[@]}")"
    fi

    if [ "${#faltan_necesarios[@]}" -eq 0 ] && [ "${#faltan_opcionales[@]}" -eq 0 ]; then
        echo
        echo " Todo lo del sistema está listo (navegador, Qt, OneDrive/Drive, OCR y Ghostscript)."
    fi
}

if [ "$MODO" = "revisar" ]; then
    echo
    echo " ===  Revisión del sistema para Pandex  ==="
    echo " Sistema: $PANDEX_DISTRO_NOMBRE ($PANDEX_FAMILIA_ETIQUETA)"
    buscar_python
    if [ -n "$PY" ]; then
        echo " Python:  $("$PY" --version 2>&1) ($PY)"
        if ! "$PY" -c "import venv, ensurepip" >/dev/null 2>&1; then
            echo " AVISO: falta el módulo venv de Python."
            echo "   Instálalo con:  $(pandex_comando_instalar venv)"
        fi
    else
        echo " Python:  no encontré Python 3.12+ (al instalar te ofreceré el Python portátil en .python)."
    fi
    revisar_sistema "si"
    echo
    echo " Cuando quieras instalar Pandex, ejecuta:  ./instalar.sh"
    echo
    exit 0
fi

cd "$ORIGEN" || exit 1

echo
echo " ===  Instalando Pandex  ==="
echo " Sistema: $PANDEX_DISTRO_NOMBRE ($PANDEX_FAMILIA_ETIQUETA)"
echo

# 1. Python 3.12 o más nuevo. Si no hay, uno solo para Pandex dentro de esta carpeta (.python,
#    PLA-03); si ya lo bajaste antes, se sigue usando. PANDEX_PYTHON=portatil: el portátil sin preguntar.
buscar_python
if [ -z "$PY" ]; then
    [ "${PANDEX_PYTHON:-}" = portatil ] || echo " No encontré Python 3.12 o más nuevo."
    bash herramientas/python_portatil.sh || fallo
    PY=.python/bin/python3
fi

# 2. Entorno virtual propio, para no tocar el Python del sistema. Si no funciona (por ejemplo,
#    moviste la carpeta), se rehace.
if ! .venv/bin/python -c "" >/dev/null 2>&1; then
    echo " Creando el entorno virtual..."
    "$PY" -m venv --clear .venv || { echo " Falta el módulo venv. Instálalo con: $(pandex_comando_instalar venv)"; fallo; }
fi

# 3. Dependencias (lo básico: mascota, tareas y Canvas)
echo " Instalando dependencias: la primera vez tarda unos minutos..."
.venv/bin/python -m pip install --upgrade pip --quiet --no-compile
.venv/bin/python -m pip install -r requirements.txt --quiet --no-compile || fallo

# 4. «Convertir a Markdown» es opcional (unos 280 MB). Se puede añadir después en
#    Configuración → Tareas. Para no preguntar:  PANDEX_MARKDOWN=si ./instalar.sh  (o =no)
if .venv/bin/python -c "import markitdown" >/dev/null 2>&1; then
    QUIERE=si   # ya lo tenías: se actualiza
else
    QUIERE="${PANDEX_MARKDOWN:-}"
    if [ -z "$QUIERE" ]; then
        echo
        read -r -p " ¿Instalar también «Convertir a Markdown» (PDF, Word, PowerPoint a .md; unos 280 MB)? [s/N] " QUIERE
    fi
fi
case "$QUIERE" in
    s|S|si|sí|Si|Sí|SI|y|Y|yes)
        echo " Instalando «Convertir a Markdown»..."
        .venv/bin/python -m pandex.paquetes requirements-markdown.txt || fallo ;;  # sin Magika (PES-10)
    *) echo " Sin «Convertir a Markdown»: Pandex queda más liviano." ;;
esac

# 5. Acceso directo (menú de aplicaciones y Escritorio)
.venv/bin/python -m pandex.accesos || fallo

# 6. Avisos sobre programas y librerías del sistema que pip no puede instalar (P2: sin sudo)
TIENE_MARKDOWN="no"
if .venv/bin/python -c "import markitdown" >/dev/null 2>&1; then
    TIENE_MARKDOWN="si"
fi
revisar_sistema "$TIENE_MARKDOWN"

echo
echo " Listo. Abre Pandex desde el menú de aplicaciones o con:  .venv/bin/python main.py"
echo " La primera vez te va a guiar para conectar tu Canvas."
echo
