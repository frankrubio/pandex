# Cambios

Cada versión, en lenguaje simple. Pandex muestra la sección de la versión nueva
cuando buscas actualizaciones desde el menú.

## 2.10.0

- **Instalación fácil para las 3 familias de Linux (Debian/Ubuntu/Mint, Fedora y Arch/CachyOS).**
  `instalar.sh` detecta automáticamente tu distribución sin usar `sudo`, añade `./instalar.sh --revisar`
  para diagnosticar qué falta antes de instalar y agrupa los programas faltantes (necesarios y
  opcionales) en un comando listo para copiar y pegar (`apt`, `dnf` o `pacman -S --needed`).
- **Mensajes dentro de Pandex adaptados a tu Linux.** Los avisos de `rclone`/`fuse3`, Tesseract
  (OCR), Firefox y `curl` muestran los nombres de paquete y el gestor exacto de tu familia de Linux
  (y no sugieren `sudo apt` en Fedora, Arch/CachyOS u otras distribuciones).
- **Mejor compatibilidad con Wayland puro.** Al arrancar en Linux, Pandex usa XWayland (`xcb`)
  solo cuando `DISPLAY` está disponible y deja Wayland nativo si no hay XWayland.
- **Documentación y reporte de errores actualizados.** `docs/linux.md`, `README.md`, `docs/ayuda.md`
  y la plantilla de issues cubren paso a paso Debian/Ubuntu/Mint, Fedora y Arch/CachyOS.

## 2.9.1

- **Privacidad y credenciales reforzadas.** Los tokens de `rclone` (OneDrive y Google Drive en Linux)
  se escriben directo en `rclone.conf` (`0600`) sin viajar nunca en argumentos de proceso; las cookies
  `.google.com` ya no se envían a `*.googleusercontent.com`; el cliente de Canvas exige HTTPS (salvo
  `localhost`/`127.0.0.1`), sigue redirecciones manualmente sin filtrar cookies a hosts externos y
  limita paginación y descargas (máx. 200 páginas / 2 GB). El respaldo en `credenciales.json` ahora
  requiere confirmación explícita si no hay llavero seguro (`keyring`), y al desconectar Google Calendar
  se intenta revocar el token en Google. `config.json`, `logs/pandex.log` (y rotados), historial y
  respaldos quedan con permisos privados (`0600`/`0700`) en Linux; el registro oculta también claves en
  diccionarios, `code=` y variantes URL-encoded.
- **Botón «Copiar para un issue» (PRI-05).** En *Ver registro*, copia las líneas filtradas
  anonimizando carpeta personal (`~`), usuario, host de Canvas y correos, además de corregir el
  resaltado de la marca de tiempo en 12 horas.
- **Seguridad del actualizador, plugins y archivos.** El actualizador en modo ZIP exige siempre una
  versión publicada con SHA-256 (sin caer silenciosamente a `main` ante límites 403/429 de GitHub),
  valida cada redirección (`pandex/red.py`) y extrae ZIPs rechazando enlaces simbólicos, bombas de
  descompresión y rutas fuera de destino. Los plugins personales no pueden suplantar IDs oficiales ni
  integrados, se omiten si fueron alterados respecto a su huella en `registro.json` y muestran aviso
  de ejecución de código Python. Se blindaron Ghostscript (`-dSAFER -f`), el desinstalador de Windows
  (PowerShell `-EncodedCommand` y `-LiteralPath`), el lanzador del navegador (`--` + HTTPS), el socket
  IPC (`UserAccessOption`), los enlaces simbólicos en *Comprimir* y *Convertir a Markdown*, el plan de
  desinstalación (lista blanca P3), `limpiar_nombre()` (reservados de Windows y caracteres de control),
  límites de tamaño en personajes y Excel, y el escape HTML en etiquetas RichText.
- **Estabilidad y compatibilidad.** Corrección de `NameError` faltantes (`limpiar_nombre` en
  `sincronizar.py`, `Path` en `ui/onedrive.py`), operaciones de `rclone` e hilos de Google Calendar sin
  bloquear ni destruir hilos vivos, validación estricta de cron en `despertador.py` y *Configuración*,
  escape XDG/systemd con comillas dobles, `os.sep` en el explorador Markdown, `|| exit 1` en scripts
  `.sh`, soporte de `sí`/`y`/`yes` en `instalar.bat` y guardas ante pantallas/imágenes vacías o doble
  reinicio.
- **Experiencia de usuario más clara.** *Google Calendar (Beta)* se siembra desactivado por defecto y
  se activa al encenderlo o conectar la cuenta, con fechas en formato 12 h (`QDateTimeEdit`); *Codex
  Pets* pasa a vivir solo en *Configuración → Apariencia* con búsqueda con espera de 350 ms; *Desinstalar*
  añade casilla opcional para borrar plugins personales; el asistente de Canvas normaliza la URL,
  permite reintentar en *Reordenar* y corrige rutas de menú, jerga interna y avisos duplicados.
  Se eliminaron los fundidos artificiales lentos en menú contextual, cambio de pestañas y diálogos
  para que respondan al instante sin trabarse en pantallas HiDPI/X11.

## 2.9.0

- **Interfaz con estilo limpio.** Neutros limpios (blanco y grises; `#212121` en modo oscuro),
  botón principal negro (blanco en oscuro), botones y filtros en píldora, menús flotantes
  redondeados con fundido corto y tooltips oscuros, con contraste WCAG AA en todos los pares.
- **«Configurar Canvas…» movido dentro de Configuración → Tareas.** El menú rápido de la
  mascota queda más limpio; el asistente de Canvas sigue abriéndose solo la primera vez y
  cuando lo necesites desde *Configuración → Tareas → Configurar Canvas…*.
- **Galería directa de Codex Pets.** Explora, filtra y descarga personajes de `codex-pets.net`
  directo en Pandex sin abrir el navegador, con catálogo curado sin conexión, caché acotada de
  miniaturas (máx. 60) y aplicación inmediata desde Apariencia o el menú.
- **Google Calendar (Beta — recomendable todavía no usarla) y guía integrada.** Página
  *Conexiones* con OAuth PKCE para Google Calendar (formato de 12 horas), confirmación antes de
  crear o actualizar eventos y guía paso a paso en `docs/guia-google-calendar.md` legible dentro
  de Pandex con **Ver guía**. Sigue en fase **Beta** (en pruebas): es recomendable todavía no
  usarla para uso diario.
- **Tienda segura de plugins y extensiones.** Búsqueda, filtros por estado/origen, revisión de
  permisos y huella SHA-256 antes de instalar o actualizar, activación/desactivación y recarga
  automática de tareas.
- **Arranque más liviano.** El conector de Google Calendar no fuerza un horario fijo cada 30 min:
  APScheduler y su hilo solo se cargan si tú programas una tarea, y `Configuración → Conexiones`
  no carga `keyring` cuando Calendar no está conectado.
- **Cuentas activas de `rclone` en Linux adaptadas a tu carpeta y sin estorbo.** En Linux,
  *Configuración → OneDrive y Drive* detecta los remotos activos de tu `rclone` y su carpeta real
  (por ejemplo `~/mi-drive` o `~/OneDrive`) sin crear carpetas ni perfiles duplicados y sin tocar tu
  `rclone.conf`. No los monta al iniciar sesión: solo bajo demanda cuando una tarea usa esa carpeta
  (o cuando pulsas *Montar*), y tanto *Configuración* como el aviso de conexión pasan detrás del
  navegador mientras inicias sesión (en Windows las nubes siguen usándose directo como carpeta).
- **Google Drive más seguro y sin colisiones.** Valida cada redirección HTTP para no filtrar cookies
  fuera de Google, acota la lectura HTML en streaming y evita perder o re-descargar enlaces de Drive
  cuando dos archivos comparten nombre o ya existen en disco.

## 2.8.0

- **Descargas completas en cursos como Programación I.** Pandex ahora pide todos los ítems de un
  módulo aunque Canvas corte la lista en los primeros 10, baja los archivos que tienen el mismo
  nombre genérico en distintas semanas (`Ejercicios.pdf`, `Guia.pdf`, `main.py`…) cuando su tamaño
  cambia, extrae los archivos publicados dentro de páginas (`Page`), tareas (`Assignment`) o
  enlaces del módulo y empareja secciones con decimales (`Laboratorio 1.01`).
- **Elegir si bajar archivos repetidos cada semana.** En el asistente de Canvas y en Configuración
  → Tareas → Sincronizar Canvas puedes elegir entre «Descargar solo una vez» o «Descargar siempre
  (en cada semana)» para los archivos que el docente repite todas las semanas (como el PDF de la AP
  en Fundamentos del Cálculo).
- **Material adicional.** Reconoce y descarga los subencabezados y módulos de «Material adicional» y
  «Material complementario» en cualquier modo de configuración, y los incluye como material de
  estudio al convertir a Markdown.
- **Descargas desde Google Drive (con cuenta institucional).** Si un módulo o página enlaza a un
  archivo, documento, presentación u hoja de cálculo de Google Drive, Pandex lo descarga. Si el
  enlace pide tu cuenta de la universidad y la predeterminada del navegador es tu cuenta personal,
  prueba las demás cuentas de tu perfil y, si hace falta, abre el navegador para que cambies a tu
  cuenta institucional.

## 2.7.1

- **Adaptado a nombres en inglés (`Semester`, `Week`, `Course`, `Lecture`, `Theory`, `Laboratory`…).**
  Pandex ahora reconoce semanas como `Week 01`, `Week_01`, `Wk 3` o `W03` (sin confundir `Semester`
  ni `Course` con una semana), empareja cursos `Lecture`/`Theory` + `Laboratory`/`Lab`, reutiliza
  tus carpetas en inglés (`Class Material`, `Activities`, `Assignments`, `Readings`, `Syllabus`…),
  actualiza mitades y secciones al reconectar tu carpeta y clasifica material de estudio en inglés
  en «Convertir a Markdown».

## 2.6.8

- **Plugins personales preparados para seguir al actualizar o desinstalar Pandex.**
  Se agregó la base segura de manifiestos y paquetes, rutas fuera del repositorio y conservación
  de plugins personales.

## 2.7.0

- **Pandex ya no se cierra solo por un error.** Si algo falla donde nadie lo esperaba, queda en el
  registro y la mascota avisa: «Algo falló y lo anoté». Antes desaparecía sin decir nada.
- **Abre aunque `config.json` se dañe.** Si el archivo quedó vacío o cortado (un corte de luz, el
  disco lleno), Pandex recupera la última copia buena y te lo dice. Si no puede ni arrancar,
  muestra una ventana que dice qué hacer.
- **Cancelar una tarea.** Mientras Pandex trabaja, el menú ofrece «Cancelar»: para la sincronización,
  cierra la ventana de inicio de sesión o detiene la conversión. Lo que ya se guardó se queda.
  «Salir» ya no deja una tarea a medias ni un navegador abierto.
- **Menú más claro.** «Sincronizar Canvas» va primero. El ejemplo «Saludar» y «Recargar tareas» solo
  aparecen si activas «Mostrar opciones para programadores» (Configuración → Comportamiento).
- **Errores que dicen qué hacer.** Si una tarea falla por algo imprevisto, el globo ya no muestra el
  error técnico en inglés: dice «No pude terminar…» y te indica qué hacer.
- **Olvidar mi sesión.** En Configuración → Tareas → Sincronizar Canvas, un botón borra la sesión de
  Canvas que guarda Pandex (pide confirmación; no toca tus cursos ni tu configuración).
- **Más privacidad.** El registro ya no puede guardar cookies ni tokens (los cambia por `[oculto]`).
  Pandex solo pide datos a tu Canvas y a GitHub. En Linux, tu sesión y tu cuenta de OneDrive solo las
  puede leer tu usuario.
- **Actualizar sin miedo.** El clic en la mascota ya no instala de golpe: muestra qué trae la versión
  nueva y espera a que pulses «Actualizar ahora». Pandex instala solo versiones publicadas y comprueba
  su huella (SHA-256). Si no te convence, «Volver a la versión anterior…»; si no llega a abrir, vuelve
  sola y te lo dice. La limpieza automática de respaldos ya no borra lo que hace falta para volver.
- **Instalar sin tener Python.** Si no tienes Python 3.12 o más nuevo, `instalar.bat` e
  `instalar.sh` ofrecen bajar uno solo para Pandex (dentro de su carpeta, en `.python`), con versión
  y huella SHA-256 fijas. Si moviste la carpeta, el instalador rehace el entorno de Python.
- **Archivos corregidos.** Si el docente vuelve a subir un archivo con el mismo nombre y cambió,
  Sincronizar baja la versión nueva al lado (`Clase 5 (v2).pdf`) sin tocar la anterior. Antes
  creía que ya lo tenías y no la bajaba.
- **Seguridad: Pillow 13.0.0.** La versión anterior (12.3.0) tenía fallas conocidas al abrir
  imágenes dañadas. Se instala sola al actualizar.

## 2.6.7

- **Sin internet, Pandex lo dice enseguida.** Ya no abre la ventana para iniciar sesión cuando el
  problema es la conexión, o cuando falta el navegador, Selenium o su componente.
- **Iniciar sesión, más firme.** Un navegador sin ventana que quedó abierto (por ejemplo, si Pandex se
  cerró de golpe) ya no recibe Canvas sin que lo veas: Pandex lo cierra y sigue. En Firefox también
  espera a que se suelte el perfil antes de abrir la ventana. En Linux, un candado viejo de otro
  programa ya no bloquea el perfil.
- **Menos falsas alarmas.** Si el navegador no deja leer la página un momento, eso ya no cuenta como
  «la página se quedó quieta». Después de que inicias sesión y cierras la ventana, Pandex espera al
  login de tu universidad hasta 20 s, como antes, en vez de cortar a los 6 s.
- **Mensajes más claros.** El globo dice qué pasó y qué hacer, sin texto técnico en inglés: el
  detalle va a «Ver registro».
- **Privacidad:** el registro ya no puede guardar códigos de sesión que vengan en una dirección
  (`;jsessionid=…`) ni dentro de un error del navegador.
- **«Convertir a Markdown» pesa unos 125 MB menos.** Ya no instala Magika, `onnxruntime` ni `numpy`,
  que Pandex no usaba. Si los tenías, se quitan al actualizar. Todos los formatos se convierten igual.

## 2.6.6

- **Un solo Pandex por PC.** Si instalas una copia en otra carpeta, el instalador trae tu
  configuración, deja en la nueva el acceso directo, el arranque automático y el «abrirse sola a
  la hora de sus tareas», y te dice qué carpeta puedes borrar. También reconoce las copias
  instaladas con versiones anteriores. `instalar.sh` avisa si lo abres en Windows (ahí va
  `instalar.bat`).

## 2.6.5

- **Arreglo: ya no duplica `teo` / `Teoría` ni `lab` / `Laboratorio`.** Si tu carpeta de la mitad del
  curso se llama `teo` (o `teor`, `labo`…), Pandex la reconoce como Teoría o Lab y la reutiliza en vez
  de crear otra al lado. Lo mismo vale para las secciones que quedan dentro.

## 2.6.4

- **Arreglo: el sílabo y los anexos ya no van dentro de `teo` ni `Lab`.** Los módulos sin número de
  semana (`Sílabo y anexo`, `Recursos y materiales`…) son del curso entero, así que ahora quedan
  directo en su carpeta y no dentro de `Teoría` o `Lab`. Lo de las semanas sigue igual.

## 2.6.3

- **Convertir a Markdown ya no intenta mandar datos a Microsoft.** MarkItDown cargaba Magika y,
  con él, `onnxruntime`, que intenta conectarse a un servidor de telemetría de Microsoft. Pandex
  nunca usó Magika (decide el tipo por la extensión), y ahora ni lo carga. De paso, la conversión
  usa unos 40 MB menos de memoria.

## 2.6.2

- **Iniciar sesión con Chrome o Edge, sin trabas.** Un error de un momento del navegador mientras
  Canvas te lleva al login de tu universidad ya no corta el inicio de sesión con «No pude abrir el
  navegador».
- **Menos espera antes de la ventana.** Si la página se queda pidiendo iniciar sesión, la ventana se
  abre a los 6 s y no a los 20 s. Con un navegador con el que nunca entraste (por ejemplo, Edge
  después de que Google lo rechazara), se abre enseguida.
- **Si la ventana de Pandex ya estaba abierta**, Canvas se abre en ella y Pandex espera a que la
  cierres. Antes comprobaba con la ventana todavía abierta y fallaba.
- El mensaje de error trae el detalle técnico en una línea, y el registro dice en qué página se
  quedó el inicio de sesión (solo el sitio, sin datos).

## 2.6.1

- **Iniciar sesión ya no se queda trabado por un perfil viejo.** Si el intento sin ventana falla (por
  ejemplo, el perfil de Chrome de una versión anterior), Pandex sigue con la ventana normal en vez de
  decir «No pude abrir el navegador». Ese mensaje ahora manda a «Ver registro» para ver el motivo.
- El asistente de Canvas explica que en Chrome y Edge la ventana se cierra a mano al ver tu Canvas.

## 2.6.0

- **Sincronizar sin abrir el navegador.** Pandex guarda la sesión de tu Canvas (solo las cookies de
  Canvas, solo para tu usuario, en su carpeta de datos). La próxima vez la prueba con una sola
  consulta de menos de un segundo: si Canvas la acepta, no abre el navegador (unos 4 s menos). Si
  ya venció, entra como antes. Se borra sola si Canvas la rechaza y al desinstalar.
- **Todos tus cursos a la vez.** Los módulos se leen con un hilo por curso (hasta 10), en una sola tanda.
- **El registro dice dónde se va el tiempo:** cuántos pedidos hizo cada fase y si la sesión entró por
  «atajo», «navegador» o «manual». El tiempo que tardas en iniciar sesión tú ya no cuenta como
  tiempo de Pandex.
- Selenium ya no manda estadísticas de uso.
- **Arreglo: Google ya no rechaza el inicio de sesión en Chrome y Edge.** Salía «No se ha podido
  iniciar sesión · un software de pruebas automatizadas está controlando Edge». Ahora, cuando hace
  falta iniciar sesión, Pandex abre una ventana normal de tu navegador (sin control remoto); inicias
  sesión, la cierras y Pandex comprueba por su cuenta. Firefox sigue como antes.
- **Pandex sigue con el navegador que ya usabas.** Si entrabas a Canvas con Chrome, sigue con Chrome
  aunque Edge sea el predeterminado de Windows. Si no hay uno anterior, usa tu navegador
  predeterminado (en Windows siempre hay Edge). Se puede fijar uno en Configuración → Tareas →
  Sincronizar Canvas.

## 2.5.2

- **Reconectar la carpeta de cursos.** Si renombras o mueves la carpeta donde Pandex guarda tus
  cursos, ya no hace falta repetir todo: en Configuración, en Sincronizar Canvas, elige
  **Reconectar carpeta de cursos…**. Pandex busca la carpeta de cada curso, lee tu estilo, te
  muestra el resumen y guarda. No mueve ni borra nada. El aviso «No encuentro tu carpeta de
  cursos» ahora dice dónde está.

## 2.5.1

- **Carpetas nuevas con «_» y sin tildes.** Si no tienes un estilo propio, Pandex crea las carpetas
  sin espacios, sin tildes, sin «ñ» ni signos: `Material_de_clase`, `Sem_3`, `Diseno_Teoria`.
  Si ya tenías tus carpetas ordenadas a tu manera (`Sem 7`, `Teoría`…), Pandex lo lee al
  configurar Canvas y las nuevas siguen ese estilo. La carpeta de cada curso nueva siempre va
  con «_». Nunca se renombra una carpeta que ya existe.
- Quien ya tenía Canvas configurado sigue con sus nombres, para no mezclar estilos dentro de un curso.
- Nueva herramienta `herramientas/aplicar_config_canvas.py`: pasa tu configuración de Canvas de un
  archivo a `config.json` sin editarlo a mano.

## 2.5.0

- **Instalar y actualizar ya no dejan copias fuera de Pandex.** pip ya no guarda una copia de
  cada paquete en tu carpeta personal (eran cientos de MB) ni prepara archivos que Pandex no
  usa. Instalación base: 326 MB en vez de 341 MB (medido en Linux; en Windows, 268 MB).
- **Actualizar también libera espacio.** La primera vez que abres una versión nueva, Pandex quita
  solo los paquetes que ya no usa (p. ej. Playwright o pandas) y los respaldos de más (quedan los
  2 últimos). Si encuentra cachés que dejaban las versiones anteriores u otra copia de Pandex en
  otra carpeta, te muestra cuánto pesan y te pregunta antes de borrarlas. Una copia de Pandex
  solo va a la papelera, y nunca se ofrece si guarda tus cursos. También está en
  Configuración → Comportamiento → **Liberar espacio…**
- **Desinstalar Pandex.** En Configuración → Comportamiento → **Desinstalar Pandex…**, o con
  `desinstalar.bat` (Windows) y `./desinstalar.sh` (Linux). Muestra la lista exacta de lo que va
  a quitar (accesos directos, arranque automático, despertador, sesión del navegador, datos y el
  entorno de Python) y pregunta antes. Tu carpeta de cursos y tus archivos de OneDrive no se
  tocan. Puedes conservar tu configuración para reinstalar.
- **«Convertir a Markdown» pesa 128 MB menos.** Lee Excel (.xlsx y .xls) sin pandas. Todo
  instalado: 532 MB en vez de 660 MB (medido en Linux; en Windows, 439 MB).
- **Canvas con el navegador que elijas.** Por defecto, tu navegador predeterminado (Edge, Chrome o
  Firefox), en Windows y en Linux. Se cambia en Configuración → Tareas → Sincronizar Canvas.
  Pandex ya no descarga navegadores (en Windows sin Chrome bajaba Chromium) y quita Playwright:
  unos 75 MB menos en Windows. La primera vez con un navegador baja un componente pequeño
  (3 a 15 MB) a la carpeta de datos de Pandex.

## 2.4.0

- **Pandex funciona en Linux.** Hay un instalador (`./instalar.sh`) y una guía corta:
  [docs/linux.md](docs/linux.md). Los accesos directos, el arranque automático y las
  carpetas de datos usan las rutas de Linux.
- **Canvas con tu Firefox.** En Linux, iniciar sesión en Canvas usa el Firefox que ya tienes
  (con un perfil aparte): no se descarga ningún navegador. En Windows sigue igual (Chrome).
- **Más liviano: «Convertir a Markdown» es opcional.** El instalador pregunta; si no lo quieres,
  Pandex no lo instala ni lo muestra (en Linux: 340 MB en vez de unos 840 MB). Se puede añadir
  después en Configuración → Tareas → Instalar.
- **A su hora, aunque la PC haya estado apagada.** Si una tarea tocaba con la PC apagada o
  suspendida, se hace apenas vuelves. Y en Configuración → Comportamiento puedes elegir que
  Pandex se cierre y el sistema lo abra solo a la hora de sus tareas (no ocupa memoria el resto
  del día).
- **Carpetas nuevas sin tildes ni ñ.** Pandex crea «Teoria» en vez de «Teoría» (algunas apps y
  OneDrive en Linux fallan con ellas). Tus carpetas existentes se reconocen igual y no se
  renombran. Para volver a usar tildes: `"carpetas_sin_tildes": false` en la tarea.
- **Comprimir carpeta.** Nueva tarea en el menú: crea un .zip de la carpeta que elijas, listo para
  subir a un drive. Si tienes Ghostscript, también aligera los PDF (los escaneados bajan mucho:
  en una prueba, de 4 MB a 0,6 MB). Tus archivos originales no se tocan.
- **Arreglado:** el horario «de lunes a viernes» corría de martes a sábado.
- **OneDrive en Linux.** Configuración → OneDrive → *Conectar una cuenta…*: tu OneDrive
  (personal, de la universidad o los dos) aparece como una carpeta y Pandex trabaja directo
  ahí, igual que en Windows. Usa rclone. Si OneDrive no está disponible, Pandex no sincroniza
  y avisa, para no dejar archivos solo en tu PC.
- **OCR en Linux** con Tesseract, si lo tienes instalado (opcional).
- La ventana «Abrir carpeta» del resumen y los nombres de carpetas (Escritorio, Descargas,
  Documentos) también funcionan en español de Linux.
- Las pruebas automáticas ahora corren también en Ubuntu.

## 2.3.1

- **Buscar actualizaciones dice la causa real.** Antes, cualquier falla mostraba «revisa tu
  conexión a internet», aunque hubiera internet (un antivirus que revisa HTTPS, el wifi de
  la universidad o GitHub pidiendo esperar se veían igual). Ahora el mensaje explica qué
  pasó y el motivo exacto queda en «Ver registro».

## 2.3.0

- **Personajes nuevos:** BMO (fan art de *Hora de Aventura*) y un robot blanco con
  detalles cian, los dos en pixel art con el mismo estilo de Rusty. Se eligen en
  Configuración → Apariencia → Personaje.
- **Logo a tu gusto:** en Configuración → Apariencia → Logo, el ícono de Pandex puede
  seguir al personaje o quedar fijo en otro. Cambia en las ventanas, junto al reloj y en
  el acceso directo del Escritorio.
- **Tu propio personaje:** Configuración → Apariencia → **Añadir personaje…** Elige una
  imagen PNG, GIF o JPG, ponle nombre y aparece en la lista. Entiende una imagen sola,
  varias poses en fila (normal, trabajando, feliz, error), un GIF o una mascota de
  Codex Pets (su ZIP, su pet.json o su spritesheet), y quita el fondo liso. Las de
  Codex Pets se mueven mientras trabajan o reaccionan (en reposo, quietas). Pandex
  guarda su propia copia y no duplica una mascota que ya añadiste.
- **Explorador de archivos renovado** en Convertir a Markdown: columnas de estado, tipo,
  tamaño y fecha, ordenar con un clic, buscar en la carpeta (Ctrl+F), abrir en el
  Explorador de Windows, y tu carpeta de cursos de Canvas y el Escritorio en el inicio.
- **Horarios sin cron:** en Configuración → Tareas eliges «Todos los días» o «De lunes a
  viernes» y la hora.
- **Hora en formato de 12 horas** (7:00 p. m.) en todo Pandex: saludo, horarios, informes
  y registro.
- **Saludar es instantáneo** (antes contaba hasta 3) y te dice la hora y la fecha. Al abrir,
  Pandex saluda según la hora del día.
- **Limpieza:** se quitaron el panda robot dibujado («Panda robot»; quien lo usaba pasa a
  Rusty), `Pandex.bat` (hacía lo mismo que `Pandex.pyw`) y herramientas viejas. Si
  actualizaste con el ZIP, Pandex aparta solo esos archivos (quedan en una copia de
  respaldo). El panda robot pixel art sigue disponible como «Panda robot (clásico)».
- Para programadores: cada personaje es una carpeta en `assets/personajes/`, y
  `herramientas/skins/` dibuja los nuevos en el estilo de Rusty.

## 2.2.0

- **Actualizar con un clic:** Pandex revisa una vez al día, mientras está abierto, si
  hay versión nueva (se puede apagar en Configuración → Comportamiento). Si la hay,
  Rusty avisa y **un clic sobre él** la descarga, la aplica y reinicia Pandex.
- **Archivos que el docente programó para más adelante:** Sincronizar Canvas ya no
  los marca como error («Canvas devolvió 403»). Dice «🔒 aún sin abrir en Canvas», con la
  fecha en que se abren si Canvas la informa, y los baja solo cuando se abren.
- **PDF a Markdown más limpio:** las palabras ya no quedan separadas por tabulaciones
  y se quitan las líneas en blanco de sobra.
- **Interfaz pulida:** el menú ya no muestra esquinas negras detrás de los bordes
  redondeados; los botones ya no cortan su texto; las casillas marcadas muestran ✓.
- Corrige un cierre inesperado al cerrar una ventana mientras aparecía.
- README más corto, con pasos claros para descargar e instalar y otras formas de hacerlo.

## 2.1.0

- **Rusty, el panda rojo** (de LuoSKraD, en Codex Pets), es el nuevo personaje,
  con una pose para cada estado. El logo y el ícono también son suyos. El panda robot sigue disponible en Configuración → Apariencia.
- **Interfaz renovada.** Colores cálidos, tipografía más cuidada, esquinas
  redondeadas y modo oscuro que sigue a Windows. Menú con secciones e íconos.
- **Configuración nueva**, con barra lateral, vista previa de la mascota y
  selector de personaje.
- **Globo de diálogo** más claro: un punto de color dice si es un aviso, un éxito
  o un error, y durante una tarea muestra una barra de avance sin parpadear.
- **Buscar actualizaciones…** en el menú: actualiza Pandex con un clic, con
  respaldo de lo reemplazado. Tu configuración, tus cursos y tus tareas propias
  no se tocan.
- **Más liviano.** La mascota es una imagen fija por estado: en reposo no usa CPU.
  Arranca en la mitad de tiempo, el navegador y el programador de horarios se cargan
  solo si se usan, y convertir a Markdown ya no deja ~130 MB ocupados hasta cerrar
  Pandex (corre en un proceso aparte).
- **Acceso directo fácil:** `Pandex.pyw` para abrir con doble clic, y el botón
  Configuración → Comportamiento → Crear en el Escritorio.
- **Registro con filtro**, y avisos y errores resaltados.
- Correcciones: el menú del clic derecho ya no se acumula en memoria; el globo
  aparece en el monitor correcto; los cambios del personaje ahora sí llegan a
  quien actualiza.

## 2.0.0

- Primera versión pública: Sincronizar Canvas, Convertir a Markdown y tareas
  propias en `tasks/`.
