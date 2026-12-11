"""Los guardianes: código normal que revisa lo que propone el modelo ANTES de enviarlo o guardarlo.

El modelo propone; el código decide. Si algo no cuadra, se le pide corregir; si sigue mal, pasa a una persona.
"""
from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ValidationError

from app.llm import ACCIONES, INTENCIONES
from app.negocio import Negocio

LARGO_MAXIMO = 900


class Datos(BaseModel):
    nombre: str = ""
    telefono: str = ""
    correo: str = ""
    sucursal: str = ""


class Accion(BaseModel):
    tipo: str
    sucursal: str = ""
    fecha: str = ""
    hora: str = ""
    motivo: str = ""


class Respuesta(BaseModel):
    mensaje: str
    intencion: str
    datos: Datos = Datos()
    acciones: list[Accion] = []


def revisar(crudo: dict, n: Negocio, ficha: dict) -> tuple[Respuesta | None, list[str]]:
    """Devuelve (respuesta, errores). Si hay errores, la respuesta no se debe usar tal cual."""
    try:
        r = Respuesta.model_validate(crudo)
    except ValidationError as e:
        return None, [f"El JSON no tiene el formato esperado: {e.errors()[0]['msg']}"]

    errores: list[str] = []
    if not r.mensaje.strip():
        errores.append("El mensaje está vacío.")
    if len(r.mensaje) > LARGO_MAXIMO:
        errores.append(f"El mensaje es demasiado largo ({len(r.mensaje)} caracteres); máximo {LARGO_MAXIMO}.")
    if r.intencion not in INTENCIONES:
        errores.append(f"Intención desconocida: {r.intencion}.")
    if r.datos.sucursal and not n.sucursal(r.datos.sucursal):
        errores.append(f"La sucursal '{r.datos.sucursal}' no existe.")

    hoy = n.ahora().date()
    for a in r.acciones:
        if a.tipo not in ACCIONES:
            errores.append(f"Acción desconocida: {a.tipo}.")
            continue
        if a.tipo != "agendar_cita":
            continue
        suc = n.sucursal(a.sucursal)
        if not suc:
            errores.append(f"No existe la sucursal '{a.sucursal}'.")
            continue
        try:
            dia = date.fromisoformat(a.fecha)
        except ValueError:
            errores.append(f"La fecha '{a.fecha}' no es válida (usa AAAA-MM-DD).")
            continue
        if dia < hoy:
            errores.append(f"La fecha {a.fecha} ya pasó.")
        elif (dia - hoy).days > n.catalogo.dias_para_agendar:
            errores.append(f"La fecha {a.fecha} está fuera del rango para agendar.")
        elif n.bloqueado(dia):
            errores.append(f"El {a.fecha} está bloqueado: no hay servicio ese día.")
        elif not n.horario_existe(suc, dia, a.hora):
            errores.append(f"No hay horario a las {a.hora} el {a.fecha} en {suc.nombre}.")
        elif dia == hoy and a.hora <= n.ahora().strftime("%H:%M"):
            errores.append(f"El horario de hoy a las {a.hora} ya pasó.")
        nombre = r.datos.nombre or ficha.get("nombre")
        if "nombre" in n.datos_a_pedir and not nombre:
            errores.append("No se puede agendar sin el nombre de la persona: pídeselo primero.")
        telefono = r.datos.telefono or ficha.get("telefono")
        if "telefono" in n.datos_a_pedir and not telefono:
            errores.append("No se puede agendar sin el teléfono de la persona: pídeselo primero.")
    return r, errores
