import gzip
import json
import os
import re
import time

from dotenv import load_dotenv
load_dotenv()

from sentence_transformers import SentenceTransformer
from pinecone import Pinecone

from app.services.loader import cargar_manuales
from app.services.chunking import dividir_en_chunks

CARPETA_MANUALES = "data/manuales"
NAMESPACE = "v2"
TAMANO_LOTE = 100
CORPUS_JSON = os.path.join("app", "data", "chunks_v2.json.gz")
SALTAR_UPLOAD = os.getenv("REINDEXAR_SKIP_UPLOAD") == "1"


def limpiar_id(id_str: str) -> str:
    return re.sub(r'[^\x00-\x7F]', '_', id_str)


def main():
    print("Cargando modelo de embeddings...")
    modelo = SentenceTransformer("paraphrase-multilingual-mpnet-base-v2")

    pc = Pinecone(api_key=os.getenv("PINECONE_API_KEY", "").strip())
    index = pc.Index("aerosearch")

    print(f"Extrayendo texto de PDFs en {CARPETA_MANUALES}...")
    documentos = cargar_manuales(CARPETA_MANUALES)
    print(f"Total de páginas con texto: {len(documentos)}")

    print("Generando chunks...")
    chunks = []
    for doc_idx, doc in enumerate(documentos):
        if doc.get("no_dividir"):
            fragmentos = [doc["texto"]]
        else:
            fragmentos = dividir_en_chunks(doc["texto"])
        for i, fragmento in enumerate(fragmentos):
            chunks.append({
                "id": limpiar_id(f"{doc['fuente']}_{doc['pagina']}_{doc_idx}_{i}"),
                "texto": fragmento,
                "fuente": doc["fuente"],
                "pagina": doc["pagina"],
            })
    print(f"Total de chunks generados: {len(chunks)}")

    os.makedirs(os.path.dirname(CORPUS_JSON), exist_ok=True)
    with gzip.open(CORPUS_JSON, "wt", encoding="utf-8") as f:
        json.dump(chunks, f, ensure_ascii=False)
    print(f"Corpus persistido en {CORPUS_JSON} (para el índice BM25)")

    if SALTAR_UPLOAD:
        print("REINDEXAR_SKIP_UPLOAD=1 — se omite la subida a Pinecone.")
        print("\n--- Resumen ---")
        print(f"Documentos procesados: {len(documentos)}")
        print(f"Chunks generados: {len(chunks)}")
        print("Vectores subidos: 0 (omitido)")
        return

    print(f"Limpiando namespace '{NAMESPACE}' antes de resubir (evita vectores huérfanos)...")
    try:
        index.delete(delete_all=True, namespace=NAMESPACE)
    except Exception as e:
        print(f"Aviso: no se pudo limpiar el namespace (puede estar vacío ya): {e}")

    subidos = 0
    fallos = 0
    for inicio in range(0, len(chunks), TAMANO_LOTE):
        lote = chunks[inicio:inicio + TAMANO_LOTE]
        try:
            embeddings = modelo.encode([c["texto"] for c in lote]).tolist()
            vectores = [
                {
                    "id": c["id"],
                    "values": emb,
                    "metadata": {
                        "texto": c["texto"],
                        "fuente": c["fuente"],
                        "pagina": c["pagina"],
                    },
                }
                for c, emb in zip(lote, embeddings)
            ]
            index.upsert(vectors=vectores, namespace=NAMESPACE)
            subidos += len(vectores)
            print(f"Subidos {subidos}/{len(chunks)}...")
        except Exception as e:
            fallos += len(lote)
            print(f"Error subiendo lote en offset {inicio}: {e}")

        time.sleep(0.3)

    print("\n--- Resumen ---")
    print(f"Documentos procesados: {len(documentos)}")
    print(f"Chunks generados: {len(chunks)}")
    print(f"Vectores subidos: {subidos}")
    print(f"Fallos: {fallos}")
    print(f"Namespace destino: {NAMESPACE}")


if __name__ == "__main__":
    main()
