# 016 · Google Calendar y Codex Pets

> Estado: aprobada | Prefijo: `CON` | Principios: P1, P2, P3, P4, P5, P8

## Por qué

Pandex puede consultar o crear eventos en Google Calendar y explorar personajes de Codex Pets, pero no puede guardar secretos ni realizar acciones de escritura sin permisos explícitos.

## Requisitos

| Id | Requisito | Se comprueba con |
|---|---|---|
| CON-01 | Credenciales fuera de `config.json`, Git y el registro. | `tests/test_conexiones.py` |
| CON-02 | Galería directa de Codex Pets con catálogo de respaldo, miniaturas acotadas y descarga segura. | `tests/test_codex_pets.py` |
| CON-06 | Google Calendar usa OAuth y PKCE; nunca pide contraseña ni guarda el refresh token en Git/config. | `tests/test_conexiones.py` |
| CON-07 | Consultar eventos no requiere confirmación destructiva; crear/actualizar requiere vista previa y confirmación. | `tests/test_conexiones.py` |
| CON-08 | Revocar desconecta y borra credenciales locales. | `tests/test_conexiones.py` |
| CON-09 | Los hosts remotos son exactos y visibles por permiso. | revisión de `pandex/red.py` |

## Fuera de alcance

- Acceso a archivos fuera de permisos.
- Secretos, tokens o cookies dentro de código o ejemplos.
- Conexión a proveedores de IA (retirada).
