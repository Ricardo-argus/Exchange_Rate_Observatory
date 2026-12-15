from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from backend.routes.airflow import router as airflow_router
from backend.routes.exportacao import router as exportacao_router
from backend.routes.historico import router as historico_router
from backend.routes.moedas import router as moedas_router

# Configure the frontend directory path for serving static files and HTML pages
FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"

# Initialize the FastAPI application and configure routes and static file serving
app = FastAPI(title="Observatório de Câmbio", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")
app.include_router(moedas_router)
app.include_router(airflow_router)
app.include_router(historico_router)
app.include_router(exportacao_router)


# Route for serving the main index page of the frontend
@app.get("/", include_in_schema=False)
def pagina_inicial():
    return FileResponse(FRONTEND_DIR / "pages" / "index.html")


# Route for serving the historical data page of the frontend
@app.get("/historico", include_in_schema=False)
def pagina_historico():
    return FileResponse(FRONTEND_DIR / "pages" / "historico.html")


# Route for serving the export page of the frontend
@app.get("/exportacao", include_in_schema=False)
def pagina_exportacao():
    return FileResponse(FRONTEND_DIR / "pages" / "exportacao.html")
