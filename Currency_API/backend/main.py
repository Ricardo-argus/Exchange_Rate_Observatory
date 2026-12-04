from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.routes.airflow import router as airflow_router
from backend.routes.exportacao import router as exportacao_router
from backend.routes.historico import router as historico_router
from backend.routes.moedas import router as moedas_router

FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"

app = FastAPI(title="Observatório de Câmbio", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

app.include_router(moedas_router)
app.include_router(airflow_router)
app.include_router(historico_router)
app.include_router(exportacao_router)


@app.get("/", include_in_schema=False)
def pagina_inicial():
    return FileResponse(FRONTEND_DIR / "pages" / "index.html")


@app.get("/historico", include_in_schema=False)
def pagina_historico():
    return FileResponse(FRONTEND_DIR / "pages" / "historico.html")


@app.get("/exportacao", include_in_schema=False)
def pagina_exportacao():
    return FileResponse(FRONTEND_DIR / "pages" / "exportacao.html")
