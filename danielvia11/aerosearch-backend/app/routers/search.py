import logging

from fastapi import APIRouter, HTTPException
from app.services.embeddings import buscar

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/buscar", tags=["Búsqueda"])

@router.get("/")
def buscar_procedimiento(consulta: str, n_resultados: int = 5):
    try:
        resultado = buscar(consulta, n_resultados)
    except Exception:
        logger.exception("Error al procesar la consulta: %s", consulta)
        raise HTTPException(
            status_code=503,
            detail="El motor de búsqueda no pudo procesar la consulta en este momento. Intentá de nuevo en unos minutos."
        )
    return {"consulta": consulta, "resultado": resultado}