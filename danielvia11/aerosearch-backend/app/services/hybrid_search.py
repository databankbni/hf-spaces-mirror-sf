import gzip
import json
import os
import re
import unicodedata

from nltk.stem.snowball import SnowballStemmer
from rank_bm25 import BM25Okapi

CORPUS_JSON = os.path.join(os.path.dirname(__file__), "..", "data", "chunks_v2.json.gz")

_stemmer = SnowballStemmer("spanish")


def _tokenizar(texto: str) -> list:
    texto = unicodedata.normalize("NFKD", texto.lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    palabras = re.findall(r"\w+", texto)
    return [_stemmer.stem(p) for p in palabras]


with gzip.open(CORPUS_JSON, "rt", encoding="utf-8") as f:
    _corpus = json.load(f)

_bm25 = BM25Okapi([_tokenizar(c["texto"]) for c in _corpus])


def buscar_bm25(consulta: str, top_k: int = 30) -> list:
    scores = _bm25.get_scores(_tokenizar(consulta))
    indices = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:top_k]
    return [
        {
            "id": _corpus[i]["id"],
            "texto": _corpus[i]["texto"],
            "fuente": _corpus[i]["fuente"],
            "pagina": _corpus[i]["pagina"],
            "score": float(scores[i]),
        }
        for i in indices if scores[i] > 0
    ]
