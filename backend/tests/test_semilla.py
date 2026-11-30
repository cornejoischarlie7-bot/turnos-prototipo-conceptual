"""spec.md D-13: la semilla ofrece lo que informa politicas_consultorio.md.

El agente (spec §14) responde con el documento (INV-06) y reserva con la base (INV-04).
Si los dos no coinciden, el agente informa especialidades u horarios que no puede reservar.
Se verifica por HTTP, contra la semilla cargada en una base temporal (TST-01).
"""
import re
from pathlib import Path

import pytest

DOC = (Path(__file__).resolve().parents[2] / "politicas_consultorio.md").read_text(encoding="utf-8")


def _especialidades_del_documento() -> dict[str, list[tuple[str, str]]]:
    """{especialidad: [(hora_inicio, hora_fin), …]} según la sección de especialidades y horarios."""
    seccion = re.search(r"^## Especialidades y horarios de atención\n(.*?)(?=^## |\Z)", DOC, re.M | re.S)
    assert seccion, "Falta la sección de especialidades en politicas_consultorio.md"
    resultado = {}
    for nombre, cuerpo in re.findall(r"^### (.+?)\n(.*?)(?=^### |\Z)", seccion.group(1), re.M | re.S):
        linea = re.search(r"Horario: lunes a viernes (.+)", cuerpo)
        assert linea, f"{nombre}: falta la línea 'Horario: lunes a viernes …'"
        resultado[nombre.strip()] = re.findall(r"\*\*(\d\d:\d\d) a (\d\d:\d\d)\*\*", linea.group(1))
    return resultado


ESPECIALIDADES = _especialidades_del_documento()


def _especialidad(servicio: dict) -> str:
    # La descripción de cada servicio empieza con su especialidad (seed.py, D-13).
    return servicio["descripcion"].split(".", 1)[0]


def test_el_documento_define_las_tres_especialidades():
    assert ESPECIALIDADES == {
        "Clínica Médica": [("09:00", "13:00"), ("14:00", "18:00")],
        "Cardiología": [("10:00", "14:00"), ("15:00", "19:00")],
        "Dermatología": [("09:00", "13:00")],
    }


def test_cada_servicio_pertenece_a_una_especialidad_del_documento(api):
    servicios = api.get("/api/servicios").json()
    por_especialidad = {}
    for s in servicios:
        por_especialidad.setdefault(_especialidad(s), []).append(s)
    assert set(por_especialidad) == set(ESPECIALIDADES)
    assert all(s["activo"] for s in servicios)


@pytest.mark.parametrize("especialidad", sorted(ESPECIALIDADES))
def test_horario_del_profesional_coincide_con_el_documento(api, especialidad):
    servicios = [s for s in api.get("/api/servicios").json() if _especialidad(s) == especialidad]
    profesionales = {s["profesional_id"] for s in servicios}
    assert len(profesionales) == 1, f"{especialidad}: la atiende más de un profesional"

    franjas = api.get("/api/horarios", params={"profesional_id": profesionales.pop()}).json()
    por_dia = {}
    for f in franjas:
        por_dia.setdefault(f["dia_semana"], []).append((f["hora_inicio"], f["hora_fin"]))
    # Lunes (1) a viernes (5), con las mismas franjas que dice el documento.
    assert sorted(por_dia) == [1, 2, 3, 4, 5]
    assert all(sorted(rangos) == ESPECIALIDADES[especialidad] for rangos in por_dia.values())


def test_el_documento_no_trae_preparaciones_de_imagenes():
    # Precondición del criterio 26 (§8): la preparación de estudios por imágenes se carga en vivo
    # con POST /api/conocimiento. Si ya estuviera en el documento base, la prueba de abstención no valdría.
    encontrados = re.findall(r"ecograf|resonanc|tomograf|radiograf|mamograf|preparaci", DOC, re.I)
    assert not encontrados, f"politicas_consultorio.md menciona: {sorted(set(encontrados))}"
