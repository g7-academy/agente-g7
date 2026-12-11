"""Los datos del negocio: se leen de agente.yaml y se validan.

Aquí también viven las consultas al catálogo que usan el prompt y los guardianes:
qué horarios hay un día, si una fecha está bloqueada, si un horario existe.
"""
from __future__ import annotations

import unicodedata
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

DIAS = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
DIAS_BONITOS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def normalizar(texto: str) -> str:
    sin_acentos = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return sin_acentos.strip().lower()


class Agente(BaseModel):
    nombre: str
    negocio: str
    giro: str
    ciudad: str = ""
    objetivo: str
    tono: str
    zona_horaria: str = "America/Mexico_City"


class Modelo(BaseModel):
    id: str = "claude-opus-5-5"
    esfuerzo: str = "low"
    max_tokens: int = 2000
    reintentos_guardianes: int = 1

    @field_validator("esfuerzo")
    @classmethod
    def _esfuerzo(cls, v: str) -> str:
        if v not in ("low", "medium", "high", "xhigh", "max"):
            raise ValueError("esfuerzo debe ser low, medium, high, xhigh o max")
        return v


class Memoria(BaseModel):
    mensajes_recientes: int = 12
    horas_memoria_corta: int = 24


class Horario(BaseModel):
    dia: str
    hora: str
    servicio: str = ""

    @field_validator("dia")
    @classmethod
    def _dia(cls, v: str) -> str:
        d = normalizar(v)
        if d not in DIAS:
            raise ValueError(f"día no válido: {v}")
        return d

    @field_validator("hora")
    @classmethod
    def _hora(cls, v: str) -> str:
        datetime.strptime(v, "%H:%M")
        return v


class Sucursal(BaseModel):
    id: str
    nombre: str
    direccion: str
    horarios: list[Horario] = Field(default_factory=list)


class Precio(BaseModel):
    concepto: str
    precio: float | str


class Catalogo(BaseModel):
    sucursales: list[Sucursal]
    precios: list[Precio] = Field(default_factory=list)
    dias_bloqueados: list[date] = Field(default_factory=list)
    dias_para_agendar: int = 14


class Faq(BaseModel):
    p: str
    r: str


class Momento(BaseModel):
    id: str
    cuando: dict[str, float]
    texto: str
    solo_si_estado: list[str] = Field(default_factory=list)

    @field_validator("cuando")
    @classmethod
    def _cuando(cls, v: dict) -> dict:
        validos = {"antes_de_cita_horas", "despues_de_cita_horas", "sin_respuesta_horas"}
        if len(v) != 1 or next(iter(v)) not in validos:
            raise ValueError(f"'cuando' debe tener una sola clave de: {sorted(validos)}")
        return v


class HorarioEnvio(BaseModel):
    desde: str = "09:00"
    hasta: str = "20:00"


class ReglasEnvio(BaseModel):
    max_por_persona_dia: int = 2
    ventana_horas: int = 24
    horario: HorarioEnvio = HorarioEnvio()
    palabra_baja: str = "BAJA"


class Crm(BaseModel):
    supabase: bool = False


class Negocio(BaseModel):
    agente: Agente
    modelo: Modelo = Modelo()
    memoria: Memoria = Memoria()
    espera_segundos: float = 4
    catalogo: Catalogo
    reglas: list[str] = Field(default_factory=list)
    faq: list[Faq] = Field(default_factory=list)
    datos_a_pedir: list[str] = Field(default_factory=lambda: ["nombre", "telefono"])
    funnel: list[str] = Field(default_factory=lambda: ["nuevo", "interesado", "agendado", "asistio", "inscrito"])
    estados_del_equipo: list[str] = Field(default_factory=list)
    escalar_si: list[str] = Field(default_factory=list)
    momentos: list[Momento] = Field(default_factory=list)
    reglas_envio: ReglasEnvio = ReglasEnvio()
    crm: Crm = Crm()

    @model_validator(mode="after")
    def _coherencia(self) -> "Negocio":
        if "agendado" not in self.funnel:
            raise ValueError("el funnel debe incluir el estado 'agendado'")
        for e in self.estados_del_equipo:
            if e not in self.funnel:
                raise ValueError(f"estado del equipo '{e}' no está en el funnel")
        for m in self.momentos:
            for e in m.solo_si_estado:
                if e not in self.funnel:
                    raise ValueError(f"momento '{m.id}': estado '{e}' no está en el funnel")
        ids = [s.id for s in self.catalogo.sucursales]
        if len(ids) != len(set(ids)):
            raise ValueError("hay sucursales con el mismo id")
        return self

    # ---- utilidades de tiempo -------------------------------------------------
    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.agente.zona_horaria)

    def ahora(self) -> datetime:
        return datetime.now(self.tz)

    # ---- consultas al catálogo -------------------------------------------------
    def sucursal(self, id_o_nombre: str | None) -> Sucursal | None:
        if not id_o_nombre:
            return None
        buscado = normalizar(id_o_nombre)
        for s in self.catalogo.sucursales:
            if buscado in (normalizar(s.id), normalizar(s.nombre)):
                return s
        return None

    def bloqueado(self, dia: date) -> bool:
        return dia in self.catalogo.dias_bloqueados

    def horarios_del_dia(self, suc: Sucursal, dia: date) -> list[Horario]:
        nombre_dia = DIAS[dia.weekday()]
        if self.bloqueado(dia):
            return []
        return [h for h in suc.horarios if h.dia == nombre_dia]

    def horario_existe(self, suc: Sucursal, dia: date, hora: str) -> bool:
        return any(h.hora == hora for h in self.horarios_del_dia(suc, dia))

    def proximos_horarios(self, suc: Sucursal, desde: date | None = None) -> list[tuple[date, Horario]]:
        ahora = self.ahora()
        desde = desde or ahora.date()
        out: list[tuple[date, Horario]] = []
        for i in range(self.catalogo.dias_para_agendar + 1):
            dia = desde + timedelta(days=i)
            for h in sorted(self.horarios_del_dia(suc, dia), key=lambda x: x.hora):
                if dia == ahora.date() and h.hora <= ahora.strftime("%H:%M"):
                    continue  # hoy, pero ya pasó
                out.append((dia, h))
        return out

    def pendientes(self) -> list[str]:
        """Campos con el texto PENDIENTE: el agente no arranca si hay alguno."""
        encontrados: list[str] = []

        def recorrer(valor, ruta: str) -> None:
            if isinstance(valor, dict):
                for k, v in valor.items():
                    recorrer(v, f"{ruta}.{k}" if ruta else k)
            elif isinstance(valor, list):
                for i, v in enumerate(valor):
                    recorrer(v, f"{ruta}[{i}]")
            elif isinstance(valor, str) and "PENDIENTE" in valor.upper():
                encontrados.append(ruta)

        recorrer(self.model_dump(mode="json"), "")
        return encontrados


def fecha_bonita(dia: date) -> str:
    meses = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    return f"{DIAS_BONITOS[dia.weekday()]} {dia.day} {meses[dia.month - 1]}"


def cargar(ruta: Path) -> Negocio:
    datos = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    return Negocio.model_validate(datos)


@lru_cache
def negocio() -> Negocio:
    from app.config import ajustes

    n = cargar(ajustes().archivo_agente)
    faltan = n.pendientes()
    if faltan:
        raise RuntimeError("agente.yaml tiene datos PENDIENTE: " + ", ".join(faltan))
    return n
