import hashlib
import math
import re
import unicodedata
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

import agent
import config
import db
import ingestar_conocimiento
import main
import reloj
import seed
import webhooks
from domain import ErrorDominio

# Miércoles 2026-11-04 10:00 en la zona de operación (UTC-3).
# D0 de la semilla = jueves 05; D0+1 = viernes 06.
AHORA = datetime(2026, 11, 4, 13, 0, tzinfo=timezone.utc)


class Reloj:
    """Reloj controlable que reemplaza a reloj.ahora() (plan §3.2)."""

    def __init__(self, ahora: datetime):
        self.valor = ahora

    def __call__(self) -> datetime:
        return self.valor


@pytest.fixture(autouse=True)
def reloj_fijo(monkeypatch):
    r = Reloj(AHORA)
    monkeypatch.setattr(reloj, "ahora", r)
    return r


def embeber_falso(textos: list[str]) -> list[list[float]]:
    """Embeddings deterministas sin red (AGT-02): bolsa de palabras sin tildes, recortadas a 6 letras."""
    vectores = []
    for t in textos:
        v = [0.0] * 256
        plano = unicodedata.normalize("NFKD", t.lower()).encode("ascii", "ignore").decode()
        for palabra in re.findall(r"[a-z0-9]{3,}", plano):
            v[int(hashlib.md5(palabra[:6].encode()).hexdigest(), 16) % 256] += 1.0
        norma = math.sqrt(sum(x * x for x in v)) or 1.0
        vectores.append([x / norma for x in v] if any(v) else [1.0] + [0.0] * 255)
    return vectores


def _sin_modelo_real():
    raise ErrorDominio("AGENT_UNAVAILABLE", "Los tests no llaman al modelo real (AGT-02).")


@pytest.fixture(autouse=True)
def asistente_aislado(tmp_path, monkeypatch):
    """§14.5, AGT-02: ChromaDB en una carpeta temporal, embeddings falsos y sin acceso a la API de Anthropic.

    Ningún test lee ni escribe backend/chroma_db ni usa la clave del .env.
    """
    monkeypatch.setattr(config, "CHROMA_PATH", tmp_path / "chroma_db")
    monkeypatch.setattr(config, "INDEXAR_AL_ARRANCAR", False)
    monkeypatch.setattr(ingestar_conocimiento, "_embeber", embeber_falso)
    # El umbral se calibra para cada modelo de embeddings (D-12). Con la bolsa de palabras de los tests,
    # un fragmento relacionado da ~0,1 de similitud y uno sin palabras en común, 0.
    monkeypatch.setattr(config, "UMBRAL_SIMILITUD", 0.05)
    monkeypatch.setattr(agent, "_cliente", _sin_modelo_real)


class Receptor:
    """Doble del servicio externo de INV-07 (TST-04): registra cada intento y cada espera, sin red ni sleep.

    `respuestas` es la secuencia de resultados por intento: un código HTTP o una excepción. Cuando se agota,
    repite el último. Con `url = ""` las notificaciones están apagadas (valor por defecto de los tests).
    """

    def __init__(self):
        self.url, self.token = "", ""
        self.respuestas: list = [200]
        self.intentos: list[dict] = []
        self.esperas: list[float] = []

    async def post(self, url, cuerpo, encabezados, timeout):
        self.intentos.append({"url": url, "cuerpo": cuerpo, "encabezados": encabezados, "timeout": timeout})
        r = self.respuestas[min(len(self.intentos), len(self.respuestas)) - 1]
        if isinstance(r, BaseException):
            raise r
        return r

    async def esperar(self, segundos):
        self.esperas.append(segundos)

    def eventos(self) -> list[str]:
        """Un elemento por evento distinto (los reintentos repiten el mismo `evento_id`)."""
        vistos = {}
        for i in self.intentos:
            vistos.setdefault(i["cuerpo"]["evento_id"], i["cuerpo"]["evento"])
        return list(vistos.values())


@pytest.fixture(autouse=True)
def receptor(monkeypatch):
    """§15, TST-04: ningún test abre conexiones HTTP reales, duerme de verdad ni lee las variables del .env."""
    r = Receptor()
    monkeypatch.setattr(webhooks, "url_destino", lambda: r.url)
    monkeypatch.setattr(webhooks, "token_entrada", lambda: r.token)
    monkeypatch.setattr(webhooks, "_post", r.post)
    monkeypatch.setattr(webhooks, "_esperar", r.esperar)
    return r


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "turnos.db"
    db.init_db(path)
    conn = db.connect(path)
    seed.sembrar(conn, AHORA)
    conn.close()
    return path


@pytest.fixture
def conn(db_path):
    c = db.connect(db_path)
    yield c
    c.close()


@pytest.fixture
def api(db_path, monkeypatch):
    """Cliente HTTP sobre una turnos.db temporal ya sembrada con la hora AHORA."""
    monkeypatch.setattr(config, "DB_PATH", db_path)
    with TestClient(main.app) as c:
        yield c


def como(clave: str) -> dict:
    return {"X-Usuario-Id": seed.uid(clave)}
