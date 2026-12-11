"""Crea un proyecto de agente nuevo a partir de la plantilla de la skill.

    python crear_agente.py <carpeta-destino> [--nombre "Luna"] [--forzar]

- Copia assets/plantilla completa (sin cachés ni bases de datos).
- Crea .env a partir de .env.example (vacío: el alumno pega sus llaves).
- Si se da --nombre, lo pone en agente.yaml.
- No escribe sobre una carpeta que ya tiene archivos, salvo con --forzar.
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

PLANTILLA = Path(__file__).resolve().parent.parent / "assets" / "plantilla"
IGNORAR = shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.db", "*.db-*", "datos", "logs", ".env", ".venv")


def main() -> int:
    ap = argparse.ArgumentParser(description="Crea un agente con la arquitectura de G7 Academy")
    ap.add_argument("destino")
    ap.add_argument("--nombre", help="nombre del agente")
    ap.add_argument("--forzar", action="store_true", help="copiar aunque la carpeta tenga archivos")
    a = ap.parse_args()

    destino = Path(a.destino).resolve()
    if destino.exists() and any(destino.iterdir()) and not a.forzar:
        print(f"La carpeta {destino} ya tiene archivos. Usa otra o agrega --forzar.")
        return 1
    shutil.copytree(PLANTILLA, destino, ignore=IGNORAR, dirs_exist_ok=True)

    env = destino / ".env"
    if not env.exists():
        shutil.copy(destino / ".env.example", env)

    if a.nombre:
        yaml_path = destino / "agente.yaml"
        texto = yaml_path.read_text(encoding="utf-8")
        texto = re.sub(r"(?m)^(\s+nombre:\s*)Luna(\s+#.*)?$", lambda m: f"{m.group(1)}{a.nombre}{m.group(2) or ''}", texto, count=1)
        yaml_path.write_text(texto, encoding="utf-8")

    print(f"Agente creado en {destino}")
    print("Siguientes pasos:")
    print("  1. Llena agente.yaml con los datos de tu negocio")
    print("  2. python scripts/verificar_config.py")
    print("  3. python -m venv .venv && pip install -r requirements.txt")
    print("  4. python scripts/chat_local.py --falso")
    return 0


if __name__ == "__main__":
    sys.exit(main())
