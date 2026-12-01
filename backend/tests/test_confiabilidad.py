"""Red de seguridad de la Clase 7 (spec.md §15): INV-07, INV-08 e INV-09 de punta a punta, sin red externa.

- INV-07: el cliente HTTP real de `webhooks.py` (`httpx.AsyncClient`) corre sobre un `httpx.MockTransport`, así que
  se ejecuta el código de envío de verdad pero ningún paquete sale de la máquina. Las esperas entre reintentos
  las registra el doble de conftest (TST-04).
- INV-08 e INV-09: el modelo es el `Guion` de test_agente.py (AGT-02); las herramientas corren sobre una
  turnos.db temporal.
"""
import json
import sqlite3
from datetime import timedelta

import httpx

import agent
import config
import webhooks
from domain import a_iso
from seed import uid
from tests.conftest import AHORA, como
from tests.test_agente import chat, con_guion, texto, usa  # noqa: F401  (fixture compartida)

ENVIO_REAL = webhooks._post            # se toma antes de que conftest lo reemplace por el doble
CLIENTE_HTTP_REAL = httpx.AsyncClient
LOCAL = AHORA.astimezone(config.ZONA_OPERACION)
MANANA_12 = a_iso(LOCAL.replace(hour=12) + timedelta(days=1))        # jueves 12:00, Dra. Ibáñez (s5)


def filas_audit_logs(db_path) -> list[sqlite3.Row]:
    with sqlite3.connect(db_path) as c:
        c.row_factory = sqlite3.Row
        return c.execute("SELECT * FROM audit_logs ORDER BY rowid").fetchall()


# ---------------------------------------------------------------- 1. INV-07
def test_inv07_webhook_falla_dos_veces_con_503_y_entrega_al_tercer_intento(api, db_path, receptor, monkeypatch):
    respuestas = iter([503, 503, 200])
    pedidos: list[httpx.Request] = []

    def receptor_simulado(pedido: httpx.Request) -> httpx.Response:
        pedidos.append(pedido)
        return httpx.Response(next(respuestas))

    transporte = httpx.MockTransport(receptor_simulado)
    monkeypatch.setattr(webhooks, "_post", ENVIO_REAL)                              # envío real con httpx…
    monkeypatch.setattr(webhooks.httpx, "AsyncClient",                              # …sobre un transporte simulado
                        lambda **kw: CLIENTE_HTTP_REAL(transport=transporte, **kw))
    receptor.url = "http://receptor.test/turnos"

    r = api.post("/api/turnos", json={"servicio_id": uid("s5"), "inicio": MANANA_12}, headers=como("c1"))

    assert r.status_code == 201
    assert len(pedidos) == 3                                                         # exactamente 3 intentos
    assert receptor.esperas == [1, 2]                                                # backoff antes de cada reintento
    cuerpos = [json.loads(p.content) for p in pedidos]
    assert all(c == cuerpos[0] for c in cuerpos) and cuerpos[0]["evento"] == "turno.reservado"
    assert all(p.headers["X-Evento-Id"] == cuerpos[0]["evento_id"] for p in pedidos)
    with sqlite3.connect(db_path) as c:
        assert c.execute("SELECT estado FROM turno WHERE id = ?", (r.json()["id"],)).fetchone() == ("CONFIRMADO",)
        assert c.execute("SELECT estado, intentos, ultimo_status FROM webhook_entregas").fetchall() == \
            [("entregado", 3, 200)]


# ---------------------------------------------------------------- 2. INV-08
def test_inv08_llm_que_repite_consultar_turnos_corta_en_la_segunda_llamada_identica(api, db_path, con_guion):
    g = con_guion(*[[usa("consultar_turnos", fecha="2026-11-25")] for _ in range(50)])      # pediría "infinitamente"

    r = chat(api, "¿Qué turnos tengo el 25?", quien="c1")

    assert r.status_code == 200 and r.json()["respuesta"] == agent.MENSAJE_BUCLE
    assert [t["herramienta"] for t in r.json()["tools_usadas"]] == ["consultar_turnos"]   # se ejecutó una sola vez
    assert len(g.pedidos) == 2                                    # cortó en la 2.ª llamada idéntica, sin una 3.ª
    [fila] = filas_audit_logs(db_path)
    assert fila["estado"] == "circuit_breaker" and fila["pasos"] == 2
    assert [(h["herramienta"], h["argumentos"], h["ok"], h["codigo"]) for h in json.loads(fila["herramientas"])] == [
        ("consultar_turnos", {"fecha": "2026-11-25"}, True, None),
        ("consultar_turnos", {"fecha": "2026-11-25"}, False, agent.CODIGO_BUCLE)]


# ---------------------------------------------------------------- 3. INV-09
def test_inv09_webhook_entrante_responde_202_y_queda_en_audit_logs(api, receptor, con_guion):
    receptor.token = "token-de-prueba"
    con_guion([usa("consultar_politicas", pregunta="¿Atienden OSDE?")], [texto("No tengo esa información.")])

    r = api.post("/api/webhooks/externo", headers={"X-Webhook-Token": "token-de-prueba"},
                 json={"canal": "whatsapp", "remitente": "+5491155550101", "mensaje": "¿Atienden OSDE?"})

    assert r.status_code == 202 and r.json() == {"status": "procesando"}
    logs = api.get("/api/audit-logs", headers=como("admin"))
    assert logs.status_code == 200
    [registro] = logs.json()
    assert registro["origen"] == "webhook_externo" and registro["prompt"] == "¿Atienden OSDE?"
    assert registro["actor_id"] == uid("c1") and registro["estado"] == "ok" and registro["pasos"] == 2
    assert [h["herramienta"] for h in registro["herramientas"]] == ["consultar_politicas"]
    assert registro["latencia_ms"] >= 0
