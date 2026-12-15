---
name: agente-g7
description: Crea un agente conversacional completo (WhatsApp, Telegram o web) con la arquitectura del curso Zero to Hero de G7 Academy, a partir de los datos y parámetros del propio alumno. FastAPI + Redis (memoria corta) + SQLite (estado) + Supabase opcional (CRM) + Claude con respuesta en JSON, guardianes, seguimientos programados, salud y bitácora. Úsalo cuando el alumno pida "crea mi agente", "quiero un chatbot para mi negocio", "arma el bot con la arquitectura de Tango", "agente de WhatsApp", "agente de ventas", "bot que agende citas", o cuando quiera cambiar los datos, el prompt, los seguimientos o los canales de un agente creado con esta skill.
---

# Agente G7: tu agente con la arquitectura del curso

Esta skill construye un agente de ventas o atención por chat con la misma arquitectura que vimos en clase
(sección "Tango por dentro"): una sola entrada para varios canales, tres memorias, el prompt en capas, la
respuesta en JSON revisada por guardianes, dos relojes (contesta y también da seguimiento) y reglas claras con el CRM.

El código ya viene hecho en `assets/plantilla/`. Tu trabajo no es reescribirlo: es **llenarlo con los datos
del alumno**, probarlo con él y ayudarle a ponerlo en línea. Los datos del negocio viven en un solo archivo,
`agente.yaml`; el código no lleva nada del negocio escrito a mano.

Antes de explicar algo de la arquitectura, lee `references/arquitectura.md`. Para los campos de
`agente.yaml`, `references/configuracion.md`. Para canales, `references/canales.md`. Para el servidor,
`references/despliegue.md`. Si algo falla, `references/problemas.md`.

## Flujo de trabajo

Sigue los pasos en orden. Habla con el alumno en español, sin jerga innecesaria, y dile en cada paso qué
hiciste y qué sigue.

### 1. Reúne los datos del alumno

Busca primero lo que ya hizo en el curso, en la carpeta actual y en `mi-caso/`: `briefing.md`,
`objetos.md`, `anatomia.md`, `ejemplos.json`. Úsalos como fuente.

Lo que falte, pregúntalo en **una sola tanda**, agrupado, con un ejemplo por pregunta:

- Nombre del agente, nombre del negocio, giro y ciudad.
- Objetivo de la conversación: qué cuenta como éxito (agendar una cita, una visita, una cotización…).
- Tono: formal o de tú, emojis sí o no, largo de los mensajes.
- Canales: Telegram (recomendado para empezar), WhatsApp, o solo la página de prueba.
- Sucursales o lugares, con dirección; servicios y horarios por día.
- Precios y promociones vigentes.
- Reglas del negocio: qué se puede prometer, qué no, cuándo pasar el caso a una persona.
- Preguntas frecuentes con su respuesta.
- Seguimientos que quiere: recordatorio antes de la cita, mensaje después, reactivación si no contesta.
- Si ya tiene un proyecto de Supabase para el CRM (opcional).

**No inventes datos del negocio**: precios, direcciones, horarios o promociones. Si el alumno no los tiene,
deja el campo con `PENDIENTE` y díselo al final. El agente se niega a arrancar con `PENDIENTE` en campos
obligatorios, para que nunca le conteste a un cliente con datos falsos.

### 2. Crea el proyecto

```bash
python "<ruta de esta skill>/scripts/crear_agente.py" <carpeta-destino> --nombre "<Nombre del agente>"
```

Copia la plantilla completa, crea `.env` a partir de `.env.example` y no sobrescribe una carpeta con archivos
(usa `--forzar` solo si el alumno lo pide). Después, todo el trabajo es dentro de `<carpeta-destino>`.

### 3. Llena `agente.yaml` y el prompt

- Escribe `agente.yaml` con los datos del paso 1, respetando la estructura (ver `references/configuracion.md`).
- Ajusta `prompts/system_prompt.md`: solo las secciones de identidad, tono y reglas propias. Las capas
  "No inventar" y "Formato de salida" no se quitan: los guardianes dependen de ellas. Sube la versión
  de la primera línea (`<!-- version: v1.0.0 -->`) cada vez que lo cambies.
- Corre `python scripts/verificar_config.py` y corrige lo que reporte.

### 4. Instala y prueba sin gastar

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    ·    Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q
python scripts/chat_local.py --falso
```

`--falso` usa un modelo de práctica que no llama a ninguna API: sirve para probar la tubería completa
(memoria, guardianes, citas, seguimientos) sin llaves ni costo. Muéstrale al alumno una conversación
que termine en una cita y enséñale dónde quedó guardada (`python scripts/ver_datos.py`).

### 5. Conecta el modelo de verdad

En su computadora, lo más sencillo es que el alumno corra `ant auth login` (inicia sesión en su cuenta de
Claude Console desde el navegador; no hay llave que copiar). La alternativa es una API key: la pega en `.env`
(`ANTHROPIC_API_KEY=`) **él mismo, en el archivo**. Nunca le pidas que pegue una llave en el chat ni la imprimas.
Si Claude Code le avisa que su propio `/login` está por vencer, que corra `/login` antes de seguir.
En el servidor siempre se usa la API key en `.env`. Luego `python scripts/chat_local.py` (sin `--falso`).
Por defecto se usa `claude-opus-5-5` con esfuerzo `low`, que va bien para conversación; ambos se cambian
en `agente.yaml` (`modelo.id`, `modelo.esfuerzo`) si el alumno lo decide.

Antes de cada prueba con el modelo real, avísale que cada mensaje consume tokens de su cuenta.

### 6. Canales

Empieza por Telegram con `python scripts/telegram_polling.py`: no necesita servidor ni dominio.
WhatsApp requiere servidor con HTTPS y una app de Meta: sigue `references/canales.md` paso a paso.
Agregar un canal es agregar un adaptador en `app/canales/`; el núcleo no se toca.

### 7. Seguimientos

Los mensajes programados viven en `agente.yaml > momentos` y los envía otro proceso:
`python -m app.programador`. Explícale al alumno las reglas de `reglas_envio` (ventana de 24 h, tope diario,
horario, palabra de baja) antes de encenderlo, y prueba con `--una-vez` primero.

### 8. Ponerlo en línea

Sigue `references/despliegue.md`: servidor con Linux, `git pull`, `.env` creado a mano en el servidor,
PM2 con `ecosystem.config.js` (el que contesta, el de seguimientos y el de Telegram), y `/health` para revisar.
Si el servidor es compartido, como el del curso, lee primero la sección "Servidor compartido" y pregúntale al
alumno qué `PUERTO` le tocó.

## Reglas para ti

- No quites ni debilites los guardianes, la regla de "el estado solo avanza", la palabra de baja ni los topes
  de envío. Si el alumno quiere cambiar algo de eso, explícale qué protege y que lo decida él.
- Todo dato del negocio va en `agente.yaml`; no lo escribas dentro del código ni del prompt fijo.
- Las llaves y tokens van solo en `.env`, que nunca se sube a GitHub (ya está en `.gitignore`).
- Si cambias código, corre `python -m pytest -q` antes de decir que terminaste.
- No envíes mensajes reales a personas (WhatsApp, Telegram) sin que el alumno lo confirme.
- Cuando el alumno no entienda una pieza, explícala con su propio negocio como ejemplo, no con Tango.
