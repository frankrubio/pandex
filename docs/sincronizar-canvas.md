# Sincronizar Canvas

Baja el material de tus cursos de Canvas y lo ordena en carpetas que copian la organización
del curso. El código vive en `pandex/canvas/`; `tasks/sync_canvas.py` solo lo conecta.

| Módulo | Qué hace |
|---|---|
| `nombres.py` | Normalizar texto, nombres válidos en Windows, leer el nº de semana, reconocer «Laboratorio». |
| `cliente.py` | La API REST de Canvas con las cookies de tu sesión. Paginación y reintentos. |
| `drive.py` | Descargar archivos y documentos de Google Drive enlazados en Canvas (con soporte para cambiar a tu cuenta institucional). |
| `navegador.py` | Tu Firefox, Chrome o Edge con Selenium y un perfil propio; el driver va a `DATOS/navegadores`. |
| `sesion.py` | Iniciar sesión con ese navegador y cerrarlo enseguida. |
| `historial.py` | Qué archivo de Canvas ya está en tu disco y dónde. |
| `estructura.py` | Leer cursos y módulos: semanas, secciones, parejas teoría/lab, páginas y enlaces a Google Drive. |
| `destinos.py` | A qué carpeta va cada archivo y si ya lo tienes (índice de duplicados). |
| `sincronizar.py` | La tarea completa, por fases. |
| `adoptar.py` | Usar una carpeta que ya tenías: emparejar, leer tu estilo, reordenar, deshacer. |
| `asistente.py` | La ventana de configuración inicial. |

## Cómo lee Canvas

Un curso de Canvas tiene **módulos** (`Semana 3`, `Sílabo y anexo`, `Material adicional`…). Cada
módulo es una lista de ítems: archivos, enlaces externos (`ExternalUrl`), páginas (`Page`), tareas
(`Assignment`) y **subencabezados** (`Material de clase`, `Actividades`, `Material adicional`…) que
agrupan a los ítems que vienen después. Pandex baja:

- los ítems de tipo **archivo** de los módulos **publicados** (si un módulo tiene más de 10 ítems y
  Canvas trunca la lista en línea, pide el listado completo a `items_url`);
- los archivos de Canvas y de **Google Drive** (`drive.google.com`, `docs.google.com`) enlazados
  como enlaces externos o dentro de páginas y tareas del módulo;
- los subencabezados y módulos de **Material adicional** (`Material adicional`, `Material
  complementario`, `Material de apoyo`, `Additional Material`…).

Si un enlace de Google Drive es exclusivo para cuentas de tu universidad y la cuenta predeterminada
del navegador es tu cuenta personal (`authuser=0`), Pandex prueba primero las demás cuentas ya
abiertas en su perfil (`authuser=1, 2…`) y, si hace falta, te abre el navegador para que cambies a
tu cuenta institucional.

La semana sale del **nombre del módulo** (`Semana 7`, `Sem 7`, `Week 07`, `Week_07`, `Wk 7`).
Los módulos sin número de semana (`Sílabo`, `Syllabus`, `Material adicional`, `Semester Overview`…)
van a una carpeta con su nombre, **sin** `Teoría` ni `Lab` dentro: el sílabo y los anexos valen para
las dos mitades del curso. Si teoría y laboratorio traen en uno de esos módulos archivos distintos
con el mismo nombre, solo se guarda el primero (el resumen lo lista entre los que «ya tenías»);
renombra uno a mano si quieres los dos.

Muchas universidades separan **teoría y laboratorio en dos cursos** de Canvas
(`Programación I - Teoría 1` y `Programación I - Laboratorio 14` o `Laboratorio 1.01`, o en inglés
`Lecture 1`/`Theory 1` y `Laboratory 2`/`Lab 2`). El asistente los reconoce porque sus nombres solo
difieren en esa parte, y les da una sola carpeta con `Teoría` (o `Lecture`/`Theory` si tus cursos
están en inglés) y `Lab` dentro de cada semana. Si ya tenías carpetas con otro nombre (`teo`,
`Theory`, `Lecture`, `Laboratorio`, `Laboratory`, `Week_01`, `Class Material`, `Syllabus`…), las
reutiliza sin crear duplicados. Un curso cuyo nombre trae las dos cosas (`Teo. 1 - Lab. 11`,
`Lec. 1 - Lab. 11`) es uno solo.

## Las fases de una sincronización

| Fase | Qué pasa | Tiempo típico |
|---|---|---|
| sesión | Primero prueba la sesión guardada, sin navegador. Si venció, abre el navegador sin ventana con tu perfil (solo si ya entraste antes con ese navegador), confirma con la API que estás dentro y lo cierra. Si la página se queda 6 s pidiendo iniciar sesión, abre la ventana para que entres. | ~4 s con el navegador; menos con la sesión guardada |
| módulos | Lee los módulos de todos tus cursos **a la vez**. | ~2 s |
| consultas | Pide nombre real y tamaño **solo de lo que el historial no conoce**. | 0 s si no hay nada nuevo |
| revisar disco | Para cada archivo nuevo: ¿ya lo tienes? ¿a qué carpeta va? | < 1 s |
| descargas | Baja en paralelo a una carpeta temporal y mueve de a uno. | lo que pese |

Una sincronización sin novedades tarda unos 6 segundos. Cada fase queda cronometrada en
**Ver registro** (`fases: sesión 4.2s · módulos 1.8s · …`).

## Reglas que nunca se rompen

1. **Solo crea archivos.** Sincronizar nunca borra, mueve, sobrescribe ni renombra nada tuyo.
2. Si el archivo ya está en el destino (o apareció mientras bajaba), no lo pisa.
3. **Un archivo a medias nunca llega a tu carpeta:** se baja aparte y se comprueba que tenga
   exactamente los bytes que Canvas dice; si no, se descarta y se reintenta la próxima vez.
4. El archivo se llama **como en el módulo de Canvas**, con la **extensión del archivo real**
   (hay títulos con puntos en medio que, si no, quedarían sin extensión). Solo se cambian los
   caracteres que Windows no acepta (`< > : " / \ | ? *`).
5. Las carpetas de `nunca_escribir` son intocables.

## ¿Ya lo tienes? (duplicados)

Antes de bajar algo, Pandex revisa la carpeta del curso (o solo la carpeta destino si activaste
**Descargar siempre (en cada semana)** para archivos repetidos). Lo salta si:

- **coincide el nombre completo**, ignorando tildes, espacios, signos y mayúsculas (si está en otra
  carpeta/semana y pesa distinto, p. ej. `Sem 1/Ejercicios.pdf` y `Sem 2/Ejercicios.pdf`, se sabe
  que son archivos distintos y se bajan ambos); o
- **coincide el tamaño exacto en bytes**, aunque lo hayas renombrado.

Para no saltar de más:

- El nombre se compara **con extensión**: la misma clase en `.pptx` y en `.pdf` son dos
  archivos que quieres.
- El tamaño solo cuenta **desde 4 KB**: los accesos `.url` pesan todos casi lo mismo.
- Los `.md` que genera Convertir a Markdown no cuentan por tamaño.
- **Entre teoría y laboratorio, el nombre solo no basta**: cada docente sube su propio
  `semana 9.pptx` y son materiales distintos. Entre las dos mitades, un archivo solo se salta
  si además pesa exactamente lo mismo (el docente de lab volvió a subir el de teoría).
- **Archivos repetidos todas las semanas (p. ej. el PDF de la AP en Fundamentos del Cálculo):** en el
  asistente («Descarga inicial») o en **Configuración → Tareas → Sincronizar Canvas** puedes elegir
  entre **Descargar solo una vez** (por defecto) o **Descargar siempre (en cada semana)**.

Cada decisión queda en el registro con su motivo y la ruta del archivo que ya tenías:
`ya lo tenías (mismo nombre) · Programación · Clase 3.pdf → …\Sem 3\Teoría\Clase 3.pdf`.

**¿Y si el docente corrige un archivo y lo vuelve a subir con el mismo nombre?** Canvas le da
otro id. Si Pandex había bajado el anterior y el nuevo **pesa distinto**, baja el nuevo al lado
como `Clase 3 (v2).pdf` (luego `v3`…) y no toca el anterior, aunque lo hayas anotado. Si pesa lo
mismo, es la misma versión y no baja nada. Un archivo con ese nombre que ya tenías antes de usar
Pandex sigue contando como tuyo (spec 013).

## El historial

`%LOCALAPPDATA%\Pandex\historial_canvas.json` recuerda, por cada archivo de Canvas (su id),
dónde quedó en tu disco. Si sigue ahí, la próxima vez ni se consulta: por eso una
sincronización sin novedades no le pregunta nada a Canvas archivo por archivo. Si lo moviste
o lo borraste, se revisa desde cero con las reglas de arriba (y si lo borraste, vuelve a bajar).

También recuerda:

- los cursos donde Canvas negó el listado de archivos (a muchos alumnos les responde 403):
  se reintenta cada 30 días, no en cada corrida;
- los archivos que elegiste **no bajar** en la descarga inicial.

Borrar el historial es seguro: la siguiente sincronización tarda un poco más y lo rehace.

## Usar una carpeta que ya tenías

En el asistente, la opción «En una carpeta donde ya tengo mis cursos» hace tres cosas, y
muestra cada una antes de tocar nada:

1. **Empareja** tus carpetas con los cursos de Canvas comparando palabras, siglas y el código
   del curso (`Introduccion_a_la_CD_e_IA` ↔ «Introducción a Ciencia de Datos e Inteligencia
   Artificial»). Puedes corregir cada pareja.
2. **Aprende tu estilo:** cómo nombras las semanas (`Sem 3`, `Semana 03`, `S3`…), las mitades
   (`Teoría`/`Lab`/`Laboratorio`) y las secciones. Lo nuevo seguirá ese estilo; la estructura
   (semana → mitad → sección) la manda Canvas.
3. **Reordena** (opcional) los archivos de Canvas que estén fuera de lugar:
   - se reconoce un archivo de Canvas por **nombre y tamaño exacto**; lo que no coincide (tus
     trabajos, tus apuntes) **no se toca**;
   - nunca se borra ni se reemplaza nada: si el destino está ocupado o tienes dos copias, el
     archivo se queda donde está y se lista como «se queda como está»;
   - si un archivo está publicado en teoría y en lab, y ya está en cualquiera de los dos
     lugares, se queda;
   - su `.md` de Convertir a Markdown lo acompaña;
   - cada movimiento se anota en `%LOCALAPPDATA%\Pandex\reordenamientos\` y **Configurar
     Canvas… → Deshacer el último reordenamiento** devuelve todo a su lugar.

## El aviso al terminar

- **Globo**, siempre: `✓ Todo al día · 9 cursos, 194 archivos · 6 s` o
  `✓ 3 nuevo(s): Cálculo 2, Física 1 · 9 s`. Si algo falló, la mascota tiembla y lo dice:
  `⚠ 2 nuevo(s)… · 1 no se pudo bajar`.
- **Ventana de resumen**, solo si hubo novedades o problemas: los archivos nuevos por curso
  con su carpeta (`Sem 7 · Teoría · Material de clase`), lo que falló y por qué, y un botón
  para abrir la carpeta.

## Configuración

El asistente escribe todo esto en `config.json → tareas → sync_canvas`. Se puede editar a mano
(con Pandex cerrado: guarda su posición al arrastrarla).

| Clave | Por defecto | Qué es |
|---|---|---|
| `canvas_url` | — | La dirección de tu Canvas. |
| `destino` | — | La carpeta donde están las carpetas de tus cursos. |
| `cursos` | — | Lista de cursos (ver abajo). |
| `formato_semana` | `"Sem {n}"` | Nombre de las carpetas de semana. `"Semana {n:02d}"` da `Semana 03`. Siempre se reconocen además `Sem N` y `Semana N`. |
| `estilo_carpetas` | `"guiones_bajos"` | Cómo se escriben las carpetas **nuevas**. `"guiones_bajos"`: sin espacios, tildes, ñ ni signos, solo letras, números y `_` (`Material_de_clase`, `Sem_3`, `Diseno_Teoria`). `"propio"`: tal como las tienes (`Sem 8`, `Teoría`, `Material de clase`). El asistente pone `"propio"` si leyó tu estilo en carpetas que ya tenías. La carpeta de cada **curso** nueva siempre va en `_`. Las carpetas que ya existen se reutilizan y nunca se renombran. Los nombres de archivo no cambian. Si no está y ya tenías cursos configurados, se usa `"propio"` para no mezclar estilos. |
| `secciones` | `{}` | Subencabezado de Canvas → carpeta. La etiqueta vale como prefijo (`"material de clase"` cubre «Material de clases») y gana la más larga. |
| `schedule` | `null` | Horario cron (p. ej. `"0 19 * * *"`). |
| `dedupe_por_tamano` | `true` | Saltar archivos con el mismo tamaño aunque cambie el nombre. |
| `repetidos_cada_semana` | `false` | `false`: si un mismo archivo se publica todas las semanas (p. ej. el PDF de la AP), se baja solo una vez. `true`: se baja en la carpeta de cada semana. Se elige en el asistente o en Configuración → Tareas → Sincronizar Canvas (y también se puede poner por curso). |
| `headless` | `true` | Probar primero sin ventana con la sesión guardada. |
| `navegador` | `"auto"` | Con qué navegador inicias sesión: `"auto"` (el que ya usabas con Pandex; si es la primera vez, tu predeterminado), `"firefox"`, `"chrome"` o `"edge"`. Se elige en Configuración → Tareas → Sincronizar Canvas. Pandex nunca descarga un navegador. |
| `espera_login_segundos` | `300` | Cuánto esperar a que inicies sesión en la ventana. |
| `calendario` | — | Opcional: `[{"semana": 1, "inicio": "2026-08-10", "fin": "2026-08-16"}, …]`. Solo lo necesitan los cursos en modo `"lista"`. Si existe y hoy no cae en ninguna semana, no se sincroniza. |

Cada curso de `cursos`:

| Clave | Qué es |
|---|---|
| `canvas_id` | El id del curso en Canvas (lo escribe el asistente). |
| `codigo` + `tipo` | Alternativa para escribir a mano: un código que aparece en el nombre del curso (`"CS6002"`) y `"teoria"` o `"laboratorio"` para distinguir las dos mitades. |
| `carpeta` | Nombre de la carpeta del curso dentro de `destino`. |
| `alias` | Nombre corto para los avisos (`"Programación (lab)"`). |
| `crear_secciones` | `true`: copia cada subencabezado de Canvas como carpeta (lo que hace el asistente). `false`: solo las secciones del mapa `secciones`; las demás se saltan, y dentro de una mitad se usa la carpeta de sección solo si ya existe. |
| `otros_modulos` | `true`: baja también los módulos sin número de semana, a una carpeta con su nombre. |
| `subcarpeta_fija` | La mitad del curso dentro de cada semana: `"Teoría"` o `"Lab"`. |
| `alias_subcarpeta` | Otros nombres válidos para esa mitad (`["Laboratorio"]`): si ya existe una, se usa esa. |
| `modo` | `"semanas"` (normal) o `"lista"`: un curso con un solo módulo plano que se reparte por la semana del `calendario`. Con `subcarpeta_raiz` (carpeta base) y `seccion_unica` (solo los archivos bajo ese subencabezado). |
| `nunca_escribir` | Carpetas donde Pandex jamás escribe (p. ej. `["Trabajos de laboratorio"]`). |

Si ya tienes tu configuración de Canvas en un archivo `.json` (cursos, calendario, estilo…),
**`python herramientas/aplicar_config_canvas.py mi_canvas.json`** la mezcla en `config.json`
sin tocar nada más y deja una copia `config.json.antes-…`. Cierra Pandex antes. Si el archivo no
es un JSON válido, no cambia nada.

Ejemplo escrito a mano:

```jsonc
"cursos": [
  {"codigo": "CS6002", "tipo": "teoria", "carpeta": "Programacion_I",
   "subcarpeta_fija": "Teoría", "alias": "Programación"},
  {"codigo": "CS6002", "tipo": "laboratorio", "carpeta": "Programacion_I",
   "subcarpeta_fija": "Lab", "alias_subcarpeta": ["Laboratorio"], "alias": "Programación (lab)"}
]
```

## Problemas comunes

| Qué pasa | Por qué / qué hacer |
|---|---|
| Se abre el navegador cada vez | Tu universidad pide iniciar sesión seguido. Entra: en Firefox la ventana se cierra sola; en Chrome y Edge, ciérrala tú cuando veas tu Canvas. |
| *«No pude entrar a Canvas con el navegador…»* | Reintenta. Si sigue, mira **Ver registro**: las líneas con `navegador`, `intento sin ventana` o `la página se quedó en` dicen qué falló (sin datos de tu sesión). |
| *«No hay conexión: no pude llegar a Canvas»* | Revisa tu internet. Pandex no abre la ventana para iniciar sesión: sin internet no serviría. |
| *«No pude descargar lo que … necesita para Pandex»* | La primera vez, Selenium baja un componente de 3 a 15 MB para manejar tu navegador. Revisa tu internet y reintenta. |
| *«Ya hay una ventana de Firefox abierta por Pandex»* | Quedó abierta de un intento anterior: ciérrala y reintenta. En Chrome y Edge, Pandex abre Canvas en esa misma ventana. Si lo que quedó abierto es un navegador **sin ventana** (por ejemplo, Pandex se cerró de golpe), Pandex lo cierra solo y sigue. |
| *«Ya estoy entrando a Canvas en otra tarea»* | Otra tarea de Pandex está iniciando sesión con el mismo navegador. Espera a que termine. |
| *"No reconocí ninguno de tus cursos"* | Empezó otro ciclo: Configuración → Tareas → **Configurar Canvas…** |
| Una semana o `Lab` queda vacía | Pandex solo ve los módulos **publicados** para alumnos. |
| *"🔒 aún sin abrir en Canvas"* | El ítem tiene fecha de apertura futura; se baja solo cuando se abra. |
| Google dice *«No se ha podido iniciar sesión»* o *«software de pruebas automatizadas»* | Pasaba en Chrome y Edge cuando Pandex controlaba la ventana de inicio de sesión. Desde la 2.6.0 esa ventana es normal: inicia sesión y **ciérrala** cuando veas tu Canvas. Si lo ves en una versión anterior, actualiza. |
| *"No encuentro tu carpeta de cursos"* | La renombraste o la moviste: Configuración → Sincronizar Canvas → **Reconectar carpeta de cursos…** y elige la carpeta. No mueve ni borra nada. |
| No me gustó cómo ordenó mi carpeta | Configuración → Tareas → **Configurar Canvas… → Deshacer el último reordenamiento.** |
| Quiero empezar de cero | Borra `config.json` (y, si quieres, `%LOCALAPPDATA%\Pandex`) y abre Pandex. |

## Límites conocidos

- Pandex ve lo mismo que tú como alumno: **lo que el docente no publicó, no existe** para él.
- Solo lee **archivos dentro de módulos**. Un adjunto puesto solo en una tarea, un anuncio o
  una página no se baja.
- Cada ciclo nuevo trae cursos nuevos en Canvas: vuelve a correr **Configurar Canvas…**.

## Hechos de Canvas que explican el diseño

- A muchos alumnos `/courses/{id}/files` les responde **403**: el nombre real y el tamaño se
  piden archivo por archivo (en paralelo, y solo para lo que el historial no conoce).
- La cookie de sesión no sobrevive a cerrar el navegador; el inicio de sesión institucional
  (SSO) la renueva solo en unos segundos. Por eso se pregunta a `/api/v1/users/self` hasta que
  responda, en vez de mirar la URL una sola vez.
- Las listas largas vienen paginadas (`Link: rel="next"`) y, si se pregunta muy rápido,
  Canvas responde 429: se espera y se reintenta.
