from io import BytesIO
from typing import Dict

import pandas as pd
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from backend.database.connection import get_engine

router = APIRouter(prefix="/api/exportacoes", tags=["exportacoes"])

TABELAS_GOLD: Dict[str, str] = {
    "USD": "gold_dol_cambio",
    "EUR": "gold_euro_cambio",
    "GBP": "gold_libra_cambio",
}


@router.get("/gold")
def exportar_gold(
    moeda: str = Query(..., regex="^(USD|EUR|GBP)$"),
    formato: str = Query("csv", regex="^(csv|xlsx)$"),
):
    table_name = TABELAS_GOLD[moeda]
    query = text(
        "SELECT * FROM public.{} "
        "ORDER BY data_publicacao, hora_publicacao".format(table_name)
    )

    try:
        with get_engine().connect() as connection:
            dataframe = pd.read_sql_query(query, connection)
    except (RuntimeError, SQLAlchemyError) as exc:
        raise HTTPException(
            status_code=503,
            detail="Não foi possível consultar os dados Gold no PostgreSQL.",
        ) from exc

    output = BytesIO()
    if formato == "csv":
        dataframe.to_csv(output, index=False, encoding="utf-8-sig")
        media_type = "text/csv; charset=utf-8"
        extension = "csv"
    else:
        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            dataframe.to_excel(writer, index=False, sheet_name=moeda)
        media_type = (
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        )
        extension = "xlsx"
    output.seek(0)

    return StreamingResponse(
        output,
        media_type=media_type,
        headers={
            "Content-Disposition": 'attachment; filename="gold_{}.{}"'.format(
                moeda.lower(), extension
            )
        },
    )
