"""Adaptador HTTP de la capa de negocio (FastAPI, puerto 8000).

Contrato: spec.md §11, §14 y §15 · Arquitectura: spec.md §12.

Responsabilidades (spec §12.1):
- Exponer las rutas de la §11 y documentarlas en Swagger UI.
- Aplicar CORS con la lista explícita de `config.py`.
- Identificar al actor por el encabezado `X-Usuario-Id` (D-06).
- Traducir los errores de dominio y de la base al formato de la §11.1.
- Programar las notificaciones de INV-07 con `BackgroundTasks`, después del COMMIT (§15.2).

No ejecuta SQL (ARQ-05): el esquema lo crea `db.py` al arrancar y las consultas viven en `service.py`.

Arranque con recarga automática (desde backend/):
    python -m uvicorn main:app --reload --port 8000
Swagger UI: http://localhost:8000/docs
"""
import asyncio
import hmac
import sqlite3
from collections.abc import Iterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import BackgroundTasks, Depends, FastAPI, File, Header, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse

import agent
import config
import db
import ingestar_conocimiento
import schemas
import seed
import service
import webhooks
from domain import HTTP, ErrorDominio

DESCRIPCION_API = """
API del **Sistema de Turnos**. Contrato normativo: `spec.md` §11.

**Identidad.** Cada solicitud indica el usuario que actúa con el encabezado `X-Usuario-Id` (UUID).
El rol (`CLIENTE`, `PROFESIONAL`, `ADMIN`) lo lee el servidor de la base; nunca se toma del cliente.
Las lecturas públicas (catálogo, horarios y disponibilidad) aceptan solicitudes sin encabezado.

**Errores.** Todas las respuestas de error tienen la forma
`{"error": {"codigo": "...", "mensaje": "..."}}`, con `codigo` del catálogo de la §7.

**Fechas.** Todos los instantes viajan en ISO 8601 UTC con sufijo `Z`.
"""

ETIQUETAS = [
    {"name": "turnos", "description": "Reservar, listar, cancelar y cerrar turnos (INV-01, INV-02, INV-03, RN-06)."},
    {"name": "catálogo", "description": "Servicios, horario laboral y disponibilidad. Lecturas públicas."},
    {"name": "agenda", "description": "Bloqueos, auditoría y métricas del profesional o del administrador."},
    {"name": "asistente", "description": "Agente con herramientas y base de conocimiento vectorial (§14, INV-04 a INV-06)."},
    {"name": "confiabilidad", "description": "Webhooks entrantes y auditoría de las ejecuciones del agente (§15, INV-07 a INV-09)."},
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Al arrancar: crea el esquema de spec §4.1 en `turnos.db` si no existe y lo siembra si está vacía.

    También indexa `politicas_consultorio.md` en ChromaDB si todavía no está (§14.4). Si la base de conocimiento
    no está disponible, el backend arranca igual: los turnos no dependen de ella.
    """
    seed.sembrar_si_vacia(config.DB_PATH)
    if config.INDEXAR_AL_ARRANCAR:
        try:
            r = ingestar_conocimiento.asegurar_documento_base()
            if r:
                print(f"[conocimiento] {r['documento']}: {r['fragmentos']} fragmentos indexados")
        except ErrorDominio as e:
            print(f"[conocimiento] {e.codigo}: {e.mensaje}")
    yield


app = FastAPI(
    title="Sistema de Turnos",
    version="3.1.0",
    description=DESCRIPCION_API,
    openapi_tags=ETIQUETAS,
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=config.CORS_METHODS,
                   allow_headers=config.CORS_HEADERS)


# ================================================================ errores (§11.1)
def respuesta_de_error(codigo: str, mensaje: str) -> JSONResponse:
    """Cuerpo de error de la §11.1 con el status HTTP que le asigna el catálogo de la §7."""
    return JSONResponse({"error": {"codigo": codigo, "mensaje": mensaje}}, status_code=HTTP[codigo])


@app.exception_handler(ErrorDominio)
async def manejar_error_de_dominio(_: Request, e: ErrorDominio) -> JSONResponse:
    """Regla de negocio violada. Solo el error de RN-05 agrega la lista `conflictos` (§11.1)."""
    if e.detalles and "conflictos" in e.detalles:
        return JSONResponse(
            {"error": {"codigo": e.codigo, "mensaje": e.mensaje, "conflictos": e.detalles["conflictos"]}},
            status_code=e.http)
    return respuesta_de_error(e.codigo, e.mensaje)


@app.exception_handler(RequestValidationError)
async def manejar_cuerpo_mal_formado(_: Request, e: RequestValidationError) -> JSONResponse:
    """Pydantic rechazó la solicitud: 422 `VALIDATION_ERROR` indicando qué campo falló."""
    detalle = "; ".join(f"{'.'.join(str(x) for x in err['loc'][1:]) or 'cuerpo'}: {err['msg']}" for err in e.errors())
    return respuesta_de_error("VALIDATION_ERROR", f"Solicitud mal formada. {detalle}")


@app.exception_handler(sqlite3.Error)
async def manejar_error_de_base(_: Request, e: sqlite3.Error) -> JSONResponse:
    """Error de SQLite, siempre después del ROLLBACK (INV-03): no quedan escrituras parciales.

    Si lo levantó un trigger con `RAISE(ABORT, '<código>')` y el código es de la §7, se devuelve ese código
    (ARQ-06). Cualquier otro fallo es 503 `PERSISTENCE_UNAVAILABLE`.
    """
    codigo = str(e).split(":")[0]
    if codigo in HTTP and codigo != "PERSISTENCE_UNAVAILABLE":
        return respuesta_de_error(codigo, "La base de datos rechazó la operación.")
    return respuesta_de_error("PERSISTENCE_UNAVAILABLE",
                              "No se pudo acceder a la base de datos. Intentá de nuevo en unos segundos.")


# ================================================================ dependencias
def abrir_conexion() -> Iterator[sqlite3.Connection]:
    """Una conexión por solicitud; SQLite serializa a los escritores con BEGIN IMMEDIATE."""
    conn = db.connect(config.DB_PATH)
    try:
        yield conn
    finally:
        conn.close()


Conexion = Annotated[sqlite3.Connection, Depends(abrir_conexion)]

EncabezadoUsuario = Annotated[str | None, Header(description="UUID del usuario que actúa (D-06).")]


def actor_obligatorio(conn: Conexion, x_usuario_id: EncabezadoUsuario = None) -> sqlite3.Row:
    """Usuario activo del encabezado `X-Usuario-Id`. Sin encabezado, o con uno inválido: 401."""
    return service.actor_por_id(conn, x_usuario_id)


def actor_opcional(conn: Conexion, x_usuario_id: EncabezadoUsuario = None) -> sqlite3.Row | None:
    """Para lecturas públicas (§11.1): sin encabezado es Anónimo; con uno inválido sigue siendo 401."""
    return service.actor_por_id(conn, x_usuario_id) if x_usuario_id is not None else None


Actor = Annotated[sqlite3.Row, Depends(actor_obligatorio)]
ActorOpcional = Annotated[sqlite3.Row | None, Depends(actor_opcional)]


# ================================================================ notificaciones (INV-07, §15.2)
def notificar(tareas: BackgroundTasks, evento: str, turno: dict, origen: str = "api_rest") -> None:
    """Programa el aviso de un turno ya confirmado en la base. Se envía después de responder."""
    tareas.add_task(webhooks.enviar_notificacion_webhook, evento, webhooks.payload_de_turno(turno, origen))


def notificar_agente(tareas: BackgroundTasks, tools_usadas: list[dict], origen: str) -> None:
    for evento, payload in webhooks.eventos_del_agente(tools_usadas, origen):
        tareas.add_task(webhooks.enviar_notificacion_webhook, evento, payload)


# ================================================================ raíz (fuera del contrato §11)
@app.get("/", include_in_schema=False)
def raiz() -> RedirectResponse:
    """Abrir http://localhost:8000/ lleva a la documentación interactiva."""
    return RedirectResponse(url="/docs")


# ================================================================ turnos (§11.3 – §11.5, §11.11)
@app.get("/api/turnos", tags=["turnos"], summary="Listar turnos",
         response_model=list[schemas.Turno], responses=schemas.errores(401, 422, 503))
def listar_turnos(conn: Conexion, yo: Actor, estado: schemas.Estado | None = None,
                  profesional_id: str | None = None, desde: str | None = None,
                  hasta: str | None = None) -> list[dict[str, Any]]:
    """§11.3 · Turnos que el actor puede ver según su rol (RBAC-01), ordenados por `inicio`.

    - `CLIENTE`: solo los suyos.
    - `PROFESIONAL`: los de su agenda.
    - `ADMIN`: todos.

    Filtros opcionales: `estado`, `profesional_id` y el rango `desde` / `hasta` (ISO 8601 UTC).
    """
    return service.listar_turnos(conn, yo, estado, profesional_id, desde, hasta)


@app.post("/api/turnos", tags=["turnos"], summary="Reservar un turno", status_code=201,
          response_model=schemas.Turno, responses=schemas.errores(401, 403, 404, 409, 422, 503))
def crear_turno(body: schemas.ReservaIn, conn: Conexion, yo: Actor, response: Response,
                tareas: BackgroundTasks) -> dict[str, Any]:
    """§11.4 · Crea un turno `CONFIRMADO`. `fin` y `profesional_id` los calcula el servidor a partir del servicio.

    - `409 SLOT_UNAVAILABLE`: choca con otro turno, con un bloqueo o con otro turno del mismo cliente (INV-02).
    - `422 INVALID_TIME_RANGE`: pasado, sin la antelación mínima, fuera de grilla, del horizonte o del horario.
    - `422 VALIDATION_ERROR`: cuerpo mal formado (campos vacíos, faltantes, de tipo incorrecto o no permitidos).

    El `201` se envía después del COMMIT (INV-03), con el encabezado `Location`. Después se notifica
    `turno.reservado` a `WEBHOOK_NOTIFY_URL`, en segundo plano (INV-07).
    """
    turno = service.crear_turno(conn, yo, str(body.servicio_id), body.inicio,
                                str(body.cliente_id) if body.cliente_id else None)
    response.headers["Location"] = f"/api/turnos/{turno['id']}"
    notificar(tareas, "turno.reservado", turno)
    return turno


@app.post("/api/turnos/{turno_id}/cancelar", tags=["turnos"], summary="Cancelar un turno",
          response_model=schemas.Turno, responses=schemas.errores(401, 404, 409, 422, 503))
def cancelar_turno(turno_id: str, conn: Conexion, yo: Actor, tareas: BackgroundTasks,
                   body: schemas.CancelacionIn | None = None) -> dict[str, Any]:
    """§11.5 · Pasa un turno `CONFIRMADO` que todavía no empezó a `CANCELADO`. El turno no se borra.

    - `CLIENTE`: solo los suyos y con al menos 2 h de anticipación; si no, `409 CANCELLATION_WINDOW_EXPIRED` (INV-01).
    - `PROFESIONAL` / `ADMIN`: sin ventana, pero con `motivo` obligatorio (`422 REASON_REQUIRED`).
    - `404 NOT_FOUND`: el turno no existe o el actor no tiene acceso a él (RBAC-02).
    - `409 INVALID_STATE_TRANSITION`: el turno ya estaba cancelado, cerrado o ya comenzó (RN-06).

    Si se cancela, se notifica `turno.cancelado` en segundo plano (INV-07).
    """
    turno = service.cancelar_turno(conn, yo, turno_id, body.motivo if body else None)
    notificar(tareas, "turno.cancelado", turno)
    return turno


@app.post("/api/turnos/{turno_id}/completar", tags=["turnos"], summary="Marcar un turno como completado",
          response_model=schemas.Turno, responses=schemas.errores(401, 403, 404, 409, 503))
def completar_turno(turno_id: str, conn: Conexion, yo: Actor) -> dict[str, Any]:
    """§11.11 (RN-06) · `PROFESIONAL` o `ADMIN`, a partir del `inicio` del turno."""
    return service.cerrar_turno(conn, yo, turno_id, "COMPLETADO")


@app.post("/api/turnos/{turno_id}/ausente", tags=["turnos"], summary="Marcar al cliente como ausente",
          response_model=schemas.Turno, responses=schemas.errores(401, 403, 404, 409, 503))
def marcar_ausente(turno_id: str, conn: Conexion, yo: Actor) -> dict[str, Any]:
    """§11.11 (RN-06) · `PROFESIONAL` o `ADMIN`, una vez pasado el `fin` del turno."""
    return service.cerrar_turno(conn, yo, turno_id, "AUSENTE")


# ================================================================ catálogo (§11.6 – §11.9)
@app.get("/api/servicios", tags=["catálogo"], summary="Listar servicios",
         response_model=list[schemas.Servicio], responses=schemas.errores(401, 503))
def listar_servicios(conn: Conexion, _yo: ActorOpcional) -> list[dict[str, Any]]:
    """§11.6 (F-02) · Catálogo público, incluidos los servicios desactivados (`activo = false`)."""
    return service.listar_servicios(conn)


@app.post("/api/servicios/{servicio_id}/activar", tags=["catálogo"], summary="Activar un servicio",
          response_model=schemas.Servicio, responses=schemas.errores(401, 403, 404, 503))
def activar_servicio(servicio_id: str, conn: Conexion, yo: Actor) -> dict[str, Any]:
    """§11.7 (RN-07) · Vuelve a ofrecer el servicio para nuevas reservas."""
    return service.cambiar_activo_servicio(conn, yo, servicio_id, True)


@app.post("/api/servicios/{servicio_id}/desactivar", tags=["catálogo"], summary="Desactivar un servicio",
          response_model=schemas.Servicio, responses=schemas.errores(401, 403, 404, 503))
def desactivar_servicio(servicio_id: str, conn: Conexion, yo: Actor) -> dict[str, Any]:
    """§11.7 (RN-07) · Baja lógica: no admite reservas nuevas y los turnos ya confirmados no cambian."""
    return service.cambiar_activo_servicio(conn, yo, servicio_id, False)


@app.get("/api/horarios", tags=["catálogo"], summary="Listar el horario laboral",
         response_model=list[schemas.HorarioLaboral], responses=schemas.errores(401, 503))
def listar_horarios(conn: Conexion, _yo: ActorOpcional, profesional_id: str | None = None) -> list[dict[str, Any]]:
    """§11.8 (F-08) · Franjas semanales de atención, públicas. Filtro opcional por `profesional_id`."""
    return service.listar_horarios(conn, profesional_id)


@app.post("/api/horarios", tags=["catálogo"], summary="Reemplazar el horario laboral",
          response_model=list[schemas.HorarioLaboral], responses=schemas.errores(401, 403, 404, 422, 503))
def reemplazar_horario(body: schemas.HorarioIn, conn: Conexion, yo: Actor) -> list[dict[str, Any]]:
    """§11.8 (F-08, D-09) · Reemplaza el horario semanal completo del profesional por las franjas enviadas."""
    franjas = [(f.dia_semana, f.hora_inicio, f.hora_fin) for f in body.franjas]
    return service.reemplazar_horario(conn, yo, str(body.profesional_id), franjas)


@app.get("/api/disponibilidad", tags=["catálogo"], summary="Consultar horarios libres",
         response_model=list[schemas.Slot], responses=schemas.errores(401, 404, 409, 422, 503))
def disponibilidad(conn: Conexion, _yo: ActorOpcional, servicio_id: str, fecha: str) -> list[dict[str, str]]:
    """§11.9 (F-03) · Slots libres de un servicio en una `fecha` (AAAA-MM-DD).

    Considera los turnos de todos los clientes, los bloqueos y el horario laboral, sin revelar quién reservó.
    """
    return service.disponibilidad(conn, servicio_id, fecha)


# ================================================================ agenda (§11.10, §11.12, §11.13)
@app.get("/api/bloqueos", tags=["agenda"], summary="Listar bloqueos",
         response_model=list[schemas.Bloqueo], responses=schemas.errores(401, 403, 503))
def listar_bloqueos(conn: Conexion, yo: Actor, profesional_id: str | None = None) -> list[dict[str, Any]]:
    """§11.10 (F-09) · `PROFESIONAL`: los suyos. `ADMIN`: todos. `CLIENTE`: 403."""
    return service.listar_bloqueos(conn, yo, profesional_id)


@app.post("/api/bloqueos", tags=["agenda"], summary="Crear un bloqueo", status_code=201,
          response_model=schemas.BloqueoCreado, responses=schemas.errores(401, 403, 404, 409, 422, 503))
def crear_bloqueo(body: schemas.BloqueoIn, conn: Conexion, yo: Actor, response: Response,
                  tareas: BackgroundTasks) -> dict[str, Any]:
    """§11.10 (RN-05) · Reserva un rango de la agenda en el que no se aceptan turnos.

    Si hay turnos confirmados en el rango y no se envió `confirmar_cancelacion = true`, responde
    `409 SLOT_UNAVAILABLE` con la lista `conflictos`. Con la confirmación, cancela esos turnos y crea el bloqueo
    en la misma transacción. Cada turno cancelado se notifica como `turno.cancelado` (INV-07).
    """
    resultado = service.crear_bloqueo(conn, yo, str(body.profesional_id), body.inicio, body.fin, body.motivo,
                                      body.confirmar_cancelacion)
    response.headers["Location"] = f"/api/bloqueos/{resultado['bloqueo']['id']}"
    for turno in resultado["turnos_cancelados"]:
        notificar(tareas, "turno.cancelado", turno)
    return resultado


@app.post("/api/bloqueos/{bloqueo_id}/eliminar", tags=["agenda"], summary="Eliminar un bloqueo",
          response_model=schemas.Bloqueo, responses=schemas.errores(401, 403, 404, 503))
def eliminar_bloqueo(bloqueo_id: str, conn: Conexion, yo: Actor) -> dict[str, Any]:
    """§11.10 · Libera el rango bloqueado. Los turnos cancelados por el bloqueo no se restauran."""
    return service.eliminar_bloqueo(conn, yo, bloqueo_id)


@app.get("/api/auditoria", tags=["agenda"], summary="Consultar la auditoría",
         response_model=list[schemas.AuditoriaEvento], responses=schemas.errores(401, 403, 503))
def auditoria(conn: Conexion, yo: Actor) -> list[dict[str, Any]]:
    """§11.12 (RN-08) · Eventos registrados, de solo lectura. Un `CLIENTE` recibe 403."""
    return service.auditoria(conn, yo)


@app.get("/api/metricas", tags=["agenda"], summary="Consultar métricas",
         response_model=schemas.Metricas, responses=schemas.errores(401, 403, 404, 422, 503))
def metricas(conn: Conexion, yo: Actor, desde: str, hasta: str, profesional_id: str | None = None) -> dict[str, Any]:
    """§11.13 (F-12, §5) · Conteos, tasas y ocupación en el período `desde` / `hasta`.

    Un `PROFESIONAL` solo ve las suyas.
    """
    return service.metricas(conn, yo, desde, hasta, profesional_id)


# ================================================================ asistente (§14)
@app.post("/api/chat", tags=["asistente"], summary="Conversar con el agente",
          response_model=schemas.ChatOut, responses=schemas.errores(401, 422, 503))
def chat(body: schemas.ChatIn, conn: Conexion, yo: ActorOpcional, tareas: BackgroundTasks) -> Any:
    """§14.3 · El agente responde usando herramientas reales: catálogo, disponibilidad, turnos, reservas,
    cancelaciones y la base de conocimiento.

    - Actúa como el usuario de `X-Usuario-Id`, con sus permisos. Sin encabezado solo consulta (catálogo,
      disponibilidad y políticas).
    - `tools_usadas` lista cada herramienta ejecutada, con su resultado o su código de error de la §7 (INV-04).
    - Un error de negocio (por ejemplo `SLOT_UNAVAILABLE`) **no** es un error HTTP: responde `200` y el agente
      lo explica (INV-05).
    - `fuentes`: fragmentos de documentos usados (INV-06).
    - `503 AGENT_UNAVAILABLE`: falta `ANTHROPIC_API_KEY` o el modelo no responde.
    - Como máximo 5 llamadas al modelo; una llamada repetida idéntica corta la ejecución (INV-08).
    - Cada ejecución queda en `audit_logs` con `origen = chat_web` (INV-09), y cada reserva o cancelación
      exitosa se notifica en segundo plano (INV-07).
    """
    try:
        resultado = agent.responder(conn, yo, body.mensaje, [h.model_dump() for h in body.historial])
    except ErrorDominio as e:
        # Lo que el agente ya reservó o canceló antes del error existe en la base: también se notifica.
        notificar_agente(tareas, getattr(e, "tools_usadas", []), "chat_web")
        respuesta = respuesta_de_error(e.codigo, e.mensaje)
        respuesta.background = tareas
        return respuesta
    notificar_agente(tareas, resultado["tools_usadas"], "chat_web")
    return resultado


@app.post("/api/conocimiento", tags=["asistente"], summary="Cargar un documento a la base de conocimiento",
          status_code=201, response_model=schemas.ConocimientoOut, responses=schemas.errores(401, 403, 422, 503))
def cargar_conocimiento(yo: Actor, archivo: UploadFile = File(description="Archivo .md o .txt")) -> dict[str, Any]:
    """§14.4 · Solo `ADMIN`. Fragmenta el archivo y lo indexa en ChromaDB, sin reiniciar el servidor.

    Si ya había un documento con el mismo nombre, se reemplaza por completo (`reemplazado = true`).
    La próxima consulta al agente ya puede recuperarlo.
    """
    return ingestar_conocimiento.cargar_documento(yo, archivo.filename, archivo.file.read())


# ================================================================ confiabilidad (§15)
EncabezadoToken = Annotated[str | None, Header(description="Token del sistema externo (`WEBHOOK_INBOUND_TOKEN`, D-18).")]


def _autorizar_webhook(conn: sqlite3.Connection, x_usuario_id: str | None, x_webhook_token: str | None) -> None:
    """§15.4: un sistema externo se identifica con `X-Webhook-Token`; un ADMIN puede simular la llamada desde el
    monitor con `X-Usuario-Id`."""
    if x_usuario_id is not None:
        if service.actor_por_id(conn, x_usuario_id)["rol"] != "ADMIN":
            raise ErrorDominio("FORBIDDEN", "Solo un administrador puede simular un mensaje entrante.")
        return
    esperado = webhooks.token_entrada()
    if not esperado:
        raise ErrorDominio("WEBHOOK_UNAVAILABLE",
                           "El webhook entrante no está configurado: falta WEBHOOK_INBOUND_TOKEN en el .env.")
    if not x_webhook_token or not hmac.compare_digest(x_webhook_token.encode(), esperado.encode()):
        raise ErrorDominio("UNAUTHENTICATED", "Token de webhook ausente o incorrecto (encabezado X-Webhook-Token).")


def _agente_desde_webhook(mensaje: str, remitente: str) -> list[dict]:
    """Ejecuta el agente con su propia conexión (la de la solicitud ya se cerró). Devuelve las herramientas usadas."""
    conn = db.connect(config.DB_PATH)
    try:
        actor = service.usuario_por_telefono(conn, remitente)
        return agent.responder(conn, actor, mensaje, origen="webhook_externo")["tools_usadas"]
    except ErrorDominio as e:          # ya quedó en audit_logs con estado = error (INV-09)
        print(f"[webhook externo] {e.codigo}: {e.mensaje}", flush=True)
        return getattr(e, "tools_usadas", [])
    except Exception as e:             # noqa: BLE001 — en segundo plano no hay a quién responder
        print(f"[webhook externo] error inesperado ({type(e).__name__})", flush=True)
        return []
    finally:
        conn.close()


async def atender_webhook_externo(mensaje: str, remitente: str) -> None:
    """Tarea en segundo plano de `POST /api/webhooks/externo`: agente y, después, sus notificaciones (INV-07)."""
    tools_usadas = await asyncio.to_thread(_agente_desde_webhook, mensaje, remitente)
    for evento, payload in webhooks.eventos_del_agente(tools_usadas, "webhook_externo"):
        await webhooks.enviar_notificacion_webhook(evento, payload)


@app.post("/api/webhooks/externo", tags=["confiabilidad"], summary="Recibir un mensaje de un canal externo",
          status_code=202, response_model=schemas.WebhookAceptado, responses=schemas.errores(401, 403, 422, 503))
def webhook_externo(body: schemas.WebhookExternoIn, conn: Conexion, tareas: BackgroundTasks,
                    x_usuario_id: EncabezadoUsuario = None, x_webhook_token: EncabezadoToken = None) -> dict[str, str]:
    """§15.4 · Un canal externo (por ejemplo WhatsApp) le envía un mensaje al agente.

    - Responde `202 {"status": "procesando"}` de inmediato; el agente trabaja en segundo plano.
    - Autenticación: `X-Webhook-Token` igual a `WEBHOOK_INBOUND_TOKEN` del `.env`, o un `X-Usuario-Id` de `ADMIN`
      (simulación desde el monitor). Token incorrecto: `401`. Token sin configurar: `503 WEBHOOK_UNAVAILABLE`.
    - El agente actúa como el usuario activo cuyo teléfono es `remitente`; si no hay ninguno, como Anónimo.
    - La ejecución queda en `audit_logs` con `origen = webhook_externo` (INV-09).
    """
    _autorizar_webhook(conn, x_usuario_id, x_webhook_token)
    tareas.add_task(atender_webhook_externo, body.mensaje, body.remitente)
    return {"status": "procesando"}


@app.get("/api/audit-logs", tags=["confiabilidad"], summary="Últimas ejecuciones del agente",
         response_model=list[schemas.AuditLog], responses=schemas.errores(401, 403, 503))
def audit_logs(conn: Conexion, yo: Actor) -> list[dict[str, Any]]:
    """§15.5 (INV-09) · Las últimas 20 ejecuciones del agente, de la más nueva a la más vieja. Solo `ADMIN`."""
    return service.listar_audit_logs(conn, yo)
