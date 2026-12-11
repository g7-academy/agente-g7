"""El reloj proactivo: los mensajes que el agente envía por su cuenta.

Reglas que cumplen TODOS los envíos (agente.yaml > reglas_envio):
- Nunca a quien escribió la palabra de baja.
- Se cancelan solos si la persona ya no está en el estado que el momento pide.
- Tope de mensajes por persona al día y horario de envío.
- WhatsApp: fuera de la ventana de 24 h solo se permiten plantillas aprobadas por Meta; aquí se marcan
  como 'vencido' en lugar de enviarse (ver references/canales.md para agregar plantillas).
- Reclamar antes de enviar (pendiente → enviando): un mensaje nunca sale dos veces. Si el envío falla de
  forma dudosa, queda 'incierto' y se avisa, en lugar de reenviarlo.
"""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.db import Cita, Lead, Mensaje, Momento, ahora_utc
from app.negocio import Negocio


class _Seguro(dict):
    def __missing__(self, k: str) -> str:
        return ""


def a_utc(local: datetime) -> datetime:
    return local.astimezone(timezone.utc).replace(tzinfo=None)


def hora_cita_local(n: Negocio, cita: Cita) -> datetime:
    return datetime.fromisoformat(f"{cita.fecha}T{cita.hora}").replace(tzinfo=n.tz)


def cancelar(s: Session, lead_id: int, motivo: str, tipos: list[str] | None = None, cita_id: int | None = None) -> int:
    q = update(Momento).where(Momento.lead_id == lead_id, Momento.estado == "pendiente")
    if tipos:
        q = q.where(Momento.tipo.in_(tipos))
    if cita_id is not None:
        q = q.where(Momento.cita_id == cita_id)
    return s.execute(q.values(estado="cancelado", motivo=motivo)).rowcount or 0


def programar_cita(s: Session, n: Negocio, lead: Lead, cita: Cita) -> list[Momento]:
    creados = []
    inicio = hora_cita_local(n, cita)
    ahora = n.ahora()
    for m in n.momentos:
        if "antes_de_cita_horas" in m.cuando:
            cuando = inicio - timedelta(hours=m.cuando["antes_de_cita_horas"])
        elif "despues_de_cita_horas" in m.cuando:
            cuando = inicio + timedelta(hours=m.cuando["despues_de_cita_horas"])
        else:
            continue
        if cuando <= ahora:
            continue
        mo = Momento(lead_id=lead.id, cita_id=cita.id, tipo=m.id, ejecutar_en=a_utc(cuando))
        s.add(mo)
        creados.append(mo)
    return creados


def reprogramar_reactivacion(s: Session, n: Negocio, lead: Lead) -> None:
    """Cada vez que la persona escribe, se reinicia el reloj de 'sin respuesta'."""
    tipos = [m.id for m in n.momentos if "sin_respuesta_horas" in m.cuando]
    if not tipos:
        return
    cancelar(s, lead.id, "la persona volvió a escribir", tipos)
    for m in n.momentos:
        if "sin_respuesta_horas" in m.cuando:
            cuando = n.ahora() + timedelta(hours=m.cuando["sin_respuesta_horas"])
            s.add(Momento(lead_id=lead.id, tipo=m.id, ejecutar_en=a_utc(cuando)))


def texto_de(n: Negocio, momento: Momento, lead: Lead, cita: Cita | None) -> str:
    plantilla = next((m.texto for m in n.momentos if m.id == momento.tipo), "")
    suc = n.sucursal(cita.sucursal if cita else lead.sucursal)
    valores = _Seguro(nombre=lead.nombre or "", negocio=n.agente.negocio, agente=n.agente.nombre,
                      hora=cita.hora if cita else "", fecha=cita.fecha if cita else "",
                      sucursal=suc.nombre if suc else "", direccion=suc.direccion if suc else "")
    return " ".join(plantilla.format_map(valores).split())


def _siguiente_apertura(n: Negocio, local: datetime) -> datetime:
    desde = time.fromisoformat(n.reglas_envio.horario.desde)
    candidato = local.replace(hour=desde.hour, minute=desde.minute, second=0, microsecond=0)
    return candidato if candidato > local else candidato + timedelta(days=1)


def decidir(s: Session, n: Negocio, mo: Momento, lead: Lead, cita: Cita | None, ahora_local: datetime):
    """Devuelve ('enviar', None) | ('cancelar', motivo) | ('vencer', motivo) | ('posponer', nueva_hora_utc)."""
    reglas = n.reglas_envio
    conf = next((m for m in n.momentos if m.id == mo.tipo), None)
    if conf is None:
        return "cancelar", "el momento ya no existe en agente.yaml"
    if lead.baja:
        return "cancelar", "la persona pidió baja"
    if lead.escalado:
        return "cancelar", "la conversación está con una persona del equipo"
    if conf.solo_si_estado and lead.estado not in conf.solo_si_estado:
        return "cancelar", f"estado actual: {lead.estado}"
    if mo.cita_id and (cita is None or cita.estado != "activa"):
        return "cancelar", "la cita ya no está activa"
    desde = time.fromisoformat(reglas.horario.desde)
    hasta = time.fromisoformat(reglas.horario.hasta)
    if not (desde <= ahora_local.time() <= hasta):
        return "posponer", a_utc(_siguiente_apertura(n, ahora_local))
    inicio_dia = a_utc(ahora_local.replace(hour=0, minute=0, second=0, microsecond=0))
    enviados_hoy = s.scalar(select(func.count()).select_from(Momento).where(
        Momento.lead_id == lead.id, Momento.estado == "enviado", Momento.enviado_en >= inicio_dia)) or 0
    if enviados_hoy >= reglas.max_por_persona_dia:
        return "posponer", a_utc(_siguiente_apertura(n, ahora_local))
    if lead.canal == "whatsapp":
        if not lead.ultimo_entrante or ahora_utc() - lead.ultimo_entrante > timedelta(hours=reglas.ventana_horas):
            return "vencer", "fuera de la ventana de 24 h de WhatsApp (requiere plantilla)"
    return "enviar", None


async def ejecutar_pendientes(n: Negocio, sesion_factory, enviar, ahora_local: datetime | None = None,
                              lote: int = 50) -> dict:
    """Revisa los momentos vencidos y los envía respetando las reglas. Devuelve un resumen."""
    from app.obs import alerta, log

    ahora_local = ahora_local or n.ahora()
    resumen = {"enviado": 0, "cancelado": 0, "vencido": 0, "pospuesto": 0, "incierto": 0}
    with sesion_factory() as s:
        ids = s.scalars(select(Momento.id).where(Momento.estado == "pendiente",
                                                 Momento.ejecutar_en <= a_utc(ahora_local))
                        .order_by(Momento.ejecutar_en).limit(lote)).all()
    for mid in ids:
        with sesion_factory() as s:
            # Reclamar: solo un proceso puede pasar este momento de 'pendiente' a 'enviando'.
            reclamado = s.execute(update(Momento).where(Momento.id == mid, Momento.estado == "pendiente")
                                  .values(estado="enviando")).rowcount
            s.commit()
            if not reclamado:
                continue
            mo = s.get(Momento, mid)
            lead = s.get(Lead, mo.lead_id)
            cita = s.get(Cita, mo.cita_id) if mo.cita_id else None
            accion, dato = decidir(s, n, mo, lead, cita, ahora_local)
            if accion == "cancelar":
                mo.estado, mo.motivo = "cancelado", dato
                resumen["cancelado"] += 1
            elif accion == "vencer":
                mo.estado, mo.motivo = "vencido", dato
                resumen["vencido"] += 1
            elif accion == "posponer":
                mo.estado, mo.ejecutar_en = "pendiente", dato
                resumen["pospuesto"] += 1
            else:
                texto = texto_de(n, mo, lead, cita)
                try:
                    await enviar(lead.canal, lead.canal_id, texto)
                except Exception as e:  # no sabemos si salió: no se reenvía
                    mo.estado, mo.motivo = "incierto", str(e)[:120]
                    resumen["incierto"] += 1
                    s.commit()
                    log("momento_incierto", momento=mid, error=str(e))
                    await alerta(f"Seguimiento {mo.tipo} a {lead.nombre or lead.canal_id}: envío incierto, revisar.")
                    continue
                mo.estado, mo.enviado_en = "enviado", ahora_utc()
                s.add(Mensaje(lead_id=lead.id, rol="agente", texto=texto, turno=f"mom{mid}"))
                resumen["enviado"] += 1
                log("momento_enviado", momento=mid, tipo=mo.tipo, lead=lead.id)
            s.commit()
    return resumen
