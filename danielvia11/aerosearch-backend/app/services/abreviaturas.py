import json
import os
import re
import unicodedata

from nltk.stem.snowball import SnowballStemmer

RUTA_DICCIONARIO = os.path.join(os.path.dirname(__file__), "..", "data", "abreviaturas_oaci.json")

MAX_EXPANSIONES = 15
MAX_CODIGOS_POR_STEM = 5  # palabras que aparecen en el significado de mas
                          # codigos que esto son demasiado genericas (ej.
                          # "control", "aereo") para servir como señal util

STOPWORDS = {
    "de", "la", "el", "en", "y", "o", "del", "con", "para", "por", "al",
    "las", "los", "un", "una", "unos", "unas", "que", "se", "su", "sus",
    "es", "a", "e", "u", "no", "lo", "como", "sobre", "cual", "cuales",
}

_stemmer = SnowballStemmer("spanish")


def _normalizar(palabra: str) -> str:
    palabra = unicodedata.normalize("NFKD", palabra.lower())
    return "".join(c for c in palabra if not unicodedata.combining(c))


def _tokenizar(texto: str) -> list:
    return re.findall(r"\w+", _normalizar(texto))


with open(RUTA_DICCIONARIO, encoding="utf-8") as f:
    _entradas = json.load(f)

_significado_por_codigo = {e["codigo"]: e["significado"] for e in _entradas}
_codigos_por_stem_bruto = {}
for _e in _entradas:
    for _palabra in _tokenizar(_e["significado"]):
        if _palabra in STOPWORDS or len(_palabra) <= 2:
            continue
        _stem = _stemmer.stem(_palabra)
        _codigos_por_stem_bruto.setdefault(_stem, set()).add(_e["codigo"])

# Descartamos palabras demasiado genericas (aparecen en el significado de
# muchos codigos distintos) -- no sirven como señal de que la consulta se
# refiere puntualmente a ESE codigo.
_codigos_por_stem = {
    stem: codigos
    for stem, codigos in _codigos_por_stem_bruto.items()
    if len(codigos) <= MAX_CODIGOS_POR_STEM
}


def expandir_consulta(consulta: str) -> str:
    tokens = _tokenizar(consulta)
    agregados = []

    # Directo: la consulta menciona una sigla conocida -> se agrega su significado
    # (se ignoran stopwords/palabras cortas para no confundir "de"/"la" con
    # codigos cortos reales como "DE")
    for token in tokens:
        if token in STOPWORDS or len(token) <= 2:
            continue
        codigo = token.upper()
        if codigo in _significado_por_codigo and codigo not in agregados:
            agregados.append(_significado_por_codigo[codigo])

    # Inverso: la consulta usa lenguaje natural que aparece en el significado
    # de alguna sigla -> se agrega la sigla como termino adicional. Se
    # recorren TODOS los tokens antes de recortar, para no descartar
    # coincidencias tardias (ej. "torre") por palabras anteriores.
    codigos_agregados = []
    for token in tokens:
        if token in STOPWORDS or len(token) <= 2:
            continue
        stem = _stemmer.stem(token)
        for codigo in _codigos_por_stem.get(stem, ()):
            if codigo not in codigos_agregados:
                codigos_agregados.append(codigo)
    codigos_agregados = codigos_agregados[:MAX_EXPANSIONES]

    extra = " ".join(agregados + codigos_agregados)
    return f"{consulta} {extra}".strip() if extra else consulta
