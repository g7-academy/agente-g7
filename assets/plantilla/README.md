# Mi agente

Agente conversacional creado con la skill **agente-g7** de G7 Academy (curso Zero to Hero).

## Empezar

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   ·   Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
python scripts/verificar_config.py
python -m pytest -q
python scripts/chat_local.py --falso     # sin llave ni costo
python scripts/chat_local.py             # con Claude (ant auth login o ANTHROPIC_API_KEY en .env)
```

## Lo que vas a editar

- `agente.yaml`: todos los datos de tu negocio (catálogo, precios, reglas, seguimientos).
- `prompts/system_prompt.md`: identidad, tono y reglas del agente. Sube la versión y publícala con
  `python scripts/publicar_prompt.py --notas "qué cambió"`.
- `.env`: tus llaves. Nunca lo subas a GitHub.

## Comandos útiles

| Para | Comando |
|---|---|
| Platicar en la terminal | `python scripts/chat_local.py [--falso]` |
| Conectar Telegram sin servidor | `python scripts/telegram_polling.py [--falso]` |
| Ver personas, citas y seguimientos | `python scripts/ver_datos.py` |
| Ver una conversación | `python scripts/ver_datos.py --lead 3` |
| Regresar al agente una conversación escalada | `python scripts/ver_datos.py --devolver 3` |
| Correr los seguimientos una vez | `python -m app.programador --una-vez` |
| Levantar la API | `uvicorn app.main:app --reload` → http://localhost:8000/health |
| Ver versiones del prompt | `python scripts/publicar_prompt.py --lista` |
