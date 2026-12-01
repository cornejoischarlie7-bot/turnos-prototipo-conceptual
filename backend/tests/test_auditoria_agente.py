"""INV-09 — Trazabilidad y Auditoría Persistente (spec.md §15.2, §15.4, §15.5): criterios 34 a 36,
`POST /api/webhooks/externo` y `GET /api/audit-logs`.

Modelo simulado con `Guion` (AGT-02) y receptor de webhooks simulado (TST-04). `TestClient` ejecuta las
`BackgroundTasks` antes de devolver la respuesta: al volver del `202`, el agente ya trabajó en segundo plano.
"""
import json
import sqlite3
from datetime import timedelta

import anthropic
import httpx2
import pytest

import agent
import config
from domain import a_iso
from seed import uid
from tests.conftest import AHORA, como
from tests.test_agente import MANANA, chat, con_guion, texto, usa  # noqa: F401  (fixture compartida)

LOCAL = AHORA.astimezone(config.ZONA_OPERACION)
TELEFONO_C1 = "+5491155550101"
TOKEN = "token-de-prueba"


def filas(db_path) -> list[sqlite3.Row]:
    with sqlite3.connect(db_path) as c:
        c.row_factory = sqlite3.Row
        return c.execute("SELECT * FROM audit_logs ORDER BY rowid").fetchall()


def webhook(api, cuerpo=None, **encabezados):
    cuerpo = cuerpo or {"canal": "whatsapp", "remitente": TELEFONO_C1, "mensaje": "¿Atienden OSDE?"}
    return api.post("/api/webhooks/externo", json=cuerpo, headers=encabezados)


# ---------------------------------------------------------------- criterio 34
def test_criterio_34_una_fila_por_ejecucion_del_chat(api, db_path, con_guion):
    inicio = a_iso(LOCAL.replace(hour=12) + timedelta(days=1))
    g = con_guion([usa("listar_servicios")], [usa("consultar_disponibilidad", servicio_id=uid("s5"), fecha=MANANA)],
                  [usa("reservar_turno", servicio_id=uid("s5"), inicio=inicio)], [texto("Listo.")])

    r = chat(api, "Reservame dermatología mañana a las 12, confirmo.", quien="c1")

    assert r.status_code == 200
    [fila] = filas(db_path)
    assert fila["origen"] == "chat_web" and fila["actor_id"] == uid("c1")
    assert fila["prompt"] == "Reservame dermatología mañana a las 12, confirmo."
    secuencia = json.loads(fila["herramientas"])
    assert [h["herramienta"] for h in secuencia] == ["listar_servicios", "consultar_disponibilidad", "reservar_turno"]
    assert all(set(h) == {"herramienta", "argumentos", "ok", "codigo"} for h in secuencia)  # sin resultados (§15.2)
    assert secuencia[2]["argumentos"] == {"servicio_id": uid("s5"), "inicio": inicio}
    assert fila["pasos"] == len(g.pedidos) == 4
    assert fila["latencia_ms"] >= 0 and fila["estado"] == "ok" and fila["codigo_error"] is None
    assert fila["timestamp"] == a_iso(AHORA)


def test_respuesta_directa_y_anonimo(api, db_path, con_guion):
    con_guion([texto("Hola, ¿en qué te ayudo?")])
    chat(api, "hola", quien=None)
    [fila] = filas(db_path)
    assert fila["actor_id"] is None and fila["pasos"] == 1 and json.loads(fila["herramientas"]) == []


def test_error_de_negocio_de_una_herramienta_es_estado_ok(api, db_path, con_guion):
    """INV-05: el agente explica el error; la ejecución terminó bien."""
    con_guion([usa("cancelar_turno", turno_id="no-existe")], [texto("Ese turno no está disponible.")])
    chat(api)
    [fila] = filas(db_path)
    assert fila["estado"] == "ok" and json.loads(fila["herramientas"])[0]["codigo"] == "NOT_FOUND"


def test_si_falla_el_registro_la_respuesta_no_cambia(api, db_path, con_guion, monkeypatch, capsys):
    con_guion([texto("Hola")])

    def base_rota(*_, **__):
        raise sqlite3.OperationalError("disk I/O error")
    monkeypatch.setattr(agent.service, "registrar_ejecucion_agente", base_rota)
    r = chat(api)
    assert r.status_code == 200 and r.json()["respuesta"] == "Hola"
    assert "no se pudo registrar en audit_logs" in capsys.readouterr().out


def test_mensaje_invalido_no_es_una_ejecucion(api, db_path):
    assert api.post("/api/chat", json={"mensaje": "  "}, headers=como("c1")).status_code == 422
    assert api.post("/api/chat", json={"mensaje": "hola"}, headers={"X-Usuario-Id": "no-existe"}).status_code == 401
    assert filas(db_path) == []


# ---------------------------------------------------------------- criterio 35 · POST /api/webhooks/externo
def test_criterio_35_webhook_con_token_responde_202_y_registra_webhook_externo(api, db_path, con_guion, receptor):
    receptor.token = TOKEN
    con_guion([texto("Sí, atendemos OSDE.")])

    r = webhook(api, **{"X-Webhook-Token": TOKEN})

    assert r.status_code == 202 and r.json() == {"status": "procesando"}
    [fila] = filas(db_path)
    assert fila["origen"] == "webhook_externo" and fila["actor_id"] == uid("c1")       # remitente = teléfono de c1
    assert fila["prompt"] == "¿Atienden OSDE?" and fila["estado"] == "ok"


def test_remitente_desconocido_actua_como_anonimo(api, db_path, con_guion, receptor):
    receptor.token = TOKEN
    con_guion([usa("consultar_turnos")], [texto("Para ver tus turnos tenés que identificarte.")])
    webhook(api, {"canal": "whatsapp", "remitente": "+54 9 11 0000-9999", "mensaje": "Mis turnos"},
            **{"X-Webhook-Token": TOKEN})
    [fila] = filas(db_path)
    assert fila["actor_id"] is None and json.loads(fila["herramientas"])[0]["codigo"] == "UNAUTHENTICATED"


def test_el_telefono_se_normaliza_para_reconocer_al_remitente(api, db_path, con_guion, receptor):
    receptor.token = TOKEN
    con_guion([texto("ok")])
    webhook(api, {"canal": "whatsapp", "remitente": "+54 9 11 5555-0101", "mensaje": "hola"}, **{"X-Webhook-Token": TOKEN})
    assert filas(db_path)[0]["actor_id"] == uid("c1")


@pytest.mark.parametrize("token", [None, "otro-token"])
def test_criterio_35_token_incorrecto_es_401_sin_ejecutar(api, db_path, con_guion, receptor, token):
    receptor.token = TOKEN
    g = con_guion([texto("no debería ejecutarse")])
    r = webhook(api, **({"X-Webhook-Token": token} if token else {}))
    assert r.status_code == 401 and r.json()["error"]["codigo"] == "UNAUTHENTICATED"
    assert g.pedidos == [] and filas(db_path) == []


def test_sin_token_configurado_es_503(api, db_path):
    r = webhook(api, **{"X-Webhook-Token": "cualquiera"})
    assert r.status_code == 503 and r.json()["error"]["codigo"] == "WEBHOOK_UNAVAILABLE"
    assert filas(db_path) == []


def test_un_admin_puede_simular_el_webhook_desde_el_monitor(api, db_path, con_guion):
    con_guion([texto("ok")])
    r = webhook(api, **como("admin"))
    assert r.status_code == 202 and filas(db_path)[0]["origen"] == "webhook_externo"
    assert filas(db_path)[0]["actor_id"] == uid("c1")                  # actúa como el remitente, no como el admin


@pytest.mark.parametrize("quien", ["c1", "p1"])
def test_otro_rol_no_puede_simular_el_webhook(api, db_path, quien):
    r = webhook(api, **como(quien))
    assert r.status_code == 403 and filas(db_path) == []


@pytest.mark.parametrize("cuerpo", [{}, {"canal": "whatsapp", "remitente": TELEFONO_C1},
                                    {"canal": "", "remitente": TELEFONO_C1, "mensaje": "hola"},
                                    {"canal": "whatsapp", "remitente": TELEFONO_C1, "mensaje": "x" * 2001},
                                    {"canal": "whatsapp", "remitente": TELEFONO_C1, "mensaje": "hola", "extra": 1}])
def test_cuerpo_invalido_del_webhook_es_422(api, cuerpo):
    r = api.post("/api/webhooks/externo", json=cuerpo, headers=como("admin"))
    assert r.status_code == 422 and r.json()["error"]["codigo"] == "VALIDATION_ERROR"


def test_reserva_por_webhook_notifica_con_origen_webhook_externo(api, db_path, con_guion, receptor):
    receptor.token, receptor.url = TOKEN, "http://receptor.test/turnos"
    inicio = a_iso(LOCAL.replace(hour=12) + timedelta(days=1))
    con_guion([usa("reservar_turno", servicio_id=uid("s5"), inicio=inicio)], [texto("Reservado.")])

    r = webhook(api, {"canal": "whatsapp", "remitente": TELEFONO_C1, "mensaje": "Reservame mañana 12, confirmo"},
                **{"X-Webhook-Token": TOKEN})

    assert r.status_code == 202
    assert receptor.eventos() == ["turno.reservado"]
    assert receptor.intentos[0]["cuerpo"]["origen"] == "webhook_externo"
    assert receptor.intentos[0]["cuerpo"]["turno"]["cliente_id"] == uid("c1")


# ---------------------------------------------------------------- criterio 36
def test_criterio_36_modelo_caido_registra_error(api, db_path, con_guion):
    def caido(**_):
        raise anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))
    g = con_guion()
    g.beta.messages.create = caido

    r = chat(api)

    assert r.status_code == 503 and r.json()["error"]["codigo"] == "AGENT_UNAVAILABLE"
    [fila] = filas(db_path)
    assert fila["estado"] == "error" and fila["codigo_error"] == "AGENT_UNAVAILABLE" and fila["pasos"] == 1


def test_sin_clave_registra_error_con_cero_pasos(api, db_path):
    r = chat(api)                                     # conftest: el cliente real no está disponible (AGT-02)
    assert r.status_code == 503
    [fila] = filas(db_path)
    assert fila["estado"] == "error" and fila["pasos"] == 0


def test_webhook_con_modelo_caido_registra_error_y_ya_respondio_202(api, db_path, receptor):
    receptor.token = TOKEN
    r = webhook(api, **{"X-Webhook-Token": TOKEN})
    assert r.status_code == 202
    [fila] = filas(db_path)
    assert fila["origen"] == "webhook_externo" and fila["estado"] == "error"


@pytest.mark.parametrize("sql", ["UPDATE audit_logs SET estado = 'ok'", "DELETE FROM audit_logs"])
def test_criterio_36_audit_logs_es_inmutable(api, db_path, con_guion, sql):
    con_guion([texto("hola")])
    chat(api)
    with sqlite3.connect(db_path) as c, pytest.raises(sqlite3.IntegrityError, match="inmutable"):
        c.execute(sql)


@pytest.mark.parametrize("columna, valor", [("origen", "'email'"), ("estado", "'raro'"), ("pasos", "6"),
                                            ("latencia_ms", "-1"), ("herramientas", "'no es json'")])
def test_la_base_rechaza_valores_fuera_del_esquema(db_path, columna, valor):
    valores = {"origen": "'chat_web'", "estado": "'ok'", "pasos": "1", "latencia_ms": "10", "herramientas": "'[]'"}
    valores[columna] = valor
    with sqlite3.connect(db_path) as c, pytest.raises(sqlite3.IntegrityError):
        c.execute(f"INSERT INTO audit_logs (id, timestamp, origen, prompt, herramientas, pasos, latencia_ms, estado)"
                  f" VALUES ('x', '2026-11-04T13:00:00Z', {valores['origen']}, 'hola', {valores['herramientas']},"
                  f" {valores['pasos']}, {valores['latencia_ms']}, {valores['estado']})")


def test_error_sin_codigo_y_codigo_sin_error_son_rechazados(db_path):
    with sqlite3.connect(db_path) as c:
        for estado, codigo in (("error", "NULL"), ("ok", "'AGENT_UNAVAILABLE'")):
            with pytest.raises(sqlite3.IntegrityError):
                c.execute("INSERT INTO audit_logs (id, timestamp, origen, prompt, pasos, latencia_ms, estado, codigo_error)"
                          f" VALUES ('{estado}', 't', 'chat_web', 'hola', 1, 1, '{estado}', {codigo})")


# ---------------------------------------------------------------- GET /api/audit-logs
def test_audit_logs_devuelve_las_ultimas_20_de_la_mas_nueva_a_la_mas_vieja(api, db_path, con_guion):
    for i in range(22):
        con_guion([texto("ok")])
        chat(api, f"mensaje {i}")

    r = api.get("/api/audit-logs", headers=como("admin"))

    assert r.status_code == 200
    logs = r.json()
    assert len(logs) == config.AUDIT_LOGS_LIMITE == 20
    assert [l["prompt"] for l in logs] == [f"mensaje {i}" for i in range(21, 1, -1)]
    assert set(logs[0]) == {"id", "timestamp", "origen", "actor_id", "prompt", "herramientas", "pasos", "latencia_ms",
                            "estado", "codigo_error"}
    assert isinstance(logs[0]["herramientas"], list)


@pytest.mark.parametrize("quien, status", [("c1", 403), ("p1", 403), (None, 401)])
def test_audit_logs_solo_para_admin(api, quien, status):
    r = api.get("/api/audit-logs", headers=como(quien) if quien else {})
    assert r.status_code == status
