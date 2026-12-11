"""Mira lo que el agente guardó en su libreta (SQLite).

    python scripts/ver_datos.py                 # personas, citas y seguimientos
    python scripts/ver_datos.py --lead 3        # la conversación completa de una persona
    python scripts/ver_datos.py --devolver 3    # regresa al agente una conversación escalada
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from sqlalchemy import select  # noqa: E402

from app import db  # noqa: E402
from app.db import Cita, Lead, Mensaje, Momento  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lead", type=int)
    ap.add_argument("--devolver", type=int)
    a = ap.parse_args()
    db.iniciar()
    with db.sesion() as s:
        if a.devolver:
            lead = s.get(Lead, a.devolver)
            if not lead:
                sys.exit("No existe esa persona.")
            lead.escalado = False
            s.commit()
            print(f"La conversación con {lead.nombre or lead.canal_id} regresó al agente.")
            return
        if a.lead:
            for m in s.scalars(select(Mensaje).where(Mensaje.lead_id == a.lead).order_by(Mensaje.id)):
                print(f"[{m.creado:%d/%m %H:%M}] {m.rol:8} {m.texto}")
            return
        print("PERSONAS")
        for l in s.scalars(select(Lead).order_by(Lead.id)):
            marca = " · ESCALADA" if l.escalado else (" · BAJA" if l.baja else "")
            print(f"  #{l.id} {l.nombre or '-':15} {l.canal:9} {l.estado:11} tel:{l.telefono or '-'} suc:{l.sucursal or '-'}{marca}")
        print("\nCITAS")
        for c in s.scalars(select(Cita).order_by(Cita.fecha, Cita.hora)):
            print(f"  #{c.id} persona #{c.lead_id} {c.fecha} {c.hora} {c.sucursal} {c.servicio or ''} [{c.estado}]")
        print("\nSEGUIMIENTOS")
        for m in s.scalars(select(Momento).order_by(Momento.ejecutar_en)):
            print(f"  #{m.id} persona #{m.lead_id} {m.tipo:16} {m.ejecutar_en:%Y-%m-%d %H:%M} UTC [{m.estado}] {m.motivo or ''}")


if __name__ == "__main__":
    main()
