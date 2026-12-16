import os
from typing import Any, Dict
from uuid import uuid4
import requests
from requests.auth import HTTPBasicAuth
from logging import getLogger

logger = getLogger(__name__)

# Service class for interacting with the Airflow API to manage pipeline executions
class AirflowServiceError(RuntimeError):
    pass

# Class representing the Airflow service for triggering and listing pipeline runs
class AirflowService:
    dag_id = "monitoramento_cambial"

    # Initialize the Airflow service with API credentials and base URL
    def __init__(self):
        self.base_url = os.getenv("AIRFLOW_API_URL", "http://localhost:8080").rstrip("/")
        self.username = os.getenv("AIRFLOW_API_USER")
        self.password = os.getenv("AIRFLOW_API_PASSWORD")
        if not self.username or not self.password:
            raise AirflowServiceError(
                "Configure AIRFLOW_API_USER e AIRFLOW_API_PASSWORD para conectar ao Airflow."
            )
        self.auth = HTTPBasicAuth(self.username, self.password)
        logger.debug("Airflow service initialized with base URL: %s", self.base_url)

    # Internal method for making HTTP requests to the Airflow API
    def _request(self, method: str, path: str, **kwargs) -> Dict[str, Any]:
        try:
            response = requests.request(
                method,
                self.base_url + path,
                auth=self.auth,
                timeout=(5, 30),
                **kwargs
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            logger.exception("Airflow service request error: %s", exc)

            raise AirflowServiceError(
                "Não foi possível comunicar com a API do Airflow."
            ) from exc

        try:
            return response.json()
        except ValueError as exc:
            logger.exception("Airflow service response error: %s", exc)

            raise AirflowServiceError(
                "A API do Airflow retornou uma resposta inválida."
            ) from exc

    # Trigger a new pipeline run with the specified configuration
    def trigger(self, conf: Dict[str, Any]) -> Dict[str, Any]:
        payload = {
            "dag_run_id": "web__" + uuid4().hex,
            "conf": conf,
        }
        logger.debug("Triggering pipeline with payload: %s", payload)
        return self._request(
            "POST",
            "/api/v1/dags/{}/dagRuns".format(self.dag_id),
            json=payload,
        )
        

    # List historical pipeline runs with an optional limit
    def list_runs(self, limit: int = 50) -> Dict[str, Any]:
        return self._request(
            "GET",
            "/api/v1/dags/{}/dagRuns".format(self.dag_id),
            params={"limit": limit, "order_by": "-execution_date"},
        )


    # Get the web URL for accessing the Airflow UI
    def get_web_url(self) -> str:
        return os.getenv("AIRFLOW_WEB_URL", "http://localhost:8080").rstrip("/")

# Factory function for creating an instance of the Airflow service
def create_airflow_service() -> AirflowService:
    return AirflowService()
    