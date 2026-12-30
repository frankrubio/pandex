#!/usr/bin/env bash
# Detección de la familia de distribución Linux y comandos de instalación sugeridos (spec 019).
# Lo usan instalar.sh y herramientas/python_portatil.sh antes de tener .venv.
# Pandex nunca ejecuta sudo ni instala paquetes del sistema (P2): solo muestra el comando exacto.
# La tabla de paquetes debe coincidir con pandex/linux_distro.py (verificado en tests/test_instaladores.py).

pandex_familia_por_token() {
    case "$1" in
        arch|archlinux|cachyos|manjaro|endeavouros|garuda|artix|arcolinux|steamos|archcraft|rebornos|parabola|hyperbola|blackarch|omarchy)
            echo "arch" ;;
        fedora|rhel|centos|rocky|almalinux|nobara|ultramarine|bazzite|ol|eurolinux|miraclelinux)
            echo "fedora" ;;
        debian|ubuntu|linuxmint|mint|pop|zorin|elementary|mx|kali|neon|kdeneon|raspbian|lmde|devuan|deepin|antix|sparky|parrot|tails|bodhi|peppermint)
            echo "debian" ;;
        *)
            echo "" ;;
    esac
}

pandex_etiqueta_familia() {
    case "${1:-otra}" in
        debian) echo "familia Debian/Ubuntu" ;;
        fedora) echo "familia Fedora" ;;
        arch) echo "familia Arch" ;;
        *) echo "otra distribución Linux" ;;
    esac
}

pandex_detectar_distro() {
    local archivo="" id="" id_like="" pretty="" name="" linea clave valor token fam=""

    if [ -n "${PANDEX_OS_RELEASE:-}" ]; then
        archivo="$PANDEX_OS_RELEASE"
    elif [ -r /etc/os-release ]; then
        archivo="/etc/os-release"
    elif [ -r /usr/lib/os-release ]; then
        archivo="/usr/lib/os-release"
    fi

    if [ -n "$archivo" ] && [ -r "$archivo" ]; then
        while IFS= read -r linea || [ -n "$linea" ]; do
            case "$linea" in
                ""|\#*) continue ;;
                *=*)
                    clave="${linea%%=*}"
                    valor="${linea#*=}"
                    valor="${valor#\"}"
                    valor="${valor%\"}"
                    valor="${valor#\'}"
                    valor="${valor%\'}"
                    case "$clave" in
                        ID) id="$valor" ;;
                        ID_LIKE) id_like="$valor" ;;
                        PRETTY_NAME) pretty="$valor" ;;
                        NAME) name="$valor" ;;
                    esac
                    ;;
            esac
        done < "$archivo"
    fi

    PANDEX_DISTRO_NOMBRE="${pretty:-${name:-Linux}}"

    for token in $id $id_like; do
        token="${token,,}"
        fam="$(pandex_familia_por_token "$token")"
        if [ -n "$fam" ]; then
            break
        fi
    done

    if [ -z "$fam" ]; then
        if command -v pacman >/dev/null 2>&1; then
            fam="arch"
        elif command -v dnf5 >/dev/null 2>&1 || command -v dnf >/dev/null 2>&1; then
            fam="fedora"
        elif command -v apt >/dev/null 2>&1 || command -v apt-get >/dev/null 2>&1; then
            fam="debian"
        else
            fam="otra"
        fi
    fi

    PANDEX_FAMILIA="$fam"
    PANDEX_FAMILIA_ETIQUETA="$(pandex_etiqueta_familia "$fam")"
}

pandex_paquetes_para() {
    local clave="$1" fam="${2:-${PANDEX_FAMILIA:-otra}}"
    case "$fam:$clave" in
        debian:venv) echo "python3-venv" ;;
        debian:xcb_cursor) echo "libxcb-cursor0" ;;
        debian:rclone) echo "rclone fuse3" ;;
        debian:tesseract) echo "tesseract-ocr tesseract-ocr-spa" ;;
        debian:tesseract_spa) echo "tesseract-ocr-spa" ;;
        debian:ghostscript) echo "ghostscript" ;;
        debian:firefox) echo "firefox" ;;
        debian:curl) echo "curl" ;;
        debian:git) echo "git" ;;

        fedora:venv) echo "python3" ;;
        fedora:xcb_cursor) echo "xcb-util-cursor" ;;
        fedora:rclone) echo "rclone fuse3" ;;
        fedora:tesseract) echo "tesseract tesseract-langpack-spa" ;;
        fedora:tesseract_spa) echo "tesseract-langpack-spa" ;;
        fedora:ghostscript) echo "ghostscript" ;;
        fedora:firefox) echo "firefox" ;;
        fedora:curl) echo "curl" ;;
        fedora:git) echo "git" ;;

        arch:venv) echo "python" ;;
        arch:xcb_cursor) echo "xcb-util-cursor" ;;
        arch:rclone) echo "rclone fuse3" ;;
        arch:tesseract) echo "tesseract tesseract-data-spa tesseract-data-eng" ;;
        arch:tesseract_spa) echo "tesseract-data-spa" ;;
        arch:ghostscript) echo "ghostscript" ;;
        arch:firefox) echo "firefox" ;;
        arch:curl) echo "curl" ;;
        arch:git) echo "git" ;;

        otra:venv) echo "python3 (módulo venv)" ;;
        otra:xcb_cursor) echo "xcb-util-cursor" ;;
        otra:rclone) echo "rclone|fuse3" ;;
        otra:tesseract) echo "tesseract|idioma español de tesseract" ;;
        otra:tesseract_spa) echo "idioma español de tesseract" ;;
        otra:ghostscript) echo "ghostscript" ;;
        otra:firefox) echo "firefox" ;;
        otra:curl) echo "curl" ;;
        otra:git) echo "git" ;;

        *) echo "$clave" ;;
    esac
}

pandex_comando_paquetes() {
    local fam="${PANDEX_FAMILIA:-otra}" clave item existe lista=""
    if [ "$fam" = "otra" ]; then
        local sep="" partes=""
        for clave in "$@"; do
            partes="$(pandex_paquetes_para "$clave" "otra")"
            local IFS="|"
            for item in $partes; do
                case "|$lista|" in
                    *"|$item|"*) ;;
                    *)
                        lista="${lista}${sep}${item}"
                        sep=", "
                        ;;
                esac
            done
        done
        [ -n "$lista" ] && echo "instala $lista con el gestor de paquetes de tu Linux"
        return 0
    fi

    local paquetes=""
    for clave in "$@"; do
        for item in $(pandex_paquetes_para "$clave" "$fam"); do
            case " $paquetes " in
                *" $item "*) ;;
                *) paquetes="${paquetes:+$paquetes }$item" ;;
            esac
        done
    done
    [ -z "$paquetes" ] && return 0
    case "$fam" in
        debian) echo "sudo apt install $paquetes" ;;
        fedora) echo "sudo dnf install $paquetes" ;;
        arch) echo "sudo pacman -S --needed $paquetes" ;;
    esac
}

pandex_comando_instalar() {
    pandex_comando_paquetes "$1"
}

pandex_tiene_xcb_cursor() {
    [ "${PANDEX_SIN_LDCONFIG:-}" = "1" ] && return 1
    local ld=""
    for ld in ldconfig /sbin/ldconfig /usr/sbin/ldconfig; do
        if command -v "$ld" >/dev/null 2>&1 || [ -x "$ld" ]; then
            if "$ld" -p 2>/dev/null | grep -q "libxcb-cursor"; then
                return 0
            fi
            break
        fi
    done
    local candidato=""
    for candidato in /usr/lib/libxcb-cursor.so* /usr/lib64/libxcb-cursor.so* /usr/lib/*-linux-gnu/libxcb-cursor.so* /lib/*-linux-gnu/libxcb-cursor.so*; do
        [ -e "$candidato" ] && return 0
    done
    return 1
}
