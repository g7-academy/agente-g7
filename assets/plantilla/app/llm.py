"""El cerebro: arma el prompt en capas y le pregunta al modelo. La respuesta siempre es JSON.

- Capa fija: prompts/system_prompt.md (versionado en la base, se cambia sin reiniciar).
- Capa en vivo: fecha y hora, horarios relevantes, ficha de la persona, recordatorio final.
- Salida: un JSON con forma fija (ESQUEMA). Después la revisan los guardianes (app/guardianes.py).

ClienteFalso permite probar todo sin llave ni costo (LLM_FALSO=1 o chat_local.py --falso).
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta

from app.negocio import Negocio, fecha_bonita, normalizar

INTENCIONES = ["saludo", "informar", "agendar", "reagendar", "cancelar", "dato", "escalar", "otro"]
ACCIONES = ["agendar_cita", "cancelar_cita", "escalar"]

ESQUEMA = {
    "type": "object",
    "properties": {
        "mensaje": {"type": "string", "description": "Lo que se le envía a la persona."},
        "intencion": {"type": "string", "enum": INTENCIONES},
        "datos": {
            "type": "object",
            "description": "Datos NUEVOS que la persona dio en este turno; cadena vacía si no hay.",
            "properties": {k: {"type": "string"} for k in ("nombre", "telefono", "correo", "sucursal")},
            "required": ["nombre", "telefono", "correo", "sucursal"],
            "additionalProperties": False,
        },
        "acciones": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "tipo": {"type": "string", "enum": ACCIONES},
                    "sucursal": {"type": "string"},
                    "fecha": {"type": "string", "description": "AAAA-MM-DD o cadena vacía"},
                    "hora": {"type": "string", "description": "HH:MM o cadena vacía"},
                    "motivo": {"type": "string"},
                },
                "required": ["tipo", "sucursal", "fecha", "hora", "motivo"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["mensaje", "intencion", "datos", "acciones"],
    "additionalProperties": False,
}


class _Seguro(dict):
    def __missing__(self, k: str) -> str:
        return "{" + k + "}"


def capa_fija(plantilla: str, n: Negocio) -> str:
    """Rellena el prompt fijo con los datos estables del negocio (cambian poco: se aprovecha el caché)."""
    a = n.agente
    vineta = lambda xs: "\n".join(f"- {x}" for x in xs) or "- (ninguna)"
    valores = _Seguro(
        nombre=a.nombre, negocio=a.negocio, giro=a.giro, ciudad=a.ciudad, objetivo=a.objetivo, tono=a.tono,
        reglas=vineta(n.reglas),
        precios=vineta(f"{p.concepto}: {'gratis' if p.precio in (0, '0') else f'${p.precio}'}" for p in n.catalogo.precios),
        sucursales=vineta(f"{s.nombre} (id: {s.id}): {s.direccion}" for s in n.catalogo.sucursales),
        faq="\n".join(f"- P: {f.p}\n  R: {f.r}" for f in n.faq) or "- (ninguna)",
        escalar_si=vineta(n.escalar_si),
        datos_a_pedir=", ".join(n.datos_a_pedir),
        palabra_baja=n.reglas_envio.palabra_baja,
    )
    cuerpo = re.sub(r"^<!--.*?-->\s*", "", plantilla, flags=re.S)
    return cuerpo.format_map(valores)


def capa_viva(n: Negocio, ficha: dict, cita: dict | None) -> str:
    ahora = n.ahora()
    hoy = ahora.date()
    lineas = [
        "## Contexto de este mensaje (se arma en vivo)",
        f"- Hoy es {fecha_bonita(hoy)} {hoy.year} ({hoy.isoformat()}), son las {ahora:%H:%M} ({n.agente.zona_horaria}).",
        f"- Puedes ofrecer fechas de {hoy.isoformat()} a {(hoy + timedelta(days=n.catalogo.dias_para_agendar)).isoformat()}.",
    ]
    if n.catalogo.dias_bloqueados:
        lineas.append("- Días bloqueados (no hay servicio): " + ", ".join(d.isoformat() for d in n.catalogo.dias_bloqueados))
    lineas.append("\n## Ficha de la persona")
    for k, v in ficha.items():
        lineas.append(f"- {k}: {v or '(sin dato)'}")
    if cita:
        lineas.append(f"- Cita vigente: {cita['fecha']} a las {cita['hora']} en {cita['sucursal']}")

    suc = n.sucursal(ficha.get("sucursal"))
    sucursales = [suc] if suc else n.catalogo.sucursales
    lineas.append("\n## Horarios disponibles (los únicos que puedes ofrecer)")
    limite = 12 if suc else 6
    for s in sucursales:
        lineas.append(f"### {s.nombre} (id: {s.id})")
        for dia, h in n.proximos_horarios(s)[:limite]:
            lineas.append(f"- {fecha_bonita(dia)} ({dia.isoformat()}) {h.hora} {h.servicio}".rstrip())
    lineas.append(
        "\n## Recordatorio final\n"
        "Responde SOLO con el JSON del formato. Fechas en AAAA-MM-DD y horas en HH:MM tomadas de la lista de horarios. "
        "Usa la acción agendar_cita solo cuando la persona ya confirmó sucursal, fecha y hora y tienes sus datos."
    )
    return "\n".join(lineas)


def mensajes_para_modelo(recientes: list[dict]) -> list[dict]:
    """Convierte la memoria corta al formato del API: empieza con user y alterna roles."""
    salida: list[dict] = []
    for m in recientes:
        rol = "assistant" if m["rol"] == "agente" else "user"
        if not salida and rol == "assistant":
            continue
        if salida and salida[-1]["role"] == rol:
            salida[-1]["content"] += "\n" + m["texto"]
        else:
            salida.append({"role": rol, "content": m["texto"]})
    return salida or [{"role": "user", "content": "Hola"}]


class RechazoModelo(Exception):
    pass


class ClienteClaude:
    """Llama a Claude con el SDK oficial de Anthropic y salida estructurada (JSON con esquema)."""

    CON_FALLBACK = ("claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5")

    def __init__(self, n: Negocio, api_key: str) -> None:
        import anthropic

        self.n = n
        self.cliente = anthropic.AsyncAnthropic(api_key=api_key or None, timeout=60, max_retries=2)

    async def responder(self, fijo: str, vivo: str, mensajes: list[dict], pista: dict | None = None) -> dict:
        m = self.n.modelo
        params = dict(
            model=m.id,
            max_tokens=m.max_tokens,
            system=[
                {"type": "text", "text": fijo, "cache_control": {"type": "ephemeral"}},
                {"type": "text", "text": vivo},
            ],
            messages=mensajes,
            output_config={"effort": m.esfuerzo, "format": {"type": "json_schema", "schema": ESQUEMA}},
        )
        if m.id.startswith(self.CON_FALLBACK):
            # Si un filtro de seguridad rechaza la respuesta, la API reintenta con otro modelo.
            respuesta = await self.cliente.beta.messages.create(
                **params, betas=["server-side-fallback-2026-07-01"], fallbacks="default")
        else:
            respuesta = await self.cliente.messages.create(**params)
        if respuesta.stop_reason == "refusal":
            raise RechazoModelo(str(getattr(respuesta, "stop_details", "")))
        texto = next(b.text for b in respuesta.content if b.type == "text")
        return json.loads(texto)


class ClienteFalso:
    """Un 'modelo' de práctica con reglas simples: no llama a ninguna API y no cuesta nada."""

    def __init__(self, n: Negocio) -> None:
        self.n = n

    async def responder(self, fijo: str, vivo: str, mensajes: list[dict], pista: dict | None = None) -> dict:
        pista = pista or {}
        ficha = dict(pista.get("ficha", {}))
        texto = mensajes[-1]["content"].split("\n")[-1] if mensajes else ""
        t = normalizar(texto)
        datos = {"nombre": "", "telefono": "", "correo": "", "sucursal": ""}

        if m := re.search(r"(?:me llamo|soy)\s+([a-záéíóúñ]+)", texto, re.I):
            datos["nombre"] = m.group(1).capitalize()
        if m := re.search(r"(\d[\d\s-]{8,}\d)", texto):
            datos["telefono"] = re.sub(r"\D", "", m.group(1))
        for s in self.n.catalogo.sucursales:
            if normalizar(s.nombre) in t or normalizar(s.id) in t:
                datos["sucursal"] = s.id
        ficha.update({k: v for k, v in datos.items() if v})

        def r(mensaje: str, intencion: str, acciones: list | None = None) -> dict:
            return {"mensaje": mensaje, "intencion": intencion, "datos": datos, "acciones": acciones or []}

        if "persona" in t or "humano" in t or "queja" in t:
            return r("Claro, le paso tu mensaje a alguien del equipo y te escribe en breve.", "escalar",
                     [{"tipo": "escalar", "sucursal": "", "fecha": "", "hora": "", "motivo": "pide una persona"}])
        faltan = [d for d in self.n.datos_a_pedir if not ficha.get(d)]
        suc = self.n.sucursal(ficha.get("sucursal"))
        if not suc:
            nombres = " o ".join(s.nombre for s in self.n.catalogo.sucursales)
            return r(f"¡Hola! Soy {self.n.agente.nombre} de {self.n.agente.negocio}. ¿Qué sucursal te queda mejor: {nombres}?",
                     "saludo")
        if faltan:
            return r(f"Perfecto, {suc.nombre}. Para apartarte lugar, ¿me compartes tu {' y '.join(faltan)}?", "dato")
        opciones = self.n.proximos_horarios(suc)
        if not opciones:
            return r("Por ahora no tengo horarios disponibles en esa sucursal. Le pido al equipo que te escriba.", "escalar",
                     [{"tipo": "escalar", "sucursal": suc.id, "fecha": "", "hora": "", "motivo": "sin horarios"}])
        dia, h = opciones[0]
        confirma = re.search(r"\b(si|va|ok|claro|perfecto|agenda\w*|aparta\w*)\b", t)
        if confirma and not pista.get("cita"):
            return r(f"¡Listo, {ficha.get('nombre')}! Te aparto el {fecha_bonita(dia)} a las {h.hora} en {suc.nombre}.",
                     "agendar", [{"tipo": "agendar_cita", "sucursal": suc.id, "fecha": dia.isoformat(), "hora": h.hora,
                                  "motivo": ""}])
        if pista.get("cita"):
            c = pista["cita"]
            return r(f"Tu clase está apartada para el {c['fecha']} a las {c['hora']}. ¿Te ayudo con algo más?", "informar")
        return r(f"Gracias, {ficha.get('nombre')}. El próximo horario es el {fecha_bonita(dia)} a las {h.hora}. "
                 "¿Te lo aparto?", "informar")


def crear_cliente(n: Negocio, falso: bool | None = None):
    from app.config import ajustes

    a = ajustes()
    if falso if falso is not None else a.llm_falso:
        return ClienteFalso(n)
    return ClienteClaude(n, a.anthropic_api_key)


def hoy(n: Negocio) -> date:
    return n.ahora().date()
