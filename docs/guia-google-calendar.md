# Guía: Conectar Google Calendar con Pandex (Beta)

> **Aviso (Beta):** La conexión con Google Calendar todavía está en fase **Beta** (en pruebas) y **es recomendable todavía no usarla** por ahora.

Conecta tu cuenta de Google en menos de 2 minutos para consultar tus próximos eventos en formato de 12 horas y crear o actualizar recordatorios **siempre con tu confirmación explícita**.

## Requisitos

- Una cuenta de Google.
- Acceso a [Google Cloud Console](https://console.cloud.google.com/) (es gratis).

## Paso 1: Crear tu cliente OAuth en Google Cloud (una sola vez)

1. Entra a [Google Cloud Console](https://console.cloud.google.com/) e inicia sesión con tu cuenta de Google.
2. Arriba a la izquierda abre el selector de proyectos y pulsa **Proyecto nuevo** (por ejemplo `Pandex Calendar`) → **Crear**.
3. En el menú lateral ve a **APIs y servicios → Biblioteca**:
   - Busca **Google Calendar API**.
   - Entra y pulsa **Habilitar**.
4. Ve a **APIs y servicios → Pantalla de consentimiento de OAuth**:
   - Elige **Externo** → **Crear**.
   - Completa **Nombre de la aplicación** (`Pandex`), **Correo de asistencia** y **Correo del desarrollador** (tu mismo correo) → **Guardar y continuar**.
   - En la sección **Usuarios de prueba**, pulsa **Agregar usuarios** y añade **tu correo de Google**.
   - Guarda hasta terminar.
5. Ve a **APIs y servicios → Credenciales**:
   - Pulsa **+ Crear credenciales → ID de cliente de OAuth**.
   - En **Tipo de aplicación**, selecciona **App de escritorio** (*Desktop app*).
   - Pon un nombre (por ejemplo `Pandex PC`) y pulsa **Crear**.
   - En el cuadro que aparece, pulsa **Descargar JSON**.

> **Nota de seguridad:** ese archivo `.json` es personal. Nunca lo subas a un repositorio público ni lo guardes dentro de la carpeta del proyecto.

## Paso 2: Importar el JSON y conectar en Pandex

1. Haz clic derecho sobre tu mascota → **Configuración… → Conexiones**.
2. En la tarjeta **Google Calendar**, pulsa **Importar JSON…** y elige el `.json` que descargaste de Google Cloud.
3. Pandex completará automáticamente tu **ID de cliente** (y el *Client Secret* si el archivo lo incluye).
4. Pulsa **Conectar Google**. Se abrirá tu navegador para iniciar sesión en Google y aceptar el permiso de Calendar.
5. Al terminar, verás el indicador **Conectado** en verde y podrás pulsar **Consultar** para ver tus próximos eventos en formato de 12 horas.

## Crear o editar eventos

- Despliega el botón **Crear o editar evento manual** en *Configuración → Conexiones → Google Calendar*.
- Pandex siempre te pedirá confirmación antes de crear o modificar cualquier evento en tu calendario.

## Qué guarda Pandex y dónde

| Dato | Dónde se guarda | ¿Se sube a Git? |
|---|---|---|
| `client_id` y `calendar_id` | `DATOS/plugins_personales/calendar_google/estado.json` (`0600` en Linux) | **No** |
| `refresh_token` y `client_secret` | Almacén seguro del sistema (`Windows Credential Manager` / `Secret Service`) | **No** |

Puedes desconectar tu cuenta en cualquier momento con **Desconectar** en *Configuración → Conexiones → Google Calendar*.

## Solución de problemas frecuentes

| Error o síntoma | Causa | Solución |
|---|---|---|
| **Error 403 `access_denied`** en el navegador | Tu correo no figura como usuario de prueba en Google Cloud | Ve a *Pantalla de consentimiento de OAuth → Usuarios de prueba* y agrega tu correo |
| **El JSON no es válido** | Descargaste una clave de cuenta de servicio o un cliente «Web» | Crea un ID de cliente OAuth de tipo **App de escritorio** |
| **No aparecen eventos** | El calendario elegido está vacío en la ventana consultada | Verifica que estés conectado con la cuenta correcta y pulsa **Consultar** |
