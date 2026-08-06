def _mejor_punto_de_corte(texto: str, tamano: int, separador: str) -> int:
    corte = texto.rfind(separador, 0, tamano)
    if corte == -1:
        return -1
    return corte + len(separador)


def dividir_en_chunks(texto: str, tamano: int = 350, overlap: int = 80) -> list:
    texto = texto.strip()
    if len(texto) <= tamano:
        return [texto] if texto else []

    chunks = []
    inicio = 0
    while inicio < len(texto):
        restante = texto[inicio:]
        if len(restante) <= tamano:
            chunks.append(restante.strip())
            break

        corte = _mejor_punto_de_corte(restante, tamano, "\n\n")
        if corte == -1:
            corte = _mejor_punto_de_corte(restante, tamano, "\n")
        if corte == -1:
            corte = _mejor_punto_de_corte(restante, tamano, ". ")
        if corte == -1:
            corte = tamano

        chunk = restante[:corte].strip()
        if chunk:
            chunks.append(chunk)

        # Si el punto de corte cae muy temprano (ej. un texto que empieza
        # con una oracion corta como "Aeropuerto El Yopal.", menor a
        # `overlap`), restar el overlap da un avance negativo/casi nulo y
        # el bucle "gatea" caracter por caracter, generando decenas de
        # chunks casi identicos desplazados de a 1 caracter. Se aplica el
        # overlap solo si no se come mas de la mitad del chunk recien
        # cortado; si no, se avanza el corte completo sin solaparlo.
        avance = corte - overlap
        if avance < corte // 2:
            avance = corte
        inicio += max(avance, 1)

    return [c for c in chunks if c]
