# 017 · Tareas

## T017.1 · Pruebas y manifiestos

- **Requisitos:** PLG-01 a PLG-04
- **Depende de:** —
- **Prueba primero:** `tests/test_plugins.py`
- **Cambio:** módulo `pandex/plugins.py` y rutas `DATOS/plugins_*`.
- **Terminado cuando:**
  - [x] las pruebas pasan;
  - [x] el catálogo rechaza manifiestos inválidos;
  - [x] no hay ejecución durante validación.

## T017.2 · Conservación personal

- **Requisitos:** PLG-05 a PLG-07
- **Depende de:** T017.1
- **Prueba primero:** `tests/test_residuos.py::DesinstalarConPluginsPersonales`
- **Cambio:** desinstalador, rutas y inventario.
- **Terminado cuando:**
  - [x] desinstalar conserva personales por defecto;
  - [x] el borrado exige opción o confirmación;
  - [x] actualización no los toca.

## T017.3 · Tienda de escritorio

- **Requisitos:** PLG-08 a PLG-13
- **Depende de:** T017.1
- **Prueba primero:** pruebas de UI en `tests/test_ui.py`
- **Cambio:** página en Configuración y catálogo local.
- **Terminado cuando:**
  - [x] búsqueda, detalles y permisos;
  - [x] instalar/actualizar/desactivar/eliminar;
  - [x] teclado y tema claro/oscuro.

## T017.4 · Manual y revisión

- **Requisitos:** PLG-08 y PLG-14
- **Depende de:** T017.3
- **Prueba primero:** revisión del checklist.
- **Cambio:** `docs/crear-plugins.md`, `docs/privacidad.md`, línea de changelog.
- **Terminado cuando:**
  - [x] usuario puede crear y enviar;
  - [x] Frank tiene lista eficiente de revisión;
  - [x] aprobación sigue una sola persona.
