import json
import re

import pdfplumber

RUTA_PDF = "data/manuales/DOC8400 Abreviaturas y Codigos OACI.pdf"
SALIDA = "app/data/abreviaturas_oaci.json"

# Paginas 18-32 (1-indexado): seccion general "Abreviaturas -- Descifrado"
# (codigo -> significado). El resto del documento tiene una seccion
# invertida "Cifrado" (significado -> codigo, rompe este parser) y
# secciones especializadas (codigos Q del NOTAM, designacion de emisiones
# de radio, calidad de senales) que no aportan a la expansion de consultas
# en lenguaje natural -- quedan fuera de esta primera version.
PAGINA_INICIO = 17
PAGINA_FIN = 32

# Siglas confirmadas en el corpus (uso real en RAC 91, DOC9613 PBN,
# DOC10019 RPAS) pero ausentes en el rango de paginas 18-32 de DOC8400
# que cubre este script -- se toman del glosario formal de definiciones
# de RAC 91 (paginas 9, 11, 16 y 21), verificadas ahi mismo antes de
# agregarlas, para no perderlas si se vuelve a correr la extraccion.
ENTRADAS_ADICIONALES = [
    {"codigo": "RPA", "significado": "Aeronave pilotada a distancia"},
    {"codigo": "CDFA", "significado": "Aproximación final en descenso continuo"},
    {"codigo": "TVE", "significado": "Error vertical total"},
    {"codigo": "MEL", "significado": "Lista de equipo mínimo"},
]

PATRON_CODIGO = re.compile(r"^[A-Z][A-Z0-9./]{0,6}[†‡*#]?$")
LINEAS_A_IGNORAR = re.compile(
    r"Cuando se utiliza radiotelefon|señal puede utilizarse|"
    r"Señal para uso exclusivo|^Abreviaturas|^\d{1,2}/\d{1,2}/\d{2}$|"
    r"^[A-Z]-\d$|^[A-Z] [A-Z]$"
)


def agrupar_en_lineas(palabras, tolerancia=2.5):
    palabras = sorted(palabras, key=lambda p: (p["top"], p["x0"]))
    lineas = []
    for palabra in palabras:
        if lineas and abs(lineas[-1][-1]["top"] - palabra["top"]) <= tolerancia:
            lineas[-1].append(palabra)
        else:
            lineas.append([palabra])
    return [" ".join(p["text"] for p in sorted(linea, key=lambda p: p["x0"])) for linea in lineas]


def parsear_columna(lineas):
    entradas = []
    actual = None
    for linea in lineas:
        linea = linea.strip()
        if not linea or LINEAS_A_IGNORAR.search(linea):
            continue
        partes = linea.split(maxsplit=1)
        primer_token = partes[0]
        if PATRON_CODIGO.match(primer_token) and len(partes) > 1:
            codigo = primer_token.rstrip("†‡*#")
            actual = {"codigo": codigo, "significado": partes[1]}
            entradas.append(actual)
        elif actual is not None:
            actual["significado"] += " " + linea
    return entradas


def main():
    entradas = []
    with pdfplumber.open(RUTA_PDF) as pdf:
        for pagina in pdf.pages[PAGINA_INICIO - 1:PAGINA_FIN]:
            ancho = pagina.width
            palabras = pagina.extract_words()
            izquierda = [p for p in palabras if p["x0"] < ancho / 2]
            derecha = [p for p in palabras if p["x0"] >= ancho / 2]
            entradas += parsear_columna(agrupar_en_lineas(izquierda))
            entradas += parsear_columna(agrupar_en_lineas(derecha))

    entradas += ENTRADAS_ADICIONALES

    # Deduplicar por codigo, quedandonos con el significado mas largo (mas completo)
    por_codigo = {}
    for e in entradas:
        codigo = e["codigo"]
        if codigo not in por_codigo or len(e["significado"]) > len(por_codigo[codigo]["significado"]):
            por_codigo[codigo] = e

    resultado = sorted(por_codigo.values(), key=lambda e: e["codigo"])
    with open(SALIDA, "w", encoding="utf-8") as f:
        json.dump(resultado, f, ensure_ascii=False, indent=2)

    print(f"Entradas extraidas: {len(resultado)}")
    print(f"Guardado en: {SALIDA}")


if __name__ == "__main__":
    main()
