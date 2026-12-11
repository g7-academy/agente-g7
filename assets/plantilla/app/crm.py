"""El CRM compartido (opcional): copia leads, citas y mensajes a Supabase para que el equipo los vea en su panel.

Se activa con crm.supabase: true en agente.yaml y SUPABASE_URL + SUPABASE_SECRET_KEY en .env.
Las tablas se crean con supabase/esquema.sql. La llave secreta solo vive en el servidor, nunca en una página.

Reglas: el agente lee el estado del CRM antes de escribir (el estado solo avanza) y nunca escribe los
estados que marca el equipo. Si Supabase falla, el agente sigue contestando: el CRM es una copia.
"""
from __future__ import annotations

import httpx

from app.config import ajustes
from app.db import Cita, Lead
from app.obs import log


class CRM:
    def __init__(self, activo: bool) -> None:
        a = ajustes()
        self.activo = bool(activo and a.supabase_url and a.supabase_secret_key)
        self.base = a.supabase_url.rstrip("/") + "/rest/v1"
        self.cabeceras = {"apikey": a.supabase_secret_key, "Authorization": f"Bearer {a.supabase_secret_key}",
                          "Content-Type": "application/json"}

    async def _post(self, tabla: str, fila: dict, conflicto: str | None = None) -> None:
        if not self.activo:
            return
        params = {"on_conflict": conflicto} if conflicto else None
        headers = dict(self.cabeceras, Prefer="resolution=merge-duplicates" if conflicto else "return=minimal")
        try:
            async with httpx.AsyncClient(timeout=10) as c:
                r = await c.post(f"{self.base}/{tabla}", params=params, headers=headers, json=fila)
                r.raise_for_status()
        except httpx.HTTPError as e:
            log("crm_error", tabla=tabla, error=str(e))

    async def estado_en_crm(self, lead: Lead) -> str | None:
        """El estado que tiene el lead en el CRM (puede haberlo avanzado el equipo)."""
        if not self.activo:
            return None
        try:
            async with httpx.AsyncClient(timeout=10) as c:
                r = await c.get(f"{self.base}/crm_leads", headers=self.cabeceras,
                                params={"canal": f"eq.{lead.canal}", "canal_id": f"eq.{lead.canal_id}", "select": "estado"})
                r.raise_for_status()
                filas = r.json()
                return filas[0]["estado"] if filas else None
        except httpx.HTTPError as e:
            log("crm_error", accion="leer_estado", error=str(e))
            return None

    async def lead(self, lead: Lead, escribir_estado: bool) -> None:
        fila = {"canal": lead.canal, "canal_id": lead.canal_id, "nombre": lead.nombre, "telefono": lead.telefono,
                "correo": lead.correo, "sucursal": lead.sucursal, "escalado": lead.escalado, "baja": lead.baja}
        if escribir_estado:
            fila["estado"] = lead.estado
        await self._post("crm_leads", fila, conflicto="canal,canal_id")

    async def mensaje(self, lead: Lead, rol: str, texto: str) -> None:
        await self._post("crm_mensajes", {"canal": lead.canal, "canal_id": lead.canal_id, "rol": rol, "texto": texto})

    async def cita(self, lead: Lead, cita: Cita) -> None:
        await self._post("crm_citas", {"agente_cita_id": cita.id, "canal": lead.canal, "canal_id": lead.canal_id,
                                       "sucursal": cita.sucursal, "fecha": cita.fecha, "hora": cita.hora,
                                       "estado": cita.estado}, conflicto="agente_cita_id")
