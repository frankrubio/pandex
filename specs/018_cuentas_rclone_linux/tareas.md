# 018 · Tareas

## T018.1 · Reutilizar remotos activos de rclone en Linux (OneDrive y Google Drive) sin duplicar perfiles

- **Requisitos:** NUB-01, NUB-02, NUB-03, NUB-04, NUB-05, NUB-06
- **Depende de:** —
- **Prueba primero:** `tests/test_onedrive.py::RemotosDeUsuario`, `Conectar::test_conecta_google_drive_nuevo_en_linux`, `tests/test_ui.py::Interfaz::test_pagina_de_onedrive_solo_fuera_de_windows`
- **Cambio:** Lectura no destructiva de `rclone.conf`, `/proc/mounts`, `.desktop` y carpetas existentes (`~/<remoto>`, `~/OneDrive`); montaje bajo demanda en `asegurar()`; vinculación, cambio de carpeta y montaje manual en `pandex/onedrive.py`, `pandex/ui/onedrive.py`, `tasks/convertir_md.py`, `tasks/comprimir.py`, `pandex/markdown/archivos.py`, solo en Linux.
- **Terminado cuando:**
  - [x] las pruebas nuevas pasan y fallaron antes de implementar;
  - [x] toda la suite pasa en Linux (`unittest discover`) y `main.py --test`;
  - [x] `CHANGELOG.md` y `docs/` actualizados.
