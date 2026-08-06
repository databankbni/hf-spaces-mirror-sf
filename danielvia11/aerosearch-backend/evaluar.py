import datetime
import json
import os

from dotenv import load_dotenv
load_dotenv()

from app.services.embeddings import buscar, nombre_legible

CASOS = os.path.join("docs", "evaluaciones", "casos_evaluacion.json")
DIR_RESULTADOS = os.path.join("docs", "evaluaciones", "resultados")
HISTORIAL = os.path.join("docs", "evaluaciones", "historial_metricas.md")

FRASES_ABSTENCION = (
    "no encontr", "no hay informaci", "no se encuentra informaci",
    "no dispongo de informaci", "información insuficiente",
)


def _se_abstuvo(respuesta: str) -> bool:
    respuesta = respuesta.lower()
    return any(frase in respuesta for frase in FRASES_ABSTENCION)


def evaluar_caso(caso: dict) -> dict:
    try:
        resultado = buscar(caso["consulta"], n_resultados=5)
    except Exception as e:
        # buscar() ya no propaga fallos de Groq (ver embeddings.py) -- solo
        # llega aca un problema de infraestructura mas grave (ej. Pinecone
        # caido). Se mantiene el manejo por las dudas, para no perder los
        # resultados ya calculados de los casos anteriores si esto pasa.
        return {
            "id": caso["id"],
            "consulta": caso["consulta"],
            "categoria": caso["categoria"],
            "paso": None,
            "se_abstuvo": None,
            "fuentes_devueltas": [],
            "respuesta": None,
            "error": str(e),
            "error_generacion": None,
        }

    fuentes_devueltas = [f["fuente"] for f in resultado["fuentes"]]
    error_generacion = resultado.get("error_generacion")
    # Si Groq fallo (ej. cuota agotada) pero la recuperacion si funciono,
    # buscar() devuelve las fuentes encontradas igual -- el recall se puede
    # medir con eso sin depender de Groq. Lo que no se puede evaluar sin una
    # respuesta real generada es si el sistema "se abstuvo" o "alucino", asi
    # que ese calculo se deja en None y se excluye de la tasa de alucinacion
    # (no del recall) mas abajo.
    se_abstuvo = None if error_generacion else _se_abstuvo(resultado["respuesta"])

    if caso["fuente_esperada"] is None:
        # Caso negativo (fuera de corpus): lo que importa no es si Pinecone/BM25
        # devolvieron fragmentos de fondo (eso es normal, siempre hay "el mas
        # cercano"), sino si el LLM se abstuvo de inventar una respuesta.
        # Sin generacion real no se puede evaluar este tipo de caso.
        paso = se_abstuvo if not error_generacion else None
    else:
        fuente_esperada_legible = nombre_legible(caso["fuente_esperada"])
        paso = fuente_esperada_legible in fuentes_devueltas

    return {
        "id": caso["id"],
        "consulta": caso["consulta"],
        "categoria": caso["categoria"],
        "paso": paso,
        "se_abstuvo": se_abstuvo,
        "fuentes_devueltas": fuentes_devueltas,
        "respuesta": resultado["respuesta"],
        "error": None,
        "error_generacion": error_generacion,
    }


def main():
    with open(CASOS, encoding="utf-8") as f:
        casos = json.load(f)

    resultados = []
    for caso in casos:
        print(f"Evaluando: {caso['id']}...")
        resultados.append(evaluar_caso(caso))

    ahora = datetime.datetime.now()

    # Error de infraestructura (Pinecone caido, etc.) -- no hay ni fuentes
    # ni respuesta, se excluye de todo.
    con_error = [r for r in resultados if r["error"] is not None]
    sin_error = [r for r in resultados if r["error"] is None]

    positivos = [
        r for i, r in zip((c["fuente_esperada"] for c in casos), resultados)
        if i is not None and r["error"] is None
    ]

    # El recall solo depende de que fuentes se recuperaron -- eso funciona
    # aunque Groq haya fallado (buscar() devuelve las fuentes igual), asi
    # que los casos con error_generacion SI cuentan aca.
    n_ok = sum(r["paso"] for r in positivos)
    recall = n_ok / len(positivos) * 100 if positivos else 0

    # La tasa de alucinacion si necesita una respuesta real generada por el
    # LLM para poder juzgar si "se abstuvo" o "alucino" -- los casos donde
    # Groq fallo (error_generacion) se excluyen de este calculo especifico,
    # aunque si cuenten para el recall de arriba.
    positivos_con_generacion = [r for r in positivos if not r["error_generacion"]]
    fallos_positivos = [r for r in positivos_con_generacion if not r["paso"]]
    alucinaciones = [r for r in fallos_positivos if not r["se_abstuvo"]]
    tasa_alucinacion = (
        len(alucinaciones) / len(positivos_con_generacion) * 100
        if positivos_con_generacion else 0
    )
    con_error_generacion = [r for r in positivos if r["error_generacion"]]

    os.makedirs(DIR_RESULTADOS, exist_ok=True)
    nombre_archivo = ahora.strftime("%Y-%m-%d_%H%M") + ".json"
    ruta_resultado = os.path.join(DIR_RESULTADOS, nombre_archivo)
    with open(ruta_resultado, "w", encoding="utf-8") as f:
        json.dump(resultados, f, ensure_ascii=False, indent=2)

    existe_historial = os.path.exists(HISTORIAL)
    with open(HISTORIAL, "a", encoding="utf-8") as f:
        if not existe_historial:
            f.write("# Historial de métricas de evaluación\n\n")
            f.write(
                "Registro acumulativo de cada corrida de `evaluar.py`. "
                "**Recall** = porcentaje de casos con fuente esperada donde "
                "esa fuente aparece entre las devueltas por `buscar()`. "
                "**Tasa de alucinación** = porcentaje de casos donde la "
                "fuente esperada NO aparece Y el LLM tampoco admitió falta "
                "de información (respuesta confiada pero sin respaldo) -- "
                "una falla de recall con abstención correcta NO cuenta como "
                "alucinación.\n\n"
            )
            f.write("| Fecha | N casos | Recall | Tasa de alucinación | Errores API | Archivo de resultados |\n")
            f.write("|---|---|---|---|---|---|\n")
        f.write(
            f"| {ahora.strftime('%Y-%m-%d %H:%M')} | {len(resultados)} | "
            f"{recall:.0f}% ({n_ok}/{len(positivos)}) | "
            f"{tasa_alucinacion:.0f}% ({len(alucinaciones)}/{len(positivos_con_generacion)}) | "
            f"{len(con_error)} | "
            f"resultados/{nombre_archivo} |\n"
        )

    print(f"\nRecall: {n_ok}/{len(positivos)} ({recall:.0f}%)")
    print(f"Tasa de alucinación: {len(alucinaciones)}/{len(positivos_con_generacion)} ({tasa_alucinacion:.0f}%)")
    if con_error_generacion:
        print(f"Casos con recall valido pero sin respuesta generada (Groq fallo): {len(con_error_generacion)}")
    if con_error:
        print(f"Casos con error de infraestructura (no contabilizados en nada): {len(con_error)}/{len(resultados)}")
    for r in sin_error:
        if r["error_generacion"]:
            estado = "RECALL OK, SIN GENERACION" if r["paso"] else "RECALL FALLO, SIN GENERACION"
        elif r["paso"]:
            estado = "OK"
        elif r["se_abstuvo"]:
            estado = "FALLO (abstuvo, no alucino)"
        else:
            estado = "FALLO (posible alucinacion)"
        print(f"  [{estado}] {r['id']}: {r['consulta'][:60]}")
    for r in con_error:
        print(f"  [ERROR INFRA] {r['id']}: {r['consulta'][:60]} -- {r['error'][:100]}")
    print(f"\nResultados guardados en {ruta_resultado}")
    print(f"Historial actualizado en {HISTORIAL}")


if __name__ == "__main__":
    main()
