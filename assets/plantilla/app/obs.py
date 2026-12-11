"""Bitácora y alertas.

Cada evento queda como una línea JSON en logs/agente.jsonl, con la hora local y el id del turno.
Las alertas (una persona pidió hablar con alguien, algo falló) se mandan a un chat de Telegram si
ALERTAS_TELEGRAM_CHAT_ID está configurado.
"""
from __future__ import annotations

import contextvars
import json
import sys
import uuid
from datetime import datetime

import httpx

turno_actual: contextvars.ContextVar[str] = contextvars.ContextVar("turno", default="-")


def nuevo_turno() -> str:
    t = uuid.uuid4().hex[:8]
    turno_actual.set(t)
    return t


def log(evento: str, **datos) -> None:
    from app.config import ajustes

    linea = {"ts": datetime.now().astimezone().isoformat(timespec="seconds"), "evento": evento,
             "turno": turno_actual.get(), **datos}
    texto = json.dumps(linea, ensure_ascii=False, default=str)
    carpeta = ajustes().carpeta_logs
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        with open(carpeta / "agente.jsonl", "a", encoding="utf-8") as f:
            f.write(texto + "\n")
    except OSError:
        pass
    if evento.endswith("error") or evento.startswith("error"):
        print(texto, file=sys.stderr)


async def alerta(texto: str) -> None:
    """Avisa al equipo. Si no hay chat de alertas configurado, solo queda en la bitácora."""
    from app.config import ajustes

    a = ajustes()
    log("alerta", texto=texto)
    if not (a.telegram_token and a.alertas_telegram_chat_id):
        return
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            await c.post(f"https://api.telegram.org/bot{a.telegram_token}/sendMessage",
                         json={"chat_id": a.alertas_telegram_chat_id, "text": f"⚠️ {texto}"})
    except httpx.HTTPError as e:
        log("alerta_error", error=str(e))
