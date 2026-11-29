# Guía: Conectar una IA en Pandex

Pandex incluye un compositor de chat rápido inspirado en **ChatGPT Desktop** para delegar tareas a la herramienta de IA que tú elijas (local por CLI o remota por API compatible), manteniendo tus claves fuera de `config.json` y del repositorio.

## Opción 1: Usar una IA local por CLI (recomendado si ya la tienes instalada)

Compatible con:
- **OpenCode** (`opencode`)
- **Antigravity** (`antigravity`)
- **Claude Code** (`claude`)
- **Codex** (`codex`)
- **Gemini CLI** (`gemini`)
- **Ollama** (`ollama`, modelos 100 % locales en tu PC)

### Pasos
1. Abre **Configuración… → Conexiones → Inteligencia artificial**.
2. Selecciona tu herramienta en **Proveedor**.
3. Si el binario no está en el `PATH`, indica su ruta en **Ejecutable local** (si está en el `PATH`, puedes dejarlo vacío). En **Ollama**, escribe también el modelo (por ejemplo `llama3.2`).
4. Pulsa **Guardar y probar**.

> En Windows y Linux Pandex ejecuta el binario directamente sin abrir intérprete de comandos (`shell=False`) y sin mostrar ventanas negras de consola.

## Opción 2: Conectar una API compatible

Proveedores oficiales permitidos (`pandex/red.py → PROVEEDORES_IA`):
- **OpenAI**: `https://api.openai.com/v1/chat/completions`
- **Anthropic**: `https://api.anthropic.com/v1/messages`
- **Google Gemini**: `https://generativelanguage.googleapis.com/v1beta/models`
- **Groq**: `https://api.groq.com/openai/v1/chat/completions`
- **DeepSeek**: `https://api.deepseek.com/chat/completions`
- **OpenRouter**: `https://openrouter.ai/api/v1/chat/completions`
- **xAI**: `https://api.x.ai/v1/chat/completions`

### Pasos
1. En **Configuración… → Conexiones → Inteligencia artificial**, elige **API compatible**.
2. Pega el **Endpoint compatible** de la lista anterior y escribe el nombre del **Modelo** (por ejemplo `gpt-4o-mini`, `claude-3-5-sonnet-latest`, `gemini-2.5-flash` o `llama-3.3-70b-versatile`).
3. Pega tu **Clave API** (se guarda únicamente en el almacén seguro del sistema, nunca en archivos planos del proyecto).
4. Pulsa **Guardar y probar**.

## Usar el chat rápido

1. Haz clic derecho sobre tu mascota → **Delegar a una IA** (o pulsa **Abrir chat IA** en *Configuración → Conexiones*).
2. Escribe en la cápsula inferior (`Enter` envía, `Shift+Enter` inserta nueva línea) o pulsa cualquiera de las sugerencias rápidas.
3. Puedes cambiar de proveedor desde el selector superior y copiar cualquier respuesta con **Copiar**.

## Seguridad

- **Sin acciones destructivas (`CON-05`)**: Pandex bloquea automáticamente solicitudes destructivas (borrar archivos del sistema, formatear discos, etc.).
- **Lista blanca de red**: en modo API, Pandex rechaza endpoints desconocidos o sin HTTPS.
- **Desconexión inmediata**: pulsa **Desconectar** para borrar tu clave del almacén seguro y limpiar la configuración local.
