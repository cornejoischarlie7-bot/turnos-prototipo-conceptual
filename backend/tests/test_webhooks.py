"""INV-07 — Desacoplamiento y Resiliencia de Webhooks (spec.md §15.2, §15.3): criterios 28 a 31.

TST-04: el servicio externo es el doble `Receptor` de conftest. Registra cada intento (cuerpo, encabezados y
timeout) y cada espera entre reintentos, sin red ni sleep. `TestClient` ejecuta las `BackgroundTasks` antes de
devolver la respuesta, así que al volver de cada `api.post` los intentos ya ocurrieron.

El desacople se verifica por resultado: la respuesta y el COMMIT no dependen de lo que conteste el receptor.
"""
import asyncio
import json
import sqlite3
from datetime import timedelta

import httpx
import pytest

import config
import webhooks
from domain import a_iso
from seed import uid
from tests.conftest import AHORA, como
from tests.test_agente import chat, con_guion, texto, usa  # noqa: F401  (fixture compartida)

LOCAL = AHORA.astimezone(config.ZONA_OPERACION)
MANANA_12 = a_iso(LOCAL.replace(hour=12) + timedelta(days=1))          # jueves 12:00, Dra. Ibáñez (s5, 9 a 13)
MANANA_12_30 = a_iso(LOCAL.replace(hour=12, minute=30) + timedelta(days=1))
URL = "http://receptor.test/turnos"


def reservar(api, quien="c1", inicio=MANANA_12):
    return api.post("/api/turnos", json={"servicio_id": uid("s5"), "inicio": inicio}, headers=como(quien))


def entregas(db_path) -> list[tuple]:
    with sqlite3.connect(db_path) as c:
        return c.execute("SELECT evento, turno_id, origen, estado, intentos, ultimo_status FROM webhook_entregas"
                         " ORDER BY rowid").fetchall()


def estado_en_base(db_path, turno_id) -> str:
    with sqlite3.connect(db_path) as c:
        return c.execute("SELECT estado FROM turno WHERE id = ?", (turno_id,)).fetchone()[0]


# ---------------------------------------------------------------- criterio 28
def test_criterio_28_receptor_caido_no_revierte_y_reintenta_4_veces(api, db_path, receptor):
    receptor.url = URL
    receptor.respuestas = [503, httpx.ConnectError("conexión rechazada"), asyncio.TimeoutError(), 500]

    r = reservar(api)

    assert r.status_code == 201 and r.json()["estado"] == "CONFIRMADO"
    assert estado_en_base(db_path, r.json()["id"]) == "CONFIRMADO"                    # el COMMIT no se revirtió
    assert len(receptor.intentos) == config.WEBHOOK_INTENTOS == 4
    assert receptor.esperas == [1, 2, 4]                                              # backoff exponencial
    assert {i["timeout"] for i in receptor.intentos} == {3}
    assert len({i["cuerpo"]["evento_id"] for i in receptor.intentos}) == 1          # mismo evento en cada intento
    assert all(i["encabezados"]["X-Evento-Id"] == i["cuerpo"]["evento_id"] for i in receptor.intentos)
    assert entregas(db_path) == [("turno.reservado", r.json()["id"], "api_rest", "fallido", 4, 500)]


def test_criterio_28_timeout_estricto_por_intento(api, db_path, receptor, monkeypatch):
    """Un receptor que no contesta corta a los WEBHOOK_TIMEOUT segundos (acá 0,05 s para no demorar la suite)."""
    receptor.url = URL
    monkeypatch.setattr(config, "WEBHOOK_TIMEOUT", 0.05)
    llamadas = []

    async def colgado(url, cuerpo, encabezados, timeout):
        llamadas.append(timeout)
        await asyncio.sleep(5)
        return 200
    monkeypatch.setattr(webhooks, "_post", colgado)

    r = reservar(api)

    assert r.status_code == 201
    assert llamadas == [0.05] * 4
    assert entregas(db_path)[0][3:] == ("fallido", 4, None)


def test_un_error_inesperado_del_envio_no_llega_a_la_solicitud(api, db_path, receptor):
    receptor.url = "no-es-una-url"
    receptor.respuestas = [ValueError("URL inválida")]
    r = reservar(api)
    assert r.status_code == 201 and estado_en_base(db_path, r.json()["id"]) == "CONFIRMADO"
    assert len(receptor.intentos) == 4


def test_si_no_se_puede_guardar_el_resultado_la_reserva_no_cambia(api, db_path, receptor, monkeypatch):
    receptor.url = URL

    def base_rota(*_, **__):
        raise sqlite3.OperationalError("disk I/O error")
    monkeypatch.setattr(webhooks.service, "registrar_entrega_webhook", base_rota)
    r = reservar(api)
    assert r.status_code == 201 and estado_en_base(db_path, r.json()["id"]) == "CONFIRMADO"


# ---------------------------------------------------------------- criterio 29
def test_criterio_29_exito_en_el_segundo_intento(api, db_path, receptor):
    turno = reservar(api).json()
    receptor.url, receptor.respuestas = URL, [503, 200]

    r = api.post(f"/api/turnos/{turno['id']}/cancelar", json={}, headers=como("c1"))

    assert r.status_code == 200 and r.json()["estado"] == "CANCELADO"
    assert len(receptor.intentos) == 2 and receptor.esperas == [1]
    cuerpos = [i["cuerpo"] for i in receptor.intentos]
    assert cuerpos[0] == cuerpos[1]
    assert cuerpos[0]["evento"] == "turno.cancelado" and cuerpos[0]["turno"]["estado"] == "CANCELADO"
    assert entregas(db_path) == [("turno.cancelado", turno["id"], "api_rest", "entregado", 2, 200)]


@pytest.mark.parametrize("status", [400, 404, 422, 429])
def test_criterio_29_un_4xx_corta_sin_reintentar(api, db_path, receptor, status):
    receptor.url, receptor.respuestas = URL, [status]
    reservar(api)
    assert len(receptor.intentos) == 1 and receptor.esperas == []
    assert entregas(db_path)[0][3:] == ("rechazado", 1, status)


# ---------------------------------------------------------------- criterio 30
def test_criterio_30_sin_url_no_se_envia_nada(api, db_path, receptor, capsys):
    r = reservar(api)
    c = api.post(f"/api/turnos/{r.json()['id']}/cancelar", json={}, headers=como("c1"))
    assert r.status_code == 201 and c.status_code == 200
    assert receptor.intentos == [] and entregas(db_path) == []
    assert "WEBHOOK_NOTIFY_URL vacía" in capsys.readouterr().out


def test_una_operacion_rechazada_no_notifica(api, receptor):
    reservar(api)
    receptor.url = URL
    r = reservar(api, quien="c3")                                     # mismo horario: SLOT_UNAVAILABLE
    assert r.status_code == 409 and receptor.intentos == []


# ---------------------------------------------------------------- criterio 31
def test_criterio_31_cuerpo_del_evento_sin_datos_de_contacto(api, receptor):
    receptor.url = URL
    turno = reservar(api).json()
    cuerpo = receptor.intentos[0]["cuerpo"]
    assert set(cuerpo) == {"evento_id", "evento", "ocurrido_en", "origen", "turno"}
    assert cuerpo["turno"] == {k: turno[k] for k in webhooks.CAMPOS_TURNO_EVENTO}
    assert cuerpo["ocurrido_en"] == turno["actualizado_en"] and cuerpo["origen"] == "api_rest"
    texto_plano = json.dumps(cuerpo)
    assert "@" not in texto_plano and "+549" not in texto_plano and "Lucía" not in texto_plano


def test_criterio_31_bloqueo_confirmado_notifica_cada_turno_cancelado(api, receptor):
    reservar(api, "c1", MANANA_12)
    reservar(api, "c3", MANANA_12_30)
    receptor.url = URL

    r = api.post("/api/bloqueos", headers=como("admin"), json={
        "profesional_id": uid("p3"), "inicio": MANANA_12, "fin": a_iso(LOCAL.replace(hour=13) + timedelta(days=1)),
        "motivo": "Capacitación", "confirmar_cancelacion": True})

    assert r.status_code == 201
    cancelados = r.json()["turnos_cancelados"]
    assert len(cancelados) >= 2
    assert receptor.eventos() == ["turno.cancelado"] * len(cancelados)
    assert {i["cuerpo"]["turno"]["id"] for i in receptor.intentos} == {t["id"] for t in cancelados}


def test_criterio_31_el_agente_notifica_solo_lo_que_hizo_con_exito(api, receptor, con_guion):
    receptor.url = URL
    ocupado = a_iso(LOCAL.replace(hour=11) + timedelta(days=1))
    reservar(api, "c3", ocupado)
    receptor.intentos.clear()
    con_guion([usa("reservar_turno", servicio_id=uid("s5"), inicio=ocupado)],            # SLOT_UNAVAILABLE
              [usa("reservar_turno", servicio_id=uid("s5"), inicio=MANANA_12)],          # éxito
              [texto("Listo, quedó reservado a las 12.")])

    r = chat(api, "Reservame dermatología mañana, confirmo.", quien="c1")

    assert [t["ok"] for t in r.json()["tools_usadas"]] == [False, True]
    assert receptor.eventos() == ["turno.reservado"]
    cuerpo = receptor.intentos[0]["cuerpo"]
    assert cuerpo["origen"] == "chat_web" and cuerpo["turno"]["id"] == r.json()["tools_usadas"][1]["resultado"]["id"]


def test_si_el_agente_falla_despues_de_reservar_igual_notifica(api, db_path, receptor, con_guion):
    """La reserva quedó confirmada antes de que el modelo dejara de responder: el 503 no la deshace (INV-03) y el
    aviso sale igual (INV-07)."""
    import anthropic
    import httpx2
    receptor.url = URL
    g = con_guion([usa("reservar_turno", servicio_id=uid("s5"), inicio=MANANA_12)])
    pasos = iter([g._create])

    def create(**kw):
        try:
            return next(pasos)(**kw)
        except StopIteration:
            raise anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))
    g.beta.messages.create = create

    r = chat(api, "Reservame mañana a las 12, confirmo.", quien="c1")

    assert r.status_code == 503 and r.json()["error"]["codigo"] == "AGENT_UNAVAILABLE"
    assert receptor.eventos() == ["turno.reservado"]
    assert estado_en_base(db_path, receptor.intentos[0]["cuerpo"]["turno"]["id"]) == "CONFIRMADO"
