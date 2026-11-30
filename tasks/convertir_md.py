"""Convertir a Markdown: PDF, Word, PowerPoint, Excel y más a .md, 100 % local y sin IA.

La lógica vive en ``pandex/markdown/``; este archivo solo la conecta con Pandex.
"""

from pandex.markdown.archivos import raices
from pandex.markdown.clasificador import Clasificador
from pandex.markdown.proceso import convertir_aparte


class Task:
    id = "convertir_md"
    nombre = "Convertir a Markdown"
    icono = "documento"
    descripcion = "Convierte PDF, Word, PowerPoint, Excel y más a .md, sin IA"
    schedule = None
    programable = False  # cada vez eliges qué convertir: no corre sola a una hora
    requiere = "markdown"  # opcional: si no lo instalaste, no aparece (ver pandex/extras.py)

    def preparar(self, ctx):
        from pandex.markdown.navegador import Navegador  # Qt: solo al abrirlo

        cursos = ctx.config.get("tareas", {}).get("sync_canvas", {}).get("destino")
        dialogo = Navegador(raices([("Mis cursos (Canvas)", cursos)]), ctx.params.get("ultima_carpeta"),
                            Clasificador(ctx.params.get("clasificacion")))
        dialogo.raise_()
        dialogo.activateWindow()
        if not dialogo.exec() or not dialogo.resultado:
            return None
        ctx.params["ultima_carpeta"] = dialogo.resultado["carpeta"]
        ctx.guardar()
        return dialogo.resultado

    def run(self, ctx):
        carpeta = (ctx.entrada or {}).get("carpeta") or ""
        if carpeta:
            from pandex import onedrive

            problema = onedrive.asegurar(carpeta)
            if problema:
                return {"ok": False, "resumen": f"⚠ {problema}"}
        # en un proceso aparte: al terminar se libera la memoria del conversor (~110 MB)
        if ctx.params.get("proceso_aparte", True):
            return convertir_aparte(ctx)
        from pandex.markdown.lote import convertir

        return convertir(ctx)
