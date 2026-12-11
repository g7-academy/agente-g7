"""Platica con tu agente en la terminal, sin canales ni servidor.

    python scripts/chat_local.py --falso     # modelo de práctica: sin llave y sin costo
    python scripts/chat_local.py             # Claude de verdad (necesita ANTHROPIC_API_KEY en .env)

Escribe 'salir' para terminar. Cada vez que corres el script eres la misma persona (--usuario cambia eso).
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--falso", action="store_true", help="usar el modelo de práctica")
    ap.add_argument("--usuario", default="consola-1")
    a = ap.parse_args()
    if a.falso:
        os.environ["LLM_FALSO"] = "1"

    from app import db
    from app.canales import Entrante
    from app.negocio import negocio
    from app.procesador import Procesador, asegurar_prompt

    n = negocio()
    db.iniciar()
    asegurar_prompt()
    p = Procesador(n)
    modo = "modelo de práctica" if a.falso else n.modelo.id
    print(f"Platicando con {n.agente.nombre} ({modo}). Escribe 'salir' para terminar.\n")
    while True:
        try:
            texto = input("tú > ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if texto.lower() in ("salir", "exit", "quit"):
            break
        if not texto:
            continue
        respuesta = await p.turno(Entrante("consola", a.usuario, "", texto))
        print(f"{n.agente.nombre} > {respuesta or '(la conversación la lleva una persona del equipo)'}\n")


if __name__ == "__main__":
    asyncio.run(main())
