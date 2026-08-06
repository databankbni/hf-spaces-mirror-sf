import pdfplumber
import os
import re
import json

PATRON_PALABRA_REAL = re.compile(r"[A-Za-zÁÉÍÓÚÑÜáéíóúñü]{3,}")
PATRON_LETRA_REPETIDA = re.compile(r"([A-Za-zÁÉÍÓÚÑÜáéíóúñü])\1{3,}")
# Los AIP en ingles muchas veces no traducen y dejan este placeholder en vez
# del texto real -- no aporta señal, solo ocupa espacio de chunk. Suele
# aparecer pegado a la numeracion de la seccion (ej. "8.1.1. TO BE
# TRANSLATED"), por eso se busca/sustituye en cualquier parte de la linea o
# celda en vez de exigir coincidencia exacta de todo el texto.
PATRON_NO_TRADUCIDO = re.compile(
    r"(\d+(\.\d+){0,3}\.?\s*)?TO BE TRA\w*SLATE\w*\.?", re.IGNORECASE
)

RUTAS_VFR_JSON = os.path.join(os.path.dirname(__file__), "..", "data", "rutas_vfr_yopal.json")
RUTAS_ATS_JSON = os.path.join(os.path.dirname(__file__), "..", "data", "rutas_ats_yopal.json")
ZONAS_MILITARES_JSON = os.path.join(os.path.dirname(__file__), "..", "data", "zonas_militares_yopal.json")
CLASES_ESPACIO_JSON = os.path.join(os.path.dirname(__file__), "..", "data", "clases_espacio_aereo.json")
NIVELES_CRUCERO_JSON = os.path.join(os.path.dirname(__file__), "..", "data", "niveles_crucero.json")
VMC_MINIMOS_JSON = os.path.join(os.path.dirname(__file__), "..", "data", "vmc_minimos_generales.json")

# Los documentos "AD 2 <codigo OACI> - <nombre> - <alias>.pdf" (uno por
# aerodromo) repiten el codigo OACI (ej. "SKYP") en el encabezado de casi
# cada pagina, pero casi nunca el nombre real del aerodromo (ej. "Yopal")
# -- solo aparece una vez, en la portada. Un controlador pregunta por el
# nombre, no por el codigo OACI (ej. "TODA Yopal", "calles de rodaje
# Yopal"), y BM25 exige coincidencia literal de palabras: si el fragmento
# solo dice "SKYP", esa consulta no encuentra nada aunque el dato exista.
# Medido en pruebas de usabilidad reales: "TODA" solo funciona, "TODA
# Yopal" no devuelve nada. Se corrige anteponiendo el nombre legible del
# aerodromo a cada fragmento generado de su propio documento AD 2.
PATRON_NOMBRE_AERODROMO = re.compile(r"^AD 2 \S+ - ([^-]+) -")


def _prefijo_aerodromo(archivo: str) -> str:
    m = PATRON_NOMBRE_AERODROMO.match(archivo)
    if not m:
        return ""
    nombre = m.group(1).strip().title()
    return f"Aeropuerto {nombre}. "


def _limpiar_celda(valor) -> str:
    if not valor:
        return ""
    valor = str(valor).replace("\n", " ").strip()
    return PATRON_NO_TRADUCIDO.sub("", valor).strip()


def _fila_a_texto(fila: list) -> str:
    celdas = [_limpiar_celda(c) for c in fila]
    celdas = [c for c in celdas if c]
    # Muchas tablas AIP numeran cada campo ("1", "2", "3"...) como si fuera
    # una celda mas -- es solo un indice, no aporta señal, y hace que una
    # fila "etiqueta: valor" (2 celdas reales) se vea como si tuviera 3.
    if celdas and re.fullmatch(r"\d{1,2}", celdas[0]):
        celdas = celdas[1:]
    if len(celdas) == 2:
        texto = f"{celdas[0]}: {celdas[1]}"
    elif len(celdas) > 2:
        # "etiqueta: valor, valor, valor" en vez de unir todo con " | " --
        # medido con el cross-encoder de reranking: el mismo texto con "|"
        # puntua mucho peor que texto en forma de oracion natural (ej. para
        # la tabla de calles de rodaje de Yopal, 5.10 con "|" vs 6.93 con
        # esta forma), probablemente porque el modelo se entreno con pasajes
        # de lenguaje natural, no con tablas separadas por pipes.
        texto = f"{celdas[0]}: {', '.join(celdas[1:])}"
    else:
        texto = celdas[0] if celdas else ""
    return _validar_texto_tabla(texto)


def _validar_texto_tabla(texto: str) -> str:
    # Filtro de calidad: descarta filas de tablas mal detectadas (ej.
    # decoraciones de pie de pagina o portadas interpretadas como tabla):
    # sin ninguna palabra real (solo numeros/simbolos sueltos), o con una
    # letra repetida 4+ veces seguidas (texto decorativo mal renderizado,
    # ej. "DDDDDoooooccccc"). Los digitos repetidos (ej. "0000") si son
    # datos legitimos (horarios, frecuencias) y no se filtran.
    if not PATRON_PALABRA_REAL.search(texto):
        return ""
    if PATRON_LETRA_REPETIDA.search(texto):
        return ""
    return texto


def _es_fila_de_indices(fila: list) -> bool:
    # Muchas tablas AIP anchas (frecuencias, radioayudas, caracteristicas
    # de pista) insertan una fila como ['1','2','3','4'...] justo despues
    # del encabezado real, solo para numerar visualmente las columnas.
    # No aporta señal y hay que saltarla al buscar donde empiezan los datos.
    celdas = [c.strip() for c in fila if c and str(c).strip()]
    return bool(celdas) and all(re.fullmatch(r"\d{1,2}", c) for c in celdas)


def _parece_encabezado(fila: list) -> bool:
    # Heuristica para distinguir una tabla "ancha con encabezado compartido"
    # (ej. tabla de frecuencias, tabla de tramos de una SID) de una tabla
    # "campo: valor" (ej. AD 2.1-2.11, cada fila es un dato independiente,
    # sin encabezado real). Un encabezado tiene varias celdas de texto
    # descriptivo, no puramente numericas/simbolicas.
    celdas = [c.strip() for c in fila if c and str(c).strip()]
    if len(celdas) < 4:
        return False
    return all(not re.fullmatch(r"[\d.,+\-/°'\"]+", c) for c in celdas)


def _fila_con_encabezado_a_texto(fila: list, encabezado: list) -> str:
    partes = []
    for etiqueta, valor in zip(encabezado, fila):
        valor = _limpiar_celda(valor)
        if not valor:
            continue
        etiqueta = _limpiar_celda(etiqueta)
        partes.append(f"{etiqueta}: {valor}" if etiqueta else valor)
    return _validar_texto_tabla(". ".join(partes))


def _extraer_tablas(pagina, archivo, num_pagina):
    documentos = []
    tablas = pagina.find_tables()
    for tabla in tablas:
        filas_crudas = tabla.extract()
        if not filas_crudas:
            continue

        # Deteccion de encabezado compartido (ver _parece_encabezado): si
        # existe, cada celda de una fila de datos se empareja por posicion
        # con su etiqueta de columna en vez de perderla al unir con " | ".
        # El encabezado no siempre esta en la fila 0 -- varias tablas AIP
        # (ej. SID/STAR) traen 1-2 filas de titulo ("YOPAL / EL YOPAL",
        # "SKYP / SID RWY 05") antes del encabezado real, asi que se busca
        # entre las primeras filas en vez de asumir que es la primera.
        encabezado = None
        idx_encabezado = None
        inicio_datos = 0
        limite_busqueda = min(5, len(filas_crudas) - 2)
        for idx in range(max(limite_busqueda, 0)):
            if _parece_encabezado(filas_crudas[idx]):
                encabezado = filas_crudas[idx]
                idx_encabezado = idx
                inicio_datos = idx + 1
                # Muchas tablas AIP repiten el encabezado en ingles justo
                # debajo del encabezado en español -- sin este salto, esa
                # fila de traduccion se trataria como si fuera una fila de
                # datos y quedaria mal emparejada (ej. "Designación del
                # Servicio: Service Designation").
                while (
                    inicio_datos < len(filas_crudas)
                    and _parece_encabezado(filas_crudas[inicio_datos])
                ):
                    inicio_datos += 1
                if (
                    inicio_datos < len(filas_crudas)
                    and _es_fila_de_indices(filas_crudas[inicio_datos])
                ):
                    inicio_datos += 1
                break

        # Las filas de titulo antes del encabezado (ej. "YOPAL / EL YOPAL",
        # "SKYP / SID RWY 05") se conservan con la logica de siempre --
        # dan contexto util (que pista/procedimiento es) aunque no formen
        # parte de la tabla emparejada.
        filas_texto = [_fila_a_texto(f) for f in filas_crudas[:idx_encabezado or 0]]
        filas_texto = [f for f in filas_texto if f]

        for fila in filas_crudas[inicio_datos:]:
            celdas_no_vacias = [c for c in fila if c and str(c).strip()]
            if encabezado and len(celdas_no_vacias) >= 3:
                texto = _fila_con_encabezado_a_texto(fila, encabezado)
            else:
                # Fila corta (subtitulo de seccion dentro de la tabla, ej.
                # "TRANSITION ANGUV") o tabla sin encabezado detectado:
                # mismo comportamiento de siempre.
                texto = _fila_a_texto(fila)
            if texto:
                filas_texto.append(texto)

        if not filas_texto:
            continue
        # Se junta la tabla completa en un solo documento (no fila por fila):
        # una fila aislada como "Límites Verticales: GND hasta 4000 FT AGL"
        # es muy corta y el embedding pierde contexto semantico (medido:
        # ~0.54 de similitud vs ~0.73 con la tabla completa junta). Sigue
        # siendo mucho mas limpio que la pagina entera, porque no se mezcla
        # con prosa ni con otras tablas de la misma pagina.
        documentos.append({
            "texto": ". ".join(filas_texto),
            "fuente": archivo,
            "pagina": num_pagina + 1
        })
    return tablas, documentos


def _limpiar_texto_plano(texto: str) -> str:
    lineas = [
        PATRON_NO_TRADUCIDO.sub("", linea).strip()
        for linea in texto.split("\n")
    ]
    lineas = [l for l in lineas if l]
    return "\n".join(lineas).strip()


def _textos_ruta_vfr(ruta: dict) -> list:
    # El modelo de embeddings trunca a 128 tokens (~450-500 caracteres en
    # español) y ademas dividir_en_chunks() corta a 350 caracteres -- un
    # solo texto largo por ruta terminaba partido, separando el nombre de
    # la ruta del dato que importaba (ej. la frecuencia de transferencia
    # de la ruta NE quedaba en un pedazo sin contexto de a qué ruta
    # pertenecía). Por eso cada ruta se genera como 3-4 fichas cortas y
    # autocontenidas (cada una repite el nombre completo de la ruta), en
    # vez de un solo párrafo largo.
    tipo_desc = "VFR de helicópteros" if ruta["tipo"] == "helicoptero" else "VFR"
    nombre = ruta["nombre"]
    puntos_txt = "; ".join(f"{p['nombre']} ({p['coordenadas']})" for p in ruta["puntos"])

    textos = [
        f"{nombre} del aeropuerto El Yopal (SKYP), para tránsito {tipo_desc}. "
        f"Puntos visuales: {puntos_txt}."
    ]

    if ruta.get("procedimiento"):
        procedimiento = ruta["procedimiento"]
    else:
        procedimiento = f"{ruta['procedimiento_pista_05']} {ruta['procedimiento_pista_23']}"
    textos.append(f"{nombre} del aeropuerto El Yopal (SKYP), procedimiento: {procedimiento}")

    altitudes = (
        f"{nombre} del aeropuerto El Yopal (SKYP): altitud de cruce del corredor "
        f"{ruta['altitud_saliendo']} saliendo, {ruta['altitud_entrando']} entrando."
    )
    if ruta.get("punto_transferencia_comunicaciones"):
        altitudes += (
            f" Transferencia de comunicaciones en {ruta['punto_transferencia_comunicaciones']}, "
            f"frecuencias {ruta['frecuencia_torre']} y {ruta['frecuencia_aproximacion']}."
        )
    textos.append(altitudes)

    if ruta.get("nota_adicional"):
        textos.append(f"{nombre} del aeropuerto El Yopal (SKYP): {ruta['nota_adicional']}")

    return textos


def _documentos_rutas_vfr(archivo: str) -> list:
    # Diccionario curado a mano (no generico) a partir de AD 2.22 -- se
    # cruzaron las dos versiones casi-duplicadas del texto en el PDF para
    # completar datos que faltaban en una sola de las dos (ej. el punto de
    # cambio hacia Villavicencio, o las frecuencias de la ruta NE).
    with open(RUTAS_VFR_JSON, encoding="utf-8") as f:
        data = json.load(f)
    if data.get("fuente_pdf") != archivo:
        return []
    return [
        {
            "texto": texto,
            "fuente": archivo,
            "pagina": ruta["pagina"],
            "no_dividir": True,
        }
        for ruta in data["rutas"]
        for texto in _textos_ruta_vfr(ruta)
    ]


def _texto_tramo_ats(tramo: dict) -> str:
    # Diccionario curado a mano a partir de ENR 3.1.pdf (rutas ATS
    # inferiores) -- se verifico cada tramo con find_tables() en vez de
    # confiar en el texto plano, porque esta tabla tiene un layout de
    # columnas complejo (flechas, filas alternadas punto/tramo) que se
    # desordena facilmente al extraer como texto corrido. Solo se incluyen
    # los tramos donde la dependencia de control es "APP EL YOPAL" (o su
    # variante "APP YOPAL") -- el foco es la jurisdiccion de la torre de
    # Yopal, no la red completa de aerovias de Colombia.
    texto = (
        f"Aerovía {tramo['aerovia']} de El Yopal (SKYP), tramo {tramo['origen']} - {tramo['destino']}, "
        f"bajo control de {tramo['dependencia']}. Distancia: {tramo['distancia_nm']} NM. "
        f"Rumbo magnético {tramo['rumbo']} (recíproco {tramo['rumbo_reciproco']}). "
        f"Límite superior: {tramo['limite_superior']}. Límite inferior: {tramo['limite_inferior']}. "
        f"Altitud mínima de ruta (MEA): {tramo['mea']}. "
        f"Clasificación del espacio aéreo: Clase {tramo['clase_espacio_aereo']}."
    )
    return texto


def _documentos_rutas_ats(archivo: str) -> list:
    with open(RUTAS_ATS_JSON, encoding="utf-8") as f:
        data = json.load(f)
    if data.get("fuente_pdf") != archivo:
        return []
    return [
        {
            "texto": _texto_tramo_ats(tramo),
            "fuente": archivo,
            "pagina": tramo["pagina"],
            "no_dividir": True,
        }
        for tramo in data["tramos"]
    ]


def _textos_zona_entrenamiento(zona: dict) -> list:
    # Tres documentos en vez de uno solo -- el texto combinado supera el
    # limite de truncamiento de 128 tokens del modelo de embeddings. Se
    # separa por tipo de consulta esperada: limites/horario/finalidad
    # (la mas probable), procedimiento ATS + frecuencia, y coordenadas del
    # poligono (la menos probable, pero se conserva por completitud).
    etiqueta = f"{zona['identificacion']} ({zona['nombre']})"
    vertical = (
        f"Zona de entrenamiento militar {etiqueta}, cercana a El Yopal (SKYP). "
        f"Tipo: {zona['tipo']}, administrada por {zona['administracion']}. "
        f"Límites verticales: {zona['limite_inferior']} a {zona['limite_superior']}. "
        f"Horario: {zona['horario']}. Finalidad: {zona['finalidad']}."
    )
    procedimiento = (
        f"Procedimiento ATS para la zona militar {etiqueta}, cercana a El Yopal (SKYP): "
        f"{zona['procedimiento_ats']} Frecuencia de control: {zona['frecuencia_control']}."
    )
    laterales = (
        f"Límites laterales de la zona militar {etiqueta}, cercana a El Yopal (SKYP): "
        f"{zona['limites_laterales']}"
    )
    return [vertical, procedimiento, laterales]


def _texto_moa_yopal(moa: dict) -> str:
    partes = [
        f"Zona de operaciones militares {moa['identificacion']}, cercana a El Yopal (SKYP).",
        f"Límites verticales: de {moa['limite_inferior']} a {moa['limite_superior']}.",
    ]
    if moa.get("horario"):
        partes.append(f"Horario de activación: {moa['horario']}.")
    if moa.get("nota"):
        partes.append(moa["nota"])
    return " ".join(partes)


def _documentos_zonas_militares_yopal(archivo: str) -> list:
    with open(ZONAS_MILITARES_JSON, encoding="utf-8") as f:
        data = json.load(f)
    documentos = []

    zona = data.get("zona_entrenamiento")
    if zona and zona.get("fuente_pdf") == archivo:
        documentos += [
            {"texto": texto, "fuente": archivo, "pagina": zona["pagina"], "no_dividir": True}
            for texto in _textos_zona_entrenamiento(zona)
        ]

    moas = data.get("moas", {})
    if moas.get("fuente_pdf") == archivo:
        documentos += [
            {
                "texto": _texto_moa_yopal(moa),
                "fuente": archivo,
                "pagina": moa["pagina"],
                "no_dividir": True,
            }
            for moa in moas.get("zonas", [])
        ]

    return documentos


def _textos_regla_vuelo(letra: str, tipo: str, regla: dict) -> list:
    # Las filas VFR (las que traen minimos VMC) superan los 128 tokens si
    # se dejan en un solo documento -- se separan en dos: reglas de
    # servicio/autorizacion por un lado, minimos VMC/velocidad por otro.
    # Las filas IFR (vmc=None) no tienen este problema y quedan en una sola.
    etiqueta = f"Clase de espacio aéreo {letra}, vuelos {tipo}"
    servicio = (
        f"{etiqueta}: separación proporcionada: {regla['separacion']}. Servicio: {regla['servicio']}. "
        f"Radiocomunicación requerida: {regla['radio']}. Sometido a autorización ATC: {regla['autorizacion_atc']}."
    )
    if not regla.get("vmc"):
        if regla.get("velocidad"):
            servicio = servicio[:-1] + f" Límite de velocidad: {regla['velocidad']}."
        return [servicio]

    minimos = f"{etiqueta}: mínimos de visibilidad VMC y distancia de nubes: {regla['vmc']}."
    if regla.get("velocidad"):
        minimos += f" Límite de velocidad: {regla['velocidad']}."
    return [servicio, minimos]


def _documentos_clases_espacio(archivo: str) -> list:
    with open(CLASES_ESPACIO_JSON, encoding="utf-8") as f:
        data = json.load(f)
    if data.get("fuente_pdf") != archivo:
        return []

    documentos = []
    nota = data.get("nota_general")
    if nota:
        documentos.append({
            "texto": nota["texto"],
            "fuente": archivo,
            "pagina": nota["pagina"],
            "no_dividir": True,
        })

    for clase in data["clases"]:
        letra = clase["clase"]
        if clase.get("ifr"):
            documentos += [
                {"texto": texto, "fuente": archivo, "pagina": clase["pagina"], "no_dividir": True}
                for texto in _textos_regla_vuelo(letra, "IFR", clase["ifr"])
            ]
        if clase.get("vfr"):
            pagina_vfr = clase.get("vfr_pagina", clase["pagina"])
            documentos += [
                {"texto": texto, "fuente": archivo, "pagina": pagina_vfr, "no_dividir": True}
                for texto in _textos_regla_vuelo(letra, "VFR", clase["vfr"])
            ]

    return documentos


def _documentos_niveles_crucero(archivo: str) -> list:
    with open(NIVELES_CRUCERO_JSON, encoding="utf-8") as f:
        data = json.load(f)
    if data.get("fuente_pdf") != archivo:
        return []
    return [
        {
            "texto": item["texto"],
            "fuente": archivo,
            "pagina": item["pagina"],
            "no_dividir": True,
        }
        for item in data["textos"]
    ]


def _texto_minimos_aerodromo(entrada: dict) -> str:
    return (
        f"Mínimos VMC operacionales no estándar en Colombia para el aeródromo {entrada['aerodromo']} "
        f"({entrada['id']}): techo {entrada['techo']}, visibilidad {entrada['visibilidad']}."
    )


def _documentos_vmc_minimos(archivo: str) -> list:
    with open(VMC_MINIMOS_JSON, encoding="utf-8") as f:
        data = json.load(f)
    if data.get("fuente_pdf") != archivo:
        return []

    documentos = [
        {"texto": regla["texto"], "fuente": archivo, "pagina": regla["pagina"], "no_dividir": True}
        for regla in data["reglas_generales"]
    ]
    documentos += [
        {
            "texto": _texto_minimos_aerodromo(entrada),
            "fuente": archivo,
            "pagina": 4,
            "no_dividir": True,
        }
        for entrada in data["aerodromos_no_estandar"]
    ]
    return documentos


def cargar_manuales(carpeta: str, archivos: list = None):
    documentos = []

    lista = archivos if archivos else [
        f for f in os.listdir(carpeta) if f.endswith(".pdf")
    ]

    for archivo in lista:
        ruta = os.path.join(carpeta, archivo)
        documentos += _documentos_rutas_vfr(archivo)
        documentos += _documentos_rutas_ats(archivo)
        documentos += _documentos_zonas_militares_yopal(archivo)
        documentos += _documentos_clases_espacio(archivo)
        documentos += _documentos_niveles_crucero(archivo)
        documentos += _documentos_vmc_minimos(archivo)
        prefijo = _prefijo_aerodromo(archivo)
        try:
            with pdfplumber.open(ruta) as pdf:
                for num_pagina, pagina in enumerate(pdf.pages):
                    tablas, documentos_tabla = _extraer_tablas(pagina, archivo, num_pagina)
                    if prefijo:
                        for doc in documentos_tabla:
                            doc["texto"] = prefijo + doc["texto"]
                    documentos += documentos_tabla

                    resto = pagina
                    for tabla in tablas:
                        resto = resto.outside_bbox(tabla.bbox)
                    texto = _limpiar_texto_plano(resto.extract_text() or "")

                    if texto:
                        documentos.append({
                            "texto": (prefijo + texto) if prefijo else texto,
                            "fuente": archivo,
                            "pagina": num_pagina + 1
                        })

        except Exception as e:
            print(f"Error leyendo {archivo}: {e}")
            continue

        print(f"Cargado: {archivo}")

    print(f"Total fragmentos generados: {len(documentos)}")
    return documentos
