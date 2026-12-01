"""Modelos Pydantic del contrato HTTP (spec.md §11; plan.md §3.2).

Todos con extra="forbid": un campo que el contrato no acepta (por ejemplo `fin`,
`profesional_id` o `estado` en una reserva) es un cuerpo mal formado → 422 VALIDATION_ERROR.
Las salidas exponen exactamente los atributos de §4.1 (§11.2, §11.14).
"""
import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

Estado = Literal["CONFIRMADO", "CANCELADO", "COMPLETADO", "AUSENTE"]   # RN-06
Rol = Literal["CLIENTE", "PROFESIONAL", "ADMIN"]
Instante = str   # ISO 8601 en UTC con sufijo Z (§11.1)

EJ_INICIO = "2026-11-06T13:00:00Z"


def _con_zona(v: str) -> str:
    try:
        d = datetime.fromisoformat(v)
    except ValueError:
        raise ValueError("El instante no tiene formato ISO 8601.")
    if d.tzinfo is None:
        raise ValueError("El instante debe incluir zona horaria (sufijo Z).")
    return v


InstanteIn = Annotated[str, AfterValidator(_con_zona)]


class Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------- entrada
class ReservaIn(Estricto):
    """Cuerpo de `POST /api/turnos` (§11.4). `fin`, `profesional_id` y `estado` los define el servidor."""
    servicio_id: uuid.UUID = Field(description="UUID de un servicio activo (RN-07).", examples=["<uuid de Servicio>"])
    inicio: InstanteIn = Field(description="Comienzo del turno, ISO 8601 UTC con sufijo Z (RN-04).",
                               examples=[EJ_INICIO])
    cliente_id: uuid.UUID | None = Field(default=None, description="Solo ADMIN: reserva en nombre de un cliente.")


class CancelacionIn(Estricto):
    """Cuerpo opcional de `POST /api/turnos/{id}/cancelar` (§11.5)."""
    motivo: str | None = Field(default=None, description="Obligatorio para PROFESIONAL y ADMIN; opcional para el CLIENTE.",
                               examples=["El profesional no puede asistir."])


class FranjaIn(Estricto):
    dia_semana: int = Field(ge=0, le=6, description="0 = domingo … 6 = sábado")
    hora_inicio: str = Field(examples=["09:00"])
    hora_fin: str = Field(examples=["13:00"])


class HorarioIn(Estricto):
    """Cuerpo de `POST /api/horarios` (§11.8): reemplaza el horario semanal completo del profesional."""
    profesional_id: uuid.UUID
    franjas: list[FranjaIn]


class BloqueoIn(Estricto):
    """Cuerpo de `POST /api/bloqueos` (§11.10, RN-05)."""
    profesional_id: uuid.UUID
    inicio: InstanteIn
    fin: InstanteIn
    motivo: str | None = None
    confirmar_cancelacion: bool = Field(
        default=False, description="true: cancela los turnos confirmados que choquen con el bloqueo.")


# ---------------------------------------------------------------- salida
class Turno(Estricto):
    """§11.2: exactamente los atributos de Turno en §4.1."""
    id: str
    cliente_id: str
    profesional_id: str
    servicio_id: str
    inicio: Instante
    fin: Instante
    estado: Estado
    motivo_cancelacion: str | None
    cancelado_por_id: str | None
    creado_en: Instante
    actualizado_en: Instante


class Servicio(Estricto):
    """Servicio del catálogo (§4.1)."""
    id: str
    profesional_id: str
    nombre: str
    descripcion: str | None
    duracion_min: int
    precio_referencia: float
    activo: bool


class HorarioLaboral(Estricto):
    """Franja semanal de atención de un profesional (§4.1)."""
    id: str
    profesional_id: str
    dia_semana: int
    hora_inicio: str
    hora_fin: str


class Bloqueo(Estricto):
    """Rango de la agenda sin turnos (§4.1, RN-05)."""
    id: str
    profesional_id: str
    inicio: Instante
    fin: Instante
    motivo: str | None


class BloqueoCreado(Estricto):
    """Respuesta de `POST /api/bloqueos`: el bloqueo y los turnos que se cancelaron al crearlo."""
    bloqueo: Bloqueo
    turnos_cancelados: list[Turno]


class AuditoriaEvento(Estricto):
    """Evento inmutable del registro de auditoría (§4.1, RN-08)."""
    id: str
    entidad: str
    entidad_id: str
    accion: str
    actor_id: str
    rol: Rol
    ocurrido_en: Instante
    detalle: str | None


class Slot(Estricto):
    """Horario libre para reservar (§11.9)."""
    inicio: Instante
    fin: Instante


class PorDia(Estricto):
    fecha: str
    cantidad: int


class PorServicio(Estricto):
    servicio_id: str
    cantidad: int


class Metricas(Estricto):
    """§11.13 / §5."""
    desde: Instante
    hasta: Instante
    total: int
    por_estado: dict[Estado, int]
    turnos_por_dia: list[PorDia]
    tasa_cancelacion: float
    cancelaciones_por_rol: dict[Rol, int]
    tasa_ausentismo: float
    ocupacion: float
    minutos_reservados: int
    minutos_disponibles: int
    top_servicios: list[PorServicio]


# ---------------------------------------------------------------- agente y base de conocimiento (§14)
def _no_en_blanco(v: str) -> str:
    if not v.strip():
        raise ValueError("El texto no puede estar vacío ni tener solo espacios.")
    return v


class MensajeHistorial(Estricto):
    """Un turno previo de la conversación. Es contexto, no fuente de verdad (§14.3, D-14)."""
    rol: Literal["usuario", "asistente"]
    contenido: str = Field(max_length=20_000)


class ChatIn(Estricto):
    """Cuerpo de `POST /api/chat` (§14.3)."""
    mensaje: Annotated[str, AfterValidator(_no_en_blanco)] = Field(
        min_length=1, max_length=2000, examples=["¿Hay turno de cardiología el jueves a la mañana?"])
    historial: list[MensajeHistorial] = Field(default_factory=list, max_length=20,
                                              description="Mensajes anteriores; los guarda el navegador.")


class ToolUsada(Estricto):
    """Una herramienta que ejecutó el agente en esta solicitud (INV-04). `codigo` es de la §7 si falló."""
    herramienta: str
    argumentos: dict[str, Any]
    ok: bool
    codigo: str | None
    mensaje: str | None
    resultado: Any = Field(default=None, description="Representaciones de la §11 (Turno, slots, Servicio) o fragmentos.")


class Fuente(Estricto):
    """Fragmento de la base de conocimiento que el agente recuperó (INV-06)."""
    documento: str
    fragmento_id: str
    seccion: str
    similitud: float


class ChatOut(Estricto):
    respuesta: str
    tools_usadas: list[ToolUsada]
    fuentes: list[Fuente]


class ConocimientoOut(Estricto):
    """Respuesta de `POST /api/conocimiento` (§14.4)."""
    documento: str
    fragmentos: int
    reemplazado: bool


class WebhookExternoIn(Estricto):
    """Cuerpo de `POST /api/webhooks/externo` (§15.4): un mensaje que llega desde otro canal."""
    canal: Annotated[str, AfterValidator(_no_en_blanco)] = Field(min_length=1, max_length=30, examples=["whatsapp"])
    remitente: Annotated[str, AfterValidator(_no_en_blanco)] = Field(
        min_length=1, max_length=50, examples=["+5491155550101"],
        description="Teléfono del remitente. Si coincide con un usuario activo, el agente actúa como ese usuario; "
                    "si no, como Anónimo.")
    mensaje: Annotated[str, AfterValidator(_no_en_blanco)] = Field(
        min_length=1, max_length=2000, examples=["¿Qué obras sociales atienden?"])


class WebhookAceptado(Estricto):
    """Respuesta `202` de `POST /api/webhooks/externo`: el agente sigue trabajando en segundo plano."""
    status: Literal["procesando"]


class AuditLog(Estricto):
    """Una ejecución del agente registrada en `audit_logs` (INV-09, §15.5)."""
    id: str
    timestamp: str
    origen: Literal["chat_web", "webhook_externo"]
    actor_id: str | None
    prompt: str
    herramientas: list[dict[str, Any]] = Field(description="Secuencia en orden: herramienta, argumentos, ok, codigo.")
    pasos: int = Field(description="Llamadas al modelo (0 a 5).")
    latencia_ms: int
    estado: Literal["ok", "error", "circuit_breaker"]
    codigo_error: str | None


class ErrorCuerpo(Estricto):
    codigo: str = Field(examples=["SLOT_UNAVAILABLE"])
    mensaje: str = Field(examples=["Ese horario ya fue reservado."])
    conflictos: list[Turno] | None = Field(default=None, description="Solo en el error de RN-05 (§11.10).")


class Error(Estricto):
    """§11.1: { "error": { "codigo", "mensaje" } }, con `codigo` de la §7."""
    error: ErrorCuerpo


DESCRIPCION_ERRORES = {
    401: "UNAUTHENTICATED: falta `X-Usuario-Id` o no corresponde a un usuario activo (en los webhooks entrantes, "
         "también un `X-Webhook-Token` incorrecto).",
    403: "FORBIDDEN o EMAIL_NOT_VERIFIED: el rol del actor no permite la acción.",
    404: "NOT_FOUND: el recurso no existe o el actor no tiene acceso a él.",
    409: "Conflicto con una regla de negocio (SLOT_UNAVAILABLE, CANCELLATION_WINDOW_EXPIRED, "
         "INVALID_STATE_TRANSITION, SERVICE_UNAVAILABLE).",
    422: "VALIDATION_ERROR (cuerpo o parámetros mal formados) o una regla de datos "
         "(INVALID_TIME_RANGE, INVALID_CONTACT, REASON_REQUIRED, INVALID_DOCUMENT).",
    503: "PERSISTENCE_UNAVAILABLE: no se pudo acceder a la base; no quedó ninguna escritura parcial. "
         "En el asistente: AGENT_UNAVAILABLE o KNOWLEDGE_BASE_UNAVAILABLE. En los webhooks entrantes: "
         "WEBHOOK_UNAVAILABLE.",
}


def errores(*codigos: int) -> dict[int | str, dict]:
    """Respuestas de error de una ruta, para Swagger: modelo de la §11.1 y qué códigos de la §7 agrupa cada status."""
    return {c: {"model": Error, "description": DESCRIPCION_ERRORES[c]} for c in codigos}
