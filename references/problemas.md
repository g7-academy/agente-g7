# Cuando algo falla

Primero, siempre: `python scripts/verificar_config.py` y la última parte de `logs/agente.jsonl`.

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| "agente.yaml tiene datos PENDIENTE" | Faltan datos del negocio | Llénalos o pregúntale al dueño del negocio |
| Error de validación en agente.yaml | Sangría, hora sin comillas, día mal escrito | Lee el campo que marca `verificar_config.py` |
| Un `{campo}` aparece tal cual en el prompt | Nombre de campo mal escrito en `system_prompt.md` | Usa solo los campos de la plantilla (`{nombre}`, `{negocio}`, `{reglas}`…); para mostrar una llave escribe `{{` o `}}` |
| El agente siempre contesta "le paso tu mensaje a alguien del equipo" | Los guardianes rechazan las respuestas | Busca `"evento": "modelo"` en el log: el campo `errores` dice por qué |
| Deja de contestar a una persona | La conversación se escaló | `python scripts/ver_datos.py --devolver <id>` |
| `AuthenticationError` | Llave de Anthropic mal pegada o vencida | Revisa `.env` (sin comillas ni espacios) o `ant auth login` |
| `RateLimitError` | Muchos mensajes a la vez | El SDK reintenta solo; si sigue, revisa los límites de tu cuenta |
| Telegram no responde | Token mal, o webhook y polling a la vez | Corre `telegram_polling.py` (borra el webhook) y revisa el token |
| `address already in use` | Otro agente usa ese puerto | Cambia `PUERTO` en `.env` y `pm2 delete all && pm2 start ecosystem.config.js` (solo afecta a tu usuario) |
| Telegram: `409 Conflict` o contesta a medias | El mismo bot corre en tu computadora y en el servidor | Detén una de las dos copias |
| WhatsApp: 403 en el webhook | Firma inválida | `META_APP_SECRET` debe ser la clave secreta de la app correcta |
| WhatsApp: no llegan mensajes | Falta suscribir `messages`, app en modo desarrollo, número no tester | Ver canales.md, pasos 6 y 7 |
| Seguimientos `vencido` en WhatsApp | Fuera de la ventana de 24 h | Normal sin plantillas; ver canales.md |
| Seguimientos `incierto` | El canal no confirmó el envío | Revisa a mano si llegó; no se reenvía solo a propósito |
| `database is locked` | Muchos procesos escribiendo | Ya se usa WAL; si persiste, revisa que no haya dos copias del programa corriendo |
| La memoria se "olvida" al reiniciar | No hay Redis | Normal en local; en el servidor pon `REDIS_URL` |
