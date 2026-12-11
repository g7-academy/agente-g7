"""Reglas del estado de cada persona en el funnel.

1. El estado solo avanza: una pregunta nueva no regresa a nadie de 'agendado' a 'interesado'.
2. Los estados del equipo (por ejemplo 'asistio' o 'inscrito') solo los marca una persona desde el panel.
"""
from __future__ import annotations


def avanzar(actual: str, propuesto: str, funnel: list[str], estados_equipo: list[str], por_equipo: bool = False) -> str:
    if propuesto not in funnel:
        return actual
    if propuesto in estados_equipo and not por_equipo:
        return actual
    if actual not in funnel:
        return propuesto
    return propuesto if funnel.index(propuesto) > funnel.index(actual) else actual


def estado_por_intencion(intencion: str, hay_cita: bool) -> str:
    if hay_cita:
        return "agendado"
    if intencion in ("informar", "dato", "agendar", "reagendar"):
        return "interesado"
    return "nuevo"
