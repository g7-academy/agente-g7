"""Publica una versión nueva del prompt fijo (prompts/system_prompt.md). No hace falta reiniciar nada.

    python scripts/publicar_prompt.py --notas "qué cambió"
    python scripts/publicar_prompt.py --lista             # ver versiones
    python scripts/publicar_prompt.py --activar v1.0.0    # regresar a una versión anterior

Sube la versión de la primera línea del archivo (<!-- version: v1.1.0 -->) antes de publicar.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select, update  # noqa: E402

from app import db  # noqa: E402
from app.db import PromptVersion  # noqa: E402
from app.procesador import ARCHIVO_PROMPT, version_de  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--notas", default="")
    ap.add_argument("--lista", action="store_true")
    ap.add_argument("--activar")
    a = ap.parse_args()
    db.iniciar()
    with db.sesion() as s:
        if a.lista:
            for pv in s.scalars(select(PromptVersion).order_by(PromptVersion.id)):
                print(f"{'●' if pv.activa else ' '} {pv.version:10} {pv.creado:%Y-%m-%d %H:%M}  {pv.notas or ''}")
            return
        if a.activar:
            pv = s.scalars(select(PromptVersion).where(PromptVersion.version == a.activar)
                           .order_by(PromptVersion.id.desc())).first()
            if not pv:
                sys.exit(f"No existe la versión {a.activar}")
            s.execute(update(PromptVersion).values(activa=False))
            pv.activa = True
            s.commit()
            print(f"Activa: {pv.version}")
            return
        texto = ARCHIVO_PROMPT.read_text(encoding="utf-8")
        version = version_de(texto)
        anterior = db.prompt_activo(s)
        if anterior and anterior.contenido == texto:
            sys.exit("El archivo es igual a la versión activa: no hay nada que publicar.")
        if anterior and anterior.version == version:
            sys.exit(f"La versión {version} ya existe. Súbela en la primera línea del archivo.")
        s.execute(update(PromptVersion).values(activa=False))
        s.add(PromptVersion(version=version, contenido=texto, activa=True, notas=a.notas))
        s.commit()
        print(f"Publicado: {anterior.version if anterior else '(ninguna)'} → {version}")


if __name__ == "__main__":
    main()
