# La arquitectura, pieza por pieza

Es la misma que vimos en clase con Tango. Un agente que vende por chat no es un prompt pegado a WhatsApp:
es un sistema con piezas separadas, cada una con un trabajo. Usa esta guía para explicarle al alumno
cada pieza **con su propio negocio como ejemplo**.

## El recorrido de un mensaje: siete pasos

| Paso | Qué hace | Dónde está |
|---|---|---|
| 1 · Recibe | Identifica a la persona por canal e id; guarda el mensaje; atiende la palabra de baja | `app/procesador.py` (`_turno`, paso 1) |
| 2 · Recuerda | Trae la plática reciente de la memoria corta | `app/memoria.py` |
| 3 · Consulta | Arma solo lo relevante: su ficha, su cita, los horarios de su sucursal | `app/llm.py` (`capa_viva`) |
| 4 · Piensa | Le manda al modelo el prompt en capas | `app/llm.py` (`ClienteClaude`) |
| 5 · Verifica | Los guardianes revisan la respuesta; si falla, se pide corregir; si sigue mal, pasa a una persona | `app/guardianes.py` |
| 6 · Responde | El canal envía la respuesta por el mismo medio por el que llegó | `app/canales.py` |
| 7 · Registra | Guarda datos, cita, estado y seguimientos; copia al CRM | `app/procesador.py` (`_registrar`) |

El modelo es solo uno de los siete pasos. Los otros seis son programación normal, y son los que hacen
que el agente sea confiable.

## La entrada: una puerta para varios canales

- Cada canal tiene un adaptador en `app/canales.py` que sabe **leer** lo que llega y **enviar** la respuesta.
- El núcleo recibe siempre lo mismo: `Entrante(canal, canal_id, nombre, texto)`. No sabe de qué canal vino.
- `Entrada` junta los mensajes que llegan en ráfaga ("hola" · "quiero info" · "de yoga") y espera
  `espera_segundos` antes de contestar una sola vez.
- WhatsApp verifica la firma de Meta en cada aviso: si no cuadra, se tira.
- Agregar un canal = un adaptador nuevo y una línea en `CANALES`. El núcleo no se toca.

## Tres memorias, cada una con su dueño

| Memoria | Tecnología | Para qué | Dura |
|---|---|---|---|
| Corta | Redis (o memoria local si no hay Redis) | La plática reciente para el modelo | Horas |
| Libreta del agente | SQLite (`datos/agente.db`) | Su estado: leads, mensajes, citas, seguimientos, versiones del prompt | Siempre |
| CRM compartido | Supabase (opcional) | Lo que el equipo ve y trabaja en su panel | Siempre |

## El prompt en capas

- **Fijas** (`prompts/system_prompt.md`): identidad y tono, objetivo, datos del negocio, reglas, no inventar,
  formato de salida. Se guardan como versiones en la base: `scripts/publicar_prompt.py` publica una nueva
  sin reiniciar y `--activar` regresa a una anterior.
- **En vivo** (se arman en cada mensaje): fecha y hora, días bloqueados, ficha de la persona, su cita,
  los horarios que puede ofrecer y un recordatorio final.
- No se le pega todo el catálogo: si la persona ya eligió sucursal, solo van sus horarios. Menos texto,
  menos errores y menos costo. La capa fija va con caché (`cache_control`), así que las veces siguientes
  cuesta menos.

## La respuesta: JSON con forma fija y guardianes

El modelo contesta con un JSON validado por esquema (`ESQUEMA` en `app/llm.py`):
`mensaje`, `intencion`, `datos` (lo que la persona dio en este turno) y `acciones`
(`agendar_cita`, `cancelar_cita`, `escalar`).

Los guardianes (`app/guardianes.py`) revisan, sin IA: formato, largo, que la sucursal exista,
que la fecha sea válida, futura, dentro del rango y no bloqueada, que el horario exista ese día,
y que haya nombre y teléfono antes de agendar. **El modelo propone; el código decide.**

## Dos relojes

- **Reactivo** (segundos): `app/main.py` + `app/procesador.py`. Contesta cuando la persona escribe.
- **Proactivo** (horas y días): `app/programador.py` + `app/momentos.py`. Otro proceso revisa cada minuto
  qué seguimientos ya toca enviar: recordatorio antes de la cita, mensaje después, reactivación.
  Reglas: palabra de baja, cancelación automática si la persona cambió de estado, tope diario, horario de envío,
  ventana de 24 h de WhatsApp y "nunca dos veces" (se reclama el momento antes de enviarlo; si el envío
  falla de forma dudosa queda `incierto` y se avisa, no se reenvía).

## El estado y el CRM

- El estado sigue el `funnel` de `agente.yaml` y **solo avanza** (`app/estado.py`).
- Los `estados_del_equipo` (por ejemplo, asistió o se inscribió) solo los marca una persona desde el panel;
  el agente los lee del CRM pero nunca los escribe.
- Si una conversación se escala, el agente deja de contestar a esa persona hasta que alguien la regrese
  (`python scripts/ver_datos.py --devolver <id>`).
- Si Supabase falla, el agente sigue: el CRM es una copia.

## Cómo se reparte el código

```
mi-agente/
├ agente.yaml              datos y parámetros del negocio (lo único que el alumno edita siempre)
├ prompts/system_prompt.md capas fijas del prompt (versionadas)
├ app/
│ ├ main.py                la puerta (FastAPI): /health, /chat, webhooks
│ ├ canales.py             adaptadores: Telegram, WhatsApp, web, consola
│ ├ procesador.py          los siete pasos + la espera de ráfagas
│ ├ llm.py                 prompt en capas, esquema JSON, Claude y el modelo de práctica
│ ├ guardianes.py          revisión de la respuesta
│ ├ memoria.py             memoria corta (Redis o local)
│ ├ db.py                  la libreta (SQLite)
│ ├ estado.py              reglas del funnel
│ ├ momentos.py            reglas y envío de seguimientos
│ ├ programador.py         el proceso de seguimientos
│ ├ crm.py                 copia a Supabase (opcional)
│ ├ negocio.py             lee y valida agente.yaml
│ ├ config.py              lee .env
│ └ obs.py                 bitácora (logs/agente.jsonl) y alertas
├ scripts/                 tareas a mano: chat_local, telegram_polling, publicar_prompt, verificar_config, ver_datos
├ tests/                   pruebas con el modelo de práctica
├ supabase/esquema.sql     tablas y RLS del CRM
├ ecosystem.config.js      PM2: dos procesos en el servidor
└ .env                     llaves (nunca a GitHub)
```

Lenguajes: Python (casi todo), YAML (datos del negocio), Markdown (prompt), SQL (CRM).
