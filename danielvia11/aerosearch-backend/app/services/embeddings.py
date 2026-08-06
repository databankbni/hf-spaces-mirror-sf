from sentence_transformers import SentenceTransformer, CrossEncoder
from pinecone import Pinecone
from groq import Groq
import re
import os
from dotenv import load_dotenv
load_dotenv()

from app.services.hybrid_search import buscar_bm25
from app.services.abreviaturas import expandir_consulta

# Modelo de embeddings multilingüe
modelo = SentenceTransformer("paraphrase-multilingual-mpnet-base-v2")

# Modelo de reranking multilingüe (afina el orden de los candidatos de Pinecone)
reranker = CrossEncoder("cross-encoder/mmarco-mMiniLMv2-L12-H384-v1")

# Conexión a Pinecone
pc = Pinecone(api_key=os.getenv("PINECONE_API_KEY", "").strip())
index = pc.Index("aerosearch")
NAMESPACE_BUSQUEDA = "v2"

# Cliente de Groq
cliente_groq = Groq(api_key=os.getenv("GROQ_API_KEY", "").strip())

# Pisos de relevancia: por debajo de esto se considera que no hay
# informacion suficiente y se corta antes de llamar al LLM.
SIMILARITY_FLOOR = 0.25
RERANK_FLOOR = 0.0

SIN_INFORMACION = {
    "respuesta": "No encontré información suficiente en los manuales disponibles para responder esta consulta.",
    "fuentes": [],
    "error_generacion": None,
}

# Diccionario de nombres legibles
NOMBRES_MANUALES = {
    "4444_cons_es.pdf": "OACI Doc 4444 — Gestión del Tránsito Aéreo",
    "DOC9613 MANUAL PBN.pdf": "OACI Doc 9613 — Manual de Navegación Basada en Performance",
    "DOC9643 SOIR OPR PISTAS PARALELAS.pdf": "OACI Doc 9643 — Operaciones en Pistas Paralelas",
    "DOC9868 PANS TRAINING ATCOS COMPETENCES FOR EVALUATION.pdf": "OACI Doc 9868 — Competencias para Controladores ATC",
    "DOC9870 MANUAL PREVENCION INCURSIONES EN PISTA.pdf": "OACI Doc 9870 — Prevención de Incursiones en Pista",
    "NUEVO MANUAL DE FRASEOLOGIA 2020.pdf": "Manual de Fraseología Aeronáutica 2020",
    "RAC  91 - Reglas Generales de Vuelo y Operación.pdf": "RAC 91 — Reglas Generales de Vuelo y Operación",
    "DOC9993 MANUAL OPR ASCENSO CONTINUO.pdf": "OACI Doc 9993 — Operaciones de Ascenso Continuo",
    "DOC 9931 MANUAL OPR DESCENSO CONTINUO.pdf": "OACI Doc 9931 — Operaciones de Descenso Continuo",
    "DOC9734 MANUAL VIGILANCIA SEG OPR.pdf": "OACI Doc 9734 — Manual de Vigilancia de la Seguridad Operacional",
    "DOC9735 MANUAL USOAP.pdf": "OACI Doc 9735 — Manual del Programa Universal de Auditoría",
    "DOC10019 MANUAL SOBRE SISTEMAS AVES REMOTAMENTE TRIPULADAS RPAS.pdf": "OACI Doc 10019 — Manual sobre RPAS",
    "DOC8400 Abreviaturas y Codigos OACI.pdf": "OACI Doc 8400 — Abreviaturas y Códigos",
    "213733_EASA_ASR_SUMMARY_2017_260224_212256.pdf": "EASA — Resumen de Seguridad Aérea 2017",
    "AD 2 SKYP - EL YOPAL - EL ALCARAVÁN.pdf": "AIP Colombia — AD2 SKYP Aeropuerto El Yopal",
}

def nombre_legible(fuente: str) -> str:
    if fuente in NOMBRES_MANUALES:
        return NOMBRES_MANUALES[fuente]
    if re.match(r"ENR \d+\.\d+\.pdf", fuente):
        return f"AIP Colombia — {fuente.replace('.pdf', '')} (Espacio Aéreo)"
    if re.match(r"GEN \d+\.\d+\.pdf", fuente):
        return f"AIP Colombia — {fuente.replace('.pdf', '')} (Sección General)"
    if re.match(r"AD \d+\.\d+\.pdf", fuente):
        return f"AIP Colombia — {fuente.replace('.pdf', '')} (Aeródromos)"
    if fuente.startswith("AIP_SUP_"):
        partes = fuente.replace(".pdf", "").split("_")
        numero = partes[2] if len(partes) > 2 else ""
        anio = partes[3] if len(partes) > 3 else ""
        aeropuerto = partes[4] if len(partes) > 4 else ""
        return f"AIP Colombia — Suplemento {numero}/{anio} {aeropuerto}"
    if fuente.startswith("AIC_"):
        partes = fuente.replace(".pdf", "").split("_")
        numero = partes[1] if len(partes) > 1 else ""
        anio = partes[2] if len(partes) > 2 else ""
        return f"AIP Colombia — Circular de Información Aeronáutica {numero}/{anio}"
    if re.match(r"\d{2}_\d{4}\.pdf", fuente):
        partes = fuente.replace(".pdf", "").split("_")
        return f"Aeronáutica Civil — Circular {partes[0]} de {partes[1]}"
    return fuente.replace(".pdf", "").replace("_", " ").strip()


def indexar_documentos(documentos: list):
    # Pinecone no requiere indexación manual — los vectores ya están migrados
    print(f"Sistema usando Pinecone — {len(documentos)} documentos disponibles.")


RRF_K = 60


def _fusionar_rrf(listas_de_ids_ordenados: list, candidatos_por_id: dict) -> list:
    scores_rrf = {}
    for lista in listas_de_ids_ordenados:
        for rank, id_ in enumerate(lista, start=1):
            scores_rrf[id_] = scores_rrf.get(id_, 0.0) + 1.0 / (RRF_K + rank)
    ids_ordenados = sorted(scores_rrf, key=scores_rrf.get, reverse=True)
    return [candidatos_por_id[id_] for id_ in ids_ordenados]


def buscar(consulta: str, n_resultados: int = 8):
    # La expansion de abreviaturas ayuda a BM25 (coincidencia literal,
    # tolera terminos de mas sin penalizar) pero puede perjudicar al canal
    # denso: agregar codigos poco relacionados al texto desvia el embedding
    # de la consulta. Por eso solo se usa para BM25; el canal denso usa la
    # consulta original.
    consulta_expandida = expandir_consulta(consulta)

    # Convertimos la consulta en vector
    vector_consulta = modelo.encode(consulta).tolist()

    # Canal denso (semantico): Pinecone
    resultados = index.query(
        vector=vector_consulta,
        top_k=max(n_resultados * 5, 75),
        include_metadata=True,
        namespace=NAMESPACE_BUSQUEDA
    )
    candidatos_densos = [
        {
            "id": m["id"],
            "texto": m["metadata"].get("texto", ""),
            "fuente": m["metadata"].get("fuente", ""),
            "pagina": m["metadata"].get("pagina", 0),
        }
        for m in resultados["matches"]
    ]
    mejor_score_denso = resultados["matches"][0]["score"] if resultados["matches"] else 0

    # Canal disperso (palabra clave): BM25 — rescata hechos exactos en
    # texto tabular/estructurado que la busqueda semantica sola no encuentra
    candidatos_bm25 = buscar_bm25(consulta_expandida, top_k=max(n_resultados * 5, 75))

    if not candidatos_densos and not candidatos_bm25:
        return dict(SIN_INFORMACION)
    if mejor_score_denso < SIMILARITY_FLOOR and not candidatos_bm25:
        return dict(SIN_INFORMACION)

    candidatos_por_id = {c["id"]: c for c in candidatos_densos}
    candidatos_por_id.update({c["id"]: c for c in candidatos_bm25})
    fusionados = _fusionar_rrf(
        [[c["id"] for c in candidatos_densos], [c["id"] for c in candidatos_bm25]],
        candidatos_por_id
    )

    # Reranking: el cross-encoder mira consulta+fragmento juntos y da
    # un score de relevancia mucho mas confiable que la fusion de rankings sola
    pares = [(consulta, c["texto"]) for c in fusionados]
    scores_rerank = reranker.predict(pares)

    candidatos_ordenados = sorted(
        zip(fusionados, scores_rerank), key=lambda x: x[1], reverse=True
    )
    seleccionados = [
        (c, score) for c, score in candidatos_ordenados[:n_resultados]
        if score >= RERANK_FLOOR
    ]

    if not seleccionados:
        return dict(SIN_INFORMACION)

    fragmentos = []
    contexto = ""
    for i, (c, _) in enumerate(seleccionados):
        fuente = nombre_legible(c["fuente"])

        fragmentos.append({
            "texto": c["texto"],
            "fuente": fuente,
            "pagina": c["pagina"]
        })
        contexto += f"\n[Fuente {i+1}: {fuente} - Página {c['pagina']}]\n{c['texto']}\n"

    prompt = f"""Eres un asistente experto en aviación civil y control de tráfico aéreo.
Tu tarea es responder consultas usando TODA la información disponible en los fragmentos proporcionados.

INSTRUCCIONES DE CONTENIDO:
- Analiza TODOS los fragmentos antes de responder.
- Si la consulta nombra una sigla o designación específica de espacio aéreo (ej. CTR, TMA, CTA, FIR, ATZ), identifica el fragmento que corresponda EXACTAMENTE a esa sigla y responde principalmente con sus datos. Un aeródromo puede tener varias entidades de espacio aéreo distintas (ej. CTR y TMA) con límites y clasificación diferentes — si un fragmento describe una entidad distinta a la preguntada (ej. preguntan por la CTR pero el fragmento describe la TMA), NO la presentes como si fuera la respuesta a la sigla preguntada; acláralo explícitamente como información de una entidad diferente, y no la mezcles en el mismo resumen final como si ambas fueran la misma clasificación. Si no encuentras un fragmento para la sigla exacta preguntada, dilo explícitamente en vez de responder con los datos de una entidad distinta.
- Si varios fragmentos hablan del mismo tema, combina la información en una respuesta completa.
- Si encuentras información complementaria en diferentes manuales, preséntala toda.
- Si la consulta es una DEFINICIÓN: presenta todas las definiciones encontradas.
- Si la consulta es un PROCEDIMIENTO: lista todos los pasos numerados de forma clara.
- Si la consulta es una NORMATIVA: cita todos los artículos o secciones relevantes.
- Si diferentes manuales dan información distinta, muéstralas separadas indicando la fuente.
- Si no encuentras información suficiente en los fragmentos, indícalo claramente.
- NUNCA sugieras consultar otras fuentes externas. Toda la información proviene de documentos oficiales de la Aeronáutica Civil de Colombia y la OACI.


Consulta: {consulta}

Fragmentos de manuales disponibles:
{contexto}

RECORDATORIO FINAL (el más importante): responde ÚNICAMENTE con información
presente en los fragmentos de arriba. Si no alcanza para responder, dilo
explícitamente. No menciones, cites ni recomiendes ningún documento, norma
o código que no aparezca literalmente en los fragmentos.

Respuesta completa y detallada:"""

    # La recuperacion (Pinecone + BM25 + rerank) ya termino en este punto --
    # fragmentos/fuentes son un resultado valido en si mismo. Si Groq falla
    # (rate limit, timeout, etc.) no tiene sentido perder ese trabajo: se
    # devuelven las fuentes encontradas igual, con una nota clara de que no
    # se pudo generar el resumen, en vez de propagar la excepcion y dejar al
    # llamador sin nada (esto tambien mejora produccion: hoy un fallo de
    # Groq se traduce en un 503 vacio aunque la busqueda si haya funcionado).
    try:
        respuesta = cliente_groq.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=1500,
            temperature=0.2
        )
    except Exception as e:
        return {
            "respuesta": (
                "No fue posible generar una respuesta redactada (error del "
                "proveedor del modelo de lenguaje), pero se encontraron los "
                "siguientes fragmentos relevantes en los manuales."
            ),
            "fuentes": fragmentos,
            "error_generacion": str(e),
        }

    return {
        "respuesta": respuesta.choices[0].message.content,
        "fuentes": fragmentos,
        "error_generacion": None,
    }