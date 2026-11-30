# 018 · Plan

## Enfoque

Extender `pandex/onedrive.py` y `pandex/ui/onedrive.py` (manteniendo el nombre de módulo para compatibilidad interna, con la pestaña rotulada «OneDrive y Drive» solo fuera de `rutas.WINDOWS`) para distinguir dos orígenes de cuenta:

1. `origen="usuario"`: lectura pasiva del `rclone.conf` del usuario (`RCLONE_CONFIG`, `$XDG_CONFIG_HOME/rclone/rclone.conf`, `~/.config/rclone/rclone.conf` o `~/.rclone.conf`) buscando secciones `type = onedrive` o `type = drive` con token presente, leyendo `/proc/mounts` (`fuse.rclone`), `.desktop` de autostart/aplicaciones y unidades de `systemd --user` más directorios existentes (`~/<remoto>`, `~/OneDrive`) para adaptar la carpeta real del usuario sin inventar rutas. No monta al vincular ni al iniciar Pandex: `asegurar(ruta)` monta bajo demanda cuando una tarea accede a esa carpeta, `montar()` usa `--config <ruta_usuario>` y `quitar()` jamás ejecuta `rclone config delete`.
2. `origen="pandex"`: flujos `rclone authorize` + `config create --non-interactive` para crear perfiles propios en `DATOS/rclone.conf` (tanto `onedrive` como `drive`) cuando el usuario decide crear uno nuevo.

## Principios

- **P1 (Privacidad):** `remotos_rclone_usuario()` solo lee metadatos de sección (`remoto`, `type`, `drive_type`) en memoria sin guardar ni registrar tokens del `rclone.conf` del usuario.
- **P2 / P3 (No toca sistema / Sin residuos):** el `rclone.conf` del usuario nunca se modifica ni se borra; en Windows toda la capa sigue apagada detrás de `rutas.WINDOWS`.
- **P4 (Nada destructivo):** desvincular o desinstalar nunca elimina un remoto del usuario.

## Archivos que se tocan

| Archivo | Cambio |
|---|---|
| `pandex/onedrive.py` | `Cuenta` (`origen`, `servicio`, `config_rclone`), `RemotoUsuario`, `conf_usuario()`, `_montajes_rclone()`, `remotos_rclone_usuario()`, `usar_remoto_usuario()`, soporte `drive` en `Conexion`, protección de `WINDOWS` y `quitar()`. |
| `pandex/ui/onedrive.py` | Tarjeta de cuentas detectadas en `rclone` con «Usar en Pandex», selector de servicio al crear nueva con aviso anti-duplicado y soporte Google Drive en `DialogoConexion`. |
| `pandex/ui/configuracion.py` | Título de pestaña «OneDrive y Drive» solo cuando `not rutas.WINDOWS`. |
| `tests/test_onedrive.py` | Aislamiento de `conf_usuario`/`_montajes_rclone`, suite `RemotosDeUsuario` y conexión Google Drive nueva. |
| `tests/test_ui.py` | Verificación de pestaña Linux-only, lista de detectadas, vinculación 1 clic y confirmación segura al quitar. |
| `docs/privacidad.md`, `docs/arquitectura.md`, `CHANGELOG.md` | Documentación actualizada. |
