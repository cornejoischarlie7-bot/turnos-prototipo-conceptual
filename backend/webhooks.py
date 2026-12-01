"""Notificaciones salientes de turnos (spec.md §15.2 INV-07 y §15.3).

`main.py` programa `enviar_notificacion_webhook` con `BackgroundTasks` después del COMMIT de una reserva o
cancelación, así que nada de lo que pase acá puede revertir ni demorar la respuesta al usuario:

- Sin `WEBHOOK_NOTIFY_URL` en el .env: lo informa en consola y no envía nada.
- Hasta 4 intentos (1 + 3 reintentos) con esperas de 1, 2 y 4 s, y 3 s como máximo por intento.
- Se reintenta ante error de red, timeout o HTTP >= 500. Otro código fuera de 2xx corta sin reintentar.
- El resultado final queda en `webhook_entregas` (D-17), con su propia conexión y transacción.

No importa `fastapi` (ARQ-04) ni ejecuta SQL: la escritura la hace `service.registrar_entrega_webhook` (ARQ-05).
"""
import asyncio
import logging
import os
import uuid

import httpx

import config
import db
import service

log = logging.getLogger("turnos.webhooks")

# §15.3: el turno viaja sin motivo ni datos de contacto (RBAC-04).
CAMPOS_TURNO_EVENTO = ("id", "servicio_id", "profesional_id", "cliente_id", "inicio", "fin", "estado")
EVENTO_DE_HERRAMIENTA = {"reservar_turno": "turno.reservado", "cancelar_turno": "turno.cancelado"}


def _consola(texto: str) -> None:
    print(f"[webhook] {texto}", flush=True)
    log.info(texto)


def url_destino() -> str:
    """`WEBHOOK_NOTIFY_URL` del entorno o del .env de la raíz. Vacía = notificaciones apagadas."""
    from dotenv import load_dotenv
    load_dotenv(config.ENV_PATH)
    return os.environ.get("WEBHOOK_NOTIFY_URL", "").strip()


def token_entrada() -> str:
    """`WEBHOOK_INBOUND_TOKEN` del entorno o del .env (D-18). Vacío = webhook entrante apagado."""
    from dotenv import load_dotenv
    load_dotenv(config.ENV_PATH)
    return os.environ.get("WEBHOOK_INBOUND_TOKEN", "").strip()


def payload_de_turno(turno: dict, origen: str) -> dict:
    """Datos del evento para un turno ya confirmado en la base. `ocurrido_en` es el instante del COMMIT."""
    return {"ocurrido_en": turno["actualizado_en"], "origen": origen,
            "turno": {k: turno[k] for k in CAMPOS_TURNO_EVENTO}}


def eventos_del_agente(tools_usadas: list[dict], origen: str) -> list[tuple[str, dict]]:
    """Un evento por cada `reservar_turno` / `cancelar_turno` exitoso del agente (INV-07)."""
    return [(EVENTO_DE_HERRAMIENTA[t["herramienta"]], payload_de_turno(t["resultado"], origen))
            for t in tools_usadas if t["ok"] and t["herramienta"] in EVENTO_DE_HERRAMIENTA]


# Puntos de reemplazo para los tests (TST-04): ni red real ni esperas reales.
async def _esperar(segundos: float) -> None:
    await asyncio.sleep(segundos)


async def _post(url: str, cuerpo: dict, encabezados: dict, timeout: float) -> int:
    async with httpx.AsyncClient(timeout=timeout) as cliente:
        r = await cliente.post(url, json=cuerpo, headers=encabezados)
        return r.status_code


async def enviar_notificacion_webhook(evento: str, payload: dict) -> dict | None:
    """Envía un evento a `WEBHOOK_NOTIFY_URL` con reintentos. Nunca levanta excepciones.

    Devuelve el resultado final (`{evento_id, estado, intentos, ultimo_status, ultimo_error}`), o `None` si no hay
    URL configurada.
    """
    url = url_destino()
    if not url:
        _consola(f"{evento}: WEBHOOK_NOTIFY_URL vacía, no se envía nada.")
        return None

    evento_id = str(uuid.uuid4())
    cuerpo = {"evento_id": evento_id, "evento": evento, **payload}
    encabezados = {"X-Evento-Id": evento_id}
    estado, ultimo_status, ultimo_error, intentos = "fallido", None, None, 0

    for intento in range(1, config.WEBHOOK_INTENTOS + 1):
        if intento > 1:
            await _esperar(config.WEBHOOK_ESPERAS[intento - 2])
        intentos = intento
        try:
            ultimo_status = await asyncio.wait_for(_post(url, cuerpo, encabezados, config.WEBHOOK_TIMEOUT),
                                                   timeout=config.WEBHOOK_TIMEOUT)
            ultimo_error = None
        except (asyncio.TimeoutError, httpx.TimeoutException):
            ultimo_status, ultimo_error = None, f"timeout de {config.WEBHOOK_TIMEOUT} s"
        except Exception as e:   # noqa: BLE001 — error de red o URL inválida: nunca llega a la solicitud
            ultimo_status, ultimo_error = None, type(e).__name__
        if ultimo_status is not None and 200 <= ultimo_status < 300:
            estado = "entregado"
        elif ultimo_status is not None and ultimo_status < 500:
            estado = "rechazado"                                   # el receptor no lo acepta: reintentar no sirve
        _consola(f"{evento} {evento_id[:8]} | intento {intento}/{config.WEBHOOK_INTENTOS} | "
                 f"{ultimo_status if ultimo_status is not None else ultimo_error}")
        if estado != "fallido":
            break

    _consola(f"{evento} {evento_id[:8]} | resultado final: {estado} ({intentos} intento(s))")
    resultado = {"evento_id": evento_id, "estado": estado, "intentos": intentos,
                 "ultimo_status": ultimo_status, "ultimo_error": ultimo_error}
    _guardar(evento, payload, resultado)
    return resultado


def _guardar(evento: str, payload: dict, resultado: dict) -> None:
    """D-17: guarda el resultado final en `webhook_entregas`. Si la base falla, solo se informa en consola."""
    try:
        conn = db.connect(config.DB_PATH)
        try:
            service.registrar_entrega_webhook(conn, evento=evento, turno_id=payload["turno"]["id"],
                                              origen=payload["origen"], **resultado)
        finally:
            conn.close()
    except Exception as e:   # noqa: BLE001 — INV-07: un fallo acá no afecta a ningún turno
        _consola(f"no se pudo guardar el resultado de {resultado['evento_id'][:8]} ({type(e).__name__})")
