# agente-g7 · skill de Claude Code

Skill de **G7 Academy** (curso *Claude: From Zero to Hero*) para que cada alumno cree su propio agente
conversacional completo, con la arquitectura vista en clase y **sus propios datos y parámetros**.

**Qué construye**
- Una sola entrada para Telegram, WhatsApp (Cloud API de Meta) y una ruta web de prueba.
- Siete pasos por mensaje: recibe, recuerda, consulta, piensa, verifica, responde, registra.
- Tres memorias: Redis (plática reciente), SQLite (estado del agente) y Supabase opcional (CRM del equipo).
- Prompt en capas y versionado (se cambia sin reiniciar).
- Respuesta de Claude en JSON con esquema fijo, revisada por guardianes antes de enviarse o guardarse.
- Seguimientos programados en un proceso aparte, con baja, tope diario, horario y "nunca dos veces".
- `/health`, bitácora JSONL por turno, alertas a Telegram, PM2 para el servidor y pruebas con un modelo de práctica.

Todo lo del negocio vive en un solo archivo, `agente.yaml`.

## Instalar la skill

```bash
# Para todos tus proyectos
git clone https://github.com/<usuario>/agente-g7.git ~/.claude/skills/agente-g7
# o solo para un proyecto
git clone https://github.com/<usuario>/agente-g7.git .claude/skills/agente-g7
```

Después, en Claude Code: *"Crea mi agente con la skill agente-g7"*. Claude toma tu `briefing.md` y
`objetos.md` del curso (o te pregunta lo que falte), llena `agente.yaml`, lo prueba contigo sin costo y te
guía para conectarlo a Telegram, WhatsApp y tu servidor.

## Sin Claude Code

```bash
python scripts/crear_agente.py ../mi-agente --nombre "Luna"
cd ../mi-agente && cat README.md
```

## Estructura

```
SKILL.md                 instrucciones para Claude
references/              arquitectura, configuración, canales, despliegue y problemas comunes
scripts/crear_agente.py  copia la plantilla a una carpeta nueva
assets/plantilla/        el agente completo (código, pruebas, prompt, agente.yaml de ejemplo)
```

Requisitos: Python 3.10 o superior. Redis y Supabase son opcionales para practicar.
