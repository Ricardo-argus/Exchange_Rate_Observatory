from fastapi import APIRouter, HTTPException
from logging import getLogger
from backend.models.execucao import PipelineRequest
from backend.services.airflow_service import (
    AirflowServiceError,
    create_airflow_service,
)

logger = getLogger(__name__)

# Router for handling pipeline execution requests via Airflow
router = APIRouter(prefix="/api/pipelines", tags=["pipelines"])

# Endpoint for triggering the execution of the exchange rate monitoring pipeline
@router.post("/executar", status_code=202)
def executar_pipeline(request: PipelineRequest):
    conf = request.model_dump()
    conf["start_date"] = request.start_date.isoformat()
    conf["end_date"] = request.end_date.isoformat()

    logger.info("Triggering pipeline with configuration: %s", conf)
    try:
        resultado = create_airflow_service().trigger(conf)
    except AirflowServiceError as exc:
        logger.error("Airflow service error: %s", exc)

        raise HTTPException(status_code=502, detail=str(exc)) from exc
    
    return {
        "dag_id": resultado.get("dag_id", "monitoramento_cambial"),
        "dag_run_id": resultado.get("dag_run_id"),
        "state": resultado.get("state", "queued"),
        "message": "Execução enviada ao Airflow.",
    }