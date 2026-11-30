"""Base de conocimiento del agente: fragmentar, indexar y buscar en ChromaDB (spec.md §14.4, INV-06).

Se usa desde FastAPI (`POST /api/conocimiento` y la herramienta `consultar_politicas` del agente)
y también por consola:

    python ingestar_conocimiento.py                      # indexa politicas_consultorio.md
    python ingestar_conocimiento.py otro.md notas.txt    # indexa esos archivos
    python ingestar_conocimiento.py --buscar "¿Atienden Galeno?"

La colección vive en `backend/chroma_db/` (excluida de Git) y usa similitud coseno.
Los vectores los calcula `_embeber`, con el modelo local de ChromaDB (all-MiniLM-L6-v2, D-11).
La primera vez lo descarga (~80 MB); después funciona sin red.
No guarda entidades de la §4: INV-03 sigue rigiendo solo para `turnos.db`.
"""
import re
import sys
import threading
from pathlib import Path

import config
from domain import ErrorDominio

_lock = threading.Lock()      # borrar + agregar un documento no se intercala con otra carga
_modelo = None

_ENCABEZADO = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


# ---------------------------------------------------------------- fragmentación
def fragmentar(texto: str, documento: str) -> list[dict]:
    """Divide un texto Markdown o plano en fragmentos por sección y, dentro de cada sección, por párrafos.

    Cada fragmento lleva la ruta de encabezados (`seccion`) al principio de su texto, para que se entienda
    fuera de contexto y para que la búsqueda vectorial tenga en cuenta de qué sección viene.
    Una sección larga se parte en piezas de hasta `config.FRAGMENTO_MAX` caracteres sin cortar párrafos.
    """
    secciones: list[tuple[str, str]] = []
    ruta: list[tuple[int, str]] = []
    titulo_doc = ""
    lineas: list[str] = []
    en_codigo = False

    def cerrar() -> None:
        cuerpo = "\n".join(lineas).strip()
        if cuerpo:
            nombre = " > ".join(t for n, t in ruta if n > 1) or titulo_doc or documento
            secciones.append((nombre, cuerpo))

    for linea in texto.replace("\r\n", "\n").split("\n"):
        if linea.lstrip().startswith("```"):
            en_codigo = not en_codigo
        m = None if en_codigo else _ENCABEZADO.match(linea)
        if m:
            cerrar()
            lineas = []
            nivel, titulo = len(m.group(1)), m.group(2).strip()
            if nivel == 1 and not titulo_doc:
                titulo_doc = titulo
            ruta = [(n, t) for n, t in ruta if n < nivel] + [(nivel, titulo)]
        else:
            lineas.append(linea)
    cerrar()

    fragmentos = []
    for seccion, cuerpo in secciones:
        for parte in _agrupar(re.split(r"\n\s*\n", cuerpo), config.FRAGMENTO_MAX - len(seccion) - 2):
            fragmentos.append({"documento": documento, "fragmento_id": f"{documento}#{len(fragmentos) + 1}",
                               "seccion": seccion, "texto": f"{seccion}\n\n{parte}"})
    return fragmentos


def _agrupar(parrafos: list[str], maximo: int) -> list[str]:
    """Junta párrafos consecutivos mientras entren en `maximo`; un párrafo más largo se corta por oraciones."""
    maximo = max(maximo, 200)
    piezas: list[str] = []
    for p in (p.strip() for p in parrafos):
        if not p:
            continue
        for trozo in _cortar(p, maximo):
            if piezas and len(piezas[-1]) + 2 + len(trozo) <= maximo:
                piezas[-1] += "\n\n" + trozo
            else:
                piezas.append(trozo)
    return piezas


def _cortar(parrafo: str, maximo: int) -> list[str]:
    if len(parrafo) <= maximo:
        return [parrafo]
    trozos, actual = [], ""
    for oracion in re.split(r"(?<=[.!?:;])\s+|\n", parrafo):
        while len(oracion) > maximo:                         # oración sin cortes naturales
            trozos.append(oracion[:maximo])
            oracion = oracion[maximo:]
        if actual and len(actual) + 1 + len(oracion) > maximo:
            trozos.append(actual)
            actual = oracion
        else:
            actual = f"{actual} {oracion}".strip()
    if actual:
        trozos.append(actual)
    return trozos


# ---------------------------------------------------------------- ChromaDB
def _embeber(textos: list[str]) -> list[list[float]]:
    """Vectores de los textos con el modelo local de ChromaDB. Los tests lo reemplazan (AGT-02)."""
    global _modelo
    if _modelo is None:
        from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
        _modelo = DefaultEmbeddingFunction()
    return [[float(x) for x in v] for v in _modelo(textos)]


def _coleccion():
    import chromadb
    from chromadb.config import Settings

    cliente = chromadb.PersistentClient(path=str(config.CHROMA_PATH),
                                        settings=Settings(anonymized_telemetry=False))   # sin envíos a terceros
    return cliente.get_or_create_collection(config.CHROMA_COLECCION, embedding_function=None,
                                            configuration={"hnsw": {"space": "cosine"}})


def _no_disponible(e: Exception) -> ErrorDominio:
    return ErrorDominio("KNOWLEDGE_BASE_UNAVAILABLE",
                        f"No se pudo acceder a la base de conocimiento ({type(e).__name__}).")


# ---------------------------------------------------------------- indexar
def indexar_texto(texto: str, documento: str) -> dict:
    """Indexa (o reemplaza por completo) un documento. Devuelve `{documento, fragmentos, reemplazado}`."""
    documento = Path(documento or "").name.strip()
    if not 1 <= len(documento) <= 200:
        raise ErrorDominio("INVALID_DOCUMENT", "El documento necesita un nombre de 1 a 200 caracteres.")
    if not texto or not texto.strip():
        raise ErrorDominio("INVALID_DOCUMENT", "El documento está vacío.")
    if len(texto) > config.DOCUMENTO_MAX:
        raise ErrorDominio("INVALID_DOCUMENT", f"El documento supera los {config.DOCUMENTO_MAX} caracteres.")
    fragmentos = fragmentar(texto, documento)
    if not fragmentos:
        raise ErrorDominio("INVALID_DOCUMENT", "El documento no tiene texto utilizable.")

    try:
        vectores = _embeber([f["texto"] for f in fragmentos])
        with _lock:
            col = _coleccion()
            reemplazado = bool(col.get(where={"documento": documento}, limit=1)["ids"])
            if reemplazado:
                col.delete(where={"documento": documento})
            col.add(ids=[f["fragmento_id"] for f in fragmentos],
                    documents=[f["texto"] for f in fragmentos],
                    embeddings=vectores,
                    metadatas=[{"documento": documento, "seccion": f["seccion"]} for f in fragmentos])
    except ErrorDominio:
        raise
    except Exception as e:
        raise _no_disponible(e) from e
    return {"documento": documento, "fragmentos": len(fragmentos), "reemplazado": reemplazado}


def leer_texto(contenido: bytes) -> str:
    """Bytes de un .md / .txt a texto. UTF-8 (con o sin BOM); si no lo es, Latin-1 (Windows)."""
    try:
        return contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        return contenido.decode("latin-1")


def indexar_archivo(ruta: str | Path) -> dict:
    ruta = Path(ruta)
    if ruta.suffix.lower() not in config.EXTENSIONES_DOCUMENTO:
        raise ErrorDominio("INVALID_DOCUMENT", "Solo se aceptan archivos .md o .txt.")
    return indexar_texto(leer_texto(ruta.read_bytes()), ruta.name)


def cargar_documento(actor, nombre_archivo: str | None, contenido: bytes) -> dict:
    """Caso de uso de `POST /api/conocimiento` (§14.4): solo un ADMIN carga documentos (RBAC-01)."""
    if actor["rol"] != "ADMIN":
        raise ErrorDominio("FORBIDDEN", "Solo un administrador puede cargar documentos a la base de conocimiento.")
    nombre = Path(nombre_archivo or "").name
    if Path(nombre).suffix.lower() not in config.EXTENSIONES_DOCUMENTO:
        raise ErrorDominio("INVALID_DOCUMENT", "Solo se aceptan archivos .md o .txt.")
    if len(contenido) > config.DOCUMENTO_MAX * 4:                  # hasta 4 bytes por carácter en UTF-8
        raise ErrorDominio("INVALID_DOCUMENT", f"El documento supera los {config.DOCUMENTO_MAX} caracteres.")
    return indexar_texto(leer_texto(contenido), nombre)


def asegurar_documento_base() -> dict | None:
    """Carga inicial idempotente (§14.4): indexa politicas_consultorio.md si todavía no está en la colección."""
    try:
        presente = bool(_coleccion().get(where={"documento": config.DOCUMENTO_BASE.name}, limit=1)["ids"])
    except Exception as e:
        raise _no_disponible(e) from e
    if presente or not config.DOCUMENTO_BASE.exists():
        return None
    return indexar_archivo(config.DOCUMENTO_BASE)


# ---------------------------------------------------------------- buscar
def buscar_conocimiento(pregunta: str, top_k: int = config.TOP_K, umbral: float | None = None) -> list[dict]:
    """Los `top_k` fragmentos más similares a la pregunta (similitud coseno), del más al menos parecido.

    Cada resultado: `{documento, fragmento_id, seccion, texto, distancia, similitud}`, con
    `similitud = 1 - distancia`. Con `umbral`, descarta los fragmentos menos similares que ese valor (INV-06).
    """
    if not pregunta or not pregunta.strip():
        return []
    try:
        col = _coleccion()
        if col.count() == 0:
            return []
        r = col.query(query_embeddings=_embeber([pregunta.strip()]), n_results=max(1, top_k),
                      include=["documents", "metadatas", "distances"])
    except Exception as e:
        raise _no_disponible(e) from e
    resultados = []
    for fid, texto, meta, dist in zip(r["ids"][0], r["documents"][0], r["metadatas"][0], r["distances"][0]):
        similitud = round(1 - float(dist), 4)
        if umbral is None or similitud >= umbral:
            resultados.append({"documento": meta["documento"], "fragmento_id": fid, "seccion": meta.get("seccion", ""),
                               "texto": texto, "distancia": round(float(dist), 4), "similitud": similitud})
    return resultados


# ---------------------------------------------------------------- consola
def _main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if argv[:1] == ["--buscar"]:
        pregunta = " ".join(argv[1:])
        for r in buscar_conocimiento(pregunta):
            marca = "✓" if r["similitud"] >= config.UMBRAL_SIMILITUD else "·"
            print(f"{marca} {r['similitud']:.3f}  {r['fragmento_id']}  [{r['seccion']}]")
        print(f"(✓ = supera el umbral {config.UMBRAL_SIMILITUD} y el agente puede usarlo)")
        return 0
    for archivo in argv or [config.DOCUMENTO_BASE]:
        try:
            r = indexar_archivo(archivo)
        except (ErrorDominio, OSError) as e:
            print(f"✗ {archivo}: {getattr(e, 'mensaje', e)}")
            return 1
        print(f"✓ {r['documento']}: {r['fragmentos']} fragmentos{' (reemplazó la versión anterior)' if r['reemplazado'] else ''}")
    print(f"Colección '{config.CHROMA_COLECCION}' en {config.CHROMA_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
