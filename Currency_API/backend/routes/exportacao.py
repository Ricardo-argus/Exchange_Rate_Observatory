from io import BytesIO
import pandas as pd
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from backend.database.connection import get_engine
from logging import getLogger

logger = getLogger(__name__)

# Router for handling export requests for gold-level exchange rate data
router = APIRouter(prefix="/api/exportacoes", tags=["exportacoes"])

# Endpoint for exporting gold-level exchange rate data
@router.get("/gold")
def exportar_gold(moeda: str = Query(..., regex="^(USD|EUR|GBP|AUD|CAD|JPY|CHF|DKK|SEK|NOK)$"),formato: str = Query("csv", regex="^(csv|xlsx)$"),):
    query = text(
        "SELECT g.*, c.currency_code, c.currency_name, b.bulletin_type "
        "FROM public.gold_cambio g "
        "JOIN public.currency_dimension c ON c.currency_code_id = g.currency_code_id "
        "JOIN public.bulletin_dimension b ON b.bulletin_id = g.bulletin_id "
        "WHERE c.currency_code = :moeda "
        "ORDER BY g.data_publicacao, g.hora_publicacao"
    )

    logger.info("Querying gold data for currency: %s", moeda)

    # Execute the query and fetch the data into a Pandas DataFrame
    try:
        with get_engine().connect() as connection:
            dataframe = pd.read_sql_query(query, connection, params={"moeda": moeda})
    except (RuntimeError, SQLAlchemyError) as exc:
        logger.exception("Error executing query for currency: %s", moeda)

        raise HTTPException(
            status_code=503,
            detail="Não foi possível consultar os dados Gold no PostgreSQL.",
        ) from exc
    
    logger.info("Query executed successfully for currency: %s", moeda)

    # Prepare the output buffer for the exported data
    output = BytesIO()

    logger.info("Preparing output buffer for currency: %s", moeda)

    # Determine the export format and write the data accordingly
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

    # Reset the output buffer's position to the beginning before streaming the response
    output.seek(0)

    logger.info("Preparing streaming response for currency: %s", moeda)

    # Return the streaming response with the exported data
    return StreamingResponse(
        output,
        media_type=media_type,
        headers={
            "Content-Disposition": 'attachment; filename="gold_{}.{}"'.format(
                moeda.lower(), extension
            )
        },
    )
