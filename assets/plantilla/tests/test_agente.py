"""Pruebas de la tubería completa con el modelo de práctica (sin llave y sin costo).

    python -m pytest -q
"""
import asyncio
import re
from datetime import timedelta

from sqlalchemy import select

from app import db
from app.canales import Entrante
from app.db import Cita, Lead, Momento
from app.estado import avanzar
from app.guardianes import revisar
from app.llm import ClienteFalso, capa_fija, capa_viva
from app.memoria import MemoriaCorta
from app.momentos import a_utc, ejecutar_pendientes
from app.procesador import ARCHIVO_PROMPT, Procesador, asegurar_prompt


def procesador(n):
    asegurar_prompt()
    return Procesador(n, llm=ClienteFalso(n), memoria=MemoriaCorta())


def platicar(p, textos, quien="ana"):
    return [asyncio.run(p.turno(Entrante("consola", quien, "", t))) for t in textos]


# ── reglas del estado ─────────────────────────────────────────────────────────
def test_el_estado_solo_avanza(n):
    assert avanzar("agendado", "interesado", n.funnel, n.estados_del_equipo) == "agendado"
    assert avanzar("nuevo", "agendado", n.funnel, n.estados_del_equipo) == "agendado"


def test_los_estados_del_equipo_no_los_escribe_el_agente(n):
    assert avanzar("agendado", "inscrito", n.funnel, n.estados_del_equipo) == "agendado"
    assert avanzar("agendado", "inscrito", n.funnel, n.estados_del_equipo, por_equipo=True) == "inscrito"


# ── guardianes ───────────────────────────────────────────────────────────────
def _respuesta(suc, fecha, hora):
    return {"mensaje": "Listo", "intencion": "agendar",
            "datos": {"nombre": "Ana", "telefono": "5512345678", "correo": "", "sucursal": ""},
            "acciones": [{"tipo": "agendar_cita", "sucursal": suc, "fecha": fecha, "hora": hora, "motivo": ""}]}


def test_guardian_acepta_un_horario_real(n):
    suc = n.catalogo.sucursales[0]
    dia, h = n.proximos_horarios(suc)[0]
    r, errores = revisar(_respuesta(suc.id, dia.isoformat(), h.hora), n, {})
    assert errores == [] and r.acciones[0].hora == h.hora


def test_guardian_rechaza_un_horario_inventado(n):
    suc = n.catalogo.sucursales[0]
    dia, _ = n.proximos_horarios(suc)[0]
    _, errores = revisar(_respuesta(suc.id, dia.isoformat(), "03:17"), n, {})
    assert any("No hay horario" in e for e in errores)


def test_guardian_rechaza_sucursal_y_formato(n):
    _, errores = revisar(_respuesta("luna", "2099-01-01", "10:00"), n, {})
    assert any("sucursal" in e for e in errores)
    _, errores = revisar({"mensaje": "hola"}, n, {})
    assert errores and "formato" in errores[0]


def test_guardian_pide_datos_antes_de_agendar(n):
    suc = n.catalogo.sucursales[0]
    dia, h = n.proximos_horarios(suc)[0]
    crudo = _respuesta(suc.id, dia.isoformat(), h.hora)
    crudo["datos"] = {"nombre": "", "telefono": "", "correo": "", "sucursal": ""}
    _, errores = revisar(crudo, n, {})
    assert any("nombre" in e for e in errores)


# ── prompt en capas ──────────────────────────────────────────────────────────
def test_capa_fija_sin_huecos(n):
    texto = capa_fija(ARCHIVO_PROMPT.read_text(encoding="utf-8"), n)
    assert n.agente.nombre in texto and n.agente.negocio in texto
    assert not re.search(r"\{[a-z_]+\}", texto), "quedó un {campo} sin llenar"


def test_capa_viva_muestra_solo_la_sucursal_de_la_persona(n):
    suc = n.catalogo.sucursales[0]
    otra = n.catalogo.sucursales[1]
    texto = capa_viva(n, {"nombre": "Ana", "sucursal": suc.id}, None)
    assert f"### {suc.nombre}" in texto and f"### {otra.nombre}" not in texto


# ── conversación completa ────────────────────────────────────────────────────
def test_conversacion_termina_en_cita_y_seguimientos(n):
    p = procesador(n)
    suc = n.catalogo.sucursales[0]
    respuestas = platicar(p, ["Hola", f"En {suc.nombre}, me llamo Ana y mi cel es 55 1234 5678", "sí, apártalo"])
    assert all(respuestas)
    with db.sesion() as s:
        lead = s.scalars(select(Lead)).one()
        cita = s.scalars(select(Cita)).one()
        momentos = s.scalars(select(Momento).where(Momento.cita_id == cita.id)).all()
    assert lead.nombre == "Ana" and lead.telefono == "5512345678"
    assert lead.estado == "agendado" and cita.sucursal == suc.id
    assert any(m.tipo == "como_te_fue" for m in momentos)


def test_baja_cancela_los_seguimientos(n):
    p = procesador(n)
    platicar(p, ["Hola"])
    with db.sesion() as s:
        assert s.scalars(select(Momento).where(Momento.estado == "pendiente")).all()
    platicar(p, [n.reglas_envio.palabra_baja])
    with db.sesion() as s:
        assert s.scalars(select(Lead)).one().baja
        assert not s.scalars(select(Momento).where(Momento.estado == "pendiente")).all()


def test_pedir_una_persona_escala_y_el_agente_se_calla(n):
    p = procesador(n)
    r = platicar(p, ["Quiero hablar con una persona", "¿hola?"])
    assert r[0] and r[1] is None
    with db.sesion() as s:
        assert s.scalars(select(Lead)).one().escalado


# ── reloj proactivo ──────────────────────────────────────────────────────────
def _momento_vencido(n, canal="consola", estado="interesado"):
    with db.sesion() as s:
        lead = Lead(canal=canal, canal_id="x1", nombre="Ana", estado=estado, ultimo_entrante=db.ahora_utc())
        s.add(lead)
        s.flush()
        s.add(Momento(lead_id=lead.id, tipo="reactivacion", ejecutar_en=a_utc(_a_mediodia(n)) - timedelta(minutes=1)))
        s.commit()
        return lead.id


def _a_mediodia(n):
    return n.ahora().replace(hour=12, minute=0)


def test_seguimiento_se_envia_una_sola_vez(n):
    _momento_vencido(n)
    enviados = []

    async def enviar(canal, cid, texto):
        enviados.append(texto)

    hora = _a_mediodia(n)
    r1 = asyncio.run(ejecutar_pendientes(n, db.sesion, enviar, ahora_local=hora))
    r2 = asyncio.run(ejecutar_pendientes(n, db.sesion, enviar, ahora_local=hora))
    assert r1["enviado"] == 1 and r2["enviado"] == 0 and len(enviados) == 1
    assert "Ana" in enviados[0]


def test_seguimiento_respeta_estado_horario_y_ventana(n):
    async def enviar(canal, cid, texto):
        raise AssertionError("no debía enviarse")

    _momento_vencido(n, estado="agendado")  # reactivación solo aplica a nuevo/interesado
    r = asyncio.run(ejecutar_pendientes(n, db.sesion, enviar, ahora_local=_a_mediodia(n)))
    assert r["cancelado"] == 1


def test_seguimiento_fuera_de_horario_se_pospone(n):
    async def enviar(canal, cid, texto):
        raise AssertionError("no debía enviarse")

    _momento_vencido(n)
    noche = n.ahora().replace(hour=23, minute=30)
    with db.sesion() as s:  # que el momento ya esté vencido a esa hora
        for m in s.scalars(select(Momento)):
            m.ejecutar_en = a_utc(noche) - timedelta(minutes=5)
        s.commit()
    r = asyncio.run(ejecutar_pendientes(n, db.sesion, enviar, ahora_local=noche))
    assert r["pospuesto"] == 1


def test_envio_fallido_queda_incierto_y_no_se_reintenta(n):
    _momento_vencido(n)

    async def falla(canal, cid, texto):
        raise TimeoutError("sin respuesta del canal")

    r = asyncio.run(ejecutar_pendientes(n, db.sesion, falla, ahora_local=_a_mediodia(n)))
    assert r["incierto"] == 1
    r = asyncio.run(ejecutar_pendientes(n, db.sesion, falla, ahora_local=_a_mediodia(n)))
    assert r["incierto"] == 0


def test_cada_carpeta_usa_su_propio_prefijo_de_redis(n, monkeypatch, tmp_path):
    from app import config
    from app.memoria import MemoriaCorta

    uno = MemoriaCorta()._clave("telegram:1")
    monkeypatch.setattr(config, "RAIZ", tmp_path)
    config.ajustes.cache_clear()
    try:
        otro = MemoriaCorta()._clave("telegram:1")
    finally:
        config.ajustes.cache_clear()
    assert uno != otro  # la misma persona, en dos agentes, no comparte plática
