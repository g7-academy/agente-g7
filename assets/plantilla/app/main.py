"""El programa que contesta: una sola puerta (FastAPI) para todos los canales.

Arranque local:  uvicorn app.main:app --reload --port 8000
Rutas:
  GET  /health              ¿está sano? (versión del prompt, base, memoria)
  POST /chat                prueba web: {"usuario": "ana", "texto": "hola"} → respuesta directa
  POST /webhook/telegram    Telegram avisa aquí cada mensaje (opcional; para empezar usa telegram_polling.py)
  GET  /webhook/whatsapp    verificación de Meta (hub.challenge)
  POST /webhook/whatsapp    Meta avisa aquí cada mensaje de WhatsApp
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import text

from app import db
from app.canales import CANALES, Entrante, enviar
from app.config import ajustes
from app.negocio import negocio
from app.obs import log
from app.procesador import Entrada, Procesador, asegurar_prompt

estado: dict = {}


@asynccontextmanager
async def ciclo(app: FastAPI):
    n = negocio()  # valida agente.yaml al arrancar: si hay PENDIENTE, no arranca
    db.iniciar()
    estado["version_prompt"] = asegurar_prompt()
    estado["procesador"] = Procesador(n)
    estado["entrada"] = Entrada(estado["procesador"], enviar, n.espera_segundos)
    log("arranque", agente=n.agente.nombre, prompt=estado["version_prompt"], memoria=estado["procesador"].memoria.tipo)
    yield


app = FastAPI(title="Agente G7", lifespan=ciclo)


@app.get("/health")
def health():
    p: Procesador = estado["procesador"]
    with db.sesion() as s:
        s.execute(text("SELECT 1"))
        pv = db.prompt_activo(s)
    return {"ok": True, "agente": p.n.agente.nombre, "prompt": pv.version if pv else None,
            "memoria": p.memoria.tipo, "memoria_ok": p.memoria.ok(), "crm": p.crm.activo,
            "modelo": "falso" if ajustes().llm_falso else p.n.modelo.id}


class Chat(BaseModel):
    usuario: str
    texto: str
    nombre: str = ""


@app.post("/chat")
async def chat(c: Chat):
    if not ajustes().chat_web_habilitado:
        raise HTTPException(404)
    respuesta = await estado["procesador"].turno(Entrante("web", c.usuario, c.nombre, c.texto))
    return {"respuesta": respuesta}


@app.post("/webhook/telegram")
async def webhook_telegram(request: Request):
    secreto = ajustes().telegram_secreto_webhook
    if secreto and request.headers.get("X-Telegram-Bot-Api-Secret-Token") != secreto:
        raise HTTPException(403)
    for e in CANALES["telegram"].leer(await request.json()):
        estado["entrada"].recibir(e)
    return {"ok": True}


@app.get("/webhook/whatsapp")
def verificar_whatsapp(request: Request):
    q = request.query_params
    if q.get("hub.mode") == "subscribe" and q.get("hub.verify_token") == ajustes().meta_verify_token:
        return Response(q.get("hub.challenge", ""), media_type="text/plain")
    raise HTTPException(403)


@app.post("/webhook/whatsapp")
async def webhook_whatsapp(request: Request):
    cuerpo = await request.body()
    wa = CANALES["whatsapp"]
    if not wa.firma_valida(cuerpo, request.headers.get("X-Hub-Signature-256")):
        log("whatsapp_firma_invalida")
        raise HTTPException(403)
    for e in wa.leer(await request.json()):
        estado["entrada"].recibir(e)
    return {"ok": True}  # Meta necesita un 200 rápido; la respuesta sale después
