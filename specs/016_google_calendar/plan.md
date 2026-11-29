# 016 · Plan

## Enfoque

Crear módulos livianos que usen la biblioteca estándar y el almacén seguro del sistema.
Las API remotas usan `urllib` con hosts exactos permitidos (`pandex/red.py`).

## Archivos

| Archivo | Cambio |
|---|---|
| `pandex/credenciales.py` | lectura, guardado y borrado mediante keyring |
| `pandex/calendar_google.py` | OAuth PKCE, lectura y escritura confirmada |
| `pandex/codex_pets.py` | catálogo, miniaturas acotadas e importación |
| `pandex/ui/configuracion.py` | página Conexiones (Google Calendar) y galería Codex Pets |
| `tests/test_conexiones.py` | pruebas de credenciales y Google Calendar |
| `tests/test_codex_pets.py` | pruebas de catálogo e importación de Codex Pets |

## Principios

- P1/P3: credenciales fuera del repositorio.
- P4: sin cambios destructivos ni escritura sin vista previa.
- P5/P6: carga bajo demanda y ejecución en hilo aparte.
- P8: interfaz breve y en español.
