# Crear y enviar plugins

Pandex soporta **extensiones oficiales** (catálogo aprobado) y **plugins personales** (instalados solo en tu PC, fuera del repositorio público).

## Estructura recomendada de un paquete

```text
mi_plugin/
├── manifest.json   # Metadatos y permisos mínimos obligatorios
├── mi_plugin.py    # Punto de entrada con class Task
├── README.md       # Guía paso a paso (se puede leer desde Pandex con «Ver guía»)
├── CHANGELOG.md    # Cambios por versión
└── LICENSE         # Licencia compatible (p. ej. MIT)
```

## Preparar un plugin

1. Empaqueta `manifest.json`, tu archivo Python de entrada y un `README.md` claro que explique cómo configurarlo y usarlo.
2. Declara `id`, `nombre`, `version` semántica (`x.y.z`), `entrada`, `licencia`, `descripcion` y solo los `permisos` estrictamente necesarios.
3. Si el plugin es privado (uso personal), agrega `"oculto_en_tienda": true` en `manifest.json` para que no aparezca en la Tienda de Extensiones y mantenlo solo en `DATOS/plugins_personales/<id>/` (fuera de Git).
4. Si la tarea no necesita una opción extra de configuración en el menú contextual, declara `configurar_en_menu = False` en `Task`.
5. Nunca guardes contraseñas, cookies, tokens ni claves API en `config.json` ni en archivos del repositorio: usa `pandex.credenciales`.
6. Incluye pruebas con datos falsos y no realices acciones destructivas sin confirmación.

## Manifiesto mínimo

```json
{
  "id": "mi_plugin",
  "nombre": "Mi plugin",
  "version": "1.0.0",
  "entrada": "mi_plugin.py",
  "descripcion": "Qué hace",
  "licencia": "MIT",
  "permisos": ["datos.tareas", "avisos.locales"]
}
```

## Permisos disponibles

| Permiso | Para qué sirve |
|---|---|
| `red.departamento` | Comunicarse con un servicio web propio autorizado por el usuario |
| `red.google` | Conectar con Google mediante OAuth oficial (`calendar_google`) |
| `datos.tareas` | Leer o actualizar datos de tareas permitidas |
| `calendario.leer` | Consultar eventos de Google Calendar |
| `calendario.escribir` | Crear o actualizar eventos solo con confirmación explícita |
| `avisos.locales` | Mostrar avisos dentro de Pandex |
| `almacenamiento.plugin` | Guardar estado no secreto (`estado.json`) en `DATOS/plugins_personales/<id>` |

## Guías oficiales incluidas

- [Conectar Google Calendar](guia-google-calendar.md)

## Enviar un plugin al catálogo oficial

Envía un PR con el ZIP (o plantilla), su huella SHA-256, `README.md`, licencia, cambios y pruebas. Todo paquete oficial requiere revisión y aprobación antes de publicarse.

## Lista rápida de aprobación

- [ ] `manifest.json` válido y sin rutas de escape ni enlaces simbólicos.
- [ ] Permisos mínimos declarados y verificados con `plugins.exigir_permiso(...)`.
- [ ] Incluye `README.md` con guía clara de configuración y uso.
- [ ] Licencia permite redistribución y sin secretos ni datos personales.
