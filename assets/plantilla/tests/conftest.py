import os
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
os.environ["LLM_FALSO"] = "1"
os.environ["REDIS_URL"] = ""
os.environ["SUPABASE_URL"] = ""


@pytest.fixture
def n():
    from app.negocio import cargar

    return cargar(RAIZ / "agente.yaml")


@pytest.fixture(autouse=True)
def base_temporal(tmp_path):
    os.environ["CARPETA_LOGS"] = str(tmp_path / "logs")
    from app import db

    db.reiniciar_para_pruebas(f"sqlite:///{tmp_path / 'prueba.db'}")
    yield
