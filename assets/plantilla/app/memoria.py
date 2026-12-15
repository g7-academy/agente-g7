"""Memoria corta: la plática reciente de cada persona.

Usa Redis si REDIS_URL está en .env (rápido y compartido entre procesos). Si no hay Redis,
usa la memoria del propio programa, que se pierde al reiniciar: suficiente para practicar.
"""
from __future__ import annotations

import json
import time
from collections import defaultdict, deque

from app.config import ajustes
from app.obs import log


class MemoriaCorta:
    def __init__(self, max_mensajes: int = 12, horas: int = 24) -> None:
        self.max = max_mensajes
        self.ttl = int(horas * 3600)
        self.redis = None
        self._local: dict[str, deque] = defaultdict(lambda: deque(maxlen=self.max))
        self.prefijo = ajustes().redis_prefijo
        url = ajustes().redis_url
        if url:
            try:
                import redis

                cliente = redis.Redis.from_url(url, decode_responses=True, socket_timeout=2)
                cliente.ping()
                self.redis = cliente
            except Exception as e:  # si Redis falla, el agente sigue con memoria local
                log("memoria_redis_no_disponible", error=str(e))

    @property
    def tipo(self) -> str:
        return "redis" if self.redis else "local"

    def _clave(self, lead_key: str) -> str:
        return f"{self.prefijo}:platica:{lead_key}"

    def agregar(self, lead_key: str, rol: str, texto: str) -> None:
        item = {"rol": rol, "texto": texto, "t": time.time()}
        if self.redis:
            clave = self._clave(lead_key)
            p = self.redis.pipeline()
            p.rpush(clave, json.dumps(item, ensure_ascii=False))
            p.ltrim(clave, -self.max, -1)
            p.expire(clave, self.ttl)
            p.execute()
        else:
            self._local[lead_key].append(item)

    def recientes(self, lead_key: str) -> list[dict]:
        if self.redis:
            return [json.loads(x) for x in self.redis.lrange(self._clave(lead_key), 0, -1)]
        limite = time.time() - self.ttl
        return [x for x in self._local[lead_key] if x["t"] >= limite]

    def vacia(self, lead_key: str) -> bool:
        return not self.recientes(lead_key)

    def ok(self) -> bool:
        if not self.redis:
            return True
        try:
            return bool(self.redis.ping())
        except Exception:
            return False
