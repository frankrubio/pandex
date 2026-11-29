# 016 · Tareas

## T016.1 · Almacén seguro de credenciales

- **Prueba primero:** `tests/test_conexiones.py::Credenciales`
- **Cambio:** lectura, guardado y borrado seguro fuera de `config.json` y Git.
- **Terminado:** sin secretos en config/log/repositorio.

## T016.2 · Google Calendar

- **Prueba primero:** `tests/test_conexiones.py::GoogleCalendar`
- **Cambio:** OAuth PKCE y API oficial.
- **Terminado:** revocar y borrar credenciales.

## T016.3 · UI, Codex Pets y documentación

- **Prueba primero:** diálogos de Conexiones y Codex Pets en `tests/test_ui.py` y `tests/test_codex_pets.py`
- **Cambio:** página Conexiones, galería Codex Pets y manual de Google Calendar.
- **Terminado:** usuario puede conectar, consultar, desconectar Calendar y explorar Codex Pets.
