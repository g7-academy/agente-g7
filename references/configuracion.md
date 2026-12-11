# agente.yaml, campo por campo

Todo lo del negocio vive aquí. Después de editarlo, corre `python scripts/verificar_config.py`.
Si un dato no se tiene todavía, escribe `PENDIENTE`: el agente no arranca hasta que se llene.
Los cambios en `agente.yaml` se aplican al reiniciar el programa (en el servidor: `pm2 restart all`).

## agente
| Campo | Qué es | Ejemplo |
|---|---|---|
| `nombre` | Cómo se presenta el agente | `Luna` |
| `negocio` | Nombre del negocio | `Estudio Prana` |
| `giro` | A qué se dedica | `estudio de yoga` |
| `ciudad` | Ciudad o zona | `Ciudad de México` |
| `objetivo` | Qué cuenta como éxito en la conversación | `agendar una clase de prueba gratis` |
| `tono` | Cómo habla | `cálido y breve, de tú, máximo un emoji` |
| `zona_horaria` | Para "hoy", "mañana" y la hora de los seguimientos | `America/Mexico_City` |

## modelo
| Campo | Qué es | Valor por defecto |
|---|---|---|
| `id` | Modelo de Claude | `claude-opus-5-5` |
| `esfuerzo` | Cuánto piensa antes de contestar: `low`, `medium`, `high` | `low` (va bien para conversación) |
| `max_tokens` | Largo máximo de la respuesta del modelo | `2000` |
| `reintentos_guardianes` | Cuántas veces se le pide corregir antes de pasar a una persona | `1` |

Cambiar de modelo o subir el esfuerzo es decisión del alumno: más esfuerzo es más lento y más caro.

## memoria y espera
- `memoria.mensajes_recientes`: cuántos mensajes de la plática ve el modelo (12 está bien).
- `memoria.horas_memoria_corta`: después de cuánto se olvida la plática reciente.
- `espera_segundos`: cuánto espera para juntar mensajes en ráfaga (3 a 6).

## catalogo
- `sucursales`: lista con `id` (corto, sin espacios), `nombre`, `direccion` y `horarios`.
  Cada horario: `dia` (lunes…domingo, con o sin acento), `hora` (`"HH:MM"` entre comillas) y `servicio`.
  Si el negocio no tiene sucursales, pon una sola con el nombre del lugar.
- `precios`: lista de `concepto` y `precio` (0 = gratis).
- `dias_bloqueados`: fechas sin servicio, `"AAAA-MM-DD"`.
- `dias_para_agendar`: hasta cuántos días adelante se ofrecen citas.

## reglas, faq, escalar_si
Listas de texto. Escríbelas como se las dirías a una persona nueva del equipo.
`escalar_si` dice cuándo pasar la conversación a una persona.

## datos_a_pedir
Lo que el agente debe conseguir antes de agendar: `nombre`, `telefono`, `correo`.
En WhatsApp el teléfono se toma del número de la persona automáticamente.

## funnel y estados_del_equipo
- `funnel`: los estados en orden. Debe incluir `agendado`. El estado solo avanza.
- `estados_del_equipo`: los que solo marca una persona (el agente nunca los escribe).

## momentos (seguimientos)
Cada momento: `id`, `cuando` (una sola clave) y `texto`; opcional `solo_si_estado`.

| `cuando` | Se programa | Ejemplo |
|---|---|---|
| `antes_de_cita_horas: 24` | Al agendar, 24 h antes de la cita | recordatorio |
| `despues_de_cita_horas: 3` | Al agendar, 3 h después de la cita | ¿cómo te fue? |
| `sin_respuesta_horas: 48` | Cada vez que la persona escribe, se reinicia | reactivación |

En `texto` se pueden usar: `{nombre}`, `{hora}`, `{fecha}`, `{sucursal}`, `{direccion}`, `{negocio}`, `{agente}`.

## reglas_envio
- `max_por_persona_dia`: tope de seguimientos por persona al día.
- `ventana_horas`: ventana de WhatsApp (24). Fuera de ella, Meta solo permite plantillas aprobadas.
- `horario`: entre qué horas se pueden enviar seguimientos.
- `palabra_baja`: si la persona la escribe, no se le vuelve a escribir.

## crm
`supabase: true` copia leads, citas y mensajes a Supabase (ver `supabase/esquema.sql`).

## .env (llaves y conexiones)
Ver los comentarios de `.env.example`. Reglas: el `.env` se crea a mano en cada computadora,
nunca se sube a GitHub y nunca se pega en un chat.
