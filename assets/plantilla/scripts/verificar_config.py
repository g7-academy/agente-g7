"""Revisa agente.yaml, el prompt y el .env antes de arrancar. Dice qué falta, en español.

    python scripts/verificar_config.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from pydantic import ValidationError  # noqa: E402

from app.config import RAIZ, ajustes  # noqa: E402
from app.negocio import cargar  # noqa: E402

OK, AVISO, MAL = "✓", "!", "✗"


def main() -> int:
    problemas = 0
    a = ajustes()
    try:
        n = cargar(a.archivo_agente)
        print(f"{OK} agente.yaml es válido: {n.agente.nombre} de {n.agente.negocio}")
    except ValidationError as e:
        print(f"{MAL} agente.yaml tiene errores:")
        for err in e.errors():
            print("   -", ".".join(str(x) for x in err["loc"]), "→", err["msg"])
        return 1
    except Exception as e:
        print(f"{MAL} No pude leer agente.yaml: {e}")
        return 1

    if faltan := n.pendientes():
        problemas += 1
        print(f"{MAL} Datos PENDIENTE (el agente no arranca así): {', '.join(faltan)}")
    for s in n.catalogo.sucursales:
        if not s.horarios:
            print(f"{AVISO} La sucursal {s.nombre} no tiene horarios: no se podrá agendar ahí.")
    if not n.catalogo.precios:
        print(f"{AVISO} No hay precios: el agente dirá que no tiene ese dato.")

    prompt = (RAIZ / "prompts" / "system_prompt.md").read_text(encoding="utf-8")
    if not prompt.lstrip().startswith("<!-- version:"):
        problemas += 1
        print(f"{MAL} prompts/system_prompt.md debe empezar con <!-- version: vX.Y.Z -->")
    for capa in ("No inventar", "Formato de salida"):
        if capa not in prompt:
            problemas += 1
            print(f"{MAL} El prompt perdió la capa '{capa}': los guardianes dependen de ella.")

    if a.llm_falso:
        print(f"{AVISO} LLM_FALSO=1: se usa el modelo de práctica, no Claude.")
    elif not a.anthropic_api_key:
        print(f"{AVISO} Sin ANTHROPIC_API_KEY en .env (o usa 'ant auth login'). Para practicar: chat_local.py --falso")
    else:
        print(f"{OK} Llave de Anthropic presente ({n.modelo.id}, esfuerzo {n.modelo.esfuerzo})")
    print(f"{OK if a.telegram_token else AVISO} Telegram {'configurado' if a.telegram_token else 'sin TELEGRAM_TOKEN'}")
    wa = all([a.whatsapp_token, a.whatsapp_phone_id, a.meta_app_secret, a.meta_verify_token])
    print(f"{OK if wa else AVISO} WhatsApp {'configurado' if wa else 'incompleto (opcional)'}")
    print(f"{OK if a.redis_url else AVISO} Memoria corta: {'Redis' if a.redis_url else 'local (se borra al reiniciar)'}")
    if n.crm.supabase and not (a.supabase_url and a.supabase_secret_key):
        problemas += 1
        print(f"{MAL} crm.supabase está activo pero faltan SUPABASE_URL o SUPABASE_SECRET_KEY en .env")
    if not (RAIZ / ".gitignore").exists() or ".env" not in (RAIZ / ".gitignore").read_text(encoding="utf-8"):
        problemas += 1
        print(f"{MAL} .gitignore debe incluir .env para no subir tus llaves a GitHub")

    print("\nTodo listo." if not problemas else f"\n{problemas} problema(s) por resolver.")
    return 1 if problemas else 0


if __name__ == "__main__":
    sys.exit(main())
