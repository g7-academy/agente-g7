"""El programa de los seguimientos: revisa cada minuto qué mensajes programados ya toca enviar.

Corre separado del que contesta:   python -m app.programador
Para probar una sola vuelta:        python -m app.programador --una-vez
"""
from __future__ import annotations

import argparse
import asyncio

from app import db
from app.canales import enviar
from app.momentos import ejecutar_pendientes
from app.negocio import negocio
from app.obs import log


async def principal(una_vez: bool, cada: int) -> None:
    n = negocio()
    db.iniciar()
    log("programador_arranque", cada_segundos=cada)
    while True:
        try:
            resumen = await ejecutar_pendientes(n, db.sesion, enviar)
            if any(resumen.values()):
                log("programador_vuelta", **resumen)
            if una_vez:
                print(resumen)
                return
        except Exception as e:  # una vuelta fallida no detiene al programador
            log("programador_error", error=f"{type(e).__name__}: {e}")
            if una_vez:
                raise
        await asyncio.sleep(cada)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--una-vez", action="store_true")
    ap.add_argument("--cada", type=int, default=60, help="segundos entre vueltas")
    a = ap.parse_args()
    asyncio.run(principal(a.una_vez, a.cada))
