from pathlib import Path

try:
    import chromadb
    from chromadb.utils import embedding_functions
except (ImportError, Exception):
    chromadb = None
    embedding_functions = None

BASE_DIR = Path(__file__).resolve().parent.parent.parent
CHROMA_DIR = BASE_DIR / "data" / "chroma_db"

_coleccion = None

def obtener_coleccion():
    """Conecta a la base vectorial de ChromaDB existente usando una instancia en caché."""
    global _coleccion
    if chromadb is None:
        return None
    if _coleccion is None:
        try:
            client = chromadb.PersistentClient(path=str(CHROMA_DIR))
            emb_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
                model_name="paraphrase-multilingual-MiniLM-L12-v2"
            )
            _coleccion = client.get_or_create_collection(
                name="equigrup_documentacion",
                embedding_function=emb_fn,
                metadata={"hnsw:space": "cosine"}
            )
        except Exception as e:
            print(f"[RAG] Nota ChromaDB: {e}")
            return None
    return _coleccion

def buscar_contexto(consulta: str, n_resultados: int = 4) -> list[dict]:
    """
    Busca los fragmentos más relevantes para una consulta dada.
    """
    if not CHROMA_DIR.exists():
        print("⚠️ Advertencia: No existe la base de ChromaDB. Ejecuta indexar_documentos.py primero.")
        return []

    coleccion = obtener_coleccion()
    if not coleccion:
        return []
    
    try:
        disponibles = coleccion.count()
        if disponibles == 0:
            return []
        resultados = coleccion.query(
            query_texts=[consulta],
            n_results=max(1, min(n_resultados, disponibles))
        )
    except Exception as e:
        print(f"[RAG] No se pudo consultar ChromaDB: {e}")
        return []

    fragmentos_recuperados = []
    
    if resultados and "documents" in resultados and resultados["documents"]:
        docs = resultados["documents"][0]
        metas = (resultados.get("metadatas") or [[{}] * len(docs)])[0]
        distancias = (resultados.get("distances") or [[0] * len(docs)])[0]

        for texto, metadata, dist in zip(docs, metas, distancias):
            fragmentos_recuperados.append({
                "texto": texto,
                "documento": (metadata or {}).get("documento", "Desconocido"),
                "pagina": (metadata or {}).get("pagina", 1),
                "distancia": dist
            })

    return fragmentos_recuperados


def contar_fragmentos() -> int:
    """Cantidad de fragmentos indexados en la base vectorial (0 si no está disponible)."""
    if not CHROMA_DIR.exists():
        return 0
    coleccion = obtener_coleccion()
    try:
        return coleccion.count() if coleccion else 0
    except Exception:
        return 0
