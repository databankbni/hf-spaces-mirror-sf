import io
import logging
import os
import re

import pdfplumber
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, StreamingResponse

from app.services.embeddings import nombre_legible

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/manuales", tags=["Manuales"])

CARPETA_MANUALES = os.path.join(os.path.dirname(__file__), "..", "..", "data", "manuales")

# Página máxima a renderizar como imagen -- evita que alguien pida una
# pagina fuera de rango y provoque un traceback poco claro.
RESOLUCION_CARTA = 150


def _archivos_disponibles() -> set:
    return {f for f in os.listdir(CARPETA_MANUALES) if f.endswith(".pdf")}


def _categoria_manual(archivo: str) -> str:
    # Reutiliza el mismo criterio de nombre_legible() para no duplicar
    # reglas de categorizacion en dos lugares.
    if archivo.startswith("DOC") or archivo.startswith("213733_EASA"):
        return "OACI / Internacional"
    if re.match(r"(ENR|GEN|AD) \d+\.\d+\.pdf", archivo) or archivo.startswith("AIP_SUP_") \
            or archivo.startswith("AIC_") or archivo.startswith("AD 2 "):
        return "AIP Colombia"
    if archivo.upper().startswith("RAC") or "FRASEOLOGIA" in archivo.upper():
        return "Normativa Nacional"
    if re.match(r"\d{2}_\d{4}\.pdf", archivo):
        return "Circulares Aeronáutica Civil"
    return "Otros"


def _validar_archivo(archivo: str) -> str:
    # archivo llega como parametro de ruta -- se valida contra el listado
    # real en vez de confiar en el valor recibido, para evitar acceso a
    # rutas fuera de data/manuales/ (path traversal).
    if archivo not in _archivos_disponibles():
        raise HTTPException(status_code=404, detail="Manual no encontrado.")
    return os.path.join(CARPETA_MANUALES, archivo)


@router.get("/")
def listar_manuales():
    archivos = sorted(_archivos_disponibles())
    return [
        {
            "archivo": archivo,
            "nombre": nombre_legible(archivo),
            "categoria": _categoria_manual(archivo),
        }
        for archivo in archivos
    ]


@router.get("/{archivo}")
def descargar_manual(archivo: str):
    ruta = _validar_archivo(archivo)
    return FileResponse(ruta, media_type="application/pdf", filename=archivo)


@router.get("/{archivo}/pagina/{numero}")
def ver_carta(archivo: str, numero: int):
    ruta = _validar_archivo(archivo)
    if numero < 1:
        raise HTTPException(status_code=400, detail="El número de página debe ser 1 o mayor.")

    try:
        with pdfplumber.open(ruta) as pdf:
            if numero > len(pdf.pages):
                raise HTTPException(
                    status_code=404,
                    detail=f"'{archivo}' tiene {len(pdf.pages)} páginas — no existe la página {numero}."
                )
            imagen = pdf.pages[numero - 1].to_image(resolution=RESOLUCION_CARTA)
            buffer = io.BytesIO()
            imagen.save(buffer, format="PNG")
            buffer.seek(0)
    except HTTPException:
        raise
    except Exception:
        logger.exception("Error renderizando %s página %s", archivo, numero)
        raise HTTPException(status_code=500, detail="No se pudo generar la imagen de esa página.")

    return StreamingResponse(buffer, media_type="image/png")
