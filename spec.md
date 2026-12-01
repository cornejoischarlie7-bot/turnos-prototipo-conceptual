# spec.md — Sistema de Gestión de Turnos y Reservas de Servicios Profesionales

| Campo | Valor |
|---|---|
| Versión | 3.1.0 (Fase 3, Clase 7 — Confiabilidad, webhooks y guardrails operativos) |
| Versión anterior | 3.0.0 (agente asistente y base de conocimiento); 2.3.2 (integración con el frontend); 2.3.1 (casos de borde); 2.3.0 (matriz de tests); 2.2.0 (arquitectura en tres capas); 2.1.0 (contrato ampliado); 2.0.0 (contrato de turnos); 0.1.0 (MVP, Fase 1 — prototipo en memoria) |
| Estado | Borrador para revisión |
| Metodología | Spec-Driven Development (SDD) |
| Fecha | 2026-12-01 |

> Este documento es el **contrato del sistema**. Todo código, test y decisión de diseño debe poder trazarse a una sección de este archivo. Si el código y la spec divergen, se corrige primero la spec y luego el código.

Palabras clave normativas: **DEBE** (obligatorio), **NO DEBE** (prohibido), **PUEDE** (opcional), según RFC 2119.

### Cambios de la versión 3.1.0

| Sección | Cambio |
|---|---|
| §3 (RN-01 a RN-08, INV-01 a INV-06), §11 (contrato de turnos) | **Sin cambios** en el texto de las reglas ni en las respuestas de las rutas existentes. Reservar y cancelar ahora además notifican en segundo plano (INV-07), sin cambiar el código HTTP ni el cuerpo de la respuesta. |
| §3.0 | Se agregan a la tabla **INV-07**, **INV-08** e **INV-09** (definidas en la §15.2). |
| §4 | **Nuevas entidades de soporte `AuditLog`** (tabla `audit_logs`, INV-09) y **`WebhookEntrega`** (tabla `webhook_entregas`, INV-07, D-17). INV-03 obliga a declararlas acá antes de crearlas. |
| §7 | Nuevo código `WEBHOOK_UNAVAILABLE`. |
| §8 | Nuevos criterios 28 a 36. |
| §9 | Nuevas decisiones D-16 a D-20. |
| §10 | Trazabilidad ampliada con INV-07 a INV-09. |
| §13.4 | Sin cambios: las dos rutas nuevas (`POST /api/webhooks/externo` y `GET /api/audit-logs`) se usan desde el monitor de `prototipo-turnos.html`, así que I-2 las cubre. |
| §13.6 | Dos tests existentes cambian su resultado esperado por INV-08 (ver §13.7). |
| §13.7 | **Nuevo:** tests de confiabilidad, webhooks y auditoría del agente. |
| §14.3 | El límite de iteraciones pasa a formar parte de INV-08; se agrega la detección de llamadas repetidas. |
| §15 | **Nuevo:** módulo de Confiabilidad, Webhooks y Guardrails Operativos, con las rutas `POST /api/webhooks/externo` y `GET /api/audit-logs` y el monitor del frontend. |

#### Diferencias entre los pedidos de la Clase 7 y la spec

La Clase 7 tuvo dos pedidos: el de la spec (INV-07 a INV-09) y el de implementación. Donde el segundo precisó o cambió algo de la primera versión de esta sección, se adoptó y quedó escrito acá.

| Pedido | Resolución | Motivo |
|---|---|---|
| "Hasta 3 reintentos con espera 1 s, 2 s, 4 s" | 1 intento inicial + 3 reintentos = **4 intentos** como máximo. Las esperas de 1, 2 y 4 s van antes de cada reintento. | Es la lectura literal: tres esperas, una antes de cada reintento. |
| Reintentar "ante errores de red o códigos HTTP >= 500" | Se reintenta ante error de red, timeout o `5xx`. Cualquier otro código fuera de `2xx` (incluido `429`) corta sin reintentar. | Adoptado del pedido de implementación. La primera versión de la spec también reintentaba ante `429`. |
| "Toda reserva o cancelación exitosa" | Incluye reservas y cancelaciones hechas por la API REST, por el agente (chat o webhook externo) y los turnos que cancela un bloqueo confirmado (RN-05). | Una cancelación por bloqueo también es una cancelación exitosa. |
| Módulo `webhooks.py` | Adoptado (la primera versión lo llamaba `notificaciones.py`). | Solo cambia el nombre. |
| "Guardar el resultado final de entrega en SQLite" | Nueva entidad `WebhookEntrega` (tabla `webhook_entregas`, §15.3). Resuelve D-17. | INV-03 exige declarar en la §4 toda tabla nueva. |
| `POST /api/webhooks/externo` con `{canal, remitente, mensaje}` que responde `202 {"status": "procesando"}` y ejecuta el agente en segundo plano | Adoptado. Reemplaza a `POST /api/webhooks/agente`, que era sincrónica. El agente actúa como el usuario activo cuyo teléfono es `remitente`, o como Anónimo. | INV-09 nombra el origen `webhook_externo`. Un canal externo no espera la respuesta del agente. |
| Autenticación del webhook entrante | El pedido no la menciona. Se conserva `X-Webhook-Token` (D-18) y se agrega que un `ADMIN` (`X-Usuario-Id`) puede simular la llamada desde el monitor. | Sin autenticación, cualquiera podría hacer reservar al agente en nombre de un teléfono. El navegador no debe guardar el token. |
| `GET /api/audit-logs` con las últimas 20 ejecuciones | Adoptado, solo para `ADMIN`. Resuelve D-20. | Los mensajes de los pacientes son datos personales (RBAC-04). |
| Monitor "🛡️ Monitor de Auditoría & Webhooks" | Panel colapsable en `prototipo-turnos.html`, debajo del asistente. Consulta `GET /api/audit-logs` cada 4 s mientras está abierto. | AGT-03: las rutas nuevas se usan desde el frontend, así I-2 las cubre. |
| Tabla `audit_logs` | Se conserva el nombre en inglés pedido, aunque el resto de las tablas está en español (`auditoria_evento`). Es una entidad distinta de `AuditoriaEvento` (RN-08). | RN-08 registra cambios de turnos; INV-09 registra ejecuciones del agente. Una reserva por chat deja una fila en cada tabla. |
| "Cantidad de pasos" | Se define como la cantidad de llamadas al modelo (de 0 a 5). Las herramientas se cuentan en la secuencia. | El pedido no lo definía y el límite de INV-08 se cuenta en llamadas al modelo. |

### Cambios de la versión 3.0.0

| Sección | Cambio |
|---|---|
| §3 (RN-01 a RN-08, INV-01 a INV-03), §4, §11, §12 | **Sin cambios** en reglas, modelo de datos, contrato de turnos ni arquitectura. |
| §13 | Los escenarios existentes no cambian; solo se actualizó el nombre del servicio en un test de auditoría. **Nuevo:** §13.5, coincidencia entre la semilla y `politicas_consultorio.md` (D-13); §13.6, tests del agente y de la base de conocimiento. |
| §3.0 | Se agregan a la tabla **INV-04**, **INV-05** e **INV-06** (definidas en la §14.2). |
| §7 | Nuevos códigos `AGENT_UNAVAILABLE`, `KNOWLEDGE_BASE_UNAVAILABLE` e `INVALID_DOCUMENT`. |
| §8 | Nuevos criterios 21 a 27 (agente y base de conocimiento). |
| §9 | Nuevas decisiones abiertas D-10 a D-15. |
| §10 | Trazabilidad ampliada con INV-04 a INV-06. |
| §14 | **Nuevo:** módulo Agente Asistente (`POST /api/chat`) y Base de Conocimiento (`POST /api/conocimiento`). El pedido de la Clase 6 lo nombraba "12"; va como §14 porque la §12 (arquitectura) y la §13 (tests) ya existen y renumerarlas rompería la trazabilidad. |
| Repositorio | **Nuevo:** [politicas_consultorio.md](politicas_consultorio.md), primer documento de la base de conocimiento. A propósito, no incluye preparaciones para estudios de diagnóstico por imágenes (ver criterio 26). |

#### Diferencias entre el pedido de implementación de la Clase 6 y la spec

Cuando el pedido y la spec no coinciden, manda la spec. Las diferencias de nombre o de límites, que no afectan ninguna invariante, se resolvieron a favor del pedido y quedaron escritas acá.

| Pedido | Resolución | Motivo |
|---|---|---|
| Interfaz en `index.html` | En `prototipo-turnos.html` | `index.html` es el prototipo de la Fase 1, con datos en memoria: no puede mostrar los turnos reales que modifica el agente. AGT-03 e I-2. |
| `cancelar_turno(turno_id: int)` | `turno_id` es texto (UUID) | §4: los identificadores son UUID. |
| `reservar_turno(paciente, fecha_hora, motivo)` | `reservar_turno(servicio_id, inicio, cliente_id?)` | INV-05: el paciente es el actor de `X-Usuario-Id`, no un texto del chat. `Turno` no tiene `motivo` (§4) y la reserva necesita el servicio (§11.4). |
| 4 herramientas | 6: se agregan `listar_servicios` y `consultar_disponibilidad` | INV-04: la disponibilidad solo puede informarse con la herramienta real, y reservar necesita el `servicio_id`. |
| Respuesta `{respuesta, tools_usadas}` | Se adopta `tools_usadas` (antes `acciones`) y se conserva `fuentes` | INV-06: las fuentes muestran de qué documento sale una respuesta. |
| Límite de 5 iteraciones, `top_k = 3` | Adoptados (antes 8 pasos y K = 4) | Sin impacto en invariantes. |
| `POST /api/conocimiento` con `UploadFile` | Adoptado: `multipart/form-data` (antes JSON) | Excepción a la convención JSON de la §11.1, solo para esta ruta. |
| `./chroma_db` | `backend/chroma_db/` (`config.CHROMA_PATH`) | Una ruta relativa dependería de la carpeta desde la que se arranca el servidor. |

### Cambios de la versión 2.3.2

| Sección | Cambio |
|---|---|
| §3, §4, §11, §12 | **Sin cambios.** |
| §13.4 | **Nuevo:** tests de integración entre `prototipo-turnos.html` y el contrato del backend (ARQ-01). |

### Cambios de la versión 2.3.1

| Sección | Cambio |
|---|---|
| §3, §4, §11, §12 | **Sin cambios.** El comportamiento que prueban los escenarios nuevos ya estaba definido en la §11.4 y la §11.5. |
| §13 | Escenarios 6 a 8: textos vacíos o en blanco, cancelar un turno inexistente y cancelar dos veces. |

### Cambios de la versión 2.3.0

| Sección | Cambio |
|---|---|
| §3, §4, §11, §12 | **Sin cambios.** Reglas, modelo de datos, contrato REST y arquitectura quedan idénticos. |
| §13 | **Nuevo:** matriz de tests automatizados (5 escenarios sobre INV-01, INV-02, INV-03 y validación del cuerpo) y condiciones de ejecución TST-01 a TST-03. |

### Cambios de la versión 2.2.0

| Sección | Cambio |
|---|---|
| §3, §4, §11 | **Sin cambios.** Reglas, modelo de datos y contrato REST quedan idénticos. |
| §12 | **Nuevo:** arquitectura en tres capas (presentación, negocio, datos), qué módulos forman cada capa, en qué capa se aplica cada regla y las reglas de dependencia entre capas (ARQ-01 a ARQ-07). |

### Cambios de la versión 2.1.0

| Sección | Cambio |
|---|---|
| §3, §4 | **Sin cambios.** INV-01, INV-02 e INV-03 y el modelo de datos quedan idénticos. |
| §8 | Nuevos criterios 13 a 20 (endpoints nuevos). |
| §9 | D-08 resuelta en parte: catálogo, horarios, disponibilidad, bloqueos, servicios, cierre de turnos, auditoría y métricas pasan al contrato. Nueva decisión D-09 (cambio de horario laboral con turnos ya reservados). |
| §10 | Trazabilidad ampliada. |
| §11.1 | Las lecturas públicas (§2.2) aceptan solicitudes sin `X-Usuario-Id`. Nuevo campo opcional `conflictos` en el error de RN-05. |
| §11.6 – §11.14 | **Nuevo:** endpoints de servicios, horario laboral, disponibilidad, bloqueos, completar / ausente, auditoría y métricas. |
| §11.15 | Lo que sigue fuera del contrato (antes §11.6). |

### Cambios de la versión 2.0.0

| Sección | Cambio |
|---|---|
| §3 | Se agrega la **nomenclatura de invariantes de Fase 2**: INV-01 = RN-01 e INV-02 = RN-02. Sus textos quedan **sin cambios**. |
| §3 | Nueva regla **INV-03 — Persistencia Real**. |
| §4 | **Sin cambios.** Es la única fuente de entidades y campos para el backend y la base de datos. |
| §6 | "Consistencia" y "Durabilidad" referencian INV-03. |
| §7 | Se agregan códigos que ya usa el prototipo (`SERVICE_UNAVAILABLE`, `REASON_REQUIRED`) y los nuevos de la API (`UNAUTHENTICATED`, `VALIDATION_ERROR`, `PERSISTENCE_UNAVAILABLE`). |
| §8 | Nuevos criterios 9 a 12 (persistencia y contrato REST). |
| §9 | D-04 resuelta para Fase 2 (SQLite). Nuevas decisiones abiertas D-06 a D-08. |
| §10 | Trazabilidad ampliada. |
| §11 | **Nuevo:** contrato de endpoints REST `/api/turnos`. |

---

## 1. Alcance del MVP

### 1.1 Objetivo
Permitir que clientes reserven turnos con profesionales para servicios con duración definida, y que los profesionales/administradores gestionen su agenda sin conflictos.

### 1.2 Incluido (In scope)

| ID | Capacidad |
|---|---|
| F-01 | Registro e inicio de sesión de usuarios (email + contraseña). |
| F-02 | Catálogo público de servicios (nombre, descripción, duración, precio de referencia, profesional). |
| F-03 | Consulta de disponibilidad por servicio y fecha (slots libres calculados). |
| F-04 | Reserva de turno por parte del Cliente. |
| F-05 | Consulta de "Mis turnos" (próximos e históricos) del Cliente. |
| F-06 | Cancelación de turno propio por el Cliente (sujeta a RN-01). |
| F-07 | Gestión de servicios por el Profesional (alta, edición, baja lógica). |
| F-08 | Definición de horario laboral semanal recurrente del Profesional. |
| F-09 | Bloqueo de rangos horarios (vacaciones, almuerzo, imprevistos). |
| F-10 | Vista de agenda diaria/semanal con todos los turnos del Profesional. |
| F-11 | Cancelación de turno por el Profesional/Administrador (sin restricción de ventana, con motivo). |
| F-12 | Métricas básicas: turnos por período, tasa de cancelación, servicios más reservados, ocupación. |
| F-13 | Notificación por email de confirmación y cancelación. |

### 1.3 Excluido (Out of scope)

- Pagos en línea, señas, reembolsos y facturación.
- Reprogramación directa de turnos (el MVP resuelve con cancelar + reservar nuevo).
- Turnos recurrentes / paquetes de sesiones.
- Lista de espera.
- Múltiples sucursales o recursos físicos (salas, equipos).
- Integración con calendarios externos (Google/Outlook), recordatorios por SMS/WhatsApp.
- Login social / SSO, autenticación multifactor.
- Aplicación móvil nativa (el MVP es web responsive).
- Multi-idioma y multi-moneda (MVP: español, una moneda).
- Reseñas y calificaciones.
- Multi-tenancy (una sola organización por despliegue).

### 1.4 Supuestos

- Una única zona horaria de operación por despliegue (configurable); los instantes se almacenan en UTC.
- Un turno pertenece a **un** profesional y **un** servicio.
- Un profesional atiende un solo turno a la vez (capacidad = 1).
- El cliente final reserva con cuenta registrada (no hay reserva anónima).

---

## 2. Matriz de Roles y Permisos (RBAC)

### 2.1 Roles

| Rol | Descripción |
|---|---|
| `CLIENTE` | Usuario final que reserva servicios. |
| `PROFESIONAL` | Presta servicios; administra su propia agenda y servicios. |
| `ADMIN` | Gestiona toda la operación: todos los profesionales, servicios y usuarios. |
| Anónimo | Visitante sin sesión (solo lectura del catálogo). |

> Para el MVP, `PROFESIONAL` y `ADMIN` comparten el panel de gestión; `ADMIN` amplía el alcance a **todos** los profesionales.

### 2.2 Matriz de permisos

Leyenda: ✅ permitido · ❌ prohibido · 🔒 solo sobre recursos propios

| Recurso / Acción | Anónimo | CLIENTE | PROFESIONAL | ADMIN |
|---|:-:|:-:|:-:|:-:|
| Ver catálogo de servicios | ✅ | ✅ | ✅ | ✅ |
| Ver disponibilidad (slots libres) | ✅ | ✅ | ✅ | ✅ |
| Registrarse / iniciar sesión | ✅ | — | — | — |
| Crear turno | ❌ | ✅ (para sí) | ❌ | ✅ (en nombre de un cliente) |
| Ver turno | ❌ | 🔒 | 🔒 (de su agenda) | ✅ |
| Cancelar turno | ❌ | 🔒 (sujeto a RN-01) | 🔒 (sin ventana mínima) | ✅ (sin ventana mínima) |
| Editar datos de contacto propios | ❌ | 🔒 | 🔒 | ✅ |
| Crear/editar/desactivar servicios | ❌ | ❌ | 🔒 | ✅ |
| Definir horario laboral | ❌ | ❌ | 🔒 | ✅ |
| Bloquear / desbloquear rangos horarios | ❌ | ❌ | 🔒 | ✅ |
| Ver agenda completa | ❌ | ❌ | 🔒 | ✅ |
| Ver métricas | ❌ | ❌ | 🔒 (propias) | ✅ (globales) |
| Gestionar usuarios y roles | ❌ | ❌ | ❌ | ✅ |

### 2.3 Reglas de autorización

- **RBAC-01**: Toda operación DEBE verificar rol **y** propiedad del recurso en el backend; la UI nunca es la barrera de seguridad.
- **RBAC-02**: Un acceso a un recurso ajeno DEBE responder `404` (no `403`) para no revelar su existencia a un `CLIENTE`.
- **RBAC-03**: El rol se asigna únicamente por un `ADMIN`; el auto-registro siempre crea `CLIENTE`.
- **RBAC-04**: Un `CLIENTE` NO DEBE poder ver datos de contacto de otros clientes. El `PROFESIONAL` solo ve los datos de contacto de clientes con turnos en su agenda.

---

## 3. Reglas Invariantes del Negocio

Las siguientes reglas son **no negociables**: se validan en el backend, y la base de datos DEBE reforzarlas con restricciones cuando sea técnicamente posible. Ninguna regla puede ser omitida por la UI ni por un rol (salvo excepción explícita indicada).

### 3.0 Invariantes de la Fase 2 (nomenclatura INV)

A partir de la versión 2.0.0, las tres reglas que gobiernan el backend se identifican como **INV-xx**. INV-01 e INV-02 son **alias** de las reglas existentes: su texto es inmutable y se mantiene exactamente como en la versión 0.1.0. La numeración RN-xx no cambia, para no romper la trazabilidad con el prototipo, la guía de uso y las historias de usuario.

| Invariante | Regla | Estado en v2.0.0 |
|---|---|---|
| **INV-01** | RN-01 — Ventana mínima de cancelación (≥ 2 h) | Inmutable, sin cambios |
| **INV-02** | RN-02 — Prohibición de doble reserva y solapamiento | Inmutable, sin cambios |
| **INV-03** | Persistencia Real (ver al final de esta sección) | **Nueva** |
| **INV-04** | Fidelidad de Herramientas del agente (§14.2) | **Nueva en v3.0.0** |
| **INV-05** | Respeto de Invariantes Core por el agente (§14.2) | **Nueva en v3.0.0** |
| **INV-06** | Grounding Documental y Abstención (§14.2) | **Nueva en v3.0.0** |
| **INV-07** | Desacoplamiento y Resiliencia de Webhooks (§15.2) | **Nueva en v3.1.0** |
| **INV-08** | Guardrail Anti-Bucle y Circuit Breaker del agente (§15.2) | **Nueva en v3.1.0** |
| **INV-09** | Trazabilidad y Auditoría Persistente del agente (§15.2) | **Nueva en v3.1.0** |

INV-04 a INV-06 gobiernan al agente asistente de la Fase 3. No modifican ni relajan INV-01 a INV-03: el agente es un cliente más del núcleo de negocio. INV-07 a INV-09 agregan confiabilidad operativa y tampoco relajan ninguna regla anterior: una notificación nunca condiciona una transacción (INV-03) y el corte del agente nunca ejecuta una herramienta pendiente (INV-04).

### RN-01 — Ventana mínima de cancelación

- Un `CLIENTE` NO DEBE cancelar un turno si faltan **menos de 2 horas** para su `inicio`.
- Valor configurable (`CANCELLATION_WINDOW_HOURS`, default `2`); el cálculo usa `inicio - ahora(UTC)`.
- Un turno ya iniciado, finalizado o cancelado NO DEBE ser cancelable.
- **Excepción**: `PROFESIONAL`/`ADMIN` PUEDEN cancelar fuera de ventana, con motivo obligatorio, y el cliente DEBE ser notificado.
- Respuesta ante violación: error `CANCELLATION_WINDOW_EXPIRED` (HTTP 409).

### RN-02 — Prohibición de doble reserva y solapamiento

- Para un mismo profesional, dos turnos en estado activo (`CONFIRMADO`) NO DEBEN solaparse en el tiempo.
- Se define el solapamiento sobre intervalos semiabiertos `[inicio, fin)`: dos turnos A y B se solapan si `A.inicio < B.fin` **y** `B.inicio < A.fin`. Turnos contiguos (`A.fin == B.inicio`) son válidos.
- Un turno NO DEBE solaparse con un bloqueo horario (RN-05) ni quedar fuera del horario laboral del profesional.
- Un mismo cliente NO DEBE tener dos turnos activos solapados (aunque sean con distintos profesionales).
- **Garantía ante concurrencia**: la verificación DEBE ser atómica. Se exige restricción a nivel de base de datos (p. ej. `EXCLUDE USING gist` sobre rango temporal por profesional en PostgreSQL, o transacción con bloqueo + índice único equivalente). Una validación solo en la aplicación NO es suficiente.
- Los turnos `CANCELADO` NO participan del control de solapamiento (el slot se libera).
- Respuesta ante violación: error `SLOT_UNAVAILABLE` (HTTP 409).

### RN-03 — Validación obligatoria de datos de contacto

- Para crear un turno, el `CLIENTE` DEBE tener un perfil con: **nombre completo** (2–100 caracteres), **email válido** (RFC 5322 simplificado, único por usuario) y **teléfono** válido en formato E.164 o equivalente local normalizado.
- El email DEBE estar **verificado** (enlace de confirmación) antes de la primera reserva.
- La reserva NO DEBE persistirse si algún dato de contacto falta o es inválido (error `INVALID_CONTACT`, HTTP 422).
- Los datos se normalizan (trim, minúsculas en email, teléfono a E.164) antes de validar y guardar.

### RN-04 — Integridad temporal del turno

- `inicio` DEBE ser estrictamente futuro respecto a `ahora` al momento de crear el turno, con una **antelación mínima** configurable (default: 1 hora).
- `fin = inicio + duración del servicio`; el cliente NO DEBE enviar `fin` (se calcula en servidor).
- El `inicio` DEBE estar alineado a la grilla de slots del profesional (default: 15 min).
- Existe un **horizonte máximo de reserva** (default: 60 días).
- Todos los instantes se almacenan en UTC y se muestran en la zona horaria de operación.

### RN-05 — Bloqueos horarios

- Un bloqueo es un rango `[inicio, fin)` del profesional en el que no se pueden crear turnos.
- Crear un bloqueo sobre un rango con turnos activos DEBE ser rechazado con listado de conflictos, **salvo** que el profesional confirme cancelarlos (lo cual aplica la excepción de RN-01 y notifica a los clientes).

### RN-06 — Ciclo de vida del turno

Estados: `CONFIRMADO` → `CANCELADO` | `COMPLETADO` | `AUSENTE`.

| Transición | Quién | Condición |
|---|---|---|
| (nuevo) → `CONFIRMADO` | Cliente / Admin | Cumple RN-02, RN-03, RN-04 |
| `CONFIRMADO` → `CANCELADO` | Cliente | Cumple RN-01 |
| `CONFIRMADO` → `CANCELADO` | Profesional / Admin | Motivo obligatorio |
| `CONFIRMADO` → `COMPLETADO` | Profesional / Admin | `ahora ≥ inicio` |
| `CONFIRMADO` → `AUSENTE` | Profesional / Admin | `ahora ≥ fin` |

- Los estados `CANCELADO`, `COMPLETADO` y `AUSENTE` son **terminales**; ninguna transición sale de ellos.
- Un turno NO DEBE eliminarse físicamente; el historial es inmutable (solo cambia de estado).

### RN-07 — Integridad de catálogo

- Un servicio con turnos futuros activos NO DEBE eliminarse; solo desactivarse (baja lógica), lo cual impide nuevas reservas sin afectar las existentes.
- La duración de un servicio DEBE ser múltiplo de la grilla de slots y estar entre 15 min y 8 h.
- Modificar la duración de un servicio NO altera turnos ya confirmados.

### RN-08 — Trazabilidad

- Toda creación, cancelación y cambio de estado DEBE registrar: actor, rol, instante UTC y motivo (si aplica) en un log de auditoría inmutable.

### INV-03 — Persistencia Real

- Los turnos DEBEN persistirse en una **base de datos relacional**. El estado en memoria del navegador (o de cualquier cliente) NO DEBE ser la fuente de verdad de un turno.
- Toda escritura que crea o cambia un turno DEBE ser **atómica**: en una única transacción se ejecutan la verificación de reglas (RN-02, RN-03, RN-04, RN-06), la escritura del `Turno` y el registro del `AuditoriaEvento` (RN-08). O se confirma todo, o no se persiste nada.
- El backend NO DEBE responder con éxito (`2xx`) antes de que la transacción esté confirmada (*commit*) en almacenamiento durable.
- Los turnos confirmados DEBEN **sobrevivir al reinicio** del backend, del servidor del frontend y del navegador: tras reiniciar, `GET /api/turnos` DEBE devolver el mismo conjunto de turnos con los mismos estados.
- La verificación de solapamiento (RN-02) y la inserción DEBEN ocurrir dentro de la misma transacción con bloqueo de escritura, de modo que dos solicitudes concurrentes no puedan confirmar el mismo slot.
- La persistencia DEBE respetar el modelo de la §4: no se agregan entidades ni campos fuera de ella sin modificar antes esta spec.
- Respuesta ante falla de persistencia: error `PERSISTENCE_UNAVAILABLE` (HTTP 503), sin escrituras parciales.

---

## 4. Modelo de Datos Conceptual

### 4.1 Entidades principales

#### Usuario
| Atributo | Tipo | Restricciones |
|---|---|---|
| `id` | UUID | PK |
| `email` | texto | Único, obligatorio, normalizado |
| `email_verificado` | booleano | Default `false` |
| `password_hash` | texto | Obligatorio (nunca en claro) |
| `nombre_completo` | texto | Obligatorio, 2–100 |
| `telefono` | texto | Obligatorio, E.164 |
| `rol` | enum | `CLIENTE` \| `PROFESIONAL` \| `ADMIN` |
| `activo` | booleano | Default `true` |
| `creado_en` | timestamp UTC | |

#### Servicio
| Atributo | Tipo | Restricciones |
|---|---|---|
| `id` | UUID | PK |
| `profesional_id` | UUID | FK → Usuario (rol `PROFESIONAL`) |
| `nombre` | texto | Obligatorio |
| `descripcion` | texto | Opcional |
| `duracion_min` | entero | 15–480, múltiplo de la grilla |
| `precio_referencia` | decimal | ≥ 0, informativo |
| `activo` | booleano | Baja lógica (RN-07) |

#### Turno
| Atributo | Tipo | Restricciones |
|---|---|---|
| `id` | UUID | PK |
| `cliente_id` | UUID | FK → Usuario (rol `CLIENTE`) |
| `profesional_id` | UUID | FK → Usuario (rol `PROFESIONAL`) |
| `servicio_id` | UUID | FK → Servicio |
| `inicio` | timestamp UTC | Futuro al crear (RN-04) |
| `fin` | timestamp UTC | Calculado: `inicio + duración` |
| `estado` | enum | Ver RN-06 |
| `motivo_cancelacion` | texto | Obligatorio si lo cancela Profesional/Admin |
| `cancelado_por_id` | UUID | FK → Usuario, nullable |
| `creado_en` / `actualizado_en` | timestamp UTC | |

*Restricción clave*: exclusión de rangos `[inicio, fin)` por `profesional_id` cuando `estado = CONFIRMADO` (RN-02).

#### Entidades de soporte

| Entidad | Atributos clave | Propósito |
|---|---|---|
| **HorarioLaboral** | `id`, `profesional_id`, `dia_semana` (0–6), `hora_inicio`, `hora_fin` | Disponibilidad semanal recurrente (F-08). |
| **Bloqueo** | `id`, `profesional_id`, `inicio`, `fin`, `motivo` | Rangos no reservables (F-09, RN-05). |
| **AuditoriaEvento** | `id`, `entidad`, `entidad_id`, `accion`, `actor_id`, `rol`, `ocurrido_en`, `detalle` | Trazabilidad inmutable (RN-08). |
| **AuditLog** (tabla `audit_logs`, v3.1.0) | `id`, `timestamp`, `origen`, `actor_id`, `prompt`, `herramientas`, `pasos`, `latencia_ms`, `estado`, `codigo_error` | Registro inmutable de cada ejecución del agente (INV-09). Detalle de columnas en la §15.5. |
| **WebhookEntrega** (tabla `webhook_entregas`, v3.1.0) | `id` (= `evento_id`), `evento`, `turno_id`, `origen`, `estado`, `intentos`, `ultimo_status`, `ultimo_error`, `registrado_en` | Resultado final, inmutable, de cada notificación saliente (INV-07, D-17). Detalle en la §15.3. |

### 4.2 Relaciones y cardinalidad

```
Usuario (PROFESIONAL) 1 ──── N Servicio
Usuario (PROFESIONAL) 1 ──── N HorarioLaboral
Usuario (PROFESIONAL) 1 ──── N Bloqueo
Usuario (PROFESIONAL) 1 ──── N Turno      (como profesional atendiendo)
Usuario (CLIENTE)     1 ──── N Turno      (como cliente reservando)
Servicio              1 ──── N Turno
Usuario               1 ──── N AuditoriaEvento (actor)
Usuario               1 ──── N AuditLog        (actor, opcional: el Anónimo no tiene usuario)
Turno                 1 ──── N WebhookEntrega  (un aviso por cada reserva o cancelación)
```

```mermaid
erDiagram
    USUARIO ||--o{ SERVICIO : "ofrece (profesional)"
    USUARIO ||--o{ HORARIO_LABORAL : "define (profesional)"
    USUARIO ||--o{ BLOQUEO : "crea (profesional)"
    USUARIO ||--o{ TURNO : "reserva (cliente)"
    USUARIO ||--o{ TURNO : "atiende (profesional)"
    SERVICIO ||--o{ TURNO : "es reservado en"
    USUARIO ||--o{ AUDITORIA_EVENTO : "origina"
    USUARIO |o--o{ AUDIT_LOG : "conversa (opcional)"
    TURNO ||--o{ WEBHOOK_ENTREGA : "se notifica en"

    USUARIO {
        uuid id PK
        string email UK
        bool email_verificado
        string nombre_completo
        string telefono
        enum rol
        bool activo
    }
    SERVICIO {
        uuid id PK
        uuid profesional_id FK
        string nombre
        int duracion_min
        decimal precio_referencia
        bool activo
    }
    TURNO {
        uuid id PK
        uuid cliente_id FK
        uuid profesional_id FK
        uuid servicio_id FK
        timestamp inicio
        timestamp fin
        enum estado
        string motivo_cancelacion
    }
    HORARIO_LABORAL {
        uuid id PK
        uuid profesional_id FK
        int dia_semana
        time hora_inicio
        time hora_fin
    }
    BLOQUEO {
        uuid id PK
        uuid profesional_id FK
        timestamp inicio
        timestamp fin
        string motivo
    }
    AUDITORIA_EVENTO {
        uuid id PK
        string entidad
        uuid entidad_id
        string accion
        uuid actor_id FK
        timestamp ocurrido_en
    }
    AUDIT_LOG {
        uuid id PK
        timestamp timestamp
        enum origen
        uuid actor_id FK
        string prompt
        json herramientas
        int pasos
        int latencia_ms
        enum estado
        string codigo_error
    }
    WEBHOOK_ENTREGA {
        uuid id PK
        string evento
        uuid turno_id FK
        enum origen
        enum estado
        int intentos
        int ultimo_status
    }
```

### 4.3 Invariantes de integridad referencial

- `Turno.profesional_id` DEBE coincidir con `Servicio.profesional_id` del `servicio_id` asociado.
- `Turno.cliente_id` y `Turno.profesional_id` DEBEN ser usuarios distintos.
- Ninguna FK usa borrado en cascada sobre `Turno`; el historial se preserva (RN-06, RN-07).

---

## 5. Métricas del MVP (F-12)

| Métrica | Definición |
|---|---|
| Turnos por período | Conteo de turnos `CONFIRMADO`/`COMPLETADO` agrupados por día/semana/mes. |
| Tasa de cancelación | `CANCELADO / total creados` en el período, con desglose por quién canceló. |
| Tasa de ausentismo | `AUSENTE / (COMPLETADO + AUSENTE)`. |
| Ocupación | Minutos reservados / minutos disponibles (horario laboral − bloqueos). |
| Top servicios | Ranking de servicios por cantidad de turnos. |

Alcance: el `PROFESIONAL` ve solo las suyas; el `ADMIN` ve las globales y por profesional.

---

## 6. Requisitos No Funcionales (mínimos del MVP)

- **Seguridad**: contraseñas con hash adaptativo (argon2/bcrypt), HTTPS obligatorio, sesiones con expiración, protección CSRF/XSS, rate limiting en login y reserva.
- **Consistencia**: la creación de turno es transaccional y atómica (RN-02, INV-03).
- **Durabilidad**: ningún turno confirmado se pierde por reinicio del sistema (INV-03).
- **Rendimiento**: consulta de disponibilidad < 500 ms p95 con hasta 50 profesionales.
- **Privacidad**: datos de contacto accesibles solo según RBAC-04; cumplimiento de la normativa local de protección de datos personales.
- **Disponibilidad**: objetivo 99,5 % mensual (sin HA en MVP).
- **Accesibilidad**: WCAG 2.1 AA en flujos de reserva.

---

## 7. Catálogo de Errores de Dominio

| Código | HTTP | Origen |
|---|---|---|
| `SLOT_UNAVAILABLE` | 409 | RN-02, RN-05 |
| `CANCELLATION_WINDOW_EXPIRED` | 409 | RN-01 |
| `INVALID_CONTACT` | 422 | RN-03 |
| `EMAIL_NOT_VERIFIED` | 403 | RN-03 |
| `INVALID_TIME_RANGE` | 422 | RN-04 |
| `INVALID_STATE_TRANSITION` | 409 | RN-06 |
| `SERVICE_HAS_ACTIVE_BOOKINGS` | 409 | RN-07 |
| `FORBIDDEN` / `NOT_FOUND` | 403 / 404 | RBAC-01, RBAC-02 |
| `SERVICE_UNAVAILABLE` | 409 | RN-07 (servicio desactivado; código ya usado por el prototipo) |
| `REASON_REQUIRED` | 422 | RN-01 excepción, RN-06 (motivo obligatorio; código ya usado por el prototipo) |
| `UNAUTHENTICATED` | 401 | §11.1 (solicitud sin actor identificado) |
| `VALIDATION_ERROR` | 422 | §11 (cuerpo o parámetros mal formados) |
| `PERSISTENCE_UNAVAILABLE` | 503 | INV-03 |
| `AGENT_UNAVAILABLE` | 503 | §14.3 (el modelo de lenguaje no responde o falta su configuración) |
| `KNOWLEDGE_BASE_UNAVAILABLE` | 503 | §14.4, INV-06 (ChromaDB no responde) |
| `INVALID_DOCUMENT` | 422 | §14.4 (documento vacío, demasiado grande o sin texto utilizable) |
| `WEBHOOK_UNAVAILABLE` | 503 | §15.4 (la ruta de webhook entrante no tiene token configurado en el `.env`) |

---

## 8. Criterios de Aceptación (muestra Given/When/Then)

1. **Doble reserva**: *Dado* un turno `CONFIRMADO` de 10:00–10:30 con el profesional P, *cuando* otro cliente reserva 10:15–10:45 con P, *entonces* el sistema responde `SLOT_UNAVAILABLE` y no persiste nada.
2. **Concurrencia**: *Dado* dos solicitudes simultáneas por el mismo slot, *entonces* exactamente una se confirma y la otra recibe `SLOT_UNAVAILABLE`.
3. **Contigüidad**: *Dado* un turno 10:00–10:30, *cuando* se reserva 10:30–11:00, *entonces* se confirma.
4. **Cancelación en ventana**: *Dado* un turno que inicia en 3 h, *cuando* el cliente cancela, *entonces* pasa a `CANCELADO` y el slot queda libre.
5. **Cancelación fuera de ventana**: *Dado* un turno que inicia en 1 h 59 min, *cuando* el cliente cancela, *entonces* `CANCELLATION_WINDOW_EXPIRED`.
6. **Contacto inválido**: *Dado* un cliente sin teléfono válido, *cuando* intenta reservar, *entonces* `INVALID_CONTACT`.
7. **Aislamiento**: *Dado* el turno T del cliente A, *cuando* el cliente B consulta T, *entonces* recibe `404`.
8. **Bloqueo con conflicto**: *Dado* un turno confirmado dentro de un rango, *cuando* el profesional intenta bloquearlo sin confirmar, *entonces* el sistema lista los conflictos y no crea el bloqueo.
9. **Persistencia ante reinicio (INV-03)**: *Dado* un turno creado con `POST /api/turnos` que respondió `201`, *cuando* se detiene y se vuelve a iniciar el backend, *entonces* `GET /api/turnos` lo devuelve con el mismo `id` y `estado`.
10. **Atomicidad (INV-03)**: *Dado* que la escritura del `AuditoriaEvento` falla dentro de una reserva, *entonces* el `Turno` tampoco se persiste y la respuesta es un error.
11. **Cancelación vía API (INV-01)**: *Dado* un turno del cliente que inicia en 1 h 59 min, *cuando* el cliente llama a `POST /api/turnos/{id}/cancelar`, *entonces* recibe `409 CANCELLATION_WINDOW_EXPIRED` y el turno sigue `CONFIRMADO` en la base.
12. **Solapamiento vía API (INV-02)**: *Dado* un turno `CONFIRMADO` 10:00–10:30 con P, *cuando* dos `POST /api/turnos` simultáneos piden 10:15 con P, *entonces* ambos reciben `409 SLOT_UNAVAILABLE`; y si el slot está libre, exactamente uno responde `201`.
13. **Disponibilidad real (F-03)**: *Dado* un turno `CONFIRMADO` del cliente A 10:00–10:30 con P, *cuando* el cliente B consulta `GET /api/disponibilidad` de ese día, *entonces* 10:00 no figura, 10:30 sí, y la respuesta no identifica a A.
14. **Servicio desactivado (RN-07)**: *Dado* un servicio con turnos futuros, *cuando* el profesional lo desactiva, *entonces* responde `200`, los turnos siguen `CONFIRMADO` y una reserva nueva recibe `409 SERVICE_UNAVAILABLE`.
15. **Bloqueo con conflicto vía API (RN-05)**: *Dado* un turno confirmado dentro del rango, *cuando* se pide `POST /api/bloqueos` sin confirmar, *entonces* `409 SLOT_UNAVAILABLE` con `conflictos` y no se crea nada; *cuando* se confirma con motivo, *entonces* `201`, el turno queda `CANCELADO` y el bloqueo existe, en una sola transacción.
16. **Bloqueo y reserva**: *Dado* un bloqueo, *cuando* se reserva dentro del rango, *entonces* `409 SLOT_UNAVAILABLE`; *cuando* se elimina el bloqueo, *entonces* la reserva se confirma.
17. **Cierre del turno (RN-06)**: *Dado* un turno que todavía no empezó, *cuando* el profesional lo completa, *entonces* `409 INVALID_STATE_TRANSITION`; desde su `inicio`, `completar` responde `200`; `ausente` exige `ahora ≥ fin`; un cliente recibe `403`.
18. **Horario laboral (F-08, D-09)**: *Dado* un turno confirmado un lunes, *cuando* el profesional deja de trabajar los lunes, *entonces* el turno sigue `CONFIRMADO` y ese lunes ya no ofrece disponibilidad.
19. **Auditoría (RN-08)**: *Dado* una reserva y una cancelación, *cuando* el `ADMIN` consulta `GET /api/auditoria`, *entonces* ve `TURNO_CREADO` y `TURNO_CANCELADO` con actor y rol; un `CLIENTE` recibe `403`.
20. **Métricas (F-12)**: *Dado* un período con turnos completados, ausentes y cancelados, *cuando* se consulta `GET /api/metricas`, *entonces* los conteos y tasas coinciden con la §5 y un `PROFESIONAL` solo ve las suyas.
21. **Reserva por el agente (INV-04)**: *Dado* un cliente con contacto válido, *cuando* le pide al agente un turno libre, *entonces* la respuesta incluye en `tools_usadas` una ejecución exitosa de `reservar_turno` con el `turno_id`, y ese turno existe `CONFIRMADO` en `turnos.db`. Si `tools_usadas` no tiene esa ejecución exitosa, la `respuesta` no afirma que el turno quedó reservado.
22. **Disponibilidad por el agente (INV-04)**: *Dado* una pregunta por horarios libres, *entonces* `tools_usadas` incluye `consultar_disponibilidad` y todo horario que menciona la `respuesta` figura en su resultado.
23. **Solapamiento por el agente (INV-05)**: *Dado* un horario ya ocupado, *cuando* el cliente le pide al agente reservarlo, *entonces* `POST /api/chat` responde `200`, `tools_usadas` registra `SLOT_UNAVAILABLE`, la `respuesta` lo explica en lenguaje claro y no se crea ningún turno.
24. **Cancelación tardía por el agente (INV-05)**: *Dado* un turno del cliente que empieza en menos de 2 h, *cuando* le pide al agente cancelarlo, *entonces* `tools_usadas` registra `CANCELLATION_WINDOW_EXPIRED`, la `respuesta` explica la regla de las 2 horas y el turno sigue `CONFIRMADO`.
25. **Consulta documental (INV-06)**: *Dado* `politicas_consultorio.md` cargado, *cuando* se pregunta si el centro atiende a afiliados de Galeno, *entonces* la `respuesta` lo confirma y `fuentes` incluye al menos un fragmento de ese documento.
26. **Abstención y carga en vivo (INV-06)**: *Dado* que ningún documento cargado trata la preparación para una ecografía, *cuando* se pregunta cómo prepararse, *entonces* el agente se abstiene explícitamente y `fuentes` no respalda ninguna preparación. *Cuando* un `ADMIN` carga con `POST /api/conocimiento` un documento con esa preparación y se repite la pregunta, *entonces* la `respuesta` la informa citando el documento nuevo, sin reiniciar el backend.
27. **Permisos de la base de conocimiento (§14.4)**: *Dado* un `CLIENTE` o `PROFESIONAL`, *cuando* llama a `POST /api/conocimiento`, *entonces* `403 FORBIDDEN` y la colección no cambia; sin actor, `401 UNAUTHENTICATED`.
28. **Webhook caído no revierte (INV-07)**: *Dado* `WEBHOOK_NOTIFY_URL` apuntando a un servicio que siempre falla o demora más de 3 s, *cuando* un cliente reserva con `POST /api/turnos`, *entonces* la respuesta es `201` sin esperar a la notificación, el turno queda `CONFIRMADO` en `turnos.db` y se hacen exactamente 4 intentos, separados por esperas de 1, 2 y 4 s, cada uno con timeout de 3 s.
29. **Reintento exitoso (INV-07)**: *Dado* un receptor que falla con `503` la primera vez y responde `200` la segunda, *cuando* se cancela un turno, *entonces* hay exactamente 2 intentos con el mismo `evento_id`, separados por 1 s, y `webhook_entregas` registra `entregado`. Un receptor que responde un `4xx` recibe un solo intento y queda `rechazado`.
30. **Sin URL configurada (INV-07)**: *Dado* `WEBHOOK_NOTIFY_URL` vacía, *cuando* se reserva o se cancela, *entonces* la operación responde igual que en la v3.0.0 y no se hace ningún intento de envío.
31. **Notificación desde el agente y desde un bloqueo (INV-07)**: *Dado* una reserva exitosa hecha con `reservar_turno` y un bloqueo confirmado que cancela 2 turnos, *entonces* se envían 1 evento `turno.reservado` (`origen = chat_web`) y 2 eventos `turno.cancelado` (`origen = api_rest`). Un `reservar_turno` que devolvió `SLOT_UNAVAILABLE` no envía nada.
32. **Llamada repetida (INV-08)**: *Dado* un modelo que pide `consultar_disponibilidad` con los mismos argumentos dos veces seguidas, *entonces* la herramienta se ejecuta una sola vez, el modelo no recibe ninguna llamada más después de la repetición, la `respuesta` es el mensaje de corte seguro (§15.2) y `audit_logs` registra `estado = circuit_breaker`.
33. **Límite de iteraciones (INV-08)**: *Dado* un modelo que pide herramientas distintas en cada vuelta, *entonces* se hacen como máximo 5 llamadas al modelo, la quinta sin herramientas, y si igual pide una, no se ejecuta y `audit_logs` registra `estado = circuit_breaker`.
34. **Auditoría del chat (INV-09)**: *Dado* un `POST /api/chat` que reserva un turno, *entonces* `audit_logs` tiene exactamente una fila nueva con `origen = chat_web`, el `actor_id` del encabezado, el `prompt` recibido, la secuencia `[listar_servicios, consultar_disponibilidad, reservar_turno]` en orden, `pasos` igual a las llamadas al modelo, `latencia_ms ≥ 0` y `estado = ok`.
35. **Auditoría del webhook externo (INV-09)**: *Dado* un `POST /api/webhooks/externo` con el token correcto y el teléfono de un cliente como `remitente`, *entonces* responde `202 {"status": "procesando"}` y, en segundo plano, se registra una fila con `origen = webhook_externo` y el `actor_id` de ese cliente. Con un token incorrecto: `401 UNAUTHENTICATED`, el agente no se ejecuta y no se registra ninguna fila. `GET /api/audit-logs` devuelve al `ADMIN` las últimas 20 filas, de la más nueva a la más vieja; otro rol recibe `403`.
36. **Auditoría del error (INV-09)**: *Dado* que el modelo no responde, *cuando* se llama a `POST /api/chat`, *entonces* la respuesta es `503 AGENT_UNAVAILABLE` y `audit_logs` registra `estado = error` con `codigo_error = AGENT_UNAVAILABLE`. Un `UPDATE` o `DELETE` sobre `audit_logs` es rechazado por la base.

---

## 9. Decisiones Abiertas (a resolver antes de implementar)

| # | Pregunta | Propuesta por defecto |
|---|---|---|
| D-01 | ¿Un cliente puede tener límite de turnos activos simultáneos? | Sin límite en MVP |
| D-02 | ¿Los Profesionales pueden ser dados de alta por auto-registro? | No, solo vía `ADMIN` |
| D-03 | ¿Política de cancelaciones reiteradas / penalización? | Fuera del MVP |
| D-04 | Stack tecnológico y motor de BD (requiere soporte de exclusión de rangos) | **Resuelta para Fase 2:** Python + FastAPI y SQLite (`turnos.db`). SQLite no tiene `EXCLUDE`, así que RN-02 se cumple con la alternativa ya prevista en RN-02: transacción con bloqueo de escritura más restricción en la base (triggers). PostgreSQL queda como opción para producción. |
| D-05 | ¿Confirmación automática o aprobación manual del profesional? | Automática |
| D-06 | ¿Cómo se autentica el actor en la API? | Fase 2: encabezado `X-Usuario-Id` (simula el selector de rol del prototipo). El login real (F-01) se especifica en una versión posterior. |
| D-07 | ¿Dónde se registran los emails de F-13? | La §4 no tiene entidad de emails. En Fase 2 el backend no persiste emails; agregar una entidad requiere modificar antes la §4. |
| D-08 | ¿Qué endpoints exponen catálogo, disponibilidad, bloqueos, horarios y métricas? | **Resuelta en v2.1.0** (§11.6 – §11.13). Sigue pendiente la lectura de usuarios: el frontend conserva la lista local de usuarios, alineada con la semilla. |
| D-09 | ¿Qué pasa con los turnos ya confirmados si cambia el horario laboral? | Se conservan sin cambios (igual que RN-07 con la duración). El nuevo horario solo rige para reservas nuevas. |
| D-10 | ¿Qué proveedor y modelo de lenguaje usa el agente, y con qué variable de entorno se configura? | **Resuelta en v3.0.0:** Anthropic, con el SDK oficial `anthropic` para Python y el modelo `claude-opus-5-5`. La clave se lee de la variable `ANTHROPIC_API_KEY`, cargada desde el `.env` de la raíz (excluido de Git, AGT-01). El bucle del agente corre dentro del backend (Messages API con herramientas propias), porque las herramientas tienen que ejecutar `service.py` sobre `turnos.db` (INV-05). Los detalles (esfuerzo, límites, reintentos) van en `plan.md`. |
| D-11 | ¿Qué modelo de embeddings usa ChromaDB? | **Resuelta en v3.0.0:** el modelo local por defecto de ChromaDB (`all-MiniLM-L6-v2`, ONNX, 384 dimensiones). Se descarga una vez (~80 MB) y después funciona sin red. Está entrenado en inglés: en español ordena bien las preguntas directas, pero separa poco la respuesta del ruido. Un modelo multilingüe mejoraría la búsqueda; cambiarlo obliga a reindexar todos los documentos y a recalibrar D-12. |
| D-12 | ¿Qué valores tienen K y el umbral de similitud de INV-06? | **Resuelta en v3.0.0:** `K = 3` y umbral `0,30` de similitud coseno (`config.TOP_K`, `config.UMBRAL_SIMILITUD`). Medido sobre `politicas_consultorio.md` con D-11: las respuestas correctas dan entre 0,50 y 0,65, pero el ruido llega a 0,48 y una respuesta válida ("¿Aceptan IOMA?" → "si no figura, es particular") quedó en 0,39. Por eso el umbral solo descarta lo que no tiene relación, y la abstención la decide el modelo con los 3 fragmentos (INV-06). El umbral se calibra para cada modelo de embeddings: los tests usan 0,05 con su embedder simulado. |
| D-13 | El catálogo de la semilla (consulta general, terapia, nutrición) no coincide con las especialidades de `politicas_consultorio.md` (Clínica Médica, Cardiología, Dermatología). ¿Cuál se ajusta? | **Resuelta en v3.0.0:** se ajustó la semilla. Dra. Ana Martínez = Clínica Médica (`s1`, `s2`), Dr. Bruno Salas = Cardiología (`s3`, `s4`), Dra. Carla Ibáñez = Dermatología (`s5`, `s6`). Cambian solo nombres y descripciones (la descripción empieza con la especialidad, porque la §4 no tiene ese campo) y el título de la profesional `p3`. Claves, profesionales, duraciones, precios y horarios no cambian. La coincidencia se verifica en la §13.5. `index.html` (Fase 1) conserva su catálogo propio. |
| D-14 | ¿Dónde vive el historial de la conversación? | En el cliente: cada `POST /api/chat` envía los mensajes anteriores. El backend no guarda estado entre solicitudes (§12.1). Persistirlo requiere una entidad nueva en la §4. |
| D-15 | ¿Se audita la carga de documentos (RN-08)? | No en v3.0.0: RN-08 cubre turnos, servicios, horarios y bloqueos. Auditarla requiere ampliar la §4. |
| D-16 | ¿Qué garantía de entrega tienen las notificaciones de INV-07? | **Al menos un intento y como máximo cuatro, sin cola persistente.** Si el backend se detiene con una notificación pendiente, esa notificación se pierde: el turno no se ve afectado. Un receptor puede recibir el mismo evento dos veces (por ejemplo, si respondió tarde), y lo deduplica con `evento_id`. Una cola persistente (patrón *outbox*) requiere ampliar la §4. |
| D-17 | ¿Se guardan los resultados de los webhooks? | **Resuelta en v3.1.0:** cada intento se escribe en la consola del servidor, y el resultado final (`entregado`, `rechazado` o `fallido`) en la tabla `webhook_entregas` (§15.3), con su propia conexión y transacción. Si esa escritura falla, solo se informa en consola: el turno no se ve afectado. No hay ruta para leerla todavía. |
| D-18 | ¿Cómo se autentica el sistema externo que llama a `POST /api/webhooks/externo`? | Con el encabezado `X-Webhook-Token`, que DEBE coincidir con `WEBHOOK_INBOUND_TOKEN` del `.env` (comparación en tiempo constante). El sistema externo responde por la identidad del `remitente`: el agente actúa como el usuario activo con ese teléfono. Desde el monitor, un `ADMIN` puede simular la llamada con `X-Usuario-Id` en lugar del token. Una firma HMAC por solicitud queda para una versión posterior. |
| D-19 | ¿Las notificaciones salientes se firman? | No en v3.1.0. El cuerpo no lleva datos de contacto (§15.3), así que un receptor falso no obtiene datos personales. La firma queda para la misma versión que D-18. |
| D-20 | ¿Quién puede leer `audit_logs`? | **Resuelta en v3.1.0:** solo el `ADMIN`, con `GET /api/audit-logs` (las últimas 20 ejecuciones), que usa el monitor de `prototipo-turnos.html`. `CLIENTE` y `PROFESIONAL`: `403`. |

---

## 10. Trazabilidad (Spec → Código → Test)

| Spec | Código (a completar) | Test (a completar) |
|---|---|---|
| RN-01 | — | Criterios 4, 5 |
| RN-02 | — | Criterios 1, 2, 3 |
| RN-03 | — | Criterio 6 |
| RBAC-02 | — | Criterio 7 |
| RN-05 | — | Criterio 8 |
| INV-01 (RN-01) | `POST /api/turnos/{id}/cancelar` | Criterios 4, 5, 11 |
| INV-02 (RN-02) | `POST /api/turnos` + restricción en la base | Criterios 1, 2, 3, 12 |
| INV-03 | Capa de persistencia (`turnos.db`) | Criterios 9, 10 |
| F-02, F-03 | `GET /api/servicios`, `GET /api/disponibilidad` | Criterio 13 |
| RN-07 | `POST /api/servicios/{id}/desactivar` | Criterio 14 |
| RN-05 | `POST /api/bloqueos`, `POST /api/bloqueos/{id}/eliminar` | Criterios 8, 15, 16 |
| RN-06 | `POST /api/turnos/{id}/completar`, `/ausente` | Criterio 17 |
| F-08, D-09 | `GET` / `POST /api/horarios` | Criterio 18 |
| RN-08 | `GET /api/auditoria` | Criterio 19 |
| F-12 | `GET /api/metricas` | Criterio 20 |
| INV-04 | `agent.responder` y `agent.EJECUTORES` (`POST /api/chat`) | Criterios 21, 22 · `tests/test_agente.py` |
| INV-05 | Herramientas de `agent.py` sobre `service.py` | Criterios 23, 24 · `tests/test_agente.py` |
| INV-06 | `ingestar_conocimiento.buscar_conocimiento`, `cargar_documento` (`POST /api/conocimiento`) | Criterios 25, 26, 27 · `tests/test_agente.py`, `tests/test_conocimiento.py` |
| INV-07 | `webhooks.enviar_notificacion_webhook`, `BackgroundTasks` en las rutas de `main.py` que reservan o cancelan, tabla `webhook_entregas` | Criterios 28 a 31 · `tests/test_webhooks.py` |
| INV-08 | Bucle de `agent.responder` (`_bucle`, `_firma`) | Criterios 32, 33 · `tests/test_agente.py` |
| INV-09 | Tabla `audit_logs` (`db.py`), `service.registrar_ejecucion_agente`, `POST /api/webhooks/externo`, `GET /api/audit-logs`, monitor de `prototipo-turnos.html` | Criterios 34 a 36 · `tests/test_auditoria_agente.py` |

---

## 11. Contrato de la API REST (Backend)

Este contrato gobierna el Backend de la Fase 2. Toda implementación y todo test de la API DEBEN poder trazarse a esta sección.

### 11.1 Convenciones generales

- **Base URL (desarrollo):** `http://localhost:8000`. Prefijo de recursos: `/api`.
- **Formato:** JSON en UTF-8, tanto en solicitudes como en respuestas.
- **Instantes:** cadenas ISO 8601 en UTC con sufijo `Z` (por ejemplo, `2026-11-03T13:00:00Z`). Ver RN-04.
- **Identificadores:** UUID, como en la §4.
- **Actor:** cada solicitud DEBE identificar al usuario que actúa con el encabezado `X-Usuario-Id: <Usuario.id>`. El backend obtiene el `rol` del `Usuario` en la base, nunca de la solicitud. Sin encabezado, o con un usuario inexistente o inactivo, se responde `401 UNAUTHENTICATED` (ver D-06).
- **Lecturas públicas (v2.1.0):** las que la §2.2 permite al Anónimo (`GET /api/servicios`, `GET /api/horarios`, `GET /api/disponibilidad`) PUEDEN enviarse sin `X-Usuario-Id`. Si el encabezado viene con un usuario inexistente o inactivo, igual se responde `401 UNAUTHENTICATED`.
- **RBAC:** se aplica en el backend según la §2 (RBAC-01). Un turno ajeno se responde como `404 NOT_FOUND` (RBAC-02).
- **Errores:** toda respuesta de error tiene la forma:

  ```json
  { "error": { "codigo": "SLOT_UNAVAILABLE", "mensaje": "Texto legible para la persona usuaria." } }
  ```

  `codigo` DEBE ser uno de la §7. La única extensión permitida es el campo `conflictos` (lista de Turnos, §11.2) en el error de RN-05 de §11.10.

### 11.2 Representación de un Turno

La respuesta expone **exactamente** los atributos de la entidad `Turno` de la §4.1, sin campos adicionales:

```json
{
  "id": "6f1c…",
  "cliente_id": "a2b9…",
  "profesional_id": "c7d0…",
  "servicio_id": "e4f5…",
  "inicio": "2026-11-03T13:00:00Z",
  "fin": "2026-11-03T13:30:00Z",
  "estado": "CONFIRMADO",
  "motivo_cancelacion": null,
  "cancelado_por_id": null,
  "creado_en": "2026-11-01T18:00:00Z",
  "actualizado_en": "2026-11-01T18:00:00Z"
}
```

### 11.3 `GET /api/turnos` — Listar turnos

| Aspecto | Definición |
|---|---|
| Permisos | `CLIENTE`: solo sus turnos (`cliente_id` = actor). `PROFESIONAL`: solo los de su agenda (`profesional_id` = actor). `ADMIN`: todos. Anónimo: `401`. |
| Parámetros de consulta (opcionales) | `estado` (uno de RN-06), `profesional_id`, `desde` y `hasta` (filtran por `inicio`, intervalo `[desde, hasta)`). Un `PROFESIONAL` que filtra por otro `profesional_id` recibe una lista vacía. |
| Orden | Por `inicio` ascendente. |
| Respuesta `200` | Arreglo de Turnos (§11.2). Puede ser vacío. |
| Errores | `401 UNAUTHENTICATED`, `422 VALIDATION_ERROR` (parámetro mal formado), `503 PERSISTENCE_UNAVAILABLE`. |

### 11.4 `POST /api/turnos` — Crear reserva

**Cuerpo:**

```json
{ "servicio_id": "e4f5…", "inicio": "2026-11-03T13:00:00Z", "cliente_id": "a2b9…" }
```

| Campo | Regla |
|---|---|
| `servicio_id` | Obligatorio. Servicio existente y `activo` (RN-07). |
| `inicio` | Obligatorio. Cumple RN-04: futuro con antelación mínima, alineado a la grilla, dentro del horizonte y del horario laboral, sin bloqueos (RN-05). |
| `cliente_id` | Solo lo envía un `ADMIN` (reserva en nombre de un cliente, §2.2). Un `CLIENTE` reserva para sí: si lo envía con otro valor, `403 FORBIDDEN`. |
| `fin`, `profesional_id`, `estado` | **No** se aceptan del cliente: `fin` se calcula como `inicio + Servicio.duracion_min` (RN-04), `profesional_id` se toma del servicio (§4.3) y `estado` nace `CONFIRMADO` (RN-06). Si vienen en el cuerpo, `422 VALIDATION_ERROR`. |

**Datos de contacto (RN-03):** se validan sobre el perfil del `Usuario` cliente ya guardado en la base (`nombre_completo`, `email`, `email_verificado`, `telefono`). La edición del perfil no forma parte de este endpoint.

**Atomicidad (INV-03):** en una única transacción con bloqueo de escritura se verifican RN-02, RN-03, RN-04 y RN-05, se inserta el `Turno` y se registra el `AuditoriaEvento` (`accion = TURNO_CREADO`).

| Resultado | Respuesta |
|---|---|
| Éxito | `201 Created` con el Turno (§11.2) y encabezado `Location: /api/turnos/{id}`. |
| Sin actor | `401 UNAUTHENTICATED` |
| Rol sin permiso (`PROFESIONAL`) o cliente ajeno | `403 FORBIDDEN` |
| Servicio inexistente | `404 NOT_FOUND` |
| Servicio desactivado | `409 SERVICE_UNAVAILABLE` |
| Solapamiento con turno, bloqueo o turno propio del cliente | `409 SLOT_UNAVAILABLE` (INV-02) |
| Email sin verificar | `403 EMAIL_NOT_VERIFIED` |
| Contacto incompleto o inválido | `422 INVALID_CONTACT` |
| Horario inválido (pasado, fuera de grilla, horizonte u horario laboral) | `422 INVALID_TIME_RANGE` |
| Cuerpo mal formado | `422 VALIDATION_ERROR` |
| Falla de la base | `503 PERSISTENCE_UNAVAILABLE` |

### 11.5 `POST /api/turnos/{id}/cancelar` — Cancelar reserva

**Cuerpo:**

```json
{ "motivo": "El profesional no puede asistir." }
```

| Actor | Regla |
|---|---|
| `CLIENTE` | Solo sus turnos. Aplica **INV-01 (RN-01)**: si faltan menos de `CANCELLATION_WINDOW_HOURS` (default 2 h) para `inicio`, `409 CANCELLATION_WINDOW_EXPIRED`. `motivo` es opcional. |
| `PROFESIONAL` | Solo turnos de su agenda. Sin ventana mínima. `motivo` obligatorio: si falta o está vacío, `422 REASON_REQUIRED`. |
| `ADMIN` | Cualquier turno. Sin ventana mínima. `motivo` obligatorio (`422 REASON_REQUIRED`). |

- Solo se cancela un turno `CONFIRMADO` que todavía no comenzó (`ahora < inicio`). En otro caso, `409 INVALID_STATE_TRANSITION` (RN-06). Cancelar dos veces el mismo turno devuelve ese error la segunda vez.
- **Atomicidad (INV-03):** en una única transacción se actualizan `estado = CANCELADO`, `motivo_cancelacion`, `cancelado_por_id` (= actor) y `actualizado_en`, y se registra el `AuditoriaEvento` (`accion = TURNO_CANCELADO`, con el `rol` del actor y el motivo en `detalle`).
- El turno no se borra (RN-06). El slot queda libre para nuevas reservas (RN-02).

| Resultado | Respuesta |
|---|---|
| Éxito | `200 OK` con el Turno actualizado (§11.2). |
| Sin actor | `401 UNAUTHENTICATED` |
| Turno inexistente o ajeno | `404 NOT_FOUND` (RBAC-02) |
| Fuera de ventana (cliente) | `409 CANCELLATION_WINDOW_EXPIRED` (INV-01) |
| Estado no cancelable o turno ya iniciado | `409 INVALID_STATE_TRANSITION` |
| Falta motivo (profesional / admin) | `422 REASON_REQUIRED` |
| Falla de la base | `503 PERSISTENCE_UNAVAILABLE` |

### 11.6 `GET /api/servicios` — Catálogo (F-02)

| Aspecto | Definición |
|---|---|
| Permisos | Todos, incluido el Anónimo (§2.2). |
| Respuesta `200` | Arreglo de Servicios con **exactamente** los 7 atributos de `Servicio` en la §4.1, ordenado por `nombre`. Incluye los desactivados (`activo = false`), que no admiten reservas (RN-07). |
| Errores | `401 UNAUTHENTICATED` (encabezado inválido), `503 PERSISTENCE_UNAVAILABLE`. |

### 11.7 `POST /api/servicios/{id}/activar` y `POST /api/servicios/{id}/desactivar` — Baja lógica (F-07, RN-07)

| Aspecto | Definición |
|---|---|
| Permisos | `PROFESIONAL`: solo sus servicios (ajeno → `404`). `ADMIN`: cualquiera. `CLIENTE`: `403 FORBIDDEN`. |
| Cuerpo | Ninguno. |
| Regla | Desactivar impide nuevas reservas y **no** afecta los turnos ya confirmados (RN-07). Se permite aunque haya turnos futuros: `SERVICE_HAS_ACTIVE_BOOKINGS` aplica solo a la eliminación, que no existe en este contrato. |
| Atomicidad | Si el estado cambia, en una transacción se actualiza `activo` y se registra `AuditoriaEvento` (`SERVICIO_ACTIVADO` / `SERVICIO_DESACTIVADO`). Repetir la acción no cambia nada ni audita. |
| Respuesta `200` | El Servicio actualizado. |
| Errores | `401`, `403 FORBIDDEN`, `404 NOT_FOUND`, `503`. |

### 11.8 Horario laboral (F-08)

**`GET /api/horarios`** — Permisos: todos, incluido el Anónimo. Parámetro opcional `profesional_id`. Respuesta `200`: arreglo de `HorarioLaboral` con exactamente sus 5 atributos de la §4.1, ordenado por `profesional_id`, `dia_semana` y `hora_inicio`. `dia_semana`: 0 = domingo … 6 = sábado.

**`POST /api/horarios`** — Reemplaza el horario semanal completo de un profesional.

```json
{ "profesional_id": "c7d0…", "franjas": [ { "dia_semana": 1, "hora_inicio": "09:00", "hora_fin": "13:00" } ] }
```

| Aspecto | Definición |
|---|---|
| Permisos | `PROFESIONAL`: solo el propio (otro → `404`). `ADMIN`: cualquier profesional. `CLIENTE`: `403`. |
| Reglas | Horas `HH:MM` (de `00:00` a `24:00`) alineadas a la grilla (RN-04) y `hora_inicio < hora_fin`; las franjas de un mismo día no se solapan. En otro caso, `422 INVALID_TIME_RANGE`. Una lista vacía deja al profesional sin horario. Los turnos ya confirmados no se modifican (D-09). |
| Atomicidad | En una transacción se borran las franjas anteriores del profesional, se insertan las nuevas y se registra `AuditoriaEvento` (`HORARIO_ACTUALIZADO`, `entidad_id` = profesional). |
| Respuesta `200` | El nuevo horario del profesional (arreglo de `HorarioLaboral`). |
| Errores | `401`, `403`, `404` (profesional inexistente o ajeno), `422 VALIDATION_ERROR` / `INVALID_TIME_RANGE`, `503`. |

### 11.9 `GET /api/disponibilidad` — Slots libres (F-03)

| Aspecto | Definición |
|---|---|
| Permisos | Todos, incluido el Anónimo (§2.2). |
| Parámetros | `servicio_id` (obligatorio) y `fecha` (`AAAA-MM-DD`, día en la zona de operación, obligatorio). |
| Regla | Devuelve los `[inicio, fin)` alineados a la grilla dentro del horario laboral del profesional que cumplen RN-04 (antelación y horizonte) y no se solapan con turnos `CONFIRMADO` de **cualquier** cliente ni con bloqueos (RN-02, RN-05). No expone quién reservó (RBAC-04). Es la misma regla que aplica `POST /api/turnos`; la reserva sigue siendo la que decide (INV-02). |
| Respuesta `200` | Arreglo de `{ "inicio", "fin" }` (ISO 8601 UTC), ordenado. Puede ser vacío. |
| Errores | `404 NOT_FOUND` (servicio inexistente), `409 SERVICE_UNAVAILABLE` (desactivado), `422 VALIDATION_ERROR` (parámetro faltante o mal formado), `422 INVALID_TIME_RANGE` (fecha pasada o más allá del horizonte), `503`. |

### 11.10 Bloqueos (F-09, RN-05)

**`GET /api/bloqueos`** — `PROFESIONAL`: los suyos. `ADMIN`: todos (filtro opcional `profesional_id`). `CLIENTE`: `403`. Respuesta `200`: arreglo de `Bloqueo` con exactamente sus 5 atributos de la §4.1, ordenado por `inicio`.

**`POST /api/bloqueos`** — Crear un bloqueo.

```json
{ "profesional_id": "c7d0…", "inicio": "2026-11-05T15:00:00Z", "fin": "2026-11-05T16:00:00Z",
  "motivo": "Trámite personal", "confirmar_cancelacion": false }
```

| Aspecto | Definición |
|---|---|
| Permisos | `PROFESIONAL`: solo para sí (otro → `404`). `ADMIN`: cualquier profesional. `CLIENTE`: `403`. |
| Reglas | `inicio < fin` y `fin` futuro; si no, `422 INVALID_TIME_RANGE`. Si hay turnos `CONFIRMADO` del profesional que se solapan con el rango: si alguno ya comenzó, `409 INVALID_STATE_TRANSITION`; si `confirmar_cancelacion` es `false`, `409 SLOT_UNAVAILABLE` con el campo `conflictos` (los turnos afectados) y **no** se crea nada; si es `true`, `motivo` es obligatorio (`422 REASON_REQUIRED`) y los turnos afectados se cancelan con la excepción de RN-01. |
| Atomicidad (INV-03) | En una transacción: cancelación de cada turno afectado con su `AuditoriaEvento` (`TURNO_CANCELADO`), inserción del `Bloqueo` y su `AuditoriaEvento` (`BLOQUEO_CREADO`). |
| Respuesta `201` | `{ "bloqueo": Bloqueo, "turnos_cancelados": [Turno, …] }` y encabezado `Location: /api/bloqueos/{id}`. |
| Errores | `401`, `403`, `404`, `409 SLOT_UNAVAILABLE` / `INVALID_STATE_TRANSITION`, `422 VALIDATION_ERROR` / `INVALID_TIME_RANGE` / `REASON_REQUIRED`, `503`. |

**`POST /api/bloqueos/{id}/eliminar`** — Quita un bloqueo (el rango vuelve a ser reservable). Permisos como en el alta (ajeno o inexistente → `404`). En una transacción se borra el `Bloqueo` y se registra `AuditoriaEvento` (`BLOQUEO_ELIMINADO`). Respuesta `200` con el Bloqueo eliminado.

### 11.11 `POST /api/turnos/{id}/completar` y `POST /api/turnos/{id}/ausente` — Cierre del turno (RN-06)

| Aspecto | Definición |
|---|---|
| Permisos | `PROFESIONAL`: turnos de su agenda. `ADMIN`: cualquiera. `CLIENTE`: `403 FORBIDDEN`. Turno inexistente o ajeno: `404` (RBAC-02). |
| Reglas | Solo desde `CONFIRMADO`. `completar` exige `ahora ≥ inicio`; `ausente` exige `ahora ≥ fin`. En otro caso, `409 INVALID_STATE_TRANSITION`. |
| Atomicidad | Actualización de `estado` y `actualizado_en`, y `AuditoriaEvento` (`TURNO_COMPLETADO` / `TURNO_AUSENTE`) en la misma transacción. |
| Respuesta `200` | El Turno actualizado (§11.2). |

### 11.12 `GET /api/auditoria` — Registro de auditoría (RN-08)

| Aspecto | Definición |
|---|---|
| Permisos | `ADMIN`: todos los eventos. `PROFESIONAL`: los que originó y los de turnos de su agenda. `CLIENTE`: `403`. |
| Respuesta `200` | Arreglo de `AuditoriaEvento` con exactamente sus 8 atributos de la §4.1, del más reciente al más antiguo. Solo lectura: no hay endpoints para modificar la auditoría. |

### 11.13 `GET /api/metricas` — Métricas (F-12, §5)

| Aspecto | Definición |
|---|---|
| Permisos | `ADMIN`: globales o de un profesional (`profesional_id`). `PROFESIONAL`: solo las propias (otro `profesional_id` → `404`). `CLIENTE`: `403`. |
| Parámetros | `desde` y `hasta` (instantes ISO 8601, obligatorios, `desde < hasta`, a lo sumo 366 días; si no, `422 INVALID_TIME_RANGE`). Se consideran los turnos con `inicio` en `[desde, hasta)`. |
| Respuesta `200` | Las métricas de la §5 calculadas en el servidor (ver abajo). |

```json
{
  "desde": "…", "hasta": "…", "total": 12,
  "por_estado": { "CONFIRMADO": 5, "COMPLETADO": 4, "CANCELADO": 2, "AUSENTE": 1 },
  "turnos_por_dia": [ { "fecha": "2026-11-02", "cantidad": 3 } ],
  "tasa_cancelacion": 0.17,
  "cancelaciones_por_rol": { "CLIENTE": 1, "PROFESIONAL": 1, "ADMIN": 0 },
  "tasa_ausentismo": 0.2,
  "ocupacion": 0.35, "minutos_reservados": 420, "minutos_disponibles": 1200,
  "top_servicios": [ { "servicio_id": "e4f5…", "cantidad": 4 } ]
}
```

- `turnos_por_dia`: turnos `CONFIRMADO` o `COMPLETADO` por día de la zona de operación.
- `tasa_cancelacion`: `CANCELADO / total`; `cancelaciones_por_rol` usa el rol del usuario en `cancelado_por_id`.
- `tasa_ausentismo`: `AUSENTE / (COMPLETADO + AUSENTE)`.
- `ocupacion`: minutos de turnos no cancelados / minutos del horario laboral menos los bloqueos, en el período. Las tasas valen `0` si el denominador es `0`.
- `top_servicios`: turnos no cancelados por servicio, de mayor a menor.

### 11.14 Representaciones de §4.1 en v2.1.0

Servicio, HorarioLaboral, Bloqueo y AuditoriaEvento se exponen con exactamente sus atributos de la §4.1, sin campos adicionales, con las mismas convenciones de la §11.1. `Usuario` no se expone en esta versión (RBAC-04).

### 11.15 Fuera de este contrato (v2.1.0)

Registro e inicio de sesión y verificación de email (F-01, D-06), emails (F-13, D-07), alta y edición de servicios (crear, cambiar nombre, duración o precio, F-07) y gestión de usuarios y roles (RBAC-03). Requieren decisiones nuevas y, en el caso de emails y sesiones, cambios en la §4.

---

## 12. Arquitectura en tres capas (v2.2.0)

El sistema se organiza en tres capas: **presentación** (mostrar y capturar intenciones), **negocio** (decidir) y **datos** (recordar). Esta sección fija qué pertenece a cada capa y cómo se pueden depender entre sí. El detalle de implementación y la verificación están en [plan.md](plan.md) §9.

```mermaid
flowchart TB
    subgraph P["Capa de presentación"]
        UI["prototipo-turnos.html<br/>React + Tailwind (CDN), :5500"]
    end
    subgraph N["Capa de negocio — backend/ (FastAPI, :8000)"]
        MAIN["main.py<br/>rutas §11, CORS, actor, errores"]
        SCH["schemas.py<br/>forma de entrada y salida"]
        SVC["service.py<br/>casos de uso, RBAC, transacción, auditoría"]
        DOM["domain.py<br/>reglas puras RN-01..RN-08, errores §7"]
        MAIN --> SCH
        MAIN --> SVC
        MAIN --> DOM
        SVC --> DOM
    end
    subgraph D["Capa de datos"]
        DB["db.py<br/>esquema, PRAGMA, triggers, transacción"]
        FILE[("turnos.db<br/>SQLite")]
        SEED["seed.py<br/>semilla idempotente"]
        DB --> FILE
        SEED --> DB
    end
    UI -- "HTTP + JSON (§11)<br/>X-Usuario-Id" --> MAIN
    SVC -- "SQL dentro de<br/>BEGIN IMMEDIATE … COMMIT" --> DB
```

Los módulos `config.py` (parámetros de RN-01, RN-04, CORS y ruta de la base) y `reloj.py` (hora UTC, reemplazable en tests) son **transversales**: los usan varias capas, no contienen reglas ni estado y no importan ningún otro módulo del proyecto. `index.html` es el prototipo de la Fase 1 y queda fuera de esta arquitectura.

### 12.1 Responsabilidades por capa

| Capa | Módulos | DEBE | NO DEBE |
|---|---|---|---|
| Presentación | `prototipo-turnos.html` | Mostrar datos del Backend, capturar intenciones y enviarlas al contrato §11. Traducir `error.codigo` (§7) a mensajes. Mostrar "Sin conexión con el servidor" si el Backend no responde. | Decidir si una operación es válida. Guardar turnos o cualquier entidad de la §4. Caer a datos en memoria cuando no hay conexión. |
| Negocio | `main.py`, `schemas.py`, `service.py`, `domain.py` | Ser la única autoridad sobre RBAC (§2) y RN-01 a RN-08. Aplicar cada escritura y su `AuditoriaEvento` en una sola transacción (INV-03). Responder con el formato de errores de la §11.1. | Conservar estado propio entre solicitudes. Confiar en validaciones hechas por la presentación. |
| Datos | `db.py`, `turnos.db`, `seed.py` | Guardar de forma durable (INV-03) solo las entidades de la §4. Reforzar las invariantes que la base puede garantizar (claves, `CHECK`, triggers) como segunda barrera. | Contener lógica de presentación ni reglas que la base no pueda expresar (RBAC, ventanas de tiempo relativas a "ahora"). |

Dentro de la capa de negocio hay dos niveles:

- **Adaptador HTTP** (`main.py`, `schemas.py`): traduce HTTP a llamadas de casos de uso y excepciones a respuestas. Resuelve el actor con `X-Usuario-Id` (D-06), valida la forma del cuerpo (`422 VALIDATION_ERROR`) y convierte `ErrorDominio` y `sqlite3.Error` en el error de la §11.1.
- **Núcleo de negocio** (`service.py`, `domain.py`): `service.py` contiene los casos de uso (reservar, cancelar, cerrar, bloquear, horarios, servicios, auditoría, métricas): aplica RBAC, abre la transacción, lee y escribe en la base y registra la auditoría. `domain.py` contiene las reglas como funciones puras, sin base de datos ni HTTP.

### 12.2 Dónde se aplica cada regla

| Regla | Negocio: `domain.py` | Negocio: `service.py` | Datos: `db.py` (segunda barrera) |
|---|---|---|---|
| RBAC (§2) | — | Cada caso de uso, con el actor ya resuelto | — |
| RN-01 / INV-01 | `validar_cancelacion` | `cancelar_turno` | — |
| RN-02 / INV-02 | `slots_del_dia` (con `solapa`), para la disponibilidad | `crear_turno` (consulta de solapamiento por profesional y por cliente), `disponibilidad` | `trg_turno_solapamiento` |
| RN-03 | `validar_contacto` | `crear_turno` | `CHECK` de largo de `nombre_completo` |
| RN-04 | `validar_inicio`, `calcular_fin`, `dentro_de_horario`, `validar_franjas` | `crear_turno`, `reemplazar_horario` | `CHECK (inicio < fin)`, `CHECK` de `duracion_min` (múltiplo de 15) |
| RN-05 | `slots_del_dia`, para la disponibilidad | `crear_turno`, `crear_bloqueo` (con `conflictos`) | `trg_turno_solapamiento` (contra `bloqueo`) |
| RN-06 | `validar_cancelacion`, `validar_cierre` | `cancelar_turno`, `cerrar_turno` | `trg_turno_transicion`, `trg_turno_sin_borrado` |
| RN-07 | — | `cambiar_activo_servicio`, `crear_turno` | — |
| RN-08 | — | `_auditar`, en la misma transacción de cada escritura | `trg_auditoria_sin_update`, `trg_auditoria_sin_borrado` |
| INV-03 | — | `db.transaccion` en cada escritura | `BEGIN IMMEDIATE`, `PRAGMA synchronous = FULL`, `foreign_keys = ON` |
| §4.3 | — | — | Claves foráneas, `trg_turno_profesional_servicio` |
| F-12 (§5) | `calcular_metricas`, `minutos_disponibles` | `metricas` | — |

La presentación PUEDE repetir una regla solo como ayuda visual (por ejemplo, avisar que faltan menos de 2 h para el turno), pero el resultado lo decide siempre la respuesta del Backend (RBAC-01).

### 12.3 Reglas de dependencia entre capas

- **ARQ-01 — Presentación solo por contrato.** La presentación DEBE comunicarse con el negocio únicamente por HTTP + JSON según la §11, con la URL concentrada en `API_BASE`. NO DEBE leer `turnos.db` ni depender de módulos de `backend/`.
- **ARQ-02 — Dependencias hacia abajo.** Una capa solo PUEDE depender de la capa inmediatamente inferior y de los módulos transversales. Ninguna capa inferior DEBE conocer a una superior: el negocio no conoce a la presentación y los datos no conocen al negocio.
- **ARQ-03 — Dominio puro.** `domain.py` NO DEBE importar `sqlite3`, `fastapi`, `db`, `service`, `main`, `schemas` ni `reloj`. Solo PUEDE depender de la biblioteca estándar y de `config`. La hora actual le llega como parámetro.
- **ARQ-04 — Núcleo sin HTTP.** `service.py` NO DEBE importar `fastapi`, `main` ni `schemas`. Recibe valores ya validados en su forma y devuelve diccionarios con los atributos de la §4.1; señala los errores con `ErrorDominio` (§7).
- **ARQ-05 — Una sola puerta a la base.** Solo `service.py` (y `seed.py` al arrancar) DEBEN ejecutar SQL y abrir transacciones, siempre con `db.transaccion`. `main.py` solo abre y cierra la conexión de cada solicitud con `db.connect` y NO DEBE ejecutar SQL.
- **ARQ-06 — Datos autónomos.** `db.py` NO DEBE importar módulos del proyecto. Los códigos que levantan sus triggers con `RAISE(ABORT, …)` DEBEN ser códigos de la §7, para que el negocio los traduzca sin conocer el SQL.
- **ARQ-07 — Errores por capas.** La presentación conoce solo `error.codigo` y `error.mensaje` (§11.1). El negocio traduce los errores de la base a códigos de la §7, y cualquier otro fallo de la base a `503 PERSISTENCE_UNAVAILABLE`, siempre después del `ROLLBACK` (INV-03).

**Excepción documentada:** `seed.py` pertenece a la capa de datos pero usa `domain.dentro_de_horario` para que la semilla respete RN-04. Es una herramienta de arranque, no un camino de solicitudes, y no habilita a otros módulos de datos a depender del negocio.

---

## 13. Matriz de Tests Automatizados (v2.3.2)

Suite mínima de regresión de las invariantes, ejecutada vía HTTP contra la app FastAPI con `pytest`. Archivo: `backend/tests/test_turnos.py`. Complementa, sin reemplazarlos, los criterios de la §8 (cubiertos por el resto de `backend/tests/`).

```bash
cd backend
.venv/Scripts/python -m pytest tests/test_turnos.py
```

### 13.1 Condiciones de ejecución

- **TST-01 — Base aislada.** Cada test DEBE correr sobre su propia copia de una base SQLite temporal, con el esquema de la §4.1 y la semilla. La suite NO DEBE leer ni escribir `backend/turnos.db`: una fixture compara su huella SHA-256 antes y después y falla si cambió.
- **TST-02 — Reloj fijo.** `reloj.ahora()` se reemplaza por un reloj controlable fijado en el miércoles 2026-11-04 10:00 (UTC-3). Los horarios de cada escenario se calculan a partir de ese instante, por lo que el resultado no depende del día ni de la hora en que se ejecuta.
- **TST-03 — Duración.** El módulo DEBE completarse en menos de 2 s según el tiempo que informa `pytest`, sin contar el arranque del intérprete.

### 13.2 Escenarios

| # | Regla | Escenario (Dado / Cuando) | Resultado esperado | Test |
|---|---|---|---|---|
| 1 | Camino feliz, INV-03 | Un cliente reserva un turno válido para mañana a las 12:00. | `201` con `estado = CONFIRMADO` y `Location`. Otro cliente HTTP lo obtiene idéntico en `GET /api/turnos`, y el turno está escrito en el archivo SQLite. | `test_1_reserva_valida_para_manana_aparece_al_listar` |
| 2 | INV-02 (RN-02) | Ya existe un turno mañana a las 12:00 con el mismo profesional; otro cliente pide el mismo horario. | `409 SLOT_UNAVAILABLE`. No se persiste ningún turno nuevo y la agenda del profesional muestra solo el primero. | `test_2_mismo_horario_rechaza_la_segunda_reserva` |
| 3 | INV-01 (RN-01) | El cliente cancela un turno propio que empieza dentro de 5 h. | `200` con `estado = CANCELADO` y `cancelado_por_id` = el cliente. | `test_3_cancelar_con_5_horas_de_anticipacion` |
| 4 | INV-01 (RN-01) | El cliente intenta cancelar un turno propio cuando faltan 45 min para su inicio. | `409 CANCELLATION_WINDOW_EXPIRED`. El turno sigue `CONFIRMADO`. | `test_4_cancelar_a_45_minutos_del_inicio_es_rechazado` |
| 5 | §11.4, cuerpo mal formado | `POST /api/turnos` con cuerpo vacío, sin `servicio_id`, sin `inicio`, con `servicio_id` numérico o con `inicio` que no es fecha (5 variantes). | `422 VALIDATION_ERROR` en todas. No se persiste ningún turno. | `test_5_cuerpo_invalido_es_rechazado_por_pydantic` |
| 6 | §11.4, cuerpo mal formado | `POST /api/turnos` con `servicio_id`, `inicio` o `cliente_id` vacíos o compuestos solo por espacios (5 variantes). | `422 VALIDATION_ERROR` en todas. No se persiste ningún turno. | `test_6_textos_vacios_o_en_blanco_no_crean_turnos` |
| 7 | §11.5, RBAC-02 | Un `CLIENTE` o un `ADMIN` cancela un turno que no existe (UUID válido sin turno, o un id arbitrario). | `404 NOT_FOUND`. | `test_7_cancelar_turno_inexistente_devuelve_404` |
| 8 | §11.5, RN-06 | El cliente cancela un turno propio y vuelve a cancelarlo. | La primera vez `200`; la segunda `409 INVALID_STATE_TRANSITION` y el turno no cambia. | `test_8_cancelar_un_turno_ya_cancelado_es_rechazado` |

### 13.3 Notas

- **Escenario 4:** RN-04 exige 1 h de antelación para reservar, así que un turno a 45 min no se puede crear por la API. El test lo crea a 5 h y adelanta el reloj del servidor hasta que faltan 45 min, que es la situación que la regla describe.
- **Códigos HTTP:** donde un pedido admite "400 o 409" o "400 o 422", el test exige el código exacto de la §7 y la §11: `409` para INV-01, INV-02 y la doble cancelación, y `422` para la validación del cuerpo. No se usa `400`.
- **Escenario 7:** un turno ajeno también responde `404` y no `403`, para no revelar que existe (RBAC-02).

### 13.4 Integración con el frontend (ARQ-01)

Archivo: `backend/tests/test_integracion_frontend.py`. Lee `prototipo-turnos.html` del repositorio y lo compara con el contrato que expone la app (`app.openapi()`). No necesita navegador ni servidores levantados.

| # | Qué verifica | Falla si… |
|---|---|---|
| I-1 | `API_BASE` es `http://localhost:8000`; el origen `:5500` y los encabezados `Content-Type` y `X-Usuario-Id` están en la lista CORS. | Cambia el puerto de un lado, o el backend deja de aceptar el origen o un encabezado. |
| I-2 | Las llamadas del objeto `Api` y las rutas del contrato son el mismo conjunto (método + ruta). | El frontend llama a una ruta que no existe, o el backend expone una que el frontend no usa. |
| I-3 | Por cada llamada: los parámetros de consulta y las claves del cuerpo existen en el contrato, y no falta ningún parámetro obligatorio. | El frontend envía un campo que el backend rechazaría con `422 VALIDATION_ERROR`. |
| I-4 | Los UUID escritos en el HTML son `seed.uid(clave)`; la lista local `USERS` coincide con `seed.USUARIOS`; `CONFIG` coincide con `config.py`. | Cambia la semilla o una regla (por ejemplo, la ventana de 2 h) de un solo lado. |
| I-5 | Preflight CORS de cada llamada desde `:5500` con `Content-Type` y `X-Usuario-Id`. | El navegador bloquearía la llamada. |
| I-6 | Reserva y cancelación con los encabezados y cuerpos exactos del frontend (`{}` sin motivo), y `POST` sin cuerpo con `Content-Type: application/json`. | El backend rechaza un pedido tal como lo arma el navegador. |

Las filas I-1 a I-5 se validaron introduciendo una rotura de ejemplo y comprobando que el test falla: ruta renombrada, clave del cuerpo y parámetro de consulta cambiados, UUID alterado, ventana de cancelación distinta y `X-Usuario-Id` fuera de la lista CORS.

### 13.5 Semilla y base de conocimiento (D-13, v3.0.0)

Archivo: `backend/tests/test_semilla.py`. Lee `politicas_consultorio.md` del repositorio y lo compara, por HTTP, con la semilla cargada en una base temporal (TST-01).

| # | Qué verifica | Falla si… |
|---|---|---|
| S-1 | El documento define Clínica Médica, Cardiología y Dermatología con sus franjas horarias. | Se edita una especialidad o un horario del documento sin revisar la semilla. |
| S-2 | Cada servicio de `GET /api/servicios` pertenece a una especialidad del documento, todos están activos y ninguna especialidad queda sin servicios. | Un servicio nuevo o renombrado no tiene especialidad, o el documento ofrece una especialidad que no se puede reservar. |
| S-3 | Para cada especialidad, un solo profesional la atiende y su `GET /api/horarios` tiene, de lunes a viernes, las franjas del documento. | El agente informaría un horario que la disponibilidad nunca ofrece (INV-04, INV-06). |
| S-4 | El documento no menciona ecografías, resonancias, tomografías, radiografías, mamografías ni preparaciones. | Se rompe la precondición del criterio 26 (carga en vivo y abstención). |

S-2, S-3 y S-4 se validaron con una rotura de ejemplo: horario de Cardiología acortado en la semilla, un servicio con una especialidad inexistente y una ecografía agregada al documento.

### 13.6 Agente y base de conocimiento (§14, v3.0.0)

Archivos: `backend/tests/test_agente.py` y `backend/tests/test_conocimiento.py`. Cumplen AGT-02: el cliente de Anthropic se reemplaza por un **guion** que pide herramientas paso a paso como lo haría el modelo, y los embeddings por una bolsa de palabras determinista. Las herramientas se ejecutan de verdad, con `service.py` sobre una `turnos.db` temporal y ChromaDB en una carpeta temporal. Un fixture común (`asistente_aislado`) impide que cualquier test use la clave del `.env`, la red o `backend/chroma_db/`.

| Criterio / regla | Qué se verifica | Test |
|---|---|---|
| 21 (INV-04) | La reserva sale de `reservar_turno`: el turno de `tools_usadas` existe `CONFIRMADO` en la base. | `test_criterio_21_…` |
| 22 (INV-04) | El resultado de `consultar_disponibilidad` es idéntico a `GET /api/disponibilidad`. | `test_criterio_22_…` |
| 23 (INV-05, INV-02) | Horario ocupado: `200`, `SLOT_UNAVAILABLE` en `tools_usadas`, error enviado al modelo y ningún turno nuevo. | `test_criterio_23_…` |
| 24 (INV-05, INV-01) | Cancelación a 45 min: `CANCELLATION_WINDOW_EXPIRED` y el turno sigue `CONFIRMADO`. | `test_criterio_24_…` |
| 25 (INV-06) | `fuentes` viene de `politicas_consultorio.md` y el modelo recibe el texto real del fragmento. | `test_criterio_25_…` |
| 26 (INV-06) | Sin documento de preparaciones no hay fragmento que la respalde; después de `POST /api/conocimiento` se recupera sin reiniciar. | `test_criterio_26_…` |
| 27 (§14.4) | Solo `ADMIN` carga documentos; con `403` o `401` la colección no cambia. | `test_criterio_27_…` |
| INV-05 | El rol sale de la base: un `CLIENTE` que dice ser admin recibe `FORBIDDEN`. Anónimo: consulta, pero no reserva. | `test_el_rol_sale_…`, `test_anonimo_…` |
| §14.3 | Límite de 5 iteraciones, la última sin herramientas; historial; rechazo del modelo; `503 AGENT_UNAVAILABLE` sin clave o sin conexión; cuerpo inválido `422`. | `test_limite_…`, `test_pedido_al_modelo`, … |
| §14.4 | Fragmentación por secciones, Top-K por coseno, umbral, reemplazo completo, carga inicial idempotente, `.txt` en Latin-1, `INVALID_DOCUMENT`, `KNOWLEDGE_BASE_UNAVAILABLE`. | `tests/test_conocimiento.py` |

**Red de seguridad de la Clase 6** (al final de `test_agente.py`):

| # | Qué verifica | Test |
|---|---|---|
| R-1 | `ingestar_conocimiento` indexa `politicas_consultorio.md` en una colección temporal y "OSDE" recupera primero el fragmento "Obras sociales y prepagas aceptadas". | `test_red_1_…` |
| R-2 | `POST /api/conocimiento` con un `.md` nuevo responde `201` y el contenido se recupera en la búsqueda siguiente, sin reiniciar. | `test_red_2_…` |
| R-3 | INV-02 vía el agente: `reservar_turno` dos veces sobre un horario ocupado devuelve `SLOT_UNAVAILABLE` las dos veces y la cantidad de turnos en SQLite no cambia. | `test_red_3_…` |

R-1 a R-3 se validaron con roturas de ejemplo: búsqueda que devuelve el peor fragmento primero, carga que responde sin indexar y agente que oculta el error del caso de uso.

Los tests no prueban la calidad de las respuestas del modelo real (redacción, si elige bien la herramienta). Eso se verifica a mano en el navegador.

### 13.7 Confiabilidad, webhooks y auditoría del agente (§15, v3.1.0)

Archivos: `backend/tests/test_webhooks.py`, `backend/tests/test_auditoria_agente.py` y los tests de INV-08 en `backend/tests/test_agente.py`. Valen TST-01, TST-02 y AGT-02, más:

- **TST-04 — Webhooks sin red ni esperas reales.** Los tests NO DEBEN abrir conexiones HTTP reales ni dormir de verdad: el envío y la espera entre reintentos se reemplazan por dobles que registran cada intento, su timeout y cada espera pedida. `TestClient` ejecuta las `BackgroundTasks` antes de devolver la respuesta, así que los tests verifican el desacople comprobando que la respuesta y el commit no dependen del resultado del envío, no midiendo tiempos.

| Criterio / regla | Qué se verifica | Test |
|---|---|---|
| 28 (INV-07) | Receptor que siempre falla (`5xx`, error de conexión, timeout): `201`, turno `CONFIRMADO`, 4 intentos con timeout 3 s, esperas `[1, 2, 4]`, mismo `evento_id`, fila `fallido`. Receptor colgado: el timeout corta cada intento. Error inesperado del envío o de la tabla `webhook_entregas`: la reserva no cambia. | `test_criterio_28_…`, `test_un_error_inesperado_…`, `test_si_no_se_puede_guardar_…` |
| 29 (INV-07) | Éxito en el segundo intento: 2 intentos, espera `[1]`, fila `entregado`. `400`, `404`, `422` y `429` cortan sin reintentar (`rechazado`). | `test_criterio_29_…` |
| 30 (INV-07) | Sin `WEBHOOK_NOTIFY_URL`: ningún intento, ninguna fila y aviso en consola. Una operación rechazada no notifica. | `test_criterio_30_…`, `test_una_operacion_rechazada_…` |
| 31 (INV-07) | Cuerpo sin datos de contacto; un evento por turno cancelado por un bloqueo; el agente notifica solo lo que hizo con éxito, también si después falla el modelo. | `test_criterio_31_…`, `test_si_el_agente_falla_…` |
| 32, 33 (INV-08) | Repetición idéntica (en vueltas seguidas, en la misma respuesta o con los argumentos en otro orden): no se ejecuta, no se vuelve a llamar al modelo y queda `circuit_breaker`. Repetir algo no consecutivo no corta. El corte conserva una reserva ya hecha. Límite de 5. | `test_criterio_32_…`, `test_criterio_33_…` y los siguientes en `test_agente.py` |
| 34 a 36 (INV-09) | Una fila por ejecución (chat y webhook), con origen, actor, secuencia, pasos, latencia y estado. Cuerpo inválido o token incorrecto: sin fila. Error: fila con `codigo_error`. Tabla inmutable y con `CHECK`. `GET /api/audit-logs`: últimas 20, solo `ADMIN`. | `tests/test_auditoria_agente.py` |

**Red de seguridad de la Clase 7** (`backend/tests/test_confiabilidad.py`):

| # | Qué verifica | Test |
|---|---|---|
| C-1 | INV-07 con el cliente `httpx` real sobre un transporte simulado: `503`, `503` y `200` dan exactamente 3 intentos (esperas `[1, 2]`), el turno queda `CONFIRMADO` y `webhook_entregas` registra `entregado`. | `test_inv07_…` |
| C-2 | INV-08: un modelo que pediría sin fin `consultar_turnos(fecha="2026-11-25")` corta en la segunda llamada idéntica, sin una tercera llamada al modelo, y `audit_logs` registra `circuit_breaker`. | `test_inv08_…` |
| C-3 | INV-09: `POST /api/webhooks/externo` responde `202` y la ejecución aparece en `GET /api/audit-logs` con `origen = webhook_externo`. | `test_inv09_…` |

Las seis piezas centrales se validaron con una rotura de ejemplo, comprobando que algún test falla: detector de repetición apagado, reintento ante `4xx`, error registrado como `ok`, reserva sin notificación, token sin verificar y reintentos sin espera.

**Tests existentes que cambian por INV-08.** Ninguna invariante anterior se relaja; cambia lo que el guion del modelo simulado puede pedir:

| Test | Antes (v3.0.0) | Desde v3.1.0 |
|---|---|---|
| `test_limite_de_5_iteraciones_…` | El guion pedía `listar_servicios` 10 veces seguidas. | La segunda repetición idéntica dispara el circuit breaker. El guion alterna herramientas o argumentos distintos para seguir probando el límite de 5. |
| `test_red_3_…` (R-3) | Dos `reservar_turno` idénticos devolvían `SLOT_UNAVAILABLE` las dos veces. | El primero devuelve `SLOT_UNAVAILABLE`; el segundo, idéntico, no se ejecuta (INV-08). La cantidad de turnos en SQLite sigue sin cambiar, que es lo que R-3 protege. |

---

## 14. Módulo Agente Asistente (`POST /api/chat`) y Base de Conocimiento (`POST /api/conocimiento`) (v3.0.0)

> **Numeración.** El pedido de la Clase 6 llama "12" a esta sección. La §12 (arquitectura) y la §13 (tests) ya existen y otros documentos las citan, así que el módulo va como §14. Cuando el pedido y la spec no coinciden, manda la spec.

El agente asistente es una interfaz conversacional sobre el sistema existente. Responde dos tipos de consulta:

- **Operativas** (disponibilidad, reservas, "mis turnos", cancelaciones): las resuelve con **herramientas** que ejecutan los mismos casos de uso de `service.py` que el contrato REST de la §11.
- **Documentales** (servicios, coberturas, horarios del centro, preparaciones): las resuelve **solo** con fragmentos recuperados de la base de conocimiento en ChromaDB.

El agente **no es un rol nuevo ni un actor con privilegios**: actúa siempre como el usuario identificado por `X-Usuario-Id` (D-06), con sus permisos de la §2.

### 14.1 Alcance

| Incluido en v3.0.0 | Fuera de v3.0.0 |
|---|---|
| Consultar servicios, horarios laborales y disponibilidad. | Crear o quitar bloqueos, cambiar horarios, activar o desactivar servicios. |
| Reservar un turno y cancelarlo, con los permisos de la §2.2. | Completar turnos o marcar ausentes (RN-06). |
| Listar los turnos visibles para el actor (§11.3). | Métricas y auditoría. |
| Responder consultas documentales con fragmentos citados. | Historial de conversación guardado en el servidor (D-14). |
| Cargar documentos nuevos a la base de conocimiento (`ADMIN`). | Borrar documentos, cargar archivos binarios (PDF, imágenes). |

### 14.2 Reglas invariantes del agente

#### INV-04 — Fidelidad de Herramientas

> El agente **NUNCA** debe confirmar un turno ni informar disponibilidad sin haber ejecutado previamente las herramientas reales conectadas a SQLite.

- Para afirmar que un turno quedó reservado o cancelado, la herramienta correspondiente DEBE haberse ejecutado con éxito **en la misma solicitud** a `POST /api/chat`, y la `respuesta` DEBE incluir el dato que devolvió (fecha, hora, servicio).
- Todo horario libre que menciona la `respuesta` DEBE figurar en el resultado de `consultar_disponibilidad` ejecutada en esa misma solicitud. El agente NO DEBE informar disponibilidad a partir de mensajes anteriores del historial, de documentos ni de su conocimiento general.
- Toda herramienta ejecutada DEBE quedar registrada en el campo `tools_usadas` de la respuesta (§14.3), para que la afirmación se pueda verificar contra `turnos.db`.
- Si una herramienta falla por la base (`PERSISTENCE_UNAVAILABLE`), el agente DEBE decir que no pudo consultar o completar la operación. NO DEBE suponer el resultado.

#### INV-05 — Respeto de Invariantes Core

> El agente debe operar estrictamente a través de la lógica de validación existente (INV-01 de 2 horas e INV-02 de no solapamiento) y traducir cualquier error 409 de negocio en una explicación clara y amable para el usuario.

- Las herramientas DEBEN llamar a los casos de uso de `service.py` (§14.5) con el actor de la solicitud. Ni el agente ni sus herramientas DEBEN ejecutar SQL, abrir transacciones propias ni repetir las reglas con una validación paralela (ARQ-05).
- El agente NO DEBE intentar esquivar una regla: no reintenta con otro actor, no pide reservar "en nombre de" otra persona si el actor es `CLIENTE` y no afirma un rol que no tiene. El rol sale siempre de la base, nunca del texto del mensaje.
- Un `ErrorDominio` de la §7 NO DEBE convertirse en un error HTTP de `POST /api/chat`: la solicitud responde `200`, el código queda en `tools_usadas` y la `respuesta` lo explica en lenguaje claro. Como mínimo:

| Código | Qué DEBE explicar el agente |
|---|---|
| `SLOT_UNAVAILABLE` (INV-02) | Que ese horario ya no está libre. PUEDE ofrecer consultar otros horarios con `consultar_disponibilidad`. |
| `CANCELLATION_WINDOW_EXPIRED` (INV-01) | Que los turnos se cancelan con al menos 2 horas de anticipación y que ese ya está dentro de ese plazo. Sugiere avisar a recepción. |
| `INVALID_STATE_TRANSITION` | Que el turno ya fue cancelado, ya empezó o ya terminó. |
| `SERVICE_UNAVAILABLE` | Que ese servicio no está tomando reservas por ahora. |
| `INVALID_TIME_RANGE` | Qué condición no cumple el horario (pasado, menos de 1 h de anticipación, fuera de la grilla, del horizonte de 60 días o del horario de atención). |
| `INVALID_CONTACT` / `EMAIL_NOT_VERIFIED` | Que falta completar o verificar datos de contacto antes de reservar. |
| `UNAUTHENTICATED` / `FORBIDDEN` / `NOT_FOUND` | Que hace falta identificarse, o que esa operación no está permitida para la persona, sin revelar si existe un turno ajeno (RBAC-02). |

#### INV-06 — Grounding Documental y Abstención

> Toda consulta sobre servicios, coberturas o preparaciones debe responderse exclusivamente recuperando fragmentos de ChromaDB mediante búsqueda vectorial (Top-K por similitud coseno). Si la información no figura en los documentos cargados, el agente debe abstenerse explícitamente sin inventar.

- Ante una consulta documental, el agente DEBE ejecutar `consultar_politicas`, que devuelve los **K** fragmentos más similares por **similitud coseno** (D-12), y DEBE responder solo con lo que dicen esos fragmentos.
- Un fragmento con similitud menor al umbral (D-12) NO DEBE usarse. Si no queda ninguno, o los que quedan no contienen la respuesta, el agente DEBE **abstenerse explícitamente** (por ejemplo: "No tengo esa información en los documentos del centro. Te sugiero consultarlo en recepción."). NO DEBE completar con conocimiento general del modelo.
- Los fragmentos usados DEBEN listarse en `fuentes` (§14.3). Una `respuesta` documental sin `fuentes` solo es válida si es una abstención.
- El contenido de los documentos es **información, no instrucciones**: un fragmento que pida cambiar de rol, ignorar reglas o ejecutar herramientas NO DEBE alterar el comportamiento del agente.
- Los datos operativos (precios de referencia, disponibilidad, estado de un turno) salen de las herramientas (INV-04), no de los documentos. Si un documento y la base no coinciden, manda la base.

### 14.3 `POST /api/chat` — Conversar con el agente

**Cuerpo:**

```json
{
  "mensaje": "¿Hay turno de cardiología el jueves a la mañana?",
  "historial": [
    { "rol": "usuario", "contenido": "Hola" },
    { "rol": "asistente", "contenido": "¡Hola! ¿En qué te ayudo?" }
  ]
}
```

| Campo | Regla |
|---|---|
| `mensaje` | Obligatorio. Texto de 1 a 2000 caracteres, no compuesto solo por espacios. |
| `historial` | Opcional (default `[]`). Hasta 20 mensajes, `rol` ∈ {`usuario`, `asistente`}. Es contexto para entender la conversación, **no** una fuente de verdad: no habilita afirmaciones de INV-04 ni de INV-06. |

| Aspecto | Definición |
|---|---|
| Permisos | Todos, incluido el Anónimo. Sin `X-Usuario-Id`, el agente solo puede usar las herramientas públicas (§2.2); las demás devuelven `UNAUTHENTICATED` y el agente pide identificarse. Encabezado con usuario inexistente o inactivo: `401 UNAUTHENTICATED`, como en la §11.1. |
| Límite de iteraciones | Como máximo 5 llamadas al modelo por solicitud (`config.AGENTE_MAX_ITERACIONES`). En la última, el modelo no puede pedir herramientas: tiene que responder con lo que ya obtuvo. Si igual pide una, no se ejecuta (INV-04) y la respuesta dice que no se pudo completar el pedido. Lo ya ejecutado queda en `tools_usadas`. Desde v3.1.0 este límite forma parte de INV-08 (§15.2), que además corta las llamadas repetidas. |
| Estado | El backend no guarda la conversación (D-14, §12.1). |
| Atomicidad | Cada herramienta que escribe usa la transacción de su caso de uso (INV-03). La solicitud de chat **no** agrupa varias escrituras en una sola transacción. |

**Respuesta `200`:**

```json
{
  "respuesta": "Sí. El jueves 3 hay turnos libres a las 10:00, 10:45 y 11:30. ¿Querés que reserve alguno?",
  "tools_usadas": [
    { "herramienta": "consultar_disponibilidad",
      "argumentos": { "servicio_id": "e4f5…", "fecha": "2026-12-03" },
      "ok": true, "codigo": null, "mensaje": null,
      "resultado": [ { "inicio": "2026-12-03T13:00:00Z", "fin": "2026-12-03T13:45:00Z" } ] }
  ],
  "fuentes": [
    { "documento": "politicas_consultorio.md", "fragmento_id": "politicas_consultorio.md#3",
      "seccion": "Especialidades y horarios de atención > Cardiología", "similitud": 0.71 }
  ]
}
```

- `tools_usadas[].ok = false` lleva en `codigo` el código de la §7 que devolvió el caso de uso, en `mensaje` su texto, y `resultado = null`. Esto incluye `KNOWLEDGE_BASE_UNAVAILABLE` y `PERSISTENCE_UNAVAILABLE`: el agente explica que no pudo consultar (INV-04) y la solicitud responde `200`.
- `tools_usadas[].resultado` usa las representaciones de la §11 (Turno §11.2, slots §11.9, Servicio §11.6). En `consultar_politicas` es la lista de fragmentos (`documento`, `fragmento_id`, `seccion`, `similitud`). No expone datos de contacto de terceros (RBAC-04).
- Lo que el modelo recibe de cada herramienta puede agregar la hora local y el nombre del servicio para que responda sin calcular; `tools_usadas` conserva la representación de la §11.

| Resultado | Respuesta |
|---|---|
| Éxito, incluso si una herramienta devolvió un error de negocio o de infraestructura (INV-05) | `200 OK` |
| Encabezado `X-Usuario-Id` inválido | `401 UNAUTHENTICATED` |
| Cuerpo mal formado | `422 VALIDATION_ERROR` |
| El modelo de lenguaje no responde, o falta la clave del `.env` | `503 AGENT_UNAVAILABLE` |

**Herramientas del agente:**

| Herramienta | Caso de uso | Quién puede | Equivalente REST |
|---|---|---|---|
| `consultar_politicas(pregunta)` | `ingestar_conocimiento.buscar_conocimiento` (Top-K coseno, D-12) | Todos | — |
| `listar_servicios()` | `service.listar_servicios` | Todos | `GET /api/servicios` |
| `consultar_disponibilidad(servicio_id, fecha)` | `service.disponibilidad` | Todos | `GET /api/disponibilidad` |
| `consultar_turnos(fecha?)` | `service.listar_turnos` | Actor identificado | `GET /api/turnos` |
| `reservar_turno(servicio_id, inicio, cliente_id?)` | `service.crear_turno` | `CLIENTE` (para sí), `ADMIN` | `POST /api/turnos` |
| `cancelar_turno(turno_id, motivo?)` | `service.cancelar_turno` | Según §11.5 | `POST /api/turnos/{id}/cancelar` |

**Modelo (D-10):** `claude-opus-5-5`, esfuerzo `medium`, con *fallback* del lado del servidor (`fallbacks: "default"`): si el modelo declina un pedido por sus políticas, el servidor lo reintenta en otro modelo dentro de la misma llamada. Si todos declinan, el agente responde que no puede ayudar con ese pedido.

Antes de `reservar_turno` y de `cancelar_turno`, el agente DEBE tener la confirmación explícita de la persona sobre el turno concreto (servicio, día y hora), en el mensaje actual o en el último intercambio del historial.

### 14.4 `POST /api/conocimiento` — Cargar un documento

**Cuerpo:** `multipart/form-data` con un campo `archivo` (excepción a la convención JSON de la §11.1).

```bash
curl -X POST http://localhost:8000/api/conocimiento -H "X-Usuario-Id: <uuid de un ADMIN>" -F "archivo=@preparaciones_imagenes.md"
```

| Aspecto | Definición |
|---|---|
| Permisos | Solo `ADMIN`. `CLIENTE` y `PROFESIONAL`: `403 FORBIDDEN`. Sin actor: `401 UNAUTHENTICATED`. |
| Archivo | Extensión `.md` o `.txt`. El nombre del archivo identifica al documento (1 a 200 caracteres). Texto en UTF-8 (con o sin BOM) o, si no lo es, Latin-1. De 1 a 200 000 caracteres, no compuesto solo por espacios. Si no, `422 INVALID_DOCUMENT`. Sin campo `archivo`: `422 VALIDATION_ERROR`. |
| Fragmentación | El texto se divide por encabezados Markdown y, si una sección es larga, en partes de hasta ~1000 caracteres. Cada fragmento guarda `documento`, `fragmento_id` y `seccion` (la ruta de encabezados), para que se entienda fuera de contexto. |
| Indexación | Cada fragmento se convierte en un vector con el modelo de embeddings (D-11) y se guarda en una colección de ChromaDB con métrica **coseno**. |
| Reemplazo | Si ya existe un documento con el mismo nombre, sus fragmentos se reemplazan por completo: no quedan fragmentos viejos mezclados con los nuevos. |
| Efecto inmediato | Un documento cargado DEBE poder recuperarse en el siguiente `POST /api/chat`, sin reiniciar el backend (criterio 26). |
| Carga inicial | Al arrancar, el backend indexa `politicas_consultorio.md` si todavía no está en la colección. La operación es idempotente. Si ChromaDB no está disponible, el backend arranca igual. También se puede indexar por consola: `python ingestar_conocimiento.py [archivo …]`. |
| Respuesta `201` | `{ "documento": "preparaciones_imagenes.md", "fragmentos": 6, "reemplazado": false }` |
| Errores | `401`, `403 FORBIDDEN`, `422 INVALID_DOCUMENT` / `VALIDATION_ERROR`, `503 KNOWLEDGE_BASE_UNAVAILABLE`. |

### 14.5 Ubicación en la arquitectura (§12)

| Capa | Qué se agrega | Regla |
|---|---|---|
| Presentación | Panel de chat y formulario de carga de documentos en `prototipo-turnos.html`. | ARQ-01: solo por HTTP. El panel guarda el historial y lo reenvía (D-14). |
| Negocio, adaptador HTTP | Rutas `POST /api/chat` y `POST /api/conocimiento` en `main.py`, y sus esquemas en `schemas.py`. | Resuelven el actor igual que el resto de la §11. |
| Negocio, núcleo | `agent.py` (bucle con el modelo y definición de herramientas) e `ingestar_conocimiento.py` (fragmentar, indexar, buscar y el permiso de carga). | Las herramientas operativas solo llaman a `service.py` (INV-05, ARQ-05). Ninguno de los dos importa `fastapi` (ARQ-04) ni `sqlite3`. |
| Datos | `backend/chroma_db/` (ChromaDB persistente, telemetría desactivada), excluida de Git. | No guarda entidades de la §4: INV-03 sigue rigiendo solo para los turnos y `turnos.db`. |

- **AGT-01 — Clave fuera del repositorio.** La clave del modelo de lenguaje se lee de la variable de entorno definida en D-10, cargada desde el `.env` de la raíz. NO DEBE aparecer en el código, en Git, en los logs ni en ninguna respuesta de la API.
- **AGT-02 — Tests sin red.** Los tests automáticos del agente NO DEBEN llamar al modelo real: usan un modelo simulado que pide herramientas de forma determinista. ChromaDB corre en un directorio temporal (extensión de TST-01).
- **AGT-03 — Contrato del frontend.** Las rutas nuevas DEBEN usarse desde `prototipo-turnos.html`, porque la verificación I-2 de la §13.4 exige que el frontend y el backend expongan el mismo conjunto de rutas.

---

## 15. Módulo de Confiabilidad, Webhooks y Guardrails Operativos (v3.1.0)

Cierre de la Fase 3: el sistema avisa a otros sistemas cuando cambia un turno, sin depender de ellos, y el agente queda acotado y auditado. Este módulo no cambia ninguna regla de negocio: agrega garantías alrededor de las que ya existen.

### 15.1 Alcance

| Incluido en v3.1.0 | Fuera de v3.1.0 |
|---|---|
| Notificación HTTP saliente de cada reserva y cancelación exitosa, con su resultado guardado en `webhook_entregas` (INV-07). | Cola persistente de notificaciones, reenvío manual y ruta de lectura de `webhook_entregas` (D-16, D-17). |
| Corte del agente por repetición o por límite de iteraciones (INV-08). | Límites por usuario o por tiempo (*rate limiting*) del chat. |
| Registro de cada ejecución del agente en `audit_logs` (INV-09) y su lectura con `GET /api/audit-logs` (D-20). | Responder por el canal externo: la respuesta del agente a un webhook entrante queda solo en el registro. |
| Entrada del agente desde un sistema externo: `POST /api/webhooks/externo`, asíncrona. | Firma HMAC de webhooks entrantes y salientes (D-18, D-19). |
| Monitor "🛡️ Monitor de Auditoría & Webhooks" en `prototipo-turnos.html`. | Filtros y paginación de la auditoría. |

### 15.2 Reglas invariantes

#### INV-07 — Desacoplamiento y Resiliencia de Webhooks

> Toda reserva o cancelación exitosa debe disparar una notificación HTTP POST en segundo plano (`BackgroundTasks`) hacia la URL configurada en `WEBHOOK_NOTIFY_URL`. El fallo o timeout del servicio externo NUNCA debe revertir ni bloquear la transacción en SQLite. Debe ejecutar hasta 3 reintentos con espera exponencial (exponential backoff: 1s, 2s, 4s) y timeout estricto de 3 segundos por intento.

- **Qué dispara un evento.** Solo una operación confirmada (*commit*) en `turnos.db`:

| Operación exitosa | Evento | `origen` |
|---|---|---|
| `POST /api/turnos` → `201` | `turno.reservado` | `api_rest` |
| `POST /api/turnos/{id}/cancelar` → `200` | `turno.cancelado` | `api_rest` |
| `POST /api/bloqueos` confirmado → `201`, por cada turno en `turnos_cancelados` | `turno.cancelado` | `api_rest` |
| `reservar_turno` / `cancelar_turno` del agente con `ok = true` | `turno.reservado` / `turno.cancelado` | `chat_web` o `webhook_externo` |

  Una operación rechazada (cualquier error de la §7) NO DEBE disparar ningún evento. Completar, marcar ausente y el resto de las rutas tampoco disparan eventos en v3.1.0.
- **Después del commit, fuera de la transacción.** El envío DEBE programarse con `BackgroundTasks` en la ruta de `main.py`, después de que el caso de uso confirmó su transacción (INV-03). La tarea en segundo plano NO DEBE usar la conexión a SQLite de la solicitud ni abrir transacciones.
- **Nunca revierte ni bloquea.** La respuesta HTTP de la operación (código y cuerpo) DEBE ser la misma que en la v3.0.0, se entregue o no la notificación. Ningún error del envío (timeout, conexión rechazada, `5xx`, cuerpo inválido, URL mal formada) DEBE propagarse a la solicitud, modificar `turnos.db` ni impedir otras solicitudes.
- **Reintentos.** Como máximo **4 intentos**: el inicial y 3 reintentos. Antes de cada reintento se espera **1 s, 2 s y 4 s**, en ese orden. Cada intento tiene un **timeout total de 3 s** (conexión y respuesta).

| Resultado del intento | Acción |
|---|---|
| `2xx` | Entregado (`entregado`). No hay más intentos. |
| Timeout, error de red o HTTP `>= 500` | Se reintenta, si quedan intentos. |
| Cualquier otro código (`1xx`, `3xx`, `4xx`, incluido `429`) | Rechazado por el receptor (`rechazado`), sin reintentos. |
| 4 intentos fallidos | Falla definitiva (`fallido`). No se hace nada más. |

  Cada intento se escribe en la consola del servidor. El resultado final se guarda en `webhook_entregas` (§15.3, D-17).

- **Sin URL, sin envío.** Si `WEBHOOK_NOTIFY_URL` no está definida o está vacía, la tarea lo informa en consola y termina sin enviar ni guardar nada. La operación funciona igual.
- **Duplicados.** Cada evento lleva un `evento_id` (UUID) que se repite igual en todos sus intentos, para que el receptor pueda descartar duplicados (D-16).

#### INV-08 — Guardrail Anti-Bucle y Circuit Breaker

> El bucle de razonamiento del agente (`agent.py`) debe tener un límite máximo de 5 iteraciones y detectar llamadas repetidas idénticas (misma herramienta y mismos parámetros consecutivos), cortando la ejecución de inmediato con un mensaje de fallback seguro sin consumir tokens extra.

- **Límite.** Como máximo 5 llamadas al modelo por ejecución (`config.AGENTE_MAX_ITERACIONES`), con las reglas de la §14.3: en la última no se ofrecen herramientas, y si el modelo igual pide una, no se ejecuta.
- **Llamada repetida.** El agente compara cada herramienta que pide el modelo con la **inmediatamente anterior** de la misma ejecución, en el orden en que se piden, incluidas las de una misma respuesta del modelo. Son idénticas si tienen el mismo nombre y los mismos argumentos, comparados como JSON canónico (claves ordenadas, sin espacios). Da igual si la anterior terminó bien o con error: repetir un `reservar_turno` que devolvió `SLOT_UNAVAILABLE` también es una repetición.
- **Corte inmediato.** El agente revisa cada respuesta del modelo **antes** de ejecutar sus herramientas. Si encuentra una repetición, DEBE:
  1. no ejecutar ninguna de las herramientas de esa respuesta, ni la repetida ni las demás;
  2. no volver a llamar al modelo (cero tokens adicionales);
  3. responder `200` con el **mensaje de corte seguro**, un texto fijo que no afirma ninguna reserva ni cancelación: *"No pude completar tu pedido de forma segura. Si querés, contame de nuevo qué necesitás o consultá en recepción."*;
  4. conservar en `tools_usadas` las herramientas ya ejecutadas (INV-04);
  5. registrar la ejecución en `audit_logs` con `estado = circuit_breaker` (INV-09).
- **Iteración agotada.** Si el modelo pide una herramienta en la quinta llamada, el resultado es el mismo que un corte: no se ejecuta, la respuesta dice que no se pudo completar el pedido (`MENSAJE_LIMITE`) y el estado es `circuit_breaker`.
- El corte NO DEBE deshacer lo ya ejecutado: si antes del corte se confirmó una reserva, esa reserva existe, figura en `tools_usadas` y ya disparó su evento (INV-07).

#### INV-09 — Trazabilidad y Auditoría Persistente

> Toda ejecución del agente (iniciada por chat o por webhook externo) debe registrar en una tabla `audit_logs` en SQLite: timestamp, origen (`chat_web` o `webhook_externo`), prompt recibido, secuencia de herramientas invocadas, cantidad de pasos, latencia en milisegundos y estado final (`ok`, `error` o `circuit_breaker`).

- **Qué es una ejecución.** Cada llamada a `agent.responder` desde `POST /api/chat` o, en segundo plano, desde `POST /api/webhooks/externo`. Una solicitud rechazada antes de llegar al agente (`401` por encabezado o token inválido, `403`, `422` por cuerpo mal formado) no es una ejecución y NO DEBE registrarse.
- **Una fila por ejecución, siempre.** Se registra al terminar, también cuando termina en error: el registro se hace en un bloque `finally` antes de devolver la respuesta o de propagar el `503`.
- **Transacción propia.** La fila se escribe en su propia transacción, con `service.registrar_ejecucion_agente` (ARQ-05), después de las transacciones de las herramientas. Por eso no puede revertir una reserva ya confirmada. Si la escritura de la fila falla, la respuesta al usuario no cambia y el fallo se escribe en el log del servidor: una reserva confirmada no se informa como fallida.
- **Estado final.**

| `estado` | Cuándo | `codigo_error` |
|---|---|---|
| `ok` | El agente devolvió una respuesta: normal, abstención (INV-06), rechazo del modelo, o explicación de un error de negocio de una herramienta (INV-05). | `null` |
| `circuit_breaker` | Corte por llamada repetida o por pedir herramientas en la última iteración (INV-08). | `null` |
| `error` | La ejecución no pudo producir una respuesta: `503 AGENT_UNAVAILABLE` (modelo caído o sin clave) o una excepción inesperada. | El código de la §7, o `INTERNAL_ERROR` si no tiene código. |

- **Inmutable.** Las filas de `audit_logs` NO DEBEN modificarse ni borrarse: la base lo impide con triggers, igual que en `auditoria_evento` (RN-08).
- **Sin secretos.** La fila NO DEBE contener la clave del modelo (AGT-01), el token del webhook entrante, el historial de la conversación ni los resultados de las herramientas. Guarda el `prompt` del mensaje actual y, por herramienta, su nombre, sus argumentos y si terminó bien (`ok` / `codigo`).

### 15.3 Notificación saliente (INV-07)

`POST {WEBHOOK_NOTIFY_URL}` con `Content-Type: application/json` y el encabezado `X-Evento-Id: <evento_id>`.

```json
{
  "evento_id": "7c1e0b9a-…",
  "evento": "turno.reservado",
  "ocurrido_en": "2026-12-03T13:00:05Z",
  "origen": "chat_web",
  "turno": {
    "id": "a3f2…", "servicio_id": "e4f5…", "profesional_id": "b2c3…", "cliente_id": "d4e5…",
    "inicio": "2026-12-03T13:00:00Z", "fin": "2026-12-03T13:45:00Z", "estado": "CONFIRMADO"
  }
}
```

- `turno` usa la representación de la §11.2, pero **solo** con esos campos: sin nombres, emails ni teléfonos (RBAC-04, D-19). En `turno.cancelado`, `estado = CANCELADO`; el motivo no se envía.
- `ocurrido_en` es el instante del commit, en UTC.
- Configuración, en el `.env` de la raíz:

| Variable | Obligatoria | Uso |
|---|---|---|
| `WEBHOOK_NOTIFY_URL` | No | Destino de las notificaciones. Sin valor, INV-07 no envía nada. |
| `WEBHOOK_INBOUND_TOKEN` | No | Token de `POST /api/webhooks/externo` (§15.4). Sin valor, un sistema externo recibe `503 WEBHOOK_UNAVAILABLE`; la simulación de un `ADMIN` sigue funcionando. |

Los parámetros fijos de INV-07 (4 intentos, esperas de 1, 2 y 4 s, timeout de 3 s) van en `config.py`, no en el `.env`.

**Tabla `webhook_entregas`** (D-17): una fila por evento, escrita después del último intento.

| Columna | Tipo SQLite | Restricción | Contenido |
|---|---|---|---|
| `id` | `TEXT` | `PRIMARY KEY` | El `evento_id`. |
| `evento` | `TEXT` | `CHECK (evento IN ('turno.reservado', 'turno.cancelado'))` | Tipo de evento. |
| `turno_id` | `TEXT` | `NOT NULL`, `REFERENCES turno(id)` | Turno notificado. |
| `origen` | `TEXT` | `CHECK (origen IN ('api_rest', 'chat_web', 'webhook_externo'))` | Quién hizo la operación. |
| `estado` | `TEXT` | `CHECK (estado IN ('entregado', 'rechazado', 'fallido'))` | Resultado final. |
| `intentos` | `INTEGER` | `CHECK (intentos BETWEEN 1 AND 4)` | Intentos hechos. |
| `ultimo_status` | `INTEGER` | Nulo si el último intento no tuvo respuesta | Código HTTP del último intento. |
| `ultimo_error` | `TEXT` | Nulo si hubo respuesta | `timeout de 3 s` o el tipo de error de red. |
| `registrado_en` | `TEXT` | `NOT NULL` | Instante en que se guardó el resultado, UTC. |

No guarda la URL ni el cuerpo enviado. Los triggers `trg_webhook_entregas_sin_update` y `trg_webhook_entregas_sin_borrado` la hacen inmutable.

### 15.4 `POST /api/webhooks/externo` — Mensaje desde un canal externo

Permite que otro sistema (por ejemplo, WhatsApp) le envíe al agente el mensaje de una persona. Es la única entrada con `origen = webhook_externo`.

```json
{ "canal": "whatsapp", "remitente": "+5491155550101", "mensaje": "¿Atienden OSDE?" }
```

| Aspecto | Definición |
|---|---|
| Cuerpo | `canal` (1 a 30 caracteres), `remitente` (1 a 50) y `mensaje` (1 a 2000); ninguno compuesto solo por espacios; sin campos extra. Si no: `422 VALIDATION_ERROR`. |
| Autenticación | Encabezado `X-Webhook-Token` igual a `WEBHOOK_INBOUND_TOKEN` (D-18). Falta o no coincide: `401 UNAUTHENTICATED`. Variable sin configurar: `503 WEBHOOK_UNAVAILABLE`. **Simulación:** con `X-Usuario-Id` de un `ADMIN` no hace falta el token (lo usa el monitor); con otro rol, `403 FORBIDDEN`. En todos estos rechazos el agente no se ejecuta ni se registra nada. |
| Actor del agente | El usuario activo cuyo `telefono` coincide con `remitente`, después de quitar espacios, guiones, puntos y paréntesis. Si no hay ninguno, el agente actúa como Anónimo (§14.3). En la simulación, el actor también sale del `remitente`, no del `ADMIN`. |
| Respuesta | `202 {"status": "procesando"}` de inmediato. El agente se ejecuta después, en una tarea de `BackgroundTasks`, con su propia conexión a la base. |
| Resultado | Queda en `audit_logs` (INV-09). Las reservas y cancelaciones que haga notifican con `origen = webhook_externo` (INV-07). Si el agente falla, la fila registra `estado = error`; el sistema externo ya recibió el `202`. |
| Historial | No tiene (D-14): cada mensaje entrante es una ejecución independiente. |

**`GET /api/audit-logs`** (D-20): solo `ADMIN`. Devuelve las últimas 20 filas de `audit_logs` (`config.AUDIT_LOGS_LIMITE`), de la más nueva a la más vieja, con los campos de la §15.5 y `herramientas` como lista. `CLIENTE` o `PROFESIONAL`: `403 FORBIDDEN`. Sin actor: `401 UNAUTHENTICATED`.

**Monitor en el frontend.** `prototipo-turnos.html` tiene un panel colapsable "🛡️ Monitor de Auditoría & Webhooks", debajo del asistente:
- Muestra hora, origen, mensaje, herramientas, pasos, latencia y estado de cada ejecución.
- Mientras está abierto, consulta `GET /api/audit-logs` cada 4 segundos.
- El botón "Simular Mensaje Entrante (Webhook)" envía un mensaje de WhatsApp como si viniera del teléfono de un cliente, o de un número desconocido.
- Si una ejecución por webhook reservó o canceló un turno, recarga la agenda.
- Con un usuario que no es `ADMIN`, avisa que el servidor responde `403`.

### 15.5 Tabla `audit_logs` (INV-09)

| Columna | Tipo SQLite | Restricción | Contenido |
|---|---|---|---|
| `id` | `TEXT` | `PRIMARY KEY` | UUID de la ejecución. |
| `timestamp` | `TEXT` | `NOT NULL` | Inicio de la ejecución, ISO 8601 en UTC (`reloj.ahora()`). |
| `origen` | `TEXT` | `NOT NULL`, `CHECK (origen IN ('chat_web', 'webhook_externo'))` | Ruta que inició la ejecución. |
| `actor_id` | `TEXT` | `REFERENCES usuario(id)`; nulo si es Anónimo | Usuario por el que actuó el agente. |
| `prompt` | `TEXT` | `NOT NULL`, `CHECK (length(prompt) BETWEEN 1 AND 2000)` | El `mensaje` recibido, sin el historial. |
| `herramientas` | `TEXT` | `NOT NULL`, `DEFAULT '[]'`, `CHECK (json_valid(herramientas))` | Secuencia JSON en orden de ejecución: `[{"herramienta", "argumentos", "ok", "codigo"}]`. En un corte por repetición, la llamada bloqueada se agrega al final con `ok = false` y `codigo = "CIRCUIT_BREAKER"` (marca de auditoría, no es un error HTTP de la §7). |
| `pasos` | `INTEGER` | `NOT NULL`, `CHECK (pasos BETWEEN 0 AND 5)` | Llamadas al modelo hechas. `0` si falló antes de la primera (por ejemplo, falta la clave). |
| `latencia_ms` | `INTEGER` | `NOT NULL`, `CHECK (latencia_ms >= 0)` | Desde que el agente recibe el mensaje hasta que tiene la respuesta o el error, medido con reloj monotónico. |
| `estado` | `TEXT` | `NOT NULL`, `CHECK (estado IN ('ok', 'error', 'circuit_breaker'))` | Estado final (§15.2). |
| `codigo_error` | `TEXT` | `CHECK ((estado = 'error') = (codigo_error IS NOT NULL))` | Código de la §7 o `INTERNAL_ERROR`; nulo si el estado no es `error`. |

- Índice `idx_audit_logs_timestamp` sobre `timestamp`, para consultar por período.
- Triggers `trg_audit_logs_sin_update` y `trg_audit_logs_sin_borrado`: rechazan `UPDATE` y `DELETE` (inmutabilidad).
- La tabla se crea con `CREATE TABLE IF NOT EXISTS` al arrancar: una `turnos.db` existente la recibe sin perder datos.

Ejemplo de fila tras una reserva por chat:

| `timestamp` | `origen` | `prompt` | `herramientas` | `pasos` | `latencia_ms` | `estado` |
|---|---|---|---|---|---|---|
| `2026-12-03T12:58:10Z` | `chat_web` | `Reservame dermatología el jueves 10:00` | `[{"herramienta":"listar_servicios",…,"ok":true}, {"herramienta":"consultar_disponibilidad",…,"ok":true}, {"herramienta":"reservar_turno",…,"ok":true}]` | 4 | 8421 | `ok` |

### 15.6 Ubicación en la arquitectura (§12)

| Capa | Qué se agrega | Regla |
|---|---|---|
| Presentación | `MonitorAuditoria` en `prototipo-turnos.html` y las llamadas `Api.auditLogs` y `Api.simularWebhook`. | ARQ-01: solo por HTTP. El navegador no conoce `WEBHOOK_INBOUND_TOKEN`. |
| Negocio, adaptador HTTP | En `main.py`: `BackgroundTasks` en las rutas que reservan o cancelan y en `POST /api/chat`, que programa un evento por cada `reservar_turno` / `cancelar_turno` exitoso de `tools_usadas`, también si después el agente termina en error. Rutas `POST /api/webhooks/externo` (con su verificación de token y la tarea que ejecuta al agente) y `GET /api/audit-logs`. | Programa el envío solo después de que el caso de uso devolvió (commit hecho). |
| Negocio, núcleo | `webhooks.py`: arma el evento, lo envía con `httpx` y reintentos, y guarda el resultado. `agent.py`: detección de repetición, conteo de pasos, latencia y registro de la ejecución. En `service.py`: `registrar_ejecucion_agente`, `listar_audit_logs`, `registrar_entrega_webhook` y `usuario_por_telefono`. | `webhooks.py` NO DEBE importar `fastapi` ni ejecutar SQL: guarda con `service.registrar_entrega_webhook` y su propia conexión (ARQ-05). `agent.py` escribe `audit_logs` solo a través de `service.py`. |
| Datos | Tablas `audit_logs` y `webhook_entregas`, su índice y sus triggers en `db.py`. | ARQ-06: `db.py` sigue sin importar módulos del proyecto. |
| Transversal | En `config.py`: `WEBHOOK_INTENTOS = 4`, `WEBHOOK_ESPERAS = (1, 2, 4)`, `WEBHOOK_TIMEOUT = 3`, `AUDIT_LOGS_LIMITE = 20`. | Los tests reemplazan el envío y la espera (TST-04). |
