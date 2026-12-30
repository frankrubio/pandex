# Pandex en Linux

Funciona igual que en Windows, en las **tres familias principales de Linux**:
**Debian/Ubuntu/Mint**, **Fedora** y **Arch/CachyOS**. Las únicas diferencias con Windows son que
OneDrive y Google Drive se conectan con `rclone` y el OCR usa Tesseract.

`instalar.sh` detecta automáticamente tu distribución (sin `sudo` ni cambios globales en tu
sistema) y te muestra el comando exacto si falta alguna librería del sistema.

## Instalar (una sola vez)

Todo se hace en la **Terminal** (`Ctrl+Alt+T`, o desde tu menú de aplicaciones). Cuando abre, ya
estás en tu carpeta personal (`~`, es decir `/home/tu-usuario`). Copia y pega los bloques de tu
familia de Linux.

**¿Ya lo tienes?** Si `ls ~/pandex/main.py` lo encuentra, no lo descargues otra vez: actualízalo
con clic derecho → **Buscar actualizaciones…** (o `cd ~/pandex && git pull`).

### 1. Programas del sistema (según tu Linux)

Pide tu contraseña; da igual en qué carpeta estés. `rclone` y `fuse3` son solo para OneDrive y
Google Drive: si no los vas a usar, puedes quitarlos del comando.

| Familia de Linux | Ejemplos | Comando |
|---|---|---|
| **Debian / Ubuntu** (`apt`) | Ubuntu, Linux Mint, Debian, Pop!_OS, Zorin, LMDE | `sudo apt install python3-venv git libxcb-cursor0 rclone fuse3` |
| **Fedora** (`dnf`) | Fedora Workstation/KDE, Nobara, Rocky, AlmaLinux | `sudo dnf install python3 git xcb-util-cursor rclone fuse3` |
| **Arch** (`pacman`) | Arch Linux, CachyOS, Manjaro, EndeavourOS, Garuda | `sudo pacman -S --needed python git xcb-util-cursor rclone fuse3` |

- **Ubuntu 22.04, Linux Mint 21 o Debian 12 (Python menor que 3.12):** `instalar.sh` te ofrece
  bajar un Python solo para Pandex (unos 105 MB en `~/pandex/.python`, sin `sudo`), comprobado
  con su huella SHA-256.
- **Fedora Atomic (Silverblue, Kinoite, Bazzite):** usa `rpm-ostree install` con los paquetes de
  Fedora, o instala Pandex dentro de un contenedor Toolbx/Distrobox.

### 2. Descargar Pandex (se crea la carpeta `~/pandex`)

```bash
cd ~
git clone https://github.com/frankrubio/pandex.git
```

Conviene clonarlo con `git`: así «Buscar actualizaciones…» actualiza con un clic. ¿Prefieres sin
`git`? Descarga el ZIP (**Code → Download ZIP**), extráelo en tu carpeta personal y renombra
`pandex-main` a `pandex`. También se actualiza solo. Elige **una** de las dos formas para no
quedarte con dos copias (`~/pandex` y `~/pandex-main`).

### 3. Instalar (dentro de la carpeta de Pandex)

```bash
cd ~/pandex
./instalar.sh
```

Si primero quieres ver qué tiene o qué le falta a tu sistema **sin instalar nada**, ejecuta:

```bash
./instalar.sh --revisar
```

Al instalar, te pregunta si quieres **«Convertir a Markdown»** (unos 280 MB más). Si no lo usas,
responde `n`: Pandex queda mucho más liviano y esa opción no aparece en el menú. Puedes añadirla
cuando quieras desde **Configuración → Tareas → Instalar**.

Al final queda **Pandex** en el menú de aplicaciones y en el Escritorio, y si falta algún programa
del sistema te muestra el comando exacto para tu distribución.

## Abrirlo

Desde el menú de aplicaciones (busca «Pandex»), o en la Terminal:

```bash
cd ~/pandex
.venv/bin/python main.py
```

La primera vez te guía para conectar tu Canvas: se abre **tu navegador** (el predeterminado:
Firefox, Chrome o Edge) en una ventana aparte con perfil propio de Pandex (no toca tus pestañas
ni tus contraseñas) para que inicies sesión.

## Dónde queda

Pandex no usa `.deb`, `.rpm`, AUR, Flatpak ni `pip install` global: es solo la carpeta `~/pandex`
con su propio entorno virtual (`.venv`). Nunca pide `sudo` ni instala nada fuera de estos lugares:

| Qué | Dónde |
|---|---|
| Pandex, su Python, tu configuración y el registro | `~/pandex/` (`.venv/`, `config.json`, `logs/`; `.python/` si el instalador bajó un Python) |
| Acceso en el menú de aplicaciones | `~/.local/share/applications/pandex.desktop` |
| Acceso en el Escritorio | `~/Escritorio/pandex.desktop` (o `~/Desktop/pandex.desktop`) |
| Arrancar al iniciar sesión (si lo activas) | `~/.config/autostart/pandex.desktop` |
| Abrirse sola a su hora (si lo activas) | `~/.config/systemd/user/pandex.service` y `pandex.timer` |
| Tu sesión de Canvas e historial | `~/.local/share/Pandex/` |
| Perfil de Firefox (solo con el Firefox de snap) | `~/snap/firefox/common/pandex-perfil/` |

¿Ves dos «Pandex» en el menú o dos carpetas? [¿Tengo Pandex dos veces?](ayuda.md#tengo-pandex-dos-veces)

## Que corra a su hora y se cierre

**Configuración → Comportamiento → «Cerrarse, y abrirse sola a la hora de sus tareas».** Eliges las
horas en **Tareas** (o en «Configurar Canvas…»). A esa hora el sistema abre Pandex, hace la tarea
y se cierra: el resto del día no ocupa memoria. Si a esa hora la PC estaba **apagada o
suspendida**, la hace apenas la prendas.

Funciona con un temporizador de `systemd` de tu usuario. Para ver cuándo toca:

```bash
systemctl --user list-timers pandex.timer
```

Con «Quedarse en el escritorio» (lo de siempre) también se pone al día: lo que se perdió con la
PC apagada se hace al abrir Pandex.

## Lo que cambia frente a Windows

| | Windows | Linux |
|---|---|---|
| Tus datos (sesión, historial) | `%LOCALAPPDATA%\Pandex` | `~/.local/share/Pandex` |
| Acceso directo | `.lnk` | `.desktop` |
| Arrancar con el sistema | Carpeta *Inicio* | `~/.config/autostart` |
| A su hora con la PC apagada | Programador de tareas | temporizador de systemd |
| OCR de PDFs escaneados | El de Windows | Tesseract (opcional) |
| OneDrive y Google Drive | La app del servicio | `rclone`, desde Configuración → OneDrive y Drive |

## OneDrive y Google Drive

En Linux, Pandex conecta OneDrive y Google Drive con **rclone**, un programa libre que los deja
como una carpeta más. Si ya usas `rclone` en tu PC, Pandex detecta tus cuentas activas en modo
solo lectura para reutilizarlas sin duplicar perfiles ni contraseñas.

1. Instala `rclone` y `fuse3` una sola vez:
   - **Debian / Ubuntu / Mint:** `sudo apt install rclone fuse3`
   - **Fedora:** `sudo dnf install rclone fuse3`
   - **Arch / CachyOS / Manjaro:** `sudo pacman -S --needed rclone fuse3`
2. En Pandex: **Configuración → OneDrive y Drive**. Elige una cuenta ya detectada en tu `rclone`,
   o pulsa **Conectar nueva…**, ponle un nombre («UTEC», «Personal») e inicia sesión en tu
   navegador. Pandex nunca ve tu contraseña.
3. En **Configurar Canvas…** elige una carpeta dentro de esa nube. Pandex baja, ordena y
   convierte a Markdown ahí; lo que guarda se sube solo en segundo plano.

Si tu nube no está disponible (sin internet o sesión caducada), Pandex **no sincroniza Canvas** y
te avisa, para no dejar archivos locales creyendo que están en la nube.

- *"Necesitas la aprobación de un administrador"* al iniciar sesión: tu universidad no permite
  apps externas con esa cuenta. Usa tu cuenta personal o pide acceso a TI.
- *"Tu sesión caducó"*: Configuración → OneDrive y Drive → **Quitar** y conéctala de nuevo.
- La carpeta se ve vacía: pulsa **Montar** o **Volver a abrir** en la misma pantalla.
- En Debian/Ubuntu/Mint antiguos, si conectar falla aunque iniciaste sesión bien, tu `rclone` de
  `apt` puede ser viejo (en Mint 22 es la 1.60). Puedes instalar el oficial con:
  `sudo -v ; curl https://rclone.org/install.sh | sudo bash`.
- Antes de apagar la PC justo después de sincronizar, espera un minuto: si no, lo pendiente se
  sube la próxima vez que abras Pandex.

## Opcionales: OCR y aligerar PDFs

- **OCR (Tesseract):** solo si instalaste «Convertir a Markdown», y solo para PDFs escaneados o
  imágenes. Sin él, Pandex convierte todo lo demás y avisa cuáles quedaron sin texto.
- **Ghostscript:** aligera los PDF al usar «Comprimir carpeta» (sin tocar los originales).

| Familia de Linux | OCR (Tesseract + español) | Aligerar PDFs (Ghostscript) |
|---|---|---|
| **Debian / Ubuntu / Mint** | `sudo apt install tesseract-ocr tesseract-ocr-spa` | `sudo apt install ghostscript` |
| **Fedora** | `sudo dnf install tesseract tesseract-langpack-spa` | `sudo dnf install ghostscript` |
| **Arch / CachyOS / Manjaro** | `sudo pacman -S --needed tesseract tesseract-data-spa tesseract-data-eng` | `sudo pacman -S --needed ghostscript` |

## Si algo falla

| Qué pasa | Qué hacer |
|---|---|
| No abre y dice algo de `xcb` o `libxcb-cursor` | Debian/Ubuntu/Mint: `sudo apt install libxcb-cursor0` · Fedora: `sudo dnf install xcb-util-cursor` · Arch/CachyOS: `sudo pacman -S --needed xcb-util-cursor` |
| *"No encontré Firefox"* (u otro navegador) | Debian/Ubuntu/Mint: `sudo apt install firefox` · Fedora: `sudo dnf install firefox` · Arch/CachyOS: `sudo pacman -S --needed firefox`, o elige otro navegador en Configuración → Tareas → Sincronizar Canvas. |
| *"No pude abrir Firefox"* la primera vez | Pandex descarga el driver de tu navegador (3 a 15 MB) la primera vez: revisa tu internet. Si sigue, pásale a quien te ayude el mensaje de «Ver registro». |
| No veo el ícono junto al reloj (GNOME en Ubuntu/Fedora) | GNOME no muestra íconos de bandeja por defecto. Instala la extensión *AppIndicator and KStatusNotifierItem Support*. Mientras tanto, clic derecho sobre la mascota abre el mismo menú. |
| El acceso del Escritorio dice "no confiable" (GNOME / KDE) | En GNOME/Cinnamon: clic derecho → **Permitir lanzar**. En KDE Plasma (CachyOS / Fedora KDE): pulsa **Continuar** la primera vez. |
| No se abre sola a su hora | `systemctl --user list-timers pandex.timer` debe mostrarlo. Si no, vuelve a guardar en Configuración → Comportamiento. |
| Uso Wayland puro (KDE, GNOME, Hyprland, Sway) | Pandex usa XWayland (`xcb`) cuando está activo para que la mascota pueda moverse y quedar siempre encima. Si no tienes XWayland, abre en Wayland nativo (ahí el compositor puede limitar moverla). Puedes forzarlo con `QT_QPA_PLATFORM=wayland .venv/bin/python main.py`. |

## Para programadores

```bash
.venv/bin/python -m pip install ruff
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -t .
QT_QPA_PLATFORM=offscreen .venv/bin/python main.py --test
```

Las dependencias `winrt-*` solo se instalan en Windows. La CI corre en Windows y en Ubuntu.
