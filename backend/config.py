"""Configuración del backend (spec.md §1.4, RN-01, RN-04; plan.md §3.2)."""
import os
from datetime import timedelta, timezone
from pathlib import Path

DB_PATH = Path(os.environ.get("TURNOS_DB", Path(__file__).parent / "turnos.db"))

CANCELLATION_WINDOW_HOURS = 2   # RN-01
MIN_LEAD_HOURS = 1              # RN-04: antelación mínima
HORIZON_DAYS = 60               # RN-04: horizonte máximo
GRID_MIN = 15                   # RN-04: grilla de slots

# §1.4: una única zona horaria de operación. Argentina no usa horario de verano,
# así que alcanza con un offset fijo y no hace falta el paquete tzdata en Windows.
ZONA_OPERACION = timezone(timedelta(hours=-3), "ART")

# CORS (plan.md §3.2): solo el frontend servido en :5500, sin comodín.
CORS_ORIGINS = ["http://localhost:5500", "http://127.0.0.1:5500"]
CORS_METHODS = ["GET", "POST"]
CORS_HEADERS = ["Content-Type", "X-Usuario-Id"]

# ---------------------------------------------------------------- Fase 3 (spec §14)
RAIZ = Path(__file__).resolve().parent.parent
ENV_PATH = RAIZ / ".env"                         # AGT-01: ANTHROPIC_API_KEY, fuera de Git

# Base de conocimiento (INV-06, D-11, D-12)
CHROMA_PATH = Path(os.environ.get("TURNOS_CHROMA", Path(__file__).parent / "chroma_db"))
CHROMA_COLECCION = "conocimiento"
DOCUMENTO_BASE = RAIZ / "politicas_consultorio.md"
TOP_K = 3                     # fragmentos por búsqueda
UMBRAL_SIMILITUD = 0.30       # similitud coseno mínima: solo descarta lo que no tiene relación (D-12)
FRAGMENTO_MAX = 1000          # caracteres por fragmento
DOCUMENTO_MAX = 200_000       # caracteres por documento
EXTENSIONES_DOCUMENTO = (".md", ".txt")
INDEXAR_AL_ARRANCAR = True    # carga inicial de DOCUMENTO_BASE (§14.4); los tests la apagan

# Agente (D-10)
AGENTE_MODELO = "claude-opus-5-5"
AGENTE_ESFUERZO = "medium"
AGENTE_MAX_ITERACIONES = 5    # llamadas al modelo por cada POST /api/chat
AGENTE_MAX_TOKENS = 16000
CHAT_MENSAJE_MAX = 2000
CHAT_HISTORIAL_MAX = 20

# ---------------------------------------------------------------- Fase 3, Clase 7 (spec §15)
# INV-07: la URL (WEBHOOK_NOTIFY_URL) y el token de entrada (WEBHOOK_INBOUND_TOKEN) van en el .env.
WEBHOOK_INTENTOS = 4               # 1 intento + 3 reintentos
WEBHOOK_ESPERAS = (1, 2, 4)        # segundos antes de cada reintento (backoff exponencial)
WEBHOOK_TIMEOUT = 3                # segundos, total por intento
AUDIT_LOGS_LIMITE = 20             # GET /api/audit-logs: últimas N ejecuciones del agente
