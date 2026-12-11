"""El núcleo: los siete pasos de cada mensaje.

Recibe → Recuerda → Consulta → Piensa → Verifica → Responde → Registra.
No sabe de qué canal vino el mensaje: recibe siempre un Entrante (app/canales.py).
"""
from __future__ import annotations

import asyncio
import json
import re
from datetime import date
from pathlib import Path

from sqlalchemy import select

from app import estado as reglas_estado
from app import momentos
from app.canales import Entrante
from app.config import RAIZ
from app.crm import CRM
from app.db import Cita, Lead, Mensaje, PromptVersion, ahora_utc, prompt_activo, sesion
from app.guardianes import Respuesta, revisar
from app.llm import RechazoModelo, capa_fija, capa_viva, crear_cliente, mensajes_para_modelo
from app.memoria import MemoriaCorta
from app.negocio import Negocio, normalizar
from app.obs import alerta, log, nuevo_turno

MENSAJE_DE_RESPALDO = "Gracias por escribir. Le paso tu mensaje a alguien del equipo para darte la mejor respuesta."
ARCHIVO_PROMPT = RAIZ / "prompts" / "system_prompt.md"


def version_de(texto: str) -> str:
    m = re.match(r"<!--\s*version:\s*(\S+)\s*-->", texto.strip())
    return m.group(1) if m else "v0.0.0"


def asegurar_prompt(ruta: Path = ARCHIVO_PROMPT) -> str:
    """Si la base no tiene prompt activo, publica el del archivo. Devuelve la versión activa."""
    with sesion() as s:
        activo = prompt_activo(s)
        if activo:
            return activo.version
        texto = ruta.read_text(encoding="utf-8")
        pv = PromptVersion(version=version_de(texto), contenido=texto, activa=True, notas="versión inicial")
        s.add(pv)
        s.commit()
        return pv.version


class Procesador:
    def __init__(self, n: Negocio, llm=None, memoria: MemoriaCorta | None = None, crm: CRM | None = None) -> None:
        self.n = n
        self.llm = llm or crear_cliente(n)
        self.memoria = memoria or MemoriaCorta(n.memoria.mensajes_recientes, n.memoria.horas_memoria_corta)
        self.crm = crm or CRM(n.crm.supabase)
        self._candados: dict[str, asyncio.Lock] = {}

    def _candado(self, clave: str) -> asyncio.Lock:
        return self._candados.setdefault(clave, asyncio.Lock())

    async def turno(self, e: Entrante) -> str | None:
        clave = f"{e.canal}:{e.canal_id}"
        async with self._candado(clave):  # una persona = un turno a la vez
            return await self._turno(e, clave)

    async def _turno(self, e: Entrante, clave: str) -> str | None:
        n = self.n
        turno = nuevo_turno()
        log("entrante", canal=e.canal, canal_id=e.canal_id, largo=len(e.texto))

        # 1 · RECIBE: identifica a la persona en este canal
        with sesion() as s:
            lead = s.scalars(select(Lead).where(Lead.canal == e.canal, Lead.canal_id == e.canal_id)).first()
            if lead is None:
                lead = Lead(canal=e.canal, canal_id=e.canal_id, nombre=e.nombre or None,
                            telefono=e.canal_id if e.canal == "whatsapp" else None)
                s.add(lead)
                s.flush()
            lead.ultimo_entrante = ahora_utc()
            s.add(Mensaje(lead_id=lead.id, rol="usuario", texto=e.texto, turno=turno))

            if normalizar(e.texto) == normalizar(n.reglas_envio.palabra_baja):
                lead.baja = True
                momentos.cancelar(s, lead.id, "la persona pidió baja")
                s.commit()
                respuesta = "Listo, ya no te enviaremos mensajes. Si algún día quieres volver, aquí estamos."
                self._guardar_salida(lead.id, respuesta, turno)
                return respuesta
            if lead.baja:  # volvió a escribir: se reactiva
                lead.baja = False
            if lead.escalado:
                s.commit()
                log("en_manos_del_equipo", lead=lead.id)
                return None  # la conversación la lleva una persona
            momentos.reprogramar_reactivacion(s, n, lead)
            s.commit()
            lead_id = lead.id

        # 2 · RECUERDA: la plática reciente (si la memoria corta está vacía, se recarga de la libreta)
        if self.memoria.vacia(clave):
            with sesion() as s:
                previos = s.scalars(select(Mensaje).where(Mensaje.lead_id == lead_id).order_by(Mensaje.id.desc())
                                    .limit(n.memoria.mensajes_recientes)).all()
            for m in reversed(previos):
                self.memoria.agregar(clave, m.rol, m.texto)
        else:
            self.memoria.agregar(clave, "usuario", e.texto)

        # 3 · CONSULTA: solo lo relevante para esta persona
        with sesion() as s:
            lead = s.get(Lead, lead_id)
            cita = s.scalars(select(Cita).where(Cita.lead_id == lead_id, Cita.estado == "activa",
                                                Cita.fecha >= n.ahora().date().isoformat())
                             .order_by(Cita.fecha, Cita.hora)).first()
            ficha = {"nombre": lead.nombre, "telefono": lead.telefono, "correo": lead.correo,
                     "sucursal": lead.sucursal, "estado": lead.estado, "canal": lead.canal}
            cita_d = {"fecha": cita.fecha, "hora": cita.hora, "sucursal": cita.sucursal} if cita else None
            pv = prompt_activo(s)
            plantilla = pv.contenido if pv else ARCHIVO_PROMPT.read_text(encoding="utf-8")
            version = pv.version if pv else version_de(plantilla)

        fijo = capa_fija(plantilla, n)
        vivo = capa_viva(n, ficha, cita_d)
        mensajes = mensajes_para_modelo(self.memoria.recientes(clave))

        # 4 · PIENSA y 5 · VERIFICA: el modelo propone, los guardianes revisan
        respuesta: Respuesta | None = None
        errores: list[str] = []
        for intento in range(n.modelo.reintentos_guardianes + 1):
            try:
                crudo = await self.llm.responder(fijo, vivo, mensajes, {"ficha": ficha, "cita": cita_d})
            except RechazoModelo as ex:
                log("modelo_rechazo", detalle=str(ex))
                errores = ["rechazo del modelo"]
                break
            except Exception as ex:
                log("modelo_error", error=f"{type(ex).__name__}: {ex}")
                await alerta(f"El modelo falló con {lead_id=}: {type(ex).__name__}")
                errores = ["error del modelo"]
                break
            respuesta, errores = revisar(crudo, n, ficha)
            log("modelo", prompt=version, intento=intento + 1, intencion=crudo.get("intencion"), errores=errores)
            if not errores:
                break
            mensajes = mensajes + [
                {"role": "assistant", "content": json.dumps(crudo, ensure_ascii=False)},
                {"role": "user", "content": "[Revisión automática, no la menciones] Tu respuesta tiene errores: "
                                            + " ".join(errores) + " Corrige y responde de nuevo solo con el JSON."},
            ]

        if errores or respuesta is None:
            texto = MENSAJE_DE_RESPALDO
            await self._escalar(lead_id, "los guardianes no aprobaron la respuesta: " + "; ".join(errores))
            self._guardar_salida(lead_id, texto, turno)
            self.memoria.agregar(clave, "agente", texto)
            return texto

        # 6 · RESPONDE (el canal lo envía quien llamó a turno) y 7 · REGISTRA
        await self._registrar(lead_id, respuesta, turno)
        self.memoria.agregar(clave, "agente", respuesta.mensaje)
        return respuesta.mensaje

    def _guardar_salida(self, lead_id: int, texto: str, turno: str) -> None:
        with sesion() as s:
            s.add(Mensaje(lead_id=lead_id, rol="agente", texto=texto, turno=turno))
            s.commit()

    async def _escalar(self, lead_id: int, motivo: str) -> None:
        with sesion() as s:
            lead = s.get(Lead, lead_id)
            lead.escalado = True
            s.commit()
            quien = lead.nombre or lead.canal_id
            canal = lead.canal
        log("escalado", lead=lead_id, motivo=motivo)
        await alerta(f"{quien} ({canal}) necesita a una persona: {motivo}")

    async def _registrar(self, lead_id: int, r: Respuesta, turno: str) -> None:
        n = self.n
        nueva_cita = None
        escalar_motivo = None
        with sesion() as s:
            lead = s.get(Lead, lead_id)
            for campo in ("nombre", "telefono", "correo"):
                valor = getattr(r.datos, campo).strip()
                if valor:
                    setattr(lead, campo, valor)
            if r.datos.sucursal and (suc := n.sucursal(r.datos.sucursal)):
                lead.sucursal = suc.id

            for a in r.acciones:
                if a.tipo == "agendar_cita":
                    previas = s.scalars(select(Cita).where(Cita.lead_id == lead.id, Cita.estado == "activa")).all()
                    for c in previas:  # reagendar = cancelar la anterior y crear la nueva
                        c.estado = "cancelada"
                        momentos.cancelar(s, lead.id, "cita reagendada", cita_id=c.id)
                    suc = n.sucursal(a.sucursal)
                    dia = date.fromisoformat(a.fecha)
                    servicio = next((h.servicio for h in n.horarios_del_dia(suc, dia) if h.hora == a.hora), "")
                    nueva_cita = Cita(lead_id=lead.id, sucursal=suc.id, fecha=a.fecha, hora=a.hora, servicio=servicio)
                    s.add(nueva_cita)
                    s.flush()
                    lead.sucursal = suc.id
                    momentos.programar_cita(s, n, lead, nueva_cita)
                elif a.tipo == "cancelar_cita":
                    for c in s.scalars(select(Cita).where(Cita.lead_id == lead.id, Cita.estado == "activa")).all():
                        c.estado = "cancelada"
                        momentos.cancelar(s, lead.id, "cita cancelada", cita_id=c.id)
                elif a.tipo == "escalar":
                    escalar_motivo = a.motivo or "lo pidió la conversación"

            hay_cita = s.scalars(select(Cita).where(Cita.lead_id == lead.id, Cita.estado == "activa")).first() is not None
            estado_crm = await self.crm.estado_en_crm(lead)
            if estado_crm in n.funnel:  # el equipo pudo haberlo avanzado desde el panel
                lead.estado = reglas_estado.avanzar(lead.estado, estado_crm, n.funnel, n.estados_del_equipo, por_equipo=True)
            propuesto = reglas_estado.estado_por_intencion(r.intencion, hay_cita)
            lead.estado = reglas_estado.avanzar(lead.estado, propuesto, n.funnel, n.estados_del_equipo)
            s.add(Mensaje(lead_id=lead.id, rol="agente", texto=r.mensaje, turno=turno))
            s.commit()
            log("registro", lead=lead.id, estado=lead.estado, cita=nueva_cita.id if nueva_cita else None)

            # Copia al CRM (si está activo). Nunca escribe un estado que solo marca el equipo.
            await self.crm.lead(lead, escribir_estado=lead.estado not in n.estados_del_equipo)
            await self.crm.mensaje(lead, "agente", r.mensaje)
            if nueva_cita:
                await self.crm.cita(lead, nueva_cita)
        if escalar_motivo:
            await self._escalar(lead_id, escalar_motivo)


class Entrada:
    """Junta los mensajes que una persona manda en ráfaga y los procesa como un solo turno."""

    def __init__(self, procesador: Procesador, enviar, espera: float) -> None:
        self.p = procesador
        self.enviar = enviar
        self.espera = espera
        self._buzon: dict[str, list[Entrante]] = {}
        self._tareas: dict[str, asyncio.Task] = {}

    def recibir(self, e: Entrante) -> None:
        clave = f"{e.canal}:{e.canal_id}"
        self._buzon.setdefault(clave, []).append(e)
        if (t := self._tareas.get(clave)) and not t.done():
            t.cancel()  # llegó otro mensaje: se reinicia la espera
        self._tareas[clave] = asyncio.create_task(self._despachar(clave))

    async def _despachar(self, clave: str) -> None:
        try:
            await asyncio.sleep(self.espera)
        except asyncio.CancelledError:
            return
        partes = self._buzon.pop(clave, [])
        if not partes:
            return
        junto = Entrante(partes[0].canal, partes[0].canal_id, partes[-1].nombre, "\n".join(p.texto for p in partes))
        try:
            texto = await self.p.turno(junto)
            if texto:
                await self.enviar(junto.canal, junto.canal_id, texto)
        except Exception as ex:
            log("entrada_error", error=f"{type(ex).__name__}: {ex}")
            await alerta(f"Error al atender a {junto.canal}:{junto.canal_id}: {type(ex).__name__}")
