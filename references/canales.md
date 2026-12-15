# Canales

Empieza siempre por la consola (`scripts/chat_local.py`), luego Telegram, y deja WhatsApp para el final.

## Telegram (recomendado para empezar)

1. En Telegram, abre **@BotFather**, escribe `/newbot`, elige nombre y usuario (termina en `bot`).
2. BotFather te da un token. Pégalo **tú** en `.env` como `TELEGRAM_TOKEN=`.
3. `python scripts/telegram_polling.py --falso` para probar sin costo; luego sin `--falso`.
4. Escríbele a tu bot desde tu teléfono.

`telegram_polling.py` le pregunta a Telegram por mensajes nuevos: no necesita servidor, dominio ni HTTPS.

**En el servidor** el polling corre solo como `agente-telegram` en PM2 (`TELEGRAM_MODO=polling`). Detén antes la
copia de tu computadora: dos programas con el mismo token se quitan los mensajes. Para usar webhook, pon
`TELEGRAM_MODO=webhook` y regístralo:
```
https://api.telegram.org/bot<TOKEN>/setWebhook?url=https://TU-DOMINIO/webhook/telegram&secret_token=<TELEGRAM_SECRETO_WEBHOOK>
```
No uses los dos a la vez: polling borra el webhook al arrancar.

**Alertas al equipo**: crea un grupo, agrega a tu bot, escribe algo y busca el `chat.id` en
`https://api.telegram.org/bot<TOKEN>/getUpdates`. Ponlo en `ALERTAS_TELEGRAM_CHAT_ID`.

## WhatsApp (Cloud API de Meta)

Requiere el agente en un servidor con HTTPS (ver despliegue.md) y una cuenta de Meta Business.

1. En developers.facebook.com crea una app tipo **Business** y agrega el producto **WhatsApp**.
2. En *WhatsApp › Configuración de la API* copia el **Phone number ID** → `WHATSAPP_PHONE_ID`.
3. Crea un **usuario del sistema** en Meta Business con permiso sobre la app y genera un token
   permanente con `whatsapp_business_messaging` → `WHATSAPP_TOKEN`. (El token temporal dura 24 h.)
4. En *Configuración de la app › Básica* copia la **clave secreta de la app** → `META_APP_SECRET`.
5. Inventa una palabra para verificar → `META_VERIFY_TOKEN`.
6. En *WhatsApp › Configuración › Webhook*: URL `https://TU-DOMINIO/webhook/whatsapp`, el mismo
   verify token, y suscribe el campo **messages**.
7. Prueba escribiendo desde un número agregado como tester. Para el público, la app debe pasar a **Live**.

### La ventana de 24 horas
Dentro de las 24 h desde el último mensaje de la persona, el agente escribe libre. Fuera de ella,
WhatsApp solo permite **plantillas aprobadas** (y cuestan). Por eso los seguimientos de WhatsApp fuera de
ventana quedan como `vencido`. Para usar plantillas: apruébalas en Meta y agrega un método en `WhatsApp`
(`app/canales.py`) que envíe `type: "template"`; luego cámbialo en `momentos.decidir`. Hazlo con calma:
una plantilla mal enviada se cobra y una ráfaga de envíos puede bajar la calidad del número.

## Web (`/chat`)
`POST /chat` con `{"usuario": "id", "texto": "hola"}` devuelve la respuesta. Sirve para pruebas o para
conectar una página propia. En el servidor ponlo en `CHAT_WEB_HABILITADO=0` o protégelo, para que nadie
gaste tus tokens.

## Un canal nuevo
Crea una clase en `app/canales.py` con `leer(...) -> list[Entrante]` y `async enviar(canal_id, texto)`,
regístrala en `CANALES` y agrega su ruta en `app/main.py`. El núcleo no cambia.
