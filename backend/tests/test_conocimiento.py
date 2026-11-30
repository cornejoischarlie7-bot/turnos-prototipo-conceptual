"""Base de conocimiento (spec.md §14.4, INV-06, criterio 27): fragmentar, indexar, buscar y POST /api/conocimiento.

ChromaDB corre en una carpeta temporal y los embeddings son deterministas, sin red (conftest, AGT-02).
"""
import pytest

import config
import ingestar_conocimiento as kb
from domain import ErrorDominio
from tests.conftest import como

PREPARACIONES = """# Preparaciones para estudios

## Ecografía abdominal

Ayuno de 8 horas antes del estudio. Se puede tomar agua.

## Resonancia magnética

Retirar objetos metálicos. Avisar si tiene marcapasos.
"""


def _subir(api, nombre, contenido: bytes, quien="admin"):
    headers = como(quien) if quien else {}
    return api.post("/api/conocimiento", files={"archivo": (nombre, contenido, "text/markdown")}, headers=headers)


def _fragmentos_de(documento: str) -> list[str]:
    return kb._coleccion().get(where={"documento": documento})["ids"]


# ---------------------------------------------------------------- fragmentación
def test_fragmenta_por_secciones_con_la_ruta_de_encabezados():
    frags = kb.fragmentar(PREPARACIONES, "prep.md")
    assert [f["seccion"] for f in frags] == ["Ecografía abdominal", "Resonancia magnética"]
    assert [f["fragmento_id"] for f in frags] == ["prep.md#1", "prep.md#2"]
    assert frags[0]["texto"].startswith("Ecografía abdominal\n\nAyuno de 8 horas")


def test_el_documento_base_se_divide_en_sus_secciones():
    frags = kb.fragmentar(config.DOCUMENTO_BASE.read_text(encoding="utf-8"), "politicas_consultorio.md")
    secciones = [f["seccion"] for f in frags]
    assert "Especialidades y horarios de atención > Cardiología" in secciones
    assert "Política de cancelación" in secciones
    assert all(len(f["texto"]) <= config.FRAGMENTO_MAX for f in frags)


def test_una_seccion_larga_se_parte_sin_superar_el_maximo():
    parrafos = "\n\n".join(f"Párrafo {i}. " + "Texto de relleno para la prueba. " * 12 for i in range(10))
    frags = kb.fragmentar(f"## Larga\n\n{parrafos}", "larga.md")
    assert len(frags) > 1
    assert all(len(f["texto"]) <= config.FRAGMENTO_MAX and f["seccion"] == "Larga" for f in frags)


def test_texto_plano_sin_encabezados_y_bloques_de_codigo():
    frags = kb.fragmentar("Línea uno.\n\nLínea dos.", "notas.txt")
    assert [f["seccion"] for f in frags] == ["notas.txt"]
    frags = kb.fragmentar("## A\n\n```\n# esto no es un encabezado\n```\n", "codigo.md")
    assert [f["seccion"] for f in frags] == ["A"]


# ---------------------------------------------------------------- indexar y buscar (INV-06)
def test_busqueda_top_k_por_similitud_coseno():
    kb.indexar_archivo(config.DOCUMENTO_BASE)
    resultados = kb.buscar_conocimiento("¿Atienden afiliados de Galeno?", top_k=3)
    assert len(resultados) == 3
    assert resultados[0]["seccion"] == "Obras sociales y prepagas aceptadas"
    sims = [r["similitud"] for r in resultados]
    assert sims == sorted(sims, reverse=True)
    assert all(r["similitud"] == pytest.approx(1 - r["distancia"], abs=1e-3) for r in resultados)
    assert set(resultados[0]) == {"documento", "fragmento_id", "seccion", "texto", "distancia", "similitud"}


def test_el_umbral_descarta_lo_que_no_se_parece():
    kb.indexar_texto(PREPARACIONES, "prep.md")
    assert kb.buscar_conocimiento("ecografía ayuno", top_k=3, umbral=0.2)
    assert kb.buscar_conocimiento("zzz qqq xxx", top_k=3, umbral=0.2) == []


def test_coleccion_vacia_o_pregunta_vacia_no_devuelven_nada():
    assert kb.buscar_conocimiento("¿Atienden Galeno?") == []
    kb.indexar_texto(PREPARACIONES, "prep.md")
    assert kb.buscar_conocimiento("   ") == []


def test_reindexar_reemplaza_el_documento_completo():
    assert kb.indexar_texto(PREPARACIONES, "prep.md") == {"documento": "prep.md", "fragmentos": 2, "reemplazado": False}
    kb.indexar_archivo(config.DOCUMENTO_BASE)
    r = kb.indexar_texto("## Solo una sección\n\nTexto nuevo.", "prep.md")
    assert r == {"documento": "prep.md", "fragmentos": 1, "reemplazado": True}
    assert _fragmentos_de("prep.md") == ["prep.md#1"]                       # no quedan fragmentos viejos
    assert len(_fragmentos_de("politicas_consultorio.md")) > 1               # los otros documentos no cambian


def test_carga_inicial_idempotente():
    assert kb.asegurar_documento_base()["documento"] == "politicas_consultorio.md"
    assert kb.asegurar_documento_base() is None


@pytest.mark.parametrize("texto", ["", "   \n\n  ", "x" * (config.DOCUMENTO_MAX + 1)])
def test_documento_vacio_o_demasiado_grande(texto):
    with pytest.raises(ErrorDominio) as e:
        kb.indexar_texto(texto, "malo.md")
    assert e.value.codigo == "INVALID_DOCUMENT"


def test_falla_del_modelo_de_embeddings_es_knowledge_base_unavailable(monkeypatch):
    def roto(_):
        raise RuntimeError("sin modelo")
    monkeypatch.setattr(kb, "_embeber", roto)
    with pytest.raises(ErrorDominio) as e:
        kb.indexar_texto(PREPARACIONES, "prep.md")
    assert e.value.codigo == "KNOWLEDGE_BASE_UNAVAILABLE"


def test_consola_indexa_el_documento_base_por_defecto(capsys):
    assert kb._main([]) == 0
    assert "politicas_consultorio.md" in capsys.readouterr().out
    assert len(_fragmentos_de("politicas_consultorio.md")) > 1


# ---------------------------------------------------------------- POST /api/conocimiento (§14.4)
def test_admin_carga_un_md_y_queda_disponible_sin_reiniciar(api):
    r = _subir(api, "preparaciones_imagenes.md", PREPARACIONES.encode("utf-8"))
    assert r.status_code == 201, r.text
    assert r.json() == {"documento": "preparaciones_imagenes.md", "fragmentos": 2, "reemplazado": False}
    encontrados = kb.buscar_conocimiento("¿Cómo me preparo para una ecografía?", top_k=1)
    assert encontrados[0]["documento"] == "preparaciones_imagenes.md" and "Ayuno" in encontrados[0]["texto"]

    r = _subir(api, "preparaciones_imagenes.md", PREPARACIONES.encode("utf-8"))
    assert r.status_code == 201 and r.json()["reemplazado"] is True


def test_acepta_txt_en_latin1(api):
    r = _subir(api, "horarios.txt", "Atención de lunes a viernes. Dirección: Avenida Siempreviva 742.".encode("latin-1"))
    assert r.status_code == 201 and r.json()["fragmentos"] == 1
    assert "Dirección" in kb.buscar_conocimiento("dirección", top_k=1)[0]["texto"]


@pytest.mark.parametrize("quien, status, codigo", [("c1", 403, "FORBIDDEN"), ("p1", 403, "FORBIDDEN"),
                                                    (None, 401, "UNAUTHENTICATED")])
def test_criterio_27_solo_admin_carga_documentos(api, quien, status, codigo):
    r = _subir(api, "prep.md", PREPARACIONES.encode("utf-8"), quien=quien)
    assert r.status_code == status and r.json()["error"]["codigo"] == codigo
    assert _fragmentos_de("prep.md") == []                                     # la colección no cambia


@pytest.mark.parametrize("nombre, contenido", [("estudio.pdf", b"%PDF-1.7"), ("vacio.md", b""), ("blanco.txt", b"  \n ")])
def test_archivo_invalido_es_invalid_document(api, nombre, contenido):
    r = _subir(api, nombre, contenido)
    assert r.status_code == 422 and r.json()["error"]["codigo"] == "INVALID_DOCUMENT"


def test_sin_archivo_es_validation_error(api):
    r = api.post("/api/conocimiento", headers=como("admin"))
    assert r.status_code == 422 and r.json()["error"]["codigo"] == "VALIDATION_ERROR"


def test_base_de_conocimiento_caida_es_503(api, monkeypatch):
    def caida():
        raise RuntimeError("chroma no responde")
    monkeypatch.setattr(kb, "_coleccion", caida)
    r = _subir(api, "prep.md", PREPARACIONES.encode("utf-8"))
    assert r.status_code == 503 and r.json()["error"]["codigo"] == "KNOWLEDGE_BASE_UNAVAILABLE"
