import os
from typing import Any, Dict
from uuid import uuid4

import requests
from requests.auth import HTTPBasicAuth


class AirflowServiceError(RuntimeError):
    pass


class AirflowService:
    dag_id = "monitoramento_cambial"

    def __init__(self):
        self.base_url = os.getenv("AIRFLOW_API_URL", "http://localhost:8080").rstrip("/")
        self.username = os.getenv("AIRFLOW_API_USER")
        self.password = os.getenv("AIRFLOW_API_PASSWORD")
        if not self.username or not self.password:
            raise AirflowServiceError(
                "Configure AIRFLOW_API_USER e AIRFLOW_API_PASSWORD para conectar ao Airflow."
            )
        self.auth = HTTPBasicAuth(self.username, self.password)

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
            raise AirflowServiceError(
                "Não foi possível comunicar com a API do Airflow."
            ) from exc

        try:
            return response.json()
        except ValueError as exc:
            raise AirflowServiceError(
                "A API do Airflow retornou uma resposta inválida."
            ) from exc

    def trigger(self, conf: Dict[str, Any]) -> Dict[str, Any]:
        payload = {
            "dag_run_id": "web__" + uuid4().hex,
            "conf": conf,
        }
        return self._request(
            "POST",
            "/api/v1/dags/{}/dagRuns".format(self.dag_id),
            json=payload,
        )

    def list_runs(self, limit: int = 50) -> Dict[str, Any]:
        return self._request(
            "GET",
            "/api/v1/dags/{}/dagRuns".format(self.dag_id),
            params={"limit": limit, "order_by": "-execution_date"},
        )

    def get_web_url(self) -> str:
        return os.getenv("AIRFLOW_WEB_URL", "http://localhost:8080").rstrip("/")


def create_airflow_service() -> AirflowService:
    return AirflowService()