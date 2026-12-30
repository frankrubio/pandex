# Arquitectura

Pandex es una aplicación PyQt6 pequeña con un núcleo genérico (la mascota y un motor de
tareas) y funciones enchufables (*plug-ins*) en `tasks/`. El núcleo no sabe nada de Canvas
ni de Markdown: solo descubre tareas, las ejecuta sin congelar la interfaz y muestra lo que
devuelven.

## Mapa del código

| Módulo | Responsabilidad |
|---|---|
| `main.py` | Punto de entrada: instancia única, traducción de Qt al español, ícono. |
| `pandex/app.py` | `PandexApp`: une mascota, menú, bandeja, ejecutor y reloj; abre el asistente la primera vez. |
| `pandex/tareas.py` | El contrato de los plug-ins: `descubrir()` y `TaskContext` (el `ctx`). |
| `pandex/plugins.py` | Manifiestos, paquetes y plugins personales separados de `config.json` y del repositorio. |
| `pandex/credenciales.py` | Credenciales en el almacén seguro del sistema, nunca en Git ni `config.json`. |
| `pandex/calendar_google.py` | OAuth PKCE y API oficial de Google Calendar con acciones confirmadas. |
| `pandex/codex_pets.py` | Cliente directo de Codex Pets (`codex-pets.net`): catálogo, caché de miniaturas e instalación sin navegador. |
| `pandex/ejecutor.py` | `Ejecutor`: corre una tarea a la vez en un `QThread`. |
| `pandex/programador.py` | `Programador`: dispara tareas con horario cron (APScheduler). |
| `pandex/config.py` | `Config`: `config.json` con valores por defecto y guardado atómico. Si el archivo está dañado, abre con la última copia buena (`DATOS/config-ultima-buena.json`) o con los valores de fábrica. |
| `pandex/rutas.py` | Dónde vive cada cosa (proyecto y `%LOCALAPPDATA%\Pandex`); `privado()`: en Linux, carpetas 0700 y archivos 0600. |
| `pandex/vuelta.py` | El punto de vuelta de la última actualización (`DATOS/actualizacion.json`): «Volver a la versión anterior» y la vuelta automática si la versión nueva no abre. Solo biblioteca estándar. |
| `pandex/log.py` | `logs/pandex.log`, rotativo, con filtro que tapa cookies y tokens (`[oculto]`). |
| `pandex/red.py` | Los únicos hosts a los que Pandex pide algo: tu Canvas y GitHub (spec 004, PRI-04). |
| `pandex/errores.py` | Red de seguridad: un error que nadie atrapó (en la interfaz o en un hilo) va al registro y la mascota avisa; Pandex no se cierra (spec 011). |
| `pandex/pendientes.py` | Qué tarea programada se perdió (PC apagada o suspendida) y hay que hacer ya. Sin Qt. |
| `pandex/despertador.py` | Modo «a la hora»: temporizador de systemd (Linux) o tarea programada (Windows) que lanza `main.py --pendientes`. |
| `pandex/extras.py` | Funciones opcionales (hoy, «Convertir a Markdown» = `requirements-markdown.txt`): instalar y quitar. |
| `pandex/inventario.py` | Lo que Pandex crea fuera de sus carpetas (accesos, despertador, perfiles de snap), anotado en `DATOS/inventario.json` para poder quitarlo. |
| `pandex/desinstalar.py` | Desinstalar: lista exacta, confirmación y borrado en orden (despertador → accesos → OneDrive → datos → `.venv`). Lo usan `desinstalar.sh`, `desinstalar.bat` y Configuración. Nunca toca la carpeta de cursos. |
| `pandex/limpieza.py` | «Liberar espacio»: lo que sobra y cuánto pesa. Lo de Pandex (paquetes huérfanos, respaldos de más) se limpia solo al estrenar una versión; lo de fuera (cachés viejas, otras copias de Pandex) se pregunta en `ui/limpieza.py`. |
| `pandex/paquetes.py` | Todo `pip` pasa por aquí: sin caché ni `.pyc` de sobra; `huerfanos()` dice qué paquetes ya no pide nadie (se quitan al actualizar). |
| `pandex/onedrive.py` | Solo fuera de Windows (Linux): adapta en modo solo lectura remotos activos y carpetas reales del `rclone` del usuario (`onedrive` y `drive`) sin duplicar perfiles ni montarlos al arrancar, o conecta cuentas propias; `asegurar()` monta bajo demanda solo cuando una tarea usa esa carpeta. La pantalla está en `pandex/ui/onedrive.py`. |
| `pandex/linux_distro.py` | Detecta la familia de distribución Linux (`debian`, `fedora`, `arch` u `otra`) desde `/etc/os-release` y `PATH` sin usar `sudo`, para mostrar los comandos exactos de instalación (spec 019). |
| `pandex/accesos.py` | Accesos directos de Windows (Escritorio y arranque) y su ícono. |
| `pandex/horas.py` | Horas y fechas para el usuario, en formato de 12 horas (*7:05 p. m.*). |
| `pandex/personaje_nuevo.py` | «Añadir personaje…»: convierte una imagen o un GIF en un personaje (Pillow, solo al usarlo). |
| `pandex/comprimir.py` | «Comprimir carpeta»: crea el `.zip` y, si hay Ghostscript, aligera los PDF (los originales no se tocan). |
| `pandex/ui/` | `mascota.py` (la ventana, estática), `personajes.py` (el catálogo de `assets/personajes/`), `logo.py` (el logo y los íconos), `globo.py`, `tema.py` (paleta neutra claro/oscuro, tipografía y QSS), `guia.py` (visor Markdown de guías por plugin), `iconos.py` y los diálogos de configuración, informe, registro y actualización. |
| `pandex/markdown/proceso.py` | Corre la conversión a Markdown en un proceso hijo (la memoria del conversor se libera al terminar). |
| `pandex/actualizar.py` | «Buscar actualizaciones…»: compara con la última versión publicada en GitHub (o `main` si no hay ninguna) y actualiza con git o con el ZIP comprobado con su SHA-256, con respaldo (spec 012). Al arrancar aparta los archivos que dejaron versiones anteriores (`OBSOLETOS`), porque el ZIP solo agrega y reemplaza. |
| `pandex/canvas/` | Sincronizar Canvas → [sincronizar-canvas.md](sincronizar-canvas.md) |
| `pandex/markdown/` | Convertir a Markdown → [convertir-markdown.md](convertir-markdown.md) |
| `tasks/*.py` | Los plug-ins. Delgados: conectan una función de `pandex/` con el menú. |

## El flujo de una tarea

```
 clic derecho → menú ──┐
 reloj (cron) ─────────┼─► Ejecutor.ejecutar(tarea)
 asistente terminado ──┘         │
                                 ├─ ¿la tarea tiene preparar(ctx)?  (hilo de la interfaz)
                                 │      sí → puede abrir diálogos; devuelve la "entrada"
                                 │           o None para cancelar
                                 ▼
                        QThread: tarea.run(ctx)        ← aquí no se abren ventanas
                                 │  ctx.decir(...)  → globo
                                 │  ctx.progreso(n, total) → "Voy 3/10…"
                                 ▼
                        resultado = {"ok", "resumen", "detalle", "informe", "carpeta"}
                                 │
                                 ├─ globo con el resumen (⚠ si ok es False)
                                 ├─ detalle → logs/pandex.log
                                 └─ informe → ventana de resumen con «Abrir carpeta»
```

Reglas del modelo de hilos:

- **Una tarea a la vez.** Si pides otra mientras corre una, Pandex lo dice y no la lanza.
- **`run` corre en otro hilo:** no puede crear ventanas. Lo que necesite preguntar va en
  `preparar(ctx)`, que corre antes, en el hilo de la interfaz.
- El reloj (APScheduler) corre en su propio hilo; su disparo se reenvía a la interfaz con una
  señal Qt encolada antes de llamar al ejecutor.
- **Cancelar:** mientras corre una tarea, el menú ofrece «Cancelar «tarea»». `Ejecutor.cancelar()`
  marca el `ctx`; la tarea lo ve en `ctx.comprobar_cancelacion()` (lanza `tareas.Cancelada`) y
  cierra lo que abrió. «Salir» cancela, espera 5 s y cierra (spec 011).
- Un error en `run` no tumba la app: se registra con su traceback y la mascota avisa.
- Un error en cualquier otra parte (un clic, un reloj, otro hilo) tampoco: lo atiende
  `pandex/errores.py`. Si Pandex no puede ni arrancar, `main.py` lo anota y muestra una ventana
  que dice qué hacer.

## Primera ejecución

`PandexApp.iniciar()` muestra la mascota y, 1,5 s después, revisa cada tarea que define
`necesita_configurar(params)`. Si alguna devuelve `True` (y nunca se le mostró su asistente),
se abre su `configurar(ctx)`. Se marca `asistente_visto` en su configuración para no
insistir en cada arranque; para Canvas el asistente vuelve a abrirse desde **Configuración → Tareas → Configurar Canvas…**.

Para Canvas, "configurado" significa tener `destino` y al menos un curso en `cursos`
(`pandex.canvas.sincronizar.esta_configurado`).

## Dónde vive cada dato

| Qué | Dónde | ¿Va a GitHub? |
|---|---|---|
| Código, recursos, documentación | carpeta del proyecto | sí |
| Tus preferencias y cursos | `config.json` (carpeta del proyecto) | **no** (`.gitignore`) |
| Registro de eventos | `logs/pandex.log` | **no** |
| Sesión del navegador (cookies de Canvas) | `%LOCALAPPDATA%\Pandex\browser-profile` (Chrome), `browser-profile-edge`, `browser-profile-firefox` | no (fuera del proyecto) |
| Driver del navegador (lo baja Selenium la primera vez) | `%LOCALAPPDATA%\Pandex\navegadores` | no |
| Respaldos de actualizaciones por ZIP | `%LOCALAPPDATA%\Pandex\respaldos` (quedan los 2 últimos) | no |
| Copias de la configuración de Canvas | `%LOCALAPPDATA%\Pandex\config-canvas-anterior-*.json` (quedan 3) | no |
| Dónde se instaló Pandex (para no tenerlo dos veces) | `%LOCALAPPDATA%\Pandex\instalacion.json` | no |
| Historial de Canvas (qué archivo está dónde) | `%LOCALAPPDATA%\Pandex\historial_canvas.json` | no |
| Diarios de reordenamiento (para deshacer) | `%LOCALAPPDATA%\Pandex\reordenamientos\` | no |
| Descargas y conversiones a medio hacer | `%LOCALAPPDATA%\Pandex\descargas`, `md_tmp` | no |
| Plugins personales | `DATOS/plugins_personales/<id>` | no |
| Caché de plugins publicados | `DATOS/plugins_publicados/<id>` | no |
| Caché de miniaturas de Codex Pets | `DATOS/cache_codex_pets/` (máx. 60 archivos) | no |

La variable de entorno `PANDEX_DATOS` reemplaza `%LOCALAPPDATA%\Pandex` (las pruebas la usan
para no tocar nunca los datos reales).

## `config.json`

Se crea solo la primera vez. Las claves que no escribas toman su valor por defecto
(`pandex/config.py → DEFAULTS`).

```jsonc
{
  "mascota": {
    "nombre": "Pandex",
    "personaje": "rusty",          // uno de assets/personajes/ o uno que añadiste
    "logo": "personaje",           // ícono de la app: el del personaje o el id de otro
    "tamano": 120,                 // alto en píxeles
    "opacidad": 1.0,
    "globo_activo": true,
    "globo_segundos": 5,
    "posicion": [1291, 695],       // se guarda sola al arrastrarla
    "siempre_encima": true,
    "frases_click": ["¿Qué tal?", "..."]
  },
  "arrancar_con_windows": false,
  "modo_programador": false,       // muestra «Saludar» y «Recargar tareas» en el menú
  "version_config": 4,             // para poner al día un config.json viejo al actualizar
  "tareas": {
    "<id de la tarea>": {
      "activa": true,
      "schedule": "0 19 * * *",    // cron (Configuración → Tareas lo arma por ti); null = solo manual
      ...                          // lo propio de cada tarea
    }
  }
}
```

Las claves de cada tarea están documentadas en su página:
[Sincronizar Canvas](sincronizar-canvas.md#configuración) ·
[Convertir a Markdown](convertir-markdown.md#configuración).

## Pruebas

```bash
.venv\Scripts\python.exe -m unittest discover -s tests -t .
```

`tests/__init__.py` apunta la carpeta de datos a un temporal y Qt a una pantalla invisible
antes de importar nada. `tests/apoyo.py` trae un **Canvas falso** (cursos, módulos y
archivos fijos; cuenta llamadas y puede fallar a propósito) y un `ctx` falso. Hay pruebas de
punta a punta de la sincronización, del reordenamiento con deshacer y del asistente completo
manejado por código. Ninguna usa internet.

Qué cubre cada archivo, reglas y cómo convertir un escenario de una spec en una prueba:
[pruebas.md](pruebas.md).

## Decisiones de diseño

- **La API de Canvas, no raspar HTML.** Más rápido y estable. El navegador (tu Firefox, Chrome o Edge, con Selenium) solo
  se usa para iniciar sesión: así funciona con cualquier SSO institucional sin que Pandex
  toque contraseñas ni tokens.
- **Sin IA.** El conversor decide el tipo por la extensión (sin el modelo Magika de
  MarkItDown) y el clasificador de material de estudio son reglas que se pueden leer.
- **Nada destructivo por defecto.** Sincronizar solo crea archivos. Reordenar mueve, pero
  solo lo que confirmas en una vista previa, nunca pisa nada y anota cada movimiento para
  deshacerlo.
- **Plug-ins delgados.** La lógica vive en `pandex/` (probada y reutilizable); `tasks/`
  solo la conecta. Para una función propia y pequeña basta un archivo en `tasks/`.

## Personajes

Cada personaje es una carpeta de `assets/personajes/<id>/` y aparece solo en **Configuración →
Apariencia** (`ui/personajes.py` la lee):

| Archivo | Qué es |
|---|---|
| `spritesheet.png` | Los cuadros en fila, todos del mismo tamaño (los nuevos, 192×208). |
| `personaje.json` | `nombre`, `cuadros` (qué cuadro usa cada estado), `recorte` (la caja común, para que la figura no salte), `cabeza` (lo que va en el logo), `fondo_logo` y `orden`. |
| `icono.ico` | El ícono de la app con su cara (`herramientas/crear_icono.py <id>`). |

Hoy trae `rusty`, `bmo`, `robot` y `panda_clasico`. **El logo** (`mascota.logo`) sigue al
personaje o queda fijo en otro; al cambiarlo, Pandex cambia el ícono de las ventanas, de la
bandeja y de los accesos directos que existan (`accesos.cambiar_icono`).

**Un personaje nuevo para incluir en Pandex** se dibuja en código con `herramientas/skins/` (librería `pixelart.py`,
un archivo por personaje y `construir.py`, que genera la carpeta completa). La skill
`.claude/skills/skin-pixel-art` tiene las reglas del estilo de Rusty y el paso a paso.

**Un personaje tuyo**, sin tocar código: **Configuración → Apariencia → Añadir personaje…**
(`pandex/personaje_nuevo.py`). Acepta PNG, GIF, WEBP o JPG:

| Si la imagen es… | Pandex… |
|---|---|
| Una sola figura | Usa la misma imagen para todos los estados. |
| Varias poses del mismo tamaño, en fila (como Rusty) | Las separa solo, por las columnas transparentes entre poses. Orden: normal, trabajando, feliz, error; si faltan, usa la normal. |
| Un GIF animado | Toma cada cuadro como una pose, en ese orden. |
| Una mascota de Codex Pets (el `.zip`, su `pet.json` o su `spritesheet.webp`) | Reconoce el atlas de 8 columnas × 192×208 y toma: normal = fila 0 (*idle*), trabajando = fila 8 (*review*), feliz = fila 3 (*waving*), error = fila 5 (*failed*). Además guarda esas tres filas completas como animación (`animaciones` en `personaje.json`, hasta 8 cuadros, 140-150 ms). El nombre sale de `displayName`. |

Si no tiene transparencia y el fondo es de un solo color, lo quita. El nombre que escribes es
el que aparece en el selector, con «(tuyo)». Se guarda en `%LOCALAPPDATA%\Pandex\personajes\<id>\`
(con su `personaje.json` e `icono.ico`), así que sobrevive a las actualizaciones; **Quitar** lo
borra de ahí. Pandex guarda su propia copia (el original se puede borrar) y anota la huella SHA-256 de la imagen (`origen`): añadir la misma mascota otra vez no la duplica. Un `config.json` antiguo con `"personaje": "pixel"` pasa a Rusty y conserva su
bloque `spritesheet`, para que puedas añadir esa imagen con el botón.

## Rendimiento

Medido con `QT_QPA_PLATFORM=offscreen` (Linux; en Windows las cifras absolutas cambian, las
proporciones no):

| | Antes | Ahora |
|---|---|---|
| Arranque | 400 ms | 200 ms |
| Memoria en reposo | 80 MB | 72 MB |
| Hilos | 2 (interfaz + APScheduler) | 1 (APScheduler solo si hay horarios) |
| CPU, repintados y temporizadores en reposo | 0 % · 0 · 0 | 0 % · 0 · 0 |
| Memoria que queda tras convertir a Markdown | +131 MB, hasta cerrar Pandex | +0,6 MB |

Revisión de 2.7.0 (2026-11-16, otra máquina Linux, también `offscreen`): arranque de 50 a 340 ms,
memoria en reposo 66 MB, 0,01 s de CPU en 30 s de reposo, Configuración abre en 51 a 92 ms con
todas las tareas (IU-04, `test_configuracion_abre_rapido`). Todo dentro del presupuesto; no se
midió con ventana real (`xcb`) ni en Windows.

Qué se carga y cuándo:

- **Al arrancar:** Qt, la mascota, el menú y las tareas (solo su parte liviana).
- **`selenium`** con tu Firefox, Chrome o Edge (`canvas/navegador.py`), en los dos sistemas: al iniciar sesión en Canvas. El driver va a `DATOS/navegadores`.
- **`requests`** (`canvas/cliente.py`, `actualizar.py`): al sincronizar o buscar actualizaciones.
- **APScheduler** (`programador.py`): solo si alguna tarea tiene horario.
- **MarkItDown** (`markdown/proceso.py`): en un proceso hijo que se cierra al terminar; Python
  no puede descargar módulos, así que es la única forma de recuperar esa memoria. Con
  `tareas.convertir_md.proceso_aparte: false` se convierte dentro de Pandex.
- **`asyncio`**: solo para el OCR de Windows.

La mascota es **estática** en reposo: cada estado se pinta una sola vez y queda en caché
(`personajes.imagen`). Los personajes con `animaciones` (p. ej. de Codex Pets) se mueven
solo mientras trabajan o reaccionan, con cuadros escalados en caché; al volver al reposo
el temporizador se apaga (`mascota.animar` lo desactiva). En reposo no hay temporizadores de
animación; la ventana solo se repinta cuando cambia el estado. El único temporizador es
un disparo único que la devuelve al reposo tras una reacción. Las transiciones (globo,
apertura de ventanas) duran menos de 0,3 s y solo corren en ese momento. Los avances de
una tarea refrescan el globo como mucho 4 veces por segundo.
