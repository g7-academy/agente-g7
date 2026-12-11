"""La libreta del agente: su estado en SQLite (leads, mensajes, citas, seguimientos, versiones del prompt)."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import (Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint,
                        create_engine, event, select)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker

from app.config import ajustes


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Lead(Base):
    __tablename__ = "leads"
    __table_args__ = (UniqueConstraint("canal", "canal_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    canal: Mapped[str] = mapped_column(String(20))
    canal_id: Mapped[str] = mapped_column(String(80))
    nombre: Mapped[str | None] = mapped_column(String(120))
    telefono: Mapped[str | None] = mapped_column(String(40))
    correo: Mapped[str | None] = mapped_column(String(120))
    sucursal: Mapped[str | None] = mapped_column(String(40))
    estado: Mapped[str] = mapped_column(String(30), default="nuevo")
    baja: Mapped[bool] = mapped_column(Boolean, default=False)
    escalado: Mapped[bool] = mapped_column(Boolean, default=False)
    ultimo_entrante: Mapped[datetime | None] = mapped_column(DateTime)
    creado: Mapped[datetime] = mapped_column(DateTime, default=ahora_utc)
    actualizado: Mapped[datetime] = mapped_column(DateTime, default=ahora_utc, onupdate=ahora_utc)

    mensajes: Mapped[list["Mensaje"]] = relationship(back_populates="lead", order_by="Mensaje.id")
    citas: Mapped[list["Cita"]] = relationship(back_populates="lead", order_by="Cita.id")


class Mensaje(Base):
    __tablename__ = "mensajes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id"))
    rol: Mapped[str] = mapped_column(String(10))           # usuario | agente | sistema
    texto: Mapped[str] = mapped_column(Text)
    turno: Mapped[str | None] = mapped_column(String(16))
    creado: Mapped[datetime] = mapped_column(DateTime, default=ahora_utc)
    lead: Mapped[Lead] = relationship(back_populates="mensajes")


class Cita(Base):
    __tablename__ = "citas"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id"))
    sucursal: Mapped[str] = mapped_column(String(40))
    fecha: Mapped[str] = mapped_column(String(10))         # AAAA-MM-DD
    hora: Mapped[str] = mapped_column(String(5))           # HH:MM
    servicio: Mapped[str | None] = mapped_column(String(80))
    estado: Mapped[str] = mapped_column(String(20), default="activa")  # activa | cancelada
    creado: Mapped[datetime] = mapped_column(DateTime, default=ahora_utc)
    lead: Mapped[Lead] = relationship(back_populates="citas")


class Momento(Base):
    """Un mensaje programado. Estados: pendiente → enviando → enviado | cancelado | vencido | incierto."""
    __tablename__ = "momentos"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id"))
    cita_id: Mapped[int | None] = mapped_column(ForeignKey("citas.id"))
    tipo: Mapped[str] = mapped_column(String(40))
    ejecutar_en: Mapped[datetime] = mapped_column(DateTime)   # UTC
    estado: Mapped[str] = mapped_column(String(20), default="pendiente")
    motivo: Mapped[str | None] = mapped_column(String(120))
    enviado_en: Mapped[datetime | None] = mapped_column(DateTime)
    creado: Mapped[datetime] = mapped_column(DateTime, default=ahora_utc)


class PromptVersion(Base):
    __tablename__ = "prompt_versions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    version: Mapped[str] = mapped_column(String(20))
    contenido: Mapped[str] = mapped_column(Text)
    activa: Mapped[bool] = mapped_column(Boolean, default=False)
    notas: Mapped[str | None] = mapped_column(String(300))
    creado: Mapped[datetime] = mapped_column(DateTime, default=ahora_utc)


_motor = None
_fabrica: sessionmaker | None = None


def motor():
    global _motor, _fabrica
    if _motor is None:
        url = ajustes().base_datos
        if url.startswith("sqlite:///"):
            Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
        _motor = create_engine(url, connect_args={"check_same_thread": False} if url.startswith("sqlite") else {})
        if url.startswith("sqlite"):
            @event.listens_for(_motor, "connect")
            def _wal(conexion, _):  # dos procesos (api y programador) leen y escriben a la vez
                cur = conexion.cursor()
                cur.execute("PRAGMA journal_mode=WAL")
                cur.execute("PRAGMA busy_timeout=5000")
                cur.close()
        _fabrica = sessionmaker(bind=_motor, expire_on_commit=False)
    return _motor


def sesion() -> Session:
    motor()
    assert _fabrica is not None
    return _fabrica()


def iniciar() -> None:
    Base.metadata.create_all(motor())


def reiniciar_para_pruebas(url: str) -> None:
    """Solo para tests: apunta a otra base."""
    global _motor, _fabrica
    _motor = None
    _fabrica = None
    import os
    os.environ["BASE_DATOS"] = url
    ajustes.cache_clear()
    iniciar()


def prompt_activo(s: Session) -> PromptVersion | None:
    return s.scalars(select(PromptVersion).where(PromptVersion.activa.is_(True)).order_by(PromptVersion.id.desc())).first()
