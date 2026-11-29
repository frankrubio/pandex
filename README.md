<p align="center">
  <img src="assets/logo.png" width="104" alt="Logo de Pandex: la cara de Rusty, un panda rojo en pixel art">
</p>

<h1 align="center">Pandex</h1>

<p align="center">
  <b>Rusty, un panda rojo en tu escritorio</b>, baja el material de tus cursos de <b>Canvas</b>,
  lo ordena por semanas, convierte tus PDFs y diapositivas a <b>Markdown</b> y se conecta opcionalmente
  con <b>Google Calendar</b>, <b>IA</b> y personajes de <b>Codex Pets</b>.<br>
  Gratis, liviano y todo en tu PC.
</p>

<p align="center">
  <a href="https://github.com/frankrubio/pandex/actions/workflows/pruebas.yml"><img alt="Pruebas" src="https://github.com/frankrubio/pandex/actions/workflows/pruebas.yml/badge.svg"></a>
  <img alt="Windows 10/11 y Linux" src="https://img.shields.io/badge/Windows%20%7C%20Linux-3B6EA8">
  <img alt="Python 3.12+" src="https://img.shields.io/badge/Python-3.12%2B-3B6EA8">
  <img alt="Licencia MIT" src="https://img.shields.io/badge/licencia-MIT-D97757">
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/mascota-oscuro.png">
    <img src="docs/img/mascota.png" width="720" alt="Rusty saludando, trabajando, contento y avisando un error">
  </picture>
</p>

## Instalar (5 minutos)

Es **un solo Pandex para Windows y Linux**: el mismo código; solo cambia el instalador. Sigue
**solo los pasos de tu sistema** y descárgalo **de una sola forma** (ZIP o git, no las dos).

| Tu sistema | Qué haces |
|---|---|
| **Windows 10 u 11** | [Los pasos de abajo](#en-windows): doble clic en **`instalar.bat`**. |
| **Linux** (Mint, Ubuntu…) | [docs/linux.md](docs/linux.md): `./instalar.sh`. |

**¿Ya lo tienes instalado?** No lo descargues otra vez: usa **clic derecho → Buscar
actualizaciones…**. Si igual instalas una copia en otra carpeta, el instalador trae tu
configuración, deja el acceso directo en la copia nueva y te dice qué carpeta puedes borrar.
¿No sabes si lo tienes dos veces? [Así lo revisas](docs/ayuda.md#tengo-pandex-dos-veces).

El instalador pregunta si quieres **«Convertir a Markdown»** (unos 280 MB). Si no lo usas, di que no: Pandex queda mucho más liviano.

### En Windows

1. **Descarga Pandex:** arriba en esta página, botón verde **Code → Download ZIP**.
   Se guarda en tu carpeta **Descargas** como `pandex-main.zip`.
2. **Desbloquea el ZIP antes de extraerlo** (si no, Windows puede bloquear Pandex):
   - Clic **derecho** sobre `pandex-main.zip` → **Propiedades**.
   - Abajo, en *Seguridad*, marca **☑ Desbloquear** → **Aplicar** → **Aceptar**.
   - ¿No aparece la casilla? Entonces ya está desbloqueado: sigue.
3. **Extráelo:** clic derecho sobre el ZIP → **Extraer todo…** → elige dónde (por ejemplo
   `Documentos`) → **Extraer**. Hazlo ahora: después no muevas la carpeta.
4. **Instálalo:** abre la carpeta `pandex-main` y haz doble clic en **`instalar.bat`**.
   Tarda unos minutos la primera vez y al final deja el acceso directo **Pandex** en tu
   Escritorio.

¿No tienes Python? No hace falta instalarlo: `instalar.bat` te ofrece bajar uno solo para
Pandex (unos 70 MB, dentro de su carpeta, en `.python`; no se instala en Windows ni cambia el
PATH). Comprueba su huella SHA-256 antes de usarlo. Si ya tienes Python 3.12 o más nuevo, usa
el tuyo.

Listo: abre **Pandex** desde el Escritorio.

**Otras formas de descargarlo en Windows** (elige una; todas terminan igual: doble clic en `instalar.bat`):

<details>
<summary><b>Con GitHub Desktop</b> (si te gusta tener una app para tus repositorios)</summary>

1. Instala [GitHub Desktop](https://desktop.github.com/). Iniciar sesión es opcional.
2. **File → Clone repository → URL** y pega `https://github.com/frankrubio/pandex`.
3. Elige la carpeta (*Local path*) y pulsa **Clone**.
4. **Repository → Show in Explorer** y doble clic en `instalar.bat`.

Para actualizar: **Fetch origin → Pull origin**.
</details>

<details>
<summary><b>Clonando con git</b> (si ya usas la terminal)</summary>

```powershell
git clone https://github.com/frankrubio/pandex.git
cd pandex
.\instalar.bat
```

¿No tienes git? `winget install Git.Git`, o desde [git-scm.com](https://git-scm.com/download/win).
Para actualizar: `git pull`, o el menú **Buscar actualizaciones…**
</details>

<details>
<summary><b>Todo desde PowerShell</b> (Python + Pandex con comandos, sin navegador)</summary>

1. Instala Python y **cierra y vuelve a abrir PowerShell** para que lo reconozca:
   ```powershell
   winget install Python.Python.3.13
   ```
2. Descarga Pandex en `Documentos\pandex` e instálalo:
   ```powershell
   $zip = "$env:TEMP\pandex.zip"
   Invoke-WebRequest https://github.com/frankrubio/pandex/archive/refs/heads/main.zip -OutFile $zip
   Expand-Archive $zip "$HOME\Documents" -Force
   Rename-Item "$HOME\Documents\pandex-main" pandex
   Get-ChildItem "$HOME\Documents\pandex" -Recurse | Unblock-File
   cd "$HOME\Documents\pandex"; .\instalar.bat
   ```
</details>

## La primera vez

Rusty aparece en una esquina con un saludo y abre un asistente:

1. Escribe la dirección de tu Canvas (por ejemplo `https://utec.instructure.com`).
2. Inicia sesión como siempre, en la ventana de tu navegador (el predeterminado: Edge, Chrome o
   Firefox; se cambia en Configuración). **Pandex nunca ve tu contraseña.**
3. Elige tus cursos y la carpeta donde guardarlos (te recomendamos una dentro de OneDrive).
4. Elige qué bajar al empezar: todo, desde una semana, o nada.

Nada se escribe en tu PC hasta que pulsas **Terminar**. ¿Quieres ver antes cómo se ve cada
paso? Lee [la guía de la primera vez](docs/ayuda.md#qué-vas-a-ver-la-primera-vez).

## Cómo se usa

- **Clic derecho** sobre Rusty → **Sincronizar Canvas**: baja solo lo nuevo y lo ordena así:
  `Curso / Sem 3 / Material de clase / Clase 3.pdf`. Nunca borra ni pisa nada tuyo.
- **Clic derecho → Convertir a Markdown**: eliges una carpeta y convierte PDF, Word,
  PowerPoint y Excel a `.md`. El explorador te dice qué es material de estudio y qué ya
  convertiste.
- **Clic derecho → Comprimir carpeta**: crea un `.zip` listo para subir a un drive y, si
  tienes Ghostscript, aligera los PDF. Tus archivos originales no se tocan.
- **Clic derecho → Delegar a una IA**: abre un chat rápido estilo ChatGPT Desktop conectado a tu herramienta local (`opencode`, `antigravity`, `claude`, `codex`, `gemini`, `ollama`) o API compatible ([ver guía de IA](docs/guia-ia.md)).
- **Clic derecho → Descargar personajes (Codex Pets)…**: explora y descarga sprites de `codex-pets.net` directo en Pandex sin abrir el navegador.
- **Clic derecho → Configuración**: apariencia, horarios, **Configurar Canvas…** (en *Tareas*), **Conexiones** ([guía de Google Calendar](docs/guia-google-calendar.md) e [IA](docs/guia-ia.md)) y **Extensiones** (tienda segura de plugins con permisos y SHA-256).
- **Clic** sobre Rusty para saludarlo. **Arrástralo** para moverlo.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/menu-oscuro.png">
    <img src="docs/img/menu.png" width="230" alt="El menú del clic derecho">
  </picture>
</p>

## Actualizar

**Clic derecho → Buscar actualizaciones…** Pandex te muestra qué hay de nuevo y se actualiza
cuando pulsas **Actualizar ahora**. Instala solo versiones publicadas y comprueba su huella
(SHA-256) antes de copiar nada. Tus cursos y tu configuración no se tocan, y lo que la versión
nueva ya no usa se aparta a la carpeta de datos.

Si la versión nueva no te convence, en la misma ventana: **Volver a la versión anterior…**. Si no
llega a abrir, Pandex vuelve solo a la anterior y te lo dice.

## Liberar espacio o desinstalar

En **Configuración → Comportamiento**:

- **Liberar espacio…** te muestra cuánto puedes recuperar: paquetes y respaldos que ya no se
  usan, cachés que dejaban versiones anteriores y otras copias de Pandex. Nada se borra sin que
  lo marques.
- **Desinstalar Pandex…** quita todo lo que Pandex creó en tu PC, menos tu carpeta de cursos.
  También con `desinstalar.bat` (Windows) o `./desinstalar.sh` (Linux). Al final, borra a mano
  la carpeta de Pandex.

## Si algo falla

| Qué pasa | Qué hacer |
|---|---|
| Windows bloquea un archivo al abrirlo | Te faltó el paso 3. En PowerShell: `Get-ChildItem "ruta\de\pandex" -Recurse \| Unblock-File`. No desactives el *Control de aplicaciones inteligente*. |
| *"No encontré Chrome"* (u otro navegador) | En Configuración → Tareas → Sincronizar Canvas, elige «El que uso siempre» u otro navegador. |
| Perdí el acceso directo | Windows: doble clic en **`Pandex.pyw`**, dentro de la carpeta. Linux: en la Terminal, `~/pandex/.venv/bin/python ~/pandex/main.py`. Luego, en Pandex: Configuración → Comportamiento → **Crear en el Escritorio**. |
| Empezó otro ciclo | Configuración → Tareas → **Configurar Canvas…** |
| *"🔒 aún sin abrir en Canvas"* | El docente lo programó para más adelante; Pandex lo baja solo cuando se abra. |
| Algo no se bajó o no sé por qué | Clic derecho → **Ver registro**: cada decisión dice el motivo. |

**Más dudas y errores frecuentes** (con lo que significa cada mensaje de Rusty): [docs/ayuda.md](docs/ayuda.md).

**Tu privacidad:** todo pasa en tu PC. Pandex solo se conecta con tu Canvas, con GitHub al
buscar actualizaciones, y con Google Calendar, Codex Pets o tu proveedor de IA únicamente cuando tú
lo activas. Sin servidores propios ni telemetría. Qué guarda y dónde:
[docs/privacidad.md](docs/privacidad.md).

**Guías paso a paso:** [Google Calendar](docs/guia-google-calendar.md) ·
[Conectar una IA](docs/guia-ia.md) · [Crear plugins](docs/crear-plugins.md) ·
[Ayuda y errores frecuentes](docs/ayuda.md).

---

## Para programadores

Pandex es una app **PyQt6** con un núcleo pequeño (la mascota y un motor de tareas) y funciones
enchufables: cada archivo de `tasks/` es una opción del menú.

```
pandex/        núcleo: app, tareas (contrato de plug-ins), ejecutor (hilos), programador (cron),
               actualizar, config
├── ui/        Rusty, globo, tema claro/oscuro y ventanas
├── canvas/    Sincronizar Canvas: cliente, sesión, estructura, destinos, historial
└── markdown/  Convertir a Markdown: clasificador, lote, proceso aparte, navegador
tasks/         los plug-ins (delgados: la lógica vive en pandex/)
tests/         pruebas sin internet (Canvas falso, carpetas temporales)
specs/         qué se va a cambiar y por qué: principios, specs, planes y tareas
herramientas/  íconos, capturas del README y skins/ (personajes en el estilo de Rusty)
```

Una tarea nueva es un archivo en `tasks/`. Aparece en el menú al pulsar **Recargar tareas** (se ve al
activar «Mostrar opciones para programadores» en Configuración → Comportamiento):

```python
class Task:
    id = "hola"
    nombre = "Decir hola"
    icono = "hola"

    def run(self, ctx):          # corre en un hilo aparte: la mascota no se congela
        ctx.decir("¡Hola!")
        return {"ok": True, "resumen": "Saludé."}
```

```bash
# Windows
.venv\Scripts\python.exe -m unittest discover -s tests -t .   # pruebas
.venv\Scripts\python.exe main.py --test                       # abre y se cierra a los 3 s
# Linux
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -t .
QT_QPA_PLATFORM=offscreen .venv/bin/python main.py --test
```

| Para saber… | Lee |
|---|---|
| Qué ve un estudiante la primera vez, dudas y errores frecuentes | [docs/ayuda.md](docs/ayuda.md) |
| El flujo completo, hilos, `config.json` y rendimiento | [docs/arquitectura.md](docs/arquitectura.md) |
| Crear tareas: `ctx`, `preparar`, `configurar`, horarios | [docs/crear-tareas.md](docs/crear-tareas.md) |
| Cómo decide Sincronizar Canvas dónde va cada archivo | [docs/sincronizar-canvas.md](docs/sincronizar-canvas.md) |
| Cómo convierte y clasifica Convertir a Markdown | [docs/convertir-markdown.md](docs/convertir-markdown.md) |
| Cómo contribuir (personas y agentes de IA) | [CONTRIBUTING.md](CONTRIBUTING.md) |
| Las reglas del proyecto y las tareas pendientes, con su spec | [specs/principios.md](specs/principios.md) · [specs/tablero.md](specs/tablero.md) |
| Estilo, nombres, registro, ramas y versiones | [docs/convenciones.md](docs/convenciones.md) |
| Cómo se escriben y corren las pruebas | [docs/pruebas.md](docs/pruebas.md) |
| Qué datos guarda Pandex y con quién habla | [docs/privacidad.md](docs/privacidad.md) |
| Reportar un problema de seguridad | [SECURITY.md](SECURITY.md) |

## Créditos

Hecho por Frank (UTEC) junto con Claude. **Rusty** es obra de
[LuoSKraD](https://codex-pets.net/users/luoskrad) en [Codex Pets](https://codex-pets.net/share/rusty)
(ver [assets/CREDITS.md](assets/CREDITS.md)). Cambios por versión en [CHANGELOG.md](CHANGELOG.md).
Licencia [MIT](LICENSE).
