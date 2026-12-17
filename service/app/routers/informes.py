from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from app.db import get_connection
from app.reportes import EvaluacionNoEncontrada, calcular_resultados, fetch_datos_evaluacion, generar_informe

router = APIRouter(prefix="/informes", tags=["informes"])

TIPO_POR_FORMATO = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
}


@router.get("/{evaluacion_id}/resumen")
def resumen_informe(evaluacion_id: str) -> dict:
    """Resultados calculados (sin generar el .docx), para que el panel
    privado pueda mostrar una vista previa antes de aprobar/descargar."""
    try:
        with get_connection() as conn:
            datos = fetch_datos_evaluacion(conn, evaluacion_id)
        resultados, resultado_global = calcular_resultados(datos)
    except EvaluacionNoEncontrada as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "evaluacion_id": datos.evaluacion_id,
        "empresa_nombre": datos.empresa_nombre,
        "criterios": [
            {
                "numero": r.numero,
                "nombre": r.nombre,
                "puntaje": r.puntaje,
                "puntaje_maximo": r.puntaje_maximo,
                "porcentaje": round(r.porcentaje, 1),
                "bucket": r.bucket,
                "narrativa": r.narrativa,
            }
            for r in resultados
        ],
        "global": {
            "puntaje": resultado_global.puntaje,
            "puntaje_maximo": resultado_global.puntaje_maximo,
            "porcentaje": round(resultado_global.porcentaje, 1),
            "bucket": resultado_global.bucket,
            "es_parcial": resultado_global.es_parcial,
            "cierre": resultado_global.cierre,
            "temas_obligatorios": resultado_global.temas_obligatorios,
            "temas_optativos": resultado_global.temas_optativos,
        },
    }


@router.get("/{evaluacion_id}")
def descargar_informe(
    evaluacion_id: str,
    revision: bool = True,
    preliminar: bool = False,
    formato: Literal["docx", "pdf"] = "docx",
) -> Response:
    """`revision=true` (default) resalta el texto por su origen dentro del
    motor de recomendaciones, para la validación piloto de la Etapa 6;
    `revision=false` produce el informe "limpio" tal como se entregaría a
    una empresa real. `preliminar=true` es la versión sin revisar que descarga
    la empresa al terminar la autoevaluación (aviso, sin firma)."""
    try:
        contenido, nombre_archivo = generar_informe(
            evaluacion_id, modo_revision=revision, preliminar=preliminar, formato=formato
        )
    except EvaluacionNoEncontrada as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return Response(
        content=contenido,
        media_type=TIPO_POR_FORMATO[formato],
        headers={"Content-Disposition": f'attachment; filename="{nombre_archivo}"'},
    )
