"""Conecta tu agente a Telegram sin servidor ni dominio: le pregunta a Telegram si hay mensajes nuevos.

    python scripts/telegram_polling.py            # con Claude
    python scripts/telegram_polling.py --falso    # con el modelo de práctica

Necesita TELEGRAM_TOKEN en .env (lo da @BotFather). Si tu bot tiene un webhook configurado,
este script lo quita primero, porque Telegram no permite las dos cosas a la vez.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--falso", action="store_true")
    a = ap.parse_args()
    if a.falso:
        os.environ["LLM_FALSO"] = "1"

    from app import db
    from app.canales import CANALES, enviar
    from app.config import ajustes
    from app.negocio import negocio
    from app.procesador import Entrada, Procesador, asegurar_prompt

    token = ajustes().telegram_token
    if not token:
        sys.exit("Falta TELEGRAM_TOKEN en .env. Créalo con @BotFather (ver references/canales.md).")
    n = negocio()
    db.iniciar()
    asegurar_prompt()
    entrada = Entrada(Procesador(n), enviar, n.espera_segundos)
    base = f"https://api.telegram.org/bot{token}"
    desde = 0
    async with httpx.AsyncClient(timeout=40) as c:
        await c.post(f"{base}/deleteWebhook")
        datos = (await c.get(f"{base}/getMe")).json()
        if not datos.get("ok"):
            sys.exit("Telegram no reconoce el TELEGRAM_TOKEN de .env. Cópialo de nuevo desde @BotFather.")
        yo = datos["result"]
        print(f"Escuchando a @{yo['username']}. Escríbele desde Telegram. Ctrl+C para salir.")
        while True:
            try:
                r = await c.get(f"{base}/getUpdates", params={"offset": desde, "timeout": 30})
                for update in r.json().get("result", []):
                    desde = update["update_id"] + 1
                    for e in CANALES["telegram"].leer(update):
                        print(f"← {e.nombre or e.canal_id}: {e.texto}")
                        entrada.recibir(e)
            except httpx.HTTPError as ex:
                print("Error de red, reintento en 5 s:", type(ex).__name__)
                await asyncio.sleep(5)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
