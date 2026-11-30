# 018 · Reutilizar cuentas activas de rclone en Linux (OneDrive y Google Drive)

> Estado: en curso  ·  Prefijo de requisitos: `NUB`
> Principios que toca: P1, P2, P3, P4, P7, P8

## Por qué

En Windows, OneDrive y Google Drive se integran directo como carpetas del sistema y no requieren `rclone`. En Linux, quienes ya usan `rclone` suelen tener remotos configurados (por ejemplo `onedrive-personal` o `mi-drive` de Google Drive) o incluso ya montados. Si Pandex siempre crea remotos nuevos dentro de su propio `rclone.conf`, duplica perfiles, pide iniciar sesión otra vez y puede montar dos veces la misma nube.

## Qué existe hoy

- [pandex/onedrive.py](../../pandex/onedrive.py) y [pandex/ui/onedrive.py](../../pandex/ui/onedrive.py) permiten conectar cuentas de OneDrive en Linux creando perfiles `pandex-*` dentro de `DATOS/rclone.conf`, guardarlas en `DATOS/onedrive.json`, montarlas en `~/OneDrive` o `~/OneDrive - Nombre`, e impedir escribir fuera de un montaje activo con `asegurar()`.
- En Windows (`rutas.WINDOWS`), la pestaña se oculta y la nube se usa directo como carpeta local.

## Requisitos

| Id | Requisito | Se comprueba con |
|---|---|---|
| NUB-01 | Todo el manejo de `rclone` aplica solo fuera de Windows (`not WINDOWS`): en Windows no se muestra la pestaña ni se ejecuta `rclone` (`disponible()`, `remotos_rclone_usuario()`, `montar_todas()`, `asegurar()` no hacen nada). | `tests/test_onedrive.py::RemotosDeUsuario::test_windows_desactiva_todo_rclone`, `tests/test_ui.py::Interfaz::test_pagina_de_onedrive_solo_fuera_de_windows` |
| NUB-02 | En Linux, `remotos_rclone_usuario()` lee en modo solo lectura los remotos activos de tipo `onedrive` y `drive` (con token o credencial presente) del `rclone.conf` del usuario (`RCLONE_CONFIG`, `~/.config/rclone/rclone.conf` o `~/.rclone.conf`), sin copiar, editar ni registrar tokens. | `tests/test_onedrive.py::RemotosDeUsuario::test_detecta_onedrive_y_google_drive_activos_sin_tocar_rclone_del_usuario` |
| NUB-03 | Para remotos del usuario (`origen="usuario"`), Pandex nunca inventa `~/Google Drive`: detecta la carpeta existente en orden de prioridad: (1) montaje activo en `/proc/mounts`, (2) `rclone mount <remoto>: <ruta>` en `~/.config/autostart/*.desktop`, `~/.local/share/applications/*.desktop` o `~/.config/systemd/user/*.service`, (3) carpeta existente `~/<remoto>`, (4) `~/OneDrive` si es `onedrive`, (5) `~/<remoto>` (o carpeta elegida por el usuario). Vincular el mismo remoto no crea duplicados. | `tests/test_onedrive.py::RemotosDeUsuario::test_detecta_carpeta_existente_por_nombre_y_por_desktop_sin_inventar_google_drive`, `::test_usar_remoto_usuario_no_monta_al_vincular_ni_en_montar_todas` |
| NUB-04 | `quitar(cuenta)` para cuentas `origen="usuario"` nunca llama `rclone config delete` ni modifica el `rclone.conf` del usuario; solo quita el vínculo de Pandex y desmonta el punto si corresponde. | `tests/test_onedrive.py::RemotosDeUsuario::test_quitar_cuenta_usuario_nunca_borra_su_perfil_rclone` |
| NUB-05 | En *Configuración → OneDrive y Drive* (solo Linux), se listan las cuentas activas detectadas con su carpeta real, «Usar esa carpeta» / «Elegir otra carpeta…» y gestión de carpeta/montaje («Cambiar carpeta…», «Montar»/«Desmontar»). Al pulsar «Conectar nueva…» habiendo cuentas sin vincular, ofrece reutilizarlas antes de crear otra. | `tests/test_ui.py::Interfaz::test_pagina_de_onedrive_solo_fuera_de_windows`, `tests/test_onedrive.py::Conectar::test_conecta_google_drive_nuevo_en_linux` |
| NUB-06 | Las cuentas `origen="usuario"` no se montan al vincular ni al arrancar Pandex (`montar_todas()`): `asegurar(ruta)` las monta bajo demanda solo cuando una tarea (Canvas, Markdown o Comprimir) usa esa carpeta, o al pulsar «Montar» / «Abrir carpeta». También monta bajo demanda remotos detectados no vinculados cuya carpeta (`~/mi-drive`, `~/OneDrive`) contiene `ruta`. | `tests/test_onedrive.py::RemotosDeUsuario::test_usar_remoto_usuario_no_monta_al_vincular_ni_en_montar_todas`, `::test_asegurar_monta_bajo_demanda_cuenta_vinculada_o_carpeta_rclone_existente` |

## Escenarios

**NUB-02 / NUB-03 / NUB-06 · Usuario con remotos y carpetas previas en rclone**
- *Dado* un usuario en Linux con `[onedrive-personal]` (`~/OneDrive`) y `[mi-drive]` (`~/mi-drive`) en `~/.config/rclone/rclone.conf`
- *Cuando* abre *Configuración → OneDrive y Drive* y pulsa «Usar esa carpeta» (o usa una tarea sobre `~/mi-drive`)
- *Entonces* Pandex adapta su carpeta real (`~/OneDrive`, `~/mi-drive`) sin crear `~/Google Drive` ni perfiles nuevos, y mantiene el remoto sin montar hasta que una tarea lo necesite o el usuario pulse «Montar».

**NUB-04 · Quitar una cuenta vinculada del usuario**
- *Dado* una cuenta `origen="usuario"` vinculada en Pandex
- *Cuando* el usuario la quita o desinstala Pandex
- *Entonces* solo se desvincula de `DATOS/onedrive.json` (y se desmonta si estaba montada); `~/.config/rclone/rclone.conf` queda intacto.

**NUB-05 · Conectar nueva habiendo una ya configurada**
- *Dado* que existe `[onedrive-personal]` sin vincular en el `rclone` del usuario
- *Cuando* pulsa «Conectar nueva…» y elige OneDrive
- *Entonces* Pandex avisa que ya detectó esa cuenta y ofrece usarla directo en vez de duplicar el perfil en Microsoft.

## Fuera de alcance

- Modificar o escribir en `~/.config/rclone/rclone.conf` del usuario (solo lectura).
- Soportar otros backends de `rclone` distintos de `onedrive` y `drive` en esta pantalla.
- Reemplazar `pandex/canvas/drive.py` (descarga directa de enlaces Drive dentro de cursos de Canvas).

## Historial

| Fecha | Cambio | Por qué |
|---|---|---|
| 2026-11-29 | Creación de la spec y tarea T018.1 | Frank pidió que conectar nube sea solo Linux y reutilice remotos activos de su `rclone` sin duplicar perfiles |
