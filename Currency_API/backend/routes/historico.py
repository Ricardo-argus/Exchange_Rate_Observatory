from urllib.parse import quote
from fastapi import APIRouter, HTTPException, Query
from backend.services.airflow_service import (
    AirflowServiceError,
    create_airflow_service,
)
from logging import getLogger

logger = getLogger(__name__)

# Router for handling requests related to historical pipeline executions
router = APIRouter(prefix="/api/execucoes", tags=["execucoes"])


# Endpoint for listing historical pipeline executions
@router.get("")
def listar_execucoes(limit: int = Query(50, ge=1, le=100)):
    try:
        service = create_airflow_service()
        result = service.list_runs(limit=limit)
        runs = result.get("dag_runs", [])
        airflow_url = service.get_web_url()
    except AirflowServiceError as exc:
        logger.error("Airflow service error: %s", exc)
        
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    
    # Construct the response with the list of historical executions
    return {
        "execucoes": [
            {
                "dag_run_id": run.get("dag_run_id"),
                "state": run.get("state"),
                "execution_date": run.get("execution_date"),
                "start_date": run.get("start_date"),
                "end_date": run.get("end_date"),
                "conf": run.get("conf") or {},
                "airflow_url": "{}/dags/monitoramento_cambial/grid?dag_run_id={}".format(
                    airflow_url, quote(run.get("dag_run_id") or "", safe="")
                ),
            }
            for run in runs
        ]
    }
