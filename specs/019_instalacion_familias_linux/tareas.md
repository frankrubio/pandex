# 019 · Tareas

## T019.1 · Instalación fácil y mensajes para las 3 familias de Linux (Debian/Ubuntu, Fedora y Arch)

- **Requisitos:** DIS-01, DIS-02, DIS-03, DIS-04, DIS-05, DIS-06
- **Depende de:** —
- **Prueba primero:**
  - `tests/test_linux.py`: detección de Debian/Ubuntu/Mint, Fedora/RHEL/Nobara, Arch/CachyOS/Manjaro y `otra`; comandos de `rclone`, `tesseract`, `firefox`; `preparar_linux()` con XWayland y Wayland puro.
  - `tests/test_instaladores.py`: `herramientas/distro_linux.sh`, paridad con `pandex/linux_distro.py`, `instalar.sh --revisar` para las 3 familias y `otra`, y `python_portatil.sh` sin `curl`.
  - `tests/test_onedrive.py`: error de falta de `rclone` respetando la familia detectada.
- **Cambio:** `pandex/linux_distro.py`, `herramientas/distro_linux.sh`, `instalar.sh`,
  `herramientas/python_portatil.sh`, `pandex/onedrive.py`, `pandex/ui/onedrive.py`,
  `pandex/markdown/conversion.py`, `pandex/canvas/navegador.py`, `main.py`,
  `.github/ISSUE_TEMPLATE/error.yml`, `docs/linux.md`, `README.md`, `docs/ayuda.md`,
  `docs/arquitectura.md`, `CHANGELOG.md`, `pandex/__init__.py`.
- **Terminado cuando:** todas las pruebas pasan, `instalar.sh --revisar` funciona en CachyOS y con
  entornos simulados de Ubuntu/Mint y Fedora, y la documentación está actualizada.
