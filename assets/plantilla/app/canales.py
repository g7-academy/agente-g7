"""La entrada: un adaptador por canal. Cada uno sabe leer lo que llega y enviar la respuesta.

El núcleo (app/procesador.py) recibe siempre lo mismo: canal, id de la persona, nombre y texto.
Agregar un canal = agregar una clase aquí y registrarla en CANALES. El núcleo no cambia.
"""
from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass

import httpx

from app.config import ajustes
from app.obs import log


@dataclass
class Entrante:
    canal: str
    canal_id: str
    nombre: str
    texto: str


class Telegram:
    nombre = "telegram"

    def leer(self, update: dict) -> list[Entrante]:
        msg = update.get("message") or update.get("edited_message") or {}
        texto = msg.get("text")
        if not texto:
            return []
        quien = msg.get("from", {})
        nombre = " ".join(x for x in (quien.get("first_name"), quien.get("last_name")) if x)
        return [Entrante("telegram", str(msg["chat"]["id"]), nombre, texto)]

    async def enviar(self, canal_id: str, texto: str) -> None:
        token = ajustes().telegram_token
        if not token:
            raise RuntimeError("falta TELEGRAM_TOKEN en .env")
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": canal_id, "text": texto})
            r.raise_for_status()


class WhatsApp:
    """WhatsApp Cloud API de Meta. Ver references/canales.md para crear la app y el número."""
    nombre = "whatsapp"
    VERSION_GRAPH = "v21.0"

    def firma_valida(self, cuerpo: bytes, firma: str | None) -> bool:
        secreto = ajustes().meta_app_secret
        if not secreto or not firma or not firma.startswith("sha256="):
            return False
        esperado = hmac.new(secreto.encode(), cuerpo, hashlib.sha256).hexdigest()
        return hmac.compare_digest(esperado, firma.removeprefix("sha256="))

    def leer(self, cuerpo: dict) -> list[Entrante]:
        salida: list[Entrante] = []
        for entry in cuerpo.get("entry", []):
            for cambio in entry.get("changes", []):
                valor = cambio.get("value", {})
                nombres = {c.get("wa_id"): c.get("profile", {}).get("name", "") for c in valor.get("contacts", [])}
                for m in valor.get("messages", []):
                    if m.get("type") == "text":
                        texto = m["text"]["body"]
                    elif m.get("type") == "button":
                        texto = m["button"].get("text", "")
                    else:
                        texto = "[La persona envió un archivo o audio que el agente no puede leer]"
                    salida.append(Entrante("whatsapp", m["from"], nombres.get(m["from"], ""), texto))
        return salida

    async def enviar(self, canal_id: str, texto: str) -> None:
        a = ajustes()
        if not (a.whatsapp_token and a.whatsapp_phone_id):
            raise RuntimeError("faltan WHATSAPP_TOKEN o WHATSAPP_PHONE_ID en .env")
        url = f"https://graph.facebook.com/{self.VERSION_GRAPH}/{a.whatsapp_phone_id}/messages"
        datos = {"messaging_product": "whatsapp", "to": canal_id, "type": "text", "text": {"body": texto}}
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(url, headers={"Authorization": f"Bearer {a.whatsapp_token}"}, json=datos)
            r.raise_for_status()


class SinEnvio:
    """Canales de prueba (consola y web): la respuesta se devuelve directo, no se 'envía'."""

    def __init__(self, nombre: str) -> None:
        self.nombre = nombre

    async def enviar(self, canal_id: str, texto: str) -> None:
        log("envio_canal_prueba", canal=self.nombre, canal_id=canal_id)


CANALES = {"telegram": Telegram(), "whatsapp": WhatsApp(), "web": SinEnvio("web"), "consola": SinEnvio("consola")}


async def enviar(canal: str, canal_id: str, texto: str) -> None:
    await CANALES[canal].enviar(canal_id, texto)
