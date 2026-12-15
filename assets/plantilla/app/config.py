"""Ajustes técnicos: salen del archivo .env (llaves, rutas, conexiones).

Los datos del negocio NO van aquí: van en agente.yaml (ver app/negocio.py).
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def _cargar_env(ruta: Path) -> None:
    """Lee un .env sencillo (NOMBRE=valor). No pisa variables que ya existan."""
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        nombre, valor = linea.split("=", 1)
        valor = valor.strip().strip('"').strip("'")
        os.environ.setdefault(nombre.strip(), valor)


def _bool(nombre: str, defecto: bool = False) -> bool:
    return os.environ.get(nombre, str(defecto)).strip().lower() in ("1", "true", "si", "sí", "yes")


def _prefijo_propio() -> str:
    """Un prefijo distinto por carpeta: varios agentes pueden compartir el mismo Redis sin mezclar pláticas."""
    return "agente-" + hashlib.sha1(str(RAIZ).encode("utf-8")).hexdigest()[:8]


@dataclass(frozen=True)
class Ajustes:
    anthropic_api_key: str = ""
    llm_falso: bool = False
    archivo_agente: Path = RAIZ / "agente.yaml"
    base_datos: str = f"sqlite:///{RAIZ / 'datos' / 'agente.db'}"
    redis_url: str = ""
    redis_prefijo: str = "agente"
    carpeta_logs: Path = RAIZ / "logs"
    # Telegram
    telegram_token: str = ""
    telegram_secreto_webhook: str = ""
    alertas_telegram_chat_id: str = ""
    # WhatsApp (Meta Cloud API)
    whatsapp_token: str = ""
    whatsapp_phone_id: str = ""
    meta_app_secret: str = ""
    meta_verify_token: str = ""
    # Supabase (CRM opcional)
    supabase_url: str = ""
    supabase_secret_key: str = ""
    # Seguridad de los endpoints de prueba
    chat_web_habilitado: bool = True
    extras: dict = field(default_factory=dict)


@lru_cache
def ajustes() -> Ajustes:
    _cargar_env(RAIZ / ".env")
    e = os.environ.get
    return Ajustes(
        anthropic_api_key=e("ANTHROPIC_API_KEY", ""),
        llm_falso=_bool("LLM_FALSO"),
        archivo_agente=Path(e("ARCHIVO_AGENTE", str(RAIZ / "agente.yaml"))),
        base_datos=e("BASE_DATOS", f"sqlite:///{RAIZ / 'datos' / 'agente.db'}"),
        redis_url=e("REDIS_URL", ""),
        redis_prefijo=e("REDIS_PREFIJO", "") or _prefijo_propio(),
        carpeta_logs=Path(e("CARPETA_LOGS", str(RAIZ / "logs"))),
        telegram_token=e("TELEGRAM_TOKEN", ""),
        telegram_secreto_webhook=e("TELEGRAM_SECRETO_WEBHOOK", ""),
        alertas_telegram_chat_id=e("ALERTAS_TELEGRAM_CHAT_ID", ""),
        whatsapp_token=e("WHATSAPP_TOKEN", ""),
        whatsapp_phone_id=e("WHATSAPP_PHONE_ID", ""),
        meta_app_secret=e("META_APP_SECRET", ""),
        meta_verify_token=e("META_VERIFY_TOKEN", ""),
        supabase_url=e("SUPABASE_URL", ""),
        supabase_secret_key=e("SUPABASE_SECRET_KEY", ""),
        chat_web_habilitado=_bool("CHAT_WEB_HABILITADO", True),
    )
